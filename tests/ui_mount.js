// 写真からの弁・計器の取付位置と、レンズのゆがみの表示の、画面の通し試験（Playwright）。先にサーバーを起動し、ゆがみを付けた合成写真を作っておく:
//   python tests/unit_photos.py /tmp/up screw --lens
//   node tests/ui_mount.js http://127.0.0.1:8765 /tmp/up [画像の保存先]
// 対応点は API で入れ、向き合わせ → 配管に圧力計 → 弁（配管を切る）→ 元に戻す、を画面で行う
const { chromium } = require('playwright'), fs = require('fs');
const B = process.argv[2] || 'http://127.0.0.1:8765', D = process.argv[3], OUT = process.argv[4], K = [-.10, .03];   // K: unit_photos.WIDE と同じ
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m, x === undefined ? '' : JSON.stringify(x)); };
const sub = (a, b) => a.map((x, i) => x - b[i]), len = a => Math.hypot(...a);
/* 真のカメラで、ゆがんだ写真の画素へ写す */
function px(c, X) { const a = len(c.rvec), k = c.rvec.map(x => x / a), s = Math.sin(a), q = 1 - Math.cos(a), kx = [k[1] * X[2] - k[2] * X[1], k[2] * X[0] - k[0] * X[2], k[0] * X[1] - k[1] * X[0]], d = k[0] * X[0] + k[1] * X[1] + k[2] * X[2], P = X.map((x, i) => x * (1 - q) + kx[i] * s + k[i] * d * q + c.tvec[i]), u = P[0] / P[2], v = P[1] / P[2], r = u * u + v * v, m = 1 + K[0] * r + K[1] * r * r; return [c.f * u * m + 1500, c.f * v * m + 1125]; }
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const u = 'screw', J = JSON.parse(fs.readFileSync(`${D}/${u}.json`)), p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [], skip = [];
    p.on('pageerror', e => er.push(e.message)); p.on('response', async r => { if (r.status() < 400) return; const t = await r.text().catch(() => ''); /\/mounts\/\w+\/solve$/.test(r.url()) && r.status() === 400 ? skip.push(JSON.parse(t).error) : er.push(`${r.status()} ${r.url()} ${t.slice(0, 120)}`); }); p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) er.push(m.text()); });   // 位置が決まらない区間は、理由を出して断る（skip）
    const post = async (q, b) => (await fetch(B + '/api' + q, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) })).json(), id = (await post('/projects', { name: '取付位置の画面試験', unit: 'unit_' + u })).id, prj = async () => (await fetch(`${B}/api/p/${id}`)).json();
    const shot = async n => OUT && p.screenshot({ path: `${OUT}/mount_${n}.png` }), until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 5; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(200); } await shot('fail'); throw new Error('時間切れ: ' + m); };
    const F = new FormData(); F.append('iid', '@unit'); for (const k of [1, 2]) F.append('files', new Blob([fs.readFileSync(`${D}/${u}_${k}.jpg`)]), `${k}.jpg`); const s = await (await fetch(`${B}/api/p/${id}/photos`, { method: 'POST', body: F })).json();
    for (const k of [0, 1]) await post(`/p/${id}/photo/${s.photos[k].id}`, { points: J.views[k].P.map((q, i) => ({ p3: q, p2: J.views[k].uv[i] })), ...(k ? { solve: true } : {}) });
    await p.goto(`${B}/?dev#${id}/rev/${J.iid}`); await p.click('.tabs button:text-is("配管の経路")'); await p.waitForSelector('.th >> nth=1'); await p.click('.th >> nth=0'); await p.waitForFunction(() => window.__V && window.__V.items.size > 50 && document.querySelector('.vl')?.hidden && window.__P?.img, null, { timeout: 110000 });
    await p.click('.panel button:has-text("向きを合わせる")'); const o = await until(async () => (await prj()).photos[0].pose, '向き合わせ'); ok(o.k && o.k[0] > .03, 'レンズのゆがみを補正した（隅での割合）', +o.k[0].toFixed(3));
    await until(() => p.evaluate(() => !document.querySelector('.panel .spin')), '今の 3D を写真に重ねる'); await until(() => p.locator('.panel >> text=/画面の隅で/').count(), 'ゆがみの補正量が出る'); await shot('1_lens');
    // まっすぐな配管で、写真の内側に長く写る区間
    const c = J.views[0].cam, P0 = await prj(), L = P0.parts.filter(q => q.type === 'line' && q.iid !== J.iid).flatMap(q => P0.V[q.iid].path.slice(1).map((e, i) => ({ i: q.iid, a: P0.V[q.iid].path[i], b: e, dn: P0.V[q.iid].dn }))).filter(q => len(sub(q.b, q.a)) > 240).sort((x, y) => len(sub(px(c, y.b), px(c, y.a))) - len(sub(px(c, x.b), px(c, x.a))));
    const at = q => p.evaluate(q => { const v = window.__P, r = v.el.getBoundingClientRect(); return [r.left + q[0] * v.z + v.x, r.top + q[1] * v.z + v.y]; }, q), clickP = async q => { await p.evaluate(() => window.__P.fit()); await p.waitForTimeout(80); let a = await at(q); await p.mouse.move(...a); for (let i = 0; i < 3; i++) await p.mouse.wheel(0, -350); await p.waitForTimeout(80); await p.mouse.click(...await at(q)); };
    let n = 0; for (const [t, nm] of [['gauge', '圧力計'], ['valve', '弁']]) {
      let hit = null; for (const g of L) { const X = g.a.map((x, i) => x + (g.b[i] - x) * .5), up = Math.abs(g.b[2] - g.a[2]) < 1 && t === 'gauge' ? [X[0], X[1], X[2] + .5 * g.dn * 1.12] : X;
        await p.selectOption('[data-k=mtkind]', t); await p.click('.panel button:has-text("取付位置を作る")'); await until(async () => (await prj()).mounts.length === n + 1, `${nm}の取付位置の登録`); n++; await p.waitForTimeout(400); await clickP(px(c, up)); await until(async () => { const m = (await prj()).mounts.at(-1); return m.res || await p.locator('.toast').count(); }, '指すと計算される'); await p.waitForTimeout(600); const m = (await prj()).mounts.at(-1); if (m.res && m.res.on === g.i) { hit = { m, up }; break; } console.log('    隠れているか、別の部品に当たった区間を飛ばす', g.i); await p.keyboard.press('Escape'); }
      ok(hit, nm + 'を配管の上に置ける区間がある'); ok(len(sub(hit.m.res.c, hit.up)) < 30, nm + 'の位置のずれ mm', +len(sub(hit.m.res.c, hit.up)).toFixed(1)); await p.keyboard.press('Escape'); await p.evaluate(() => { window.__P.fit(); document.querySelector('[data-card=mount]').scrollIntoView(); }); await p.waitForTimeout(500); await shot(`2_${t}`);
      const s0 = await prj(); await p.click('.panel button:text-is("この位置に置く")'); const s1 = await until(async () => { const s = await prj(); return s.parts.length > s0.parts.length && s; }, nm + 'を置く'); ok(s1.parts.length - s0.parts.length === (t === 'valve' ? 2 : 1), t === 'valve' ? '弁と、切った先の配管が増える' : '圧力計が増える'); await p.waitForTimeout(2500); await shot(`3_${t}_placed`);
    }
    await p.click('.panel button:text-is("モデルで見る")'); await p.waitForTimeout(1500); ok(await p.locator('text=位置の根拠').count(), '「モデル」に位置の根拠が出る'); await shot('4_model');
    ok(!er.length, 'エラーなし', er); console.log('  位置を求められないと断った区間:', skip); console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
