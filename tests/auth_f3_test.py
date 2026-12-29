"""Acceptance tests for package F3 (CRM, Generator, Today, Quick Inquiry joined to the account login) against a FAKE backend.

Three identities on the new pages (Admin, Sales, Agent "Manoel") plus the old-key device of the 24-30 Dec coexistence.
Parity: the same page as it is today (git ref BASE_REF, default auth-f1 = the version before F3) is loaded with the old
access key, the new page with a session, both against the same fake data, and what the user sees is compared.
All data is synthetic; nothing real is called; no secrets are used ("TEST-LEGACY-..." are dummy strings).

Run:  python tests/auth_f3_test.py [screenshot_dir]
"""
import functools, glob, http.server, json, os, pathlib, re, socketserver, subprocess, sys, tempfile, threading, time, traceback
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("AUTH_F3_SHOTS", ROOT / "tests" / "_shots_f3"))
SHOTS.mkdir(parents=True, exist_ok=True)
BASE_REF = os.environ.get("AUTH_F3_BASE_REF", "auth-f1")
PAGES = ["crm.html", "crm-c.html", "index.html", "generator.html", "today.html", "quick-inquiry.html"]
BACKEND = re.search(r"BACKEND_URL = '([^']+)'", (ROOT / "auth.js").read_text(encoding="utf-8")).group(1)
DESKTOP = {"viewport": {"width": 1440, "height": 900}}
ALL_PAGES = ["crm", "deals", "users", "generator", "today", "quickInquiry", "team", "agent"]
SALES_PAGES = ["crm", "deals", "generator", "quickInquiry", "team"]
AGENT_PAGES = ["crm", "generator", "agent"]
TOKEN_ADMIN, TOKEN_AGENT = "TEST-LEGACY-ADMIN", "TEST-LEGACY-AGENT"
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
TABS = ["snapshot", "target", "crm", "inquiries", "dashboard", "funnel", "reps"]
CHANGED = {'crm', 'funnel', 'inquiries', 'snapshot'}   # crm v2.80 changed these two on purpose (tests/tidy_test.py); the others stay as they were   # crm, funnel: v2.84 years, v2.85 nothing counts what is late (year_test.py, calm_test.py)
COST_RE = re.compile(r"^(cost|margin|profit|commission)", re.I)
REASON = "Closed deals can only be changed by Max."   # a made-up backend reason
XSS = '<img src=x onerror="window.__xss=(window.__xss||0)+1">'
CLOSED = {"Closed (Paid)", "Closed (Won)", "Lost", "Cancelled", "Delivered", "Deposit Received", "In Production", "Confirmed"}

USERS = {
    "admin": dict(uid="u1", name="Max", email="senlabelsinternational@gmail.com", method="google", role="admin", reps=[], agentId="", readOnly=False),
    "sales": dict(uid="u4", name="Ms Chong", email="chong@example.com", method="google", role="sales", reps=["Kelvin"], agentId="", readOnly=False),
    "agent": dict(uid="u7", name="Manoel", email="manoel@example.com", method="email", role="agent", reps=[], agentId="manoel", readOnly=False),
}
PAGES_OF = {"admin": ALL_PAGES, "sales": SALES_PAGES, "agent": AGENT_PAGES}


# ---------------------------------------------------------------- synthetic data
def d(n):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400))


AGENT_CO = "Manila Print Co"
APL = {"title": "AGENT PRICE", "intro": "", "models": [{"name": "Sen FX-TEST", "sub": "", "photo": "", "keyNums": [], "specs": [["Speed", "80 m/min"]], "std": ["Chiller"], "note": "",
       "cols": ["Colours", "Price (USD)"], "rows": [["4", "65,432"]]}], "optional": [["UV dryer", "3,210"]], "avr": [], "avrNote": "", "terms": ["EXW Johor"], "signName": "Max", "signTitle": "", "signTel": ""}
CONTRACTS = [
    dict(contractNo="SEN/SC/NR/26-9001", date=d(5), company="Acme Labels Sdn Bhd", machineTitle="New Sen FX-330 Flexo Printing Machine", currency="MYR", amount="185000", status="Quotation Sent", salesRep="Kelvin", signedDate=""),
    dict(contractNo="SEN/SC/NR/26-9002", date=d(40), company="Acme Labels Sdn Bhd", machineTitle="Refurbished Die Cutter", currency="MYR", amount="60000", status="Negotiating", salesRep="Kelvin", signedDate=""),
    dict(contractNo="SEN/SC/NR/26-9003", date=d(60), company="Bold Printing Sdn Bhd", machineTitle="New Sen IF-330 Intermittent", currency="USD", amount="98000", status="Closed (Won)", salesRep="Wilson", signedDate=d(50)),
    dict(contractNo="SEN/SC/NR/26-9004", date=d(90), company="Cebu Labels Inc", machineTitle="New Sen FX-450", currency="USD", amount="210000", status="Lost", salesRep="Wilson", signedDate=""),
    dict(contractNo="SEN/SC/NR/26-9005", date=d(12), company=AGENT_CO, machineTitle="New Sen FX-330 (agent price)", currency="USD", amount="61000", status="Quotation Sent", salesRep="Manoel", signedDate=""),
    dict(contractNo="SEN/SC/NR/26-9006", date=d(3), company="Delta Pack Sdn Bhd", machineTitle="Spare parts: anilox roller", currency="MYR", amount="4200", status="Following Up", salesRep="Kelvin", signedDate=""),
    dict(contractNo="SEN/Q/NR/26-0100", date=d(20), company="Agent Price List PH", machineTitle="Agent price list 2027", currency="USD", amount="0", status="Price List", salesRep="Manoel", signedDate=""),
    dict(contractNo="SEN/SC/NR/26-9007", date=d(150), company="Eagle Labels", machineTitle="New Sen SMP-320", currency="MYR", amount="320000", status="Deposit Received", salesRep="Wilson", signedDate=d(140)),
]
for i, c in enumerate(CONTRACTS):
    c.update(admin="Max", port="", savedAt=d(i) + "T08:00:00.000Z")
CUSTOMERS = [dict(company=c, addr="Johor Bahru, Malaysia" if "Sdn" in c else "Manila, Philippines", attn="Mr Tan", tel="012-3456789", email="a@example.com",
                  port="", fax="", defaultRep=("Manoel" if c in (AGENT_CO, "Agent Price List PH", "Cebu Labels Inc") else "Kelvin"))
             for c in sorted({c["company"] for c in CONTRACTS})]
FOLLOWUPS = [dict(id="f1", customer="Acme Labels Sdn Bhd", contractNo="SEN/SC/NR/26-9001", date=d(4), description="Auto: quote sent MYR 185,000", nextFollowupDate=d(-1),
                  outcome="", type="Auto", loggedAt=d(4), loggedBy="master"),
             dict(id="f2", customer=AGENT_CO, contractNo="SEN/SC/NR/26-9005", date=d(10), description="Called agent", nextFollowupDate=d(2), outcome="", type="Call",
                  loggedAt=d(10), loggedBy="Manoel")]
TASKS = [dict(id="t1", title="Send catalogue", customer="Delta Pack Sdn Bhd", contractNo="", dueDate=d(-2), priority="normal", status="open", notes="", createdAt=d(3), createdBy="master", completedAt=""),
         dict(id="t2", title="New Sen FX-330", customer="Fresh Labels", contractNo="INQ-26-0007", dueDate=d(1), priority="high", status="open",
              notes=json.dumps(dict(customer="Fresh Labels", machine="New Sen FX-330", country="Malaysia", source="Website", images=[])), createdAt=d(1), createdBy="site", completedAt="")]
