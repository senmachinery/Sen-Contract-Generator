/* Sen bank.js v1.0 (2026-12-29) - the bank balance: on Home of the account that may see it (day and "Update"), on Max's Home ("Cash in bank", dots until it is tapped) and the
 * history on money.html. Backend: Bank.js (bank_get, bank_save, bank_undo), which decides who may. No balance is kept in this browser (only the public exchange rates), none is in an address, and the amounts are
 * asked for only when they are opened. Loaded after shell.js. Everything goes on screen with textContent. */
(function (global) {
  'use strict';
  var S = global.Sen, A = global.Auth, CURS = ['MYR', 'USD', 'SGD'], UNSURE = 'Not sure if it saved (no clear answer). Please press the button again: nothing is recorded twice.', busy = false;
  function newId() { var a = new Uint8Array(12); crypto.getRandomValues(a); return Array.prototype.map.call(a, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }
  function num(s) { s = String(s).trim().replace(/^[−–]/, '-'); return /^-?(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }
  function plain(n) { return Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function m(cur, n) { return cur + ' ' + Number(n).toLocaleString('en-US', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }); }
  function isAuth(e) { return /^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || ''); }
  function lost(e) { return !e.json || e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER'; }
  function api(method, action, data) { return (method === 'GET' ? A.get(action, data) : A.post(action, data)).then(function (r) { if (!r || r.ok !== true) { var e = new Error(A.message(r)); e.code = r && r.code; e.json = r || {}; throw e; } return r; }); }
  function may(u) { return !!u && (u.role === 'admin' && u.readOnly !== true || u.role === 'sales' && u.canSeeBank === true); }
  function head(t, right) { return S.add(S.el('div', 'p-h'), S.el('h2', null, t), right); }
  function weekday(d) { return new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', { weekday: 'long', timeZone: 'UTC' }); }
  function count(n) { return n + (n === 1 ? ' account' : ' accounts'); }
  function sums(o) { return CURS.filter(function (c) { return o[c] !== undefined; }).map(function (c) { return m(c, o[c]); }).join(' · '); }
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

  // The form: one amount per account; names and accounts are changed one tap deeper
  function form(D, done, close) {
    var f = S.el('div', 'p-more'), rows = [], edit = false, rid = newId(), date = S.el('input', 'p-in'), box = S.el('div'), say = S.el('div'), dl = S.el('label', 'p-lb');
    date.type = 'date'; date.max = date.value = S.today();
    function fill(d) { D = d; rows = d.accounts.map(function (a) { var x = (d.last ? d.last.list : []).filter(function (y) { return y.id === a.id; })[0]; return { id: a.id, name: a.name, currency: a.currency, hidden: a.hidden, amount: x ? plain(x.amount) : '' }; }); if (!rows.length) { rows.push({ id: '', name: '', currency: '', amount: '' }); edit = true; } draw(); }
    function draw() {
      S.clear(box); rows.forEach(function (r) {
        if (r.hidden && !edit) return; var a = S.el('input', 'p-in'), n, c, w;
        a.inputMode = 'text'; a.autocomplete = 'off'; a.value = r.amount; a.placeholder = '0.00'; a.addEventListener('input', function () { r.amount = a.value; }); a.addEventListener('focus', function () { a.select(); });
        if (!edit) { a.setAttribute('aria-label', r.name + ' in ' + r.currency); box.appendChild(S.add(S.el('label', 'p-lb'), S.el('span', null, r.name + ' (' + r.currency + ')'), a)); return; }
        n = S.el('input', 'p-in'); n.value = r.name; n.maxLength = 40; n.placeholder = 'Name, like Main USD'; n.setAttribute('aria-label', 'Name of the account'); n.addEventListener('input', function () { r.name = n.value; });
        if (r.id) c = S.el('span', 'p-g', r.currency); else { c = select(CURS, 'Currency', 'Currency of the account'); c.value = r.currency; c.addEventListener('change', function () { r.currency = c.value; }); }
        w = S.add(S.el('div', 'p-pair bank-e'), n, c); box.appendChild(w); if (!r.hidden) { a.setAttribute('aria-label', 'Amount'); box.appendChild(a); }
        box.appendChild(S.button('p-a', r.id ? (r.hidden ? 'Show this account again' : 'Hide this account') : 'Remove', function () { if (r.id) r.hidden = !r.hidden; else rows.splice(rows.indexOf(r), 1); draw(); }));
      });
      box.appendChild(S.add(S.el('div', 'p-ln bank-l'), edit && D.accounts.length ? S.button('p-a', 'Done with the names', function () { edit = false; draw(); }) : null, edit ? S.button('p-a', 'Add an account', function () { rows.push({ id: '', name: '', currency: '', amount: '' }); draw(); box.querySelectorAll('.bank-e input')[rows.length - 1].focus(); }) : S.button('p-a', 'Change the accounts', function () { edit = true; draw(); })));
    }
    function bad(t) { S.clear(say).appendChild(S.el('div', 'p-bad', t)); }
    function lock(on) { f.querySelectorAll('button,input,select').forEach(function (x) { x.disabled = on; }); }
    function save() {
      var why = ''; if (busy) return;
      rows.forEach(function (r) { if (why || r.hidden) return; why = !r.name.trim() ? 'Please enter a name for every account.' : !r.currency ? 'Please choose the currency of ' + r.name.trim() + '.' : isNaN(num(r.amount)) ? 'Please check the amount of ' + r.name.trim() + ' (like 1,250.00; 0 when it is empty).' : ''; });
      if (!why && !date.value) why = 'Please enter the date.'; if (why) { bad(why); return; }
      busy = true; lock(true); S.clear(say).appendChild(S.el('div', 'p-m', 'Saving…'));
      api('POST', 'bank_save', { requestId: rid, rev: D.rev, date: date.value, accounts: rows.map(function (r) { var o = { name: r.name.trim(), currency: r.currency, hidden: r.hidden === true, amount: r.hidden ? 0 : num(r.amount) }; if (r.id) o.id = r.id; return o; }) }).then(function (r) { busy = false; done(r); }, function (e) {
        busy = false; lock(false); if (isAuth(e)) return; if (e.code === 'ALREADY_SAVED') rid = newId();
        if (e.code === 'CHANGED' && e.json.now) { rid = newId(); fill(e.json.now); } bad(lost(e) ? UNSURE : 'Not saved: ' + e.message);
      });
    }
    f.addEventListener('input', function () { S.clear(say); });   // an error goes away as soon as something is changed
    S.add(f, box, S.add(dl, S.el('span', null, 'Date'), date), say, S.add(S.el('div', 'p-stack'), S.button('p-b k', 'Save', save), S.button('p-b', 'Cancel', close))); fill(D); return f;
  }

  function home(at) {   // the person who keeps it: the day and one button
    var D = null, err = null, open = null;
    function load() { err = null; api('GET', 'bank_get', { what: 'day' }).then(function (r) { D = r; draw(); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function draw() {
      S.clear(at); var c = S.el('div', 'p-c'); S.add(at, head('Bank balance', S.el('span', null, 'Only you and Max see this')), c);
      if (err) { c.appendChild(problem(err, load)); return; }
      if (!D) { c.appendChild(S.el('div', 'p-note', 'Loading…')); return; }
      var old = D.day && Date.parse(D.today) - Date.parse(D.day) > 7 * 86400000, b = S.button('p-b', 'Update', function () {
        if (open) { open = null; draw(); return; } b.disabled = true;
        api('GET', 'bank_get', {}).then(function (r) { open = r; draw(); }, function (e) { b.disabled = false; if (!isAuth(e)) { err = e; draw(); } });
      }); b.setAttribute('aria-label', 'Update the bank balance');
      c.appendChild(S.add(S.el('div'), S.row(!D.day ? 'Not entered yet' : old ? 'Last updated ' + S.day(D.day) : weekday(D.day) + ' ' + S.day(D.day), D.day ? count(D.count) : 'Add the accounts once', b), open ? form(open, function (r) { open = null; D = r; draw(); }, function () { open = null; draw(); }) : null));
    }
    load();
  }

  function cash(at) {   // Max: dots until it is tapped; the amounts are not even asked for before
    var D = null, X = null, FX = null, err = null;
    function load() { err = null; api('GET', 'bank_get', { what: 'day' }).then(function (r) { D = r; draw(); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function draw() {
      S.clear(at); if (!D && !err) return; var c = S.el('div', 'p-c'); S.add(at, head('Cash in bank', S.link('', 'History', 'money.html?bank=1')), c);
      if (err) { c.appendChild(problem(err, load)); return; }
      if (!D.day) { c.appendChild(S.el('div', 'p-note', 'Not entered yet.')); return; }
      var t = S.row(S.day(D.day), count(D.count), S.el('span', 'p-n', X ? 'Hide' : '••••••'), function () { if (X) { X = null; draw(); return; } t.disabled = true; api('GET', 'bank_get', {}).then(function (r) { X = r; draw(); if (r.last && Object.keys(r.last.sums).some(function (k) { return k !== 'MYR'; })) fx().then(function (o) { FX = o; if (X) draw(); }); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); });
      t.setAttribute('aria-expanded', String(!!X)); t.setAttribute('aria-label', X ? 'Hide the bank balance' : 'Show the bank balance'); c.appendChild(t); if (!X || !X.last) return;
      X.last.list.forEach(function (x) { c.appendChild(S.row(x.name, '', S.el('span', 'p-n', m(x.currency, x.amount)))); });
      var s = X.last.sums, cur = CURS.filter(function (k) { return s[k] !== undefined; }), miss = cur.filter(function (k) { return k !== 'MYR' && !rm(FX, k); }), used = cur.filter(function (k) { return k !== 'MYR' && rm(FX, k); }), all;
      cur.forEach(function (k) { var r = S.row('Total ' + k, '', S.el('span', 'p-n', m(k, s[k]))); r.classList.add('p-top'); c.appendChild(r); });
      if (used.length) { all = S.row('All together', used.map(function (k) { return '1 ' + k + ' = MYR ' + rm(FX, k).toFixed(4); }).join(' · ') + ' · ' + (FX.day === S.today() ? 'rate of today, ' : 'last known rate, ') + S.day(FX.day) + (miss.length ? ' · without ' + miss.join(', ') : ''), S.el('span', 'p-n off', 'about MYR ' + Math.round(cur.reduce(function (n, k) { return n + (k === 'MYR' ? s[k] : s[k] * rm(FX, k)); }, 0)).toLocaleString('en-US'))); all.querySelector('.p-m').classList.add('w'); c.appendChild(all); }
    }
    load();
  }

  function history(at, scroll) {   // every update, the newest first; a mistake is corrected by a new one or by Undo
    var D = null, err = null, all = false, open = false, seen = {};
    function load() { err = null; api('GET', 'bank_get', { what: 'all' }).then(function (r) { D = r; draw(); }, function (e) { if (!isAuth(e)) { err = e; draw(); } }); }
    function draw() {
      S.clear(at); var c = S.el('div', 'p-c'), n; if (!open) { S.add(at, head('Bank balance', S.button('', 'Show', function () { open = true; load(); }))); return; }
      S.add(at, head('Bank balance', S.button('', 'Hide', function () { open = false; D = null; draw(); })), c);
      if (err) { c.appendChild(problem(err, load)); return; } if (!D) { c.appendChild(S.el('div', 'p-note', 'Loading…')); return; }
      n = all ? D.history.length : 5; if (!D.history.length) c.appendChild(S.el('div', 'p-note', 'Not entered yet.'));
      D.history.slice(0, n).forEach(function (x) { c.appendChild(item(x)); }); if (D.history.length > n) c.appendChild(S.button('p-row', 'All', function () { all = true; draw(); }));
    }
    function item(x) {
      var w = S.el('div'), r = S.row(S.day(x.date) + ' · ' + sums(x.sums), 'by ' + x.by + ', ' + S.day(x.at) + (x.undone ? ' · undone by ' + x.undone.by + ': ' + x.undone.why : ''), x.undone ? S.el('span', 'p-g', 'Undone') : S.el('span', 'p-g', seen[x.id] ? '−' : '+'), function () { seen[x.id] = !seen[x.id]; draw(); }), d, why, e1; r.querySelectorAll('.p-t,.p-m').forEach(function (y) { y.style.whiteSpace = 'normal'; }); if (x.undone) r.querySelector('.p-t').classList.add('p-off'); r.setAttribute('aria-expanded', String(!!seen[x.id])); w.appendChild(r); if (!seen[x.id]) return w;
      d = S.el('div', 'p-more'); x.list.forEach(function (y) { d.appendChild(S.el('div', 'p-m w', y.name + ': ' + m(y.currency, y.amount))); }); if (x.undone) return S.add(w, d);
      why = select(['Wrong amount', 'Wrong date', 'Entered twice', 'Other'], 'Why?', 'Why is it undone'); e1 = S.el('div', 'p-bad');
      d.appendChild(S.button('p-a', 'Undo this update', function () { this.replaceWith(S.add(S.el('div', 'p-stack'), why, e1, S.button('p-b k', 'Undo it', function () { var b = this; if (!why.value) { e1.textContent = 'Please choose why.'; return; } b.disabled = true; api('POST', 'bank_undo', { id: x.id, why: why.value }).then(function (q) { D = q; draw(); }, function (e) { b.disabled = false; if (!isAuth(e)) e1.textContent = lost(e) ? UNSURE : 'Not saved: ' + e.message; }); }), S.button('p-b', 'Keep it', draw))); }));
      return S.add(w, d);
    }
    if (scroll) { open = true; load(); } draw(); if (scroll) at.scrollIntoView();
  }
  global.addEventListener('beforeunload', function (e) { if (busy) e.preventDefault(); });
  global.SenBank = Object.freeze({ may: may, home: home, cash: cash, history: history });
})(window);
