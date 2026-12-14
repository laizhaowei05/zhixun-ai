"""提取 teacher.js / student.js 中 id('xxx') 形式的元素契约。"""
import io
import os
import re

JS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "js")

for name in ("student.js", "teacher.js"):
    p = os.path.join(JS_DIR, name)
    src = io.open(p, encoding="utf-8").read()
    ids = re.findall(r"""id\(\s*['"]([\w-]+)['"]\s*\)""", src)
    pairs = re.findall(r"""\[\s*['"]([\w-]+)['"]\s*,\s*['"](\w+)['"]\s*\]""", src)
    print("=" * 66)
    print(name)
    print("=" * 66)
    seen = []
    for p1, p2 in pairs:
        if p1 not in seen:
            seen.append(p1)
    print("cache pairs (%d):" % len(seen))
    for i in range(0, len(seen), 4):
        print("   " + "  ".join("%-18s" % s for s in seen[i:i + 4]))
    extra = sorted(set(ids) - set(seen))
    print("\nid() 直接调用但不在 cache 里 (%d): %s" % (len(extra), ", ".join(extra)))
    print()
