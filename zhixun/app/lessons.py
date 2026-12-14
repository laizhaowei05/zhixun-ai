"""智训 · 实训任务库与 KDP（关键决策点）分解.

每个任务包含：
  * starter   —— 学生看到的初始代码（内置典型错误）
  * reference —— 参考解（用于执行验证与结构比对）
  * tests     —— 单元测试（正确性的唯一裁判）
  * kdps      —— 关键决策点分解（干预时机的唯一依据）
  * patterns  —— 环境相关的可验证信号（正则/AST 特征），归因引擎的输入之一

数据设计原则（改动前必读）：
  为了让"运算顺序/优先级"这类认知错误**真的产生不同结果**，每道 SQL 题的
  两个分支必须使用**不同的阈值**；若两分支阈值相同，加不加括号结果一样，
  题目就退化成"抄格式"，失去诊断价值。
  校验方式：python _tools/validate_lessons.py（每个任务 starter 必须失败、reference 必须通过）
"""

from __future__ import annotations

from .taxonomy import kp_name

# --------------------------------------------------------------------------
# SQL 实训环境的演示数据（老师特意构造，使错误理解得出不同结果）
# --------------------------------------------------------------------------
DEMO_SCHEMA_SQL = """
CREATE TABLE orders (
  order_id TEXT PRIMARY KEY,
  customer_id TEXT,
  region TEXT,
  status TEXT,
  amount REAL,
  order_date TEXT
);
CREATE TABLE order_items (
  item_id INTEGER PRIMARY KEY,
  order_id TEXT,
  product TEXT,
  qty INTEGER,
  price REAL
);
INSERT INTO orders VALUES
 ('O1001','C001','华东','加急',1200,'2026-09-03'),
 ('O1002','C002','华北','普通',6000,'2026-09-05'),
 ('O1003','C003','华南','普通',1500,'2026-09-08'),
 ('O1004','C001','华东','退款中',2000,'2026-09-12'),
 ('O1005','C004','华东','已完成',9000,'2026-09-18'),
 ('O1006','C005','华南','已完成',9000,'2026-10-02'),
 ('O1007','C006','华北','已完成',800,'2026-09-25'),
 ('O1008','C007','华东','退款中',300,'2026-09-28');
INSERT INTO order_items VALUES
 (1,'O1001','数据线',2,600),
 (2,'O1001','充电头',1,600),
 (3,'O1002','键盘',1,6000),
 (4,'O1003','显示器',1,1500),
 (5,'O1004','硬盘',1,2000),
 (6,'O1004','内存',2,500),
 (7,'O1005','笔记本',1,9000),
 (8,'O1006','服务器',1,9000);
"""

# --------------------------------------------------------------------------
# Python 执行环境：模块级常量即"数据"，学生直接引用；不做 input()，保证可复现
# --------------------------------------------------------------------------
PY_DATA = {
    "SCORES": [80, 90, 85, 70],
    "BONUS": 5,
    "WEIGHTS": [0.2, 0.3, 0.3, 0.2],
    "CAP": 100,
}


