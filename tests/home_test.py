"""Tests for the simple version (home.html, find.html, more.html, shell.js) against a FAKE backend. Every customer is invented; nothing real is called.
Run:  python tests/home_test.py [screenshot_dir] [only=name]        FU_BROWSERS=chromium,webkit"""
import datetime, glob, os, sys, time, traceback

from playwright.sync_api import sync_playwright

ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
sys.argv = [a for a in sys.argv if not a.startswith("only=")]
import followday_test as fd
import today_test as tt

f3, DAY, XSS = fd.f3, fd.DAY, fd.XSS
ago = tt.ago
SC = "SEN/SC/NR/"
NOW = int(time.time() * 1000)
U = f3.USERS
U["payer"] = dict(U["sales"], uid="u6", name="Payer", canRecordPayments=True)
U["clerk"] = dict(U["sales"], uid="u8", name="Clerk", canRecordInvoices=True)
U["both"] = dict(U["sales"], uid="u9", name="Both", canRecordInvoices=True, canRecordPayments=True)
for k in ("payer", "clerk", "both"):
    f3.PAGES_OF[k] = f3.SALES_PAGES + ["invoices"]
f3.PAGES_OF["admin"] = f3.ALL_PAGES + ["invoices"]
f3.PAGES_OF["agent"] = ["crm", "generator"]


def con(no, co, item, cur, amount, status="Quotation Sent", days=5, rep="", **k):
    return dict(dict(contractNo=SC + no, date=ago(days), company=co, machineTitle=item, currency=cur, amount=amount, status=status, salesRep=rep, signedDate="", savedAt=ago(days) + "T04:00:00.000Z"), **k)


CONTRACTS = [
    con("26-2921", "PT. Orchid Duta Sarana", "New Sen FX-450 7C", "USD", 480000, days=50), con("26-3059", "Orchid Duta Sarana", "SD-350S Slitter", "USD", 45700, days=15),
    con("26-2714", "PT Orchid Duta Sarana", "Parts", "USD", 1250, "Closed (Paid)", 90), con("26-2715", "PT Orchid Duta Sarana", "Service", "USD", 300, "Lost", 95), con("26-2716", "PT Orchid Duta Sarana", "Blade", "USD", 200, "On Hold", 96),
    con("26-2717", "PT Orchid Duta Sarana", "New Sen SMP-320", "USD", 98000, "Deposit Received", 97),
    con("26-2887", "Tulip Label Sdn. Bhd.", "2 x New Sen FX-330", "MYR", 468700, days=2), con("26-2887(B)", "Tulip Label Sdn. Bhd.", "2 x New Sen FX-330", "MYR", 368700, days=2),
    con("25-3118", "Rose Print", "Lamp", "MYR", 350, days=400), con("26-3118", "Daisy Sticker", "Ceramic Connector", "MYR", 350, days=0), con("26-3118", "Daisy Sticker", "Old line", "MYR", 1, days=1),
    con("26-3000", "Lily Label Indonesia", "Roller", "USD", 100, days=9), con("26-3001", "PT Lily Label", "Roller", "USD", 100, days=9), con("26-3002", "Lily Label Sdn Bhd", "Roller", "MYR", 100, days=9),
    con("26-3003", XSS, XSS, "MYR", 5, days=8)]
CUSTS = [dict(company="PT Orchid Duta Sarana", addr="Jl. Mawar 1, Jakarta", tel="0812-555-0101", email="orchid@example.com", attn="Mr Tan", defaultRep="Max"),
         dict(company="Tulip Label Sdn. Bhd.", addr="Johor", tel="", email="", attn="", defaultRep="Wilson"), dict(company="Quiet Customer", addr="", tel="", email="", attn="", defaultRep="Manoel")]
FOLLOW = [dict(id="f1", customer="Orchid Duta Sarana", contractNo="", date=ago(1), type="WhatsApp", description="Asked about the FX-450", outcome="", nextFollowupDate="", loggedAt="", loggedBy="Max"),
          dict(id="f2", customer="PT ORCHID DUTA SARANA", contractNo="", date=ago(15), type="Quote sent", description="SD-350S", outcome="", nextFollowupDate="", loggedAt="", loggedBy="Max")]


