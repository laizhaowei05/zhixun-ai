# 「智训」原型 冻结规格 v1（FRONTEND CONTRACT — 请勿改动类名与接口）

> 本文件是前端并行开发的冻结契约。所有类名、颜色令牌、接口路径与 JSON 结构一经写入不得变更；
> 需要新增的东西一律**追加**，不得重命名或改变既有语义。

## 0. 项目一句话

高职实训课的**跨系统认知错误诊断与自适应干预引擎**：Python 与 SQL 双环境，同一认知缺陷跨环境关联；
干预分**五档**（L0 观察 + L1 定位 / L2 归因 / L3 局部 / L4 兜底，即"四级干预 + 一档不介入"）；
掌握度只在执行证据下更新。

### 契约补充 v1.1（后端已实现，前端可直接采用）

| 变更 | 位置 | 说明 |
|---|---|---|
| 新增 `max_level` | `GET /api/teacher/overview`、`GET /api/state/<id>` | 服务端给出干预上限，前端**不要自行反推**严格度映射 |
| 新增 `budget_left` | `GET /api/state/<id>` | 帮助预算，学生页首次进入即可显示预算条 |
| 新增接口 | `GET /api/teacher/classes` | `{classes:[{class_id,name,strictness,max_level}]}` |
| control 模式响应补全 | `POST /api/intervene` (mode=control) | 现在同样返回 `run_id` / `run` / `state_after` / `rail_event` / `diagnosis`，供实验对照组留完整日志 |
| `POST /api/next-level` | 请求/响应 | 请求 `{student_id,task_id,code,env?,mode?,level?}`；省略 `level` 时按"历史最高等级+1"；响应同 `/api/intervene` |
| `GET /api/provenance` | 响应 | `{student_id,kp_id,kp_name,note,items:[{id,kp_id,env,task_id,level,ok,detail,coverage_after,at}]}` |
| `GET /api/tasks` | 响应 | `{tasks:[{task_id,env,title,brief,starter,kps:[{kp_id,name}],kdps:[{id,label}],test_mode,variant_of}]}` |
| `POST /api/experiment/mode` | 请求/响应 | 请求 `{student_id,mode}`，响应 `{student_id,mode}`；mode ∈ guided/control/test |

### 前端追加类名（已登记，样式写在 components.css）

`gutter-line`(+`.is-err`)、`tok` / `tok-kw` / `tok-str` / `tok-com` / `tok-num` / `tok-op` / `tok-fn`、
`task-select`、`btn-next`、`cet-seg`。

## 1. 视觉语言（三条身份特征，实现时优先保证）

1. **干预阶梯 Ladder**：竖向 5 级（L0–L4），当前级高亮；严格度收紧时上方级别**物理锁死并变暗**。干预等级 tint 整站温度。
2. **跨系统导轨 Rail**：横向时间轴，同一 CET 在 Python / SQL 的检出点以竖线标出并用连线串起。这是唯一不可替代的视觉符号。
3. **证据可追溯 Provenance**：任何状态数字可点开，看到构成它的**执行证据条目**（不是模型自评）。

## 2. 设计令牌（CSS 变量，写在 `static/css/base.css` 的 `:root`）

```
--bg:#080A0E; --surface-1:#0F1319; --surface-2:#141922; --surface-3:#1B2230;
--line:#232C3A; --line-2:#2E3949;
--text:#E8EDF5; --text-2:#A9B4C4; --text-3:#6C7A8E;
--accent:#4ADEC8;          /* 系统信号：cyan-teal */
--l0:#3FB27F; --l1:#5AA9E6; --l2:#E6B450; --l3:#E2874A; --l4:#E0607E;
--tint:var(--l0);          /* 由当前干预等级驱动，动态替换 */
--py:#5AA9E6; --sql:#C08CE0;
--ok:#3FB27F; --err:#E0607E; --warn:#E6B450;
--r-sm:8px; --r-md:12px; --r-lg:16px;
--sp-1:4px; --sp-2:8px; --sp-3:12px; --sp-4:16px; --sp-5:24px; --sp-6:32px;
--font-sans:"Inter","HarmonyOS Sans SC","Microsoft YaHei UI","Microsoft YaHei",system-ui,sans-serif;
--font-mono:"JetBrains Mono","Cascadia Mono",Consolas,monospace;
```