LESSONS: dict[str, dict] = {
    # ============================================================ Python 基线
    "py-avg-01": {
        "env": "python",
        "title": "计算班级平均成绩（含加分）",
        "brief": "给定 4 名学生的成绩（SCORES）与一个额外加分（BONUS），"
                 "先求成绩总和、加上加分，再取平均。"
                 "请实现 solve(scores, bonus)——单元测试会逐项调用它。",
        "kps": ["KP-PY-03", "KP-PY-04"],
        "starter": (
            "SCORES = [80, 90, 85, 70]\n"
            "BONUS = 5\n"
            "\n"
            "# 要求：先求和，加上 BONUS，再除以人数\n"
            "average = sum(SCORES) / len(SCORES) + BONUS\n"
            "\n"
            "print(average)\n"
            "\n"
            "\n"
            "def solve(scores, bonus):\n"
            "    # TODO: 把上面的算法写进这里（单元测试会逐项调用它）\n"
            "    pass\n"
        ),
        "reference": (
            "SCORES = [80, 90, 85, 70]\n"
            "BONUS = 5\n"
            "\n"
            "def solve(scores, bonus):\n"
            "    return (sum(scores) + bonus) / len(scores)\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    print(solve(SCORES, BONUS))\n"
        ),
        "tests": [
            {"name": "t1 基线数据", "args": [[80, 90, 85, 70], 5], "expected": 82.5},
            {"name": "t2 边界-单人", "args": [[60], 0], "expected": 60.0},
            {"name": "t3 边界-全零", "args": [[100, 0], 10], "expected": 55.0},
        ],
        "kdps": [
            {"id": "kdp-1", "label": "准备数据：取到 SCORES 与 BONUS", "kp": "KP-PY-01"},
            {"id": "kdp-2", "label": "写出表达式：谁先算？先求和再加分", "kp": "KP-PY-03"},
            {"id": "kdp-3", "label": "完成除法并输出", "kp": "KP-PY-04"},
        ],
        "patterns": [
            {
                "id": "py_precedence_div",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"sum\([^()]*\)\s*/\s*len\([^()]*\)\s*\+|\w+\s*/\s*len\([^()]*\)\s*\+\s*\w+",
                "note": "除法先于加法执行，表达式与'先加后除'的意图不符",
                "weight": 0.9,
            },
            {
                "id": "py_no_parentheses",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"/\s*len\([^)]*\)\s*\+",
                "note": "除号的左侧没有成组括号",
                "weight": 0.5,
            },
        ],
    },
    # ========================================================== Python 变式B
    "py-avg-02": {
        "env": "python",
        "title": "加权平均成绩（迁移任务）",
        "brief": "按权重 WEIGHTS 计算加权和，**加上 BONUS 之后**再除以权重之和。"
                 "请实现 solve(scores, weights, bonus)。",
        "variant_of": "py-avg-01",
        "kps": ["KP-PY-03", "KP-PY-04"],
        "starter": (
            "SCORES = [80, 90, 85, 70]\n"
            "WEIGHTS = [0.2, 0.3, 0.3, 0.2]\n"
            "BONUS = 5\n"
            "\n"
            "# 目标：先算加权和，加上 BONUS，最后除以权重之和\n"
            "weighted = sum(s * w for s, w in zip(SCORES, WEIGHTS)) / sum(WEIGHTS) + BONUS\n"
            "\n"
            "print(weighted)\n"
            "\n"
            "\n"
            "def solve(scores, weights, bonus):\n"
            "    # TODO: 把上面的算法写进这里（单元测试会逐项调用它）\n"
            "    pass\n"
        ),
        "reference": (
            "SCORES = [80, 90, 85, 70]\n"
            "WEIGHTS = [0.2, 0.3, 0.3, 0.2]\n"
            "BONUS = 5\n"
            "\n"
            "def solve(scores, weights, bonus):\n"
            "    return (sum(s * w for s, w in zip(scores, weights)) + bonus) / sum(weights)\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    print(solve(SCORES, WEIGHTS, BONUS))\n"
        ),
        "tests": [
            {
                "name": "t1 先加 bonus 再除",
                "args": [[80, 90, 85, 70], [0.2, 0.3, 0.3, 0.2], 5],
                "expected": 87.5,
            },
            {
                "name": "t2 等权重退化",
                "args": [[100, 0], [0.5, 0.5], 0],
                "expected": 50.0,
            },
        ],
        "kdps": [
            {"id": "kdp-1", "label": "读入成绩与权重并配对", "kp": "KP-PY-04"},
            {"id": "kdp-2", "label": "决定加分加在'除之前'还是'除之后'", "kp": "KP-PY-03"},
        ],
        "patterns": [
            {
                "id": "py_precedence_div2",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"/\s*\w+\s*\+\s*\w+|\)\s*/\s*\w+\s*\+\s*\w+",
                "note": "先除后加，与'先加 bonus 再除'的意图不符",
                "weight": 0.9,
            }
        ],
    },
    # =============================================================== SQL 基线
    "sql-filter-01": {
        "env": "sql",
        "title": "筛选需要优先处理的订单",
        "brief": "业务口径：'加急且金额大于 2000' 或者 '所有普通订单'，"
                 "两类都要。请返回符合条件的订单号与金额"
                 "（注意：这两种理解会得到不同结果，先想清楚 AND 与 OR 谁先结合）。",
        "kps": ["KP-SQL-01", "KP-SQL-03"],
        "starter": (
            "SELECT order_id, amount\n"
            "FROM orders\n"
            "WHERE status = '加急' AND amount > 1000 OR status = '普通';\n"
        ),
        "reference": (
            "SELECT order_id, amount\n"
            "FROM orders\n"
            "WHERE (status = '加急' AND amount > 2000)\n"
            "   OR status = '普通';\n"
        ),
        # 未加括号时 AND 先结合 → (加急 AND >2000) OR 普通，
        # 于是 1200 的加急订单 O1001 被错误纳入：参考解 2 行、错误写法 3 行
        "reference_rows": [["O1002", 6000], ["O1003", 1500]],
        "naive_rows": [["O1001", 1200], ["O1002", 6000], ["O1003", 1500]],
        "kdps": [
            {"id": "kdp-1", "label": "选定数据源与要输出的列", "kp": "KP-SQL-01"},
            {"id": "kdp-2", "label": "写出条件组合：AND 与 OR 如何分组", "kp": "KP-SQL-01"},
            {"id": "kdp-3", "label": "校对结果集是否符合业务口径", "kp": "KP-SQL-03"},
        ],
        "patterns": [
            {
                "id": "sql_or_and_ungrouped",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"\bWHERE\b(?![^;]*\()[^;]*\bOR\b[^;]*\bAND\b",
                "note": "AND 的优先级高于 OR，未加括号时条件被分成了另外两组",
                "weight": 0.92,
            }
        ],
    },
    # ============================================================= SQL 变式B
    "sql-filter-02": {
        "env": "sql",
        "title": "筛选异常订单（迁移任务）",
        "brief": "业务口径：'退款中且金额大于 500' 或者 '所有已完成订单'，两类都要。",
        "variant_of": "sql-filter-01",
        "kps": ["KP-SQL-01", "KP-SQL-03"],
        "starter": (
            "SELECT order_id, amount\n"
            "FROM orders\n"
            "WHERE status = '退款中' OR status = '已完成';\n"
        ),
        "reference": (
            "SELECT order_id, amount\n"
            "FROM orders\n"
            "WHERE (status = '退款中' AND amount > 500)\n"
            "   OR status = '已完成';\n"
        ),
        "reference_rows": [["O1004", 2000], ["O1005", 9000], ["O1006", 9000], ["O1007", 800]],
        "naive_rows": [["O1004", 2000], ["O1005", 9000], ["O1006", 9000], ["O1007", 800], ["O1008", 300]],
        "kdps": [
            {"id": "kdp-1", "label": "选定数据源与要输出的列", "kp": "KP-SQL-01"},
            {"id": "kdp-2", "label": "写出条件组合：AND 与 OR 如何分组", "kp": "KP-SQL-01"},
        ],
        "patterns": [
            {
                "id": "sql_or_and_ungrouped2",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"\bWHERE\b(?![^;]*\()[^;]*\bOR\b[^;]*\bAND\b",
                "note": "AND 的优先级高于 OR，未加括号时条件被分成了另外两组",
                "weight": 0.92,
            },
            {
                "id": "sql_missing_second_condition",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"\bWHERE\b[^;]*\bstatus\s*=\s*'退款中'\s+OR\s+status\s*=\s*'已完成'\s*(?:;|$)",
                "note": "OR 两侧没有各自的金额条件，退化为'所有退款中或所有已完成'",
                "weight": 0.7,
            },
        ],
    },
    # ====================================================== SQL 基数/形状任务
    "sql-join-01": {
        "env": "sql",
        "title": "统计 9 月的订单数",
        "brief": "统计 2026-09-01 到 2026-09-30 之间下单的**订单数量**"
                 "（一个订单可能包含多个商品）。",
        "kps": ["KP-SQL-02"],
        "starter": (
            "SELECT COUNT(*) AS order_count\n"
            "FROM orders o\n"
            "JOIN order_items i ON o.order_id = i.order_id\n"
            "WHERE o.order_date BETWEEN '2026-09-01' AND '2026-09-30';\n"
        ),
        "reference": (
            "SELECT COUNT(DISTINCT o.order_id) AS order_count\n"
            "FROM orders o\n"
            "JOIN order_items i ON o.order_id = i.order_id\n"
            "WHERE o.order_date BETWEEN '2026-09-01' AND '2026-09-30';\n"
        ),
        "reference_rows": [[5]],
        "naive_rows": [[7]],
        "kdps": [
            {"id": "kdp-1", "label": "判断需不需要连接（要统计的是订单还是明细）", "kp": "KP-SQL-02"},
            {"id": "kdp-2", "label": "选择计数方式：计数什么、要不要去重", "kp": "KP-SQL-02"},
        ],
        "patterns": [
            {
                "id": "sql_count_star_after_join",
                "cet": "CET-5",
                "kind": "静态",
                "regex": r"\bCOUNT\s*\(\s*\*\s*\)[\s\S]*\bJOIN\b|\bJOIN\b[\s\S]*\bCOUNT\s*\(\s*\*\s*\)",
                "note": "连接后 COUNT(*) 统计的是明细行数，一对多会把同一个订单重复计数",
                "weight": 0.88,
            },
            {
                "id": "sql_row_fanout",
                "cet": "CET-5",
                "kind": "动态",
                "note": "结果行数/计数值大于不同订单数，出现基数膨胀",
                "weight": 0.8,
            },
        ],
    },
}