def inv(no, co, cur, amount, day, payment="Not recorded", contracts=(), **k):
    return dict(dict(invoiceNo=no, date=day, customer=co, category="Parts/Consumables", currency=cur, amount=amount, contracts=list(contracts), ref="", link="", payment=payment, paid=amount if payment == "Paid" else 0, left=0 if payment == "Paid" else amount, payments=[]), **k)


LASTM = (datetime.date.fromisoformat(DAY).replace(day=1) - datetime.timedelta(days=1)).isoformat()[:7]
INVOICES = [inv("S26-1511", "ORCHID DUTA SARANA", "USD", 1250, LASTM + "-12", "Paid", [SC + "26-2714"]), inv("S26-2204", "TULIP LABEL", "MYR", 12400, LASTM + "-18"), inv("S26-2198", "ROSE PRINT", "USD", 3150, LASTM + "-16", "Part paid", paid=150, left=3000),
            inv("S26-2100", "Walk-in " + XSS, "MYR", 696, LASTM + "-14"), inv("S26-2099", "DAISY STICKER", "MYR", 428, LASTM + "-10")] + [inv("S26-20%02d" % n, "Asia %d" % n, "MYR", 100 + n, LASTM + "-01") for n in range(8)]
WAIT = [dict(tt.person("L%d" % n, "Person %d" % n), want="Wants a slitter", country="Pakistan", draft="Hi %d" % n, last=NOW - n * 1000, said="Do you have a slitter?") for n in range(1, 8)]


MONEY = [dict(contractNo=SC + "27-%04d" % n, customer="Customer %d" % n, currency="USD", amount=1000 + n, label="Balance", note="Before Delivery", day="2027-01-%02d" % (28 - n)) for n in range(1, 13)]


class Fake(fd.Fake):
    def __init__(self, items=fd.ITEMS, wait=WAIT):
        super().__init__(items)
        self.sessions.update({"SID-PAYER": "payer", "SID-CLERK": "clerk", "SID-BOTH": "both"})
        self.wait, self.broken, self.refused, self.slow, self.contracts, self.invoices = wait, set(), set(), {}, CONTRACTS, INVOICES

    def handle(self, route, request):
        for a, s in self.slow.items():
            if "action=" + a in request.url:
                time.sleep(s)
        super().handle(route, request)

    def reply(self, method, action, q, b, kind, role):
        if action in self.broken:
            return dict(ok=False, error="The system is busy")
        if action in self.refused:
            return self.forbid()
        if kind == "session" and action != "auth_me":
            if action == "crm_getAllContracts":
                return dict(ok=True, contracts=self.contracts if role != "agent" else [c for c in self.contracts if "Tulip" in c["company"]])
            if action == "customerDB":
                return dict(customers=CUSTS)
            if action == "crm_getFollowups":
                return dict(ok=True, followups=FOLLOW)
            if action == "crm_leads" and role == "admin":
                return dict(ok=True, list=dict(readAt=NOW - 3600000, web={}, items=self.wait), marks={}, replied={})
            if action == "crm_getTasks":
                return dict(ok=True, tasks=[])
            if action == "mon_home":   # v1.3 of home.js; the money pages themselves: money_test.py
                return dict(ok=True, today=DAY, later=False, waiting=MONEY, unmatched=[]) if role in ("payer", "both", "admin") else self.forbid()
            if action == "mon_old":
                return dict(ok=True, check=[], done=[], today=DAY) if role in ("payer", "both", "admin") else self.forbid()
            if action == "bank_get":
                return dict(ok=True, today=DAY, day="", count=0) if role == "admin" else self.forbid()
            if action == "mon_of":
                return dict(ok=True, deals=[], invoices={}, later=False) if role in ("payer", "both", "clerk", "admin") else self.forbid()
            if action == "mon_words":
                return dict(ok=True, words={}, later=False) if role not in ("agent",) else self.forbid()
            if action == "inv_list":
                return dict(ok=True, rates={}, invoices=self.invoices) if "invoices" in f3.PAGES_OF[role] else self.forbid()
            if role in ("payer", "clerk", "both"):
                role = "sales"
        return super().reply(method, action, q, b, kind, role)


