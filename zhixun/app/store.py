"""智训 · 学习者状态与证据存储（可审计、可追溯）.

设计原则（对应计划书 2.3）：
  * 掌握度**不用百分比伪精度**，用三态：未触及 / 需引导完成 / 可独立完成；
  * 每一条状态变更都能追溯到具体的执行证据（evidence），前端可点开查看；
  * 只承认执行信号：未使用 L3+ 干预且测试通过，才能升级为"可独立完成"。
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SESSIONS_FILE = os.path.join(DATA_DIR, "sessions.json")
VIOLATIONS_FILE = os.path.join(DATA_DIR, "violations.json")
CLASS_FILE = os.path.join(DATA_DIR, "class.json")

_LOCK = threading.RLock()
_STATE: dict = {"sessions": {}, "violations": [], "class": {}}

COVERAGE_STATES = ["未触及", "需引导完成", "可独立完成"]


# ------------------------------------------------------------------ 持久化
def _read(path: str, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write(path: str, payload) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load() -> None:
    with _LOCK:
        _STATE["sessions"] = _read(SESSIONS_FILE, {})
        _STATE["violations"] = _read(VIOLATIONS_FILE, [])
        _STATE["class"] = _read(CLASS_FILE, {})


def save() -> None:
    with _LOCK:
        _write(SESSIONS_FILE, _STATE["sessions"])
        _write(VIOLATIONS_FILE, _STATE["violations"])
        _write(CLASS_FILE, _STATE["class"])


def reset(seed_fn=None) -> None:
    with _LOCK:
        _STATE["sessions"] = {}
        _STATE["violations"] = []
        _STATE["class"] = {}
        if seed_fn:
            seed_fn(_STATE)
        save()


# ------------------------------------------------------------------ 会话
def _blank_session(student_id: str, display: str | None = None) -> dict:
    return {
        "student_id": student_id,
        "display": display or student_id.upper(),
        "mode": "guided",           # guided | control | test
        "strictness": 0.5,
        "created_at": _now(),
        "kps": {},                  # kp_id -> state
        "cets": {},                 # cet -> cross-system record
        "events": [],               # 导轨数据
        "evidence": [],             # 证据条目
        "task_fails": {},           # "task_id::kp" -> 连续失败次数
        "budget": 1.0,
        "resolved": {},             # task_id -> bool（是否已独立通过）
        "gate": {"pending": [], "results": {}},
        "counters": {"interventions": 0, "runs": 0},
    }


def session(student_id: str, display: str | None = None) -> dict:
    with _LOCK:
        key = student_id.lower()
        if key not in _STATE["sessions"]:
            _STATE["sessions"][key] = _blank_session(student_id, display)
        return _STATE["sessions"][key]


def all_sessions() -> dict:
    return _STATE["sessions"]


def ensure_kp(sess: dict, kp_id: str, kp_label: str = "") -> dict:
    kps = sess["kps"]
    if kp_id not in kps:
        kps[kp_id] = {
            "kp_id": kp_id,
            "name": kp_label or kp_id,
            "env": "",
            "coverage": "未触及",
            "dependency": None,
            "last_level": None,
            "fail_count": 0,
            "evidence_count": 0,
            "levels": [],
        }
    if kp_label:
        kps[kp_id]["name"] = kp_label
    return kps[kp_id]


def ensure_cet(sess: dict, cet: str, cet_name: str) -> dict:
    cets = sess["cets"]
    if cet not in cets:
        cets[cet] = {"cet": cet, "name": cet_name, "envs": [], "detections": [], "linked": False}
    return cets[cet]


def record_detection(
    sess: dict,
    *,
    cet: str,
    cet_name: str,
    env: str,
    task_id: str,
    task_title: str,
    level: int,
    kind: str,
    kp_id: str | None,
    note: str = "",
    confidence: float = 0.0,
) -> dict:
    """记录一次跨系统检出事件（导轨 + 跨系统关联的唯一数据来源）."""
    with _LOCK:
        record = ensure_cet(sess, cet, cet_name)
        at = _now()
        if env not in record["envs"]:
            record["envs"].append(env)
        event = {
            "id": "e%d" % (len(sess["events"]) + 1),
            "env": env,
            "task_id": task_id,
            "task_title": task_title,
            "cet": cet,
            "cet_name": cet_name,
            "kp_id": kp_id,
            "level": level,
            "kind": kind,               # detect | prevent | gate
            "at": at,
            "note": note,
            "confidence": confidence,
            "resolved": False,
        }
        sess["events"].append(event)
        record["detections"].append({
            "env": env, "task_id": task_id, "at": at, "level": level, "kind": kind,
        })
        record["linked"] = len(record["envs"]) > 1
        return event


def resolve_event(sess: dict, event_id: str) -> None:
    with _LOCK:
        for ev in sess["events"]:
            if ev["id"] == event_id:
                ev["resolved"] = True


def record_evidence(
    sess: dict,
    *,
    kp_id: str,
    env: str,
    task_id: str,
    level: int,
    ok: bool,
    detail: str,
    coverage_after: str,
) -> None:
    sess["evidence"].append({
        "id": "v%d" % (len(sess["evidence"]) + 1),
        "kp_id": kp_id,
        "env": env,
        "task_id": task_id,
        "level": level,
        "ok": ok,
        "detail": detail,
        "coverage_after": coverage_after,
        "at": _now(),
    })


def update_kp_after_run(
    sess: dict,
    *,
    kp_id: str,
    kp_label: str,
    env: str,
    level: int,
    ok: bool,
    detail: str,
) -> dict:
    """执行结束后的状态更新（唯一入口，保证"只认执行信号"这条规则不被绕过）."""
    with _LOCK:
        kp = ensure_kp(sess, kp_id, kp_label)
        kp["env"] = env
        kp["fail_count"] = 0 if ok else kp["fail_count"] + 1

        if ok:
            # 只有"未使用 L3+ 干预"的通过才算独立完成。
            # 注意必须支持**升级**：先失败（需引导完成）→ 之后未受助做对 → 可独立完成。
            # 早期版本写成 `elif kp["coverage"] == "未触及"`，把升级路径堵死了，
            # 于是"被引导过就永远不算独立"——那等于否定了干预的价值。
            if level < 3:
                kp["coverage"] = "可独立完成"
            elif kp["coverage"] == "未触及":
                kp["coverage"] = "需引导完成"
        else:
            # 失败意味着"至少需要引导"：两种情况下都要落到「需引导完成」——
            #   ① 第一次就在这个知识点上出错（未触及 → 需引导完成）
            #   ② 已经判过「可独立完成」却又做错（回落；否则画像永远滞后失真）
            # 也要能**回落**：教师端看到的状态必须跟着最近的表现走。
            if kp["coverage"] != "需引导完成":
                kp["coverage"] = "需引导完成"

        kp["levels"].append(level)
        kp["dependency"] = round(sum(kp["levels"]) / len(kp["levels"]), 2)
        kp["last_level"] = level
        kp["evidence_count"] += 1
        sess["budget"] = round(min(1.0, sess["budget"] + (0.12 if ok and level <= 1 else 0.03)), 3)
        record_evidence(
            sess, kp_id=kp_id, env=env, task_id="", level=level, ok=ok,
            detail=detail, coverage_after=kp["coverage"],
        )
        return kp


def bump_fail(sess: dict, key: str) -> int:
    with _LOCK:
        sess["task_fails"][key] = sess["task_fails"].get(key, 0) + 1
        return sess["task_fails"][key]


def get_fail(sess: dict, key: str) -> int:
    return sess["task_fails"].get(key, 0)


def clear_fail(sess: dict, key: str) -> None:
    with _LOCK:
        sess["task_fails"][key] = 0


def spend_budget(sess: dict, level: int, strictness: float) -> float:
    """帮助预算消耗（策略的约束项之一，前端用进度条呈现）."""
    with _LOCK:
        cost = {0: 0.0, 1: 0.04, 2: 0.09, 3: 0.16, 4: 0.28}.get(level, 0.1)
        sess["budget"] = round(max(0.0, sess["budget"] - cost * (1.0 + strictness)), 3)
        return sess["budget"]


# ------------------------------------------------------------------ 查询
def state_view(sess: dict) -> dict:
    kps = []
    for kp in sess["kps"].values():
        kps.append({
            "kp_id": kp["kp_id"],
            "name": kp["name"],
            "env": kp["env"],
            "coverage": kp["coverage"],
            "dependency": kp["dependency"],
            "last_level": kp["last_level"],
            "fail_count": kp["fail_count"],
            "evidence_count": kp["evidence_count"],
        })
    kps.sort(key=lambda x: COVERAGE_STATES.index(x["coverage"]), reverse=True)

    cets = []
    for rec in sess["cets"].values():
        cets.append({
            "cet": rec["cet"],
            "name": rec["name"],
            "envs": rec["envs"],
            "detections": rec["detections"],
            "linked": rec["linked"],
        })

    coverage = {s: 0 for s in COVERAGE_STATES}
    for kp in sess["kps"].values():
        coverage[kp["coverage"]] = coverage.get(kp["coverage"], 0) + 1

    levels = [kp["levels"] for kp in sess["kps"].values()]
    flat = [l for ls in levels for l in ls]
    repeats = _repeat_error_rate(sess)
    return {
        "student_id": sess["student_id"],
        "display": sess["display"],
        "mode": sess["mode"],
        "strictness": sess["strictness"],
        "budget": sess["budget"],
        "kps": kps,
        "cets": cets,
        "summary": {
            "total_kp": len(sess["kps"]),
            "coverage": coverage,
            "independence_index": round(
                (coverage.get("可独立完成", 0) + 0.5 * coverage.get("需引导完成", 0))
                / max(1, len(sess["kps"])), 3),
            "avg_level": round(sum(flat) / len(flat), 2) if flat else None,
            "repeat_error_rate": repeats,
            "interventions": sess["counters"]["interventions"],
            "runs": sess["counters"]["runs"],
        },
    }


def _repeat_error_rate(sess: dict) -> float:
    """同一 CET 在后续任务中重复出现的比例（机制指标之一）."""
    by_cet: dict[str, list[dict]] = {}
    for ev in sess["events"]:
        if ev["kind"] == "gate":
            continue
        by_cet.setdefault(ev["cet"], []).append(ev)
    repeats = 0
    total = 0
    for events in by_cet.values():
        if len(events) < 2:
            continue
        total += 1
        if len(events) > 1 and not events[0]["resolved"]:
            repeats += 1
        elif any(e["env"] != events[0]["env"] for e in events[1:]) and not events[0]["resolved"]:
            repeats += 1
    if total == 0:
        # 没有重复样本时，用"未独立修正的检出占比"作为近似
        evs = [e for e in sess["events"] if e["kind"] != "gate"]
        if not evs:
            return 0.0
        return round(sum(0 if e["resolved"] else 1 for e in evs) / len(evs), 3)
    return round(repeats / total, 3)


def rail_view(sess: dict) -> dict:
    events = sess["events"]
    links = []
    for rec in sess["cets"].values():
        if rec["linked"]:
            ids = [f"e{i+1}" for i, e in enumerate(events) if e["cet"] == rec["cet"]]
            links.append({
                "cet": rec["cet"],
                "name": rec["name"],
                "event_ids": ids,
                "caption": "同一认知缺陷在 %s 实训中被关联识别" % "、".join(
                    {"python": "Python", "sql": "SQL"}.get(e, e) for e in rec["envs"]
                ),
            })
    axis = {"from": events[0]["at"] if events else _now(), "to": events[-1]["at"] if events else _now()}
    return {"student_id": sess["student_id"], "axis": axis, "events": events, "links": links}


def provenance(sess: dict, kp_id: str | None) -> list[dict]:
    items = sess["evidence"]
    if kp_id:
        items = [e for e in items if e["kp_id"] == kp_id]
    return list(reversed(items))


# ------------------------------------------------------------------ 违规上报
def report_violation(payload: dict) -> dict:
    with _LOCK:
        entry = dict(payload)
        entry["at"] = _now()
        entry["id"] = "vio-%d" % (len(_STATE["violations"]) + 1)
        _STATE["violations"].append(entry)
        save()
        return entry


def violation_metrics() -> dict:
    log = _STATE["violations"]
    total = len(log)
    filtered = sum(1 for v in log if v.get("violations"))
    blocked = sum(
        1 for v in log for item in v.get("violations", []) if item.get("action") == "blocked"
    )
    return {
        "outputs": total,
        "filtered": filtered,
        "blocked": blocked,
        "out_of_bound_rate": round(filtered / total, 3) if total else 0.0,
    }


# ------------------------------------------------------------------ 班级
def class_info(class_id: str = "default") -> dict:
    info = _STATE["class"].get(class_id)
    if not info:
        info = {"class_id": class_id, "name": "人工智能技术应用 2401 班", "strictness": 0.5}
        _STATE["class"][class_id] = info
    return info


def set_strictness(class_id: str, strictness: float) -> dict:
    with _LOCK:
        info = class_info(class_id)
        info["strictness"] = round(max(0.0, min(1.0, float(strictness))), 2)
        for sess in _STATE["sessions"].values():
            sess["strictness"] = info["strictness"]
        save()
        return info


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ts(offset_minutes: int = 0) -> str:
    return (datetime.now() + timedelta(minutes=offset_minutes)).isoformat(timespec="seconds")
