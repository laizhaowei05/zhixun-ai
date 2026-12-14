"""对账：教师页 KPI 的 avg_level 与 store 的 avg_level 是两个口径，看差在哪。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import store

store.load()

ev_levels, kp_levels = [], []
for s in store.all_sessions().values():
    if not s["student_id"].startswith("s"):
        continue
    ev_levels += [e["level"] for e in s["events"] if e["kind"] != "gate"]
    for kp in s["kps"].values():
        kp_levels += kp.get("levels", [])

print("事件口径（metrics.overview 用的）: n=%d 平均=%.4f" % (len(ev_levels), sum(ev_levels) / len(ev_levels)))
print("知识点口径（store.state_view 用的）: n=%d 平均=%.4f" % (len(kp_levels), sum(kp_levels) / len(kp_levels)))
print()
print("两者相差 %d 个样本 —— 同一个指标在两处各算了一遍。" % (len(kp_levels) - len(ev_levels)))