class Env(fd.Env):
    def __init__(self, br, fake, ident="admin", phone=True, page="home.html", wait=".p-row"):
        f3.DESKTOP, keep = (fd.PHONE if phone else {"viewport": {"width": 1280, "height": 800}}), f3.DESKTOP
        extra = ident in ("payer", "clerk", "both")
        try:
            f3.Env.__init__(self, br, fake, "none" if extra else ident)
        finally:
            f3.DESKTOP = keep
        if extra:
            self.ctx.add_init_script("try{if(!localStorage.getItem('sen_sid')){localStorage.setItem('sen_sid','SID-%s');localStorage.setItem('sen_sid_exp',String(Date.now()+3600e3));}}catch(e){}" % ident.upper())
        self.ctx.add_init_script(fd.CLIP)
        self.page.set_default_timeout(15000)
        self.go(page, wait)

    def go(self, page, wait=".p-row"):
        self.page.goto(fd.BASE + page)
        if wait:
            self.page.wait_for_selector(wait)
        self.page.wait_for_timeout(700)

    def shot(self, name, full=False):   # WebKit's screenshot adds a style of its own, which the page's policy refuses: not a fault of the page
        seen = self.csp(); super().shot(name, full); self.page.evaluate("v => { window.__csp = v }", seen)

    def text(self, sel="main"):
        return self.page.inner_text(sel).replace("\n", " ")

    def menu(self):
        return [t.strip() for t in self.page.locator(".sh-nav a").all_inner_texts()]

    def heads(self):
        return self.page.locator("main h2:visible").all_inner_texts()

    def wide(self):
        assert self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "wider than the screen"


TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def each_role_sees_its_own_home(br):
    full = ["Home", "Customers", "New", "Invoices", "More"]
    want = dict(admin=(full, ["Follow up today", "Cash in bank", "Waiting for your reply"]), payer=(full, ["Waiting for money"]), clerk=(full, ["Invoices"]), both=(full, ["Waiting for money", "Invoices"]),
                sales=(["Home", "Customers", "New", "More"], ["Latest quotes and contracts"]), agent=(["Home", "Customers", "New", "More"], ["Your contracts"]))
    for who, (menu, heads) in want.items():
        for phone in (True, False):
            f = Fake(); e = Env(br, f, who, phone)
            assert e.menu() == menu and e.heads() == heads, (who, e.menu(), e.heads())
            asked = {c["action"] for c in f.calls}
            assert who == "admin" or not asked & {"crm_fuDay", "crm_leads", "crm_getTasks"}, asked
            assert who in ("clerk", "both") or "inv_list" not in asked, asked
            assert who in ("payer", "both", "admin") or not [a for a in asked if a.startswith("mon_")], asked; assert who == "admin" or "bank_get" not in asked, asked
            assert "Loading" not in e.text() and "Could not" not in e.text(), e.text()
            nav = e.page.locator(".sh-nav").bounding_box(); assert (nav["y"] > 700) == phone, nav
            e.wide(); e.shot("home_%s_%s.png" % (who, "phone" if phone else "desktop")); e.end()


@test
def admin_lists(br):
    for phone, n in ((True, 3), (False, 5)):
        f = Fake(); e = Env(br, f, phone=phone); row = e.page.locator("#fu5 .fu5-i")
        assert row.count() == n and e.page.locator("#wait-c .p-row").count() == n
        assert "Acme Labels" in row.nth(0).inner_text() and "Sen FX-330 · MYR 185,000 · 21 days" in row.nth(0).inner_text(), row.nth(0).inner_text()
        assert "All 7" in e.text("#wait-h") and "Person 1 · Pakistan" in e.text("#wait-c") and "Wants a slitter · 1 day" in e.text("#wait-c")
        e.tap(row.nth(0).locator(".p-tx")); assert "has your boss seen" in row.nth(0).inner_text() and "Send to Mr Tan" in row.nth(0).inner_text()
        if phone:
            e.tap(e.page.locator("#fu-h button")); assert row.count() == 5
        e.end()


