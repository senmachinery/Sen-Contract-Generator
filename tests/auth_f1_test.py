"""Acceptance tests for package F1 (auth.js, login.html, users.html) against a FAKE backend.

The fake backend intercepts every request to script.google.com and answers in the plan-12 contract
format (section 5). Google's sign-in page is faked by a redirect back to login.html with a test
id_token. Nothing real is called; no secrets are used.

Run:  python tests/auth_f1_test.py [screenshot_dir]
"""
import functools, http.server, json, os, pathlib, re, socketserver, sys, threading, time, traceback
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("AUTH_F1_SHOTS", ROOT / "tests" / "_shots"))
SHOTS.mkdir(parents=True, exist_ok=True)
DESKTOP = {"viewport": {"width": 1366, "height": 900}}
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2,
         "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"}
WHATSAPP_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 WhatsApp/24.12.1"
XSS = '<img src=x onerror="window.__xss=1">'
ALL_PAGES = ["crm", "deals", "users", "generator", "today", "quickInquiry", "team", "agent"]
SALES_PAGES = ["crm", "deals", "generator", "quickInquiry", "team"]


# ---------------------------------------------------------------- local static server
APP_DIR = "/Sen-Contract-Generator"     # served like GitHub Pages: senmachinery.github.io/Sen-Contract-Generator/
PROD_REDIRECT = "https://senmachinery.github.io/Sen-Contract-Generator/login.html"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def translate_path(self, path):
        # Only the repo, and only under /Sen-Contract-Generator/ (anything else 404s).
        if not path.startswith(APP_DIR + "/"):
            return str(ROOT / "__no_such_file__")
        return super().translate_path(path[len(APP_DIR):])


def start_server():
    handler = functools.partial(Quiet, directory=str(ROOT))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1] + APP_DIR


