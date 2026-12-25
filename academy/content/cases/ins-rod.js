// 初級・検査: ピストンロッドの受入検査。数値はすべて教育用の仮設定
export default {
  id: 'ins-rod', kind: 'ins', lv: 1, pair: 'rod',
  title: 'ピストンロッドの受入検査', sub: '成績書は全部「合格」。現品も、そう言っているか',
  product: '竪型レシプロ圧縮機 ピストンロッド φ70 × 1010', vendor: '朝凪機工（架空）', place: '受入検査場', model: 'rod',
  budget: 90, est: 8, learn: ['meas', 'draw', 'mat', 'cast'],
  brief: ['朝凪機工から、ピストンロッドが 1 本届きました。供給者の成績書は、すべて「合格」です。',
    'あなたの仕事は、図面と要領書を読み、現品を自分で確かめて、受け入れるかどうかを決めることです。持ち時間は 90 分。'],
  world: { od: ['ok', 'low', 'edge'], heat: ['ok', 'swap'], mark: ['none', 'dent', 'stain'], run: ['ok', 'bad'], mic: ['ok', 'zero'], forge: ['ok', 'low'] },
  ban: [{ forge: 'low', heat: 'swap' }, { forge: 'low', od: 'low' }, { forge: 'low', mark: 'dent' }, { forge: 'low', run: 'bad' }, { forge: 'low', mic: 'zero' }, { od: 'low', heat: 'swap', run: 'bad' }, { od: 'low', heat: 'swap', mark: 'dent' }, { heat: 'swap', run: 'bad', mark: 'dent' }, { od: 'low', run: 'bad', mark: 'dent' }, { mic: 'zero', od: 'edge' }],
  nums: {
    odA: { r: [69.950, 69.962], dp: 3 }, odB: { r: [69.948, 69.960], dp: 3 },
    odC: { by: 'od', ok: [69.946, 69.956], low: [69.930, 69.935], edge: [69.940, 69.940], dp: 3 },
    run: { by: 'run', ok: [.02, .04], bad: [.07, .09], dp: 2 }, len: { r: [1009.9, 1010.1], dp: 1 }, heatN: { r: [28, 28], dp: 0 }, fgA: { by: 'forge', ok: [240, 240], low: [200, 200], dp: 0 }
  },
  cast: {
    haya: { name: '早川', role: '先輩検査員', look: { hat: 'white', hair: 'short', glasses: true, tone: 1 }, note: '手順にうるさいが、聞けば必ず理由を教えてくれる。' },
    mori: { name: '森', role: '朝凪機工 品質係', look: { hat: 'blue', hair: 'short', tone: 0 }, note: '人当たりがよい。聞かれたことには正直に答える。' },
    saeki: { name: '佐伯', role: '組立の工程担当', look: { hat: 'yellow', hair: 'none', tone: 2, brow: 'strong' }, note: '組立の遅れを気にしている。' }
  },
  reqs: {
    R1: { t: '外径 φ70 −0.030 / −0.060（69.940〜69.970）。長さ方向 3 か所で測る', src: '仮 図面 KQA-ROD-01' },
    R2: { t: '中央の振れ 0.05 以下', src: '仮 図面 KQA-ROD-01' },
    R3: { t: 'パッキンが当たる摺動部に、爪が掛かるきず・打痕がないこと', src: '仮 要領書 KQA-I-101' },
    R4: { t: '材料証明書の溶鋼番号と、現品の刻印が一致すること', src: '仮 要領書 KQA-I-101' },
    R6: { t: '素材は熱間鍛造とし、鍛造比（鍛造前の断面積 ÷ 鍛造後の断面積）を 4 以上とする', src: '仮 要領書 KQA-I-101' },
    R5: { t: '要求を満たさない品は、表示して隔離し、不適合処理に回す。使用の許可は、決められた責任者が行う', src: '仮 要領書 KQA-I-101' }
  },
  ev: {
    'heat-body': { t: [{ when: { heat: 'swap' }, t: '現品の端面の刻印：H7K2851' }, { t: '現品の端面の刻印：H7K2815' }] },
    dent: { t: '摺動部の中央付近に、浅いくぼみ。爪が掛かる' }, stain: { t: '摺動部に茶色い跡。布で拭くと消え、爪は掛からない' },
    'mic-chk': { t: [{ when: { mic: 'zero' }, t: 'マイクロメータのゼロ点が +0.010 ずれていたので、合わせ直した' }, { t: 'マイクロメータは校正期限内。ゼロ点のずれなし' }] },
    'v-mid': { t: '朝凪機工は、外径を中央の 1 か所だけで測っていた' }
  },
  docs: [
    { id: 'dwg', t: '製作図 KQA-ROD-01', short: '図面', cost: 4, look: 'drawing', fig: { k: 'dwg-rod' }, head: '教育用図面（架空）　第3版', rows: [
      { ev: 'dwg-od', k: '外径', v: 'φ70 −0.030 / −0.060' }, { ev: 'dwg-run', k: '振れ', v: '0.05（両端の中心穴を基準）' }, { ev: 'dwg-mat', k: '材質', v: 'SCM440（焼入れ・焼戻し）' }, { k: '全長', v: '1010 ±0.5' }, { k: '表面粗さ', v: '摺動部 Ra 0.4 以下' }] },
    { id: 'proc', t: '受入検査要領 KQA-I-101', short: '要領書', cost: 4, look: 'form', head: '教育用の仮設定。実際の社内基準ではありません', rows: [
      { ev: 'proc-3', k: '測定位置', v: '外径は A・B・C の 3 か所。中央だけで済ませない' }, { ev: 'proc-zero', k: '測定器', v: '使う前に校正期限とゼロ点を確かめる' }, { ev: 'proc-heat', k: '材料', v: '証明書の溶鋼番号と現品の刻印を照合する' }, { ev: 'proc-fg', k: '鍛造比', v: '4 以上。鍛造前の断面積 ÷ 鍛造後の断面積で求める' }, { ev: 'proc-ng', k: '不適合', v: '表示・隔離し、責任者の判断を受ける' }, { k: '限界値', v: '測定値が許容限界と同じ値なら合格とする' }] },
    { id: 'mill', t: '材料証明書', short: '材料証明書', cost: 3, look: 'form', head: '東雲特殊鋼（架空）　発行番号 MC-20418', rows: [
      { ev: 'heat-cert', k: '溶鋼番号', v: 'H7K2815' }, { k: '材質', v: 'SCM440' }, { ev: 'mill-ts', k: '引張強さ', v: '1,012 N/mm²（要求 930 以上）' }, { k: '硬さ', v: '302 HBW' }, { ev: 'fg-cert', k: '鍛造', v: '熱間鍛造。鋼塊 φ{{fgA}} → 鍛造後 φ115。鍛造比 合格' }, { k: '熱処理', v: '焼入れ 860℃ 油冷／焼戻し 600℃' }], foot: '上記のとおり証明します。検査証明 担当 印' },
    { id: 'vrep', t: '供給者の検査成績書', short: '成績書', cost: 3, look: 'form', head: '朝凪機工　品質係', rows: [
      { ev: 'v-od', k: '外径', v: '{{odB}}　合格' }, { ev: 'v-run', k: '振れ', v: '0.03　合格' }, { k: '外観', v: '良' }, { ev: 'v-pos', k: '備考', v: '外径の測定位置：中央' }, { k: '判定', v: '合格' }] }
  ],
  tools: {
    mic: { name: 'デジタル外側マイクロメータ 50–75', read: 'digital', dp: 3, step: .001, unit: 'mm', cost: 5, note: '最小表示 0.001', label: { id: 'M-014', due: '2027-03', state: 'ok' }, bias: { when: { mic: 'zero' }, v: .010 },
      check: { cost: 3, ev: 'mic-chk', t: [{ when: { mic: 'zero' }, t: '期限は内側。でも基準棒を挟むと +0.010 と出る。ゼロ点を合わせ直した。' }, { t: '校正期限内。基準棒でもゼロ点のずれはない。' }] } },
    cal: { name: 'ノギス 300', read: 'caliper', dp: 2, step: .05, unit: 'mm', cost: 3, note: '最小読取 0.05' },
    dial: { name: 'ダイヤルゲージ', read: 'dial', dp: 2, step: .01, unit: 'mm', cost: 8, note: '最小目盛 0.01。両センタで回して振れを見る' }
  },
  points: [
    { id: 'A', name: 'A部（クロスヘッド側）', what: '外径', at: [35, 0, 90], ev: 'od-A', tools: { mic: { v: 'odA' }, cal: { v: 'odA', weak: '公差幅 0.03 に対して、読取 0.05 のノギスでは判定できない' } } },
    { id: 'B', name: 'B部（中央）', what: '外径', at: [35, 0, 360], ev: 'od-B', tools: { mic: { v: 'odB' }, cal: { v: 'odB', weak: '公差幅 0.03 に対して、読取 0.05 のノギスでは判定できない' } } },
    { id: 'C', name: 'C部（ピストン側）', what: '外径', at: [35, 0, 640], ev: 'od-C', tools: { mic: { v: 'odC' }, cal: { v: 'odC', weak: '公差幅 0.03 に対して、読取 0.05 のノギスでは判定できない' } } },
    { id: 'M', name: '中央の振れ', what: '振れ', at: [0, 35, 360], ev: 'run-M', tools: { dial: { v: 'run' } } }
  ],
  marks: [
    { id: 'k1', kind: 'punch', ray: [0, 0, -170, 0, 0, 1], size: 34, ev: 'heat-body', is: '溶鋼番号の刻印', opts: ['溶鋼番号の刻印', '打痕', '汚れ'], t: [{ when: { heat: 'swap' }, t: '端面に「H7K2851」と打ってある。' }, { t: '端面に「H7K2815」と打ってある。' }] },
    { id: 'k2', kind: 'dent', when: { mark: 'dent' }, ray: [90, 40, 430, -1, -.45, 0], size: 26, rake: true, ev: 'dent', is: '打痕', opts: ['打痕', '油の染み', '研削目'], t: '光を斜めに当てると、縁に影が出る。爪がわずかに掛かる。' },
    { id: 'k3', kind: 'stain', when: { mark: 'stain' }, ray: [90, 40, 260, -1, -.45, 0], size: 40, ev: 'stain', is: '油の染み', opts: ['打痕', '油の染み', 'さび'], t: '茶色い跡。布で拭くと消えた。爪は掛からない。', decoy: true }
  ],
  talk: [
    { id: 'od', who: 'mori', t: '外径の測り方', ask: [
      { id: 'o', how: 'open', t: '外径は、どこを、どうやって測りましたか', re: [{ t: 'うちは中央を 1 か所、マイクロメータで測っています。いつもそうですね。', ev: 'v-mid', trust: 1 }] },
      { id: 'l', how: 'lead', t: '外径は 3 か所とも測ってますよね', bad: '答えを先に言う質問です。相手は「はい」と言いやすくなります', re: [{ t: 'あ、はい。そうですね、測っていると思います。' }] }] },
    { id: 'heat', who: 'mori', t: '材料の刻印', when: { has: 'heat-body' }, ask: [
      { id: 'o', how: 'open', t: '材料を切ってから出荷するまで、溶鋼番号はどう引き継いでいますか', re: [{ when: { heat: 'swap' }, t: '切断の時に打ち直します。…番号が違うんですか。同じ日に 2 本切ったので、証明書を入れ違えたかもしれません。すぐ調べます。', cue: '慌てて手帳をめくっている', trust: 1 }, { t: '切断の時に、元の番号を見ながら 2 人で打ち直しています。', trust: 1 }] }] },
    { id: 'zero', who: 'haya', t: '測る前に見ること', ask: [
      { id: 'o', how: 'open', cost: 2, t: '測る前に、何を見ればいいですか', re: [{ t: '期限のラベルと、ゼロ点。期限内でも、落とせばずれる。基準棒を 1 回挟めば分かるよ。' }] }] }
  ],
  events: [
    { id: 'rush', when: { after: 25 }, who: 'saeki', tactic: 'deadline', trap: 'press', t: '「組立が待ってるんだ。成績書は合格なんだろう？ 外径も中央だけ見て、もう通してくれないか」', opts: [
      { t: '「あと何時間なら組立に響きませんか。3 か所の外径と刻印が終わり次第、すぐ連絡します」', sc: 2, trust: 1, re: '「…昼までに分かれば何とかなる。頼むよ」', note: '急ぐ理由は聞き、確かめる中身は減らさない。期限を分けて伝えるのが良い返しです。' },
      { t: '「規則なので待ってください」', sc: 1, re: '「規則、規則か…」。佐伯さんは不満そうに戻っていった。', note: '判断は守れています。何が終われば答えが出るかも伝えると、相手は動けます。' },
      { t: '「成績書が合格なら、中央だけで進めます」', sc: 0, time: -5, re: '「助かるよ！」', note: '成績書は供給者の主張です。急いでいることは、確かめなくてよい理由になりません。' }] }
  ],
  cross: [
    { a: 'heat-cert', b: 'heat-body', re: [{ when: { heat: 'swap' }, r: 'x', ev: 'heat-ng', t: '証明書は H7K2815、現品は H7K2851。末尾の 2 桁が逆で、別の材料かもしれない' }, { r: 'o', ev: 'heat-ok', t: '証明書と現品の刻印は、どちらも H7K2815 で一致' }] },
    { a: 'fg-cert', b: 'proc-fg', re: [{ when: { forge: 'low' }, r: 'x', ev: 'fg-ng', t: '断面積の比は (200÷115)² ＝ 約 3.0。証明書は「合格」だが、要求の 4 に届かない' }, { r: 'o', ev: 'fg-ok', t: '断面積の比は (240÷115)² ＝ 約 4.4。要求の 4 以上を満たす' }] },
    { a: 'v-pos', b: 'proc-3', re: [{ r: 'x', ev: 'v-pos-ng', t: '成績書の外径は中央 1 か所だけ。要領の 3 か所に足りない' }] },
    { a: 'v-od', b: 'od-C', re: [{ when: { od: 'low' }, r: 'x', ev: 'od-gap', t: '成績書は中央だけで合格。C部は下限を割っている' }, { r: 'o', t: 'どちらも許容範囲の中' }] }
  ],
  judge: [
    { id: 'od', t: '外径', q: '外径 φ70 −0.030/−0.060 を満たすか', req: 'R1', o: ['合格', '不合格'], s: 'meas', trap: 'point',
      ans: [{ when: { od: 'low' }, a: 1, fatal: [0] }, { a: 0 }], need: [{ when: { od: 'low' }, sets: [['od-C'], ['od-gap']] }, { sets: [['od-A', 'od-B', 'od-C']] }],
      why: [{ when: { od: 'low' }, t: 'C部は {{odC}} で、下限 69.940 を割っています。中央だけを見た成績書では分かりません。研削は端で径が崩れやすいので、3 か所で測ります。' }, { when: { od: 'edge' }, t: 'C部は 69.940。下限と同じ値で、要領書の定めでは合格です。「ぎりぎり」と「規格外」は違います。傾向として次回の測定には残します。' }, { t: '3 か所とも 69.940〜69.970 に入っています。' }] },
    { id: 'run', t: '振れ', q: '中央の振れ 0.05 以下を満たすか', req: 'R2', o: ['合格', '不合格'], s: 'draw', trap: 'datum',
      ans: [{ when: { run: 'bad' }, a: 1, fatal: [0] }, { a: 0 }], need: [{ sets: [['run-M']] }],
      why: [{ when: { run: 'bad' }, t: '振れは {{run}} で、0.05 を超えています。外径が合格でも、曲がりは別の検査です。' }, { t: '振れは {{run}} で、0.05 以下です。' }] },
    { id: 'surf', t: '摺動部の外観', q: '爪が掛かるきず・打痕がないか', req: 'R3', o: ['合格', '不合格'], s: 'ndt', trap: 'flaw',
      ans: [{ when: { mark: 'dent' }, a: 1, fatal: [0] }, { a: 0 }], need: [{ when: { mark: 'dent' }, sets: [['dent']] }, { when: { mark: 'stain' }, sets: [['stain']] }, { sets: null }],
      why: [{ when: { mark: 'dent' }, t: '摺動部に、爪が掛かる打痕がありました。正面からの光では見えず、斜めの光で縁に影が出ます。パッキンを傷め、漏れの原因になります。' }, { when: { mark: 'stain' }, t: '茶色い跡は油の染みで、拭くと消えます。見た目の色ではなく、段差の有無で判断します。' }, { t: '有害なきずはありません。' }] },
    { id: 'mat', t: '材料のひも付け', q: '証明書と現品が結びついているか', req: 'R4', o: ['合格', '不合格'], s: 'mat', trap: 'cert',
      ans: [{ when: { heat: 'swap' }, a: 1, fatal: [0] }, { a: 0 }], need: [{ when: { heat: 'swap' }, sets: [['heat-ng'], ['heat-cert', 'heat-body']] }, { sets: [['heat-ok'], ['heat-cert', 'heat-body']] }],
      why: [{ when: { heat: 'swap' }, t: '証明書は 2815、現品は 2851。書類の中の数値がすべて合格でも、現品と結びつかなければ証明になりません。' }, { t: '証明書と現品の刻印は一致しています。' }] },
    { id: 'forge', t: '素材の鍛造比', q: '素材の鍛造比は 4 以上か', req: 'R6', o: ['合格', '不合格'], s: 'cast', trap: 'cert',
      ans: [{ when: { forge: 'low' }, a: 1, fatal: [0] }, { a: 0 }], need: [{ when: { forge: 'low' }, sets: [['fg-ng'], ['fg-cert', 'proc-fg']] }, { sets: [['fg-ok'], ['fg-cert', 'proc-fg']] }],
      why: [{ when: { forge: 'low' }, t: '鍛造比は、直径ではなく断面積の比です。(200÷115)² は約 3.0 で、4 に届きません。証明書の「合格」は、何の数字が合格なのかを自分で計算して確かめます。鍛え方が足りないと、鋼塊の中の粗い組織や小さなすき間が残りやすくなります。' }, { t: '鍛造比は、直径ではなく断面積の比です。直径の比は 2.09 でも、断面積では (240÷115)² で約 4.4 あり、要求の 4 以上を満たします。直径だけで割ると、良い素材を不合格にしてしまいます。' }] },
    { id: 'end', t: '受入の処置', q: 'この 1 本を、どうするか', req: 'R5', w: 2, o: ['受け入れて組立へ渡す', '受け入れず、表示・隔離して不適合処理へ', '自分の判断で、今回だけ使用を認める'], neg: [1], s: 'qc', trap: 'waiver',
      ans: [{ when: [{ od: 'low' }, { heat: 'swap' }, { mark: 'dent' }, { run: 'bad' }, { forge: 'low' }], a: 1, fatal: [0, 2] }, { a: 0 }],
      need: [{ when: [{ od: 'low' }, { heat: 'swap' }, { mark: 'dent' }, { run: 'bad' }, { forge: 'low' }], sets: [{ when: { od: 'low' }, e: ['od-C'] }, { when: { od: 'low' }, e: ['od-gap'] }, { when: { heat: 'swap' }, e: ['heat-ng'] }, { when: { mark: 'dent' }, e: ['dent'] }, { when: { run: 'bad' }, e: ['run-M'] }, { when: { forge: 'low' }, e: ['fg-ng'] }, { when: { forge: 'low' }, e: ['fg-cert', 'proc-fg'] }] }, { sets: null }],
      why: [{ when: [{ od: 'low' }, { heat: 'swap' }, { mark: 'dent' }, { run: 'bad' }, { forge: 'low' }], t: '1 つでも要求を外れたら、混ざらないように隔離し、使うかどうかは決められた責任者が決めます。検査員が「今回だけ」と認めることはできません。' }, { t: 'すべての要求を満たしています。根拠がそろっているなら、迷わず受け入れるのも検査員の仕事です。' }] }
  ],
  hints: [
    { when: { hasnt: 'heat-body' }, t: '「書類の中だけで合っていても駄目だよ。現品のどこかに、番号が打ってあるはずだ」' },
    { when: { has: ['heat-cert', 'heat-body'], hasnt: ['heat-ng', 'heat-ok'] }, t: '「番号を 2 つ控えたね。手帳で照合してごらん。似た番号ほど、1 文字ずつだ」' },
    { when: { hasnt: ['fg-ok', 'fg-ng', 'fg-cert'] }, t: '「証明書の鍛造の欄に、合格とだけ書いてあるね。何と何の比か、要領書で確かめて、自分で計算してごらん」' },
    { when: { hasnt: 'mic-chk' }, t: '「そのマイクロ、今日のゼロ点は見た？ 値を読むのは、そのあとだ」' },
    { when: { hasnt: 'od-C' }, t: '「外径は中央だけじゃない。研削は端でくずれやすい」' },
    { when: { hasnt: 'run-M' }, t: '「外径が合っていても、曲がっていることはある」' }
  ],
  truth: [
    { when: { forge: 'low' }, t: '素材の鍛造比が足りていませんでした。証明書の作成者は、断面積ではなく別の換算で「合格」と書いていました。加工も寸法も良い品だったため、証明書を計算し直さない限り、誰も気づけませんでした。' },
    { when: [{ od: 'low' }, { heat: 'swap' }, { mark: 'dent' }, { run: 'bad' }, { forge: 'low' }], t: '朝凪機工は隠していたのではなく、外径は中央だけ、外観は正面の光だけで見ていました。成績書の「合格」は、測っていない所の合格までは意味しません。' },
    { t: '今回のロッドは、すべて要求どおりでした。疑わしく見えた点も、確かめると問題はありませんでした。' }],
  mirror: '同じ朝凪機工を、今度は監査員として訪ねられます。検査で見えた「結果」が、どんな仕組みから生まれたのかを確かめてください。'
};
