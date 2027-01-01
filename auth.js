/* Sen auth.js v1.2 (2027-01-01: a page this account opened before starts at once, the sign-in check runs beside it; saving anything drops the lists kept in this tab) v1.1 (2026-12-24) - shared sign-in module for the account login (plan 12, section 5).
 * Every page that talks to the backend loads this file and calls:
 *   Auth.require(page)          -> Promise<user>; sends the visitor to login.html when there is no valid session
 *   Auth.get(action, params)    -> Promise<json>; adds sid to the URL, handles the AUTH_* / CONFLICT codes
 *   Auth.post(action, body)     -> Promise<json>; same, body sent as text/plain JSON (no sid in the body)
 *   Auth.user(), Auth.pages(), Auth.logout(), Auth.message(json)
 * Rules (plan 12 sections 5.1, 5.8, 7):
 *   - the backend URL is fixed here; pages never offer a field to change it
 *   - the session id travels only as the URL parameter "ses" ("sid" is reserved by Google: HTTP 400); a request never carries "token" as well
 *   - sen_sid / sen_sid_exp / sen_user: admin -> sessionStorage only; sales / agent -> localStorage when
 *     "Remember me" was ticked, otherwise sessionStorage
 *   - a successful non-admin sign-in deletes the old sen_api_token key on this device
 * No secrets live in this file. */
