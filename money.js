/* Sen money.js v1.1 (2026-12-30: the bank balance stands at the top, bank.js) v1.0 (2026-12-29) - money.html: one line of the bank is typed once; the page finds the contract or invoice it is for, one press says yes.
 *   money.html                 a new one            money.html?for=<contract or invoice no.>   from a line of "Waiting for money"
 *   money.html?id=<receipt>    one that is not matched yet, or one to look at
 * Backend: Money.js (v11.27), which decides who may and checks everything again. Every saving carries its own id: pressing twice, or again after a lost answer, never
 * records money twice. Nothing is deleted: Undo keeps the line with who and why. Everything goes on screen with textContent. */
(function () {
  'use strict';
  var S = window.Sen, A = window.Auth, main = document.getElementById('main'), Q = new URLSearchParams(location.search);
  var CURS = ['MYR', 'USD', 'SGD'], WHY = ['Wrong amount or date', 'Entered twice', 'It never came in', 'Payment came back', 'Other'], CAP = { MYR: 150, USD: 60, SGD: 60 };   // CAP: as in Money.js
  var UNSURE = 'Not sure if it saved (no clear answer). Please press the button again: nothing is recorded twice.';
  var F, rec = null, fits = null, view = 'fit', found = null, pick = null, said = null, list = null, listErr = '', all = false, open = {}, busy = false, seq = 0, timer = 0, U = {}, want = '', aim = null, older = false, old = null, bank = null, bankAt = null;
  // rec = the saved receipt that is being matched (null: a new one); said = what the last press did; pick = the contract chosen by hand

  /* ---------- helpers ---------- */
  function newId() { var a = new Uint8Array(12); crypto.getRandomValues(a); return Array.prototype.map.call(a, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }
  function num(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }   // commas only where thousands have them
  function r2(n) { return Math.round(n * 100) / 100; }
  function m(cur, n) { return cur + ' ' + Number(n).toLocaleString('en-US', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }); }
  function plain(n) { return Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function who(x) { return [x.customer, x.contractNo ? S.shortNo(x.contractNo) : x.invoiceNo].filter(Boolean).join(' · '); }
  function api(method, action, data) {
    return (method === 'GET' ? A.get(action, data) : A.post(action, data)).then(function (r) { if (!r || r.ok !== true) { var e = new Error(A.message(r)); e.code = r && r.code; e.json = r || {}; throw e; } return r; });
  }
  function isAuth(e) { return /^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || ''); }
  function lost(e) { return !e.json || e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER'; }
  function blank() { return { amount: '', cur: '', date: S.today(), name: '', rid: newId() }; }
  function have() { return rec ? { cur: rec.currency, n: rec.left } : { cur: F.cur, n: num(F.amount) }; }
  function box(rows) { var c = S.el('div', 'p-c'); rows.forEach(function (r) { if (r) c.appendChild(r); }); return c; }
  function head(t, right) { return S.add(S.el('div', 'p-h'), S.el('h2', null, t), right); }
  function note(t, bad) { return S.el('div', 'p-note' + (bad ? ' p-bad' : ''), t); }
  function choose(items, first, label) { var s = S.el('select', 'p-in'), o = S.el('option', null, first); o.value = ''; s.appendChild(o); items.forEach(function (x) { s.appendChild(S.el('option', null, x)); }); s.setAttribute('aria-label', label); return s; }
  function field(label, node) { var l = S.el('label', 'p-lb'); return S.add(l, S.el('span', null, label), node); }

  /* ---------- finding ---------- */
  function look(soon) {   // which contract is it? asked again after every change of the amount, the currency or the name
    clearTimeout(timer); var h = have(), my = ++seq; fits = null;
    if (!(h.n > 0) || !h.cur) { drawFits(); return; }
    fits = 'wait'; drawFits();
    timer = setTimeout(function () { ask(my, h, 0); }, soon ? 0 : 450);
  }
  function ask(my, h, again) {
    api('GET', 'mon_fit', { amount: String(h.n), cur: h.cur, name: rec ? rec.name : F.name.trim() }).then(function (r) {
      if (my !== seq) return; fits = r; drawFits(); if (r.later && again < 5) ask(my, h, again + 1);   // large contract files are read a few at a time
    }, function (e) { if (my === seq && !isAuth(e)) { fits = { err: e.message }; drawFits(); } });
  }
  function drawFits() {
    var at = U.fits; if (!at) return; S.clear(at);
    if (view !== 'fit') { drawSearch(at); return; }
    if (!fits) return;
    var h = have(), l = fits.fits || [], c = S.el('div', 'p-c');
    if (fits === 'wait') { S.add(at, head('Is it this one?'), S.add(c, note('Looking…'))); return; }
    if (fits.err) { S.add(at, S.add(c, note('Could not look for the contract: ' + fits.err, true))); }
    else {
      l = l.slice(); if (aim && aim.currency === h.cur && aim.want === h.n) { l = l.filter(function (x) { return !(aim.contractNo ? x.contractNo === aim.contractNo : x.invoiceNo === aim.invoiceNo); }); l.unshift(Object.assign({}, aim, { fit: 2 })); }   // the line this page was opened from
      l.sort(function (a, b) { return is(b) - is(a); });
      l.forEach(function (x, i) {
        var less = x.want === null ? 0 : r2(x.want - h.n), t = x.fit === 2 ? x.label + ' · exactly ' + m(h.cur, h.n) : x.fit === 1 ? x.label + ' ' + m(h.cur, x.want) + ' · ' + m(h.cur, less) + ' less than expected' : 'Same name' + (x.left ? ' · still to pay ' + m(h.cur, x.left) : '');
        var b = S.button('p-b' + (i || !x.fit ? '' : ' k'), x.fit ? 'Yes' : 'Choose', function () { if (x.fit) yes(x, b); else take(x); }); b.setAttribute('aria-label', b.textContent + ': ' + who(x));
        var r = S.row(who(x), t, b); r.querySelector('.p-m').classList.add('w'); c.appendChild(r);
      });
      if (!l.length) c.appendChild(note(fits.later ? 'Still looking…' : 'No contract or invoice fits ' + m(h.cur, h.n) + '.'));
      S.add(at, head('Is it this one?'), c);
    }
    var acts = S.add(S.el('div', 'p-acts'), S.button('p-b', 'Search another', function () { view = 'search'; found = null; drawFits(); U.q.focus(); }), rec ? S.button('p-b', 'Leave it for now', function () { location.href = 'home.html'; }) : S.button('p-b', 'Not sure yet', function () { send(null); }));
    S.add(at, S.el('div', 'p-say'), acts, rec ? null : S.el('div', 'p-m w', 'Not sure? It is kept under “Not matched yet”, so nothing gets lost.')); U.say = at.querySelector('.p-say');
  }
  function is(x) { return want && (x.contractNo === want || x.invoiceNo === want) ? 1 : 0; }

  /* ---------- search another ---------- */
  function drawSearch(at) {
    if (pick) { drawPick(at); return; }
    var q = U.q = S.el('input', 'p-in'), c = U.res = S.el('div', 'p-c'); q.type = 'search'; q.placeholder = 'Customer, contract or invoice number'; q.setAttribute('aria-label', q.placeholder); q.value = (found && found.q) || ''; q.autocomplete = 'off';
    q.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { search(q.value.trim()); }, 400); });
    S.add(at, head('Which one is it?', S.button('', 'Back', function () { view = 'fit'; seq++; look(true); })), q, S.el('div', 'p-gap'), c); drawFound();
  }
  function search(q) {
    var my = ++seq; if (q.length < 3) { found = null; drawFound(); return; }
    found = { q: q, wait: true }; drawFound();
    api('GET', 'mon_find', { q: q }).then(function (r) { if (my === seq) { found = { q: q, r: r }; drawFound(); } }, function (e) { if (my === seq && !isAuth(e)) { found = { q: q, err: e.message }; drawFound(); } });
  }
  function left(x) { return x.marked ? 'marked paid' : x.left === null || x.left === undefined ? (x.paid ? 'paid ' + m(x.currency, x.paid) : m(x.currency, x.amount)) : x.left ? 'still to pay ' + m(x.currency, x.left) : 'paid in full'; }
  function drawFound() {
    var c = U.res, cur = have().cur; if (!c) return; S.clear(c); c.hidden = !found;
    if (!found) return;
    if (found.wait) { c.appendChild(note('Searching…')); return; }
    if (found.err) { c.appendChild(note('Could not search: ' + found.err, true)); return; }
    found.r.targets.forEach(function (x) {
      var ok = x.currency === cur, b = ok ? S.button('p-b', 'Choose', function () { take(x); }) : S.el('span', 'p-g', 'in ' + x.currency); if (ok) b.setAttribute('aria-label', 'Choose ' + who(x));
      c.appendChild(S.row(who(x), [x.title, left(x), x.dead ? x.status : ''].filter(Boolean).join(' · '), b));
    });
    if (!found.r.targets.length) c.appendChild(note('Nothing found for “' + found.q + '”.')); else if (found.r.more) c.appendChild(note('There are more. Please type a longer part of the name.'));
  }
  function take(x) { pick = x; view = 'search'; drawFits(); }
  function drawPick(at) {   // one contract, chosen by hand: how much of the money is for it
    var x = pick, h = have(), a = U.part = S.el('input', 'p-in'), b, rows = [S.row(who(x), [x.title, x.amount ? m(x.currency, x.amount) : ''].filter(Boolean).join(' · '))];
    if (x.paid !== undefined) rows.push(S.row('Paid', '', S.el('span', 'p-n' + (x.paid ? ' p-ok' : ''), m(x.currency, x.paid))));
    rows.push(S.row('Still to pay', x.not || (x.next && x.next.note ? x.next.note.charAt(0) + x.next.note.slice(1).toLowerCase() : ''), S.el('span', 'p-n', x.marked ? 'Marked paid' : x.left === null || x.left === undefined ? 'Not clear' : m(x.currency, x.left)))); rows[rows.length - 1].querySelectorAll('.p-m').forEach(function (n) { n.classList.add('w'); });
    a.inputMode = 'decimal'; a.autocomplete = 'off'; a.value = plain(x.left > 0 ? Math.min(x.left, h.n) : h.n);
    b = S.button('p-b x', 'Save', function () { var n = num(a.value); if (!(n > 0)) { tell('Please enter an amount above zero with at most two decimals.', true); return; } if (n > h.n) { tell('Only ' + m(h.cur, h.n) + ' came in.', true); return; } settle(x, n, b); });
    S.add(at, head('How much is for this one?', S.button('', 'Back', function () { pick = null; if (!found) view = 'fit'; drawFits(); })), box(rows), field('Amount for this one (' + h.cur + ')', a), b, U.say = S.el('div', 'p-say'));
  }

  /* ---------- saving ---------- */
  function tell(text, bad) { if (!U.say) return; S.clear(U.say); if (text) U.say.appendChild(S.el('div', 'p-note' + (bad ? ' p-bad' : ''), text)); U.say.scrollIntoView({ block: 'nearest' }); }
  function question(text, answers) {   // answers: [label, function]
    S.clear(U.say); var c = S.el('div', 'p-c p-ask'), a = S.el('div', 'p-stack'); U.say.setAttribute('role', 'alert');
    answers.forEach(function (x, i) { a.appendChild(S.button('p-b' + (i ? '' : ' k'), x[0], x[1])); }); a.appendChild(S.button('p-b', 'Cancel', function () { tell(''); }));
    S.add(U.say, S.add(c, S.el('div', 'p-m w', text), a)); U.say.scrollIntoView({ block: 'nearest' });
  }
  function yes(x, b) { settle(x, have().n, b); }
  function target(x, n) { var t = { amount: n }; if (x.invoiceNo) t.invoiceNo = x.invoiceNo; if (x.contractNo) t.contractNo = x.contractNo; return t; }
  function settle(x, n, b) {   // a little less than everything that is left: one plain question, never decided here
    var t = target(x, n), less = x.left > 0 ? r2(x.left - n) : 0, cur = have().cur;
    if (!(less > 0) || !(less <= CAP[cur] && less <= x.left * 0.15) || x.fit && x.want !== x.left) { send(t, b); return; }
    question(m(cur, less) + ' less than expected.', [['The customer still owes ' + m(cur, less), function () { send(t, b); }], ['Nothing more will come: bank charges', function () { t.shortBy = less; t.shortReason = 'Bank charges'; send(t, b); }]]);
  }
  function send(t, b, same) {
    if (busy) return; if (!rec && !fine()) return;
    var h = have(), body = rec ? { id: rec.id, requestId: rec.rid || (rec.rid = newId()), to: t } : { requestId: F.rid, amount: h.n, currency: h.cur, date: F.date, name: F.name.trim() };
    if (!rec && t) body.to = t; if (same) body.same = true;
    busy = true; lock(true); tell('Saving…');
    api('POST', rec ? 'mon_match' : 'mon_add', body).then(function (r) {
      busy = false; lock(false); forget(); said = { r: r.receipt, t: r.again ? 'It was saved before.' : 'Saved.' }; put(r.receipt); reset(r.receipt.left > 0 && r.receipt.parts.length ? r.receipt : null); if (bankAt) bankAt.load(); window.scrollTo(0, 0);
    }, function (e) {
      busy = false; lock(false); if (isAuth(e)) return;
      if (lost(e)) { tell(UNSURE, true); return; }
      if (e.code === 'SAME_AGAIN') { question(e.message, [['Yes, it came in twice', function () { send(t, b, true); }]]); return; }
      if (e.code === 'CONFIRM_STATUS') { question(e.message, [['Yes, it is for this one', function () { t.sure = true; send(t, b, same); }]]); return; }
      if (e.code === 'CONFIRM_OVER') {
        var l = e.json.left, a = l > 0 ? [['Use ' + m(h.cur, l) + ' here, keep the rest for another', function () { t.amount = l; send(t, b, same); }]] : []; a.push(['All of it is for this one', function () { t.overBy = e.json.over; send(t, b, same); }]); question(e.message, a); return;
      }
      if (e.code === 'ALREADY_SAVED') { if (rec) rec.rid = newId(); else F.rid = newId(); }
      if (e.json.receipt) { put(e.json.receipt); if (rec) { rec = e.json.receipt; if (!rec.left) { said = { r: rec, t: 'Nothing was saved. ' + e.message }; reset(null); return; } } }
      tell('Not saved: ' + e.message, true);
    });
  }
  function fine() {
    var t = !(num(F.amount) > 0) ? 'Please enter the amount, like 30,000.00.' : !F.cur ? 'Please choose the currency.' : !/^\d{4}-\d\d-\d\d$/.test(F.date) ? 'Please enter the date in the bank.' : F.date > S.today() ? 'The date in the bank cannot be in the future.' : '';
    if (t) tell(t, true); return !t;
  }
  function lock(on) { main.querySelectorAll('button,input,select').forEach(function (x) { x.disabled = on; }); }
  function forget() { try { sessionStorage.removeItem('sen_q_mon_home'); } catch (e) {} }   // Home must not show the old list first
  function put(r) { if (!list) return; list = list.filter(function (x) { return x.id !== r.id; }).concat([r]).sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : a.at < b.at ? 1 : -1; }); }
  function reset(next) { rec = next; if (rec) rec.rid = newId(); F = blank(); view = 'fit'; pick = found = null; fits = null; want = ''; aim = null; history.replaceState(null, '', location.pathname); draw(); if (rec) look(true); }

  /* ---------- recorded ---------- */
  function usedFor(r) { return r.undone ? 'Undone: ' + r.undone.why : r.parts.length ? r.parts.map(function (p) { return p.lost ? S.shortNo(p.contractNo || p.invoiceNo) + (p.customer ? ' ' + p.customer : '') + ' (not in the CRM any more)' : [p.customer, p.contractNo ? S.shortNo(p.contractNo) : '', p.invoiceNo].filter(Boolean).join(' '); }).join(' + ') : r.name ? 'Name on slip: ' + r.name : 'No name on the slip'; }
  function item(r) {
    var w = S.el('div'), k = r.id, lostOne = !r.undone && r.parts.some(function (p) { return p.lost; }), right = r.undone ? S.el('span', 'p-g', 'Undone') : lostOne && !(r.left > 0) ? S.button('p-b', 'Find', function () { open[k] = true; drawList(); }) : r.left > 0 ? S.button('p-b', 'Find', function () { said = null; reset(r); window.scrollTo(0, 0); }) : S.el('span', 'p-ok', 'Matched');
    var tx = S.button('p-tx', null, function () { open[k] = !open[k]; drawList(); }); tx.setAttribute('aria-expanded', String(!!open[k])); if (right.tagName === 'BUTTON') right.setAttribute('aria-label', 'Find the contract for ' + m(r.currency, r.amount));
    w.appendChild(S.add(S.el('div', 'p-row'), S.add(tx, S.el('span', 'p-t' + (r.undone ? ' p-off' : ''), m(r.currency, r.amount) + ' · ' + S.day(r.date)), S.el('span', 'p-m', usedFor(r))), right));
    if (open[k]) w.appendChild(more(r));
    return w;
  }
  function more(r) {   // who and when; Undo, part by part or all of it
    var d = S.el('div', 'p-more'), t = new Date(r.at); d.appendChild(S.el('div', 'p-m w', 'Recorded by ' + r.by + (isNaN(t) ? '' : ', ' + S.day(r.at) + ' ' + t.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kuala_Lumpur' })) + (r.name && r.parts.length ? ' · Name on slip: ' + r.name : '')));
    r.parts.forEach(function (p) {
      d.appendChild(S.add(S.el('div', 'p-ln'), S.el('span', 'p-who', m(r.currency, p.amount) + ' · ' + [p.customer, p.contractNo ? S.shortNo(p.contractNo) : '', p.invoiceNo].filter(Boolean).join(' · ') + (p.short ? ' · closed, ' + m(r.currency, p.short) + ' less: ' + p.reason : '')), r.undone ? null : S.button('p-a', 'Wrong contract', function () { undo(d, r, p); })));
    });
    if (!r.undone) d.appendChild(S.button('p-a', 'Undo this payment', function () { undo(d, r); })); else d.appendChild(S.el('div', 'p-m w', 'Undone by ' + r.undone.by + ', ' + S.day(r.undone.at) + ': ' + r.undone.why));
    return d;
  }
  function undo(d, r, p) {
    var old = d.querySelector('.p-stack'); if (old) old.remove();
    var why = choose(p ? ['Wrong contract or invoice'] : WHY, 'Why?', 'Why is it undone'), err = S.el('div', 'p-bad'), b = S.button('p-b k', p ? 'Choose another contract' : 'Undo this payment', function () {
      if (!why.value) { err.textContent = 'Please choose why.'; return; }
      var q = { id: r.id, why: why.value }; if (p) q.partId = p.id; b.disabled = true; err.textContent = '';
      api('POST', 'mon_undo', q).then(function (x) { forget(); put(x.receipt); if (bankAt) bankAt.load(); if (said && said.r.id === r.id) said = null; if (p) { said = null; reset(x.receipt); window.scrollTo(0, 0); } else if (rec && rec.id === r.id) reset(null); else { draw(); if (!rec) look(true); } }, function (e) { b.disabled = false; if (!isAuth(e)) err.textContent = lost(e) ? UNSURE : 'Not saved: ' + e.message; });
    });
    d.appendChild(S.add(S.el('div', 'p-stack'), S.el('div', 'p-m w', p ? 'The money did come in, but it is for another contract or invoice.' : 'Only when the money never came in, or was typed wrong. The line stays in the list, crossed out.'), p ? null : why, err, b, S.button('p-b', 'Keep it', function () { this.parentNode.remove(); }))); if (p) why.value = 'Wrong contract or invoice'; why.addEventListener('change', function () { err.textContent = ''; });
  }
  function drawList() {
    var at = U.list; if (!at) return; S.clear(at); if (rec && !list) return;
    if (!list) { S.add(at, head('Recorded'), box([note(listErr ? 'Could not load the list: ' + listErr : 'Loading…', !!listErr)])); return; }
    var l = list.filter(function (r) { return !rec || r.id !== rec.id; }), n = all ? l.length : 5; if (!l.length) return;
    S.add(at, head('Recorded', l.length > n ? S.button('', 'All', function () { all = true; drawList(); }) : null), box(l.slice(0, n).map(item).concat(older && l.length <= n ? [S.button('p-row', 'Show older ones', function () { this.disabled = true; loadList(list.length + 200); })] : [])));
  }
  function loadList(n) {
    listErr = ''; var id = Q.get('id'), q = {}; if (id) q.id = id; if (n) q.n = String(n);
    api('GET', 'mon_list', q).then(function (r) {
      older = r.more; list = r.receipts; var x = id && list.filter(function (y) { return y.id === id; })[0]; Q.delete('id');
      if (x && x.left > 0) reset(x); else { if (x) open[x.id] = true; if (x && list.indexOf(x) > 4) all = true; if (id) draw(); else drawList(); }
    }, function (e) { if (!isAuth(e)) { listErr = e.message; drawList(); } });
  }

  /* ---------- page ---------- */
  function draw() {
    S.clear(main); U = {}; var p = S.el('section', 'p-one'), a, c, d, n;
    if (said) {
      var r = said.r, x = r.parts[r.parts.length - 1], q = S.el('div'); S.add(p, S.add(S.el('div', 'p-c p-done'), S.add(S.el('div', 'p-row'), S.add(S.el('span', 'p-tx'), S.el('span', 'p-t p-ok', said.t), S.el('span', 'p-m w', m(r.currency, r.amount) + ' · ' + S.day(r.date) + ' · ' + (r.left ? (x ? m(r.currency, r.left) + ' is not matched yet' : 'Not matched yet') : usedFor(r)))), S.button('p-b', 'Undo', function () { open[r.id] = true; all = true; drawList(); U.list.scrollIntoView(); }))), q);
    }
    if (bankAt) bankAt.slot(said && said.r.id, q);   // "Is this payment already in the balance you typed?" stands right below "Saved."
    if (rec) {
      S.add(p, S.el('h1', null, 'Find the contract'), box([S.row(m(rec.currency, rec.left) + ' · ' + S.day(rec.date), (rec.left < rec.amount ? 'The rest of ' + m(rec.currency, rec.amount) + ' · ' : '') + (rec.name ? 'Name on slip: ' + rec.name : 'No name on the slip'))]));
    } else {
      p.appendChild(S.el('h1', null, 'Money came in'));
      a = S.el('input', 'p-in'); a.inputMode = 'decimal'; a.autocomplete = 'off'; a.placeholder = '0.00'; a.value = F.amount; a.id = 'm-amount';
      a.addEventListener('input', function () { F.amount = a.value; look(); }); a.addEventListener('blur', function () { if (num(a.value) > 0) a.value = F.amount = plain(num(a.value)); });
      c = S.el('select', 'p-in'); c.id = 'm-cur'; c.setAttribute('aria-label', 'Currency'); ['Currency'].concat(CURS).forEach(function (k, i) { var o = S.el('option', null, k); o.value = i ? k : ''; c.appendChild(o); }); c.value = F.cur; c.addEventListener('change', function () { F.cur = c.value; look(true); });
      d = S.el('input', 'p-in'); d.type = 'date'; d.id = 'm-date'; d.max = S.today(); d.value = F.date; n = S.el('input', 'p-in'); n.id = 'm-name'; n.maxLength = 160; n.autocomplete = 'off'; n.value = F.name;
      var dl = field('Date in the bank', d); function day() { dl.firstChild.textContent = 'Date in the bank' + (F.date ? ': ' + S.day(F.date) : ''); } day();   // the date box itself may show the month first
      d.addEventListener('input', function () { F.date = d.value; day(); }); n.addEventListener('input', function () { F.name = n.value; look(); });
      S.add(p, S.add(S.el('div', 'p-pair'), field('Amount in the bank', a), field('Currency', c)), dl, field('Name on the bank slip (optional)', n));
    }
    U.fits = S.el('div'); U.list = S.el('div'); S.add(main, bank, S.add(p, U.fits, U.list), old); old.hidden = !!rec; if (bank) bank.hidden = !!rec; drawFits(); drawList(); if (said && !rec) return; if (a && !F.amount && !S.phone()) a.focus({ preventScroll: true });
  }
  function begin(u) {
    if (u.canRecordPayments !== true || u.role !== 'admin' && u.role !== 'sales') { S.clear(main).appendChild(note('Not available for your account.', true)); return; }
    old = S.el('section', 'p-one'); F = blank(); want = (Q.get('for') || '').slice(0, 60); if (window.SenBank.may(u)) { bank = S.el('section', 'p-one'); bankAt = window.SenBank.panel(bank, !!Q.get('bank')); } draw(); loadList(); window.SenOld.start(old, { done: true });
    if (want) api('GET', 'mon_find', { q: want }).then(function (r) { var x = r.targets.filter(function (y) { return y.contractNo === want || y.invoiceNo === want; })[0]; if (!x || F.amount || rec) return; if (x.invoiceNo) want = x.invoiceNo; F.cur = x.currency; if (x.want > 0) { aim = x; F.amount = plain(x.want); } draw(); look(true); }, function () {});
  }
  main.addEventListener('input', function () { if (U.say && !busy) S.clear(U.say); });   // an error, or a question about the old amount, goes away as soon as something is changed
  window.addEventListener('beforeunload', function (e) { if (busy) e.preventDefault(); });
  if (!A.hasSession()) { A.require(''); return; }
  main.appendChild(note('Loading…'));
  A.require('invoices').then(begin, function (e) { if (!isAuth(e)) S.clear(main).appendChild(note((e && e.message) || 'Please reload the page.', true)); });
})();
