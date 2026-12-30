/* Sen proforma.js v1.0 (2026-12-30) - proforma.html: a proforma invoice (PI) for a customer who pays by bank.
 *   Start: choose a contract (or #no=<number> from another page), or parts without a contract. What the contract says is filled in; only what the customer pays now is chosen.
 *   Save: the backend (Proforma.js) checks it, gives the number and the bank account and keeps it. Then "Save as PDF" prints the paper of this page.
 * Every saving carries its own id: pressing again after a lost answer never makes a second one. Everything goes on screen with textContent. */
(function () {
  'use strict';
  var A = window.Auth, S = window.Sen, el = S.el, add = S.add, clear = S.clear, $ = function (id) { return document.getElementById(id); };
  var CO = 'SEN LABELS MACHINERY SDN BHD', ADDR = 'PTD 31073, HS(M) 2896, OFF JALAN HAJI SAAT 14\u00a03/4,\nOFF JALAN SUNGAI TIRAM, 81800 ULU TIRAM,\nKOTA TINGGI, JOHOR, MALAYSIA';
  var CUR = ['MYR', 'USD', 'SGD'], TITLE = document.title, list = null, today = S.today(), stamp = '', seq = 0;

  function btn(cls, t, fn) { return S.button('btn ' + cls, t, fn); }
  function m2(n) { return Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function r2(n) { return Math.round((n + 1e-9) * 100) / 100; }
  function dmy(s) { return String(s || '').split('-').reverse().join('-'); }
  function num(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(s) ? Number(s.replace(/,/g, '')) : null; }
  function qty(s) { s = String(s).trim(); return /^\d{1,6}(\.\d{1,3})?$/.test(s) && Number(s) > 0 ? Number(s) : null; }
  function newId() { var a = new Uint8Array(10); window.crypto.getRandomValues(a); return 'p' + Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join(''); }
  function msg(t) { $('msg').textContent = t || ''; $('msg').hidden = !t; }
  function ask(action, d) { return A.get(action, d || {}).then(function (r) { if (!r || r.ok !== true) throw new Error(A.message(r)); return r; }); }
  function input(v, max, label) { var i = el('input'); i.value = v || ''; i.maxLength = max; i.autocomplete = 'off'; if (label) i.setAttribute('aria-label', label); return i; }
  function area(v, rows, max, label) { var i = el('textarea'); i.value = v || ''; i.rows = rows; i.maxLength = max; if (label) i.setAttribute('aria-label', label); return i; }
  function hash(h) { window.history.replaceState(null, '', window.location.pathname + (h || '')); }

  /* ---------- the paper ---------- */
  function paper(p) {   // p as the backend answers it; piNo '' = not saved yet
    var pg = el('div', 'pg'), its = el('table', 'its'), tb = el('tbody'), tot = el('div', 'tot'), b = p.bank, lg = el('img'), less = p.less || 0, part = p.payNow < p.total - less - 0.004, to = p.to;
    function line(k, v, bold) { return add(el('div'), el(bold ? 'b' : 'span', null, k), el(bold ? 'b' : 'span', null, v)); }
    function block(k, name, rest) { return add(el('div', 'bl'), el('b', null, k), add(el('div'), el('b', null, name + (rest ? '\n' : '')), el('span', null, rest))); }
    lg.src = 'logo-doc.png'; lg.alt = 'Sen';
    add(pg, add(el('div', 'lh'), lg, add(el('div'), add(el('div', 'n', 'Sen Labels Machinery Sdn Bhd '), el('span', null, '(809225H)')),
      el('div', 'a', 'PTD 31073, HS(M) 2896, Off Jalan Haji Saat 14 3/4, Off Jalan Sungai Tiram, 81800 Ulu Tiram, Kota Tinggi, Johor, Malaysia'),
      el('div', 'a', 'Tel: 006 07 8710019  |  Fax: 006 07 8635019, 006 07 8611793  |  H/P: +60 13-288 2863'),
      el('div', 'a', 'Email: anise.senlabels@gmail.com  |  gina.senlabels@gmail.com'))), el('h3', null, 'PROFORMA  INVOICE'));
    add(pg, add(el('div', 'tw'), add(el('div'), block('Shipper', CO, ADDR + '\nTEL: (006) 07-8710019\nTIN : C20773098090'),
      block('Consignee', p.customer || ' ', [to.addr, to.email ? 'Email: ' + to.email : '', to.tel ? 'TEL: ' + to.tel : ''].filter(Boolean).join('\n')), to.attn ? block('Attn :', to.attn, '') : null),
      add(el('div', 'no'), line('PI NO :', p.piNo || '(when saved)', true), line('DATE :', dmy(p.date)), p.contractNo ? line('CONTRACT :', p.contractNo, true) : null)));
    p.lines.forEach(function (l, i) {
      var c = el('td'), sp = el('div', 'sp'); c.appendChild(el('b', null, l.title)); (l.specs || []).forEach(function (s) { add(sp, el('span', null, s[0]), el('span', null, s[1])); }); if (sp.firstChild) c.appendChild(sp);
      tb.appendChild(add(el('tr'), el('td', 'i', (i + 1) + '.)'), c, el('td', 'q', l.qty ? l.qty + ' ' + l.unit : ''), el('td', 'p', l.amount && l.qty ? m2(l.amount / l.qty) : ''), el('td', 'p', l.amount ? m2(l.amount) : '')));
    });
    add(pg, add(its, tb));
    function sum(k, n, cls) { add(tot, el('span', cls, k), el('span', cls, p.currency), el('span', cls, m2(n))); }
    sum(p.term || 'TOTAL', p.total); if (less) { sum('LESS : AS PER CONTRACT', -less); sum('NET', r2(p.total - less)); } sum((part ? (p.payFor || 'Part payment').toUpperCase() + ' : ' : '') + 'TO T/T', p.payNow, 'now');
    add(pg, tot, el('div', 'nt', '* TT NET AMOUNT EXCLUDE BANK CHARGES'));
    if (b) {
      var t = el('div', 't'), bk = el('div', 'bk');
      [[b.currency + ' Account', b.account], ['Swift Code', 'CIBBMYKL'], ['Banker', 'CIMB Bank Berhad'], ['Branch', 'No. 2-8, Jalan Dedap 20, Taman Johor Jaya,\n81100 Johor Bahru, Johor, Malaysia'], ['Beneficiary', CO], ['Address', ADDR]].forEach(function (x, i) { add(t, el('span', null, x[0]), el(i ? 'span' : 'b', null, x[1])); });
      add(bk, add(el('div'), el('u', null, 'BANK DETAILS'), t)); if (stamp && p.piNo) { var im = el('img'); im.src = stamp; im.alt = 'Company stamp'; bk.appendChild(im); } pg.appendChild(bk);
    }
    clear($('paper-box')).appendChild(pg);
  }

  /* ---------- start: choose ---------- */
  function start() {
    var my = ++seq, v = clear($('view')), q = input('', 80, 'Find the contract'), hits = el('div'), done = el('div'), rows = null, t = 0;
    v.oninput = null; clear($('paper-box')); document.title = TITLE; hash(''); msg(''); q.type = 'search'; q.placeholder = 'Customer, contract number or machine';
    function find() {
      clear(hits); var w = q.value.toLowerCase().split(/\s+/).filter(Boolean); if (!w.length) return; if (!rows) { hits.appendChild(el('div', 'empty', 'Loading…')); return; }
      var l = rows.filter(function (r) { return w.every(function (x) { return r.find.indexOf(x) >= 0; }); }).slice(0, 8); if (!l.length) hits.appendChild(el('div', 'empty', 'No contract found.'));
      l.forEach(function (r) { hits.appendChild(add(S.button('hit', null, function () { fromContract(r.contractNo); }), el('b', null, S.shortNo(r.contractNo)), el('span', 'co', r.company), el('span', null, r.item), el('span', 'am', r.amount ? r.currency + ' ' + m2(r.amount) : ''))); });
    }
    q.addEventListener('input', function () { clearTimeout(t); t = setTimeout(find, 120); });
    add(v, add(el('section', 'card'), el('h2', null, 'Which contract is it for?'), q, hits, add(el('div', 'or'), el('span', null, 'Parts without a contract?'), btn('', 'Make one without a contract', function () { form({ contractNo: '', customer: '', currency: 'MYR', to: {}, term: '', lines: [], steps: [], made: [] }); }))),
      add(el('section', 'card'), el('h2', null, 'Made so far'), done));
    function drawMade() {
      clear(done); if (!list.length) done.appendChild(el('div', 'empty', 'None yet.'));
      list.slice(0, 30).forEach(function (p) { done.appendChild(add(S.button('li', null, function () { show(p.piNo); }), el('b', null, p.piNo), el('span', 'co', p.customer), el('span', null, [S.day(p.date), p.payFor, p.by].filter(Boolean).join(' · ')), el('span', 'am', p.currency + ' ' + m2(p.payNow)))); });
    }
    if (list) drawMade(); else done.appendChild(el('div', 'empty', 'Loading…'));
    ask('pi_list').then(function (r) { list = r.list; today = r.today; if (my === seq) drawMade(); }, function (e) { if (my === seq) clear(done).appendChild(el('div', 'empty', 'Could not load the list: ' + e.message)); });
    ask('ctr_list').then(function (r) {
      rows = r.rows.map(function (x) { var o = {}; r.fields.forEach(function (f, i) { o[f] = x[i]; }); o.find = [o.contractNo, o.company, o.item].join(' ').toLowerCase(); return o; })
        .filter(function (o) { return !/^(price|lost|cancelled)$/.test(o.status); }).sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : 0; }); if (my === seq) find();
    }, function (e) { if (my === seq) msg('Could not load the contracts: ' + e.message); });
    q.focus({ preventScroll: true });
  }
  function wait(text) { clear($('paper-box')); var v = clear($('view')); v.oninput = null; v.appendChild(el('div', 'card', text)); }
  function fromContract(no) {
    var my = ++seq; msg(''); wait('Reading the contract…');
    ask('pi_new', { no: no }).then(function (r) { if (my !== seq) return; today = r.today; form(r); hash('#no=' + encodeURIComponent(no)); }, function (e) { if (my !== seq) return; start(); msg(S.shortNo(no) + ': ' + e.message); });
  }

  /* ---------- the form ---------- */
  function form(d) {
    var my = ++seq, con = !!d.contractNo, id = newId(), busy = false, v = clear($('view')), g = el('div', 'gr'), I = {}, L = [], say = el('div', 'say'), pay = el('div', 'pay'), lines = el('div'), pick = '', drawn = '', cur = d.currency;
    say.setAttribute('role', 'alert'); document.title = TITLE; msg('');
    function cell(k, label, node, cls) { var l = el('label', null, label); node.id = 'p-' + k; l.htmlFor = node.id; I[k] = node; g.appendChild(add(el('div', 'f ' + (cls || '')), l, node)); return node; }
    function fact(label, text, cls) { g.appendChild(add(el('div', 'f ' + (cls || '')), el('label', null, label), el('div', 'txt', text))); }
    if (con) fact('Customer', d.customer, 'w2'); else {
      var cu = cell('customer', 'Customer', input('', 160), 'w2'), dl = el('datalist'); dl.id = 'custs'; cu.setAttribute('list', 'custs'); v.appendChild(dl);
      ask('ctr_list').then(function (r) { r.customers.forEach(function (c) { var o = el('option'); o.value = c[0]; dl.appendChild(o); }); }, function () {});
      cu.addEventListener('change', function () {   // the address of a known customer; what is typed already stays
        var n = cu.value.trim(); if (!n) return;
        ask('pi_cust', { name: n }).then(function (r) { if (my !== seq || busy || cu.value.trim() !== n || !r.to) return; ['addr', 'tel', 'email', 'attn'].forEach(function (k) { if (!I[k].value.trim() || I[k].dataset.from) { I[k].value = r.to[k]; I[k].dataset.from = '1'; } }); draw(); }, function () {});
      });
    }
    var da = cell('date', 'Date', input(today, 10)); da.type = 'date'; da.max = today;
    if (con) fact('Contract', S.shortNo(d.contractNo) + ' · ' + cur + ' ' + m2(d.total)); else {
      var cs = el('select'); CUR.forEach(function (c) { var o = el('option', null, c); o.value = c; cs.appendChild(o); }); cs.value = cur; cell('currency', 'Currency', cs); cs.addEventListener('change', function () { cur = cs.value; draw(); });
    }
    cell('addr', 'Address', area(d.to.addr, 3, 600), 'w2'); cell('term', 'Port / delivery', input(d.term, 120), 'w2'); cell('attn', 'Attn', input(d.to.attn, 120), 'w2'); cell('tel', 'Tel', input(d.to.tel, 80)); cell('email', 'Email', input(d.to.email, 120));
    ['addr', 'tel', 'email', 'attn'].forEach(function (k) { I[k].addEventListener('input', function () { delete I[k].dataset.from; }); });

    function line(l) {
      var o = { t: input(l.title, 300, 'Item'), l: l }, box = el('div', 'ln' + (con ? ' con' : ''));
      function c(label, n) { return add(el('div'), el('label', null, label), n); }
      if (con) {
        var n = (l.specs || []).length; o.s = area((l.specs || []).map(function (s) { return s.join(': '); }).join('\n'), Math.min(8, Math.max(2, n)), 2500, 'Details');
        add(box, c('Item', o.t), el('div', 'r', l.qty + ' ' + l.unit + (l.amount ? ' · ' + m2(l.amount) : '')), add(el('div', 'wide'), el('label', null, 'Details, one on each line (Model: …)'), o.s));
      } else {
        o.q = input('1', 10, 'Quantity'); o.u = input('Pcs', 12, 'Unit'); o.p = input('', 16, 'Unit price'); o.q.inputMode = o.p.inputMode = 'decimal';
        var x = btn('sm', 'Remove', function () { if (L.length < 2) return; L.splice(L.indexOf(o), 1); box.remove(); draw(); }); x.setAttribute('aria-label', 'Remove this item'); add(box, c('Item', o.t), c('Quantity', o.q), c('Unit', o.u), c('Unit price', o.p), x);
      }
      L.push(o); lines.appendChild(box); return o;
    }
    (con ? d.lines : [{ title: '' }]).forEach(line);

    // what will the customer pay now?
    var other = input('', 16, 'Other amount'); other.className = 'oth'; other.inputMode = 'decimal'; other.placeholder = 'Amount';
    function steps(total) {
      var l = d.steps.map(function (s, i) { return { k: 's' + i, label: s.label, amount: s.amount }; }); total = r2(total - (d.less || 0));   // a trade-in is not paid by bank
      l = l.filter(function (s) { return s.amount <= total + 0.004; });   // an instalment with interest above the contract amount cannot be asked for here
      if (!l.some(function (s) { return Math.abs(s.amount - total) < 0.005; })) l.push({ k: 'full', label: 'Full payment', amount: total }); l.push({ k: 'other', label: 'Other amount' }); return l;
    }
    function read() {   // what stands in the form now
      var ls = L.map(function (o) {
        if (con) return { title: o.t.value.trim(), specs: o.s.value.split('\n').map(function (s) { var i = s.indexOf(':'); return i < 0 ? [s.trim(), ''] : [s.slice(0, i).trim(), s.slice(i + 1).trim()]; }).filter(function (s) { return s[0] || s[1]; }), qty: o.l.qty, unit: o.l.unit, amount: o.l.amount };
        var q = qty(o.q.value), p = num(o.p.value); return { title: o.t.value.trim(), specs: [], qty: q || 0, unit: o.u.value.trim(), amount: q && p !== null ? r2(q * p) : null };
      }), total = con ? d.total : r2(ls.reduce(function (s, l) { return s + (l.amount || 0); }, 0)), s = steps(total), way = s.filter(function (x) { return x.k === pick; })[0] || s[0];
      return { piNo: '', contractNo: d.contractNo, customer: con ? d.customer : I.customer.value.trim(), currency: cur, date: I.date.value, term: I.term.value.trim(), to: { addr: I.addr.value.trim(), tel: I.tel.value.trim(), email: I.email.value.trim(), attn: I.attn.value.trim() },
        lines: ls, total: total, less: d.less || 0, payNow: way.k === 'other' ? num(other.value) : way.amount, payFor: way.k === 'other' ? '' : way.label };
    }
    function choose(k) { pick = k; drawn = ''; draw(); }
    function drawPay(total) {
      var s = steps(total), key = JSON.stringify(s) + pick + cur; if (drawn === key) return; if (!s.some(function (x) { return x.k === pick; })) pick = s[0].k; drawn = JSON.stringify(s) + pick + cur; clear(pay);
      s.forEach(function (x) {
        var l = el('label', pick === x.k ? 'on' : ''), r = el('input'); r.type = 'radio'; r.name = 'pay'; r.checked = pick === x.k;
        r.addEventListener('change', function () { choose(x.k); if (x.k === 'other') other.focus(); else pay.querySelector('input:checked').focus(); });
        pay.appendChild(add(l, r, el('span', null, x.label), x.k === 'other' ? other : el('span', null, cur + ' ' + m2(x.amount))));
      });
    }
    other.addEventListener('focus', function () { if (pick !== 'other') { choose('other'); other.focus(); } });
    function draw() { var p = read(); drawPay(p.total); p = read(); p.payNow = p.payNow || 0; paper(p); }

    var save = btn('go', 'Make proforma', send), back = btn('', 'Back', start), more = con ? null : btn('sm', 'Add another item', function () { line({ title: '' }).t.focus(); draw(); });
    function err(k, t) { clear(say); say.textContent = t; var n = k === 'pay' ? (pick === 'other' ? other : null) : k === 'lines' ? L[0].t : I[k]; if (n) { n.classList.add('bad-f'); n.focus(); } }
    function lock(on) { Array.prototype.forEach.call(v.querySelectorAll('input,textarea,select,button'), function (n) { if (n !== back) n.disabled = on; }); }
    function send() {
      if (busy) return; var p = read(), i = -1; clear(say); Array.prototype.forEach.call(v.querySelectorAll('.bad-f'), function (n) { n.classList.remove('bad-f'); });
      if (!p.customer) { err('customer', 'Please enter the customer.'); return; } if (!p.date) { err('date', 'Please enter the date.'); return; } if (!p.to.addr) { err('addr', 'Please enter the address: the bank asks for it.'); return; }
      p.lines.some(function (l, j) { if (!l.title || (!con && !l.amount)) { i = j; return true; } return false; });
      if (i >= 0) { say.textContent = p.lines[i].title ? 'Please check the quantity and the price of item ' + (i + 1) + ' (plain numbers, at most 2 decimals).' : 'Please write what item ' + (i + 1) + ' is.'; var n = p.lines[i].title ? L[i].p : L[i].t; n.classList.add('bad-f'); n.focus(); return; }
      if (!p.payNow || p.payNow > p.total - p.less + 0.004) { err('pay', 'Please check the amount to pay now. It cannot be more than ' + cur + ' ' + m2(p.total - p.less) + '.'); return; }
      busy = true; lock(true); save.textContent = 'Saving…'; p.requestId = id; delete p.piNo;
      var over = false, t = setTimeout(function () { fail({ unsure: true }); }, 60000);
      function fail(e) {
        if (over || my !== seq) return; over = true; clearTimeout(t); busy = false; save.textContent = 'Make proforma';
        if (e.unsure) { save.disabled = false; say.textContent = 'Not sure if it was saved (no clear answer). Press Make proforma again: it is never made twice.'; return; }   // the form stays locked: the same content goes with the same id
        lock(false); id = newId(); err(e.field, e.message); if (e.code === 'CHANGED') say.appendChild(btn('sm', 'Read the contract again', function () { fromContract(d.contractNo); }));
      }
      A.post('pi_save', p).then(function (r) {
        if (r && r.ok === true) { if (over || my !== seq) return; over = true; clearTimeout(t); list = null; saved(r.pi, true); return; }
        var c = (r && r.code) || ''; fail({ unsure: !r || (c === 'SERVER' && !!r.ref), message: A.message(r), code: c, field: r && r.field });
      }, function (e) { fail({ unsure: /^(NETWORK|BAD_RESPONSE)$/.test(e.code || ''), message: e.message, code: e.code }); });
    }
    if (d.made.length) {
      var old = el('section', 'card'); old.appendChild(el('h2', null, 'Already made for this contract'));
      d.made.forEach(function (p) { old.appendChild(add(S.button('li', null, function () { show(p.piNo); }), el('b', null, p.piNo), el('span', 'co', p.payFor || 'Part payment'), el('span', null, S.day(p.date) + ' · ' + p.by), el('span', 'am', p.currency + ' ' + m2(p.payNow)))); }); v.appendChild(old);
    }
    add(v, add(el('section', 'card'), g), add(el('section', 'card'), el('h2', null, 'What is it for?'), lines, more), add(el('section', 'card'), el('h2', null, 'What will the customer pay now?'), pay, d.why ? el('div', 'say', 'The deposit and the balance of this contract are not shown. ' + d.why) : null, say, add(el('div', 'acts'), save, back)));
    v.oninput = function (e) { e.target.classList.remove('bad-f'); if (busy) return; clear(say); draw(); }; draw();
  }

  /* ---------- a saved one ---------- */
  function show(no) { var my = ++seq; msg(''); wait('Opening…'); ask('pi_one', { piNo: no }).then(function (r) { if (my === seq) saved(r.pi, false); }, function (e) { if (my !== seq) return; start(); msg(e.message); }); }
  function saved(p, now) {
    var my = ++seq, v = clear($('view')), st = el('div', 'say'), pdf = btn('go', 'Save as PDF', function () { window.print(); }); v.oninput = null; hash(''); msg('');
    document.title = ('Sen Labels - ' + p.customer + ' - Proforma Invoice ' + p.piNo).replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim();   // the browser names the PDF after the page
    add(v, add(el('section', 'card ' + (now ? 'done' : '')), el('h2', null, (now ? '✓ Saved: ' : '') + 'Proforma ' + p.piNo), el('div', null, p.customer + ' · to pay now ' + p.currency + ' ' + m2(p.payNow)), add(el('div', 'acts'), pdf, btn('', 'Make another', start)), st)); paper(p); window.scrollTo(0, 0);
    if (stamp) return; pdf.disabled = true; pdf.textContent = 'Getting the stamp…';
    function ready() { pdf.disabled = false; pdf.textContent = 'Save as PDF'; paper(p); }
    ask('pi_stamp').then(function (r) { var s = window.atob(r.base64), a = new Uint8Array(s.length), i; for (i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); stamp = URL.createObjectURL(new Blob([a], { type: 'image/png' })); if (my === seq) ready(); },
      function (e) { if (my !== seq) return; st.textContent = 'The company stamp is missing on this paper: ' + e.message; st.appendChild(btn('sm', 'Try again', function () { saved(p, now); })); ready(); });
  }

  function blocked(t) { $('main').hidden = true; clear($('paper-box')); var b = clear($('blocked')); b.hidden = false; add(b, el('h2', null, 'Proforma invoice'), el('p', 'empty', t), S.link('btn', 'Home', 'home.html')); }
  function go() { var m = /^#no=(.+)$/.exec(window.location.hash), no = ''; if (m) try { no = decodeURIComponent(m[1]); } catch (e) {} if (no) fromContract(no); else start(); }
  A.require('deals').then(function () { $('main').hidden = false; go(); window.addEventListener('hashchange', go); }, function (e) { if (!/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) blocked((e && e.message) || 'Please reload the page.'); });
})();
