/* Sen day-list.js v1.0 (2026-12-23) - the day's follow-up list ("Copy = followed up") and the people waiting for an answer.
 * One copy for crm.html / crm-c.html and today.html: moved out of crm.html v2.81 unchanged. Load it after auth.js and auth-page.js.
 * The page supplies: $, apiGet, apiPostStrict, escapeHtml, jsArg, showToast, localISO, toIsoDate, daysAgo, and
 *   fu5Box_()          makes the empty #fu5 card where it belongs on that page (or returns null: nothing is drawn)
 *   fu5Seen_(company)  a follow-up of this customer was added or removed
 *   ldShow_()          the people waiting have been read again
 * Every value is escaped before it goes on screen. The backend decides who may read or write. */

// ---------- Follow up today ----------
// Order matters: the text is copied inside the tap itself (iPhone Safari refuses the clipboard after an await), then the follow-up is
// recorded. Copy refused → nothing is recorded. Recording failed → said on the row, with Retry; the backend never makes a second record.
const FU5 = { on: false, date: '', items: null, err: '', st: {}, at: 0, n: 0 };   // n: marks changed on this page so far; st[key]: { s: 'busy' | 'fail' | 'manual', msg, rid } while a row is not settled
function fu5May_() { return SenPage.mode() === 'legacy' || (SenPage.role() === 'admin' && (Auth.user() || {}).readOnly !== true); }
async function fu5Load() {
  if (!fu5May_()) return;
  FU5.at = Date.now(); const n = FU5.n;
  try {
    const r = await apiGet('crm_fuDay');
    if (n !== FU5.n) return;   // something was copied or undone while this was on its way: the answer is older than the screen
    if (!r || r.error || !r.ok) throw new Error((r && r.error) || 'No reply from the server');
    FU5.on = true; FU5.err = ''; FU5.date = r.date; FU5.items = r.list ? r.list.items : null;
    (FU5.items || []).forEach(x => { if (x.done) delete FU5.st[x.key]; });
  } catch (e) { FU5.err = e.message || 'No reply from the server'; }
  fu5Render();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && FU5.at && Date.now() - FU5.at > 20000) fu5Load(); });   // back on this page: Jarvis may have marked some
