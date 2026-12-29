/* Sen find.js v1.2 (2026-12-29): the Money part of a customer: paid and still to pay per contract for those who may see it, one word for the others (the backend decides, Money.js).
 * v1.1 (2026-12-28: the customer's POs open from here; voided invoices are left out) - find.html: one search for a customer name, a contract number or an invoice number, and the page of one customer.
 * Reads the lists the CRM already has (crm_getAllContracts, customerDB, inv_list, crm_getFollowups); the backend decides what this person gets, and
 * a refused list is simply left out. One customer = the same name whatever the case, dots, spaces or PT / Sdn Bhd; when a name exists with two
 * different company forms (PT X and X Sdn Bhd) they stay apart. Everything goes on screen with textContent. */
(function () {
  'use strict';
  var S = window.Sen, A = window.Auth, main = document.getElementById('main'), box = document.getElementById('sh-q');
  var D = { con: null, cust: null, inv: null, fu: null }, ERR = {}, G = null, MON = {}, want = new URLSearchParams(location.search), picked = want.get('c') || '', all = {}, seen = '', timer = 0;

  /* ---------- names ---------- */
  var FORMS = [[/\b(sdn|sendirian)\b.*$|\bs\s*\/?\s*b\b$|\bbhd\b$/, 'sdnbhd'], [/\b(pte|private)\s+(ltd|limited)$/, 'pte'], [/\bpvt\b.*$/, 'pvt'], [/\b(co\s+)?(ltd|limited)$/, 'ltd'], [/\b(co|company)\s+(inc|corp)$/, 'inc'], [/\b(inc|incorporated|corp|corporation)$/, 'inc'], [/\b(llc|gmbh|tbk|jsc|kk)$/, 'other']];
  var KNOWN = {};
  function name(s) {   // → { full: 'ptorchidduta', core: 'orchidduta', form: 'pt' }
    s = String(s || ''); if (KNOWN[s]) return KNOWN[s];
    var t = s.normalize('NFKC').toLowerCase().replace(/&/g, ' and ').replace(/[.'’`]/g, '').replace(/[^\p{L}\p{N}/]+/gu, ' ').trim(), full = t.replace(/[^\p{L}\p{N}]/gu, ''), form = '';
    var m = /^(pt|cv|ud)\s+(?=\S)/.exec(t) || /\s(pt|cv)$/.exec(t); if (m) { form = m[1]; t = t.replace(m[0], ''); }
    FORMS.forEach(function (f) { var u = t.replace(f[0], '').trim(); if (u && u !== t) { t = u; form = form || f[1]; } });
    return (KNOWN[s] = { full: full, core: t.replace(/[^\p{L}\p{N}]/gu, '') || full, form: form });
  }

  /* ---------- customers ---------- */
  function build() {   // the names of the lists → groups
    var cons = S.contracts(D.con && D.con.contracts), cust = (D.cust && D.cust.customers) || [], forms = {}, by = {}, list = [], byNo = {};
    function note(co) { var n = name(co); if (n.core) { var f = forms[n.core] = forms[n.core] || {}; if (n.form) f[n.form] = 1; } }
    cust.forEach(function (c) { note(c.company); }); cons.forEach(function (c) { note(c.company); });
    function key(co) { var n = name(co), f = Object.keys(forms[n.core] || {}); return n.core ? n.core + (f.length > 1 ? '|' + n.form : '') : ''; }
    function group(co) { var k = key(co); if (!k) return null; if (!by[k]) { by[k] = { key: k, core: name(co).core, name: '', names: {}, file: null, con: [], inv: [], fu: [] }; list.push(by[k]); } by[k].names[co] = 1; return by[k]; }
    cust.forEach(function (c) { var g = group(String(c.company || '').trim()); if (!g) return; g.file = g.file || {}; g.name = g.name || c.company; Object.keys(c).forEach(function (k) { if (!g.file[k]) g.file[k] = c[k]; }); });
    cons.forEach(function (c) { var g = group(String(c.company).trim()); if (g) { g.con.push(c); g.name = g.name || c.company; byNo[String(c.contractNo).trim()] = g; } });
    // The invoice list uses short names: the linked contract says whose it is, else the same name. Never a guess: a name that only begins alike stays a customer of its own.
    ((D.inv && D.inv.invoices) || []).forEach(function (i) {
      if (i.void) return; var g = null; (i.contracts || []).some(function (no) { return (g = byNo[no] || null); });
      if (!g) g = by[key(i.customer)];
      g = g || group(String(i.customer || '').trim() || i.invoiceNo); if (!g) return; g.name = g.name || i.customer || i.invoiceNo; g.inv.push(i);
    });
    ((D.fu && D.fu.followups) || []).forEach(function (f) { var g = by[key(f.customer)] || byNo[String(f.contractNo || '').trim()]; if (g) g.fu.push(f); });
    list.forEach(function (g) { g.inv.sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : 0; }); g.fu.sort(function (a, b) { var x = S.iso(a.date), y = S.iso(b.date); return x < y ? 1 : x > y ? -1 : 0; }); });
    G = list; G.byNo = byNo; G.of = function (co) { return by[key(co)]; };
  }

  /* ---------- search ---------- */
  function flat(s) { return String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); }
  function num(no) { var m = /(\d{2})-(\d{1,6})\s*((?:\([^)]*\))?[A-Z]?)\s*$/i.exec(String(no || '')); return m ? { y: m[1], n: m[2], x: flat(m[3]) } : null; }
  // How well a number answers the question: 3 = exactly this one, 1 = begins like it, 0 = no
  function hitNo(no, q) {
    var f = flat(q), a = flat(no); if (!/\d/.test(q) || f.length < 3) return 0;
    if (a === f) return 3;
    var m = /^\D*?(?:(\d{2})\s*[-\/ ]\s*)?(\d{3,6})\s*(\(?[a-z]?\)?)$/i.exec(q.trim()), p = num(no);
    if (m && p && (!/[a-z]/i.test(q.slice(0, q.search(/\d/))) || a.indexOf(flat(q.slice(0, q.search(/\d/)))) >= 0)) {
      if (m[1] && m[1] !== p.y) return 0;
      if (m[2] === p.n) return !m[3] || flat(m[3]) === p.x ? 3 : 0;
      return m[2].length >= 3 && p.n.indexOf(m[2]) === 0 && !m[3] ? 1 : 0;
    }
    return f.length >= 5 && a.indexOf(f) >= 0 ? (a.slice(-f.length) === f ? 3 : 1) : 0;
  }
  function search(q) {   // → [{ g, why }]
    var out = [], best = 0, n = name(q), words = q.normalize('NFKC').toLowerCase().replace(/[.'’`]/g, '').split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    G.forEach(function (g) {
      var why = '', s = 0;
      g.con.forEach(function (c) { var h = hitNo(c.contractNo, q); if (h > s) { s = h; why = S.shortNo(c.contractNo) + ' · ' + (c.machineTitle || ''); } });
      g.inv.forEach(function (i) { var h = hitNo(i.invoiceNo, q); if (h > s) { s = h; why = i.invoiceNo + ' · ' + S.money(i.currency, i.amount); } });
      var names = Object.keys(g.names).concat(g.name).map(name), t = 0;
      if (n.full.length > 1) names.forEach(function (x) {
        if (x.full === n.full || x.core === n.core) t = Math.max(t, 2.5);
        else if (x.full.indexOf(n.full) >= 0 || (n.core.length > 1 && x.core.indexOf(n.core) >= 0) || (words.length > 1 && words.every(function (w) { return x.full.indexOf(w) >= 0; }))) t = Math.max(t, 2);
      });
      if (t >= s) { s = t; why = t ? '' : why; }
      if (s) { out.push({ g: g, s: s, why: why }); best = Math.max(best, s); }
    });
    if (best === 3) out = out.filter(function (x) { return x.s >= 2; });   // the number itself was found: leave out the ones that only begin like it
    return out.sort(function (a, b) { return b.s - a.s || latest(b.g).localeCompare(latest(a.g)) || a.g.name.localeCompare(b.g.name); });
  }
  function latest(g) { return g.con.length ? S.iso(g.con[0].date) : g.inv.length ? String(g.inv[0].date) : ''; }

  /* ---------- country and telephone (short form of the CRM's own rules) ---------- */
  var COUNTRY = [['Indonesia', /indonesia|jakarta|surabaya|bandung|tangerang|semarang|medan|bekasi|bogor|cikarang|karawang|sidoarjo/, '62'], ['Malaysia', /malaysia|selangor|penang|pinang|johor|kuala lumpur|klang|ipoh|melaka|kedah|perak|sabah|sarawak|puchong|shah alam|petaling|sdn\.? ?bhd/, '60'], ['Singapore', /singapore|pte\.? ?ltd/, '65'], ['Korea', /korea|seoul|busan|incheon|gyeonggi/, '82'], ['Japan', /japan|tokyo|osaka|nagoya/, '81'], ['Vietnam', /viet ?nam|hanoi|ho chi minh|hcmc|binh duong|dong nai/, '84'], ['Thailand', /thailand|bangkok|samut|chonburi/, '66'], ['Philippines', /philippines|manila|cebu|quezon|cavite|laguna/, '63'], ['India', /\bindia\b|mumbai|chennai|delhi|bangalore|pune|gujarat/, '91'], ['Bangladesh', /bangladesh|dhaka/, '880'], ['Pakistan', /pakistan|karachi|lahore/, '92'], ['Sri Lanka', /sri lanka|colombo/, '94'], ['Myanmar', /myanmar|yangon/, '95'], ['Cambodia', /cambodia|phnom penh/, '855'], ['Australia', /australia|sydney|melbourne/, '61'], ['Taiwan', /taiwan|taipei|taichung/, '886'], ['Hong Kong', /hong kong/, '852'], ['China', /\bchina\b|shanghai|guangzhou|shenzhen/, '86']];
  function country(g) {
    var own = {}, n = Object.keys(g.names).concat(g.name), i; try { own = JSON.parse(localStorage.getItem('sen_crm_country_overrides') || '{}') || {}; } catch (e) {}   // set by hand in the CRM
    for (i = 0; i < n.length; i++) if (own[n[i]]) return String(own[n[i]]);
    var t = ((g.file && g.file.addr) || '') + ' ' + n.join(' '), hit = COUNTRY.filter(function (c) { return c[1].test(t.toLowerCase()); })[0];
    return hit ? hit[0] : n.some(function (x) { return name(x).form === 'pt'; }) ? 'Indonesia' : '';
  }
  // Every telephone number in a text, with its country code. A local number (0…) of a customer whose country is not known gets none (cc ''): never guess, it would reach a stranger.
  function phones(text, land) {
    return (String(text || '').match(/(?:\+|\b00)?[(]?\d[\d\s().-]{6,}\d/g) || []).map(function (raw) {
      var d = raw.replace(/[^0-9+]/g, '').replace(/^\+0(?!0)/, '0'), full = /^(\+|00)/.test(d), cc = (COUNTRY.filter(function (c) { return c[0] === land; })[0] || [])[2] || '';
      if (d[0] === '+') d = d.slice(1); else if (d.slice(0, 2) === '00') d = d.slice(2); else if (d[0] === '0') return cc ? { n: cc + d.replace(/^0+/, ''), cc: cc } : { n: d, cc: '' };
      cc = COUNTRY.map(function (c) { return c[2]; }).filter(function (c) { return d.indexOf(c) === 0; }).sort(function (a, b) { return b.length - a.length; })[0] || '?';
      if (!full && (d.length < 10 || cc === '?')) return { n: d, cc: '' };   // no country code written: it may be a local number
      return { n: cc === '?' ? d : cc + d.slice(cc.length).replace(/^0+/, ''), cc: cc };
    }).filter(function (x) { return x.n.length >= 8 && x.n.length <= 15; });
  }
  var MOBILE = { 60: /^601/, 62: /^628/, 63: /^639/, 65: /^65[89]/, 66: /^66[689]/, 81: /^81[789]0/, 82: /^821/, 84: /^84[35789]/, 91: /^91[6-9]/, 61: /^614/, 86: /^861/, 92: /^923/, 94: /^947/, 880: /^8801/, 886: /^8869/ };   // elsewhere mobile and fixed lines look alike
  function reach(f, land) {   // → { wa, call }: the company's number, else the contact person's; WhatsApp only on a mobile
    var all = phones(f.tel, land).concat(phones(f.attn, land)), m = all.filter(function (x) { return x.cc && (!MOBILE[x.cc] || MOBILE[x.cc].test(x.n)); })[0], c = m || all[0];
    return { wa: m ? m.n : '', call: c ? (c.cc ? '+' : '') + c.n : '' };
  }

  /* ---------- money ---------- */
  // Asked for the customer on the screen only. Two accounts see amounts (payments, invoices), the other office accounts get one word per contract, agents nothing.
  function may() { var u = A.user() || {}; return u.role === 'admin' && u.readOnly !== true || u.canRecordPayments === true || u.canRecordInvoices === true ? 'sum' : u.role === 'sales' ? 'word' : ''; }
  function money(g) {   // → { deals, by: contract → deal, invoices, words, err } or null while it is being read
    var m = MON[g.key], how = may(), u = A.user() || {}; if (m || !how || !D.con || (inv && !D.inv && !ERR.inv)) return m && m.ready ? m : null;
    var nos = g.con.map(function (c) { return String(c.contractNo).trim(); }), invs = how === 'sum' && u.canRecordPayments !== true ? g.inv.filter(function (i) { return !(i.contracts || []).length; }).map(function (i) { return i.invoiceNo; }) : [];
    m = MON[g.key] = { deals: [], by: {}, invoices: {}, words: {} }; if (!nos.length && !invs.length) { m.ready = true; return m; }
    function get(n) {
      A.get(how === 'sum' ? 'mon_of' : 'mon_words', how === 'sum' ? { nos: JSON.stringify(nos.slice(0, 60)), invs: JSON.stringify(invs.slice(0, 60)) } : { nos: JSON.stringify(nos.slice(0, 80)) }).then(function (r) {
        if (!r || r.ok !== true) { m.err = r && r.code === 'FORBIDDEN' ? '' : A.message(r); m.ready = true; draw(); return; }
        m.deals = r.deals || []; m.by = {}; m.invoices = r.invoices || {}; m.words = r.words || {}; m.err = '';
        m.deals.forEach(function (d) { [d.contractNo].concat(d.also || []).forEach(function (n) { m.by[n] = d; m.words[n] = d.word; }); });
        if (r.later && n < 5) { get(n + 1); if (n) return; } m.ready = true; draw();
      }, function (e) { if (/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) return; m.err = (e && e.message) || 'No answer from the server.'; m.ready = true; draw(); });
    }
    get(0); return null;
  }
  function moneyPart(g, m, q) {
    var ds = m.deals.slice(), sec = S.el('section'), box = S.el('div', 'p-c p-sub'), n = all['f-mon'] ? 99 : 2; sec.id = 'f-mon';
    if (m.err) return S.add(sec, head('Money'), S.add(box, S.add(S.el('div', 'p-note p-bad', 'Could not load the payments: ' + m.err + ' '), S.button('p-a', 'Try again', function () { delete MON[g.key]; draw(); }))));
    if (!ds.length) return null;
    ds.sort(function (a, b) { return (q ? hitNo(b.contractNo, q) - hitNo(a.contractNo, q) : 0) || (a.left === 0) - (b.left === 0); });   // the number that was typed, then what is still open
    ds.slice(0, n).forEach(function (d) { deal(box, d); });
    return S.add(sec, head('Money', ds.length > n ? S.button('', 'All ' + ds.length, function () { all['f-mon'] = true; draw(); }) : null), box);
  }
  function low(s) { return String(s || '').toLowerCase(); }
  function amt(cur, n) { return n ? S.money(cur, n) : cur + ' 0'; }
  function deal(box, d) {
    var last = d.money[d.money.length - 1], many = d.money.length > 1, id = 'mon' + d.contractNo, top = S.row([S.shortNo(d.contractNo), d.title].filter(Boolean).join(' · '), amt(d.currency, d.amount) + (d.also ? ' · same deal as ' + d.also.map(S.shortNo).join(', ') : '')); top.classList.add('p-top'); box.appendChild(top);
    var text = !last ? (d.marked ? 'Marked as paid in the CRM' : 'Nothing yet') : many ? d.money.length + ' payments · last ' + S.day(last.date) : [last.label, S.day(last.date)].filter(Boolean).join(' · ');
    var see = last && (many || last.id), paid = S.row(d.left === 0 ? 'Paid in full' : 'Paid', text + (d.short ? ' · ' + amt(d.currency, d.short) + ' less, closed' : '') + (d.over ? ' · ' + amt(d.currency, d.over) + ' more than the contract' : ''), S.el('span', 'p-n' + (last || d.marked ? ' p-ok' : ''), last || !d.marked ? amt(d.currency, d.paid) : 'Paid'), see ? function () { all[id] = !all[id]; draw(); } : null);
    if (see) paid.setAttribute('aria-expanded', String(!!all[id])); box.appendChild(paid);
    if (all[id]) { var m = S.el('div', 'p-more'); d.money.forEach(function (x) { m.appendChild(S.add(S.el('div', 'p-ln'), S.el('span', 'p-m w', [S.day(x.date), amt(d.currency, x.amount), x.label, x.name && 'slip: ' + x.name, x.by && 'by ' + x.by].filter(Boolean).join(' · ')), x.id ? S.link('p-a', 'Open', 'money.html?id=' + encodeURIComponent(x.id)) : null)); }); box.appendChild(m); }
    if (d.left !== 0) { var r = S.row('Still to pay', d.left === null ? d.not : [d.next && d.next.label !== 'Full payment' && last ? d.next.label : d.next && d.next.label + (d.next.amount < d.left ? ' ' + amt(d.currency, d.next.amount) + ' first' : ''), d.next && d.next.amount === d.left ? low(d.next.note) : ''].filter(Boolean).join(' · '), S.el('span', 'p-n' + (d.left === null ? ' off' : ''), d.left === null ? 'Not clear' : amt(d.currency, d.left))); r.querySelectorAll('.p-m').forEach(function (x) { x.classList.add('w'); }); box.appendChild(r); }
  }

  /* ---------- on screen ---------- */
  function head(title, right) { return S.add(S.el('div', 'p-h'), S.el('h2', null, title), right); }
  function part(id, title, items, n, line) {   // the first n, then "All 6"
    var c = S.el('div', 'p-c'), s = S.el('section'), show = all[id] ? items : items.slice(0, n); s.id = id;
    show.forEach(function (x) { c.appendChild(line(x)); });
    return S.add(s, head(title, items.length > n && !all[id] ? S.button('', 'All ' + items.length, function () { all[id] = true; draw(); }) : null), c);
  }
  function customer(g, q) {
    var f = g.file || {}, land = country(g), tel = String(f.tel || '').trim(), to = reach(f, land), pages = A.knownPages(), who = f.defaultRep || (g.con.filter(function (c) { return c.salesRep; })[0] || {}).salesRep || '';
    var left = S.el('div'), right = S.el('div'), acts = S.el('div', 'p-acts'), two = S.add(S.el('div', 'p-two'), left, right), n = S.phone() ? 5 : 8, a, mon = money(g), word = (mon && mon.words) || {}, part2 = mon && moneyPart(g, mon, q);
    S.add(left, S.el('h1', null, g.name), S.el('div', 'p-m w', [land, who && 'customer of ' + who].filter(Boolean).join(' · ')), [f.attn, tel, f.email].some(Boolean) ? S.el('div', 'p-m w', [f.attn, tel, f.email].filter(Boolean).join(' · ')) : null, acts);
    if (to.wa) { a = S.link('p-b k', 'WhatsApp', 'https://wa.me/' + to.wa); a.target = '_blank'; a.rel = 'noopener'; acts.appendChild(a); }
    if (to.call) acts.appendChild(S.link('p-b', 'Call', 'tel:' + to.call));
    if (pages.indexOf('generator') >= 0) acts.appendChild(S.link('p-b', 'New quote', 'generator.html?customer=' + encodeURIComponent(g.name) + '&autofill=true'));
    acts.appendChild(S.link('p-b', 'Details', 'crm-c.html#customer=' + encodeURIComponent(g.con.length ? g.con[0].company : g.name)));
    if (g.con.length) {
      var cs = g.con.slice().sort(function (x, y) { return (q ? hitNo(y.contractNo, q) : 0) - (q ? hitNo(x.contractNo, q) : 0); });   // the number that was typed stands first
      left.appendChild(part('f-con', 'Quotes and contracts', cs, n, function (c) { var s = S.status(c), w = word[String(c.contractNo).trim()]; if (w && s[0] !== 'Lost') s = [w === 'paid' ? 'Paid' : 'Deposit in', 'p-ok']; return S.row(c.machineTitle || 'Contract', [S.shortNo(c.contractNo), S.money(c.currency, c.amount), S.day(c.date)].filter(Boolean).join(' · '), S.el('span', s[1], s[0]), function () { S.openContract(c.contractNo, c.made); }); }));
    } else if (D.con) S.add(left, head('Quotes and contracts'), S.add(S.el('div', 'p-c'), S.el('div', 'p-note', 'None yet.')));
    if (part2) right.appendChild(part2);
    if (g.inv.length) {
      var is = g.inv.slice().sort(function (x, y) { return (q ? hitNo(y.invoiceNo, q) : 0) - (q ? hitNo(x.invoiceNo, q) : 0); }), u = A.user() || {};
      right.appendChild(part('f-inv', 'Invoices and payments', is, n, function (i) {
        var po = i.po ? S.button('p-b', 'Open PO', function () { S.openPo(i.invoiceNo, po); }) : null, paid = i.payment === 'Paid', pays = (i.payments || []).map(function (p) { return 'paid ' + S.day(p.date); }), part = mon && mon.invoices[i.invoiceNo], t = [S.money(i.currency, i.amount), S.day(i.date), i.po ? i.ref : '', part && part.paid && part.left ? S.money(part.currency, part.left) + ' still to pay' : ''].concat(pays.slice(-1)).filter(Boolean).join(' · ');
        var line = S.row(i.invoiceNo, t, paid ? S.el('span', 'p-ok', 'Paid') : i.amount > 0 && u.canRecordPayments === true ? S.link('p-b', 'Record', 'money.html?for=' + encodeURIComponent(i.invoiceNo)) : S.el('span', 'p-warn', i.paid > 0 ? 'Part paid' : 'Not recorded'));
        if (po) { po.setAttribute('aria-label', 'Open the PO of ' + i.invoiceNo); line.appendChild(po); } return line;
      }));
    }
    if (g.fu.length) right.appendChild(part('f-fu', S.phone() ? 'Last contact' : 'Contact history', g.fu, S.phone() ? 1 : 5, function (x) { var r = S.row([S.day(x.date), x.type].filter(Boolean).join(' · '), [x.description, x.outcome].filter(Boolean).join('. ')); if (r.querySelector('.p-m')) r.querySelector('.p-m').classList.add('w'); return r; }));
    else if (D.fu) S.add(right, head('Last contact'), S.add(S.el('div', 'p-c'), S.el('div', 'p-note', 'Nothing noted yet.')));
    return two;
  }
  function draw() {
    var q = box ? box.value.trim() : '', loading = !D.con && !ERR.con || !D.cust && !ERR.cust || inv && !D.inv && !ERR.inv; S.clear(main);
    Object.keys(ERR).forEach(function (k) { if (ERR[k] && ERR[k] !== 'refused') main.appendChild(S.add(S.el('div', 'p-note p-bad', { con: 'Could not load the contracts: ', cust: 'Could not load the customer file: ', inv: 'Could not load the invoices: ', fu: 'Could not load the contact history: ' }[k] + ERR[k] + ' '), S.button('p-a', 'Try again', function () { ERR[k] = ''; load(k); draw(); }))); });
    if (picked && G) { var g = G.of(picked); if (g) { main.appendChild(customer(g, q)); return; } if (!loading) picked = ''; }
    if (!q && !picked) { main.appendChild(S.el('div', 'p-note', 'Type a customer name, a contract number or an invoice number.')); return; }
    if (!D.con && !D.cust && loading) { main.appendChild(S.el('div', 'p-note', 'Searching…')); return; }
    var hits = search(q);
    if (hits.length === 1 && (D.con || ERR.con) && (D.cust || ERR.cust)) { main.appendChild(customer(hits[0].g, q)); return; }
    var c = S.el('div', 'p-c'), s = S.add(S.el('section', 'p-one'), head(hits.length ? hits.length + (hits.length === 1 ? ' match' : ' matches') : loading ? 'Searching…' : 'Nothing found', S.link('', 'All customers', 'crm-c.html#customers')), c);
    hits.slice(0, all.hits ? 300 : 20).forEach(function (h) {
      var n = h.g.con.length, r = S.row(h.g.name, h.why || [country(h.g), n ? n + (n === 1 ? ' quote or contract' : ' quotes and contracts') : ''].filter(Boolean).join(' · '), '›', function () { pick(h.g.name); }); c.appendChild(r);
    });
    if (hits.length > 20 && !all.hits) c.appendChild(S.button('p-row', 'Show all ' + hits.length, function () { all.hits = true; draw(); }));
    if (!hits.length && !loading) c.appendChild(S.el('div', 'p-note', 'Nothing found for “' + q + '”. Try a shorter part of the name, or only the last numbers.'));
    if (hits.length || !loading) main.appendChild(s); else main.appendChild(S.el('div', 'p-note', 'Searching…'));
  }
  function address(push) {
    var p = new URLSearchParams(); if (box && box.value.trim()) p.set('q', box.value.trim()); if (picked) p.set('c', picked);
    history[push ? 'pushState' : 'replaceState'](null, '', location.pathname + (String(p) ? '?' + p : ''));
  }
  function pick(n) { picked = n; all = {}; address(true); draw(); scrollTo(0, 0); }

  /* ---------- lists ---------- */
  var ACTION = { con: 'crm_getAllContracts', cust: 'customerDB', inv: 'inv_list', fu: 'crm_getFollowups' }, inv = false;
  function load(k) { S.read(ACTION[k], k === 'inv' ? 0 : 45000, function (r) { D[k] = r; ERR[k] = ''; build(); draw(); }, function (t, refused) { ERR[k] = refused ? 'refused' : t; build(); draw(); }); }
  function start() { if (seen) return; seen = 'x'; inv = A.knownPages().indexOf('invoices') >= 0; draw(); load('con'); load('cust'); if (inv) load('inv'); load('fu'); }

  if (!A.hasSession()) { A.require(''); return; }
  if (box) {
    box.value = want.get('q') || '';
    if (!box.value && !picked) box.focus();
    box.addEventListener('input', function () { picked = ''; all = {}; clearTimeout(timer); timer = setTimeout(function () { address(); draw(); }, 200); });
    box.form.addEventListener('submit', function (e) { e.preventDefault(); picked = ''; address(); draw(); box.blur(); });
    window.addEventListener('popstate', function () { var p = new URLSearchParams(location.search); box.value = p.get('q') || ''; picked = p.get('c') || ''; all = {}; draw(); });
  }
  if (A.knownPages().length) start();
  A.require('crm').then(start, function (e) { if (/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '') || seen && e.code !== 'FORBIDDEN') return; seen = 'x'; S.clear(main).appendChild(S.el('div', 'p-note p-bad', (e && e.message) || 'Please reload the page.')); });
})();
