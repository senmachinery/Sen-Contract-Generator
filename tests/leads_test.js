// A website form that came after the radar looked is a new question: it must show as waiting, also when the same person was marked Replied or Not a lead before.
// Run: node tests/leads_test.js
const fs = require('fs'), path = require('path'), src = fs.readFileSync(path.join(__dirname, '..', 'day-list.js'), 'utf8');
const body = src.slice(src.indexOf('function ldCards_()'), src.indexOf('function ldWaiting_()')), H = 3600e3, now = Date.now();
const run = (list, marks, inqs) => new Function('LEADS', 'INQUIRIES_STATE', 'TASKS_STATE', 'localISO', 'daysAgo', body + ';return ldCards_();')(
  { list, marks, replied: {} }, { inquiries: inqs }, { loaded: true }, d => d.toISOString().slice(0, 10), s => Math.floor((now - Date.parse(s)) / 86400e3));
const P = x => Object.assign({ id: 'L1', name: 'A', company: '', channels: ['WhatsApp'], group: 'lead', state: 'open', since: now - 72 * H, last: now - 72 * H, at: 0, phone: '60123456789', mail: 'a@example.com', refs: [] }, x);
const I = (no, ago, x) => Object.assign({ tempNo: no, customer: 'A', machine: 'FX', email: 'a@example.com', tel: '', converted: false, source: '', _task: { createdAt: new Date(now - ago).toISOString() } }, x);
let bad = 0;
const ok = (c, m) => { if (!c) { bad++; console.log('FAIL', m); } };
const sec = (r, no) => (r.find(c => c.keys.includes(no)) || {}).sec;
const L = (p, h) => ({ readAt: now - (h || 10) * H, items: [P(p)], web: {} });
ok(sec(run(L({ state: 'replied', at: now - 20 * H }), {}, [I('N1', H)]), 'N1') === 'lead', 'new form after an automatic Replied');
ok(sec(run(L({}), { L1: { s: 'replied', at: now - 5 * H } }, [I('N2', H)]), 'N2') === 'lead', 'new form after a pressed Replied');
ok(sec(run(L({ state: 'notlead', at: now - 48 * H, mail: '' }), {}, [I('N3', H, { email: '', tel: '+60 12-345 6789' })]), 'N3') === 'lead', 'new form after Not a lead');
ok(sec(run(L({}), {}, [I('N4', H, { _task: {} })]), 'N4') === 'lead' && run(L({}), {}, [I('N4', H, { _task: {} })]).length === 2, 'unknown time stays its own card');
ok(run(L({}), {}, [I('N5', 50 * H)]).length === 1, 'an older form of the same person is one card');
ok(run(L({ refs: ['N6'] }), {}, [I('N6', H)]).length === 1, 'a form the radar knows is one card');
console.log(bad ? bad + ' failed' : 'leads_test: 6 passed, 0 failed'); process.exit(bad ? 1 : 0);
