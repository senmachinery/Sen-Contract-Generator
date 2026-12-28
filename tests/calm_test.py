"""Tests for the calm version (crm.html v2.85, home.js v1.1, generator v13.46) against a FAKE backend: nothing counts what is late, and "Reply in Jarvis".
Every customer is invented; nothing real is called.
Run:  python tests/calm_test.py [screenshot_dir] [only=name]        FU_BROWSERS=chromium,webkit"""
import glob, os, pathlib, re, sys, time, traceback

from playwright.sync_api import sync_playwright

ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
sys.argv = [a for a in sys.argv if not a.startswith("only=")]
import auth_f3_test as f3
import home_test as ht
import today_test as tt

fd, ago, NOW, SC = ht.fd, tt.ago, ht.NOW, "SEN/SC/NR/"
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
WIDE = {"viewport": {"width": 1900, "height": 1000}}
LATE = re.compile(r"overdue|\blate\b|frozen|\bcold\b|\bhot\b(?! deals)|🚨|🥶|🧊", re.I)
con = ht.con
CONTRACTS = [con("26-0101", "Big Label", "New Sen FX-330", "MYR", 900000, days=100), con("26-0102", "Small Parts", "Blade", "MYR", 335, days=4), con("26-0103", "Middle Label", "New Sen SMP-320", "MYR", 500000, days=40),
             con("26-0104", "Coming Label", "SD-350S Slitter", "MYR", 700000, days=3), con("26-0105", "Bought Label", "New Sen FX-450", "MYR", 100000, "Closed (Paid)", 60), con("26-0106", "Hold Label", "Slitter", "MYR", 9000, "On Hold", 60)]
fu = lambda i, co, no, d, nxt: dict(id=i, customer=co, contractNo=SC + no, date=ago(d), type="Auto", description="Quote sent (MYR 335) — follow up with customer", outcome="", nextFollowupDate=nxt, loggedAt=ago(d) + "T04:00:00.000Z", loggedBy="Max")
FOLLOW = [fu("f1", "Small Parts", "26-0102", 4, ago(1)), fu("f2", "Big Label", "26-0101", 100, ago(97)), fu("f3", "Big Label", "26-0101", 90, ago(-6)), fu("f4", "Coming Label", "26-0104", 3, ago(-3)), fu("f5", "Middle Label", "26-0103", 40, ago(30))]
OWED = [dict(invoiceNo="S26-7", customer="Middle Label", date=ago(50), dueDate=ago(20), currency="MYR", amount=1000, valueRM=1000, paidAmount=0, status="Unpaid", category="Parts/Consumables")]
inq = lambda n, co, d: dict(id="t%d" % n, contractNo="INQ-26-%04d" % n, customer=co, title="FX-330", status="pending", priority="normal", createdAt=ago(d) + "T02:00:00.000Z", dueDate=ago(d), notes="{}")
JARVIS = "https://box.tail0.ts.net"
WAIT = [dict(tt.person("L%d" % n, "Person %d" % n), want="Wants a slitter", country="Mexico", draft="Hi %d" % n, last=NOW - n * 86400000, since=NOW - n * 86400000, said="Do you have a slitter?") for n in range(1, 5)]


class Fake(ht.Fake):
    def __init__(self, jarvis=JARVIS, wait=WAIT):
        super().__init__(wait=wait); self.contracts, self.jarvis, self.posts = CONTRACTS, jarvis, []

    def handle(self, route, request):
        if request.method == "POST":
            self.posts.append(request.post_data or "")
        super().handle(route, request)

    def reply(self, method, action, q, b, kind, role):
        if role and kind in ("session", "legacy"):
            if action == "crm_getAllContracts":
                return dict(ok=True, contracts=[dict(c) for c in CONTRACTS])
            if action == "customerDB":
                return dict(customers=[dict(company="Quiet Customer", addr="", tel="", email="", attn="", defaultRep="Max")])
            if action == "crm_getFollowups":
                return dict(ok=True, followups=[dict(f) for f in FOLLOW if not q.get("customer") or f["customer"] == q["customer"]])
            if action == "crm_getTasks":
                return dict(ok=True, tasks=[inq(1, "Form Old", 9), inq(2, "Form New", 0)])
            if action == "crm_getInvoices":
                return dict(ok=True, invoices=[dict(i) for i in OWED])
            if action == "crm_leads" and role == "admin":
                L = dict(readAt=NOW - 3600000, web={}, items=self.wait)
                return dict(ok=True, list=dict(L, jarvis=self.jarvis) if self.jarvis is not None else L, marks={}, replied={})
        return super().reply(method, action, q, b, kind, role)


