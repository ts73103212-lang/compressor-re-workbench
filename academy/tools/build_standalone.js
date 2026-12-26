// 個人版（通信なし）を作る: node tools/build_standalone.js [--code=入館パスワード] [--out=出力先のフォルダ]
//   dist/KOBELCO-QUALITY-ACADEMY.html … 1 ファイル。PC のブラウザで開くだけで動く
//   dist/app/ … スマホ用。https の置き場所に置き、一度開いてホーム画面に追加すると、以後は通信なしで動く
//   --trial … 操作を確かめるためのテスト版だけを作る（dist/trial/index.html）。会社名と、番号・パスワードの欄を出さない
// 画面・教材・3D・絵・採点のすべてを HTML の中に入れる。esbuild は npx で固定版を使い、アプリ本体の依存には加えない
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';
import { DEMO_CODE } from '../core/demo.js';

const arg = k => process.argv.find(a => a.startsWith(`--${k}=`))?.slice(k.length + 3), R = fileURLToPath(new URL('..', import.meta.url)), OUT = resolve(arg('out') || join(R, 'dist')), code = arg('code') || DEMO_CODE, TRIAL = process.argv.includes('--trial');
const T = mkdtempSync(join(R, '.build-')), P = f => JSON.stringify(join(R, f)), rd = f => readFileSync(join(R, f)), win = process.platform === 'win32';
try {
  const ls = d => readdirSync(join(R, 'content', d)).filter(f => f.endsWith('.js')).sort().map(f => `content/${d}/${f}`); let n = 0, imp = '', use = '';
  for (const [k, flat] of [['lessons', 1], ['questions', 1], ['terms', 1], ['cases', 0]]) { const v = ls(k).map(f => { const x = `m${n++}`; imp += `import ${x} from ${P(f)};\n`; return x; }); use += `${k}: [${v}]${flat ? '.flat()' : ''}, `; }
  writeFileSync(join(T, 'content.js'), `${imp}import subjects from ${P('content/subjects.js')};\nimport traps from ${P('content/traps.js')};\nimport { makeContent } from ${P('core/content.js')};\nexport default makeContent({ subjects, traps, ${use} });\n`);
  // 入館パスワードは、そのままの文字では入れない（中身を見れば破れる簡単な鍵。読まれて困る情報はこの教材に入れない）
  const src = rd('tools/standalone_local.js').toString(), mix = Function(`return ${/export const mix = (.*);\n/.exec(src)[1]}`)();
  writeFileSync(join(T, 'options.js'), `export default ${JSON.stringify({ entryHash: mix('entry|' + code.normalize('NFKC').trim()), entryHint: arg('code') || TRIAL ? '' : code })};\n`);
  writeFileSync(join(T, 'entry.js'), `import ${P('tools/standalone_local.js')};\nimport ${P('web/js/main.js')};\n`);
  execFileSync(win ? 'npx.cmd' : 'npx', ['--yes', 'esbuild@0.28.2', join(T, 'entry.js'), '--bundle', '--format=iife', '--minify', '--charset=utf8', '--target=es2022', '--legal-comments=inline', ...(TRIAL ? ['--define:globalThis.KQA_TRIAL=true'] : []), `--alias:virtual:content=${join(T, 'content.js')}`, `--alias:virtual:options=${join(T, 'options.js')}`, `--outfile=${join(T, 'o.js')}`], { stdio: ['ignore', 'ignore', 'inherit'], shell: win });
  const pack = (d, ext, f) => Object.fromEntries(readdirSync(join(R, d)).filter(x => x.endsWith(ext)).map(x => [x.slice(0, -ext.length), f(rd(`${d}/${x}`))]));
  const img = b => `data:image/webp;base64,${b.toString('base64')}`, data = { KQA_MODELS: pack('web/models', '.bin', b => gzipSync(b, { level: 9 }).toString('base64')), KQA_IMG: { ...pack('web/img', '.webp', img), ...(TRIAL ? pack('web/img/plain', '.webp', img) : {}) } };
  const safe = s => s.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--'), js = safe(readFileSync(join(T, 'o.js'), 'utf8')), css = rd('web/app.css').toString(), ico = `data:image/svg+xml;base64,${rd('web/icon.svg').toString('base64')}`, lic = rd('web/vendor/THREE_LICENSE').toString().replace(/--/g, '- -');
  const make = app => {
    let h = rd('web/index.html').toString().replace(/<link rel="stylesheet"[^>]*>/, () => `<style>${css}</style>`).replace(/<script type="module"[^>]*><\/script>/, () => `<!-- three.js\n${lic}-->\n<script>Object.assign(globalThis,${JSON.stringify(data)})</script>\n<script>${js}</script>${app ? "\n<script>navigator.serviceWorker?.register('sw.js')</script>" : ''}`);
    h = app ? h.replace(/href="\/(manifest\.webmanifest|icon[^"]*)"/g, 'href="$1"') : h.replace(/<link rel="(manifest|apple-touch-icon)"[^>]*>\n/g, '').replace(/href="\/icon\.svg"/, () => `href="${ico}"`);
    if (/(src|href)="\//.test(h.slice(0, h.indexOf('<style>')))) throw Error('外のファイルへの参照が残っています'); return h;
  };
  if (TRIAL) {
    const t = make(false).replace(/<title>[^<]*<\/title>/, () => '<title>品質アカデミー テスト版</title>\n<meta name="claude:search" content="品質管理と現場検査を学ぶ、スマホ向けの学習アプリのテスト版。用語の4択、3分の学習、試験、3Dの製品を見て行う仮想の検査と監査、辞書、異常図鑑がある。夕暮れの工場の絵が入口で、人物・会社・製品・数値はすべて架空。">').replace(',viewport-fit=cover', '').replace(/\/\* KOBELCO[^*]*\*\//, '');
    if (/kobelco|神戸製鋼|コベルコ/i.test(t)) throw Error('テスト版に会社名が残っています');
    mkdirSync(join(OUT, 'trial'), { recursive: true }); writeFileSync(join(OUT, 'trial/index.html'), t); console.log(`${join(OUT, 'trial/index.html')}  ${(t.length / 1048576).toFixed(1)} MB（テスト版）`);
  } else {
  mkdirSync(join(OUT, 'app'), { recursive: true }); const one = make(false), app = make(true), ver = createHash('sha1').update(app).digest('hex').slice(0, 10), mf = JSON.parse(rd('web/manifest.webmanifest'));
  writeFileSync(join(OUT, 'KOBELCO-QUALITY-ACADEMY.html'), one); writeFileSync(join(OUT, 'app/index.html'), app);
  writeFileSync(join(OUT, 'app/manifest.webmanifest'), JSON.stringify({ ...mf, id: './', start_url: './', scope: './', icons: mf.icons.map(i => ({ ...i, src: i.src.replace(/^\//, '') })) }, null, 1));
  const ics = [...new Set([...mf.icons.map(i => i.src.replace(/^\//, '')), 'icon-180.png', 'icon.svg'])]; for (const f of ics) copyFileSync(join(R, 'web', f), join(OUT, 'app', f));
  // 一度開けば、以後は通信なしで開く。新しい版が置かれていれば、裏で入れ替えて次に開いた時から使う
  writeFileSync(join(OUT, 'app/sw.js'), `const V='kqa-${ver}',F=${JSON.stringify(['./', 'manifest.webmanifest', ...ics])};
addEventListener('install',e=>e.waitUntil(caches.open(V).then(c=>c.addAll(F)).then(()=>skipWaiting())));
addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('kqa-')&&x!==V).map(x=>caches.delete(x)))).then(()=>clients.claim())));
addEventListener('fetch',e=>{if(e.request.method==='GET'&&new URL(e.request.url).origin===location.origin)e.respondWith(caches.match(e.request.mode==='navigate'?'./':e.request,{ignoreSearch:true}).then(r=>r||fetch(e.request)))});
`);
  console.log(`${join(OUT, 'KOBELCO-QUALITY-ACADEMY.html')}  ${(one.length / 1048576).toFixed(1)} MB\n${join(OUT, 'app')}/  スマホ用（https の置き場所が必要）\n入館パスワード: ${arg('code') ? '指定の物' : `${code}（仮。配る時は --code=… で決めてください）`}`);
  }
} finally { rmSync(T, { recursive: true, force: true }); }
