/* Sen auth-page.js v1.1 (2026-12-23: old-key devices also see the Invoices link) - package F3 of the account login (plan 12, sections 3, 4, 5.7).
 * Loaded right after auth.js by crm.html / crm-c.html, index.html / generator.html, today.html and quick-inquiry.html:
 *   <script src="auth.js"></script><script src="auth-page.js" data-page="crm"></script>
 * 1. Decides how this page reaches the backend:
 *      "session" - a signed-in account (sen_sid). Every fetch to the backend is sent through Auth.get / Auth.post:
 *                  the fixed backend URL, ?ses=..., never a token.
 *      "legacy"  - no session, but this device still holds the old access key (sen_api_token) and LEGACY_TOKEN_OK is true.
 *                  The page works exactly as before (the page itself adds the key).
 *      otherwise - the visitor is sent to login.html.
 * 2. Marks <html> with the role: sen-session / sen-legacy, sen-role-<role>, and sen-ro for every signed-in role that is
 *    not admin or agent (sales). Each page's CSS hides what an sen-ro account does not use. Hiding only keeps the screen
 *    tidy; the backend decides what is allowed (plan 12, section 3).
 * 3. sen-ro accounts: the actions the backend refuses for sales are answered here with FORBIDDEN, without a request.
 * 4. A page the account may not open (Auth.require -> FORBIDDEN) is covered with "Not available for your account."
 * Every text it puts on screen is set with textContent. No secrets live in this file. */
