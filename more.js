/* Sen more.js v1.2 (2027-01-01: Stock) v1.1 (2026-12-29: Money received; "Signed / Lost" became the Contracts page in the menu) v1.0 (2026-12-24) - more.html: everything that is not on the first screen. Only what the account may open. */
(function () {
  'use strict';
  var S = window.Sen, A = window.Auth, main = document.getElementById('main');
  if (!A.hasSession()) { A.require(''); return; }
  function draw() {
    var u = A.user() || {}, p = A.knownPages(), crm = p.indexOf('crm') >= 0, admin = u.role === 'admin', c = S.el('div', 'p-c');
    function may(x) { return p.indexOf(x) >= 0; }
    function line(on, title, meta, href) { if (on) c.appendChild(S.row(title, meta, '›', href)); }
    line(crm && u.role !== 'agent', 'Stock', 'Machines, ink and spare parts', 'stock.html');
    line(crm, 'Target ' + S.today().slice(0, 4), 'New machines sold this year', 'crm-c.html#target');
    if (crm) {
      var d = S.el('details'), s = S.el('summary', 'p-row'), r = S.row('Charts', 'Pipeline, funnel, by month', '›'); while (r.firstChild) s.appendChild(r.firstChild);
      S.add(d, s, S.row('Dashboard', 'By month, country and customer', '›', 'crm-c.html#dashboard'), S.row('Funnel', 'From quote to signed', '›', 'crm-c.html#funnel'),
        may('today') ? S.row('My numbers', 'My pipeline, quotes this month', '›', 'today.html#numbers') : null, S.row('Day overview', 'The old Today page of the CRM', '›', 'crm-c.html#snapshot'));
      c.appendChild(d);
    }
    line(may('invoices') && u.canRecordPayments === true, 'Money received', 'What came in, and what it was for', 'money.html');
    line(crm, 'All enquiries', 'Every channel, answered or not', 'crm-c.html#inquiries');
    line(may('quickInquiry'), 'Add an enquiry', 'Short form for the phone', 'quick-inquiry.html');
    line(crm && admin, 'Agents and staff', 'Who looks after which customer', 'crm-c.html#reps');
    line(may('users'), 'Users', 'Accounts and permissions', 'users.html');
    line(crm && admin, 'Settings', 'Connection and exchange rates', 'crm-c.html#settings');
    S.clear(main); S.add(main, S.add(S.el('section', 'p-one'), S.el('h1', null, 'More'), S.el('div', 'p-gap'), c,
      S.add(S.el('div', 'p-acts'), S.el('span', 'p-m w p-who', 'Signed in as ' + [u.name, u.email].filter(Boolean).join(' · ')), S.button('p-b', 'Sign out', function () { this.disabled = true; A.logout(); }))));
  }
  if (A.knownPages().length) draw();
  A.require('').then(draw, function (e) { if (!A.knownPages().length && !/^(AUTH_|BAD_TOKEN$)/.test((e && e.code) || '')) S.clear(main).appendChild(S.el('div', 'p-note p-bad', (e && e.message) || 'Please reload the page.')); });
})();
