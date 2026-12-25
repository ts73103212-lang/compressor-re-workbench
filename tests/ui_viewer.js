// 閲覧版の画面の通し試験（Playwright）。計算プログラムは起動しない:
//   python3 tools/make_viewer.py 出力フォルダ --single まとめ先
//   node tests/ui_viewer.js 出力フォルダ [画像の保存先]            … この試験の中で静的に配って開く
//   node tests/ui_viewer.js まとめ先/viewer-screw.html [保存先]    … file:// で直接開く
// パソコンの大きさと、スマホの模擬（指 1 本で回転、2 本で拡大・移動、押して選択）で全部の表示を確かめる。UNITS=screw,turbo,recip で機種を選ぶ
const { chromium, devices } = require('playwright'), http = require('http'), fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');
const SRC = path.resolve(process.argv[2]), OUT = process.argv[3], one = SRC.endsWith('.html');
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };
const VIEWS = ['3d', 'draw', 'perf', 'fem', 'opt', 'lay', 'test'];
(async () => {
  const srv = one ? null : http.createServer((q, r) => { const f = path.join(SRC, decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html')); if (!f.startsWith(SRC) || !fs.existsSync(f)) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': TYPE[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); });
  if (srv) await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const URL0 = one ? pathToFileURL(SRC).href : `http://127.0.0.1:${srv.address().port}/index.html`;
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    if (srv) { const p = await b.newPage(); await p.goto(pathToFileURL(path.join(SRC, 'index.html')).href); ok((await p.textContent('#load')).includes('直接開けません'), 'フォルダのまま開いた時の案内'); await p.close(); }
    const want = process.env.UNITS?.split(',');
    for (const dev of ['pc', 'phone']) {
      const cx = await b.newContext(dev === 'pc' ? { viewport: { width: 1366, height: 800 } } : { ...devices['Pixel 7'] }), p = await cx.newPage(), er = [], out = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); }); p.on('request', q => { if (!/^(data|blob|file):/.test(q.url()) && !q.url().startsWith(URL0.replace(/index\.html$/, ''))) out.push(q.url()); });
      await p.goto(URL0); await p.waitForFunction(() => window.__viewer, null, { timeout: 60000 }).catch(() => { throw new Error('起動しない: ' + er.join()); });
      const us = (await p.evaluate(() => __viewer.S.ix.units.map(u => u.slug))).filter(u => !want || want.includes(u)), q = f => p.evaluate(f);
      const cdp = await cx.newCDPSession(p), wait = ms => p.waitForTimeout(ms);
      const touch = async (type, L) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: L.map(([x, y], id) => ({ x, y, id })) });
      const move = async (A, B, n = 8) => { await touch('touchStart', A); for (let i = 1; i <= n; i++) { await touch('touchMove', A.map((a, k) => a.map((v, d) => v + (B[k][d] - v) * i / n))); await wait(16); } await touch('touchEnd', []); await wait(120); };
      for (const u of us) {
        console.log(dev, u); const shot = k => OUT && p.screenshot({ path: `${OUT}/viewer_${dev}${one ? '_single' : ''}_${u}_${k}.png` });
        const open = async v => { await q(`location.hash='#${u}-${v}'`); await p.waitForFunction(([u, v]) => __viewer.S.unit === u && __viewer.S.view === v && __viewer.S.m, [u, v], { timeout: 60000 }); };
        await open('3d'); await p.waitForFunction(u => __viewer.S.ready === u, u, { timeout: 120000 }); await wait(500); await shot('3d');
        const g = await q(() => { const { S, V } = __viewer, b = V.box.clone().makeEmpty(); for (const x of V.items.values()) b.union(x.a.geometry.boundingBox.clone().applyMatrix4(x.M)); return { n: V.items.size, m: S.m.parts.length, d: Math.max(b.min.distanceTo(V.box.min), b.max.distanceTo(V.box.max)) / V.box.getSize(b.min.clone()).length() }; });
        ok(g.n === g.m, `${g.n} 部品をすべて表示`); ok(g.d < .02, '開いた形の大きさが元と合う', g.d);
        const cam = () => q(() => { const { V } = __viewer, a = V.cam.position, t = V.ctl.target; return { a: a.toArray(), t: t.toArray(), d: a.distanceTo(t) }; }), far = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
        const R = await p.locator('#view3d canvas').boundingBox(), cxy = [R.x + R.width / 2, R.y + R.height / 2];
        if (dev === 'phone') {
          let a = await cam(); await move([cxy], [[cxy[0] + 80, cxy[1] + 20]]); let c = await cam(); ok(far(a.a, c.a) > a.d * .1 && Math.abs(c.d / a.d - 1) < .01, '指 1 本で回転'); 
          a = c; await move([[cxy[0] - 30, cxy[1]], [cxy[0] + 30, cxy[1]]], [[cxy[0] - 90, cxy[1]], [cxy[0] + 90, cxy[1]]]); c = await cam(); ok(c.d < a.d * .7, '2 本の指を広げて拡大', c.d / a.d);
          a = c; await move([[cxy[0] - 40, cxy[1]], [cxy[0] + 40, cxy[1]]], [[cxy[0] - 40, cxy[1] + 60], [cxy[0] + 40, cxy[1] + 60]]); c = await cam(); ok(far(a.t, c.t) > a.d * .02, '2 本の指で移動');
          ok(await q(() => visualViewport.scale === 1 && scrollY === 0), 'ページ自体は動かない'); await q(() => { __viewer.V.fit('iso'); }); await wait(300);
        }
        const hit = await q(() => { const { V } = __viewer, r = V.r.domElement.getBoundingClientRect(); for (let k = 0; k < 60; k++) { const x = r.left + r.width * (.3 + .4 * ((k * 7) % 11) / 10), y = r.top + r.height * (.35 + .3 * (k % 7) / 6); if (document.elementFromPoint(x, y) === V.r.domElement && V.pick({ clientX: x, clientY: y })) return [x, y]; } });
        ok(hit, '部品の見える位置がある'); dev === 'pc' ? await p.mouse.click(...hit) : await p.touchscreen.tap(...hit); await wait(400); const sel = await q(() => __viewer.S.sel); ok(sel, '3D を押して部品を選択', sel);
        ok((await p.textContent('#info')).includes('出所'), '寸法と出所が出る'); await shot('sel');
        await p.click('#bar button:has-text("断面")'); await wait(300); ok(await q(() => !!__viewer.V.clip), '断面'); await shot('cut'); await p.click('#bar button:has-text("断面")'); await p.click('#bar button:has-text("分解")'); await wait(300); await shot('explode'); await p.click('#bar button:has-text("分解")');
        // 図面: 全部品が開くこと
        await open('draw'); await p.waitForSelector('#sheet svg', { timeout: 30000 }); await wait(400); await shot('draw_unit');
        const D = await q(() => ({ parts: __viewer.S.m.parts.map(x => x.i), have: __viewer.S.dw.files.flatMap(f => f.ids), err: __viewer.S.dw.err, whole: Object.keys(__viewer.S.dw.whole) })); ok(D.whole.length === 2 && !D.err.length && D.parts.every(i => D.have.includes(i)), `全体図・配管計装図と部品図 ${D.have.length} 枚`, D.err);
        const vb = () => q(() => document.querySelector('#sheet svg').getAttribute('viewBox').split(' ').map(Number));
        if (dev === 'phone') { const r = await p.locator('#sheet').boundingBox(), m = [r.x + r.width / 2, r.y + r.height / 2]; let a = await vb(); await move([[m[0] - 30, m[1]], [m[0] + 30, m[1]]], [[m[0] - 90, m[1]], [m[0] + 90, m[1]]]); let c = await vb(); ok(c[2] < a[2] * .5, '図面を 2 本の指で拡大', c[2] / a[2]); a = c; await move([m], [[m[0] + 60, m[1] + 30]]); c = await vb(); ok(c[0] < a[0] && Math.abs(c[2] - a[2]) < 1e-6, '図面を指 1 本で移動'); await shot('draw_zoom'); }
        else { const a = await vb(); await p.mouse.move(700, 400); await p.mouse.wheel(0, -400); await wait(200); ok((await vb())[2] < a[2], '図面をホイールで拡大'); }
        await p.evaluate(i => document.querySelector(`#rows [data-i="${CSS.escape(i)}"]`).click(), sel); await p.waitForFunction(() => document.querySelector('#cap b')?.textContent && document.querySelector('#sheet svg')?.textContent.includes('FRONT VIEW'), null, { timeout: 30000 }); await wait(300); await shot('draw_part');
        // 計算
        for (const v of ['perf', 'opt']) {
          await open(v); await p.waitForSelector('#page h2'); await wait(300); const t = await p.textContent('#page'); ok(!/未計算|undefined|NaN/.test(t), v === 'perf' ? '性能' : '最適化', t.slice(0, 80)); await shot(v);
          if (dev === 'phone') { const r = await p.locator('#page').boundingBox(); await move([[200, r.y + r.height - 60]], [[200, r.y + 60]], 12); await wait(300); ok(await q(() => document.getElementById('page').scrollTop > 100), '指で上下に送れる'); await shot(v + '2'); }
        }
        if (dev === 'phone') ok(await q(() => [...document.querySelectorAll('#page .stack td:not(:first-child)')].every(e => e.children.length < 2)), '縦に積んだ表で、値と単位が離れない');
        await open('fem'); await p.waitForFunction(() => __viewer.V.femRoot.visible && !document.getElementById('legend').hidden, null, { timeout: 60000 }); await wait(600); const t = await p.textContent('#info'); ok(/最大応力/.test(t) && !/undefined|NaN/.test(t), '応力'); await shot('fem');
        const f = await q(() => __viewer.S.calc.fems[0].s); ok((f.fatigue < 1.3) === t.includes('疲労安全率') && f.warn.every(w => t.includes(w)), '応力の注意を省かない', f.fatigue);
        const L = await q(() => __viewer.S.calc.fems.map(x => x.name)); if (L.length > 1) { await p.selectOption('#fempart', '1'); await p.waitForFunction(n => document.querySelector('#info h2')?.textContent.startsWith(n) && !document.getElementById('legend').hidden, L[1], { timeout: 30000 }); await wait(500); ok(await q(() => __viewer.S.fdk.endsWith(__viewer.S.calc.fems[1].f)), '応力の部品を選べる', L); await shot('fem2'); }
        for (const [v, t] of [['lay', '適合'], ['test', '模擬運転']]) { await open(v); await p.waitForFunction(t => document.querySelector('#page h2')?.textContent.includes(t), t, { timeout: 30000 }); await wait(300); const x = await p.textContent('#page'); ok(!/未計算|undefined|NaN|null/.test(x), v === 'lay' ? '配置の検証' : '模擬運転', x.slice(0, 80)); await shot(v); }
        { const n = await p.locator('#page .seg button').count(); for (let i = 0; i < n; i++) { await p.click(`#page .seg button >> nth=${i}`); ok(!/undefined|NaN/.test(await p.textContent('#page')), '試験を選べる', i + 1); } }
        for (const v of VIEWS) { await open(v); const w = await q(() => [document.documentElement.scrollWidth, innerWidth]); ok(w[0] <= w[1], `${v}: 横にはみ出さない`, w); }
        if (dev === 'phone') { await open('3d'); const s = await q(() => [...document.querySelectorAll('button')].filter(e => e.offsetWidth).map(e => [e.textContent, e.offsetHeight]).filter(x => x[1] < 40)); ok(!s.length, 'ボタンが指で押せる高さ', s); }
      }
      ok(!er.length, 'エラーなし', er); ok(!out.length, '外への通信なし', out); await cx.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); srv?.close(); }
})().catch(e => { console.error(e); process.exit(1); });
