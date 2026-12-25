// 図面: 部品図・全体図の確認と出力
import { S, h, fill, btn, api, run, P, job, part, download, tag } from './ui.js';
let paper = '', scale = '', marks = true, three = true, unit = false, scope = 'all', key = '', T = null, info = {};
const url = (f, dl) => P(`/sheet/${unit || S.sel}.${f}?${new URLSearchParams({ paper, scale, marks: marks ? 1 : 0, three: three ? 1 : 0, dl: dl ? 1 : 0 })}`);
async function load(box) {
  const u = url('svg'), k = u + S.p.modified + JSON.stringify(S.p.info) + S.p.parts.map(q => q.key + q.material).join(); if (k === key && box.firstChild?.tagName === 'svg') return; key = k;
  fill(box, h('p.empty', null, h('span.spin'), ' 図面を描いています…'));
  let r, t; try { r = await api(u, { raw: true }); t = await r.text(); } catch (e) { if (k === key) fill(box, h('p.empty', null, e.message)); return; }
  if (k !== key) return;
  info = { scale: r.headers.get('X-Scale'), fit: r.headers.get('X-Fit') !== '0' }; document.getElementById('shi')?.replaceChildren(`尺度 ${info.scale}`, info.fit ? '' : tag('warn', '! 枠に収まりません。用紙を大きくするか尺度を小さくしてください'));
  const s = new DOMParser().parseFromString(t, 'image/svg+xml').documentElement; fill(box, document.importNode(s, true)); const g = box.firstChild, vb = g.viewBox.baseVal, w = vb.width, hh = vb.height; g.style.width = w * 3 + 'px'; g.style.height = hh * 3 + 'px'; g.removeAttribute('width'); g.removeAttribute('height');
  const fit = () => { const k = Math.min((box.clientWidth - 24) / (w * 3), (box.clientHeight - 24) / (hh * 3)); T = { k, x: (box.clientWidth - w * 3 * k) / 2, y: (box.clientHeight - hh * 3 * k) / 2 }; put(); }, put = () => { g.style.transform = `translate(${T.x}px,${T.y}px) scale(${T.k})`; };
  fit(); box.onwheel = e => { e.preventDefault(); const b = box.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, z = Math.exp(-e.deltaY * .0014), k = Math.min(Math.max(T.k * z, .08), 9); T.x = x - (x - T.x) * k / T.k; T.y = y - (y - T.y) * k / T.k; T.k = k; put(); };
  box.onpointerdown = e => { box.setPointerCapture(e.pointerId); let X = e.clientX, Y = e.clientY; box.onpointermove = q => { T.x += q.clientX - X; T.y += q.clientY - Y; X = q.clientX; Y = q.clientY; put(); }; }; box.onpointerup = () => { box.onpointermove = null; }; box.ondblclick = fit;
}
export default {
  full: true,
  select(ctx) { unit = false; ctx.render(); },
  render(box, ctx) {
    const q = part(S.sel), sh = h('div.sheet', { style: { height: 'calc(100% - 78px)', minHeight: '340px' } }), re = () => ctx.render();
    const fm = { pdf: h('input', { type: 'checkbox', checked: true }), dxf: h('input', { type: 'checkbox', checked: true }) };
    fill(box, h('div.row', { style: { marginBottom: '8px' } }, h('div.tabs', { style: { margin: 0 } }, h('button', { cls: unit ? '' : 'on', onclick: () => { unit = false; re(); } }, '部品図: ' + q.name), [['unit', '全体図'], ['piping', '配管計装図']].map(([k, t]) => h('button', { cls: unit === k ? 'on' : '', onclick: () => { unit = k; re(); } }, t))),
      '用紙', h('select', { 'data-k': 'paper', onchange: e => { paper = e.target.value; re(); } }, h('option', { value: '' }, unit ? '標準（A2）' : '標準（A3）'), S.meta.papers.map(p => h('option', { selected: p === paper }, p))), '尺度', h('select', { 'data-k': 'scale', onchange: e => { scale = e.target.value; re(); } }, h('option', { value: '' }, '自動'), S.meta.scales.map(p => h('option', { selected: p === scale }, p))), !unit && h('label.chk', { title: '正面図・平面図・右側面図をそろえて描きます。外すと断面図など最小限の図だけにします' }, h('input', { type: 'checkbox', checked: three, onchange: e => { three = e.target.checked; re(); } }), '三面図'), !unit && h('label.chk', { title: '実測していない寸法に印を付けます' }, h('input', { type: 'checkbox', checked: marks, onchange: e => { marks = e.target.checked; re(); } }), '寸法の確度を示す'), h('span.mut', { id: 'shi' }), h('span.sp'), btn('PDF', () => download(url('pdf', 1))), btn('DXF', () => download(url('dxf', 1)))),
      sh,
      h('div.row', { style: { marginTop: '8px' } }, h('span.mut.small', null, 'ホイールで拡大、ドラッグで移動、ダブルクリックで全体表示。公差・溶接記号などは社内標準に合わせて確認してください。'), h('span.sp'), '図面一式', h('select', { 'data-k': 'scope', 'aria-label': '図面一式の範囲', title: '配管・弁・ガスケット・ボルト・計装品などの付属品を含めるか選びます。どちらでも全体図と配管計装図が付きます', onchange: e => { scope = e.target.value; } }, [['all', `全部品（${S.p.parts.length} 枚）`], ['main', `主要機器だけ（${S.p.parts.filter(q => !S.meta.parts[q.type].acc).length} 枚）`]].map(([k, t]) => h('option', { value: k, selected: k === scope }, t))), h('label.chk', null, fm.pdf, 'PDF'), h('label.chk', null, fm.dxf, 'DXF'), btn('一式を出力', () => job(() => api(P('/pack'), { body: { fmts: Object.keys(fm).filter(k => fm[k].checked), marks, three, scope } }), r => download(P(`/file/${r.file}?dl=${encodeURIComponent(r.name)}`), r.name)), { cls: 'pri' })));
    key = ''; load(sh);
  },
};
