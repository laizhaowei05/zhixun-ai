"""前端/后端静态联调校验（不需要浏览器）.

检查三件事：
  A. JS 里用到的每一个 类名/ID/选择器，是否在 HTML 或 CSS 里真实存在（防止"查不到元素→整块不渲染"）
  B. HTML 引用的静态资源是否都存在
  C. JS 里访问的接口字段，是否都能在后端源码/契约里找到
"""

from __future__ import annotations

import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")
JS_DIR = os.path.join(STATIC, "js")
CSS_DIR = os.path.join(STATIC, "css")
APP_DIR = os.path.join(ROOT, "app")

problems: list[str] = []
ok_count = 0


def read(path: str) -> str:
    return io.open(path, encoding="utf-8").read()


def ok(msg: str) -> None:
    global ok_count
    ok_count += 1
    print("  [OK]  " + msg)


def bad(msg: str) -> None:
    problems.append(msg)
    print("  [BAD] " + msg)


js_files = {n: read(os.path.join(JS_DIR, n)) for n in sorted(os.listdir(JS_DIR))}
html_files = {n: read(os.path.join(STATIC, n)) for n in sorted(os.listdir(STATIC)) if n.endswith(".html")}
css_all = "\n".join(read(os.path.join(CSS_DIR, n)) for n in os.listdir(CSS_DIR))
app_all = "\n".join(read(os.path.join(APP_DIR, n)) for n in os.listdir(APP_DIR) if n.endswith(".py"))
spec = read(os.path.join(ROOT, "PROTO_SPEC.md"))

print("=" * 74)
print("A. JS 选择器 ↔ HTML/CSS 实体")
print("=" * 74)
selector_pat = re.compile(r"""(?:querySelector|querySelectorAll|closest|matches)\(\s*['"`]([^'"`]+)['"`]""")
id_pat = re.compile(r"""getElementById\(\s*['"`]([^'"`]+)['"`]""")

for name, src in js_files.items():
    sels = set(selector_pat.findall(src))
    ids = set(id_pat.findall(src))
    for sel in sorted(sels):
        # 只校验最后一段类名/ID（前缀可能是 :scope、父级等）
        tokens = re.findall(r"[.#]([A-Za-z][\w-]*)", sel)
        if not tokens:
            continue
        missing = [t for t in tokens if (t not in css_all and
                                        not any(t in h for h in html_files.values()))]
        if missing:
            bad("%s 选择器 '%s' 的 %s 在 HTML 与 CSS 中都不存在" % (name, sel, missing))
        else:
            ok("%s 选择器 '%s'" % (name, sel))
    for i in sorted(ids):
        if any(('id="%s"' % i) in h for h in html_files.values()):
            ok("%s getElementById('%s')" % (name, i))
        else:
            bad("%s getElementById('%s') 在 HTML 中不存在" % (name, i))

print()
print("=" * 74)
print("B. HTML 引用的静态资源")
print("=" * 74)
for name, src in html_files.items():
    for ref in re.findall(r"""(?:src|href)=["']([^"'#?]+)["']""", src):
        if ref.startswith(("http", "//", "data:", "mailto:")):
            bad("%s 引用了外部资源：%s" % (name, ref))
            continue
        target = os.path.join(STATIC, ref.lstrip("/"))
        if os.path.exists(target):
            ok("%s → %s" % (name, ref))
        else:
            bad("%s 引用了不存在的资源：%s" % (name, ref))

print()
print("=" * 74)
print("C. JS 访问的接口路径与响应字段")
print("=" * 74)
api_paths = set(re.findall(r"""['"`](/api/[^'"`?\s]*)""", js_files.get("api.js", "")))
for p in sorted(api_paths):
    if p in app_all or p.rstrip("/") in app_all:
        ok("接口 %s 已在后端实现" % p)
    else:
        bad("接口 %s 在 app/*.py 中未找到" % p)

# 关键响应字段：前端读取的字段名必须在后端源码里出现过
fields = [
    "intervention", "level_name", "blocked_slots", "violations", "prevention",
    "state_after", "rail_event", "budget_left", "max_level", "coverage", "dependency",
    "independence_index", "repeat_error_rate", "cet_distribution", "needs_human",
    "cross_system", "advice", "strictness", "cet_detected", "independent_fix_rate",
    "cross_system_links", "avg_level", "evidence_span", "static_hints", "why",
    "test_mode", "ai_locked", "gate_note", "sources", "variant_of", "classes",
]
for f in fields:
    if f in app_all:
        ok("字段 %s 后端已产出" % f)
    else:
        bad("字段 %s 后端源码中未出现（前端会拿到 undefined）" % f)

print()
print("=" * 74)
print("D. 契约一致性（前端是否用了服务端不返回的字段写法）")
print("=" * 74)
for probe, note in [
    ("run.signals.evidence_span", "定位信息"),
    ("tests.detail", "单元测试明细"),
    ("kdp.index", "决策点进度"),
    ("cet.primary", "归因主类型"),
    ("why.rule", "选级依据"),
]:
    tail = probe.split(".")[-1]
    if tail in app_all:
        ok("%s（%s）后端有对应字段" % (probe, note))
    else:
        bad("%s（%s）后端缺少字段 %s" % (probe, note, tail))

print()
print("=" * 74)
print("汇总：通过 %d 项，问题 %d 项" % (ok_count, len(problems)))
print("=" * 74)
for p in problems:
    print(" - " + p)
sys.exit(1 if problems else 0)
