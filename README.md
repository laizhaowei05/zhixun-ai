# 「智训」· 跨系统认知错误诊断与自适应干预智能体

> 高职专业实训里，同一个认知漏洞会在 Python、SQL、命令行里反复暴露却无人察觉。
> 「智训」用一套**运行时无关（runtime-agnostic）**的诊断—干预引擎识别它，把"给多少帮助"变成
> 可学习、可调控的策略，并把学生的学习过程转化为教师可直接使用的教学决策依据。

参赛信息：2026 年福建省大学生计算科学与智能创新大赛（竞赛编号 GJS202626）· 指定选题「教育智能体应用」· 高职组。

---

## 仓库内容

| 路径 | 说明 |
|---|---|
| [`zhixun/`](zhixun/) | **可运行原型**：Python + SQL 双实训环境，Flask + 标准库 sqlite3 + 原生 JS，动效库本地化、断网可用 |
| [`zhixun/README.md`](zhixun/README.md) | 运行、演示脚本、验收清单（30 秒启动 → 250 项自查） |
| [`zhixun/PROTO_SPEC.md`](zhixun/PROTO_SPEC.md) | 原型规格：认知错误类型（CET）、干预等级、接口契约 |
| `01_计划书_智训_初赛版.md` / `.docx` | 作品计划书（初赛提交版，v0.9） |
| `ai-tutor-ux-research.md` | AI 学习辅导员交互调研 |
| `竞品界面布局调研.md` | 竞品界面布局调研（界面重排的依据） |
| `pdfs/`、`refs/` | 参考资料：赛事通知、报名表、竞品与文献抽取文本 |
| `shots/` | 界面截图（入口页 / 学生工作台 / 教师决策台） |
| `tools/md2docx.py` | 计划书 Markdown → DOCX 转换脚本 |
| `demo_log.txt` | `demo_tour.py` 跑通完整演示故事线的输出日志 |

---

## 快速开始

需要 Python 3.10+ 与 Flask（`pip install flask`）。

```powershell
cd zhixun
python serve.py --reset     # --reset 重置演示数据（42 名学生）
```

| 入口 | 地址 | 用途 |
|---|---|---|
| 入口页 | http://127.0.0.1:8777/ | 项目定位 + 两个入口 + 3 分钟演示脚本 |
| 学生工作台 | http://127.0.0.1:8777/student.html | 实训 + 分级提示 + 学习档案 |
| 教师决策台 | http://127.0.0.1:8777/teacher.html | 该补讲什么 / 谁要帮忙 / 跨课程同一个洞 |

## 自查（服务运行时，另开一个窗口）

```powershell
cd zhixun
python verify_demo.py                # 演示接口验收（36 项）
python selftest.py                   # 后端端到端自测（61 项）
python _tools\validate_lessons.py    # 任务库一致性（27 项）
python _tools\check_frontend.py      # 前后端静态联调（92 项）
node _tools\check_motion.js          # 动效层健壮性（34 项）
```

合计 250 项检查。Windows 控制台若报 `UnicodeEncodeError`，先 `$env:PYTHONIOENCODING='utf-8'`。

---

## 三个核心机制

1. **跨系统认知归因**：把"这个语言里的这个错误"抽象为"这个学生的这一类认知缺陷"（CET），
   同一缺陷在不同实训环境中被关联、累计、追踪。
2. **决策点自适应干预**：介入时机（关键决策点检测）+ 帮助强度（干预等级 L0–L4）+ 显式帮助预算，
   教师可全局调控严格度；绝不直接给出最终答案。
3. **以实证掌握为终点**：只承认执行器与未受助迁移测试（gate 任务）的正确性信号，
   拒绝"代码跑通即学会"，并用"提示吸收率"反向检测是否在抄。

---

## 说明

- `zhixun/data/*.json` 为**演示用合成数据**，由 `python serve.py --reset` 重新生成，不含真实学生信息。
- 计划书中标有 `【待校核】`、`【待补采】` 的公开数据与校本数据，须在送审前按第五章数据清单逐条落实。
