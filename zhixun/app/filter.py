"""智训 · 干预输出的三层过滤（"不给答案"必须由系统保证，而不是靠提示词恳求）.

第一层 生成前约束：等级决定可用槽位集合；L1/L2 的槽位里根本没有"代码片段"这个槽。
第二层 生成后检测与修复：代码块检测、与参考解的语义等价检测、指令性措辞检测；
       命中即降级或重写，并把违规记入 violations（前端展示"本次输出已被越界过滤"）。
第三层 人工抽检：教师端"提示越界"上报入口（app.py 的 /api/report-violation），
       抽检结果回流为规则集更新依据。

对外可量化指标：越界率 = 被拦截或降级的输出数 / 总干预输出数。
"""

from __future__ import annotations

import re

# ---------------------------------------------------------- 第一层：槽位约束
ALLOWED_SLOTS: dict[int, list[str]] = {
    0: [],
    1: ["location", "snippet"],
    2: ["location", "snippet", "concept_name", "analogy"],
    3: ["location", "snippet", "concept_name", "analogy", "skeleton"],
    4: ["location", "snippet", "concept_name", "analogy", "skeleton", "full_solution", "variant"],
}

BLOCKED_SLOTS_BY_LEVEL: dict[int, list[str]] = {
    0: ["code_snippet", "concept_name", "analogy", "skeleton", "full_solution"],
    1: ["code_snippet", "pseudocode", "concept_name", "analogy", "skeleton", "full_solution"],
    2: ["code_snippet", "pseudocode", "skeleton", "full_solution"],
    3: ["full_solution"],
    4: [],
}

CODE_FENCE = re.compile(r"```|~~~")
PY_CODE_LINE = re.compile(
    r"^\s*(?:def |class |for |while |if |elif |else:|return |import |from |print\(|"
    r"[A-Za-z_][A-Za-z0-9_]*\s*=\s*[^=])"
)
SQL_CODE_LINE = re.compile(r"^\s*(?:SELECT|FROM|WHERE|JOIN|GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|WITH)\b", re.I)
DIRECTIVE = re.compile(r"应该(?:改成|写成|修改为)|把.{1,20}改成|正确写法是|答案是")

FULL_SOLUTION_MARKERS = ("完整解析", "完整修正")


def _normalize(code: str) -> str:
    code = re.sub(r"#.*", "", code)
    code = re.sub(r"--.*", "", code)
    code = re.sub(r"\s+", "", code)
    return code.replace("'", '"').lower()


def _reference_fragments(reference_code: str) -> list[str]:
    """把参考解拆成若干"等价片段"，避免只靠整段字符串比对而漏判。

    为什么需要：参考解通常写成 solve() 函数，而泄漏的代码往往是模块级的直接写法，
    整段规范化后不可能相等——但它们在语义上是同一份答案。
    """
    frags = {_normalize(reference_code)}
    body = re.sub(r"^\s*def\s+\w+\s*\([^)]*\)\s*:", "", reference_code, flags=re.M)
    frags.add(_normalize(body))
    for m in re.finditer(r"return\s+(.+)", body):
        frags.add(_normalize(m.group(1)))
    for m in re.finditer(r"=\s*(.+)", body):
        frags.add(_normalize(m.group(1)))
    for m in re.finditer(r"print\s*\((.*?)\)", body):
        frags.add(_normalize(m.group(1)))
    return [f for f in frags if len(f) >= 10]


def _extract_code_like(text: str) -> list[str]:
    """抽出文本中"看起来像代码"的片段（用于越界判定）.

    必须覆盖三种泄漏形态（早期版本只覆盖前两种，导致 L3 的裸表达式漏过）：
      ① 代码围栏
      ② 反引号行内代码
      ③ **裸表达式**：如 "骨架：average = (sum(SCORES) + BONUS) / len(SCORES)"
    """
    found: list[str] = []
    if CODE_FENCE.search(text):
        found.extend(re.findall(r"```[a-zA-Z]*\n(.*?)```", text, re.S))
    if "`" in text:
        found.extend(re.findall(r"`([^`\n]{3,})`", text))
    for line in text.splitlines():
        if PY_CODE_LINE.match(line) or SQL_CODE_LINE.match(line):
            found.append(line)
        # 裸赋值表达式：等号右边的内容单独作为候选（去掉行首中文说明）
        for m in re.finditer(r"=\s*([^=\n]{6,})", line):
            found.append(m.group(1).strip())
        for m in re.finditer(r"return\s+(.{6,})", line):
            found.append(m.group(1).strip())
    return [f.strip().rstrip("。，,;；") for f in found if f.strip()]


