// 追加した機器を配置検討で動かす画面の通し試験（Playwright）。先にサーバーを起動しておく（tests/ui_smoke.js と同じ）:
//   node tests/ui_added.js [http://127.0.0.1:8765] [画像の保存先]
// 横置き容器と配管を追加 → 3D でつかんで動かす → 配管が付いて来る → 経路と支持 → 検証 → 保存 → 採用 → モデルと図面 → 元に戻す
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
const js = { method: 'POST', headers: { 'content-type': 'application/json' } }, post = async (u, b) => (await fetch(B + u, { ...js, body: JSON.stringify(b) })).json();
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [];
    p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
    const id = (await post('/api/projects', { name: '追加機器の配置', unit: 'unit_screw' })).id, add = async (type, name, values, q) => (await post(`/api/p/${id}/parts`, { op: 'add', type, name, values, place: { p: q, z: [0, 0, 1], rot: 0 } })).parts.at(-1).iid;
    const x1 = await add('hvessel', '受槽', {}, [-1400, -1700, 0]), x2 = await add('line', '送り管', { dn: 80, e1: '20K', e2: '20K', path: [[205.8, -95.1, 1972.5], [-2000, -95.1, 1972.5], [-2000, -1700, 1972.5], [-2000, -1700, 1049]] }, [0, 0, 0]), x3 = await add('valve', '出口弁', { dn: 80, cls: '20K' }, [-1100, -1700, 1049]);
    const lay = async () => (await fetch(`${B}/api/p/${id}/layout`)).json(), prj = async () => (await fetch(`${B}/api/p/${id}`)).json(), shot = async n => OUT && p.screenshot({ path: `${OUT}/added_${n}.png` });
    const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
    const find = iid => p.evaluate(i => { const v = window.__V, r = v.r.domElement.getBoundingClientRect(); for (let y = 60; y < r.height - 20; y += 5) for (let x = 20; x < r.width - 20; x += 5) { const h = v.cast({ clientX: r.left + x, clientY: r.top + y }); if (h?.object.userData.iid === i) return [r.left + x + 2, r.top + y + 2]; } return null; }, iid);
    const mat = i => p.evaluate(i => window.__V.items.get(i).g.matrix.elements.slice(12, 15), i);
    await p.goto(`${B}/?dev#${id}/layout`); await p.waitForSelector('[data-added]', { timeout: 120000 }); await p.waitForFunction(() => window.__V && window.__V.items.size > 50 && document.querySelector('.vl')?.hidden, null, { timeout: 120000 }); await p.waitForTimeout(1500);
    await p.click('.vt button:has-text("平面")'); await p.waitForTimeout(600); const M0 = await mat(x1), V0 = await mat(x3); await shot('1');
    // つかんで動かす: 弁も一緒に動いて見える
    const a = await find(x1); ok(a, '追加した容器が画面に見える'); await p.mouse.move(...a); await p.mouse.down(); await p.mouse.move(a[0], a[1] + 12); await p.mouse.move(a[0], a[1] + 30, { steps: 4 });
    const M1 = await mat(x1), V1 = await mat(x3); ok(M1[1] < M0[1] - 20 && Math.abs(V1[1] - V0[1] - (M1[1] - M0[1])) < 1, '動かしている間、つながった弁も一緒に動く', [M0, M1, V0, V1]); await shot('2_drag'); await p.mouse.up();
    const m = await until(async () => (await lay()).lay.mv[x1], '追加した機器を 3D でつかんで動かせる'); ok(m[1] < 0 && m[1] % 10 === 0 && !m[2], '10 mm 刻みで動いた', m);
    let g = await lay(); ok(g.view.V[x2].path.at(-1)[1] === -1700 + m[1] && Math.abs(g.view.V[x2].path[0][0] - 205.8) < .1, 'つながった配管の端が付いて来る', g.view.V[x2].path); ok(!Object.keys((await prj()).layout).length && (await prj()).V[x2].path.at(-1)[1] === -1700, '採用するまで設計は変わらない');
    // 数値
    await p.waitForTimeout(600); await p.fill(`[data-k="lay.${x1}.0"]`, '-150'); await p.press(`[data-k="lay.${x1}.0"]`, 'Enter'); await until(async () => (await lay()).lay.mv[x1]?.[0] === -150, '数値で動かせる'); await p.waitForTimeout(900); await shot('3_moved');
    // 経路と支持
    await p.selectOption('[data-k=layline]', x2); await p.click('text=別の経路を探す'); await p.waitForSelector('button:has-text("使う")', { timeout: 30000 }); await p.click('button:has-text("使う") >> nth=-1'); await until(async () => (await lay()).lay.fx[x2], '追加した配管も別の経路を使える'); await p.waitForTimeout(700);
    await p.click('button:has-text("自動の経路に戻す")'); await until(async () => !(await lay()).lay.fx[x2], '自動の経路に戻せる'); await p.waitForTimeout(700);
    await p.locator('.panel input[type=range]').evaluate(e => { e.value = 40; e.dispatchEvent(new Event('input', { bubbles: true })); }); await p.click('.panel button:text-is("追加")'); await until(async () => (await lay()).lay.sp.length === 1, '追加した配管に支持を足せる'); await p.waitForTimeout(900);
    // 検証・保存・採用
    await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")'); g = await until(async () => { const c = await lay(); return c.check && !c.check.stale && c; }, '検証', 150); ok(g.check.changed.includes(x1) && !g.check.items.some(q => q.group === '干渉・すきま' && q.state === 'na'), '追加した機器の重なりを調べている'); await p.waitForTimeout(700); await p.click('.vt button:has-text("立体")'); await p.waitForTimeout(500); await shot('4_check');
    await p.click('[data-tab=search]'); await p.waitForTimeout(300); ok((await p.textContent('.panel')).includes('受槽'), '探索で動かす機器に選べる'); await shot('5_search'); await p.click('text=案を保存…'); await p.click('dialog button[type=submit]'); await until(async () => (await lay()).saved.length === 1, '案の保存');
    const s0 = await (await fetch(`${B}/api/p/${id}/sheet/unit.svg`)).text(), at = g.view.parts.find(q => q.iid === x1).matrix.slice(12, 15); await p.click('button:has-text("この案を採用")'); await p.waitForTimeout(400); if (await p.locator('dialog[open]').count()) await p.click('dialog button[type=submit]');
    const q = await until(async () => { const q = await prj(); return q.parts.find(x => x.iid === x1).matrix[12] === at[0] && q; }, '採用すると、部品の位置に書き込まれる'); ok(JSON.stringify(q.V[x2].path) === JSON.stringify(g.view.V[x2].path), '配管の経路も書き込まれる'); ok(await (await fetch(`${B}/api/p/${id}/sheet/unit.svg`)).text() !== s0, '全体図に反映');
    g = await lay(); ok(!Object.keys(g.lay.mv).length && !g.check.stale, '採用の後も検証の結果は有効で、移動量は 0 に戻る');
    // 開き直しても同じ場所
    await p.waitForTimeout(800); await p.click('.panel button:text-is("開く")'); await p.waitForTimeout(2500); g = await lay(); ok(Math.abs(g.view.parts.find(q => q.iid === x1).matrix[12] - at[0]) < .1, '保存した案を開いても、二重に動かない', g.lay.mv);
    for (const s of ['model', 'draw', 'layout']) { await p.click(`.steps [data-s=${s}]`); await p.waitForTimeout(1500); } await p.click('text=↶ 元に戻す'); await until(async () => (await prj()).parts.find(x => x.iid === x1).matrix[12] === -1400, '元に戻す'); await p.waitForTimeout(1500); await shot('6_undo');
    ok(!er.filter(e => !/400/.test(e)).length, 'コンソールのエラーなし', er); await p.close(); console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
