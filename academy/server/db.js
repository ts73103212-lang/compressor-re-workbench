// 保存先（SQLite。Node.js に入っている機能だけを使う）
import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
export function openDb(file) {
  if (file !== ':memory:') mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
  const db = new DatabaseSync(file);
  db.exec(`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=4000;
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, emp TEXT UNIQUE NOT NULL, name TEXT NOT NULL, salt TEXT NOT NULL, hash TEXT NOT NULL, at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, exp INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS progress(uid INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind TEXT NOT NULL, key TEXT NOT NULL DEFAULT '', st TEXT NOT NULL, at INTEGER NOT NULL, upd INTEGER NOT NULL, data TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS runs_u ON runs(uid, st, upd);
    CREATE UNIQUE INDEX IF NOT EXISTS runs_key ON runs(uid, key) WHERE key <> '' AND st <> 'quit';
    CREATE TABLE IF NOT EXISTS scores(uid INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, board TEXT NOT NULL, score INTEGER NOT NULL, tie INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(board, uid));
    CREATE INDEX IF NOT EXISTS scores_b ON scores(board, score DESC, tie, at);`);
  const q = Object.fromEntries(Object.entries({
    user: 'SELECT * FROM users WHERE id=?', emp: 'SELECT * FROM users WHERE emp=?', addU: 'INSERT INTO users(emp,name,salt,hash,at) VALUES(?,?,?,?,?)', pw: 'UPDATE users SET salt=?, hash=? WHERE id=?', delU: 'DELETE FROM users WHERE emp=?',
    addS: 'INSERT OR REPLACE INTO sessions VALUES(?,?,?)', sess: 'SELECT uid, exp FROM sessions WHERE id=?', delS: 'DELETE FROM sessions WHERE id=?', drop: 'DELETE FROM sessions WHERE uid=? AND id<>?', old: 'DELETE FROM sessions WHERE exp<?',
    prog: 'SELECT data FROM progress WHERE uid=?', setP: 'INSERT INTO progress VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET data=excluded.data',
    putR: 'INSERT INTO runs VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET st=excluded.st, upd=excluded.upd, data=excluded.data', run: 'SELECT * FROM runs WHERE id=?', openR: "SELECT * FROM runs WHERE uid=? AND st='open' ORDER BY upd DESC", doneR: "SELECT * FROM runs WHERE uid=? AND st='done' AND kind NOT IN ('quick','word') ORDER BY upd DESC LIMIT ?", keyR: "SELECT * FROM runs WHERE uid=? AND key=? AND st<>'quit'",
    trim: "DELETE FROM runs WHERE key='' AND ((st='quit') OR (st='done' AND kind IN ('quick','word')) OR upd<?)",
    addSc: 'INSERT OR IGNORE INTO scores VALUES(?,?,?,?,?)', top: 'SELECT s.uid, u.name, s.score FROM scores s JOIN users u ON u.id=s.uid WHERE s.board=? AND s.at<? ORDER BY s.score DESC, s.tie, s.at LIMIT ?', mySc: 'SELECT score, tie, at FROM scores WHERE board=? AND uid=?', mine: 'SELECT board, score, tie, at FROM scores WHERE uid=?'
  }).map(([k, s]) => [k, db.prepare(s)]));
  const run = r => r && { ...r, data: JSON.parse(r.data) };
  return {
    db, getUser: id => q.user.get(id), getUserByEmp: e => q.emp.get(e), addUser: u => { q.addU.run(u.emp, u.name, u.salt, u.hash, u.at); return q.emp.get(u.emp); }, setPassword: (id, s, h) => q.pw.run(s, h, id), delUser: e => q.delU.run(e).changes,
    putSession: (id, uid, exp) => q.addS.run(id, uid, exp), getSession: id => q.sess.get(id), delSession: id => q.delS.run(id), dropSessions: (uid, keep) => q.drop.run(uid, keep || ''),
    getProgress: id => { const r = q.prog.get(id); return r && JSON.parse(r.data); }, putProgress: (id, p) => q.setP.run(id, JSON.stringify(p)),
    putRun: r => { r.upd = Date.now(); q.putR.run(r.id, r.uid, r.kind, r.key || '', r.st, r.at, r.upd, JSON.stringify(r.data)); }, getRun: id => run(q.run.get(String(id))), openRuns: uid => q.openR.all(uid).map(run), doneRuns: (uid, n) => q.doneR.all(uid, n).map(run), runByKey: (uid, k) => run(q.keyR.get(uid, k)),
    addScore: s => q.addSc.run(s.uid, s.board, s.score, s.tie, s.at), top: (b, until, n) => q.top.all(b, until, n), myScore: (b, uid) => q.mySc.get(b, uid), myScores: uid => q.mine.all(uid),
    tidy: () => { q.old.run(Date.now()); q.trim.run(Date.now() - 120 * 86400e3); }, close: () => db.close()
  };
}