function fu5Time_(at) { try { return new Date(at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kuala_Lumpur' }); } catch (e) { return ''; } }
function fu5Render() {
  if (!FU5.on && SenPage.mode() === 'legacy') return;   // an old key that is not Max's: no card
  const box = $('fu5') || fu5Box_(); if (!box) return;
  const list = FU5.items || [], left = list.filter(x => !x.done).length;
  const head = m => `<div class="fu5-h"><h2>Follow up today</h2><span class="fu5-m">${m}</span></div>`;
  const err = FU5.err ? `<div class="fu5-bad">Could not load the list: ${escapeHtml(FU5.err)}</div><button type="button" class="fu5-a" onclick="fu5Load()">Try again</button>` : '';
  if (!FU5.items) { box.innerHTML = head('') + (err || '<div class="fu5-m">No list yet today. It comes on working days at about 08:25.</div>'); return; }
  if (!list.length) { box.innerHTML = head('') + (err || '<div class="fu5-m">Nobody to follow up today.</div>'); return; }
  box.innerHTML = head(left ? left + ' of ' + list.length + ' left' : 'All ' + list.length + ' done') + err + list.map((x, i) => {
    const st = FU5.st[x.key] || {}, k = jsArg(x.key), top = `<div class="fu5-l">${i + 1}. ${escapeHtml(x.line)}</div>`;
    if (x.done) return `<div class="fu5-i" data-k="${escapeHtml(x.key)}">${top}<div class="fu5-row"><span class="fu5-ok">Followed up ${fu5Time_(x.done.at)}${x.done.via === 'Jarvis' ? ' in Jarvis' : ''}</span>
      <button type="button" class="fu5-a" onclick="fu5Undo(${k})" ${st.s === 'busy' ? 'disabled' : ''}>Undo</button><button type="button" class="fu5-a" onclick="fu5Copy(${k})">Copy again</button></div></div>`;
    return `<div class="fu5-i" data-k="${escapeHtml(x.key)}">${top}<div class="fu5-m">${escapeHtml(x.why)}</div>${x.draft ? `
      ${x.warn ? `<div class="fu5-warn">Check before sending: ${escapeHtml(x.warn)}</div>` : ''}
      ${st.s === 'manual' ? `<div class="fu5-bad">Copying was refused, so nothing was recorded. Select the text and copy it, or tap Copy again.</div><textarea class="fu5-sel" rows="5" readonly>${escapeHtml(x.draft)}</textarea>` : `<div class="fu5-d">${escapeHtml(x.draft)}</div>`}
      <div class="fu5-m" style="margin-bottom:10px">${x.to ? 'Send to ' + escapeHtml(x.to) : ''}${x.zh ? `${x.to ? ' · ' : ''}${escapeHtml(x.zh)}` : ''}</div>
      ${st.s === 'fail' ? `<div class="fu5-bad">Copied, but not recorded: ${escapeHtml(st.msg)}</div><button type="button" class="fu5-b" onclick="fu5Record(${k})">Retry</button>`
        : `<button type="button" class="fu5-b" onclick="fu5Copy(${k})" ${st.s === 'busy' ? 'disabled' : ''}>${st.s === 'busy' ? 'Copied. Recording…' : 'Copy'}</button>`}`
      : '<div class="fu5-m">No message was written for this one.</div>'}</div>`;
  }).join('');
}
// Must be called directly from the tap. → Promise<true | false>, true only when the browser says the text is on the clipboard.
function copyInTap_(text) {
  const old = () => {
    const ta = document.createElement('textarea'); ta.value = text; ta.readOnly = true; ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0;font-size:16px';
    document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, text.length);
    let ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
    ta.remove(); return ok;
  };
  if (navigator.clipboard && navigator.clipboard.writeText) { try { return navigator.clipboard.writeText(text).then(() => true, old); } catch (e) {} }
  return Promise.resolve(old());
}
function fu5Rid_() { return 'R' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12); }   // one id per tap; Retry sends the same one
// → { id, at, via }; throws with a plain reason
async function fu5Send_(body) {
  const late = new Promise((_, no) => setTimeout(() => no(new Error('no answer from the server')), 45000));
  let r;
  try { r = await Promise.race([apiPostStrict('crm_fuCopy', { via: 'CRM', ...body }), late]); }
  catch (e) { throw new Error(e instanceof TypeError ? 'no connection to the server' : e.message); }
  if (r.undone) throw new Error('it was undone on another device');
  if (!r.id || !r.at) throw new Error('unexpected reply from the server');
  return { id: r.id, at: r.at, via: r.via };
}
function fu5Item_(key) { return (FU5.items || []).find(x => x.key === key); }
function fu5Copy(key) {
  const x = fu5Item_(key); if (!x || (FU5.st[key] || {}).s === 'busy') return;
  copyInTap_(x.draft).then(ok => {
    if (x.done) { showToast(ok ? 'Copied again (already followed up)' : 'Copying was refused', ok ? 'success' : 'error'); return; }
    if (ok) { FU5.st[key] = { rid: fu5Rid_() }; return fu5Record(key); }
    FU5.st[key] = { s: 'manual' }; fu5Render();
    const row = [...document.querySelectorAll('#fu5 .fu5-i')].find(r => r.dataset.k === key), ta = row && row.querySelector('textarea');
    if (ta) { ta.focus(); ta.select(); }
  });
}
async function fu5Record(key) {
  const x = fu5Item_(key), rid = (FU5.st[key] || {}).rid; if (!x) return;
  FU5.st[key] = { s: 'busy', rid }; fu5Render();
  try { x.done = await fu5Send_({ date: FU5.date, key, rid }); FU5.n++; delete FU5.st[key]; const now = fu5Item_(key); if (now) now.done = x.done; fu5Seen_(x.customer); }
  catch (e) { FU5.st[key] = { s: 'fail', msg: e.message, rid }; }
  fu5Render();
}
async function fu5Undo(key) {
  const x = fu5Item_(key); if (!x || !x.done || (FU5.st[key] || {}).s === 'busy') return;
  FU5.st[key] = { s: 'busy' }; fu5Render();
  try { await apiPostStrict('crm_fuUndo', { id: x.done.id }); FU5.n++; const now = fu5Item_(key); x.done = null; if (now) now.done = null; showToast('Undone. The follow-up was removed.', 'success'); fu5Seen_(x.customer); }
  catch (e) { showToast('Not undone: ' + e.message, 'error', 6000); }
  delete FU5.st[key]; fu5Render();
}

// ---------- People waiting for an answer ----------
let TASKS_STATE = { tasks: [], filter: 'pending', loaded: false };
let INQUIRIES_STATE = { inquiries: [], filter: 'pending', search: '', loaded: false };
function isInquiryTask(task) {
  return !!(task && task.contractNo && String(task.contractNo).startsWith('INQ-'));
}

function parseInquiryNotes(notesStr) {
  if (!notesStr) return {};
  try { return JSON.parse(notesStr); } catch(e) { return { _raw: notesStr }; }
}

// Build inquiry objects from the loaded tasks
function rebuildInquiriesFromTasks() {
  const inquiries = [];
  for (const t of (TASKS_STATE.tasks || [])) {
    if (!isInquiryTask(t)) continue;
    if (t.status === 'deleted') continue;
    const data = parseInquiryNotes(t.notes);
    inquiries.push({
      id: t.id,
      tempNo: t.contractNo,
      customer: t.customer || data.customer || '',
      machine: t.title || data.machine || '',
      quantity: data.quantity || '',
      inquiryDate: toIsoDate(t.createdAt) || toIsoDate(t.dueDate) || '',
      dueDate: t.dueDate,
      priority: t.priority || 'normal',
      status: t.status, // 'pending' or 'done' (converted)
      converted: t.status === 'done',
      convertedTo: data.convertedTo || '',
      tel: data.tel || '',
      email: data.email || '',
      address: data.address || '',
      attn: data.attn || '',
      country: data.country || '',
      budget: data.budget || '',
      source: data.source || '',
      detail: data.detail || '',
      images: Array.isArray(data.images) ? data.images : [],
      _task: t
    });
  }
  INQUIRIES_STATE.inquiries = inquiries;
  INQUIRIES_STATE.loaded = true;
}

// "Replied" comes from the radar by itself or from a press here. A press counts for what he wrote up to then; if he writes again he waits again.
const LEADS = { ok: false, err: '', at: 0, list: null, marks: {}, replied: {}, busy: {}, last: null, open: { replied: true } };
const LD_OLD_MS = 40 * 3600000;   // the radar runs Monday to Saturday, morning and evening: Saturday evening to Monday morning is 39 hours
function ldLoading_() { return fu5May_() && !LEADS.ok && !LEADS.err; }
async function leadsLoad() {
  if (!fu5May_() && SenPage.role() !== 'sales') return;
  LEADS.at = Date.now();
  try {
    const r = await apiGet('crm_leads');
    if (!r || r.error || !r.ok) throw new Error((r && r.error) || 'no reply from the server');
    const m = r.marks || {}; Object.keys(LEADS.marks).forEach(k => { if (LEADS.marks[k].at > ((m[k] || {}).at || 0)) m[k] = LEADS.marks[k]; });   // pressed while this answer was on its way
    LEADS.ok = true; LEADS.err = ''; LEADS.list = r.list || null; LEADS.marks = m; LEADS.replied = r.replied || {};
  } catch (e) { LEADS.err = e instanceof TypeError ? 'no connection to the server' : (e.message || 'no reply from the server'); }
  ldShow_();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && LEADS.at && Date.now() - LEADS.at > 60000) leadsLoad(); });
