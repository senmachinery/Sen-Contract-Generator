/* Sen invoice-export.js v1.1 (2027-01-01: sheets, any plain table, for the stock list) v1.0 (2026-12-28) - writes the monthly sales record listing (.xlsx) in the browser for invoices.html, laid out like the office's own file:
 *   InvoiceExport.build([{ ym: '2027-01', invoices: [...] }]) -> Blob      one sheet per month; parts, (cash sale), refurbished, new machines, each with a total
 * invoice-import.js reads it back unchanged. No library: an .xlsx is a zip of XML files, stored without compression.
 * Dates are real Excel dates, shown as 02.01.2027. Every text goes in as a text cell (inline string, "quote prefix"), so a name that begins with = + - @ is never a formula; the only formulas are our own SUMs. */
(function (global) {
  'use strict';
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var PARTS = [[/^S\d/, ''], [/^CS-/, ' CASH SALE', true], [/^IN\/R\//, ' *Used/ Rfb machine'], [/^IN\/N\//, ' *New machine']];   // prefix, words of the title, only when there is one
  var CUR = ['MYR', 'USD', 'SGD'], COL = 'ABCDEFG';

  function xml(s) { return String(s == null ? '' : s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function order(no) { var m = /(\d{2})-(\d+)([A-Z]?)$/.exec(no) || [0, 0, (/(\d+)$/.exec(no) || [0, 0])[1], '']; return Number(m[1]) * 1e8 + Number(m[2]) * 10 + (m[3] ? 1 : 0); }
  function round(n) { return Math.round(n * 100) / 100; }

  function sheet(ym, list) {
    var rows = [], heights = {}, y = ym.slice(0, 4), mon = MON[Number(ym.slice(5, 7)) - 1];
    function put(cells, height) { rows.push(cells); if (height) heights[rows.length] = height; return rows.length; }
    function t(s, style) { return { t: s, s: style }; }
    put([t('SEN LABELS MACHINERY SDN BHD', 1)], 19.5);
    PARTS.forEach(function (p) {
      var inv = list.filter(function (i) { return p[0].test(i.invoiceNo); }).sort(function (a, b) { return order(a.invoiceNo) - order(b.invoiceNo); }), a = inv.length && inv[0].invoiceNo, z = inv.length && inv[inv.length - 1].invoiceNo;
      if (p[2] && !inv.length) return;
      if (rows.length > 1) { put([]); put([]); }
      put([t('Sales Record - ' + mon + "'" + y + ' (Inv: ' + (a ? a + (z !== a ? ' ~ ' + (/^S/.test(z) ? z : z.replace(/^.*-/, '')) : '') : '-') + ')' + p[1], 2)], 15.75);
      if (rows.length === 2) put([], 8.25);
      put(['Date', 'Invoice', 'Amount (MYR)', 'Amount (USD)', 'Amount (SGD)', 'Customer', 'Sales Contract'].map(function (h, n) { return t(h, n > 1 && n < 5 ? 8 + n : 3); }), 15.75);
      var from = rows.length + 1, sum = [0, 0, 0];
      inv.forEach(function (i) {
        var k = CUR.indexOf(i.currency); sum[k] += i.amount;
        put([/^\d{4}-\d{2}-\d{2}$/.test(i.date) ? { n: Date.parse(i.date) / 86400000 + 25569, s: 13 } : t(i.date, 4), t(i.invoiceNo, 4)].concat(CUR.map(function (c, n) { return n === k ? { n: round(i.amount), s: 5 } : { s: 5 }; }), [t(i.customer, 6), t(i.ref || (i.contracts || []).join(' & '), 6)]), 16.5);
      });
      if (!inv.length) put([{ s: 4 }, { s: 4 }, { s: 5 }, { s: 5 }, { s: 5 }, { s: 6 }, { s: 6 }], 16.5);
      var to = rows.length;
      put([null, null].concat(CUR.map(function (c, n) { return { f: 'SUM(' + COL[n + 2] + from + ':' + COL[n + 2] + to + ')', n: round(sum[n]), s: 7 + n }; })), 15.75);
    });
    var body = rows.map(function (r, i) {
      var n = i + 1;
      return '<row r="' + n + '"' + (heights[n] ? ' ht="' + heights[n] + '" customHeight="1"' : '') + '>' + r.map(function (c, k) {
        if (!c) return '';
        var at = ' r="' + COL[k] + n + '" s="' + c.s + '"';
        return c.t !== undefined && c.t !== '' ? '<c' + at + ' t="inlineStr"><is><t xml:space="preserve">' + xml(c.t) + '</t></is></c>' : c.n !== undefined ? '<c' + at + '>' + (c.f ? '<f>' + c.f + '</f>' : '') + '<v>' + c.n + '</v></c>' : '<c' + at + '/>';
      }).join('') + '</row>';
    }).join('');
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/>' +
      '<cols><col min="1" max="1" width="11.3" customWidth="1"/><col min="2" max="2" width="13.2" customWidth="1"/><col min="3" max="5" width="16.2" customWidth="1"/><col min="6" max="6" width="38" customWidth="1"/><col min="7" max="7" width="40" customWidth="1"/></cols>' +
      '<sheetData>' + body + '</sheetData><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="portrait" fitToHeight="0"/></worksheet>';
  }

  var EDGE = '<left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/><diagonal/>', XF = ' numFmtId="0" fontId="F" fillId="L" borderId="B" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"';
  function xf(font, border, align, fmt, text, fill) { return '<xf' + XF.replace('"F"', '"' + font + '"').replace('"B"', '"' + border + '"').replace('"L"', '"' + (fill || 0) + '"').replace('numFmtId="0"', 'numFmtId="' + (fmt || 0) + '" applyNumberFormat="1"') + (text ? ' quotePrefix="1"' : '') + '><alignment' + (align ? ' horizontal="' + align + '"' : '') + ' vertical="center"/></xf>'; }
  function money(id, c) { return '<numFmt numFmtId="' + id + '" formatCode="_(&quot;' + c + '&quot;* #,##0.00_);_(&quot;' + c + '&quot;* \\(#,##0.00\\);_(&quot;' + c + '&quot;* &quot;-&quot;??_);_(@_)"/>'; }
  var STYLES = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="4"><numFmt numFmtId="167" formatCode="dd\\.mm\\.yyyy"/>' + money(164, 'RM') + money(165, 'USD') + money(166, 'SGD') + '</numFmts>' +
    '<fonts count="6">' + [['Calibri', 11], ['Times New Roman', 15], ['Cambria', 12], ['Calibri', 12, 1], ['Calibri', 10.5], ['Times New Roman', 10]].map(function (f) { return '<font>' + (f[2] ? '<b/>' : '') + '<sz val="' + f[1] + '"/><name val="' + f[0] + '"/></font>'; }).join('') + '</fonts>' +
    '<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' + ['DCE6F1', 'F2DCDB', 'EBF1DE'].map(function (c) { return '<fill><patternFill patternType="solid"><fgColor rgb="FF' + c + '"/></patternFill></fill>'; }).join('') + '</fills><borders count="3"><border><left/><right/><top/><bottom/><diagonal/></border><border>' + EDGE + '</border><border><left/><right/><top style="thin"/><bottom style="double"/><diagonal/></border></borders>' +
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="15">' + [xf(0, 0), xf(1, 0), xf(2, 0), xf(3, 1, 'center'), xf(4, 1, 'center', 0, 1), xf(4, 1, 'center', 4), xf(4, 1, 'left', 0, 1), xf(5, 2, 'center', 164, 0, 2), xf(5, 2, 'center', 165, 0, 3), xf(5, 2, 'center', 166, 0, 4), xf(3, 1, 'center', 0, 0, 2), xf(3, 1, 'center', 0, 0, 3), xf(3, 1, 'center', 0, 0, 4), xf(4, 1, 'center', 167), xf(4, 1, 'center')].join('') + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';

  /* ---------- zip, stored ---------- */
  var CRC = []; for (var i = 0; i < 256; i++) { var c = i; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; CRC.push(c >>> 0); }
  function crc(b) { var x = 0xFFFFFFFF; for (var n = 0; n < b.length; n++) x = CRC[(x ^ b[n]) & 255] ^ (x >>> 8); return (x ^ 0xFFFFFFFF) >>> 0; }
  function zip(files) {
    var out = [], dir = [], at = 0, enc = new TextEncoder(), size = 0;
    function head(sig, name, data, sum, offset) {   // local (30 bytes) or central (46 bytes) header
      var mid = offset === undefined, h = new DataView(new ArrayBuffer(mid ? 30 : 46)), p = mid ? 4 : 6; h.setUint32(0, sig, true);
      if (!mid) h.setUint16(4, 20, true);
      [20, 0x0800, 0, 0, 0x21].forEach(function (v, n) { h.setUint16(p + n * 2, v, true); });
      h.setUint32(p + 10, sum, true); h.setUint32(p + 14, data.length, true); h.setUint32(p + 18, data.length, true); h.setUint16(p + 22, name.length, true);
      if (!mid) h.setUint32(42, offset, true);
      return new Uint8Array(h.buffer);
    }
    files.forEach(function (f) {
      var name = enc.encode(f[0]), data = enc.encode(f[1]), sum = crc(data), h = head(0x04034b50, name, data, sum);
      dir.push(head(0x02014b50, name, data, sum, at), name); out.push(h, name, data); at += h.length + name.length + data.length;
    });
    dir.forEach(function (d) { size += d.length; });
    var e = new DataView(new ArrayBuffer(22)); e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
    return new Blob(out.concat(dir, [new Uint8Array(e.buffer)]), { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }

  function pack(tabs) {   // tabs: [{ name, xml }]
    var head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships', pk = 'http://schemas.openxmlformats.org/package/2006/';
    return zip([
      ['[Content_Types].xml', head + '<Types xmlns="' + pk + 'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + tabs.map(function (m, n) { return '<Override PartName="/xl/worksheets/sheet' + (n + 1) + '.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'; }).join('') + '</Types>'],
      ['_rels/.rels', head + '<Relationships xmlns="' + pk + 'relationships"><Relationship Id="rId1" Type="' + rel + '/officeDocument" Target="xl/workbook.xml"/></Relationships>'],
      ['xl/workbook.xml', head + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="' + rel + '"><sheets>' + tabs.map(function (m, n) { return '<sheet name="' + xml(m.name) + '" sheetId="' + (n + 1) + '" r:id="rId' + (n + 1) + '"/>'; }).join('') + '</sheets></workbook>'],
      ['xl/_rels/workbook.xml.rels', head + '<Relationships xmlns="' + pk + 'relationships">' + tabs.map(function (m, n) { return '<Relationship Id="rId' + (n + 1) + '" Type="' + rel + '/worksheet" Target="worksheets/sheet' + (n + 1) + '.xml"/>'; }).join('') + '<Relationship Id="rId' + (tabs.length + 1) + '" Type="' + rel + '/styles" Target="styles.xml"/></Relationships>'],
      ['xl/styles.xml', STYLES]].concat(tabs.map(function (m, n) { return ['xl/worksheets/sheet' + (n + 1) + '.xml', m.xml]; })));
  }
  function build(months) { return pack(months.map(function (m) { return { name: MON[Number(m.ym.slice(5, 7)) - 1] + "'" + m.ym.slice(2, 4), xml: sheet(m.ym, m.invoices) }; })); }

  // Any plain table (the stock list): [{ name, widths: [n], rows: [[{ t: text } or { n: number }, each with s: style]] }] -> Blob
  function at(k) { return k < 26 ? String.fromCharCode(65 + k) : 'A' + String.fromCharCode(39 + k); }
  function sheets(list) {
    return pack(list.map(function (l) {
      var body = l.rows.map(function (r, i) {
        return '<row r="' + (i + 1) + '">' + r.map(function (c, k) {
          var a = ' r="' + at(k) + (i + 1) + '" s="' + (c.s || 0) + '"';
          return c.t ? '<c' + a + ' t="inlineStr"><is><t xml:space="preserve">' + xml(c.t) + '</t></is></c>' : c.n !== undefined && c.n !== null ? '<c' + a + '><v>' + c.n + '</v></c>' : '<c' + a + '/>';
        }).join('') + '</row>';
      }).join('');
      return { name: l.name, xml: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView workbookViewId="0"><pane ySplit="4" topLeftCell="A5" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>' +
        l.widths.map(function (w, k) { return '<col min="' + (k + 1) + '" max="' + (k + 1) + '" width="' + w + '" customWidth="1"/>'; }).join('') + '</cols><sheetData>' + body + '</sheetData><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToHeight="0"/></worksheet>' };
    }));
  }
  global.InvoiceExport = Object.freeze({ version: '1.1', build: build, sheets: sheets, order: order });
})(window);