REPS = [dict(id="r1", name="Wilson", country="MY", isActive=True, email="", whatsapp="", notes=""), dict(id="r2", name="Kelvin", country="MY", isActive=True, email="", whatsapp="", notes=""),
        dict(id="r3", name="Manoel", country="PH", isActive=True, email="", whatsapp="", notes="")]
SETTINGS = dict(aging_critical_days=60, aging_warning_days=30, cold_threshold_days=45, default_followup_days=3, stuck_threshold_days=30)
INVOICES = [dict(invoiceNo="INV-26-001", customer="Bold Printing Sdn Bhd", contractNo="SEN/SC/NR/26-9003", date=d(45), dueDate=d(15), amount=98000, currency="USD",
                 paidAmount=29400, payments=[], status="Partial", items="FX", remark="", taxPct=0, valueRM=431200, category="Machine", month=d(45)[:7], createdAt=d(45), createdBy="master")]
MACHINES = [dict(modelName="Sen FX-330", machineType="other", condition="New", desc="Flexo", qty=1, refPrice=50000, floorPrice=45000, cwItems=[], specs=[], optItems=[])]


def record_of(c, rid):
    return dict(contractNo=c["contractNo"], company=c["company"], date=c["date"], machineTitle=c["machineTitle"], status=c["status"], amount=c["amount"],
                currency=c["currency"], savedAt=c["savedAt"], recordId=rid, salesRep=c["salesRep"])


# ---------------------------------------------------------------- fake backend
class Fake:
    def __init__(self, template_state):
        self.calls = []
        self.forbid_all = False
        self.save_refusal = self.forbid()   # what a sales account gets back when it saves a closed deal
        self.hold_me = False                # True: the profile (auth_me) answer is kept back until release()
        self.held = []
        self.sessions = {"SID-ADMIN": "admin", "SID-SALES": "sales", "SID-AGENT": "agent"}
        self.records = {}
        self.states = {}
        for i, c in enumerate(CONTRACTS):
            rid = "rid%d" % i
            self.records[rid] = record_of(c, rid)
            st = json.loads(json.dumps(template_state))
            st.update(contractNo=c["contractNo"], company=c["company"], date=c["date"], status=c["status"], currency=c["currency"], recordId=rid, salesRep=c["salesRep"])
            if c["status"] == "Price List":
                st.update(docType="Agent Price List", company="Agent Price List PH", apl=APL)
            self.states[c["contractNo"]] = st

    # who is calling
    def ident(self, q, b):
        tok = q.get("token") or b.get("token")
        assert "sid" not in q, "sid is reserved by Google (HTTP 400)"
        sid = q.get("ses")
        if sid and tok:
            return "CONFLICT", None
        if sid:
            role = self.sessions.get(sid)
            return ("session", role) if role else ("AUTH_REQUIRED", None)
        if tok == TOKEN_ADMIN:
            return "legacy", "admin"
        if tok == TOKEN_AGENT:
            return "legacy", "agent"
        return "none", None

    def handle(self, route, request):
        url = urlparse(request.url)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        b = {}
        if request.method == "POST":
            try:
                b = json.loads(request.post_data or "{}")
            except Exception:
                b = {}
        action = q.get("action") if request.method == "GET" else b.get("action")
        kind, role = self.ident(q, b)
        self.calls.append(dict(method=request.method, action=action, kind=kind, role=role, token=("token" in q or "token" in b), sid=("ses" in q), sid_in_body=("sid" in b)))
        reply = self.reply(request.method, action, q, b, kind, role)
        send = lambda: route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(reply))
        if action == "auth_me" and self.hold_me:
            self.held.append(send)
            return
        send()

    def release(self):
        self.hold_me = False
        while self.held:
            self.held.pop(0)()

    @staticmethod
    def forbid():
        return dict(ok=False, code="FORBIDDEN", error="Not available for your account.")

    def reply(self, method, action, q, b, kind, role):
        if kind == "CONFLICT":
            return dict(ok=False, code="CONFLICT", error="Do not send a token with a session.")
        if kind == "AUTH_REQUIRED":
            return dict(ok=False, code="AUTH_REQUIRED", error="Please sign in.")
        if kind == "none":
            return dict(error="unauthorized")
        if kind == "session" and action == "auth_me":
            return dict(ok=True, user=USERS[role], exp=int(time.time() * 1000) + 3600e3, pages=PAGES_OF[role])
        if kind == "session" and action == "auth_logout":
            return dict(ok=True)
        if self.forbid_all and kind == "session":
            return self.forbid()
        sales = kind == "session" and role == "sales"
        agent = role == "agent"
        contracts = [dict(c) for c in CONTRACTS]
        if agent:   # Manoel's scope (same for old key and session)
            reps_co = {c["company"] for c in CUSTOMERS if c["defaultRep"] == "Manoel"}
            contracts = [c for c in contracts if c["company"] in reps_co]
        visible = {c["contractNo"] for c in contracts}
        if action == "crm_fuDay":
            return dict(ok=True, date=d(0), list=None) if role == "admin" else dict(error="This action is not allowed for your account.")
        if action == "crm_leads":
            return dict(ok=True, list=None, marks={}) if role == "admin" else dict(ok=True, replied={}) if sales else dict(error="This action is not allowed for your account.")
        if action == "crm_ping":
            return dict(ok=True, version="11.18-fake", schemas=[])
        if action == "test":
            return dict(ok=True, sheetName="Fake Sheet")
        if action == "crm_getAllContracts":
            return dict(ok=True, contracts=contracts, total=len(contracts))
        if action in ("history", "list"):
            qq = (q.get("q") or "").lower()
            recs = [r for r in self.records.values() if r["contractNo"] in visible and (not qq or qq in json.dumps(r).lower())]
            return dict(ok=True, records=recs)
        if action == "customerDB":
            cs = CUSTOMERS if not agent else [c for c in CUSTOMERS if c["defaultRep"] == "Manoel"]
            qq = (q.get("q") or "").lower()
            return dict(customers=[c for c in cs if not qq or qq in c["company"].lower()])
        if action == "crm_getFollowups":
            fs = [f for f in FOLLOWUPS if (not q.get("customer") or f["customer"] == q["customer"])]
            if agent:
                fs = [f for f in fs if f["contractNo"] in visible]
            return dict(ok=True, followups=fs)
        if action == "crm_getTasks":
            return dict(ok=True, tasks=TASKS)
        if action == "crm_getReps":
            reps = REPS if not agent else [r for r in REPS if r["name"] == "Manoel"]
            if sales:
                reps = [{k: r[k] for k in ("id", "name", "country", "isActive")} for r in reps]
            return dict(ok=True, reps=reps)
        if action == "crm_getSettings":
            return dict(ok=True, settings=SETTINGS)
        if action == "crm_getStages":
            return dict(ok=True, stages=[])
        if action in ("crm_getInvoices", "crm_nextInvoiceNo"):
            if sales:
                return self.forbid()
            return dict(ok=True, invoices=INVOICES) if action == "crm_getInvoices" else dict(ok=True, next="INV-26-002")
        if action == "machineDB":
            return dict(machines=MACHINES)
        if action == "listImages":
            return dict(ok=True, images=[dict(id="img1", name="fx330.png", url=PNG, thumb=PNG, thumbnailUrl=PNG)])
        if action == "nextNo":
            return dict(next=9100, last=9099)
        if action == "myNo":
            r = self.records.get(q.get("recordId"))
            return dict(ok=True, contractNo=r["contractNo"]) if r else dict(ok=True)
        if action == "load":
            no = q.get("contractNo")
            st = self.states.get(no)
            if not st or no not in visible:
                return dict(ok=False, code="NOT_FOUND", error="Contract not found") if sales else dict(ok=False, error="Contract not found")
            st = json.loads(json.dumps(st))
            if sales:   # B2: cost / margin / profit / commission keys are DELETED (not zeroed)
                for k in [k for k in st if COST_RE.match(k)]:
                    del st[k]
                for m in st.get("machines", []):
                    for k in [k for k in m if COST_RE.match(k)]:
                        del m[k]
            return dict(ok=True, state=st)
        if action == "getSignedPDF":
            return dict(ok=False, error="not found")
        if action == "save":
            rec = b.get("record") or {}
            old = next((r for r in self.records.values() if r["recordId"] == rec.get("recordId")), None)
            if sales and old and old["status"] in CLOSED:
                return dict(self.save_refusal)
            self.records[rec.get("recordId")] = dict(rec)
            return dict(ok=True, result="saved")
        if action == "saveState":
            if sales and (self.states.get(b.get("contractNo")) or {}).get("status") in CLOSED:
                return dict(self.save_refusal)
            self.states[b.get("contractNo")] = b.get("state")
            return dict(ok=True)
        if action in ("crm_addTask", "crm_addFollowup", "crm_autoFollowupFromQuote", "crm_updateTask", "saveCustomer", "uploadImage"):
            return dict(ok=True, id="new1")
        if sales:
            return self.forbid()
        return dict(ok=True)


