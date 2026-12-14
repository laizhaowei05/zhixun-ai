"""智训 · 实训环境适配器层（Runtime Adapter Layer）.

统一接口（对应计划书 2.1）：
    submit(artifact) -> execute() -> signals() -> locate()
    ADAPTERS[env].run(task, code) -> AdapterResult(dict)

适配器只负责"这个环境里发生了什么"（环境相关的可验证信号），
**不做认知归因**——归因是 diagnose 层的事。这是跨系统能力的关键分层。
"""

from __future__ import annotations

import ast
import io
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout

from .lessons import DEMO_SCHEMA_SQL

# ------------------------------------------------------------------ 通用

PY_FORBIDDEN = {
    "os", "sys", "subprocess", "shutil", "socket", "ctypes", "importlib",
    "pathlib", "multiprocessing", "threading", "requests", "urllib",
    "http", "ftplib", "smtplib", "pickle", "marshal", "builtins",
}


def _blank_stdout() -> io.StringIO:
    return io.StringIO()


# =====================================================================
# Python 适配器
# =====================================================================

PY_SAFETY_PRELUDE = r"""
import json, sys, math, traceback, io, contextlib

_FORBIDDEN = __FORBIDDEN__
_write = sys.stdout.write
_dumps = json.dumps

# 安全边界：不清理 sys.modules（那会连解释器自身的 stdout 一起弄坏），
# 而是在 exec 的 globals 里放一个受限的 __import__，从导入入口拦截。
_real_import = __import__


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = str(name).split('.')[0]
    if level == 0 and root in _FORBIDDEN:
        raise ImportError('沙箱拒绝导入模块：%s' % root)
    return _real_import(name, globals, locals, fromlist, level)


_globals = {'__name__': '__zhixun_main__', '__file__': 'student_code.py',
            '__builtins__': __builtins__}
_buf = io.StringIO()
_err = None
_globals['__import__'] = _guarded_import
try:
    with contextlib.redirect_stdout(_buf):
        exec(compile(_SOURCE, 'student_code.py', 'exec'), _globals)
except BaseException:
    _err = traceback.format_exc()
finally:
    _globals.pop('__import__', None)

_print = print
_result = {'stdout': _buf.getvalue(), 'error': _err, 'tests': [], 'module': {}}
for _k, _v in _globals.items():
    if _k.startswith('_'):
        continue
    if callable(_v) or isinstance(_v, (int, float, str, list, dict, tuple, set, bool)) or _v is None:
        try:
            json.dumps(_v)
            _result['module'][_k] = _v
        except Exception:
            if callable(_v):
                _result['module'][_k] = '<callable:%s>' % _k

_fn = _globals.get('solve')
if _err is None and not callable(_fn):
    _err = 'AssertionError: 未找到 solve(...) 函数——请把计算过程写进 solve 函数，便于逐项验证'

# 关键：_err 是在上面才可能被赋值的，必须回写进 _result，
# 否则"缺 solve 函数"这类失败会以 error=null 的形式静默返回（曾经的 bug）。
_result['error'] = _err

if _err is None:
    for _case in __CASES__:
        _entry = {'name': _case['name'], 'ok': False, 'expected': _case['expected'], 'actual': None}
        try:
            _got = _fn(*_case['args'])
            if isinstance(_got, float):
                _got = float(_got)
            _entry['actual'] = _got
            _exp = _case['expected']
            if isinstance(_got, (int, float)) and isinstance(_exp, (int, float)):
                _entry['ok'] = math.isclose(float(_got), float(_exp), rel_tol=1e-6, abs_tol=1e-9)
            else:
                _entry['ok'] = (_got == _exp)
        except BaseException:
            _entry['actual'] = None
            _entry['trace'] = traceback.format_exc().splitlines()[-1]
        _result['tests'].append(_entry)

_write('@@ZHIXUN@@' + _dumps(_result, ensure_ascii=False, default=str))
"""


