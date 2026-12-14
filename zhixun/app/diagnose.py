"""智训 · 认知错误归因引擎（Cognitive Diagnosis Engine）.

归因流程（对应计划书 2.2.2）：
  ① 执行信号（adapter 产出，可验证）
  ② 静态特征（AST / SQL 子句结构，可验证）
  ③ 知识点先验（该知识点最容易暴露哪类认知错误）
  ④ 受约束判别（可选 LLM 只在 taxonomy 内判别，必须给证据跨度）
  ⑤ 置信度闸门（低置信 → 未定，不进入教学干预）
  ⑥ 映射与累计（CET ⇄ 知识点 ⇄ 环境）

关键设计：**没有证据就不下结论**。低置信时返回"未定"而不是硬猜一个 CET。
"""

from __future__ import annotations

import json
import os
import re

from . import taxonomy as tax

# ------------------------------------------------------------- 信号 → 权重
# 权重设计（决定"谁说了算"）：
#   静态特征 = **锚定证据**（可人工复核，最强）
#   执行信号 = 支撑证据（异常类型/结果差异，较弱，且单独不足以定案）
# 早期版本让"结果行数不符"直接给 CET-5 加满权重，导致 SQL 条件优先级错误
# 被误判成"数据形状与维度"问题——这里刻意把这类信号压到低于锚点。
STATIC_ANCHOR = 1.0        # 静态特征命中（锚点）
KIND_BASE_CONF = 0.42      # 运行期异常类型
RESULT_DIFF_CONF = 0.20    # 仅"结果集不符"
KP_PRIOR_BOOST = 0.03      # 知识点先验（弱）
LLM_BOOST = 0.08           # 模型判别（仅在候选内复核）
CONF_GATE = 0.45           # 闸门：低于此值判为"未定"


def _kp_affinity(kp_ids: list[str]) -> dict[str, float]:
    """由知识点先验汇总出各 CET 的先验强度."""
    aff: dict[str, float] = {}
    for kp in kp_ids:
        meta = tax.KPS.get(kp)
        if not meta:
            continue
        for cet in meta.get("cet_affinity", []):
            aff[cet] = aff.get(cet, 0.0) + 1.0
    total = sum(aff.values()) or 1.0
    return {k: v / total for k, v in aff.items()}


def diagnose(task: dict, code: str, run_result: dict) -> dict:
    """输入：任务定义、学生产物、执行信号；输出：认知归因结果."""
    kp_ids = list(task.get("kps", []))
    scores: dict[str, float] = {}
    evidence: list[dict] = []
    sources: list[str] = []

    # ---- ② 静态特征（最高可信：可人工复核）
    static_hits = []
    for pat in task.get("patterns", []):
        if pat.get("kind") == "动态":
            continue
        if pat.get("regex") and re.search(pat["regex"], code, re.S | re.I):
            static_hits.append(pat)
    for hint in run_result.get("static_hints", []) or []:
        static_hits.append(hint)

    seen_pat = set()
    for hit in static_hits:
        key = hit.get("id")
        if key in seen_pat:
            continue
        seen_pat.add(key)
        w = float(hit.get("weight", 0.6))
        scores[hit["cet"]] = scores.get(hit["cet"], 0.0) + w * STATIC_ANCHOR
        evidence.append({
            "source": "静态特征",
            "cet": hit["cet"],
            "detail": hit.get("note", ""),
            "line": hit.get("line"),
            "verifiable": True,
            "anchor": True,
        })
    if static_hits:
        sources.append("静态特征")

    # ---- ① 执行信号
    kind = run_result.get("error_kind")
    if kind:
        cet = tax.ERROR_KIND_TO_CET.get(kind)
        if cet is None:
            # 断言失败类：结果不符，交由动态特征与知识点先验处理
            cet = None
        if cet:
            scores[cet] = scores.get(cet, 0.0) + KIND_BASE_CONF
            evidence.append({
                "source": "执行信号",
                "cet": cet,
                "detail": "运行期错误类型 %s" % kind,
                "verifiable": True,
            })
            sources.append("执行信号")

    # ---- 动态模式（结果集差异类）
    for pat in task.get("patterns", []):
        if pat.get("kind") != "动态":
            continue
        if run_result.get("tests", {}).get("passed", 0) == run_result.get("tests", {}).get("total", 0):
            continue
        # 结果差异只是"弱证据"：它说明结果不对，但说不清是哪类认知错误，
        # 因此权重必须低于静态锚点，交由锚点定案。
        scores[pat["cet"]] = scores.get(pat["cet"], 0.0) + RESULT_DIFF_CONF
        evidence.append({
            "source": "结果差异",
            "cet": pat["cet"],
            "detail": pat.get("note", ""),
            "verifiable": True,
            "anchor": False,
        })
        sources.append("结果差异")

    # ---- ③ 知识点先验（只在已有候选上加权，不凭先验单独定案）
    prior = _kp_affinity(kp_ids)
    if scores:
        for cet, p in prior.items():
            if cet in scores:
                scores[cet] += KP_PRIOR_BOOST * p * 2
                sources.append("知识点先验")

    # ---- ④ 受约束的模型判别（可选；仅在已有候选内复核）
    llm_note = None
    if scores and os.environ.get("ZHIXUN_LLM") == "1":
        llm_cet, llm_note = _llm_arbitrate(task, code, run_result, list(scores))
        if llm_cet and llm_cet in scores:
            scores[llm_cet] += LLM_BOOST

    # ---- 归一化 + 闸门
    if not scores:
        return {
            "primary": None,
            "primary_name": None,
            "confidence": 0.0,
            "candidates": [],
            "evidence": evidence,
            "sources": sources,
            "kps": kp_ids,
            "gate": "undetermined",
            "gate_note": "未取得可验证证据（既无运行期异常，也无静态/结果差异特征）——归因为未定，不进入教学干预",
            "llm_note": llm_note,
        }

    total = sum(scores.values())
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    norm = [(cet, min(0.97, val / total)) for cet, val in ranked]
    primary, conf = norm[0]
    anchors = [e for e in evidence if e.get("anchor")]
    anchor_cets = {e["cet"] for e in anchors}

    # 锚点优先：若存在静态锚点证据，主判必须落在锚点集合内，
    # 其它弱信号（异常类型/结果差异）只能在锚点之间或锚点缺失时影响排序。
    if anchor_cets and primary not in anchor_cets:
        primary = max(anchor_cets, key=lambda c: scores.get(c, 0))
        # 重新计算置信度：锚点强度 / 全部候选强度
        conf = min(0.97, round(scores.get(primary, 0.0) / total, 2))
        norm = sorted(
            [(c, round(min(0.97, v / total), 2)) for c, v in scores.items()],
            key=lambda kv: kv[1], reverse=True,
        )

    if conf < CONF_GATE:
        gate = "low"
        gate_note = "候选置信度 %.2f 低于闸门 %.2f：判为未定，转人工/半自动复核队列" % (conf, CONF_GATE)
    else:
        gate = "ok"
        gate_note = "证据充分（%s）" % "、".join(dict.fromkeys(sources))

    return {
        "primary": primary,
        "primary_name": tax.cet_name(primary),
        "confidence": round(conf, 2),
        "candidates": [{"cet": c, "name": tax.cet_name(c), "p": round(p, 2)} for c, p in norm[:3]],
        "evidence": evidence,
        "sources": list(dict.fromkeys(sources)),
        "kps": kp_ids,
        "gate": gate,
        "gate_note": gate_note,
        "llm_note": llm_note,
        # 主要证据跨度（前端展示"错在哪一行"）
        "span": run_result.get("evidence_span"),
    }