(function (global) {
  'use strict';

  // Coexistence 24-30 Dec 2026 (plan 12, section 4): a device without a session may keep using the old access key it
  // already holds. On 30 Dec set this to false: the old key is then never read again and every page needs a sign-in.
  var LEGACY_TOKEN_OK = true;

  var A = global.Auth;
  var K_OLD = 'sen_api_token';
  var NOT_AVAILABLE = 'Not available for your account.';
  // Plan 12 section 3, "销售": the actions a sales account is refused (GET and POST). The pages hide their buttons as well.
  var DENY_RO = {};
  ['crm_getInvoices', 'crm_nextInvoiceNo', 'shareAllImages', 'sheetStats', 'mergeContractData', 'crm_setup', 'crm_teamWeekly',
   'crm_teamLog', 'crm_teamKeys', 'crm_catalogueLog', 'crm_tokenUsage',
   'saveMachine', 'setFloorPrices', 'deleteImage', 'importStates', 'crm_deleteFollowup', 'crm_setContractStatus', 'crm_closeDeal',
   'crm_setSigned', 'crm_setContractRep', 'crm_setContractSalesRep', 'crm_setCustomerRep', 'crm_deleteCustomer', 'crm_setContractDate',
   'crm_addRep', 'crm_updateRep', 'crm_addInvoice', 'crm_updateInvoice', 'crm_importInvoices'
  ].forEach(function (a) { DENY_RO[a] = true; });

  var script = global.document.currentScript;
  var PAGE = (script && script.getAttribute('data-page')) || '';
  var root = global.document.documentElement;

  function oldToken() {
    if (!LEGACY_TOKEN_OK) return '';
    try { return global.localStorage.getItem(K_OLD) || ''; } catch (e) { return ''; }
  }
  function forgetOldToken() { try { global.localStorage.removeItem(K_OLD); } catch (e) {} }

  var hasSession = !!(A && A.hasSession());
  var mode = hasSession ? 'session' : (oldToken() ? 'legacy' : 'none');
  var role = '';
  var pages = [];

  function isRo(r) { return mode === 'session' && r !== 'admin' && r !== 'agent'; }

  function mark(r) {
    role = r || '';
    var c = root.className.replace(/\bsen-(?:session|legacy|ro|role-[a-z]+)\b/g, ' ').replace(/\s+/g, ' ').trim();
    var add = [mode === 'session' ? 'sen-session' : (mode === 'legacy' ? 'sen-legacy' : '')];
    if (mode === 'session') { add.push('sen-role-' + (/^[a-z]+$/.test(role) ? role : 'unknown')); if (isRo(role)) add.push('sen-ro'); }
    root.className = (c + ' ' + add.join(' ')).trim();
  }

  /* ---------- backend requests ---------- */
  function backendUrl(u) {
    try {
      var x = new URL(String(u), global.location.href);
      if (x.protocol === 'https:' && x.hostname === 'script.google.com' && !x.username && !x.password &&
          (x.pathname.indexOf('/macros/') === 0 || x.pathname.indexOf('/a/macros/') === 0)) return x;
    } catch (e) {}
    return null;
  }

  function jsonResponse(obj) {
    return new Response(JSON.stringify(obj), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }

  function dropBodyToken(init) {
    if (!init || typeof init.body !== 'string') return init;
    try {
      var o = JSON.parse(init.body);
      if (o && typeof o === 'object' && (Object.prototype.hasOwnProperty.call(o, 'token') || Object.prototype.hasOwnProperty.call(o, 'sid'))) {
        delete o.token; delete o.sid;
        return Object.assign({}, init, { body: JSON.stringify(o) });
      }
    } catch (e) {}
    return init;
  }

  function withSignal(p, signal) {
    if (!signal) return p;
    return new Promise(function (resolve, reject) {
      var abortErr = function () { try { return new DOMException('The operation was aborted.', 'AbortError'); } catch (e) { var x = new Error('Aborted'); x.name = 'AbortError'; return x; } };
      if (signal.aborted) { reject(abortErr()); return; }
      signal.addEventListener('abort', function () { reject(abortErr()); });
      p.then(resolve, reject);
    });
  }

  var realFetch = global.fetch.bind(global);
  global.fetch = function (input, init) {
    if (mode !== 'session') return realFetch(input, init);
    var url = (typeof input === 'string') ? input : ((input && input.url) || '');
    var x = backendUrl(url);
    if (!x) return realFetch(input, init);
    if (x.searchParams.has('ses')) {
      // auth.js's own request (it always puts ses in the URL). A page-level wrapper may have added the old key: drop it.
      x.searchParams.delete('token');
      return realFetch(x.toString(), dropBodyToken(init));
    }
    // A page request: send it through auth.js (fixed backend URL, ?ses=..., error codes handled there).
    var method = String((init && init.method) || 'GET').toUpperCase();
    var data = {}, action;
    x.searchParams.forEach(function (v, k) { if (k !== 'token' && k !== 'sid' && k !== 'ses') data[k] = v; });
    if (method === 'GET') {
      action = data.action; delete data.action;
    } else {
      var o = null;
      try { o = JSON.parse(init && typeof init.body === 'string' ? init.body : ''); } catch (e) { o = null; }
      if (!o || typeof o !== 'object' || Array.isArray(o)) return Promise.reject(new TypeError('Backend request body is not JSON'));
      delete o.token; delete o.sid;
      Object.keys(o).forEach(function (k) { data[k] = o[k]; });
      action = data.action; delete data.action;
    }
    if (isRo(role) && action && DENY_RO[action]) {
      return Promise.resolve(jsonResponse({ ok: false, code: 'FORBIDDEN', error: NOT_AVAILABLE }));
    }
    var p = (method === 'GET' ? A.get(action, data) : A.post(action, data)).then(jsonResponse, function (e) {
      if (e && (e.code === 'NETWORK' || e.code === 'BAD_RESPONSE')) throw new TypeError(e.message || 'Failed to fetch');
      return jsonResponse({ ok: false, code: (e && e.code) || 'SERVER', error: (e && e.message) || 'Something went wrong.' });
    });
    return withSignal(p, init && init.signal);
  };

  /* ---------- screen helpers ---------- */
  function whenDom(fn) {
    if (global.document.readyState === 'loading') global.document.addEventListener('DOMContentLoaded', fn);
    else fn();
  }

  function showNav() {
    whenDom(function () {
      var els = global.document.querySelectorAll('[data-sen-nav]');
      for (var i = 0; i < els.length; i++) {
        var nav = els[i].getAttribute('data-sen-nav');
        // An old-key device also sees Deals and Invoices: the links lead to sign-in.
        var on = mode === 'session' ? pages.indexOf(nav) >= 0 : (mode === 'legacy' && (nav === 'deals' || nav === 'invoices'));
        els[i].style.display = on ? '' : 'none';
      }
    });
  }

  function el(tag, attrs, text) {
    var e = global.document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    return e;
  }

  function signOut() {
    if (mode === 'session') return A.logout();
    global.location.replace('login.html');
  }

  function roleLabel(r) { return r === 'admin' ? 'Admin' : r === 'sales' ? 'Sales' : r === 'agent' ? 'Agent' : (r || 'Unknown'); }

  // The account block shown in a page's Settings / Account dialog.
  function accountBox() {
    var box = el('div', { 'class': 'sen-account', style: 'border:1px solid #e4e4e0;border-radius:12px;padding:12px 14px;margin-bottom:12px;font-size:13px;line-height:1.5' });
    var btnStyle = 'margin-top:8px;margin-right:6px;padding:7px 12px;border:1px solid #d3d3ce;border-radius:9px;background:#fff;color:#111214;font-size:12px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block';
    if (mode === 'session') {
      var u = (A && A.user()) || {};
      box.appendChild(el('div', { style: 'font-weight:700' }, 'Signed in'));
      box.appendChild(el('div', null, (u.name ? u.name + ' · ' : '') + (u.email || '') + ' · ' + roleLabel(u.role || role)));
      var b = el('button', { type: 'button', style: btnStyle }, 'Sign out');
      b.addEventListener('click', function () { signOut(); });
      box.appendChild(b);
    } else if (mode === 'legacy') {
      box.appendChild(el('div', { style: 'font-weight:700' }, 'Old access key'));
      box.appendChild(el('div', null, 'This device still uses the old access key. It stops working on 30 Dec 2026 - sign in with your account instead.'));
      var a = el('a', { href: 'login.html?next=' + encodeURIComponent(currentRelative()), style: btnStyle }, 'Sign in with your account');
      box.appendChild(a);
      var f = el('button', { type: 'button', style: btnStyle }, 'Forget the old key on this device');
      f.addEventListener('click', function () {
        if (!global.confirm('Remove the old access key from this browser?\n\nYou will then need to sign in with your account.')) return;
        forgetOldToken(); global.location.reload();
      });
      box.appendChild(f);
    }
    return box;
  }

  function currentRelative() {
    var p = global.location.pathname;
    return (p.substring(p.lastIndexOf('/') + 1) || 'index.html') + global.location.search + (/^#[a-z]+$/.test(global.location.hash) ? global.location.hash : '');
  }

  // Covers a page the account may not open.
  function block(msg) {
    whenDom(function () {
      if (global.document.getElementById('sen-block')) return;
      var ov = el('div', { id: 'sen-block', role: 'alert', style: 'position:fixed;inset:0;z-index:2147483000;background:#f6f6f4;display:flex;align-items:center;justify-content:center;padding:16px;font-family:Geist,"Segoe UI",Arial,sans-serif;color:#111214' });
      var card = el('div', { style: 'background:#fff;border:1px solid #e4e4e0;border-radius:18px;padding:26px;max-width:420px;width:100%;text-align:center' });
      card.appendChild(el('div', { style: 'font-size:18px;font-weight:600;margin-bottom:8px' }, msg));
      var row = el('div', { style: 'display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin-top:14px' });
      var bs = 'padding:8px 14px;border:1px solid #111214;border-radius:10px;background:#111214;color:#ffffff;font-weight:600;font-size:13px;text-decoration:none;cursor:pointer';
      if (mode === 'session') {
        var home = A.homeFor(A.user(), pages);
        if (home && home !== currentRelative()) row.appendChild(el('a', { href: home, style: bs }, 'Go to my start page'));
        var so = el('button', { type: 'button', style: bs.replace('background:#111214;color:#ffffff', 'background:#fff;color:#111214') }, 'Sign out');
        so.addEventListener('click', function () { signOut(); });
        row.appendChild(so);
      }
      card.appendChild(row);
      ov.appendChild(card);
      global.document.body.appendChild(ov);
    });
  }

  /* ---------- start ---------- */
  var readyResolve;
  var ready = new Promise(function (r) { readyResolve = r; });

  function start() {
    if (global.__senRedirect) return;   // crm.html / index.html are forwarding to crm-c.html / generator.html
    if (!A) { block('The sign-in module could not be loaded. Please reload the page.'); return; }
    if (mode === 'none') { A.require(PAGE); return; }   // sends the visitor to login.html
    if (mode === 'legacy') { mark(''); showNav(); readyResolve({ mode: 'legacy', role: '', pages: [] }); return; }
    var u = A.user();
    mark(u && u.role);
    if (!u || u.role !== 'admin') forgetOldToken();   // plan 12 section 4: a non-admin device keeps no old key
    showNav();
    A.require(PAGE).then(function (user) {
      pages = A.pages();
      mark(user.role);
      if (user.role !== 'admin') forgetOldToken();
      showNav();
      readyResolve({ mode: 'session', role: user.role, pages: pages.slice(), user: user });
    }, function (e) {
      pages = A.pages();
      if (e && e.code === 'FORBIDDEN') { block(NOT_AVAILABLE); return; }
      // AUTH_* codes: auth.js is already on its way to login.html. Network trouble: keep the stored role; the page shows its own errors.
    });
  }

  global.SenPage = Object.freeze({
    version: '1.0',
    page: PAGE,
    backendUrl: A ? A.config.backendUrl : '',
    ready: ready,
    mode: function () { return mode; },
    role: function () { return role; },
    pages: function () { return pages.slice(); },
    restricted: function () { return isRo(role); },
    legacyToken: function () { return mode === 'legacy' ? oldToken() : ''; },
    accountBox: accountBox,
    signOut: signOut
  });

  start();
})(window);
