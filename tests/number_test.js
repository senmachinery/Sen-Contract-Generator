/* New contract numbers around 1 January, on the REAL backend code (read only) in the fake Apps Script of Tools/crm-pay/tests. Invented rows only; nothing real is called.
   TZ=Asia/Singapore node tests/number_test.js [backend folder]        TZ = the zone in appsscript.json: Apps Script's Date uses it. */
'use strict';
process.env.BACKEND_DIR = (process.argv[2] || 'C:/Users/user/sen-backend-clasp').replace(/[\\/]*$/, '/');
const T = process.env.MOCK_DIR || 'C:/Users/user/Tools/crm-pay/tests/', { makeEnv } = require(T + 'gas_mock'), fixtures = require(T + 'fixtures'), fs = require('fs'), os = require('os'), path = require('path');
const D = process.env.BACKEND_DIR, zone = JSON.parse(fs.readFileSync(D + 'appsscript.json', 'utf8')).timeZone;
let src = ['Code.js', 'Auth.js', 'Sales.js', 'Agent.js', 'Invoice.js', 'FollowDay.js', 'Leads.js'].map(f => fs.readFileSync(D + f, 'utf8')).join('\n;\n');
const KEY = 'f'.repeat(48);   // the real keys never reach the test
[[/const API_TOKEN = '([0-9a-f]+)'/, KEY], [/const AGENT_SCOPE = \{\s*'([0-9a-f]+)'/, 'a1'.repeat(16)], [/const SITE_INQUIRY_TOKEN = '([0-9a-f]+)'/, 'e'.repeat(48)]].forEach(([re, k]) => { const m = src.match(re); if (!m) throw new Error('key line not found'); src = src.split(m[1]).join(k); });
const file = path.join(os.tmpdir(), 'number_test_' + process.pid + '.js'); fs.writeFileSync(file, src); process.on('exit', () => fs.unlinkSync(file));
let ok = 0, bad = 0;
function is(name, got, want) { const g = JSON.stringify(got), w = JSON.stringify(want); if (g === w) { ok++; console.log('  PASS ' + name); } else { bad++; console.log('  FAIL ' + name + '\n       got  ' + g + '\n       want ' + w); } }
const row = (no, rid) => [no, '2026-11-01', 'TULIP CO', 'Sen FX-330', 'MYR', 1, 'Quotation Sent', 'NR', '', '', '', 'Max', rid === undefined ? 'r_' + no : rid];
function env(at, more, q) { const f = fixtures(); f.Contracts = [f.Contracts[0], row('SEN/SC/NR/25-2035'), row('SEN/SC/NR/26-0817'), row('SEN/SC/NR/26-3131'), row('SEN/SC/NR/26-3130(B)')].concat((more || []).map(x => Array.isArray(x) ? x : row(x))); f.Quotations = [f.Quotations[0], row('SEN/Q/NR/26-3090')].concat((q || []).map(x => row(x))); return makeEnv(file, f, { props: { AUTH_MODE: 'both', AUTH_SECRET: '0'.repeat(64) }, now: at }); }
const next = (e, t) => e.get({ action: 'nextNo', admin: 'NR', doctype: t || 'SC', token: KEY }).next, save = (e, no, rid) => { const r = e.post({ token: KEY }, { action: 'save', record: { contractNo: no, recordId: rid, date: '2027-01-01', company: 'ROSE CO', machineTitle: 'Sen FX-330', currency: 'MYR', amount: 1, status: 'Quotation Sent', admin: 'NR' } }); return r.contractNo + (r.reassigned ? ' (moved)' : ''); };
const nos = e => e.rows('Contracts').slice(1).map(r => r[0]).filter(n => /27-/.test(n));
const EVE = '2026-12-31T15:59:00Z', NEW = '2026-12-31T16:01:00Z', S = 'SEN/SC/NR/';   // 23:59 and 00:01 in Malaysia

is('zone of the script is UTC+8 like Malaysia', [zone, new Date('2026-12-31T16:00:00Z').getHours()], ['Asia/Singapore', 0]);
is('31 Dec 23:59: next SC / Q', [next(env(EVE)), next(env(EVE), 'Q')], [3132, 3091]);
is('1 Jan 00:01: next SC / Q start at 1', [next(env(NEW)), next(env(NEW), 'Q')], [1, 1]);
is('SC and Q count apart', (e => [next(e), next(e, 'Q')])(env(NEW, [S + '27-0004'], ['SEN/Q/NR/27-0009'])), [5, 10]);
is('(B), (A) and (Actual) do not disturb the count', next(env(NEW, [S + '27-0002(B)', S + '27-0002 (Actual)', S + '27-0001'])), 3);
is('another prefix (GGL) shares the count', next(env(NEW, ['SEN/SC/GGL/27-0006'])), 7);
{ const e = env(NEW); is('first save of the year keeps 27-0001', save(e, S + '27-0001', 'a'), S + '27-0001');
  is('second person with the same number gets 27-0002, four digits', save(e, S + '27-0001', 'b'), S + '27-0002 (moved)');
  is('a third one who already had 27-0002 in the form gets 27-0003', save(e, S + '27-0002', 'c'), S + '27-0003 (moved)');
  is('no two rows with one number', nos(e), [S + '27-0001', S + '27-0002', S + '27-0003']);
  is('saving again keeps the number', save(e, S + '27-0001', 'b'), S + '27-0002 (moved)'); is('next number after that', next(e), 4); }
{ const e = env(NEW); is('(B) of a 2026 contract made in 2027 stays 26', save(e, S + '26-0817(B)', 'v'), S + '26-0817(B)'); is('  and 2027 still starts at 1', next(e), 1); }
{ const e = env(NEW); is('a 2026 number that is taken moves within 2026', save(e, S + '26-3131', 'z'), S + '26-3132 (moved)'); is('  and 2027 still starts at 1', next(e), 1); }
is('27-0817 is not 26-0817', (e => [save(e, S + '27-0817', 'n'), e.rows('Contracts').filter(r => /-0817$/.test(r[0])).map(r => [r[0], r[2]])])(env(NEW)), [S + '27-0817', [[S + '26-0817', 'TULIP CO'], [S + '27-0817', 'ROSE CO']]]);
{ const e = env(NEW, [], []); e.post({ token: KEY }, { action: 'save', record: { contractNo: 'SEN/Q/NR/27-0001', recordId: 'q1', company: 'ROSE CO', status: 'Price List' } }); const r = e.post({ token: KEY }, { action: 'save', record: { contractNo: 'SEN/Q/NR/27-0001', recordId: 'q2', company: 'ROSE CO', status: 'Price List' } }); is('Q series: the same on a clash', r.contractNo, 'SEN/Q/NR/27-0002'); }
console.log(ok + ' passed, ' + bad + ' failed'); process.exit(bad ? 1 : 0);
