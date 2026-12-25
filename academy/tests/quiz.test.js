import test from 'node:test'; import assert from 'node:assert/strict';
import { C } from './kit.js'; import { build, grade } from '../core/quiz.js';

test('全問題: 正しい答えは正解になり、ほかは不正解になる。画面に渡す内容に答えを含まない', () => {
  for (const q of C.questions) for (const seed of ['a', 'b', 'c']) {
    const { pub, key, b } = build(q, seed), t = pub.type; for (const k of ['a', 'why', 'ng', 'trap', 'src', 'tol']) assert.ok(!(k in pub), `${q.id} の画面用データに ${k}`);
    if (t === 'read') { assert.ok(grade(q, seed, key.v.toFixed(key.dp)).ok, q.id); assert.ok(!grade(q, seed, key.v + .1).ok, q.id); assert.ok(!grade(q, seed, '').ok); continue; }
    const g = grade(q, seed, t === 'choice' ? -1 : []); assert.ok(!g.ok);
    assert.ok(grade(q, seed, t === 'choice' ? g.right[0] : t === 'multi' ? g.right : key.perm.map((_, i) => i).sort((x, y) => key.perm[x] - key.perm[y])).ok, `${q.id} の正解が通らない`);
    if (t === 'choice') pub.o.forEach((_, i) => i !== g.right[0] && assert.ok(!grade(q, seed, i).ok, q.id)); assert.ok(b.why.length > 10, q.id);
  }
});
test('同じ種なら同じ問題、違う種なら選択肢の並びが変わる', () => {
  const q = C.questions.find(q => !q.make && (q.type || 'choice') === 'choice'), s = x => JSON.stringify(build(q, x).pub.o); assert.equal(s('x'), s('x')); assert.ok(new Set([...'abcdefgh'].map(s)).size > 1);
});
