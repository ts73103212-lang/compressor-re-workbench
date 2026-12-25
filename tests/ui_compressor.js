// 圧縮機本体の外形の型（増速機一体型の多段ターボ・片持ち 1 軸ターボ・竪型レシプロ）の画面の通し試験（Playwright）。先にサーバーを起動しておく:
//   node tests/ui_compressor.js [http://127.0.0.1:8765] [画像の保存先]        UNITS=screw,turbo,recip で機種を選ぶ
// 部品を追加 → 寸法の変更 → 誤った寸法の案内 → 三面図 → 強度の「判定できない（対象外）」→ 配置の検証 → 元に戻す
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
// 型、検索語、図面の英名、変える寸法、断られる寸法と案内の文
const T = [['igturbo', '増速機一体型', 'Integrally Geared Turbo Compressor', 'e', 600, 'hc', 300, '据付面に当たります'], ['ohturbo', '片持ち', 'Overhung Turbo Compressor', 'Lb', 700, 'Lin', 150, '短すぎます'], ['vrecip', '竪型レシプロ', 'Vertical Reciprocating Compressor', 'Lg', 650, 'pitch', 300, 'シリンダの間隔']];
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    for (const u of (process.env.UNITS || 'screw').split(',')) {
      console.log(u); const p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
      const id = (await (await fetch(B + '/api/projects', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ name: '圧縮機の外形の画面試験', unit: 'unit_' + u }) })).json()).id;
      const get = async () => (await fetch(`${B}/api/p/${id}`)).json(), shot = async k => OUT && p.screenshot({ path: `${OUT}/comp_${u}_${k}.png` });
      const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
      const ready = () => p.waitForFunction(() => window.__V && document.querySelector('.vl')?.hidden, null, { timeout: 120000 });
      const put = async (key, val) => { const q = p.locator(`.panel [data-k="d.${key}"], .panel [data-k$=".${key}"], .panel [data-k="${key}"]`).first(); await q.fill(String(val)); await q.press('Enter'); };
      await p.goto(`${B}/?dev#${id}/model`); await ready(); await p.waitForTimeout(800);
      const n0 = (await get()).parts.length, ids = {};
      for (const [k, [t, q, , key, val, bad, bv, msg]] of T.entries()) {
        await p.click('text=＋ 部品を追加'); await p.fill('[data-k=kq]', q); await p.click(`.kg [data-t=${t}]`);
        await p.fill('[data-k=npp0]', String(-2500 + 2700 * k)); await p.fill('[data-k=npp1]', '-3200'); await p.fill('[data-k=npp2]', '0'); await p.waitForTimeout(400); if (!k) await shot('add'); await p.click('text=この内容で追加');
        const s = await until(async () => { const s = await get(); return s.parts.length === n0 + k + 1 && s; }, `${q}を追加`), g = s.parts.filter(x => x.extra).at(-1); ids[t] = g.iid; ok(g.type === t, '種類が合う', g.type);
        await p.waitForTimeout(500); await put(key, val); await until(async () => (await get()).V[g.iid][key] === val, `寸法 ${key} の変更`);
        await ready(); await put(bad, bv); await until(async () => (await p.locator('.toast.ng').allTextContents()).some(x => x.includes(msg)), `成り立たない ${bad} の案内`); ok((await get()).V[g.iid][bad] !== bv, '寸法は元のまま');
      }
      await ready(); await p.waitForTimeout(1500); await shot('all');
      const pick = async t => { const s = (await get()).parts.find(q => q.iid === ids[t]); await p.fill('.thd input', s.name); await p.click(`.tl [data-i="${ids[t]}"]`); await p.fill('.thd input', ''); };
      await p.click('.steps [data-s=draw]');
      for (const [t, , en] of T) { await pick(t); await p.waitForFunction(e => document.querySelector('.sheet svg')?.textContent.includes(e), en, { timeout: 90000 }); const x = await p.textContent('.sheet svg'); ok(['FRONT VIEW', 'TOP VIEW', 'RIGHT SIDE VIEW'].every(v => x.includes(v)), `${en} の三面図`); await shot('draw_' + t); }
      await p.click('.steps [data-s=fem]');
      for (const [t] of T) { await pick(t); await p.waitForSelector('[data-nocalc]'); ok((await p.textContent('[data-nocalc]')).includes('判定できない（対象外）'), `${t} の強度は「判定できない（対象外）」`); }
      await p.click('.steps [data-s=layout]'); await p.waitForSelector('[data-tab=check]'); await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")');
      const c = await until(async () => { const c = (await (await fetch(`${B}/api/p/${id}/layout`)).json()).check; return c && !c.stale && c; }, '配置の検証', 200), I = Object.values(ids);
      ok(I.every(i => c.items.some(q => q.iid === i && q.state === 'na' && q.group === '応力')), '3 つの圧縮機の強度が「判定できない」に入る'); ok(!c.items.some(q => I.includes(q.iid) && q.state === 'ok'), '計算していない機器に「適合」を付けない');
      ok(c.items.find(q => q.name === '全体の重心').why.includes('3 台'), '床に置いた機器は架台の重心に含めない'); await p.waitForTimeout(800); await shot('check');
      await p.click('.steps [data-s=model]'); await p.waitForTimeout(800); await p.click('text=↶ 元に戻す'); await until(async () => (await get()).V[ids.vrecip]?.Lg !== 650, '元に戻す');
      ok(!er.filter(e => !/400/.test(e)).length, 'コンソールのエラーなし', er); await p.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
