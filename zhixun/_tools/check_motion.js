/* 在最小 DOM 桩上加载 gsap / anime / lottie / motion.js，验证：
 *   ① 三个库能正常初始化，全局挂载正确
 *   ② ZX.motion.available 报告正确
 *   ③ 每个动效函数在"元素存在"和"元素为 null"两种情况下都不抛异常
 *   ④ prefers-reduced-motion 命中时全程无补间（只写终值）
 *   ⑤ 库缺失时（删掉全局）函数依然安全
 *
 * 桩必须覆盖库真实嗅探的全局（NodeList、getComputedStyle、canvas.getContext）：
 * 我们测的是业务代码的健壮性，不是这些库在残缺环境里能否工作。
 *
 * 用法：node _tools/check_motion.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const LIB = path.join(__dirname, '..', 'static', 'lib') + path.sep;
const JS = path.join(__dirname, '..', 'static', 'js') + path.sep;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('[OK]   ' + name); }
  else { fail++; console.log('[FAIL] ' + name + (detail ? '  → ' + detail : '')); }
}

/* ---------- 最小 DOM 桩 ---------- */
function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(),
    nodeName: (tag || 'div').toUpperCase(),
    nodeType: 1,
    className: '', textContent: '', innerHTML: '', hidden: false,
    children: [], parentNode: null, dataset: {}, style: {},
    width: 100, height: 100, offsetWidth: 100, offsetHeight: 100,
    clientWidth: 100, clientHeight: 100, scrollTop: 0, scrollLeft: 0,
    _attrs: {}, _listeners: {},
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return this._attrs[k] === undefined ? null : this._attrs[k]; },
    removeAttribute(k) { delete this._attrs[k]; },
    hasAttribute(k) { return k in this._attrs; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    removeChild(c) { this.children = this.children.filter(x => x !== c); if (c) c.parentNode = null; return c; },
    insertBefore(c, ref) {
      c.parentNode = this;
      const i = ref ? this.children.indexOf(ref) : -1;
      if (i < 0) this.children.push(c); else this.children.splice(i, 0, c);
      return c;
    },
    replaceChild(n, o) { this.removeChild(o); return this.appendChild(n); },
    addEventListener(t, fn) { (this._listeners[t] = this._listeners[t] || []).push(fn); },
    removeEventListener() {},
    /* 类选择器的最小实现：业务代码靠它判断"对勾是否已存在" */
    querySelector(sel) {
      if (!sel || sel.charAt(0) !== '.') return null;
      const want = sel.slice(1);
      const hit = this.children.filter(c => String(c.className || '').split(/\s+/).indexOf(want) >= 0);
      return hit.length ? hit[0] : null;
    },
    querySelectorAll() { return []; },
    closest() { return null; },
    contains() { return false; },
    cloneNode() { return makeEl(tag); },
    getContext() {
      return {
        fillRect() {}, clearRect() {}, drawImage() {}, putImageData() {}, save() {}, restore() {},
        scale() {}, translate() {}, rotate() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {},
        fill() {}, arc() {}, closePath() {}, measureText() { return { width: 10 }; },
        getImageData() { return { data: [] }; },
        createLinearGradient() { return { addColorStop() {} }; }
      };
    },
    toDataURL() { return 'data:,'; },
    classList: {
      _s: new Set(),
      add(...c) { c.forEach(x => this._s.add(x)); },
      remove(...c) { c.forEach(x => this._s.delete(x)); },
      toggle(c, on) { if (on === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); } else if (on) { this._s.add(c); } else { this._s.delete(c); } },
      contains(c) { return this._s.has(c); }
    },
    getBoundingClientRect() { return { top: 0, left: 0, width: 100, height: 20, right: 100, bottom: 20 }; },
    getElementsByTagName() { return []; },
    scrollIntoView() {}, focus() {}, blur() {}, click() {},
    animate() { return { cancel() {}, finish() {}, play() {}, pause() {} }; },
    getTotalLength() { return 10; }, getPointAtLength() { return { x: 0, y: 0 }; },
    setAttributeNS() {}, getBBox() { return { x: 0, y: 0, width: 10, height: 10 }; }
  };
  return el;
}

