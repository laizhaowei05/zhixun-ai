import os
import fitz, sys

HERE = os.path.dirname(os.path.abspath(__file__))
doc = fitz.open(os.path.join(HERE, "notice2026.pdf"))
out = []
for i, page in enumerate(doc):
    out.append(f"===== PAGE {i+1} =====")
    out.append(page.get_text("text"))
txt = "\n".join(out)
open(os.path.join(HERE, "notice2026.txt"),"w",encoding="utf-8").write(txt)
print("pages:", len(doc), "chars:", len(txt))
