/* Sen contracts.js v1.2 (2026-12-30: adding a file shows a bar, then clearly added or not added; a PDF is shown on the page) v1.1 (2026-12-29: Remove this contract, Removed, Put back; Max cancels a signed one) v1.0 (2026-12-29) - contracts.html: every contract in one table, for the office.
 *   Table: newest first, 50 at a time, search, status, year (this year and what is still open from before; a search looks in all years).
 *   A row opened: each field saves by itself, says "Saved" and offers Undo. A contract made in the generator keeps customer, machine, amount and deposit on its paper: "Open contract".
 *   Add: a contract made in the old Excel file gets the next number (or the one that already stands in her file).
 * Every change tells the backend (Contracts.js) what stood there before: when someone else was faster, nothing is overwritten and the newest details are shown.
 * Every saving carries its own id, so pressing again after a lost answer never saves twice. Everything goes on screen with textContent. */
(function () {
  'use strict';
  var A = window.Auth, S = window.Sen, el = S.el, add = S.add, clear = S.clear, $ = function (id) { return document.getElementById(id); };
  var WORD = { quoted: ['Quoted', ''], signed: ['Signed', 'ok'], paid: ['Paid', 'ok'], hold: ['On hold', ''], lost: ['Lost', ''], unsure: ['Not sure if signed', 'warn'], price: ['Price list', ''], cancelled: ['Cancelled', ''], removed: ['Removed', ''] };
  var PICK = ['quoted', 'signed', 'hold', 'lost'], CUR = ['MYR', 'USD', 'SGD', 'IDR'], WAIT = 45000, WAITF = 150000, MAX = 6 * 1024 * 1024, DRAFT = 'sen_q_ctr_draft', LIST = 'sen_q_ctr_list';
  var UNSURE = 'Not sure if it was saved (no clear answer). ';
  var D = { rows: [], gone: [], by: {}, cust: [], rep: {}, reps: [], today: S.today(), ok: false }, shown = 50, open = '', panel = null, fresh = '', keepMsg = false, readAt = 0, line = Promise.resolve();

  /* ---------- small helpers ---------- */
  function btn(cls, text, fn) { return S.button('btn ' + cls, text, fn); }
  function lnk(text, fn, cls) { return S.button('lnk ' + (cls || ''), text, fn); }
  function money(c, n) { return n === null || n === undefined || n === '' ? '' : (c ? c + ' ' : '') + Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function dmy(s) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? m[3] + '/' + m[2] + '/' + m[1] : s || ''; }
  function short(no) { return (/\/Q\//.test(no) ? 'Q ' : '') + S.shortNo(no); }
  function pill(st) { var w = WORD[st] || [st, '']; return el('span', 'pill ' + w[1], w[0]); }
  function dep(d) { return !d ? '' : d.none ? 'No deposit' : d.pct ? d.pct + ' %' : d.amount ? money('', d.amount) : ''; }
  function newId() { var a = new Uint8Array(10); window.crypto.getRandomValues(a); return 'k' + Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join(''); }
  function opt(v, t, on) { var o = el('option', null, t); o.value = v; o.selected = !!on; return o; }
  function select(list, on, label) { var s = el('select'); list.forEach(function (x) { s.appendChild(opt(x[0], x[1], x[0] === on)); }); if (label) s.setAttribute('aria-label', label); return s; }
  function input(type, v, label) { var i = el('input'); i.type = type; i.value = v || ''; i.autocomplete = 'off'; if (label) i.setAttribute('aria-label', label); return i; }
  function norm(s) { return String(s || '').toLowerCase().replace(/\s+/g, ' ').trim().replace(/[.,]+$/, ''); }
  function msg(text) { $('msg').className = 'msg'; $('msg').textContent = text || ''; $('msg').hidden = !text; }
  function store(k, v) { try { if (v === null) sessionStorage.removeItem(k); else if (v !== undefined) sessionStorage.setItem(k, v); else return sessionStorage.getItem(k); } catch (e) {} return null; }
  function same(a, b) { return JSON.stringify(a === undefined ? null : a) === JSON.stringify(b === undefined ? null : b); }

  // One saving after the other. → the answer; an error without an answer has e.unsure
  function post(action, body, wait) {
    var run = function () {
      return new Promise(function (yes, no) {
        var t = setTimeout(function () { var e = new Error('No answer from the server.'); e.unsure = true; no(e); }, wait || WAIT);
        A.post(action, body).then(function (r) {
          clearTimeout(t); store(LIST, null); store('sen_q_crm_getAllContracts', null);   // Home and the search read again
         
          if (r && r.ok === true) { yes(r); return; }
          var e = new Error(A.message(r)); e.json = r || {}; e.code = e.json.code || ''; e.unsure = !r || e.code === 'SERVER' && !!e.json.ref; no(e);
        }, function (e) { clearTimeout(t); e.unsure = /^(NETWORK|BAD_RESPONSE)$/.test(e.code || ''); no(e); });
      });
    };
    line = line.then(run, run); return line;
  }

  /* ---------- the table ---------- */
  function year(r) { var m = /(\d{2})-\d+\s*(?:\([^)]*\))?\s*$/.exec(r.contractNo); return m ? '20' + m[1] : (r.date || '').slice(0, 4); }
  function index(r) { r.find = [r.contractNo, r.company, r.item, r.rep].join(' ').toLowerCase(); r.year = year(r); return r; }
  function order(a, b) { return a.date === b.date ? (a.contractNo < b.contractNo ? 1 : -1) : a.date < b.date ? 1 : -1; }
  function take(r) {   // the whole list from the backend
    D.rows = r.rows.map(function (x) { var o = {}; r.fields.forEach(function (f, i) { o[f] = x[i]; }); return index(o); }).sort(order);
    D.by = {}; D.rows.forEach(function (x) { if (!D.by[x.contractNo]) D.by[x.contractNo] = x; });
    D.gone = r.removed || []; D.cust = r.customers; D.rep = {}; D.cust.forEach(function (c) { D.rep[norm(c[0])] = c[1]; }); D.reps = r.reps; D.today = r.today; D.ok = true;
    var y = $('f-yr'), was = y.value || 'open', ys = {}; D.rows.forEach(function (x) { if (/^20\d\d$/.test(x.year)) ys[x.year] = 1; }); ys[D.today.slice(0, 4)] = 1; clear(y);
    y.appendChild(opt('open', D.today.slice(0, 4) + ' and still open', was === 'open')); Object.keys(ys).sort().reverse().forEach(function (k) { y.appendChild(opt(k, 'Only ' + k, was === k)); }); y.appendChild(opt('all', 'All years', was === 'all'));
    if (panel && D.by[open]) { panel.refresh(D.by[open]); if (panel.busy()) return; }   // someone is typing in it: the table is drawn again when it is closed
    draw();
  }
  function put(row) {   // one row as the backend has it now
    var o = {}; Object.keys(row).forEach(function (k) { o[k] = row[k]; }); index(o); if (!o.paper) o.paper = 0; if (!o.fix) o.fix = 0;
    if (D.by[o.contractNo]) D.rows[D.rows.indexOf(D.by[o.contractNo])] = o; else { D.rows.push(o); D.rows.sort(order); }
    D.by[o.contractNo] = o;
    var tr = $('box').querySelector('tr.r[data-no="' + CSS.escape(o.contractNo) + '"]'); if (tr) tr.replaceWith(rowOf(o));
    if (panel && open === o.contractNo) panel.refresh(o);
    return o;
  }
  function wanted() {
    var q = $('q').value.toLowerCase().split(/\s+/).filter(Boolean), st = $('f-st').value, y = $('f-yr').value, now = D.today.slice(0, 4);
    return D.rows.filter(function (r) {
      if (r.contractNo === fresh) return true;
      if (st && r.status !== st) return false;
      if (q.length) return q.every(function (w) { return r.find.indexOf(w) >= 0; });   // a search looks in all years
      return y === 'all' || (y === 'open' ? r.year >= now || /^(quoted|unsure|signed)$/.test(r.status) : r.year === y);
    });
  }
  function rowOf(r) {
    var tr = el('tr', 'r' + (open === r.contractNo ? ' open' : '') + (fresh === r.contractNo ? ' new' : '')), on = open === r.contractNo; tr.dataset.no = r.contractNo;
    function td(cls, x) { var d = el('td', cls); if (x && x.nodeType) d.appendChild(x); else d.textContent = x || ''; tr.appendChild(d); return d; }
    td('no', short(r.contractNo)); td('nw', dmy(r.date)); td('co', r.company); td('it', r.item); td('am', money(r.currency, r.amount));
    add(td('', pill(r.status)), r.signed ? el('span', 'sub', dmy(r.signed)) : null); td('rp', r.rep);
    var b = btn('sm', on ? 'Close' : r.status === 'price' ? 'View' : 'Edit', function (e) { e.stopPropagation(); toggle(r.contractNo); }); b.setAttribute('aria-expanded', String(on)); b.setAttribute('aria-label', b.textContent + ' ' + short(r.contractNo)); td('ac', b);
    tr.addEventListener('click', function () { if (String(window.getSelection())) return; toggle(r.contractNo); });
    return tr;
  }
  function draw() {
    if ($('f-st').value === 'removed') { drawGone(); return; }
    var box = $('box'), l = wanted(), t = el('table'), tb = el('tbody'), hr = el('tr'); clear(box);
    if (!l.length) { box.appendChild(el('div', 'empty', D.rows.length ? 'No contract found.' : 'No contracts yet.')); return; }
    [['No.'], ['Date'], ['Customer'], ['Machine / item'], ['Amount', 'am'], ['Status'], ['Sales rep'], ['']].forEach(function (h) { hr.appendChild(el('th', h[1], h[0])); });
    if (open && !l.slice(0, shown).some(function (r) { return r.contractNo === open; })) { open = ''; panel = null; }
    l.slice(0, shown).forEach(function (r) { tb.appendChild(rowOf(r)); if (panel && open === r.contractNo) tb.appendChild(panel.tr); });
    add(box, add(t, add(el('thead'), hr), tb));
    if (l.length > shown) box.appendChild(add(el('div', 'foot'), el('span', null, shown + ' of ' + l.length), btn('sm', 'Show 50 more', function () { shown += 50; draw(); })));
  }
  function drawGone() {   // the removed ones: who, when, Put back
    var box = clear($('box')), q = $('q').value.toLowerCase().split(/\s+/).filter(Boolean), t = el('table'), tb = el('tbody'), hr = el('tr'); open = ''; panel = null;
    var l = D.gone.filter(function (r) { var s = [r.contractNo, r.company, r.item, r.by].join(' ').toLowerCase(); return q.every(function (w) { return s.indexOf(w) >= 0; }); });
    if (!l.length) { box.appendChild(el('div', 'empty', D.gone.length ? 'No contract found.' : 'No contract was removed.')); return; }
    [['No.'], ['Customer'], ['Machine / item'], ['Amount', 'am'], ['Removed by'], ['']].forEach(function (h) { hr.appendChild(el('th', h[1], h[0])); });
    l.forEach(function (r) {
      var tr = el('tr', 'g'), st = el('div', 'st'), id = newId(), b = btn('sm', 'Put back', function () {
        b.disabled = true; b.textContent = 'Putting back…'; clear(st);
        post('ctr_remove', { requestId: id, contractNo: r.contractNo, back: true }).then(function (x) { D.gone = D.gone.filter(function (y) { return y.contractNo !== r.contractNo; }); fresh = r.contractNo; $('f-st').value = ''; put(x.row); draw(); said(short(r.contractNo) + ' is back in the list.'); },
          function (e) { b.disabled = false; b.textContent = e.unsure ? 'Try again' : 'Put back'; st.textContent = e.unsure ? UNSURE : e.message; st.className = 'st bad'; if (e.json && e.json.row) { put(e.json.row); reload(); } });
      });
      [['no', short(r.contractNo)], ['co', r.company], ['it', r.item], ['am', money(r.currency, r.amount)], ['', r.by + ' · ' + when(r.at)]].forEach(function (c) { tr.appendChild(el('td', c[0], c[1])); });
      b.setAttribute('aria-label', 'Put back ' + short(r.contractNo)); tb.appendChild(add(tr, add(el('td', 'ac'), b, st)));
    });
    add(box, add(t, add(el('thead'), hr), tb));
  }
  function said(text, more) { var m = $('msg'); clear(m); m.className = 'msg good'; m.textContent = text + ' '; if (more) m.appendChild(more); m.hidden = false; }
  function reload() { store(LIST, null); read(0); }
  function dropped(no, text) {   // a contract went off the list: here, or somebody else removed it
    var o = D.by[no]; if (o) { D.rows = D.rows.filter(function (r) { return r.contractNo !== no; }); delete D.by[no]; } if (open === no) { open = ''; panel = null; } draw(); if (text) msg(text); keepMsg = true; reload();
  }
  function toggle(no) {
    var was = open; open = was === no ? '' : no; panel = open ? makePanel(D.by[no]) : null; draw();
    var tr = $('box').querySelector('tr.r[data-no="' + CSS.escape(no) + '"]'); if (tr) { tr.querySelector('button').focus({ preventScroll: true }); if (open && tr.scrollIntoView) tr.scrollIntoView({ block: 'nearest' }); }
  }

  /* ---------- one row opened ---------- */
  function makePanel(r0) {
    var tr = el('tr', 'ed'), td = el('td'), P = { tr: tr, no: r0.contractNo }, r = r0, comps = [], one = null, hist = null, sending = false; td.colSpan = 8; tr.appendChild(td);
    P.refresh = function (x) { r = x; comps.forEach(function (c) { c.show(); }); };
    P.busy = function () { return sending || comps.some(function (c) { return c.dirty(); }) || tr.contains(document.activeElement) && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName); };

    // A field: ui = its inputs, get() = what they say now ({ field: value } or null when it is not complete), set(row) = show a row.
    function field(label, cls, ui, keys, get, set) {
      var box = el('div', 'f ' + (cls || '')), st = el('div', 'st'), id = 'f' + newId(), lab = el('label', null, label), main = ui.matches('input,select,textarea') ? ui : ui.querySelector('input,select,textarea'), seen = {}, busy = 0; st.setAttribute('role', 'status');
      if (main && !main.id) { main.id = id; lab.htmlFor = id; }
      var c = { box: box, say: say, save: save, seen: seen, dirty: function () { var g = get(); return !!busy || (g !== null && keys.some(function (k) { return !same(g[k], seen[k]); })); } };
      c.show = function (force) { if (!force && c.dirty()) return; keys.forEach(function (k) { seen[k] = r[k] === 0 ? null : r[k]; }); set(r); };   // what is typed and not saved stays, with what stood there when it was typed
      function say(text, kind, more) { clear(st); st.className = 'st ' + (kind || ''); st.textContent = text || ''; if (more) st.appendChild(more); }
      function undo(id) {
        var b = lnk('Undo', function () { b.disabled = true; go({ action: 'ctr_undo', id: id }, 'Undone', true); }, 'd'); return b;
      }
      function go(body, done, back) {   // send it; again with the same id when the answer was lost
        busy++; say('Saving…'); if (!body.requestId) body.requestId = newId();
        post(body.action, body).then(function (x) {
          busy--; put(x.row); c.show(true); say(done, 'ok', !back && x.logId ? undo(x.logId) : null); stale();
        }, function (e) {
          busy--; if (e.json && e.json.row) put(e.json.row);
          if (e.code === 'REMOVED') { dropped(r.contractNo, e.message); return; }
          if (e.code === 'CHANGED') { c.show(true); say(e.message, 'bad'); stale(); return; }
          if (e.unsure) { say(UNSURE, 'bad', lnk('Try again', function () { go(body, done, back); }, 'd')); return; }
          if (back) c.show(true);
          say(e.message, 'bad', back ? null : lnk('Put back', function () { c.show(true); say(''); }, 'd'));
        });
      }
      function save(now) {
        var n = now || get(), was = {}; if (n === null) return; if (!now && !c.dirty() || busy) return;
        Object.keys(n).forEach(function (k) { was[k] = seen[k] === undefined ? null : seen[k]; });
        go({ action: 'ctr_edit', contractNo: r.contractNo, was: was, now: n }, 'Saved');
      }
      add(box, lab, ui, st); comps.push(c); c.show(true); return c;
    }
    function text(label, key, cls, area) {
      var i = area ? el('textarea') : input('text'); i.maxLength = area ? 1000 : key === 'item' ? 300 : 120; if (area) i.rows = 2;
      var c = field(label, cls, i, [key], function () { var o = {}; o[key] = i.value.trim(); return o; }, function (x) { i.value = x[key] || ''; }); i.addEventListener('change', function () { c.save(); }); return c;
    }
    function day(label, key) { var i = input('date'), c = field(label, '', i, [key], function () { var o = {}; o[key] = i.value; return i.value ? o : null; }, function (x) { i.value = x[key] || ''; }); i.max = '2099-12-31'; i.addEventListener('change', function () { if (i.value > '2000') c.save(); }); return c; }

    function status() {
      var ui = el('div'), s = el('select'), sg = el('div', 'sg'), d = input('date', '', 'Signed on'), c;
      function set(x) {
        clear(s); clear(sg); clear(ui);
        if (x.status === 'cancelled') { ui.appendChild(add(el('div', 'txt'), pill('cancelled'), x.why ? el('span', null, x.why) : null)); return; }
        if (/^(paid|price)$/.test(x.status)) { ui.appendChild(add(el('div', 'txt'), pill(x.status))); return; }
        if (x.status === 'signed') { ui.appendChild(add(el('div', 'txt'), pill('signed'))); return; }
        if (PICK.indexOf(x.status) < 0) s.appendChild(opt(x.status, WORD[x.status][0], true));
        PICK.forEach(function (k) { s.appendChild(opt(k, WORD[k][0], k === x.status)); }); ui.appendChild(s);
      }
      c = field('Status', '', ui, ['status'], function () { return s.options.length ? { status: s.value } : null; }, set); s.setAttribute('aria-label', 'Status');
      s.addEventListener('change', function () {
        clear(sg); sg.remove(); c.say('');
        if (s.value !== 'signed') { c.save(); return; }
        d.value = D.today; d.max = D.today; add(ui, add(sg, d, btn('k', 'Save as signed', function () { if (!d.value) { d.focus(); return; } c.save({ status: 'signed', signed: d.value }); })));
        c.say('Signed on this day?'); d.focus();
      });
      return c;
    }
    function rep() {
      var s = el('select'), c = field('Sales rep', '', s, ['rep'], function () { return { rep: s.value }; }, function (x) {
        clear(s); s.appendChild(opt('', '—', !x.rep)); var l = D.reps.slice(); if (x.rep && l.indexOf(x.rep) < 0) l.unshift(x.rep); l.forEach(function (n) { s.appendChild(opt(n, n, n === x.rep)); });
      }); s.addEventListener('change', function () { c.save(); }); return c;
    }
    function amount() {
      var ui = el('div', 'two'), s = select(CUR.map(function (x) { return [x, x]; }), '', 'Currency'), i = input('text', '', 'Amount'), c; i.inputMode = 'decimal'; add(ui, s, i);
      c = field('Amount', '', ui, ['currency', 'amount'], function () { var n = num(i.value); return i.value.trim() === '' ? null : { currency: s.value || r.currency || '', amount: n === null ? i.value.trim() : n }; }, function (x) { if (s.options[0].value === '') s.removeChild(s.firstChild); if (CUR.indexOf(x.currency) < 0) s.insertBefore(opt('', x.currency || 'Choose'), s.firstChild); s.value = CUR.indexOf(x.currency) < 0 ? '' : x.currency; i.value = money('', x.amount); });
      [s, i].forEach(function (z) { z.addEventListener('change', function () { c.save(); }); }); return c;
    }
    function customer() {
      var i = input('text'), c; i.setAttribute('list', 'cust'); i.maxLength = 160;
      c = field('Customer', 'w2', i, ['company'], function () { return i.value.trim() ? { company: i.value.trim() } : null; }, function (x) { i.value = x.company; });
      i.addEventListener('change', function () { var k = known(i.value); if (k || window.confirm('"' + i.value.trim() + '" is not in the customer list yet. Add it as a new customer?')) c.save(); else c.show(true); }); return c;
    }
    function deposit() {
      var u = depUi(), c = field('Deposit', '', u.ui, ['dep'], function () { var v = u.get(); return v === undefined ? null : { dep: v }; }, function (x) { u.set(x.dep || null); }); u.on(function () { c.save(); }); return c;
    }

    if (r.fix) { td.appendChild(el('div', 'say', r.fix)); P.refresh = function () {}; return P; }
    if (r.paper || r.status === 'price') td.appendChild(add(el('div', 'paper'), el('span', null, r.status === 'price' ? 'An agent price list can only be read here.' : 'Customer, machine, amount and deposit are on the contract. To change them, open the contract.'), btn('k', r.status === 'price' ? 'Open price list' : 'Open contract', function () { if (r.status === 'price') S.openContract(r.contractNo); else window.open('generator.html?contract=' + encodeURIComponent(r.contractNo) + '&load=true', '_blank'); })));
    if (r.status === 'price') return P;
    var g = el('div', 'gr'), pd = null, sd, files = el('div', 'files'), fl = el('div'), paid = /^(paid|cancelled)$/.test(r.status); td.appendChild(g);
    g.appendChild(status().box);
    sd = day('Signed on', 'signed'); g.appendChild(sd.box);
    g.appendChild(rep().box);
    if (r.paper || paid) { pd = el('div', 'txt', r.paper ? '…' : dep(r.dep) || '—'); g.appendChild(add(el('div', 'f'), el('span', 'lb', 'Deposit'), pd)); } else g.appendChild(deposit().box);
    if (!r.paper && !paid) { g.appendChild(customer().box); g.appendChild(text('Machine / item', 'item', 'w2').box); g.appendChild(amount().box); g.appendChild(day('Contract date', 'date').box); }
    g.appendChild(text('Port / delivery', 'port', r.paper || paid ? 'w2' : 'w2').box); g.appendChild(text('Notes', 'note', r.paper || paid ? 'w2' : 'w4', true).box);
    function removal() {   // one quiet line; the backend says first what would happen, then one question
      var admin = (A.user() || {}).role === 'admin', box = el('div', 'rm'), id = newId(), what = r.status === 'signed' && admin ? 'Cancel this contract' : 'Remove this contract', name = short(r.contractNo) + ', ' + r.company, was = r.status; box.setAttribute('role', 'status');
      if (r.status === 'paid' || r.status === 'cancelled' && !(r.back && admin)) return null;
      function start() { clear(box); box.className = 'rm'; box.appendChild(r.back ? lnk('Put this contract back', function () { go({ back: true }); }) : lnk(what, look)); }
      function bad(e, again) { clear(box); box.className = 'rm ask'; if (e.code === 'REMOVED') { dropped(r.contractNo, e.message); return; } add(box, el('span', null, e.unsure ? UNSURE : e.message), btn('sm', e.unsure ? 'Try again' : 'OK', e.unsure ? again : start)); if (e.json && e.json.row) { put(e.json.row); was = e.json.row.status; } }
      function look() { was = r.status; clear(box); box.textContent = 'One moment…'; post('ctr_remove', { requestId: newId(), contractNo: r.contractNo }).then(question, function (e) { bad(e, look); }); }
      function question(x) {
        if (x.gone) { dropped(r.contractNo, name + ' was removed.'); return; }
        clear(box); box.className = 'rm ask'; var c = x.ask === 'cancel', w = input('text', '', 'Reason'), yes = btn('k', c ? 'Yes, cancel it' : 'Yes, remove it', function () { if (c && !w.value.trim()) { w.focus(); return; } go({ sure: true, was: x.status, why: w.value.trim(), know: (x.warn || []).length }); }); w.maxLength = 200; w.placeholder = 'Reason';
        add(box, el('b', null, (c ? 'Cancel ' : 'Remove ') + name + '?'), el('span', null, c ? 'It stays in the list as Cancelled and no longer counts as sold.' : 'It goes off every list. Its number is not used again. You find it under Removed and can put it back.'));
        (x.warn || []).forEach(function (t) { box.appendChild(el('span', 'wn', t)); }); if (c) box.appendChild(w); add(box, add(el('span', 'two2'), yes, btn('', 'Keep it', start))); (c ? w : yes).focus();
      }
      function go(b) {
        b.requestId = id; b.contractNo = r.contractNo; clear(box); box.textContent = b.back ? 'Putting back…' : 'Saving…';
        post('ctr_remove', b).then(function (x) {
          id = newId(); if (x.ask) { question(x); return; }
          if (x.gone) { var no = r.contractNo, u = lnk('Put back', function () { u.disabled = true; post('ctr_remove', { requestId: newId(), contractNo: no, back: true }).then(function (y) { put(y.row); draw(); said(short(no) + ' is back in the list.'); }, function (e) { msg(e.message); }); }, 'd'); dropped(no, ''); said(name + ' was removed.', u); return; }
          put(x.row); if (open === r.contractNo) { panel = makePanel(D.by[r.contractNo]); draw(); }
        }, function (e) { if (!e.unsure) id = newId(); bad(e, function () { go(b); }); });
      }
      start(); return box;
    }
    var show0 = P.refresh; P.refresh = function (x) { show0(x); sd.box.hidden = !/^(signed|paid)$/.test(x.status); sd.box.querySelector('input').disabled = x.status === 'paid'; }; P.refresh(r);

    if (/^(quoted|signed|hold|unsure)$/.test(r.status)) g.appendChild(add(el('div', 'f w4'), S.link('btn sm', 'Proforma invoice', 'proforma.html#no=' + encodeURIComponent(r.contractNo))));
    // files
    var pickF = el('input'); pickF.type = 'file'; pickF.accept = '.pdf,.xlsx,.xls'; pickF.hidden = true; pickF.setAttribute('aria-label', 'Add a file');
    g.appendChild(add(el('div', 'f w4'), el('span', 'lb', 'Files: the Excel file, the signed contract as PDF'), files, fl)); fl.setAttribute('role', 'status');
    function drawFiles() {
      clear(files); (one ? one.files : []).forEach(function (f) { files.appendChild(fileLine(r, f)); });
      var b = btn('sm', 'Add a file', function () { pickF.click(); }); b.disabled = sending; add(files, one ? null : el('span', 'st', 'Loading…'), b, pickF);
    }
    pickF.addEventListener('change', function () { var f = pickF.files[0]; pickF.value = ''; if (f && !sending) sendFile(r.contractNo, f, fl, function (x) { put(x.row); load(); }, function (on) { sending = on; drawFiles(); }); });
    // history
    var de = el('details'), hb = el('div'); add(de, el('summary', null, 'History'), hb); td.appendChild(de); de.addEventListener('toggle', function () { if (de.open) { drawHist(); if (hist === 'old') load(); } });
    function stale() { hist = 'old'; if (de.open) load(); }
    function load() {
      hist = ''; A.get('ctr_one', { no: r.contractNo }).then(function (x) {
        if (!x || x.ok !== true) throw new Error(A.message(x)); one = x; put(x.row); drawFiles(); drawHist();
        if (r.paper) pd.textContent = x.paperDep && !x.paperDep.see ? dep(x.paperDep) : 'See the contract';
      }).catch(function (e) { if (!one) { clear(files); add(files, el('span', 'st', 'Could not load the files: ' + e.message + ' '), lnk('Try again', load, 'd')); } else hist = 'old'; });
    }
    function drawHist() {
      clear(hb); if (!one) { hb.appendChild(el('div', 'empty', 'Loading…')); return; } if (!one.history.length) hb.appendChild(el('div', 'empty', 'Nothing was changed here yet.'));
      one.history.forEach(function (h) {
        var x = el('div', 'h' + (h.undone ? ' off' : '')); add(x, el('span', null, when(h.at) + ' · ' + h.by), el('span', null, (h.undo ? 'Undone: ' : '') + tell(h)));
        if (h.can) x.appendChild(lnk('Undo', function () { var b = this, body = { action: 'ctr_undo', requestId: b.dataset.k || (b.dataset.k = newId()) }; if (h.id) body.id = h.id; else body.team = h.team; b.disabled = true; b.textContent = 'Undoing…';
          post('ctr_undo', body).then(function (y) { put(y.row); comps.forEach(function (c) { c.say(''); }); load(); }, function (e) { b.disabled = false; b.textContent = e.unsure ? 'Try again' : 'Undo'; if (e.json && e.json.row) put(e.json.row); x.appendChild(el('span', 'st bad', e.unsure ? UNSURE : e.message)); }); }, 'd'));
        hb.appendChild(x);
      });
    }
    P.reload = load; add(td, removal()); drawFiles(); load(); return P;
  }
  var NAME = { rep: 'Sales rep', port: 'Port / delivery', note: 'Notes', dep: 'Deposit', signed: 'Signed on', company: 'Customer', item: 'Machine / item', date: 'Contract date', status: 'Status', amount: 'Amount', currency: 'Currency' };
  function when(at) { var d = new Date(at); return isNaN(d) ? '' : d.toLocaleString('en-GB', { timeZone: 'Asia/Kuala_Lumpur', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }).replace(',', ''); }
  function tell(h) {
    function v(o, k) { var x = o[k]; return k === 'dep' ? dep(x) : k === 'amount' ? money('', x) : /^(date|signed)$/.test(k) ? dmy(x) : k === 'status' ? (WORD[x] || [x])[0] : x; }
    if (h.what === 'added') return 'Added (made in Excel)';
    if (h.what === 'removed') return 'Removed'; if (h.what === 'put back') return 'Put back in the list'; if (h.what === 'cancelled') return 'Cancelled: ' + (h.now.why || '');
    if (h.what === 'terms') return Object.keys(h.now).map(function (k) { return { deposit: 'Deposit', lines: 'Payment lines', instalments: 'Instalments', tradein: 'Trade-in', total: 'Total on the contract' }[k] + ': ' + (h.old[k] || '-') + ' → ' + (h.now[k] || '-'); }).join(' · ');
    if (h.what === 'file') return h.now.name ? 'File added: ' + h.now.name : 'File taken off: ' + (h.old.name || '');
    var s = Object.keys(h.now).filter(function (k) { return !(h.what === 'status' && k === 'signed') && !same(h.old[k], h.now[k]); }).map(function (k) { return NAME[k] + ': ' + (v(h.old, k) || '(empty)') + ' → ' + (v(h.now, k) || '(empty)'); }).join(' · ');
    return (h.what === 'contract' ? 'Contract saved again. ' : '') + s + (h.what === 'status' && h.now.signed ? ', signed on ' + dmy(h.now.signed) : '');
  }

  /* ---------- parts used by the row and by the form ---------- */
  function num(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : null; }
  function known(n) { var k = norm(n), c = D.cust.filter(function (x) { return norm(x[0]) === k; })[0]; return c ? c[0] : ''; }
  function depUi() {   // 30 % · 20 % · 50 % · other % · a fixed amount · none · not filled in
    var ui = el('div', 'two dp'), s = select([['30', '30 %'], ['20', '20 %'], ['50', '50 %'], ['pct', 'Other %'], ['amount', 'Fixed amount'], ['none', 'No deposit'], ['', 'Not filled in']], '30', 'Deposit'), i = input('text', '', 'Deposit value'), fn = null; i.inputMode = 'decimal'; add(ui, s, i);
    function look() { i.hidden = !/^(pct|amount)$/.test(s.value); i.placeholder = s.value === 'pct' ? 'e.g. 25' : 'Amount'; }
    s.addEventListener('change', function () { i.value = ''; look(); if (i.hidden) { if (fn) fn(); } else i.focus(); }); i.addEventListener('change', function () { if (fn && i.value.trim()) fn(); }); look();
    return { ui: ui, on: function (f) { fn = f; }, input: i,
      get: function () { var v = s.value, n = num(i.value.replace('%', '')); return v === '' ? null : v === 'none' ? { none: true } : v === 'pct' || v === 'amount' ? (n === null ? undefined : v === 'pct' ? { pct: n } : { amount: n }) : { pct: Number(v) }; },
      set: function (d) { s.value = !d ? '' : d.none ? 'none' : d.amount ? 'amount' : ['30', '20', '50'].indexOf(String(d.pct)) >= 0 ? String(d.pct) : 'pct'; i.value = d && d.amount ? money('', d.amount) : d && s.value === 'pct' ? String(d.pct) : ''; look(); } };
  }
  function size(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB'; }
  // A moving bar with the seconds. The server tells nothing on the way, so no percentage is shown: it would be made up. → stop()
  function bar(box, title, text) {
    var t0 = Date.now(), n = el('span'), b = el('div', 'bar2'), t; clear(box); box.className = 'up'; b.setAttribute('role', 'progressbar'); b.setAttribute('aria-label', title); n.setAttribute('aria-hidden', 'true');
    function tick() { n.textContent = text + ' · ' + Math.round((Date.now() - t0) / 1000) + ' s'; } tick(); t = setInterval(tick, 1000);
    add(box, el('b', null, title), add(b, el('i')), n); return function () { clearInterval(t); };
  }
  var sendingN = 0;
  window.addEventListener('beforeunload', function (e) { if (sendingN) { e.preventDefault(); e.returnValue = ''; } });
  // box = where the bar and the result stand; busy(true | false) = a file is on its way
  function sendFile(no, f, box, done, busy, id) {
    var k = id || newId(), stop = function () {}, rd = new FileReader();
    function result(ok, title, text, more) {
      stop(); clear(box); box.className = 'up ' + (ok ? 'ok' : 'bad'); add(box, el('b', null, (ok ? '✓ ' : '✕ ') + title), el('span', null, text), more);
      if (box.isConnected) return;   // else the row was closed meanwhile: the result stands at the top, and the row reads its files again when it is open once more
      if (ok) said(short(no) + ': ' + title + ' ' + f.name); else msg(short(no) + ': ' + title + ' ' + f.name + '. Please open the contract and look at its files.');
      if (panel && open === no && panel.reload) panel.reload();
    }
    function again(id2) { return btn('sm', 'Try again', function () { sendFile(no, f, box, done, busy, id2); }); }
    if (f.size > MAX) { result(false, 'File not added.', f.name + ' is too large: ' + size(f.size) + ' (6 MB at most).'); return; }
    if (!/\.(pdf|xlsx|xls)$/i.test(f.name)) { result(false, 'File not added.', 'Only the Excel file or the signed contract as PDF can be added.'); return; }
    function end() { sendingN--; busy(false); }
    sendingN++; busy(true); stop = bar(box, 'Adding ' + f.name + '…', size(f.size) + ' · Please keep this page open'); box.scrollIntoView({ block: 'nearest' });
    rd.onerror = function () { end(); result(false, 'File not added.', 'The file could not be read.', again()); };
    rd.onload = function () {
      post('ctr_file', { requestId: k, contractNo: no, name: f.name, base64: String(rd.result).split(',')[1] || '' }, WAITF).then(function (x) {
        end(); result(true, 'File added.', f.name + ' · ' + size(f.size), /\.pdf$/i.test(f.name) ? btn('sm', 'Preview', function () { preview(short(no) + ' · ' + f.name, f.name, function () { return Promise.resolve(new Blob([f], { type: 'application/pdf' })); }); }) : null); done(x);
      }, function (e) {
        end(); if (e.unsure) result(false, 'Not sure if the file was added.', 'No clear answer came back. Try again: it is never added twice.', again(k)); else result(false, 'File not added.', e.message, /^(BUSY|SERVER)$/.test(e.code) ? again() : null);
      });
    };
    rd.readAsDataURL(f);
  }
  function fileLine(r, f) {   // one file: what it is, and Preview (PDF) or Download (Excel)
    var pdf = f.kind === 'signed', st = el('span', 'fs'), b = btn('sm', pdf ? 'Preview' : 'Download', function () {
      clear(st); if (pdf) { preview(short(r.contractNo) + ' · ' + r.company, '', function () { return stored(r.contractNo, f); }); return; }
      b.disabled = true; b.textContent = 'Downloading…'; stored(r.contractNo, f).then(function (x) { save(x, x.name); }).catch(function (e) { st.textContent = 'Could not open the file: ' + e.message; }).then(function () { b.disabled = false; b.textContent = 'Download'; });
    }); st.setAttribute('role', 'status');
    return add(el('div', 'fi'), el('span', 'fn', (pdf ? 'Signed contract' : 'Excel file') + (f.name ? ' · ' + f.name : '')), b, st);
  }
  function stored(no, f) {   // the file as the backend has it, asked with this sign-in: nobody needs a Drive link
    return A.get('ctr_fileGet', { no: no, id: f.id }).then(function (r) {
      if (!r || r.ok !== true || !/^application\/(pdf|vnd\.ms-excel|vnd\.openxmlformats-officedocument\.spreadsheetml\.sheet)$/.test(r.type)) throw new Error(A.message(r));
      var s = window.atob(r.base64), a = new Uint8Array(s.length), i; for (i = 0; i < s.length; i++) a[i] = s.charCodeAt(i);
      var b = new Blob([a], { type: r.type }); b.name = r.name; return b;
    });
  }
  function drop(u) { setTimeout(function () { URL.revokeObjectURL(u); }, 600000); }
  function save(b, name) { var l = el('a'); l.href = URL.createObjectURL(b); drop(l.href); l.download = name; document.body.appendChild(l); l.click(); l.remove(); }
  function preview(title, name, get) {   // a computer: over the page. A phone shows only the first page of a PDF inside a page, so there it gets its own tab
    var big = navigator.pdfViewerEnabled !== false && window.matchMedia('(min-width:761px) and (pointer:fine)').matches, w = big ? null : window.open('', '_blank');
    var d = el('dialog', 'pv'), body = el('div', 'pb'), acts = el('span', 'pa'), stop = function () {}, u = ''; if (w) try { w.document.title = title; w.document.body.textContent = 'Opening the file…'; } catch (e) {} add(d, add(el('div', 'ph'), el('b', null, title), acts, btn('sm', 'Close', function () { d.close(); })), body); d.setAttribute('aria-label', 'Preview: ' + title);
    d.addEventListener('close', function () { stop(); if (u) drop(u); d.remove(); }); document.body.appendChild(d); d.showModal(); go();
    function go() {
      var box = el('div'); clear(body).appendChild(box); stop = bar(box, 'Opening the file…', 'Please wait');
      get().then(function (b) {
        stop(); if (!d.open) { if (w) w.close(); return; } u = URL.createObjectURL(b);
        if (w && !w.closed) { w.location.replace(u); d.close(); return; }
        var t = el('a', 'btn sm', 'Open in a new tab'), l = el('a', 'btn sm', 'Download'); t.href = l.href = u; t.target = '_blank'; l.download = name || b.name || 'contract.pdf'; clear(acts); add(acts, t, l); clear(body);
        if (big) { var fr = el('iframe'); fr.title = title; fr.src = u; body.appendChild(fr); } else body.appendChild(el('div', 'empty', 'The file is ready. Press Open in a new tab.'));
      }).catch(function (e) {
        stop(); if (w) { w.close(); w = null; } clear(box); box.className = 'up bad'; add(box, el('b', null, '✕ Could not open the file.'), el('span', null, (e && e.message) || ''), btn('sm', 'Try again', go));
      });
    }
  }

  /* ---------- add a contract made in Excel ---------- */
  var F = null;
  function openForm() {
    if (F) { $('form').scrollIntoView({ block: 'nearest' }); return; }
    var box = clear($('form')), old = null, f = F = { id: newId(), next: '', auto: true }; box.className = 'card'; box.hidden = false; $('add').hidden = true;
    try { old = JSON.parse(store(DRAFT) || 'null'); } catch (e) {} if (old && old.id) f.id = old.id;
    var nb = el('div', 'num'), big = el('b', null, '…'), own = input('text', '', 'Contract number'), sw = lnk('I already have a number', function () { mode(!f.auto); }), g = el('div', 'gr'), say = el('div', 'say'), I = {}; own.placeholder = '27-0012'; own.maxLength = 40; say.setAttribute('role', 'alert');
    function mode(auto) { f.auto = auto; f.sure = false; big.hidden = !auto; own.hidden = auto; sw.textContent = auto ? 'I already have a number' : 'Use the next number instead'; if (!auto) own.focus(); keep(); }
    function cell(label, node, cls, key) { var b = el('div', 'f ' + (cls || '')), l = el('label', null, label), m = node.matches('input,select,textarea') ? node : node.querySelector('select,input'); m.id = 'n-' + key; l.htmlFor = m.id; I[key] = m; g.appendChild(add(b, l, node)); return b; }
    var cu = input('text'), hint = el('div', 'st'), it = input('text'), da = input('date', D.today), am = input('text'), cy = select(CUR.map(function (x) { return [x, x]; }), 'MYR', 'Currency'), dp = depUi(), st = select(PICK.map(function (k) { return [k, WORD[k][0]]; }), 'quoted'), sd = input('date', D.today), rp = select([['', '—']].concat(D.reps.map(function (n) { return [n, n]; })), ''), po = input('text'), no = el('textarea'), fi = el('input'), touched = false;
    cu.setAttribute('list', 'cust'); cu.maxLength = 160; it.maxLength = 300; am.inputMode = 'decimal'; po.maxLength = 120; no.maxLength = 1000; no.rows = 2; fi.type = 'file'; fi.accept = '.pdf,.xlsx,.xls'; sd.max = D.today;
    cell('Customer', cu, 'w2', 'company').appendChild(hint); cell('Machine / item', it, 'w2', 'item'); var two = add(el('div', 'two'), cy, am); cell('Amount', two, '', 'currency'); I.amount = am; am.id = 'n-amount'; am.setAttribute('aria-label', 'Amount'); cell('Deposit', dp.ui, '', 'dep'); cell('Contract date', da, '', 'date'); cell('Sales rep', rp, '', 'rep');
    cell('Status', st, '', 'status'); var sb = cell('Signed on', sd, '', 'signed'); cell('Port / delivery', po, 'w2', 'port'); cell('Notes', no, 'w2', 'note'); cell('Excel file or signed PDF (can be added later)', fi, 'w2', 'file');
    function look() {
      sb.hidden = st.value !== 'signed'; var k = known(cu.value), t = cu.value.trim(); hint.textContent = t && !k ? 'New customer: added to the customer list when you save.' : '';
      if (!touched) { var r = k ? D.rep[norm(k)] || '' : ''; if (r && !Array.prototype.some.call(rp.options, function (o) { return o.value === r; })) rp.appendChild(opt(r, r)); rp.value = r; }
    }
    function vals() { return { company: cu.value.trim(), item: it.value.trim(), currency: cy.value, amount: am.value.trim(), date: da.value, dep: dp.get(), port: po.value.trim(), note: no.value.trim(), rep: rp.value, status: st.value, signed: st.value === 'signed' ? sd.value : '' }; }
    function keep() { var v = vals(); v.id = f.id; v.auto = f.auto; v.number = own.value; v.touched = touched; if (v.company || v.item || v.amount) store(DRAFT, JSON.stringify(v)); }   // nothing typed is lost when the page is left
    if (old) { cu.value = old.company || ''; it.value = old.item || ''; cy.value = old.currency || 'MYR'; am.value = old.amount || ''; da.value = old.date || D.today; if (old.dep !== undefined) dp.set(old.dep); po.value = old.port || ''; no.value = old.note || ''; st.value = old.status || 'quoted'; sd.value = old.signed || D.today; own.value = old.number || ''; touched = !!old.touched; look(); if (touched) { if (old.rep && D.reps.indexOf(old.rep) < 0) rp.appendChild(opt(old.rep, old.rep)); rp.value = old.rep || ''; } }
    rp.addEventListener('change', function () { touched = true; }); own.addEventListener('input', function () { f.sure = false; });
    g.addEventListener('input', function (e) { e.target.classList.remove('bad-f'); if (!f.busy) clear(say); look(); keep(); }); g.addEventListener('change', function () { look(); keep(); }); own.addEventListener('change', keep);
    var save = btn('go', 'Save', send), cancel = btn('', 'Cancel', function () { store(DRAFT, null); closeForm(); }), yes = btn('', '', function () { f.sure = true; send(); }); yes.hidden = true;
    function number(no) { f.next = no; big.textContent = S.shortNo(no); }
    function ask() { A.get('ctr_next', {}).then(function (r) { if (!r || r.ok !== true) throw new Error(A.message(r)); if (!f.busy && F === f) number(r.next); }).catch(function (e) { if (F !== f || f.next) return; clear(say); add(say, el('span', null, 'Could not get the next number: ' + e.message + ' '), lnk('Try again', function () { clear(say); ask(); }, 'd')); }); }
    function send() {
      if (f.busy) return; var v = vals(), miss = ['company', 'item', 'amount', 'date'].filter(function (k) { return !v[k]; })[0]; Object.keys(I).forEach(function (k) { I[k].classList.remove('bad-f'); }); yes.hidden = true; clear(say);
      if (!f.auto && !own.value.trim()) { say.textContent = 'Please enter the contract number.'; own.focus(); return; }
      if (f.auto && !f.next) { say.textContent = 'The number is still loading. Please press Save again in a moment.'; return; }
      if (miss) { say.textContent = { company: 'Please enter the customer.', item: 'Please enter the machine or item.', amount: 'Please enter the amount.', date: 'Please enter the contract date.' }[miss]; I[miss].classList.add('bad-f'); I[miss].focus(); return; }
      if (v.dep === undefined) { say.textContent = 'Please enter the deposit.'; dp.input.focus(); return; }
      var file = fi.files[0]; if (file && file.size > MAX) { say.textContent = 'The file is too large (6 MB at most).'; return; }
      f.busy = true; save.disabled = cancel.disabled = yes.disabled = true; save.textContent = 'Saving…'; v.requestId = f.id; v.number = f.auto ? f.next : own.value.trim(); v.auto = f.auto; if (f.sure) v.sure = true;
      post('ctr_add', v).then(function (r) { store(DRAFT, null); finished(r, file); }, function (e) {
        f.busy = false; save.disabled = cancel.disabled = yes.disabled = false; save.textContent = 'Save'; var j = e.json || {};
        say.textContent = e.unsure ? UNSURE + 'Press Save again: it is never saved twice.' : e.message;
        if (j.next && f.auto) number(j.next); if (e.code === 'FIELD' && I[j.field]) { I[j.field].classList.add('bad-f'); I[j.field].focus(); }
        if (e.code === 'NUMBER_FAR') { yes.textContent = 'Yes, save ' + own.value.trim(); yes.hidden = false; } if (/^(DUPLICATE|NUMBER)$/.test(e.code)) own.focus();
        if (e.code === 'ALREADY_SAVED') { f.id = newId(); put(j.row); draw(); }
      });
    }
    add(nb, el('span', 'sub', 'Contract number'), big, own, sw); own.hidden = true;
    add(box, el('h2', null, 'Add a contract made in Excel'), nb, g, say, add(el('div', 'acts'), save, yes, cancel, el('span', 'sub', 'The number is yours when it is saved.')));
    if (old && old.auto === false) { f.auto = false; big.hidden = true; own.hidden = false; sw.textContent = 'Use the next number instead'; }
    look(); ask(); cu.focus({ preventScroll: true });
  }
  function closeForm() { F = null; $('form').hidden = true; clear($('form')); $('add').hidden = false; }
  function finished(r, file) {
    var box = clear($('form')), no = r.row.contractNo, st = el('div', 'st'), ub = el('div'), cp, ab, pk = el('input'); ub.setAttribute('role', 'status'); F = null; box.className = 'card done'; fresh = no; put(r.row); if (r.newCustomer) { D.cust.push([r.row.company, r.row.rep]); D.rep[norm(r.row.company)] = r.row.rep; list(); } draw();
    function say(t, k, more) { clear(st); st.className = 'st ' + (k || ''); st.textContent = t; if (more) st.appendChild(more); }
    cp = btn('k', 'Copy number', function () { var ok = function () { cp.textContent = 'Copied'; }; if (navigator.clipboard) navigator.clipboard.writeText(no).then(ok, function () { say(no); }); else say(no); });
    pk.type = 'file'; pk.accept = '.pdf,.xlsx,.xls'; pk.hidden = true; pk.setAttribute('aria-label', 'Add a file'); pk.addEventListener('change', function () { var f = pk.files[0]; pk.value = ''; if (f) up(f); });
    function up(f) { sendFile(no, f, ub, function (x) { put(x.row); }, function (on) { ab.disabled = on; }); }
    ab = btn('', 'Add a file', function () { pk.click(); });
    add(box, el('h2', null, 'Saved' + (r.again ? ' before' : '') + ': ' + r.row.company), add(el('div', 'num'), el('b', null, S.shortNo(no)), el('span', null, 'Write this number in the Excel file: ' + no)),
      r.notSigned ? el('div', 'say', 'It is saved as Quoted, but not yet as Signed: ' + r.notSigned + ' Open its row below and choose Signed.') : null,
      add(el('div', 'acts'), cp, ab, pk, btn('', 'Add another contract', function () { closeForm(); openForm(); }), btn('', 'Close', function () { fresh = ''; closeForm(); draw(); })), st, ub);
    if (file) up(file); box.scrollIntoView({ block: 'nearest' });
  }
  function list() { var d = $('cust') || document.body.appendChild(el('datalist')); d.id = 'cust'; clear(d); D.cust.forEach(function (c) { var o = el('option'); o.value = c[0]; d.appendChild(o); }); }

  /* ---------- start ---------- */
  var missed = false;   // the address names a contract the older list does not have yet: looked for again in the newest list
  function hash() { missed = false;   // #add = the form, #no=<number> = that contract opened (from other pages)
    var h = window.location.hash, m = /^#no=(.+)$/.exec(h), no; if (h === '#add') openForm(); if (!m) return;
    try { no = decodeURIComponent(m[1]); } catch (e) { return; } if (!D.by[no]) { missed = true; msg('Contract ' + S.shortNo(no) + ' was not found.'); return; }
    $('q').value = S.shortNo(no).trim(); $('f-st').value = ''; if (open !== no) toggle(no);
  }
  function read(freshMs) { S.read('ctr_list', freshMs, function (r) { if (!Array.isArray(r.rows)) { msg('The list could not be read. Please reload the page.'); return; } var first = !D.ok; readAt = Date.now(); if (!keepMsg) msg(''); keepMsg = false; take(r); list(); $('main').hidden = false; if (first || missed) hash(); }, function (text) { $('main').hidden = false; if (!D.ok) clear($('box')).appendChild(add(el('div', 'empty'), el('span', null, 'Could not load the contracts: ' + text + ' '), lnk('Try again', function () { clear($('box')).appendChild(el('div', 'empty', 'Loading…')); read(0); }, 'd'))); else msg('Could not load the newest list: ' + text); }); }
  function blocked(text) { var b = clear($('blocked')); $('main').hidden = true; b.hidden = false; add(b, el('h2', null, 'Contracts'), el('p', 'empty', text), S.link('btn', 'Home', 'home.html')); }

  if (!A.hasSession()) { A.require('deals'); return; }
  [['', 'All statuses']].concat(['quoted', 'signed', 'paid', 'hold', 'lost', 'unsure', 'cancelled', 'removed'].map(function (k) { return [k, WORD[k][0]]; })).forEach(function (x) { $('f-st').appendChild(opt(x[0], x[1])); });
  $('f-yr').appendChild(opt('open', 'This year and still open')); $('box').appendChild(el('div', 'empty', 'Loading…')); $('main').hidden = false;
  $('add').addEventListener('click', openForm); var tq = 0;
  $('q').addEventListener('input', function () { clearTimeout(tq); tq = setTimeout(function () { shown = 50; fresh = ''; draw(); }, 120); });
  ['f-st', 'f-yr'].forEach(function (id) { $(id).addEventListener('change', function () { shown = 50; fresh = ''; draw(); }); });
  window.addEventListener('hashchange', hash);
  document.addEventListener('visibilitychange', function () { if (!document.hidden && D.ok && Date.now() - readAt > 60000) { store(LIST, null); read(0); } });   // back on this tab: what the others changed meanwhile
  A.require('deals').then(function () { read(0); }, function (e) { if (e && e.code === 'FORBIDDEN') blocked(e.message); else if (!/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) { $('main').hidden = true; blocked((e && e.message) || 'Please reload the page.'); } });
})();
