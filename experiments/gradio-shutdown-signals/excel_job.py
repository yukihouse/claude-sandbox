"""Windows 専用: 起動した Excel を Windows のジョブオブジェクトに入れ、Python プロセスが
どう終わっても (taskkill /F などの強制終了でも) Excel が道連れで終了するようにする。

未検証 (Windows と Excel のある環境で動かしていない)。

仕組み: KILL_ON_JOB_CLOSE を付けたジョブのハンドルを、このプロセスだけが持つ。プロセスが
終わると OS がハンドルを閉じ、最後のハンドルが閉じた時点でジョブ内のプロセスが終了させられる。

使い方 (1 回の handler 呼び出しの中で完結させる。COM オブジェクトは作ったスレッドでしか使えない):

    with tempfile.TemporaryDirectory(prefix=stale_cleanup.PREFIX) as d:
        stale_cleanup.write_owner(d)
        with excel_app(d) as xl:
            wb = xl.Workbooks.Add()
            ...
            wb.SaveAs(os.path.join(d, "book.xlsx"))
            wb.Close(False)
"""

import sys
from contextlib import contextmanager

if sys.platform != "win32":
    raise ImportError("excel_job is Windows only")

import pythoncom
import win32api
import win32com.client as win32
import win32con
import win32job
import win32process

import stale_cleanup


def _create_job():
    # セキュリティ属性 None = ハンドルは子プロセスに継承されない。継承されると、その子が
    # 生きている間ジョブが閉じず、Excel も止まらない。
    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    return job


# プロセス全体で 1 つ。モジュール変数として持ち続け、ハンドルを閉じない
# (閉じた瞬間にジョブ内の Excel がすべて終了させられる)。
_job = _create_job()


def assign_to_job(pid: int) -> None:
    """pid のプロセスを _job に入れる。"""
    h = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, pid)
    try:
        win32job.AssignProcessToJobObject(_job, h)
    finally:
        h.Close()


@contextmanager
def excel_app(tmpdir: str | None = None):
    """専用の Excel を起動してジョブに入れ、抜けるときに Quit する。

    tmpdir を渡すと、Excel の pid を stale_cleanup の .owner.json に記録する
    (ジョブに入れる前に強制終了された場合でも、次回起動時の掃除で止められるように)。
    """
    pythoncom.CoInitialize()
    xl = None
    try:
        xl = win32.DispatchEx("Excel.Application")  # 既存の Excel と共有しない専用インスタンス
        xl.DisplayAlerts = False
        _, pid = win32process.GetWindowThreadProcessId(xl.Hwnd)
        # DispatchEx からここまでの間に強制終了されると Excel は残る (ジョブに入る前のため)。
        # その分は stale_cleanup の起動時の掃除で拾う。
        if tmpdir is not None:
            stale_cleanup.register_child(tmpdir, pid)
        assign_to_job(pid)
        yield xl
    finally:
        if xl is not None:
            try:
                xl.Quit()  # 正常系はきちんと終了させる (ジョブ任せだと強制終了になる)
            except pythoncom.com_error:
                pass  # Quit できなくても、このプロセスの終了時にジョブが止める
            xl = None
        pythoncom.CoUninitialize()
