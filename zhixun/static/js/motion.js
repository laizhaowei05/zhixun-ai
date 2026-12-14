/* ==========================================================================
 * zhixun/static/js/motion.js —— 动效层（GSAP + Anime.js + Lottie）
 * --------------------------------------------------------------------------
 * 设计原则（重要，别把它做成"动画演示页"）：
 *   1) 每个动效必须回答一个信息问题：什么东西变了、变成什么、从哪来往哪去；
 *   2) 只动 transform 与 opacity（合成层），不动 width/height/top/left，避免重排；
 *   3) 尊重 prefers-reduced-motion：命中则全部跳过，静态终态直接生效；
 *   4) 任何一个库加载失败都要能降级：CSS 已经有入场动画与终态，动效层是"锦上添花"，
 *      不是"没有它页面就散架"。因此所有入口都先判断库是否存在。
 *
 * 分工（三个库各司其职，不重复做同一件事）：
 *   · GSAP   —— 界面状态变化的编排主力：干预卡片入场、阶梯激活、标签切换、
 *               错误行提示、项目列表错位入场
 *   · Anime.js —— 数字类读数动画（KPI 计数上升），anime 的 stagger/round 组合最省代码
 *   · Lottie —— 一个手写的轻量 JSON 动画：学生通过时的对勾
 * ========================================================================== */