# ------------------------------------------------------- 可选的模型判别层
def _llm_arbitrate(task: dict, code: str, run_result: dict, candidates: list[str]):
    """在给定候选内做受约束复核。

    注意：默认关闭（ZHIXUN_LLM=1 才启用），且**只能**在候选集合内选择，
    输出被 schema 限制，不能自由生成。原型演示不依赖它。
    """
    try:
        from openai import OpenAI  # 延迟导入，缺失时静默降级
    except Exception:
        return None, "模型判别层未启用（未安装 openai 库），已使用可验证信号归因"

    key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        return None, "模型判别层未启用（未配置 API Key），已使用可验证信号归因"

    base = os.environ.get("ZHIXUN_LLM_BASE", "https://api.deepseek.com")
    model = os.environ.get("ZHIXUN_LLM_MODEL", "deepseek-chat")
    schema_hint = {
        "cet": "必须从候选集合中选择一个",
        "evidence_line": "整数或 null",
        "reason": "一句话，不超过 40 字",
    }
    prompt = (
        "你是实训课的错误归因助手。只能在给定候选认知错误类型中选择一个，不得新增。\n"
        "候选：%s\n可选定义：%s\n"
        "运行信号：%s\n出错位置：%s\n学生代码：\n%s\n"
        "严格输出 JSON：%s"
    ) % (
        json.dumps(candidates, ensure_ascii=False),
        json.dumps({c: tax.CETS[c]["desc"] for c in candidates}, ensure_ascii=False),
        json.dumps({
            "error_kind": run_result.get("error_kind"),
            "failed_tests": [
                d for d in run_result.get("tests", {}).get("detail", []) if not d.get("ok")
            ][:2],
        }, ensure_ascii=False),
        json.dumps(run_result.get("evidence_span"), ensure_ascii=False),
        code[:1500],
        json.dumps(schema_hint, ensure_ascii=False),
    )
    try:
        client = OpenAI(api_key=key, base_url=base)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_format={"type": "json_object"},
            timeout=12,
        )
        data = json.loads(resp.choices[0].message.content)
        cet = data.get("cet")
        if cet in candidates:
            return cet, "模型判别层复核：%s" % data.get("reason", "")
        return None, "模型输出越出候选集合，已丢弃该判别"
    except Exception as exc:  # 任何异常都不影响主流程
        return None, "模型判别层调用失败，已降级为可验证信号归因（%s）" % type(exc).__name__