# ---------------------------------------------------------------- fake backend (contract section 5)
class Fake:
    def __init__(self):
        now = int(time.time() * 1000)
        self.calls = []
        self.force = {}          # action -> list of replies to return first (one per call)
        self.nonces = set()
        self.sessions = {}       # sid -> uid
        self.users = {
            "u1": dict(uid="u1", name="Max", email="senlabelsinternational@gmail.com", method="google", role="admin", reps=[], agentId="", readOnly=False,
                       status="active", created=now - 9e8, approvedAt=None, lastLogin=now - 3600e3),
            "u2": dict(uid="u2", name="Anise", email="anise@example.com", method="email", role="", reps=[], agentId="", readOnly=False,
                       status="pending", created=now - 7200e3, approvedAt=None, lastLogin=None),
            "u3": dict(uid="u3", name=XSS, email="evil@example.com", method="google", role="", reps=[], agentId="", readOnly=False,
                       status="pending", created=now - 3600e3, approvedAt=None, lastLogin=None),
            "u4": dict(uid="u4", name="Ms Chong", email="chong@example.com", method="google", role="sales", reps=["Kelvin"], agentId="", readOnly=False,
                       status="active", created=now - 8e8, approvedAt=now - 7e8, lastLogin=now - 600e3),
            "u5": dict(uid="u5", name="Old Staff", email="old@example.com", method="email", role="sales", reps=["Wilson"], agentId="", readOnly=False,
                       status="disabled", created=now - 9e9, approvedAt=now - 8e9, lastLogin=now - 5e9),
            "u6": dict(uid="u6", name="Anise (Google)", email="Anise@Example.com", method="google", role="sales", reps=["Wilson"], agentId="", readOnly=False,
                       status="disabled", created=now - 9e8, approvedAt=now - 8e8, lastLogin=now - 7e8),
        }
        self.user_sessions = {"u4": [dict(id="a1b2c3d4", dev="Chrome on Windows", iat=now - 600e3, exp=now + 30 * 86400e3),
                                     dict(id="e5f6a7b8", dev="Safari on iPhone " + XSS, iat=now - 86400e3, exp=now + 20 * 86400e3)],
                              "u1": [dict(id="99887766", dev="Chrome on Windows", iat=now - 3600e3, exp=now + 11 * 3600e3)]}
        self.warning = None       # auth_users warning (B1 addition)
        self.block_sales = False  # approve/preapprove as sales refused with BAD_REQUEST + warning unless ack
        self.agents = {"manoel": dict(label="Manoel (Philippines)", scopeRep="Manoel", buyerCompanies=[], priceLists=[], kind="commission")}
        self.log = [dict(id=1, time=now - 7200e3, by="system", action="auth_request", target="anise@example.com", detail="email"),
                    dict(id=2, time=now - 3600e3, by="system", action="auth_request", target="evil@example.com", detail=XSS)]

    def new_sid(self, uid):
        sid = "S%032d" % (len(self.sessions) + 1)
        self.sessions[sid] = uid
        return sid

    def pages(self, u):
        return ALL_PAGES if u["role"] == "admin" else SALES_PAGES if u["role"] == "sales" else ["crm", "generator", "agent"]

    def pub(self, u):
        return {k: u[k] for k in ("uid", "name", "email", "method", "role", "reps", "agentId", "readOnly")}

    def login_ok(self, uid):
        u = self.users[uid]
        exp = int(time.time() * 1000) + (12 * 3600e3 if u["role"] == "admin" else 30 * 86400e3)
        return dict(ok=True, sid=self.new_sid(uid), exp=exp, user=self.pub(u), pages=self.pages(u))

    def handle(self, route, request):
        url = urlparse(request.url)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        body = {}
        if request.method == "POST":
            body = json.loads(request.post_data or "{}")
        action = q.get("action") if request.method == "GET" else body.get("action")
        self.calls.append(dict(method=request.method, action=action, query=q, body=body, ctype=request.headers.get("content-type", "")))
        reply = self.reply(request.method, action, q, body)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(reply))

    def reply(self, method, action, q, b):
        if self.force.get(action):
            return self.force[action].pop(0)
        if "token" in q or "token" in b:
            return dict(ok=False, code="CONFLICT", error="Do not send a token with a session.")
        if action == "auth_nonce":
            n = "N%d" % (len(self.nonces) + 1); self.nonces.add(n)
            return dict(ok=True, nonce=n, exp=int(time.time()) + 300)
        if action == "auth_login":
            if b.get("idToken") != "GOOD_ADMIN" or b.get("nonce") not in self.nonces:
                return dict(ok=False, code="BAD_TOKEN", error="Google sign-in could not be verified.")
            self.nonces.discard(b["nonce"])
            return self.login_ok("u1")
        if action == "auth_emailStart":
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", b.get("email", "")):
                return dict(ok=False, code="BAD_REQUEST", error="Please enter a valid email.")
            return dict(ok=True, message="If this email can sign in, a code has been sent.")
        if action == "auth_emailVerify":
            if b.get("code") != "123456":
                return dict(ok=False, code="BAD_CODE", error="That code is wrong or has expired.")
            e = b.get("email")
            if e == "anise@example.com":
                return dict(ok=False, code="AUTH_PENDING", pending=True, error="Waiting for approval.")
            if e == "old@example.com":
                return dict(ok=False, code="AUTH_DISABLED", error="Access turned off.")
            if e == "chong@example.com":
                return self.login_ok("u4")
            return dict(ok=False, code="AUTH_PENDING", pending=True, error="Waiting for approval.")
        # ---- everything below needs a session
        assert "sid" not in q, "sid is reserved by Google (HTTP 400)"
        sid = q.get("ses")
        if "sid" in b:
            return dict(ok=False, code="BAD_REQUEST", error="sid belongs in the URL")
        uid = self.sessions.get(sid)
        if not uid:
            return dict(ok=False, code="AUTH_REQUIRED", error="Please sign in.")
        me = self.users[uid]
        if action == "auth_me":
            return dict(ok=True, user=self.pub(me), exp=int(time.time() * 1000) + 3600e3, pages=self.pages(me))
        if action == "auth_logout":
            self.sessions.pop(sid, None); return dict(ok=True)
        if action == "crm_getReps":
            return dict(ok=True, reps=[dict(id="r1", name="Wilson", country="MY", isActive=True), dict(id="r2", name="Kelvin", country="MY", isActive=True),
                                       dict(id="r3", name="Manoel", country="PH", isActive=True)])
        if me["role"] != "admin":
            return dict(ok=False, code="FORBIDDEN", error="Not available for your account.")
        if action == "auth_users":
            out = []
            for u in self.users.values():
                if q.get("status") and u["status"] != q["status"]:
                    continue
                d = dict(u); d["sessions"] = self.user_sessions.get(u["uid"], []) if u["status"] == "active" else []
                out.append(d)
            return dict(ok=True, users=out, **({"warning": self.warning} if self.warning else {}))
        if action == "auth_agents":
            return dict(ok=True, agents=self.agents)
        if action == "auth_agentPreview":
            a = self.agents.get(q.get("agentId"))
            if not a:
                return dict(ok=False, code="NOT_FOUND", error="Not found.")
            return dict(ok=True, customers=["PT Manila Labels", "Cebu Print " + XSS], contractCount=4, priceLists=a["priceLists"],
                        maskedRows=[dict(contractNo="SC-26-0001", company="PT Manila Labels", status="Closed (Won)"),
                                    dict(contractNo="SC-26-0002", company=XSS, status="Quotation")])
        if action == "auth_agentSet":
            if not b.get("scopeRep"):
                return dict(ok=False, code="BAD_REQUEST", error="scopeRep is required.")
            self.agents[b["agentId"]] = {k: b.get(k) for k in ("label", "scopeRep", "buyerCompanies", "priceLists", "kind")}
            return dict(ok=True)
        enabling_sales = action == "auth_enable" and self.users.get(b.get("uid"), {}).get("role") == "sales"
        if (enabling_sales or (action in ("auth_approve", "auth_preapprove", "auth_update") and b.get("role") == "sales")) and self.block_sales and not b.get("ack"):
            return dict(ok=False, code="BAD_REQUEST", error="Agent buyer companies are not complete.", warning=self.warning)
        if action in ("auth_approve", "auth_update"):
            u = self.users[b["uid"]]
            u.update(role=b["role"], reps=b.get("reps", []), agentId=b.get("agentId", ""))
            if action == "auth_approve":
                u.update(status="active", approvedAt=int(time.time() * 1000))
            return dict(ok=True, user=self.pub(u))
        if action == "auth_preapprove":
            uid = "u%d" % (len(self.users) + 1)
            self.users[uid] = dict(uid=uid, name=b.get("name", ""), email=b["email"], method="email", role=b["role"], reps=b.get("reps", []),
                                   agentId=b.get("agentId", ""), readOnly=False, status="active", created=int(time.time() * 1000),
                                   approvedAt=int(time.time() * 1000), lastLogin=None)
            return dict(ok=True, user=self.pub(self.users[uid]))
        if action in ("auth_disable", "auth_enable", "auth_reject"):
            u = self.users[b["uid"]]
            u["status"] = {"auth_disable": "disabled", "auth_enable": "active", "auth_reject": "disabled"}[action]
            return dict(ok=True)
        if action == "auth_revokeSessions":
            lst = self.user_sessions.get(b["uid"], [])
            keep = [s for s in lst if b.get("id") and s["id"] != b["id"]]
            n = len(lst) - len(keep); self.user_sessions[b["uid"]] = keep
            return dict(ok=True, revoked=n)
        if action == "auth_customersOf":
            return dict(ok=True, customers=["Acme Labels Sdn Bhd", "<b>Bold</b> Printing"])
        if action == "auth_log":
            return dict(ok=True, rows=self.log, lastId=2)
        return dict(ok=False, code="BAD_REQUEST", error="Unknown action " + str(action))


