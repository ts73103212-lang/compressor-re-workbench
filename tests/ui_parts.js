// 追加の機器（横置き容器・U 字管式・プレートフィン・箱形電動機・油ポンプ）の画面の通し試験（Playwright）。先にサーバーを起動しておく（tests/ui_smoke.js と同じ）:
//   node tests/ui_parts.js [http://127.0.0.1:8765] [画像の保存先]
// 部品を追加 → 寸法の変更 → 誤った寸法の案内 → 三面図 → 強度の「判定できない（対象外）」→ 横置き容器の応力解析 → 配置検討 → 元に戻す
// UNITS=screw,turbo,recip で機種を選ぶ。応力解析は最初の機種だけで行う
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
const T = [['hvessel', '横置き', 'Horizontal Vessel', 'TL', 2000], ['utube', 'U字管', 'U-tube Heat Exchanger', 'L', 1800], ['pfhx', 'プレートフィン', 'Plate-fin Heat Exchanger', 'L', 1000], ['boxmotor', '箱形', 'Box-frame Motor', 'L', 1600], ['oilpump', '油ポンプ', 'Oil Pump with Motor', 'hc', 260]];
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    for (const [n, u] of (process.env.UNITS || 'screw').split(',').entries()) {
      console.log(u); const p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
      const id = (await (await fetch(B + '/api/projects', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ name: '追加機器の画面試験', unit: 'unit_' + u }) })).json()).id;
      const get = async () => (await fetch(`${B}/api/p/${id}`)).json(), shot = async k => OUT && p.screenshot({ path: `${OUT}/parts_${u}_${k}.png` });
      const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
      const ready = () => p.waitForFunction(() => window.__V && document.querySelector('.vl')?.hidden, null, { timeout: 120000 });
      await p.goto(`${B}/?dev#${id}/model`); await ready(); await p.waitForTimeout(800);
      const n0 = (await get()).parts.length, ids = {};
      for (const [k, [t, q, , key, val]] of T.entries()) {
        await p.click('text=＋ 部品を追加'); await p.fill('[data-k=kq]', q); await p.click(`.kg [data-t=${t}]`);
        await p.fill('[data-k=npp0]', '0'); await p.fill('[data-k=npp1]', String(2600 + 1700 * k)); await p.fill('[data-k=npp2]', t === 'boxmotor' ? '500' : '0'); await p.waitForTimeout(400);
        if (!k) await shot('add'); await p.click('text=この内容で追加');
        const s = await until(async () => { const s = await get(); return s.parts.length === n0 + k + 1 && s; }, `${q}を追加`), g = s.parts.filter(x => x.extra).at(-1); ids[t] = g.iid; ok(g.type === t, '種類が合う', g.type);
        await p.waitForTimeout(500); const f = `.panel [data-k="d.${key}"], .panel [data-k$=".${key}"], .panel [data-k="${key}"]`; await p.locator(f).first().fill(String(val)); await p.locator(f).first().press('Enter');
        await until(async () => (await get()).V[g.iid][key] === val, `寸法 ${key} の変更`);
      }
      await ready(); await p.waitForTimeout(1500); await shot('all');
      ok((await get()).parts.filter(x => x.extra).length === 5, '5 種類を置けた');
      const pick = async t => { const s = (await get()).parts.find(q => q.iid === ids[t]); await p.fill('.thd input', s.name); await p.click(`.tl [data-i="${ids[t]}"]`); await p.fill('.thd input', ''); };
      // 成り立たない寸法は、理由を示して断る
      await pick('hvessel'); await p.waitForTimeout(500); const w = p.locator('.panel [data-k$=".ls"], .panel [data-k="ls"]').first(); await w.fill('5000'); await w.press('Enter'); await until(async () => (await p.locator('.toast.ng').allTextContents()).some(x => x.includes('サドル間隔')), '広すぎるサドル間隔の案内'); ok((await get()).V[ids.hvessel].ls === 1000, '寸法は元のまま');
      // 三面図
      await p.click('.steps [data-s=draw]');
      for (const [t, , en] of T) { await pick(t); await p.waitForFunction(e => document.querySelector('.sheet svg')?.textContent.includes(e), en, { timeout: 90000 }); const x = await p.textContent('.sheet svg'); ok(['FRONT VIEW', 'TOP VIEW', 'RIGHT SIDE VIEW'].every(v => x.includes(v)), `${en} の三面図`); await shot('draw_' + t); }
      // 強度
      await p.click('.steps [data-s=fem]');
      for (const [t] of T.slice(1)) { await pick(t); await p.waitForSelector('[data-nocalc]'); ok((await p.textContent('[data-nocalc]')).includes('判定できない（対象外）'), `${t} の強度は「判定できない（対象外）」`); }
      await shot('fem_na'); await pick('hvessel'); await p.waitForSelector('text=設計圧力＋自重'); await shot('fem_case');
      if (!n) { await p.selectOption('[data-k=q]', { index: 0 }); await p.click('button:has-text("解析する")'); await until(async () => Object.keys((await get()).results).some(k => k === `fem:${ids.hvessel}:0`), '横置き容器の応力解析', 240); await p.waitForTimeout(2500); await shot('fem'); }
      // 配置検討
      await p.click('.steps [data-s=layout]'); await p.waitForSelector('[data-tab=check]'); await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")');
      const c = await until(async () => { const c = (await (await fetch(`${B}/api/p/${id}/layout`)).json()).check; return c && !c.stale && c; }, '配置の検証', 200); const na = c.items.filter(q => q.state === 'na').map(q => q.name).join();
      ok(['U字管', 'プレートフィン', '箱形', '油ポンプ'].every(x => na.includes(x)), '4 つの機器の強度が「判定できない」に入る'); await p.waitForTimeout(800); await shot('check');
      await p.click('.steps [data-s=model]'); await p.waitForTimeout(800); await p.click('text=↶ 元に戻す'); await p.waitForTimeout(800);
      ok(!er.filter(e => !/400/.test(e)).length, 'コンソールのエラーなし', er); await p.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
