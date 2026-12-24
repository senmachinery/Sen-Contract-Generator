// node tests/phones_test.js : the WhatsApp and Call numbers of the customer page (invented numbers)
const fs = require('fs'), path = require('path'), s = fs.readFileSync(path.join(__dirname, '..', 'find.js'), 'utf8');
const cut = (a, b) => s.slice(s.indexOf(a), s.indexOf(b)), reach = new Function(cut('  var COUNTRY =', '  function country(g)') + cut('  function phones(', '  /* ---------- on screen') + 'return reach;')();
let bad = 0;
[['03-3885 0000', 'Mr. A ( +60 12-555 0135 )', 'Malaysia', '60125550135', '+60125550135'], ['', 'Mr B. C. LEE +8210 5550-2057 )', 'Korea', '821055502057', '+821055502057'],
 ['+62 (021) 555 1266', 'MR. SENO', 'Indonesia', '', '+62215551266'], ['', 'MR. T (+62 878 5550 7850)', 'Indonesia', '6287855507850', '+6287855507850'],
 ['+63 8555 91 17 / 8555 02 06', 'Mr. J ( +63 09175550073)', 'Philippines', '639175550073', '+639175550073'], ['', 'Ms D 016-555 9034,   E    016-555 9053', 'Malaysia', '60165559034', '+60165559034'],
 ['0812-555-0101', '', 'Indonesia', '628125550101', '+628125550101'], ['0812 5550 101', '', '', '', '08125550101'], ['', 'Mr. No Phone', 'Malaysia', '', ''], ['+012-555 7788', '', 'Malaysia', '60125557788', '+60125557788'], ['+45 25 55 13 33', '', '', '4525551333', '+4525551333'], ['010-555 8909', '', 'Malaysia', '60105558909', '+60105558909']]
.forEach(([tel, attn, land, wa, call]) => { const r = reach({ tel, attn }, land); if (r.wa !== wa || r.call !== call) { bad++; console.log('FAIL', tel, attn, land, r); } });
console.log(bad ? bad + ' failed' : 'phones_test: 12 passed, 0 failed'); process.exit(bad ? 1 : 0);
