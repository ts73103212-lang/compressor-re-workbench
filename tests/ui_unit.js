// 圧縮機本体を 1 個の部品で表す機種（片持ち 1 軸ターボ、竪型レシプロ）の画面の通し試験（Playwright）。先にサーバーを起動しておく:
//   node tests/ui_unit.js [http://127.0.0.1:8765] [画像の保存先]        UNITS=unit_ohturbo,unit_vrecip で機種を選ぶ
// 機種を選んで作成 → 連動の固定 → 性能と仮定の表 → 強度・危険速度の「判定できない」→ 配置の検証と模擬運転 → 最適化の欄 → 全体図 → 報告書
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const units = (await (await fetch(B + '/api/meta')).json()).units.filter(u => (process.env.UNITS || 'unit_ohturbo,unit_vrecip').split(',').includes(u.type));
    for (const u of units) {
      console.log(u.name); const p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
      const shot = async k => OUT && p.screenshot({ path: `${OUT}/${u.type}_${k}.png` });
      const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
      const step = async k => { await p.click(`.steps [data-s=${k}]`); await p.waitForTimeout(700); }, panel = () => p.textContent('.panel');
      await p.goto(B + '/?dev'); await p.click(`button.pick:has-text("${u.name}")`); await p.click("button:text-is(\"作成\")"); await p.waitForURL(/#\w+\/model/); await p.waitForFunction(() => window.__V && document.querySelector('.vl')?.hidden, null, { timeout: 240000 });
      const id = p.url().split('#')[1].split('/')[0], get = async (x = '') => (await fetch(`${B}/api/p/${id}${x}`)).json(), s0 = await get();
      ok(s0.unit === u.type, '選んだ機種の案件ができる');
      const pick = async i => { const q = s0.parts.find(x => x.iid === i); await p.fill('.thd input', q.name); await p.click(`.tl [data-i="${i}"]`); await p.fill('.thd input', ''); await p.waitForTimeout(400); };
      await step('model'); await pick('comp'); ok(await p.locator('.panel [aria-label*="固定"], .panel span:text-is("固定")').count(), '変えられない寸法は「固定」と出る'); await p.waitForTimeout(1200); await shot('model');
      await step('perf'); await p.waitForSelector('[data-k=assumed]', { timeout: 90000 }); ok((await p.textContent('[data-k=assumed]')).includes(s0.kind === 'recip' ? 'シリンダ内径' : '羽根車の外径'), '計算に使った寸法（仮定を含む）の表'); await p.locator('[data-k=assumed]').scrollIntoViewIfNeeded(); await p.waitForTimeout(500); await shot('perf');
      await step('fem'); await pick('comp'); await p.waitForSelector('[data-nocalc]'); await p.click('.panel .tabs button:has-text("危険速度")'); await p.waitForTimeout(300); ok((await p.textContent('[data-nocalc]')).includes(s0.rotor_na), '危険速度は「判定できない」と理由を出す'); await shot('rotor');
      await step('layout'); await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")');
      const c = await until(async () => { const c = (await get('/layout')).check; return c && !c.stale && c; }, '配置の検証', 200); ok(!c.items.some(q => q.iid === 'comp' && q.group === '応力' && q.state !== 'na'), '圧縮機の強度は「判定できない」に入る'); await p.waitForTimeout(800); await shot('check');
      await step('opt'); ok(/圧縮機/.test(await panel()) && (s0.kind === 'recip' ? /シリンダ内径/ : /出口幅/).test(await panel()), '最適化の設計変数に圧縮機の寸法が並ぶ'); await shot('opt');
      await step('draw'); await p.waitForFunction(() => /[A-Z]{4}/.test(document.querySelector('.sheet svg')?.textContent || ''), null, { timeout: 120000 }); ok(!/[ぁ-んァ-ヶ一-龠]/.test((await p.textContent('.sheet svg')).replace(s0.name, '')), '図面の文字は英語'); await p.waitForTimeout(500); await shot('draw');
      await step('report'); await p.waitForTimeout(500); await shot('report');
      ok(!er.filter(e => !/400/.test(e)).length, 'コンソールのエラーなし', er); await fetch(`${B}/api/p/${id}`, { method: 'DELETE' }); await p.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