@test
def copy_undo_and_double_press(br):
    f = Fake(); e = Env(br, f); row = e.page.locator("#fu5 .fu5-i")
    b = row.nth(0).locator("button.k").bounding_box(); e.page.mouse.dblclick(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); e.page.wait_for_timeout(1100)
    assert len(e.clip()) == 1 and e.clip()[0]["inTap"] and [a for a, _ in f.sent] == ["crm_fuCopy"], (e.clip(), f.sent)
    assert "Done" in row.nth(0).inner_text() and "Followed up 11:32" in row.nth(0).inner_text() and row.count() == 4, "the done row stays where it is, the next one is added below"
    e.tap(row.nth(0).get_by_role("button", name="Undo")); assert not f.rows and row.nth(0).locator("button.k").count() == 1 and [a for a, _ in f.sent] == ["crm_fuCopy", "crm_fuUndo"]
    f.fail = [dict(ok=False, error="The system is busy")]
    e.tap(row.nth(1).locator("button.k")); assert "Copied, but not recorded: The system is busy" in row.nth(1).inner_text(); e.page.wait_for_timeout(900)
    e.tap(row.nth(1).locator("button.k")); assert "Done" in row.nth(1).inner_text() and f.sent[-1][1]["rid"] == f.sent[-2][1]["rid"]
    e.page.evaluate("window.__mode='refused'"); n = len(f.sent)
    e.tap(row.nth(2).locator("button.k")); assert "nothing was recorded" in row.nth(2).inner_text() and len(f.sent) == n
    assert e.page.locator("#wait-c button.k").count() == 0, "no Copy for the people waiting (calm_test.py)"
    e.page.evaluate("window.__mode='ok'"); e.go("home.html"); assert "Rose" not in e.text("#fu5"), "after a reload what is left comes first"
    e.end()


@test
def lists_that_cannot_be_loaded(br):
    f = Fake(); f.broken = {"crm_fuDay", "crm_leads"}; e = Env(br, f, wait=".p-bad"); assert e.text().count("Could not load this list: The system is busy") == 2, e.text()
    f.broken = set(); e.tap(e.page.locator("#fu5 .p-a")); e.page.wait_for_timeout(500); assert e.page.locator("#fu5 .fu5-i").count() == 3; e.end()
    for who, a in (("payer", "mon_home"), ("clerk", "inv_list"), ("sales", "crm_getAllContracts")):
        f = Fake(); f.refused = {a}; e = Env(br, f, who, wait=".p-bad"); assert e.text().count("Could not load this list: Not available for your account.") == 1, e.text(); e.end()
    f = Fake(None, []); e = Env(br, f, wait=None); e.page.wait_for_timeout(800); assert "No list yet today" in e.text() and "Nobody is waiting." in e.text(); e.end()
    f = Fake(); f.slow = {"crm_getAllContracts": 3}; e = Env(br, f, "sales", wait=".sh-nav a"); e.page.wait_for_selector(".p-row"); assert "Daisy Sticker" in e.text() and "New quote or contract" in e.text(); e.end()


@test
def money_and_months(br):
    e = Env(br, Fake(), "both", False); t = e.text("#mny")
    assert "All" in t and "All 12" not in t and "Customer 1 27-0001 · Balance · before delivery USD 1,001" in t and e.page.locator("#mny-c .p-row").count() == 10 and not e.page.locator("#unm").is_visible(), t
    e.page.get_by_role("button", name="All", exact=True).click(); assert e.page.locator("#mny-c .p-row").count() == 12
    m = e.page.locator("#mon-c .p-row").all_inner_texts(); assert len(m) == 2 and "None yet" in m[0] and "13 invoices" in m[1] and e.page.locator("#mon .x").inner_text() == "Add invoice", m
    assert e.page.locator("#mny-c a").first.get_attribute("href") == "money.html?for=SEN%2FSC%2FNR%2F27-0001" and e.page.locator("#mny .x, .p-b.x").first.get_attribute("href") == "money.html" and e.page.locator("#mon .x").get_attribute("href") == "invoices.html"
    e.end()


