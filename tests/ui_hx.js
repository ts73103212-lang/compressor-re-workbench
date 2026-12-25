// 追加した熱交換器の能力と、管板・サドルの公式の画面の通し試験（Playwright）。先にサーバーを起動しておく（tests/ui_smoke.js と同じ）:
//   node tests/ui_hx.js [http://127.0.0.1:8765] [画像の保存先]
// スクリュの送出弁の先にプレートフィンをつなぐ → 能力の表示 → 水量の変更 → つながっていない U 字管式は「判定できない」→ 公式の強度 → 配置の検証 → 模擬運転 → 報告書
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const p = await b.newPage({ viewport: { width: 1366, height: 900 } }), er = [];
    p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
    const post = async (u, body) => { const r = await fetch(B + u, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }); if (!r.ok) throw new Error(u + ' ' + await r.text()); return r.json(); };
    const id = (await post('/api/projects', { name: '熱交換器の画面試験', unit: 'unit_screw' })).id;
    const get = async () => (await fetch(`${B}/api/p/${id}`)).json(), shot = async k => OUT && p.screenshot({ path: `${OUT}/hx_${k}.png` });
    const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
    await post(`/api/p/${id}/parts`, { op: 'add', type: 'pfhx', name: '後置冷却器', values: { dn1: 80 }, place: { p: [-500.7, -95.1, 1472.5], z: [0, 0, 1], rot: 180 } });
    await post(`/api/p/${id}/parts`, { op: 'add', type: 'utube', name: '予備冷却器', place: { p: [0, 3200, 0] } });
    await post(`/api/p/${id}/parts`, { op: 'add', type: 'hvessel', name: '受槽', place: { p: [0, 5000, 0] } });
    await post(`/api/p/${id}/perf`, {});
    const ids = Object.fromEntries((await get()).parts.filter(q => q.extra).map(q => [q.type, q.iid]));
    const pick = async t => { const s = (await get()).parts.find(q => q.iid === ids[t]); await p.fill('.thd input', s.name); await p.click(`.tl [data-i="${ids[t]}"]`); await p.fill('.thd input', ''); };
    const card = t => p.evaluate(i => document.querySelector(`[data-hx="${i}"]`)?.textContent || '', ids[t]);
    await p.goto(`${B}/?dev#${id}/perf`); await p.waitForFunction(() => window.__V && document.querySelector('.vl')?.hidden, null, { timeout: 120000 });
    const t0 = await until(async () => { const x = await card('pfhx'); return x.includes('有効度') && x; }, 'つないだ熱交換器の能力が出る', 120);
    ok(t0.includes('必要な冷却水量（温度上昇 10 K）'), '水量は自動'); ok((await card('utube')).includes('判定できない') && (await card('utube')).includes('つながっていない'), 'つながっていない物は「判定できない」と理由');
    await p.locator(`[data-hx="${ids.pfhx}"]`).scrollIntoViewIfNeeded(); await p.waitForTimeout(500); await shot('perf');
    // 水量を入れる
    await p.click('.steps [data-s=model]'); await pick('pfhx'); await p.waitForTimeout(600); const f = p.locator('.panel [data-k$=".cwq"], .panel [data-k="cwq"]').first(); await f.scrollIntoViewIfNeeded(); await shot('model'); await f.fill('0.3'); await f.press('Enter');
    await until(async () => (await get()).V[ids.pfhx].cwq === .3, '冷却水量の変更'); await p.click('.steps [data-s=perf]');
    await until(async () => (await card('pfhx')).includes('冷却水量（入力値）'), '入力した水量で計算し直す', 120); await p.locator(`[data-hx="${ids.pfhx}"]`).scrollIntoViewIfNeeded(); await p.waitForTimeout(400); await shot('perf2');
    // 公式の強度
    await p.click('.steps [data-s=fem]'); await pick('utube'); await p.waitForSelector('[data-nocalc]'); await p.waitForSelector('[data-formula]', { timeout: 60000 }); const u = await p.textContent('[data-formula]'); ok(['管板の必要板厚（曲げ）', 'サドル支持 端部の円周曲げ', '適用規格での確認が必要'].every(x => u.includes(x)), 'U 字管式の公式の強度'); await p.click('[data-formula] summary'); await shot('fem_utube');
    await pick('hvessel'); await p.waitForFunction(() => document.querySelector('[data-formula]')?.textContent.includes('支間中央'), null, { timeout: 60000 }); await p.locator('[data-formula]').scrollIntoViewIfNeeded(); await shot('fem_hvessel');
    // 配置の検証と模擬運転
    await p.click('.steps [data-s=layout]'); await p.waitForSelector('[data-tab=check]'); await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")');
    const c = await until(async () => { const c = (await (await fetch(`${B}/api/p/${id}/layout`)).json()).check; return c && !c.stale && c; }, '配置の検証', 240), q = c.items.find(x => x.name.includes('後置冷却器 の冷却能力'));
    ok(q && q.state !== 'na' && q.val > 32, '検証に能力の計算値が出る', q); ok(c.items.some(x => x.iid === ids.pfhx && x.state === 'na' && x.name.includes('強度')), '強度は「判定できない」のまま'); await p.waitForTimeout(800); await shot('check');
    // 報告書
    await post(`/api/p/${id}/report`, { fmt: 'pdf' }); const d = await until(async () => { const r = await fetch(`${B}/api/p/${id}/file/report.pdf.bin`); const x = r.ok && Buffer.from(await r.arrayBuffer()); return x && x.subarray(-1024).includes('%%EOF') && x; }, '報告書（PDF）', 120);
    if (OUT) require('fs').writeFileSync(`${OUT}/hx_report.pdf`, d);
    ok(!er.length, 'コンソールのエラーなし', er); console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
