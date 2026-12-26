// SQA監査員認定証: 条件の確認、発行、再表示、PDF での保存。PDF はこの端末の中で作る（通信しない）
import { html, raw, put, $, on, api, run, toast, sheet, date } from './ui.js';
import { ic, LV } from './bits.js';
import { guide } from './guide.js';

const FONT = '"Meiryo UI","Meiryo","Hiragino Sans","Yu Gothic UI","Noto Sans JP",sans-serif', W = 3508, H = 2480;   // A4 横・300 dpi
const ymd = t => { const d = new Date(t + 9 * 36e5); return `${d.getUTCFullYear()} 年 ${d.getUTCMonth() + 1} 月 ${d.getUTCDate()} 日`; };
/** 認定証を 1 枚の絵にする */
export function draw(x) {
  const c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d'), INK = '#12303a', TEAL = '#0f6073', SHU = '#c5341f', SUB = '#4b6670';
  const t = (s, X, Y, size, o = {}) => { g.font = `${o.b ? 700 : 400} ${size}px ${FONT}`; g.fillStyle = o.f || INK; g.textAlign = o.a || 'center'; g.textBaseline = 'alphabetic'; if (o.max) while (g.measureText(s).width > o.max && size > 30) { size -= 2; g.font = `${o.b ? 700 : 400} ${size}px ${FONT}`; } g.fillText(s, X, Y); };
  g.fillStyle = '#fffdf6'; g.fillRect(0, 0, W, H); g.strokeStyle = TEAL; g.lineWidth = 26; g.strokeRect(96, 96, W - 192, H - 192); g.lineWidth = 5; g.strokeRect(140, 140, W - 280, H - 280);
  g.fillStyle = TEAL; for (const [X, Y, a, b] of [[96, 96, 1, 1], [W - 96, 96, -1, 1], [96, H - 96, 1, -1], [W - 96, H - 96, -1, -1]]) { g.beginPath(); g.moveTo(X, Y); g.lineTo(X + a * 190, Y); g.lineTo(X, Y + b * 190); g.fill(); }
  // 地紋: 工場の屋根
  g.save(); g.globalAlpha = .05; g.fillStyle = TEAL; for (let i = 0; i < 9; i++) { const X = 330 + i * 320; g.beginPath(); g.moveTo(X, 2080); g.lineTo(X, 1700); g.lineTo(X + 300, 1560); g.lineTo(X + 300, 2080); g.fill(); } g.restore();
  t(x.title.split('').join(' '), W / 2, 470, 176, { b: 1 }); t('CERTIFICATE OF SQA AUDITOR（教育用・仮称）', W / 2, 570, 52, { f: SUB });
  t(x.name, W / 2, 860, 190, { b: 1, max: 2300 }); g.fillStyle = INK; g.fillRect(W / 2 - 900, 905, 1800, 5); t('殿', W / 2 + 960, 860, 90, { a: 'left' });
  t('所定の学習と、仮想の監査先での評価をすべて終え、次の範囲の監査を', W / 2, 1060, 66); t('根拠をもって行えると認めます。', W / 2, 1160, 66);
  const row = (k, v, Y) => { t(k, 620, Y, 56, { a: 'left', f: SUB }); t(v, 1040, Y, 64, { a: 'left', b: 1, max: 1700 }); g.fillStyle = '#c9d8da'; g.fillRect(620, Y + 30, 2100, 3); };
  row('認定範囲', `サプライヤ監査（SQA）${x.level === '中級' ? '中級' : `中級〜${x.level}`}`, 1330);
  g.font = `400 46px ${FONT}`; const L = ['']; for (const s of x.scope) { const n = L.at(-1) ? L.at(-1) + '／' + s : s; if (g.measureText(n).width > 1700) L.push(s); else L[L.length - 1] = n; } L.slice(0, 3).forEach((s, i) => t(s + (i === 2 && L.length > 3 ? ' ほか' : ''), 1040, 1420 + i * 62, 46, { a: 'left', f: SUB }));
  row('到達レベル', x.level, 1690); row('取得日', ymd(x.at), 1810); row('有効期限', ymd(x.until), 1930); row('認定番号', x.no, 2050);
  t(x.issuer, 2720, 2200, 58, { a: 'right', b: 1 }); t(x.note, W / 2, 2310, 42, { f: SHU });
  g.save(); g.translate(2910, 2080); g.rotate(-.1); g.strokeStyle = SHU; g.lineWidth = 12; g.beginPath(); g.arc(0, 0, 165, 0, 7); g.stroke(); g.lineWidth = 8; g.beginPath(); g.moveTo(-157, -50); g.lineTo(157, -50); g.moveTo(-157, 50); g.lineTo(157, 50); g.stroke(); const d = new Date(x.at + 9 * 36e5); t('品質', 0, -72, 58, { b: 1, f: SHU }); t(`${String(d.getUTCFullYear()).slice(2)}.${d.getUTCMonth() + 1}.${d.getUTCDate()}`, 0, 24, 66, { b: 1, f: SHU }); t('教育用', 0, 112, 50, { b: 1, f: SHU }); g.restore();
  if (x.sample) { g.save(); g.translate(W / 2, H / 2); g.rotate(-.42); g.globalAlpha = .16; t('見　本', 0, 200, 620, { b: 1, f: SHU }); g.restore(); }
  return c;
}
/** JPEG を 1 枚はさんだ、最小の PDF（A4 横） */
export function pdf(jpg, title) {
  const enc = new TextEncoder(), parts = [], off = []; let n = 0; const push = b => { const u = typeof b === 'string' ? enc.encode(b) : b; parts.push(u); n += u.length; }, obj = (i, b, s) => { off[i] = n; push(`${i} 0 obj\n${b}\n`); if (s) { push('stream\n'); push(s); push('\nendstream\n'); } push('endobj\n'); };
  const hex = '<FEFF' + [...title].flatMap(ch => { const o = []; for (let i = 0; i < ch.length; i++) o.push(ch.charCodeAt(i).toString(16).padStart(4, '0')); return o; }).join('').toUpperCase() + '>', body = enc.encode('q 841.89 0 0 595.28 0 0 cm /I Do Q');
  push('%PDF-1.4\n'); push(new Uint8Array([37, 226, 227, 207, 211, 10])); obj(1, '<< /Type /Catalog /Pages 2 0 R /Lang (ja-JP) >>'); obj(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>'); obj(3, '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 841.89 595.28] /Resources << /XObject << /I 4 0 R >> >> /Contents 5 0 R >>');
  obj(4, `<< /Type /XObject /Subtype /Image /Width ${W} /Height ${H} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpg.length} >>`, jpg); obj(5, `<< /Length ${body.length} >>`, body); obj(6, `<< /Title ${hex} >>`);
  const x = n; push(`xref\n0 7\n0000000000 65535 f \n${[1, 2, 3, 4, 5, 6].map(i => String(off[i]).padStart(10, '0') + ' 00000 n \n').join('')}trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R >>\nstartxref\n${x}\n%%EOF\n`);
  return new Blob(parts, { type: 'application/pdf' });
}
const jpeg = c => new Uint8Array(Uint8Array.from(atob(c.toDataURL('image/jpeg', .9).split(',')[1]), q => q.charCodeAt(0)));
const DL = globalThis.KQA_TRIAL ? Promise.resolve(globalThis.claude?.use?.('downloads')).catch(() => null) : null;   // アーティファクトの中では、専用の保存の口を使う
async function save(x) {
  const f = `${x.title}-${x.level}-${x.name.replace(/[\\/:*?"<>|\s]/g, '')}${x.sample ? '-見本' : ''}.pdf`, b = pdf(jpeg(draw(x)), `${x.title}（${x.level}）${x.name}`);
  if (DL) { const d = await Promise.race([DL, new Promise(r => setTimeout(() => r(null), 9000))]); if (!d) return toast('この開き方では、ファイルに保存できません。画面の認定証を、画像として長押しで保存してください'); try { await d.save({ filename: f, data: b }); toast('PDF を保存しました'); } catch { toast('保存は取りやめになりました'); } return; }
  const u = URL.createObjectURL(b), a = document.createElement('a'); a.href = u; a.download = f; a.click(); setTimeout(() => URL.revokeObjectURL(u), 8000); toast('PDF を作りました');
}
const show = x => { const src = draw(x).toDataURL('image/jpeg', .82); sheet(html`<h2>${x.title}（${x.level}）</h2><img class="lic" src="${src}" alt="${x.title}。${x.name}、${x.level}、取得日 ${ymd(x.at)}、有効期限 ${ymd(x.until)}、番号 ${x.no}" width="${W}" height="${H}"><p class="sub">${x.note}</p><div class="row act"><button class="btn" data-a="close">閉じる</button><button class="btn main" data-a="pdf">PDF で保存</button></div>`, { label: x.title, cls: 'widesheet', onAct: { pdf: () => run(() => save(x)) } }); };