def _safe_imports(source: str) -> list[str]:
    """静态检查：返回被禁用的导入模块名（不执行代码）."""
    bad: list[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return bad
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in PY_FORBIDDEN:
                    bad.append(root)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in PY_FORBIDDEN:
                bad.append(root)
    return sorted(set(bad))


def _static_precedence_flags(source: str) -> list[dict]:
    """AST 级：检查同一个算术链里是否混用了不同优先级的运算而没有括号。

    这是"可验证归因"的第一层——不依赖任何模型判断。
    规则：一个二元算术节点，只要它的左/右子树里出现了不同优先级的运算
    （乘除 vs 加减），就说明书写顺序与直觉读法不一致：
    学生往往按"从左往右"读，而语言按优先级结合。
    """
    flags: list[dict] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return flags

    HIGH = (ast.Mult, ast.Div, ast.Mod, ast.FloorDiv)
    LOW = (ast.Add, ast.Sub)

    def op_class(op):
        if isinstance(op, HIGH):
            return "high"
        if isinstance(op, LOW):
            return "low"
        return None

    def collect(node, kinds, lines):
        """收集子树里所有算术运算的优先级类别."""
        for sub in ast.walk(node):
            if isinstance(sub, ast.BinOp):
                k = op_class(sub.op)
                if k:
                    kinds.add(k)
                    lines.append(getattr(sub, "lineno", None))
        return kinds

    seen = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp):
            continue
        # 只看"链的根"：自身是低优先级运算，且子树里混入了另一种优先级
        if op_class(node.op) != "low":
            continue
        kinds = {op_class(node.op)}
        lines = [getattr(node, "lineno", None)]
        collect(node.left, kinds, lines)
        collect(node.right, kinds, lines)
        if len(kinds) < 2:
            continue
        # 已经用括号显式分组过的不算（有括号时，该子表达式自身就是链的根）
        if isinstance(node.left, ast.BinOp) and op_class(node.left.op) == "high":
            seg = ast.get_source_segment(source, node.left) or ""
            if seg.strip().startswith("("):
                continue
        line = getattr(node, "lineno", None)
        if line in seen:
            continue
        seen.add(line)
        seg = (ast.get_source_segment(source, node) or "").strip()
        flags.append({
            "id": "py_mixed_precedence",
            "cet": "CET-1",
            "note": "同一算式里混用了乘除与加减且未加括号：乘除会先算（%s）" % seg[:60],
            "line": line,
            "weight": 0.88,
        })
    return flags


def run_python(task: dict, code: str) -> dict:
    started = time.time()
    errors = _safe_imports(code)
    if errors:
        return {
            "ok": False,
            "stdout": "",
            "stderr": "沙箱拒绝：学生代码中出现了被禁止的模块导入 %s（实训沙箱不允许文件/网络/进程操作）"
                      % ", ".join(errors),
            "error_kind": "ENV",
            "evidence_span": None,
            "tests": {"total": len(task["tests"]), "passed": 0, "failed": len(task["tests"]), "detail": []},
            "static_hints": [],
            "duration_ms": int((time.time() - started) * 1000),
        }

    cases = [
        {"name": t["name"], "args": t.get("args", []), "expected": t.get("expected")}
        for t in task["tests"]
    ]
    prelude = PY_SAFETY_PRELUDE.replace(
        "__FORBIDDEN__", repr(PY_FORBIDDEN)
    ).replace(
        "__CASES__", json.dumps(cases, ensure_ascii=False)
    )
    script = "_SOURCE = " + repr(code) + "\n" + prelude

    tmpdir = tempfile.mkdtemp(prefix="zhixun_")
    path = os.path.join(tmpdir, "harness.py")
    # 必须显式指定 UTF-8：默认编码在中文 Windows 下是 GBK，
    # 会把学生代码里的中文注释/字符串写坏，导致沙箱"静默失败"。这是曾经的 bug 源头。
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(script)

    env = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONHASHSEED": "0",
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "PATH": os.environ.get("PATH", ""),
        "TEMP": tmpdir,
        "TMP": tmpdir,
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-I", path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
            env=env,
            cwd=tmpdir,
        )
        raw = proc.stdout or ""
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "stdout": "",
            "stderr": "运行超时：代码执行超过 12 秒，已强制中断（可能是死循环或过大的计算量）",
            "error_kind": "CET-6",
            "evidence_span": None,
            "tests": {"total": len(task["tests"]), "passed": 0, "failed": len(task["tests"]), "detail": []},
            "static_hints": _static_precedence_flags(code),
            "duration_ms": int((time.time() - started) * 1000),
        }

    payload = None
    if "@@ZHIXUN@@" in raw:
        tail = raw.split("@@ZHIXUN@@", 1)[1]
        try:
            payload = json.loads(tail)
        except json.JSONDecodeError:
            payload = None
    if payload is None:
        # 连 harness 都没跑完（例如解释器级错误）
        stderr = (proc.stderr or raw or "运行失败").strip()
        return {
            "ok": False,
            "stdout": "",
            "stderr": _clean(stderr),
            "error_kind": _guess_kind(stderr),
            "evidence_span": _locate_python(stderr, code),
            "tests": {"total": len(task["tests"]), "passed": 0, "failed": len(task["tests"]), "detail": []},
            "static_hints": _static_precedence_flags(code),
            "duration_ms": int((time.time() - started) * 1000),
        }

    detail = payload.get("tests", [])
    passed = sum(1 for d in detail if d.get("ok"))
    total = len(detail)
    err = payload.get("error")
    span = _locate_python(err, code) if err else None
    kind = _guess_kind(err or "") if err else None

    # 运行期错误 + 静态特征都作为归因输入
    hints = _static_precedence_flags(code)
    ok = (err is None) and passed == total and total > 0

    # 断言失败时没有 traceback，span 会为空；此时用静态特征的行号补上定位
    # （否则教师端/学生端会显示"第 1 行"，看起来像瞎指）
    if span is None and hints:
        first = next((h for h in hints if h.get("line")), None)
        if first:
            lines = code.splitlines()
            ln = first["line"]
            span = {
                "file": "student_code.py",
                "line_start": ln,
                "line_end": ln,
                "snippet": lines[ln - 1].strip() if 1 <= ln <= len(lines) else "",
                "raw": first.get("note", ""),
            }

    # 注意：错误分支与正常分支必须共享同一份 hints。
    # （这里曾在 if/else 两条路径上各自计算，导致某条路径丢失静态特征。）
    stderr_text = _clean(err) if err else ""
    if not err and passed != total:
        first = next((d for d in detail if not d.get("ok")), None)
        if first:
            stderr_text = "断言失败：%s 期望 %s，实际 %s" % (
                first["name"], first.get("expected"), first.get("actual"),
            )

    return {
        "ok": ok,
        "stdout": (payload.get("stdout") or "").strip(),
        "stderr": stderr_text,
        "error_kind": kind,
        "evidence_span": span,
        "tests": {"total": total, "passed": passed, "failed": total - passed, "detail": detail},
        "static_hints": hints,
        "duration_ms": int((time.time() - started) * 1000),
    }


