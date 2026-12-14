"""智训 · 跨系统认知错误分类体系（CET taxonomy）与知识点映射.

本模块是整个项目的"上层语言"：环境相关的具体错误（TypeError / 结果集不符 …）
一律归因到环境无关的认知错误类型（CET），跨环境累计与关联的就是这一层。

设计原则（对应计划书 2.2）：
  * CET 描述的是**思维漏洞**，不是语法错误；
  * 编码/路径/环境类失败不计入 CET，另归 ENV，避免污染"跨系统同源"指标。
"""

from __future__ import annotations

# ---------------------------------------------------------------- CET 定义
CETS: dict[str, dict] = {
    "CET-1": {
        "name": "执行顺序与优先级误解",
        "desc": "不理解表达式/子句'谁先被计算、谁先被应用'",
        "klass": "顺序与优先级",
    },
    "CET-2": {
        "name": "类型与隐式转换误解",
        "desc": "混淆数据的类型与自动转换规则",
        "klass": "类型与转换",
    },
    "CET-3": {
        "name": "作用域与可见性误解",
        "desc": "不知道变量/名称在何处可见、被谁覆盖",
        "klass": "作用域",
    },
    "CET-4": {
        "name": "索引、边界与序关系误解",
        "desc": "从 0 还是从 1、闭区间还是开区间、空集与 NULL 怎么算",
        "klass": "边界与序",
    },
    "CET-5": {
        "name": "数据形状与维度误解",
        "desc": "分不清表/行/列/单元格的层级，匹配语义选错（含基数膨胀）",
        "klass": "形状与基数",
    },
    "CET-6": {
        "name": "状态与时序误解",
        "desc": "不清楚'什么时候读、什么时候写、什么时候提交'",
        "klass": "状态与时序",
    },
    "CET-7": {
        "name": "算子、函数与调用约定误解",
        "desc": "选了语义不对的函数，或参数/匹配模式用错",
        "klass": "算子与调用",
    },
    "CET-8": {
        "name": "抽象与参数绑定误解",
        "desc": "把'具体过程'当作'可复用结构'时绑定错位置",
        "klass": "抽象与绑定",
    },
    "ENV": {
        "name": "环境与资源类失败",
        "desc": "路径/编码/换行/依赖缺失等环境问题（不参与跨系统认知累计）",
        "klass": "环境",
        "exclude_from_cross": True,
    },
}

CET_ORDER = ["CET-1", "CET-2", "CET-3", "CET-4", "CET-5", "CET-6", "CET-7", "CET-8"]


def cet_name(cet: str) -> str:
    return CETS.get(cet, {}).get("name", cet)


# ------------------------------------------------------- 环境相关错误 → CET
# 键为适配器产出的 error_kind（Python 异常类名 / SQL 引擎错误码 或 语义标签）
ERROR_KIND_TO_CET: dict[str, str] = {
    # Python
    "ZeroDivisionError": "CET-4",
    "IndexError": "CET-4",
    "KeyError": "CET-4",
    "TypeError": "CET-2",
    "ValueError": "CET-2",
    "AttributeError": "CET-7",
    "UnboundLocalError": "CET-3",
    "NameError": "CET-3",
    "SyntaxError": "CET-7",
    "RecursionError": "CET-6",
    "RuntimeError": "CET-6",
    "FileNotFoundError": "ENV",
    "UnicodeDecodeError": "ENV",
    "ModuleNotFoundError": "ENV",
    "ImportError": "ENV",
    "PermissionError": "ENV",
    # SQL（由 sqlite 错误或我们自己的语义标签给出）
    "no_such_column": "CET-2",
    "no_such_table": "CET-2",
    "ambiguous_column": "CET-2",
    "datatype_mismatch": "CET-2",
    "misuse_of_aggregate": "CET-1",
    "row_count_mismatch": "CET-5",
    "wrong_ordering": "CET-4",
}

# ---------------------------------------------------------------- 知识点
# env: python / sql ；cet_affinity: 该知识点最常暴露的认知错误类型（用于归因先验）
KPS: dict[str, dict] = {
    "KP-PY-01": {"name": "输入解析与类型转换", "env": "python", "cet_affinity": ["CET-2"]},
    "KP-PY-03": {"name": "算术与运算符优先级", "env": "python", "cet_affinity": ["CET-1"]},
    "KP-PY-04": {"name": "列表/序列聚合与边界", "env": "python", "cet_affinity": ["CET-4"]},
    "KP-PY-05": {"name": "DataFrame 行列与形状", "env": "python", "cet_affinity": ["CET-5"]},
    "KP-SQL-01": {"name": "WHERE 多条件与运算优先级", "env": "sql", "cet_affinity": ["CET-1"]},
    "KP-SQL-02": {"name": "多表连接与计数基数", "env": "sql", "cet_affinity": ["CET-5"]},
    "KP-SQL-03": {"name": "NULL 与边界条件", "env": "sql", "cet_affinity": ["CET-4"]},
}


def kp_name(kp_id: str) -> str:
    return KPS.get(kp_id, {}).get("name", kp_id)


def kp_env(kp_id: str) -> str:
    return KPS.get(kp_id, {}).get("env", "")


def cross_system_pairs() -> list[tuple[str, str]]:
    """返回可跨环境关联的知识点对（同 CET 亲和性的异环境知识点）."""
    pairs: list[tuple[str, str]] = []
    for a, meta_a in KPS.items():
        for b, meta_b in KPS.items():
            if a >= b or meta_a["env"] == meta_b["env"]:
                continue
            if set(meta_a["cet_affinity"]) & set(meta_b["cet_affinity"]):
                pairs.append((a, b))
    return pairs


# --------------------------------------------------- 归因一致率标注样本位
# 用于报告"归因一致率"指标：教研组人工标注结果（演示版内置少量样例）
GOLD_LABELS: list[dict] = [
    {"case": "py-avg: 缺括号导致先除后加", "cet": "CET-1"},
    {"case": "py-avg: 把 input() 结果直接参与算术", "cet": "CET-2"},
    {"case": "sql-filter: OR/AND 缺少分组括号", "cet": "CET-1"},
    {"case": "sql-join: COUNT(*) 造成行数膨胀", "cet": "CET-5"},
    {"case": "py-avg: 空列表除零", "cet": "CET-4"},
]