class Env(f3.Env):
    def __init__(self, br, fake, ident="admin", phone=True, page="home.html", wait=".p-row"):
        f3.DESKTOP, keep = (fd.PHONE if phone else WIDE), f3.DESKTOP
        try:
            super().__init__(br, fake, ident)
        finally:
            f3.DESKTOP = keep
        self.page.set_default_timeout(15000); self.go(page, wait)

    def go(self, page, wait):
        self.page.goto(fd.BASE + page); self.page.wait_for_selector(wait, state="attached"); self.page.wait_for_timeout(900)

    def shot(self, name, full=True):
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True); seen = self.csp(); self.page.wait_for_timeout(3300); self.page.screenshot(path=str(SHOTS / name), full_page=full); self.page.evaluate("v => { window.__csp = v }", seen)

    def end(self):
        assert self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "wider than the screen"
        bad = self.errors + self.csp(); assert not bad, bad
        self.close()


TESTS = []
test = lambda f: TESTS.append(f) or f
LIST = "#customer-list .customer-item"


def calm(e, where):
    t = e.page.evaluate("[...document.querySelectorAll('body *')].filter(x => x.children.length === 0 && x.offsetParent && !/^(SCRIPT|STYLE)$/.test(x.tagName)).map(x => x.textContent).join(' | ')")
    assert not LATE.search(t), (where, LATE.search(t), t[max(0, LATE.search(t).start() - 80):][:200])


@test
def no_part_of_the_crm_counts_what_is_late(br):
    for who, page in (("admin", "crm-c.html"), ("sales", "crm-c.html"), ("legacy-admin", "crm-c.html"), ("legacy-admin", "crm.html?classic=1")):
        for phone in (True, False):
            for part in ("customers", "snapshot", "inquiries", "funnel", "dashboard", "target", "reps"):
                if who == "sales" and part == "reps":
                    continue
                e = Env(br, Fake(), who, phone, page + "#" + part, LIST); e.page.wait_for_timeout(300); calm(e, (who, page, part, phone))
                if who == "admin":
                    e.shot("%s_%s.png" % (part, "phone" if phone else "desktop"))
                e.end()


@test
def customer_list(br):
    for phone in (True, False):
        e = Env(br, Fake(), phone=phone, page="crm-c.html#customers", wait=LIST); y = e.page.evaluate("yearNow_()")
        assert [t.split()[0] for t in e.page.locator("#quick-filters button").all_inner_texts()] == [str(y), str(y - 1), "All"]
        e.page.click("#quick-filters [data-year=all]")
        n = [re.sub(r"^\W+", "", t.split("\n")[0]).strip() for t in e.page.locator(LIST).all_inner_texts()]
        assert [next(x for x in ("Big", "Coming", "Middle", "Small") if x in t) for t in n if re.search("Big|Small|Coming|Middle", t)] == ["Big", "Coming", "Middle", "Small"], n   # by open amount, not by who is late
        assert e.page.locator(".customer-due-badge").count() == 2 and "future" not in e.page.inner_text("#customer-list"), "a date still to come stays"
        e.page.evaluate("setQuickFilter('active')"); assert e.page.locator(LIST).count() == 5; e.end()      # the rule itself is still there: QF_SHOWN brings the buttons back


@test
def customer_page(br):
    for co, has, has_not in (("Small Parts", ["Follow-ups (1)", "Quote sent (MYR 335)"], ["Next"]), ("Big Label", ["Next follow-up:", "in 6 days", "Follow-ups (2)"], []), ("Coming Label", ["Next follow-up:", "in 3 days"], [])):
        for phone in (True, False):
            e = Env(br, Fake(), phone=phone, page="crm-c.html#customer=" + co.replace(" ", "%20"), wait="#customer-detail h2"); e.page.wait_for_timeout(700); t = e.page.inner_text("#customer-detail"); calm(e, co)
            assert all(x in t for x in has) and not any(x in t for x in has_not), (co, t)
            if co == "Big Label":
                assert t.count("Next:") == 1, t      # only the date still to come
            assert not e.page.locator("#customer-detail .followup-row[style]").count(); e.shot("customer_%s_%s.png" % (co.split()[0].lower(), "phone" if phone else "desktop")); e.end()
    e = Env(br, Fake(), page="crm-c.html#customer=Middle%20Label", wait="#customer-detail h2"); e.page.wait_for_timeout(1200); t = e.page.inner_text("#customer-detail")
    assert "Outstanding" in t and "S26-7" in t and "overdue" in t, t      # an unpaid invoice past its date is money owed: unchanged
    e.end()


