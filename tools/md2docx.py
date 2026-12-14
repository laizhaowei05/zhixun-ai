"""将计划书 Markdown 转为 docx（仅支持本项目用到的语法子集）。"""
import os
import re
import sys
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(_ROOT, "01_计划书_智训_初赛版.md")
DST = os.path.join(_ROOT, "01_计划书_智训_初赛版.docx")


def add_runs(par, text):
    """处理 **粗体** 与 `代码`。"""
    for piece in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not piece:
            continue
        if piece.startswith("**") and piece.endswith("**"):
            run = par.add_run(piece[2:-2])
            run.bold = True
        elif piece.startswith("`") and piece.endswith("`"):
            run = par.add_run(piece[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0xB0, 0x30, 0x30)
        else:
            par.add_run(piece)


def main():
    lines = open(SRC, encoding="utf-8").read().split("\n")
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(10.5)
    style.paragraph_format.space_after = Pt(4)

    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        stripped = line.strip()

        # 表格
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not re.match(r"^[\s:\-]+$", "".join(cells)):
                    rows.append(cells)
                i += 1
            cols = max(len(r) for r in rows)
            table = doc.add_table(rows=0, cols=cols)
            table.style = "Table Grid"
            for r_idx, row in enumerate(rows):
                cells = table.add_row().cells
                for c_idx in range(cols):
                    txt = row[c_idx] if c_idx < len(row) else ""
                    par = cells[c_idx].paragraphs[0]
                    par.paragraph_format.space_after = Pt(0)
                    add_runs(par, txt)
                    for run in par.runs:
                        run.font.size = Pt(9)
                        if r_idx == 0:
                            run.bold = True
            doc.add_paragraph()
            continue

        # 代码块
        if stripped.startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            for b in buf:
                par = doc.add_paragraph()
                par.paragraph_format.space_after = Pt(0)
                par.paragraph_format.left_indent = Pt(10)
                run = par.add_run(b)
                run.font.name = "Consolas"
                run.font.size = Pt(9)
            doc.add_paragraph()
            continue

        if not stripped:
            i += 1
            continue

        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[level:].strip()
            h = doc.add_heading(level=min(level, 4))
            add_runs(h, text)
            for run in h.runs:
                run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
            i += 1
            continue

        if stripped.startswith("---"):
            doc.add_paragraph()
            i += 1
            continue

        if stripped.startswith(">"):
            par = doc.add_paragraph()
            par.paragraph_format.left_indent = Pt(16)
            add_runs(par, stripped.lstrip("> ").strip())
            for run in par.runs:
                run.italic = True
            i += 1
            continue

        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m:
            par = doc.add_paragraph(style="List Number")
            add_runs(par, m.group(2))
            i += 1
            continue

        if stripped.startswith("- "):
            par = doc.add_paragraph(style="List Bullet")
            add_runs(par, stripped[2:])
            i += 1
            continue

        par = doc.add_paragraph()
        add_runs(par, stripped)
        i += 1

    doc.save(DST)
    print("saved:", DST)


if __name__ == "__main__":
    sys.exit(main())
