// テスト版（アーティファクト用）の試験。先に node tools/build_standalone.js --trial
//   枠の中では、触る前の自動フォーカスをブラウザが断る（通知だけで、動きには影響しない）ので、その通知は数えない
//   アーティファクトと同じように、別の置き場所の枠（sandbox）の中で開いて、入口から現場まで触る
import { createServer } from 'node:http'; import { readFileSync } from 'node:fs';
import { launch, phone, ok, sum } from './kit.mjs';
const D = process.argv[2], H = readFileSync('dist/trial/index.html'), csp = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; worker-src blob:; connect-src 'self'";
const sv = createServer((q, s) => { if (q.url.startsWith('/in')) { s.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': csp }); s.end(H); } else { s.writeHead(200, { 'Content-Type': 'text/html' }); s.end(`<!DOCTYPE html><meta name="viewport" content="width=device-width"><body style="margin:0"><iframe sandbox="allow-scripts allow-same-origin allow-forms" src="http://localhost:${sv.address().port}/in" style="border:0;width:100vw;height:100vh;display:block"></iframe>`); } });
await new Promise(r => sv.listen(0, r)); const b = await launch(), err = [];
for (const [name, opt] of [['スマホ', phone()], ['PC', { viewport: { width: 1280, height: 760 } }]]) try {
  const c = await b.newContext(opt), p = await c.newPage(); p.setDefaultTimeout(9000); p.on('pageerror', e => err.push(e.message)); p.on('console', m => { if (m.type() === 'error' && !/favicon|focus-without-user-activation/.test(m.text() + m.location().url)) err.push(m.text()); });
  const U = `http://127.0.0.1:${sv.address().port}/`, open = async () => { await p.goto(U); return p.frames()[1]; }, shot = async t => { if (D) { await p.waitForTimeout(400); await p.screenshot({ path: `${D}/tr-${name}-${t}.png` }); } };
  let f = await open(); const to = h => f.evaluate(h => { location.hash = h; }, '#/' + h);
  await f.waitForSelector('[data-a=demo]'); await shot('入口'); ok(!await f.locator('input').count() && /テスト版/.test(await f.textContent('.gate')), `${name}: 入口に、番号・パスワードの欄がない`);
  await f.click('[data-a=demo]'); await f.waitForSelector('.home'); await shot('ホーム'); ok(true, `${name}: ボタン 1 つで始まる`);
  await f.click('.hero'); await f.waitForSelector('.opt'); await f.click('.opt'); await f.waitForSelector('#fb'); ok(true, `${name}: 4 択に答えられる`);
  await to('settings'); await f.waitForSelector('.modes'); ok(!await f.locator('input[type=password]').count(), `${name}: 設定にもパスワード欄がない`); await f.click('.modes [data-v="3"]'); await f.waitForSelector('.modes [data-v="3"][aria-pressed=true]'); await shot('設定');
  await to(''); await f.waitForSelector('[data-a=open]'); await f.click('[data-a=open]'); await to('site'); await f.waitForSelector('[data-id=ins-unit]'); ok(true, `${name}: 隠しステージを開ける`);
  await f.click('[data-id=ins-flange]'); await f.click('.sheet [data-a=start]'); await f.waitForSelector('.dock button'); await f.click('.dock [data-k=three]'); await f.click('[data-a=look]'); await f.waitForSelector('.v3d canvas'); await p.waitForTimeout(700); await shot('3D'); ok(true, `${name}: 現場で 3D が出る`);
  f = await open(); await f.waitForSelector('.home .hero'); ok(/続き/.test(await f.textContent('.today')), `${name}: 開き直すと、続きから始まる`);
  await to('settings'); await f.waitForSelector('[data-a=out]'); await f.click('[data-a=out]'); await f.waitForSelector('[data-a=demo]'); ok(true, `${name}: 入口に戻れる`); await c.close();
} catch (e) { ok(false, `${name}: ${e.message.split('\n')[0]}`); }
ok(!err.length, `画面のエラーなし ${err.slice(0, 3)}`); sum(); await b.close(); sv.closeAllConnections(); sv.close();
