"""智训 · 决策点（KDP）检测 + 干预策略 + 帮助预算.

两件事分开建模（这是本项目与"错后固定分级回复"的本质区别）：
  * 何时介入 —— 由关键决策点 KDP 决定（本模块）
  * 给多少  —— 由学习者状态 + 严格度 + 帮助预算决定的策略（本模块 policy 部分）
"""

from __future__ import annotations

import re

from .filter import ALLOWED_SLOTS
from .intervene_templates import LEVEL_NAMES

# ------------------------------------------------------------------ KDP

def _code_features(code: str, env: str) -> dict:
    """从产物中提取可用于判断"走到哪一步"的结构特征（可解释、可复核）."""
    if env == "python":
        return {
            "has_data": bool(re.search(r"^\s*(SCORES|PRICE|WEIGHTS|[A-Z_]{3,})\s*=", code, re.M)),
            "has_expr": bool(re.search(r"=\s*[^=\n]*[+\-*/][^=\n]*", code)),
            "has_call": bool(re.search(r"\b(sum|len|zip|abs|round|max|min)\s*\(", code)),
            "has_def": bool(re.search(r"^\s*def\s+solve\s*\(", code, re.M)),
            "has_output": bool(re.search(r"\bprint\s*\(", code)),
        }
    return {
        "has_select": bool(re.search(r"\bSELECT\b", code, re.I)),
        "has_from": bool(re.search(r"\bFROM\b", code, re.I)),
        "has_where": bool(re.search(r"\bWHERE\b", code, re.I)),
        "has_join": bool(re.search(r"\bJOIN\b", code, re.I)),
        "has_agg": bool(re.search(r"\b(COUNT|SUM|AVG|MAX|MIN)\s*\(", code, re.I)),
        "has_group": bool(re.search(r"\bGROUP\s+BY\b", code, re.I)),
    }


def detect_kdp(task: dict, code: str, env: str) -> dict:
    """返回 {current, reached[], index, total}. 保守触发：只认已经写出来的结构。"""
    feats = _code_features(code, env)
    kdps = task["kdps"]
    reached: list[str] = []

    if env == "python":
        if feats["has_data"]:
            reached.append(kdps[0]["id"])
        if feats["has_expr"] and feats["has_call"]:
            reached.append(kdps[1]["id"])
        if feats["has_output"] and len(kdps) > 2:
            reached.append(kdps[2]["id"])
    else:
        if feats["has_select"] and feats["has_from"]:
            reached.append(kdps[0]["id"])
        if feats["has_where"] or feats["has_agg"]:
            reached.append(kdps[1]["id"])
        if len(kdps) > 2 and (feats["has_where"] or feats["has_group"]):
            reached.append(kdps[2]["id"])

    reached = [k for k in dict.fromkeys(reached) if k in [d["id"] for d in kdps]]
    if not reached:
        current = kdps[0]["id"]
    else:
        idx = [d["id"] for d in kdps].index(reached[-1])
        current = kdps[min(idx, len(kdps) - 1)]["id"]
    order = [d["id"] for d in kdps]
    return {
        "current": current,
        "current_label": next((d["label"] for d in kdps if d["id"] == current), ""),
        "current_kp": next((d["kp"] for d in kdps if d["id"] == current), None),
        "reached": reached,
        "index": order.index(current),
        "total": len(kdps),
        "features": feats,
    }


# --------------------------------------------------------------- 帮助预算

def budget_after(events: int, level: int, strictness: float) -> float:
    """帮助预算：随干预消耗递减，随独立成功恢复（前端用进度条呈现）.

    预算不是一个装饰性动画——它直接参与策略：预算见底时会压制干预等级。
    """
    cost = {0: 0.0, 1: 0.04, 2: 0.09, 3: 0.16, 4: 0.28}.get(level, 0.1)
    cost *= (1.0 + strictness)  # 严格度越高，单次干预的"心理成本"越大
    left = 1.0 - cost
    return max(0.0, min(1.0, left))


# ------------------------------------------------------------------ 策略

def max_level_for(strictness: float) -> int:
    """严格度 → 干预上限。

    0.5 为默认（上限 L4）；严格度越高，允许的最高干预等级越低。
    教师端拖动滑块即可看到阶梯被"物理锁定"。
    """
    if strictness <= 0.25:
        return 4
    if strictness <= 0.45:
        return 3
    if strictness <= 0.75:
        return 2
    return 1


def choose_level(
    *,
    diagnosis: dict,
    kdp: dict,
    learner: dict,
    strictness: float,
    fail_count: int,
    budget_left: float,
    prevention: bool,
    test_mode: bool,
    requested_level: int | None = None,
) -> dict:
    """干预等级决策。返回 {level, rule, budget_effect, capped, cap_reason}."""
    cap = max_level_for(strictness)
    if test_mode:
        cap = 0

    # 无诊断结果 → 不干预（对应计划书的置信度闸门）
    if not diagnosis.get("primary"):
        return {
            "level": 0,
            "rule": "归因置信度低于闸门，判为未定，不进行教学干预（转人工复核队列）",
            "capped": False,
            "cap": cap,
            "budget_effect": None,
        }

    # 预防性干预：跨系统已检出同一 CET，且该知识点掌握度低 → 提前介入
    if prevention:
        level = 1
        if learner.get("coverage") == "需引导完成":
            level = 2
        level = min(level, cap)
        return {
            "level": level,
            "rule": "跨系统预防性干预：该生的「%s」已在其他实训环境被检出，当前知识点掌握度为「%s」"
                    % (diagnosis["primary_name"], learner.get("coverage", "未触及")),
            "capped": level < 2,
            "cap": cap,
            "budget_effect": None,
        }

    if requested_level is not None:
        level = min(requested_level, cap)
        return {
            "level": level,
            "rule": "学生主动申请提高一级干预（受严格度上限 L%d 约束）" % cap,
            "capped": requested_level > cap,
            "cap": cap,
            "budget_effect": None,
        }

    # 主策略：按失败次数递进，受严格度上限与预算双重约束
    if fail_count <= 1:
        level, rule = 1, "首次失败于同一决策点 → L1 只定位，不点概念"
    elif fail_count == 2:
        level, rule = 2, "同一知识点连续失败 2 次 → L2 点明概念并给最小反例"
    elif fail_count == 3:
        level, rule = 3, "同一知识点连续失败 3 次 → L3 给出带占位符的半成品"
    else:
        level, rule = 4, "同一知识点失败 ≥4 次 → L4 兜底：完整解析 + 强制变式题 + 标记人工介入"

    budget_note = None
    if level >= 2 and budget_left <= 0.34:
        level = max(1, level - 1)
        budget_note = "帮助预算降至 %.0f%%，策略自动下调一级以保护独立思考空间" % (budget_left * 100)

    capped = level > cap
    if capped:
        level = cap
        rule = "%s；但受严格度上限约束，本课次最高只到 L%d" % (rule, cap)

    return {
        "level": level,
        "rule": rule,
        "capped": capped,
        "cap": cap,
        "budget_effect": budget_note,
    }


def level_meta(level: int) -> dict:
    return {
        "level": level,
        "level_name": LEVEL_NAMES.get(level, "未知"),
        "allowed_slots": ALLOWED_SLOTS.get(level, []),
    }
