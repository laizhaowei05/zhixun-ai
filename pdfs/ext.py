import sys, re
from pypdf import PdfReader
for name in ["oneclick","companions"]:
    p = r"C:\Users\L\Desktop\lzw\pdfs\%s.pdf" % name
    r = PdfReader(p)
    txt = "\n".join((pg.extract_text() or "") for pg in r.pages)
    out = r"C:\Users\L\Desktop\lzw\pdfs\%s.txt" % name
    open(out,"w",encoding="utf-8").write(txt)
    print(name, "pages=", len(r.pages), "chars=", len(txt))