(function (global) {
  'use strict';

  var BACKEND_URL = 'https://script.google.com/macros/s/AKfycbyt52lxcgXNCySSfx5aiNzXyrMEcqul3QVKvMAUiEdTh6kevj6UO1V66WwXOq6s8lsdOQ/exec';
  // Placeholder until Max creates the OAuth client (plan 12, "Max 要做的事" 1). Replace the whole string.
  var GOOGLE_CLIENT_ID = '128804569853-gsff060dpfmhalsd3uttb02jv78er683.apps.googleusercontent.com';
  // 2026-12-23: the site moves to https://crm.senmachinery.com/ (GitHub Pages custom domain). Both addresses are fixed here and work.
  var OWN_HOST = global.location.hostname === 'crm.senmachinery.com';
  // The old address is forwarded to http:// by GitHub: go on to https:// before anything is asked or stored.
  if (OWN_HOST && global.location.protocol === 'http:') { global.location.replace('https://crm.senmachinery.com' + global.location.pathname + global.location.search + global.location.hash); return; }
  // Fixed Google redirect target (must match the OAuth client's authorised redirect URI exactly).
  var REDIRECT_URI = OWN_HOST ? 'https://crm.senmachinery.com/login.html' : 'https://senmachinery.github.io/Sen-Contract-Generator/login.html';
  // The only folder whose pages may be returned to after sign-in.
  var APP_DIR = OWN_HOST ? '/' : '/Sen-Contract-Generator/';
  // Where everybody lands after sign-in (2026-12-24): home.html shows what the account needs today.
  var HOME = 'home.html';

  var K_SID = 'sen_sid', K_EXP = 'sen_sid_exp', K_USER = 'sen_user', K_PAGES = 'sen_pages', K_AGAIN = 'sen_again', Q_PREFIX = 'sen_q_';   // sen_pages: what the account may open, for the menu; sen_q_*: lists kept by shell.js
  var K_OLD_TOKEN = 'sen_api_token', K_TEAM_HOME = 'sen_team_home', K_TEAM_KEY = 'sen_team_key', K_TEAM_URL = 'sen_team_url', K_LOGIN_PENDING = 'sen_login_pending';

  var MESSAGES = {
    AUTH_PENDING: 'Waiting for approval. Max has been notified.',
    AUTH_DISABLED: 'Your access has been turned off. Please contact Max.',
    FORBIDDEN: 'Not available for your account.',
    AUTH_REQUIRED: 'Please sign in.',
    AUTH_EXPIRED: 'Your session has ended. Please sign in again.',
    NETWORK: 'Cannot reach the server. Check your connection and try again.',
    BAD_RESPONSE: 'Unexpected reply from the server. Please try again.'
  };

  var state = { user: null, pages: [] }, writes = 0;   // writes: how many times this page sent something to be saved (a list asked for before that is not kept)

  /* ---------- storage (every access guarded: private mode / blocked storage) ---------- */
  function sGet(store, k) { try { return global[store].getItem(k); } catch (e) { return null; } }
  function sSet(store, k, v) { try { global[store].setItem(k, v); return true; } catch (e) { return false; } }
  function sDel(store, k) { try { global[store].removeItem(k); } catch (e) {} }
  function delBoth(k) { sDel('sessionStorage', k); sDel('localStorage', k); }

  function parseTime(v) {
    if (v === null || v === undefined || v === '') return NaN;
    if (typeof v === 'number') return v < 1e12 ? v * 1000 : v;
    if (/^\d+$/.test(String(v))) { var n = Number(v); return n < 1e12 ? n * 1000 : n; }
    return Date.parse(v);
  }

  // Lists kept in this tab (shell.js). all = signing out; otherwise after something was saved: a contract being typed (sen_q_ctr_draft) stays.
  function dropLists(all) {
    try { Object.keys(global.sessionStorage).forEach(function (k) { if (k.indexOf(Q_PREFIX) === 0 && (all || k !== 'sen_q_ctr_draft')) global.sessionStorage.removeItem(k); }); } catch (e) {}
  }

  function clearSession() {
    delBoth(K_SID); delBoth(K_EXP); delBoth(K_USER); delBoth(K_PAGES); delBoth(K_TEAM_HOME); delBoth(K_AGAIN);
    dropLists(true);
    state.user = null; state.pages = [];
  }

  function readSession() {
    var stores = ['sessionStorage', 'localStorage'];
    for (var i = 0; i < stores.length; i++) {
      var sid = sGet(stores[i], K_SID);
      if (!sid) continue;
      // The stored expiry is only a hint (the device clock may be wrong); the backend's AUTH_EXPIRED decides.
      var exp = parseTime(sGet(stores[i], K_EXP));
      var user = null;
      try { user = JSON.parse(sGet(stores[i], K_USER) || 'null'); } catch (e) { user = null; }
      // An admin session must never sit in localStorage (plan 12, section 7).
      if (stores[i] === 'localStorage' && user && user.role === 'admin') { clearSession(); return null; }
      return { sid: sid, exp: exp, user: user, store: stores[i] };
    }
    return null;
  }

  function saveSession(sid, exp, user, remember) {
    clearSession();
    var store = (user && user.role !== 'admin' && remember) ? 'localStorage' : 'sessionStorage';
    sSet(store, K_SID, String(sid));
    sSet(store, K_EXP, String(exp == null ? '' : exp));
    sSet(store, K_USER, JSON.stringify(user || null));
    if (!user || user.role !== 'admin') delBoth(K_OLD_TOKEN);
    state.user = user || null;
  }

  function keepPages() {   // the menu can be drawn at once on the next page; the backend still decides
    var s = readSession();
    if (s) sSet(s.store, K_PAGES, JSON.stringify(state.pages));
    try { global.document.dispatchEvent(new Event('sen-pages')); } catch (e) {}
  }
  function knownPages() {
    if (state.pages.length) return state.pages.slice();
    var s = readSession(), p = null;
    try { p = s && JSON.parse(sGet(s.store, K_PAGES) || 'null'); } catch (e) {}
    return Array.isArray(p) ? p : [];
  }

  /* ---------- navigation helpers ---------- */
  function currentRelative() {
    var p = global.location.pathname, name = p.substring(p.lastIndexOf('/') + 1) || 'index.html';
    return name + global.location.search + (/^#[a-z]+$/.test(global.location.hash) ? global.location.hash : '');   // the part of the CRM (#inquiries), never a customer name
  }

  // Only a page of this app (one .html file directly in APP_DIR, not login) is accepted as the place to return to.
  // The result is parsed a second time against our origin, so a path like '//evil.com' can never come out of here.
  function safeNext(next) {
    if (!next || typeof next !== 'string' || /[\\\u0000-\u001f]/.test(next)) return null;
    try {
      var origin = global.location.origin;
      var u = new URL(next, global.location.href);
      if (u.origin !== origin || (u.protocol !== 'https:' && u.protocol !== 'http:')) return null;
      var out = u.pathname + u.search + u.hash;
      var v = new URL(out, origin);
      if (v.origin !== origin || v.pathname.indexOf('//') === 0 || out.indexOf('//') === 0) return null;
      if (v.pathname.indexOf(APP_DIR) !== 0) return null;
      var file = v.pathname.substring(APP_DIR.length);
      if (!/^[A-Za-z0-9_-]+\.html$/.test(file) || /^login\.html$/i.test(file)) return null;
      return v.pathname + v.search + v.hash;
    } catch (e) { return null; }
  }

  function toLogin(reason) {
    var q = 'next=' + encodeURIComponent(currentRelative());
    if (reason) q += '&msg=' + encodeURIComponent(reason);
    global.location.replace('login.html?' + q);
  }

  /* ---------- requests ---------- */
  function AuthError(code, message, json) {
    var e = new Error(message || MESSAGES[code] || 'Something went wrong.');
    e.code = code; e.json = json || null;
    return e;
  }

  function buildUrl(params) {
    var parts = [];
    Object.keys(params).forEach(function (k) {
      var v = params[k];
      if (v === undefined || v === null) return;
      if (typeof v === 'object') v = JSON.stringify(v);
      parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(String(v)));
    });
    return BACKEND_URL + (parts.length ? '?' + parts.join('&') : '');
  }

  function hasToken(obj) { return !!obj && Object.prototype.hasOwnProperty.call(obj, 'token'); }

  // opts: { session: true|false, redirect: true|false, retried: bool }
  function request(method, action, data, opts) {
    opts = opts || {};
    data = data || {};
    if (hasToken(data)) return Promise.reject(AuthError('BAD_REQUEST', 'A request with a sign-in session cannot also carry a token.'));
    var useSession = opts.session !== false;
    var sess = useSession ? readSession() : null;
    if (useSession && !sess) {
      if (opts.redirect !== false) toLogin();
      return Promise.reject(AuthError('AUTH_REQUIRED'));
    }
    var url, init = { method: method, cache: 'no-store', credentials: 'omit', redirect: 'follow' };
    if (method === 'GET') {
      var q = { action: action };
      Object.keys(data).forEach(function (k) { if (k !== 'action' && k !== 'sid' && k !== 'ses') q[k] = data[k]; });
      if (sess) q.ses = sess.sid;
      url = buildUrl(q);
    } else {
      var body = { action: action };
      Object.keys(data).forEach(function (k) { if (k !== 'action' && k !== 'sid' && k !== 'ses') body[k] = data[k]; });
      url = buildUrl(sess ? { ses: sess.sid } : {});
      init.headers = { 'Content-Type': 'text/plain;charset=utf-8' };
      init.body = JSON.stringify(body);
    }
    var saving = method === 'POST' && useSession && String(action).indexOf('auth_') !== 0;
    function saved() { if (saving) { writes++; dropLists(false); } }
    saved();
    return fetch(url, init).then(function (res) {
      return res.text().then(function (t) {
        try { return JSON.parse(t); } catch (e) { throw AuthError('BAD_RESPONSE'); }
      });
    }, function () { throw AuthError('NETWORK'); }).then(function (x) { saved(); return x; }, function (e) { saved(); throw e; }).then(function (json) {
      if (!json || json.ok !== false) return json;
      var code = json.code || '';
      if (code === 'CONFLICT' && !opts.retried) {
        delBoth(K_OLD_TOKEN);
        return request(method, action, data, { session: opts.session, redirect: opts.redirect, retried: true });
      }
      if (useSession && (code === 'AUTH_REQUIRED' || code === 'AUTH_EXPIRED' || code === 'BAD_TOKEN')) {
        clearSession();
        if (opts.redirect !== false) toLogin(code === 'AUTH_EXPIRED' ? 'expired' : '');
        throw AuthError(code, null, json);
      }
      if (useSession && (code === 'AUTH_DISABLED' || code === 'AUTH_PENDING')) {
        clearSession();
        if (opts.redirect !== false) toLogin(code === 'AUTH_DISABLED' ? 'disabled' : 'pending');
        throw AuthError(code, null, json);
      }
      return json;
    });
  }

  /* ---------- public API ---------- */
  function message(json) {
    if (!json) return 'Something went wrong.';
    if (json instanceof Error) return json.message;
    var code = json.code || '';
    if (MESSAGES[code] && (code === 'FORBIDDEN' || code === 'AUTH_DISABLED' || code === 'AUTH_PENDING')) return MESSAGES[code];
    var text = (typeof json.error === 'string' && json.error) ? json.error : (MESSAGES[code] || 'Something went wrong.');
    if (code === 'SERVER' && json.ref) text += ' (ref ' + json.ref + ')';
    return text;
  }

  function me(opts) {
    return request('GET', 'auth_me', {}, opts).then(function (r) {
      if (r && r.ok && r.user) {
        state.user = r.user;
        state.pages = Array.isArray(r.pages) ? r.pages.slice() : [];
        var s = readSession();
        if (s) sSet(s.store, K_USER, JSON.stringify(r.user));
        if (s && r.exp != null) sSet(s.store, K_EXP, String(r.exp));
        keepPages();
      }
      return r;
    });
  }

  function may(u, pages) { return JSON.stringify([u.uid, u.role, u.name, u.agentId || '', u.reps || []].concat(Object.keys(u).filter(function (k) { return /^can[A-Z]/.test(k) && u[k]; }).sort(), pages.slice().sort())); }

  function requirePage(page) {
    var s = readSession();
    if (!s) { toLogin(); return new Promise(function () {}); }
    // v1.2: this account opened this page before (the backend said so). The page starts at once; the backend checks every request anyway.
    // The same question is still asked: signed out or turned off -> auth.js goes to the sign-in page; something else changed -> the page is opened again.
    if (s.user && s.user.role && knownPages().length && (!page || knownPages().indexOf(page) >= 0)) {   // no page named: Home, Search, More
      var was = may(s.user, knownPages()); state.user = s.user; state.pages = knownPages();
      me().then(function (r) {
        var now = r && r.ok && r.user ? may(r.user, state.pages) : was; if (now === was) return;
        dropLists(false);   // lists made for what the account was allowed before
        if (sGet('sessionStorage', K_AGAIN) !== now && sSet('sessionStorage', K_AGAIN, now)) global.location.reload();   // once for one change, also when the profile cannot be stored
      }, function () {});
      return Promise.resolve(s.user);
    }
    return me().then(function (r) {
      if (!r || !r.ok || !r.user) throw AuthError((r && r.code) || 'BAD_RESPONSE', r ? message(r) : null, r);
      if (page && state.pages.indexOf(page) < 0) throw AuthError('FORBIDDEN');
      return r.user;
    });
  }

  function logout() {
    var done = function () { clearSession(); delBoth(K_LOGIN_PENDING); delBoth(K_TEAM_KEY); delBoth(K_TEAM_URL); global.location.replace('login.html'); };
    if (!readSession()) { done(); return Promise.resolve(); }
    return request('POST', 'auth_logout', {}, { redirect: false }).then(done, done);
  }

  function inAppBrowser(ua) {
    ua = ua || (global.navigator && global.navigator.userAgent) || '';
    if (/WhatsApp/i.test(ua)) return 'WhatsApp';
    if (/Telegram/i.test(ua)) return 'Telegram';
    if (/MicroMessenger/i.test(ua)) return 'WeChat';
    if (/Instagram/i.test(ua)) return 'Instagram';
    if (/FBAN|FBAV|FB_IAB|FBIOS/i.test(ua)) return 'Facebook';
    if (/\bLine\//i.test(ua)) return 'LINE';
    if (/; wv\)/.test(ua)) return 'this app';
    return '';
  }

  // Used only by login.html: requests without a session and storing a fresh session.
  function loginRequest(action, body) { return request('POST', action, body || {}, { session: false, redirect: false }); }
  function acceptLogin(r, remember) { saveSession(r.sid, r.exp, r.user, !!remember); state.pages = Array.isArray(r.pages) ? r.pages.slice() : []; keepPages(); }
  function homeFor() { return HOME; }

  global.Auth = Object.freeze({
    version: '1.2',
    config: Object.freeze({ backendUrl: BACKEND_URL, googleClientId: GOOGLE_CLIENT_ID, redirectUri: REDIRECT_URI }),
    require: requirePage,
    get: function (action, params) { return request('GET', action, params); },
    post: function (action, body) { return request('POST', action, body); },
    me: me,
    user: function () { if (!state.user) { var s = readSession(); state.user = s ? s.user : null; } return state.user; },
    pages: function () { return state.pages.slice(); },
    knownPages: knownPages,
    writes: function () { return writes; },
    seenAs: function () { var s = readSession(); return s && s.user ? may(s.user, knownPages()) : ''; },   // who the lists kept in this tab were made for
    logout: logout,
    message: message,
    hasSession: function () { return !!readSession(); },
    parseTime: parseTime,
    safeNext: safeNext,
    homeFor: homeFor,
    inAppBrowser: inAppBrowser,
    loginRequest: loginRequest,
    acceptLogin: acceptLogin,
    clearSession: clearSession
  });
})(window);