规则：

- **不用阴影做层级**，用 1px 边框 + 表面明度差。唯一例外：主按钮与浮层允许极弱辉光。
- **所有数字** `font-family:var(--font-mono); font-variant-numeric:tabular-nums;`
- 允许一个全屏固定层 `.grain`：`opacity:.025` 的 SVG feTurbulence 噪点，`pointer-events:none`。
- 等级色只用于**强调**：阶梯、标签、左侧 3px 竖条、环形进度。禁止大面积铺色。

## 3. 冻结类名（前端必须使用，不得改名）

布局与通用：
```
.app-shell  .app-nav  .app-brand  .app-nav-links  .app-nav-link.is-active  .app-main
.panel  .panel-head  .panel-title  .panel-body  .panel-foot
.btn  .btn-primary  .btn-ghost  .btn-danger  .btn-sm  .is-disabled  .is-loading
.chip  .chip-env  .chip-cet  .chip-ok  .chip-err  .chip-warn
.grid  .grid-2  .grid-3  .stack  .row  .spacer  .divider
.kv  .kv-key  .kv-val  .num  .mono  .muted  .small  .label
.ring  .ring-sm          /* SVG 环形进度，stroke 用 currentColor */
.tooltip  .tooltip-inner
.drawer  .drawer.is-open  .drawer-head  .drawer-body  .drawer-backdrop
.skeleton  .empty  .lockout        /* .lockout 用于未受助测试时遮挡 AI 面板 */
.toast  .toast.is-err  .toast.is-ok
```

学生工作台 `student.html`：
```
.work-topbar  .task-title  .env-switch  .env-pill  .env-pill.is-active  .run-actions
.work-grid   /* grid-template-columns: minmax(0,1.55fr) minmax(360px,.85fr) */
.editor-panel  .editor-toolbar  .editor-wrap  .editor-gutter  .editor-scroll
.editor-area  .editor-input  .editor-input.is-invalid
.kdp-strip  .kdp-node  .kdp-node.is-current  .kdp-node.is-done  .kdp-node.is-locked
.runbar  .run-out  .run-out.is-err  .run-out.is-ok  .run-meta
```

右侧陪伴区：
```
.tutor-panel  .tutor-stream  .intervention  .intervention.level-0..4
.intervention-head  .level-badge  .intervention-body  .intervention-why
.ladder  .ladder-step  .ladder-step.is-active  .ladder-step.is-locked  .ladder-marker
.budget  .budget-bar  .budget-fill  .budget-label
.learner-state  .state-row  .state-value  .provenance-btn
.rail  .rail-track  .rail-event  .rail-event.env-py  .rail-event.env-sql  .rail-link  .rail-axis
```

教师决策台 `teacher.html`：
```
.t-console  .t-topbar  .class-select  .strictness  .strictness-slider  .strictness-value
.t-kpis  .kpi  .kpi-value  .kpi-label  .kpi-delta
.t-cet-chart  .cet-bar  .cet-bar-fill  .cet-bar-label  .cet-bar-value
.t-tables  .t-table  .t-row  .t-cell  .t-badge  .t-badge.is-alert
.t-remind  .remind-item  .remind-name  .remind-reason
.t-cross  .cross-group  .cross-item
```

实验/测试模式：
```
.exp-banner  .exp-banner.is-test  .ai-locked  .lockout-title  .lockout-hint
.mode-switch  .mode-pill  .mode-pill.is-active
```

## 4. 冻结 HTTP 接口

