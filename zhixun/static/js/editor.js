/* ==========================================================================
 * zhixun/static/js/editor.js —— 极简代码编辑器（无任何第三方库）
 *
 * 职责：
 *   <textarea>（真实输入，可编辑）+ .editor-gutter（行号槽）+ .editor-area（只读高亮层），
 *   三层叠放、滚动同步；Python / SQL 的关键字、字符串、注释、数字着色。
 *
 * 契约类名：.editor-wrap .editor-gutter .editor-scroll .editor-area .editor-input
 *           .editor-input.is-invalid（运行失败定位到行时加在输入层）
 * 依赖：ZX.ui（DOM 小工具）。导出全局 ZX.editor。
 *
 * 说明：高亮层由本文件用「先分词、再转义、再拼装」的方式生成，代码文本一律经过
 *       escapeHtml，绝不做字符串直插 —— 学生输入不构成 XSS 面。
 *       令牌色使用设计令牌（var(--py) / var(--sql) / ...），不写死色值。
 * ========================================================================== */
(function (global) {
  'use strict';

  var ZX = (global.ZX = global.ZX || {});
  var MAX_GUTTER_LINES = 3000;

  /* ------------------------------------------------------------ 词法规则 --- */

  var RULES = {
    python: {
      flags: 'g',
      rules: [
        ['com', /#[^\n]*/],
        ['str', /(?:[rbfuRBFU]{0,2})(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')/],
        ['kw', /\b(?:and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield|True|False|None)\b/],
        ['fn', /\b(?:print|len|sum|min|max|abs|round|range|enumerate|zip|int|float|str|bool|list|dict|set|tuple|sorted|reversed|open|input|type|isinstance|map|filter|any|all)\b/],
        ['num', /\b(?:0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b/],
        ['op', /[+\-*/%=<>!&|^~]+/]
      ]
    },
    sql: {
      flags: 'gi',
      rules: [
        ['com', /--[^\n]*|\/\*[\s\S]*?\*\//],
        ['str', /'(?:''|[^'])*'/],
        ['kw', /\b(?:select|from|where|group|by|order|having|limit|offset|join|inner|left|right|full|outer|cross|on|as|and|or|not|is|null|in|between|like|distinct|case|when|then|else|end|insert|into|values|update|set|delete|create|table|view|index|drop|alter|union|all|exists|asc|desc|with|count|sum|avg|min|max)\b/],
        ['num', /\b\d+(?:\.\d+)?\b/],
        ['op', /[=<>!+\-*/%|]+/]
      ]
    }
  };

  var COLOR = {
    com: 'var(--text-3)',
    str: 'var(--ok)',
    fn: 'var(--accent)',
    num: 'var(--warn)',
    op: 'var(--text-2)',
    var: 'var(--text)'
  };

  function kwColor(lang) { return lang === 'sql' ? 'var(--sql)' : 'var(--py)'; }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function normalizeLang(lang) {
    var l = String(lang || 'python').toLowerCase();
    return RULES[l] ? l : 'python';
  }

  /** 返回高亮后的 HTML 片段（所有文本均已转义）。 */
  function highlight(code, lang) {
    var l = normalizeLang(lang);
    var spec = RULES[l];
    var text = String(code === null || code === undefined ? '' : code);
    if (!text) return '\n';

    var combined;
    try {
      combined = new RegExp(spec.rules.map(function (r) { return '(' + r[1].source + ')'; }).join('|'), spec.flags);
    } catch (e) {
      return escapeHtml(text);
    }

    var out = [];
    var last = 0;
    var m;
    var guard = 0;
    while ((m = combined.exec(text)) !== null && guard++ < 20000) {
      if (m[0] === '') { combined.lastIndex++; continue; }
      if (m.index > last) out.push(escapeHtml(text.slice(last, m.index)));
      var idx = -1;
      for (var i = 1; i < m.length; i++) {
        if (m[i] !== undefined) { idx = i - 1; break; }
      }
      var kind = idx >= 0 ? spec.rules[idx][0] : 'var';
      var color = kind === 'kw' ? kwColor(l) : (COLOR[kind] || COLOR['var']);
      out.push('<span class="tok tok-' + kind + '" style="color:' + color + '">' + escapeHtml(m[0]) + '</span>');
      last = m.index + m[0].length;
    }
    out.push(escapeHtml(text.slice(last)));
    return out.join('') + '\n';
  }

  /* ------------------------------------------------------------- 实例化 --- */

  /**
   * 在 mountEl 内创建编辑器。
   * opts: {language, value, onRun, onChange, readOnly}
   */
  function create(mountEl, opts) {
    if (!mountEl) return null;
    opts = opts || {};
    var lang = normalizeLang(opts.language);
    var counter = { line: 1, col: 1 };

    var gutter = ZX.ui.el('div', { className: 'editor-gutter', attrs: { 'aria-hidden': 'true' } });
    var area = ZX.ui.el('pre', { className: 'editor-area', attrs: { 'aria-hidden': 'true' } });
    var input = ZX.ui.el('textarea', {
      className: 'editor-input',
      attrs: {
        spellcheck: 'false', autocapitalize: 'off', autocorrect: 'off',
        wrap: 'off', 'aria-label': '代码编辑区'
      }
    });
    var scroll = ZX.ui.el('div', { className: 'editor-scroll' }, [area, input]);
    var wrap = ZX.ui.el('div', { className: 'editor-wrap' }, [gutter, scroll]);
    ZX.ui.mount(mountEl, wrap);

    /* 仅补齐 CSS 未覆盖的对齐关键属性，不改视觉风格。 */
    wrap.style.position = 'relative';
    scroll.style.position = 'relative';
    gutter.style.overflow = 'hidden';
    area.style.pointerEvents = 'none';
    area.style.whiteSpace = 'pre';
    area.style.overflow = 'hidden';
    area.style.margin = '0';
    input.style.whiteSpace = 'pre';
    input.style.resize = 'none';
    if (opts.readOnly) input.readOnly = true;

    /**
     * 高亮层叠放在输入层之上：components.css 里 .editor-area 是常规流元素，
     * 因此这里补上绝对定位，并从 textarea 复制字号/行高/内边距，保证逐字对齐。
     */
    function syncMetrics() {
      if (!global.getComputedStyle) return;
      var cs = global.getComputedStyle(input);
      area.style.position = 'absolute';
      area.style.left = '0';
      area.style.top = '0';
      area.style.minWidth = '100%';
      area.style.minHeight = '100%';
      area.style.padding = cs.padding;
      area.style.fontSize = cs.fontSize;
      area.style.fontFamily = cs.fontFamily;
      area.style.fontWeight = cs.fontWeight;
      area.style.lineHeight = cs.lineHeight;
      area.style.letterSpacing = cs.letterSpacing;
      area.style.tabSize = cs.tabSize || '4';
      area.style.boxSizing = cs.boxSizing || 'border-box';
      area.style.borderWidth = '0';
    }
    syncMetrics();
    if (global.addEventListener) global.addEventListener('resize', syncMetrics);

    var errorLines = [];

    function lines() {
      var v = input.value;
      if (!v) return 1;
      return v.split('\n').length;
    }

    function renderGutter() {
      var n = Math.min(lines(), MAX_GUTTER_LINES);
      var frag = document.createDocumentFragment();
      for (var i = 1; i <= n; i++) {
        var isErr = errorLines.indexOf(i) >= 0;
        var span = document.createElement('span');
        span.className = 'gutter-line' + (isErr ? ' is-err' : '');
        span.textContent = String(i);
        span.style.display = 'block';
        span.style.textAlign = 'right';
        if (isErr) span.style.color = 'var(--err)';
        frag.appendChild(span);
      }
      ZX.ui.mount(gutter, frag);
      gutter.scrollTop = input.scrollTop;
    }

    function renderHighlight() {
      /* 用 textContent 取出再转义，避免任何形式的直插。 */
      area.innerHTML = highlight(input.value, lang);
      area.scrollTop = input.scrollTop;
      area.scrollLeft = input.scrollLeft;
    }

    function updateCursor() {
      var upto = input.value.slice(0, input.selectionStart || 0);
      var rows = upto.split('\n');
      counter.line = rows.length;
      counter.col = rows[rows.length - 1].length + 1;
      if (typeof opts.onChange === 'function') {
        opts.onChange({ value: input.value, line: counter.line, col: counter.col });
      }
    }

    function refresh() {
      renderHighlight();
      renderGutter();
      updateCursor();
    }

    function syncScroll(source) {
      var top = source.scrollTop;
      var left = source.scrollLeft;
      if (area.scrollTop !== top) area.scrollTop = top;
      if (area.scrollLeft !== left) area.scrollLeft = left;
      if (gutter.scrollTop !== top) gutter.scrollTop = top;
      if (source !== input && input.scrollTop !== top) input.scrollTop = top;
    }

    input.addEventListener('input', refresh);
    input.addEventListener('scroll', function () { syncScroll(input); });
    scroll.addEventListener('scroll', function () { syncScroll(scroll); });
    input.addEventListener('click', updateCursor);
    input.addEventListener('keyup', updateCursor);

    input.addEventListener('keydown', function (evt) {
      var mod = evt.ctrlKey || evt.metaKey;
      if (mod && evt.key === 'Enter') {
        evt.preventDefault();
        if (typeof opts.onRun === 'function') opts.onRun();
        return;
      }
      if (evt.key === 'Tab') {
        evt.preventDefault();
        var s = input.selectionStart;
        var e = input.selectionEnd;
        input.value = input.value.slice(0, s) + '    ' + input.value.slice(e);
        input.selectionStart = input.selectionEnd = s + 4;
        refresh();
      }
    });

    if (opts.value) input.value = String(opts.value);
    refresh();

    return {
      nodes: { root: wrap, gutter: gutter, scroll: scroll, area: area, input: input },
      getValue: function () { return input.value; },
      setValue: function (v) {
        input.value = (v === null || v === undefined) ? '' : String(v);
        errorLines = [];
        input.classList.remove('is-invalid');
        refresh();
      },
      setLanguage: function (l) { lang = normalizeLang(l); renderHighlight(); },
      getLanguage: function () { return lang; },
      /** 标记出错行（is-invalid + 行号着色），并滚动到该行。 */
      markLines: function (nums) {
        errorLines = (Array.isArray(nums) ? nums : [nums]).map(Number).filter(function (n) { return isFinite(n) && n > 0; });
        input.classList.toggle('is-invalid', errorLines.length > 0);
        renderGutter();
        if (errorLines.length) gotoLine(errorLines[0]);
      },
      clearMarks: function () {
        errorLines = [];
        input.classList.remove('is-invalid');
        renderGutter();
      },
      gotoLine: gotoLine,
      focus: function () { try { input.focus(); } catch (e) { /* 忽略 */ } },
      cursor: function () { return { line: counter.line, col: counter.col }; },
      destroy: function () { ZX.ui.mount(mountEl, null); }
    };

    function gotoLine(n) {
      var target = Math.max(1, Math.min(Number(n) || 1, lines()));
      var parts = input.value.split('\n');
      var offset = 0;
      for (var i = 0; i < target - 1; i++) offset += parts[i].length + 1;
      try {
        input.focus();
        input.setSelectionRange(offset, offset + (parts[target - 1] || '').length);
      } catch (e) { /* 忽略 */ }
      var lh = 20;
      try {
        lh = parseFloat(global.getComputedStyle(input).lineHeight) || 20;
      } catch (e) { /* 忽略 */ }
      input.scrollTop = Math.max(0, (target - 3) * lh);
      syncScroll(input);
    }
  }

  ZX.editor = { create: create, highlight: highlight, escapeHtml: escapeHtml };

})(window);
