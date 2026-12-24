"""Tests for today.html v1.7 against a FAKE backend: My pipeline (biggest open quote per customer, customer file first), "Follow up today" (day-list.js,
the same card as in the CRM) and the people waiting.  All customers are invented; nothing real is called.   Run:  python tests/today_test.py [screenshot_dir]"""
import datetime, glob, os, sys, time, traceback

from playwright.sync_api import sync_playwright
import followday_test as fd

f3, DAY, AT, XSS = fd.f3, fd.DAY, fd.AT, fd.XSS
ago = lambda n: (datetime.date.fromisoformat(DAY) - datetime.timedelta(days=n)).isoformat()
N = [0]


def q(co, amount, days, cur="USD", rep="", status="Quotation Sent", machine="New Sen FX-330"):
    N[0] += 1
    return dict(contractNo="SEN/SC/NR/26-%d" % (7000 + N[0]), date=ago(days), company=co, machineTitle=machine, currency=cur, amount=amount, status=status, salesRep=rep, signedDate="")


CUSTS = [dict(company=c, defaultRep=r) for c, r in (("Big Then Small", "Max"), ("Other Rep Co", "Wilson"), ("Max File Co", "Max"), ("Empty File Co", ""), ("Ringgit Co", "Max"), ("Neha Label", "Max"), ("Won Later Co", "Max"), ("Old Co", "Max"))]
CONTRACTS = [
    q("Big Then Small", 480000, 40, machine="New Sen FX-450"), q("Big Then Small", 388, 3, machine="Roller"),                  # a later parts quote does not hide the machine
    q("Other Rep Co", 900000, 5, rep="Max"),                                                                                   # the customer file says Wilson
    q("Max File Co", 100000, 60, rep="Wilson"),                                                                                # the customer file says Max
    q("Empty File Co", 50000, 5, rep="Max"), q("Empty File Co", 70000, 5, rep="Wilson"), q("Not In File Co", 20000, 5, rep="Max"),   # no owner in the file: the contract
    q("Ringgit Co", 84000, 10, cur="MYR"), q("Ringgit Co", 21000, 9), q("Ringgit Co", 30000, 8, cur="SGD"),                    # compared in USD
    q("Neha Label", 500000, 5), q("Old Co", 700000, 400), q("Won Later Co", 300000, 50), q("Won Later Co", 310000, 5, status="Confirmed")]
WAITING = dict(readAt=int(time.time() * 1000) - 3600000, web={}, items=[])


def person(i, name, group="lead", state="open"):
    return dict(id=i, name=name, company="", group=group, state=state, at=0, last=1, since=int(time.time() * 1000) - 86400000, refs=[], channels=["WhatsApp"], ch="WhatsApp", phone="", mail="", country="", want="", said="", url="", draft="")


class Fake(fd.Fake):
    def __init__(self, items=fd.ITEMS, leads=None, tasks=()):
        super().__init__(items)
        self.leads = dict(WAITING, items=[person("L1", "A"), person("L2", XSS, "customer"), person("L3", "C", "vietnam"), person("L4", "D", state="replied")]) if leads is None else leads
        self.tasks, self.broken = list(tasks), set()

    def reply(self, method, action, q_, b, kind, role):
        if action in self.broken:
            return dict(ok=False, error="The system is busy")
        if action == "crm_getAllContracts":
            return dict(ok=True, contracts=CONTRACTS)
        if action == "customerDB":
            return dict(customers=CUSTS)
        if action == "crm_getFollowups":
            return dict(ok=True, followups=[dict(customer="Max File Co", date=ago(2))])
        if action == "crm_getTasks":
            return dict(ok=True, tasks=self.tasks)
        if action == "crm_leads":
            return dict(ok=True, list=self.leads or None, marks={}, replied={})
        return super().reply(method, action, q_, b, kind, role)


class Env(fd.Env):
    def __init__(self, br, fake, ident="admin", phone=True, broken=()):
        f3.DESKTOP, keep = (fd.PHONE if phone else {"viewport": {"width": 1440, "height": 900}}), f3.DESKTOP
        try:
            f3.Env.__init__(self, br, fake, ident)
        finally:
            f3.DESKTOP = keep
        self.ctx.add_init_script(fd.CLIP)
        self.ctx.add_init_script("try{localStorage.setItem('sen_fx_rm',JSON.stringify({day:new Date(Date.now()+288e5).toISOString().slice(0,10),rates:{USD:1,MYR:4.2,SGD:1.25}}))}catch(e){}")
        fake.broken |= set(broken)
        self.page.set_default_timeout(15000)
        self.page.goto(fd.BASE + "today.html#numbers")
        self.page.wait_for_timeout(1500)

    def text(self, sel):
        return self.page.inner_text(sel)


TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def pipeline_counts_the_biggest_quote(br):
    e = Env(br, Fake()); t = e.page.evaluate("window.__today")
    want = {"Big Then Small": 480000, "Max File Co": 100000, "Empty File Co": 50000, "Not In File Co": 20000, "Ringgit Co": 24000, "Won Later Co": 300000}
    assert t["pipeCos"] == len(want) and round(t["pipeUSD"]) == sum(want.values()), t
    # hot = at least 100k and touched within 30 days: the parts quote of 3 days ago and the follow-up of 2 days ago are touches; 50 days without one is not
    assert t["hot"] == 2, t
    assert "6 customers · biggest quote each" in e.text("#body") and "latest quote" not in e.text("#body")
    assert t["quotesMonth"] >= 1 and "Chase now" not in e.text("#body") and "ALL " not in e.text("#body")
    e.end()


@test
def card_is_the_same_as_in_the_crm(br):
    for phone in (True, False):
        f = Fake(); e = Env(br, f, phone=phone)
        assert e.text("#day-fu .fu5-h").replace("\n", " ") == "Follow up today 5 of 5 left"
        same = fd.Env(br, fd.Fake()); a, b = same.page.inner_html("#fu5"), e.page.inner_html("#fu5"); same.end(); assert a == b, "one card, two pages"
        assert e.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        if phone:
            e.shot("today_phone.png", True)
        else:
            e.shot("today_desktop.png", True)
        e.tap(e.row(1).get_by_role("button", name="Copy"))
        assert e.clip() == [dict(t=fd.ITEMS[0]["draft"], inTap=True)] and [a for a, _ in f.sent] == ["crm_fuCopy"]
        assert "Followed up 11:32" in e.row(1).inner_text() and "4 of 5 left" in e.text("#fu5 .fu5-h")
        e.tap(e.row(1).get_by_role("button", name="Undo"))
        assert "5 of 5 left" in e.text("#fu5 .fu5-h") and not f.rows and "Undone" in e.text("#toast")
        f.fail = [dict(ok=False, error="The system is busy")]
        e.tap(e.row(2).get_by_role("button", name="Copy")); assert "Copied, but not recorded: The system is busy" in e.row(2).inner_text()
        e.tap(e.row(2).get_by_role("button", name="Retry")); assert "Followed up" in e.row(2).inner_text() and f.sent[-1][1]["rid"] == f.sent[-2][1]["rid"]
        e.page.evaluate("window.__mode='refused'"); n = len(f.sent)
        e.tap(e.row(3).get_by_role("button", name="Copy")); assert "nothing was recorded" in e.row(3).inner_text() and len(f.sent) == n
        e.page.click("#refresh"); e.page.wait_for_timeout(1200); assert "Followed up" in e.row(2).inner_text() and e.page.locator("#fu5").count() == 1
        e.end()


@test
def people_waiting(br):
    inq = lambda n, **k: dict(id="t%d" % n, contractNo="INQ-26-000%d" % n, customer="Web %d" % n, title="FX-330", status="pending", createdAt=ago(1) + "T02:00:00.000Z", notes="{}", **k)
    f = Fake(tasks=[inq(1), dict(inq(2), status="done")]); e = Env(br, f)
    assert "3 people waiting for an answer" in e.text("#day-wait") and e.page.get_attribute("#day-wait", "href") == "crm-c.html#inquiries", e.text("#day-wait")
    e.page.click("#day-wait"); e.page.wait_for_url("**/crm-c.html#inquiries"); e.page.wait_for_timeout(1500)
    assert e.page.is_visible("#tab-inquiries") and e.text("#inq-cnt-pending") == "3", "the same number as on the Inquiries page"
    e.end()
    old = dict(WAITING, readAt=int(time.time() * 1000) - 60 * 3600000, items=[person("L1", "A")])
    for leads, broken, say in ((old, (), ("1 person waiting", "This list is old (read ")), ({}, (), ("0 people waiting", "is missing")), (None, ("crm_leads",), ("People waiting", "Could not load the people waiting: The system is busy")), (None, ("crm_getTasks",), ("2 people waiting", "there may be more"))):
        e = Env(br, Fake(leads=leads), broken=broken); t = e.text("#day-wait"); assert all(x in t for x in say), (say, t); e.end()


@test
def list_missing_or_not_loaded(br):
    for items, say in ((None, "No list yet today"), ([], "Nobody to follow up today")):
        e = Env(br, Fake(items)); assert say in e.text("#fu5"); e.end()
    e = Env(br, Fake(), broken=("crm_fuDay",)); assert "Could not load the list: The system is busy" in e.text("#fu5") and "6 customers" in e.text("#body"); e.end()
    e = Env(br, Fake(), broken=("crm_getAllContracts",)); assert "load CRM data" in e.text("#body") and "5 of 5 left" in e.text("#fu5"), "the day's list does not depend on the numbers"; e.end()


@test
def admin_only(br):
    for who in ("sales", "agent"):
        f = Fake(); e = Env(br, f, who)
        assert "Not available for your account." in e.page.evaluate("(document.getElementById('sen-block')||{}).innerText||''") and not f.sent, who
        assert not e.page.locator("#fu5 .fu5-i").count(), who
        e.end()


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
            for t in TESTS:
                try:
                    t(br); print("  PASS %s %s" % (name, t.__name__), flush=True)
                except Exception:
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1100:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
