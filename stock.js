/* Sen stock.js v1.1 (2027-01-01: Export to Excel, Upload an Excel list) v1.0 (2027-01-01) - stock.html: machines, ink and spare parts. Max: Ms Chong keeps it up to date, he does not have to ask her.
 *   Everybody in the office sees what is there. Who may change it (the stock keeper and Max) also sees cost, supplier and buying price, and the buttons In, Out, Count, Edit, Undo.
 *   Every saving says which version of the line the person saw (rev) and carries its own id: two people never overwrite each other, pressing twice saves once.
 * The backend (Stock.js) decides everything. Everything goes on screen with textContent. */
(function () {
  'use strict';
  var A = window.Auth, S = window.Sen, el = S.el, add = S.add, clear = S.clear, $ = function (id) { return document.getElementById(id); };
  var KIND = { machine: ['Machines', 'Unit'], ink: ['Ink', 'Kg'], part: ['Spare parts', 'Pcs'] };
  var WHAT = { add: 'Added', 'import': 'First list', 'in': 'In', out: 'Out', count: 'Counted', edit: 'Changed', check: 'Checked', remove: 'Removed', back: 'Put back', excel: 'From Excel', undo: 'Undone' };
  var D = { items: [], may: false, today: S.today(), ok: false, last: null }, kind = 'machine', open = '', shown = 60, busy = 0;

  function btn(cls, text, fn) { return S.button('btn ' + cls, text, fn); }
  function lnk(text, fn) { return S.button('lnk', text, fn); }
  function txt(s) { return document.createTextNode(s); }
  function opt(v, t) { var o = el('option', null, t); o.value = v; return o; }
  function num(n) { return Number(n).toLocaleString('en-US', { maximumFractionDigits: 3 }); }
  function rm(n) { return n === null || n === undefined ? '' : 'RM ' + Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function dmy(s) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? m[3] + '/' + m[2] + '/' + m[1] : s || ''; }
  function when(s) { var t = new Date(s); return isNaN(t) ? '' : t.toLocaleDateString('en-GB', { timeZone: 'Asia/Kuala_Lumpur' }); }
  function newId() { var a = new Uint8Array(10); window.crypto.getRandomValues(a); return 'k' + Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join(''); }
  function msg(text, good) { var m = $('msg'); m.className = 'msg' + (good ? ' good' : ''); m.textContent = text || ''; m.hidden = !text; }
  function input(type, v, label) { var i = el('input'); i.type = type; i.value = v === undefined || v === null ? '' : v; i.autocomplete = 'off'; i.setAttribute('aria-label', label); return i; }
  function field(label, node, cls) { return add(el('div', 'f' + (cls ? ' ' + cls : '')), el('label', null, label), node); }
  function toNum(s) { s = String(s).trim(); return /^(\d+|\d{1,3}(,\d{3})+)(\.\d+)?$/.test(s) ? Number(s.replace(/,/g, '')) : NaN; }   // 1,500 is fine; 1,5 is asked again, never guessed
  function byId(id) { return D.items.filter(function (x) { return x.id === id; })[0]; }
  function put(item) { var i = D.items.indexOf(byId(item.id)); if (i < 0) D.items.push(item); else D.items[i] = item; }

  // One saving. The same id is used again when the answer was lost, so nothing is saved twice; when something else is typed meanwhile it is another saving.
  // changed(item): somebody else was faster. The form stays open with what was typed, and is told the newest.
  function save(action, body, say, done, fields, changed) {
    if (busy) return;
    var id = body.requestId, now; delete body.requestId; now = JSON.stringify(body); body.requestId = body._sent && body._sent !== now ? newId() : id; Object.defineProperty(body, '_sent', { value: now, writable: true, configurable: true, enumerable: false });
    busy++; say.className = 'st'; say.textContent = 'Saving…';
    A.post(action, body).then(function (r) {
      busy--;
      if (r && r.ok === true) { put(r.item); body.requestId = newId(); done(r.item); return; }
      var code = (r && r.code) || ''; if (code !== 'SERVER' && code !== 'BUSY') body.requestId = newId();
      if (r && r.item && changed) { put(r.item); body.rev = r.item.rev; changed(r.item); return; }
      if (r && r.item) { put(r.item); draw(); msg(r.error); return; }
      say.className = 'st bad'; say.textContent = A.message(r);
      var f = fields && r && r.field && fields[r.field]; if (f) { f.classList.add('bad-f'); f.focus(); }
    }, function (e) {
      busy--; if (/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) return;
      say.className = 'st bad'; say.textContent = 'Not sure if it was saved (no clear answer). Please press the button again: nothing is saved twice.';
    });
  }

  /* ---------- the list ---------- */
  function hits() {
    var q = $('q').value.trim().toLowerCase().split(/\s+/).filter(String), g = $('f-gr').value, st = $('f-st').value;
    return D.items.filter(function (x) {
      if (x.kind !== kind || (g && x.group !== g)) return false;
      if (st === 'removed' ? x.state !== 'removed' : x.state === 'removed') return false;
      if ((st === 'have' && !(x.qty > 0)) || (st === 'none' && x.qty > 0) || (st === 'check' && x.checked)) return false;
      var t = [x.name, x.model, x.code, x.group, x.extra.serial, x.extra.year, x.note].join(' ').toLowerCase();
      return q.every(function (w) { return t.indexOf(w) >= 0; });
    }).sort(function (a, b) { return a.group.localeCompare(b.group) || a.name.localeCompare(b.name) || a.code.localeCompare(b.code, 'en', { numeric: true }); });
  }
  function kinds() {
    var b = clear($('kinds'));
    Object.keys(KIND).forEach(function (k) {
      var n = D.items.filter(function (x) { return x.kind === k && x.state !== 'removed' && x.qty > 0; }).length;
      var x = S.button('', KIND[k][0] + (D.ok ? ' (' + n + ')' : ''), function () { if (k === kind || busy) return; kind = k; open = ''; shown = 60; closeForm(); msg(''); filters(); draw(); });
      x.setAttribute('aria-pressed', String(k === kind)); b.appendChild(x);
    });
  }
  function filters() {
    var g = $('f-gr'), was = g.value, seen = {}, s = $('f-st'), st = s.value || 'have';
    clear(g).appendChild(opt('', 'All groups'));
    D.items.forEach(function (x) { if (x.kind === kind && x.group && x.state !== 'removed') seen[x.group] = 1; });
    Object.keys(seen).sort().forEach(function (k) { g.appendChild(opt(k, k)); });
    g.value = seen[was] ? was : ''; g.hidden = !Object.keys(seen).length;
    clear(s);
    [['have', 'In stock'], ['none', kind === 'machine' ? 'Gone' : 'None left'], ['all', 'All']].concat(D.may ? [['check', 'Not checked yet'], ['removed', 'Removed']] : []).forEach(function (x) { s.appendChild(opt(x[0], x[1])); });
    s.value = st; if (!s.value) s.value = 'have';
  }
  function draw() {
    kinds(); lastUpload();
    var l = hits(), box = clear($('box')), todo = D.items.filter(function (x) { return x.kind === kind && !x.checked && x.state !== 'removed'; }).length;
    box.appendChild(el('div', 'cnt', l.length + (l.length === 1 ? ' line' : ' lines') + (D.may && todo ? ' · ' + todo + ' not checked yet' : '')));
    if (!l.length) box.appendChild(el('div', 'empty', D.items.some(function (x) { return x.kind === kind; }) ? 'Nothing found.' : 'Nothing here yet.' + (D.may ? ' Press "Add to stock".' : '')));
    l.slice(0, shown).forEach(function (x) { box.appendChild(line(x)); });
    if (l.length > shown) box.appendChild(add(el('div', 'foot'), lnk('Show more (' + (l.length - shown) + ')', function () { shown += 60; draw(); })));
  }
  function line(x) {
    var w = el('div', 'it'), h = S.button('hd', '', function () { if (busy) return; open = open === x.id ? '' : x.id; msg(''); draw(); });
    var sub = [x.code, x.model && x.name.indexOf(x.model) < 0 ? x.model : '', x.extra.year, x.extra.colours ? x.extra.colours + (/^\d+$/.test(x.extra.colours) ? ' colours' : '') : '', x.kind !== 'machine' ? x.group : ''].filter(Boolean).join(' · ');
    h.setAttribute('aria-expanded', String(open === x.id)); w.dataset.id = x.id;
    add(h, add(el('span', 'nm'), el('b', null, x.name), el('span', 'sub', sub)), D.may ? el('span', 'cs', rm(x.cost)) : null);
    if (x.state === 'removed') h.appendChild(add(el('span', 'pl'), el('span', 'pill', 'Removed')));
    else if (D.may && !x.checked) h.appendChild(add(el('span', 'pl'), el('span', 'pill warn', 'Not checked')));
    var q = el('span', 'qt' + (x.qty > 0 ? '' : ' no'));
    if (x.kind === 'machine') q.appendChild(el('span', 'pill' + (x.qty > 0 ? ' ok' : ''), x.qty > 0 ? 'In stock' : 'Gone'));
    else add(q, txt(num(x.qty) + ' '), el('small', null, x.unit));
    h.appendChild(q); w.appendChild(h); if (open === x.id) w.appendChild(inside(x));
    return w;
  }

  /* ---------- one line opened ---------- */
  function inside(x) {
    var p = el('div', 'in'), act = el('div', 'acts'), slot = el('div'), lg = el('div', 'lg'), say = el('div', 'st'), m = x.kind === 'machine';
    function show(node) { clear(slot).appendChild(node); var i = slot.querySelector('input'); if (i) i.focus(); }
    if (D.may && x.state !== 'removed') {
      if (m) act.appendChild(x.qty > 0 ? btn('k', 'Sold or gone', function () { show(move(x, 'out')); }) : btn('k', 'Back in stock', function () { show(move(x, 'in')); }));
      else add(act, btn('k', '+ In', function () { show(move(x, 'in')); }), btn('k', '− Out', function () { show(move(x, 'out')); }), btn('', 'Count', function () { show(move(x, 'count')); }));
      if (!x.checked) { var ck = { id: x.id, rev: x.rev, requestId: newId() }; act.appendChild(btn('', 'Checked, this is right', function () { save('stk_check', ck, say, function () { draw(); }); })); }
      add(act, btn('', 'Edit', function () { show(details(x)); }), lnk('Remove this line', function () { show(remove(x)); }));
    }
    if (D.may && x.state === 'removed') { var bk = { id: x.id, rev: x.rev, requestId: newId() }; act.appendChild(btn('k', 'Put back in the list', function () { save('stk_back', bk, say, function (i) { $('f-st').value = i.qty > 0 ? 'have' : 'all'; msg('Back in the list.', true); draw(); }); })); }
    var d = el('div', 'dt');
    [['Group', x.group], ['Model', x.model], ['Code', x.code], ['Serial no.', x.extra.serial], ['Year', x.extra.year], ['Colours', x.extra.colours], ['Arrived', dmy(x.extra.arrived)], ['Supplier', x.extra.supplier], ['Supplier invoice', x.extra.invoice], ['Buying price', x.extra.price], ['Tax paid', x.extra.tax], [m ? 'Cost' : 'Cost per ' + x.unit, rm(x.cost)], ['Note', x.note]].forEach(function (r) { if (r[1]) d.appendChild(add(el('div'), el('span', null, r[0]), txt(r[1]))); });
    add(p, act, say, slot, d, lg); history(x, lg, say); return p;
  }
  function history(x, box, say) {
    clear(box).appendChild(el('div', 'w', 'Reading the history…'));
    function bad() { clear(box).appendChild(el('div', 'w', 'Could not read the history.')); }
    A.get('stk_log', { id: x.id }).then(function (r) {
      if (!r || r.ok !== true) { bad(); return; }
      clear(box);
      r.log.forEach(function (l) {
        var t = WHAT[l.what] || l.what, body = { id: x.id, rev: x.rev, logId: l.id, requestId: newId() };
        if (l.change !== null && ['edit', 'check', 'remove'].indexOf(l.what) < 0) t += ' ' + (l.change > 0 ? '+' : '') + num(l.change) + (l.after !== null ? ' → ' + num(l.after) : '');
        box.appendChild(add(el('div'), el('span', 'w', dmy(l.day) || when(l.at)), el(l.undone ? 'span' : 'b', l.undone ? 'u' : '', t), l.text ? el('span', null, l.text) : null, el('span', 'w', l.by),
          l.canUndo ? undo(body, say) : null));
      });
    }, bad);
  }
  function undo(body, say) {   // asked once more: an undo itself cannot be undone
    var w = el('span', 'w'), first = lnk('Undo', function () {
      add(clear(w), txt('Undo this change? '), lnk('Yes, undo', function () { save('stk_undo', body, say, function (i) { msg(i.state === 'removed' ? 'Undone: the line is under "Removed".' : 'Undone.', true); draw(); }); }), txt(' '), lnk('Keep it', function () { clear(w).appendChild(first); }));
    });
    return add(w, first);
  }
  function move(x, dir) {
    var m = x.kind === 'machine', body = { id: x.id, rev: x.rev, dir: dir, requestId: newId() }, say = el('div', 'st'), form = el('form', 'mv');
    var q = input('text', m ? '1' : '', 'How many'), day = input('date', D.today, 'Date'), t = input('text', '', dir === 'out' ? 'For whom' : 'Note'), F = { qty: q, day: day, text: t };
    q.inputMode = 'decimal'; day.max = D.today; t.maxLength = 300;
    var title = m ? (dir === 'out' ? 'Who did it go to?' : 'Back in stock') : dir === 'in' ? 'How many came in?' : dir === 'out' ? 'How many went out?' : 'How many are there really?';
    var ok = btn('go', 'Save', function () {
      var n = toNum(q.value); Object.keys(F).forEach(function (k) { F[k].classList.remove('bad-f'); });
      if (isNaN(n)) { q.classList.add('bad-f'); say.className = 'st bad'; say.textContent = 'Please write a number.'; q.focus(); return; }
      body.qty = n; body.day = day.value; body.text = t.value;
      save('stk_move', body, say, function (i) { msg(i.name + ': ' + (m ? (i.qty ? 'in stock' : 'gone') : num(i.qty) + ' ' + i.unit + ' now') + '.', true); draw(); }, F, function (i) { say.className = 'st bad'; say.textContent = 'Somebody changed this a moment ago: ' + (m ? (i.qty ? 'it is in stock' : 'it is gone') : 'there are ' + num(i.qty) + ' ' + i.unit) + ' now. Nothing was saved. If yours is still right, press Save again.'; });
    });
    ok.type = 'submit'; form.addEventListener('submit', function (e) { e.preventDefault(); });
    return add(form, el('h3', null, title), add(el('div', 'gr q'), m ? null : field('How many (' + x.unit + ')', q), field('Date', day), field(dir === 'out' ? (m ? 'Customer, or what happened' : 'For which customer or job') : 'Note, if needed', t, 'w4')), add(el('div', 'acts'), ok, lnk('Cancel', function () { if (!busy) form.remove(); })), say);
  }
  function remove(x) {
    var body = { id: x.id, rev: x.rev, requestId: newId() }, say = el('div', 'st'), t = input('text', '', 'Why'), form = el('form', 'mv');
    var ok = btn('k', 'Remove', function () { body.text = t.value; save('stk_remove', body, say, function () { msg('Removed. You find it under "Removed", where it can be undone.', true); open = ''; draw(); }, { text: t }, function () { say.className = 'st bad'; say.textContent = 'Somebody changed this a moment ago. Nothing was removed. If it is still right, press Remove again.'; }); });
    ok.type = 'submit'; form.addEventListener('submit', function (e) { e.preventDefault(); }); t.maxLength = 300;
    return add(form, el('h3', null, 'Remove this line from the list?'), el('p', 'sub', 'Only for a line that should not be here, such as one typed twice. Something sold or used is "' + (x.kind === 'machine' ? 'Sold or gone' : 'Out') + '".'), field('Why', t), add(el('div', 'acts'), ok, lnk('Keep it', function () { if (!busy) form.remove(); })), say);
  }

  /* ---------- add and edit ---------- */
  function details(x) {   // x = the line, or null: a new one
    var k = x ? x.kind : kind, m = k === 'machine', e = (x && x.extra) || {}, F = {}, say = el('div', 'st'), g = el('div', 'gr'), body = { requestId: newId() }, list = el('datalist'), seen = {}, form = el('form', x ? 'mv wide' : '');
    function f(key, label, v, cls, type) { F[key] = input(type || 'text', v, label); g.appendChild(field(label, F[key], cls)); }
    f('name', 'What is it', x && x.name, 'w2'); f('code', m ? 'Code (JB no.)' : 'Code', x && x.code); f('group', m ? 'Brand' : 'Group', x && x.group); f('model', 'Model', x && x.model);
    if (!x && !m) { f('qty', 'How many', ''); F.qty.inputMode = 'decimal'; }
    if (!m) f('unit', 'Unit', x ? x.unit : KIND[k][1]);
    if (m) { f('serial', 'Serial no.', e.serial); f('year', 'Year', e.year); f('colours', 'Colours', e.colours); }
    f('arrived', 'Arrived', e.arrived, '', 'date'); f('supplier', 'Supplier', e.supplier); f('invoice', 'Supplier invoice no.', e.invoice); f('price', 'Buying price (with currency)', e.price); f('tax', 'Tax paid', e.tax);
    f('cost', m ? 'Cost in RM' : 'Cost in RM, each', x && x.cost); F.cost.inputMode = 'decimal'; f('note', 'Note (everybody in the office sees this)', x && x.note, 'w2');
    list.id = 'groups-' + (x ? 'edit' : 'add'); F.group.setAttribute('list', list.id);
    D.items.forEach(function (i) { if (i.kind === k && i.group && !seen[i.group]) { seen[i.group] = 1; list.appendChild(opt(i.group, i.group)); } });
    var start = {}; Object.keys(F).forEach(function (i) { start[i] = F[i].value; });
    function bad(i, text) { F[i].classList.add('bad-f'); F[i].focus(); say.className = 'st bad'; say.textContent = text; }
    var ok = btn('go', x ? 'Save' : 'Add to stock', function () {
      Object.keys(F).forEach(function (i) { F[i].classList.remove('bad-f'); });
      var q = x || m ? 1 : toNum(F.qty.value), c = F.cost.value.trim() === '' ? null : toNum(F.cost.value);
      if (isNaN(q)) { bad('qty', 'Please write how many there are.'); return; }
      if (c !== null && isNaN(c)) { bad('cost', 'Please write the cost as a number.'); return; }
      ['name', 'code', 'group', 'model', 'note'].forEach(function (i) { body[i] = F[i].value; });
      body.unit = F.unit ? F.unit.value : x ? x.unit : ''; body.cost = c; body.extra = {};
      ['serial', 'year', 'colours', 'arrived', 'supplier', 'invoice', 'price', 'tax'].forEach(function (i) { body.extra[i] = F[i] ? F[i].value : e[i] || ''; });
      if (x) { body.id = x.id; body.rev = x.rev; } else { body.kind = k; body.qty = q; }
      save(x ? 'stk_edit' : 'stk_add', body, say, function (i) {
        closeForm(); open = i.id; if (!x) { $('q').value = ''; $('f-gr').value = ''; $('f-st').value = i.qty > 0 ? 'have' : 'all'; shown = 9999; }
        filters(); msg(x ? 'Saved.' : 'Added: ' + i.name + '.', true); draw();
        var n = document.querySelector('.it[data-id="' + i.id + '"]'); if (n) n.scrollIntoView({ block: 'center' });
      }, F, function (i) {   // what this person did not touch takes the newest value; what was typed stays
        var v = { name: i.name, code: i.code, group: i.group, model: i.model, unit: i.unit, note: i.note, cost: i.cost === null || i.cost === undefined ? '' : String(i.cost) }, ch = []; ['serial', 'year', 'colours', 'arrived', 'supplier', 'invoice', 'price', 'tax'].forEach(function (k) { v[k] = i.extra[k] || ''; });
        Object.keys(F).forEach(function (k) { if (v[k] === undefined) return; if (F[k].value === start[k]) F[k].value = v[k]; else if (v[k] !== start[k]) { ch.push(k); F[k].classList.add('bad-f'); } start[k] = v[k]; });
        x = i; e = i.extra; say.className = 'st bad'; say.textContent = 'Somebody changed this line a moment ago. Nothing was saved. What you typed is still here' + (ch.length ? '; please look at the marked fields' : '') + ', then press Save again.';
      });
    });
    ok.type = 'submit'; form.addEventListener('submit', function (ev) { ev.preventDefault(); });
    return add(form, el('h3', null, x ? 'Edit' : 'Add to stock: ' + KIND[k][0]), g, list, add(el('div', 'acts'), ok, lnk('Cancel', function () { if (busy) return; if (x) form.remove(); else closeForm(); })), say);
  }
  function closeForm() { clear($('form')); $('form').hidden = true; }

  /* ---------- Excel (stock-excel.js) ---------- */
  function download() {
    var a = el('a'); a.href = URL.createObjectURL(window.StockExcel.build(D.items, D.may, D.today)); a.download = 'Sen Labels - Stock List - ' + D.today + '.xlsx';
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
  }
  function upload(file) {
    if (busy || !file) return;
    msg('Reading ' + file.name + '…'); closeForm(); open = ''; draw();
    var w = A.writes();
    Promise.all([file.arrayBuffer().then(window.StockExcel.read), A.get('stk_list', {})]).then(function (r) {   // compared with the newest list, not with the one on the screen
      if (!r[1] || r[1].ok !== true) throw new Error(A.message(r[1]));
      if (A.writes() !== w || busy) throw new Error('Something was saved meanwhile. Please choose the file again.');
      take(r[1]); msg(''); var b = clear($('form')); b.hidden = false; b.appendChild(preview(file.name, r[0])); b.scrollIntoView({ block: 'start' });
    }).catch(function (e) { if (!/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) msg((e && e.message) || 'This file could not be read.'); });
  }
  function preview(name, tables) {
    var box = el('div', 'xl'), list = el('div'), say = el('div', 'st'), body = { file: name, requestId: newId() }, on = { add: true, set: true, same: true, still: false, gone: false }, R, go = btn('go', 'Save', send), K = window.StockExcel.NAMES;
    var tb = el('div'); tables.forEach(function (t) {
      var s = el('select'); Object.keys(K).forEach(function (k) { s.appendChild(opt(k, K[k])); }); s.appendChild(opt('', 'Leave out')); s.value = t.kind; s.setAttribute('aria-label', 'What is in ' + t.title);
      var row = add(el('div', 'tb' + (t.sure ? '' : ' q')), el('b', null, t.title), el('span', 'sub', t.rows.length + (t.rows.length === 1 ? ' line' : ' lines')), s, t.sure ? null : el('span', 'no', 'Please check what this is.'));
      s.addEventListener('change', function () { t.kind = s.value; row.className = 'tb'; calc(); }); tb.appendChild(row);
    });
    function part(key, l, title, lines) {
      if (!l.length) return;
      var c = input('checkbox', '', title), ul = el('ul'); c.checked = on[key]; c.addEventListener('change', function () { on[key] = c.checked; count(); });
      l.slice(0, 400).forEach(function (x) { ul.appendChild(el('li', null, lines(x))); });
      add(list, add(el('label', 'ck'), c, el('span', null, title)), add(el('details'), el('summary', null, 'Show'), ul));
    }
    function calc() {
      R = window.StockExcel.compare(tables, D.items); clear(list);
      var n = function (i, one, many) { return i + ' ' + (i === 1 ? one : many); };
      part('add', R.add, n(R.add.length, 'new line', 'new lines') + ': add to the stock list', function (x) { return K[x.kind] + ': ' + [x.row.code, x.row.name].filter(Boolean).join(' · ') + (x.kind === 'machine' ? (x.qty ? '' : ' (gone)') : ' · ' + num(x.qty) + ' ' + x.body.unit); });
      part('set', R.set, n(R.set.length, 'line is', 'lines are') + ' different: take what the Excel says', function (x) { return [x.item.code, x.item.name].filter(Boolean).join(' · ') + ' — ' + x.text.join('; '); });
      part('same', R.same, n(R.same.length, 'line is', 'lines are') + ' the same: mark as checked', function (x) { return [x.item.code, x.item.name].filter(Boolean).join(' · '); });
      part('still', R.still, n(R.still.length, 'machine is', 'machines are') + ' gone in the CRM but still in this Excel: put back in stock', function (x) { return [x.item.code, x.item.name].filter(Boolean).join(' · '); });
      part('gone', R.gone, n(R.gone.length, 'line is', 'lines are') + ' in the CRM but not in this Excel: mark as gone', function (x) { return [x.item.code, x.item.name].filter(Boolean).join(' · ') + (x.item.kind === 'machine' ? '' : ' · ' + num(x.item.qty) + ' ' + x.item.unit); });
      var bad = R.bad.concat(R.twice.map(function (t) { return t + ' is in the Excel twice: only the first one is used'; }));
      if (bad.length) { var ul = el('ul'); bad.slice(0, 400).forEach(function (t) { ul.appendChild(el('li', null, t)); }); var d = add(el('details'), el('summary', 'no', n(bad.length, 'line cannot', 'lines cannot') + ' be used'), ul); d.open = bad.length <= 5; list.appendChild(d); }
      if (!R.add.length && !R.set.length && !R.same.length && !R.gone.length && !R.still.length && !bad.length) list.appendChild(el('p', 'empty', 'Nothing to take from this file.'));
      count();
    }
    function rows() {
      var l = [], at = {}; ['add', 'set', 'same', 'gone'].forEach(function (k) { if (on[k]) R[k].forEach(function (x) { l.push(x.body); if (x.item) at[x.item.id] = l.length - 1; }); });
      if (on.still) R.still.forEach(function (x) { var i = at[x.item.id]; if (i === undefined) l.push(x.body); else { var b = JSON.parse(JSON.stringify(l[i])); b.qty = 1; l[i] = b; } });   // one line, one change
      return l;
    }
    function count() { var n = rows().length; go.textContent = 'Save ' + n + (n === 1 ? ' line' : ' lines'); go.disabled = !n; }
    function send() {
      if (busy) return; body.rows = rows(); var now = JSON.stringify(body.rows); if (body._sent && body._sent !== now) body.requestId = newId(); Object.defineProperty(body, '_sent', { value: now, writable: true, configurable: true, enumerable: false });
      busy++; say.className = 'st'; say.textContent = 'Saving. This can take half a minute…'; go.disabled = true;
      A.post('stk_excel', body).then(function (r) {
        busy--; go.disabled = false;
        if (r && r.ok === true) { D.items = r.items; D.last = r.last || null; closeForm(); filters(); draw(); done(r); return; }
        var code = (r && r.code) || ''; if (code !== 'SERVER' && code !== 'BUSY') body.requestId = newId();
        say.className = 'st bad'; say.textContent = A.message(r);
      }, function (e) { busy--; go.disabled = false; if (/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) return; say.className = 'st bad'; say.textContent = 'Not sure if it was saved (no clear answer). Please press Save again: nothing is saved twice.'; });
    }
    calc();
    return add(box, el('h3', null, name), el('p', 'sub', 'Nothing is saved yet. Please look at what will change.'), tb, list, add(el('div', 'acts'), go, lnk('Cancel', function () { if (!busy) closeForm(); })), say);
  }
  function done(r) {
    var c = r.count || {};
    msg(r.again ? 'Saved.' : 'Saved: ' + [[c.add, 'new'], [c.set, 'changed'], [c.check, 'checked'], [c.gone, 'gone']].filter(function (x) { return x[0]; }).map(function (x) { return x[0] + ' ' + x[1]; }).join(', ') + '.', true);
  }
  function lastUpload() {   // stays on the page for two weeks: the whole upload can be taken back
    var m = clear($('last')), l = D.last; m.hidden = !l; if (!l) return; var b = { upload: l.upload, requestId: newId() };
    add(m, txt('Last Excel: ' + l.file + ', ' + when(l.at) + ', ' + l.by + '.'));
    var u = lnk('Undo the whole upload', function () {
      if (busy) return; if (!window.confirm('Take back everything "' + l.file + '" changed (' + l.lines + ' lines)? What was changed again since then stays.')) return; busy++; u.disabled = true; u.textContent = 'Undoing…';
      A.post('stk_excelUndo', b).then(function (x) {
        busy--; if (x && x.ok === true) { D.items = x.items; D.last = x.last || null; filters(); draw(); msg(x.again ? 'Undone.' : x.undone + ' lines are as before the upload.' + (x.kept ? ' ' + x.kept + ' were changed again since and stay as they are.' : ''), true); return; }
        msg(A.message(x)); load();
      }, function () { busy--; u.disabled = false; u.textContent = 'Not sure if it worked. Press again'; });
    }); m.appendChild(u);
  }

  /* ---------- start ---------- */
  function typing() { return !!busy || !$('form').hidden || !!document.querySelector('.mv'); }
  function take(r) {
    if (!Array.isArray(r.items)) { msg('The list could not be read. Please reload the page.'); return; }
    D.items = r.items.slice(); D.may = r.may === true; D.today = r.today || S.today(); D.last = r.last || null; D.ok = true; $('add').hidden = $('xl-in').hidden = !D.may; $('xl-out').hidden = false; $('main').hidden = false; filters(); draw();
  }
  function load() {   // the last list this tab saw, then the newest one; never drawn over somebody who is typing, and an answer from before a saving is not used
    var w = A.writes();
    S.read('stk_list', 0, function put(r) {
      if (A.writes() !== w) { setTimeout(function again() { if (typing()) setTimeout(again, 1000); else load(); }, 1500); return; }
      if (D.ok && typing()) { setTimeout(function () { put(r); }, 1000); return; }
      take(r);
    }, function (text, refused) {
      if (refused) { blocked('Not available for your account.'); return; }
      if (D.ok) { msg('Could not load the newest list: ' + text); return; }
      clear($('box')).appendChild(add(el('div', 'empty'), el('span', null, 'Could not load the stock list: ' + text + ' '), lnk('Try again', function () { clear($('box')).appendChild(el('div', 'empty', 'Loading…')); load(); })));
    });
  }
  function blocked(text) { var b = clear($('blocked')); $('main').hidden = true; b.hidden = false; add(b, el('h2', null, 'Stock'), el('p', 'empty', text), S.link('btn', 'Home', 'home.html')); }

  if (!A.hasSession()) { A.require(''); return; }
  var tq = 0, h = /^#(machine|ink|part)$/.exec(window.location.hash); if (h) kind = h[1];
  $('q').addEventListener('input', function () { clearTimeout(tq); tq = setTimeout(function () { shown = 60; draw(); }, 120); });
  ['f-gr', 'f-st'].forEach(function (i) { $(i).addEventListener('change', function () { shown = 60; draw(); }); });
  $('add').addEventListener('click', function () { if (busy) return; msg(''); var b = clear($('form')); b.hidden = false; b.appendChild(details(null)); b.querySelector('input').focus(); });
  $('xl-out').addEventListener('click', function () { if (!busy) download(); });
  $('xl-in').addEventListener('click', function () { if (!busy) $('file').click(); });
  $('file').addEventListener('change', function () { var f = this.files[0]; this.value = ''; upload(f); });
  window.addEventListener('beforeunload', function (e) { if (busy) e.preventDefault(); });
  clear($('box')).appendChild(el('div', 'empty', 'Loading…')); $('main').hidden = false; filters(); kinds();
  A.require('').catch(function () {}); load();
})();
