"""Acceptance tests for package F2 (deals.html, team.html on auth.js) against a FAKE backend.

The fake backend intercepts every request to script.google.com and answers in the plan-12 contract format (section 5)
for auth_* and in the team_* shapes of backend v11.15-v11.19 (failures: {ok:false,error,code} or the team {error,partial,logId}).
Nothing real is called; no secrets are used. A session is put straight into browser storage, as login.html would.

Run:  python tests/auth_f2_test.py [screenshot_dir]
      python tests/auth_f2_test.py --fix-csp     -> rewrite the CSP hashes of deals.html / team.html, then exit
"""
import datetime, functools, http.server, json, os, pathlib, re, socketserver, sys, threading, time, traceback
from urllib.parse import urlparse, parse_qs

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import csp_hash  # noqa: E402  (F1's hash helper: same normalisation, same CSP rewrite)

F2_FILES = ["deals.html", "team.html"]


def fix_csp(check):
    stale = []
    for name in F2_FILES:
        p = ROOT / name
        raw = p.read_bytes().decode("utf-8")
        new = csp_hash.fixed(raw)
        if new != raw:
            stale.append(name)
            if not check:
                p.write_bytes(new.encode("utf-8"))
    return stale


if "--fix-csp" in sys.argv:
    print("updated: " + (", ".join(fix_csp(False)) or "nothing"))
    sys.exit(0)

from playwright.sync_api import sync_playwright  # noqa: E402

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SHOTS = pathlib.Path(ARGS[0] if ARGS else os.environ.get("AUTH_F2_SHOTS", ROOT / "tests" / "_shots_f2"))
SHOTS.mkdir(parents=True, exist_ok=True)
D1366 = {"viewport": {"width": 1366, "height": 900}}
D1920 = {"viewport": {"width": 1920, "height": 1080}}
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2,
         "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"}
XSS = '<img src=x onerror="window.__xss=1">'
ALL_PAGES = ["crm", "deals", "users", "generator", "today", "quickInquiry", "team", "agent"]
SALES_PAGES = ["crm", "deals", "generator", "quickInquiry", "team"]
LONG_NO = "26-3007-REVISION-B-AMENDED-FINAL2"
LONG_CO = "PTLABELINDONESIAJAYAMAKMURSENTOSAABADIPRINTINGPACKAGING Sdn Bhd"
UNSURE = "Not sure if it saved"
BUSY_MSG ="Someone else is saving this deal right now. Please wait a moment and try again."
MAX_MSG = "Max just updated this deal. Please try again in a few minutes."
PARTIAL_MSG = "Partly saved. Please ask Max (ref #77)."
TODAY = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).strftime("%Y-%m-%d")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_server():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def deal(no, co, item, cur, amt, status, days, date="2026-10-01"):
    return dict(contractNo=no, date=date, company=co, item=item, currency=cur, amount=amt, status=status, days=days)


