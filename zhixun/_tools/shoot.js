/* 用 Playwright 驱动本机已安装的 Edge 给页面截图。
 * 为什么不用 playwright 自带的 chromium：沙箱网络下载超时。
 * 用法：node _tools/shoot.js [baseUrl] [outDir]
 */
'use strict';
const path = require('path');
const fs = require('fs');

const BASE = process.argv[2] || 'http://127.0.0.1:8777';
const OUT = process.argv[3] || path.join(__dirname, '..', '..', 'shots');

const pwPath = path.join(process.env.TEMP, 'zxrender', 'node_modules', 'playwright');
const { chromium } = require(pwPath);

const PAGES = [
  { name: 'index', url: '/', full: true },
  { name: 'student', url: '/student.html', full: true },
  { name: 'teacher', url: '/teacher.html', full: true }
];

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  let browser = null, err = '';
  for (const opts of [{ channel: 'msedge' }, { channel: 'chrome' }, {}]) {
    try {
      browser = await chromium.launch({ ...opts, args: ['--no-sandbox', '--disable-gpu'] });
      console.log('[启动成功] ' + JSON.stringify(opts));
      break;
    } catch (e) { err += JSON.stringify(opts) + ' → ' + e.message.split('\n')[0] + '\n'; }
  }
  if (!browser) { console.error('无法启动任何浏览器：\n' + err); process.exit(2); }

  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    deviceScaleFactor: 1,
    locale: 'zh-CN'
  });
  const page = await ctx.newPage();

  const problems = [];
  page.on('console', m => { if (m.type() === 'error') problems.push('console.error: ' + m.text()); });
  page.on('pageerror', e => problems.push('pageerror: ' + e.message));
  page.on('requestfailed', r => problems.push('requestfailed: ' + r.url() + ' ' + (r.failure() || {}).errorText));

  for (const p of PAGES) {
    await page.goto(BASE + p.url, { waitUntil: 'networkidle', timeout: 30000 });
    /* 等首屏动画收敛：GSAP 的入场大约 400ms，留足余量 */
    await page.waitForTimeout(1200);
    const file = path.join(OUT, p.name + '.png');
    await page.screenshot({ path: file, fullPage: !!p.full });
    const size = fs.statSync(file).size;
    console.log('已截图 ' + p.name + '.png  ' + Math.round(size / 1024) + ' KB  (' + BASE + p.url + ')');
  }

  /* 额外：把三个库是否真的加载、动效层是否就绪打出来 —— 这是我在沙箱里一直验不了的部分 */
  const probe = await page.evaluate(() => ({
    gsap: typeof window.gsap,
    anime: window.anime ? (typeof window.anime.animate) : 'undefined',
    lottie: window.lottie ? typeof window.lottie.loadAnimation : 'undefined',
    motion: window.ZX && window.ZX.motion ? window.ZX.motion.available : null,
    hasGsapClass: document.documentElement.classList.contains('has-gsap'),
    bodyBg: getComputedStyle(document.body).backgroundColor,
    panelBg: document.querySelector('.panel') ? getComputedStyle(document.querySelector('.panel')).backgroundColor : null
  }));
  console.log('\n运行时探针：' + JSON.stringify(probe, null, 1));

  if (problems.length) {
    console.log('\n页面报错（前 20 条）：');
    problems.slice(0, 20).forEach(x => console.log('  - ' + x));
  } else {
    console.log('\n页面无任何 console 报错 / 资源加载失败。');
  }

  await browser.close();
})().catch(e => { console.error('失败：' + e.message); process.exit(1); });
