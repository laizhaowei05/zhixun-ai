"""任务库一致性校验（每次改动 lessons.py 后必须运行）.

校验规则：
  1. 每个任务的 starter 必须**失败**（否则内置的典型错误没被触发）；
  2. 每个任务的 reference 必须**通过**（否则题目本身是错的）；
  3. starter 必须能产出可验证的归因信号（CET 不为空或 hints 不为空）；
  4. SQL 任务的 reference_rows 必须与参考解实际返回一致；
  5. "优先级"类题目必须保证：加括号与不加括号的结果**不同**（否则题目失去诊断价值）。
"""

from __future__ import annotations

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import diagnose, lessons  # noqa: E402
from app.adapters import run as ar  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def norm_rows(rows) -> list[list[str]]:
    """把结果集规范化为可比较的形式（sqlite 返回 tuple 且整数会变成 float）."""
    out = []
    for row in rows:
        vals = []
        for v in row:
            if isinstance(v, float) and v == int(v):
                vals.append(str(int(v)))
            else:
                vals.append(str(v))
        out.append(vals)
    return sorted(out)


def main() -> int:
    for tid, task in lessons.ALL_LESSONS.items():
        env = task["env"]
        r_starter = ar(env, task, task["starter"])
        r_ref = ar(env, task, task["reference"])
        diag = diagnose.diagnose(task, task["starter"], r_starter)

        check("%s · starter 应失败" % tid, not r_starter["ok"],
              (r_starter.get("stdout") or "")[:60])
        check("%s · reference 应通过" % tid, r_ref["ok"],
              "%s | %s" % ((r_ref.get("stdout") or "")[:60], (r_ref.get("stderr") or "")[:60]))
        check("%s · starter 有可验证归因信号" % tid,
              bool(diag["primary"]) or bool(r_starter["static_hints"]),
              "cet=%s hints=%s" % (diag["primary"], [h["id"] for h in r_starter["static_hints"]]))

    # 规则 5：优先级题目的"括号必要性"（诊断价值提示，不作为失败判定）
    conn = sqlite3.connect(":memory:")
    conn.executescript(lessons.DEMO_SCHEMA_SQL)
    for tid in ("sql-filter-01", "sql-filter-02", "gate-sql-01"):
        task = lessons.ALL_LESSONS[tid]
        rows_ref = conn.execute(task["reference"].rstrip(";")).fetchall()
        rows_naive = conn.execute(task["starter"].rstrip(";")).fetchall()
        check("%s · reference_rows 与实际一致" % tid,
              norm_rows(rows_ref) == norm_rows(task["reference_rows"]),
              "actual=%s expected=%s" % (rows_ref, task["reference_rows"]))
        check("%s · naive_rows 记录与实际一致" % tid,
              norm_rows(rows_naive) == norm_rows(task["naive_rows"]),
              str(rows_naive))
        same = norm_rows(rows_ref) == norm_rows(rows_naive)
        print("[%s] %s · 括号必要性：参考解 %s / 未加括号 %s"
              % ("注意" if same else "良好", tid, rows_ref, rows_naive))
    conn.close()

    width = max(len(n) for n, _, _ in results)
    bad = 0
    for name, ok, detail in results:
        print("%s %-*s %s" % ("[OK] " if ok else "[BAD]", width, name, detail if not ok else ""))
        if not ok:
            bad += 1
    print("\n共 %d 项，失败 %d 项" % (len(results), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
