"""検証用 Gradio アプリ。MODE=sync|async。LOG に逐次ログ (flush+fsync) を書く。"""
import asyncio, atexit, os, signal, sys, tempfile, threading, time
import gradio as gr

LOG = os.environ["LOG"]
MODE = os.environ.get("MODE", "sync")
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

for s in (signal.SIGINT, signal.SIGTERM):
    install_spy(s)

@atexit.register
def _atexit():
    alive = [f"{t.name}(daemon={t.daemon})" for t in threading.enumerate()]
    log(f"atexit: threads alive={alive}")


def body_enter():
    log("handler START")
    return tempfile.TemporaryDirectory(prefix="grsig_")


def sync_handler():
    path = None
    try:
        with body_enter() as d:
            path = d; log(f"tmpdir={d}")
            with open(os.path.join(d, "out.txt"), "w") as f:
                for i in range(STEPS):
                    f.write(f"line {i}\n"); f.flush()
                    log(f"wrote {i}")
                    time.sleep(0.25)
        log("handler finished normally")
        return "done"
    except BaseException as e:
        log(f"EXCEPT caught: {type(e).__name__}: {e!r}")
        raise
    finally:
        log(f"FINALLY: tmpdir exists={path and os.path.exists(path)}")


async def async_handler():
    path = None
    try:
        with body_enter() as d:
            path = d; log(f"tmpdir={d}")
            with open(os.path.join(d, "out.txt"), "w") as f:
                for i in range(STEPS):
                    f.write(f"line {i}\n"); f.flush()
                    log(f"wrote {i}")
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
        demo.launch(server_port=int(os.environ["PORT"]))
        log("launch() returned (main thread)")
    except BaseException as e:
        log(f"main EXCEPT: {type(e).__name__}: {e!r}")
        raise
    finally:
        log("main FINALLY")