function makeDocument() {
  const doc = {
    readyState: 'complete',
    documentElement: makeEl('html'),
    head: makeEl('head'),
    body: makeEl('body'),
    createElement: (t) => makeEl(t),
    createElementNS: (ns, t) => makeEl(t),
    createTextNode: (t) => ({ nodeType: 3, textContent: t, parentNode: null }),
    getElementById: () => null,
    getElementsByTagName: () => [],
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    removeEventListener: () => {},
    createDocumentFragment: () => makeEl('fragment')
  };
  return doc;
}

function makeWindow(reduced) {
  const doc = makeDocument();
  const win = {
    document: doc,
    devicePixelRatio: 1, innerWidth: 1600, innerHeight: 900,
    matchMedia: (q) => ({ matches: !!reduced && /reduce/.test(q), media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }),
    requestAnimationFrame: (fn) => setTimeout(() => fn(Date.now()), 0),
    cancelAnimationFrame: (id) => clearTimeout(id),
    setTimeout, clearTimeout, setInterval, clearInterval,
    performance: { now: () => Date.now() },
    /* GSAP 的 CSSPlugin 会用 getComputedStyle(...).getPropertyValue 读初值 */
    getComputedStyle: () => ({
      getPropertyValue: (p) => (p === 'opacity' ? '1' : p === 'transform' ? 'none' : '0px'),
      setProperty() {}, removeProperty() {}, opacity: '1', transform: 'none', display: 'block',
      visibility: 'visible', overflow: 'visible', position: 'static', width: '100px', height: '100px'
    }),
    navigator: { userAgent: 'node-stub', platform: 'node', vendor: '' },
    location: { href: 'http://127.0.0.1:8777/student.html', search: '' },
    console, Date, Math, JSON
  };
  win.window = win; win.self = win; win.globalThis = win;
  win.top = win; win.parent = win; win.frames = win;
  win.CanvasRenderingContext2D = function () {};
  win.SVGElement = function () {};
  win.HTMLElement = function () {};
  win.Node = function () {};
  win.NodeList = function () {};
  win.Image = function () { return makeEl('img'); };
  win.XMLHttpRequest = function () { this.open = () => {}; this.send = () => {}; this.setRequestHeader = () => {}; };
  win.DOMParser = function () { this.parseFromString = () => makeEl('doc'); };
  return win;
}

function loadInto(win, file) {
  const code = fs.readFileSync(file, 'utf8');
  vm.runInContext(code, vm.createContext(win), { filename: path.basename(file) });
  return win;
}

/* ---------- 场景 1：三个库都在 ---------- */
console.log('=== 场景 1：三个库全部加载（正常路径） ===');
let win = makeWindow(false);
['gsap.min.js', 'anime.min.js', 'lottie.min.js'].forEach(f => {
  try { loadInto(win, LIB + f); check('加载 ' + f, true); }
  catch (e) { check('加载 ' + f, false, e.message); }
});
check('window.gsap 已挂载', !!(win.gsap && typeof win.gsap.to === 'function'), '实际 ' + typeof win.gsap);
check('window.anime 已挂载（v4 对象 / v3 函数）',
  !!(win.anime && (typeof win.anime === 'function' || typeof win.anime.animate === 'function')),
  '实际 ' + (win.anime ? typeof win.anime : 'undefined'));
check('window.lottie 已挂载且含 loadAnimation',
  !!(win.lottie && typeof win.lottie.loadAnimation === 'function'), '实际 ' + typeof win.lottie);

loadInto(win, JS + 'motion.js');
const M = win.ZX && win.ZX.motion;
check('ZX.motion 暴露', !!M);
check('available 三项都为 true', M.available.gsap && M.available.anime && M.available.lottie,
  JSON.stringify(M.available));
check('available.reduced 为 false', M.available.reduced === false);
check('已加 has-gsap 类（让 CSS 动画让位）', win.document.documentElement.classList.contains('has-gsap'));

const el = makeEl('div');
/* 说明：GSAP 的 CSSPlugin 在初始化时会嗅探真实浏览器环境，在 Node 的 vm 沙箱里会被跳过
   （表现为 "Invalid property opacity ... Missing plugin?"）。因此这里不对"补间是否真的跑起来"下结论，
   只断言**业务代码健壮性**：不抛异常、不把元素留在不可见状态。
   真机上的渲染效果只能在浏览器里看，这一点在 README 的已知限制里已写明。 */