@test
def search_cases(br):
    f = Fake(); e = Env(br, f, page="find.html?q=orchid"); t = e.text()
    assert t.startswith("PT Orchid Duta Sarana Indonesia · customer of Max Mr Tan · 0812-555-0101 · orchid@example.com WhatsApp Call New quote"), t
    assert "All 6" in e.text("#f-con") and "26-3059 · USD 45,700" in e.text("#f-con") and "S26-1511" in e.text("#f-inv") and "Paid" in e.text("#f-inv") and "Asked about the FX-450" in e.text("#f-fu") and "All 2" in e.text("#f-fu"), t
    assert e.page.locator(".p-acts a").nth(0).get_attribute("href") == "https://wa.me/628125550101" and "customer=PT%20Orchid" in e.page.locator(".p-acts a").nth(2).get_attribute("href")
    e.wide(); e.shot("find_phone.png", True)
    e.tap(e.page.locator("#f-con button", has_text="All 6")); rows = e.page.locator("#f-con .p-row").all_inner_texts()
    word = {n: next(r for r in rows if n in r).split("\n")[-1] for n in ("2921", "2714", "2715", "2716", "2717")}
    assert word == {"2921": "Quoted", "2714": "Paid", "2715": "Lost", "2716": "On hold", "2717": "Signed"}, word
    e.page.evaluate("window.open=(u,t)=>{window.__open=[u,t]}"); e.page.locator("#f-con .p-row", has_text="2921").click()
    assert e.page.evaluate("window.__open") == ["generator.html?preview=SEN%2FSC%2FNR%2F26-2921", "_blank"]

    def ask(q):
        e.page.fill("#sh-q", q); e.page.wait_for_timeout(450); return e.text()
    for q in ("p.t. ORCHID", "orchidduta", "duta  orchid", "PT. Orchid Duta Sarana", "26-2921", "2921", "sen/sc/nr/26-2921", "1511", "S26-1511", "s261511"):
        assert ask(q).startswith("PT Orchid Duta Sarana"), (q, e.text())
    for q in ("2887", "26-2887", "26-2887(b)", "tulip label", "TULIP LABEL SDN BHD", "S26-2204"):
        assert ask(q).startswith("Tulip Label Sdn. Bhd."), (q, e.text())
    assert "26-2887(B)" in (ask("2887(b)") and e.page.locator("#f-con .p-row").first.inner_text()), "the number that was typed stands first"
    t = ask("3118"); assert t.startswith("2 matches") and "Rose Print" in t and "Daisy Sticker" in t and "Ceramic" in t and "Old line" not in t, t
    e.shot("find_several_phone.png"); e.tap(e.page.locator(".p-row", has_text="Rose Print")); assert e.text().startswith("Rose Print") and "S26-2198" in e.text("#f-inv")
    e.page.go_back(); e.page.wait_for_timeout(400); assert e.text().startswith("2 matches")
    t = ask("lily label"); assert t.startswith("3 matches"), t                                   # PT … and … Sdn Bhd are not put together
    t = ask("quiet"); assert t.startswith("Quiet Customer customer of Manoel") and "None yet." in t and "WhatsApp" not in t, t
    assert ask("zzz").startswith("Nothing found") and ask("a").startswith("Type") is False
    assert "Type a customer name" in ask("") and "onerror" in ask("26-3003")
    e.end()


