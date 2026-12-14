/* ==========================================================================
 * zhixun/static/js/student.js —— 学生工作台逻辑
 *
 * 1) 任务 / 环境（Python·SQL）切换、KDP 决策点水线、编辑器（Ctrl/Cmd+Enter 运行）。
 * 2) 运行失败 → 自动一次 POST /api/intervene → .tutor-stream 渲染 .intervention 卡片：
 *    等级徽标 + CET 名称 + .intervention-why（取自 why.rule）+ 越界过滤小字 + 申请更高一级。
 * 3) .ladder 阶梯（点击只看「该级会做什么 / 被禁止什么」）、.budget 帮助预算（含 ring）、
 *    .learner-state 三态覆盖度 + 依赖度（刻意不出现百分比「掌握度」）。
 * 4) .rail 跨系统导轨：同一 CET 在 Python / SQL 的检出点竖线标注并以连线串起。
 * 5) .provenance-btn → GET /api/provenance → .drawer 证据条目（时间/环境/任务/结果/等级）。
 * 6) 实验模式 guided / control / test：test 时 .ai-locked 遮挡 + .lockout + .exp-banner.is-test，
 *    拦截一切干预请求并优雅处理 403 ai_locked；control 时卡片改为直接给答案并显式标注。
 * 7) 每 15 秒轮询 /api/teacher/overview 的 strictness → 重算阶梯 .is-locked 与干预上限。
 *
 * 依赖：ZX.api、ZX.ui、ZX.editor。任何接口失败都降级到 .empty + .toast，不得白屏。
 * ========================================================================== */