统一返回 JSON；错误返回 `{"error":{"code":"...","message":"..."}}` + 4xx/5xx。

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/tasks?env=python\|sql` | 任务列表（含 KDP 概要） |
| GET | `/api/tasks/<task_id>` | 任务详情（描述、初始代码、KDP） |
| POST | `/api/run` | 提交运行（不干预，只执行） |
| POST | `/api/intervene` | 提交并请求一次干预（核心接口） |
| POST | `/api/next-level` | 学生主动请求升级一级干预 |
| GET | `/api/state/<student_id>` | 学习者三态状态 + 证据 |
| GET | `/api/provenance?student_id&kp_id` | 某知识点的证据条目 |
| GET | `/api/rail/<student_id>` | 跨系统导轨数据 |
| GET | `/api/teacher/overview?class_id` | 教师决策台聚合 |
| PUT | `/api/teacher/strictness` | 调整严格度 λ |
| GET | `/api/experiment/session/<student_id>` | 当前实验模式（guided/control/test） |
| POST | `/api/experiment/mode` | 切换模式（演示用） |

### 4.1 `POST /api/run`

```json
// 请求
{"student_id":"s01","task_id":"py-avg-01","env":"python","code":"..."}
// 响应
{
  "run_id":"r-0007",
  "ok":false,
  "env":"python",
  "stdout":"","stderr":"Traceback (most recent call last): ...",
  "duration_ms":214,
  "signals":{
    "error_kind":"TypeError",
    "line":7,
    "evidence_span":{"line_start":7,"line_end":7,"snippet":"sum(scores) / len(scores) + bonus"},
    "static_hints":["CET-1: arithmetic_precedence"]
  },
  "tests":{"total":3,"passed":0,"failed":3,"detail":[{"name":"t1","ok":false,"expected":"85.0","actual":"100.5"}]},
  "kdp":{"current":"kdp-2","reached":["kdp-1","kdp-2"],"index":1},
  "cet":{"primary":"CET-1","confidence":0.86,"candidates":[{"cet":"CET-1","p":0.86},{"cet":"CET-2","p":0.09}],"evidence":{"line":7,"snippet":"...","note":"算术表达式优先级"}}
}
```

### 4.2 `POST /api/intervene`

```json
// 请求
{"student_id":"s01","task_id":"py-avg-01","env":"python","code":"...","mode":"guided|control|test","escalate":false}
// 响应
{
  "run_id":"r-0008",
  "run":{ /* 同 /api/run 响应 */ },
  "intervention":{
    "level":2,
    "level_name":"归因",
    "cet":"CET-1",
    "cet_name":"执行顺序与优先级误解",
    "kdp":"kdp-2",
    "text":"...",
    "generated_by":"template|llm",
    "blocked_slots":["code_snippet","pseudocode"],
    "violations":[
      {"rule":"code_block_at_L1_L2","action":"downgraded","detail":"检测到代码块，已降级为纯文字表述"}
    ],
    "why":{
      "state":{"coverage":"未触及","dependency":2.0,"fail_count":2,"budget_left":0.62},
      "rule":"同一知识点连续失败 2 次 → L2 归因",
      "budget_effect":null,
      "strictness":0.5
    }
  },
  "prevention":false,
  "state_after":{ /* 同 /api/state/<id> */ },
  "rail_event":{"cet":"CET-1","env":"python","task_id":"py-avg-01","at":"2026-09-22T01:40:00","type":"detect"}
}
```

`mode:"control"` 时返回：

```json
{"mode":"control","answer":{"level":null,"text":"完整修正：sum(scores + [bonus]) / len(scores)","code":"..."},"note":"对照模式：直接给出答案"}
```

`mode:"test"` 时返回 403：

```json
{"error":{"code":"ai_locked","message":"未受助迁移测试进行中，AI 入口已关闭"}}
```

### 4.3 `GET /api/state/<student_id>`

```json
{
  "student_id":"s01","display":"S01",
  "kps":[
    {"kp_id":"KP-PY-03","name":"算术与运算符优先级","env":"python","coverage":"需引导完成",
     "dependency":2.0,"last_level":2,"fail_count":2,"evidence_count":3}
  ],
  "cets":[
    {"cet":"CET-1","name":"执行顺序与优先级误解","envs":["python","sql"],
     "detections":[{"env":"python","task_id":"py-avg-01","at":"...","level":2},
                   {"env":"sql","task_id":"sql-filter-01","at":"...","level":0}],
     "linked":true}
  ],
  "summary":{"total_kp":9,"coverage":{"未触及":7,"需引导完成":2,"可独立完成":0},
             "independence_index":0.22,"repeat_error_rate":0.33}
}
```

### 4.4 `GET /api/rail/<student_id>`

```json
{
  "student_id":"s01",
  "axis":{"from":"2026-09-22T01:10:00","to":"2026-09-22T02:05:00"},
  "events":[
    {"id":"e1","env":"python","task_id":"py-avg-01","task_title":"计算平均成绩","cet":"CET-1",
     "level":2,"kind":"detect","at":"2026-09-22T01:20:00","resolved":true},
    {"id":"e2","env":"sql","task_id":"sql-filter-01","task_title":"多条件筛选订单","cet":"CET-1",
     "level":1,"kind":"prevent","at":"2026-09-22T01:52:00","resolved":true}
  ],
  "links":[{"cet":"CET-1","name":"执行顺序与优先级误解","event_ids":["e1","e2"],
            "caption":"同一认知缺陷在 Python 与 SQL 实训中被关联识别"}]
}
```

### 4.5 `GET /api/teacher/overview?class_id=default`

```json
{
  "class_id":"default","students":42,"active":37,
  "kpis":{"cet_detected":46,"independent_fix_rate":0.71,"needs_human":4,
          "cross_system_links":9,"avg_level":1.8,"repeat_error_rate":0.24},
  "cet_distribution":[{"cet":"CET-1","name":"执行顺序与优先级误解","count":13,
                       "envs":{"python":8,"sql":5},"guided_fixed":9,"still_confused":4}],
  "needs_human":[{"student_id":"s07","display":"S07","cet":"CET-5","kp":"多表连接与基数",
                  "reason":"L1–L3 累计 4 次仍未独立修正","level":4}],
  "cross_system":[{"cet":"CET-1","students":6,"caption":"6 名学生的同一缺陷已在两个实训环境被关联"}],
  "advice":[{"title":"下一课前 10 分钟补讲「条件表达式的计算顺序」","basis":"13 人 CET-1，其中 4 人未独立修正","target":"CET-1","priority":"high"}],
  "strictness":0.5
}
```

### 4.6 `PUT /api/teacher/strictness`

```json
{"class_id":"default","strictness":0.8}
// 响应
{"class_id":"default","strictness":0.8,"max_level":2,
 "note":"严格度 0.8：干预上限收紧至 L2，AI 不得给出半成品骨架"}
```

## 5. 交互约定

- 运行快捷键 `Ctrl/Cmd + Enter`；运行失败后**自动触发一次干预**并出现在 `.tutor-stream`。
- `.intervention` 卡片必须标明：等级徽标、CET 名称、一句"为什么给这一级"（`.intervention-why`）。
- 阶梯：点击某级 → 只展示"该级会做什么 / 被禁止什么"，不直接给内容。
- 严格度滑块：拖动即时更新 `.budget-bar` 与 `.ladder-step.is-locked`；松手 400ms 后 PUT。
- 未受助测试：`.ai-locked` 覆盖 `.tutor-panel`，`.lockout` 显示不可绕过提示，页头出现 `.exp-banner.is-test`。
- 所有空状态用 `.empty`，不要留白屏。

## 6. 禁止事项

- 禁止引入任何前端框架、构建工具、CDN 外链资源（必须离线可用）。
- 禁止使用 emoji 作为功能图标（用内联 SVG 或几何符号）。
- 禁止 `alert()`；反馈一律用 `.toast` 或行内提示。
- 禁止把"掌握度"写成百分比数字（如 71%）——本项目刻意使用三态：`未触及 / 需引导完成 / 可独立完成`。