@test
def invoice_of_a_similar_name_stays_its_own(br):   # never a guess: an invoice under the wrong customer is worse than a second match
    f = Fake(); f.invoices = INVOICES + [inv("S26-9001", "TULIP LABEL INDUSTRIES PENANG", "MYR", 999, LASTM + "-20"), inv("S26-9002", "ORCHID", "MYR", 998, LASTM + "-20")]
    e = Env(br, f, page="find.html?q=tulip%20label"); t = e.text(); assert t.startswith("2 matches") and "PENANG" in t, t
    e.tap(e.page.locator(".p-row", has_text="Sdn. Bhd.").first); assert "S26-2204" in e.text("#f-inv") and "9001" not in e.text("#f-inv")
    for q, who, mine in (("9001", "TULIP LABEL INDUSTRIES PENANG", "S26-9001"), ("9002", "ORCHID", "S26-9002"), ("1511", "PT Orchid Duta Sarana", "S26-1511")):
        e.page.fill("#sh-q", q); e.page.wait_for_timeout(450); assert e.text().startswith(who) and mine in e.text("#f-inv"), (q, e.text())
    e.end()


@test
def sign_in_returns_to_the_same_part(br):   # the session ended: sign-in goes back to the part of the CRM, and never writes a customer name from the # into the address
    import urllib.parse
    for at, back in (("crm-c.html#inquiries", "crm-c.html#inquiries"), ("crm-c.html#customer=PT%20Orchid", "crm-c.html"), ("find.html?q=2887", "find.html?q=2887")):
        f = Fake(); e = Env(br, f); f.sessions.clear(); e.page.goto("about:blank"); e.page.goto(fd.BASE + at); [e.page.wait_for_timeout(300) for _ in range(40) if "/login.html?" not in e.page.url]
        got = urllib.parse.parse_qs(urllib.parse.urlparse(e.page.url).query)["next"][0]; assert got == back, (at, got)
        e.ctx.close()


@test
def search_from_any_page_by_role(br):
    for who, invoices in (("sales", False), ("agent", False), ("payer", True), ("admin", True)):
        f = Fake(); e = Env(br, f, who, False); e.page.fill("#sh-q", "2204" if invoices else "tulip"); e.page.press("#sh-q", "Enter"); e.page.wait_for_url("**/find.html?q=*"); e.page.wait_for_selector("h1"); e.page.wait_for_timeout(500)
        assert e.text().startswith("Tulip Label Sdn. Bhd.") and (e.page.locator("#f-inv").count() == 1) == invoices and ("inv_list" in {c["action"] for c in f.calls}) == invoices, (who, e.text())
        if who == "payer":
            assert e.page.locator("#f-inv a.p-b").get_attribute("href") == "money.html?for=S26-2204"
        e.wide(); e.shot("find_%s_desktop.png" % who); e.end()
    f = Fake(); f.refused = {"inv_list", "crm_getFollowups"}; e = Env(br, f, "payer", page="find.html?q=orchid", wait="h1"); assert "Could not" not in e.text() and e.text().startswith("PT Orchid"); e.end()
    f = Fake(); f.broken = {"customerDB"}; e = Env(br, f, page="find.html?q=orchid", wait="h1"); assert "Could not load the customer file: The system is busy" in e.text() and "26-2921" in e.text(); e.end()
    f = Fake(); f.slow = {"customerDB": 3}; e = Env(br, f, page="find.html?q=orchid", wait=None); e.page.wait_for_selector("h1"); assert "Mr Tan" in e.text(); e.end()


@test
def shared_menu_on_every_page(br):
    pages = dict([("crm-c.html#customers", "Customers"), ("crm-c.html#inquiries", "More"), ("crm-c.html#target", "More"), ("crm-c.html#dashboard", "More"), ("invoices.html", "Invoices"), ("deals.html", "More"), ("users.html", "More"), ("today.html#numbers", "More"), ("quick-inquiry.html", "More"), ("generator.html", "New"), ("more.html", "More"), ("team.html", "More")])
    for phone in (True, False):
        for page, on in pages.items():
            if page == "deals.html" and phone or page == "team.html" and not phone:
                continue
            e = Env(br, Fake(), phone=phone, page=page, wait=".sh-nav a.on"); e.page.wait_for_timeout(900)
            assert e.page.locator(".sh-nav a.on").inner_text().strip() == on and len(e.menu()) == 5, page
            for old in (".topbar", ".tab-bar", "#nav"):
                assert not e.page.locator(old).count() or not e.page.locator(old).first.is_visible(), (page, old)
            assert e.page.locator("#sh-q").is_visible() and e.page.locator("#sh-q").evaluate("i=>i.offsetHeight") >= 40, page
            e.wide(); e.shot("page_%s_%s.png" % (page.split(".")[0] + ("_" + page.split("#")[1] if "#" in page else ""), "phone" if phone else "desktop")); e.end()


