// 個人版だけの画面: 成績コードの見せ合いと、記録の書き出し・読み込み。どちらも通信しない
import { html, put, $, on, api, run, ask, toast } from './ui.js';
import { ic, KIND } from './bits.js';
import { guide } from './guide.js';

const copy = async (t, el) => { try { await navigator.clipboard.writeText(t); } catch { el.focus(); el.select(); if (!document.execCommand('copy')) { toast('文字を長押しして、コピーしてください'); return; } } toast('コピーしました'); };
export async function share(m, _, ok) {
  const d = await api('codeMine'); if (!ok()) return; let people = d.people;
  const list = () => put($('#pp', m), people.length ? html`<h2>取り込んだ人</h2>${people.map(p => html`<div class="item plain"><span><b>${p.name}</b><small>成績 ${p.n} 件・${p.week.replace(/^\d+-W0?/, '第 ')} 週まで</small></span><button class="btn small quiet" data-a="drop" data-id="${p.id}">外す</button></div>`)}<a class="btn" href="#/rank/exam/${d.list.find(x => x.kind === 'exam') ? 1 : 0}">順位を見る</a>` : '');
  put(m, html`<div class="page"><header class="head"><a class="icb" href="#/me" aria-label="戻る">${ic('back')}</a><h1>成績を見せ合う</h1></header>
    <p>公式戦と公式試験は、同じ週なら全員が同じ問題・同じ条件です。成績コードを送り合うと、通信なしで順位が出せます。</p>
    <div class="grid2"><section class="col"><h2>1. 自分のコードを送る</h2>${d.code ? html`<ul class="tags">${d.list.map(x => html`<li class="badge">${x.lv}${KIND[x.kind]} ${x.score}</li>`)}</ul><textarea id="mine" class="code" readonly rows="3" aria-label="自分の成績コード">${d.code}</textarea><div class="row act"><button class="btn main" data-a="copy">コピーする</button>${navigator.share && !globalThis.KQA_TRIAL ? html`<button class="btn" data-a="send">${ic('share')}送る</button>` : ''}</div><p class="sub">入っているのは、苗字と点とかかった時間だけです。従業員番号や、間違えた問題は入りません。</p>` : html`<p class="sub">今週の公式戦か公式試験を 1 つ終えると、ここにコードが出ます。</p><div class="row act"><a class="btn" href="#/exams">試験場へ</a><a class="btn" href="#/site">現場へ</a></div>`}</section>
    <section class="col"><h2>2. もらったコードを入れる</h2><textarea id="got" class="code" rows="4" placeholder="KQA で始まる文字を貼り付け。何人分でも、会話ごと貼り付けても大丈夫です" aria-label="もらった成績コード"></textarea><button class="btn main" data-a="add">取り込む</button></section></div>
    <section class="col" id="pp"></section>${guide(1, 'bell', '比べる相手がいない時は、順位の画面の「目安」と、先週までの自分が相手です。')}
    <p class="sub">コードは、いたずら防止の簡単な検査だけです。賞や評価には使わないでください。</p></div>`);
  list();
  on(m, {
    copy: () => copy(d.code, $('#mine')), send: () => navigator.share({ text: `${document.title} 今週の成績コード\n${d.code}` }).catch(() => {}),
    add: () => run(async () => { const r = await api('codeAdd', { t: $('#got').value }); people = r.people; $('#got').value = ''; list(); toast([r.names.length && `${r.names.join('さん、')}さんの成績を取り込みました`, r.mine && '自分のコードは飛ばしました', r.old && `古い週のコード ${r.old} 件は飛ばしました`, r.bad && `読めないコードが ${r.bad} 件ありました`].filter(Boolean).join('。')); }),
    drop: x => run(async () => { people = (await api('codeDrop', { id: x.id })).people; list(); })
  });
}

// ---- 記録の書き出し・読み込み（機種変更や、消えた時のため） ----
const B = () => !globalThis.KQA_TRIAL && globalThis.KQA_BACKUP;
export const backupH = () => (B() ? html`<section class="col"><h2>記録の控え</h2><p class="sub">記録は、この端末のこのブラウザの中だけにあります。機種変更や、閲覧データを消す前に書き出してください。</p><div class="row act"><button class="btn" data-a="bout">書き出す</button><button class="btn" data-a="bin">読み込む</button></div><input id="bf" type="file" accept=".json,application/json,text/plain" hidden></section>` : '');
export const backupActs = () => ({
  bout: () => { const u = URL.createObjectURL(new Blob([B().save()], { type: 'application/json' })), a = document.createElement('a'), t = new Date(); a.href = u; a.download = `品質アカデミーの記録-${t.getFullYear()}${String(t.getMonth() + 1).padStart(2, '0')}${String(t.getDate()).padStart(2, '0')}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(u), 4000); toast('控えのファイルを作りました'); },
  bin: () => { const f = $('#bf'); f.onchange = async () => { const x = f.files[0]; f.value = ''; if (!x) return; const t = await x.text(); if (!B().check(t)) return toast('この学習アプリの控えではないようです'); if (!await ask('控えの記録に入れ替えますか', '入れ替える', '今この端末にある記録は、控えの内容に置き換わります。')) return; B().load(t); location.hash = '#/'; location.reload(); }; f.click(); }
});
