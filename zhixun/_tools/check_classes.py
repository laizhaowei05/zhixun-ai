"""校验 JS 运行时创建的类名在 CSS 中都有样式（防止"渲染出来是裸的"）。

做法：从 ui.js / student.js / teacher.js 里抽出类字符串字面量，
过滤出形如 kebab-case 的业务类名，再检查 base.css / components.css 是否定义过。
"""

from __future__ import annotations

import io
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
JS = ["js/ui.js", "js/student.js", "js/teacher.js", "js/editor.js"]
CSS = ["css/base.css", "css/components.css"]

css_text = "\n".join(io.open(os.path.join(ROOT, c), encoding="utf-8").read() for c in CSS)
defined = set(re.findall(r"\.([a-zA-Z][\w-]*)", css_text))

# 页面里出现的类名也算已使用（HTML 可能只用作钩子）
html_text = "\n".join(
    io.open(os.path.join(ROOT, f), encoding="utf-8").read()
    for f in os.listdir(ROOT) if f.endswith(".html")
)

KNOWN_TOKENS = re.compile(r"^(?:[a-z][a-z0-9]*-)+[a-z0-9]+$")
SKIP = {
    # 第三方/非业务串
    "http-equiv", "text-content", "utf-8", "x-www-form-urlencoded",
}

missing = {}
for rel in JS:
    src = io.open(os.path.join(ROOT, rel), encoding="utf-8").read()
    # 只取出现在 className / classList / chip 第二参数 等位置的字面量
    candidates: set[str] = set()
    candidates.update(re.findall(r"""className:\s*['"]([^'"]+)['"]""", src))
    candidates.update(re.findall(r"""classList\.(?:add|remove|toggle)\(\s*['"]([\w-]+)['"]""", src))
    candidates.update(re.findall(r"""chip\([^,]+,\s*['"]([\w-]+)['"]""", src))
    token_pool: set[str] = set()
    for c in candidates:
        for t in re.split(r"\s+", c.strip()):
            if t:
                token_pool.add(t)
    for t in sorted(token_pool):
        if not KNOWN_TOKENS.match(t) or t in SKIP:
            continue
        if t not in defined:
            missing.setdefault(rel, []).append(t)

print("=" * 70)
print("JS 创建但 CSS 未定义的类名")
print("=" * 70)
if not missing:
    print("无 —— 所有运行时类名都有样式。")
for rel, items in missing.items():
    print("%s:" % rel)
    for t in items:
        in_html = ('"%s"' % t) in html_text or (" %s" % t) in html_text
        print("   .%-24s %s" % (t, "（HTML 里用过，可能需要补样式）" if in_html else ""))
print()
print("CSS 已定义类名总数：%d" % len(defined))