# ---------------------------------------------------------------- harness
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(directory)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d/" % srv.server_address[1]


def old_tree():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="f3_old_"))
    for f in PAGES:
        data = subprocess.run(["git", "show", "%s:%s" % (BASE_REF, f)], cwd=ROOT, capture_output=True, check=True).stdout
        (tmp / f).write_bytes(data)
    return tmp


FX_JSON = json.dumps(dict(result="success", time_last_update_utc="Mon, 21 Dec 2026 00:00:01 +0000",
                          rates=dict(USD=1, MYR=4.4, EUR=0.92, SGD=1.33, PHP=58, IDR=16000, CNY=7.2, JPY=150, KRW=1400, THB=34, AUD=1.5, GBP=0.78, VND=25000, INR=84, BDT=120, HKD=7.8, TWD=32)))
CSP_SPY = "document.addEventListener('securitypolicyviolation',function(e){(window.__csp=window.__csp||[]).push(e.violatedDirective+' '+e.blockedURI)});"


class Env:
    """One browser context = one device. ident: admin|sales|agent (session), legacy-admin|legacy-agent (old key), none."""

    def __init__(self, browser, fake, ident, old=False, extra_ls=None, legacy_off=False, profile=True):
        self.ctx = browser.new_context(**DESKTOP)
        self.fake = fake
        self.errors = []
        self.dialogs = []
        init = [CSP_SPY, "try{localStorage.setItem('sen_fx_rm','');}catch(e){}"]
        ls = dict(extra_ls or {})
        if old:   # the page as it is today needs the backend address saved on the device
            ls.update(sen_crm_apps_script_url=BACKEND, sen_gs_url=BACKEND)
        if ident.startswith("legacy-"):
            ls["sen_api_token"] = TOKEN_ADMIN if ident == "legacy-admin" else TOKEN_AGENT
        elif ident in USERS:
            sid = {"admin": "SID-ADMIN", "sales": "SID-SALES", "agent": "SID-AGENT"}[ident]
            store = "sessionStorage" if ident == "admin" else "localStorage"
            init.append("try{if(!%s.getItem('sen_sid')){%s.setItem('sen_sid',%s);%s.setItem('sen_sid_exp',String(Date.now()+3600e3));%s}}catch(e){}"
                        % (store, store, json.dumps(sid), store,   # profile=False: the device holds only the session id, the profile comes with auth_me
                           "%s.setItem('sen_user',%s);" % (store, json.dumps(json.dumps(USERS[ident]))) if profile else ""))
        init.append("try{if(!sessionStorage.getItem('__f3init')){sessionStorage.setItem('__f3init','1');var o=%s;for(var k in o)localStorage.setItem(k,o[k]);}}catch(e){}" % json.dumps(ls))
        self.ctx.add_init_script("\n".join(init))
        self.ctx.route("https://script.google.com/**", fake.handle)
        self.ctx.route("https://open.er-api.com/**", lambda r, q: r.fulfill(status=200, content_type="application/json", body=FX_JSON))
        self.ctx.route(re.compile(r"https://fonts\.(googleapis|gstatic)\.com/.*"), lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        if legacy_off:
            js = (ROOT / "auth-page.js").read_text(encoding="utf-8").replace("var LEGACY_TOKEN_OK = true;", "var LEGACY_TOKEN_OK = false;")
            assert "LEGACY_TOKEN_OK = false" in js
            self.ctx.route("**/auth-page.js", lambda r, q: r.fulfill(status=200, content_type="application/javascript", body=js))
        self.page = self.ctx.new_page()
        _goto = self.page.goto   # the pages' own waits do the rest; the "load" event can lag behind on a busy machine
        self.page.goto = lambda url, **kw: _goto(url, **dict(dict(wait_until="domcontentloaded", timeout=60000), **kw))
        self.page.on("pageerror", lambda e: self.errors.append("pageerror: %s" % e))
        self.page.on("dialog", lambda dlg: (self.dialogs.append(dlg.message), dlg.accept()))

    def csp(self):
        try:
            return self.page.evaluate("window.__csp||[]")
        except Exception:
            return []

    def close(self):
        self.ctx.close()


def norm(h):
    h = re.sub(r"updated \d\d:\d\d|\d\d:\d\d:\d\d|\d{1,2}:\d\d\s?(am|pm|AM|PM)", "", h)
    return h.replace("generator.html", "index.html")


RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + detail) if detail and not ok else ""))


def crm_grab(env, base, page, shot=None):
    pg = env.page
    pg.goto(base + page + "#snapshot")   # crm v2.83: the plain address opens home.html
    for _ in range(60):   # polled from Python (see gen_grab)
        if pg.evaluate("() => { const e = document.getElementById('crm-count'); return !!(e && e.textContent.trim() !== '\u2014'); }"):
            break
        pg.wait_for_timeout(500)
    else:
        raise AssertionError("CRM data not loaded on " + page)
    pg.wait_for_timeout(1200)
    out = {}
    for t in TABS:
        vis = pg.evaluate("(()=>{const m=document.getElementById('more-menu');if(m)m.hidden=false;const e=document.querySelector('.tab[data-tab=\"%s\"]');return !!(e&&getComputedStyle(e).display!=='none')})()" % t)
        if not vis:
            out[t] = None
            continue
        pg.evaluate("document.querySelector('.tab[data-tab=\"%s\"]').click()" % t)
        pg.wait_for_timeout(500)
        if t == "crm":
            pg.evaluate("window.setYearView&&setYearView('all')")   # crm v2.84: the year buttons (tests/year_test.py) took the place of "All"; the list under All is compared
            pg.evaluate("(()=>{const e=[...document.querySelectorAll('.customer-item')].find(x=>/Acme/.test(x.textContent));e&&e.click()})()")
            pg.wait_for_timeout(900)
        # crm v2.79: the "Follow up today" card (#fu5, admin only, tests/followday_test.py) is left out of the comparison with the old page
        out[t] = norm(pg.evaluate("(()=>{const e=document.getElementById('tab-%s').cloneNode(true);e.querySelectorAll('#fu5').forEach(x=>x.remove());const q=e.querySelector('#quick-filters');if(q){[...q.querySelectorAll('.qf-chip')].filter(x=>x.dataset.year||/'all'/.test(x.getAttribute('onclick'))).forEach(x=>x.remove());q.innerHTML=q.innerHTML.trim();e.querySelector('#crm-search').placeholder=''}return e.innerHTML})()" % t))
    if shot:   # only after every tab was read: a screenshot makes Chrome re-serialise inline style attributes
        pg.evaluate("document.querySelector('.tab[data-tab=\"crm\"]').click()")
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(SHOTS / (shot + "_customer.png")), full_page=False)
    return out


