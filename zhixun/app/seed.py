"""智训 · 演示数据生成器.

生成 42 名学生的会话（含导轨事件、知识点三态、证据条目），使教师决策台一打开
就有真实的聚合数字；其中 4 名学生被刻意构造成"需人工介入"，用于演示补救名单。

所有数据由真实结构（store 的会话模型）生成，而不是给前端写死的展示 JSON——
因此教师端看到的每一个数字都能点开追到证据。
"""

from __future__ import annotations

import random

from . import store
from .taxonomy import CETS, kp_name

CET = {k: v["name"] for k, v in CETS.items()}

# 学生画像：(id, 类型, [知识点], CET, env, level, resolved)
PROFILES = [
    # —— 引导后独立修正（3 人）、跨系统关联（2 人）
    ("s01", "独立修正", "KP-PY-03", "CET-1", "python", 2, True),
    ("s02", "独立修正", "KP-PY-04", "CET-4", "python", 1, True),
    ("s03", "独立修正", "KP-SQL-03", "CET-4", "sql", 1, True),
    ("s04", "跨系统", "KP-PY-03", "CET-1", "python", 2, True),
    ("s05", "跨系统", "KP-SQL-01", "CET-1", "sql", 1, True),
    # —— 仍混淆（3 人）、需人工介入（4 人）
    ("s06", "仍混淆", "KP-PY-03", "CET-1", "python", 4, False),
    ("s07", "仍混淆", "KP-SQL-01", "CET-1", "sql", 3, False),
    ("s08", "仍混淆", "KP-PY-04", "CET-4", "python", 3, False),
    ("s09", "需介入", "KP-SQL-02", "CET-5", "sql", 4, False),
    ("s10", "需介入", "KP-SQL-02", "CET-5", "sql", 4, False),
    ("s11", "需介入", "KP-PY-03", "CET-1", "python", 4, False),
    ("s12", "需介入", "KP-SQL-02", "CET-5", "sql", 4, False),
]

LINKED_PAIRS = {"s04": "KP-SQL-01", "s05": "KP-PY-03"}
SOFT_LEVELS = [1, 1, 2, 1, 2, 1, 1, 2, 2, 1]


def seed(state: dict) -> None:
    """填充 store 的内存状态（由 store.reset(seed) 调用）."""
    rnd = random.Random(20260922)
    sessions: dict[str, dict] = {}

    # 1) 画像学生
    for idx, (sid, kind, kp, cet, env, level, resolved) in enumerate(PROFILES):
        sess = _blank(sid, idx)
        sessions[sid] = sess
        _apply_profile(sess, kp=kp, cet=cet, env=env, level=level, resolved=resolved,
                       soft_budget=rnd.uniform(0.25, 0.65))
        if sid in LINKED_PAIRS:
            other_env = "sql" if env == "python" else "python"
            _apply_cross(sess, kp=LINKED_PAIRS[sid], cet=cet, env=other_env, offset=26)
        _finalize(sess)

    # 2) 软样本学生（把班级规模与分布补齐）
    soft_id = 13
    for kp, cet, env in _soft_plan():
        sid = "s%02d" % soft_id
        soft_id += 1
        sess = _blank(sid, soft_id - 1)
        sessions[sid] = sess
        _apply_profile(sess, kp=kp, cet=cet, env=env,
                       level=SOFT_LEVELS[(soft_id - 13) % len(SOFT_LEVELS)],
                       resolved=True, soft_budget=rnd.uniform(0.4, 0.95))
        _finalize(sess)

    # 3) 补齐到 42 人
    while soft_id <= 42:
        sid = "s%02d" % soft_id
        soft_id += 1
        sess = _blank(sid, soft_id - 1)
        sessions[sid] = sess
        _finalize(sess)

    state["sessions"] = sessions
    state["violations"] = _seed_violations()
    state["class"] = {
        "default": {
            "class_id": "default",
            "name": "人工智能技术应用 2401 班 ·《Python数据处理与人工智能基础实训》",
            "strictness": 0.3,
        }
    }


# ------------------------------------------------------------------ 内部
def _blank(sid: str, idx: int) -> dict:
    sess = store._blank_session(sid, sid.upper())
    day = 20 + (idx % 3)
    sess["created_at"] = "2026-09-%02dT08:30:00" % day
    return sess


def _apply_profile(sess: dict, *, kp: str, cet: str, env: str, level: int,
                   resolved: bool, soft_budget: float) -> None:
    at = "%sT%s" % (sess["created_at"][:10], _clock(1))
    task_id, task_title = _task_for(env, kp)
    event = store.record_detection(
        sess, cet=cet, cet_name=CET[cet], env=env, task_id=task_id,
        task_title=task_title, level=level, kind="detect", kp_id=kp,
        note="执行信号与静态特征一致", confidence=0.86,
    )
    event["at"] = at
    if resolved:
        event["resolved"] = True
    # 知识点状态
    kp_state = store.ensure_kp(sess, kp, kp_name(kp))
    kp_state["env"] = env
    kp_state["coverage"] = "可独立完成" if resolved and level < 3 else "需引导完成"
    kp_state["fail_count"] = 0 if resolved else 3 + (1 if level >= 4 else 0)
    kp_state["levels"] = _levels_for(level, resolved)
    kp_state["dependency"] = round(sum(kp_state["levels"]) / len(kp_state["levels"]), 2)
    kp_state["last_level"] = level
    kp_state["evidence_count"] = len(kp_state["levels"])
    sess["budget"] = round(soft_budget, 3)
    sess["counters"]["interventions"] += len(kp_state["levels"])
    sess["counters"]["runs"] += len(kp_state["levels"]) + 2
    # 证据条目（证明状态可追溯）
    for i, lv in enumerate(kp_state["levels"]):
        store.record_evidence(
            sess, kp_id=kp, env=env, task_id=task_id, level=lv,
            ok=(i == len(kp_state["levels"]) - 1 and resolved),
            detail="第 %d 次尝试：%s" % (i + 1, _detail_for(lv, resolved, i, len(kp_state["levels"]))),
            coverage_after=kp_state["coverage"],
        )
        sess["evidence"][-1]["at"] = "%sT%s" % (sess["created_at"][:10], _clock(1 + i * 3))
    # 归属 cet 记录的 detections 时间同步
    sess["cets"][cet]["detections"][-1]["at"] = at


