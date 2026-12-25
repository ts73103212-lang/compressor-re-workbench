// 管理者用: node tools/admin.js reset 100001   仮パスワードを発行 ／ delete 100001   退職者などの記録を消す ／ backup 保存先.db
// 成績や弱点を見る機能は、わざと用意していない
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { openDb } from '../server/db.js';
import { crypto } from '../server/app.js';
const [, , cmd, x] = process.argv, dir = process.env.ACADEMY_DATA || fileURLToPath(new URL('../data/', import.meta.url)), db = openDb(join(dir, 'academy.db'));
if (cmd === 'reset' && x) { const u = db.getUserByEmp(x); if (!u) { console.error('その従業員番号は登録されていません'); process.exit(1); } const pw = crypto.id(5), salt = crypto.id(16); db.setPassword(u.id, salt, await crypto.hash(pw, salt)); db.dropSessions(u.id); console.log(`${u.emp} ${u.name} の仮パスワード: ${pw}　（本人が「自分」の画面で変更してください）`); }
else if (cmd === 'delete' && x) console.log(db.delUser(x) ? `${x} の登録・成績・学習の記録を消しました` : 'その従業員番号は登録されていません');
else if (cmd === 'backup' && x) { db.db.prepare('VACUUM INTO ?').run(x); console.log(`${x} に保存しました`); }
else console.log('使い方: node tools/admin.js reset 従業員番号 | delete 従業員番号 | backup 保存先.db');
db.close();
