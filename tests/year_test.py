"""Tests for the year buttons of the customer list (crm.html v2.84) and the year in a new contract number (generator v13.45), against a FAKE backend
with frozen dates. Every customer is invented; nothing real is called.
Run:  python tests/year_test.py [screenshot_dir] [only=name]        FU_BROWSERS=chromium,webkit        BASE_REF=main (the version to compare with)"""
import datetime, glob, io, os, pathlib, subprocess, sys, tarfile, tempfile, traceback

from playwright.sync_api import sync_playwright

ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
sys.argv = [a for a in sys.argv if not a.startswith("only=")]
import auth_f3_test as f3
import home_test as ht

U, ROOT, SC = f3.USERS, f3.ROOT, "SEN/SC/NR/"
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}
DESK = {"viewport": {"width": 1280, "height": 800}}
KL = "Asia/Kuala_Lumpur"
DEC28, EVE, NEW, MID = "2026-12-28T10:00:00+08:00", "2026-12-31T23:59:00+08:00", "2027-01-01T00:01:00+08:00", "2027-06-15T10:00:00+08:00"
U["anise"] = dict(U["sales"], uid="u20", name="Anise")                                 # signs in as Sales, opens quotes and contracts
U["angelina"] = dict(U["sales"], uid="u21", name="Angelina", canRecordPayments=True)
f3.PAGES_OF["anise"], f3.PAGES_OF["angelina"] = f3.SALES_PAGES, f3.SALES_PAGES + ["invoices"]
WHO = {"admin": "SID-ADMIN", "anise": "SID-ANISE", "sales": "SID-SALES", "angelina": "SID-ANGELINA", "agent": "SID-AGENT"}   # Max, Anise, Ms Chong, Angelina, an agent


def con(co, no, date, status, signed="", **k):
    return dict(dict(contractNo=no, date=date, company=co, machineTitle="New Sen FX-330", currency="MYR", amount="1000", status=status, admin="NR", port="", savedAt="2026-12-01T04:00:00.000Z", salesRep="Manoel", signedDate=signed), **k)


CONTRACTS = [
    con("Quote DMY", SC + "26-0817", "24/1/2026", "Quotation Sent"), con("Draft", SC + "26-1001", "2026-05-02", "Quotation Draft"), con("Talks", SC + "26-1002", "2026-05-02", "Negotiating"),
    con("Follows", SC + "26-1003", "2026-05-02", "Following Up"), con("Contract", SC + "26-1004", "3/3/2026", "Sales Contract"), con("Confirmed", SC + "26-1005", "2026-05-02", "Confirmed"),
    con("Awaits", SC + "26-1006", "2026-05-02", "Awaiting Payment"), con("Won unpaid", SC + "26-1007(B)", "2026-05-02", "Closed (Won)", "2026-06-01"), con("Odd status", SC + "26-1008", "2026-05-02", "Something new"),
    con("Paid", SC + "26-1010", "2026-12-17", "Closed (Paid)"), con("Hold", SC + "26-1011", "2026-05-02", "On Hold"), con("Lost one", SC + "26-1012", "2026-05-02", "Lost"),
    con("Cancelled one", SC + "26-1013", "2026-05-02", "Cancelled"), con("Price list", "SEN/Q/NR/26-1014", "2026-05-02", "Price List"),
    con("Signed in 27", SC + "26-3100", "2026-12-20", "Closed (Paid)", "2027-01-05"),                       # 26- number, signed and paid in 2027: both years
    con("Midnight 27", SC + "26-3101", "2026-12-31T16:00:00.000Z", "Closed (Paid)"),                        # = 1 Jan 2027 in Malaysia
    con("Midnight 26", SC + "26-3102", "2026-12-31T15:59:00.000Z", "Closed (Paid)"),                        # = 31 Dec 2026, 23:59
    con("Bad date", SC + "26-0555", "??", "Lost"), con("No year at all", "OLD REF", "soon", "Lost"), con("Short date", "REF 7", "24/1/26", "Lost"),
    con("Old paid", SC + "25-1400", "2025-06-01", "Closed (Paid)"), con("Old open", SC + "25-1401", "2025-06-01", "Quotation Sent"),
    con("Twins", SC + "26-0900", "2026-02-02", "Lost"), con("Twins", SC + "27-0900", "2027-04-01", "Lost"), con("Next year", SC + "27-0817", "2027-01-02", "Quotation Sent"),
    con(f3.XSS, SC + "26-1015", f3.XSS, "Lost")]
