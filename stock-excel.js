/* Sen stock-excel.js v1.0 (2027-01-01) - the stock list out to Excel and in from Excel, for stock.html. Uses the reader and writer of the Invoices page (invoice-import.js, invoice-export.js).
 *   StockExcel.build(items, may, today) -> Blob            three sheets: Machines, Ink, Spare parts
 *   StockExcel.read(arrayBuffer) -> Promise<[table]>       table: { title, kind, sure, rows: [{ where, name, code, qty, ... }], bad: [text] }; any sheet with a title row that names the goods
 *   StockExcel.compare(tables, items) -> { add, set, same, gone, twice, kinds }   what would change; nothing is saved here
 * The file is read in the browser; only the lines a person chose are sent. Nothing here touches the page. */
(function (global) {
  'use strict';
  var NAMES = { machine: 'Machines', ink: 'Ink', part: 'Spare parts' }, UNIT = { machine: 'Unit', ink: 'Kg', part: 'Pcs' };
  var EXTRA = ['serial', 'year', 'colours', 'arrived', 'supplier', 'invoice', 'price', 'tax'];

  function clean(v) { return String(v === undefined || v === null ? '' : v).replace(/\s+/g, ' ').trim(); }
  function low(v) { return clean(v).toLowerCase(); }
  function codeKey(v) { return low(v).replace(/\s+/g, ''); }

  /* ---------- out ---------- */
  function build(items, may, today) {
    var X = global.InvoiceExport;
    function t(s, style) { return { t: clean(s), s: style }; }
    function n(v, style) { return v === null || v === undefined ? { s: style } : { n: v, s: style }; }
    function d(v) { return /^\d{4}-\d{2}-\d{2}$/.test(v || '') ? { n: Date.parse(v) / 86400000 + 25569, s: 13 } : { s: 4 }; }
    return X.sheets(Object.keys(NAMES).map(function (k) {
      var m = k === 'machine', e = function (x) { return x.extra || {}; };
      var cols = [['Code', 13, function (x) { return t(x.code, 4); }], ['Group', 20, function (x) { return t(x.group, 6); }], ['Particulars', 52, function (x) { return t(x.name, 6); }], ['Model', 22, function (x) { return t(x.model, 6); }], ['Qty', 9, function (x) { return n(x.qty, 14); }], ['Unit', 8, function (x) { return t(x.unit, 4); }]];
      if (m) cols.push(['Serial No', 16, function (x) { return t(e(x).serial, 4); }], ['Mfg Year', 12, function (x) { return t(e(x).year, 4); }], ['Colour', 10, function (x) { return t(e(x).colours, 4); }]);
      cols.push(['Date', 12, function (x) { return d(e(x).arrived); }]);
      if (may) cols.push(['Supplier', 22, function (x) { return t(e(x).supplier, 6); }], ['Inv No.', 18, function (x) { return t(e(x).invoice, 4); }], ['Price', 24, function (x) { return t(e(x).price, 6); }], ['Price (MYR)', 15, function (x) { return n(x.cost, 5); }], ['Custom Tax', 13, function (x) { return t(e(x).tax, 4); }]);
      cols.push(['Note', 36, function (x) { return t(x.note, 6); }]);
      var list = items.filter(function (x) { return x.kind === k && x.state !== 'removed'; }).sort(function (a, b) { return (b.qty > 0) - (a.qty > 0) || a.group.localeCompare(b.group) || a.name.localeCompare(b.name) || a.code.localeCompare(b.code, 'en', { numeric: true }); });
      var rows = [[t('SEN LABELS MACHINERY SDN BHD', 1)], [t('STOCK LIST - ' + NAMES[k].toUpperCase() + ' (' + today.split('-').reverse().join('/') + ')', 2)], [], cols.map(function (c) { return t(c[0], 3); })];
      return { name: NAMES[k], widths: cols.map(function (c) { return c[1]; }), rows: rows.concat(list.map(function (x) { return cols.map(function (c) { return c[2](x); }); })) };
    }));
  }

  /* ---------- in ---------- */
  var HEAD = [['name', /^(particulars?|descriptions?|items?|item (name|description)|name|products?( name)?|machine)$/], ['code', /^(codes?|item (code|no\.?)|part (no\.?|number)|stock (code|no\.?)|jb( no\.?)?)$/], ['model', /^models?( no\.?)?$/], ['qty', /^(stock )?(balance|bal\.?|qty|quantity|on hand|in stock)( \(.*\))?$/],
    ['unit', /^(units?|uom|pcs)$/], ['serial', /^(serial|s\/n|sn)\b/], ['year', /^(mfg\.?|manufactur\w*)? ?(year|date of manufacture)$|^mfg\b/], ['colours', /^colou?rs?$/], ['arrived', /^(date|arrived|date in)$/], ['supplier', /^supplier$/], ['invoice', /^(supplier )?inv(oice)?( no)?\.?$/], ['cost', /^(price|cost|amount)\b.*\b(myr|rm)\b|^cost$/],
    ['price', /^(buying )?price\b/], ['rate', /^(exchange )?rate$/], ['tax', /^(custom|tax|sst|duty)/], ['note', /^(notes?|remarks?)$/], ['group', /^(group|brand|category|type)$/]];
  function header(c) {
    var h = {}; Object.keys(c).forEach(function (k) { var t = low(c[k]); HEAD.some(function (x) { if (x[1].test(t) && !h[x[0]]) { h[x[0]] = k; return true; } return false; }); });
    return h.name && (h.code || h.model || h.qty) ? h : null;
  }
  function group(title) {   // "STOCK LIST - SHIKI" -> Shiki, "NEW MACHINE - DIGITAL" -> New: Digital, "Parts - Vorey VP-320 ..." -> Vorey VP-320 ...; the same words as in the first lists
    var m = /^(stock list|new machines?|spare parts?|parts?|inks?)\s*[-–:]\s*(.*)$/i.exec(title); if (!m) return '';
    var w = m[2].replace(/\(\d{2}\/\d{2}\/\d{4}\)$/, '').trim(); if (!w || /^(machines|ink|spare parts)$/i.test(w)) return '';
    if (w === w.toUpperCase() && !/\d/.test(w)) w = w.toLowerCase().replace(/(^|[^a-z])([a-z])/g, function (a, b, c) { return b + c.toUpperCase(); }).replace(/\bCtp\b/, 'CTP');
    return (/^new/i.test(m[1]) ? 'New: ' : '') + w.slice(0, 50);
  }
  function guess(words, h, rows) {   // [kind, sure]
    var t = low(words); if (/\b(spare )?parts?\b|零件|配件/.test(t)) return ['part', true]; if (/\binks?\b|varnish|油墨|光油/.test(t)) return ['ink', true]; if (/\bmachines?\b|机器/.test(t) || h.serial || h.year || h.colours) return ['machine', true];
    var n = { ink: 0, machine: 0 }; rows.forEach(function (r) { var s = low(r.name); if (/\binks?\b|varnish|油墨|光油/.test(s)) n.ink++; else if (/machine|printer|press\b/.test(s)) n.machine++; });
    return n.ink * 2 > rows.length ? ['ink', true] : n.machine * 2 > rows.length ? ['machine', true] : ['part', false];
  }
  function read(buf) {
    var I = global.InvoiceImport;
    var more = [];
    return I.book(buf).then(function (wb) {
      var out = [], lost = {};   // lost: lines with more than one cell in a sheet whose columns are not known
      wb.sheets.forEach(function (sh) {
        var h = null, title = '', t = null;
        sh.rows.forEach(function (r) {
          var keys = Object.keys(r.c).filter(function (k) { return clean(r.c[k]) !== ''; }); if (!keys.length) return;
          var nh = header(r.c);
          if (nh) { h = nh; t = { sheet: sh.name, title: title, h: h, rows: [], bad: [] }; out.push(t); return; }
          var first = clean(r.c[keys[0]]);
          if (keys.length === 1 && /[-–:]/.test(first) && /^(stock list|new machine|spare part|part|ink)/i.test(first)) { title = first; if (h) { t = { sheet: sh.name, title: title, h: h, rows: [], bad: [] }; out.push(t); } return; }   // a small title between the lines: the columns stay the same until another title row comes
          if (!h) { if (keys.length > 1) lost[sh.name] = (lost[sh.name] || 0) + 1; return; }
          var where = sh.name + ', row ' + r.n, g = function (k) { return h[k] ? r.c[h[k]] : undefined; }, x = { where: where, title: title, name: clean(g('name')), code: clean(g('code')), model: clean(g('model')), group: clean(g('group')) || group(title), unit: clean(g('unit')), note: clean(g('note')), extra: {} };
          if (!x.name) { if (x.code) t.bad.push(where + ': ' + x.code + ' has no name'); return; }   // a total, a second title row, an empty line with borders
          if (/^(total|grand total|sub ?total)\b/i.test(x.name)) return;
          if (/^(ns|n\/?a|nil|-)$/i.test(x.code)) x.code = '';
          var q = clean(g('qty')); x.qtyText = q; x.qty = q === '' ? null : /^[-–]$/.test(q) ? 0 : I.num(g('qty'));
          ['serial', 'year', 'colours', 'supplier', 'invoice'].forEach(function (k) { var v = g(k); x.extra[k] = typeof v === 'number' && k === 'year' && v > 20000 ? I.ymd(v, wb.base1904).slice(0, 7) : clean(v); });
          var a = g('arrived'); x.extra.arrived = clean(a) === '' ? '' : I.ymd(a, wb.base1904);
          var c = I.num(g('cost')), p = clean(g('price')), rate = clean(g('rate')); x.cost = clean(g('cost')) === '' || isNaN(c) || c < 0 ? null : Math.round(c * 100) / 100; x.extra.price = p ? p + (rate && p.indexOf('@') < 0 ? ' @ ' + rate : '') : ''; x.extra.tax = clean(g('tax'));
          t.rows.push(x);
        });
      });
      out = out.filter(function (t) { return t.rows.length || t.bad.length; });
      Object.keys(lost).forEach(function (n) { var f = out.filter(function (t) { return t.sheet === n; }); if (!f.length) more.push(n + ': ' + lost[n] + ' lines were not read, no title row with "Particulars" or "Description" was found'); });
      // one table per sheet and kind: a sheet with several parts (Lintec, Hikari) stays together
      var tables = [];
      out.forEach(function (t) {
        var k = guess(t.title + ' ' + t.sheet, t.h, t.rows), same = tables.filter(function (o) { return o.title === t.sheet && o.kind === k[0]; })[0];
        if (!t.h.code && t.h.model && k[0] !== 'machine') t.rows.forEach(function (x) { x.code = x.model; x.model = ''; });   // "Model 20.01.0003" of a parts list is its code
        if (same) { same.rows = same.rows.concat(t.rows); same.bad = same.bad.concat(t.bad); same.sure = same.sure && k[1]; } else tables.push({ title: t.sheet, kind: k[0], sure: k[1], rows: t.rows, bad: t.bad });
      });
      if (!tables.length) throw new Error('No stock list was found in this file. A sheet needs a title row with "Particulars" or "Description", and a code, model or quantity beside it.');
      tables.unread = more; return tables;
    });
  }

  /* ---------- compare ---------- */
  function compare(tables, items) {
    var R = { add: [], set: [], same: [], gone: [], still: [], twice: [], bad: (tables.unread || []).slice(), kinds: [] }, used = {}, seen = {}, have = items.filter(function (x) { return x.state !== 'removed'; });
    tables.forEach(function (t) {
      if (!t.kind) return; var k = t.kind; if (R.kinds.indexOf(k) < 0) R.kinds.push(k);
      R.bad = R.bad.concat(t.bad);
      t.rows.forEach(function (r) {
        var q = k === 'machine' ? (r.qty === null ? 1 : r.qty) : r.qty;
        if (q === null || isNaN(q) || q < 0 || (k === 'machine' && q !== 0 && q !== 1)) { R.bad.push(r.where + ': ' + r.name + (q === null ? ' has no quantity' : ': the quantity "' + r.qtyText + '" cannot be used')); return; }
        q = Math.round(q * 1000) / 1000;
        var key = k + '|' + (r.code ? codeKey(r.code) : '=' + low(r.name) + '|' + low(r.model)); if (seen[key]) { R.twice.push(r.where + ': ' + (r.code ? r.code + ' ' : '') + r.name); return; } seen[key] = 1;
        var l = have.filter(function (x) { return x.kind === k && !used[x.id] && (r.code ? codeKey(x.code) === codeKey(r.code) : low(x.name) === low(r.name) && low(x.model) === low(r.model)); });
        if (!l.length && r.code) l = have.filter(function (x) { return x.kind === k && !used[x.id] && !x.code && low(x.name) === low(r.name) && low(x.model) === low(r.model); });   // it has got a code meanwhile
        var x = l.length === 1 ? l[0] : null;
        if (l.length > 1) { R.bad.push(r.where + ': ' + r.name + ' fits more than one line of the CRM. Please change it there.'); l.forEach(function (i) { used[i.id] = 1; }); return; }
        if (!x) { R.add.push({ row: r, kind: k, qty: q, body: { op: 'add', where: r.where, kind: k, group: r.group, name: r.name, model: r.model, code: r.code, unit: r.unit || UNIT[k], qty: q, cost: r.cost, note: r.note, extra: r.extra } }); return; }
        used[x.id] = 1;
        var b = { op: 'set', where: r.where, id: x.id, rev: x.rev, extra: {} }, ch = [];   // only what the Excel says; an empty cell never clears anything
        function put(label, k2, now, was, into) { if (now === '' || now === null || now === undefined || now === was) return; (into || b)[k2] = now; ch.push(label + ': ' + (was === '' || was === null || was === undefined ? '(empty)' : was) + ' → ' + now); }
        if (codeKey(r.code) !== codeKey(x.code)) put('Code', 'code', r.code, x.code);
        put('Name', 'name', r.name, x.name); put('Model', 'model', r.model, x.model); if (!x.group) put('Group', 'group', r.group, x.group); if (k !== 'machine') put('Unit', 'unit', r.unit, x.unit); put('Note', 'note', r.note, x.note); if (r.cost === null || x.cost === null || Math.abs(r.cost - x.cost) > 0.011) put('Cost', 'cost', r.cost, x.cost);   // one sen is rounding
        EXTRA.forEach(function (e) { put({ serial: 'Serial no.', year: 'Year', colours: 'Colours', arrived: 'Arrived', supplier: 'Supplier', invoice: 'Supplier invoice', price: 'Buying price', tax: 'Tax' }[e], e, r.extra[e], (x.extra || {})[e] || '', b.extra); });
        if (k === 'machine' && !(x.qty > 0) && q) {   // gone in the CRM, still in the Excel: a person decides
          R.still.push({ item: x, body: { op: 'set', where: r.where, id: x.id, rev: x.rev, qty: 1, extra: {} } }); if (!ch.length) return; R.set.push({ row: r, item: x, text: ch, body: b, still: 1 }); return;
        }
        if (q !== x.qty) { b.qty = q; ch.unshift(k === 'machine' ? (q ? 'Back in stock' : 'Gone') : 'How many: ' + x.qty + ' → ' + q); }
        if (ch.length) R.set.push({ row: r, item: x, text: ch, body: b }); else R.same.push({ item: x, body: { op: 'check', where: r.where, id: x.id, rev: x.rev } });
      });
    });
    have.forEach(function (x) { if (R.kinds.indexOf(x.kind) >= 0 && !used[x.id] && x.qty > 0) R.gone.push({ item: x, body: { op: 'gone', where: x.code || x.name, id: x.id, rev: x.rev } }); });
    return R;
  }

  global.StockExcel = Object.freeze({ version: '1.0', build: build, read: read, compare: compare, NAMES: NAMES });
})(window);
