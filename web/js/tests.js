// Browser unit tests. No framework: test(name, fn) and simple asserts.
import { isCheckDue, checkStatus, applyStatus, CHECK_INTERVAL_MS, CHECK_KEY } from './updateStatus.js';

const results = [];
const pending = [];
function test(name, fn) {
  const r = { name, ok: true };
  results.push(r);
  const fail = (e) => { r.ok = false; r.msg = e.message; };
  try { const p = fn(); if (p && p.then) pending.push(p.catch(fail)); } catch (e) { fail(e); }
}
function assert(c, msg = 'assert failed') { if (!c) throw new Error(msg); }
function near(a, b, eps = 1e-6, msg = '') { if (!(Math.abs(a - b) <= eps)) throw new Error(`${msg} expected ${b}, got ${a}`); }
function nearVec(a, b, eps = 1e-6, msg = '') { for (let i = 0; i < 3; i++) near(a[i], b[i], eps, msg + `[${i}]`); }
const deepEq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ---- harness self-tests ---------------------------------------------------------------------
test('harness: assert passes and throws', () => {
  assert(true);
  let threw = false;
  try { assert(false, 'x'); } catch (e) { threw = e.message === 'x'; }
  assert(threw, 'assert(false) must throw');
});
test('harness: near and nearVec', () => {
  near(1, 1 + 1e-9);
  nearVec([1, 2, 3], [1, 2, 3 + 1e-9]);
  let threw = false;
  try { near(1, 2); } catch { threw = true; }
  assert(threw, 'near must throw when far');
  threw = false;
  try { nearVec([0, 0, 0], [0, 1, 0]); } catch { threw = true; }
  assert(threw, 'nearVec must throw when far');
});
test('harness: deepEq', () => {
  assert(deepEq({ a: [1, 2] }, { a: [1, 2] }));
  assert(!deepEq([1], [2]));
});
test('harness: async test failure is reported', async () => {
  await Promise.resolve();
  assert(true);
});

// ---- updateStatus ---------------------------------------------------------------------------
test('isCheckDue: never checked -> due', () => {
  assert(isCheckDue(null, 1e12) && isCheckDue(undefined, 1e12) && isCheckDue('', 1e12) && isCheckDue('junk', 1e12) && isCheckDue(0, 1e12));
});
test('isCheckDue: 12 h boundary', () => {
  const t = 1.7e12;
  assert(!isCheckDue(t, t + CHECK_INTERVAL_MS - 1), 'just under 12 h');
  assert(isCheckDue(t, t + CHECK_INTERVAL_MS), 'exactly 12 h');
  assert(isCheckDue(String(t), t + CHECK_INTERVAL_MS + 5), 'string from localStorage');
  assert(!isCheckDue(t, t), 'same instant');
});
test('isCheckDue: clock went back -> due', () => {
  assert(isCheckDue(2e12, 1e12));
});
test('updateStatus: storage key', () => {
  assert(CHECK_KEY === 'ta.updateCheckedAt');
  assert(CHECK_INTERVAL_MS === 43200000);
});
test('checkStatus: up to date', () => {
  const s = checkStatus({ behind: 0, ahead: 0, dirty: [], origin_ok: true });
  assert(s.kind === 'current' && s.text.startsWith('Up to date'), s.text);
  assert(checkStatus({ behind: 0, ahead: 2, dirty: [], origin_ok: true }).text.includes('2 local commits'));
});
test('checkStatus: behind N', () => {
  const one = checkStatus({ behind: 1, ahead: 0, dirty: [], origin_ok: true });
  assert(one.kind === 'behind' && one.text.includes('1 change.'), one.text);
  const many = checkStatus({ behind: 3, ahead: 0, dirty: [], origin_ok: true });
  assert(many.kind === 'behind' && many.text.includes('3 changes'), many.text);
});
test('checkStatus: dirty list', () => {
  const s = checkStatus({ behind: 2, ahead: 0, dirty: ['web/js/a.js', 'run.py'], origin_ok: true });
  assert(s.kind === 'dirty' && s.text.includes('web/js/a.js, run.py') && s.text.includes('Nothing was changed'), s.text);
});
test('checkStatus: origin mismatch wins', () => {
  const s = checkStatus({ behind: 2, ahead: 0, dirty: ['x'], origin_ok: false });
  assert(s.kind === 'origin' && s.text.includes('origin'), s.text);
});
test('checkStatus: error and bad input', () => {
  assert(checkStatus({ error: 'no network' }).kind === 'error');
  assert(checkStatus({ error: 'no network' }).text.includes('no network'));
  assert(checkStatus(null).kind === 'error');
});
test('applyStatus: success, reload vs restart', () => {
  const a = applyStatus({ ok: true, restart: false, reload: true });
  assert(a.ok && a.text.includes('Reload'), a.text);
  const b = applyStatus({ ok: true, restart: true, reload: false });
  assert(b.ok && b.text.includes('restart'), b.text);
});
test('applyStatus: dirty, origin, no-upstream, other', () => {
  const d = applyStatus({ ok: false, reason: 'dirty', dirty: ['a.js', 'b.js'] });
  assert(!d.ok && d.text.includes('a.js, b.js'), d.text);
  assert(applyStatus({ ok: false, reason: 'origin' }).text.includes('origin'));
  assert(applyStatus({ ok: false, reason: 'no-upstream' }).text.includes('upstream'));
  assert(applyStatus({ ok: false, reason: 'fetch', error: 'offline' }).text.includes('offline'));
  assert(!applyStatus(undefined).ok);
});

// ---- report ---------------------------------------------------------------------------------
await Promise.all(pending);
const out = document.getElementById('out');
for (const r of results) {
  const tr = document.createElement('tr');
  for (const [cls, txt] of [[r.ok ? 'pass' : 'fail', r.ok ? 'PASS' : 'FAIL'], ['', r.name], ['', r.msg || '']]) {
    const td = document.createElement('td');
    if (cls) td.className = cls;
    td.textContent = txt;
    tr.append(td);
  }
  out.append(tr);
}
const failed = results.filter((r) => !r.ok).length;
const sum = document.getElementById('sum');
sum.textContent = `${results.length - failed} / ${results.length} passed`;
sum.className = failed ? 'fail' : 'pass';
/** @type {any} */ (window).testResults = { total: results.length, failed, results };