NAMES = sorted({c["company"] for c in CONTRACTS} | {"No quotes yet"})
OPEN = {"Quote DMY", "Draft", "Talks", "Follows", "Contract", "Confirmed", "Awaits", "Won unpaid", "Odd status"}
DONE26 = {"Paid", "Hold", "Lost one", "Cancelled one", "Price list", "Midnight 26", "Bad date", "Short date", f3.XSS}
IN27 = {"Signed in 27", "Midnight 27", "Twins", "Next year"}
VIEW = {2026: {"cur": OPEN | DONE26 | IN27 | {"Old open", "No year at all"}, "prev": {"Old paid", "Old open", "No year at all"}},      # 2027 records are new in 2026 too, never hidden
        2027: {"cur": OPEN | IN27 | {"Old open", "No year at all"}, "prev": OPEN | DONE26 | {"Signed in 27", "Midnight 27", "Twins", "No year at all"}}}
CUSTS = [dict(company=n, addr="Johor", attn="", tel="", email="", port="", fax="", defaultRep="Manoel") for n in NAMES]
FOLLOW = [dict(id="f1", customer="Paid", contractNo=SC + "26-1010", date="2026-12-18", description="Asked", nextFollowupDate="2026-12-20", outcome="", type="Call", loggedAt="", loggedBy="Max")]


class Fake(ht.Fake):
    def __init__(self, nextno=None):
        super().__init__()
        self.sessions.update({s: w for w, s in WHO.items()}); self.contracts, self.nextno = CONTRACTS, list(nextno or [])

    def reply(self, method, action, q, b, kind, role):
        if kind == "session" and action == "auth_me":
            return dict(ok=True, user=U[role], exp=4e12, pages=f3.PAGES_OF[role])
        if kind == "session" and action == "crm_getAllContracts":
            return dict(ok=True, contracts=[dict(c) for c in CONTRACTS])
        if kind == "session" and action == "customerDB":
            return dict(customers=[dict(c) for c in CUSTS])
        if kind == "session" and action == "crm_getFollowups":
            return dict(ok=True, followups=[dict(f) for f in FOLLOW if not q.get("customer") or f["customer"] == q["customer"]])
        if kind == "session" and action == "nextNo" and self.nextno:
            r = self.nextno.pop(0); return r() if callable(r) else r
        return super().reply(method, action, q, b, kind, role if role in ("admin", "agent") else "sales" if role else role)


class Env(f3.Env):
    def __init__(self, br, at=DEC28, who="admin", dev=DESK, tz=KL, page="crm-c.html#customers", fake=None, base=None, wait="#customer-list .customer-list-header"):
        keep, f3.DESKTOP = f3.DESKTOP, dict(dev, timezone_id=tz)
        try:
            super().__init__(br, fake or Fake(), "none")
        finally:
            f3.DESKTOP = keep
        self.ctx.clock.install(time=datetime.datetime.fromisoformat(at)); self.now(at)
        self.ctx.add_init_script("try{sessionStorage.setItem('sen_sid','%s');sessionStorage.setItem('sen_sid_exp','4000000000000');}catch(e){}window.__opened=[];window.open=function(u){__opened.push(u);return null};" % WHO[who])
        self.page.set_default_timeout(20000)
        self.page.goto((base or BASE) + page)
        if wait:
            self.page.wait_for_selector(wait, state="attached"); self.page.wait_for_timeout(500)

    def now(self, at):
        self.ctx.clock.set_fixed_time(datetime.datetime.fromisoformat(at))

    def names(self):
        return set(self.page.evaluate("[...document.querySelectorAll('#customer-list .customer-item')].map(e => /selectCustomer\\((.*?)\\)$/.exec(e.getAttribute('onclick'))[1]).map(s => JSON.parse(s))"))

    def chips(self):   # {'2027': 13, '2026': 20, 'All': 27}: since v2.85 only the years
        return {" ".join(t.split()[:-1]).split(" ")[-1]: int(t.split()[-1]) for t in self.page.locator("#quick-filters .qf-chip").all_inner_texts()}

    def on(self):
        return self.page.locator("#quick-filters .qf-chip.active").all_inner_texts()

    def press(self, sel):
        self.page.click("#quick-filters " + sel); self.page.wait_for_timeout(100)

    def head(self):
        return self.page.inner_text(".customer-list-header")

    def shot(self, name):
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True); self.page.wait_for_timeout(3500); self.page.screenshot(path=str(SHOTS / name))

    def end(self):
        bad = self.errors + self.csp()
        assert not bad, bad
        assert not self.page.evaluate("window.__xss"), "XSS ran"
        assert self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "sideways scroll"
        self.close()


TESTS = []
test = lambda f: TESTS.append(f) or f


def same(got, want):
    assert got == want, "missing %s, too many %s" % (sorted(want - got), sorted(got - want))


