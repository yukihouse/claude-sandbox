"""stale_cleanup の安全面を Gradio なしで確かめる。uv run python check_cleanup.py"""

import json
import os
import subprocess
import sys
import tempfile
import time

import psutil

import stale_cleanup as sc

base = tempfile.mkdtemp(prefix="check_cleanup_")
here = os.path.dirname(os.path.abspath(__file__))
logs = []


def log(m):
    logs.append(m)
    print("   ", m)


def make_dir(owner):
    d = tempfile.mkdtemp(prefix=sc.PREFIX, dir=base)
    info = dict(owner, children=[])
    with open(os.path.join(d, sc.OWNER), "w") as f:
        json.dump(info, f)
    return d


def fake_excel(d):
    p = subprocess.Popen([sys.executable, os.path.join(here, "fake_excel.py"), d],
                         start_new_session=True)
    while not os.path.exists(os.path.join(d, "~$book.xlsx")):
        time.sleep(0.05)
    return p


def alive(p):
    return p.poll() is None


dead = {"pid": 999999, "create_time": 1.0, "name": "python3"}  # もう居ない持ち主
me = psutil.Process()

# 1. 持ち主が生きている -> 触らない
d1 = make_dir(sc._proc_info(me))
# 2. 持ち主は死亡、子は記録どおり生きている -> 子を止めて削除
d2 = make_dir(dead)
p2 = fake_excel(d2)
info = json.load(open(os.path.join(d2, sc.OWNER)))
info["children"] = [sc._proc_info(psutil.Process(p2.pid))]
json.dump(info, open(os.path.join(d2, sc.OWNER), "w"))
# 3. 持ち主は死亡、子の pid は同じだが起動時刻が違う (PID 再利用) -> その pid は止めない
d3 = make_dir(dead)
bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
info = json.load(open(os.path.join(d3, sc.OWNER)))
info["children"] = [{"pid": bystander.pid, "create_time": 12345.0, "name": "python3"}]
json.dump(info, open(os.path.join(d3, sc.OWNER), "w"))
# 4. 持ち主は死亡、子が記録されていない (記録前に強制終了) -> 開いているファイルから見つけて止める
d4 = make_dir(dead)
p4 = fake_excel(d4)
# 5. .owner.json が無い -> 判断できないので触らない
d5 = tempfile.mkdtemp(prefix=sc.PREFIX, dir=base)

print("cleanup_stale:")
sc.cleanup_stale(log, base=base)

checks = [
    ("1 owner alive: kept", os.path.isdir(d1)),
    ("2 recorded child stopped", p2.wait(5) is not None),
    ("2 dir removed", not os.path.exists(d2)),
    ("3 reused pid not killed", alive(bystander)),
    ("3 dir removed", not os.path.exists(d3)),
    ("4 unrecorded holder stopped", p4.wait(5) is not None),
    ("4 dir removed", not os.path.exists(d4)),
    ("5 no owner file: kept", os.path.isdir(d5)),
]
bystander.kill()
for name, ok in checks:
    print(("OK  " if ok else "NG  ") + name)
subprocess.run(["rm", "-rf", base])
sys.exit(0 if all(ok for _, ok in checks) else 1)
