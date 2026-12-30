/* Sen invoice-entry.js v1.1 (2026-12-29: says what the customer has already paid on the chosen contract) v1.0 (2026-12-28) - the first part of invoices.html: each invoice made in AutoCount is typed here once, in place of the office's own Excel file.
 *   a form for the next invoice, the month as in that Excel file (parts / refurbished / new machines, each with a total), Export, and two quiet lists: PO missing,
 *   signed contracts without an invoice.
 * Loaded before the page's own script, which calls InvoiceEntry.start(H, user) with its helpers (H). The backend (Invoice.js, v11.26) checks everything again.
 * Nothing typed is lost: what is in the form and what is not saved yet stays in this browser (localStorage, per account) until the backend has said "saved".
 * Every saving carries its own id, so pressing twice or trying again after a lost answer never records an invoice twice.
 * Every value goes on screen with textContent. */
(function (global) {
  'use strict';
  var KINDS = [['S', 'Parts / service'], ['IN/R/', 'Refurbished'], ['IN/N/', 'New machine']], CURS = ['MYR', 'USD', 'SGD'];
  var SINCE = '2026-12-01';   // "Signed, no invoice yet" starts with contracts signed from this day: older ones were invoiced before the CRM knew, or are quotes that were never settled
  var MAX_PDF = 6 * 1024 * 1024, SIDE = 2000;
  var WHY = ['Cancelled in AutoCount', 'Entered twice', 'Wrong invoice', 'Other'];
  var UNSURE = 'Not sure if it saved (no clear answer). Press Try again: an invoice is never recorded twice.';
  var H, me, el, add, clear, btn, $, D = { inv: null, con: [], byNo: {}, cust: [], today: '' }, F, stash = null, Q = [], notes = [], month = '', pumping = false, editing = false, loadErr = '', FILES = {}, seq = 0, poBusy = {}, poErr = {};

  /* ---------- small helpers ---------- */
  function money(n) { return H.money(n); }
  function r2(n) { return Math.round(n * 100) / 100; }
  function short(no) { var m = /(\d{2}-\d{1,6}\s*(?:\([^)]*\))?)\s*$/.exec(no); return m ? m[1] : no; }
  function parse(no) { var m = /^(S|IN\/N\/|IN\/R\/)(\d{2})-(\d{1,6})([A-Z]?)$/.exec(clean(no)); return m ? { kind: m[1], yy: m[2], n: Number(m[3]), w: m[3].length } : /^CS-\d{1,8}$/.test(clean(no)) ? { kind: 'CS' } : null; }
  function clean(no) { return String(no || '').toUpperCase().replace(/\s+/g, ''); }
  function num(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }   // commas only where thousands have them
  function meant(s) { var m = /^(\d[\d,]*),(\d{1,2})$/.exec(String(s).trim()); return m ? [m[1].replace(/,/g, '') + '.' + m[2], m[1].replace(/,/g, '') + m[2]].map(Number) : null; }   // "12,50": 12.50 or 1,250? Never guessed
  function nice(d) { return H.day(d); }
  function dmy(s) { return H.dmy(s); }
  function live() { return (D.inv || []).filter(function (i) { return !i.void; }); }
  function blank(date) { return { date: date || D.today || H.today(), kind: 'S', no: '', auto: true, customer: '', contracts: [], po: '', amt: { MYR: '', USD: '', SGD: '' }, touched: false, yes: {}, rid: H.newId() }; }
  function dirty(f) { return !!(f.customer.trim() || f.contracts.length || f.po.trim() || f.touched || FILES[f.rid] || !f.auto); }
  // One customer whatever the dots, the legal form or a "(DP)" / "(Bal)" behind the name
  function core(s) { return String(s || '').toUpperCase().normalize('NFKC').replace(/\((?:\d(?:ST|ND|RD|TH)\s*)?(?:DP|BAL|BALANCE|DEPOSIT)\)/g, ' ').replace(/S\/B/g, ' ').replace(/[.'’]/g, '').replace(/[^A-Z0-9À-￿]+/g, ' ').replace(/\b(SDN|BHD|PTE|LTD|LIMITED|LLC|CO|COMPANY|CORP|CORPORATION|INC|INCORPORATED|PT|CV|TBK|GMBH|SYKT|SYARIKAT)\b/g, ' ').replace(/\s+/g, ''); }

  /* ---------- what is kept in this browser ---------- */
  function key() { return 'sen_inv_draft_' + (me && me.uid || ''); }
  function keep() {
    var o = { f: stash || (F && !F.was ? F : null), q: Q.map(function (q) { return { f: q.f, said: q.state === 'unsure' || q.state === 'saving' }; }) };
    try { if ((o.f && dirty(o.f)) || o.q.length) localStorage.setItem(key(), JSON.stringify(o)); else localStorage.removeItem(key()); } catch (e) {}
  }
  function recall() {
    var o = null; try { o = JSON.parse(localStorage.getItem(key()) || 'null'); } catch (e) {}
    function ok(f) { return f && typeof f === 'object' && typeof f.rid === 'string' && Array.isArray(f.contracts) && f.amt && typeof f.customer === 'string' && typeof f.po === 'string'; }
    if (!o) return;
    if (ok(o.f)) F = Object.assign(blank(), o.f, { was: undefined });
    (Array.isArray(o.q) ? o.q : []).forEach(function (q) { if (ok(q.f)) Q.push({ f: q.f, state: 'unsure', text: q.said ? UNSURE : 'Not saved yet.' }); });
  }

  /* ---------- numbers ---------- */
  // The next number goes on from the highest one of the same year; in a new year from the highest one there is (S27- follows S26-). It is only a proposal.
  function lastNo(kind, yy) {
    var a = 0, b = 0, w = 4;
    (D.inv || []).map(function (i) { return i.invoiceNo; }).concat(Q.map(function (q) { return q.f.no; })).forEach(function (no) { var p = parse(no); if (!p || p.kind !== kind) return; if (p.yy === yy) { a = Math.max(a, p.n); w = p.w; } b = Math.max(b, p.yy <= yy ? p.n : 0); });
    return { n: a || b, w: w };
  }
  function propose() { if (!D.inv || !F.auto || F.was) return; var yy = F.date.slice(2, 4), l = lastNo(F.kind, yy); F.no = /^\d\d$/.test(yy) ? F.kind + yy + '-' + String(l.n + 1).padStart(l.w, '0') : ''; }
  function used(no) { return (D.inv || []).filter(function (i) { return i.invoiceNo === no && i.invoiceNo !== F.was; })[0] || Q.filter(function (q) { return q.f.no === no; })[0]; }

  /* ---------- amounts of a contract ---------- */
  // Invoiced so far in the contract's own currency; null when an invoice for several contracts cannot be split
  function invoiced(no, except) {
    var c = D.byNo[no], sum = 0, bad = false;
    live().forEach(function (i) {
      if (i.invoiceNo === except || i.contracts.indexOf(no) === -1) return;
      var all = i.contracts.map(function (n) { return D.byNo[n]; }), tot = all.reduce(function (s, x) { return s + (x ? x.amount : NaN); }, 0);
      if (i.currency !== c.cur) bad = true; else if (all.length === 1) sum += i.amount; else if (r2(tot) === i.amount) sum += c.amount; else bad = true;
    });
    return bad ? null : r2(sum);
  }
  function amount() { var c = CURS.filter(function (k) { return String(F.amt[k]).trim() !== ''; }); return c.length === 1 ? { cur: c[0], n: num(F.amt[c[0]]) } : null; }
  function autofill() {   // the open amount of the contract, unless an amount was typed
    if (F.touched || F.was) return;
    var cs = F.contracts.map(function (n) { return D.byNo[n]; }).filter(Boolean); CURS.forEach(function (k) { F.amt[k] = ''; if (U[k]) U[k].value = ''; });
    if (firstOfMachine()) { deposit(cs[0].no); return; }   // mostly a deposit: nothing is filled in, hints() offers the full amount and the deposit
    if (!cs.length || cs.some(function (c) { return c.cur !== cs[0].cur || CURS.indexOf(c.cur) === -1; })) return;
    var n = r2(cs.reduce(function (s, c) { var i = invoiced(c.no); return s + c.amount - (i === null ? 0 : Math.min(i, c.amount)); }, 0));
    if (n > 0) { F.amt[cs[0].cur] = money(n); if (U[cs[0].cur]) U[cs[0].cur].value = F.amt[cs[0].cur]; }
  }
  var DEP = {};   // contract → what its own file says about the deposit
  function firstOfMachine() {   // the first invoice of one machine contract
    var c = F.contracts.length === 1 && D.byNo[F.contracts[0]]; return !!c && !F.was && F.kind !== 'S' && c.amount > 0 && CURS.indexOf(c.cur) !== -1 && !live().some(function (i) { return i.contracts.indexOf(c.no) !== -1; }) && !Q.some(function (q) { return q.f.contracts.indexOf(c.no) !== -1; });
  }
  function deposit(no) { if (DEP[no]) return; DEP[no] = { wait: true }; H.api('GET', 'inv_dep', { contractNo: no }).then(function (r) { DEP[no] = r; hints(); }, function () { DEP[no] = { pct: 30 }; hints(); }); }
  // What came in on a contract (Money.js): said under the form, and one word in "Signed, no invoice yet". Without an answer nothing is said.
  var CAME = {}, WORD = {}, worded = '';
  function came(no) {
    if (CAME[no]) return CAME[no]; CAME[no] = { t: '' };
    H.api('GET', 'mon_of', { nos: JSON.stringify([no]) }).then(function (r) {
      var d = r.deals[0], l = d && d.money[d.money.length - 1]; if (!l) return;
      CAME[no].t = c2(d.currency, d.paid) + ' is in' + (d.money.length > 1 ? ' (' + d.money.length + ' payments, last ' + nice(l.date) + ')' : ' (' + [l.label, nice(l.date)].filter(String).join(', ') + ')') + (d.left ? '. Still to pay ' + c2(d.currency, d.left) + '.' : d.left === 0 ? '. Paid in full.' : '.'); hints();
    }, function () {});
    return CAME[no];
  }
  function c2(cur, n) { return cur + ' ' + money(n); }
  function askWords(nos) { var k = nos.join(); if (!k || k === worded) return; worded = k; H.api('GET', 'mon_words', { nos: JSON.stringify(nos.slice(0, 80)) }).then(function (r) { WORD = r.words; drawLists(); }, function () {}); }
  function use(cur, n) { CURS.forEach(function (k) { F.amt[k] = U[k].value = k === cur ? money(n) : ''; }); F.touched = true; hints(); keep(); U[cur].focus(); }

  /* ---------- a box with a list under it ---------- */
  function combo(input, find, pick) {   // find(text) -> [{ t, s, v }]
    var box = el('div', 'pick'), at = 0, items = []; box.setAttribute('role', 'listbox'); box.hidden = true; input.autocomplete = 'off';
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-expanded', 'false');
    function shut() { box.hidden = true; input.setAttribute('aria-expanded', 'false'); }
    function mark() { Array.prototype.forEach.call(box.children, function (c, i) { c.classList.toggle('on', i === at); if (i === at) c.scrollIntoView({ block: 'nearest' }); }); }
    function show() {
      items = find(input.value.trim()); at = 0; clear(box);
      items.forEach(function (x, i) {
        var o = add(el('div', 'opt'), el('b', null, x.t), x.s ? el('span', null, x.s) : null); o.setAttribute('role', 'option');
        o.addEventListener('mousedown', function (e) { e.preventDefault(); }); o.addEventListener('click', function () { take(i); }); box.appendChild(o);
      });
      box.hidden = !items.length; input.setAttribute('aria-expanded', String(!box.hidden)); mark();
    }
    function take(i) { shut(); pick(items[i].v); }
    input.addEventListener('focus', show); input.addEventListener('input', show); input.addEventListener('click', show); input.addEventListener('blur', shut);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { shut(); return; }
      if (e.key === 'ArrowDown' && box.hidden) { show(); return; }
      if (box.hidden) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length; mark(); }
      else if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); take(at); }
    });
    return box;
  }
  function findCustomer(q) {
    q = q.toUpperCase(); if (q.length < 2) return [];
    var hit = D.cust.filter(function (c) { return c.toUpperCase().indexOf(q) !== -1; }).sort(function (a, b) { return a.toUpperCase().indexOf(q) - b.toUpperCase().indexOf(q); });
    return hit.length === 1 && hit[0] === F.customer ? [] : hit.slice(0, 12).map(function (c) { return { t: c, v: c }; });
  }
  function findContract(q) {
    var k = core(F.customer), u = q.toUpperCase(), mine = function (c) { return !!k && core(c.co) === k; };
    if (u.length < 2 && !k) return [];
    return D.con.filter(function (c) { return F.contracts.indexOf(c.no) === -1 && (u.length < 2 ? mine(c) : c.no.toUpperCase().indexOf(u) !== -1 || c.co.toUpperCase().indexOf(u) !== -1); })
      .sort(function (a, b) { return mine(b) - mine(a) || (a.day < b.day ? 1 : a.day > b.day ? -1 : 0); }).slice(0, 25)
      .map(function (c) { return { t: c.no, s: [mine(c) ? '' : c.co, c.amount ? c.cur + ' ' + money(c.amount) : '', c.status, dmy(c.date)].filter(String).join(' · '), v: c.no }; });
  }

  /* ---------- the form ---------- */
  var U = {};   // the inputs on screen
  function field(label, node, cls) { return add(el('div', 'f ' + (cls || '')), el('label', null, label), node); }
  function input(id, name, value, on) {
    var i = el('input'); i.id = 'e-' + id; i.value = value; i.setAttribute('aria-label', name); i.autocomplete = 'off';
    i.addEventListener('input', function () { on(i.value); hints(); keep(); }); i.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.defaultPrevented) { e.preventDefault(); save(); } }); return U[id] = i;
  }
  function drawForm() {
    var box = clear($('e-form')), kind = el('div', 'seg'), con = el('div', 'con'), po = el('div', 'con'), am = el('div', 'ams'), t = {};
    propose();
    KINDS.forEach(function (k) { var b = btn(k[1], F.kind === k[0] ? 'on' : '', function () { F.kind = k[0]; F.auto = true; autofill(); drawForm(); keep(); U.no.focus(); }); b.setAttribute('aria-pressed', String(F.kind === k[0])); kind.appendChild(b); });
    t.date = input('date', 'Invoice date', F.date, function (v) { F.date = v; sayDate(); propose(); U.no.value = F.no; }); t.date.type = 'date'; t.date.max = D.today || H.today();
    t.no = input('no', 'Invoice number', F.no, function (v) { F.no = clean(v); F.auto = false; var p = parse(F.no); if (p && p.kind !== 'CS' && p.kind !== F.kind && !F.was) { F.kind = p.kind; Array.prototype.forEach.call(kind.children, function (b, i) { b.classList.toggle('on', KINDS[i][0] === F.kind); b.setAttribute('aria-pressed', String(KINDS[i][0] === F.kind)); }); autofill(); } });
    t.cust = input('cust', 'Customer', F.customer, function (v) { F.customer = v; }); t.cust.placeholder = 'Type a few letters';
    var list = combo(t.cust, findCustomer, function (v) { F.customer = v; t.cust.value = v; hints(); keep(); (F.contracts.length ? U.MYR : U.con).focus(); });
    F.contracts.forEach(function (n) { var x = btn(short(n) + '  ×', 'sm', function () { F.contracts = F.contracts.filter(function (y) { return y !== n; }); delete F.yes[n]; autofill(); drawForm(); keep(); U.con.focus(); }); x.title = 'Remove ' + n; x.setAttribute('aria-label', 'Remove ' + n); con.appendChild(x); });
    t.con = input('con', 'Sales contract', '', function () {}); t.con.placeholder = F.contracts.length ? 'Another one' : 'Choose, or type the number';
    var list2 = combo(t.con, findContract, function (v) { F.contracts.push(v); if (!F.customer.trim()) F.customer = D.byNo[v].co; autofill(); drawForm(); keep(); U[amount() ? amount().cur : 'MYR'].focus(); });
    add(con, t.con, list2);
    t.po = input('po', 'Customer PO number', F.po, function (v) { F.po = v; }); t.po.maxLength = 100; po.appendChild(t.po); po.appendChild(filePick(F.rid, F.was && find(F.was) && find(F.was).po));
    CURS.forEach(function (k) { var i = t[k] = input(k, 'Amount in ' + k, F.amt[k], function (v) { F.amt[k] = v; F.touched = true; CURS.forEach(function (o) { if (o !== k && v.trim()) { F.amt[o] = ''; U[o].value = ''; } }); }); i.inputMode = 'decimal'; i.addEventListener('focus', function () { i.select(); }); am.appendChild(field(k === 'MYR' ? 'Amount MYR' : k, i)); });
    t.save = U.save = btn(F.was ? 'Save changes' : 'Save', 'go', save); t.save.id = 'e-save';
    add(box, el('h3', null, F.was ? 'Change ' + F.was : 'Next invoice'), F.was ? null : kind,
      add(el('div', 'line'), U.day = field('Date', t.date, 'w1'), field('Invoice', t.no, 'w1'), add(field('Customer', t.cust, 'w3'), list), field('Sales contract', con, 'w3'), F.contracts.length ? null : field('or customer PO no.', po, 'w2'), el('div', 'brk'), am, add(el('div', 'f act'), t.save)));
    if (F.was) box.lastChild.lastChild.appendChild(btn('Cancel', '', cancelEdit));
    add(box, U.hint = el('div', 'hint'), U.err = el('p', 'w bad'));
    U.hint.setAttribute('aria-live', 'polite'); U.err.setAttribute('role', 'alert');
    if (F.was) box.appendChild(voidBox());
    sayDate(); hints();
  }
  function sayDate() { var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(F.date); U.day.firstChild.textContent = m ? 'Date: ' + Number(m[3]) + ' ' + H.monthName(F.date) : 'Date'; }   // the date box itself may show the month first
  function hints() {   // quiet lines under the form; only "On Hold / Lost" is a question
    var h = clear(U.hint), p = parse(F.no), a = amount(), u = F.no && used(F.no); U.err.textContent = '';
    function say(t, cls) { h.appendChild(el('div', cls || 'mut', t)); }
    if (u) say(F.no + (u.void ? ' was voided.' : ' is already ' + (u.f ? 'typed, see below.' : 'recorded: ' + u.customer + ', ' + u.currency + ' ' + money(u.amount) + ', ' + dmy(u.date) + '.')), 'w');
    else if (p && p.n && D.inv && !F.was) { var l = lastNo(p.kind, p.yy).n; if (l && p.n > l + 1) say(p.n - l === 2 ? p.kind + p.yy + '-' + String(l + 1).padStart(p.w, '0') + ' is not here yet.' : (p.n - l - 1) + ' numbers before this one are not here yet, from ' + p.kind + p.yy + '-' + String(l + 1).padStart(p.w, '0') + '.'); }
    CURS.forEach(function (k) {
      var m = meant(F.amt[k]); if (!m) { if (String(F.amt[k]).trim() && isNaN(num(F.amt[k]))) say('The amount "' + F.amt[k] + '" is not clear. Please type it like 1,250.00.', 'w'); return; }
      h.appendChild(add(el('div', 'ask bar'), el('span', null, '"' + F.amt[k] + '" is not clear. Which one is it?'), btn(k + ' ' + money(m[0]), 'sm', function () { use(k, m[0]); }), btn(k + ' ' + money(m[1]), 'sm', function () { use(k, m[1]); })));
    });
    if (firstOfMachine()) {
      var mc = D.byNo[F.contracts[0]], dp = DEP[mc.no], bar = add(el('div', 'bar offer'), btn('Use ' + mc.cur + ' ' + money(mc.amount) + ' (full)', 'sm', function () { use(mc.cur, mc.amount); })); deposit(mc.no); dp = DEP[mc.no];
      if (!dp.wait && !dp.none) { var dn = dp.amount ? Math.min(dp.amount, mc.amount) : r2(mc.amount * dp.pct / 100); bar.appendChild(btn('Deposit' + (dp.amount ? '' : ' ' + dp.pct + '%') + ': ' + mc.cur + ' ' + money(dn), 'sm', function () { use(mc.cur, dn); })); }
      h.appendChild(bar);
    }
    F.contracts.forEach(function (n) {
      var c = D.byNo[n], i, left; if (!c) { say(n + ' is not in the CRM any more.', 'w'); return; }
      i = invoiced(n, F.was); left = i === null ? null : r2(c.amount - i);
      say(short(n) + ' · ' + c.co + ' · ' + (c.amount ? c.cur + ' ' + money(c.amount) : 'no amount') + (i ? ' · already invoiced ' + money(i) + ', left ' + money(Math.max(0, left)) : i === null ? ' · part of a shared invoice, not compared' : ''));
      if (came(n).t) { say(short(n) + ': ' + came(n).t, 'pill ok'); h.lastChild.style.whiteSpace = 'normal'; }
      if (F.customer.trim() && core(c.co) !== core(F.customer)) say('This contract belongs to another customer name. Please check.', 'w');
      if (a && a.n && c.amount && F.contracts.length === 1) { if (a.cur !== c.cur) say('The contract is in ' + c.cur + ', the invoice in ' + a.cur + '.', 'w'); else if (left !== null && a.n > left + 0.005) say('With this invoice ' + short(n) + ' is ' + c.cur + ' ' + money(a.n - left) + ' above its amount. You can still save it.', 'w'); }
      if (c.at === 'ask' && !(F.old || []).some(function (o) { return o === n; })) {
        var d = el('div', 'ask'), q = el('div', null, short(n) + ' is "' + c.status + '" in the CRM. Did the customer go ahead with it?'); d.appendChild(q);
        [['Yes, mark it as signed', true], ['No, leave the contract as it is', false]].forEach(function (o) { var lb = el('label'), r = el('input'); r.type = 'radio'; r.name = 'ask-' + n; r.checked = F.yes[n] === o[1]; r.addEventListener('change', function () { F.yes[n] = o[1]; U.err.textContent = ''; keep(); }); d.appendChild(add(lb, r, el('span', null, o[0]))); });
        h.appendChild(d);
      }
    });
    if (!F.contracts.length && FILES[F.rid] && !F.po.trim()) say('PO file added. The PO number is still empty.');
  }
  function check() {   // -> what is wrong, or ''
    var a = amount(), p = parse(F.no), u = used(F.no);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(F.date)) return 'Please enter the invoice date.';
    if (F.date > (D.today || H.today()) && F.date > H.today()) return 'The invoice date is in the future.';
    if (!p) return 'Please check the invoice number. It looks like S27-1803, IN/R/27-0101 or IN/N/27-0092.';
    if (u) return F.no + ' is already here.';
    if (!F.customer.trim()) return 'Please enter the customer.';
    if (U.con.value.trim()) return 'Please choose the contract from the list, or empty that box.';
    if (a && meant(F.amt[a.cur])) return 'Please choose which amount is right.';
    if (!a || !(a.n > 0)) return 'Please enter the amount in one currency (above zero, at most two decimals).';
    var ask = F.contracts.filter(function (n) { return D.byNo[n] && D.byNo[n].at === 'ask' && (F.old || []).indexOf(n) === -1 && F.yes[n] === undefined; })[0];
    return ask ? 'Please answer the question about ' + short(ask) + '.' : '';
  }
  function body(f) {
    var a = CURS.filter(function (k) { return String(f.amt[k]).trim() !== ''; })[0];
    return { requestId: f.rid, invoiceNo: f.no, date: f.date, customer: f.customer.trim(), currency: a, amount: num(f.amt[a]), contracts: f.contracts, po: f.contracts.length ? '' : f.po.trim(), reopen: f.contracts.filter(function (n) { return f.yes[n] === true; }) };
  }
  function save() {
    if (!D.inv) { U.err.textContent = loadErr ? 'The list could not be loaded yet. What you typed is kept.' : 'Still loading, one moment.'; return; }
    if (editing) return;
    var wrong = check(); if (wrong) { U.err.textContent = wrong; return; }
    if (F.was) { saveEdit(); return; }
    var f = F; month = f.date.slice(0, 7);
    Q.push({ f: f, state: 'wait' });   // the form is free for the next one at once
    F = blank(f.date); F.kind = f.kind;
    keep(); drawForm(); drawAll(); U.cust.focus(); pump();
  }

  /* ---------- saving, one after the other ---------- */
  function pump() {
    if (pumping) return;
    var q = Q.filter(function (x) { return x.state === 'wait'; })[0]; if (!q) return;
    pumping = true; q.state = 'saving'; q.text = ''; keep(); drawQueue();
    H.api('POST', 'inv_add', body(q.f)).then(function (r) {
      pumping = false; Q.splice(Q.indexOf(q), 1); done(r, q.f); keep(); drawAll(); refreshNo(); sendPo(q.f.rid, r.invoice.invoiceNo); pump();
    }, function (e) {
      pumping = false; var lost = e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER';
      q.state = lost ? 'unsure' : 'fail'; q.text = lost ? UNSURE : 'Not saved: ' + e.message;
      if (e.json && e.json.invoice) put(e.json.invoice);
      if (e.code === 'ALREADY_SAVED') { var id = H.newId(); if (FILES[q.f.rid]) { FILES[id] = FILES[q.f.rid]; delete FILES[q.f.rid]; } q.f.rid = id; }   // this id is used up (the same form was open in two tabs): with another number it can be saved
      if (lost) Q.forEach(function (x) { if (x.state === 'wait') { x.state = 'unsure'; x.text = 'Not saved yet.'; } });
      keep(); drawAll(); if (!lost) pump();
    });
  }
  function again(q) { q.state = 'wait'; if (q.text === UNSURE || q.text === 'Not saved yet.') Q.forEach(function (x) { if (x.state === 'unsure') x.state = 'wait'; }); drawQueue(); pump(); }
  function refreshNo() { if (F.auto && !F.was) { propose(); if (document.activeElement !== U.no) U.no.value = F.no; hints(); } }
  function put(i, was) {   // the backend's answer takes the place of the old line
    D.inv = D.inv.filter(function (x) { return x.invoiceNo !== i.invoiceNo && x.invoiceNo !== was; }); D.inv.push(i);
    if (!i.void && !D.cust.some(function (c) { return core(c) === core(i.customer); })) D.cust.push(i.customer);
  }
  function done(r, f, was) {   // says what was saved, and what happened to each contract
    var i = r.invoice, back = false, line = { t: i.invoiceNo + (i.void ? ' is voided.' : was ? ' is changed.' : ' is saved.'), more: [] }; put(i, was);
    (r.signs || []).forEach(function (s) {
      var c = D.byNo[s.contractNo], n = short(s.contractNo);
      if (s.state === 'signed') { line.t += ' ' + n + ' is now marked signed, ' + nice(s.signed) + '.'; if (c) { c.at = 'signed'; c.status = s.status; c.day = s.signed; c.byInv = true; } }
      if (s.state === 'back') { line.t += ' ' + n + ' is back to "' + s.status + '".'; back = true; }
      if (s.state === 'left' && f && f.yes[s.contractNo] === undefined) line.more.push({ t: n + ' is "' + s.status + '" in the CRM and was left as it is.', no: i.invoiceNo, con: s.contractNo, b: 'Mark as signed' });
      if (s.state === 'failed') line.more.push({ t: 'The contract ' + n + ' was not marked signed. Try again, and if it stays like this please tell Max.', why: s.error, no: i.invoiceNo, con: s.contractNo, b: 'Try again' });
      if (s.state === 'stays') line.more.push(s.first ? { t: n + ' still counts as signed on ' + nice(s.signed) + ', but its first invoice is from ' + nice(s.first) + '. Please tell Max.', why: s.error } : s.error === 'Another invoice is on it.' ? { t: n + ' stays marked signed: another invoice is on it.' } : { t: n + ' stays marked signed. If that is wrong, please tell Max.', why: s.error });
    });
    notes.unshift(line); notes = notes.slice(0, 4);
    if (back) loadForm();
  }
  function sign(no, con, b, said) {
    b.disabled = true; b.textContent = 'One moment…';
    H.api('POST', 'inv_sign', { invoiceNo: no, contractNo: con }).then(function (r) { notes = notes.filter(function (n) { return n !== said; }); done(r, null, no); notes[0].t = notes[0].t.replace(' is changed.', ':'); drawAll(); },
      function (e) { b.disabled = false; b.textContent = 'Try again'; if (!H.isAuth(e)) { H.msg(no + ': the contract was not changed. Please try again, or tell Max. (' + e.message + ')'); } });
  }
  function drawQueue() {
    var box = clear($('e-queue'));
    Q.forEach(function (q) {
      var a = CURS.filter(function (k) { return q.f.amt[k]; })[0], d = add(el('div', 'qi'), add(el('div', 'grow'), el('b', null, q.f.no), el('span', null, ' · ' + q.f.customer + ' · ' + a + ' ' + money(num(q.f.amt[a]))), el('div', q.state === 'fail' || q.state === 'unsure' ? 'w' : 'mut', q.state === 'saving' ? 'Saving…' : q.state === 'wait' ? 'Next…' : q.text)));
      if (q.state === 'fail' || q.state === 'unsure') add(d, btn('Try again', 'sm primary', function () { again(q); }), btn('Edit', 'sm', function () {
        if (F.was || dirty(F)) { H.msg('Please save or clear the invoice in the form first.'); return; }
        H.msg(''); Q.splice(Q.indexOf(q), 1); F = q.f; F.auto = false; keep(); drawForm(); drawAll(); U.no.focus();
      }), btn('Remove', 'sm', function () { if (!confirm('Remove ' + q.f.no + ' from this page? ' + (q.state === 'unsure' ? 'If it was saved, it stays in the list below.' : 'It was not saved.'))) return; Q.splice(Q.indexOf(q), 1); delete FILES[q.f.rid]; keep(); drawAll(); refreshNo(); }));
      box.appendChild(d);
    });
    notes.forEach(function (n) {
      var d = add(el('div', 'qi said'), add(el('div', 'grow'), el('div', null, n.t))); n.more.forEach(function (m) { var l = add(el('div', 'w'), el('span', null, m.t + ' ')); if (m.b) l.appendChild(btn(m.b, 'sm', function () { sign(m.no, m.con, this, n); })); if (m.why) l.appendChild(el('div', 'why', 'Reason: ' + m.why)); d.firstChild.appendChild(l); }); box.appendChild(d);
    });
    box.hidden = !box.children.length;
  }

  /* ---------- change or void a recorded one ---------- */
  function find(no) { return (D.inv || []).filter(function (i) { return i.invoiceNo === no; })[0]; }
  function edit(no) {
    if (!D.inv) { wanted = no; return; }
    var i = find(no); if (!i || editing) return;
    if (!stash && !F.was) stash = F;
    if (i.void) return;
    var amt = { MYR: '', USD: '', SGD: '' }; amt[i.currency] = money(i.amount);
    F = Object.assign(blank(i.date), { was: i.invoiceNo, rev: i.rev, no: i.invoiceNo, auto: false, kind: (parse(i.invoiceNo) || {}).kind, customer: i.customer, contracts: i.contracts.slice(), old: i.contracts.slice(), po: i.contracts.length ? '' : i.ref.replace(/^PO:\s*/i, ''), amt: amt, touched: true, date: i.date });
    drawForm(); H.msg(''); $('e-form').scrollIntoView(); U.date.focus({ preventScroll: true });
  }
  function cancelEdit() { if (editing) return; delete FILES[F.rid]; F = stash || blank(); stash = null; drawForm(); }
  function change(action, b, was, rid) {
    editing = true; U.err.textContent = ''; Array.prototype.forEach.call($('e-form').querySelectorAll('button,input,select'), function (x) { x.disabled = true; }); U.save.textContent = 'Saving…';
    H.api('POST', action, b).then(function (r) { editing = false; month = r.invoice.date.slice(0, 7); done(r, F, was); F = stash || blank(); stash = null; drawForm(); drawAll(); if (rid) sendPo(rid, r.invoice.invoiceNo); }, function (e) {
      editing = false; if (H.isAuth(e)) return;
      if (e.json && e.json.invoice) { put(e.json.invoice, was); F.rev = e.json.invoice.rev; drawAll(); }
      drawForm(); U.err.textContent = e.code === 'NETWORK' || e.code === 'BAD_RESPONSE' || e.code === 'SERVER' ? 'Not sure if it saved (no clear answer). Please press the button again: nothing is recorded twice.' : 'Not saved: ' + e.message;
    });
  }
  function saveEdit() { var b = body(F); b.was = F.was; b.rev = F.rev; change('inv_edit', b, F.was, F.rid); }
  function voidBox() {
    var d = el('details', 'void'), s = el('select'), o = el('option', null, 'Why?'); o.value = ''; s.appendChild(o); WHY.forEach(function (w) { s.appendChild(el('option', null, w)); }); s.setAttribute('aria-label', 'Why is this invoice voided');
    return add(d, el('summary', null, 'Void this invoice'), el('p', 'mut', 'It stays in the list, crossed out, and counts nowhere. The number stays used. You can put it back.'), add(el('div', 'bar'), s, btn('Void ' + F.was, '', function () { if (!s.value) { U.err.textContent = 'Please choose why it is voided.'; return; } change('inv_void', { invoiceNo: F.was, why: s.value }, F.was); })));
  }

  /* ---------- the customer's PO ---------- */
  function shrink(file) {   // a photo → JPEG, at most 2000 px, without the place it was taken; a PDF stays as it is → { name, data (base64) }
    function read(blob) { return new Promise(function (ok, no) { var r = new FileReader(); r.onload = function () { ok(String(r.result).split(',')[1] || ''); }; r.onerror = function () { no(new Error('The file could not be read.')); }; r.readAsDataURL(blob); }); }
    if (/\.pdf$/i.test(file.name) || file.type === 'application/pdf') {
      if (file.size > MAX_PDF) return Promise.reject(new Error('This PDF is too large (6 MB at most). A photo of it works too.'));
      return read(file).then(function (b) { if (b.indexOf('JVBERi0') !== 0) throw new Error('This is not a PDF.'); return { name: file.name, data: b }; });
    }
    return createImageBitmap(file, { imageOrientation: 'from-image' }).catch(function () { throw new Error('This photo could not be opened. Please use a JPG, a PNG or a PDF.'); }).then(function (m) {
      var k = Math.min(1, SIDE / Math.max(m.width, m.height)), c = document.createElement('canvas'); c.width = Math.max(1, Math.round(m.width * k)); c.height = Math.max(1, Math.round(m.height * k));
      var x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(m, 0, 0, c.width, c.height); if (m.close) m.close();
      return new Promise(function (ok) { c.toBlob(ok, 'image/jpeg', 0.82); });
    }).then(function (b) { if (!b) throw new Error('This photo could not be opened.'); return read(b); }).then(function (b) { return { name: file.name, data: b }; });
  }
  function chooser(on) { var i = el('input'); i.type = 'file'; i.accept = 'application/pdf,image/*'; i.hidden = true; i.addEventListener('change', function () { var f = i.files[0]; i.value = ''; if (f) on(f); }); return i; }
  function filePick(rid, has) {
    var box = el('div', 'pofile'), f = FILES[rid], i = chooser(function (file) {
      b.disabled = true; b.textContent = 'Reading…';
      shrink(file).then(function (x) { FILES[rid] = x; if (F.rid === rid) redraw(); }, function (e) { if (F.rid === rid) { redraw(); U.err.textContent = e.message; } });
    }), b;
    function redraw() { box.replaceWith(filePick(rid, has)); hints(); }
    b = btn(f ? 'Change' : has ? 'Replace PO file' : 'Add PO file', 'sm', function () { i.click(); }); add(box, i, b);
    if (f) add(box, el('span', 'fn', f.name), btn('×', 'sm', function () { delete FILES[rid]; redraw(); }));
    return box;
  }
  function sendPo(rid, no) {
    var f = FILES[rid]; if (!f) return; poBusy[no] = true; delete poErr[no]; drawAll();
    H.api('POST', 'inv_po', { invoiceNo: no, base64: f.data }).then(function (r) { delete poBusy[no]; delete FILES[rid]; put(r.invoice); notes.unshift({ t: 'PO file of ' + no + ' is saved.', more: [] }); notes = notes.slice(0, 4); drawAll(); }, function (e) {
      delete poBusy[no]; if (H.isAuth(e)) return; poErr[no] = 'The PO file was not saved: ' + e.message; FILES[no] = f; if (rid !== no) delete FILES[rid]; drawAll();
    });
  }
  function poPart(i) {   // Open PO, or Add PO for an invoice typed here without a contract
    if (poBusy[i.invoiceNo]) return el('span', 'mut', 'Saving the PO…');
    if (i.po) return btn('Open PO', 'sm', function () { H.openPo(i.invoiceNo, this); });
    if (!i.typed || i.contracts.length || i.void) return null;
    var d = el('span'), f = FILES[i.invoiceNo], c = chooser(function (file) { b.disabled = true; b.textContent = 'Reading…'; shrink(file).then(function (x) { FILES[i.invoiceNo] = x; sendPo(i.invoiceNo, i.invoiceNo); }, function (e) { poErr[i.invoiceNo] = e.message; drawAll(); }); }), b = btn(f ? 'Try again' : 'Add PO', 'sm', function () { if (f) sendPo(i.invoiceNo, i.invoiceNo); else c.click(); });
    b.setAttribute('aria-label', b.textContent + ' for ' + i.invoiceNo); return add(d, c, b, poErr[i.invoiceNo] ? el('div', 'w', poErr[i.invoiceNo]) : null);
  }

  /* ---------- the month ---------- */
  function drawMonth() {
    var box = clear($('e-month')), all = D.inv.filter(function (i) { return i.date.slice(0, 7) === month; }), sel = clear($('e-ym')), months = {}, y = month.slice(0, 4);
    D.inv.forEach(function (i) { if (/^\d{4}-\d{2}/.test(i.date)) months[i.date.slice(0, 7)] = 1; }); months[month] = months[(D.today || H.today()).slice(0, 7)] = 1;
    Object.keys(months).sort().reverse().forEach(function (m) { var o = el('option', null, H.monthName(m)); o.value = m; sel.appendChild(o); }); sel.value = month;
    var n = all.filter(function (i) { return !i.void; }).length; $('e-count').textContent = H.plural(n, 'invoice', 'invoices');
    $('e-xm').disabled = !n; $('e-xy').textContent = 'Export ' + y; $('e-xy').disabled = !live().some(function (i) { return i.date.slice(0, 4) === y; });
    KINDS.concat([['CS', 'Cash sale']]).forEach(function (k) {
      var rows = all.filter(function (i) { var p = parse(i.invoiceNo); return p ? p.kind === k[0] : k[0] === 'S'; }).sort(function (a, b) { return InvoiceExport.order(b.invoiceNo) - InvoiceExport.order(a.invoiceNo); }); if (!rows.length) return;
      var sum = { MYR: 0, USD: 0, SGD: 0 }, tb = el('tbody'), tot = el('tr', 'tot'), miss = gaps(rows);
      rows.forEach(function (i) { if (!i.void) sum[i.currency] = (sum[i.currency] || 0) + i.amount; tb.appendChild(line(i)); });
      add(tot, el('td'), el('td', null, H.plural(rows.filter(function (i) { return !i.void; }).length, 'invoice', 'invoices'))); CURS.forEach(function (c) { var td = el('td', 'amt', sum[c] ? money(sum[c]) : ''); td.dataset.c = c; tot.appendChild(td); }); add(tot, el('td'), el('td'), el('td')); tb.appendChild(tot);
      var hr = el('tr'); ['Date', 'Invoice', 'Amount (MYR)', 'Amount (USD)', 'Amount (SGD)', 'Customer', 'Sales contract / PO', ''].forEach(function (h, x) { hr.appendChild(el('th', x > 1 && x < 5 ? 'amt' : null, h)); });
      add(box, el('h4', null, k[1]), miss ? el('p', 'mut', miss) : null, add(el('div', 'scroll'), add(el('table', 'mt'), add(el('thead'), hr), tb)));
    });
    if (!all.length) box.appendChild(el('p', 'empty', 'No invoice in ' + H.monthName(month) + ' yet.'));
  }
  function gaps(rows) {   // numbers left out between the first and the last one of this month (as recorded in any month)
    var ps = rows.map(function (i) { return parse(i.invoiceNo); }).filter(function (p) { return p && p.n; }), have = {}, out = []; if (!ps.length) return '';
    var yy = ps[0].yy, mine = ps.filter(function (p) { return p.yy === yy; }), max = Math.max.apply(null, mine.map(function (p) { return p.n; })), min = Math.min.apply(null, mine.map(function (p) { return p.n; })), pre = 0;
    D.inv.forEach(function (i) { var p = parse(i.invoiceNo); if (!p || p.kind !== ps[0].kind) return; have[p.n] = 1; if (p.n < min) pre = Math.max(pre, p.n); });
    Q.forEach(function (q) { var p = parse(q.f.no); if (p && p.kind === ps[0].kind) have[p.n] = 1; });
    for (var n = pre && min - pre < 50 ? pre + 1 : min; n < max && out.length < 200; n++) if (!have[n]) out.push(ps[0].kind + yy + '-' + String(n).padStart(ps[0].w, '0'));
    return out.length ? 'Not here yet: ' + out.slice(0, 5).join(', ') + (out.length > 5 ? ' and ' + (out.length - 5) + ' more' : '') : '';
  }
  function first(no) { return live().filter(function (i) { return i.contracts.indexOf(no) !== -1; }).map(function (i) { return i.date; }).sort()[0]; }
  function line(i) {
    var tr = el('tr', i.void ? 'void' : ''), con = el('div'), act = el('div'), p = poPart(i); tr.dataset.no = i.invoiceNo;
    con.appendChild(el('span', i.ref || i.contracts.length ? null : 'mut', i.void ? 'Voided: ' + i.void.why : i.ref || i.contracts.join(' & ') || '—')); if (p) add(con, document.createTextNode(' '), p);
    if (i.typed && !i.void) i.contracts.forEach(function (n) { var c = D.byNo[n]; if (c && c.at === 'open') con.appendChild(add(el('div', 'w'), el('span', null, short(n) + ' is not marked signed. '), btn('Mark as signed', 'sm', function () { sign(i.invoiceNo, n, this); })));
      else if (c && c.byInv) { var f = first(n); if (f && f !== c.day) con.appendChild(add(el('div', 'w'), el('span', null, short(n) + ' counts as signed on ' + nice(c.day) + ', its first invoice is from ' + nice(f) + '. '), btn('Correct the date', 'sm', function () { sign(i.invoiceNo, n, this); }))); } });
    if (i.void) act.appendChild(btn('Put back', 'sm', function () { var b = this; b.disabled = true; H.api('POST', 'inv_void', { invoiceNo: i.invoiceNo, restore: true }).then(function (r) { done(r, null, i.invoiceNo); drawAll(); refreshNo(); }, function (e) { b.disabled = false; if (!H.isAuth(e)) H.msg('Not saved: ' + e.message); }); }));
    else act.appendChild(btn('Edit', 'sm', function () { edit(i.invoiceNo); }));
    act.firstChild.setAttribute('aria-label', act.firstChild.textContent + ' ' + i.invoiceNo);
    add(tr, el('td', 'nw', dmy(i.date)), el('td', 'nw no', i.invoiceNo));
    CURS.forEach(function (c) { var td = el('td', 'amt', i.currency === c ? money(i.void ? i.void.amount : i.amount) : ''); td.dataset.c = c; tr.appendChild(td); });
    return add(tr, el('td', 'co', i.customer), add(el('td'), con), add(el('td', 'ac'), act));
  }

  /* ---------- the two quiet lists ---------- */
  function drawLists() {
    var by = {}, box = clear($('e-lists')), todo = $('e-todo') ? clear($('e-todo')) : box, po = live().filter(function (i) { return i.typed && !i.contracts.length && !i.po; }).sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    live().forEach(function (i) { i.contracts.forEach(function (n) { by[n] = 1; }); }); Q.forEach(function (q) { q.f.contracts.forEach(function (n) { by[n] = 1; }); });
    var con = D.con.filter(function (c) { return (c.at === 'signed' || c.at === 'open' && c.came) && !/paid/i.test(c.status) && since(c) >= SINCE && !by[c.no]; }).sort(function (a, b) { return since(a) < since(b) ? 1 : -1; });
    function since(c) { return c.came || c.day; }   // came = the day the signed copy was added, when nobody typed a day of signing
    function part(id, title, sub, rows, up) { var d = el('details', 'card'); d.id = id; d.open = open[id] === undefined ? !!up : open[id]; d.addEventListener('toggle', function () { open[id] = d.open; }); add(d, el('summary', null, title + ' (' + rows.length + ')'), el('p', 'sub', sub)); rows.forEach(function (r) { d.appendChild(r); }); if (rows.length) (up ? todo : box).appendChild(d); }
    part('e-po', 'PO missing', 'Invoices without a contract, whose customer PO is not here yet. Add the PDF or a photo and the line goes away.', po.map(function (i) { return add(el('div', 'li'), add(el('div', 'grow'), el('b', null, i.customer), el('div', 'mut', [i.invoiceNo, dmy(i.date), i.currency + ' ' + money(i.amount), i.ref].filter(String).join(' · '))), poPart(i)); }));
    function pro(c) { var a = el('a', 'btn sm', 'Proforma'); a.href = 'proforma.html#no=' + encodeURIComponent(c.no); a.setAttribute('aria-label', 'Proforma for ' + c.co); return a; }
    askWords(con.map(function (c) { return c.no; }));
    part('e-none', 'Signed, no invoice yet', 'Contracts signed, or whose signed copy was added, since ' + dmy(SINCE) + '.', con.map(function (c) { return add(el('div', 'li'), add(el('div', 'grow'), el('b', null, c.co), el('div', 'mut', [c.no, c.cur + ' ' + money(c.amount), dmy(since(c))].concat(WORD[c.no] === 'paid' ? 'paid' : WORD[c.no] ? 'deposit is in' : []).join(' · '))), btn('Add invoice', 'sm', function () {
      if (F.was || dirty(F)) { H.msg('Please save or clear the invoice in the form first.'); window.scrollTo(0, 0); return; }
      F.customer = c.co; F.contracts = [c.no]; autofill(); drawForm(); keep(); H.msg(''); window.scrollTo(0, 0); U.no.focus({ preventScroll: true });
    }), pro(c)); }), true);
  }
  var open = {}, wanted = '';
  function drawAll() { if (!D.inv) return; drawQueue(); drawMonth(); drawLists(); hints(); }

  /* ---------- export ---------- */
  function exportFile(months, name) {
    var f = live(), ms = months.map(function (m) { return { ym: m, invoices: f.filter(function (i) { return i.date.slice(0, 7) === m; }) }; }).filter(function (m) { return m.invoices.length; }); if (!ms.length) return;
    var a = el('a'); a.href = URL.createObjectURL(InvoiceExport.build(ms)); a.download = 'Sales Record Listing - ' + name + '.xlsx'; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
    if (Q.length) H.msg(H.plural(Q.length, 'invoice is', 'invoices are') + ' not saved yet and not in this file.');
  }

  /* ---------- load ---------- */
  function takeForm(r) {
    D.today = r.today; D.cust = r.customers; D.byNo = {}; D.con = r.contracts.map(function (c) { return D.byNo[c[0]] = { no: c[0], co: c[1], cur: c[2], amount: c[3], status: c[4], date: c[5], at: c[6], day: c[7], byInv: !!c[8], came: c[9] || '' }; });
  }
  function loadForm() { H.api('GET', 'inv_form', {}).then(function (r) { takeForm(r); drawAll(); }, function () {}); }
  function show() {
    var my = ++seq; loadErr = ''; if (!D.inv) clear($('e-month')).appendChild(el('p', 'empty', 'Loading…'));
    Promise.all([H.api('GET', 'inv_form', {}), H.api('GET', 'inv_list', {})]).then(function (r) {
      if (my !== seq) return;
      var first = !D.inv; takeForm(r[0]); D.inv = r[1].invoices; month = month || D.today.slice(0, 7);
      if (first) { if (!F.was && F.date > D.today) F.date = D.today; drawForm(); }
      drawAll(); refreshNo(); if (wanted) { var w = wanted; wanted = ''; edit(w); }
    }, function (e) {
      if (my !== seq || H.isAuth(e)) return; loadErr = e.message;
      if (!D.inv) add(clear($('e-month')), add(el('p', 'empty', 'Could not load: ' + e.message + ' '), btn('Try again', 'sm', show)));
    });
  }
  function start(h, user) {
    H = h; me = user; el = h.el; add = h.add; clear = h.clear; btn = h.btn; $ = function (id) { return document.getElementById(id); };
    F = blank(); recall(); drawForm(); drawQueue();
    $('e-ym').addEventListener('change', function () { month = this.value; drawMonth(); });
    $('e-xm').addEventListener('click', function () { exportFile([month], H.monthName(month)); });
    $('e-xy').addEventListener('click', function () { var y = month.slice(0, 4), m = [], k; for (k = 1; k < 13; k++) m.push(y + '-' + ('0' + k).slice(-2)); exportFile(m, y); });
    global.addEventListener('online', function () { var q = Q.filter(function (x) { return x.state === 'unsure'; })[0]; if (q) again(q); if (!D.inv) show(); });
  }
  global.InvoiceEntry = Object.freeze({ version: '1.1', start: start, show: show, edit: edit, month: function (m) { month = m; if (D.inv) drawMonth(); }, busy: function () { return pumping || editing; } });
})(window);
