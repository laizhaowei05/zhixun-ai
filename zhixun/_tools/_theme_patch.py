"""白底换肤收尾：把用 --bg 混出来的"白色阴影"改成深色投影令牌。"""
import io
import os

CSS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "css")

FIXES = {
    "base.css": [
        (
            "box-shadow: 0 14px 30px color-mix(in srgb, var(--bg) 78%, transparent); /* 浮层允许投影 */",
            "box-shadow: var(--shadow-2); /* 白底：投影必须用深色令牌，用 --bg 混出来等于没有阴影 */",
        ),
        (
            "box-shadow: 0 16px 34px color-mix(in srgb, var(--bg) 80%, transparent);",
            "box-shadow: var(--shadow-3);",
        ),
        (
            "border-color: var(--accent); color: var(--bg); font-weight: 600;",
            "border-color: var(--accent); color: #FFFFFF; font-weight: 600;",
        ),
        (
            "background: color-mix(in srgb, var(--bg) 74%, transparent);",
            "background: color-mix(in srgb, var(--surface-1) 86%, transparent);",
        ),
        (
            "background: color-mix(in srgb, var(--bg) 88%, transparent);",
            "background: color-mix(in srgb, var(--surface-1) 88%, transparent);",
        ),
    ],
    "components.css": [
        (
            "  color-mix(in srgb, var(--bg) 92%, transparent);",
            "  color-mix(in srgb, var(--surface-1) 92%, transparent);",
        ),
    ],
}

for name, reps in FIXES.items():
    path = CSS + "\\" + name
    src = io.open(path, encoding="utf-8").read()
    for old, new in reps:
        n = src.count(old)
        if n == 0:
            print("[SKIP] %s 未命中: %s" % (name, old.strip()[:58]))
            continue
        src = src.replace(old, new)
        print("[OK]   %s x%d: %s" % (name, n, old.strip()[:58]))
    io.open(path, "w", encoding="utf-8", newline="").write(src)
print("done")
