// 検証の条件（保温・載せるだけの支持）と報告書の画面の通し試験（Playwright）。先にサーバーを起動しておく:
//   node tests/ui_cond.js [http://127.0.0.1:8765] [画像の保存先]
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
const js = { method: 'POST', headers: { 'content-type': 'application/json' } }, post = async (u, b) => (await fetch(B + u, { ...js, body: JSON.stringify(b) })).json();
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const p = await b.newPage({ viewport: { width: 1366, height: 900 } }), er = [];
    p.on('pageerror', e => er.push(e.message));
    const id = (await post('/api/projects', { name: '検証の条件', unit: 'unit_recip' })).id, lay = async () => (await fetch(`${B}/api/p/${id}/layout`)).json();
    const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 2; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(500); } throw new Error('時間切れ: ' + m); };
    await p.goto(`${B}/?dev#${id}/report`); await p.waitForSelector('text=配置の検証をまだ行っていません', { timeout: 60000 }); ok(true, '検証していないことを報告書の画面で知らせる');
    await p.goto(`${B}/?dev#${id}/layout`); await p.reload(); await p.waitForSelector('[data-tab=check]', { timeout: 120000 }); await p.click('[data-tab=check]'); await p.click('[data-cond] summary');
    await p.click('[data-k="cd.sup"]'); await until(async () => (await lay()).lay.cond?.sup === 1, '支持を載せるだけにできる');
    await p.fill('[data-k="cd.mu"]', '0.2'); await p.press('[data-k="cd.mu"]', 'Enter'); await until(async () => (await lay()).lay.cond?.mu === .2, '摩擦係数を変えられる');
    await p.click('[data-k="cd.ins"]'); await until(async () => (await lay()).lay.cond?.ins === 1, '保温の重さを入れられる');
    await p.click('button:has-text("この案を検証")'); const g = await until(async () => { const c = await lay(); return c.check && !c.check.stale && c; }, '検証', 150);
    ok(g.check.cond.mu === .2 && g.check.cog.ins > 0 && g.check.items.some(q => q.group === '支持' && /の荷重|浮き上がり/.test(q.name)), '条件が検証に効いている'); await p.waitForTimeout(1500); if (OUT) await p.screenshot({ path: `${OUT}/cond_check.png` });
    await p.click('[data-k="cd.ins"]'); await until(async () => (await lay()).check.stale, '条件を変えると、前の検証は古い結果になる');
    ok(!er.length, '画面のエラーなし', er); console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