class Fake:
    def __init__(self):
        self.calls, self.held, self.hold, self.force = [], [], set(), {}
        self.users = {
            "S-ADMIN": dict(uid="u1", name="Max", email="senlabelsinternational@gmail.com", method="google", role="admin", reps=[], agentId="", readOnly=False),
            "S-SALES": dict(uid="u4", name="Anise", email="anise@example.com", method="email", role="sales", reps=["Wilson"], agentId="", readOnly=False),
            "S-AGENT": dict(uid="u6", name="Manoel", email="manoel@example.com", method="google", role="agent", reps=[], agentId="manoel", readOnly=False),
        }
        self.deals = [
            deal("26-3001", "Acme Labels Sdn Bhd", "New Sen FX-450 6C (Japan Spec) Latest Model", "MYR", 1285000, "Quotation Sent", 45),
            deal("26-3002", "Agent Buyer Co", "New Sen FX-330 5C", "USD", "", "Sales Contract", 38),
            deal("26-3003", XSS, "Die-cut " + XSS, "MYR", 4200.5, "Quotation", 12),
            deal("26-3004", "Busy Print Sdn Bhd", "Anilox roller 400 LPI", "MYR", 3800, "Quotation Sent", 33),
            deal("26-3005", "Guarded Labels", "SRD-360", "MYR", 410000, "Quotation Sent", 8),
            deal("26-3006", "Half Done Packaging", "Plate cylinder", "MYR", 9000, "Quotation", 5),
            deal(LONG_NO, LONG_CO, LONG_CO + " machine with a very long description that keeps going", "MYR", 123456789.99, "Quotation", 2),
        ]
        self.closed = [deal("25-1281", "Acme Labels Sdn Bhd", "Old order", "MYR", 99000, "Closed (Won)", None, "2025-03-02")]
        self.actions = [dict(logId=50, time="2026-12-20T03:00:00.000Z", action="logDeal", contractNo="LD-0009", company="Old Customer", item="Service visit", amount="MYR 800", undone=False),
                        dict(logId=49, time="2026-12-19T03:00:00.000Z", action="lost", contractNo="26-2990", company="Agent Buyer Co", item="x", amount="USD ", undone=True)]
        self.prev = {}
        self.seq = 60
        self.rids = {}
        self.broken = {}         # action -> ["abort" | "html500" | "html200", ...] one per call

    def handle(self, route, request):
        url = urlparse(request.url)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        body = json.loads(request.post_data or "{}") if request.method == "POST" else {}
        action = q.get("action") if request.method == "GET" else body.get("action")
        self.calls.append(dict(method=request.method, action=action, query=q, body=body, ctype=request.headers.get("content-type", "")))
        if self.broken.get(action):          # Fable repro: no connection / Google error page / not JSON (nothing is saved)
            kind = self.broken[action].pop(0)
            if kind == "abort":
                route.abort("internetdisconnected")
            elif kind == "html500":
                route.fulfill(status=500, content_type="text/html", body="<html><body>Google Apps Script: Service unavailable</body></html>")
            else:
                route.fulfill(status=200, content_type="text/html", body="<!DOCTYPE html><title>Error</title>Sorry, unable to open the file at this time.")
            return
        reply = self.reply(request.method, action, q, body)
        if action in self.hold:
            self.held.append((route, reply))
            return
        route.fulfill(status=200, content_type="application/json", body=json.dumps(reply))

    def release(self):
        held, self.held = self.held, []
        for route, reply in held:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(reply))

    def mine(self):
        return [d for d in self.deals if d["days"] is not None and d["days"] >= 30 and d["company"] != XSS]

    def reply(self, method, action, q, b):
        if self.force.get(action):
            return self.force[action].pop(0)
        if "token" in q or "token" in b:
            return dict(ok=False, code="CONFLICT", error="Do not send a token with a session.")
        if "sid" in b:
            return dict(ok=False, code="BAD_REQUEST", error="sid belongs in the URL")
        assert "sid" not in q, "sid is reserved by Google (HTTP 400)"
        me = self.users.get(q.get("ses"))
        if not me:
            return dict(ok=False, code="AUTH_REQUIRED", error="Please sign in.")
        if action == "auth_me":
            pages = ALL_PAGES if me["role"] == "admin" else SALES_PAGES if me["role"] == "sales" else ["crm", "generator", "agent"]
            return dict(ok=True, user=me, exp=int(time.time() * 1000) + 3600e3, pages=pages)
        if action == "auth_logout":
            return dict(ok=True)
        if not action or not action.startswith("team_"):
            return dict(ok=False, code="BAD_REQUEST", error="Unknown action")
        if me["role"] == "agent":
            return dict(ok=False, code="FORBIDDEN", error="Not available for your account.")
        if action == "team_home":
            return dict(ok=True, name=me["name"], today=TODAY, total=len(self.mine()), mine=self.mine(), recent=list(self.deals), actions=list(self.actions))
        if action == "team_recent":
            return dict(ok=True, actions=list(self.actions))
        if action == "team_search":
            s = str(b.get("q", "")).strip().lower()
            if len(s) < 3:
                return dict(error="Type at least 3 letters or digits.")
            return dict(ok=True, deals=[d for d in self.deals + self.closed if s in d["company"].lower() or s in d["contractNo"].lower()])
        if action == "team_mark":
            no, o = b.get("contractNo"), b.get("outcome")
            if not b.get("requestId"):
                return dict(error="Missing request id. Please reload the page.")
            if b["requestId"] in self.rids:
                return self.rids[b["requestId"]]
            if no == "26-3004":
                return dict(ok=False, code="BUSY", error=BUSY_MSG)
            if no == "26-3005":
                return dict(error=MAX_MSG)                      # legacy team_* failure shape (no code)
            if no == "26-3006":
                self.actions.insert(0, dict(logId=77, time="2026-12-21T03:00:00.000Z", action="partly saved", contractNo=no, company="Half Done Packaging", item="Plate cylinder", amount="MYR 9000", undone=False))
                return dict(error=PARTIAL_MSG, logId=77, partial=True)
            d = next((x for x in self.deals if x["contractNo"] == no), None)
            if not d:
                return dict(error="Contract not found.")
            if o == "signed" and (not re.match(r"^\d{4}-\d{2}-\d{2}$", str(b.get("signedDate", ""))) or b.get("deposit") not in (True, False)):
                return dict(error="Please choose whether the deposit was received.")
            self.seq += 1
            amount = "" if d["amount"] == "" else d["currency"] + " " + str(d["amount"])
            self.actions.insert(0, dict(logId=self.seq, time="2026-12-21T04:00:00.000Z", action=o, contractNo=no, company=d["company"], item=d["item"], amount=amount, undone=False))
            self.prev[self.seq] = (d, d["status"], d["days"])
            if o == "touched":
                d["days"] = 0
            else:
                d["status"] = "Closed (Won)" if o == "signed" else "Lost"
                self.deals.remove(d)
            r = dict(ok=True, contractNo=no, status=d["status"], logId=self.seq)
            self.rids[b["requestId"]] = r
            return r
        if action == "team_undo":
            lid = b.get("logId")
            a = next((x for x in self.actions if x["logId"] == lid), None)
            if not a or a["undone"]:
                return dict(error="Nothing to undo.")
            a["undone"] = True
            if self.prev.get(lid):
                d, st, days = self.prev.pop(lid)
                d["status"], d["days"] = st, days
                if d not in self.deals:
                    self.deals.insert(0, d)
                return dict(ok=True, contractNo=d["contractNo"], status=st)
            return dict(ok=True, contractNo=a["contractNo"], status="")
        if action == "team_logDeal":
            self.seq += 1
            self.actions.insert(0, dict(logId=self.seq, time="2026-12-21T05:00:00.000Z", action="logDeal", contractNo="LD-0010", company=b["customer"], item=b.get("item", ""),
                                        amount=b["currency"] + " " + b["amount"], undone=False))
            self.prev[self.seq] = None
            return dict(ok=True, id="LD-0010", logId=self.seq)
        return dict(ok=False, code="BAD_REQUEST", error="Unknown action " + str(action))


