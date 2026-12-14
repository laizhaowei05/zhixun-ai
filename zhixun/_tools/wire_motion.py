"""把动效库接入三个 HTML 页面（在 api.js 之前加载库，在业务脚本之前加载 motion.js）。"""
import io
import os

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")

LIBS = """<script src="lib/gsap.min.js"></script>
<script src="lib/anime.min.js"></script>
<script src="lib/lottie.min.js"></script>
<script src="js/api.js"></script>"""

PAGES = {
    "index.html": [
        ('<script src="js/api.js"></script>', LIBS),
        ('<script src="js/ui.js"></script>', '<script src="js/ui.js"></script>\n<script src="js/motion.js"></script>'),
    ],
    "student.html": [
        ('<script src="js/api.js"></script>', LIBS),
        ('<script src="js/student.js"></script>', '<script src="js/motion.js"></script>\n<script src="js/student.js"></script>'),
    ],
    "teacher.html": [
        ('<script src="js/api.js"></script>', LIBS),
        ('<script src="js/teacher.js"></script>', '<script src="js/motion.js"></script>\n<script src="js/teacher.js"></script>'),
    ],
}

for name, reps in PAGES.items():
    path = os.path.join(STATIC, name)
    src = io.open(path, encoding="utf-8").read()
    for old, new in reps:
        n = src.count(old)
        if n != 1:
            print("[SKIP] %s 命中 %d: %s" % (name, n, old[:48]))
            continue
        src = src.replace(old, new)
        print("[OK]   %s ← %s" % (name, old[:48]))
    io.open(path, "w", encoding="utf-8", newline="").write(src)

print("\n=== 各页面脚本顺序确认 ===")
for name in PAGES:
    src = io.open(os.path.join(STATIC, name), encoding="utf-8").read()
    order = [l.strip() for l in src.splitlines() if "<script src=" in l]
    print("%s:" % name)
    for line in order:
        print("   " + line)
