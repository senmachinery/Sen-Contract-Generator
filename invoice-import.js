/* Sen invoice-import.js v1.1 (2027-01-01: book, ymd, num for the stock list, stock-excel.js) v1.0 (2026-12-22) - reads the monthly invoice listing (.xlsx) in the browser for invoices.html.
 *   InvoiceImport.read(arrayBuffer) -> Promise<{ rows: [{ invoiceNo, date, currency, amount, customer, ref, where, problem? }], sheets: [names] }>
 * No library: an .xlsx is a zip of XML files; the browser unzips (DecompressionStream) and parses XML (DOMParser) itself.
 * The file never leaves the browser; only the rows found are sent to the backend. Nothing here touches the page or HTML. */
(function (global) {
  'use strict';
  var MAX_FILE = 10 * 1024 * 1024, MAX_PART = 40 * 1024 * 1024;   // a listing is ~0.1 MB; the second limit stops a file that unpacks without end
  var MSG_BAD = 'This file could not be read as an Excel workbook. Please open it in Excel, save it as .xlsx and try again.';

  function fail(m) { return new Error(m || MSG_BAD); }

  /* ---------- zip ---------- */
  function entries(buf) {
    var v = new DataView(buf), n = v.byteLength, i = n - 22, out = {};
    while (i >= 0 && i > n - 65600 && v.getUint32(i, true) !== 0x06054b50) i--;
    if (i < 0 || v.getUint32(i, true) !== 0x06054b50) throw fail();
    var count = v.getUint16(i + 10, true), p = v.getUint32(i + 16, true), dec = new TextDecoder();
    for (var k = 0; k < count; k++) {
      if (v.getUint32(p, true) !== 0x02014b50) throw fail();
      var nl = v.getUint16(p + 28, true), name = dec.decode(new Uint8Array(buf, p + 46, nl));
      out[name.replace(/^\//, '').toLowerCase()] = { method: v.getUint16(p + 10, true), size: v.getUint32(p + 20, true), at: v.getUint32(p + 42, true) };
      p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
    }
    return out;
  }
  function part(buf, zip, name) {   // -> Promise<XML document> or null when the part does not exist
    var e = zip[name.replace(/^\//, '').toLowerCase()];
    if (!e) return Promise.resolve(null);
    var v = new DataView(buf), start = e.at + 30 + v.getUint16(e.at + 26, true) + v.getUint16(e.at + 28, true), raw = new Uint8Array(buf, start, e.size);
    if (e.method !== 0 && e.method !== 8) return Promise.reject(fail());
    var st = new Blob([raw]).stream();
    if (e.method === 8) st = st.pipeThrough(new DecompressionStream('deflate-raw'));
    var rd = st.getReader(), chunks = [], total = 0;
    function next() {
      return rd.read().then(function (r) {
        if (r.done) return new Blob(chunks).text();
        total += r.value.length;
        if (total > MAX_PART) { rd.cancel(); throw fail('This file is too large.'); }
        chunks.push(r.value); return next();
      });
    }
    return next().then(function (t) {
      var d = new DOMParser().parseFromString(t, 'application/xml');
      if (d.getElementsByTagName('parsererror').length) throw fail();
      return d;
    });
  }

  /* ---------- workbook ---------- */
  function els(node, name) { return node ? Array.prototype.slice.call(node.getElementsByTagNameNS('*', name)) : []; }
  function kids(node, name) { return Array.prototype.filter.call(node.children, function (c) { return c.localName === name; }); }
  function textOf(node) { return els(node, 't').filter(function (t) { return t.parentNode.localName !== 'rPh'; }).map(function (t) { return t.textContent; }).join(''); }
  function resolve(target) { return target.charAt(0) === '/' ? target.slice(1) : 'xl/' + target.replace(/^\.\//, ''); }

  function workbook(buf) {
    var zip = entries(buf), shared = [], base1904 = false;
    return Promise.all([part(buf, zip, 'xl/workbook.xml'), part(buf, zip, 'xl/_rels/workbook.xml.rels'), part(buf, zip, 'xl/sharedStrings.xml')]).then(function (r) {
      if (!r[0] || !r[1]) throw fail();
      var rel = {}; els(r[1], 'Relationship').forEach(function (x) { rel[x.getAttribute('Id')] = x.getAttribute('Target'); });
      base1904 = els(r[0], 'workbookPr').some(function (x) { return /^(1|true)$/.test(x.getAttribute('date1904') || ''); });
      shared = els(r[2], 'si').map(textOf);
      return Promise.all(els(r[0], 'sheet').map(function (s) {
        var id = s.getAttributeNS('http://schemas.openxmlformats.org/officeDocument/2006/relationships', 'id') || s.getAttribute('r:id');
        return rel[id] ? part(buf, zip, resolve(rel[id])).then(function (d) { return d ? { name: s.getAttribute('name') || '', rows: grid(d) } : null; }) : null;
      }));
    }).then(function (sheets) { return { sheets: sheets.filter(Boolean), base1904: base1904 }; });

    function grid(d) {   // [{ n: row number, c: { A: value, ... } }]
      var n = 0;
      return els(d, 'row').map(function (row) {
        n = Number(row.getAttribute('r')) || n + 1;
        var o = { n: n, c: {} }, col = 0;
        kids(row, 'c').forEach(function (c) {
          var ref = (c.getAttribute('r') || '').replace(/\d+$/, ''); if (!ref) ref = String.fromCharCode(65 + col);
          col++;
          var t = c.getAttribute('t') || 'n', v = kids(c, 'v')[0], x = v ? v.textContent : '';
          if (t === 's') x = shared[Number(x)]; else if (t === 'inlineStr') x = textOf(c); else if (t === 'e') x = '#ERROR'; else if (t === 'n' && x !== '') x = Number(x);
          if (x !== '' && x !== undefined) o.c[ref] = x;
        });
        return o;
      });
    }
  }

  /* ---------- the listing ---------- */
  function two(n) { return (n < 10 ? '0' : '') + n; }
  function ymd(v, base1904) {   // 02.01.2026 · 2/1/2026 · 2026-01-02 (day first, never month first) or an Excel date number
    if (typeof v === 'number') {
      if (!(v > 20000 && v < 80000)) return '';
      return new Date(Math.round((Math.floor(v) + (base1904 ? 1462 : 0) - 25569) * 86400000)).toISOString().slice(0, 10);
    }
    var s = String(v == null ? '' : v).trim(), m = /^(\d{1,2})[.\/-](\d{1,2})[.\/-](\d{4}|\d{2})$/.exec(s), i = /^(\d{4})-(\d{2})-(\d{2})(?:T.*)?$/.exec(s);
    var y = m ? (m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3])) : i ? Number(i[1]) : 0, mo = m ? Number(m[2]) : i ? Number(i[2]) : 0, d = m ? Number(m[1]) : i ? Number(i[3]) : 0;
    var out = y + '-' + two(mo) + '-' + two(d), t = Date.parse(out + 'T00:00:00Z');
    return y && !isNaN(t) && new Date(t).toISOString().slice(0, 10) === out ? out : '';
  }
  function num(v) { if (typeof v === 'number') return v; var s = String(v == null ? '' : v).trim(); return /^-?(\d+|\d{1,3}(,\d{3})+)(\.\d+)?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }   // plain digits, thousands commas only where they belong
  function clean(v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim(); }

  function header(c) {   // a title row "Date | Invoice | Amount (MYR) | ..." -> { date: 'A', invoice: 'B', ... } or null
    var h = {}; Object.keys(c).forEach(function (k) {
      var t = clean(c[k]).toLowerCase();
      if (t === 'date') h.date = k; else if (/^invoice( no\.?)?$/.test(t)) h.invoice = k; else if (/^customer/.test(t)) h.customer = k; else if (/^sales contract/.test(t)) h.ref = k;
      else if (/^amount.*\bmyr\b/.test(t)) h.MYR = k; else if (/^amount.*\busd\b/.test(t)) h.USD = k; else if (/^amount.*\bsgd\b/.test(t)) h.SGD = k;
    });
    return h.date && h.invoice && h.customer && h.MYR ? h : null;
  }
  function listing(wb) {
    var rows = [], names = [];
    wb.sheets.forEach(function (sh) {
      var h = null, found = false;
      sh.rows.forEach(function (r) {
        var nh = header(r.c); if (nh) { h = nh; found = true; return; }
        if (!h) return;
        var no = clean(r.c[h.invoice]), cust = clean(r.c[h.customer]), amts = ['MYR', 'USD', 'SGD'].filter(function (k) { return h[k] && r.c[h[k]] !== undefined && clean(r.c[h[k]]) !== ''; });
        if (!no && !cust) return;   // empty line, total line or a section title
        if (!no && !amts.length) return;
        var o = { invoiceNo: no, date: ymd(r.c[h.date], wb.base1904), currency: amts[0] || '', amount: amts.length ? num(r.c[h[amts[0]]]) : NaN, customer: cust, ref: h.ref ? clean(r.c[h.ref]) : '', where: sh.name + ', row ' + r.n };
        if (amts.length > 1) o.problem = 'Two amounts on one line.';
        if (isNaN(o.amount)) o.amount = 0;
        rows.push(o);
      });
      if (found) names.push(sh.name);
    });
    return { rows: rows, sheets: names };
  }

  function book(buf) {   // the sheets of a file: { sheets: [{ name, rows: [{ n, c: { A: value } }] }], base1904 }
    return Promise.resolve().then(function () {
      if (typeof DecompressionStream !== 'function') throw fail('This browser is too old to read Excel files. Please use an up-to-date Chrome or Edge.');
      if (buf.byteLength > MAX_FILE) throw fail('This file is too large.');
      if (buf.byteLength > 8 && new DataView(buf).getUint32(0) === 0xD0CF11E0) throw fail('This is an old .xls file (or it has a password). Please open it in Excel, choose Save As, Excel Workbook (.xlsx), and try again.');
      return workbook(buf);
    }).then(null, function (e) { throw (e instanceof RangeError || e instanceof TypeError) ? fail() : e; });
  }
  function read(buf) {
    return book(buf).then(function (wb) {
      var l = listing(wb);
      if (!l.rows.length) throw fail('No invoices found. The sheet needs the columns Date, Invoice, Amount (MYR), Amount (USD), Amount (SGD), Customer and Sales Contract.');
      return l;
    });
  }

  global.InvoiceImport = Object.freeze({ version: '1.1', read: read, book: book, ymd: ymd, num: num });
})(window);
