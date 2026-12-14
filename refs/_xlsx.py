import os
import zipfile, re, io

HERE = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(HERE, "baomingbiao.xlsx")
z = zipfile.ZipFile(p)
shared = z.read("xl/sharedStrings.xml").decode("utf-8")
vals = [re.sub(r"<[^>]+>","",v).strip() for v in re.findall(r"<si>(.*?)</si>", shared, re.S)]
txt = "\n".join(v for v in vals if v)
open(os.path.join(HERE, "baomingbiao_strings.txt"),"w",encoding="utf-8").write(txt)
for n in ["xl/worksheets/sheet1.xml","xl/worksheets/sheet2.xml","xl/worksheets/sheet3.xml"]:
    d = z.read(n).decode("utf-8")
    print(n, "len", len(d), "rows", d.count("<row"))
