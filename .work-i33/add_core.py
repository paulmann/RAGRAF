"""Включить новый набор в группу core раннера (ровно одно вхождение)."""
from pathlib import Path

p = Path(r"C:\AutoClaw\RAGRAF\tools\check_all.py")
t = p.read_text(encoding="utf-8")
old = '    "test_telemetry_agent.py", "test_threshold.py", "test_watch.py",\n'
new = ('    "test_telemetry_agent.py", "test_threshold.py", "test_watch.py",\n'
       '    "test_state_isolation.py",\n')
count = t.count(old)
if count != 1:
    raise SystemExit(f"ожидалось 1 вхождение, найдено {count}")
if '"test_state_isolation.py"' in t:
    print("уже включён")
else:
    p.write_text(t.replace(old, new), encoding="utf-8", newline="\n")
    print("включён в core")