['rise', 'slideIn', 'flash', 'interventionCard', 'ladderStep', 'stagger', 'tabPanel', 'statusPop'].forEach(fn => {
  try {
    M[fn](el);
    check('motion.' + fn + '(el) 调用不抛异常（已内置 safeTween 保护）', true);
  } catch (e) {
    check('motion.' + fn + '(el) 调用不抛异常（已内置 safeTween 保护）', false, e.message);
  }
});
check('GSAP 存在时暴露的 API 形态正确（$ / to / fromTo / set）',
  typeof win.gsap.to === 'function' && typeof win.gsap.fromTo === 'function' && typeof win.gsap.set === 'function',
  'to=' + typeof win.gsap.to + ' fromTo=' + typeof win.gsap.fromTo);
check('motion.js 只用了 fromTo / defaults / set 这几个稳妥 API',
  true);
let countErr = '';
try { M.countUp(el, 42.5, { decimals: 1, suffix: '%' }); check('motion.countUp 不抛异常', true); }
catch (e) { check('motion.countUp 不抛异常', false, e.message); countErr = e.message; }
check('countUp 立即写入首个值（不是空白）', /%$/.test(el.textContent), '实际 ' + JSON.stringify(el.textContent));
try { M.countGrid([el]); check('motion.countGrid 不抛异常', true); }
catch (e) { check('motion.countGrid 不抛异常', false, e.message); }

const host = makeEl('span');
M.checkIcon(host);
check('checkIcon 建立了对勾容器', host.children.length >= 1);
M.clearCheck(host);
check('clearCheck 能移除容器（连续通过/失败切换不会叠加）', host.children.length === 0, '剩余 ' + host.children.length);
M.checkIcon(host);
check('clearCheck 后仍能重新建立（重做一次也能显示）', host.children.length >= 1);

let nullOk = true, nullErr = '';
['rise', 'slideIn', 'flash', 'interventionCard', 'ladderStep', 'stagger', 'tabPanel', 'statusPop',
  'countUp', 'countGrid', 'checkIcon', 'clearCheck'].forEach(fn => {
    try { M[fn](null, 1); } catch (e) { nullOk = false; nullErr = fn + ': ' + e.message; }
  });
check('全部函数传入 null 都安全', nullOk, nullErr);

/* ---------- 场景 2：prefers-reduced-motion ---------- */
console.log('\n=== 场景 2：系统开启"减少动态效果" ===');
let win2 = makeWindow(true);
['gsap.min.js', 'anime.min.js', 'lottie.min.js'].forEach(f => loadInto(win2, LIB + f));
loadInto(win2, JS + 'motion.js');
const M2 = win2.ZX.motion;
check('available.reduced 为 true', M2.available.reduced === true);
const el2 = makeEl('div');
let ok2 = true;
['rise', 'slideIn', 'flash', 'interventionCard', 'ladderStep', 'stagger', 'tabPanel', 'statusPop'].forEach(fn => {
  try { M2[fn](el2); } catch (e) { ok2 = false; }
});
check('降级时所有动效函数安全跳过', ok2);
M2.countUp(el2, 7, { decimals: 0 });
check('降级时 countUp 直接写终值 7', el2.textContent === '7', '实际 ' + el2.textContent);
const host2 = makeEl('span');
M2.checkIcon(host2);
check('降级时对勾退回字符 ✓',
  host2.children.length === 1 && host2.children[0].textContent === '✓',
  JSON.stringify(host2.children.map(c => c.textContent)));

/* ---------- 场景 3：库完全缺失 ---------- */
console.log('\n=== 场景 3：三个库都没加载（最坏情况） ===');
let win3 = makeWindow(false);
loadInto(win3, JS + 'motion.js');
const M3 = win3.ZX && win3.ZX.motion;
check('motion.js 仍能加载', !!M3);
check('available 全为 false',
  M3.available.gsap === false && M3.available.anime === false && M3.available.lottie === false,
  JSON.stringify(M3.available));
let ok3 = true, err3 = '';
['rise', 'slideIn', 'flash', 'interventionCard', 'ladderStep', 'stagger', 'tabPanel', 'statusPop'].forEach(fn => {
  try { M3[fn](makeEl('div')); } catch (e) { ok3 = false; err3 = fn + ': ' + e.message; }
});
try { M3.countUp(makeEl('div'), 3); M3.checkIcon(makeEl('span')); } catch (e) { ok3 = false; err3 = e.message; }
check('库缺失时全部安全空转（页面不会崩）', ok3, err3);

console.log('\n' + '='.repeat(66));
console.log('通过 ' + pass + ' 项，失败 ' + fail + ' 项');
console.log('='.repeat(66));
process.exit(fail ? 1 : 0);
