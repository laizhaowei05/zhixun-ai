"""智训 · 演示脚本（命令行版）.

用途：一键跑通"跨系统同源"的完整故事链，用于答辩前验证与录像前的彩排。
它做的事情，就是明早你在网页上手动演示的那条路径：

  ① Python 实训：学生用错运算顺序 → L1 定位 → L2 归因 → 学生自行修正 → 通过
  ② 换到 SQL 实训：系统**因为他已经暴露过这个洞**，在决策点提前预防性干预
  ③ 教师端：本班共性认知错误分布 + 需人工介入名单 + 跨系统关联
  ④ 未受助迁移测试：AI 入口被服务端拒绝（403 ai_locked）

用法：
    python demo_tour.py                       # 默认 http://127.0.0.1:8777
    python demo_tour.py --base http://127.0.0.1:9000
    python demo_tour.py --save demo_log.txt   # 同时把全过程写入文件
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

STUDENT = "demo"


def call(base: str, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    url = base.rstrip("/") + path
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


LOG: list[str] = []


def say(text: str = "") -> None:
    print(text)
    LOG.append(text)


def rule(title: str) -> None:
    say("")
    say("=" * 74)
    say(title)
    say("=" * 74)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8777")
    ap.add_argument("--save", default=None)
    args = ap.parse_args()
    base = args.base

    status, health = call(base, "GET", "/api/health")
    if status != 200:
        say("服务不可用：%s" % health)
        return 2
    say("已连接「%s」 %s（任务 %d 个，学生 %d 名）"
        % (health["app"], health["version"], health["tasks"], health["students"]))

    # 重置演示数据，保证每次彩排的轨迹一致
    call(base, "POST", "/api/admin/reset", {})

    # ---------------------------------------------------------------- ① Python
    rule("① Python 实训 ·《计算班级平均成绩》—— 学生的错误写法")
    _, task = call(base, "GET", "/api/tasks/py-avg-01")
    code = task["starter"]
    say("任务：%s" % task["title"])
    say("学生当前代码：")
    for i, line in enumerate(code.splitlines(), 1):
        say("  %2d | %s" % (i, line))

    status, first = call(base, "POST", "/api/intervene",
                         {"student_id": STUDENT, "task_id": "py-avg-01", "env": "python",
                          "code": code, "mode": "guided"})
    iv = first["intervention"]
    sig = first["run"]["signals"]
    cet = first["run"]["cet"]
    say("")
    say("运行结果：%s（%s / %d 项断言未通过，耗时 %d ms）"
        % ("失败" if not first["run"]["ok"] else "通过",
           first["run"]["tests"]["failed"], first["run"]["tests"]["total"],
           first["run"]["duration_ms"]))
    if sig.get("evidence_span"):
        say("定位：第 %s 行  `%s`" % (sig["evidence_span"].get("line_start"),
                                     sig["evidence_span"].get("snippet")))
    say("可验证静态特征：%s" % "、".join(sig.get("static_hints") or []))
    say("认知归因：%s（%s，置信度 %.2f，来源：%s）"
        % (cet["primary"], cet.get("primary_name"), cet["confidence"],
           "、".join(cet.get("sources") or [])))
    say("")
    say("干预 L%d「%s」→ %s" % (iv["level"], iv["level_name"], iv["kdp_label"]))
    say("AI 说：")
    for line in iv["text"].splitlines():
        say("    " + line)
    say("为什么给这一级：%s" % iv["why"]["rule"])
    say("本级被禁止的输出槽位：%s" % "、".join(iv["blocked_slots"]))

    rule("① 续 · 学生再次提交（仍是错的）→ 干预升级到 L2")
    status, second = call(base, "POST", "/api/intervene",
                          {"student_id": STUDENT, "task_id": "py-avg-01", "env": "python",
                           "code": code, "mode": "guided"})
    iv2 = second["intervention"]
    say("干预 L%d「%s」" % (iv2["level"], iv2["level_name"]))
    for line in iv2["text"].splitlines():
        say("    " + line)
    say("为什么给这一级：%s" % iv2["why"]["rule"])

    rule("① 续 · 学生自己动手改对（AI 只给到 L2，从未给出可运行答案）")
    fixed = task["starter"].replace(
        "average = sum(SCORES) / len(SCORES) + BONUS",
        "average = (sum(SCORES) + BONUS) / len(SCORES)",
    ).replace("    # TODO: 把上面的算法写进这里（单元测试会逐项调用它）\n    pass",
              "    return (sum(scores) + bonus) / len(scores)")
    say("学生提交的修正：")
    for line in fixed.splitlines():
        say("  " + line)
    status, third = call(base, "POST", "/api/intervene",
                         {"student_id": STUDENT, "task_id": "py-avg-01", "env": "python",
                          "code": fixed, "mode": "guided"})
    say("")
    say("运行结果：%s（%d / %d 项断言通过）"
        % ("通过" if third["run"]["ok"] else "失败",
           third["run"]["tests"]["passed"], third["run"]["tests"]["total"]))
    for kp in third["state_after"]["kps"]:
        say("状态更新：%s（%s）覆盖度=%s 依赖度=%s"
            % (kp["kp_id"], kp["name"], kp["coverage"], kp["dependency"]))

    # ------------------------------------------------------------------- ② SQL
    rule("② 换到 SQL 实训 ·《筛选需要优先处理的订单》—— 跨系统预防性干预")
    _, sql_task = call(base, "GET", "/api/tasks/sql-filter-01")
    say("任务：%s" % sql_task["title"])
    say("学生代码：")
    for line in sql_task["starter"].splitlines():
        say("  " + line)
    status, sql_resp = call(base, "POST", "/api/intervene",
                            {"student_id": STUDENT, "task_id": "sql-filter-01", "env": "sql",
                             "code": sql_task["starter"], "mode": "guided"})
    if status == 200:
        iv3 = sql_resp["intervention"]
        say("")
        say("认知归因：%s（%s）" % (sql_resp["run"]["cet"]["primary"],
                                  sql_resp["run"]["cet"].get("primary_name")))
        say("★ 是否预防性干预：%s" % ("是" if sql_resp.get("prevention") else "否"))
        say("干预 L%d「%s」" % (iv3["level"], iv3["level_name"]))
        for line in iv3["text"].splitlines():
            say("    " + line)
        say("为什么给这一级：%s" % iv3["why"]["rule"])
        if iv3.get("violations"):
            say("越界过滤记录：%s" % json.dumps(iv3["violations"], ensure_ascii=False))
    else:
        say("调用失败：%s" % sql_resp)

    # ------------------------------------------------------------------ ③ 导轨
    rule("③ 跨系统导轨 · 同一个洞在两个实训环境里被关联")
    _, rail = call(base, "GET", "/api/rail/%s" % STUDENT)
    for ev in rail["events"]:
        say("  [%s] %s · %s · L%d · %s · %s"
            % (ev["env"].upper(), ev["at"], ev["task_title"], ev["level"],
               ev["cet_name"], "已独立修正" if ev["resolved"] else "待修正"))
    for link in rail["links"]:
        say("  → 关联：%s（%s）" % (link["caption"], "、".join(link["event_ids"])))

    # ------------------------------------------------------------ ④ 迁移测试
    rule("④ 未受助迁移测试 · AI 入口必须在服务端被拒绝（学生绕不过去）")
    status, locked = call(base, "POST", "/api/intervene",
                          {"student_id": STUDENT, "task_id": "gate-py-03", "env": "python",
                           "code": "x = 1", "mode": "guided"})
    say("HTTP %d · %s" % (status, locked.get("error", {}).get("message")))
    status, ok_run = call(base, "POST", "/api/run",
                          {"student_id": STUDENT, "task_id": "gate-py-03", "env": "python",
                           "code": "def solve(price, shipping, count):\n    return (price * 0.8 + shipping) / count\n"})
    say("但学生仍可自行提交作答：运行结果 = %s（可验证，不依赖 AI）"
        % ("通过" if ok_run["ok"] else "失败"))

    # ---------------------------------------------------------------- ⑤ 教师端
    rule("⑤ 教师决策台 · 本班共性认知错误与需人工介入名单")
    _, ov = call(base, "GET", "/api/teacher/overview?class_id=default")
    k = ov["kpis"]
    say("班级：%s（%d 人，%d 人已有实训记录）" % (ov["class_name"], ov["students"], ov["active"]))
    say("CET 检出 %d 次 | 独立修正率 %.0f%% | 需人工介入 %d 人 | 跨系统关联 %d 次 | 平均干预等级 %.1f"
        % (k["cet_detected"], k["independent_fix_rate"] * 100, k["needs_human"],
           k["cross_system_links"], k["avg_level"]))
    say("")
    say("认知错误分布（跨系统累计的是上层类型）：")
    for d in ov["cet_distribution"]:
        envs = "、".join("%s:%d" % (e.upper(), n) for e, n in d["envs"].items())
        say("  %-6s %-14s %2d 人次（%s）｜引导后独立修正 %d，仍混淆 %d"
            % (d["cet"], d["name"], d["count"], envs, d["guided_fixed"], d["still_confused"]))
    say("")
    say("需人工介入：")
    for item in ov["needs_human"][:6]:
        say("  %s · %s · %s｜%s" % (item["display"], item["cet_name"], item["kp"], item["reason"]))
    say("")
    say("教学建议（每条都带依据）：")
    for a in ov["advice"]:
        say("  [%s] %s\n        依据：%s" % (a["priority"], a["title"], a["basis"]))
    say("")
    say("越界过滤指标：%s" % json.dumps(ov["violations"], ensure_ascii=False))

    # ------------------------------------------------------------------ ⑥ 严格度
    rule("⑥ 严格度调控 · 让评委看到「干预强度是策略参数」")
    for value in (0.2, 0.6, 0.9):
        _, st = call(base, "PUT", "/api/teacher/strictness",
                     {"class_id": "default", "strictness": value})
        say("严格度 %.1f → 干预上限 L%d：%s" % (st["strictness"], st["max_level"], st["note"]))
    call(base, "PUT", "/api/teacher/strictness", {"class_id": "default", "strictness": 0.3})
    say("（已恢复到演示用默认值 0.3）")

    rule("演示结束")
    say("网页入口： 学生工作台 /student.html   教师决策台 /teacher.html")
    say("建议现场顺序：学生工作台走 ①② → 切教师决策台看 ⑤ → 拉严格度看 ⑥ → 用未受助测试收尾 ④")

    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            fh.write("\n".join(LOG))
        print("\n[已保存] %s" % args.save)
    return 0


if __name__ == "__main__":
    sys.exit(main())
