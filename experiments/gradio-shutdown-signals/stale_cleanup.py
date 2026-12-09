"""起動時の掃除: 強制終了 (SIGKILL / taskkill /F) で残った一時ディレクトリを安全に消す。

一時ディレクトリには持ち主の情報を書いた .owner.json を置く:
    {"pid": ..., "create_time": ..., "children": [{"pid", "create_time", "name"}, ...]}
children は Excel など、ディレクトリ内のファイルを開いたまま親より長生きしうる外部プロセス。

起動時の手順 (cleanup_stale):
1. 持ち主がまだ動いている (pid と起動時刻が一致) ディレクトリには触らない。
2. 記録した子プロセスのうち、pid・起動時刻・名前がすべて一致して生きているものだけを止める
   (PID 再利用で無関係のプロセスを止めないため)。
3. 記録漏れに備え、ディレクトリ内のファイルを開いている許可リスト内のプロセス (is_helper) も止める。
4. 削除する。Windows ではプロセス終了後もロックがすぐ外れないことがあるので、
   PermissionError は少し待って再試行し、それでも駄目なら次回起動に回す。
"""

import json
import os
import shutil
import tempfile
import time

import psutil

PREFIX = "grsig_"
OWNER = ".owner.json"


def _proc_info(p: psutil.Process) -> dict:
    return {"pid": p.pid, "create_time": p.create_time(), "name": p.name()}


def write_owner(d: str) -> None:
    info = _proc_info(psutil.Process())
    info["children"] = []
    _write(d, info)


def register_child(d: str, pid: int) -> None:
    """外部プロセス (Excel など) を起動した直後に呼ぶ。"""
    info = _read(d)
    info["children"].append(_proc_info(psutil.Process(pid)))
    _write(d, info)


def _write(d, info):
    tmp = os.path.join(d, OWNER + ".tmp")
    with open(tmp, "w") as f:
        json.dump(info, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(d, OWNER))  # 書きかけの .owner.json を残さない


def _read(d):
    with open(os.path.join(d, OWNER)) as f:
        return json.load(f)


def _same_process(rec: dict):
    """rec と同じプロセスが生きていれば Process を、そうでなければ None を返す。"""
    try:
        p = psutil.Process(rec["pid"])
        if abs(p.create_time() - rec["create_time"]) < 0.01 and p.name() == rec["name"]:
            return p
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return None


def is_helper(p: psutil.Process) -> bool:
    """記録漏れの外部プロセスとして止めてよいものの許可リスト。"""
    try:
        if p.name().lower() == "excel.exe":
            return True
        return any(a.endswith("fake_excel.py") for a in p.cmdline())  # この検証用の代役
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def _holders(d: str):
    """d の中のファイルを開いている許可リスト内のプロセス。"""
    root = os.path.realpath(d) + os.sep
    found = []
    for p in psutil.process_iter():
        if p.pid == os.getpid() or not is_helper(p):
            continue
        try:
            if any(os.path.realpath(f.path).startswith(root) for f in p.open_files()):
                found.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return found


def _stop(procs, log):
    for p in procs:
        log(f"cleanup: terminating pid={p.pid} name={p.name()}")
        p.terminate()  # Windows では TerminateProcess (強制)
    _, alive = psutil.wait_procs(procs, timeout=5)
    for p in alive:
        log(f"cleanup: killing pid={p.pid}")
        p.kill()
    psutil.wait_procs(alive, timeout=5)


def _rmtree_retry(d, log, tries=10, wait=0.5) -> bool:
    for i in range(tries):
        try:
            shutil.rmtree(d)
            return True
        except FileNotFoundError:
            return True
        except PermissionError as e:  # Windows: まだ誰かが開いている
            log(f"cleanup: PermissionError ({e}); retry {i + 1}/{tries}")
            time.sleep(wait)
    return False


def cleanup_stale(log, base: str | None = None) -> None:
    base = base or tempfile.gettempdir()
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if not name.startswith(PREFIX) or not os.path.isdir(d):
            continue
        try:
            info = _read(d)
        except (OSError, ValueError) as e:
            # 持ち主が書く前に止まったか、別の仕組みで作られたもの。判断できないので触らない
            log(f"cleanup: skip {d}: no readable {OWNER} ({type(e).__name__})")
            continue
        if _same_process(info) is not None:
            log(f"cleanup: skip {d}: owner pid={info['pid']} is alive")
            continue
        log(f"cleanup: stale {d} (owner pid={info['pid']} is gone)")
        recorded = [p for p in map(_same_process, info["children"]) if p is not None]
        extra = [p for p in _holders(d) if p.pid not in {q.pid for q in recorded}]
        if extra:
            log(f"cleanup: unrecorded holders: {[p.pid for p in extra]}")
        _stop(recorded + extra, log)
        ok = _rmtree_retry(d, log)
        log(f"cleanup: removed={ok} {d}")
