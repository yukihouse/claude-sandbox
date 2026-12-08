"""検証用 Gradio アプリ。MODE=sync|async。LOG に逐次ログ (flush+fsync) を書く。

GRADIO_GRACEFUL=1 のとき: メインスレッドで SIGINT/SIGTERM を受けて中止フラグ (STOP) を立て、
handler がそれを見て自分で抜け (with/finally で後片付け)、実行中の handler が終わってから
サーバーを閉じる。"""
import asyncio, atexit, os, signal, sys, tempfile, threading, time
import gradio as gr

LOG = os.environ["LOG"]
MODE = os.environ.get("MODE", "sync")
GRACEFUL = os.environ.get("GRADIO_GRACEFUL") == "1"
STOP = threading.Event()  # 中止要求
ACTIVE = 0  # 実行中の handler 数
ACTIVE_LOCK = threading.Condition()
STEPS = 120  # 0.25s * 120 = 30s


def log(msg):
    t = threading.current_thread()
    line = f"{time.time():.3f} pid={os.getpid()} [{t.name} daemon={t.daemon}] {msg}\n"
    with open(LOG, "a") as f:
        f.write(line); f.flush(); os.fsync(f.fileno())


# --- メインスレッドで届いたシグナルを記録 (元の挙動はそのまま維持) ---
def install_spy(signum):
    prev = signal.getsignal(signum)
    def spy(n, frame):
        log(f"SIGNAL received: {signal.Signals(n).name} (prev handler={prev})")
        if callable(prev):
            prev(n, frame)  # SIGINT: default_int_handler -> KeyboardInterrupt
        else:  # SIG_DFL: 既定動作に戻して自分に再送 = 何もしなかった場合と同じ
            signal.signal(n, signal.SIG_DFL); os.kill(os.getpid(), n)
    signal.signal(signum, spy)

def install_graceful(signum):
    def on_signal(n, frame):
        if STOP.is_set():  # 2回目: handler を待たずにメインを抜ける (atexit 等は走る)
            log(f"SIGNAL received again: {signal.Signals(n).name} -> KeyboardInterrupt")
            raise KeyboardInterrupt
        log(f"SIGNAL received: {signal.Signals(n).name} -> STOP.set()")
        STOP.set()
    signal.signal(signum, on_signal)


for s in (signal.SIGINT, signal.SIGTERM):
    (install_graceful if GRACEFUL else install_spy)(s)


class track_active:
    """実行中の handler 数を数える (メインスレッドが終了を待つため)"""
    def __enter__(self):
        global ACTIVE
        with ACTIVE_LOCK:
            ACTIVE += 1
    def __exit__(self, *exc):
        global ACTIVE
        with ACTIVE_LOCK:
            ACTIVE -= 1
            ACTIVE_LOCK.notify_all()


def check_stop(i):
    if GRACEFUL and STOP.is_set():
        log(f"STOP seen at step {i} -> raising gr.Error")
        raise gr.Error("server is shutting down; cancelled")

@atexit.register
def _atexit():
    alive = [f"{t.name}(daemon={t.daemon})" for t in threading.enumerate()]
    log(f"atexit: threads alive={alive}")


def body_enter():
    log("handler START")
    return tempfile.TemporaryDirectory(prefix="grsig_")


def sync_handler():
    with track_active():
        return _sync_body()


def _sync_body():
    path = None
    try:
        with body_enter() as d:
            path = d; log(f"tmpdir={d}")
            with open(os.path.join(d, "out.txt"), "w") as f:
                for i in range(STEPS):
                    f.write(f"line {i}\n"); f.flush()
                    log(f"wrote {i}")
                    check_stop(i)
                    time.sleep(0.25)
        log("handler finished normally")
        return "done"
    except BaseException as e:
        log(f"EXCEPT caught: {type(e).__name__}: {e!r}")
        raise
    finally:
        log(f"FINALLY: tmpdir exists={path and os.path.exists(path)}")


async def async_handler():
    with track_active():
        return await _async_body()


async def _async_body():
    path = None
    try:
        with body_enter() as d:
            path = d; log(f"tmpdir={d}")
            with open(os.path.join(d, "out.txt"), "w") as f:
                for i in range(STEPS):
                    f.write(f"line {i}\n"); f.flush()
                    log(f"wrote {i}")
                    check_stop(i)
                    await asyncio.sleep(0.25)
        log("handler finished normally")
        return "done"
    except BaseException as e:
        log(f"EXCEPT caught: {type(e).__name__}: {e!r}")
        raise
    finally:
        log(f"FINALLY: tmpdir exists={path and os.path.exists(path)}")


with gr.Blocks() as demo:
    out = gr.Textbox()
    btn = gr.Button("run")
    btn.click(sync_handler if MODE == "sync" else async_handler, None, out, api_name="run")

if __name__ == "__main__":
    log(f"launch MODE={MODE} gradio={gr.__version__}")
    try:
        if not GRACEFUL:
            demo.launch(server_port=int(os.environ["PORT"]))
            log("launch() returned (main thread)")
        else:
            demo.launch(server_port=int(os.environ["PORT"]), prevent_thread_lock=True)
            while not STOP.wait(0.2):  # シグナルを待つ (ハンドラはこのメインスレッドで動く)
                pass
            log(f"main: waiting for {ACTIVE} running handler(s)")
            with ACTIVE_LOCK:
                done = ACTIVE_LOCK.wait_for(lambda: ACTIVE == 0, timeout=30)
            log(f"main: handlers finished={done}; closing server")
            demo.close()
            log("main: server closed")
    except BaseException as e:
        log(f"main EXCEPT: {type(e).__name__}: {e!r}")
        raise
    finally:
        log("main FINALLY")