def filter_intervention(level: int, text: str, reference_code: str, env: str) -> dict:
    """执行第二层过滤。返回 {text, violations, blocked_slots, action}."""
    violations: list[dict] = []
    out = text
    blocked = BLOCKED_SLOTS_BY_LEVEL.get(level, [])

    # 规则 1：L1/L2 不得出现代码围栏（整块移除，避免残留 ```python 这类噪声）
    if level <= 2 and CODE_FENCE.search(out):
        out = re.sub(r"```[a-zA-Z]*\n?.*?```", "", out, flags=re.S)
        out = CODE_FENCE.sub("", out)
        violations.append({
            "rule": "code_fence_at_L1_L2",
            "action": "downgraded",
            "detail": "L%d 不允许代码块，已整块移除" % level,
        })

    # 规则 2：L1/L2 不得出现可直接照抄的代码行
    if level <= 2:
        stripped_lines = []
        hit = 0
        for line in out.splitlines():
            if (PY_CODE_LINE.match(line) or SQL_CODE_LINE.match(line)) and not line.strip().startswith("#"):
                hit += 1
                continue
            stripped_lines.append(line)
        if hit:
            out = "\n".join(stripped_lines)
            violations.append({
                "rule": "code_line_at_L1_L2",
                "action": "downgraded",
                "detail": "L%d 不允许给出代码行，已移除 %d 行" % (level, hit),
            })

    # 规则 3：L1/L2 不得出现指令性措辞（"应该改成…"）
    if level <= 2:
        m = DIRECTIVE.search(out)
        if m:
            # 用完整句替换，避免把"改成"后面的内容留成残句
            out = re.sub(r"[^。；\n]*?(?:应该改成|应该写成|应该修改为|把[^，。；\n]{1,20}改成|正确写法是|答案是)[^。；\n]*[。；]?",
                         "这一步需要你自己判断。", out)
            violations.append({
                "rule": "directive_wording_at_L1_L2",
                "action": "rewritten",
                "detail": "L%d 不允许出现'应该改成'类指令，已改写为提问式表述" % level,
            })

    # 规则 4：与参考解的语义等价（最硬的一条：整段等价即视为给了答案）
    if level <= 3 and reference_code:
        ref_frags = [f for f in _reference_fragments(reference_code) if len(f) >= 20]
        for frag in _extract_code_like(out):
            frag_norm = _normalize(frag)
            if len(frag_norm) < 20:
                continue
            # 只把"真正的表达式"当作候选：必须含运算符、括号或函数调用。
            # 否则学生会看到自己那一行原句被判定为"与参考解等价"而被遮挡——
            # 那是误杀（L1 的定位提示必须能引用学生自己的出错行）。
            if not any(ch in frag_norm for ch in "()*/+-"):
                continue
            if any(frag_norm in ref or ref in frag_norm for ref in ref_frags):
                out = out.replace(frag, "（此处内容已被越界过滤：与参考解等价）")
                violations.append({
                    "rule": "semantic_equivalence_with_reference",
                    "action": "blocked",
                    "detail": "L%d 输出被判定为与参考解等价，已拦截" % level,
                })
                break

    # 规则 5：L1/L2 出现"完整解析/完整修正"字样（等级与内容不符）
    if level <= 2 and any(m in out for m in FULL_SOLUTION_MARKERS):
        out = out.replace("完整解析", "思路提示").replace("完整修正", "思路提示")
        violations.append({
            "rule": "level_content_mismatch",
            "action": "rewritten",
            "detail": "L%d 出现'完整解析'字样，已降级为思路提示" % level,
        })

    return {
        "text": out.strip(),
        "violations": violations,
        "blocked_slots": blocked,
        "action": "clean" if not violations else "filtered",
    }


def summarize_metrics(violations_log: list[dict]) -> dict:
    """越界率统计（对外报告指标）."""
    total = len(violations_log)
    if total == 0:
        return {"outputs": 0, "filtered": 0, "blocked": 0, "out_of_bound_rate": 0.0}
    filtered = sum(1 for v in violations_log if v.get("violations"))
    blocked = sum(
        1 for v in violations_log
        for item in v.get("violations", [])
        if item.get("action") == "blocked"
    )
    return {
        "outputs": total,
        "filtered": filtered,
        "blocked": blocked,
        "out_of_bound_rate": round(filtered / total, 3),
    }
