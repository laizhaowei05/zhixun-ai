/* 复现教师页 KPI 数字问题：直接比对"接口原始值"与"页面实际显示的文字"。
 * 用法：node _tools/diag_kpi.js
 */
'use strict';
const path = require('path');
const fs = require('fs');

const BASE = process.argv[2] || 'http://127.0.0.1:8777';
const pwPath = path.join(process.env.TEMP, 'zxrender', 'node_modules', 'playwright');
const { chromium } = require(pwPath);

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, locale: 'zh-CN' });

  /* 必须先落到同源页面，about:blank 上做 fetch 会被 CORS/源限制挡掉 */
  await page.goto(BASE + '/teacher.html', { waitUntil: 'networkidle' });

  /* ① 接口原始值 */
  const raw = await page.evaluate(async (base) => {
    const r = await fetch(base + '/api/teacher/overview?class_id=default');
    return r.json();
  }, BASE);
  console.log('=== 接口 /api/teacher/overview 的 kpis ===');
  console.log(JSON.stringify(raw.kpis, null, 1));
  console.log('strictness:', raw.strictness, '| max_level:', raw.max_level);

  /* ② 页面实际渲染的文字 */
  await page.waitForTimeout(1500);   /* 等 KPI 数字滚动动画跑完 */
  const shown = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('.kpi').forEach((card) => {
      const v = card.querySelector('.kpi-value');
      const l = card.querySelector('.kpi-label');
      const d = card.querySelector('.kpi-delta');
      out.push({
        value: v ? v.textContent.trim() : null,
        valueColor: v ? getComputedStyle(v).color : null,
        dataCountTo: v ? v.getAttribute('data-count-to') : null,
        dataSuffix: v ? v.getAttribute('data-suffix') : null,
        label: l ? l.textContent.trim() : null,
        delta: d ? d.textContent.trim() : null
      });
    });
    return out;
  });
  console.log('\n=== 页面实际显示的 KPI ===');
  shown.forEach((k, i) => {
    console.log(`${i + 1}. 值="${k.value}"  标签="${k.label}"  说明="${k.delta}"`);
    console.log(`   data-count-to=${k.dataCountTo}  data-suffix=${k.dataSuffix}  颜色=${k.valueColor}`);
  });

  /* ③ 直接调用前端的百分比格式化函数，看它怎么处理 0.85 */
  const fmt = await page.evaluate(() => {
    const ui = window.ZX && window.ZX.ui;
    if (!ui || typeof ui.fmtPercent !== 'function') return { error: 'ui.fmtPercent 不存在' };
    const cases = [0.85, 0.7, 0.05, 1, 85, 0.999, 0];
    const out = {};
    cases.forEach((c) => { try { out[String(c)] = ui.fmtPercent(c); } catch (e) { out[String(c)] = 'ERR:' + e.message; } });
    return { results: out, source: String(ui.fmtPercent) };
  });
  console.log('\n=== ui.fmtPercent 的行为 ===');
  console.log(JSON.stringify(fmt.results, null, 1));
  console.log('\n函数源码：\n' + fmt.source);

  await browser.close();
})().catch(e => { console.error('失败：' + e.message); process.exit(1); });