(function () {
  'use strict';

  var api = window.ZX && window.ZX.api, ui = window.ZX && window.ZX.ui, ed = window.ZX && window.ZX.editor;
  /* 动效层：可能未加载（库缺失/降级），因此所有调用都必须容忍 undefined */
  var M = (window.ZX && window.ZX.motion) || null;
  var POLL_MS = 15000, LEVELS = ['未触及', '需引导完成', '可独立完成'];
  if (!api || !ui) {
    if (document.body) document.body.textContent = '前端依赖（js/api.js、js/ui.js）加载失败，请检查静态资源路径。';
    return;
  }

  var el = ui.el, id = function (n) { return document.getElementById(n); };
  var said = {};   /* 同类错误只 toast 一次，避免后端离线时刷屏 */
  var S = {
    sid: 's01', env: 'python', taskId: '', task: null, modes: 'guided', strictness: null,
    maxLevel: 4, level: 0, budget: null, state: null, rail: null, editor: null,
    running: false, runId: null, autoDone: null,
    /* v1.3：可用性重排新增的状态 */
    tutorOpen: false, failStreak: 0, hintFabDismissed: false, ranOnce: false
  };
  var D = {};

  function cache() {
    [['task-title', 'taskTitle'], ['task-desc', 'taskDesc'], ['task-env-note', 'envNote'],
      ['task-select', 'taskSel'], ['env-switch', 'envSwitch'], ['run-btn', 'runBtn'],
      ['strict-chip', 'strictChip'], ['mode-chip', 'modeChip'], ['student-chip', 'sidChip'],
      ['mode-switch', 'modeSwitch'], ['exp-banner', 'banner'], ['editor-mount', 'edMount'],
      ['editor-env-chip', 'edEnv'], ['editor-cursor', 'edCursor'], ['kdp-strip', 'kdp'],
      ['run-out', 'runOut'], ['run-meta', 'runMeta'], ['run-status', 'runStatus'],
      ['run-duration', 'runDur'], ['runbar', 'runbar'], ['tests-box', 'tests'],
      ['tutor-panel', 'tutorPanel'], ['tutor-stream', 'stream'], ['ai-locked', 'lock'],
      ['ladder', 'ladder'], ['ladder-detail', 'ladderDetail'], ['budget-label', 'budgetLabel'],
      ['budget-fill', 'budgetFill'], ['budget-ring', 'budgetRing'], ['learner-state', 'learner'],
      ['rail', 'rail'],
      /* v1.2 可用性重排后新增的元素（缺一个也不能让页面裸奔） */
      ['tutor-level-badge', 'tutorBadge'], ['tutor-level-hint', 'tutorHint'],
      ['kdp-progress-chip', 'kdpChip'], ['task-env-chip', 'taskEnvChip'],
      /* v1.3：按竞品调研补的可用性元素（AI 默认收起 / 底部动作条 / 术语浮层 / 第一步引导） */
      ['col-tutor', 'colTutor'], ['tutor-hide-btn', 'tutorHide'], ['hint-fab', 'fab'],
      ['hint-fab-label', 'fabLabel'], ['hint-fab-badge', 'fabBadge'],
      ['action-status', 'actionStatus'], ['action-strict', 'actionStrict'], ['cap-chip', 'capChip'],
      ['help-btn', 'helpBtn'], ['help-drawer', 'helpDrawer'], ['help-close', 'helpClose'],
      ['help-backdrop', 'helpBackdrop'],
      ['first-step', 'firstStep'], ['first-step-text', 'firstStepText'],
      ['first-step-close', 'firstStepClose'],
      ['work-grid', 'grid'], ['action-bar', 'actionBar'],
      ['profile-tabs', 'profileTabs']
    ].forEach(function (p) { D[p[1]] = id(p[0]); });
  }

  function fail(err, key, pre) {
    if (said[key]) return;
    said[key] = true;
    ui.notify.err((pre ? pre + '：' : '') + api.describeError(err));
  }

  /* 干预流：把节点追加到 .tutor-stream（首个节点会清掉 .empty 占位） */
  /* 动效小工具：M 可能不存在，统一在这里兜底，调用点就不必判空 */
  function mRise(node, opts) { if (M && node) M.rise(node, opts); }
  function mFlash(node, color) { if (M && node) M.flash(node, color); }
  function mPop(node, ok) { if (M && node) M.statusPop(node, ok); }
  function mCheck(host) { if (M && host) M.checkIcon(host); }
  function mClearCheck(host) { if (M && host) M.clearCheck(host); }
  function mStagger(nodes, opts) { if (M && nodes && nodes.length) M.stagger(nodes, opts); }

  /* 把"通过"的体感做实：对勾用 Lottie 画出来（手写 JSON，零外部文件），
     失败时清掉，保证同一个位置不会同时出现两种状态。 */
  function paintResultBadge(host, ok) {
    if (!host) return;
    if (ok) mCheck(host); else mClearCheck(host);
  }

  function push(node) {
    if (!D.stream) return;
    if (ui.qs('.empty', D.stream)) ui.clear(D.stream);
    if (node) ui.append(D.stream, node);
  }
  function note(text) { push(el('div', { className: 'small muted', text: text })); }

  /* -------------------------------------------------------- 启动 / 绑定 --- */

  function boot() {
    cache();
    var q = new URLSearchParams(window.location.search);
    if (q.get('student_id')) S.sid = q.get('student_id');
    if (q.get('task_id')) S.taskId = q.get('task_id');
    if (q.get('env') === 'sql') S.env = 'sql';
    if (D.sidChip) ui.setText(D.sidChip, S.sid.toUpperCase());
    ui.applyTint(0, document.documentElement);
    paintEnv();
    if (ed && D.edMount) S.editor = ed.create(D.edMount, {
      language: S.env, value: '', onRun: runNow,
      onChange: function (i) { if (D.edCursor) ui.setText(D.edCursor, i.line + ':' + i.col); }
    });
    applyMode('guided', true);
    /* v1.3：AI 面板默认收起，只留「需要提示吗」浮标；
       第一步引导条按状态给出"现在该点哪里"。 */
    setTutorOpen(false);
    paintFirstStep(false);
    ui.empty(D.stream, '运行失败后，这里会出现按等级给出的干预卡片（L0 不介入 / L1 定位 / L2 归因 / L3 局部 / L4 兜底）。');
    bind();
    loadTasks();
    refreshState();
    refreshRail();
    api.experimentSession(S.sid).then(function (d) { applyMode(d.mode, true); })
      .catch(function (e) { fail(e, 'session', '实验会话不可用'); });
    loadStrictness();
    window.setInterval(poll, POLL_MS);
    /* 首屏：引导条与步骤依次落位（只做一次，之后不再打扰） */
    if (M) M.pageIntro();
  }

  function onPill(host, sel, fn) {
    if (!host) return;
    host.addEventListener('click', function (evt) {
      var b = evt.target.closest ? evt.target.closest(sel) : null;
      if (b) fn(b);
    });
  }

  function bind() {
    if (D.runBtn) D.runBtn.addEventListener('click', runNow);
    onPill(D.envSwitch, '.env-pill', function (b) { switchEnv(b.getAttribute('data-env')); });
    if (D.taskSel) D.taskSel.addEventListener('change', function () { loadTaskDetail(D.taskSel.value); });
    onPill(D.modeSwitch, '.mode-pill', function (b) {
      var m = b.getAttribute('data-mode');
      api.experimentMode(S.sid, m).then(function () { applyMode(m, false); ui.notify.ok('已切换实验模式：' + m); })
        .catch(function (e) { fail(e, 'mode', '模式切换失败'); });
    });
    var prov = id('state-prov');
    if (prov) prov.addEventListener('click', function () { openProvenance('', ''); });
    /* 快捷键：焦点不在编辑器里时也能 Ctrl/Cmd + Enter 运行 */
    document.addEventListener('keydown', function (evt) {
      if ((evt.ctrlKey || evt.metaKey) && evt.key === 'Enter') { evt.preventDefault(); runNow(); }
      if (evt.key === 'Escape') closeHelp();
    });

    /* ---- v1.3 可用性接线 ---- */
    if (D.tutorHide) D.tutorHide.addEventListener('click', function () {
      setTutorOpen(false);
      note('AI 面板已收起。自己先试一次——真的卡住了，右下角「需要提示吗」随时可以叫我。');
    });
    if (D.fab) D.fab.addEventListener('click', function () {
      setTutorOpen(true);
      if (!S.level) {           /* 还没拿到过提示：主动要一次 */
        intervene(code(), true);
      } else {
        note('AI 面板已展开。当前提示等级 L' + S.level + '，可以点卡片上的「申请更高一级」。');
      }
    });
    if (D.helpBtn) D.helpBtn.addEventListener('click', openHelp);
    if (D.helpClose) D.helpClose.addEventListener('click', closeHelp);
    if (D.helpBackdrop) D.helpBackdrop.addEventListener('click', closeHelp);
    /* 学习档案标签切换：两个面板并存只切显隐，给一次轻微上浮让人察觉"换页了" */
    if (D.profileTabs) D.profileTabs.addEventListener('click', function (evt) {
      var b = evt.target.closest ? evt.target.closest('.tab') : null;
      if (!b || !M) return;
      var panel = id(b.dataset.tab === 'rail' ? 'tab-rail' : 'tab-state');
      if (panel && !panel.hidden) M.tabPanel(panel);
    });
    if (D.firstStepClose) D.firstStepClose.addEventListener('click', function () {
      if (D.firstStep) D.firstStep.hidden = true;
      try { window.localStorage.setItem('zx-first-step-done', '1'); } catch (e) { /* 隐私模式忽略 */ }
      note('好，那这一步不再提示了。以后随时可以点底部「ⓘ 说明」看术语。');
    });
  }

  /* ===================== v1.3 可用性：AI 面板 / 第一步 / 术语浮层 ===================== */

  /* AI 面板默认收起（对齐调研结论：入口常驻可见，内容默认不展开）。
     但"未受助测试"下必须强制展开——否则学生分不清"没提示"和"不许提示"。 */
  function setTutorOpen(open) {
    S.tutorOpen = !!open;
    if (D.colTutor) D.colTutor.hidden = !open;
    if (D.grid) D.grid.classList.toggle('tutor-collapsed', !open);
    if (open && D.tutorPanel && D.tutorPanel.scrollIntoView) {
      /* 窄屏下展开时把面板带进视野，避免"点了没反应"的错觉 */
      var narrow = window.matchMedia && window.matchMedia('(max-width: 1180px)').matches;
      if (narrow) D.tutorPanel.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
    updateHintFab();
  }

  function updateHintFab() {
    if (!D.fab) return;
    if (S.modes === 'test') { D.fab.hidden = true; return; }
    /* 触发时机：失败 ≥2 次，或已经拿到过提示但面板被收起了 */
    var want = S.failStreak >= 2 || (S.level > 0 && !S.tutorOpen);
    D.fab.hidden = !want || S.tutorOpen;
    if (D.fabLabel) {
      ui.setText(D.fabLabel, S.failStreak >= 2 && !S.level
        ? '连续 ' + S.failStreak + ' 次没通过，要一个提示吗？'
        : '需要提示吗？');
    }
    if (D.fabBadge) {
      D.fabBadge.hidden = !(S.level > 0);
      if (S.level > 0) ui.setText(D.fabBadge, '已给过 L' + S.level);
    }
  }

  /* 第一步引导：文案随状态走——学生已经通过之后就不该再叫他"先运行一遍" */
  function paintFirstStep(passed) {
    if (!D.firstStep) return;
    var done = false;
    try { done = window.localStorage.getItem('zx-first-step-done') === '1'; } catch (e) { done = false; }
    if (done) { D.firstStep.hidden = true; return; }
    D.firstStep.hidden = false;
    if (D.firstStepText) {
      ui.setText(D.firstStepText, passed
        ? '已完成。下一步：去 AI 面板看「学习档案」，确认这个知识点变成了「可独立完成」。'
        : (S.failStreak >= 2
          ? '连续没通过是正常的——展开右下角的「需要提示吗」，AI 会先只告诉你哪里错。'
          : '第一步：先点底部的「运行代码」跑一遍 —— 现在不用改代码，先看看系统怎么说。'));
    }
  }

  function openHelp() {
    if (D.helpDrawer) D.helpDrawer.classList.add('is-open');
    if (D.helpBackdrop) D.helpBackdrop.hidden = false;
  }

  function closeHelp() {
    if (D.helpDrawer) D.helpDrawer.classList.remove('is-open');
    if (D.helpBackdrop) D.helpBackdrop.hidden = true;
  }

  /* ----------------------------------------------------------- 任务/环境 --- */

  function paintEnv() {
    ui.qsa('.env-pill', D.envSwitch || document).forEach(function (p) {
      p.classList.toggle('is-active', p.getAttribute('data-env') === S.env);
    });
    if (D.edEnv) {
      ui.setText(D.edEnv, S.env === 'sql' ? 'SQL' : 'Python');
      D.edEnv.style.color = S.env === 'sql' ? 'var(--sql)' : 'var(--py)';
    }
    if (D.envNote) ui.setText(D.envNote, '环境：' + (S.env === 'sql' ? 'SQL' : 'Python'));
  }

  /** 切换实训环境：复位任务、切换编辑器语言与高亮规则。 */
  function switchEnv(env) {
    if (!env || env === S.env) return;
    S.env = env === 'sql' ? 'sql' : 'python';
    paintEnv();
    if (S.editor) S.editor.setLanguage(S.env);
    S.taskId = '';
    loadTasks();
  }

  function demoCode(env) {
    return env === 'sql'
      ? 'SELECT order_id, amount\nFROM orders\nWHERE a = 1 OR b = 2 AND c = 3;'
      : 'scores = [80, 90, 70]\nbonus = 5\n\navg = sum(scores) / len(scores) + bonus\nprint(avg)';
  }

  /** 任务接口不可用时的降级：保留可编辑的本地示例，绝不白屏。 */
  function offlineTask(reason) {
    S.taskId = S.env === 'sql' ? 'sql-filter-01' : 'py-avg-01';
    if (D.taskTitle) ui.setText(D.taskTitle, '离线示例任务 · ' + reason);
    if (D.taskDesc) ui.setText(D.taskDesc, '接口未就绪，先用产品自带示例片段；后端恢复后重新载入即可。');
    paintKdp([], [], 0);
    if (S.editor) S.editor.setValue(demoCode(S.env));
    if (D.taskSel) ui.mount(D.taskSel, el('option', { text: '（离线示例）', attrs: { value: S.taskId } }));
  }

  function loadTasks() {
    api.tasks(S.env).then(function (list) {
      var items = list || [], opts = items.map(function (t) {
        return el('option', { text: t.title, attrs: { value: t.task_id } });
      });
      if (D.taskSel) ui.mount(D.taskSel, opts.length ? opts : el('option', { text: '（无任务）', attrs: { value: '' } }));
      var pick = S.taskId || (items[0] && items[0].task_id) || '';
      if (D.taskSel && pick) D.taskSel.value = pick;
      if (pick) loadTaskDetail(pick); else offlineTask('任务列表为空');
    }).catch(function (e) { fail(e, 'tasks', '任务列表不可用'); offlineTask('任务列表不可用（后端离线）'); });
  }

  function loadTaskDetail(taskId) {
    if (!taskId) return;
    S.taskId = taskId;
    api.task(taskId).then(function (t) {
      if (!t || !t.task_id) { offlineTask('任务详情为空'); return; }
      S.task = t;
      if (D.taskTitle) ui.setText(D.taskTitle, t.title || taskId);
      if (D.taskDesc) ui.setText(D.taskDesc, t.description || '（无描述）');
      if (S.editor) S.editor.setValue(t.initial_code || demoCode(S.env));
      paintKdp(t.kdp || [], [], 0);
    }).catch(function (e) { fail(e, 'task', '任务详情不可用'); offlineTask('任务详情不可用'); });
  }

  function paintKdp(kdp, reached, cur) {
    if (!D.kdp) return;
    if (!kdp || !kdp.length) { ui.empty(D.kdp, '本任务暂无决策点分解（KDP）'); return; }
    /* 进度胶囊：让"我现在走到哪一步"一眼可读，不必去数节点 */
    if (D.kdpChip) {
      ui.setText(D.kdpChip, '第 ' + (Math.min(cur + 1, kdp.length)) + ' / ' + kdp.length + ' 步');
      mFlash(D.kdpChip, 'rgba(13,148,136,.30)');
    }
    ui.mount(D.kdp, kdp.map(function (k, i) {
      var cls = 'kdp-node' + (i === cur ? ' is-current' : '') +
        ((reached || []).indexOf(k.id) >= 0 || i < cur ? ' is-done' : '') + (i > cur ? ' is-locked' : '');
      return ui.tooltip(el('div', { className: cls, attrs: { role: 'listitem', 'data-kdp': k.id } }, [
        el('span', { className: 'small mono', text: 'KDP-' + (i + 1) }),
        el('span', { className: 'small', text: k.title })
      ]), (k.cet ? k.cet + ' · ' : '') + (k.note || k.title) + (i === cur ? '（当前决策点）' : ''));
    }));
    /* 决策点整排依次落位：只在第一次渲染时做，避免每次运行都重播 */
    if (!S.kdpAnimated) {
      mStagger(ui.qsa('.kdp-node', D.kdp), { stagger: 0.05 });
      S.kdpAnimated = true;
    }
  }

  /* ---------------------------------------------------------------- 运行 --- */

  function setRunning(on) {
    S.running = on;
    if (!D.runBtn) return;
    D.runBtn.classList.toggle('is-loading', on);
    D.runBtn.classList.toggle('is-disabled', on);
    /* 只改按钮内的文字节点，不要把按钮整个重写——
       否则 .btn-run-label 会被抹掉，按钮文案样式也就丢了。 */
    var label = ui.qs('.btn-run-label', D.runBtn);
    if (label) ui.setText(label, on ? '运行中…' : '运行代码');
    else ui.setText(D.runBtn, on ? '运行中…' : '运行代码');
  }

  /* 把"现在给到第几级、这一级是什么意思"用人话写在 AI 面板顶部。
     原来的界面只顾着画阶梯，学生看不出"我刚才拿到的是哪一档"。 */
  var LEVEL_HINT = [
    '还没给过提示。运行失败后，AI 会从最低一级开始。',
    '只告诉你哪一行有问题，不解释原因——先自己读一遍那行代码。',
    '告诉你这属于哪一类概念问题，并举一个跟你的代码无关的小例子。',
    '给你一个带空格的半成品骨架，关键部分要你自己填。',
    '完整讲解加完整改法，同时会给你追加一道同类型变式题。'
  ];

  function paintTutorLevel(level) {
    var lv = ui.clampLevel(level);
    if (D.tutorBadge) ui.setText(D.tutorBadge, 'L' + lv + ' ' + ['不介入', '定位', '归因', '局部', '兜底'][lv]);
    if (D.tutorHint) ui.setText(D.tutorHint, LEVEL_HINT[lv] || LEVEL_HINT[0]);
  }
  function code() { return S.editor ? S.editor.getValue() : ''; }

  function runNow() {
    if (S.running) return;
    if (!S.taskId) { ui.notify.err('任务未就绪，无法运行'); return; }
    var src = code();
    if (S.editor) S.editor.clearMarks();
    setRunning(true);
    if (D.runStatus) { D.runStatus.className = 'chip'; ui.setText(D.runStatus, '执行中…'); }
    api.run({ student_id: S.sid, task_id: S.taskId, env: S.env, code: src }).then(function (res) {
      S.runId = (res && res.run_id) || null;
      paintRun(res);
      return (res && (res.ok === false || (res.tests && res.tests.failed > 0))) ? intervene(src, true) : null;
    }).catch(function (e) { paintRunFail(e); fail(e, 'run', '运行失败'); })
      .then(function () { setRunning(false); });
  }

  function paintRun(res) {
    var ok = !!(res && res.ok), blocks = [];
    if (res && res.stdout) blocks.push(el('div', { className: 'stack' }, [el('div', { className: 'label', text: 'stdout' }), el('pre', { className: 'mono', text: String(res.stdout) })]));
    if (res && res.stderr) blocks.push(el('div', { className: 'stack' }, [el('div', { className: 'label', text: 'stderr' }), el('pre', { className: 'mono', text: String(res.stderr) })]));
    if (D.runbar) { D.runbar.classList.toggle('is-ok', ok); D.runbar.classList.toggle('is-err', !ok); }
    if (D.runOut) {
      D.runOut.className = 'run-out ' + (ok ? 'is-ok' : 'is-err');
      ui.mount(D.runOut, blocks.length ? blocks : el('div', { className: 'small muted', text: '（无输出）' }));
    }
    if (D.runStatus) { D.runStatus.className = 'chip ' + (ok ? 'chip-ok' : 'chip-err'); ui.setText(D.runStatus, ok ? '通过' : '失败'); }
    if (D.runDur) ui.setText(D.runDur, ui.fmtDuration(res && res.duration_ms));

    /* v1.3：底部动作条的状态胶囊与结果面板边框同源，保证"过没过"在任何位置都能一眼看到 */
    S.ranOnce = true;
    if (ok) { S.failStreak = 0; } else { S.failStreak += 1; }
    if (D.actionStatus) {
      D.actionStatus.className = 'chip ' + (ok ? 'chip-ok' : 'chip-err');
      ui.setText(D.actionStatus, ok ? '已通过' : '未通过 · 第 ' + S.failStreak + ' 次');
      mPop(D.actionStatus, ok);
    }
    ui.qsa('.panel-result').forEach(function (p) { p.classList.toggle('is-ok', ok); p.classList.toggle('is-err', !ok); });
    /* 通过：在结果面板标题旁画一个对勾（Lottie）；失败：清掉，并闪一下出错行 */
    paintResultBadge(D.runStatus, ok);
    if (!ok) mFlash(D.runOut, 'rgba(220,38,38,.28)');
    paintFirstStep(ok);
    updateHintFab();
    /* 连续两次没通过 → 主动把"要不要提示"摆到眼前（但内容仍不展开） */
    if (!ok && S.failStreak === 2 && !S.hintFabDismissed) {
      ui.notify.ok('连续 2 次没通过。右下角可以要一个「只指出位置、不告诉答案」的提示。');
    }

    var sig = (res && res.signals) || {}, rows = [];
    if (res && res.run_id) rows.push(['run', res.run_id]);
    if (sig.error_kind) rows.push(['错误类型', sig.error_kind]);
    if (sig.line) rows.push(['定位', '第 ' + sig.line + ' 行']);
    if (res && res.cet && res.cet.primary) {
      var cf = Number(res.cet.confidence);
      rows.push(['归因', res.cet.primary + (isFinite(cf) ? '（置信度 ' + cf.toFixed(2) + '）' : '')]);
    }
    if (sig.static_hints && sig.static_hints.length) rows.push(['静态提示', sig.static_hints.join(' / ')]);
    if (D.runMeta) ui.mount(D.runMeta, rows.length ? rows.map(function (r) {   /* components.css：.run-meta 用 · 自动分隔行内项 */
      return el('span', {}, [el('span', { className: 'label', text: r[0] + ' ' }), el('span', { className: 'mono num', text: r[1] })]);
    }) : el('span', { className: 'small muted', text: '无执行信号' }));

    var t = res && res.tests;
    if (D.tests) {
      if (!t || !t.total) { ui.mount(D.tests, null); }
      else {
        /* 判题结果组织方式（对齐主流平台）：
           ① 一行摘要永远可见；② 明细默认折叠；③ 失败用例排最前。 */
        var detail = (t.detail || []).slice();
        var failed = detail.filter(function (d) { return !d.ok; });
        var others = detail.filter(function (d) { return d.ok; });
        var ordered = failed.concat(others).slice(0, 8);
        var summary = el('div', { className: 'row small' }, [
          ui.chip(t.failed ? 'FAIL' : 'PASS', t.failed ? 'chip-err' : 'chip-ok'),
          el('span', { text: '用例 ' + t.passed + ' / ' + t.total + ' 通过' })
        ]);
        var rows = ordered.map(function (d) {
          return el('div', { className: 'row small test-case' + (d.ok ? '' : ' is-fail') }, [
            ui.chip(d.ok ? 'PASS' : 'FAIL', d.ok ? 'chip-ok' : 'chip-err'),
            el('span', { text: d.name || '' }),
            el('span', {
              className: 'mono muted',
              text: '期望 ' + (d.expected === undefined ? '—' : d.expected) +
                ' / 实际 ' + (d.actual === undefined ? '—' : d.actual)
            })
          ]);
        });
        ui.mount(D.tests, el('div', { className: 'stack' }, [
          summary,
          el('details', { className: 'fold', attrs: { open: failed.length ? '' : null } }, [
            el('summary', {
              className: 'fold-summary',
              text: (failed.length ? '失败 ' + failed.length + ' 条（已排在最前）' : '全部用例') + ' · 点开看每条的期望与实际'
            }),
            el('div', { className: 'stack', attrs: { style: 'padding:0 var(--sp-3) var(--sp-3)' } }, rows)
          ])
        ]));
      }
    }
    var line = (sig.evidence_span && sig.evidence_span.line_start) || sig.line;
    if (S.editor && !ok && line) S.editor.markLines([Number(line)]);
    if (res && res.kdp) paintKdp((S.task && S.task.kdp) || [], res.kdp.reached || [], Number(res.kdp.index) || 0);
  }

  function paintRunFail(err) {
    S.failStreak += 1;
    if (D.runbar) { D.runbar.classList.remove('is-ok'); D.runbar.classList.add('is-err'); }
    if (D.runOut) {
      D.runOut.className = 'run-out is-err';
      ui.mount(D.runOut, el('pre', { className: 'mono', text: '运行请求失败：' + api.describeError(err) }));
    }
    if (D.runStatus) { D.runStatus.className = 'chip chip-err'; ui.setText(D.runStatus, '请求失败'); }
    if (D.actionStatus) { D.actionStatus.className = 'chip chip-err'; ui.setText(D.actionStatus, '请求失败'); }
    ui.qsa('.panel-result').forEach(function (p) { p.classList.remove('is-ok'); p.classList.add('is-err'); });
    updateHintFab();
    if (D.runDur) ui.setText(D.runDur, '—');
    ui.empty(D.tests, '无测试结果（执行服务不可用）');
  }

  /* ---------------------------------------------------------------- 干预 --- */

  function intervene(src, auto) {
    if (S.mode === 'test') { note('未受助测试中：本次失败不提供干预内容（前端与后端同时拦截）。'); return Promise.resolve(); }
    if (auto && S.runId && S.autoDone === S.runId) return Promise.resolve();  /* 同一次运行只自动干预一次 */
    S.autoDone = S.runId;
    return api.intervene({ student_id: S.sid, task_id: S.taskId, env: S.env, code: src, mode: S.mode, escalate: false })
      .then(handleIntervene)
      .catch(function (e) {
        if (api.isAiLocked(e)) { applyMode('test', false); note('AI 入口已关闭：' + (e.message || '未受助测试进行中')); return; }
        note('干预请求失败：' + api.describeError(e));
        fail(e, 'intervene', '干预不可用');
      });
  }

  function handleIntervene(res) {
    if (!res) { note('干预响应为空'); return; }
    if (res.run) paintRun(res.run);
    if (res.mode === 'control' && res.answer) paintControl(res);
    else if (res.intervention) paintGuided(res.intervention, res);
    else if (res.answer) paintControl(res);
    else note('本次未产生干预（策略判定为 L0 不介入）。');
    if (res.state_after) { S.state = res.state_after; paintState(res.state_after); }
    if (res.rail_event) pushRail(res.rail_event);

    /* L1 提示很轻，只弹浮标，不抢注意力（对齐"内容默认不展开"）；
       升到 L2 及以上是实质帮助，说明学生已经卡住了，这时把面板打开给他看。 */
    var lv = (res.intervention && Number(res.intervention.level)) || 0;
    if (lv >= 2) {
      setTutorOpen(true);
    } else if (lv === 1 && !S.tutorOpen) {
      ui.notify.info('AI 给了一条最低级别的提示（只指出位置，不含答案）。点右下角查看。');
    }
    updateHintFab();
  }

  function card(level) {
    var c = el('div', { className: 'intervention level-' + ui.clampLevel(level) });
    c.style.borderLeftColor = ui.levelVar(level);
    return c;
  }
  function wrapText(text) {
    var n = el('div', { text: text });
    n.style.whiteSpace = 'pre-wrap';
    return n;
  }

  function paintGuided(iv, env) {
    var level = ui.clampLevel(iv.level);
    S.level = level;
    if (iv.why && iv.why.state && typeof iv.why.state.budget_left === 'number') S.budget = iv.why.state.budget_left;
    ui.applyTint(level, document.documentElement);
    paintLadder();
    paintTutorLevel(level);

    var c = card(level), body = el('div', { className: 'intervention-body' });
    ui.append(c, el('div', { className: 'intervention-head' }, [
      ui.levelBadge(level),
      ui.chip((iv.cet || '—') + (iv.cet_name ? ' · ' + iv.cet_name : ''), 'chip-cet'),
      iv.kdp ? ui.chip('决策点 ' + iv.kdp) : null,
      ui.chip(iv.generated_by === 'llm' ? '模型生成（受约束）' : '模板生成')
    ]));
    ui.append(body, wrapText(iv.text || '（本级不提供文字内容）'));
    if (iv.blocked_slots && iv.blocked_slots.length) {
      ui.append(body, el('div', { className: 'row small' }, [el('span', { className: 'muted', text: '本级禁用槽位：' })]
        .concat(iv.blocked_slots.map(function (s) { return ui.chip(s, 'chip-warn'); }))));
    }
    if (iv.violations && iv.violations.length) {   /* 契约：越界过滤结果必须在卡片内可见 */
      var v = el('div', { className: 'small', text: '本次输出已被越界过滤：' + iv.violations.map(function (x) {
        return (x.rule || '') + (x.action ? '（' + x.action + '）' : '') + (x.detail ? '：' + x.detail : '');
      }).join('；') });
      v.style.color = 'var(--warn)';
      body.appendChild(v);
    }
    c.appendChild(body);

    /* 卡片入场：等级越高，入场的"落定感"越强（配合色温变化，让人察觉 AI 帮得更多了） */
    if (M) M.interventionCard(c, level);

    if (iv.why) {   /* 契约：卡片必须有一句「为什么给这一级」 */
      var st = iv.why.state || {}, extra = ['覆盖度 ' + (st.coverage || '—')];
      if (typeof st.dependency === 'number') extra.push('依赖度 ' + ui.fmtNum(st.dependency));
      if (typeof st.fail_count === 'number') extra.push('同知识点失败 ' + st.fail_count + ' 次');
      if (typeof iv.why.strictness === 'number') extra.push('严格度 ' + ui.fmtNum(iv.why.strictness));
      if (iv.why.budget_effect) extra.push('预算影响 ' + iv.why.budget_effect);
      ui.append(c, el('div', { className: 'intervention-why' }, [
        el('div', { text: '为什么给这一级：' + (iv.why.rule || '（未给出规则依据）') }),
        el('div', { className: 'small muted', text: extra.join(' · ') })
      ]));
    }
    if (env && env.prevention) ui.append(c, el('div', { className: 'row' }, ui.chip('预防性干预：跨系统提前介入', 'chip-ok')));

    var locked = level >= S.maxLevel || S.mode === 'test';
    var btn = el('button', { type: 'button', className: 'btn btn-ghost btn-sm btn-next', text: '申请更高一级' });
    btn.disabled = locked;
    btn.classList.toggle('is-disabled', locked);
    btn.addEventListener('click', function () { nextLevel(iv, btn); });
    ui.tooltip(btn, locked
      ? ('干预上限为 L' + S.maxLevel + '（教师端严格度' + (S.strictness === null ? '未知' : ' ' + ui.fmtNum(S.strictness)) + '），无法升级')
      : '调用 POST /api/next-level 申请升级一级');
    ui.append(c, el('div', { className: 'panel-foot row' }, btn));
    push(c);
  }

  /** 对照模式：必须让观众一眼看出与引导模式的区别。 */
  function paintControl(res) {
    var a = res.answer || {};
    var c = el('div', { className: 'intervention' });   /* 不给 level-N：对照模式不占用干预等级色 */
    c.style.borderLeftColor = 'var(--warn)';
    ui.append(c, el('div', { className: 'intervention-head' }, [
      ui.chip('对照组模式', 'chip-warn'), ui.chip('直接给出答案', 'chip-warn'), ui.chip('不计入干预等级')
    ]));
    var body = el('div', { className: 'intervention-body' }, wrapText(a.text || '（无答案文本）'));
    if (a.code) ui.append(body, el('pre', { className: 'mono', text: String(a.code) }));
    c.appendChild(body);
    ui.append(c, el('div', { className: 'intervention-why' }, [
      el('div', { text: '为什么给这一级：' + (res.note || '对照模式：直接给出答案') }),
      el('div', { className: 'small muted', text: '对照组仅用于同班交叉实验：引导模式下系统不会给出可直接提交的答案，只给 L1–L4 分级干预。' })
    ]));
    push(c);
  }

  function nextLevel(iv, btn) {
    if (S.mode === 'test') { ui.notify.err('未受助测试中，AI 入口已关闭'); return; }
    btn.disabled = true;
    btn.classList.add('is-loading', 'is-disabled');
    api.nextLevel({
      student_id: S.sid, task_id: S.taskId, env: S.env, code: code(), mode: S.mode,
      cet: iv.cet, kdp: iv.kdp, level: ui.clampLevel(iv.level) + 1, escalate: true
    }).then(function (res) {
      var payload = (res && res.intervention) ? res.intervention : (res && res.level !== undefined ? res : null);
      if (payload) { note('已按学生申请升级：' + ui.levelText(payload.level)); paintGuided(payload, res); }
      else if (res && res.error) ui.notify.err(res.error.message || '升级被拒绝');
      else ui.notify.info('当前等级已是策略允许的上限');
      if (res && res.state_after) { S.state = res.state_after; paintState(res.state_after); }
      if (res && res.rail_event) pushRail(res.rail_event);
    }).catch(function (e) {
      if (api.isAiLocked(e)) applyMode('test', false); else fail(e, 'next', '升级失败');
    }).then(function () { btn.disabled = false; btn.classList.remove('is-loading', 'is-disabled'); });
  }

  /* ---------------------------------------------------------- 阶梯/预算 --- */

  function paintLadder() {
    var prevLevel = S.paintedLevel;
    ui.ladder(D.ladder, {
      maxLevel: S.maxLevel, active: S.level, lockedText: '被教师端严格度锁死',
      onPick: function (level, locked, expanded) { showSpec(level, locked, expanded); }
    });
    paintBudget();
    /* 阶梯刚被重建：让"当前级"落定、锁死级收拢——等级变化必须看得见 */
    if (M && D.ladder && prevLevel !== S.level) {
      var steps = ui.qsa('.ladder-step', D.ladder);
      if (steps.length) M.stagger(steps, { y: 5, stagger: 0.03 });
    }
    S.paintedLevel = S.level;
  }

  /** 点击某级：只展示「该级会做什么 / 被禁止什么」，不直接给内容（详情在阶梯内展开）。 */
  function showSpec(level, locked, expanded) {
    if (!D.ladderDetail) return;
    var spec = ui.LEVEL_SPEC[ui.clampLevel(level)];
    if (!expanded) {
      ui.setText(D.ladderDetail, '点击阶梯中的某一级，展开「该级会做什么 / 被禁止什么」；此处不展示任何干预内容。');
      return;
    }
    ui.mount(D.ladderDetail, el('div', { className: 'row small muted' }, [
      ui.levelBadge(spec.level),
      el('span', { text: locked ? '已锁死（严格度上限 L' + S.maxLevel + '）' : '会做什么：' + spec.does })
    ]));
  }

  function paintBudget() {
    if (!D.budgetFill || !D.budgetLabel) return;
    var known = typeof S.budget === 'number', r = known ? Math.max(0, Math.min(1, S.budget)) : 0;
    /* components.css 约定：.budget-bar 上的 --budget 驱动 .budget-fill 宽度 */
    var bar = D.budgetFill.parentNode;
    if (bar && bar.style) bar.style.setProperty('--budget', (r * 100) + '%');
    D.budgetFill.style.width = (r * 100) + '%';
    if (D.budgetRing) ui.mount(D.budgetRing, ui.ring(r, { small: true, color: ui.levelVar(S.level), label: '帮助预算剩余' }));
    ui.setText(D.budgetLabel, (known ? '帮助预算剩余 ' + Math.round(r * 100) + '%' : '帮助预算：本任务尚无干预消耗记录') +
      ' · 上限 L' + S.maxLevel + (S.strictness === null ? '' : '（严格度 ' + ui.fmtNum(S.strictness) + '）'));
  }

  /* ---------------------------------------------------------- 学习者状态 --- */

  function paintState(st) {
    if (!D.learner) return;
    if (!st) { ui.empty(D.learner, '学习者状态不可用'); return; }
    var sum = st.summary || {}, cov = sum.coverage || {}, kps = st.kps || [], rows = [];
    /* components.css 提供三态配色：is-touched / is-guided / is-independent（刻意不用百分比） */
    var STATE_CLASS = { '未触及': 'is-touched', '需引导完成': 'is-guided', '可独立完成': 'is-independent' };
    var row = function (label, value, cls) {
      rows.push(el('div', { className: 'state-row' }, [
        el('span', { text: label }),
        el('span', { className: 'state-value mono num' + (cls ? ' ' + cls : ''), text: value })
      ]));
    };
    LEVELS.forEach(function (k) { row(k, (cov[k] === undefined ? 0 : cov[k]) + ' 个知识点', STATE_CLASS[k]); });
    if (sum.total_kp !== undefined) row('知识点总数', String(sum.total_kp));
    if (sum.independence_index !== undefined) row('独立指数（0–1，越高越独立）', ui.fmtNum(sum.independence_index));
    if (sum.repeat_error_rate !== undefined) row('同 CET 重复犯错率', ui.fmtNum(sum.repeat_error_rate));
    rows.push(el('div', { className: 'small muted', text: '刻意不使用「掌握度百分比」：覆盖度只由执行证据更新（三态），依赖度为近 N 次所需最高干预等级均值。' }));
    rows.push(el('div', { className: 'divider' }));

    if (!kps.length) rows.push(el('div', { className: 'empty', text: '尚无知识点状态记录' }));
    kps.slice(0, 6).forEach(function (kp) {
      var btn = el('button', { type: 'button', className: 'btn btn-ghost btn-sm provenance-btn', text: '证据' });
      btn.addEventListener('click', function () { openProvenance(kp.kp_id, kp.name); });
      rows.push(el('div', { className: 'state-row' }, [
        el('div', { className: 'stack' }, [
          el('span', { text: kp.name || kp.kp_id }),
          el('div', { className: 'row small muted' }, [ui.envChip(kp.env), el('span', { className: 'mono', text: kp.kp_id || '' }),
            el('span', { text: '证据 ' + (kp.evidence_count === undefined ? '—' : kp.evidence_count) + ' 条' })])
        ]),
        el('span', { className: 'spacer' }),
        el('div', { className: 'row' }, [
          ui.chip(kp.coverage || '—', kp.coverage === '可独立完成' ? 'chip-ok' : (kp.coverage === '需引导完成' ? 'chip-warn' : '')),
          el('span', { className: 'small mono muted', text: '依赖度 ' + ui.fmtNum(kp.dependency) }),
          (kp.last_level === undefined || kp.last_level === null) ? null : ui.levelBadge(kp.last_level),
          btn
        ])
      ]));
    });
    ui.mount(D.learner, rows);
  }

  /* ------------------------------------------------------------ 证据抽屉 --- */

  function openProvenance(kpId, kpName) {
    var kps = (S.state && S.state.kps) || [];
    return ui.drawer({
      title: '执行证据（Provenance）',
      subtitle: '状态数字的构成依据：执行结果 + 干预事件，可逐条追溯，不是模型自评',
      build: function (body) {
        if (kpId) {
          ui.skeleton(body, 3);
          api.provenance(S.sid, kpId).then(function (d) { ui.mount(body, evidenceNodes(d, kpName || kpId)); })
            .catch(function (e) { ui.empty(body, '证据接口不可用：' + api.describeError(e)); });
          return;
        }
        if (!kps.length) { ui.empty(body, '尚无知识点记录（先完成一次运行）'); return; }
        ui.mount(body, el('div', { className: 'stack' }, [
          el('div', { className: 'small muted', text: '选择一个知识点，查看构成其状态的执行证据条目。' })
        ].concat(kps.map(function (kp) {
          var btn = el('button', { type: 'button', className: 'btn btn-ghost btn-sm', text: '查看证据条目' });
          btn.addEventListener('click', function () { ui.closeDrawer(); openProvenance(kp.kp_id, kp.name); });
          return el('div', { className: 'state-row' }, [
            el('div', { className: 'stack' }, [el('span', { text: kp.name || kp.kp_id }),
              el('span', { className: 'small muted mono', text: (kp.kp_id || '') + ' · 证据 ' + (kp.evidence_count === undefined ? '—' : kp.evidence_count) + ' 条' })]),
            el('div', { className: 'row' }, [ui.chip(kp.coverage || '—'), btn])
          ]);
        }))));
      }
    });
  }

  function evidenceNodes(data, title) {
    var items = (data && data.items) || [];
    if (!items.length) return el('div', { className: 'empty', text: '该知识点暂无执行证据条目' });
    var rows = items.map(function (it) {
      return [
        el('span', { className: 'mono small', text: ui.fmtDateTime(it.at) }),
        it.env ? ui.envChip(it.env) : null,
        [el('div', { text: it.task || '—' }), it.note ? el('div', { className: 'small muted', text: it.note }) : null],
        it.ok === null ? null : ui.chip(it.ok ? '通过' : '失败', it.ok ? 'chip-ok' : 'chip-err'),
        it.level === null ? null : ui.levelBadge(it.level)
      ];
    });
    return el('div', { className: 'stack' }, [
      el('div', { className: 'panel-title', text: title || '证据条目' }),
      ui.dataTable(['时间', '环境', '任务 / 说明', '执行结果', '干预等级'], rows),
      el('div', { className: 'small muted', text: '时间 / 环境 / 任务 / 执行结果 / 干预等级 —— 每条都来自执行器与干预事件日志。' })
    ]);
  }

  /* ---------------------------------------------------------------- 导轨 --- */

  function pushRail(evt) {
    if (!evt) return;
    if (!S.rail) S.rail = { axis: {}, events: [], links: [] };
    if (!S.rail.events) S.rail.events = [];
    var dup = S.rail.events.some(function (e) {
      return e && e.cet === evt.cet && e.env === evt.env && e.task_id === evt.task_id && e.at === evt.at;
    });
    if (!dup) S.rail.events.push({
      id: 'local-' + S.rail.events.length, env: evt.env, task_id: evt.task_id,
      task_title: (S.task && S.task.title) || evt.task_id, cet: evt.cet,
      level: S.level, kind: evt.type || 'detect', at: evt.at, resolved: false
    });
    paintRail();
  }

  function paintRail() { ui.rail(D.rail, S.rail); }

  /* -------------------------------------------------------- 载入与轮询 --- */

  function refreshState() {
    api.state(S.sid).then(function (st) { S.state = st; paintState(st); })
      .catch(function (e) { fail(e, 'state', '学习者状态不可用'); ui.empty(D.learner, '学习者状态不可用（后端未就绪）'); });
  }

  function refreshRail() {
    api.rail(S.sid).then(function (d) { S.rail = d || { events: [], links: [] }; paintRail(); })
      .catch(function (e) { fail(e, 'rail', '跨系统导轨不可用'); ui.empty(D.rail, '导轨数据不可用（后端未就绪）'); });
  }

  function loadStrictness() {
    api.teacherOverview('default').then(function (d) { applyStrictness(d && d.strictness, d && d.max_level); })
      .catch(function () { /* 静默：15 秒轮询会重试 */ });
  }

  function poll() {
    loadStrictness();
    api.experimentSession(S.sid).then(function (d) {
      if (d.mode !== S.mode) { applyMode(d.mode, false); ui.notify.info('实验模式已切换为：' + d.mode); }
    }).catch(function () { /* 静默 */ });
  }

  function applyStrictness(strictness, maxLevel) {
    var n = (strictness === null || strictness === undefined || strictness === '') ? null : Number(strictness);
    var ns = isFinite(n) ? n : null;
    var nm = (maxLevel === null || maxLevel === undefined) ? api.previewMaxLevel(ns === null ? 0 : ns) : ui.clampLevel(maxLevel);
    if (ns === S.strictness && nm === S.maxLevel) return;   /* 轮询无变化则不重绘 */
    S.strictness = ns;
    S.maxLevel = nm;
    if (D.strictChip) {
      ui.setText(D.strictChip, '严格度 ' + (ns === null ? '—' : ui.fmtNum(ns)));
      ui.tooltip(D.strictChip, '由教师决策台按班级设定：数值越高，AI 帮得越少。每 15 秒同步一次。');
    }
    if (D.capChip) {
      ui.setText(D.capChip, 'AI 最多帮到 L' + nm);
      ui.tooltip(D.capChip, '本班当前上限：L' + nm + '。超过这一级的提示被服务端锁死，学生无法申请。');
    }
    if (D.actionStrict) {
      ui.setText(D.actionStrict, '本班 AI 上限 L' + nm + '（' +
        ['不介入', '只指出位置', '说出概念', '给半成品骨架', '完整讲解'][nm] + '）');
    }
    paintLadder();
  }

  /* ------------------------------------------------------------ 实验模式 --- */

  function applyMode(mode, silent) {
    var m = (mode === 'control' || mode === 'test') ? mode : 'guided';
    var changed = m !== S.mode, isTest = m === 'test';
    S.mode = m;
    ui.qsa('.mode-pill', D.modeSwitch || document).forEach(function (p) { p.classList.toggle('is-active', p.getAttribute('data-mode') === m); });
    if (D.banner) {
      D.banner.hidden = (m === 'guided');
      D.banner.style.display = (m === 'guided') ? 'none' : '';
      D.banner.classList.toggle('is-test', isTest);
    }
    if (D.modeChip) {
      D.modeChip.className = 'chip ' + (isTest ? 'chip-err' : (m === 'control' ? 'chip-warn' : 'chip-ok'));
      ui.setText(D.modeChip, isTest ? '未受助测试' : (m === 'control' ? '对照组模式' : '引导模式'));
    }
    if (D.lock) {   /* 未受助测试：物理遮挡 .tutor-panel，不可绕过 */
      D.lock.hidden = !isTest;
      D.lock.style.display = isTest ? '' : 'none';
      if (isTest) {
        setTutorOpen(true);   /* 被锁的面板必须可见，否则学生以为是"没提示"而不是"不许提示" */
        if (D.tutorPanel) ui.ensurePositioned(D.tutorPanel, 'position:relative');
        ui.ensurePositioned(D.lock, 'position:absolute;inset:0;z-index:5;display:flex;align-items:center;justify-content:center;background:rgba(8,10,14,.94)');
      }
      updateHintFab();
    }
    ui.qsa('.btn-next', D.stream || document).forEach(function (b) {
      var off = isTest || S.level >= S.maxLevel;
      b.disabled = off;
      b.classList.toggle('is-disabled', off);
    });
    paintLadder();
    if (changed && !silent) {
      note(isTest ? '实验模式已切换为「未受助测试」：AI 入口已关闭，本次提交不提供任何干预内容。'
        : (m === 'control' ? '实验模式已切换为「对照模式」：将直接给出完整修正（仅用于同班交叉实验对照）。'
          : '实验模式已切换为「引导模式」：恢复 L0–L4 分级引导干预。'));
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

})();
