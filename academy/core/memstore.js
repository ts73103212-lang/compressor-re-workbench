// 記憶だけの保存先（試験と、1 ファイル体験版で使う）。形は server/db.js と同じ
export function memStore(init, onChange = () => {}) {
  const d = Object.assign({ users: [], sess: {}, prog: {}, runs: {}, scores: [], guests: [] }, init || {}), cp = x => (x == null ? x : structuredClone(x));
  const w = f => (...a) => { const r = f(...a); onChange(d); return r; };
  const own = uid => Object.values(d.runs).filter(r => r.uid === uid).sort((a, b) => b.upd - a.upd);
  return {
    data: d, getUser: id => cp(d.users.find(u => u.id === id)), getUserByEmp: e => cp(d.users.find(u => u.emp === e)), addUser: w(u => { u = { ...u, id: d.users.length + 1 }; d.users.push(u); return cp(u); }), setPassword: w((id, salt, hash) => { Object.assign(d.users.find(u => u.id === id), { salt, hash }); }),
    putSession: w((id, uid, exp) => { d.sess[id] = { uid, exp }; }), getSession: id => d.sess[id], delSession: w(id => { delete d.sess[id]; }), dropSessions: w((uid, keep) => { for (const [k, s] of Object.entries(d.sess)) if (s.uid === uid && k !== keep) delete d.sess[k]; }),
    getProgress: id => cp(d.prog[id]), putProgress: w((id, p) => { d.prog[id] = cp(p); }),
    putRun: w(r => { r.upd = Date.now(); d.runs[r.id] = cp(r); }), getRun: id => cp(d.runs[id]), openRuns: uid => cp(own(uid).filter(r => r.st === 'open')), doneRuns: (uid, n) => cp(own(uid).filter(r => r.st === 'done' && !['quick', 'word'].includes(r.kind)).slice(0, n)), runByKey: (uid, key) => cp(own(uid).find(r => r.key === key && r.st !== 'quit')),
    addScore: w(s => { if (!d.scores.some(x => x.uid === s.uid && x.board === s.board)) d.scores.push({ ...s }); }), top: (b, until, n) => [...d.scores, ...d.guests].filter(s => s.board === b && s.at < until).sort((x, y) => y.score - x.score || x.tie - y.tie || x.at - y.at).slice(0, n).map(s => ({ uid: s.uid, name: s.name ?? d.users.find(u => u.id === s.uid).name, score: s.score })), myScore: (b, uid) => cp(d.scores.find(s => s.board === b && s.uid === uid)), myScores: uid => cp(d.scores.filter(s => s.uid === uid)),
    // 成績コードで受け取った、ほかの人の成績（個人版だけ）
    addGuest: w(g => { if (d.guests.some(x => x.uid === g.uid && x.board === g.board)) return false; d.guests.push({ ...g }); return true; }), guests: () => cp(d.guests), dropGuests: w(uid => { d.guests = d.guests.filter(g => g.uid !== uid); })
  };
}