@test
def each_view_at_each_date(br):
    for at, y in ((DEC28, 2026), (EVE, 2026), (NEW, 2027), (MID, 2027)):
        e = Env(br, at); c = e.chips()
        assert list(c)[:3] == [str(y), str(y - 1), "All"], c
        assert len(e.on()) == 1 and e.on()[0].startswith(str(y)), e.on()
        same(e.names(), VIEW[y]["cur"]); assert c[str(y)] == len(VIEW[y]["cur"]) and "%d and still open" % y in e.head(), (c, e.head())
        e.press("[data-year=prev]"); same(e.names(), VIEW[y]["prev"]); assert c[str(y - 1)] == len(VIEW[y]["prev"]) and e.head().endswith("· %d" % (y - 1)), e.head()
        e.press("[data-year=all]"); same(e.names(), set(NAMES)); assert c["All"] == len(NAMES) and e.head() == "Customers (%d)" % len(NAMES), e.head()
        e.press("[data-year=cur]"); same(e.names(), VIEW[y]["cur"]); e.end()


@test
def next_years_need_no_change(br):
    e = Env(br, "2028-02-01T09:00:00+08:00"); assert list(e.chips())[:3] == ["2028", "2027", "All"]
    same(e.names(), OPEN | {"Old open", "Next year", "No year at all"}); e.press("[data-year=prev]"); same(e.names(), IN27 | {"No year at all"}); e.end()


@test
def device_in_another_zone(br):   # the year is Malaysia's, not the device's
    for tz in ("Asia/Jakarta", "America/Los_Angeles", "Pacific/Auckland", "UTC"):
        for at, y in ((EVE, 2026), (NEW, 2027)):
            e = Env(br, at, tz=tz); assert list(e.chips())[0] == str(y), (tz, at, e.chips()); same(e.names(), VIEW[y]["cur"]); e.press("[data-year=prev]"); same(e.names(), VIEW[y]["prev"]); e.end()


@test
def a_search_sees_every_year(br):
    e = Env(br, MID); box = e.page.locator("#crm-search")
    for v in ("cur", "prev", "all"):
        e.press("[data-year=%s]" % v)
        for q, want in (("old paid", {"Old paid"}), ("NO QUOTES", {"No quotes yet"}), ("lost", {"Lost one"}), ("midnight", {"Midnight 26", "Midnight 27"})):
            box.fill(q); same(e.names(), want); assert "still open" not in e.head() and "2026" not in e.head(), e.head()
        box.fill("")
    e.press("[data-year=cur]"); same(e.names(), VIEW[2027]["cur"]); assert "Paid" not in e.names()
    assert list(e.chips()) == ["2027", "2026", "All"], e.chips()
    e.page.select_option("#crm-country", "Malaysia"); e.press("[data-year=prev]"); assert e.names() <= VIEW[2027]["prev"]; e.end()
    e = Env(br, MID, page="crm-c.html#customer=Old%20paid", wait="#customer-detail h2"); assert "Old paid" in e.page.inner_text("#customer-detail h2"); e.end()   # a link to one customer opens it whatever the year


@test
def the_page_follows_midnight(br):
    e = Env(br, EVE); assert "2026" in e.on()[0]; e.now(NEW); e.press("[data-year=cur]"); assert "2027" in e.on()[0]; same(e.names(), VIEW[2027]["cur"])
    e.page.reload(); e.page.wait_for_selector("#customer-list .customer-item"); e.page.wait_for_timeout(300); assert e.on()[0].startswith("2027"); e.end()


@test
def nothing_else_changes(br):   # against the version before: every other page part, count and customer page is the same in all three views. The parts v2.85 changed on purpose (calm_test.py) are left out: Day overview, the colour of the days in the Funnel, and the customer with a late follow-up
    tmp = tempfile.mkdtemp(prefix="year_old_")
    tarfile.open(fileobj=io.BytesIO(subprocess.run(["git", "archive", os.environ.get("BASE_REF", "main")], cwd=ROOT, capture_output=True, check=True).stdout)).extractall(tmp, filter="data")
    old_base = f3.serve(tmp)
    GRAB = """async names => { const o = {}, t = id => document.getElementById(id).innerHTML; const wait = ms => new Promise(r => setTimeout(r, ms));
        renderSnapshot(); renderTarget(); renderDashboard(); renderFunnel(); await wait(200);
        for (const id of ['tab-target', 'tab-dashboard', 'tab-funnel', 'tab-reps', 'crm-count', 'target-count', 'crm-country']) o[id] = t(id).replace(/color:#c0392b;font-weight:600|color:var\\(--text-muted\\)/g, '');
        for (const n of names) { await selectCustomer(n); await wait(30); o['c:' + n] = t('customer-detail').replace(/\\s+/g, ' '); }
        o.sums = JSON.stringify(STATE.customers.map(c => [c.company, c.contracts.length, c.openValueRM, c.activeContracts, c.totalSpent, c.totalConfirmed, c.latestStatus]).sort());
        return o; }"""
    CALM = [n for n in NAMES if n != "Paid"]
    for at in (DEC28, MID):
        a = Env(br, at, base=old_base); want, wc = a.page.evaluate(GRAB, CALM), a.chips(); a.press("[data-year=all]"); all_old = a.names(); a.end()
        b = Env(br, at); c = b.chips(); b.press("[data-year=all]"); same(b.names(), all_old); b.end()
        assert c == {k: wc[k] for k in list(wc)[:3]}, (c, wc)
        for v in ("cur", "prev", "all"):
            b = Env(br, at); b.press("[data-year=%s]" % v); got = b.page.evaluate(GRAB, CALM); b.end()
            assert [k for k in want if want[k] != got[k]] == [], (at, v, [k for k in want if want[k] != got[k]])


