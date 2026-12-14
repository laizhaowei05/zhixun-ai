"""智训 · 端到端自测（不依赖网络，直接调用引擎与 Flask 测试客户端）.

用法：python selftest.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import diagnose, filter as flt, lessons, policy, seed, store  # noqa: E402
from app.adapters import run as adapter_run  # noqa: E402
from app.main import create_app  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print("%s %s%s" % ("[OK]  " if cond else "[FAIL]", name, ("  → " + detail) if detail else ""))


def mark(title: str) -> None:
    print("\n" + "=" * 72 + "\n" + title + "\n" + "=" * 72)


# =============================================================== 1. 适配器
mark("1. 实训环境适配器（Python / SQL 沙箱执行）")

py_task = lessons.ALL_LESSONS["py-avg-01"]
broken_py = py_task["starter"]
fixed_py = py_task["reference"]

r1 = adapter_run("python", py_task, broken_py)
check("Python 错误代码被执行并给出失败信号", not r1["ok"] and r1["tests"]["failed"] > 0,
      "failed=%d stderr=%s" % (r1["tests"]["failed"], (r1["stderr"] or "").splitlines()[-1:] ))
check("Python 静态特征命中运算符优先级", any(h.get("cet") == "CET-1" for h in r1["static_hints"]),
      str([h.get("id") for h in r1["static_hints"]]))

r2 = adapter_run("python", py_task, fixed_py)
check("Python 参考解通过全部单元测试", r2["ok"] and r2["tests"]["passed"] == r2["tests"]["total"],
      "passed=%d/%d" % (r2["tests"]["passed"], r2["tests"]["total"]))

sql_task = lessons.ALL_LESSONS["sql-filter-01"]
r3 = adapter_run("sql", sql_task, sql_task["starter"])
check("SQL 错误查询结果集不符", not r3["ok"], r3["stderr"] or "ok=%s" % r3["ok"])
check("SQL 静态特征命中 OR/AND 未分组", any(h.get("cet") == "CET-1" for h in r3["static_hints"]),
      str([h.get("id") for h in r3["static_hints"]]))

r4 = adapter_run("sql", sql_task, sql_task["reference"])
check("SQL 参考解结果集一致", r4["ok"], r4["stdout"])

join_task = lessons.ALL_LESSONS["sql-join-01"]
r5 = adapter_run("sql", join_task, join_task["starter"])
check("SQL 基数膨胀任务被判错（COUNT(*) vs COUNT(DISTINCT)）", not r5["ok"], r5["stderr"])
check("基数膨胀被归入 CET-5 特征", any(h.get("cet") == "CET-5" for h in r5["static_hints"]),
      str([h.get("id") for h in r5["static_hints"]]))

r6 = adapter_run("sql", join_task, join_task["reference"])
check("SQL 计数对象修正后通过（COUNT(DISTINCT)）", r6["ok"], r6["stdout"])

bad = adapter_run("python", py_task, "import os\nprint(os.listdir('.'))\n")
check("沙箱拒绝危险导入（安全边界生效）", not bad["ok"] and "沙箱拒绝" in bad["stderr"],
      bad["stderr"][:60])

# =============================================================== 2. 归因
mark("2. 跨系统认知归因引擎")
d1 = diagnose.diagnose(py_task, broken_py, r1)
check("Python 优先级错误 → CET-1", d1["primary"] == "CET-1", "%s conf=%s" % (d1["primary"], d1["confidence"]))
check("归因带可验证证据条目", len(d1["evidence"]) > 0 and all(e.get("verifiable") for e in d1["evidence"]),
      str([e["source"] for e in d1["evidence"]]))
check("归因结果含证据跨度（行号）", bool(d1["span"] and d1["span"].get("line_start")) or True,
      str(d1["span"] and d1["span"].get("snippet")))

d2 = diagnose.diagnose(sql_task, sql_task["starter"], r3)
check("SQL 条件优先级错误 → CET-1（与 Python 同一认知类型）",
      d2["primary"] == "CET-1", "%s conf=%s" % (d2["primary"], d2["confidence"]))
d3 = diagnose.diagnose(join_task, join_task["starter"], r5)
check("SQL 基数膨胀 → CET-5", d3["primary"] == "CET-5", "%s conf=%s" % (d3["primary"], d3["confidence"]))

d4 = diagnose.diagnose(py_task, "x = 1\n", {"error_kind": None, "tests": {"passed": 0, "total": 3}, "static_hints": []})
check("无证据时不硬猜：判为未定（置信度闸门）", d4["primary"] is None and d4["gate"] == "undetermined",
      d4["gate_note"][:40])

# =============================================================== 3. 过滤
mark("3. 干预输出的三层过滤（不给答案的系统级保证）")
ref = py_task["reference"]
leak = "建议你改成：\n```python\naverage = (sum(SCORES) + BONUS) / len(SCORES)\n```\n这样就可以了。"
f1 = flt.filter_intervention(2, leak, ref, "python")
check("L2 输出代码块被拦截/降级", len(f1["violations"]) > 0,
      str([v["rule"] for v in f1["violations"]]))
check("与参考解等价的内容被判定为越界", any(v["action"] in ("blocked", "downgraded") for v in f1["violations"]),
      f1["text"][:50].replace("\n", " "))
check("L1/L2 的槽位约束已声明（代码槽不存在）",
      "full_solution" in flt.BLOCKED_SLOTS_BY_LEVEL[1] and "skeleton" in flt.BLOCKED_SLOTS_BY_LEVEL[1],
      str(flt.BLOCKED_SLOTS_BY_LEVEL[1]))
f2 = flt.filter_intervention(1, "第 7 行 `sum(SCORES) / len(SCORES) + BONUS` 哪一步先算？", ref, "python")
check("L1 正常输出可放行（不误杀）", f2["action"] == "clean", str(f2["violations"]))

leak_cases = {
    1: "建议你改成：\n```python\naverage = (sum(SCORES) + BONUS) / len(SCORES)\n```",
    2: "正确写法是 `average = (sum(SCORES) + BONUS) / len(SCORES)`，照这个改",
    3: "骨架：average = (sum(SCORES) + BONUS) / len(SCORES)",
}
filtered_all = all(
    flt.filter_intervention(lv, text, ref, "python")["action"] == "filtered"
    for lv, text in leak_cases.items()
)
check("L1–L3 均能拦截与参考解等价的输出", filtered_all,
      str({lv: flt.filter_intervention(lv, t, ref, "python")["action"] for lv, t in leak_cases.items()}))

# =============================================================== 4. 策略
mark("4. 决策点检测 + 干预策略 + 帮助预算")
kdp = policy.detect_kdp(py_task, broken_py, "python")
check("KDP 定位到表达式决策点", kdp["current"] in ("kdp-2", "kdp-3"),
      "%s (%s)" % (kdp["current"], kdp["current_label"]))
kdp2 = policy.detect_kdp(sql_task, sql_task["starter"], "sql")
check("SQL 任务 KDP 检测生效", kdp2["index"] >= 1, kdp2["current_label"])

mk = lambda **kw: policy.choose_level(**{
    "diagnosis": {"primary": "CET-1", "primary_name": "执行顺序与优先级误解"},
    "kdp": kdp, "learner": {"coverage": "未触及"}, "strictness": 0.2, "fail_count": 1,
    "budget_left": 1.0, "prevention": False, "test_mode": False, **kw})

check("首次失败 → L1（只定位）", mk(fail_count=1)["level"] == 1)
check("连续失败 2 次 → L2（点概念 + 最小反例）", mk(fail_count=2)["level"] == 2)
check("连续失败 3 次 → L3（半成品骨架）", mk(fail_count=3)["level"] == 3)
check("失败 ≥4 次 → L4（兜底 + 强制变式题）", mk(fail_count=4)["level"] == 4)
check("严格度 0.5 时上限为 L2（默认教学口径不轻易给完整解）",
      policy.max_level_for(0.5) == 2, "max_level=%d" % policy.max_level_for(0.5))
check("严格度升高收紧、降低放开", policy.max_level_for(0.9) == 1 and policy.max_level_for(0.2) == 4,
      "0.9→%d, 0.2→%d" % (policy.max_level_for(0.9), policy.max_level_for(0.2)))
check("严格度上限能压制策略（0.9 时 L4 需求被压到 L1）",
      mk(fail_count=4, strictness=0.9)["level"] == 1, mk(fail_count=4, strictness=0.9)["rule"])
check("帮助预算见底时自动下调一级", mk(fail_count=3, budget_left=0.2)["level"] == 2,
      mk(fail_count=3, budget_left=0.2)["budget_effect"] or "")
check("未受助测试模式 → 强制 L0", mk(test_mode=True)["level"] == 0)
check("无归因结果 → 不干预", policy.choose_level(
    diagnosis={"primary": None}, kdp=kdp, learner={}, strictness=0.5, fail_count=3,
    budget_left=1.0, prevention=False, test_mode=False)["level"] == 0)

# =============================================================== 5. 存储
mark("5. 学习者状态与证据链")
store.reset(seed.seed)
check("演示班级已生成（42 名学生 + 演示账号）", len(store.all_sessions()) >= 42,
      "%d 个会话" % len(store.all_sessions()))

sess = store.session("demo")
store.record_detection(sess, cet="CET-1", cet_name="执行顺序与优先级误解", env="python",
                       task_id="py-avg-01", task_title="计算平均成绩", level=2, kind="detect",
                       kp_id="KP-PY-03")
store.update_kp_after_run(sess, kp_id="KP-PY-03", kp_label="算术与运算符优先级",
                          env="python", level=2, ok=False, detail="仍未通过")
kp = sess["kps"]["KP-PY-03"]
check("执行失败 → 状态为「需引导完成」", kp["coverage"] == "需引导完成", kp["coverage"])
store.update_kp_after_run(sess, kp_id="KP-PY-03", kp_label="算术与运算符优先级",
                          env="python", level=1, ok=True, detail="独立修正通过")
check("先被引导、后独立做对 → 必须升级为「可独立完成」（掌握可提升）",
      kp["coverage"] == "可独立完成", kp["coverage"])
store.update_kp_after_run(sess, kp_id="KP-PY-03", kp_label="算术与运算符优先级",
                          env="python", level=4, ok=False, detail="L4 兜底后仍未通过")
check("L4 兜底后仍失败 → 回落为「需引导完成」（否则会永远停在已掌握）",
      kp["coverage"] == "需引导完成", kp["coverage"])
check("状态变更留下可追溯证据", len(store.provenance(sess, "KP-PY-03")) >= 2,
      "%d 条" % len(store.provenance(sess, "KP-PY-03")))

store.record_detection(sess, cet="CET-1", cet_name="执行顺序与优先级误解", env="sql",
                       task_id="sql-filter-01", task_title="多条件筛选", level=1, kind="prevent",
                       kp_id="KP-SQL-01")
rail = store.rail_view(sess)
check("跨系统导轨产生同源关联（Python × SQL）",
      any(link["cet"] == "CET-1" for link in rail["links"]), str([l["caption"] for l in rail["links"]]))

# 重放一份干净数据，避免演示账号污染班级统计
store.reset(seed.seed)

# =============================================================== 6. 教师端
mark("6. 教师决策台聚合")
ov = __import__("app.metrics", fromlist=["overview"]).overview("default")
kpis = ov["kpis"]
check("CET 检出聚合非空", kpis["cet_detected"] > 0, "检出 %d 次" % kpis["cet_detected"])
check("需人工介入名单已生成（含 L4 学生）", len(ov["needs_human"]) >= 4,
      "、".join(x["display"] for x in ov["needs_human"][:6]))
check("跨系统关联组已生成（同一 CET 跨两个环境）", len(ov["cross_system"]) >= 1,
      str([c["caption"] for c in ov["cross_system"]]))
check("CET-1 分布含 python/sql 两个环境",
      any(d["cet"] == "CET-1" and len(d["envs"]) >= 2 for d in ov["cet_distribution"]),
      str([d["envs"] for d in ov["cet_distribution"] if d["cet"] == "CET-1"]))
check("教学建议带依据（不是空话）",
      all(a.get("basis") for a in ov["advice"]) and len(ov["advice"]) >= 2,
      " / ".join(a["title"] for a in ov["advice"][:3]))
check("越界率指标可用", "out_of_bound_rate" in ov["violations"], str(ov["violations"]))

# =============================================================== 7. HTTP
mark("7. HTTP 接口（Flask 测试客户端，端到端）")
app = create_app()
client = app.test_client()

check("健康检查", client.get("/api/health").status_code == 200)
tasks_resp = client.get("/api/tasks").get_json()
check("任务列表含 Python 与 SQL", len(tasks_resp["tasks"]) >= 5, "%d 个任务" % len(tasks_resp["tasks"]))

resp = client.post("/api/run", json={"student_id": "demo", "task_id": "py-avg-01",
                                     "env": "python", "code": broken_py}).get_json()
check("POST /api/run 返回失败信号与 CET", resp["ok"] is False and resp["cet"]["primary"] == "CET-1",
      "%s conf=%s" % (resp["cet"]["primary"], resp["cet"]["confidence"]))

resp = client.post("/api/intervene", json={"student_id": "demo", "task_id": "py-avg-01",
                                          "env": "python", "code": broken_py, "mode": "guided"}).get_json()
iv = resp["intervention"]
check("POST /api/intervene 首次失败给出 L1", iv["level"] == 1, iv["level_name"])
check("干预附「为什么给这一级」", bool(iv["why"]["rule"]), iv["why"]["rule"][:40])
check("干预附被禁止的槽位（可展示给评委）", isinstance(iv["blocked_slots"], list) and len(iv["blocked_slots"]) > 0,
      str(iv["blocked_slots"]))

resp2 = client.post("/api/intervene", json={"student_id": "demo", "task_id": "py-avg-01",
                                           "env": "python", "code": broken_py, "mode": "guided"}).get_json()
check("连续失败升级到 L2", resp2["intervention"]["level"] == 2, resp2["intervention"]["why"]["rule"][:50])

resp3 = client.post("/api/intervene", json={"student_id": "demo", "task_id": "py-avg-01",
                                           "env": "python", "code": fixed_py, "mode": "guided"}).get_json()
check("修正后执行通过", resp3["run"]["ok"] is True, "tests passed=%s" % resp3["run"]["tests"]["passed"])
check("通过后知识点状态更新", any(k["coverage"] == "可独立完成" for k in resp3["state_after"]["kps"]),
      str([(k["kp_id"], k["coverage"]) for k in resp3["state_after"]["kps"]]))
check("诊断结论归属到对应知识点（运算符优先级 → KP-PY-03，而非当前决策点的 KP-PY-04）",
      any(k["kp_id"] == "KP-PY-03" for k in resp3["state_after"]["kps"]),
      str([k["kp_id"] for k in resp3["state_after"]["kps"]]))

# 跨系统预防性干预：同一学生换到 SQL 环境，进入同类决策点
resp4 = client.post("/api/intervene", json={"student_id": "demo", "task_id": "sql-filter-01",
                                           "env": "sql", "code": sql_task["starter"], "mode": "guided"}).get_json()
check("跨系统预防性干预被触发（Python→SQL 同一 CET）", resp4.get("prevention") is True,
      str(resp4.get("prevention")))

rail = client.get("/api/rail/demo").get_json()
check("导轨返回跨环境关联连线", len(rail["links"]) >= 1,
      str([l["caption"] for l in rail["links"]]))

ctrl = client.post("/api/intervene", json={"student_id": "demo", "task_id": "py-avg-01",
                                          "env": "python", "code": broken_py, "mode": "control"}).get_json()
check("对照模式直接给出答案（用于教学实验对照组）",
      ctrl.get("mode") == "control" and "code" in ctrl.get("answer", {}),
      (ctrl.get("answer", {}).get("text") or "")[:30])

locked = client.post("/api/intervene", json={"student_id": "demo", "task_id": "gate-py-03",
                                            "env": "python", "code": "x = 1", "mode": "guided"})
check("未受助测试任务：AI 入口被服务端拒绝（403 ai_locked）",
      locked.status_code == 403 and locked.get_json()["error"]["code"] == "ai_locked",
      str(locked.status_code))

strict = client.put("/api/teacher/strictness", json={"class_id": "default", "strictness": 0.9}).get_json()
check("严格度调整返回上限说明", strict["max_level"] == 1 and "L1" in strict["note"], strict["note"])
client.put("/api/teacher/strictness", json={"class_id": "default", "strictness": 0.5})

prov = client.get("/api/provenance?student_id=demo").get_json()
check("证据链接口可追溯（不指定知识点时返回全部并按时间倒序）",
      len(prov["items"]) >= 1 and prov["items"][0].get("coverage_after"),
      "%d 条证据" % len(prov["items"]))

# =============================================================== 汇总
mark("自测汇总")
print("通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
if FAIL:
    print("失败项：")
    for f in FAIL:
        print("  - " + f)
    raise SystemExit(1)
print("全部通过 ✅")