@test
def reply_in_jarvis(br):
    for phone in (True, False):
        e = Env(br, Fake(), phone=phone, wait="#wait-c .p-b"); b = e.page.locator("#wait-c .p-row", has_text="Person 1").locator("a.p-b")
        assert (b.inner_text(), b.get_attribute("href"), b.get_attribute("target"), b.get_attribute("rel")) == ("Reply in Jarvis", JARVIS + "/?wait=L1", "_blank", "noopener noreferrer")
        assert e.page.locator("#wait-c button.p-b").count() == 0 and "Copy" not in e.page.inner_text("#wait"), e.page.inner_text("#wait")
        assert (b.bounding_box()["height"] >= 40) and e.page.locator("#fu5 button.k", has_text="Copy").count() >= 3, "Follow up today keeps its Copy"
        e.shot("home_%s.png" % ("phone" if phone else "desktop"))
        e.page.locator("#wait-c .p-row", has_text="Person 1").locator(".p-tx").click(); t = e.page.inner_text("#wait-c"); assert "Do you have a slitter?" in t and "Hi 1" not in t, t
        calm(e, "home")
        e.ctx.route(JARVIS + "/**", lambda r: r.fulfill(status=200, body="jarvis"))
        with e.ctx.expect_page() as p:
            b.click()
        p.value.wait_for_load_state(); assert p.value.url == JARVIS + "/?wait=L1" and p.value.evaluate("window.opener") is None; p.value.close(); e.end()


@test
def reply_in_jarvis_without_an_address(br):
    for j in (None, "", "https://evil.com", "https://evil.com/.ts.net", "javascript:alert(1)//.ts.net", "http://box.tail0.ts.net", 7):
        e = Env(br, Fake(j), wait="#wait-c .p-b"); a = e.page.locator("#wait-c a.p-b"); assert set(a.all_inner_texts()) == {"Open"} and {x.get_attribute("href") for x in a.all()} == {"crm-c.html#inquiries"}, (j, a.all_inner_texts()); e.end()
    e = Env(br, Fake(wait=[]), wait="#wait-c .p-b"); t = e.page.inner_text("#wait-c"); assert "Form Old" in t and "Reply in Jarvis" not in t, t; e.end()      # a form that is not on the radar yet has no person in Jarvis
    for who in ("sales", "agent"):
        e = Env(br, Fake(), who); assert "Jarvis" not in e.page.content().replace("home.js", "") and "Waiting for" not in e.page.inner_text("main"); e.end()
    src = "".join(p.read_text(encoding="utf-8") for p in pathlib.Path(f3.ROOT).glob("*.*") if p.suffix in (".html", ".js"))
    assert not re.search(r"[a-z0-9-]+\.tail[0-9a-z]+\.ts\.net", src), "the address must not be in the public files"


@test
def a_saved_quote_asks_for_no_follow_up(br):
    import json
    for page in ("generator.html", "index.html?classic=1"):
        f = Fake(); e = Env(br, f, phone=False, page=page, wait="#f-contract-no")
        e.page.evaluate("""() => { const s = (i, v) => { const x = document.getElementById(i); x.value = v; x.dispatchEvent(new Event('input', { bubbles: true })); x.dispatchEvent(new Event('change', { bubbles: true })); };
            s('f-contract-no', 'SEN/SC/NR/26-4001'); s('f-company', 'Rose Labels'); }""")
        e.page.evaluate("saveToSheets()"); e.page.wait_for_timeout(5000)
        got = [json.loads(p)["followup"] for p in f.posts if "crm_autoFollowupFromQuote" in p]
        assert len(got) == 1 and got[0]["nextFollowupDate"] == "" and got[0]["customer"] == "Rose Labels" and got[0]["contractNo"].startswith(SC), (page, got, [json.loads(p).get("action") for p in f.posts]); e.close()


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
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1500:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