def _apply_cross(sess: dict, *, kp: str, cet: str, env: str, offset: int) -> None:
    """跨系统事件：同一 CET 在另一个实训环境被提前预防性介入（L0/L1）并被解决."""
    at = "%sT%s" % (sess["created_at"][:10], _clock(offset))
    task_id, task_title = _task_for(env, kp)
    event = store.record_detection(
        sess, cet=cet, cet_name=CET[cet], env=env, task_id=task_id,
        task_title=task_title, level=0, kind="prevent", kp_id=kp,
        note="跨系统预防性干预：该缺陷已在另一实训环境被检出", confidence=0.8,
    )
    event["at"] = at
    event["resolved"] = True
    kp_state = store.ensure_kp(sess, kp, kp_name(kp))
    kp_state["env"] = env
    kp_state["coverage"] = "可独立完成"
    kp_state["levels"] = [0]
    kp_state["dependency"] = 0.0
    kp_state["last_level"] = 0
    kp_state["fail_count"] = 0
    kp_state["evidence_count"] = 1
    store.record_evidence(
        sess, kp_id=kp, env=env, task_id=task_id, level=0, ok=True,
        detail="进入决策点后未获得任何提示，一次通过（预防性干预生效）",
        coverage_after="可独立完成",
    )
    sess["evidence"][-1]["at"] = at
    sess["cets"][cet]["detections"][-1]["at"] = at


def _finalize(sess: dict) -> None:
    sess["resolved"] = {ev["task_id"]: ev["resolved"] for ev in sess["events"]}
    # 班级默认严格度 0.3 → 干预上限 L3（保留 L3 半成品骨架用于现场演示，
    # 教师把滑块拉到 0.6 以上即可演示"阶梯被物理锁定"）
    sess["strictness"] = 0.3


def _levels_for(level: int, resolved: bool) -> list[int]:
    if resolved:
        return list(range(1, level + 1))
    return [1, 2, min(3, level), level] if level >= 3 else [1, level]


def _detail_for(level: int, resolved: bool, index: int, total: int) -> str:
    if resolved and index == total - 1:
        return "未使用 L3+ 提示，独立修正后单元测试通过"
    if not resolved and index == total - 1:
        return "仍存在概念混淆，已标记需人工介入"
    return {1: "L1 定位后重新提交", 2: "L2 归因后重新提交",
            3: "L3 半成品骨架后重新提交", 4: "L4 兜底后重新提交"}.get(level, "重新提交")


def _task_for(env: str, kp: str) -> tuple[str, str]:
    if env == "python":
        if kp == "KP-PY-03":
            return "py-avg-01", "计算班级平均成绩（含加分）"
        return "py-avg-02", "加权平均成绩（迁移任务）"
    if kp == "KP-SQL-01":
        return "sql-filter-01", "筛选需要优先处理的订单"
    return "sql-join-01", "统计 9 月的订单数"


def _soft_plan() -> list[tuple[str, str, str]]:
    plan: list[tuple[str, str, str]] = []
    plan += [("KP-SQL-01", "CET-1", "sql")] * 5
    plan += [("KP-PY-03", "CET-1", "python")] * 3
    plan += [("KP-SQL-02", "CET-5", "sql")] * 6
    plan += [("KP-PY-03", "CET-1", "python")] * 5
    plan += [("KP-PY-04", "CET-4", "python")] * 5
    plan += [("KP-PY-04", "CET-4", "python")] * 5
    plan += [("KP-SQL-03", "CET-4", "sql")] * 1
    plan += [("KP-PY-04", "CET-4", "python")] * 4
    return plan


def _seed_violations() -> list[dict]:
    """内置一些"越界过滤"记录，使越界率指标在演示时非空."""
    rnd = random.Random(7)
    log = []
    for i in range(18):
        violations = []
        if i % 3 == 0:
            violations = [{
                "rule": "code_fence_at_L1_L2",
                "action": "downgraded",
                "detail": "L1 不允许代码块，已移除围栏",
            }]
        elif i % 7 == 0:
            violations = [{
                "rule": "semantic_equivalence_with_reference",
                "action": "blocked",
                "detail": "L3 输出被判定为与参考解等价，已拦截",
            }]
        log.append({
            "id": "vio-%d" % (i + 1),
            "student_id": "s%02d" % (5 + i % 12),
            "task_id": rnd.choice(["py-avg-01", "sql-filter-01", "sql-join-01"]),
            "level": rnd.choice([1, 2, 3]),
            "at": "2026-09-22T%02d:%02d:00" % (9 + i % 6, (i * 7) % 60),
            "violations": violations,
        })
    return log


def _clock(minutes: int) -> str:
    total = 8 * 60 + 40 + minutes
    return "%02d:%02d:00" % (total // 60 % 24, total % 60)
