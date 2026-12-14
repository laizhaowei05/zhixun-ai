/* ==========================================================================
 * zhixun/static/js/teacher.js —— 教师决策台逻辑
 *
 * 职责（数据全部来自 GET /api/teacher/overview?class_id=...，绝不写死假数据）：
 *   1. 班级选择 + 严格度滑块：拖动即时更新 .ladder-step.is-locked 与 .budget 预览，
 *      松手 400ms 后 PUT /api/teacher/strictness，并展示返回的 note 与服务端 max_level。
 *   2. .t-kpis 六项 KPI（CET 检出数 / 独立修正率 / 需人工介入人数 / 跨系统关联数 /
 *      平均干预等级 / 重复犯错率）。
 *   3. .t-cet-chart 认知错误类型分布条形图（纯 DOM 条，含 python / sql 分段占比）。
 *   4. .t-tables 需人工介入名单（.t-badge.is-alert）、.t-cross 跨系统关联组。
 *   5. .t-remind 教学建议（含依据文案）。
 *   6. 任何接口失败 → .toast + 各面板 .empty 降级，不白屏。
 *
 * 依赖：ZX.api、ZX.ui。
 * ========================================================================== */
(function () {
  'use strict';

  var api = window.ZX && window.ZX.api;
  var ui = window.ZX && window.ZX.ui;

  if (!api || !ui) {
    if (document.body) document.body.textContent = '前端依赖（js/api.js、js/ui.js）加载失败，请检查静态资源路径。';
    return;
  }

  var el = ui.el;
  /* 动效层：可能未加载（库缺失/降级），所有调用都必须容忍 undefined */
  var M = (window.ZX && window.ZX.motion) || null;
  var PUT_DELAY = 400; /* 契约：松手 400ms 后 PUT */
  var notified = {};

  var KPI_DEFS = [
    { key: 'cet_detected', label: 'CET 检出数', fmt: 'int', basis: '跨系统认知归因检出的 CET 事件数' },
    { key: 'independent_fix_rate', label: '独立修正率', fmt: 'pct', basis: '未使用 L3 及以上干预即通过的比例' },
    { key: 'needs_human', label: '需人工介入人数', fmt: 'int', basis: '同知识点累计 L1–L3 ≥3 次仍未独立修正' },
    { key: 'cross_system_links', label: '跨系统关联数', fmt: 'int', basis: '同一 CET 在 ≥2 个实训环境被关联识别' },
    { key: 'avg_level', label: '平均干预等级', fmt: 'level', basis: '达成独立修正时的最高干预等级均值，越低越独立' },
    { key: 'repeat_error_rate', label: '重复犯错率', fmt: 'pct', basis: '同一 CET 在后续任务中再次出现的比例' }
  ];

  var S = {
    classId: 'default',
    overview: null,
    strictness: null,
    maxLevel: 4,
    serverMaxLevel: null,
    putTimer: null,
    loaded: false
  };
  var D = {};

  function id(n) { return document.getElementById(n); }

  function cacheDom() {
    D.meta = id('t-meta'); D.backend = id('backend-chip');
    D.classInput = id('class-input'); D.classList = id('zx-class-list');
    D.classLoad = id('class-load'); D.refresh = id('refresh-btn');
    D.slider = id('strictness-slider'); D.sValue = id('strictness-value');
    D.maxChip = id('maxlevel-chip'); D.note = id('strictness-note');
    D.ladder = id('t-ladder'); D.ladderDetail = id('t-ladder-detail');
    D.budgetLabel = id('t-budget-label'); D.budgetFill = id('t-budget-fill'); D.budgetNote = id('t-budget-note');
    D.budgetRing = id('t-budget-ring');
    D.kpis = id('t-kpis'); D.cetChart = id('t-cet-chart');
    D.needs = id('t-needs'); D.cross = id('t-cross'); D.remind = id('t-remind');
  }

  function softFail(err, key, prefix) {
    if (!notified[key]) {
      notified[key] = true;
      ui.notify.err((prefix ? prefix + '：' : '') + api.describeError(err));
    }
  }

  /* --------------------------------------------------------------- 启动 --- */

  function boot() {
    cacheDom();
    var q = new URLSearchParams(window.location.search);
    if (q.get('class_id')) S.classId = q.get('class_id');
    if (D.classInput) D.classInput.value = S.classId;

    if (D.classLoad) D.classLoad.addEventListener('click', function () {
      S.classId = (D.classInput && D.classInput.value.trim()) || 'default';
      load(false);
    });
    if (D.classInput) D.classInput.addEventListener('change', function () {
      S.classId = D.classInput.value.trim() || 'default';
      load(false);
    });
    if (D.refresh) D.refresh.addEventListener('click', function () { load(false); });

    if (D.slider) {
      D.slider.addEventListener('input', function () {
        /* 拖动即时生效（锁死状态 + 上限预览），不发请求 */
        setStrictness(Number(D.slider.value), { pending: true });
      });
      var commit = function () { schedulePut(); };
      D.slider.addEventListener('change', commit);
      D.slider.addEventListener('pointerup', commit);
      D.slider.addEventListener('mouseup', commit);
      D.slider.addEventListener('touchend', commit);
      D.slider.addEventListener('keyup', commit);
    }

    renderLadder();
    load(true);
    /* 首屏：说明区与步骤依次落位（只做一次） */
    if (M) M.pageIntro();
  }

  /* --------------------------------------------------------------- 载入 --- */

  function load(silent) {
    if (!silent) ui.notify.info('正在载入班级 ' + S.classId + ' 的数据…');
    api.teacherOverview(S.classId).then(function (data) {
      S.overview = data || {};
      S.loaded = true;
      if (D.backend) {
        D.backend.className = 'chip chip-ok';
        ui.setText(D.backend, '数据源：' + (S.overview.class_id || S.classId) + ' · 在线');
      }
      if (D.classList && S.overview.class_id) {
        var exists = ui.qsa('option', D.classList).some(function (o) { return o.value === S.overview.class_id; });
        if (!exists) D.classList.appendChild(el('option', { attrs: { value: S.overview.class_id } }));
      }
      renderMeta();
      renderKpis();
      renderCetChart();
      renderNeedsHuman();
      renderCross();
      renderAdvice();
      applyServerStrictness(S.overview.strictness, null);
    }).catch(function (err) {
      if (window.console && window.console.error) window.console.error('[智训] 教师数据渲染失败', err);
      softFail(err, 'overview', '教师数据不可用');
      if (D.backend) {
        D.backend.className = 'chip chip-warn';
        ui.setText(D.backend, '数据源：离线（前端已降级）');
        D.backend.title = api.describeError(err);
      }
      degrade();
    });
  }

  /** 接口失败时逐面板降级，页面结构与严格度预览仍可用。 */
  function degrade() {
    var msg = '班级数据不可用（后端未就绪）';
    ui.empty(D.kpis, msg);
    ui.empty(D.cetChart, msg);
    ui.empty(D.remind, msg);
    ui.empty(D.needs, msg);
    ui.empty(D.cross, msg);
    if (D.meta) ui.mount(D.meta, el('span', { text: '离线：GET /api/teacher/overview 未返回数据；严格度滑块仍可预览锁死效果（写入将失败）。' }));
  }

  function renderMeta() {
    if (!D.meta) return;
    var o = S.overview || {};
    ui.mount(D.meta, [
      el('span', { text: '班级 ' + (o.class_id || S.classId) }),
      el('span', { className: 'divider' }),
      el('span', { className: 'mono', text: '学生 ' + (o.students === undefined ? '—' : o.students) }),
      el('span', { className: 'divider' }),
      el('span', { className: 'mono', text: '活跃 ' + (o.active === undefined ? '—' : o.active) })
    ]);
  }

  /* ------------------------------------------------------------- KPI --- */

  function fmtKpi(def, value) {
    if (value === undefined || value === null || value === '') return '—';
    if (def.fmt === 'pct') return ui.fmtPercent(value);
    if (def.fmt === 'level') return 'L' + ui.fmtNum(value);
    return ui.fmtNum(value, '—');
  }

  function renderKpis() {
    if (!D.kpis) return;
    var kpis = (S.overview && S.overview.kpis) || null;
    if (!kpis || !Object.keys(kpis).length) { ui.empty(D.kpis, '本班暂无 KPI 数据'); return; }

    var cards = KPI_DEFS.map(function (def) {
      var value = kpis[def.key];
      var card = el('div', { className: 'kpi' }, [
        el('div', { className: 'kpi-value mono num', text: fmtKpi(def, value) }),
        el('div', { className: 'kpi-label', text: def.label })
      ]);
      if (def.fmt === 'level' && value !== undefined && value !== null) {
        var lv = ui.clampLevel(Math.round(Number(value)));
        card.querySelector('.kpi-value').style.color = ui.levelVar(lv);
      }
      /* .kpi-delta：契约未定义 delta 字段。有则显示涨跌，没有则显示口径（不编造数字）。 */
      var deltas = kpis.deltas || {};
      var delta = (kpis[def.key + '_delta'] !== undefined) ? kpis[def.key + '_delta'] : deltas[def.key];
      var deltaNode;
      if (typeof delta === 'number' && isFinite(delta)) {
        deltaNode = el('div', { className: 'kpi-delta mono num ' + (delta >= 0 ? 'is-up' : 'is-down'), text: (delta >= 0 ? '▲ ' : '▼ ') + ui.fmtNum(Math.abs(delta)) });
      } else {
        deltaNode = el('div', { className: 'kpi-delta small muted', text: def.basis });
      }
      ui.tooltip(deltaNode, '口径：' + def.basis);
      card.appendChild(deltaNode);
      return card;
    });
    ui.mount(D.kpis, cards);

    /* KPI 数字滚动上升（anime.js）：让老师一眼看到"这些数是刚算出来的"，
       而不是一块静态看板。用 data-count-to 传递目标值，动效层负责补间；
       没有动画库时直接落在终值上。 */
    if (M) {
      var nums = ui.qsa('.kpi-value', D.kpis);
      nums.forEach(function (n, i) {
        var def = KPI_DEFS[i] || {};
        var raw = kpis[def.key];
        if (typeof raw !== 'number' || !isFinite(raw)) return;
        if (def.fmt === 'level') return;           /* 等级用 L2 这种写法，不参与滚动 */
        n.setAttribute('data-count-to', String(raw));
        n.setAttribute('data-decimals', def.fmt === 'pct' ? '0' : '0');
        if (def.fmt === 'pct') n.setAttribute('data-suffix', '%');
        n.textContent = def.fmt === 'pct' ? '0%' : '0';
      });
      M.countGrid(nums);
      M.stagger(cards, { y: 10, stagger: 0.06 });
    }
  }

  /* -------------------------------------------------------- CET 分布 --- */

  function renderCetChart() {
    if (!D.cetChart) return;
    var list = (S.overview && S.overview.cet_distribution) || [];
    if (!list.length) { ui.empty(D.cetChart, '本班暂无认知错误类型检出记录'); return; }
    var max = 1;
    list.forEach(function (c) { max = Math.max(max, Number(c.count) || 0); });

    /* 结构遵循 components.css：.cet-bar 为一行（fill 绝对定位做底 + label + value），
       fill 的宽度由 --pct 驱动；python/sql 分段按 envs 占比切分。 */
    var bars = list.map(function (c) {
      var count = Number(c.count) || 0;
      var envs = c.envs || {};
      var py = Number(envs.python) || 0;
      var sql = Number(envs.sql) || 0;
      var sum = py + sql;

      var fill = el('div', { className: 'cet-bar-fill' });
      fill.style.setProperty('--pct', Math.max(3, count / max * 100) + '%');
      if (sum > 0) {
        [['var(--py)', py], ['var(--sql)', sql]].forEach(function (seg) {
          /* 纯 CSS 条：python / sql 分段按 envs 占比切分 */
          fill.appendChild(el('span', {
            className: 'cet-seg',
            style: {
              display: 'block', float: 'left', height: '100%',
              width: (seg[1] / sum * 100) + '%', background: seg[0]
            }
          }));
        });
      }
      var detail = 'Python ' + py + ' / SQL ' + sql + ' · 已修正 ' + (c.guided_fixed === undefined ? '—' : c.guided_fixed) +
        ' · 仍未修正 ' + (c.still_confused === undefined ? '—' : c.still_confused);
      var bar = el('div', { className: 'cet-bar' }, [
        fill,
        el('div', { className: 'cet-bar-label' }, [
          el('span', { className: 'mono', text: c.cet || '—' }),
          el('span', { text: c.name || '' }),
          el('span', { className: 'small muted', text: detail })
        ]),
        el('div', { className: 'cet-bar-value', text: String(count) })
      ]);
      ui.tooltip(bar, (c.cet || '') + ' ' + (c.name || '') + '：检出 ' + count + ' 次；' + detail);
      return bar;
    });
    ui.mount(D.cetChart, bars);
  }

  /* ---------------------------------------------------- 需人工介入名单 --- */

  function renderNeedsHuman() {
    if (!D.needs) return;
    var list = (S.overview && S.overview.needs_human) || [];
    if (!list.length) { ui.empty(D.needs, '当前没有需要人工介入的学生'); return; }
    var rows = list.map(function (s) {
      var badge = el('span', { className: 't-badge is-alert', text: '需人工介入' });
      return [
        el('span', { className: 'mono', text: s.display || s.student_id || '—' }),
        ui.chip(s.cet || '—', 'chip-cet'),
        el('span', { className: 'small', text: s.kp || '—' }),
        [badge, el('span', { className: 'muted small', text: ' ' + (s.reason || '') })],
        ui.levelBadge(s.level)
      ];
    });
    ui.mount(D.needs, ui.dataTable(['学生', 'CET', '知识点', '判定依据', '最高等级'], rows));
  }

  /* ------------------------------------------------------ 跨系统关联组 --- */

  function renderCross() {
    if (!D.cross) return;
    var list = (S.overview && S.overview.cross_system) || [];
    if (!list.length) { ui.empty(D.cross, '暂无跨系统关联（同一 CET 尚未在两个环境被同时检出）'); return; }
    var dist = (S.overview && S.overview.cet_distribution) || [];

    var groups = list.map(function (g) {
      var hit = dist.filter(function (d) { return d.cet === g.cet; })[0];
      var envs = (hit && hit.envs) || null;
      var items = [];
      if (envs) {
        Object.keys(envs).forEach(function (k) {   /* .cross-item 在 components.css 中是整行条目 */
          items.push(el('div', { className: 'cross-item' }, [
            ui.envChip(k),
            el('span', { text: '被检出 ' }),
            el('span', { className: 'mono num', text: String(envs[k]) }),
            el('span', { text: ' 次' })
          ]));
        });
      } else {
        items.push(el('div', { className: 'cross-item small muted', text: '环境分布未提供' }));
      }
      return el('div', { className: 'cross-group' }, [
        el('div', { className: 'cross-group-title' }, [
          ui.chip(g.cet || '—', 'chip-cet'),
          el('span', { className: 'remind-name', text: (hit && hit.name) || '' }),
          el('span', { className: 'spacer' }),
          el('span', { className: 'mono num', text: (g.students === undefined ? '—' : g.students) + ' 名学生' })
        ])
      ].concat(items).concat([
        el('div', { className: 'cross-item small muted', text: '关联说明：' + (g.caption || '—') })
      ]));
    });
    ui.mount(D.cross, groups);
  }

  /* ---------------------------------------------------------- 教学建议 --- */

  function renderAdvice() {
    if (!D.remind) return;
    var list = (S.overview && S.overview.advice) || [];
    if (!list.length) { ui.empty(D.remind, '暂无教学建议'); return; }

    var items = list.map(function (a) {
      var pri = String(a.priority || '').toLowerCase();
      var kind = pri === 'high' ? 'chip-err' : (pri === 'mid' || pri === 'medium' ? 'chip-warn' : '');
      return el('div', { className: 'remind-item' }, [
        el('div', { className: 'row' }, [
          el('span', { className: 'remind-name', text: a.title || '（无标题）' }),
          el('span', { className: 'spacer' }),
          a.target ? ui.chip(a.target, 'chip-cet') : null,
          pri ? ui.chip('优先级 ' + pri, kind) : null
        ]),
        el('div', { className: 'remind-reason', text: '依据：' + (a.basis || '—') })
      ]);
    });
    ui.mount(D.remind, items);
  }

  /* ------------------------------------------------------- 严格度滑块 --- */

  function applyServerStrictness(strictness, maxLevel) {
    var v = (strictness === null || strictness === undefined || strictness === '') ? null : Number(strictness);
    if (v !== null && isFinite(v)) {
      S.strictness = v;
      if (D.slider && !S.putTimer) D.slider.value = String(v);
    }
    if (maxLevel !== null && maxLevel !== undefined) S.serverMaxLevel = ui.clampLevel(maxLevel);
    setStrictness(S.strictness === null ? Number(D.slider ? D.slider.value : 0.5) : S.strictness, {});
  }

  /**
   * 拖动即时生效：更新 .strictness-value / .ladder-step.is-locked / .budget 预览。
   * opts.pending = true 表示仍在拖动（尚未写入后端）。
   */
  function setStrictness(value, opts) {
    opts = opts || {};
    var v = Number(value);
    if (!isFinite(v)) v = 0.5;
    v = Math.max(0, Math.min(1, v));
    S.strictness = v;
    S.maxLevel = (opts.fromServer && S.serverMaxLevel !== null) ? S.serverMaxLevel : api.previewMaxLevel(v);

    if (D.sValue) ui.setText(D.sValue, v.toFixed(2));
    if (D.maxChip) {
      D.maxChip.className = 'chip ' + (S.maxLevel <= 2 ? 'chip-warn' : 'chip-ok');
      ui.setText(D.maxChip, '干预上限 L' + S.maxLevel + (S.maxLevel <= 2 ? ' · 不得给出半成品骨架' : ''));
    }
    renderLadder();
    renderBudgetPreview();

    if (opts.pending && D.note) {
      ui.setText(D.note, '预览中：严格度 ' + v.toFixed(2) + ' → 干预上限 L' + S.maxLevel + '（松手 0.4 秒后写入后端）');
    }
  }

  function schedulePut() {
    if (S.putTimer) window.clearTimeout(S.putTimer);
    S.putTimer = window.setTimeout(function () {
      S.putTimer = null;
      putStrictness();
    }, PUT_DELAY);
  }

  function putStrictness() {
    var value = S.strictness === null ? 0.5 : S.strictness;
    api.putStrictness(S.classId, value).then(function (res) {
      S.serverMaxLevel = (res && res.max_level !== undefined) ? ui.clampLevel(res.max_level) : null;
      if (S.serverMaxLevel !== null) S.maxLevel = S.serverMaxLevel;
      renderLadder();
      renderBudgetPreview();
      if (D.maxChip && S.serverMaxLevel !== null) {
        ui.setText(D.maxChip, '干预上限 L' + S.serverMaxLevel + (S.serverMaxLevel <= 2 ? ' · 不得给出半成品骨架' : ''));
      }
      var text = (res && res.note) || ('严格度 ' + value.toFixed(2) + ' 已写入');
      if (D.note) ui.setText(D.note, text);
      ui.notify.ok(text);
    }).catch(function (err) {
      softFail(err, 'strictness', '严格度未写入后端');
      if (D.note) ui.setText(D.note, '严格度未写入后端（当前仅为本地预览）：' + api.describeError(err));
    });
  }

  function renderLadder() {
    ui.ladder(D.ladder, {
      maxLevel: S.maxLevel, active: S.maxLevel, ceilingNote: true, lockedText: '已被严格度锁死',
      onPick: function (level, locked, expanded) {
        if (!D.ladderDetail) return;
        if (!expanded) {
          ui.setText(D.ladderDetail, '点击阶梯中的某一级，展开「该级会做什么 / 被禁止什么」；阶梯不展示任何干预内容。');
          return;
        }
        var spec = ui.LEVEL_SPEC[ui.clampLevel(level)];
        ui.mount(D.ladderDetail, el('div', { className: 'row small muted' }, [
          ui.levelBadge(spec.level),
          el('span', { text: locked ? '已锁死：严格度上限为 L' + S.maxLevel + '，学生无法申请该级' : '会做什么：' + spec.does })
        ]));
      }
    });
  }

  function renderBudgetPreview() {
    var ratio = S.maxLevel / 4;
    if (D.budgetFill) {
      /* components.css 约定：--budget 驱动 .budget-fill 宽度 */
      var bar = D.budgetFill.parentNode;
      if (bar && bar.style) bar.style.setProperty('--budget', (ratio * 100) + '%');
      D.budgetFill.style.width = (ratio * 100) + '%';
    }
    if (D.budgetRing) {
      ui.mount(D.budgetRing, ui.ring(ratio, { small: true, color: ui.levelVar(S.maxLevel), label: '干预强度上限' }));
    }
    if (D.budgetLabel) {
      ui.setText(D.budgetLabel, '干预强度上限：L' + S.maxLevel + ' / L4（严格度 ' + (S.strictness === null ? '—' : S.strictness.toFixed(2)) + '）');
    }
    if (D.budgetNote) {
      ui.setText(D.budgetNote, S.serverMaxLevel !== null && S.serverMaxLevel !== S.maxLevel
        ? '服务端返回的上限为 L' + S.serverMaxLevel + '，已以其为准。'
        : '上限 L' + S.maxLevel + ' 由严格度推导；服务端返回的 max_level 优先。');
    }
    ui.applyTint(S.maxLevel, document.documentElement);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

})();