@test
def old_addresses(br):
    e = Env(br, Fake(), page="crm.html", wait=None)
    for a in ("crm.html", "crm-c.html", "today.html"):
        e.page.goto(fd.BASE + a); e.page.wait_for_url("**/home.html"); e.page.wait_for_selector(".p-row")
    for h, tab in (("inquiries", "tab-inquiries"), ("customers", "tab-crm"), ("target", "tab-target"), ("snapshot", "tab-snapshot"), ("funnel", "tab-funnel")):
        e.page.goto(fd.BASE + "home.html"); e.page.wait_for_timeout(300); e.page.goto(fd.BASE + "crm.html#" + h); e.page.wait_for_selector("#" + tab, state="visible"); assert "crm-c.html#" + h in e.page.url
    e.page.goto(fd.BASE + "find.html?q=tulip"); e.page.wait_for_selector("h1"); e.page.wait_for_timeout(500); e.tap(e.page.locator(".p-acts a", has_text="Details"))
    e.page.wait_for_selector("#customer-detail >> text=Tulip Label")
    e.errors[:] = [x for x in e.errors if "due to access control checks" not in x]; e.end()   # WebKit's words for a request that was cut off by going to the next page
    f = Fake(); e = Env(br, f, "legacy-admin", False, page="crm.html", wait=None); e.page.wait_for_timeout(1200)
    assert e.page.url.endswith("crm-c.html") and e.page.locator(".tab-bar").is_visible() and not e.page.locator(".sh").count(), "an old-key device keeps the old page"
    e.page.goto(fd.BASE + "home.html"); e.page.wait_for_url("**/crm-c.html"); e.end()


@test
def more_by_role(br):
    all_ = ["Signed / Lost", "Target " + DAY[:4], "Charts", "All enquiries", "Add an enquiry", "Agents and staff", "Users", "Settings"]
    for who, want in (("admin", all_), ("sales", all_[:5]), ("agent", ["Target " + DAY[:4], "Charts", "All enquiries"])):
        f = Fake(); e = Env(br, f, who, page="more.html"); got = e.page.locator(".p-c > .p-row .p-t, .p-c > details > summary .p-t").all_inner_texts(); assert got == want, (who, got)
        e.shot("more_%s_phone.png" % who); e.tap(e.page.locator("summary")); assert "Funnel" in e.text()
        e.page.evaluate("sessionStorage.setItem('sen_q_x','1')"); left = "Object.keys(localStorage).concat(Object.keys(sessionStorage)).filter(k=>/^sen_(q_|sid|user|pages)/.test(k))"
        assert len(e.page.evaluate(left)) >= 4 and e.page.evaluate("Auth.clearSession()," + left) == [], "nothing of the account stays after signing out"
        e.go("more.html"); e.tap(e.page.get_by_role("button", name="Sign out")); e.page.wait_for_timeout(500); assert "auth_logout" in {c["action"] for c in f.calls}; e.end()


if __name__ == "__main__":
    fd.BASE, bad = f3.serve(f3.ROOT), 0
    with sync_playwright() as p:
        for name in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
            try:
                br = getattr(p, name).launch()
            except Exception:
                exe = sorted(glob.glob(os.path.expanduser(r"~/AppData/Local/ms-playwright/chromium-*/chrome-win*/chrome.exe"))) if name == "chromium" else []
                if not exe:
                    bad += 1; print("  FAIL %s could not be started" % name); continue
                br = p.chromium.launch(executable_path=exe[-1])
            for t in [t for t in TESTS if not ONLY or t.__name__ in ONLY]:
                try:
                    t(br); print("  PASS %s %s" % (name, t.__name__), flush=True)
                except Exception:
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1300:]), flush=True)
            print("%s finished, %d failed so far" % (name, bad), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
