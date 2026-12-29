/* Sen old-check.js v1.0 (2026-12-29) - "Older contracts to check", on Home (the person who sees the bank) and on money.html (with how far it is and who answered what).
 * A contract signed before December 2026 may have payments the CRM does not know. For each one the total received so far is entered once; from then on it counts like a new one.
 * Backend: mon_old, mon_start, mon_startUndo (Money.js), which checks everything again. Loaded after shell.js. Everything goes on screen with textContent. */
(function (global) {
  'use strict';
  var S = global.Sen, A = global.Auth, UNSURE = 'Not sure if it saved (no clear answer). Please press the button again: nothing is recorded twice.', busy = false;
  function newId() { var a = new Uint8Array(12); crypto.getRandomValues(a); return Array.prototype.map.call(a, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }
  function num(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }
  function m(cur, n) { return n ? S.money(cur, n) : cur + ' 0'; }
  function isAuth(e) { return /^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || ''); }
  function lost(e) { return !e.json || e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER'; }
  function api(method, action, data) { return (method === 'GET' ? A.get(action, data) : A.post(action, data)).then(function (r) { if (!r || r.ok !== true) { var e = new Error(A.message(r)); e.code = r && r.code; e.json = r || {}; throw e; } return r; }); }
  function wide(r) { r.querySelectorAll('.p-m').forEach(function (x) { x.classList.add('w'); }); return r; }

  // at = where it goes; o = { done: also the answers and how far it is, changed: function called after every answer }
  function start(at, o) {
    var D = null, err = '', open = '', all = false, show = true, rid = {};
    function load() { err = ''; api('GET', 'mon_old', {}).then(function (r) { D = r; if (open && !r.check.some(function (x) { return x.contractNo === open; })) open = ''; draw(); }, function (e) { if (!isAuth(e)) { err = e.message; draw(); } }); }
    function head(t, right) { return S.add(S.el('div', 'p-h'), S.el('h2', null, t), right); }
    function draw() {
      S.clear(at); var c = S.el('div', 'p-c'), n, l;
      if (err) { S.add(at, head('Older contracts to check'), S.add(c, S.add(S.el('div', 'p-note p-bad', 'Could not load this list: ' + err + ' '), S.button('p-a', 'Try again', load)))); return; }
      if (!D) return; l = D.check; n = all ? l.length : 5;
      if (l.length) {
        l.slice(0, n).forEach(function (x) { c.appendChild(row(x)); });
        S.add(at, head('Older contracts to check', o.done ? S.el('span', null, D.done.length + ' of ' + (D.done.length + l.length) + ' checked') : l.length > n ? S.button('', 'All ' + l.length, more) : null), c);
        if (o.done && l.length > n) c.appendChild(S.button('p-row', 'All ' + l.length, more));
      }
      if (o.done && D.done.length) {
        c = S.el('div', 'p-c'); D.done.forEach(function (x) { c.appendChild(answer(x)); });
        S.add(at, head(l.length ? 'Checked' : 'Older contracts, all ' + D.done.length + ' checked', S.button('', show ? 'Hide' : 'Show', function () { show = !show; draw(); })), show ? c : null);
      }
    }
    function more() { all = true; draw(); }
    function known(x) {   // what the CRM already has
      var i = x.invoices, other = i.filter(function (v) { return v.currency !== x.currency; })[0], t = [];
      if (i.length === 1) t.push('Invoice ' + i[0].invoiceNo + ' ' + m(i[0].currency, i[0].amount)); else if (i.length) t.push(i.length + ' invoices: ' + i.slice(0, 3).map(function (v) { return v.invoiceNo; }).join(', ') + (i.length > 3 ? '…' : ''));
      if (other) t.push('Invoice is in ' + other.currency + ', contract in ' + x.currency);
      if (x.paid) t.push(m(x.currency, x.paid) + ' already recorded'); if (!t.length) t.push('No invoice in the CRM');
      return t.join(' · ');
    }
    function line(x, b, second) { var r = S.row(x.customer || S.shortNo(x.contractNo), [x.customer ? S.shortNo(x.contractNo) : '', x.title, x.amount ? m(x.currency, x.amount) : ''].filter(Boolean).join(' · '), b); r.querySelector('.p-tx').appendChild(S.el('span', 'p-m', second)); return wide(r); }
    function row(x) {
      var w = S.el('div'), k = x.contractNo, b = S.button('p-b', 'Check', function () { open = open === k ? '' : k; draw(); }); b.setAttribute('aria-label', 'Check ' + x.customer + ' ' + S.shortNo(k)); b.setAttribute('aria-expanded', String(open === k)); w.appendChild(line(x, b, known(x)));
      if (open === k) w.appendChild(form(x)); return w;
    }
    function form(x) {
      var k = x.contractNo, f = S.el('div', 'p-more'), a = S.el('input', 'p-in'), d = S.el('input', 'p-in'), say = S.el('div'); a.inputMode = 'decimal'; a.autocomplete = 'off'; a.placeholder = '0.00'; d.type = 'date'; d.max = S.today();
      function field(t, i) { return S.add(S.el('label', 'p-lb'), S.el('span', null, t), i); }
      function bad(t) { S.clear(say).appendChild(S.el('div', 'p-bad', t)); }
      function lock(on) { f.querySelectorAll('button,input').forEach(function (i) { i.disabled = on; }); }
      function send(q) {
        if (busy) return; q.contractNo = k; q.currency = x.currency; q.requestId = rid[k] = rid[k] || newId(); busy = true; lock(true); S.clear(say).appendChild(S.el('div', 'p-m', 'Saving…'));
        api('POST', 'mon_start', q).then(function () {
          var i = D.check.indexOf(x), next = D.check[i + 1] || D.check[i - 1]; busy = false; delete rid[k]; open = next ? next.contractNo : '';   // on to the next one
          D.check.splice(i, 1); try { sessionStorage.removeItem('sen_q_mon_home'); } catch (e) {} draw(); load(); if (o.changed) o.changed();
        }, function (e) {
          busy = false; lock(false); if (isAuth(e)) return; S.clear(say);
          if (e.code === 'LATER') {   // a payment with a later date is recorded: in this total or not? Never decided here
            var ask = function (t, v) { return S.button('p-b', t, function () { q.later = v; q.laterSum = e.json.laterSum; send(q); }); };
            say.appendChild(S.add(S.el('div', 'p-stack'), S.el('div', 'p-m w', e.message), ask('Yes, it is in the total', 'in'), ask('No, it came on top', 'apart'), S.button('p-b', 'Cancel', function () { S.clear(say); }))); return;
          }
          if (e.code === 'CONFIRM_OVER') { say.appendChild(S.add(S.el('div', 'p-stack'), S.el('div', 'p-m w', e.message), S.button('p-b k', 'Yes, that is right', function () { q.overBy = e.json.over; send(q); }))); return; }
          if (e.code === 'ALREADY_SAVED') delete rid[k]; bad(lost(e) ? UNSURE : 'Not saved: ' + e.message);
        });
      }
      f.addEventListener('input', function () { S.clear(say); });   // an error, or a question about the old amount, goes away as soon as something is changed
      return S.add(f, S.el('div', 'p-m w', 'Look in the bank: everything received for this contract so far, deposits and paid invoices too' + (x.paid ? ' (also the ' + m(x.currency, x.paid) + ' already recorded)' : '') + '.'), field('Received so far, in total (' + x.currency + ')', a), field('Date of the last payment', d), say,
        S.add(S.el('div', 'p-stack'), S.button('p-b k', 'Save', function () { var n = num(a.value); if (!(n > 0)) { bad('Please enter the total, like 30,000.00.'); return; } if (!d.value) { bad('Please enter the date of the last payment.'); return; } send({ amount: n, date: d.value }); }),
          S.button('p-b', 'Paid in full', function () { var q = { full: true }; if (a.value.trim()) { q.amount = num(a.value); if (!(q.amount > 0)) { bad('Please check the total.'); return; } } if (d.value) q.date = d.value; send(q); }),
          S.button('p-b', 'Nothing received', function () { if (a.value.trim() && num(a.value) !== 0) { bad('There is an amount in the box. Please empty it first.'); return; } send({ amount: 0 }); })));
    }
    function answer(x) {
      var t = x.full ? 'Paid in full' : x.total ? m(x.currency, x.total) + ' received up to ' + S.day(x.upTo) : 'Nothing received', w = S.el('div');
      w.appendChild(line(x, S.button('p-b', 'Undo', function () {
        if (w.querySelector('.p-stack')) return; var why = S.el('select', 'p-in'), e1 = S.el('div', 'p-bad'); why.setAttribute('aria-label', 'Why is it undone');
        ['Why?', 'Wrong amount or date', 'Wrong contract', 'Other'].forEach(function (y, i) { var p = S.el('option', null, y); p.value = i ? y : ''; why.appendChild(p); });
        w.appendChild(S.add(S.el('div', 'p-more'), S.add(S.el('div', 'p-stack'), why, e1, S.button('p-b k', 'Undo it', function () {
          var b = this; if (!why.value) { e1.textContent = 'Please choose why.'; return; } b.disabled = true;
          api('POST', 'mon_startUndo', { id: x.id, why: why.value }).then(function () { load(); if (o.changed) o.changed(); }, function (e) { b.disabled = false; if (!isAuth(e)) e1.textContent = lost(e) ? UNSURE : 'Not saved: ' + e.message; });
        }), S.button('p-b', 'Keep it', draw))));
      }), t + ' · ' + x.by + ', ' + S.day(x.at)));
      return w;
    }
    load(); return { load: load };
  }
  global.addEventListener('beforeunload', function (e) { if (busy) e.preventDefault(); });
  global.SenOld = Object.freeze({ start: start });
})(window);
