/* Sen shell.js v1.3 (2027-01-01: the last lists this account saw are shown while the newest ones are read: oldLists, keepList) v1.2 (2026-12-29, Contracts in the menu) v1.1 (2026-12-28, openPo) - the shared top part of every page: one menu (Home, Customers, Contracts, New, Invoices, More) and one search box.
 * On a phone the menu is fixed at the bottom, on a desktop it is at the top. Loaded as the first element of <body>, after auth.js:
 *   <script src="shell.js" data-tab="home"></script>        data-tab: home | customers | contracts | new | invoices | more | find | today | crm (the CRM page: by its #part)
 * Only for a signed-in account; a device that still uses the old access key keeps the page's own menu (html without the class "sh-on").
 * A person sees only what the account may open (Auth.knownPages); the backend decides what is really allowed.
 * window.Sen holds the few helpers that home, find and more share. Everything goes on screen with textContent. No secrets in this file. */
(function (global) {
  'use strict';
  var A = global.Auth, doc = global.document, me = doc.currentScript, TAB = (me && me.getAttribute('data-tab')) || '';

  /* ---------- helpers ---------- */
  function el(tag, cls, text) { var e = doc.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = String(text); return e; }
  function add(p) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) p.appendChild(arguments[i]); return p; }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); return n; }
  function link(cls, text, href) { var a = el('a', cls, text); a.href = href; return a; }
  function button(cls, text, fn) { var b = el('button', cls, text); b.type = 'button'; b.addEventListener('click', fn); return b; }
  // One line of a list: name, small line below, something on the right. open = the whole line can be pressed (address or function).
  function row(title, meta, right, open) {
    var r = typeof open === 'string' ? link('p-row', null, open) : open ? button('p-row', null, open) : el('div', 'p-row');
    return add(r, add(el('span', 'p-tx'), el('span', 'p-t', title), meta ? el('span', 'p-m', meta) : null), right && right.nodeType ? right : right ? el('span', 'p-g', right) : null);
  }
  function money(cur, n) { n = Number(String(n == null ? '' : n).replace(/,/g, '')); return n ? (cur || '') + ' ' + n.toLocaleString('en-US', { maximumFractionDigits: 2 }) : ''; }
  // A sheet date → Malaysia's calendar date "YYYY-MM-DD" ('' when it is not a date)
  function iso(v) {
    var s = String(v == null ? '' : v).trim(), m = /^(\d{4}-\d{2}-\d{2})$/.exec(s); if (m) return m[1];
    m = /^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{2,4})/.exec(s); if (m) return (m[3].length < 3 ? '20' + m[3] : m[3]) + '-' + ('0' + m[2]).slice(-2) + '-' + ('0' + m[1]).slice(-2);
    var d = new Date(s); return !s || isNaN(d) ? '' : d.toLocaleDateString('en-CA', { timeZone: 'Asia/Kuala_Lumpur' });
  }
  function today() { return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kuala_Lumpur' }); }
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function day(v) { var d = iso(v); return !d ? '' : Number(d.slice(8)) + ' ' + MON[Number(d.slice(5, 7)) - 1] + (d.slice(0, 4) === today().slice(0, 4) ? '' : ' ' + d.slice(0, 4)); }
  function shortNo(no) { var m = /(\d{2}-\d{1,6}(?:\s*\([^)]*\))?)\s*$/.exec(String(no || '')); return m ? m[1] : String(no || ''); }
  // The plain word for a contract's status (the CRM's own lists, crm.html WON_STATUSES / LOST_STATUSES)
  var SIGNED = ['Confirmed', 'Deposit Received', 'In Production', 'Ready to Ship', 'Awaiting Payment', 'Delivered', 'Closed (Won)', 'Sales Contract'];
  function status(c) {
    var s = String(c.status || '');
    if (s === 'Lost' || s === 'Cancelled') return ['Lost', 'p-g'];
    if (s === 'Closed (Paid)') return ['Paid', 'p-ok'];
    if (c.signedDate || SIGNED.indexOf(s) >= 0) return ['Signed', 'p-ok'];
    if (/^on hold$/i.test(s)) return ['On hold', 'p-g'];
    return s === 'Price List' ? ['Price list', 'p-g'] : ['Quoted', 'p-warn'];
  }
  // The same number twice in the sheets: the newest one counts (as in the CRM). Newest first.
  function contracts(list) {
    var by = {}, out = [];
    function at(c) { var t = Date.parse(c.savedAt); return isNaN(t) ? 0 : t; }
    (list || []).forEach(function (c) {
      if (!c || !String(c.company || '').trim()) return;
      var k = String(c.contractNo || '').trim(); if (!k) return;
      if (by[k] === undefined) { by[k] = out.length; out.push(c); } else if (at(c) > at(out[by[k]])) out[by[k]] = c;
    });
    return out.sort(function (a, b) { var x = iso(a.date), y = iso(b.date); return x < y ? 1 : x > y ? -1 : at(b) - at(a); });
  }
  // made = 'excel': added on the Contracts page, there is no paper in the generator: its row is opened. Else as the CRM does (openContractPDF)
  function openContract(no, made) { if (made === 'excel') global.location.href = 'contracts.html#no=' + encodeURIComponent(no); else global.open('generator.html?preview=' + encodeURIComponent(no), '_blank'); }

  // The customer's PO of an invoice (PDF or photo) in a new tab. It is asked from the backend with this sign-in: nobody needs a Drive link.
  function openPo(no, b) {
    var w = global.open('', '_blank'), was = b.textContent; b.disabled = true; b.textContent = 'Opening…';
    function end(text) { b.disabled = false; b.textContent = was; if (text) { if (w) w.close(); global.alert(text); } }
    A.get('inv_poGet', { invoiceNo: no }).then(function (r) {
      if (!r || r.ok !== true || !/^(application\/pdf|image\/(jpeg|png))$/.test(r.type)) { end('Could not open the PO: ' + A.message(r)); return; }
      var s = global.atob(r.base64), a = new Uint8Array(s.length), i; for (i = 0; i < s.length; i++) a[i] = s.charCodeAt(i);
      var u = global.URL.createObjectURL(new Blob([a], { type: r.type })); setTimeout(function () { global.URL.revokeObjectURL(u); }, 600000);
      if (w && !w.closed) w.location.replace(u); else { var l = el('a'); l.href = u; l.download = r.name; doc.body.appendChild(l); l.click(); l.remove(); }   // the browser allowed no new tab: save the file
      end();
    }, function (e) { end('Could not open the PO: ' + ((e && e.message) || '')); });
  }

  /* ---------- the last lists this account saw (v1.3) ----------
   * In this tab: sessionStorage, gone when the tab or app is closed. Otherwise from the backend (crm_snap, Snap.js), which keeps them per account for 6 hours.
   * Both compressed. A browser without CompressionStream simply waits for the newest list, as before. */
  var SNAP = { crm_getAllContracts: 1, crm_getTasks: 1, crm_getFollowups: 1, customerDB: 1, crm_getInvoices: 1, inv_list: 1, ctr_list: 1 }, Z = 'sen_q_z_';
  function writes() { return A.writes ? A.writes() : 0; }
  function seenAs() { return A.seenAs ? A.seenAs() : (A.user() || {}).uid; }   // the account and what it may see: a change = the kept lists are not used
  function unzip(z) {
    var s = global.atob(z), a = new Uint8Array(s.length), i; for (i = 0; i < s.length; i++) a[i] = s.charCodeAt(i);
    return new Response(new Blob([a]).stream().pipeThrough(new global.DecompressionStream('gzip'))).text();
  }
  function zip(text) {
    return new Response(new Blob([text]).stream().pipeThrough(new global.CompressionStream('gzip'))).arrayBuffer().then(function (b) {
      var a = new Uint8Array(b), s = '', i; for (i = 0; i < a.length; i += 8192) s += String.fromCharCode.apply(null, a.subarray(i, i + 8192));
      return global.btoa(s);
    });
  }
  function unzipAll(m) {   // { name: z } -> { name: JSON text }; one that cannot be read is left out
    var out = {};
    return Promise.all(Object.keys(m).map(function (n) { return unzip(m[n]).then(function (t) { out[n] = t; }, function () {}); })).then(function () { return out; });
  }
  function oldLists(names) {   // -> Promise<{ name: JSON text }>, never fails; only what was found
    if (!global.DecompressionStream || !A || !A.hasSession()) return Promise.resolve({});
    var who = seenAs(), here = {}, ask = [], w = writes();
    names.forEach(function (n) { var o = null; try { o = JSON.parse(global.sessionStorage.getItem(Z + n) || 'null'); } catch (e) {} if (o && who && o.who === who && o.z) here[n] = o.z; else if (SNAP[n]) ask.push(n); });
    return (ask.length ? A.get('crm_snap', { lists: ask.join(',') }).then(function (r) {
      if (r && r.ok === true && r.lists && w === writes()) ask.forEach(function (n) { if (r.lists[n] && typeof r.lists[n].z === 'string') here[n] = r.lists[n].z; });
    }, function () {}) : Promise.resolve()).then(function () { return unzipAll(here); }).catch(function () { return {}; });
  }
  function keepList(name, text, w) {   // w = writes() when the list was asked for: something was saved since = not kept
    if (!global.CompressionStream || !A || !A.hasSession()) return;
    var who = seenAs();
    zip(text).then(function (z) { if (who && w === writes() && who === seenAs()) try { global.sessionStorage.setItem(Z + name, JSON.stringify({ who: who, z: z })); } catch (e) {} }, function () {});
  }

  // Read a list. Kept in this tab, so the next page shows it at once; it is then read again and shown again when it changed.
  // show(answer); fail(short text, refused). ask again only after freshMs.
  function read(action, freshMs, show, fail) {
    var k = 'sen_q_' + action, who = seenAs(), old = null, done = false, w = writes();
    try { old = JSON.parse(global.sessionStorage.getItem(k) || 'null'); } catch (e) {}
    if (old && (!who || old.who !== who)) old = null;
    if (old) { show(old.v); if (Date.now() - old.at < freshMs) return; }
    var late = setTimeout(function () { bad('No answer from the server.'); }, 60000);
    function bad(text, refused) { if (done) return; done = true; clearTimeout(late); fail(text, !!refused); }
    if (!old && SNAP[action]) oldLists([action]).then(function (m) { if (m[action] && !done && w === writes()) { old = { v: JSON.parse(m[action]) }; show(old.v); } });
    A.get(action, {}).then(function (r) {
      if (!r || r.ok === false || r.error) { bad(A.message(r), r && r.code === 'FORBIDDEN'); return; }
      clearTimeout(late); done = true;
      if (w === writes()) try { global.sessionStorage.setItem(k, JSON.stringify({ who: seenAs(), at: Date.now(), v: r })); } catch (e) { try { global.sessionStorage.removeItem(k); } catch (x) {} }
      if (!old || JSON.stringify(old.v) !== JSON.stringify(r)) show(r);
    }, function (e) { if (!/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) bad((e && e.message) || 'No answer from the server.'); });
  }

  global.Sen = Object.freeze({ el: el, add: add, clear: clear, link: link, button: button, row: row, money: money, iso: iso, today: today, day: day, MON: MON, shortNo: shortNo,
    status: status, contracts: contracts, openContract: openContract, openPo: openPo, read: read, oldLists: oldLists, keepList: keepList, phone: function () { return global.innerWidth < 900; } });

  /* ---------- the menu and the search box ---------- */
  if (!A || !A.hasSession() || global.__senRedirect) return;
  // The old first screens give way to Home: the plain address of the CRM and of Today (bookmarks, phone icons). With a #part or a ?question they open as before.
  var part = global.location.hash.slice(1);
  if ((TAB === 'crm' && !/^(customers|customer=.+|crm|snapshot|target|dashboard|funnel|reps|inquiries|settings)$/.test(part) || TAB === 'today' && !part) && !global.location.search) { global.__senRedirect = 1; global.location.replace('home.html'); return; }
  doc.documentElement.classList.add('sh-on');
  var ITEMS = [
    ['home', '', 'Home', 'home.html', 'M3 11 12 4l9 7v9h-6v-6H9v6H3z'],
    ['customers', 'crm', 'Customers', 'crm-c.html#customers', 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M17 4a4 4 0 0 1 0 7M19 15c2 1 3 3 3 6'],
    ['contracts', 'deals', 'Contracts', 'contracts.html', 'M7 3h8l4 4v14H7zM14 3v5h5M10 13h6M10 17h6'],
    ['new', 'generator', 'New', 'generator.html', 'M12 5v14M5 12h14'],
    ['invoices', 'invoices', 'Invoices', 'invoices.html', 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6'],
    ['more', '', 'More', 'more.html', 'M5 12h.01M12 12h.01M19 12h.01']];
  function icon(d) {
    var s = doc.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = doc.createElementNS('http://www.w3.org/2000/svg', 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.appendChild(p); return s;
  }
  function now() { return TAB === 'find' ? 'customers' : TAB === 'today' ? 'more' : TAB !== 'crm' ? TAB : /^#(snapshot|target|dashboard|funnel|reps|inquiries|settings)\b/.test(global.location.hash) ? 'more' : 'customers'; }
  var nav = el('nav', 'sh-nav'), form = el('form', 'sh-find'), box = el('input');
  nav.setAttribute('aria-label', 'Main menu');
  form.setAttribute('role', 'search');
  box.type = 'search'; box.name = 'q'; box.id = 'sh-q'; box.maxLength = 80; box.autocomplete = 'off'; box.placeholder = 'Search customer, contract or invoice'; box.setAttribute('aria-label', box.placeholder);
  form.appendChild(box);
  form.addEventListener('submit', function (e) { e.preventDefault(); if (TAB !== 'find' && box.value.trim()) global.location.href = 'find.html?q=' + encodeURIComponent(box.value.trim()); });
  function draw() {
    var pages = A.knownPages(), on = now(); clear(nav);
    ITEMS.forEach(function (i) {
      if (i[1] && pages.indexOf(i[1]) < 0) return;
      var a = link(i[0] === on ? 'on' : '', null, i[3]); if (i[0] === on) a.setAttribute('aria-current', 'page');
      nav.appendChild(add(a, icon(i[4]), el('span', null, i[2])));
    });
    form.hidden = pages.length > 0 && pages.indexOf('crm') < 0;   // no customers for this account: nothing to search
  }
  draw();
  doc.addEventListener('sen-pages', draw); global.addEventListener('hashchange', draw);
  var top = add(el('div', 'sh'), link('sh-logo', 'S', 'home.html'), nav, form);
  top.firstChild.setAttribute('aria-label', 'Home');
  doc.body.insertBefore(top, doc.body.firstChild);
})(window);