class Env:
    def __init__(self, browser, base, ctx_opts, sid="S-SALES", remember=True):
        self.ctx = browser.new_context(**ctx_opts)
        self.fake = Fake()
        self.base = base
        self.console = []
        self.ctx.route("https://script.google.com/**", self.fake.handle)
        self.ctx.route("https://fonts.googleapis.com/**", lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        self.page = self.ctx.new_page()
        self.page.on("console", lambda m: self.console.append(m.text))
        self.page.on("pageerror", lambda e: self.console.append("PAGEERROR " + str(e)))
        if sid:
            user = self.fake.users[sid]
            store = "localStorage" if (remember and user["role"] != "admin") else "sessionStorage"
            self.page.goto(base + "/privacy.html")
            self.page.evaluate("""([s, sid, exp, user]) => { window[s].setItem('sen_sid', sid); window[s].setItem('sen_sid_exp', exp); window[s].setItem('sen_user', user); }""",
                               [store, sid, str(int(time.time() * 1000) + 3600e3), json.dumps(user)])

    def open(self, page, wait=True):
        self.page.goto(self.base + "/" + page)
        if wait:
            self.page.wait_for_selector("#mine table, #mine .empty:not(:has-text('Loading'))" if page.startswith("deals") else "#mine .deal")

    def storage(self):
        return self.page.evaluate("""() => { const o = {}; for (const s of ['localStorage','sessionStorage']) { o[s] = {};
            for (let i = 0; i < window[s].length; i++) { const k = window[s].key(i); o[s][k] = window[s].getItem(k); } } return o; }""")

    def csp_errors(self):
        return [c for c in self.console if "Content Security Policy" in c or "Content-Security-Policy" in c or "PAGEERROR" in c]

    def calls(self, action):
        return [c for c in self.fake.calls if c["action"] == action]

    def no_hscroll(self):
        sw = self.page.evaluate("document.documentElement.scrollWidth"); vw = self.page.evaluate("innerWidth")
        assert sw <= vw, "horizontal scroll %s > %s" % (sw, vw)

    def close(self):
        assert not self.page.evaluate("window.__xss === 1"), "XSS payload ran"
        self.ctx.close()


def check_wire(fake):
    """Contract 5.1: sid only in the URL, never a token, POST is text/plain JSON."""
    for c in fake.calls:
        assert "token" not in c["query"] and "token" not in c["body"], c
        assert "sid" not in c["body"], c
        assert c["query"].get("ses"), c
        if c["method"] == "POST":
            assert c["ctype"].startswith("text/plain"), c


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def shot(env, name):
    env.page.wait_for_timeout(250)
    env.page.screenshot(path=str(SHOTS / name), full_page=True)


def row(env, box, no):
    return env.page.locator("#%s tr[data-no='%s']" % (box, no))


# ---------------------------------------------------------------- deals.html (desktop)
@test
def deals_renders_desktop(browser, base):
    for opts, tag in ((D1366, "1366"), (D1920, "1920")):
        env = Env(browser, base, opts)
        env.open("deals.html")
        assert env.page.inner_text("#who") == "anise@example.com"
        tabs = env.page.locator("#nav a").all_inner_texts()
        assert tabs == ["CRM", "Deals", "Quick inquiry"], tabs
        assert env.page.get_attribute("#nav a.active", "href") == "deals.html"
        assert row(env, "mine", "26-3001").count() == 1 and row(env, "recent", "26-3006").count() == 1
        r1 = row(env, "recent", "26-3001").inner_text()
        assert "MYR 1,285,000" in r1 and "Acme Labels" in r1 and "Quotation Sent" in r1 and "45 days" in r1, r1
        assert row(env, "recent", "26-3002").locator("td.amt").inner_text() == "—"
        assert XSS in row(env, "recent", "26-3003").inner_text()            # shown as text
        assert row(env, "recent", "26-3001").locator("button").all_inner_texts() == ["Signed", "Lost", "Still talking"]
        assert "Hi Anise" in env.page.inner_text("#hello")
        assert env.page.locator("#mylog tr[data-log='49']").inner_text().count("—") == 1   # agent action amount "USD " -> —
        env.no_hscroll()
        shot(env, "deals_desktop_%s.png" % tag)
        assert not env.csp_errors(), env.csp_errors()
        check_wire(env.fake)
        env.close()


@test
def deals_one_click_lost_optimistic_then_undo(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.fake.hold = {"team_mark"}
    row(env, "recent", "26-3001").locator("button", has_text="Lost").click()
    env.page.wait_for_function("() => document.querySelector(\"#recent tr[data-no='26-3001']\").innerText.includes('Lost (saving')")
    assert env.page.locator("#recent tr[data-no='26-3004'] button").first.is_disabled(), "other buttons must lock while saving"
    shot(env, "deals_saving_1366.png")
    env.fake.hold = set(); env.fake.release()
    env.page.wait_for_selector("#recent tr[data-no='26-3001']", state="detached")
    assert row(env, "mine", "26-3001").count() == 0
    body = env.calls("team_mark")[0]["body"]
    assert body["contractNo"] == "26-3001" and body["outcome"] == "lost" and re.match(r"^r[0-9a-f]{24}$", body["requestId"]), body
    assert "Saved: Lost" in env.page.inner_text("#toast")
    first = env.page.locator("#mylog tbody tr").first
    assert "Lost" in first.inner_text() and "26-3001" in first.inner_text()
    assert not env.page.locator("#recent tr[data-no='26-3004'] button").first.is_disabled()
    shot(env, "deals_saved_1366.png")
    first.locator("button", has_text="Undo").click()
    env.page.wait_for_selector("#recent tr[data-no='26-3001']")
    assert "Quotation Sent" in row(env, "recent", "26-3001").inner_text()
    assert row(env, "mine", "26-3001").count() == 1, "an undone deal goes back to My deals too"
    assert "Lost (undone)" in env.page.locator("#mylog tbody tr").first.inner_text()
    assert env.calls("team_undo")[0]["body"]["logId"] == 61
    check_wire(env.fake)
    assert not env.csp_errors(), env.csp_errors()
    env.close()


@test
def deals_still_talking_resets_days(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    row(env, "mine", "26-3001").locator("button", has_text="Still talking").click()
    env.page.wait_for_selector("#mine tr[data-no='26-3001']", state="detached")
    assert "0 days" in row(env, "recent", "26-3001").inner_text()
    assert env.calls("team_mark")[0]["body"]["outcome"] == "touched"
    env.close()


@test
def deals_signed_asks_date_and_deposit(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    row(env, "recent", "26-3002").locator("button", has_text="Signed").click()
    env.page.wait_for_selector("#recent tr.sign-ed")
    assert env.page.input_value("#sd") == TODAY
    shot(env, "deals_signed_form_1366.png")
    env.page.click("#sd-yes")
    env.page.wait_for_selector("#recent tr[data-no='26-3002']", state="detached")
    body = env.calls("team_mark")[0]["body"]
    assert body["outcome"] == "signed" and body["signedDate"] == TODAY and body["deposit"] is True, body
    assert "—" in env.page.locator("#mylog tbody tr").first.inner_text(), "an action without an amount shows a dash in My recent actions"
    # cancel closes the form without saving
    row(env, "recent", "26-3001").locator("button", has_text="Signed").click()
    env.page.wait_for_selector("#recent tr.sign-ed")
    env.page.locator("#recent tr.sign-ed button", has_text="Cancel").click()
    assert env.page.locator("tr.sign-ed").count() == 0 and len(env.calls("team_mark")) == 1
    env.close()


@test
def deals_failures_roll_back(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    row(env, "recent", "26-3004").locator("button", has_text="Lost").click()      # BUSY (contract code)
    env.page.wait_for_selector("#recent tr[data-no='26-3004'] .err-line")
    t = row(env, "recent", "26-3004").inner_text()
    assert "Someone else is saving" in t and "Quotation Sent" in t and "saving…" not in t, t
    assert "NOT saved" in env.page.inner_text("#toast")
    shot(env, "deals_busy_1366.png")
    row(env, "recent", "26-3005").locator("button", has_text="Still talking").click()   # legacy {error} shape
    env.page.wait_for_selector("#recent tr[data-no='26-3005'] .err-line")
    assert "Max just updated this deal" in row(env, "recent", "26-3005").inner_text()
    n_recent = len(env.calls("team_recent"))
    row(env, "recent", "26-3006").locator("button", has_text="Lost").click()          # partly saved
    env.page.wait_for_selector("#recent tr[data-no='26-3006'] .err-line")
    assert "My recent actions" in row(env, "recent", "26-3006").inner_text()
    env.page.wait_for_selector("#mylog tr[data-log='77']")
    assert "Partly saved - ask Max" in env.page.inner_text("#mylog tr[data-log='77']")
    assert len(env.calls("team_recent")) == n_recent + 1
    # the retry of a failed deal re-uses its requestId (server never saves twice)
    r1 = [c["body"]["requestId"] for c in env.calls("team_mark") if c["body"]["contractNo"] == "26-3004"]
    row(env, "recent", "26-3004").locator("button", has_text="Lost").click()
    env.page.wait_for_timeout(400)
    r2 = [c["body"]["requestId"] for c in env.calls("team_mark") if c["body"]["contractNo"] == "26-3004"]
    assert len(r2) == 2 and r2[0] == r2[1] == r1[0], r2
    env.close()


@test
def deals_search(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.page.fill("#q", "ac")
    env.page.press("#q", "Enter")
    assert "at least 3" in env.page.inner_text("#results")
    env.page.fill("#q", "acme")
    env.page.wait_for_selector("#results table")
    nos = env.page.locator("#results tr[data-no]").evaluate_all("rs => rs.map(r => r.dataset.no)")
    assert nos == ["26-3001", "25-1281"], nos
    shot(env, "deals_search_1366.png")
    env.page.fill("#q", "agent buyer"); env.page.press("#q", "Enter")
    env.page.wait_for_selector("#results tr[data-no='26-3002']")
    assert env.page.inner_text("#results tr[data-no='26-3002'] td.amt") == "—"
    env.page.click("#q-clear")
    assert env.page.is_hidden("#sec-results")
    assert env.calls("team_search")[-1]["body"]["q"] == "agent buyer"
    env.close()


@test
def deals_log_a_deal(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.page.click("#lg-open")
    env.page.click("#lg-save")
    assert "customer" in env.page.inner_text("#lg-msg")
    env.page.fill("#lg-cust", "New Shop " + XSS); env.page.fill("#lg-amt", "1250.00"); env.page.fill("#lg-cur", "usd")
    env.page.fill("#lg-item", "Anilox roller"); env.page.fill("#lg-inv", "INV-9")
    env.page.click("#lg-save")
    env.page.wait_for_selector("#lg-msg .msg.ok")
    assert "Saved (LD-0010)" in env.page.inner_text("#lg-msg")
    b = env.calls("team_logDeal")[0]["body"]
    assert b["customer"] == "New Shop " + XSS and b["amount"] == "1250.00" and b["currency"] == "USD" and b["invoiceNo"] == "INV-9" and b["date"] == "" and b["requestId"], b
    assert "Logged deal" in env.page.locator("#mylog tbody tr").first.inner_text()
    shot(env, "deals_logdeal_1366.png")
    env.page.locator("#lg-msg button", has_text="Undo").click()
    env.page.wait_for_selector("#lg-msg :text('Undone.')")
    assert env.calls("team_undo")[0]["body"]["logId"] == 61
    env.close()


@test
def deals_kept_list_shows_at_once_and_logout_clears(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    st = env.storage()
    assert "sen_sid" in st["localStorage"], "this sales session was remembered"
    assert "sen_team_home" not in st["localStorage"], "the kept list never goes to localStorage, even with Remember me"
    assert json.loads(st["sessionStorage"]["sen_team_home"])["tag"] == "u4"
    env.fake.hold = {"team_home"}
    env.page.goto(base + "/deals.html")
    env.page.wait_for_selector("#recent tr[data-no='26-3001']")
    assert "refreshing" in env.page.inner_text("#stale")
    env.fake.hold = set(); env.fake.release()
    env.page.wait_for_selector("#stale", state="hidden")
    env.page.click("#btn-signout")
    env.page.wait_for_url(re.compile(r"/login\.html"))
    st = env.storage()
    assert not any(k in ("sen_sid", "sen_sid_exp", "sen_user", "sen_team_home") for s in st.values() for k in s), st
    assert env.calls("auth_logout")
    env.close()


@test
def deals_admin_keeps_copy_in_session_storage(browser, base):
    env = Env(browser, base, D1920, sid="S-ADMIN")
    env.open("deals.html")
    st = env.storage()
    assert "sen_team_home" in st["sessionStorage"] and "sen_team_home" not in st["localStorage"], st
    assert "Users" in env.page.locator("#nav a").all_inner_texts()
    env.close()


@test
def deals_and_team_blocked_for_agent_and_signed_out(browser, base):
    env = Env(browser, base, D1366, sid="S-AGENT")
    env.open("deals.html", wait=False)
    env.page.wait_for_selector("#blocked:not([hidden])")
    assert "Not available for your account." in env.page.inner_text("#blocked")
    assert not env.calls("team_home")
    shot(env, "deals_agent_blocked_1366.png")
    env.page.goto(base + "/team.html")
    env.page.wait_for_selector("#nokey-title:has-text('Not available')")
    assert env.page.is_hidden("#app") and not env.calls("team_home")
    env.close()
    env = Env(browser, base, D1366, sid=None)
    env.page.goto(base + "/deals.html")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=deals\.html"))
    env.close()


@test
def deals_expired_session_goes_to_sign_in(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.fake.force["team_mark"] = [dict(ok=False, code="AUTH_EXPIRED", error="Session expired.")]
    row(env, "recent", "26-3001").locator("button", has_text="Lost").click()
    env.page.wait_for_url(re.compile(r"/login\.html\?next=deals\.html&msg=expired"))
    st = env.storage()
    assert not any(k in ("sen_sid", "sen_team_home") for s in st.values() for k in s), st
    env.close()


def no_overlap(env, sel):
    """No two cells of one row (or children of one card) cover each other: long names and contract numbers wrap, never pile up."""
    bad = env.page.evaluate("""(sel) => { const out = [];
        for (const r of document.querySelectorAll(sel)) {
          const cs = [...r.children].map(c => c.getBoundingClientRect()).filter(b => b.width && b.height);
          for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++) {
            const a = cs[i], b = cs[j], w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
            if (w > 1 && h > 1) out.push([r.dataset.no || r.className, i, j]); } }
        return out; }""", sel)
    assert not bad, bad


@test
def deals_long_names_no_overlap(browser, base):
    for opts, tag in ((D1366, "1366"), ({"viewport": {"width": 720, "height": 900}}, "720")):
        env = Env(browser, base, opts)
        env.open("deals.html")
        assert row(env, "recent", LONG_NO).count() == 1
        no_overlap(env, "#recent tr[data-no]")
        env.no_hscroll()
        shot(env, "deals_longnames_%s.png" % tag)
        env.close()


@test
def deals_narrow_screen_goes_to_team(browser, base):
    env = Env(browser, base, PHONE)
    env.page.goto(base + "/deals.html")
    env.page.wait_for_url(re.compile(r"/team\.html$"))
    env.page.wait_for_selector("#mine .deal")
    no_overlap(env, ".d-top")
    env.no_hscroll()
    shot(env, "deals_phone390_redirected_to_team.png")
    env.close()


# ---------------------------------------------------------------- Fable repro: unclear answers, late answers, refusals
@test
def deals_network_and_bad_reply_are_not_sure(browser, base):
    for kind in ("abort", "html500", "html200"):
        env = Env(browser, base, D1366)
        env.open("deals.html")
        env.fake.broken["team_mark"] = [kind]
        row(env, "recent", "26-3001").locator("button", has_text="Lost").click()
        env.page.wait_for_selector("#recent tr[data-no='26-3001'] .err-line")
        t = row(env, "recent", "26-3001").inner_text()
        assert UNSURE in t and "click again" in t and "NOT saved" not in t and "Lost (not sure if saved)" in t, (kind, t)
        assert "NOT saved" not in env.page.inner_text("#toast")
        btns = row(env, "recent", "26-3001").locator("button")
        assert [btns.nth(i).is_disabled() for i in range(3)] == [True, False, True], "only the same button while not sure"
        assert not row(env, "recent", "26-3004").locator("button").first.is_disabled()
        if kind == "abort":
            shot(env, "deals_not_sure_1366.png")
        row(env, "recent", "26-3001").locator("button", has_text="Lost").click()      # retry: same requestId, now saved
        env.page.wait_for_selector("#recent tr[data-no='26-3001']", state="detached")
        rids = [c["body"]["requestId"] for c in env.calls("team_mark")]
        assert len(rids) == 2 and rids[0] == rids[1], rids
        assert "Saved: Lost" in env.page.inner_text("#toast")
        env.close()


@test
def deals_late_success_after_timeout_is_applied(browser, base):
    env = Env(browser, base, D1366)
    env.page.clock.install()
    env.open("deals.html")
    env.fake.hold = {"team_mark"}
    row(env, "recent", "26-3001").locator("button", has_text="Lost").click()
    env.page.wait_for_function("() => document.querySelector(\"#recent tr[data-no='26-3001']\").innerText.includes('saving')")
    env.page.clock.run_for(46000)
    env.page.wait_for_selector("#recent tr[data-no='26-3001'] .err-line")
    assert UNSURE in row(env, "recent", "26-3001").inner_text()
    assert not row(env, "recent", "26-3004").locator("button").first.is_disabled(), "other deals usable while not sure"
    env.fake.hold = set(); env.fake.release()                                      # the answer arrives late
    env.page.wait_for_selector("#recent tr[data-no='26-3001']", state="detached")
    assert "Saved: Lost" in env.page.inner_text("#toast")
    assert "Lost" in env.page.locator("#mylog tbody tr").first.inner_text()
    env.close()


@test
def deals_refusal_keeps_search_results_and_refreshes(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.page.fill("#q", "busy"); env.page.press("#q", "Enter")
    env.page.wait_for_selector("#results tr[data-no='26-3004']")
    homes = len(env.calls("team_home"))
    env.page.locator("#results tr[data-no='26-3004'] button", has_text="Lost").click()
    env.page.wait_for_selector("#results tr[data-no='26-3004'] .err-line")
    assert "NOT saved" in env.page.inner_text("#results tr[data-no='26-3004']")
    assert env.page.is_visible("#sec-results") and env.page.locator("#results tr[data-no]").count() == 1, "search results stay"
    env.page.wait_for_timeout(300)
    assert len(env.calls("team_home")) == homes + 1, "BUSY refreshes the lists once"
    row(env, "recent", "26-3005").locator("button", has_text="Lost").click()
    env.page.wait_for_selector("#recent tr[data-no='26-3005'] .err-line")
    env.page.wait_for_timeout(300)
    assert len(env.calls("team_home")) == homes + 2, "'Max just updated' refreshes the lists once"
    assert "Max just updated" in row(env, "recent", "26-3005").inner_text()
    env.close()


@test
def deals_signed_future_date_refused(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    row(env, "recent", "26-3001").locator("button", has_text="Signed").click()
    env.page.fill("#sd", "2099-01-01")
    env.page.click("#sd-yes")
    env.page.wait_for_selector("#recent tr[data-no='26-3001'] .err-line")
    assert "future" in row(env, "recent", "26-3001").inner_text()
    assert not env.calls("team_mark")
    env.close()


@test
def deals_log_form_change_gets_new_request_id(browser, base):
    env = Env(browser, base, D1366)
    env.open("deals.html")
    env.page.click("#lg-open")
    env.page.fill("#lg-cust", "Shop A"); env.page.fill("#lg-amt", "100")
    env.fake.broken["team_logDeal"] = ["abort", "abort"]
    env.page.click("#lg-save")
    env.page.wait_for_selector("#lg-msg :text('%s')" % UNSURE)
    env.page.click("#lg-save")                                   # unchanged: same requestId
    env.page.wait_for_selector("#lg-msg :text('%s')" % UNSURE)
    env.page.fill("#lg-amt", "200")                              # changed: new requestId
    env.page.click("#lg-save")
    env.page.wait_for_selector("#lg-msg .msg.ok")
    rids = [c["body"]["requestId"] for c in env.calls("team_logDeal")]
    assert len(rids) == 3 and rids[0] == rids[1] != rids[2], rids
    env.close()


# ---------------------------------------------------------------- team.html (phone)
@test
def team_phone_signs_in_with_session(browser, base):
    env = Env(browser, base, PHONE)
    env.page.evaluate("localStorage.setItem('sen_team_key','a'.repeat(48)); localStorage.setItem('sen_team_url','https://script.google.com/macros/s/OLDOLDOLDOLDOLDOLDOLDOLD/exec')")
    env.page.goto(base + "/team.html#k=" + "b" * 48 + "&u=x")
    env.page.wait_for_selector("#mine .deal")
    assert "#" not in env.page.url, env.page.url
    st = env.storage()["localStorage"]
    assert "sen_team_key" not in st and "sen_team_url" not in st, st
    assert env.page.inner_text("#hello") == "Hi Anise"
    agent = env.page.locator("#recent .deal", has_text="Agent Buyer Co")
    assert "—" in agent.inner_text()
    env.no_hscroll()
    shot(env, "team_phone390.png")
    env.page.locator("#mine .deal", has_text="Acme Labels").click()
    env.page.click("#choices button[data-o='lost']")
    env.page.click("#f-lost button[type=submit]")
    env.page.wait_for_selector("#p-msg .notice.ok")
    assert "Saved: Lost" in env.page.inner_text("#p-msg")
    shot(env, "team_saved_phone390.png")
    env.page.click("#p-close")
    assert env.page.locator("#recent .deal", has_text="Acme Labels").count() == 0
    env.page.locator("#recent .deal", has_text="Busy Print").click()
    env.page.click("#choices button[data-o='touched']")
    env.page.click("#f-touched button[type=submit]")
    env.page.wait_for_selector("#p-msg .notice.err")
    assert "Someone else is saving" in env.page.inner_text("#p-msg")
    env.page.click("#p-close")
    check_wire(env.fake)
    assert not env.csp_errors(), env.csp_errors()
    env.page.click("#signout")
    env.page.wait_for_url(re.compile(r"/login\.html"))
    st = env.storage()
    assert not any(k in ("sen_sid", "sen_sid_exp", "sen_user", "sen_team_home") for s in st.values() for k in s), st
    env.close()


@test
def team_phone_not_sure_then_same_choice_only(browser, base):
    env = Env(browser, base, PHONE)
    env.open("team.html")
    env.fake.broken["team_mark"] = ["html200"]
    env.page.locator("#recent .deal", has_text="Acme Labels").click()
    env.page.click("#choices button[data-o='lost']")
    env.page.click("#f-lost button[type=submit]")
    env.page.wait_for_selector("#p-msg .notice.err")
    t = env.page.inner_text("#p-msg")
    assert UNSURE in t and "tap again" in t and "NOT saved" not in t, t
    assert "Lost (not sure if saved)" in env.page.locator("#recent .deal", has_text="Acme Labels").inner_text()
    shot(env, "team_not_sure_phone390.png")
    env.page.click("#choices button[data-o='touched']")                # another choice is refused while not sure
    assert "Waiting for the answer" in env.page.inner_text("#p-msg") and env.page.is_hidden("#f-touched")
    env.page.click("#p-close")
    env.page.locator("#recent .deal", has_text="Acme Labels").click()  # reopened: the same choice keeps its requestId
    env.page.click("#choices button[data-o='lost']")
    env.page.click("#f-lost button[type=submit]")
    env.page.wait_for_selector("#p-msg .notice.ok")
    rids = [c["body"]["requestId"] for c in env.calls("team_mark")]
    assert len(rids) == 2 and rids[0] == rids[1], rids
    st = env.storage()
    assert "sen_team_home" in st["sessionStorage"] and "sen_team_home" not in st["localStorage"], st
    env.close()


@test
def team_phone_old_link_in_open_tab_is_wiped(browser, base):
    env = Env(browser, base, PHONE)
    env.open("team.html")
    env.page.evaluate("localStorage.setItem('sen_team_key','a'.repeat(48)); location.hash = 'k=' + 'b'.repeat(48) + '&u=x'")
    env.page.wait_for_function("() => !location.hash && localStorage.getItem('sen_team_key') === null")
    env.close()


@test
def team_phone_signed_out_goes_to_sign_in(browser, base):
    env = Env(browser, base, PHONE, sid=None)
    env.page.goto(base + "/team.html")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=team\.html"))
    env.close()


@test
def static_rules(browser, base):
    for name in F2_FILES:
        src = (ROOT / name).read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            assert bad not in src, (name, bad)
        assert not re.search(r"\son[a-z]+=", re.sub(r"<script>.*?</script>", "", src, flags=re.S)), "inline handler in " + name
        assert not re.search(r'\sstyle="', src), "style attribute in " + name
        assert "sen_api_token" not in src and "token=" not in src, "old key in " + name
        assert '<script src="auth.js"></script>' in src
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', src).group(1)
        assert "default-src 'none'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp and "base-uri 'none'" in csp, csp
        assert re.search(r"connect-src https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/ https://script\.googleusercontent\.com;", csp), csp
        assert csp.endswith(";"), "CSP must end with a semicolon"
    stale = fix_csp(True)
    assert not stale, "CSP hashes stale: %s (run tests/auth_f2_test.py --fix-csp)" % stale


def main():
    srv, base = start_server()
    failed = 0
    only = os.environ.get("ONLY")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for fn in TESTS:
            if only and only not in fn.__name__:
                continue
            try:
                fn(browser, base)
                print("PASS", fn.__name__)
            except Exception:
                failed += 1
                print("FAIL", fn.__name__)
                traceback.print_exc()
        browser.close()
    srv.shutdown()
    print("\n%d passed, %d failed (screenshots: %s)" % (len(TESTS) - failed, failed, SHOTS))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