def gen_grab(env, base, page, no="SEN/SC/NR/26-9001"):
    pg = env.page
    pg.goto(base + page + ("?classic=1" if page == "index.html" else ""))
    pg.wait_for_timeout(1500)
    pg.evaluate("no => { try { closeLibrary(); } catch (e) {} loadFromLibrary(no); }", no)
    want = no.split('/')[-1]
    for _ in range(60):   # polled from Python: a string predicate would be eval'd in the page, which the page's CSP refuses
        if pg.evaluate("w => { const p = document.getElementById('contract-paper'); return !!(p && p.innerText.indexOf(w) >= 0); }", want):
            break
        pg.wait_for_timeout(500)
    else:
        raise AssertionError("contract %s not shown on %s" % (no, page))
    pg.wait_for_timeout(1500)
    return pg.evaluate("""() => ({
      paper: document.getElementById('contract-paper').innerHTML,
      doctype: [...document.getElementById('f-doctype').options].map(o => o.value + (o.disabled ? ':off' : '') + (o.hidden ? ':hidden' : '')),
      status: [...document.getElementById('f-status').options].map(o => o.value + (o.disabled ? ':off' : '')),
      statusValue: document.getElementById('f-status').value,
      gxdoc: [...document.querySelectorAll('#gx-doc button')].filter(b => b.offsetParent).map(b => b.dataset.v),
      saveDb: !!(document.querySelector('[onclick="saveCurrentMachineToSheetDB()"]') || {}).offsetParent || getComputedStyle(document.querySelector('[onclick="saveCurrentMachineToSheetDB()"]')).display !== 'none',
      importJson: getComputedStyle(document.getElementById('import-json-input').closest('label')).display !== 'none',
      bodyText: document.body.innerText
    })""")