# ---------------------------------------------------------------- harness
class Env:
    def __init__(self, browser, base, ctx_opts, ua=None):
        opts = dict(ctx_opts)
        if ua:
            opts["user_agent"] = ua
        self.ctx = browser.new_context(**opts)
        self.fake = Fake()
        self.base = base
        self.console = []
        js = (ROOT / "auth.js").read_text(encoding="utf-8").replace(
            "128804569853-gsff060dpfmhalsd3uttb02jv78er683.apps.googleusercontent.com", "test-client.apps.googleusercontent.com")
        self.ctx.route("**/auth.js", lambda r, q: r.fulfill(status=200, content_type="application/javascript", body=js))
        self.ctx.route("https://script.google.com/**", self.fake.handle)
        self.google_state_override = None
        self.ctx.route("https://accounts.google.com/**", self.google)
        self.page = self.ctx.new_page()
        self.page.on("console", lambda m: self.console.append(m.text))
        self.page.on("pageerror", lambda e: self.console.append("PAGEERROR " + str(e)))

    def google(self, route, request):
        q = {k: v[0] for k, v in parse_qs(urlparse(request.url).query).items()}
        assert q["response_type"] == "id_token" and q["client_id"].startswith("test-client") and q["nonce"] and q["state"]
        assert q["redirect_uri"] == PROD_REDIRECT, q["redirect_uri"]       # fixed constant, not taken from the page URL
        st = self.google_state_override or q["state"]
        route.fulfill(status=302, headers={"Location": self.base + "/login.html" + "#id_token=GOOD_ADMIN&state=" + st + "&authuser=0"})

    def storage(self):
        return self.page.evaluate("""() => { const o = {}; for (const s of ['localStorage','sessionStorage']) { o[s] = {};
            for (let i = 0; i < window[s].length; i++) { const k = window[s].key(i); o[s][k] = window[s].getItem(k); } } return o; }""")

    def csp_errors(self):
        return [c for c in self.console if "Content Security Policy" in c or "Content-Security-Policy" in c or "PAGEERROR" in c]

    def close(self):
        self.ctx.close()


def check_wire(fake):
    """Contract 5.1: sid only in the URL, never a token, POST is text/plain JSON."""
    for c in fake.calls:
        assert "token" not in c["query"] and "token" not in c["body"], c
        assert "sid" not in c["body"], c
        if c["method"] == "POST":
            assert c["ctype"].startswith("text/plain"), c
        if c["action"] not in ("auth_nonce", "auth_login", "auth_emailStart", "auth_emailVerify"):
            assert c["query"].get("ses"), c


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def shot(env, name):
    env.page.wait_for_timeout(250)
    env.page.screenshot(path=str(SHOTS / name), full_page=True)


# ---------------------------------------------------------------- login.html
@test
def login_renders_desktop_and_phone(browser, base):
    for opts, tag in ((DESKTOP, "desktop"), (PHONE, "phone390")):
        env = Env(browser, base, opts)
        env.page.goto(base + "/login.html")
        env.page.wait_for_selector("#btn-google")
        assert env.page.is_visible("#btn-google") and env.page.is_visible("#email")
        assert not env.page.is_visible("#inapp")
        sw = env.page.evaluate("document.documentElement.scrollWidth"); vw = env.page.evaluate("innerWidth")
        assert sw <= vw, "horizontal scroll %s > %s" % (sw, vw)
        shot(env, "login_%s.png" % tag)
        assert not env.csp_errors(), env.csp_errors()
        env.close()