// → [{ key, keys, sec: 'lead' | 'customer' | 'replied' | 'aside' | 'catalog', st: { s: 'open' | 'replied' | 'notlead', at, hand }, p, inqs, name, country, want, since, days }]
function ldCards_() {
  const list = LEADS.list, web = (list && list.web) || {}, M = LEADS.marks, out = [];
  const inqs = (INQUIRIES_STATE.inquiries || []).filter(i => !i.converted), left = new Set(inqs), low = s => String(s || '').trim().toLowerCase();
  const isCat = i => i.source === 'Website catalogue', tail = t => { const d = String(t || '').replace(/\D/g, ''); return d.length >= 8 ? d.slice(-9) : ''; };
  const seen = i => Date.parse(i._task && i._task.createdAt) <= list.readAt;   // a form that came after the radar looked is a new question: never put it under an old "Replied"
  const settle = (st, keys, from) => { keys.forEach(k => { const m = M[k]; if (m && m.at >= from && m.at >= st.at) st = { s: m.s, at: m.at, hand: m.s !== 'open' }; }); return st; };
  const add = (keys, sec, st, p, mine, name, country, want, since) => out.push({ key: keys[0], keys: keys.slice(0, 10), st, p, inqs: mine, name, country: country || '', want: want || '', since,
    sec: sec === 'catalog' ? sec : st.s === 'replied' ? 'replied' : st.s === 'notlead' ? 'aside' : sec, days: Math.max(0, daysAgo(localISO(new Date(since))) || 0) });
  ((list && list.items) || []).forEach(p => {
    const mine = inqs.filter(i => left.has(i) && (p.refs.includes(i.tempNo) || (seen(i) && isCat(i) === (p.group === 'catalog') && ((p.mail && p.mail === low(i.email)) || (tail(p.phone) && tail(p.phone) === tail(i.tel))))));
    if (TASKS_STATE.loaded && p.refs.length && !mine.length && p.channels.every(c => c === 'Website')) return;   // converted or deleted since the radar looked
    mine.forEach(i => left.delete(i));
    const keys = [p.id].concat(mine.map(i => i.tempNo));
    add(keys, ['lead', 'customer', 'catalog'].includes(p.group) ? p.group : 'aside', settle({ s: p.state, at: p.at }, keys, p.last), p, mine, p.name || p.company || 'No name', p.country, p.want, p.since);
  });
  left.forEach(i => {
    const w = web[i.tempNo] || {}, at = LEADS.replied[i.tempNo] || (w.s === 'replied' && w.at) || 0;
    add([i.tempNo], isCat(i) ? 'catalog' : w.s === 'aside' ? 'aside' : 'lead', settle({ s: at ? 'replied' : 'open', at }, [i.tempNo], 0), null, [i], i.customer || 'Unknown customer', i.country, i.machine, Date.parse(i._task.createdAt) || Date.parse(i.inquiryDate) || Date.now());
  });
  return out;
}
function ldWaiting_() { return ldCards_().filter(c => c.sec === 'lead' || c.sec === 'customer'); }