def _clean(text: str) -> str:
    text = re.sub(r'File "[^"]*harness\.py"', 'File "student_code.py"', text)
    text = re.sub(r'File "[^"]*student_code\.py"', 'File "student_code.py"', text)
    text = text.replace(", in <module>", "")
    lines = [ln for ln in text.strip().splitlines() if "harness.py" not in ln]
    return "\n".join(lines).strip()


def _guess_kind(stderr: str) -> str | None:
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Warning|Interrupt))", stderr or "")
    if m:
        return m.group(1)
    if "断言失败" in (stderr or ""):
        return "AssertionError"
    return None


def _locate_python(stderr: str, code: str) -> dict | None:
    """从 traceback 中提取出错行号与片段（可验证定位，不是模型猜的）."""
    if not stderr:
        return None
    lines = code.splitlines()
    m = re.search(r'File "student_code\.py", line (\d+)', stderr)
    line_no = int(m.group(1)) if m else None
    if line_no is None:
        m = re.search(r"line (\d+)", stderr)
        line_no = int(m.group(1)) if m else None
    snippet = ""
    if line_no and 1 <= line_no <= len(lines):
        snippet = lines[line_no - 1].strip()
    return {
        "file": "student_code.py",
        "line_start": line_no,
        "line_end": line_no,
        "snippet": snippet,
        "raw": stderr.strip().splitlines()[-1] if stderr.strip() else "",
    }


# =====================================================================
# SQL 适配器
# =====================================================================

SQL_FORBIDDEN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|ATTACH|PRAGMA|VACUUM|REPLACE)\b", re.I
)


def _normalize_rows(rows) -> list[list]:
    out = []
    for row in rows:
        vals = []
        for v in row:
            if isinstance(v, float) and math.isclose(v, round(v), abs_tol=1e-9):
                vals.append(round(v))
            else:
                vals.append(v)
        out.append(vals)
    return out


def _sql_parse_error_cet(msg: str) -> str:
    low = msg.lower()
    if "no such column" in low:
        return "no_such_column"
    if "no such table" in low:
        return "no_such_table"
    if "ambiguous" in low:
        return "ambiguous_column"
    if "misuse of aggregate" in low:
        return "misuse_of_aggregate"
    if "datatype mismatch" in low:
        return "datatype_mismatch"
    if "syntax error" in low or "incomplete input" in low:
        return "wrong_ordering"
    return "wrong_ordering"


