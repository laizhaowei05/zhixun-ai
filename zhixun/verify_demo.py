"""面向演示的接口验收脚本：把明早要演示的每个动作都打一遍，逐项报成功/失败.

用法：python verify_demo.py [--base http://127.0.0.1:8777]
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

PASS: list[str] = []
FAIL: list[str] = []


def call(base: str, method: str, path: str, payload: dict | None = None):
    url = base.rstrip("/") + path
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except json.JSONDecodeError:
            return exc.code, {}
    except urllib.error.URLError as exc:
        return 0, {"error": {"message": str(exc)}}


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print("%s %s%s" % ("[OK]  " if cond else "[FAIL]", name, ("  → " + detail) if detail else ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8777")
    args = ap.parse_args()
    base = args.base

    print("=" * 72)
    print("「智训」演示接口验收 · %s" % base)
    print("=" * 72)

    st, health = call(base, "GET", "/api/health")
    if st != 200:
        print("服务未启动：%s" % health)
        print("\n请先运行：  cd zhixun ; python serve.py --reset")
        return 2
    check("服务健康检查", health.get("ok") is True,
          "%s %s｜任务 %s 个｜学生 %s 名" % (health.get("app"), health.get("version"),
                                            health.get("tasks"), health.get("students")))

    st, _ = call(base, "POST", "/api/admin/reset", {})
    check("演示数据重置", st == 200, "已重置为初始状态")

    # ---------------------------------------------------------------- 页面
    for path, label in [("/", "入口页"), ("/student.html", "学生工作台"),
                        ("/teacher.html", "教师决策台"),
                        ("/css/base.css", "基础样式"), ("/css/components.css", "组件样式"),
                        ("/js/api.js", "接口封装"), ("/js/ui.js", "通用 UI"),
                        ("/js/editor.js", "编辑器"), ("/js/student.js", "学生页逻辑"),
                        ("/js/teacher.js", "教师页逻辑")]:
        try:
            with urllib.request.urlopen(base + path, timeout=20) as resp:
                body = resp.read()
                check("页面/资源 %s（%s）" % (path, label), resp.status == 200 and len(body) > 200,
                      "%d 字节" % len(body))
        except Exception as exc:
            check("页面/资源 %s（%s）" % (path, label), False, str(exc)[:60])

    # ---------------------------------------------------------------- 任务
    st, tasks = call(base, "GET", "/api/tasks")
    check("任务列表", st == 200 and len(tasks.get("tasks", [])) >= 7,
          "%d 个任务" % len(tasks.get("tasks", [])))
    envs = {t["env"] for t in tasks.get("tasks", [])}
    check("任务覆盖 Python 与 SQL 双环境", {"python", "sql"} <= envs, str(sorted(envs)))
    st, task = call(base, "GET", "/api/tasks/py-avg-01")
    check("任务详情（含 starter 与决策点）",
          st == 200 and bool(task.get("starter")) and len(task.get("kdps", [])) > 0,
          "%s｜%d 个决策点" % (task.get("title"), len(task.get("kdps", []))))
    starter = task["starter"]

    # ------------------------------------------------- ① Python 三级干预
    st, r1 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "py-avg-01", "env": "python",
                   "code": starter, "mode": "guided"})
    check("① 学生提交错误代码 → 执行失败并定位",
          st == 200 and not r1["run"]["ok"] and bool(r1["run"]["signals"].get("evidence_span")),
          "第 %s 行：%s" % (r1["run"]["signals"]["evidence_span"].get("line_start"),
                            r1["run"]["signals"]["evidence_span"].get("snippet")))
    check("① 归因到 CET-1（执行顺序与优先级误解）",
          r1["run"]["cet"]["primary"] == "CET-1",
          "%s｜置信度 %s｜来源 %s" % (r1["run"]["cet"]["primary_name"],
                                     r1["run"]["cet"]["confidence"],
                                     "、".join(r1["run"]["cet"].get("sources", []))))
    check("① 首次失败只给 L1 定位（不点概念、不给代码）",
          r1["intervention"]["level"] == 1
          and "concept_name" in r1["intervention"]["blocked_slots"]
          and "full_solution" in r1["intervention"]["blocked_slots"],
          r1["intervention"]["why"]["rule"])

    st, r2 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "py-avg-01", "env": "python",
                   "code": starter, "mode": "guided"})
    check("② 再次失败 → 升到 L2 归因（点概念 + 最小反例）",
          r2["intervention"]["level"] == 2 and "2 + 3 * 4" in r2["intervention"]["text"],
          r2["intervention"]["why"]["rule"])

    st, r3 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "py-avg-01", "env": "python",
                   "code": "def solve(scores, bonus):\n    return (sum(scores) + bonus) / len(scores)\n",
                   "mode": "guided"})
    check("③ 学生自行改正 → 单元测试全过", r3["run"]["ok"] is True,
          "%d/%d 项断言通过" % (r3["run"]["tests"]["passed"], r3["run"]["tests"]["total"]))
    kp3 = [k for k in r3["state_after"]["kps"] if k["kp_id"] == "KP-PY-03"]
    check("③ 状态更新为「可独立完成」（未使用 L3+ 干预）",
          bool(kp3) and kp3[0]["coverage"] == "可独立完成",
          "%s → %s" % (kp3[0]["name"] if kp3 else "-", kp3[0]["coverage"] if kp3 else "-"))

    # ------------------------------------------------------ ④ 跨系统预防
    st, sql_task = call(base, "GET", "/api/tasks/sql-filter-01")
    st, r4 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "sql-filter-01", "env": "sql",
                   "code": sql_task["starter"], "mode": "guided"})
    check("④ 换到 SQL 环境 → 触发跨系统预防性干预",
          r4.get("prevention") is True and r4["run"]["cet"]["primary"] == "CET-1",
          r4["intervention"]["why"]["rule"][:56])

    st, rail = call(base, "GET", "/api/rail/demo")
    check("④ 跨系统导轨把两次检出关联起来",
          st == 200 and len(rail.get("links", [])) >= 1,
          (rail["links"][0]["caption"] if rail.get("links") else "无关联"))

    # ------------------------------------------------------ ⑤ 过滤与审计
    st, prov = call(base, "GET", "/api/provenance?student_id=demo")
    check("⑤ 状态可追溯（证据链）", st == 200 and len(prov.get("items", [])) >= 1,
          "%d 条证据，最新一条：%s" % (len(prov.get("items", [])),
                                      (prov["items"][0]["detail"][:40] if prov.get("items") else "-")))

    st, r5 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "gate-py-03", "env": "python",
                   "code": "x = 1", "mode": "guided"})
    check("⑤ 未受助迁移测试：AI 入口被服务端拒绝（403 ai_locked）",
          st == 403 and r5.get("error", {}).get("code") == "ai_locked",
          r5.get("error", {}).get("message", ""))

    st, r6 = call(base, "POST", "/api/intervene",
                  {"student_id": "demo", "task_id": "py-avg-01", "env": "python",
                   "code": starter, "mode": "control"})
    check("⑤ 对照模式可直接给答案，但同样留完整日志",
          r6.get("mode") == "control" and "code" in r6.get("answer", {})
          and r6.get("state_after") is not None,
          r6.get("note", "")[:40])
    call(base, "POST", "/api/experiment/mode", {"student_id": "demo", "mode": "guided"})

    # ------------------------------------------------------------ ⑥ 教师端
    st, ov = call(base, "GET", "/api/teacher/overview?class_id=default")
    k = ov.get("kpis", {})
    check("⑥ 教师端聚合（班级规模与 CET 检出）",
          st == 200 and k.get("cet_detected", 0) > 0,
          "%d 人｜CET 检出 %d 次｜独立修正率 %.0f%%" % (ov.get("students", 0), k.get("cet_detected", 0),
                                                    k.get("independent_fix_rate", 0) * 100))
    cet1 = next((d for d in ov.get("cet_distribution", []) if d["cet"] == "CET-1"), None)
    check("⑥ CET-1 同时来自 Python 与 SQL（跨系统累计的关键证据）",
          bool(cet1) and len(cet1.get("envs", {})) >= 2,
          str(cet1.get("envs") if cet1 else "-"))
    check("⑥ 需人工介入名单", len(ov.get("needs_human", [])) >= 4,
          "、".join(x["display"] for x in ov.get("needs_human", [])[:6]))
    check("⑥ 教学建议均带依据（不是空话）",
          bool(ov.get("advice")) and all(a.get("basis") for a in ov["advice"]),
          ov["advice"][0]["title"] if ov.get("advice") else "-")
    check("⑥ 越界过滤指标可查（不给答案的可量化保证）",
          "out_of_bound_rate" in ov.get("violations", {}),
          json.dumps(ov.get("violations", {}), ensure_ascii=False))

    st, cls = call(base, "GET", "/api/teacher/classes")
    check("⑥ 班级列表接口", st == 200 and len(cls.get("classes", [])) >= 1,
          cls["classes"][0]["name"][:24] if cls.get("classes") else "-")

    # ------------------------------------------------------------ ⑦ 严格度
    levels = {}
    for value, expect in ((0.2, 4), (0.6, 2), (0.9, 1)):
        st, s = call(base, "PUT", "/api/teacher/strictness",
                     {"class_id": "default", "strictness": value})
        levels[value] = s.get("max_level")
        check("⑦ 严格度 %.1f → 干预上限 L%s" % (value, expect),
              st == 200 and s.get("max_level") == expect, s.get("note", ""))
    call(base, "PUT", "/api/teacher/strictness", {"class_id": "default", "strictness": 0.3})

    st, state = call(base, "GET", "/api/state/demo")
    check("⑦ 学生端可读到 max_level 与 budget_left（阶梯锁定与预算条的数据来源）",
          st == 200 and "max_level" in state and "budget_left" in state,
          "max_level=L%s｜budget=%.2f" % (state.get("max_level"), state.get("budget_left", 0)))

    print()
    print("=" * 72)
    print("通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
    print("=" * 72)
    if FAIL:
        for f in FAIL:
            print(" - " + f)
        return 1
    print("全部通过 —— 可以直接演示。")
    print()
    print("学生工作台  %s/student.html" % base)
    print("教师决策台  %s/teacher.html" % base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
