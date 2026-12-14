import os
import sys, re
from pypdf import PdfReader

PDF_DIR = os.path.dirname(os.path.abspath(__file__))
for name in ["oneclick","companions"]:
    p = os.path.join(PDF_DIR, "%s.pdf" % name)
    r = PdfReader(p)
    txt = "\n".join((pg.extract_text() or "") for pg in r.pages)
    out = os.path.join(PDF_DIR, "%s.txt" % name)
    open(out,"w",encoding="utf-8").write(txt)
    print(name, "pages=", len(r.pages), "chars=", len(txt))
