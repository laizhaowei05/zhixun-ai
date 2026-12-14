"""找出项目里的"定义了但没人用"的符号（只做体检，不改任何东西）。

方法：抽出 Python/JS 的函数、常量、CSS 类名，再统计它们在别处的引用次数。
"""

from __future__ import annotations

import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
STATIC = os.path.join(ROOT, "static")


def read(p: str) -> str:
    return io.open(p, encoding="utf-8").read()


py_files = {}
for n in sorted(os.listdir(APP)):
    if n.endswith(".py"):
        py_files[n] = read(os.path.join(APP, n))
for n in ("serve.py", "selftest.py", "verify_demo.py", "demo_tour.py"):
    py_files[n] = read(os.path.join(ROOT, n))
py_all = "\n".join(py_files.values())

js_files = {}
for n in sorted(os.listdir(os.path.join(STATIC, "js"))):
    js_files[n] = read(os.path.join(STATIC, "js", n))
js_all = "\n".join(js_files.values())
html_all = "\n".join(read(os.path.join(STATIC, n)) for n in os.listdir(STATIC) if n.endswith(".html"))
css_all = "\n".join(read(os.path.join(STATIC, "css", n)) for n in os.listdir(os.path.join(STATIC, "css")))

print("=" * 74)
print("A. Python：定义了但除定义处外没有其他引用")
print("=" * 74)
for name, src in py_files.items():
    defs = re.findall(r"^(?:def|class)\s+([A-Za-z_]\w*)", src, re.M)
    defs += re.findall(r"^([A-Z][A-Z0-9_]{2,})\s*[:=]", src, re.M)          # 常量
    defs += re.findall(r"^([a-z_]\w*)\s*:\s*dict\[", src, re.M)              # 模块级字典
    defs += re.findall(r"^([A-Za-z_]\w*)\s*=\s*\{", src, re.M)
    for d in sorted(set(defs)):
        # 统计"在别处"的出现次数（本文件内减去定义那一行）
        total = len(re.findall(r"\b%s\b" % re.escape(d), py_all))
        self_use = len(re.findall(r"\b%s\b" % re.escape(d), src))
        if total <= 1 or (self_use <= 1 and total <= 1):
            print("  [没人用] %-14s %s" % (name, d))
        elif self_use <= 1 and total > 1:
            pass

print()
print("=" * 74)
print("B. Python：同文件内的函数是否被调用")
print("=" * 74)
for name, src in py_files.items():
    for fn in sorted(set(re.findall(r"^def\s+([a-z_]\w*)", src, re.M))):
        if fn.startswith("__"):
            continue
        body = re.sub(r"^def\s+%s\b" % re.escape(fn), "", src, count=1, flags=re.M)
        calls = len(re.findall(r"\b%s\s*\(" % re.escape(fn), body))
        exported = fn in py_all and len(re.findall(r"\b%s\s*\(" % re.escape(fn), py_all)) > calls
        if calls == 0 and not exported:
            print("  [只在定义处出现] %-14s %s()" % (name, fn))

print()
print("=" * 74)
print("C. JS：导出/定义的函数是否被调用")
print("=" * 74)
for name, src in js_files.items():
    for fn in sorted(set(re.findall(r"function\s+([A-Za-z_]\w*)\s*\(", src))):
        body = re.sub(r"function\s+%s\s*\(" % re.escape(fn), "function X(", src, count=1)
        calls = len(re.findall(r"\b%s\s*\(" % re.escape(fn), body))
        if calls == 0:
            print("  [%s 内未被调用] %s()" % (name, fn))
    # 导出的方法（xx: fn 形式）是否被任何 JS 调用
    for m in re.finditer(r"^\s{2,}([a-zA-Z]\w*):\s*([a-zA-Z]\w*),?\s*$", src, re.M):
        api_name = m.group(1)
        if len(re.findall(r"\.%s\s*\(" % re.escape(api_name), js_all)) == 0:
            print("  [%s 导出但无人调用] .%s()" % (name, api_name))

print()
print("=" * 74)
print("D. CSS：定义了但 HTML/JS 都没用的类")
print("=" * 74)
css_classes = set()
for m in re.finditer(r"\.([a-zA-Z][\w-]*)", css_all):
    css_classes.add(m.group(1))
used = set()
for m in re.finditer(r"class(?:Name)?\s*[:=]\s*['\"]([^'\"]+)['\"]", js_all):
    used.update(m.group(1).split())
for m in re.finditer(r"classList\.(?:add|remove|toggle|contains)\(\s*['\"]([\w-]+)", js_all):
    used.add(m.group(1))
for m in re.finditer(r'class="([^"]+)"', html_all):
    used.update(m.group(1).split())
for m in re.finditer(r"className:\s*'([^']+)'", js_all):
    used.update(m.group(1).split())
unused = sorted(c for c in css_classes - used if not c.startswith(("is-", "has-", "level-", "env-", "seg-", "tok-", "ladder-", "rail-", "kdp-", "t-", "zx-")))
print("  CSS 类总数 %d，未被引用的 %d 个：" % (len(css_classes), len(unused)))
for u in unused:
    print("     ." + u)

print()
print("=" * 74)
print("E. HTML 里定义了但 JS 从不读取的 id")
print("=" * 74)
for page in ("student.html", "teacher.html", "index.html"):
    src = read(os.path.join(STATIC, page))
    ids = re.findall(r'id="([^"]+)"', src)
    for i in sorted(set(ids)):
        if i in js_all:
            continue
        if i in ("zx-grain", "zx-class-list", "help-drawer", "help-backdrop"):   # SVG/CSS 引用
            continue
        print("  [%s] #%s 没有任何 JS 读取" % (page, i))

print()
print("=" * 74)
print("F. 后端定义了但接口从不使用的字段/端点")
print("=" * 74)
main_src = py_files.get("main.py", "")
routes = re.findall(r'@app\.(get|post|put)\("([^"]+)"', main_src)
for method, path in routes:
    if "/api/" not in path:
        continue
    calls = len(re.findall(re.escape(path.split("<")[0]).replace(r"\/", "/"), js_all))
    if calls == 0:
        print("  [前端从未调用] %-4s %s" % (method.upper(), path))
