// 配置検討の画面の通し試験（Playwright）。先にサーバーを起動しておく（tests/ui_smoke.js と同じ）:
//   node tests/ui_layout.js [http://127.0.0.1:8765] [画像の保存先]
// 3D でつかんで動かす → 数値入力 → 経路の変更 → 支持 → 検証 → 模擬運転 → 保存 → 採用 → 図面 → 元に戻す
const { chromium } = require('playwright');
const B = process.argv[2] || 'http://127.0.0.1:8765', OUT = process.argv[3];
const ok = (c, m, x) => { if (!c) throw new Error(m + (x === undefined ? '' : ': ' + JSON.stringify(x))); console.log('  ok', m); };
const KEY = { screw: ['cooler', 'l_o1'], recip: ['cooler', 'l_s2'], turbo: ['cooler', 'l_d1'] };
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    for (const u of (process.env.UNITS || 'screw').split(',')) {
      console.log(u); const [mc, ln] = KEY[u], p = await b.newPage({ viewport: { width: 1366, height: 800 } }), er = [];
      p.on('pageerror', e => er.push(e.message)); p.on('console', m => { if (m.type() === 'error') er.push(m.text()); });
      const id = (await (await fetch(B + '/api/projects', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ name: '配置の画面試験', unit: 'unit_' + u }) })).json()).id;
      const lay = async () => (await fetch(`${B}/api/p/${id}/layout`)).json(), prj = async () => (await fetch(`${B}/api/p/${id}`)).json();
      const until = async (f, m, sec = 60) => { for (let i = 0; i < sec * 4; i++) { const r = await f(); if (r) { console.log('  ok', m); return r; } await p.waitForTimeout(250); } throw new Error('時間切れ: ' + m); };
      const shot = async n => OUT && p.screenshot({ path: `${OUT}/lay_${u}_${n}.png` });
      const view = async () => { await p.click('.vt button:has-text("平面")'); await p.waitForTimeout(500); };
      const px = q => p.evaluate(q => { const v = window.__V, c = v.cam.position.clone().set(...q).project(v.cam), r = v.r.domElement.getBoundingClientRect(); return [r.left + (c.x + 1) / 2 * r.width, r.top + (1 - c.y) / 2 * r.height]; }, q);
      const find = (iid) => p.evaluate(i => { const v = window.__V, r = v.r.domElement.getBoundingClientRect(); for (let y = 60; y < r.height - 20; y += 6) for (let x = 20; x < r.width - 20; x += 6) { const h = v.cast({ clientX: r.left + x, clientY: r.top + y }); if (h?.object.userData.iid === i) return [r.left + x, r.top + y]; } return null; }, iid);
      await p.goto(`${B}/?dev#${id}/layout`); await p.waitForSelector('[data-tab=move]', { timeout: 60000 }); await p.waitForFunction(() => window.__V && window.__V.items.size > 50 && document.querySelector('.vl')?.hidden, null, { timeout: 120000 }); await p.waitForTimeout(1500);
      // つかんで動かす
      await view(); let a = await find(mc); ok(a, '機器が画面に見える'); await shot('1_start');
      await p.mouse.move(a[0], a[1]); await p.mouse.down(); await p.mouse.move(a[0] + 12, a[1]); await p.mouse.move(a[0] + 24, a[1], { steps: 4 }); await shot('2_drag'); await p.mouse.up();
      const m1 = await until(async () => (await lay()).lay.mv[mc], '3D でつかんで動かせる'); ok(m1[0] >= 10 && m1[0] % 10 === 0 && !m1[2], '右へ、10 mm 刻みで動いた', m1);
      ok(!Object.keys((await prj()).layout).length, '採用するまで設計は変わらない');
      // 数値入力と、誤った入力
      await p.waitForTimeout(600); await p.fill(`[data-k="lay.${mc}.0"]`, 'abc'); await p.press(`[data-k="lay.${mc}.0"]`, 'Enter'); await until(() => p.locator('.toast.ng').count(), '数値でない入力を知らせる');
      await p.fill(`[data-k="lay.${mc}.0"]`, '100'); await p.press(`[data-k="lay.${mc}.0"]`, 'Enter'); await until(async () => (await lay()).lay.mv[mc][0] === 100, '数値で動かせる'); await p.waitForTimeout(800);
      const M = await p.evaluate(i => window.__V.items.get(i).g.matrix.elements[12], mc), S0 = (await prj()).parts.find(q => q.iid === mc).matrix[12]; ok(Math.abs(M - S0 - 100) < 1, '3D の表示も 100 mm 動く', M - S0);
      // 別の経路と支持
      await p.selectOption('[data-k=layline]', ln); await p.click('text=別の経路を探す'); await p.waitForSelector('button:has-text("使う")', { timeout: 30000 }); await shot('3_route'); await p.click('button:has-text("使う") >> nth=-1'); await until(async () => (await lay()).lay.fx[ln], '別の経路を使える');
      await p.waitForTimeout(600); await p.click('.panel button:text-is("追加")'); await until(async () => (await lay()).lay.sp.length === 1, '支持を足せる'); await p.waitForTimeout(800);
      // 配管の途中の区間をつかむ
      const L = (await lay()), path = L.view.V[ln].path; let done = false; for (const d of ['平面', '正面', '右側面']) { if (done) break; await p.click(`.vt button:has-text("${d}")`); await p.waitForTimeout(500); for (let k = 1; k < path.length - 2 && !done; k++) for (const t of [.5, .35, .65]) { const c = path[k].map((x, j) => x + (path[k + 1][j] - x) * t), q = await px(c), h = await p.evaluate(q => window.__V.cast({ clientX: q[0], clientY: q[1] })?.object.userData.iid, q); if (h !== ln) continue; for (const [dx, dy] of [[0, 14], [14, 0]]) { const was = JSON.stringify((await lay()).lay.fx[ln]); await p.mouse.move(...q); await p.mouse.down(); await p.mouse.move(q[0] + dx / 2, q[1] + dy / 2); await p.mouse.move(q[0] + dx, q[1] + dy, { steps: 3 }); await p.mouse.up(); await p.waitForTimeout(1500); if (JSON.stringify((await lay()).lay.fx[ln]) !== was) { done = true; break; } } if (done) break; } }
      ok(done, '配管の区間をつかんで動かせる');
      // 検証
      await p.click('[data-tab=check]'); await p.click('button:has-text("この案を検証")'); await until(async () => { const c = (await lay()).check; return c && !c.stale; }, '検証', 120); await p.waitForSelector('[data-item]:visible'); await p.waitForTimeout(700); await p.click('.vt button:has-text("立体")'); await p.waitForTimeout(500); await shot('4_check'); await p.click('[data-item]:visible button.link >> nth=0'); await p.waitForTimeout(500); await shot('5_focus');
      // 模擬運転
      await p.click('[data-tab=test]'); await p.click('button:has-text("選んだ試験を行う")'); await until(async () => { const c = (await lay()).test; return c && !c.stale && c.tests.length === 6; }, '模擬運転 6 種', 150); await p.waitForSelector('[data-t=slam]'); await p.click('[data-t=slam]'); await p.waitForTimeout(400); await shot('6_test'); ok(await p.locator('.ch svg').count() >= 5, 'グラフの表示'); await p.evaluate(() => document.querySelector('.ch').scrollIntoView()); await shot('7_chart');
      // 保存・採用・図面・元に戻す
      await p.evaluate(() => { document.querySelector('.panel').scrollTop = 0; }); await p.click('text=案を保存…'); await p.click('dialog button[type=submit]'); await until(async () => (await lay()).saved.length === 1, '案の保存'); await p.click('[data-tab=search]'); await p.waitForTimeout(300); await shot('8_saved');
      // 良い配置を探す（1〜3 分かかるので、SEARCH=1 の時だけ）
      if (process.env.SEARCH) { await p.click('.panel button:text-is("探す")'); await until(async () => { const c = (await lay()).search; return c && c.items.length >= 2; }, '配置案の探索', 300); await p.waitForSelector('[data-plan="候補 1"]'); await p.waitForTimeout(500); await shot('9_search'); await p.click('[data-plan="候補 1"] button:has-text("3D で見る")'); await p.waitForTimeout(3000); await shot('10_plan'); }
      const s0 = await (await fetch(`${B}/api/p/${id}/sheet/unit.svg`)).text(); await p.click('button:has-text("この案を採用")'); await p.waitForTimeout(400); if (await p.locator('dialog[open]').count()) await p.click('dialog button[type=submit]'); await until(async () => (await prj()).layout.mv?.[mc], '採用'); ok(await (await fetch(`${B}/api/p/${id}/sheet/unit.svg`)).text() !== s0, '全体図に反映');
      await p.waitForTimeout(800); for (const s of ['model', 'perf', 'draw', 'layout']) { await p.click(`.steps [data-s=${s}]`); await p.waitForTimeout(1500); } await p.click('text=↶ 元に戻す'); await until(async () => !(await prj()).layout.mv, '元に戻す');
      ok(!er.filter(e => !/400/.test(e)).length, 'コンソールのエラーなし', er); await p.close();
    }
    console.log('すべて合格');
  } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
