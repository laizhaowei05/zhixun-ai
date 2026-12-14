/* ==========================================================================
 * zhixun/static/js/ui.js —— 通用 UI 原语
 *
 * 职责：
 *   1. DOM 小工具：el / qs / qsa / clear / mount（全部基于 createElement + textContent，
 *      不使用 innerHTML 拼接接口返回文本，防 XSS）。
 *   2. 反馈：toast（契约禁止 alert）、drawer（证据抽屉）、tooltip、empty / skeleton 空态。
 *   3. ring 环形进度（SVG，stroke 用 currentColor）。
 *   4. 等级 → 颜色令牌映射（levelVar / levelBadge / applyTint）与 L0–L4 语义表。
 *   5. 时间与数值格式化（tabular-nums 由 CSS 保证）。
 *   6. 共享视觉组件：ladder 干预阶梯、rail 跨系统导轨、dataTable / kvRow 通用表格与键值行
 *      —— 学生页与教师页复用同一套渲染（布局契约见 css/components.css）。
 *
 * 依赖：无。导出全局 ZX.ui。
 * 备注：z-index 与固定定位优先交给 base.css / components.css；
 *      仅当检测到计算样式为 static 时才注入兜底内联样式（ensurePositioned）。
 * ========================================================================== */
(function (global) {
  'use strict';

  var ZX = (global.ZX = global.ZX || {});
  var SVG_NS = 'http://www.w3.org/2000/svg';

  /* --------------------------------------------------------------- DOM --- */

  function el(tag, opts, children) {
    var node = document.createElement(tag);
    opts = opts || {};
    if (opts.className) node.className = opts.className;
    if (opts.text !== undefined && opts.text !== null) node.textContent = String(opts.text);
    if (opts.attrs) {
      Object.keys(opts.attrs).forEach(function (k) {
        var v = opts.attrs[k];
        if (v === null || v === undefined || v === false) return;
        node.setAttribute(k, v === true ? '' : String(v));
      });
    }
    if (opts.style) {
      Object.keys(opts.style).forEach(function (k) { node.style.setProperty(k, opts.style[k]); });
    }
    if (opts.on) {
      Object.keys(opts.on).forEach(function (evt) { node.addEventListener(evt, opts.on[evt]); });
    }
    append(node, children);
    return node;
  }

  function svgEl(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (attrs[k] === null || attrs[k] === undefined) return;
      /* SVG 元素上 className 不是 class：必须显式写成 class 属性，否则样式不生效 */
      node.setAttribute(k === 'className' ? 'class' : k, String(attrs[k]));
    });
    return node;
  }

  function append(parent, children) {
    if (!parent || children === undefined || children === null) return parent;
    var list = Array.isArray(children) ? children : [children];
    list.forEach(function (c) {
      if (c === null || c === undefined || c === false) return;
      parent.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
    return parent;
  }

  function qs(sel, root) { return (root || document).querySelector(sel); }
  function qsa(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  function clear(node) {
    if (!node) return node;
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  function setText(node, text) {
    if (node) node.textContent = (text === null || text === undefined) ? '' : String(text);
    return node;
  }

  /** 全部 DOM 操作前判空：找不到节点时静默返回，绝不抛错导致白屏。 */
  function mount(sel, children) {
    var node = typeof sel === 'string' ? qs(sel) : sel;
    if (!node) return null;
    clear(node);
    append(node, children);
    return node;
  }

  function empty(node, message) {
    var host = typeof node === 'string' ? qs(node) : node;
    if (!host) return null;
    return mount(host, el('div', { className: 'empty', text: message || '暂无数据' }));
  }

  function skeleton(node, rows) {
    var host = typeof node === 'string' ? qs(node) : node;
    if (!host) return null;
    var n = rows || 3;
    var items = [];
    for (var i = 0; i < n; i++) items.push(el('div', { className: 'skeleton', style: { height: '18px' } }));
    return mount(host, el('div', { className: 'stack' }, items));
  }

  /** 若组件自身没有定位（CSS 未覆盖），才注入兜底内联样式。 */
  function ensurePositioned(node, fallbackCss) {
    if (!node || !global.getComputedStyle) return node;
    try {
      if (global.getComputedStyle(node).position === 'static') {
        node.style.cssText += ';' + fallbackCss;
      }
    } catch (e) { /* 忽略 */ }
    return node;
  }

  /* -------------------------------------------------------------- 等级 --- */

  var LEVEL_NAMES = ['不介入', '定位', '归因', '局部', '兜底'];

  /** L0–L4 语义边界（源自项目计划书 2.4.2，阶梯点击时展示，不直接给内容）。 */
  var LEVEL_SPEC = [
    {
      level: 0, name: '不介入', does: '记录并静默观察，不向学生推送任何干预内容。',
      forbids: '不产生干预文本；仅写入证据与导轨事件。'
    },
    {
      level: 1, name: '定位', does: '只指出「哪里」有问题：第几行 / 哪个结构 / 哪个子句。',
      forbids: '不得出现概念名称；不得出现任何形式的正确代码或伪代码；不得出现「应该」类指令。'
    },
    {
      level: 2, name: '归因', does: '说出「是哪一类概念」（CET 名称），并给一个与学生当前代码无关的最小反例。',
      forbids: '不得出现学生代码中任何一行「应该改成什么」；反例必须来自题库内的独立示例。'
    },
    {
      level: 3, name: '局部', does: '在学生代码的最小区块内给出可迁移的半成品：占位符骨架 / 伪代码 / 该子句的结构模板。',
      forbids: '不得输出可直接运行的正确代码；骨架中的关键表达式必须以 ___ 占位。'
    },
    {
      level: 4, name: '兜底', does: '完整解析 + 完整修正 + 强制推送一道同 CET 变式题，并在教师端标记「需人工介入」。',
      forbids: '仅当同一知识点在本任务内累计 L1–L3 ≥ 3 次仍未独立修正时触发。'
    }
  ];

  function clampLevel(level) {
    var n = Number(level);
    if (!isFinite(n)) return 0;
    return Math.max(0, Math.min(4, Math.round(n)));
  }

  /** 等级 → 颜色令牌（禁止写死颜色）。 */
  function levelVar(level) { return 'var(--l' + clampLevel(level) + ')'; }
  function levelName(level) { return LEVEL_NAMES[clampLevel(level)]; }
  function levelText(level) { var l = clampLevel(level); return 'L' + l + ' ' + LEVEL_NAMES[l]; }

  function levelBadge(level, extraClass) {
    var l = clampLevel(level);
    var badge = el('span', {
      className: 'level-badge' + (extraClass ? ' ' + extraClass : ''),
      text: levelText(l),
      attrs: { 'data-level': l, title: 'L' + l + '：' + LEVEL_SPEC[l].does }
    });
    badge.style.color = levelVar(l);
    badge.style.borderColor = levelVar(l);
    return badge;
  }

  /** 把当前干预等级 tint 到某容器（契约：--tint 由当前干预等级驱动）。 */
  function applyTint(level, target) {
    var node = target ? (typeof target === 'string' ? qs(target) : target) : document.documentElement;
    if (node) node.style.setProperty('--tint', levelVar(level));
  }

  /* --------------------------------------------------------------- ring --- */

  /**
   * 环形进度。ratio ∈ [0,1]；stroke 使用 currentColor（契约要求）。
   * opts: {size, stroke, small, color, label}
   * 结构按 base.css 的 .ring 约定：外层 .ring 负责尺寸/颜色，内层 <svg> 画两圈。
   */
  function ring(ratio, opts) {
    opts = opts || {};
    var size = opts.size || 52;
    var sw = opts.stroke || 5;
    var r = (size - sw) / 2;
    var c = 2 * Math.PI * r;
    var pct = Math.max(0, Math.min(1, Number(ratio)));
    if (!isFinite(pct)) pct = 0;

    var wrap = el('span', {
      className: 'ring' + (opts.small ? ' ring-sm' : ''),
      attrs: { role: 'img', 'aria-label': (opts.label || '进度') + ' ' + Math.round(pct * 100) + '%' }
    });
    if (opts.color) wrap.style.color = opts.color;

    var svg = svgEl('svg', { viewBox: '0 0 ' + size + ' ' + size, width: size, height: size });
    svg.appendChild(svgEl('circle', { cx: size / 2, cy: size / 2, r: r, 'stroke-width': sw }));
    svg.appendChild(svgEl('circle', {
      cx: size / 2, cy: size / 2, r: r, 'stroke-width': sw,
      'stroke-dasharray': String(c), 'stroke-dashoffset': String(c * (1 - pct)),
      /* base.css 已对 circle:last-child 做 rotate(-90deg)，属性仅作无 CSS 时的兜底 */
      transform: 'rotate(-90 ' + (size / 2) + ' ' + (size / 2) + ')'
    }));
    wrap.appendChild(svg);
    return wrap;
  }

  /* -------------------------------------------------------------- toast --- */

  /** 多 toast 容器（base.css 的 .toast-stack；CSS 缺失时兜底为右下角固定列）。 */
  function toastHost() {
    var host = qs('.toast-stack');
    if (host) return host;
    host = el('div', { className: 'toast-stack' });
    if (document.body) document.body.appendChild(host);
    ensurePositioned(host, 'position:fixed;right:24px;bottom:24px;z-index:9000;display:flex;flex-direction:column-reverse;gap:8px;pointer-events:none;max-width:min(380px,86vw)');
    return host;
  }

  function toast(message, kind, ms) {
    var host = toastHost();
    if (!host) return null;
    var node = el('div', {
      className: 'toast' + (kind === 'err' ? ' is-err' : (kind === 'ok' ? ' is-ok' : '')),
      text: message === null || message === undefined ? '' : String(message),
      attrs: { role: 'status' }
    });
    host.appendChild(node);

    var life = ms || (kind === 'err' ? 5200 : 3200);
    var timer = global.setTimeout(function () {
      if (node.parentNode) node.parentNode.removeChild(node);
    }, life);
    node.addEventListener('click', function () {
      global.clearTimeout(timer);
      if (node.parentNode) node.parentNode.removeChild(node);
    });
    return node;
  }

  var notify = {
    info: function (m) { return toast(m, 'info'); },
    ok: function (m) { return toast(m, 'ok'); },
    err: function (m) { return toast(m, 'err'); }
  };

  /* ------------------------------------------------------------- drawer --- */

  var drawerState = null;

  function closeDrawer() {
    if (!drawerState) return;
    var d = drawerState;
    drawerState = null;
    if (d.root && d.root.parentNode) d.root.parentNode.removeChild(d.root);
    if (d.onKey) document.removeEventListener('keydown', d.onKey);
  }

  /**
   * 打开抽屉。
   * opts: {title, subtitle, foot, build(bodyEl)}
   * 返回 {root, body, close}。
   */
  function drawer(opts) {
    opts = opts || {};
    closeDrawer();

    var body = el('div', { className: 'drawer-body' });
    var head = el('div', { className: 'drawer-head' }, [
      el('div', { className: 'stack' }, [
        el('div', { className: 'panel-title', text: opts.title || '详情' }),
        opts.subtitle ? el('div', { className: 'small muted', text: opts.subtitle }) : null
      ]),
      el('button', {
        className: 'btn btn-ghost btn-sm', text: '关闭',
        attrs: { type: 'button', 'aria-label': '关闭抽屉' },
        on: { click: closeDrawer }
      })
    ]);

    var panel = el('aside', {
      className: 'drawer is-open',
      attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': opts.title || '详情' }
    }, [head, body, opts.foot ? el('div', { className: 'panel-foot' }, opts.foot) : null]);

    var backdrop = el('div', {
      className: 'drawer-backdrop',
      on: { click: closeDrawer }
    });

    var root = el('div', { attrs: { id: 'zx-drawer' } }, [backdrop, panel]);
    document.body.appendChild(root);

    ensurePositioned(root, 'position:fixed;inset:0;z-index:80');
    ensurePositioned(panel, 'position:fixed;top:0;right:0;bottom:0;width:min(460px,92vw);overflow:auto;z-index:81;background:var(--surface-1);border-left:1px solid var(--line)');
    ensurePositioned(backdrop, 'position:absolute;inset:0;background:rgba(3,5,8,.6)');

    if (typeof opts.build === 'function') {
      try { opts.build(body); } catch (e) {
        empty(body, '抽屉内容渲染失败');
      }
    }

    var onKey = function (evt) { if (evt.key === 'Escape') closeDrawer(); };
    document.addEventListener('keydown', onKey);
    drawerState = { root: root, body: body, panel: panel, onKey: onKey, close: closeDrawer };
    return drawerState;
  }

  /* ------------------------------------------------------------ tooltip --- */

  var tipNode = null;

  function hideTooltip() {
    if (tipNode && tipNode.parentNode) tipNode.parentNode.removeChild(tipNode);
    tipNode = null;
  }

  function attachTooltip(target, text) {
    if (!target || !text) return target;
    var show = function () {
      hideTooltip();
      tipNode = el('div', { className: 'tooltip' }, el('div', { className: 'tooltip-inner', text: text }));
      document.body.appendChild(tipNode);
      ensurePositioned(tipNode, 'position:fixed;z-index:95;pointer-events:none;max-width:320px');
      var box = target.getBoundingClientRect();
      var tipBox = tipNode.getBoundingClientRect();
      var top = box.top - tipBox.height - 8;
      if (top < 4) top = box.bottom + 8;
      var left = Math.max(4, Math.min(box.left, (global.innerWidth || 800) - tipBox.width - 8));
      tipNode.style.left = left + 'px';
      tipNode.style.top = top + 'px';
    };
    var hide = hideTooltip;
    target.addEventListener('mouseenter', show);
    target.addEventListener('focus', show);
    target.addEventListener('mouseleave', hide);
    target.addEventListener('blur', hide);
    target.addEventListener('click', hide);
    return target;
  }

  /* --------------------------------------------------------------- 时间 --- */

  function toDate(value) {
    if (value instanceof Date) return value;
    if (typeof value === 'number') return new Date(value);
    if (typeof value !== 'string' || !value) return null;
    var d = new Date(value);
    if (!isNaN(d.getTime())) return d;
    /* 兼容 "2026-09-22 01:40:00" 这类非标准写法 */
    d = new Date(value.replace(' ', 'T'));
    return isNaN(d.getTime()) ? null : d;
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function fmtTime(value) {
    var d = toDate(value);
    if (!d) return typeof value === 'string' ? value : '—';
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function fmtDateTime(value) {
    var d = toDate(value);
    if (!d) return typeof value === 'string' ? value : '—';
    return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function fmtRel(value, now) {
    var d = toDate(value);
    if (!d) return typeof value === 'string' ? value : '—';
    var base = toDate(now) || new Date();
    var diff = Math.round((base.getTime() - d.getTime()) / 1000);
    if (diff < 0) diff = 0;
    if (diff < 60) return '刚刚';
    if (diff < 3600) return Math.floor(diff / 60) + ' 分钟前';
    if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
    return Math.floor(diff / 86400) + ' 天前';
  }

  function fmtDuration(ms) {
    var n = Number(ms);
    if (!isFinite(n) || n < 0) return '—';
    if (n < 1000) return Math.round(n) + ' ms';
    return (n / 1000).toFixed(2) + ' s';
  }

  /** 仅用于「独立修正率」等真实比率指标；掌握度一律用三态，禁止百分比。 */
  function fmtPercent(ratio) {
    var n = Number(ratio);
    if (!isFinite(n)) return '—';
    return Math.round(n * 100) + '%';
  }

  function fmtNum(value, fallback) {
    var n = Number(value);
    if (!isFinite(n)) return fallback === undefined ? '—' : fallback;
    return String(Math.round(n * 100) / 100);
  }

  /* ---------------------------------------------------------------- chip --- */

  function chip(text, kind, title) {
    return el('span', {
      className: 'chip' + (kind ? ' ' + kind : ''),
      text: text,
      attrs: title ? { title: title } : null
    });
  }

  /** 通用键值行（.kv / .kv-key / .kv-val），值统一走 mono。 */
  function kvRow(key, value) {
    return el('div', { className: 'kv' }, [
      el('span', { className: 'kv-key', text: key }),
      el('span', { className: 'kv-val mono', text: value })
    ]);
  }

  /**
   * 通用表格（.t-table / .t-row / .t-cell）。
   * headers: 字符串数组；rows: 二维数组，单元格可为字符串或节点。
   */
  function dataTable(headers, rows) {
    var head = el('div', { className: 't-row' }, (headers || []).map(function (h) {
      return el('span', { className: 't-cell small muted', text: h });
    }));
    var body = (rows || []).map(function (cells) {
      return el('div', { className: 't-row' }, (cells || []).map(function (c) {
        if (c === null || c === undefined) return el('span', { className: 't-cell small muted', text: '—' });
        if (typeof c === 'string' || typeof c === 'number') return el('span', { className: 't-cell', text: c });
        return Array.isArray(c) ? el('span', { className: 't-cell' }, c) : el('span', { className: 't-cell' }, [c]);
      }));
    });
    return el('div', { className: 't-table' }, [head].concat(body));
  }

  function envChip(env) {
    var e = String(env || '').toLowerCase();
    var isSql = e === 'sql';
    var node = el('span', {
      className: 'chip chip-env',
      text: isSql ? 'SQL' : (e === 'python' ? 'Python' : (env || '—'))
    });
    node.style.color = isSql ? 'var(--sql)' : 'var(--py)';
    return node;
  }

  /* ---------------------------------------------------------------------- *
   * 共享视觉组件（学生页与教师页复用同一套渲染，避免两页各写一遍）
   * ---------------------------------------------------------------------- */

  /**
   * 干预阶梯 L0–L4（竖向 5 级，当前级高亮，严格度收紧时上方级别锁死变暗）。
   * 结构遵循 components.css 的约定：.ladder-marker（空节点，几何图形由 CSS 画）
   * + .ladder-step-head > .ladder-step-code / .ladder-step-name + .ladder-step-hint
   * + 点击后展开的 .ladder-step-detail（只讲「会做什么 / 被禁止什么」，不给内容）。
   * opts: {maxLevel, active, ceilingNote, lockedText, onPick(level, locked, expanded)}
   */
  function ladder(host, opts) {
    var node = typeof host === 'string' ? qs(host) : host;
    if (!node) return null;
    opts = opts || {};
    var maxLevel = clampLevel(opts.maxLevel === undefined ? 4 : opts.maxLevel);
    var active = clampLevel(opts.active === undefined ? maxLevel : opts.active);
    var details = {};

    function stepDetail(spec, locked) {
      return el('div', { className: 'ladder-step-detail' }, [
        el('div', {}, [el('strong', { text: '会做什么：' }), el('span', { text: spec.does })]),
        el('div', {}, [el('strong', { text: '被禁止什么：' }), el('span', { text: spec.forbids })]),
        el('div', { className: 'small muted', text: locked
          ? '该级当前被教师端严格度锁死，学生无法申请；阶梯只说明语义边界，不展示任何干预内容。'
          : '此处只说明该级的语义边界，不展示具体内容；真正的干预内容只在运行失败后出现在干预卡片中。' })
      ]);
    }

    /* L4 在上、L0 在下：这样「收紧严格度 → 上方级别锁死」在视觉上成立 */
    var steps = LEVEL_SPEC.slice().reverse().map(function (spec) {
      var locked = spec.level > maxLevel;
      var head = [el('span', { className: 'ladder-step-code', text: 'L' + spec.level }),
        el('span', { className: 'ladder-step-name', text: spec.name })];
      if (opts.ceilingNote && spec.level === maxLevel) head.push(el('span', { className: 'small muted', text: '· 当前上限' }));
      var step = el('div', {
        className: 'ladder-step' + (spec.level === active ? ' is-active' : '') + (locked ? ' is-locked' : ''),
        attrs: { role: 'listitem', tabindex: '0', 'data-level': spec.level, 'aria-disabled': locked ? 'true' : 'false' }
      }, [
        el('div', { className: 'ladder-marker' }),
        el('div', { className: 'ladder-step-head' }, head),
        el('div', { className: 'ladder-step-hint', text: locked ? (opts.lockedText || '已被严格度锁死') : spec.does })
      ]);
      /* 颜色由 CSS 的 [data-level] 决定；无 CSS 时用令牌兜底 */
      if (global.getComputedStyle) {
        var cs = global.getComputedStyle(step);
        if (cs.filter === 'none' && locked) step.style.opacity = '0.5';
        if (!cs.borderLeftColor || cs.borderLeftColor === 'rgba(0, 0, 0, 0)') step.style.borderLeftColor = locked ? 'var(--line-2)' : levelVar(spec.level);
      }
      step.addEventListener('click', function () {
        var open = details[spec.level];
        if (open && open.parentNode) { open.parentNode.removeChild(open); details[spec.level] = null; }
        else {
          var box = stepDetail(spec, locked);
          step.appendChild(box);
          details[spec.level] = box;
        }
        if (typeof opts.onPick === 'function') opts.onPick(spec.level, locked, !open);
      });
      step.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); step.click(); }
      });
      return step;
    });
    return mount(node, steps);
  }

  /**
   * 跨系统导轨：同一 CET 在 Python / SQL 的检出点以竖线标出，同一 CET 的事件用连线串起。
   * 布局遵循 components.css：.rail-track 为 flex 行（事件按时间顺序排列，竖线与菱形由 CSS 画），
   * .rail-link 为绝对定位的水平连线，由 JS 按事件实际位置写入 left / width / top。
   * host: 容器；data: {axis:{from,to}, events:[{id,env,task_id,task_title,cet,level,kind,at,resolved}], links:[{cet,name,event_ids,caption}]}
   */
  function rail(host, data, opts) {
    var node = typeof host === 'string' ? qs(host) : host;
    if (!node) return null;
    opts = opts || {};
    var events = (data && data.events) || [];
    var links = (data && data.links) || [];
    if (!events.length) {
      return empty(node, opts.emptyText || '导轨暂无事件：完成一次「运行失败 → 干预」后，同一 CET 的检出点会在这里被连起来');
    }
    var ts = events.map(function (e) { return Date.parse(e.at); }).filter(function (t) { return isFinite(t); });
    var t0 = data.axis && Date.parse(data.axis.from), t1 = data.axis && Date.parse(data.axis.to);
    if (!isFinite(t0)) t0 = ts.length ? Math.min.apply(null, ts) : Date.now();
    if (!isFinite(t1)) t1 = ts.length ? Math.max.apply(null, ts) : t0 + 3600000;
    if (t1 <= t0) t1 = t0 + 600000;

    var track = el('div', { className: 'rail-track' });
    var hotspots = {};
    events.slice().sort(function (a, b) {
      return (Date.parse(a.at) || 0) - (Date.parse(b.at) || 0);
    }).forEach(function (e) {
      var env = String(e.env || '').toLowerCase() === 'sql' ? 'sql' : 'python';
      var tip = (e.task_title || e.task_id || '—') + ' · ' + (e.cet || '—') +
        (e.level === undefined || e.level === null ? '' : ' · L' + e.level) + ' · ' + fmtDateTime(e.at);
      var dot = el('div', {
        className: 'rail-event ' + (env === 'sql' ? 'env-sql' : 'env-py'),
        attrs: { 'data-env': env, 'data-cet': e.cet || '' }
      }, [
        /* base.css 约定：浮层锚在事件盒内部（.rail-event .tooltip） */
        el('div', { className: 'tooltip' }, el('div', { className: 'tooltip-inner', text: tip })),
        el('div', { className: 'small mono', text: fmtTime(e.at) }),
        el('div', { className: 'small', text: (e.cet || '—') + (e.level === undefined || e.level === null ? '' : ' · L' + e.level) }),
        el('div', { className: 'small muted', text: e.kind === 'prevent' ? '预防介入' : (e.resolved ? '已修正' : '检出') })
      ]);
      hotspots[e.id] = dot;
      track.appendChild(dot);
    });

    var axis = el('div', { className: 'rail-axis row small muted' }, [
      el('span', { className: 'mono', text: fmtDateTime(new Date(t0).toISOString()) }),
      el('span', { className: 'spacer' }),
      el('span', { className: 'mono', text: fmtDateTime(new Date(t1).toISOString()) })
    ]);
    var captions = links.filter(function (l) { return l.caption; }).map(function (l) {
      return el('div', { className: 'small' }, [
        chip(l.cet || 'CET', 'chip-cet'),
        el('span', { className: 'muted', text: ' ' + l.caption + (l.name ? '（' + l.name + '）' : '') })
      ]);
    });
    mount(node, el('div', { className: 'stack' }, [
      track,
      axis,
      el('div', { className: 'row small muted' }, [
        el('span', { text: 'Python' }), el('span', { className: 'mono', text: '—' }), el('span', { text: 'SQL' }),
        el('span', { className: 'spacer' }), el('span', { text: '竖线＝检出点，连线＝同一 CET 的跨环境关联' })
      ])
    ].concat(captions)));

    /* 连线必须在事件进入文档后才能量到实际位置 */
    links.forEach(function (link) {
      var ids = (link.event_ids || []).filter(function (k) { return hotspots[k]; });
      if (ids.length < 2) return;
      var lv = 0;
      ids.forEach(function (k) {
        var e = events.filter(function (x) { return x.id === k; })[0];
        if (e && typeof e.level === 'number') lv = Math.max(lv, e.level);
      });
      for (var i = 0; i < ids.length - 1; i++) {
        var a = hotspots[ids[i]], b = hotspots[ids[i + 1]];
        var c1 = a.offsetLeft + a.offsetWidth / 2, c2 = b.offsetLeft + b.offsetWidth / 2;
        var seg = el('div', { className: 'rail-link', attrs: { title: link.caption || link.name || '' } });
        if (isFinite(c1) && isFinite(c2) && (c1 || c2)) {
          seg.style.left = Math.min(c1, c2) + 'px';
          seg.style.width = Math.abs(c2 - c1) + 'px';
        }
        seg.style.top = '30px';
        seg.style.color = levelVar(lv);
        track.appendChild(seg);
      }
    });
    return node;
  }

  ZX.ui = {
    el: el, svgEl: svgEl, append: append, qs: qs, qsa: qsa, clear: clear, setText: setText,
    mount: mount, empty: empty, skeleton: skeleton, ensurePositioned: ensurePositioned,
    LEVEL_NAMES: LEVEL_NAMES, LEVEL_SPEC: LEVEL_SPEC,
    clampLevel: clampLevel, levelVar: levelVar, levelName: levelName, levelText: levelText,
    levelBadge: levelBadge, applyTint: applyTint,
    ring: ring,
    toast: toast, notify: notify,
    drawer: drawer, closeDrawer: closeDrawer,
    tooltip: attachTooltip, hideTooltip: hideTooltip,
    fmtTime: fmtTime, fmtDateTime: fmtDateTime, fmtRel: fmtRel,
    fmtDuration: fmtDuration, fmtPercent: fmtPercent, fmtNum: fmtNum,
    chip: chip, envChip: envChip, kvRow: kvRow, dataTable: dataTable,
    ladder: ladder, rail: rail
  };

})(window);