def main():
    old_root = old_tree()
    base_new, base_old = serve(ROOT), serve(old_root)
    shots = []
    with sync_playwright() as p:
        exe = sorted(glob.glob(os.path.expanduser(r"~/AppData/Local/ms-playwright/chromium-*/chrome-win*/chrome.exe")))
        try:
            br = p.chromium.launch()
        except Exception:
            if not exe:
                raise
            br = p.chromium.launch(executable_path=exe[-1])

        # ---- capture a realistic generator state once (from today's page, old key) to seed the fake backend
        boot_fake = Fake({})
        e = Env(br, boot_fake, "legacy-admin", old=True)
        e.page.goto(base_old + "index.html?classic=1")
        e.page.wait_for_timeout(1500)
        template = e.page.evaluate("""() => { const m = state.machines[0];
            m.machineType = 'other'; m.condition = 'New'; m.customTitle = 'New Sen FX-330 Flexo Printing Machine';
            m.unitPrice = 185000; m.unitQty = 1; m.sellPrice = 185000; m.costMachine = 90000; m.costAddons = 1000; m.costStd = 500; m.margin = 30;
            state.currency = 'MYR'; return JSON.parse(JSON.stringify(state)); }""")
        e.close()
        assert any(COST_RE.match(k) for k in template["machines"][0]), "template has no cost keys"

        # ================= CRM =================
        for page in ["crm.html?classic=1", "crm-c.html"]:
            tag = "crmc" if page.startswith("crm-c") else "crm"
            ref = {}
            for ident, old in [("legacy-admin", True), ("legacy-agent", True)]:
                f = Fake(template); env = Env(br, f, ident, old=True)
                ref[ident] = (crm_grab(env, base_old, page), sorted(c["action"] for c in f.calls), env.errors)
                env.close()
            for ident, refkey in [("admin", "legacy-admin"), ("legacy-admin", "legacy-admin"), ("agent", "legacy-agent"), ("legacy-agent", "legacy-agent")]:
                f = Fake(template); env = Env(br, f, ident)
                got = crm_grab(env, base_new, page, shot="%s_%s" % (tag, ident))
                ref_tabs = ref[refkey][0]
                calls = sorted(c["action"] for c in f.calls if c["action"] not in ("auth_me", "crm_fuDay", "crm_leads"))
                diff = [t for t in TABS if t not in CHANGED and got[t] != ref_tabs[t]]
                hint = ""
                if diff:
                    a, b = ref_tabs[diff[0]] or "", got[diff[0]] or ""
                    i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
                    hint = " first difference in %s: today=%r new=%r" % (diff[0], a[max(0, i - 80):i + 80], b[max(0, i - 80):i + 80])
                check("%s %s: every tab identical to today's page (%s)" % (tag, ident, refkey), not diff, "differs: %s%s" % (diff, hint))
                check("%s %s: same backend calls as today" % (tag, ident), calls == ref[refkey][1], "%s vs %s" % (calls, ref[refkey][1]))
                asked = any(c["action"] == "crm_fuDay" for c in f.calls)
                check("%s %s: the follow-up card is only for the admin" % (tag, ident), env.page.locator("#fu5").count() == (1 if "admin" in ident else 0) and (asked or "admin" not in ident) and not (asked and ident == "agent"))
                check("%s %s: no page errors" % (tag, ident), not env.errors, "; ".join(env.errors[:3]))
                check("%s %s: no CSP violations" % (tag, ident), not env.csp(), str(env.csp()))
                if ident in USERS:
                    check("%s %s: requests carry sid and never a token" % (tag, ident),
                          all(c["sid"] and not c["token"] and not c["sid_in_body"] for c in f.calls), str([c for c in f.calls if c["token"] or not c["sid"]][:2]))
                nav = env.page.evaluate("[...document.querySelectorAll('[data-sen-nav]')].filter(a=>a.offsetParent).map(a=>a.dataset.senNav)")
                want = {"admin": [], "agent": []}.get(ident, ["deals", "invoices"])   # an old-key device also sees Deals and Invoices (they lead to sign-in)
                check("%s %s: menu links %s" % (tag, ident, want), sorted(nav) == want, str(nav))
                env.page.evaluate("document.querySelector('.tab[data-tab=\"snapshot\"]').click()")
                env.page.wait_for_timeout(300)
                env.page.screenshot(path=str(SHOTS / ("%s_%s_today.png" % (tag, ident))))
                if ident == "admin":
                    env.page.evaluate("openSettings()"); env.page.wait_for_timeout(200)
                    st = env.page.evaluate("({url:!!document.getElementById('settings-url'),tok:!!document.getElementById('settings-token'),txt:document.getElementById('modal-body').innerText})")
                    check("%s admin: Settings has no URL / token box, shows account + Sign out" % tag, not st["url"] and not st["tok"] and "Sign out" in st["txt"] and "senlabelsinternational" in st["txt"], st["txt"][:120])
                    env.page.screenshot(path=str(SHOTS / ("%s_admin_settings.png" % tag)))
                if ident == "legacy-admin":
                    env.page.evaluate("openSettings()"); env.page.wait_for_timeout(200)
                    txt = env.page.evaluate("document.getElementById('modal-body').innerText")
                    check("%s old-key device: Settings offers sign-in, no token box" % tag, "Sign in with your account" in txt and not env.page.evaluate("!!document.getElementById('settings-token')"), txt[:120])
                env.close()

            # ---- Sales
            f = Fake(template); env = Env(br, f, "sales")
            got = crm_grab(env, base_new, page, shot="%s_sales" % tag)
            check("%s sales: Sales Reps tab not shown" % tag, got["reps"] is None)
            check("%s sales: crm_getInvoices never requested" % tag, not any(c["action"] == "crm_getInvoices" for c in f.calls))
            check("%s sales: no page errors" % tag, not env.errors, "; ".join(env.errors[:3]))
            check("%s sales: no CSP violations" % tag, not env.csp(), str(env.csp()))
            check("%s sales: requests carry sid and never a token" % tag, all(c["sid"] and not c["token"] for c in f.calls))
            pg = env.page
            pg.evaluate("document.querySelector('.tab[data-tab=\"crm\"]').click()"); pg.wait_for_timeout(300)
            pg.evaluate("(()=>{const e=[...document.querySelectorAll('.customer-item')].find(x=>/Acme/.test(x.textContent));e&&e.click()})()"); pg.wait_for_timeout(800)
            vis = pg.evaluate("""() => { const sel = ['openContractStatusModal','setContractStatus','markSigned','markWon','markLost','targetMarkSigned','targetUnmark','openRepModal','recordInvoicePayment','saveNewInvoice'];
                const out = []; document.querySelectorAll('[onclick],[onchange]').forEach(e => { const a = (e.getAttribute('onclick')||'') + (e.getAttribute('onchange')||'');
                  if (e.offsetParent && sel.some(s => a.indexOf(s) >= 0)) out.push(a.slice(0, 60)); }); return out; }""")
            check("%s sales: no status / close / rep / invoice controls visible (customer page)" % tag, not vis, str(vis[:3]))
            pg.screenshot(path=str(SHOTS / ("%s_sales_customer_detail.png" % tag)))
            for t in ["target"]:
                pg.evaluate("document.querySelector('.tab[data-tab=\"%s\"]').click()" % t); pg.wait_for_timeout(400)
                vis = pg.evaluate("""() => [...document.querySelectorAll('[onclick],[onchange]')].filter(e => e.offsetParent && /markSigned|markWon|markLost|reopenContract|targetMarkSigned|targetUnmark|setContractStatus/.test((e.getAttribute('onclick')||'')+(e.getAttribute('onchange')||''))).length""")
                check("%s sales: no status controls visible on %s" % (tag, t), vis == 0, str(vis))
                pg.screenshot(path=str(SHOTS / ("%s_sales_%s.png" % (tag, t))))
            # a refused status change (e.g. a pipeline drag) ends with a message, not a crash
            pg.evaluate("setContractStatus('SEN/SC/NR/26-9001','Lost','Acme Labels Sdn Bhd')"); pg.wait_for_timeout(500)
            toast = pg.evaluate("(document.querySelector('.toast')||document.getElementById('toast')||{}).textContent||''")
            check("%s sales: refused status change shows 'Not available', no request sent" % tag, "Not available" in toast and not any(c["action"] == "crm_setContractStatus" for c in f.calls), toast)
            nav = pg.evaluate("[...document.querySelectorAll('[data-sen-nav]')].filter(a=>a.offsetParent).map(a=>a.dataset.senNav)")
            check("%s sales: the old bar is gone, the shared menu is there" % tag, nav == [] and pg.locator(".sh-nav a").count() == 5, str(nav))
            pg.evaluate("openSettings()"); pg.wait_for_timeout(200)
            st = pg.evaluate("({t:document.getElementById('modal-title').textContent,b:document.getElementById('modal-body').innerText,u:!!document.getElementById('settings-url')})")
            check("%s sales: Account dialog (no URL / token), Sign out" % tag, st["t"] == "Account" and "Sign out" in st["b"] and not st["u"], str(st)[:150])
            pg.screenshot(path=str(SHOTS / ("%s_sales_account.png" % tag)))
            check("%s sales: no page errors after clicking around" % tag, not env.errors, "; ".join(env.errors[:3]))
            env.close()

            # ---- backend answers FORBIDDEN to everything: the page must not crash
            f = Fake(template); f.forbid_all = True; env = Env(br, f, "sales")
            env.page.goto(base_new + page + "#snapshot"); env.page.wait_for_timeout(3500)
            for t in TABS:
                env.page.evaluate("(()=>{const e=document.querySelector('.tab[data-tab=\"%s\"]');e&&getComputedStyle(e).display!=='none'&&e.click()})()" % t); env.page.wait_for_timeout(250)
            check("%s sales + every reply FORBIDDEN: no page errors" % tag, not env.errors, "; ".join(env.errors[:3]))
            env.page.screenshot(path=str(SHOTS / ("%s_sales_all_forbidden.png" % tag)))
            env.close()

        # ================= Generator =================
        for page in ["generator.html", "index.html"]:
            tag = "gen" if page == "generator.html" else "genclassic"
            ref = {}
            for ident in ["legacy-admin", "legacy-agent"]:
                f = Fake(template); env = Env(br, f, ident, old=True)
                no = "SEN/SC/NR/26-9001" if ident == "legacy-admin" else "SEN/SC/NR/26-9005"
                ref[ident] = (gen_grab(env, base_old, page, no), sorted(c["action"] for c in f.calls))
                env.close()
            for ident, refkey in [("admin", "legacy-admin"), ("legacy-admin", "legacy-admin"), ("agent", "legacy-agent")]:
                f = Fake(template); env = Env(br, f, ident)
                no = "SEN/SC/NR/26-9001" if refkey == "legacy-admin" else "SEN/SC/NR/26-9005"
                g = gen_grab(env, base_new, page, no)
                r = ref[refkey][0]
                r = dict(r, **{k: [x for x in r[k] if x != "Invoice"] for k in ("doctype", "gxdoc")})   # v13.47: Invoice is gone from Doc Type
                for k in ["paper", "doctype", "status", "statusValue", "gxdoc", "saveDb", "importJson"]:
                    check("%s %s: %s same as today" % (tag, ident, k), g[k] == r[k], "" if k == "paper" else "%s vs %s" % (g[k], r[k]))
                calls = sorted(c["action"] for c in f.calls if c["action"] != "auth_me")
                check("%s %s: same backend calls as today" % (tag, ident), calls == ref[refkey][1], "%s vs %s" % (calls, ref[refkey][1]))
                check("%s %s: no page errors / CSP violations" % (tag, ident), not env.errors and not env.csp(), "; ".join(env.errors[:3]) + str(env.csp()))
                if ident in USERS:
                    check("%s %s: requests carry sid and never a token" % (tag, ident), all(c["sid"] and not c["token"] for c in f.calls))
                env.page.screenshot(path=str(SHOTS / ("%s_%s.png" % (tag, ident))))
                if ident == "admin":
                    env.page.evaluate("openSettings()"); env.page.wait_for_timeout(200)
                    st = env.page.evaluate("({u:!!document.getElementById('s-gs-url'),t:!!document.getElementById('s-api-token'),a:document.getElementById('s-account').innerText})")
                    check("%s admin: Settings has no URL / token box, shows account" % tag, not st["u"] and not st["t"] and "Sign out" in st["a"], str(st))
                    env.page.screenshot(path=str(SHOTS / ("%s_admin_settings.png" % tag)))
                    # save still works and is confirmed
                    env.page.evaluate("closeSettings(); saveToSheets()"); env.page.wait_for_timeout(2500)
                    stamp = env.page.evaluate("(document.getElementById('save-stamp')||{}).textContent||''")
                    check("%s admin: Save Record confirmed" % tag, "Saved and confirmed" in stamp, stamp)
                env.close()

            # ---- Sales: load an open deal whose cost keys were deleted by the backend
            f = Fake(template); env = Env(br, f, "sales")
            g = gen_grab(env, base_new, page, "SEN/SC/NR/26-9001")
            pg = env.page
            check("%s sales: Agent Price List not offered" % tag, "Agent Price List" not in g["gxdoc"] and "Agent Price List:off:hidden" in g["doctype"], str(g["doctype"]) + str(g["gxdoc"]))
            check("%s sales: only 'Quotation Sent' selectable as status" % tag, [s for s in g["status"] if not s.endswith(":off")] == ["Quotation Sent"], str(g["status"]))
            check("%s sales: 'Save This Machine to DB' and 'Import JSON Files' hidden" % tag, not g["saveDb"] and not g["importJson"])
            bad = re.findall(r"\bNaN\b|\bundefined\b", g["bodyText"]) + re.findall(r"\bNaN\b|\bundefined\b", g["paper"])
            check("%s sales: contract without cost keys shows no NaN / undefined" % tag, not bad, str(bad[:5]))
            totals = pg.evaluate("(()=>{const t=document.getElementById('contract-paper').innerText;return /185,000/.test(t)})()")
            check("%s sales: total 185,000 printed on the paper" % tag, totals)
            check("%s sales: no page errors / CSP violations" % tag, not env.errors and not env.csp(), "; ".join(env.errors[:3]) + str(env.csp()))
            pg.screenshot(path=str(SHOTS / ("%s_sales_open_deal.png" % tag)))
            pg.evaluate("saveToSheets()"); pg.wait_for_timeout(2500)
            stamp = pg.evaluate("(document.getElementById('save-stamp')||{}).textContent||''")
            check("%s sales: open deal saves and is confirmed" % tag, "Saved and confirmed" in stamp, stamp)
            try:
                pg.evaluate("doPrint && 0")
            except Exception:
                pass
            # image picker: no delete buttons
            pg.evaluate("openImagePicker && openImagePicker()"); pg.wait_for_timeout(1200)
            dels = pg.evaluate("[...document.querySelectorAll('.img-pick-del')].filter(b=>b.offsetParent).length")
            n_imgs = pg.evaluate("document.querySelectorAll('.img-pick-del').length")
            check("%s sales: picker delete buttons hidden (%d present)" % (tag, n_imgs), n_imgs >= 1 and dels == 0, "visible=%s" % dels)
            pg.screenshot(path=str(SHOTS / ("%s_sales_picker.png" % tag)))
            env.close()
            # ---- Sales: a closed deal -> the save is refused and the stamp shows the backend's own reason (as text)
            f = Fake(template); f.save_refusal = dict(ok=False, code="FORBIDDEN", error=REASON); env = Env(br, f, "sales")
            g = gen_grab(env, base_new, page, "SEN/SC/NR/26-9003")
            pg = env.page
            check("%s sales: closed deal shows its status (Closed (Won))" % tag, g["statusValue"] == "Closed (Won)", g["statusValue"])

            def refused(silent=False):
                # a print / export save is only sent for a contract that was edited after loading -> edit one field first
                pg.evaluate("s => { const e = document.getElementById('save-stamp'); if (e) e.textContent = ''; if (s) document.getElementById('f-delivery').value += ' .'; saveToSheets(s); }", silent)
                pg.wait_for_timeout(2500)
                return pg.evaluate("() => { const e = document.getElementById('save-stamp'); return { t: e ? e.textContent : '', kids: e ? e.children.length : 0, ran: window.__xss || 0 }; }")

            s = refused()
            check("%s sales: refused save (FORBIDDEN + reason) shows the backend's reason" % tag, s["t"] == "\u274c Save failed: " + REASON, s["t"])
            pg.screenshot(path=str(SHOTS / ("%s_sales_closed_deal_save.png" % tag)))
            s = refused(True)
            check("%s sales: refused print / export save shows the backend's reason" % tag, s["t"] == "\u274c " + REASON, s["t"])
            f.save_refusal = dict(ok=False, code="FORBIDDEN")
            s = refused()
            check("%s sales: refused save (FORBIDDEN, no reason) says 'Not available for your account.'" % tag, s["t"] == "\u274c Save failed: Not available for your account.", s["t"])
            s = refused(True)
            check("%s sales: refused print / export save (no reason) says 'Not available for your account.'" % tag, s["t"] == "\u274c Not available for your account.", s["t"])
            f.save_refusal = dict(ok=False, code="FORBIDDEN", error=XSS)
            s = refused()
            check("%s sales: a reason containing HTML is shown as text and does not run" % tag, s["t"] == "\u274c Save failed: " + XSS and s["kids"] == 0 and s["ran"] == 0, str(s))
            check("%s sales: closed-deal save -> no page errors" % tag, not env.errors, "; ".join(env.errors[:3]))
            env.close()
            # ---- Admin opens a contract whose delivery text is HTML (saved by a sales / agent account): printed as text, never run
            for layout in ["machine", "parts"]:
                f = Fake(template)
                st = f.states["SEN/SC/NR/26-9001"]
                st.update(payCond="custom", payTermsText="", delivery=XSS)
                if layout == "parts":
                    st["machines"][0]["machineType"] = "parts"
                env = Env(br, f, "admin")
                gen_grab(env, base_new, page, "SEN/SC/NR/26-9001")
                r = env.page.evaluate("""() => { const p = document.getElementById('contract-paper');
                    const rows = [...p.querySelectorAll('tr')].filter(t => t.cells.length === 2 && t.cells[0].textContent.trim() === 'Term Of Payment');
                    return { ran: window.__xss || 0, imgs: p.querySelectorAll('img[src="x"]').length, n: rows.length,
                             term: rows.length ? rows[0].cells[1].textContent : null, kids: rows.length ? rows[0].cells[1].children.length : -1 }; }""")
                check("%s admin, %s layout: HTML in the delivery text does not run" % (tag, layout), r["ran"] == 0 and r["imgs"] == 0, str(r))
                check("%s admin, %s layout: Term Of Payment prints the delivery text as text" % (tag, layout), r["n"] == 1 and r["term"] == ": " + XSS and r["kids"] == 0, str(r))
                check("%s admin, %s layout: no page errors" % (tag, layout), not env.errors, "; ".join(env.errors[:3]))
                env.page.screenshot(path=str(SHOTS / ("%s_admin_delivery_html_%s.png" % (tag, layout))))
                env.close()
            # ---- A device that holds only the session id: locked like Sales until the profile arrives, then unlocked for the Admin
            locks = """() => ({
              doctype: [...document.getElementById('f-doctype').options].map(o => o.value + (o.disabled ? ':off' : '') + (o.hidden ? ':hidden' : '')),
              status: [...document.getElementById('f-status').options].map(o => o.value + (o.disabled ? ':off' : '')),
              gxdoc: [...document.querySelectorAll('#gx-doc button')].filter(b => b.offsetParent).map(b => b.dataset.v),
              ro: /\\bsen-ro\\b/.test(document.documentElement.className), admin: /\\bsen-role-admin\\b/.test(document.documentElement.className) })"""
            url = base_new + page + ("?classic=1" if page == "index.html" else "")
            f = Fake(template); env = Env(br, f, "admin")   # reference: an Admin whose profile is already on the device
            env.page.goto(url); env.page.wait_for_timeout(2500)
            want = env.page.evaluate(locks)
            env.close()
            f = Fake(template); f.hold_me = True; env = Env(br, f, "admin", profile=False)
            env.page.goto(url); env.page.wait_for_timeout(2500)
            early = env.page.evaluate(locks)
            check("%s admin, profile not on the device yet: starts locked like Sales" % tag,
                  early["ro"] and [s for s in early["status"] if not s.endswith(":off")] == ["Quotation Sent"] and "Agent Price List:off:hidden" in early["doctype"]
                  and "Agent Price List" not in early["gxdoc"] and len(f.held) >= 1, "%s held=%d" % (early, len(f.held)))
            f.release(); env.page.wait_for_timeout(1500)
            late = env.page.evaluate(locks)
            check("%s admin, profile arrives late: Contract Status and Agent Price List unlocked (same as a normal Admin page)" % tag,
                  late == want and late["admin"] and not late["ro"] and not any(":off" in x or ":hidden" in x for x in late["status"] + late["doctype"]), "%s vs %s" % (late, want))
            check("%s admin, profile arrives late: no page errors" % tag, not env.errors, "; ".join(env.errors[:3]))
            env.close()
            # ---- Sales (v13.44): an agent price list opens from the Library, is shown and printed, and cannot be changed or saved
            url = base_new + page + ("?classic=1" if page == "index.html" else "")
            view = """() => { const vis = e => !!(e && e.offsetParent); const q = s => document.querySelector(s); return {
              paper: document.getElementById('contract-paper').innerText, note: vis(document.getElementById('apl-ro-note')),
              inert: ['#tab-basic', '#tab-machine', '#tab-price', '#tab-extras', '#gx-doc', '#gx-s4 .gx-body'].map(s => q(s)).filter(Boolean).map(e => e.inert),
              save: [...document.querySelectorAll('[onclick="saveToSheets()"], .gx-export .ink')].map(b => b.disabled),
              doctype: document.getElementById('f-doctype').value, draft: Object.keys(localStorage).filter(k => k.indexOf('sen_autosave_draft') === 0), dirty: autosaveDirty }; }"""
            f = Fake(template); env = Env(br, f, "sales"); pg = env.page
            pg.goto(url); pg.wait_for_timeout(1500)
            pg.evaluate("openLibrary()"); pg.wait_for_timeout(900)
            pg.locator(".lib-item", has_text="SEN/Q/NR/26-0100").click(); pg.wait_for_timeout(2500)
            v = pg.evaluate(view)
            check("%s sales: price list opens from the Library with its prices" % tag, "Sen FX-TEST" in v["paper"] and "65,432" in v["paper"] and "3,210" in v["paper"] and v["doctype"] == "Agent Price List" and not env.errors, str(env.errors[:2]) + v["paper"][:200])
            check("%s sales: price list is view-only (form locked, Save off, note shown)" % tag, v["note"] and all(v["inert"]) and len(v["inert"]) >= 4 and all(v["save"]) and len(v["save"]) >= 1, str(v)[-300:])
            pg.screenshot(path=str(SHOTS / ("%s_sales_price_list.png" % tag)))
            n0, d0 = len(f.calls), len(env.dialogs)
            pg.evaluate("window.__printed = 0; window.print = () => { window.__printed++; }; 0")
            pg.evaluate("saveToSheets()"); pg.wait_for_timeout(300)
            check("%s sales: Save called anyway -> short message, nothing sent" % tag, any("view and print only" in m for m in env.dialogs[d0:]) and len(f.calls) == n0, str(env.dialogs[d0:]))
            d0 = len(env.dialogs); pg.evaluate("duplicateAsNew()")
            check("%s sales: Duplicate cannot make a new price list" % tag, any("view and print only" in m for m in env.dialogs[d0:]) and pg.evaluate("state.contractNo") == "SEN/Q/NR/26-0100")
            pg.evaluate("doPrint()"); pg.wait_for_timeout(600)
            for _ in range(4):   # file-name / pre-export dialogs of the page
                if pg.evaluate("window.__printed"):
                    break
                pg.evaluate("(() => { const b = [...document.querySelectorAll('button')].filter(x => x.offsetParent && /^\\W*(continue|print|print anyway|export anyway|continue anyway)/i.test(x.textContent.trim()) && !/doPrint/.test(x.getAttribute('onclick') || '') && !x.closest('.gx-export')); if (b.length) b[b.length - 1].click(); })()")
                pg.wait_for_timeout(700)
            check("%s sales: price list prints, print sends no save" % tag, pg.evaluate("window.__printed") == 1 and not any(c["action"] in ("save", "saveState") for c in f.calls), str([c["action"] for c in f.calls[n0:]]))
            pg.wait_for_timeout(5500); v = pg.evaluate(view)
            check("%s sales: viewing a price list writes no draft" % tag, v["draft"] == [] and not v["dirty"], str(v["draft"]))
            pg.evaluate("newContract()"); pg.wait_for_timeout(800); v = pg.evaluate(view)
            check("%s sales: New Contract afterwards is a normal, unlocked contract" % tag, v["doctype"] == "Sales Contract" and not any(v["inert"]) and not any(v["save"]) and not v["note"], str(v)[-300:])
            check("%s sales: price list -> no page errors / CSP" % tag, not env.errors and not env.csp(), "; ".join(env.errors[:3]))
            env.close()
            for ident in ["admin", "legacy-admin"]:
                f = Fake(template); env = Env(br, f, ident); pg = env.page
                pg.goto(url); pg.wait_for_timeout(1500)
                pg.evaluate("no => loadFromLibrary(no)", "SEN/Q/NR/26-0100"); pg.wait_for_timeout(2000); v = pg.evaluate(view)
                check("%s %s: price list stays editable" % (tag, ident), "65,432" in v["paper"] and not any(v["inert"]) and not any(v["save"]) and not v["note"], str(v)[-300:])
                env.close()
            f = Fake(template); f.hold_me = True; env = Env(br, f, "admin", profile=False); pg = env.page
            pg.goto(url); pg.wait_for_timeout(1500)
            pg.evaluate("no => loadFromLibrary(no)", "SEN/Q/NR/26-0100"); pg.wait_for_timeout(2000); v1 = pg.evaluate(view)
            f.release(); pg.wait_for_timeout(1000); v2 = pg.evaluate(view)
            check("%s admin, profile arrives late: price list locked, then unlocked" % tag, all(v1["inert"]) and not any(v2["inert"]) and not any(v2["save"]), "%s / %s" % (v1["inert"], v2["inert"]))
            env.close()
            # ---- the auto-saved draft belongs to the account that wrote it (one browser, several accounts)
            DRAFTS = "() => Object.keys(localStorage).filter(k => k.indexOf('sen_autosave_draft') === 0).sort().map(k => k + '=' + (JSON.parse(localStorage.getItem(k)).state.company || ''))"
            signin = """a => { ['sessionStorage', 'localStorage'].forEach(s => ['sen_sid', 'sen_sid_exp', 'sen_user', 'sen_api_token'].forEach(k => window[s].removeItem(k)));
              const st = window[a.role === 'admin' ? 'sessionStorage' : 'localStorage']; st.setItem('sen_sid', a.sid); st.setItem('sen_sid_exp', String(Date.now() + 3600e3)); st.setItem('sen_user', JSON.stringify(a.user)); }"""
            def as_user(env, ident):
                env.page.evaluate("typeof autosaveDirty !== 'undefined' && (autosaveDirty = false)"); env.page.evaluate(signin, dict(role=ident, sid={"admin": "SID-ADMIN", "sales": "SID-SALES"}[ident], user=USERS[ident]))
                n = len(env.dialogs); env.page.goto(url); env.page.wait_for_timeout(2200)
                return [m for m in env.dialogs[n:] if "auto-saved draft" in m], env.page.evaluate("state.company || ''")
            def type_company(env, name):
                env.page.evaluate("c => { document.getElementById('f-company').value = c; updatePreview(); performAutosave(); }", name); env.page.wait_for_timeout(300)
            f = Fake(template); env = Env(br, f, "none", extra_ls={"sen_autosave_draft": json.dumps(dict(ts="2026-12-20T00:00:00Z", contractNo="OLD", state=dict(template, company="Unlabelled Co")))}); pg = env.page
            pg.goto(url); pg.wait_for_timeout(1200)   # signed out: goes to login.html, where the session is put in place
            asked, co = as_user(env, "admin")
            check("%s draft: an old draft with no owner is not offered to a signed-in account, and stays" % tag, not asked and "sen_autosave_draft=Unlabelled Co" in pg.evaluate(DRAFTS), str(pg.evaluate(DRAFTS)))
            type_company(env, "Max Secret Co")
            asked, co = as_user(env, "sales")
            check("%s draft: another account on the same browser is not offered it" % tag, not asked and co != "Max Secret Co" and any("Max Secret Co" in x for x in pg.evaluate(DRAFTS)), "%s %s" % (asked, co))
            type_company(env, "Sales Own Co")
            check("%s draft: the second account's draft does not overwrite the first" % tag, [x.split("=")[1] for x in pg.evaluate(DRAFTS)].count("Max Secret Co") == 1 and any("Sales Own Co" in x for x in pg.evaluate(DRAFTS)), str(pg.evaluate(DRAFTS)))
            asked, co = as_user(env, "admin")
            check("%s draft: the first account is offered its own draft again" % tag, len(asked) == 1 and co == "Max Secret Co", "%s %s" % (asked, co))
            asked, co = as_user(env, "sales")
            check("%s draft: the second account is offered its own draft" % tag, len(asked) == 1 and co == "Sales Own Co", "%s %s" % (asked, co))
            env.close()
            f = Fake(template); env = Env(br, f, "legacy-admin", extra_ls={"sen_autosave_draft": json.dumps(dict(ts="2026-12-20T00:00:00Z", contractNo="OLD", state=dict(template, company="Unlabelled Co")))}); pg = env.page
            pg.goto(url); pg.wait_for_timeout(2200)
            type_company(env, "Key Device Co")
            check("%s draft: a page without an account works as before (same key)" % tag, any("auto-saved draft" in m for m in env.dialogs) and pg.evaluate(DRAFTS) == ["sen_autosave_draft=Key Device Co"], str(pg.evaluate(DRAFTS)))
            env.close()
            # ---- every reply FORBIDDEN
            f = Fake(template); f.forbid_all = True; env = Env(br, f, "sales")
            env.page.goto(base_new + page + ("?classic=1" if page == "index.html" else "")); env.page.wait_for_timeout(3500)
            env.page.evaluate("openLibrary && openLibrary()"); env.page.wait_for_timeout(800)
            env.page.evaluate("openMachineDB && openMachineDB()"); env.page.wait_for_timeout(800)
            check("%s sales + every reply FORBIDDEN: no page errors" % tag, not env.errors, "; ".join(env.errors[:3]))
            env.close()

        # ================= Today =================
        f = Fake(template); env = Env(br, f, "legacy-admin", old=True)
        env.page.goto(base_old + "today.html"); env.page.wait_for_timeout(3000)
        # today v1.7 changed two things on purpose (tests/today_test.py): the My pipeline / Hot deals numbers and the "Chase now" panel. Everything else stays the same.
        rest = "(()=>{const e=document.getElementById('body').cloneNode(true);e.querySelectorAll('.stats .st:nth-child(2),.stats .st:nth-child(3),.main>:first-child').forEach(x=>x.remove());return e.innerHTML})()"
        ref_today = norm(env.page.evaluate(rest)); ref_calls = sorted(c["action"] for c in f.calls)
        env.close()
        for ident in ["admin", "legacy-admin"]:
            f = Fake(template); env = Env(br, f, ident)
            env.page.goto(base_new + "today.html#numbers"); env.page.wait_for_timeout(3000)
            got = norm(env.page.evaluate(rest))
            check("today %s: same as today's page" % ident, got == ref_today and len(got) > 500)
            check("today %s: same calls, no errors / CSP" % ident, sorted(c["action"] for c in f.calls if c["action"] != "auth_me") == sorted(ref_calls + ["crm_fuDay", "crm_getTasks", "crm_leads"]) and not env.errors and not env.csp(), "; ".join(env.errors) + str(env.csp()))
            env.page.screenshot(path=str(SHOTS / ("today_%s.png" % ident)))
            env.close()
        for ident in ["sales", "agent"]:
            f = Fake(template); env = Env(br, f, ident)
            env.page.goto(base_new + "today.html#numbers"); env.page.wait_for_timeout(2000)
            txt = env.page.evaluate("(document.getElementById('sen-block')||{}).innerText||''")
            check("today %s: blocked with 'Not available for your account.'" % ident, "Not available for your account." in txt and not env.errors, txt[:80])
            env.page.screenshot(path=str(SHOTS / ("today_%s_blocked.png" % ident)))
            env.close()

        # ================= Quick inquiry =================
        for ident in ["admin", "sales", "legacy-admin"]:
            f = Fake(template); env = Env(br, f, ident)
            pg = env.page
            pg.goto(base_new + "quick-inquiry.html"); pg.wait_for_timeout(1500)
            ok = pg.evaluate("document.getElementById('conn').className") == "ok"
            pg.fill("#f-customer", "Test Customer"); pg.fill("#f-machine", "New Sen FX-330")
            pg.click("#submitBtn"); pg.wait_for_timeout(1500)
            done = pg.evaluate("!document.getElementById('done').classList.contains('hide')")
            add = [c for c in f.calls if c["action"] == "crm_addTask"]
            sess = ident in USERS
            check("quick-inquiry %s: connected, inquiry saved%s" % (ident, " with sid, no token" if sess else " with the old key"),
                  ok and done and len(add) == 1 and (add[0]["sid"] and not add[0]["token"] if sess else add[0]["token"]), str(add))
            check("quick-inquiry %s: no errors / CSP" % ident, not env.errors and not env.csp(), "; ".join(env.errors) + str(env.csp()))
            pg.screenshot(path=str(SHOTS / ("quick_inquiry_%s.png" % ident)))
            env.close()
        f = Fake(template); env = Env(br, f, "agent")
        env.page.goto(base_new + "quick-inquiry.html"); env.page.wait_for_timeout(1500)
        check("quick-inquiry agent: blocked", "Not available" in env.page.evaluate("(document.getElementById('sen-block')||{}).innerText||''"))
        env.close()

        # ================= sign-in rules =================
        for page in ["crm-c.html", "generator.html", "today.html", "quick-inquiry.html"]:
            f = Fake(template); env = Env(br, f, "none")
            env.page.goto(base_new + page); env.page.wait_for_timeout(1200)
            check("no session, no old key: %s -> login.html?next=" % page, "/login.html?next=" in env.page.url, env.page.url)
            env.close()
        f = Fake(template); env = Env(br, f, "legacy-admin", legacy_off=True)
        env.page.goto(base_new + "crm-c.html"); env.page.wait_for_timeout(1200)
        check("LEGACY_TOKEN_OK=false: old key is ignored -> login.html", "/login.html" in env.page.url and not any(c["token"] for c in f.calls), env.page.url)
        env.close()
        f = Fake(template); env = Env(br, f, "admin", extra_ls={"sen_api_token": TOKEN_ADMIN})
        env.page.goto(base_new + "crm-c.html#customers"); env.page.wait_for_timeout(2500)
        check("admin with session AND old key: no token sent (no CONFLICT)", f.calls and not any(c["token"] for c in f.calls) and not any(c["kind"] == "CONFLICT" for c in f.calls))
        env.close()
        f = Fake(template); env = Env(br, f, "sales", extra_ls={"sen_api_token": TOKEN_ADMIN})
        env.page.goto(base_new + "generator.html", wait_until="domcontentloaded"); env.page.wait_for_timeout(3000)
        left = env.page.evaluate("localStorage.getItem('sen_api_token')")
        check("sales device: old key removed from the device, never sent", left is None and not any(c["token"] for c in f.calls), str(left))
        env.close()
        # session expired at the backend -> back to sign-in
        f = Fake(template); f.sessions.pop("SID-SALES"); env = Env(br, f, "sales")
        env.page.goto(base_new + "crm-c.html"); env.page.wait_for_timeout(2000)
        check("backend says AUTH_REQUIRED -> login.html, session cleared", "/login.html" in env.page.url and env.page.evaluate("localStorage.getItem('sen_sid')") is None, env.page.url)
        env.close()
        br.close()

    n_fail = sum(1 for r in RESULTS if not r[1])
    print("\n%d checks, %d failed. Screenshots: %s" % (len(RESULTS), n_fail, SHOTS))
    (SHOTS / "results.json").write_text(json.dumps(RESULTS, indent=1, ensure_ascii=False), encoding="utf-8")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(2)
