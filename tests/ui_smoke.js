// 画面の通し試験（Playwright）。先にサーバーを起動しておく:
//   python -m crwb --port 8765 --no-browser
//   node tests/ui_smoke.js [http://127.0.0.1:8765] [画像の保存先]
// 部品の追加 → 位置の変更 → 経路の編集 → 外す → 戻す → 図面の表示 → 全画面を開く、を確かめる
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const eq = (a, b, m) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${m}: ${JSON.stringify(a)} ≠ ${JSON.stringify(b)}`); console.log('  ok', m); };
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    for (const u of (process.env.UNITS || 'recip,turbo,screw').split(',')) {
      console.log(u);
      const p = await b.newPage({ viewport: { width: 1366, height: 768 } }), er = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
      const id = (await (await fetch(B + '/api/projects', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ name: '画面試験', unit: 'unit_' + u }) })).json()).id;
      const get = async () => (await fetch(`${B}/api/p/${id}`)).json(), last = async () => (await get()).parts.filter(q => q.extra).at(-1);
      const until = async (f, m) => { for (let i = 0; i < 100; i++) { if (await f(await get())) { console.log('  ok', m); return; } await p.waitForTimeout(200); } throw new Error('時間切れ: ' + m); };
      const shot = async n => OUT && p.screenshot({ path: `${OUT}/${u}_${n}.png` });
      await p.goto(`${B}/?dev#${id}/model`); await p.waitForFunction(() => window.__V && document.querySelector('.vl')?.hidden, null, { timeout: 120000 }); await p.waitForTimeout(800);
      const n0 = (await get()).parts.length, item = i => p.locator(`.tl [data-i="${i}"]`);
      const pick = async (i, name) => { await p.fill('.thd input', name); await item(i).click(); await p.fill('.thd input', ''); };
      // 追加と位置の変更
      await p.click('text=＋ 部品を追加'); await p.fill('[data-k=kq]', '圧力計'); await p.click('.kg [data-t=gauge]'); await p.fill('[data-k=npp0]', '100'); await p.fill('[data-k=npp2]', '1500'); await p.waitForTimeout(500);
      await p.click('text=この内容で追加'); await until(s => s.parts.length === n0 + 1, '部品の追加');
      const g = await last(); eq([g.place.p[0], g.place.p[2]], [100, 1500], '追加した位置');
      await p.fill('[data-k=mvp0]', '250'); await p.press('[data-k=mvp0]', 'Enter'); await until(s => s.parts.find(q => q.iid === g.iid).place.p[0] === 250, '位置の変更');
      // 経路の部品: 誤りの表示と追加
      await p.click('text=＋ 部品を追加'); await p.click('.kg [data-t=line]'); await p.click('text=文字で入力'); await p.fill('[data-k=praw]', '0,0,2000\n50,0,2000\n50,0,a'); eq((await p.textContent('#pterr')).includes('数値ではありません'), true, '数値でない入力の案内');
      await p.fill('[data-k=praw]', '0,0,2000\n50,0,2000\n50,0,2500'); eq((await p.textContent('#pterr')).includes('エルボが入りません'), true, '短すぎる区間の案内');
      await p.fill('[data-k=praw]', '0,0,2000\n600,0,2000\n600,0,2500'); await p.waitForTimeout(400); await p.click('text=この内容で追加'); await until(s => s.parts.length === n0 + 2, '配管の追加'); const l = await last();
      await p.click('text=経路を編集'); await p.fill('[data-k="pt2.2"]', '2700'); await p.waitForTimeout(300); await shot('path'); await p.click('text=経路を反映'); await until(s => s.V[l.iid].path[2][2] === 2700, '経路の編集');
      // 標準の経路の連動を外して戻す
      const s1 = await get(), im = s1.parts.find(q => !q.extra && (s1.linked[q.iid] || []).includes('path')); await pick(im.iid, im.name); await p.click('text=連動を外して編集'); await until(s => (s.unlocked[im.iid] || []).includes('path'), '経路の連動を外す'); await p.click('.panel >> text=やめる'); await p.click('text=連動に戻す'); await until(s => !(s.unlocked[im.iid] || []).includes('path'), '経路の連動に戻す');
      // 外す・戻す
      const std = s1.parts.find(q => q.type === 'gauge' && q.std); await pick(std.iid, std.name); await p.click('.panel button.dan:has-text("外す")'); await until(s => s.removed.some(q => q.iid === std.iid), '標準付属品を外す'); await p.click(`[aria-label="${std.name} を戻す"]`); await until(s => !s.removed.length && s.parts.length === n0 + 2, '外した部品を戻す');
      // 断面と全画面
      await p.click('.vt button:has-text("Y")'); await p.waitForTimeout(900); eq(await p.evaluate(() => __V.caps.children.length > 5), true, '断面の切り口'); await shot('section'); await p.click('.vt button:has-text("断面なし")');
      for (const [i, k] of [[1, 'rev'], [3, 'perf'], [4, 'fem'], [5, 'opt'], [7, 'report']]) { await p.click(`.steps [data-s=${k}]`); await p.waitForTimeout(1500); await shot(`${i}_${k}`); }
      await p.click('.steps [data-s=draw]'); for (const t of [null, '全体図', '配管計装図']) { if (t) await p.click(`.tabs button:has-text("${t}")`); await p.waitForSelector('.sheet svg', { timeout: 60000 }); await shot('draw_' + (t || '部品図')); }
      eq(er, [], 'コンソールのエラーなし'); await p.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