(function () {
  'use strict';

  var gsap = window.gsap || null;
  var anime = window.anime || null;
  var lottie = window.lottie || null;

  var REDUCED = false;
  try {
    REDUCED = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  } catch (e) { REDUCED = false; }

  var available = { gsap: !!gsap, anime: !!anime, lottie: !!lottie, reduced: REDUCED };

  if (gsap) {
    try {
      /* CSS 里已有 iv-in 等入场动画；有 GSAP 时关掉它们，避免"两套动画打架" */
      document.documentElement.classList.add('has-gsap');
      if (gsap.defaults) gsap.defaults({ ease: 'power2.out', duration: 0.32 });
    } catch (e) {
      /* GSAP 存在但不可用（例如构建裁剪了 CSSPlugin）→ 退回纯 CSS 动画 */
      gsap = null;
      available.gsap = false;
      try { document.documentElement.classList.remove('has-gsap'); } catch (e2) { /* 忽略 */ }
    }
  }

  /* ---------------------------------------------------------------- 工具 --- */

  /* 动效绝不能成为"内容消失"的原因：任何补间失败都必须落到终态。
     做法是"先保证可见，再尝试动画"——gsap.set 写终态，随后 from 覆盖为起始态，
     即使 from 阶段抛错，元素也已经是可见的。 */
  function safeTween(fn) {
    try { fn(); } catch (e) {
      /* 静默降级：CSS 终态本来就是可见的，这里只需保证不把异常抛给业务代码 */
      if (window.console && console.warn) console.warn('[motion] 动画降级：', e && e.message);
    }
  }

  function skip(el) {
    if (REDUCED || !el) return true;
    return false;
  }

  /* 把元素从"略有位移 + 透明"推到终态 */
  function rise(el, opts) {
    if (skip(el) || !gsap) return;
    var o = opts || {};
    safeTween(function () {
      gsap.fromTo(el,
        { autoAlpha: 0, y: o.y === undefined ? 10 : o.y, scale: o.scale === undefined ? 1 : o.scale },
        { autoAlpha: 1, y: 0, scale: 1, duration: o.duration || 0.36, ease: o.ease || 'power2.out', delay: o.delay || 0 });
    });
  }

  /* 横向推入（导轨连线、侧栏卡片） */
  function slideIn(el, opts) {
    if (skip(el) || !gsap) return;
    var o = opts || {};
    safeTween(function () {
      gsap.fromTo(el,
        { autoAlpha: 0, x: o.x === undefined ? -14 : o.x },
        { autoAlpha: 1, x: 0, duration: o.duration || 0.4, ease: 'power2.out', delay: o.delay || 0 });
    });
  }

  /* 高亮一闪：用于"状态刚刚变化"的确认（不是装饰，是反馈） */
  function flash(el, color) {
    if (skip(el) || !gsap) return;
    safeTween(function () {
      gsap.fromTo(el,
        { boxShadow: '0 0 0 0 ' + (color || 'rgba(13,148,136,.45)') },
        { boxShadow: '0 0 0 10px rgba(0,0,0,0)', duration: 0.7, ease: 'power2.out', clearProps: 'boxShadow' });
    });
  }

  /* 数字滚动：anime.js 的逐帧回调最适合"读数"这种场景。
     注意 anime v4 的 UMD 导出是**对象**（anime.animate(...)），v3 才是可调用函数；
     两种写法都要支持，否则升级依赖时数字会静默不动。 */
  function countUp(node, to, opts) {
    if (!node) return;
    var o = opts || {};
    var decimals = o.decimals === undefined ? 0 : o.decimals;
    var suffix = o.suffix || '';
    var prefix = o.prefix || '';
    var from = Number(o.from === undefined ? 0 : o.from);
    var target = Number(to);
    var factor = Math.pow(10, decimals);

    if (!isFinite(target)) { node.textContent = String(to); return; }
    function write(v) {
      var rounded = decimals === 0 ? Math.round(v) : Math.round(v * factor) / factor;
      node.textContent = prefix + (decimals === 0 ? rounded : rounded.toFixed(decimals)) + suffix;
    }
    if (REDUCED || !anime) { write(target); return; }
    if (typeof anime.animate === 'function') {          /* v4：对象式 API */
      try {
        anime.animate({ v: from }, {
          v: target, duration: o.duration || 760, ease: 'outCubic',
          onUpdate: function (self) { write(Number(self && self.targets ? self.targets[0].v : target)); }
        });
        return;
      } catch (e) { write(target); return; }
    }
    if (typeof anime === 'function') {                  /* v3：可调用 API */
      try {
        var proxy = { v: from };
        anime({
          targets: proxy, v: target, duration: o.duration || 760, easing: 'easeOutCubic',
          round: decimals === 0 ? 1 : factor,
          update: function () { write(proxy.v); }
        });
        return;
      } catch (e) { write(target); return; }
    }
    write(target);
  }

  /* 一排数字依次滚动（KPI 用），视觉上形成"仪表自检"的次序感 */
  function countGrid(nodes) {
    if (!nodes || !nodes.length) return;
    Array.prototype.forEach.call(nodes, function (n, i) {
      var raw = n.getAttribute('data-count-to');
      if (raw === null) return;
      var dec = Number(n.getAttribute('data-decimals') || 0);
      var suf = n.getAttribute('data-suffix') || '';
      window.setTimeout(function () { countUp(n, Number(raw), { decimals: dec, suffix: suf }); },
        REDUCED ? 0 : i * 70);
    });
  }

  /* ------------------------------------------------------- Lottie 对勾 --- */
  /* 手写的最小 Lottie JSON（内联，零外部文件）：一根折线从左上折到右上，
     配一个淡入的圆底。用于"这道题通过了"的终态确认。 */
  var CHECK_JSON = {
    v: '5.7.4', fr: 30, ip: 0, op: 32, w: 64, h: 64, nm: 'passed', ddd: 0, assets: [], layers: [
      {
        ddd: 0, ind: 1, ty: 4, nm: 'ring', sr: 1,
        ks: {
          o: { a: 1, k: [{ t: 0, s: [0] }, { t: 10, s: [100] }, { t: 32, s: [100] }] },
          r: { a: 0, k: 0 }, p: { a: 0, k: [32, 32, 0] }, a: { a: 0, k: [0, 0, 0] },
          s: { a: 1, k: [{ t: 0, s: [70, 70, 100] }, { t: 14, s: [104, 104, 100] }, { t: 24, s: [100, 100, 100] }] }
        },
        shapes: [{
          ty: 'gr', it: [
            { ty: 'el', p: { a: 0, k: [0, 0] }, s: { a: 0, k: [60, 60] }, nm: 'e' },
            { ty: 'fl', c: { a: 0, k: [0.055, 0.62, 0.42, 1] }, o: { a: 0, k: 14 }, r: 1, nm: 'fill' },
            { ty: 'st', c: { a: 0, k: [0.055, 0.62, 0.42, 1] }, o: { a: 0, k: 100 }, w: { a: 0, k: 3 }, lc: 2, lj: 2, nm: 'stroke' },
            { ty: 'tr', p: { a: 0, k: [0, 0] }, a: { a: 0, k: [0, 0] }, s: { a: 0, k: [100, 100] }, r: { a: 0, k: 0 }, o: { a: 0, k: 100 } }
          ], nm: 'g'
        }],
        ao: 0
      },
      {
        ddd: 0, ind: 2, ty: 4, nm: 'tick', sr: 1,
        ks: {
          o: { a: 0, k: 100 }, r: { a: 0, k: 0 }, p: { a: 0, k: [32, 32, 0] }, a: { a: 0, k: [0, 0, 0] },
          s: { a: 0, k: [100, 100, 100] }
        },
        shapes: [{
          ty: 'gr', it: [
            {
              ty: 'sh', nm: 'path', ks: {
                a: 0, k: {
                  i: [[0, 0], [0, 0], [0, 0]], o: [[0, 0], [0, 0], [0, 0]],
                  v: [[-11, 1], [-3, 9], [12, -7]], c: false
                }
              }
            },
            {
              ty: 'tm', nm: 'trim', s: { a: 0, k: 0 },
              e: { a: 1, k: [{ t: 6, s: [0] }, { t: 26, s: [100] }] },
              o: { a: 0, k: 0 }, m: 1
            },
            { ty: 'st', c: { a: 0, k: [0.055, 0.62, 0.42, 1] }, o: { a: 0, k: 100 }, w: { a: 0, k: 5 }, lc: 2, lj: 2, nm: 'stroke' },
            { ty: 'tr', p: { a: 0, k: [0, 0] }, a: { a: 0, k: [0, 0] }, s: { a: 0, k: [100, 100] }, r: { a: 0, k: 0 }, o: { a: 0, k: 100 } }
          ], nm: 'g'
        }],
        ao: 0
      }
    ]
  };

  var checkCache = {};

  /* 在 host 内渲染一个 Lottie 对勾；已存在则重播。失败时退回一个静态符号 */
  function checkIcon(host, opts) {
    if (!host) return null;
    var o = opts || {};
    var key = o.size || 22;
    var node = host.querySelector('.zx-lottie-check');
    if (!node) {
      node = document.createElement('span');
      node.className = 'zx-lottie-check';
      node.style.width = key + 'px';
      node.style.height = key + 'px';
      node.setAttribute('aria-hidden', 'true');
      host.appendChild(node);
    }
    if (REDUCED || !lottie) {
      /* 降级：用文字符号，零依赖也能表达"通过" */
      node.textContent = '✓';
      node.classList.add('is-fallback');
      return node;
    }
    var anim = checkCache[key];
    if (anim) { anim.goToAndPlay(0, true); return node; }
    node.textContent = '';
    checkCache[key] = lottie.loadAnimation({
      container: node, renderer: 'svg', loop: false, autoplay: true,
      animationData: JSON.parse(JSON.stringify(CHECK_JSON))
    });
    return node;
  }

  function clearCheck(host) {
    if (!host) return;
    var node = host.querySelector('.zx-lottie-check');
    if (node) node.parentNode.removeChild(node);
  }

  /* ------------------------------------------------------------- 高级别 --- */

  /* 干预卡片入场：轻微上浮 + 从该等级的颜色"点亮"，强调等级在升 */
  function interventionCard(cardEl, level) {
    if (skip(cardEl) || !gsap) return;
    var tint = 'rgba(13,148,136,.35)';
    try {
      var lv = getComputedStyle(document.documentElement).getPropertyValue('--l' + (level || 0));
      if (lv) tint = lv.trim();
    } catch (e) { /* 取不到令牌就用默认色，不影响动画 */ }
    safeTween(function () {
      gsap.fromTo(cardEl,
        { autoAlpha: 0, y: 14, scale: 0.985 },
        { autoAlpha: 1, y: 0, scale: 1, duration: 0.4, ease: 'power3.out' });
    });
    flash(cardEl, tint);
  }

  /* 阶梯：当前级"落定"，上方锁死级轻微收拢，表达"你只能到这一级" */
  function ladderStep(stepEl, locked) {
    if (skip(stepEl) || !gsap) return;
    safeTween(function () {
      if (locked) {
        gsap.fromTo(stepEl, { autoAlpha: 0.4 }, { autoAlpha: 1, duration: 0.3 });
      } else {
        gsap.fromTo(stepEl, { x: -6, autoAlpha: 0.7 }, { x: 0, autoAlpha: 1, duration: 0.34, ease: 'back.out(1.6)' });
      }
    });
  }

  /* 一排节点依次出现（决策点、用例列表、KPI） */
  function stagger(nodes, opts) {
    if (!nodes || !nodes.length || REDUCED || !gsap) return;
    var o = opts || {};
    safeTween(function () {
      gsap.fromTo(nodes,
        { autoAlpha: 0, y: o.y === undefined ? 8 : o.y },
        { autoAlpha: 1, y: 0, duration: 0.3, stagger: o.stagger || 0.045, ease: 'power2.out', delay: o.delay || 0 });
    });
  }

  /* 标签切换：内容交叉淡入（比瞬间替换更容易让人察觉"换页了"） */
  function tabPanel(panelEl) {
    if (skip(panelEl) || !gsap) return;
    safeTween(function () {
      gsap.fromTo(panelEl, { autoAlpha: 0, y: 6 }, { autoAlpha: 1, y: 0, duration: 0.26, ease: 'power2.out' });
    });
  }

  /* 底部动作条上的状态变化：通过时轻微弹一下，失败时轻微抖动（强度刻意很低） */
  function statusPop(el, ok) {
    if (skip(el) || !gsap) return;
    safeTween(function () {
      if (ok) {
        gsap.fromTo(el, { scale: 0.9 }, { scale: 1, duration: 0.42, ease: 'elastic.out(1, 0.5)' });
      } else {
        gsap.fromTo(el, { x: -3 }, { x: 0, duration: 0.34, ease: 'elastic.out(1, 0.35)' });
      }
    });
  }

  /* 页面首屏：标题区与步骤依次落位（一次性，不重复） */
  function pageIntro() {
    if (REDUCED || !gsap) return;
    var intro = document.querySelector('.page-intro');
    if (!intro) return;
    var items = intro.querySelectorAll('.page-intro-lead, .step-item');
    if (!items || !items.length) return;
    safeTween(function () {
      gsap.fromTo(items, { autoAlpha: 0, y: 12 },
        { autoAlpha: 1, y: 0, duration: 0.42, stagger: 0.05, ease: 'power2.out' });
    });
  }

  window.ZX = window.ZX || {};
  window.ZX.motion = {
    available: available,
    rise: rise,
    slideIn: slideIn,
    flash: flash,
    countUp: countUp,
    countGrid: countGrid,
    checkIcon: checkIcon,
    clearCheck: clearCheck,
    interventionCard: interventionCard,
    ladderStep: ladderStep,
    stagger: stagger,
    tabPanel: tabPanel,
    statusPop: statusPop,
    pageIntro: pageIntro,
    reduced: function () { return REDUCED; }
  };
})();
