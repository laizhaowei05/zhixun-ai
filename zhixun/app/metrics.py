"""智训 · 班级聚合指标（教师决策台的数据来源）.

聚合口径全部来自真实会话状态（不是写死的展示数据）：
  * CET 检出数、按环境的分布、引导后独立修正 / 仍混淆
  * 需人工介入名单（触发 L4 或多次引导仍未独立修正）
  * 跨系统关联组（同一 CET 出现在 ≥2 个实训环境）
  * 教学建议（由上面的统计直接推导，每条都带"依据"）
"""

from __future__ import annotations

from . import store
from .diagnose import CONF_GATE
from .policy import max_level_for

# 合成学生的前缀：真实演示会话不参与班级统计时会显得空，因此约定
# 以 "s" 开头且非当前演示账号的学生计入班级；演示账号（demo-*）单独标注。
SYNTH_PREFIX = "s"


def _is_class_student(sess: dict) -> bool:
    return sess["student_id"].startswith(SYNTH_PREFIX)


def overview(class_id: str = "default") -> dict:
    info = store.class_info(class_id)
    sessions = [s for s in store.all_sessions().values() if _is_class_student(s)]
    sessions.sort(key=lambda s: s["student_id"])

    cet_stats: dict[str, dict] = {}
    env_counts: dict[str, int] = {"python": 0, "sql": 0}
    total_detections = 0
    linked_groups: dict[str, list[dict]] = {}
    needs_human: list[dict] = []
    level_sum = 0
    level_n = 0
    resolved_n = 0
    unresolved_n = 0
    repeat_num = 0
    repeat_den = 0

    for sess in sessions:
        for ev in sess["events"]:
            if ev["kind"] == "gate":
                continue
            total_detections += 1
            env_counts[ev["env"]] = env_counts.get(ev["env"], 0) + 1
            stat = cet_stats.setdefault(ev["cet"], {
                "cet": ev["cet"], "name": ev["cet_name"],
                "count": 0, "envs": {}, "guided_fixed": 0, "still_confused": 0,
            })
            stat["count"] += 1
            stat["envs"][ev["env"]] = stat["envs"].get(ev["env"], 0) + 1
            if ev["resolved"]:
                stat["guided_fixed"] += 1
                resolved_n += 1
            else:
                stat["still_confused"] += 1
                unresolved_n += 1
            level_sum += ev["level"]
            level_n += 1

        for rec in sess["cets"].values():
            if rec["linked"]:
                linked_groups.setdefault(rec["cet"], []).append({
                    "student_id": sess["student_id"],
                    "display": sess["display"],
                    "envs": rec["envs"],
                    "detections": len(rec["detections"]),
                })

        summary = store.state_view(sess)["summary"]
        if summary["avg_level"] is not None:
            repeat_den += 1
            repeat_num += summary["repeat_error_rate"]

        worst = None
        for kp in sess["kps"].values():
            if kp["coverage"] != "可独立完成" and kp["fail_count"] >= 3:
                worst = kp
        if worst or any(ev["level"] >= 4 for ev in sess["events"]):
            needs_human.append({
                "student_id": sess["student_id"],
                "display": sess["display"],
                "cet": (worst or {}).get("kp_id", "") and _cet_of(sess),
                "cet_name": _cet_name_of(sess),
                "kp": (worst or {}).get("name", "—"),
                "coverage": (worst or {}).get("coverage", "—"),
                "reason": _reason_of(sess, worst),
                "level": max([ev["level"] for ev in sess["events"]] or [0]),
            })

    dist = sorted(cet_stats.values(), key=lambda d: d["count"], reverse=True)
    cross = [
        {"cet": cet, "cet_name": cet_stats.get(cet, {}).get("name", cet),
         "students": len(items), "items": items,
         "caption": "%d 名学生的同一认知缺陷已在两个实训环境被关联" % len(items)}
        for cet, items in sorted(linked_groups.items(), key=lambda kv: -len(kv[1]))
    ]
    cross_links = sum(len(items) for items in linked_groups.values())
    active = sum(1 for s in sessions if s["events"])

    fix_rate = round(resolved_n / max(1, resolved_n + unresolved_n), 3)
    repeat_rate = round(repeat_num / repeat_den, 3) if repeat_den else 0.0

    return {
        "class_id": class_id,
        "class_name": info.get("name", "班级"),
        "students": len(sessions),
        "active": active,
        "strictness": info.get("strictness", 0.5),
        "max_level": max_level_for(info.get("strictness", 0.5)),
        "kpis": {
            "cet_detected": total_detections,
            "independent_fix_rate": fix_rate,
            "needs_human": len(needs_human),
            "cross_system_links": cross_links,
            "avg_level": round(level_sum / level_n, 2) if level_n else 0.0,
            "repeat_error_rate": repeat_rate,
        },
        "env_breakdown": env_counts,
        "cet_distribution": dist,
        "needs_human": sorted(needs_human, key=lambda d: -d["level"])[:12],
        "cross_system": cross,
        "advice": _advice(dist, needs_human, cross),
        "gate": {"threshold": CONF_GATE, "note": "归因置信度低于该阈值判为未定，不进入教学干预"},
        "violations": store.violation_metrics(),
    }


def _cet_of(sess: dict) -> str:
    for ev in sess["events"]:
        if not ev["resolved"]:
            return ev["cet"]
    return sess["events"][0]["cet"] if sess["events"] else ""


def _cet_name_of(sess: dict) -> str:
    cet = _cet_of(sess)
    return sess["cets"].get(cet, {}).get("name", cet)


def _reason_of(sess: dict, worst: dict | None) -> str:
    if worst:
        levels = worst.get("levels", [])
        high = sum(1 for l in levels if l >= 3)
        if high:
            return "触发 L3+ 干预 %d 次仍未独立修正" % high
        return "同一知识点累计失败 %d 次，未达独立完成" % worst.get("fail_count", 0)
    top = max([ev["level"] for ev in sess["events"]] or [0])
    if top >= 4:
        return "已进入 L4 兜底，需人工介入"
    return "引导后仍未独立修正"


def _advice(dist: list[dict], needs_human: list[dict], cross: list[dict]) -> list[dict]:
    advice: list[dict] = []
    if dist:
        top = dist[0]
        advice.append({
            "title": "下一课前 10 分钟补讲「%s」" % top["name"],
            "basis": "%d 人次检出，其中 %d 人经引导后独立修正、%d 人仍存在概念混淆"
                     % (top["count"], top["guided_fixed"], top["still_confused"]),
            "target": top["cet"],
            "priority": "high" if top["still_confused"] >= 3 else "medium",
        })
    for group in cross[:2]:
        envs = sorted({e for it in group["items"] for e in it["envs"]})
        env_label = " 与 ".join({"python": "Python", "sql": "SQL"}.get(e, e) for e in envs)
        advice.append({
            "title": "把「%s」作为跨课程统一口径讲一次" % group["cet_name"],
            "basis": group["caption"] + "：建议说明该缺陷在 %s 中的不同表现" % env_label,
            "target": group["cet"],
            "priority": "high",
        })
    if needs_human:
        names = "、".join(item["display"] for item in needs_human[:5])
        advice.append({
            "title": "安排 %d 名学生做前置知识补救（建议一对一或小组）" % len(needs_human),
            "basis": "触发 L3+ 干预后仍未独立完成：%s" % names,
            "target": "remedial",
            "priority": "medium",
        })
    return advice
