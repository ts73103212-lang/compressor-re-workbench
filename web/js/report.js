// 版の管理と報告書
import { S, h, fill, btn, api, run, P, job, setP, download, dialog, confirmD, table, val, tag } from './ui.js';
let a = '', b = '', diff = null;
async function load(ctx) { const L = S.p.revs; if (!L.length) { diff = null; return; } if (!L.some(r => r.rev === a)) a = L.at(-1).rev; const k = a + b; try { const r = await api(P(`/diff?a=${a}&b=${b}`)); if (k === a + b) diff = r; } catch { diff = null; } if (S.step === 'report') ctx.render(); }
export default {
  full: true,
  enter(ctx) { load(ctx); }, changed(ctx) { load(ctx); }, select() {},
  render(box, ctx) {
    const p = S.p, L = p.revs, R = Object.entries(p.results), old = R.filter(([, r]) => r.stale).length, fem = R.filter(([k]) => k.startsWith('fem:')).length;
    const mk = async () => { const n = h('textarea', { rows: 3, style: { width: '100%' }, placeholder: '例: 1段シリンダ内径を実測値に変更' }), w = h('input', { value: p.info.drawn || '' }); const r = await dialog('版を作る', [h('p', null, '現在の設計を固定して残します。後からいつでも比較・復元できます。'), h('div.fld', null, '変更内容', n), h('div.fld', null, '作成者', w)], '作る', () => api(P('/rev'), { body: { note: n.value, by: w.value } })); if (r?.id) { a = r.rev; setP(r, 'rev'); } };
    const sel = (v, f, now) => h('select', { onchange: e => { f(e.target.value); load(ctx); } }, now && h('option', { value: '' }, '現在'), L.map(r => h('option', { value: r.rev, selected: r.rev === v }, '版 ' + r.rev)));
    fill(box, h('div', { style: { maxWidth: '1080px', margin: '0 auto' } },
      h('div.card', null, h('h3', null, '報告書'), h('p', null, '設計条件、性能、寸法の根拠、図面との照合、応力解析、配置の検証、模擬運転、最適化の結果をまとめて出力します。フォントは Meiryo UI です。'), old ? h('div.note.warn', null, `設計変更前の結果が ${old} 件あります。報告書には「変更前」と記載されます。`) : null, !fem ? h('div.note', null, '応力解析の結果がまだありません。') : null, !p.results.layout ? h('div.note', null, '配置の検証をまだ行っていません。報告書にもそのように記載されます。') : null, h('div.row', { style: { marginTop: '8px' } }, [['xlsx', 'Excel'], ['docx', 'Word'], ['pdf', 'PDF']].map(([f, t]) => btn(t + ' で出力', () => job(() => api(P('/report'), { body: { fmt: f } }), r => download(P(`/file/${r.file}?dl=${encodeURIComponent(r.name)}`), r.name)))))),
      h('div.card', null, h('h3', null, '版', h('span.sp'), btn('現在の設計で版を作る', mk, { cls: 'pri' })), L.length ? table(['版', '日時', '変更内容', '作成者', ''], [...L].reverse().map(r => [h('b', null, r.rev), r.date, r.note || '—', r.by || '—', btn('この版に戻す', async () => { if (await confirmD('版の復元', `設計を版 ${r.rev} の状態に戻します。今の設計は「元に戻す」で取り戻せます。`, '戻す')) { const q = await run(() => api(P('/restore'), { body: { rev: r.rev } })); if (q) setP(q, 'edit'); } }, { cls: 'sm' })])) : h('p.empty', null, 'まだ版はありません。区切りの良いところで版を作ると、変更点を一覧で比べられます。')),
      L.length ? h('div.card', null, h('h3', null, '変更点の比較'), h('div.row', null, sel(a, v => { a = v; }), '→', sel(b, v => { b = v; }, true)), diff && (diff.length ? table(['部品', '項目', '>変更前', '>変更後', ''], diff.map(d => [d.part, d.label, val(d.a), h('b', null, val(d.b)), d.unit === '-' ? '' : d.unit]), { max: '420px' }) : h('p.empty', null, '違いはありません'))) : null));
  },
};