def run_sql(task: dict, code: str) -> dict:
    started = time.time()
    sql = (code or "").strip().rstrip(";")
    static = _sql_static_flags(sql)

    def _fail(msg: str, kind: str) -> dict:
        return {
            "ok": False,
            "stdout": "",
            "stderr": msg,
            "error_kind": kind,
            "evidence_span": _locate_sql(sql, msg),
            "tests": {"total": 1, "passed": 0, "failed": 1, "detail": []},
            "static_hints": static,
            "duration_ms": int((time.time() - started) * 1000),
        }

    if not sql:
        return _fail("查询为空：请写出 SELECT 语句", "wrong_ordering")
    if SQL_FORBIDDEN.search(sql):
        return _fail("沙箱拒绝：实训沙箱只允许 SELECT 查询，不允许修改数据的语句", "ENV")
    if not re.match(r"^\s*(SELECT|WITH)\b", sql, re.I):
        return _fail("查询必须以 SELECT 或 WITH 开头", "wrong_ordering")
    if sql.count("(") != sql.count(")"):
        return _fail("括号不配对：请检查条件分组", "wrong_ordering")

    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(DEMO_SCHEMA_SQL)
        cur = conn.execute(sql)
        rows = _normalize_rows(cur.fetchall())
        cols = [d[0] for d in (cur.description or [])]
    except sqlite3.Error as exc:
        return _fail("SQL 执行错误：%s" % exc, _sql_parse_error_cet(str(exc)))
    finally:
        conn.close()

    expected = _normalize_rows(task.get("reference_rows", []))
    rows_sorted = sorted(rows, key=lambda r: str(r))
    exp_sorted = sorted(expected, key=lambda r: str(r))
    ok = rows_sorted == exp_sorted

    detail = [{
        "name": "结果集比对",
        "ok": ok,
        "expected": exp_sorted,
        "actual": rows_sorted,
    }]

    stderr = ""
    kind = None
    if not ok:
        kind = "row_count_mismatch" if len(rows) != len(expected) else "wrong_ordering"
        stderr = "结果集不符：期望 %d 行，实际 %d 行" % (len(expected), len(rows))

    # 结果集差异 → 反哺静态特征（基数膨胀）
    hints = list(static)
    if not ok:
        has_join = bool(re.search(r"\bJOIN\b", sql, re.I))
        has_count_star = bool(re.search(r"COUNT\s*\(\s*\*\s*\)", sql, re.I))
        # 计数类任务的"基数膨胀"往往表现为：同样 1 行结果，但数值被放大（同一条业务数据被重复计数）
        value_mismatch = (
            len(rows) == len(expected) == 1
            and len(rows[0]) == len(expected[0])
            and any(isinstance(a, (int, float)) and isinstance(b, (int, float)) and a != b
                    for a, b in zip(rows[0], expected[0]))
        )
        if has_join and has_count_star and (len(rows) > len(expected) or value_mismatch):
            hints.append({
                "id": "sql_row_fanout",
                "cet": "CET-5",
                "note": "连接后计数出现基数膨胀：同一个业务实体被明细行重复计数",
                "weight": 0.85,
            })

    stdout = "返回 %d 行：%s" % (len(rows), json.dumps(rows_sorted, ensure_ascii=False))
    return {
        "ok": ok,
        "stdout": stdout,
        "stderr": stderr,
        "error_kind": kind,
        "evidence_span": _locate_sql(sql, stderr or ""),
        "tests": {"total": 1, "passed": 1 if ok else 0, "failed": 0 if ok else 1, "detail": detail},
        "static_hints": hints,
        "columns": cols,
        "duration_ms": int((time.time() - started) * 1000),
    }


def _sql_static_flags(sql: str) -> list[dict]:
    """SQL 静态特征：WHERE 中 AND/OR 的分组情况（可验证，不依赖模型）."""
    flags: list[dict] = []
    m = re.search(r"\bWHERE\b(.*?)(?:\bGROUP\b|\bORDER\b|\bLIMIT\b|$)", sql, re.I | re.S)
    if not m:
        return flags
    where = m.group(1)
    if re.search(r"\bOR\b", where, re.I) and re.search(r"\bAND\b", where, re.I):
        if "(" not in where:
            flags.append({
                "id": "sql_or_and_ungrouped",
                "cet": "CET-1",
                "note": "WHERE 中同时出现 OR 与 AND 且没有分组括号——AND 会先于 OR 结合，条件被分成另外两组",
                "weight": 0.92,
            })
    return flags


def _locate_sql(sql: str, msg: str) -> dict:
    lines = sql.splitlines()
    line_no = None
    m = re.search(r"line (\d+)", msg or "")
    if m:
        line_no = int(m.group(1))
    if line_no is None:
        for idx, ln in enumerate(lines, 1):
            if re.search(r"\bWHERE\b", ln, re.I):
                line_no = idx
                break
    snippet = lines[line_no - 1].strip() if line_no and line_no <= len(lines) else ""
    return {
        "file": "query.sql",
        "clause": "WHERE" if re.search(r"\bWHERE\b", sql, re.I) else "SELECT",
        "line_start": line_no,
        "line_end": line_no,
        "snippet": snippet,
        "raw": (msg or "").strip().splitlines()[-1] if msg else "",
    }


# =====================================================================
# 分发
# =====================================================================

ADAPTERS = {
    "python": run_python,
    "sql": run_sql,
}


def run(env: str, task: dict, code: str) -> dict:
    if env not in ADAPTERS:
        raise ValueError("未知实训环境：%s" % env)
    return ADAPTERS[env](task, code)
