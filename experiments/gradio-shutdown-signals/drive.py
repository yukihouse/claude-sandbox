"""シナリオ実行: アプリ起動 -> ボタン押下 (gradio_client) -> シグナル送信 -> 観察"""
import os, re, signal, subprocess, sys, time, glob
from gradio_client import Client

mode, scenario, port = sys.argv[1], sys.argv[2], sys.argv[3]
logf = f"logs/{mode}_{scenario}.log"
os.makedirs("logs", exist_ok=True)
if os.path.exists(logf): os.remove(logf)
env = dict(os.environ, LOG=os.path.abspath(logf), MODE=mode, PORT=port,
           GRADIO_ANALYTICS_ENABLED="False", PYTHONUNBUFFERED="1")
p = subprocess.Popen([sys.executable, "app.py"], env=env, start_new_session=True,
                     stdout=open(f"logs/{mode}_{scenario}.stdout", "w"), stderr=subprocess.STDOUT)
c = None
for _ in range(100):
    try: c = Client(f"http://127.0.0.1:{port}/", verbose=False); break
    except Exception: time.sleep(0.3)
job = c.submit(api_name="/run")
def written():
    return len(re.findall(r"wrote \d+", open(logf).read())) if os.path.exists(logf) else 0
while written() < 8: time.sleep(0.1)   # 処理途中 (約2秒経過) を待つ

t0 = time.time()
if scenario == "sigint":   os.killpg(p.pid, signal.SIGINT)   # 端末の Ctrl+C 相当 (プロセスグループ宛)
elif scenario == "sigint2": os.killpg(p.pid, signal.SIGINT); time.sleep(1); os.killpg(p.pid, signal.SIGINT)
elif scenario == "sigterm": p.send_signal(signal.SIGTERM)
elif scenario == "sigkill": p.send_signal(signal.SIGKILL)
try: rc = p.wait(timeout=60)
except subprocess.TimeoutExpired: rc = "TIMEOUT"; p.kill(); p.wait()
dt = time.time() - t0
time.sleep(0.5)
txt = open(logf).read()
m = re.search(r"tmpdir=(\S+)", txt)
d = m.group(1) if m else None
left = os.path.exists(d) if d else None
lines = len(open(os.path.join(d, "out.txt")).read().splitlines()) if left else None
print(f"=== {mode}/{scenario}: exit={rc} ({dt:.1f}s after signal) tmpdir_left={left} out.txt_lines={lines}")
print("".join(l for l in txt.splitlines(True) if "wrote" not in l or l.strip().endswith(("wrote 0","wrote 7"))) )
print("--- last wrote:", [l for l in txt.splitlines() if "wrote" in l][-1].split("] ")[1])
print("--- stdout tail:"); print("".join(open(f"logs/{mode}_{scenario}.stdout").readlines()[-12:]))