export async function licence(m, _, ok) {
  const d = await api('licence'); if (!ok()) return; const need = l => html`<ul class="needs">${l.need.map(n => html`<li class="${n.ok ? 'ok' : ''}"><span>${n.go && !n.ok ? html`<a href="#/${n.go}">${n.t}</a>` : n.t}</span><b class="num">${n.ok ? '済' : n.need > 1 ? `${n.have} / ${n.need}` : 'まだ'}</b></li>`)}</ul>`;
  put(m, html`<div class="page"><header class="head"><a class="icb" href="#/me" aria-label="戻る">${ic('back')}</a><h1>${d.def.name}</h1></header><p>監査の現場で条件を満たすと、認定証を発行できます。あとから何度でも見返して、PDF で保存できます。</p>${guide(1, 'bell', d.def.note)}
    ${d.levels.map(l => html`<section class="lvs col"><h2>${l.name}<small>${l.have ? (l.have.expired ? '有効期限が切れています' : `有効期限 ${ymd(l.have.until)}`) : ''}</small></h2>${l.have ? html`<button class="item" data-a="see" data-no="${l.have.no}">${ic('exam')}<span><b>${l.have.name}</b><small>取得日 ${ymd(l.have.at)}・${l.have.no}</small></span>${ic('next')}</button>` : ''}${l.can ? html`<button class="btn main" data-a="get" data-lv="${l.lv}">${l.have ? '認定証を発行し直す' : '認定証を発行する'}</button>` : l.renew ? html`<p class="sub">1 年遊ばなかったため、期限が切れました。監査の科目試験にもう一度合格すると、発行し直せます。</p><a class="btn" href="#/subject/audit">監査の科目へ</a>` : ''}${l.have ? '' : l.lv === 4 && !l.met ? html`<p class="sub">奥の門の先で、条件が分かります。</p>` : need(l)}</section>`)}
    ${d.list.length ? html`<section><h2>発行した認定証</h2>${d.list.map(x => html`<button class="item plain" data-a="see" data-no="${x.no}"><span><b>${x.level}${x.sample ? '（見本）' : ''}</b><small>${x.name}・${date(x.at)}・${x.no}</small></span>${ic('next')}</button>`)}</section>` : ''}
    ${d.demo ? html`<div class="demo"><span>おためし用：条件を満たす前に、見本を作って確かめられます</span><button class="btn small" data-a="sample">認定証の見本を作る</button></div>` : ''}
    <p class="sub">学習・問題・現場のどれかに取り組むたびに、期限は自動で ${d.def.months} か月先へ延びます。1 年まったく遊ばないと切れます。名称と条件は仮で、正式に決まりしだい直します。</p></div>`);
  const ask = (lv, sample) => sheet(html`<h2>認定証に載せる名前</h2><label><span>氏名</span><input id="ln" maxlength="24" autocomplete="name" value="${d.name}"></label><p class="sub">この名前は、認定証にだけ使います。</p><button class="btn main" data-a="k">発行する</button>`, { label: '認定証に載せる名前', onAct: { k: (a, b, e, c) => run(async () => { const x = await api('licenceIssue', { lv, sample, name: $('#ln').value }); c(); await licence(m, _, ok); setTimeout(() => show(x), 200); }) } });
  on(m, { see: x => show(d.list.find(q => q.no === x.no)), get: x => ask(+x.lv, false), sample: () => ask(4, true) }); void raw; void LV;
}
