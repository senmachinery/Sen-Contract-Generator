"""Tests for money received (money.html, home, find, the invoice form) in real browsers against the REAL backend code running in a fake Apps Script.
Every company, contract and amount is invented; nothing real is called. The backend lives outside this public repository:

  MON_BRIDGE=<folder>/money_bridge.js BACKEND_DIR=<backend folder>/ python tests/money_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit
"""
import functools, http.server, json, os, pathlib, re, socketserver, subprocess, sys, threading, time, traceback, urllib.request
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRIDGE = os.environ.get("MON_BRIDGE")
if not BRIDGE:
    sys.exit("MON_BRIDGE is not set: the backend is not part of this repository.")
ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
ARGS = [a for a in sys.argv[1:] if not a.startswith("only=")]
SHOTS = pathlib.Path(ARGS[0] if ARGS else ROOT / "tests" / "_shots_money")
SHOTS.mkdir(parents=True, exist_ok=True)
NOW = "2027-01-15T04:00:00Z"
SC = "SEN/SC/NR/"
DESK = dict(viewport=dict(width=1440, height=900))
PHONE = dict(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True, device_scale_factor=2)
BOTH = ((PHONE, "phone"), (DESK, "desktop"))
OLD = ["26-2700", "26-2710", "26-2711"]
FEW = ["27-0012", "27-0009", "27-0010", "27-0011", "27-0014", "27-0014(B)", "27-0022", "27-0023"]
node = subprocess.Popen(["node", BRIDGE], stdout=subprocess.PIPE, text=True)
INFO = json.loads(node.stdout.readline())
B = "http://127.0.0.1:%d" % INFO["port"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % srv.server_address[1]
seq = 0


def back(path, data=None):
    with urllib.request.urlopen(urllib.request.Request(B + path, data=data, method="POST" if data is not None else "GET")) as r:
        return r.read()


def rows():
    return json.loads(back("/peek"))["money"][1:]


def post(who, **body):   # straight to the backend, as if done before
    global seq
    seq += 1
    r = json.loads(back("/post", json.dumps(dict(who=who, body=dict(dict(requestId="seed_%08d" % seq), **body))).encode()))
    assert r["ok"], r
    return r


def bank(who="keeper", date="2027-01-15", cur=(("MYR", 412000), ("USD", 85000.5), ("SGD", -1200))):   # the balances are typed, one after the other
    r = dict(rev=0, lines=[])
    for c, a in cur:
        r = post(who, action="bank_save", rev=r["rev"], account="".join(x["id"] for x in r["lines"] if x["currency"] == c), currency=c, amount=a, date=date)
    return r


def came(amount, cur, no=None, name="", date="2027-01-15", who="payer"):
    to = {} if not no else dict(to=dict([("invoiceNo", no) if re.match(r"S\d|IN", no) else ("contractNo", SC + no)], amount=amount))
    return post(who, action="mon_add", amount=amount, currency=cur, date=date, name=name, **to)


class Env:
    def __init__(self, br, who="payer", opt=PHONE, page="money.html", only=None, seed=None):
        back("/reset", json.dumps(dict(only=only)).encode())
        if seed:
            seed()
        self.name = br.browser_type.name
        self.ctx = br.new_context(**opt)
        self.calls, self.broken, self.log = [], {}, []
        self.ctx.route("https://script.google.com/**", self.handle)
        self.rate = '{"rates":{"MYR":4.0512,"USD":1,"SGD":1.29}}'
        self.ctx.route("https://open.er-api.com/**", lambda r, q: r.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"}, body=self.rate) if self.rate else r.abort())
        self.ctx.route("https://fonts.googleapis.com/**", lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        role = who if who in ("admin", "agent") else "sales"
        self.ctx.add_init_script("""if (location.protocol.startsWith('http')) { const s = %s ? sessionStorage : localStorage; if (!s.getItem('sen_sid')) { s.setItem('sen_sid', '%s'); s.setItem('sen_sid_exp', '%d'); s.setItem('sen_user', JSON.stringify({ role: '%s', name: 'x' })); } }""" % (
            "true" if role == "admin" else "false", INFO["sid"][who], int(time.time() * 1000) + 40 * 86400000, role))
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: self.log.append("PAGEERROR " + str(e)))
        self.p.on("console", lambda m: self.log.append(m.text) if "content security" in m.text.lower() else None)
        self.p.clock.set_fixed_time(NOW)
        self.p.set_default_timeout(9000)
        if page:
            self.go(page)

    def go(self, page):
        self.p.goto(BASE + page)
        self.p.wait_for_selector("main .p-row, main .p-in, main .p-note:not(:has-text('Loading'))")
        self.p.wait_for_timeout(900)

    def handle(self, route, req):
        q = {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}
        body = json.loads(req.post_data or "{}") if req.method == "POST" else {}
        a = body.get("action") or q.get("action")
        self.calls.append((a, body or q))
        kind = self.broken.get(a) and self.broken[a].pop(0)
        if kind == "down":
            return route.abort("internetdisconnected")
        out = back("/?" + urlparse(req.url).query, (req.post_data or "").encode() if req.method == "POST" else None)
        if kind == "lost":   # the backend did it, the answer never came
            return route.abort("internetdisconnected")
        route.fulfill(status=200, content_type="application/json", body=out)

    def fill(self, amount, cur="USD", name=""):
        self.p.fill("#m-amount", amount)
        self.p.select_option("#m-cur", cur)
        if name:
            self.p.fill("#m-name", name)
        self.p.wait_for_selector("h2:has-text('Is it this one?')")
        self.p.wait_for_selector(".p-note:has-text('Looking')", state="detached")

    def press(self, text, n=0):
        self.p.get_by_role("button", name=re.compile("^" + text)).nth(n).click()

    def say(self, text):
        self.p.wait_for_selector("text=" + text)

    def text(self, sel="main"):
        return re.sub(r"\s+", " ", self.p.inner_text(sel))

    def count(self, a):
        return len([1 for c in self.calls if c[0] == a])

    def shot(self, name, full=True):
        n = len(self.log); self.p.wait_for_timeout(250); v = self.p.viewport_size; h = self.p.evaluate("document.documentElement.scrollHeight")
        if full and h > v["height"]:   # the whole page with the menu at its foot, as if the phone were that long
            self.p.set_viewport_size(dict(v, height=h)); self.p.wait_for_timeout(150)
        self.p.screenshot(path=str(SHOTS / ("%s_%s.png" % (name, self.name)))); self.p.set_viewport_size(v)
        self.log[n:] = [x for x in self.log[n:] if "apply a stylesheet" not in x]   # WebKit's screenshot adds a style of its own, which the page's policy refuses: not a fault of the page

    def fits(self):
        assert self.p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "wider than the screen"
        small = self.p.evaluate("[...document.querySelectorAll('main .p-b, main .p-in')].filter(b => b.offsetParent && b.getBoundingClientRect().height < 40).map(b => b.textContent)")
        assert not small, small

    def end(self):
        xss = self.p.evaluate("window.__xss || 0")
        self.ctx.close()
        assert not self.log, self.log
        assert not xss


TESTS = []
test = lambda f: TESTS.append(f) or f


def seeded():
    came(20500, "USD", "27-0009", date="2027-01-13")
    came(2100, "MYR", None, "LIM TK", date="2027-01-13")


@test
def angelina_home(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, page="home.html", only=FEW, seed=seeded); e.shot("1_home_angelina_" + name)
        if name == "phone":
            assert e.p.locator("#mny-c .p-row").count() == 5; e.press("All$")
        t = e.text()
        assert e.p.locator("main h2:visible").all_inner_texts() == ["Waiting for money", "Not matched yet"], t
        assert "HARBOR LABEL CO 27-0012 · Deposit 30% USD 30,000" in t and "KIRANA PACK 27-0009 · Balance · before delivery USD 61,500" in t and "MEKAR LABEL Invoice S27-0030 MYR 18,400" in t, t
        assert "MYR 2,100 · 13 Jan Name on slip: LIM TK Find" in t and "0014(B)" not in t and "SURYA" not in t, t
        assert not re.search(r"overdue|\blate\b|\bdays?\b|\(\d+\)|All \d", t, re.I), t
        assert e.p.locator("main .p-b.x").inner_text() == "Money came in" and e.p.locator("main .p-b.x").get_attribute("href") == "money.html"
        assert not e.count("inv_list") and "Payments to record" not in t
        e.fits()
        e.p.locator("#mny-c .p-row", has_text="HARBOR").click(); e.p.wait_for_selector("#m-amount"); e.p.wait_for_selector("button:has-text('Yes')")
        assert e.p.input_value("#m-amount") == "30,000.00" and e.p.input_value("#m-cur") == "USD" and "HARBOR LABEL CO · 27-0012 Deposit 30% · exactly USD 30,000" in e.text(), e.text()
        e.go("home.html"); e.p.locator("#unm-c a").click(); e.say("Find the contract"); assert "MYR 2,100 · 13 Jan" in e.text(); e.end()
    e = Env(br, page="home.html", only=["27-0010"]); assert not e.p.locator("#unm").is_visible(), "no empty box for Not matched yet"; e.end()
    e = Env(br, page=None); e.broken["mon_home"] = ["down"]; e.go("home.html"); assert "Could not load this list" in e.text(); e.p.locator("main .p-a").click(); e.say("HARBOR LABEL CO"); e.end()


@test
def one_press(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, only=FEW, seed=seeded); assert e.p.input_value("#m-date") == "2027-01-15" and e.p.input_value("#m-cur") == ""
        e.fill("30,000.00", name="HARBOR LABEL CO"); t = e.text(); assert "HARBOR LABEL CO · 27-0012 Deposit 30% · exactly USD 30,000 Yes" in t and "Search another" in t and "Not sure yet" in t, t
        e.fits(); e.shot("2_money_came_in_" + name)
        b = e.p.locator("button", has_text="Yes").first.bounding_box(); e.p.mouse.dblclick(b["x"] + 20, b["y"] + 15); e.say("Saved.")
        assert e.count("mon_add") == 1 and len(rows()) == 3 and "HARBOR LABEL CO 27-0012" in e.text(".p-done"), e.text()
        r = rows()[2]; assert r[1:5] == ["2027-01-15", "USD", 30000, "HARBOR LABEL CO"] and json.loads(r[5])[0]["c"] == SC + "27-0012" and r[8] == "sales:Payer", r
        assert e.p.input_value("#m-amount") == "" and "HARBOR LABEL CO 27-0012 Matched" in e.text(), e.text()
        e.fits(); e.shot("3_saved_" + name); e.go("home.html"); assert "HARBOR LABEL CO 27-0012 · Balance · before delivery USD 70,000" in e.text(), e.text(); e.end()


@test
def close_amount_and_the_last_payment(br):
    e = Env(br, only=FEW); e.fill("29975"); assert "Deposit 30% USD 30,000 · USD 25 less than expected" in e.text(), e.text(); e.press("Yes"); e.say("Saved."); assert "short" not in rows()[0][5]
    e.fill("70000"); assert "Balance USD 70,025 · USD 25 less than expected" in e.text(), e.text(); e.press("Yes"); e.say("Nothing more will come: bank charges"); assert len(rows()) == 1, "asked before anything is saved"
    e.fits(); e.shot("4_a_little_less_phone"); e.press("Nothing more will come"); e.say("Saved."); assert json.loads(rows()[1][5])[0]["short"] == 25; e.end()
    e = Env(br, only=FEW); e.fill("29975"); e.press("Yes"); e.say("Saved."); e.fill("70000"); e.press("Yes"); e.press("The customer still owes USD 25"); e.say("Saved."); assert "short" not in rows()[1][5]
    e.go("home.html"); assert "Rest of balance" in e.text() and "USD 25" in e.text(), e.text(); e.end()


@test
def not_sure_then_found(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, only=FEW); e.fill("1000", "SGD", "LIM TK"); assert "No contract or invoice fits SGD 1,000." in e.text(), e.text()
        e.press("Not sure yet"); e.say("Saved."); assert "Not matched yet" in e.text(".p-done"); e.go("home.html"); assert "SGD 1,000 · 15 Jan Name on slip: LIM TK" in e.text("#unm"); e.shot("5_not_matched_yet_" + name)
        e.p.locator("#unm-c a").click(); e.say("Find the contract"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "wira"); e.p.wait_for_selector("button:has-text('Choose')")
        assert "WIRA LABEL · 27-0022 Blade · still to pay SGD 400" in e.text(), e.text(); e.fits(); e.shot("6_search_another_" + name)
        e.p.get_by_role("button", name="Choose WIRA LABEL · 27-0022").click(); e.say("Amount for this one (SGD)"); assert e.p.input_value("main .p-in >> nth=-1") == "400.00", "what is still to pay"
        e.fits(); e.shot("7_how_much_" + name); e.press("Save"); e.say("SGD 600 is not matched yet"); assert "The rest of SGD 1,000" in e.text(), e.text()
        e.p.wait_for_selector("text=27-0023"); assert "WIRA LABEL · 27-0023 Full payment · exactly SGD 600" in e.text(), e.text(); e.press("Yes"); e.p.wait_for_selector("#m-amount"); assert "WIRA LABEL 27-0022 + WIRA LABEL 27-0023" in e.text(), e.text()
        assert len(rows()) == 1 and [p["amount"] for p in json.loads(rows()[0][5])] == [400, 600]; e.end()


@test
def questions(br):
    e = Env(br, only=FEW, seed=lambda: came(30000, "USD", "27-0012")); e.fill("30000"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "27-0012"); e.p.wait_for_selector("button:has-text('Choose')"); e.press("Choose"); e.press("Save"); e.say("already recorded"); assert len(rows()) == 1
    e.fits(); e.shot("8_already_recorded_phone"); e.press("Cancel"); assert not e.p.locator(".p-ask").count(); e.press("Save"); e.press("Yes, it came in twice"); e.say("Saved."); assert len(rows()) == 2; e.end()
    e = Env(br, only=FEW); e.fill("500", "SGD"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "27-0022"); e.p.wait_for_selector("button:has-text('Choose')"); e.press("Choose"); e.p.fill("main .p-in >> nth=-1", "500"); e.press("Save"); e.say("SGD 100.00 more")
    e.press("Use SGD 400 here"); e.say("SGD 100 is not matched yet"); assert json.loads(rows()[0][5])[0]["amount"] == 400; e.end()
    e = Env(br, only=FEW); e.fill("500", "SGD"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "27-0022"); e.p.wait_for_selector("button:has-text('Choose')"); e.press("Choose"); e.p.fill("main .p-in >> nth=-1", "500"); e.press("Save"); e.press("All of it is for this one"); e.say("Saved."); assert json.loads(rows()[0][5])[0]["amount"] == 500; e.end()
    e = Env(br, only=FEW + ["27-0013"]); e.fill("13710"); assert "SURYA PACK · 27-0011 Deposit 30% · exactly USD 13,710" in e.text() and "ZEPHYRA" not in e.text(), e.text()
    e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "zephyra"); e.p.wait_for_selector("button:has-text('Choose')"); assert "On Hold" in e.text(); e.press("Choose"); e.press("Save"); e.say('is "On Hold" in the CRM'); e.press("Yes, it is for this one"); e.say("Saved."); e.end()
    e = Env(br, only=FEW); e.fill("100", "MYR"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "harbor"); e.say("in USD"); assert not e.p.locator("button:has-text('Choose')").count(), "another currency cannot be chosen"; e.end()


@test
def wrong_input(br):
    e = Env(br, only=FEW); e.p.fill("#m-amount", "30,00"); e.p.select_option("#m-cur", "USD"); e.p.wait_for_timeout(700); assert not e.count("mon_fit"), "not a clear amount: nothing is looked for"
    e.fill("30000"); e.p.fill("#m-date", "2027-01-16"); e.press("Yes"); e.say("cannot be in the future"); e.p.fill("#m-date", ""); e.press("Yes"); e.say("Please enter the date in the bank."); assert not rows()
    e.p.fill("#m-date", "2027-01-14"); assert "Please enter the date" not in e.text(), "the error goes away"; e.press("Yes"); e.say("Saved."); assert rows()[0][1] == "2027-01-14"; e.end()


@test
def line_drops(br):
    e = Env(br, only=FEW); e.broken["mon_add"] = ["lost"]; e.fill("30000"); e.press("Yes"); e.say("Not sure if it saved"); assert len(rows()) == 1; e.press("Yes"); e.say("It was saved before."); assert len(rows()) == 1 and len({b["requestId"] for a, b in e.calls if a == "mon_add"}) == 1; e.end()
    e = Env(br, only=FEW); e.broken["mon_fit"] = ["down"]; e.p.fill("#m-amount", "30000"); e.p.select_option("#m-cur", "USD"); e.say("Could not look for the contract"); e.press("Not sure yet"); e.say("Saved."); assert len(rows()) == 1; e.end()


@test
def undo(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, only=FEW, seed=seeded); e.p.locator(".p-tx", has_text="USD 20,500").click(); e.say("Recorded by Payer"); e.press("Wrong contract"); e.say("it is for another contract or invoice"); e.fits(); e.shot("9_wrong_contract_" + name); e.press("Choose another contract"); e.say("Find the contract")
        assert json.loads(rows()[0][5])[0]["undone"]["by"] == "sales:Payer"
        e.p.wait_for_selector("button:has-text('Yes')"); assert "KIRANA PACK · 27-0009 Deposit 25% · exactly USD 20,500" in e.text(), e.text(); e.press("Yes"); e.p.wait_for_selector("#m-amount")
        e.p.locator(".p-tx", has_text="MYR 2,100").click(); e.p.locator("div:has(> .p-row .p-tx:has-text('MYR 2,100')) .p-more > button").click(); e.say("never came in, or was typed wrong"); e.shot("9_undo_" + name); e.p.locator(".p-stack .p-b.k").click(); e.say("Please choose why."); e.p.select_option(".p-stack select", "Entered twice"); e.p.locator(".p-stack .p-b.k").click(); e.p.wait_for_selector(".p-row:has-text('MYR 2,100'):has-text('Undone')")
        assert len(rows()) == 2 and json.loads(rows()[1][6])["why"] == "Entered twice"; e.go("home.html"); assert "MYR 2,100" not in e.text(); e.end()


@test
def who_sees_what_on_the_customer_page(br):
    def seed():
        came(29975, "USD", "27-0012", "HARBOR LABEL CO"); came(20500, "USD", "27-0009")
    for opt, name in BOTH:
        for who in ("admin", "payer", "clerk", "sales"):
            e = Env(br, who, opt, "find.html?q=harbor", seed=seed); t = e.text()
            if who == "sales":
                assert "Deposit in" in e.text("#f-con") and not e.p.locator("#f-mon").count() and "29,975" not in t and "70,025" not in t, t
                assert not e.count("mon_of") and [c for c in e.calls if c[0] == "mon_words"], e.calls
            else:
                m = e.text("#f-mon"); assert "27-0012 · New Sen FX-330 USD 100,000 Paid Deposit 30% · 15 Jan USD 29,975 Still to pay Balance · before delivery USD 70,025" in m, m
                assert "Deposit in" in e.text("#f-con")
                if who != "clerk":
                    e.p.locator("#f-mon button.p-row").click(); assert "slip: HARBOR LABEL CO · by Payer" in e.text("#f-mon"), e.text("#f-mon")
                    e.p.locator("#f-mon a", has_text="Open").click(); e.say("Recorded by Payer"); e.go("find.html?q=harbor")
                else:
                    assert "Payer" not in t and not e.p.locator("#f-mon button.p-row").count(), t
            asked = json.dumps([c for c in e.calls if c[0] == "mon_of"]); assert "27-0009" not in asked, "only the customer on the screen is asked for"
            e.fits(); e.shot("10_customer_%s_%s" % (dict(admin="max", payer="angelina", clerk="ms_chong", sales="anise")[who], name)); e.end()
    e = Env(br, "agent", PHONE, "find.html?q=harbor", seed=seed); assert not [c for c in e.calls if c[0].startswith("mon_")] and "Deposit" not in e.text() and "29,975" not in e.text(), e.text(); e.end()


@test
def money_block_cases(br):
    e = Env(br, "clerk", PHONE, "find.html?q=mekar", seed=lambda: came(200000, "MYR", "27-0014(B)")); m = e.text("#f-mon"); assert m.count("Still to pay") == 1 and "same deal as 27-0014(B)" in m and "MYR 510,000" in m, m; e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=mekar", seed=lambda: came(10000, "MYR", "S27-0030")); assert "MYR 8,400 still to pay" in e.text("#f-inv"), e.text("#f-inv"); e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=pelangi"); m = e.text("#f-mon"); assert "Nothing yet" in m and "Not clear" in m and "Ask Anise to check the contract amount" in m, m; e.fits(); e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=wira", seed=lambda: came(400, "SGD", "27-0022")); m = e.text("#f-mon"); assert "Paid in full" in m and "SGD 600" in m, m; e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=surya"); assert not e.p.locator("#f-mon").count(), "an open quote has no money part"; e.end()
    e = Env(br, "clerk", PHONE, None); e.broken["mon_of"] = ["down"]; e.go("find.html?q=harbor"); e.say("Could not load the payments"); e.p.locator("#f-mon .p-a").click(); e.p.wait_for_selector("#f-mon .p-row"); e.end()


@test
def invoice_form_says_what_is_in(br):
    for opt, name in ((dict(viewport=dict(width=1700, height=1000)), "desktop"), (PHONE, "phone")):
        e = Env(br, "clerk", opt, None, seed=lambda: came(30000, "USD", "27-0012")); e.p.goto(BASE + "invoices.html"); e.p.wait_for_selector("#e-todo details"); e.p.fill("#e-con", "27-0012"); e.p.locator(".pick:visible .opt").first.click()
        e.say("27-0012: USD 30,000.00 is in (Deposit 30%, 15 Jan 2027). Still to pay USD 70,000.00."); e.p.wait_for_selector("text=deposit is in", state="attached"); e.fits_only = 1; assert e.p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"); e.shot("11_invoice_form_ms_chong_" + name); e.end()
    e = Env(br, "clerk", DESK, None); e.p.goto(BASE + "invoices.html"); e.p.wait_for_selector("#e-todo details"); e.p.fill("#e-con", "27-0009"); e.p.locator(".pick:visible .opt").first.click(); e.p.wait_for_timeout(600); assert "is in" not in e.text(".hint"), "nothing in: nothing said"; e.end()


@test
def closed_doors_and_text(br):
    for who in ("clerk", "sales", "agent"):
        e = Env(br, who, PHONE, None); e.p.goto(BASE + "money.html"); e.say("Not available for your account."); assert not e.p.locator("input.p-in").count() and not e.count("mon_list"); e.end()
    e = Env(br, "clerk", PHONE, "home.html"); assert not e.count("mon_home") and "Waiting for money" not in e.text(); e.end()
    x = "<img src=x onerror=window.__xss=1>"; e = Env(br, only=FEW, seed=lambda: came(5, "USD", None, x)); assert "Name on slip: " + x in e.text(), e.text(); e.go("home.html"); assert x in e.text("#unm"); e.end()
    e = Env(br, "admin", PHONE, "more.html"); assert "Money received" in e.text(); e.p.locator(".p-row", has_text="Money received").click(); e.p.wait_for_selector("#m-amount"); e.end()
    e = Env(br, only=FEW, seed=seeded); back("/set", json.dumps(dict(sheet="MoneyIn", row=1, col=5, v="[{")).encode()); e.go("home.html"); assert "cannot be read" in e.text(), e.text(); e.go("money.html"); e.fill("5"); e.press("Not sure yet"); e.say("Not saved: A money record in the sheet cannot be read."); e.end()


@test
def older_contracts(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, page="home.html", only=OLD + ["27-0012"]); e.p.wait_for_selector("#old .p-row"); t = e.text("#old")
        assert e.p.locator("main h2:visible").all_inner_texts()[:2] == ["Waiting for money", "Older contracts to check"], e.text()
        assert "MARVANE PACK 26-2711 · New Sen FX-330 · SGD 50,000 Invoice IN/N/26-0080 USD 37,000 · Invoice is in USD, contract in SGD" in t and "QUILLON LABEL 26-2710 · New Sen SMP-320 · USD 194,500 No invoice in the CRM" in t, t
        assert "SURIA" not in e.text("#mny"); e.fits(); e.shot("12_older_contracts_" + name); e.p.get_by_role("button", name="Check QUILLON LABEL 26-2710").click(); e.say("Received so far, in total (USD)")
        i = e.p.locator("#old .p-in"); e.press("Save"); e.say("Please enter the total"); i.nth(0).fill("58,350.00"); e.press("Save"); e.say("Please enter the date of the last payment."); i.nth(1).fill("2026-11-20"); assert not e.p.locator("#old .p-bad").count(), "the error goes away"; e.fits(); e.shot("13_older_contract_form_" + name)
        e.broken["mon_start"] = ["lost"]; e.press("Save"); e.say("Not sure if it saved"); e.press("Save"); e.p.wait_for_selector("#mny-c .p-row:has-text('QUILLON')"); assert "USD 96,150" in e.text("#mny") and "26-2710 · Balance" in e.text("#mny"), e.text("#mny")
        assert "QUILLON" not in e.text("#old") and e.p.locator("#old .p-in").count() == 2, "on to the next one"; first = "Nothing received" if "SURIA" in e.text("#old .p-c > div:has(.p-more)") else "Paid in full"
        e.press(first); e.p.wait_for_function("() => document.querySelectorAll('#old .p-row').length === 1"); e.p.wait_for_selector("#old .p-in"); e.press("Paid in full" if first[0] == "N" else "Nothing received"); e.p.wait_for_function("() => !document.querySelector('#old .p-row')"); assert not e.p.locator("#old h2").count(), "the section goes away"
        e.p.wait_for_selector("#mny-c .p-row:has-text('SURIA')"); assert "SURIA PACK 26-2700 · Deposit 30% USD 30,000" in e.text("#mny") and "MARVANE" not in e.text("#mny"), e.text("#mny"); e.end()
    seed = lambda: post("payer", action="mon_start", contractNo=SC + "26-2700", currency="USD", amount=30000, date="2026-10-01")
    for opt, name in BOTH:
        e = Env(br, "admin", opt, "money.html", only=OLD, seed=seed); e.p.wait_for_selector("h2:has-text('Older contracts to check')"); t = e.text(); assert "1 of 3 checked" in t and "SURIA PACK 26-2700 · New Sen FX-330 · USD 100,000 USD 30,000 received up to 1 Oct 2026 · Payer, 15 Jan Undo" in t, t
        e.fits(); e.shot("14_older_contracts_max_" + name); e.p.locator("div:has(> .p-row:has-text('SURIA')) > .p-row .p-b").click(); e.press("Undo it"); e.say("Please choose why."); e.p.locator(".p-stack select").select_option("Other"); e.press("Undo it"); e.say("0 of 3 checked"); e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=suria", seed=seed); m = e.text("#f-mon"); assert "USD 30,000" in m and "USD 70,000" in m and "Received up to this day" in m, m; e.end()
    e = Env(br, "sales", PHONE, "find.html?q=suria", seed=seed); assert "Deposit in" in e.text("#f-con"), e.text(); e.end()
    e = Env(br, "clerk", PHONE, "find.html?q=suria", seed=lambda: came(70000, "USD", "26-2700")); assert "may not be here" in e.text("#f-mon"), "not entered yet: as before"; e.end()


def bank_file():
    return json.loads(back("/drive", b"{}")).get("text") or ""


def kept(e):
    return e.p.evaluate("JSON.stringify([Object.values(localStorage), Object.values(sessionStorage), location.href])")


@test
def bank_balance(br):
    for opt, name in BOTH:
        e = Env(br, "keeper", opt, "home.html", only=["27-0012"]); t = e.text("#bank"); assert "Bank balance Update Ringgit Not entered yet US dollar Not entered yet Singapore dollar Not entered yet" in t, t; e.p.locator("#bank .p-h a").click(); e.p.wait_for_selector("h2:has-text('Bank balance')"); e.say("MYR"); e.p.wait_for_timeout(600)
        t = e.text(); assert t.index("Bank balance") < t.index("Money came in") and "Only you and Max see this MYR Ringgit · Not entered yet Update USD US dollar · Not entered yet Update SGD Singapore dollar · Not entered yet Update" in t, t; e.fits(); e.shot("15_bank_first_time_" + name)
        up = lambda c: e.p.get_by_role("button", name="Update " + c); amt = e.p.get_by_label("Balance in the bank"); up("US dollar").click(); assert "Date of this balance: 15 Jan" in e.text(); amt.fill("12x"); e.press("Save"); e.say("Please check the amount"); amt.fill("-85,000.50"); assert not e.p.locator(".p-bad:not(:empty)").count(), "the error goes away"; e.fits(); e.shot("16_bank_update_" + name)
        e.broken["bank_save"] = ["lost"]; e.press("Save"); e.say("Not sure if it saved"); e.press("Save"); amt.wait_for(state="detached"); e.say("USD -85,000.50"); assert bank_file().count('"n":') == 1, "saved once"
        up("Ringgit").click(); amt.fill("412000"); e.p.get_by_label("Date of this balance").fill("2027-01-13"); assert "Date of this balance: 13 Jan" in e.text(); e.press("Save"); e.say("MYR 412,000"); t = e.text(); assert "Ringgit · Typed 13 Jan Update" in t and "US dollar · Typed 15 Jan Update" in t and "Singapore dollar · Not entered yet" in t, t
        up("Ringgit").click(); amt.fill("5"); e.p.get_by_label("Date of this balance").fill("2027-01-02"); e.press("Save"); e.say("The balance of 13 Jan is newer, so that one still counts."); assert "MYR 412,000" in e.text(); up("Ringgit").click(); up("US dollar").click(); assert amt.count() == 2, "two forms, each its own"; e.press("Cancel"); e.press("Cancel"); assert not amt.count()
        e.press("Show"); e.say("by Keeper, 15 Jan"); t = e.text(); assert t.index("MYR 5 · 2 Jan") < t.index("MYR 412,000 · 13 Jan") < t.index("USD -85,000.50 · 15 Jan"), t; e.p.locator("button.p-row", has_text="MYR 412,000").click(); e.press("Undo this balance"); e.press("Undo it"); e.say("Please choose why."); e.p.locator(".p-stack select").select_option("Wrong amount"); assert "Please choose why." not in e.text(); e.fits(); e.shot("20_bank_history_" + name); e.press("Undo it"); e.say("undone by Keeper: Wrong amount"); t = e.text(); assert "MYR 5 Ringgit · Typed 2 Jan" in t and "USD -85,000.50 US dollar · Typed 15 Jan" in t, t
        e.go("home.html"); t = e.text("#bank"); assert "Ringgit Last update 2 Jan Not updated today US dollar Last update 15 Jan Updated today Singapore dollar Not entered yet" in t and not re.search("85,000|overdue|late\\b", e.text(), re.I) and not e.p.locator("#bank .p-bad").count(), t; e.fits(); e.shot("17_home_angelina_bank_" + name)
        assert not re.search("412|85000|85,000", kept(e)), "nothing kept in the browser"; e.end()
    for opt, name in BOTH:
        e = Env(br, "admin", opt, "home.html", seed=lambda: (bank(date="2027-01-14"), came(2100, "MYR", None, "LIM TK"))); e.p.wait_for_selector("#cash .p-row"); e.p.wait_for_selector("#unm:not([hidden]) .p-row"); assert "Cash in bank History 3 accounts MYR 14 Jan · USD 14 Jan · SGD 14 Jan ••••••" in e.text("#cash") and not re.search("412|414|85,000", e.text()) and [c[1].get("what") for c in e.calls if c[0] == "bank_get"] == ["day"], e.text("#cash")
        assert "MYR 2,100 · 15 Jan Name on slip: LIM TK" in e.text("#unm"); e.shot("18_home_max_dots_" + name); e.p.locator("#cash .p-row").click(); e.say("All together"); t = e.text("#cash"); assert "Ringgit Typed 14 Jan: MYR 412,000 · Came in since: MYR 2,100 MYR 414,100 US dollar Typed 14 Jan USD 85,000.50 Singapore dollar Typed 14 Jan SGD -1,200" in t and "about MYR 754,685" in t and "1 USD = MYR 4.0512 · 1 SGD = MYR 3.1405 · rate of today, 15 Jan" in t, t
        assert e.p.evaluate("[...document.querySelectorAll('#cash .p-m')].filter(x => x.scrollWidth > x.clientWidth + 1).map(x => [x.textContent, x.scrollWidth, x.clientWidth])") == [], "cut"; assert not re.search("412|414|85000|85,000", kept(e))
        e.fits(); e.shot("19_home_max_cash_" + name); e.p.locator("#cash .p-row").first.click(); assert "414" not in e.text("#cash"); e.p.locator("#cash a").click(); e.p.wait_for_selector("h2:has-text('Balances typed before')"); e.say("by Keeper, 15 Jan"); e.end()
    e = Env(br, "admin", PHONE, "home.html", only=["27-0012"]); assert not e.p.locator("#unm").is_visible() and "MYR not entered yet · USD not entered yet · SGD not entered yet" in e.text("#cash"), e.text(); e.p.locator("#cash .p-row").click(); e.say("Singapore dollar"); assert "All together" not in e.text("#cash") and "NaN" not in e.text() and "undefined" not in e.text(), e.text("#cash"); back("/drive", b'{"sheet":{"access":"PRIVATE","editors":["a@example.invalid","b@example.invalid","r@p.iam.gserviceaccount.com"],"viewers":[]}}'); e.go("home.html"); t = e.text("#cash"); assert "2 other people can open the contract Sheet" in t and "remove them." in t and "Try again" not in t and not e.p.locator("#cash .p-bad").count() and "@" not in t, t; e.fits(); e.shot("21_home_max_gate_phone"); e.end()
    e = Env(br, "keeper", PHONE, None, only=["27-0012"], seed=bank); back("/drive", b'{"sheet":{"access":"PRIVATE","editors":["a@example.invalid"],"viewers":[]}}'); e.go("home.html"); assert "Max has to finish the setup first." in e.text("#bank") and not e.p.locator("#bank button").count(), e.text("#bank"); e.shot("22_home_angelina_gate_phone"); e.go("money.html"); assert "Max has to finish the setup first." in e.text() and "Money came in" in e.text(); e.end()
    for who in ("payer", "clerk", "sales", "agent"):
        e = Env(br, who, PHONE, "home.html", only=["27-0012"], seed=bank); assert not e.count("bank_get") and "Bank balance" not in e.text() and "Cash" not in e.text(), (who, e.text()); e.end()
    e = Env(br, "keeper", PHONE, None, only=["27-0012"], seed=bank); back("/drive", b'{"bank":{"viewers":["x"]}}'); e.go("home.html"); e.say("is shared with somebody"); e.end()


@test
def bank_and_a_payment_of_the_same_day(br):
    ask = "is this payment already in the balance you typed?"
    for (opt, name), press, end in ((BOTH[0], "No, add it", "USD 115,000.50 US dollar · Typed 15 Jan: USD 85,000.50 · Came in since: USD 30,000 Update"), (BOTH[1], "Yes, it is in", "USD 85,000.50 US dollar · Typed 15 Jan Update")):
        e = Env(br, "keeper", opt, only=["27-0012"], seed=bank); e.fill("30000"); e.press("Yes"); e.say("Saved."); e.p.wait_for_selector(".p-ask"); t = e.text(); assert t.count(ask) == 1 and t.index("Saved.") < t.index("USD 30,000 of 15 Jan: " + ask) < t.index("Recorded") and "USD 85,000.50 US dollar · Typed 15 Jan · 1 payment is waiting for an answer, not added yet Update" in t, t; e.fits(); e.shot("24_same_day_question_" + name)
        e.go("home.html"); assert "Last update 15 Jan · 1 payment is waiting for an answer Updated today" in e.text("#bank"), e.text("#bank"); e.go("money.html"); assert e.text().count(ask) == 1 and not e.p.locator(".p-ask").count(), "now it stands at the balance"; e.fits(); e.shot("25_question_at_the_balance_" + name)
        e.broken["bank_in"] = ["lost"]; e.press(press); e.say("Not sure if it saved"); e.press(press); e.p.wait_for_selector("text=" + ask, state="detached"); assert end in e.text(), e.text(); assert bank_file().count('"in":') == 1
        e.p.locator(".p-tx", has_text="USD 30,000 · 15 Jan").click(); e.press("Undo this payment"); e.p.locator(".p-stack select").select_option("Entered twice"); e.press("Undo this payment", 1); e.say("Undone by Keeper"); e.p.wait_for_timeout(500); assert "USD 85,000.50 US dollar · Typed 15 Jan Update" in e.text() and ask not in e.text(), e.text(); e.end()
    e = Env(br, "keeper", PHONE, only=["27-0012"], seed=lambda: bank(date="2027-01-14")); e.fill("30000"); e.press("Yes"); e.say("Came in since: USD 30,000"); assert ask not in e.text() and "USD 115,000.50" in e.text(), "a later day: added without a question"; e.end()
    e = Env(br, "keeper", PHONE, only=["27-0012"]); e.fill("30000"); e.press("Yes"); e.say("Saved."); e.p.wait_for_timeout(600); assert ask not in e.text() and "US dollar · Not entered yet" in e.text(), "no typed balance: no balance, no question"; e.end()
    e = Env(br, "payer", PHONE, only=["27-0012"], seed=bank); e.fill("30000"); e.press("Yes"); e.say("Saved."); e.p.wait_for_timeout(600); assert not e.count("bank_get") and not re.search("bank balance|balance you|waiting for an answer|85,000", e.text(), re.I), e.text(); e.end()
    e = Env(br, "keeper", PHONE, None, only=["27-0012"], seed=lambda: (bank(date="2027-01-14"), came(30000, "USD", "27-0012"))); back("/set", json.dumps(dict(sheet="MoneyIn", row=1, col=3, v="abc")).encode()); e.go("money.html"); t = e.text(); assert "Payments could not be added" in t and "USD 85,000.50 US dollar · Typed 14 Jan Update" in t and "115,000" not in t, t; e.fits(); e.shot("26_payments_unreadable_phone"); e.end()


@test
def bank_two_people_and_old_files(br):
    e = Env(br, "keeper", PHONE, only=["27-0012"], seed=lambda: bank(cur=(("MYR", 1000), ("USD", 2000)))); e.p.get_by_role("button", name="Update US dollar").click(); amt = e.p.get_by_label("Balance in the bank"); amt.fill("2500"); f = json.loads(bank_file()); post("admin", action="bank_save", rev=f["rev"], account=f["accounts"][0]["id"], currency="MYR", amount=1111, date="2027-01-15")
    e.press("Save"); e.say("Somebody else changed the balances meanwhile"); assert "MYR 1,111" in e.text() and "USD 2,000" in e.text() and amt.input_value() == "2500", "the newest are shown, what was typed is still there"; e.fits(); e.shot("27_two_people_phone"); e.press("Save"); e.say("USD 2,500"); assert "Somebody else" not in e.text() and "MYR 1,111" in e.text(); e.end()
    x = lambda a, n, c, v: dict(a=a, name=n, cur=c, n=v); en = lambda i, d, l, **k: dict(dict(id=i, date=d, by="keeper:Keeper", at=d + "T02:00:00.000Z", list=l), **k)
    one = dict(v=1, rev=2, accounts=[dict(id="a1", name="North USD", cur="USD", hidden=False)], entries=[en("b_1", "2027-01-13", [x("a1", "North USD", "USD", 900)]), en("b_2", "2027-01-14", [x("a1", "North USD", "USD", 9000)], undone=dict(by="admin:Max", at="2027-01-14T03:00:00.000Z", why="Wrong amount"))])
    e = Env(br, "keeper", PHONE, None, only=["27-0012"]); back("/drive", json.dumps(dict(put=one)).encode()); e.go("money.html?bank=1"); e.say("undone by Max: Wrong amount"); t = e.text(); assert "MYR Ringgit · Not entered yet Update USD 900 US dollar · Typed 13 Jan Update SGD Singapore dollar" in t and "USD 900 · 13 Jan" in t and "USD 9,000 · 14 Jan" in t, t; e.end()
    two = dict(v=1, rev=1, accounts=[dict(id="a1", name="North USD", cur="USD", hidden=False), dict(id="a2", name="South USD", cur="USD", hidden=False)], entries=[en("b_1", "2027-01-13", [x("a1", "North USD", "USD", 100), x("a2", "South USD", "USD", 200)])])
    e = Env(br, "admin", PHONE, None, only=["27-0012"], seed=lambda: came(50, "USD")); back("/drive", json.dumps(dict(put=two)).encode()); e.go("home.html"); e.p.locator("#cash .p-row").click(); e.say("All together"); t = e.text("#cash"); assert "4 accounts" in t and "US dollar, North USD Typed 13 Jan · Payments are not added: there are several USD accounts USD 100" in t and "US dollar, South USD" in t and "about MYR 1,215" in t and "without MYR, SGD" in t, t; e.fits(); e.shot("28_two_usd_accounts_phone"); e.end()
    e = Env(br, "keeper", PHONE, None, only=["27-0012"], seed=bank); old = json.dumps(dict(ok=True, today="2027-01-15", day="2027-01-15", count=2, rev=1, accounts=[])); e.ctx.route(re.compile("action=bank_get"), lambda r, q: r.fulfill(status=200, content_type="application/json", body=old)); e.go("home.html"); assert "The bank balance is being updated. Please try again in a few minutes." in e.text("#bank"); e.go("money.html"); assert "is being updated" in e.text() and "Money came in" in e.text(), "the page is newer than the backend: the rest works"; e.end()


@test
def the_rate(br):
    e = Env(br, "admin", PHONE, "home.html", only=["27-0012"], seed=bank); e.rate = ""; go = lambda: (e.p.locator("#cash .p-row").first.click(), e.say("Singapore dollar"), e.p.wait_for_timeout(500)); go(); assert "about" not in e.text("#cash"), "no rate at all: no sum"
    e.p.evaluate("k => localStorage.setItem(k, JSON.stringify({ day: '2027-01-11', rates: { MYR: 4, USD: 1 } }))", "sen_fx_rm"); e.go("home.html"); go(); t = e.text("#cash"); assert "about MYR 752,002" in t and "last known rate, 11 Jan · without SGD" in t, t; e.end()
    e = Env(br, "payer", PHONE, "money.html", only=FEW); e.fill("500", "SGD"); e.press("Search another"); e.p.fill("input[type=search] >> nth=-1", "27-0022"); e.p.wait_for_selector("button:has-text('Choose')"); e.press("Choose"); e.p.fill("main .p-in >> nth=-1", "500"); e.press("Save"); e.say("SGD 100.00 more")
    e.p.fill("main .p-in >> nth=-1", "300"); assert not e.p.locator(".p-ask").count(), "a question about the old amount goes away"; e.end()


@test
def a_later_payment_is_asked_about(br):
    for answer, left in (("Yes, it is in the total", "USD 70,000"), ("No, it came on top", "USD 40,000")):
        e = Env(br, page="home.html", only=["26-2700"], seed=lambda: came(30000, "USD", "26-2700", date="2026-12-20")); e.p.get_by_role("button", name="Check SURIA").click(); i = e.p.locator("#old .p-in"); i.nth(0).fill("30,000"); i.nth(1).fill("2026-12-15"); e.press("Save"); e.say("Is it part of this total?")
        assert "USD 30,000 of 20/12/2026 is already recorded" in e.text("#old"); assert not e.p.get_by_role("button", name="Paid in full").is_visible(), "only the answers"; e.fits(); e.shot("23_later_payment_phone"); i.nth(1).fill("2026-12-16"); assert "part of this total" not in e.text("#old"), "another date: the question goes away"; e.press("Save"); e.press(answer); e.p.wait_for_selector("#mny-c .p-row:has-text('SURIA')"); assert left in e.text("#mny"), e.text("#mny"); e.end()


@test
def after_the_review(br):
    e = Env(br, only=FEW); e.go("home.html"); e.go("money.html?for=S26-1500"); e.p.wait_for_selector("button:has-text('Yes')"); assert e.p.input_value("#m-amount") == "777.00" and "OLD OPEN CO · S26-1500 Invoice S26-1500 · exactly MYR 777" in e.text(), e.text(); e.press("Yes"); e.say("Saved."); e.end()
    e = Env(br, only=[]); e.go("home.html"); assert "MEKAR" in e.text() and "No payments expected right now." not in e.text(); e.end()
    e = Env(br, only=[], seed=lambda: came(18400, "MYR", "S27-0030")); e.go("home.html"); assert "No payments expected right now." in e.text(), e.text(); e.end()
    e = Env(br, "payer", PHONE, "find.html?q=mekar"); e.p.locator("#f-inv a", has_text="Record").click(); e.p.wait_for_selector("button:has-text('Yes')"); assert e.p.input_value("#m-amount") == "18,400.00"; e.end()
    e = Env(br, only=FEW, seed=lambda: came(30000, "USD", "27-0012")); back("/set", json.dumps(dict(sheet="Contracts", row=next(i for i, r in enumerate(json.loads(back("/peek"))["contracts"]) if r[0] == SC + "27-0012"), col=0, v=SC + "27-0099")).encode())
    e.go("home.html"); assert "USD 30,000 · 15 Jan Was for HARBOR LABEL CO 27-0012, which is not in the CRM any more" in e.text("#unm"), e.text(); e.p.locator("#unm a").click(); e.say("Wrong contract"); e.press("Wrong contract"); e.press("Choose another contract"); e.say("Find the contract"); e.end()
    e = Env(br, only=FEW, seed=lambda: [post("payer", action="mon_add", amount=5 + n, currency="USD", date="2026-%02d-10" % (1 + n % 12), name="Old %d" % n) for n in range(6)]); e.press("All"); assert e.p.locator(".p-row:has-text('Old ')").count() == 6; e.end()


bad = 0
with sync_playwright() as pw:
    for bn in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
        br = pw.chromium.launch(channel="chrome") if bn == "chromium" else getattr(pw, bn).launch()
        for t in TESTS:
            if ONLY and t.__name__ not in ONLY:
                continue
            try:
                t(br); print("PASS", bn, t.__name__, flush=True)
            except Exception:
                bad += 1; print("FAIL", bn, t.__name__); traceback.print_exc(limit=3)
        br.close()
node.kill()
print("RESULT:", "all passed" if not bad else "%d failed" % bad)
os._exit(1 if bad else 0)