@test
def every_account_phone_and_desktop(br):
    for who in WHO:
        for tag, dev in (("phone", PHONE), ("desktop", DESK)):
            for at, y in ((DEC28, 2026), (NEW, 2027)):
                e = Env(br, at, who, dev); same(e.names(), VIEW[y]["cur"])
                b = e.page.locator("#quick-filters [data-year]"); assert b.count() == 3
                tops = {round(b.nth(i).bounding_box()["y"]) for i in range(3)}; assert len(tops) == 1, "the three buttons are not on one line"
                b.nth(1).click(); same(e.names(), VIEW[y]["prev"]); b.nth(0).click()
                if who == "admin":
                    e.shot("customers_%s_%s.png" % (y, tag))
                e.end()
    e = Env(br, NEW, page="crm.html?classic=1#customers"); same(e.names(), VIEW[2027]["cur"]); e.end()   # the classic page


@test
def same_last_four_digits_in_two_years(br):   # find.html, and what a press opens
    e = Env(br, MID, page="find.html?q=0817", wait="main .p-row"); t = e.page.inner_text("main"); assert "26-0817" in t and "27-0817" in t and "2 matches" in t, t; e.end()
    for q, name in (("26-0817", "Quote DMY"), ("27-0817", "Next year"), (SC + "26-0817", "Quote DMY")):
        e = Env(br, MID, page="find.html?q=" + q, wait="main h1"); assert e.page.inner_text("main h1") == name; e.page.locator("#f-con .p-row").first.click()
        assert e.page.evaluate("decodeURIComponent(__opened[0])").endswith(q[-7:]), e.page.evaluate("__opened"); e.end()
    e = Env(br, MID, page="find.html?q=0900", wait="main h1"); t = e.page.inner_text("#f-con"); assert "26-0900" in t and "27-0900" in t; e.end()


def new_number(br, page, at, tz, nextno):
    f = Fake(nextno); e = Env(br, at, "anise", tz=tz, page=page, fake=f, wait="#f-contract-no")
    e.page.evaluate("fetchNextNo()"); e.page.wait_for_timeout(700); v = e.page.input_value("#f-contract-no")
    st = e.page.evaluate("[document.getElementById('f-contract-no').style.borderColor, (validateContractNo(), document.getElementById('f-contract-no').style.borderColor)]"); assert st[1] == "", st
    e.end(); return v


@test
def the_year_of_a_new_number(br):
    one, last = dict(next=1, last=0), dict(next=3132, last=3131)
    for page in ("generator.html", "index.html?classic=1"):
        for tz in (KL, "Asia/Jakarta", "America/Los_Angeles"):
            assert new_number(br, page, EVE, tz, [last] * 4) == SC + "26-3132"
            assert new_number(br, page, NEW, tz, [one] * 4) == SC + "27-0001", (page, tz)
        assert new_number(br, page, DEC28, "Pacific/Auckland", [last] * 4) == SC + "26-3132"


@test
def midnight_while_the_number_is_on_its_way(br):
    one, last = dict(next=1, last=0), dict(next=3132, last=3131)
    for page in ("generator.html", "index.html?classic=1"):
        f = Fake(); e = Env(br, EVE, "anise", page=page, fake=f, wait="#f-contract-no"); e.page.wait_for_timeout(500)
        f.nextno = [lambda: (e.now(NEW), last)[1], one]
        e.page.evaluate("fetchNextNo()"); e.page.wait_for_timeout(900); assert e.page.input_value("#f-contract-no") == SC + "27-0001", e.page.input_value("#f-contract-no"); e.end()


if __name__ == "__main__":
    BASE, bad = f3.serve(ROOT), 0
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
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1500:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