@test
def google_admin_login_uses_sessionstorage_only(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/login.html?next=users.html")
    env.page.evaluate("localStorage.setItem('sen_api_token','OLD-MASTER-PLACEHOLDER')")
    env.page.check("#remember")                       # admin must ignore Remember me
    env.page.click("#btn-google")
    env.page.wait_for_url(re.compile(r"/users\.html"))
    env.page.wait_for_selector(".user")
    st = env.storage()
    assert "sen_sid" in st["sessionStorage"] and "sen_sid" not in st["localStorage"], st
    assert "sen_user" not in st["localStorage"] and "sen_sid_exp" not in st["localStorage"]
    assert st["localStorage"].get("sen_api_token") == "OLD-MASTER-PLACEHOLDER", "admin login must not remove the old key"
    assert "#" not in env.page.url and "id_token" not in env.page.url
    login = [c for c in env.fake.calls if c["action"] == "auth_login"][0]
    assert login["body"]["idToken"] == "GOOD_ADMIN" and login["body"]["nonce"].startswith("N")
    check_wire(env.fake)
    assert not env.csp_errors(), env.csp_errors()
    env.close()


@test
def google_state_mismatch_rejected(browser, base):
    env = Env(browser, base, DESKTOP)
    env.google_state_override = "forged"
    env.page.goto(base + "/login.html")
    env.page.click("#btn-google")
    env.page.wait_for_selector("#notice:not([hidden])")
    assert "could not be verified" in env.page.inner_text("#notice")
    assert not any(c["action"] == "auth_login" for c in env.fake.calls), "must not send a token whose state does not match"
    assert "id_token" not in env.page.url
    env.close()


@test
def email_code_pending_shows_waiting(browser, base):
    env = Env(browser, base, PHONE)
    env.page.goto(base + "/login.html")
    env.page.fill("#email", "Anise@Example.com"); env.page.fill("#name", "Anise")
    env.page.click("#btn-send")
    env.page.wait_for_selector("#form-code:not([hidden])")
    assert "If this email can sign in" in env.page.inner_text("#code-sent")
    env.page.fill("#code", "000000"); env.page.click("#btn-verify")
    env.page.wait_for_selector("#notice:not([hidden])")
    assert "wrong or has expired" in env.page.inner_text("#notice")
    shot(env, "login_bad_code_phone390.png")
    env.page.fill("#code", "123456"); env.page.click("#btn-verify")
    env.page.wait_for_selector("#panel-waiting:not([hidden])")
    assert "Waiting for approval" in env.page.inner_text("#panel-waiting")
    start = [c for c in env.fake.calls if c["action"] == "auth_emailStart"][0]
    assert start["body"] == {"action": "auth_emailStart", "email": "anise@example.com", "name": "Anise"}
    shot(env, "login_waiting_phone390.png")
    assert "sen_sid" not in env.storage()["localStorage"] and "sen_sid" not in env.storage()["sessionStorage"]
    env.close()


@test
def email_code_sales_remember_and_old_key_removed(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/login.html?next=%2F.%2F%2Fevil.com")
    env.page.evaluate("localStorage.setItem('sen_api_token','OLD-MASTER-PLACEHOLDER')")
    env.page.fill("#email", "chong@example.com"); env.page.click("#btn-send")
    env.page.wait_for_selector("#form-code:not([hidden])")
    env.page.check("#remember")
    env.page.fill("#code", "123456"); env.page.click("#btn-verify")
    env.page.wait_for_url(re.compile(r"127\.0\.0\.1:\d+/Sen-Contract-Generator/deals\.html"))   # evil next ignored; sales -> deals.html (F2)
    st = env.storage()
    assert "sen_sid" in st["localStorage"] and "sen_sid" not in st["sessionStorage"], st
    assert "sen_api_token" not in st["localStorage"], "non-admin sign-in must delete sen_api_token"
    assert json.loads(st["localStorage"]["sen_user"])["role"] == "sales"
    check_wire(env.fake)
    env.close()


@test
def email_code_sales_without_remember_uses_session(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/login.html?next=crm.html%3Fcustomer%3DAcme")
    env.page.fill("#email", "chong@example.com"); env.page.click("#btn-send")
    env.page.wait_for_selector("#form-code:not([hidden])")
    env.page.fill("#code", "123456")
    with env.page.expect_navigation():
        env.page.click("#btn-verify")
    assert "/crm.html?customer=Acme" in env.page.url or "/crm-c.html?customer=Acme" in env.page.url, env.page.url
    st = env.storage()
    assert "sen_sid" in st["sessionStorage"] and "sen_sid" not in st["localStorage"]
    env.close()


@test
def disabled_account_message(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/login.html")
    env.page.fill("#email", "old@example.com"); env.page.click("#btn-send")
    env.page.wait_for_selector("#form-code:not([hidden])")
    env.page.fill("#code", "123456"); env.page.click("#btn-verify")
    env.page.wait_for_selector("#notice.bad")
    assert env.page.inner_text("#notice").strip() == "Your access has been turned off. Please contact Max."
    env.close()


@test
def whatsapp_inapp_hint(browser, base):
    env = Env(browser, base, PHONE, ua=WHATSAPP_UA)
    env.page.goto(base + "/login.html?next=users.html")
    env.page.wait_for_selector("#inapp:not([hidden])")
    assert "Open in Chrome / Safari" in env.page.inner_text("#inapp")
    assert "WhatsApp" in env.page.inner_text("#inapp")
    assert env.page.input_value("#inapp-url").endswith("/login.html?next=%2Fusers.html") or "login.html?next=" in env.page.input_value("#inapp-url")
    env.page.click("#btn-google")
    env.page.wait_for_timeout(300)
    assert "accounts.google.com" not in env.page.url and not any(c["action"] == "auth_nonce" for c in env.fake.calls)
    assert "blocked inside WhatsApp" in env.page.inner_text("#notice")
    shot(env, "login_whatsapp_phone390.png")
    env.close()


@test
def google_placeholder_client_id_is_refused(browser, base):
    ctx = browser.new_context(**DESKTOP)
    ctx.route("https://script.google.com/**", lambda r, q: r.fulfill(status=200, content_type="application/json", body='{"ok":true,"nonce":"x"}'))
    js = (ROOT / "auth.js").read_text(encoding="utf-8").replace(
        "128804569853-gsff060dpfmhalsd3uttb02jv78er683.apps", "REPLACE_WITH_OAUTH_CLIENT_ID.apps")
    assert "REPLACE_WITH_OAUTH_CLIENT_ID" in js
    ctx.route("**/auth.js", lambda r, q: r.fulfill(status=200, content_type="application/javascript", body=js))
    page = ctx.new_page()
    page.goto(base + "/login.html")
    page.click("#btn-google")
    page.wait_for_selector("#notice:not([hidden])")
    assert "not set up yet" in page.inner_text("#notice")
    ctx.close()


@test
def unauthenticated_users_page_redirects_to_login(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/users.html")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=users\.html"))
    assert not env.fake.calls
    env.close()


# ---------------------------------------------------------------- users.html (admin)
def admin_env(browser, base, opts=DESKTOP):
    env = Env(browser, base, opts)
    sid = env.fake.new_sid("u1")
    env.page.goto(base + "/login.html")
    env.page.evaluate("""(sid) => { sessionStorage.setItem('sen_sid', sid); sessionStorage.setItem('sen_sid_exp', String(Date.now() + 3600e3));
        sessionStorage.setItem('sen_user', JSON.stringify({uid:'u1', role:'admin', email:'senlabelsinternational@gmail.com'})); }""", sid)
    env.page.goto(base + "/users.html")
    env.page.wait_for_selector(".user")
    return env


@test
def users_pending_list_and_xss_is_text(browser, base):
    for opts, tag in ((DESKTOP, "desktop"), (PHONE, "phone390")):
        env = admin_env(browser, base, opts)
        assert env.page.inner_text("#c-pending") == "2"
        names = env.page.locator(".u-name").all_inner_texts()
        assert XSS in names, names                        # shown literally, not executed
        assert env.page.evaluate("window.__xss") is None
        assert env.page.locator("img[src='x']").count() == 0
        nav = env.page.locator("#nav a").all_inner_texts()
        assert nav == ["Today", "CRM", "Deals", "Users", "Quick inquiry"], nav
        sw = env.page.evaluate("document.documentElement.scrollWidth"); vw = env.page.evaluate("innerWidth")
        assert sw <= vw, "horizontal scroll %s > %s" % (sw, vw)
        shot(env, "users_pending_%s.png" % tag)
        env.page.click("[data-view=active]")
        env.page.wait_for_selector(".sess")
        shot(env, "users_active_%s.png" % tag)
        assert not env.csp_errors(), env.csp_errors()
        env.close()


@test
def approve_as_sales_with_reps(browser, base):
    env = admin_env(browser, base)
    row = env.page.locator(".user[data-uid=u2]")
    row.locator("button", has_text="Approve").click()
    row.locator(".editor button", has_text="Approve").click()
    assert "at least one rep" in row.locator(".editor .msg.bad").inner_text()
    row.locator(".checks label", has_text="Wilson").locator("input").check()
    shot(env, "users_approve_sales_desktop.png")
    row.locator(".editor button", has_text="Approve").click()
    env.page.wait_for_selector("#toast:not([hidden])")
    call = [c for c in env.fake.calls if c["action"] == "auth_approve"][-1]
    assert call["body"] == {"action": "auth_approve", "uid": "u2", "role": "sales", "reps": ["Wilson"], "agentId": ""}, call
    expect(env.page.locator("#c-pending")).to_have_text("1")
    check_wire(env.fake)
    env.close()


@test
def approve_as_agent_only_picks_identity(browser, base):
    env = admin_env(browser, base, PHONE)
    env.fake.agents["manoel"]["priceLists"] = ["SC-2026-0101"]       # changed on the backend after the page loaded
    row = env.page.locator(".user[data-uid=u2]")
    row.locator("button", has_text="Approve").click()
    ed = row.locator(".editor")
    ed.locator("select").first.select_option("agent")
    assert ed.locator(".confirm input").is_disabled(), "confirm must wait for a preview"
    ed.locator("select").nth(1).select_option("manoel")
    env.page.wait_for_selector(".editor .preview strong")
    assert "2 customers, 4 contracts, 1 price list" in ed.locator(".preview strong").inner_text()
    assert "Price lists (read-only here): SC-2026-0101" in ed.locator(".preview").inner_text()
    assert ed.locator("textarea").count() == 0, "price lists must not be editable in the approve box"
    assert env.page.evaluate("window.__xss") is None
    ed.locator("button", has_text="Approve").click()
    assert "checked what this agent will see" in ed.locator(".msg.bad").inner_text()
    ed.locator(".confirm input").check()
    ed.locator("select").nth(1).select_option("")                    # switching identity clears the tick
    assert not ed.locator(".confirm input").is_checked() and ed.locator(".confirm input").is_disabled()
    ed.locator("select").nth(1).select_option("manoel")
    env.page.wait_for_selector(".editor .preview strong")
    ed.locator(".confirm input").check()
    shot(env, "users_approve_agent_phone390.png")
    ed.locator("button", has_text="Approve").click()
    env.page.wait_for_selector("#toast:not([hidden])")
    assert not any(c["action"] == "auth_agentSet" for c in env.fake.calls), "approving must not change the identity"
    app = [c for c in env.fake.calls if c["action"] == "auth_approve"][-1]["body"]
    assert app == {"action": "auth_approve", "uid": "u2", "role": "agent", "reps": [], "agentId": "manoel"}, app
    env.close()

@test
def reject_disable_enable_and_sessions(browser, base):
    env = admin_env(browser, base)
    env.page.on("dialog", lambda d: d.accept())
    env.page.locator(".user[data-uid=u3] button", has_text="Reject").click()
    expect(env.page.locator("#c-pending")).to_have_text("1")
    env.page.click("[data-view=active]")
    u4 = env.page.locator(".user[data-uid=u4]")
    u4.locator(".sess").nth(1).locator("button").click()
    expect(env.page.locator(".user[data-uid=u4] .sess")).to_have_count(1)
    rv = [c for c in env.fake.calls if c["action"] == "auth_revokeSessions"][-1]["body"]
    assert rv == {"action": "auth_revokeSessions", "uid": "u4", "id": "e5f6a7b8"}, rv
    env.page.locator(".user[data-uid=u4] button", has_text="Sign out all devices").click()
    expect(env.page.locator(".user[data-uid=u4] .sess")).to_have_count(0)
    assert [c for c in env.fake.calls if c["action"] == "auth_revokeSessions"][-1]["body"] == {"action": "auth_revokeSessions", "uid": "u4"}
    assert env.page.locator(".user[data-uid=u1] button", has_text="Turn off").count() == 0, "admin cannot be turned off from the page"
    env.page.locator(".user[data-uid=u4] button", has_text="Turn off").click()
    env.page.wait_for_selector(".note li")
    assert env.page.locator(".note li").all_inner_texts() == ["Acme Labels Sdn Bhd", "<b>Bold</b> Printing"]
    shot(env, "users_disabled_customers_desktop.png")
    env.page.click("[data-view=disabled]")
    env.page.locator(".user[data-uid=u4] button", has_text="Turn on again").click()
    expect(env.page.locator("#c-active")).to_have_text("2")
    acts = [c["action"] for c in env.fake.calls]
    for a in ("auth_reject", "auth_disable", "auth_customersOf", "auth_enable"):
        assert a in acts, a
    check_wire(env.fake)
    env.close()


@test
def change_role_and_preadd(browser, base):
    env = admin_env(browser, base)
    env.page.click("[data-view=active]")
    u4 = env.page.locator(".user[data-uid=u4]")
    u4.locator("button", has_text="Change role").click()
    ed = u4.locator(".editor")
    assert "signs this person out" in ed.inner_text()
    assert ed.locator(".checks label", has_text="Kelvin").locator("input").is_checked()
    ed.locator(".checks label", has_text="Wilson").locator("input").check()
    ed.locator("button", has_text="Save role").click()
    env.page.wait_for_selector("#toast:not([hidden])")
    up = [c for c in env.fake.calls if c["action"] == "auth_update"][-1]["body"]
    assert up == {"action": "auth_update", "uid": "u4", "role": "sales", "reps": ["Wilson", "Kelvin"], "agentId": ""}, up
    env.page.click("#btn-add")
    box = env.page.locator("#add-box")
    box.locator("input[type=email]").fill("new.sales@example.com")
    box.locator("input[type=text]").first.fill("New Sales")
    box.locator(".checks label", has_text="Kelvin").locator("input").check()
    shot(env, "users_add_person_desktop.png")
    box.locator("button", has_text="Add").click()
    env.page.wait_for_selector(".user[data-uid=u7]")
    pre = [c for c in env.fake.calls if c["action"] == "auth_preapprove"][-1]["body"]
    assert pre == {"action": "auth_preapprove", "email": "new.sales@example.com", "name": "New Sales", "role": "sales", "reps": ["Kelvin"], "agentId": ""}, pre
    env.close()


@test
def agent_identities_and_log(browser, base):
    env = admin_env(browser, base, PHONE)
    env.page.click("[data-view=agents]")
    env.page.click("text=+ New agent identity")
    card = env.page.locator(".card", has_text="New agent identity")
    card.locator("input").first.fill("demo-agent")
    card.locator("button", has_text="Create").click()
    assert "Scope rep cannot be empty" in card.locator(".msg.bad").inner_text()
    assert not any(c["action"] == "auth_agentSet" for c in env.fake.calls)
    inputs = card.locator("input")
    inputs.nth(1).fill("Demo Agent (Korea)"); inputs.nth(2).fill("Demo Agent")
    card.locator("textarea").first.fill("Demo Agent Co., Ltd.")
    card.locator("button", has_text="Create").click()
    env.page.wait_for_selector(".card h3:has-text('Demo Agent (Korea)')")
    s = [c for c in env.fake.calls if c["action"] == "auth_agentSet"][-1]["body"]
    assert s == {"action": "auth_agentSet", "agentId": "demo-agent", "label": "Demo Agent (Korea)", "scopeRep": "Demo Agent",
                 "buyerCompanies": ["Demo Agent Co., Ltd."], "priceLists": [], "kind": "commission"}, s
    sung = env.page.locator(".card", has_text="Demo Agent (Korea)")
    sung.locator(".preview strong").wait_for()                       # fresh preview shown right after saving
    acts = [c["action"] for c in env.fake.calls]
    i = len(acts) - 1 - acts[::-1].index("auth_agentSet")
    assert acts[i + 1:i + 3] == ["auth_agents", "auth_agentPreview"], acts[i:]
    assert "Used by 0 accounts" in sung.inner_text()
    env.page.locator(".card", has_text="Manoel (Philippines)").locator("button", has_text="Preview").click()
    env.page.wait_for_selector(".card .preview li")
    shot(env, "users_agents_phone390.png")
    env.page.click("[data-view=log]")
    env.page.wait_for_selector("table tbody tr")
    assert XSS in env.page.inner_text("table")
    assert env.page.evaluate("window.__xss") is None
    shot(env, "users_log_phone390.png")
    env.close()


@test
def sales_session_cannot_use_users_page(browser, base):
    env = Env(browser, base, DESKTOP)
    sid = env.fake.new_sid("u4")
    env.page.goto(base + "/login.html?msg=pending")
    env.page.evaluate("(sid) => { localStorage.setItem('sen_sid', sid); localStorage.setItem('sen_sid_exp', String(Date.now()+3600e3)); localStorage.setItem('sen_user', '{\"role\":\"sales\"}'); }", sid)
    env.page.goto(base + "/users.html")
    env.page.wait_for_selector("#blocked:not([hidden])")
    assert "Not available for your account." in env.page.inner_text("#blocked")
    assert not any(c["action"] == "auth_users" for c in env.fake.calls)
    assert env.page.locator("#nav a", has_text="Users").count() == 0
    shot(env, "users_sales_blocked_desktop.png")
    env.close()


@test
def admin_session_in_localstorage_is_refused(browser, base):
    env = Env(browser, base, DESKTOP)
    sid = env.fake.new_sid("u1")
    env.page.goto(base + "/login.html?msg=pending")
    env.page.evaluate("(sid) => { localStorage.setItem('sen_sid', sid); localStorage.setItem('sen_user', '{\"role\":\"admin\"}'); }", sid)
    env.page.goto(base + "/users.html")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=users\.html"))
    assert "sen_sid" not in env.storage()["localStorage"]
    env.close()


@test
def expired_session_clears_keys_and_redirects(browser, base):
    env = admin_env(browser, base)
    env.page.evaluate("localStorage.setItem('sen_team_home','cached list')")
    env.fake.force["auth_users"] = [dict(ok=False, code="AUTH_EXPIRED", error="Session expired.")]
    env.page.click("#btn-reload")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=users\.html&msg=expired"))
    st = env.storage()
    for k in ("sen_sid", "sen_sid_exp", "sen_user", "sen_team_home"):
        assert k not in st["sessionStorage"] and k not in st["localStorage"], k
    assert "session has ended" in env.page.inner_text("#notice")
    env.close()


@test
def conflict_deletes_old_key_and_retries_once(browser, base):
    env = admin_env(browser, base)
    env.page.evaluate("localStorage.setItem('sen_api_token','OLD-MASTER-PLACEHOLDER')")
    conflict = dict(ok=False, code="CONFLICT", error="Session and token together.")
    env.fake.force["auth_users"] = [conflict]
    n0 = len([c for c in env.fake.calls if c["action"] == "auth_users"])
    env.page.click("#btn-reload")
    env.page.wait_for_selector("#toast:not([hidden])")
    assert "Refreshed" in env.page.inner_text("#toast")
    assert len([c for c in env.fake.calls if c["action"] == "auth_users"]) == n0 + 2
    assert "sen_api_token" not in env.storage()["localStorage"]
    env.fake.force["auth_users"] = [conflict, conflict]
    env.page.click("#btn-reload")
    env.page.wait_for_selector("#toast.bad")                # second CONFLICT is shown, no endless loop
    env.close()


@test
def forbidden_and_server_errors_shown_as_text(browser, base):
    env = admin_env(browser, base)
    env.fake.force["auth_approve"] = [dict(ok=False, code="SERVER", error="Unexpected error.", ref="R-42")]
    row = env.page.locator(".user[data-uid=u2]")
    row.locator("button", has_text="Approve").click()
    row.locator(".checks label", has_text="Wilson").locator("input").check()
    row.locator(".editor button", has_text="Approve").click()
    env.page.wait_for_selector("#toast.bad")
    assert env.page.inner_text("#toast") == "Unexpected error. (ref R-42)"
    env.fake.force["auth_approve"] = [dict(ok=False, code="FORBIDDEN", error="x")]
    row.locator(".editor button", has_text="Approve").click()
    expect(env.page.locator("#toast")).to_have_text("Not available for your account.")
    env.close()


@test
def logout_clears_everything(browser, base):
    env = admin_env(browser, base)
    env.page.evaluate("() => { sessionStorage.setItem('sen_login_pending', 'x'); localStorage.setItem('sen_team_key', 'x'); localStorage.setItem('sen_team_url', 'x'); }")
    env.page.click("#btn-signout")
    env.page.wait_for_url(re.compile(r"/login\.html$"))
    st = env.storage()
    assert not any(k.startswith("sen_sid") or k in ("sen_user", "sen_login_pending", "sen_team_key", "sen_team_url") for s in st.values() for k in s), st
    assert any(c["action"] == "auth_logout" for c in env.fake.calls)
    env.close()


@test
def safe_next_blocks_open_redirects(browser, base):
    env = Env(browser, base, DESKTOP)
    env.page.goto(base + "/login.html")
    origin = re.match(r"https?://[^/]+", base).group(0)
    bad = ["/.//evil.com", ".//evil.com", "/./\\evil.com", "x/..//evil.com", origin + "//evil.com", "//evil.com", "/\\evil.com",
           "https://evil.com/x.html", "javascript:alert(1)", "/other-repo/page.html", "../other-repo/page.html",
           "/Sen-Contract-Generator/login.html", "/Sen-Contract-Generator/login", "login.html/", "login.html", "LOGIN.html?x=1",
           "/Sen-Contract-Generator/sub/page.html", "/Sen-Contract-Generator/", "/Sen-Contract-Generator//evil.com/a.html", "crm.html\n"]
    got = env.page.evaluate("(list) => list.map(n => Auth.safeNext(n))", bad)
    assert all(g is None for g in got), list(zip(bad, got))
    good = {"crm.html?customer=Acme#x": "/Sen-Contract-Generator/crm.html?customer=Acme#x",
            "users.html": "/Sen-Contract-Generator/users.html",
            "/Sen-Contract-Generator/deals.html": "/Sen-Contract-Generator/deals.html"}
    for k, v in good.items():
        assert env.page.evaluate("(n) => Auth.safeNext(n)", k) == v, k
    # end to end: a crafted next after an email-code sign-in stays on the site
    for nxt in ("%2F.%2F%2Fevil.com", "x%2F..%2F%2Fevil.com", "%2Fother-repo%2Fpage.html"):
        e2 = Env(browser, base, DESKTOP)
        e2.page.goto(base + "/login.html?next=" + nxt)
        e2.page.fill("#email", "chong@example.com"); e2.page.click("#btn-send")
        e2.page.wait_for_selector("#form-code:not([hidden])")
        e2.page.fill("#code", "123456"); e2.page.click("#btn-verify")
        e2.page.wait_for_url(re.compile(r"127\.0\.0\.1:\d+/Sen-Contract-Generator/deals\.html"))   # sales home (F2)
        e2.close()
    env.close()


@test
def google_note_always_shown(browser, base):
    env = Env(browser, base, PHONE)
    env.page.goto(base + "/login.html")
    assert env.page.is_visible(".gnote")
    assert "If Google shows an error, open this page in Chrome / Safari, or use the email code" in env.page.inner_text(".gnote")
    env.close()


@test
def same_email_accounts_flagged(browser, base):
    env = admin_env(browser, base)
    assert env.page.locator(".user[data-uid=u2] .same-email").inner_text() == "Same email as another account"
    assert env.page.locator(".user[data-uid=u3] .same-email").count() == 0
    env.page.click("[data-view=disabled]")
    assert env.page.locator(".user[data-uid=u6] .same-email").count() == 1
    env.close()


@test
def local_clock_does_not_end_session(browser, base):
    env = Env(browser, base, DESKTOP)
    sid = env.fake.new_sid("u1")
    env.page.goto(base + "/login.html?msg=pending")
    env.page.evaluate("(sid) => { sessionStorage.setItem('sen_sid', sid); sessionStorage.setItem('sen_sid_exp', String(Date.now() - 3600e3)); sessionStorage.setItem('sen_user', '{\"role\":\"admin\"}'); }", sid)
    env.page.goto(base + "/users.html")
    env.page.wait_for_selector(".user")                               # backend still accepts it: page works
    assert any(c["action"] == "auth_me" for c in env.fake.calls)
    env.close()

@test
def warning_banner_masked_rows_and_ack(browser, base):
    env = admin_env(browser, base)
    env.page.on("dialog", lambda d: d.accept())
    env.fake.warning = dict(message="Some agent customers are not listed as buyer companies.", noBuyers=True,
                            unlisted=[dict(company="PT Manila Labels", defaultRep="Manoel"), dict(company=XSS, defaultRep="Manoel")], unlistedCount=7)
    env.page.click("#btn-reload")
    env.page.wait_for_selector("#warn .warn")
    w = env.page.inner_text("#warn")
    assert "Some agent customers are not listed" in w and "No agent identity has any buyer companies" in w
    assert "PT Manila Labels — rep: Manoel" in w and XSS + " — rep: Manoel" in w and "…and 5 more" in w, w
    assert env.page.evaluate("window.__xss") is None
    shot(env, "users_warning_desktop.png")
    # masked rows in the agent identity preview
    env.page.locator("#warn button", has_text="Go to Agent identities").click()
    env.page.locator(".card", has_text="Manoel (Philippines)").locator("button", has_text="Preview").click()
    env.page.wait_for_selector(".card .preview li.masked")
    assert env.page.locator(".card .preview li.masked").all_inner_texts() == ["SC-26-0001 · PT Manila Labels · Closed (Won)", "SC-26-0002 · " + XSS + " · Quotation"]
    assert "Check the company spelling" in env.page.inner_text(".card .preview")
    shot(env, "users_masked_rows_desktop.png")
    # approve as Sales refused with a warning -> confirmed resend with ack:true
    env.fake.block_sales = True
    env.page.click("[data-view=pending]")
    row = env.page.locator(".user[data-uid=u2]")
    row.locator("button", has_text="Approve").click()
    row.locator(".checks label", has_text="Wilson").locator("input").check()
    row.locator(".editor button", has_text="Approve").click()
    row.locator(".editor .warn").wait_for()
    assert "PT Manila Labels — rep: Manoel" in row.locator(".editor .warn").inner_text()
    shot(env, "users_ack_desktop.png")
    row.locator(".editor button", has_text="I checked, approve anyway").click()
    expect(env.page.locator("#c-pending")).to_have_text("1")
    apps = [c["body"] for c in env.fake.calls if c["action"] == "auth_approve"]
    assert "ack" not in apps[0] and apps[-1] == {"action": "auth_approve", "uid": "u2", "role": "sales", "reps": ["Wilson"], "agentId": "", "ack": True}, apps
    # pre-add as Sales: same flow
    env.page.click("#btn-add")
    box = env.page.locator("#add-box")
    box.locator("input[type=email]").fill("ms.lee@example.com")
    box.locator(".checks label", has_text="Kelvin").locator("input").check()
    box.locator("button", has_text="Add").first.click()
    box.locator(".warn").wait_for()
    box.locator("button", has_text="I checked, add anyway").click()
    env.page.wait_for_selector(".user[data-uid=u7]")
    pres = [c["body"] for c in env.fake.calls if c["action"] == "auth_preapprove"]
    assert len(pres) == 2 and "ack" not in pres[0] and pres[1].get("ack") is True, pres
    env.close()

@test
def ack_on_change_role_and_turn_on(browser, base):
    env = admin_env(browser, base)
    env.page.on("dialog", lambda d: d.accept())
    env.fake.warning = dict(message="Buyer companies are not complete.", unlisted=[dict(company="PT Manila Labels", defaultRep="Manoel")], unlistedCount=1)
    env.fake.block_sales = True
    env.page.click("[data-view=active]")
    u4 = env.page.locator(".user[data-uid=u4]")
    u4.locator("button", has_text="Change role").click()
    u4.locator(".editor button", has_text="Save role").click()
    u4.locator(".editor .warn").wait_for()
    u4.locator(".editor button", has_text="I checked, save anyway").click()
    env.page.wait_for_selector("#toast:has-text('Role updated.')")
    ups = [c["body"] for c in env.fake.calls if c["action"] == "auth_update"]
    assert len(ups) == 2 and "ack" not in ups[0] and ups[1].get("ack") is True, ups
    env.page.click("[data-view=disabled]")
    u5 = env.page.locator(".user[data-uid=u5]")
    u5.locator("button", has_text="Turn on again").click()
    u5.locator(".warn").wait_for()
    assert "PT Manila Labels — rep: Manoel" in u5.locator(".warn").inner_text()
    shot(env, "users_ack_turn_on_desktop.png")
    u5.locator("button", has_text="I checked, turn on anyway").click()
    env.page.wait_for_selector("#toast:has-text('Access turned on.')")
    ens = [c["body"] for c in env.fake.calls if c["action"] == "auth_enable"]
    assert ens == [{"action": "auth_enable", "uid": "u5"}, {"action": "auth_enable", "uid": "u5", "ack": True}], ens
    env.close()


@test
def privacy_page_linked_and_strict(browser, base):
    for opts, tag in ((DESKTOP, "desktop"), (PHONE, "phone390")):
        env = Env(browser, base, opts)
        env.page.goto(base + "/login.html")
        env.page.click(".foot a:has-text('Privacy')")
        env.page.wait_for_url(re.compile(r"/Sen-Contract-Generator/login-privacy\.html$"))
        text = env.page.inner_text("main")
        for s in ("Sen Labels Machinery Sdn. Bhd.", "name, email address and Google account ID", "do not store your profile photo",
                  "do not sell", "handle it on our behalf", "sign-in times and a short description of the device or browser",
                  "company's own cloud account", "kept as business records", "senlabelsinternational@gmail.com", "Effective 22 December 2026"):
            assert s in text, s
        for s in ("third parties", "Apps Script", "Google Sheets", "delete your sign-in"):
            assert s not in text, s
        sw = env.page.evaluate("document.documentElement.scrollWidth"); vw = env.page.evaluate("innerWidth")
        assert sw <= vw
        assert not env.csp_errors(), env.csp_errors()
        shot(env, "privacy_%s.png" % tag)
        env.close()
    src = (ROOT / "login-privacy.html").read_text(encoding="utf-8")
    assert "<script" not in src and "default-src 'none'" in src and "unsafe-inline" not in src

@test
def static_rules(browser, base):
    for name in ("auth.js", "login.html", "users.html"):
        src = (ROOT / name).read_text(encoding="utf-8")
        assert "innerHTML" not in src and "outerHTML" not in src and "insertAdjacentHTML" not in src and "document.write" not in src, name
        assert not re.search(r"\son[a-z]+=", re.sub(r"<script>.*?</script>", "", src, flags=re.S)) or name == "auth.js", "inline handler in " + name
        assert not re.search(r'\sstyle="', src), "style attribute in " + name
    for name in ("login.html", "users.html"):
        src = (ROOT / name).read_text(encoding="utf-8")
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', src).group(1)
        assert "default-src 'none'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp and "base-uri 'none'" in csp, csp
        assert re.search(r"connect-src https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/ https://script\.googleusercontent\.com;", csp), "connect-src"
        assert csp.rstrip().endswith(";"), "CSP must end with ;"
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "csp_hash.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def main():
    srv, base = start_server()
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")   # the installed Google Chrome
        for fn in TESTS:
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