GATE_LESSONS: dict[str, dict] = {
    "gate-py-03": {
        "env": "python",
        "title": "【未受助迁移测试】先打折再加运费",
        "brief": "商品原价 PRICE，先按 8 折、再加运费 SHIPPING，最后按件数 COUNT 求每件的金额。"
                 "本任务**不提供任何 AI 帮助**。请实现 solve(price, shipping, count)。",
        "test_mode": True,
        "kps": ["KP-PY-03"],
        "starter": (
            "PRICE = 200\n"
            "SHIPPING = 20\n"
            "COUNT = 5\n"
            "\n"
            "# 目标：(原价 * 0.8 + 运费) / 件数\n"
            "unit_price = PRICE * 0.8 + SHIPPING / COUNT\n"
            "\n"
            "print(unit_price)\n"
            "\n"
            "\n"
            "def solve(price, shipping, count):\n"
            "    pass\n"
        ),
        "reference": (
            "PRICE = 200\n"
            "SHIPPING = 20\n"
            "COUNT = 5\n"
            "\n"
            "def solve(price, shipping, count):\n"
            "    return (price * 0.8 + shipping) / count\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    print(solve(PRICE, SHIPPING, COUNT))\n"
        ),
        "tests": [
            {"name": "t1 基线", "args": [200, 20, 5], "expected": 36.0},
            {"name": "t2 迁移", "args": [50, 10, 3], "expected": 16.666666666666668},
        ],
        "kdps": [
            {"id": "kdp-1", "label": "确定运算顺序：先算折扣与运费之和", "kp": "KP-PY-03"},
        ],
        "patterns": [
            {
                "id": "py_gate_precedence",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"\*\s*0?\.8\s*\+\s*\w+\s*/",
                "note": "运费被单独除，未与折后价合并成分子",
                "weight": 0.9,
            }
        ],
    },
    "gate-sql-01": {
        "env": "sql",
        "title": "【未受助迁移测试】筛选待跟进客户",
        "brief": "业务口径：'华东且金额大于 5000' 或者 '华南且金额大于 8000'。"
                 "本任务**不提供任何 AI 帮助**。",
        "test_mode": True,
        "kps": ["KP-SQL-01"],
        "starter": (
            "SELECT customer_id, amount\n"
            "FROM orders\n"
            "WHERE region = '华东' OR region = '华南' AND amount > 8000;\n"
        ),
        "reference": (
            "SELECT customer_id, amount\n"
            "FROM orders\n"
            "WHERE (region = '华东' AND amount > 5000)\n"
            "   OR (region = '华南' AND amount > 8000);\n"
        ),
        "reference_rows": [["C004", 9000], ["C005", 9000]],
        "naive_rows": [["C001", 1200], ["C001", 2000], ["C004", 9000], ["C005", 9000], ["C007", 300]],
        "kdps": [
            {"id": "kdp-1", "label": "是否给出分组的条件组合", "kp": "KP-SQL-01"},
        ],
        "patterns": [
            {
                "id": "sql_gate_or_and",
                "cet": "CET-1",
                "kind": "静态",
                "regex": r"\bWHERE\b(?![^;]*\()[^;]*\bOR\b[^;]*\bAND\b",
                "note": "AND 的优先级高于 OR，未加括号时条件被分成了另外两组",
                "weight": 0.92,
            }
        ],
    },
}


ALL_LESSONS: dict[str, dict] = {**LESSONS, **GATE_LESSONS}


def lesson_public(task_id: str) -> dict:
    """返回给学生端的任务信息（不含参考解与单元测试细节）."""
    lesson = ALL_LESSONS[task_id]
    return {
        "task_id": task_id,
        "env": lesson["env"],
        "title": lesson["title"],
        "brief": lesson["brief"],
        "starter": lesson["starter"],
        "kps": [{"kp_id": k, "name": kp_name(k)} for k in lesson["kps"]],
        "kdps": [{"id": k["id"], "label": k["label"]} for k in lesson["kdps"]],
        "test_mode": bool(lesson.get("test_mode")),
        "variant_of": lesson.get("variant_of"),
    }
