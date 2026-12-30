/* Sen bank.js v1.1 (2026-12-30) - how much is in the bank: always three lines, MYR, USD, SGD. On money.html (panel: the balance now, Update for each, the history with Undo), on Home of the
 * account that keeps it (home: only the days) and on Max's Home (cash: dots until it is tapped). Backend: Bank.js (bank_get, bank_save, bank_in, bank_undo), which decides who may and works out
 * the balance: what was typed + the payments recorded after it. A payment of the same day is asked about once. No balance is kept in this browser (only the public exchange rates), none is in an
 * address, and Home asks for the amounts only when they are opened. Loaded after shell.js. Everything goes on screen with textContent. */
(function (global) {
  'use strict';
  var S = global.Sen, A = global.Auth, CURS = ['MYR', 'USD', 'SGD'], WORD = { MYR: 'Ringgit', USD: 'US dollar', SGD: 'Singapore dollar' }, UNSURE = 'Not sure if it saved (no clear answer). Please press the button again: nothing is recorded twice.', busy = false;
  function newId() { var a = new Uint8Array(12); crypto.getRandomValues(a); return Array.prototype.map.call(a, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }
  function num(s) { s = String(s).trim().replace(/^[−–]/, '-'); return /^-?(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }
  function m(cur, n) { return cur + ' ' + Number(n).toLocaleString('en-US', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }); }
  function isAuth(e) { return /^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || ''); }
  function lost(e) { return !e.json || e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER'; }
  function api(method, action, data) { return (method === 'GET' ? A.get(action, data) : A.post(action, data)).then(function (r) { if (!r || r.ok !== true) { var e = new Error(A.message(r)); e.code = r && r.code; e.json = r || {}; throw e; } return r; }); }
  function may(u) { return !!u && (u.role === 'admin' && u.readOnly !== true || u.role === 'sales' && u.canSeeBank === true); }
  function head(t, right) { return S.add(S.el('div', 'p-h'), S.el('h2', null, t), right); }
  function read(what) {   // a backend from before v11.30 answers without lines
    return api('GET', 'bank_get', { what: what }).then(function (r) { if (!r.lines) { var e = new Error('The bank balance is being updated. Please try again in a few minutes.'); e.code = 'BANK_SETUP'; e.json = r; throw e; } return r; });
  }
  function title(x) { return WORD[x.currency] + (x.name ? ', ' + x.name : ''); }   // a name comes only when one currency has several accounts
  function waits(n) { return n + (n === 1 ? ' payment is' : ' payments are') + ' waiting for an answer'; }
  function facts(x) {   // the small line of a balance
    return !x.day ? 'Not entered yet' : ['Typed ' + S.day(x.day) + (x.since ? ': ' + m(x.currency, x.typed) : ''), x.since ? 'Came in since: ' + m(x.currency, x.since) : '', x.ask.length ? waits(x.ask.length) + ', not added yet' : '', x.many ? 'Payments are not added: there are several ' + x.currency + ' accounts' : ''].filter(Boolean).join(' · ');
  }
  function wide(r) { r.querySelectorAll('.p-t,.p-m').forEach(function (y) { y.style.whiteSpace = 'normal'; }); return r; }
  function unread(D) { return D.bad ? S.el('div', 'p-note p-bad', 'Payments could not be added, because the list of payments cannot be read. This is only what was typed. Please tell Max.') : null; }
  function select(items, first, label) { var s = S.el('select', 'p-in'), o = S.el('option', null, first); o.value = ''; s.appendChild(o); items.forEach(function (x) { s.appendChild(S.el('option', null, x)); }); s.setAttribute('aria-label', label); return s; }

  // "about MYR": today's rate from the source the CRM and the generator use (open.er-api.com, nothing is sent; the CRM's own copy on this device, rates only). Not to be had:
  // the last one saved here, with its date. Never the rate of an invoice, never a fixed number.
  var FX_KEY = 'sen_fx_rm';
  function fxOk(o) { var x = o && o.rates && Number(o.rates.MYR); return !!o && /^\d{4}-\d{2}-\d{2}$/.test(String(o.day)) && x > 2 && x < 10; }
  function fx() {
    var had = null, ac = new AbortController(), t; try { had = JSON.parse(localStorage.getItem(FX_KEY) || 'null'); } catch (e) {} if (!fxOk(had)) had = null;
    if (had && had.day === S.today()) return Promise.resolve(had);
    t = setTimeout(function () { ac.abort(); }, 5000);
    return fetch('https://open.er-api.com/v6/latest/USD', { signal: ac.signal }).then(function (r) { return r.json(); }).then(function (d) {
      clearTimeout(t); var o = { day: S.today(), rates: d && d.rates }; if (!fxOk(o)) return had; try { localStorage.setItem(FX_KEY, JSON.stringify(o)); } catch (e) {} return o;
    }).catch(function () { clearTimeout(t); return had; });
  }
  function rm(o, cur) { var u = o && Number(o.rates[cur]), r = u > 0 ? Number(o.rates.MYR) / u : 0; return r > 0 && isFinite(r) ? r : 0; }   // ringgit for 1

  function problem(e, again) { return e.code === 'BANK_SETUP' ? S.el('div', 'p-note', e.message) : S.add(S.el('div', 'p-note p-bad', e.message + ' '), S.button('p-a', 'Try again', again)); }   // not set up yet: a plain line, nothing went wrong

  // money.html: the three accounts, and below them everything that was typed. slot(id, node): the question about this payment is asked there, where it was just recorded, not at the balance.
  function panel(at, open) {
    var D = null, err = null, say = '', hist = !!open, all = false, seen = {}, forms = {}, rids = {}, sent = 0, shown = 0, spot = {};
    function got(my, r) { if (my < shown || D && r.rev < D.rev) return; shown = my; D = r; err = null; draw(); if (hist && !r.history) load(); }   // an older answer never takes the place of a newer one
    function load() { var my = ++sent; read(hist ? 'history' : 'now').then(function (r) { got(my, r); if (open) { open = false; at.lastChild.scrollIntoView(); } }, function (e) { if (!isAuth(e) && my >= shown) { err = e; draw(); } }); }
    function send(action, body, ok, fail) {
      if (busy) return; var my = ++sent; busy = true; say = '';
      api('POST', action, body).then(function (r) { busy = false; ok(); got(my, r); }, function (e) {
        busy = false; if (isAuth(e)) return; fail(e.json && e.json.now ? '' : lost(e) ? UNSURE : 'Not saved: ' + e.message, e.code); if (e.json && e.json.now) { say = 'Not saved: ' + e.message; got(my, e.json.now); }
      });
    }
    function key(x) { return x.id || x.currency; }
    function form(x) {
      var f = S.el('div', 'p-more'), a = S.el('input', 'p-in'), d = S.el('input', 'p-in'), dl = S.el('label', 'p-lb'), out = S.el('div', 'p-bad'), rid = newId(), b;
      function day() { dl.firstChild.textContent = 'Date of this balance' + (d.value ? ': ' + S.day(d.value) : ''); }   // the date box itself may show the month first
      function lock(on) { f.querySelectorAll('button,input').forEach(function (y) { y.disabled = on; }); b.textContent = on ? 'Saving…' : 'Save'; }
      a.inputMode = 'text'; a.autocomplete = 'off'; a.placeholder = '0.00'; d.type = 'date'; d.max = d.value = S.today(); d.addEventListener('input', day);
      b = S.button('p-b k', 'Save', function () {
        var n = num(a.value), day0 = d.value, was = D.lines.filter(function (y) { return key(y) === key(x); })[0].day; if (busy) return;
        out.textContent = isNaN(n) ? 'Please check the amount (like 1,250.00; 0 when the account is empty).' : !day0 ? 'Please enter the date.' : day0 > S.today() ? 'The date cannot be in the future.' : ''; if (out.textContent) return;
        lock(true); send('bank_save', { requestId: rid, rev: D.rev, account: x.id, currency: x.currency, amount: n, date: day0 }, function () { delete forms[key(x)]; if (day0 < was) say = 'Saved. The balance of ' + S.day(was) + ' is newer, so that one still counts.'; }, function (text, code) { lock(false); if (code === 'ALREADY_SAVED') rid = newId(); out.textContent = text; });
      });
      f.addEventListener('input', function () { out.textContent = ''; });   // an error goes away as soon as something is changed
      S.add(f, S.add(S.el('label', 'p-lb'), S.el('span', null, 'Balance in the bank (' + x.currency + ')'), a), S.add(dl, S.el('span'), d), out, S.add(S.el('div', 'p-stack'), b, S.button('p-b', 'Cancel', function () { delete forms[key(x)]; draw(); }))); day(); return f;
    }
    function question(x, q, cls) {
      var w = S.el('div', cls), out = S.el('div', 'p-bad'), k = x.entry + q.id;
      function answer(isIn) { return function () { if (busy) return; w.querySelectorAll('button').forEach(function (y) { y.disabled = true; }); out.textContent = ''; send('bank_in', { requestId: rids[k + isIn] = rids[k + isIn] || newId(), rev: D.rev, account: x.id, entry: x.entry, id: q.id, isIn: isIn }, function () {}, function (text) { w.querySelectorAll('button').forEach(function (y) { y.disabled = false; }); out.textContent = text; }); }; }
      w.setAttribute('role', 'alert'); return S.add(w, S.el('div', 'bank-q', m(x.currency, q.amount) + ' of ' + S.day(q.date) + ': is this payment already in the balance you typed?'), S.add(S.el('div', 'p-stack'), S.button('p-b k', 'Yes, it is in', answer(true)), S.button('p-b', 'No, add it', answer(false))), out);
    }
    function draw() {
      var had = document.activeElement; S.clear(at); if (spot.node) S.clear(spot.node); var c = S.el('div', 'p-c'); S.add(at, head('Bank balance', S.el('span', null, 'Only you and Max see this')), c);
      if (err) { c.appendChild(problem(err, load)); return; }
      if (!D) { c.appendChild(S.el('div', 'p-note', 'Loading…')); return; }
      if (say) c.appendChild(S.el('div', 'p-note bank-q', say)); S.add(c, unread(D));
      D.lines.forEach(function (x) {
        var w = S.el('div'), b = S.button('p-b', 'Update', function () { var k = key(x); if (forms[k]) delete forms[k]; else forms[k] = form(x); draw(); if (forms[k]) forms[k].querySelector('input').focus(); }), f = forms[key(x)];
        b.setAttribute('aria-label', 'Update ' + title(x)); b.setAttribute('aria-expanded', String(!!f)); S.add(c, S.add(w, wide(S.row(x.day ? m(x.currency, x.now) : x.currency, title(x) + ' · ' + facts(x), b))));
        x.ask.forEach(function (q) { if (spot.node && spot.id === q.id) spot.node.appendChild(question(x, q, 'p-c p-ask')); else w.appendChild(question(x, q, 'p-more')); }); S.add(w, f);
      });
      drawHistory(at.appendChild(S.el('div')));
      if (at.contains(had)) had.focus({ preventScroll: true });   // somebody is typing in a form while newer balances come in
    }
    function drawHistory(h) {   // everything that was typed, the newest first; a mistake is corrected by a new balance or by Undo
      var c = S.el('div', 'p-c'), n = all ? Infinity : 6, l = D.history;
      if (!hist) { S.add(h, head('Balances typed before', S.button('', 'Show', function () { hist = true; draw(); load(); }))); return; }
      S.add(h, head('Balances typed before', S.button('', 'Hide', function () { hist = false; draw(); })), c); if (!l) { c.appendChild(S.el('div', 'p-note', 'Loading…')); return; }
      if (!l.length) c.appendChild(S.el('div', 'p-note', 'Not entered yet.'));
      l.slice(0, n).forEach(function (x) { c.appendChild(item(x)); }); if (l.length > n) c.appendChild(S.button('p-row', 'All', function () { all = true; draw(); }));
    }
    function item(x) {
      var k = x.id + ' ' + x.account, w = S.el('div'), r = wide(S.row(m(x.currency, x.amount) + ' · ' + S.day(x.date), (x.name ? x.name + ' · ' : '') + 'by ' + x.by + ', ' + S.day(x.at) + (x.undone ? ' · undone by ' + x.undone.by + ': ' + x.undone.why : ''), x.undone ? S.el('span', 'p-g', 'Undone') : S.el('span', 'p-g', seen[k] ? '−' : '+'), x.undone ? null : function () { seen[k] = !seen[k]; draw(); })), d, why, e1;
      w.appendChild(r); if (x.undone) { r.querySelector('.p-t').classList.add('p-off'); return w; } r.setAttribute('aria-expanded', String(!!seen[k])); if (!seen[k]) return w;
      d = S.el('div', 'p-more'); why = select(['Wrong amount', 'Wrong date', 'Entered twice', 'Other'], 'Why?', 'Why is it undone'); e1 = S.el('div', 'p-bad'); why.addEventListener('change', function () { e1.textContent = ''; });
      d.appendChild(S.button('p-a', 'Undo this balance', function () { this.replaceWith(S.add(S.el('div', 'p-stack'), S.el('div', 'p-m w', 'This ' + x.currency + ' balance will not count any more. The other accounts stay as they are.'), why, e1, S.button('p-b k', 'Undo it', function () { var b = this; if (!why.value) { e1.textContent = 'Please choose why.'; return; } b.disabled = true; send('bank_undo', { id: x.id, account: x.account, why: why.value }, function () {}, function (text) { b.disabled = false; e1.textContent = text; }); }), S.button('p-b', 'Keep it', draw))); }));
      return S.add(w, d);
    }
    draw(); load(); return { load: load, slot: function (id, node) { spot = { id: id, node: node }; draw(); } };
  }

  function home(at) {   // the person who keeps it: the three accounts and the day of each, no amounts
    var D = null, err = null;
    function load() { err = null; read('day').then(function (r) { D = r; draw(); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function draw() {
      S.clear(at); var c = S.el('div', 'p-c'); S.add(at, head('Bank balance', S.link('', 'Update', 'money.html')), c);
      if (err) { c.appendChild(problem(err, load)); return; }
      if (!D) { c.appendChild(S.el('div', 'p-note', 'Loading…')); return; }
      D.lines.forEach(function (x) { c.appendChild(wide(S.row(title(x), (x.day ? 'Last update ' + S.day(x.day) : 'Not entered yet') + (x.ask ? ' · ' + waits(x.ask) : ''), !x.day ? null : x.day === D.today ? S.el('span', 'p-ok', 'Updated today') : S.el('span', 'p-g', 'Not updated today'), 'money.html'))); });
    }
    load();
  }

  function cash(at) {   // Max: dots until it is tapped; the amounts are not even asked for before
    var D = null, X = null, FX = null, err = null;
    function load() { err = null; read('day').then(function (r) { D = r; draw(); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function show() { read('now').then(function (r) { X = r; draw(); if (r.lines.some(function (x) { return x.day && x.currency !== 'MYR'; })) fx().then(function (o) { FX = o; if (X) draw(); }); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function draw() {
      S.clear(at); if (!D && !err) return; var c = S.el('div', 'p-c'); S.add(at, head('Cash in bank', S.link('', 'History', 'money.html?bank=1')), c);
      if (err) { c.appendChild(problem(err, load)); return; }
      var t = wide(S.row(D.lines.length + ' accounts', D.lines.map(function (x) { return x.currency + ' ' + (S.day(x.day) || 'not entered yet'); }).join(' · '), S.el('span', 'p-n', X ? 'Hide' : '••••••'), function () { if (X) { X = null; draw(); return; } t.disabled = true; show(); }));
      t.setAttribute('aria-expanded', String(!!X)); t.setAttribute('aria-label', X ? 'Hide the bank balance' : 'Show the bank balance'); c.appendChild(t); if (!X) return;
      S.add(c, unread(X)); X.lines.forEach(function (x) { c.appendChild(wide(S.row(title(x), facts(x), x.day ? S.el('span', 'p-n', m(x.currency, x.now)) : null))); });
      var sum = {}, used, miss, all; X.lines.forEach(function (x) { if (x.day) sum[x.currency] = (sum[x.currency] || 0) + x.now; });
      used = CURS.filter(function (k) { return k !== 'MYR' && sum[k] !== undefined && rm(FX, k); }); miss = CURS.filter(function (k) { return sum[k] === undefined || k !== 'MYR' && !rm(FX, k); });
      if (used.length) { all = wide(S.row('All together', used.map(function (k) { return '1 ' + k + ' = MYR ' + rm(FX, k).toFixed(4); }).join(' · ') + ' · ' + (FX.day === S.today() ? 'rate of today, ' : 'last known rate, ') + S.day(FX.day) + (miss.length ? ' · without ' + miss.join(', ') : ''), S.el('span', 'p-n off', 'about MYR ' + Math.round(used.reduce(function (n, k) { return n + sum[k] * rm(FX, k); }, sum.MYR || 0)).toLocaleString('en-US')))); all.classList.add('p-top'); c.appendChild(all); }
    }
    load();
  }
  global.addEventListener('beforeunload', function (e) { if (busy) e.preventDefault(); });
  global.SenBank = Object.freeze({ may: may, home: home, cash: cash, panel: panel });
})(window);
