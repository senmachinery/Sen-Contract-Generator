/* Sen home.js v1.3 (2026-12-29): "Money came in", "Waiting for money" and "Not matched yet" take the place of "Payments to record" (Money.js). v1.2 (2026-12-28): "Invoices" (Add invoice, how many this month) for the person who types them. v1.1 (2026-12-28) - what home.html shows, by account. v1.1: "Waiting for your reply" says who is waiting; the reply is written in Jarvis. Loaded after auth.js, auth-page.js, shell.js and day-list.js.
 * The follow-up list and the people waiting are day-list.js (the same as in the CRM): this file only draws them shorter. Global names on purpose:
 * day-list.js calls the page's $, apiGet, apiPostStrict, escapeHtml, jsArg, showToast, localISO, toIsoDate, daysAgo, fu5Box_, fu5Seen_ and ldShow_. */
'use strict';
const $ = id => document.getElementById(id), S = window.Sen;
const escapeHtml = s => String(s == null ? '' : s).replace(/[&<>"']/g, ch => '&#' + ch.charCodeAt(0) + ';'), jsArg = v => escapeHtml(JSON.stringify(String(v == null ? '' : v)));
const toIsoDate = S.iso, localISO = d => (d || new Date()).toLocaleDateString('en-CA', { timeZone: 'Asia/Kuala_Lumpur' });
const daysAgo = v => { const d = S.iso(v); return d ? Math.round((Date.parse(S.today()) - Date.parse(d)) / 86400000) : null; };
async function apiGet(action, params) { return Auth.get(action, params); }
async function apiPostStrict(action, data) {
  const j = await Auth.post(action, data);
  if (!j || j.error || j.ok === false) throw new Error(j ? Auth.message(j) : 'Not saved (no reply from the server)');
  return j;
}
let _toast = 0;
function showToast(msg, type, ms) { const t = $('toast'); t.textContent = msg; t.className = 'show ' + (type || ''); clearTimeout(_toast); _toast = setTimeout(() => { t.className = ''; }, ms || 3000); }

const N = () => S.phone() ? 3 : 5;
const OPEN = {}, ALL = {}, TAP = {};   // rows shown in full; lists shown in full; when a row was last pressed
const days = n => n < 1 ? 'today' : n === 1 ? '1 day' : n + ' days';
// A second press right after the first one does nothing (a double press must not copy, record or undo twice)
function once(key, fn) { return () => { if (Date.now() - (TAP[key] || 0) < 900) return; TAP[key] = Date.now(); fn(); }; }
function block(id, title) {   // a heading (one thing may stand on its right) and the box that holds the list
  const b = S.el('section'), h = S.add(S.el('div', 'p-h'), S.el('h2', null, title)), c = S.el('div', 'p-c'); b.id = id; h.id = id + '-h'; c.id = id + '-c';
  c.appendChild(S.el('div', 'p-note', 'Loading…')); return S.add(b, h, c);
}
function headRight(id, node) { const h = $(id + '-h'); while (h.children.length > 1) h.lastChild.remove(); if (node) h.appendChild(node); }
function note(text, cls) { return S.el('div', cls || 'p-note', text); }
function problem(text, again) { const d = note('Could not load this list: ' + text + ' ', 'p-note p-bad'); if (again) d.appendChild(S.button('p-a', 'Try again', again)); return d; }

// ---------- Follow up today ----------
let fuOrder = [];
function fu5Box_() { const c = $('fu-c'); if (!c) return null; c.id = 'fu5'; return c; }
function fu5Seen_() {}
function fuParts(x) {   // "Acme · FX-330 · MYR 185,000（26-9001）" → who, and the rest without the number
  const p = String(x.line || '').split(' · '), d = /(\d+)\s*(?:天|days?)/.exec(x.why || '');
  return [p[0] || x.customer, p.slice(1).join(' · ').replace(/\s*[（(][^（）()]*\d{2}-\d+[^（）()]*[）)]\s*$/, '') + (d ? ' · ' + days(+d[1]) : '')];
}
// Takes the place of the long card of day-list.js on this page
fu5Render = function () {
  const box = $('fu5') || fu5Box_(); if (!box) return; S.clear(box);
  const list = FU5.items || [], left = list.filter(x => !x.done).length, keys = list.map(x => x.key);
  if (FU5.err) box.appendChild(problem(FU5.err, fu5Load));
  headRight('fu', null);
  if (!list.length) { if (!FU5.err) box.appendChild(note(FU5.items ? 'Nobody to follow up today.' : 'No list yet today. It comes on working days at about 08:25.')); return; }
  // What is left comes first. The order stays as it is while the page is open: a row must not move under the finger.
  if (keys.slice().sort().join() !== fuOrder.slice().sort().join()) fuOrder = list.filter(x => !x.done).concat(list.filter(x => x.done)).map(x => x.key);
  let n = 0; const shown = ALL.fu ? fuOrder : fuOrder.filter(k => fu5Item_(k).done ? n < N() : n++ < N());
  if (shown.length < list.length) headRight('fu', S.button('', left + ' left · All ' + list.length, () => { ALL.fu = true; fu5Render(); }));
  else headRight('fu', S.el('span', null, left ? left + ' left' : 'All done'));
  shown.forEach(k => {
    const x = fu5Item_(k), st = FU5.st[k] || {}, [who, what] = fuParts(x), wrap = S.el('div', 'fu5-i'); wrap.dataset.k = k;
    const tx = S.button('p-tx', null, () => { OPEN[k] = !OPEN[k]; fu5Render(); }); tx.setAttribute('aria-expanded', String(!!OPEN[k])); tx.setAttribute('aria-label', who + ': show the message');
    S.add(tx, S.el('span', 'p-t', who), S.el('span', 'p-m', what), x.warn && !x.done ? S.el('span', 'p-m w p-bad', 'Check before sending: ' + x.warn) : null);
    const r = S.add(S.el('div', 'p-row'), tx); wrap.appendChild(r);
    if (x.done) r.appendChild(S.el('span', 'p-ok', 'Done'));
    else if (!x.draft) r.appendChild(S.el('span', 'p-g', 'No message'));
    else {
      const fail = st.s === 'fail', b = S.button('p-b k', fail ? 'Retry' : st.s === 'busy' ? 'Copied…' : 'Copy', once(k, () => fail ? fu5Record(k) : fu5Copy(k)));
      b.disabled = st.s === 'busy'; b.setAttribute('aria-label', b.textContent + ': ' + who); r.appendChild(b);
      if (fail) wrap.appendChild(S.el('div', 'p-more p-bad', 'Copied, but not recorded: ' + st.msg));
      if (st.s === 'manual') {
        const ta = S.el('textarea'); ta.readOnly = true; ta.rows = 5; ta.value = x.draft;
        wrap.appendChild(S.add(S.el('div', 'p-more'), S.el('div', 'p-bad', 'Copying was refused, so nothing was recorded. Select the text and copy it, or press Copy again.'), ta));
      }
    }
    if (x.done || OPEN[k]) {
      const m = S.el('div', 'p-more'); wrap.appendChild(m);
      if (OPEN[k]) S.add(m, S.el('div', 'p-m w', x.line), x.why ? S.el('div', 'p-m w', x.why) : null, x.draft ? S.el('div', 'p-d', x.draft) : null, x.to || x.zh ? S.el('div', 'p-m w', [x.to && 'Send to ' + x.to, x.zh].filter(Boolean).join(' · ')) : null);
      if (x.done) {
        const u = S.button('p-a', 'Undo', once(k, () => fu5Undo(k))); u.disabled = st.s === 'busy';
        const line = S.add(S.el('div', 'p-ln'), S.el('span', 'p-m', 'Followed up ' + fu5Time_(x.done.at) + (x.done.via === 'Jarvis' ? ' in Jarvis' : '')), u);
        if (OPEN[k] && x.draft) line.appendChild(S.button('p-a', 'Copy again', once(k, () => fu5Copy(k))));
        m.appendChild(line);
      }
    }
    box.appendChild(wrap);
  });
};

// ---------- Waiting for your reply ----------
// v1.1: Max answers in Jarvis (it shows the whole chat and notes that he answered), so there is no Copy here. The address of Jarvis is not in this public
// file: it comes with the list, for an admin only (backend Leads.js). Without it, or for a website form that is not on the radar yet: Open, as before.
let taskErr = false;
function jarvis_(c) { const u = (LEADS.list || {}).jarvis; return c.p && /^https:\/\/[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net$/.test(u || '') ? u + '/?wait=' + encodeURIComponent(c.p.id) : ''; }
async function loadTasks() {
  try { const r = await apiGet('crm_getTasks'); if (!r || r.error || r.ok === false) throw new Error('refused'); TASKS_STATE.tasks = r.tasks || []; TASKS_STATE.loaded = true; taskErr = false; rebuildInquiriesFromTasks(); }
  catch (e) { taskErr = true; }   // said on the page below
  ldShow_();
}
function ldShow_() {
  const box = $('wait-c'); if (!box) return;
  if (!LEADS.err && (!LEADS.ok || !(TASKS_STATE.loaded || taskErr))) return;   // still loading
  S.clear(box);
  const L = LEADS.list, last = c => (c.p && c.p.last) || c.since, all = ldWaiting_().sort((a, b) => (a.sec === b.sec ? 0 : a.sec === 'lead' ? -1 : 1) || last(b) - last(a));
  const bad = LEADS.err ? 'Could not load the newest list: ' + LEADS.err : !L ? 'WhatsApp, Facebook, Instagram and e-mail are missing: only website enquiries are here.' : Date.now() - L.readAt > LD_OLD_MS ? 'This list is old (read ' + S.day(new Date(L.readAt).toISOString()) + '): newer messages are not here.' : taskErr ? 'Website enquiries could not be read: there may be more.' : '';
  if (LEADS.err && !LEADS.ok) { box.appendChild(problem(LEADS.err, () => { leadsLoad(); loadTasks(); })); headRight('wait', S.link('', 'All enquiries', 'crm-c.html#inquiries')); return; }
  headRight('wait', S.link('', all.length > N() ? 'All ' + all.length : 'All enquiries', 'crm-c.html#inquiries'));
  if (bad) box.appendChild(note(bad, 'p-note p-bad'));
  if (!all.length) box.appendChild(note('Nobody is waiting.'));
  all.slice(0, N()).forEach(c => {
    const k = 'L' + c.key, p = c.p || {}, wrap = S.el('div'), tx = S.button('p-tx', null, () => { OPEN[k] = !OPEN[k]; ldShow_(); }), who = c.name + (c.country ? ' · ' + c.country : '');
    tx.setAttribute('aria-expanded', String(!!OPEN[k])); S.add(tx, S.el('span', 'p-t', who), S.el('span', 'p-m', [c.want, days(c.days)].filter(Boolean).join(' · ')));
    const j = jarvis_(c), b = j ? S.link('p-b k', 'Reply in Jarvis', j) : S.link('p-b', 'Open', 'crm-c.html#inquiries');
    if (j) { b.target = '_blank'; b.rel = 'noopener noreferrer'; }
    b.setAttribute('aria-label', b.textContent + ': ' + c.name);
    wrap.appendChild(S.add(S.el('div', 'p-row'), tx, b));
    if (OPEN[k]) wrap.appendChild(S.add(S.el('div', 'p-more'), S.el('div', 'p-m w', [p.company !== c.name && p.company, (p.channels || ['Website']).join(' + ')].filter(Boolean).join(' · ')), p.said ? S.el('div', 'p-m w', p.said) : null, S.link('p-a', 'Open in All enquiries', 'crm-c.html#inquiries')));
    box.appendChild(wrap);
  });
}

// ---------- Money ----------
// What is still to come in: the next step of each signed contract, and open invoices. No counts, no days: a line is there or it is not.
function drawMoney(r) {
  const box = S.clear($('mny-c')), l = r.waiting || [], n = S.phone() ? 5 : 10, um = r.unmatched || [];
  headRight('mny', l.length > n && !ALL.mny ? S.button('', 'All', () => { ALL.mny = true; drawMoney(r); }) : null);
  if (!l.length) box.appendChild(note('No payments expected right now.'));
  l.slice(0, ALL.mny ? l.length : n).forEach(x => {
    const no = x.contractNo || x.invoiceNo, right = x.amount ? S.el('span', 'p-n', S.money(x.currency, x.amount)) : S.el('span', 'p-g', 'Not clear');
    const text = [x.contractNo ? S.shortNo(no) : '', x.amount ? x.label : x.note, x.amount && x.contractNo && !x.invoices && x.note && x.label !== 'Full payment' ? x.note.toLowerCase() : '', x.invoices ? (x.invoices.length > 1 ? 'invoices ' : 'invoice ') + x.invoices.join(', ') : '', !x.contractNo && (x.contracts || []).length ? x.contracts.map(S.shortNo).join(', ') : ''];
    const row = S.row(x.customer, text.filter(Boolean).join(' · '), right, 'money.html?for=' + encodeURIComponent(no)); if (!x.amount) row.querySelector('.p-m').classList.add('w'); box.appendChild(row);
  });
  drawUnmatched(um);
}
// Money whose contract is not known yet, or is not in the CRM any more. Max gets it too, only when there is some.
function drawUnmatched(um) {
  const u = S.clear($('unm-c')); $('unm').hidden = !um.length;
  um.forEach(x => { const gone = (x.parts || []).filter(p => p.lost)[0], n = gone ? gone.amount : x.left, b = S.link('p-b', 'Find', 'money.html?id=' + encodeURIComponent(x.id)); b.setAttribute('aria-label', 'Find the contract for ' + S.money(x.currency, n)); const row = S.row(S.money(x.currency, n) + ' · ' + S.day(x.date), gone ? 'Was for ' + [gone.customer, S.shortNo(gone.contractNo || gone.invoiceNo)].filter(Boolean).join(' ') + ', which is not in the CRM any more' : (x.left < x.amount ? 'The rest of ' + S.money(x.currency, x.amount) + ' · ' : '') + (x.name ? 'Name on slip: ' + x.name : 'No name on the slip'), b); if (gone) row.querySelector('.p-m').classList.add('w'); u.appendChild(row); });
}
// Max: also one quiet line when other accounts can open the contract Sheet, because the payments are in it
function loadUnmatched() {
  apiGet('mon_home', { sheet: '1' }).then(r => {
    r = r || {}; const s = $('sheet');
    if (s && r.sheet) { s.hidden = false; s.textContent = 'The contract Sheet is shared with ' + (r.sheet === 1 ? 'another account' : r.sheet + ' other accounts') + '. They can read the payments in it. To change this: open the Sheet, Share.'; }
    if (r.ok === true) drawUnmatched(r.unmatched || []); else if (r.code === 'MONEY_BAD') { $('unm').hidden = false; failed('unm', Auth.message(r), loadUnmatched); }
  }, () => {});
}
let mnyMore = 0;
function loadMoney() { S.read('mon_home', 0, r => { drawMoney(r); if (r.later && mnyMore++ < 6) loadMoney(); }, text => { $('unm').hidden = true; failed('mny', text, loadMoney); }); }

// ---------- Invoices ----------
const LISTEN = [];   // what to draw from the invoice list
function failed(id, text, again) { const c = $(id + '-c'), old = c.querySelector('.p-bad'); if (old) old.remove(); if (c.querySelector('.p-note')) S.clear(c); c.insertBefore(problem(text, again), c.firstChild); }
function drawMonths(r) {
  const box = S.clear($('mon-c')), t = S.today(), y = +t.slice(0, 4), m = +t.slice(5, 7) - 1;
  for (let i = 0; i < 2; i++) {
    const d = new Date(Date.UTC(y, m - i, 1)), k = d.toISOString().slice(0, 7), n = (r.invoices || []).filter(x => String(x.date).slice(0, 7) === k && !x.void).length;
    box.appendChild(S.row(d.toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }), n ? n + (n === 1 ? ' invoice' : ' invoices') : 'None yet'));
  }
}
function loadInvoices(ids) { S.read('inv_list', 0, r => LISTEN.forEach(f => f(r)), text => ids.forEach(id => failed(id, text, () => loadInvoices(ids)))); }

// ---------- Contracts ----------
function drawContracts(r) {
  const box = S.clear($('con-c')), all = S.contracts(r.contracts), n = S.phone() ? 5 : 8;
  headRight('con', S.link('', 'All', 'crm-c.html#customers'));
  if (!all.length) box.appendChild(note('No quotes or contracts yet.'));
  all.slice(0, n).forEach(c => box.appendChild(S.row(c.company, [S.shortNo(c.contractNo), c.machineTitle, S.money(c.currency, c.amount)].filter(Boolean).join(' · '), 'Open', once('C' + c.contractNo, () => S.openContract(c.contractNo)))));
}
function loadContracts() { S.read('crm_getAllContracts', 30000, drawContracts, text => failed('con', text, loadContracts)); }

// ---------- by account ----------
let drawnFor = '';
function draw(u, pages) {
  const me = u;
  const day = u.role === 'admin' && u.readOnly !== true, inv = u.role !== 'admin' && pages.includes('invoices'), pay = inv && u.canRecordPayments === true, rec = inv && u.canRecordInvoices === true, key = [u.uid, u.role, day, pay, rec, SenBank.may(u), pages.join()].join('|');
  if (key === drawnFor) return; drawnFor = key;
  const main = S.clear($('main')), parts = [], load = [];
  if (day) {
    const u = block('unm', 'Not matched yet'); u.hidden = true;
    const cash = S.el('section'), sh = S.el('p', 'p-m w'); cash.id = 'cash'; sh.id = 'sheet'; sh.hidden = true;
    parts.push(block('fu', 'Follow up today'), S.add(S.el('div'), cash, block('wait', 'Waiting for your reply'), u, sh)); load.push(fu5Load, leadsLoad, loadTasks, loadUnmatched, () => SenBank.cash(cash));
  }
  LISTEN.length = 0; const ids = [];
  if (pay) {
    const b = block('mny', 'Waiting for money'), u = block('unm', 'Not matched yet'), s = S.el('div'); u.hidden = true;
    const old = S.el('section'); old.id = 'old';
    const bank = u2 => { if (SenBank.may(u2)) { const x = S.el('section'); x.id = 'bank'; s.appendChild(x); load.push(() => SenBank.home(x)); } };
    parts.push(S.add(s, S.link('p-b x', 'Money came in', 'money.html'), b, old, u)); bank(me); load.push(loadMoney, () => SenOld.start(old, { changed: loadMoney }));
  }
  if (rec) { const b = block('mon', 'Invoices'); b.appendChild(S.link('p-b x', 'Add invoice', 'invoices.html')); parts.push(b); LISTEN.push(drawMonths); ids.push('mon'); }
  if (ids.length) load.push(() => loadInvoices(ids));
  if (!day && !pay && !rec) {
    const agent = u.role === 'agent', b = block('con', agent ? 'Your contracts' : 'Latest quotes and contracts');
    if (!agent && pages.includes('generator')) b.insertBefore(S.link('p-b x', 'New quote or contract', 'generator.html'), b.firstChild);
    parts.push(b); load.push(loadContracts);
  }
  main.className = parts.length > 1 ? 'p-two' : ''; if (parts.length === 1) parts[0].className = 'p-one';
  parts.forEach(p => main.appendChild(p)); load.forEach(f => f());
}
(function () {
  if (SenPage.mode() === 'legacy') { location.replace('crm-c.html'); return; }   // an old-key device keeps the CRM as it was
  if (SenPage.mode() !== 'session') return;   // on the way to sign in
  const u = Auth.user(), p = Auth.knownPages();
  if (u && p.length) draw(u, p); else $('main').appendChild(note('Loading…'));
  SenPage.ready.then(r => draw(r.user, r.pages));
  setTimeout(() => { if (!drawnFor) S.clear($('main')).appendChild(note('Cannot reach the server. Check your connection and reload this page.', 'p-note p-bad')); }, 25000);
})();
