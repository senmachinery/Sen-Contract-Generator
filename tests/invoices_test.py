"""Acceptance tests for invoices.html + invoice-import.js (monthly AutoCount listing) and its links in users.html / the CRM, against a FAKE backend.

Every company, invoice and contract here is invented. Nothing real is called; no secrets are used.

Run:  python tests/invoices_test.py [screenshot_dir]        (needs openpyxl to write the test workbooks)
      python tests/invoices_test.py --fix-csp               -> rewrite the CSP hashes of invoices.html, then exit
"""
import datetime, functools, http.server, io, json, os, pathlib, re, socketserver, sys, threading, time, traceback
from urllib.parse import urlparse, parse_qs

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import csp_hash  # noqa: E402

PAGE = ROOT / "invoices.html"


def fix_csp(check):
    raw = PAGE.read_bytes().decode("utf-8")
    new = csp_hash.fixed(raw)
    if new != raw and not check:
        PAGE.write_bytes(new.encode("utf-8"))
    return new != raw


if "--fix-csp" in sys.argv:
    print("updated" if fix_csp(False) else "nothing to update")
    sys.exit(0)

import openpyxl  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SHOTS = pathlib.Path(ARGS[0] if ARGS else os.environ.get("INVOICES_SHOTS", ROOT / "tests" / "_shots_invoices"))
SHOTS.mkdir(parents=True, exist_ok=True)
XSS = '<img src=x onerror="window.__xss=1">'
HEAD = ["Date", "Invoice", "Amount (MYR)", "Amount (USD)", "Amount (SGD)", "Customer ", "Sales Contract"]
SC = "SEN/SC/NR/26-"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_server():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def book(sheets):
    """{name: [rows]} -> xlsx bytes, laid out like the real listing (company line, title, empty line, header, lines, total)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def listing(rows, extra=()):
    return [["SEN TEST LISTING"], ["Sales Record - Nov'2026 (Inv: S26-1800 ~ )"], [], HEAD] + rows + [[None, None, "=SUM(C5:C9)", "=SUM(D5:D9)"], []] + list(extra)


NOV = listing(
    [["02.11.2026", "S26-1800", 1000, None, None, "ORCHID            ", SC + "4001"],
     ["03.11.2026", "S26-1801", 321, None, None, "DAISY", "PO: 07042"],
     ["04.11.2026", "S26-1802", None, 41400, None, "VIOLET", SC + "4070"],
     ["05.11.2026", "S26-1803", 500, None, None, "FERN", SC + "4050"],
     ["06.11.2026", "S26-1169", 543, None, None, "OLD CUSTOMER", None]],
    [["Sales Record - Nov'2026 (Inv: IN/N/26-0090 ~ ) *New machine"], HEAD, ["30.11.2026", "IN/N/26-0091", None, None, 10440, "TULIP   (DP)", SC + "4060 & 26-4061"]])
C1 = dict(contractNo=SC + "4070", customer="PEONY SDN BHD", currency="USD", amount=41400, status="Closed (Paid)", date="2026-08-24")
C2 = dict(contractNo=SC + "4070(B)", customer="VIOLET SOLUTION", currency="USD", amount=20700, status="Quotation Sent", date="2026-08-24")


class Fake:
    """Answers in the shapes of Invoice.js. States are keyed by invoice number; the real rules are tested with the backend itself."""

    def __init__(self):
        self.calls, self.broken, self.saved = [], {}, False
        self.users = {
            "S-ADMIN": dict(uid="u1", name="Max", email="senlabelsinternational@gmail.com", method="google", role="admin", reps=[], agentId="", readOnly=False, canRecordInvoices=True, canRecordPayments=True),
            "S-CLERK": dict(uid="u4", name="Clerk", email="clerk@example.com", method="email", role="sales", reps=["Wilson"], agentId="", readOnly=False, canRecordInvoices=True, canRecordPayments=False),
            "S-PAYER": dict(uid="u6", name="Payer", email="payer@example.com", method="email", role="sales", reps=[], agentId="", readOnly=False, canRecordInvoices=False, canRecordPayments=True),
            "S-SALES": dict(uid="u5", name="Seller", email="seller@example.com", method="email", role="sales", reps=["Wilson"], agentId="", readOnly=False, canRecordInvoices=False, canRecordPayments=False)}
        self.invoices = [
            dict(invoiceNo="S26-1169", date="2026-11-06", customer="OLD CUSTOMER", category="Parts/Consumables", currency="MYR", amount=543, contracts=[], ref="", link="", payment="Paid"),
            dict(invoiceNo="S26-1700", date="2026-10-20", customer=XSS, category="Parts/Consumables", currency="MYR", amount=12.5, contracts=[], ref=XSS, link="check", payment="Not recorded"),
            dict(invoiceNo="IN/R/26-0090", date="2026-10-02", customer="PEONY", category="Refurb Machine", currency="USD", amount=41400, contracts=[SC + "4070"], ref=SC + "4070", link="number", payment="Not recorded"),
            dict(invoiceNo="S26-1701", date="2026-10-21", customer="DAISY", category="Parts/Consumables", currency="MYR", amount=99, contracts=[], ref="PO: 1", link="po", payment="Not recorded")]

    def handle(self, route, request):
        q = {k: v[0] for k, v in parse_qs(urlparse(request.url).query).items()}
        body = json.loads(request.post_data or "{}") if request.method == "POST" else {}
        action = q.get("action") if request.method == "GET" else body.get("action")
        self.calls.append(dict(method=request.method, action=action, query=q, body=body))
        if self.broken.get(action):
            kind = self.broken[action].pop(0)
            if kind == "abort-after-save":      # the server did it, the answer was lost
                self.reply(action, q, body)
            route.abort("internetdisconnected")
            return
        route.fulfill(status=200, content_type="application/json", body=json.dumps(self.reply(action, q, body)))

    def item(self, r):
        no, s = r["invoiceNo"], dict(state="new", link="po", contracts=[], options=[], note="", category="Parts/Consumables")
        if r.get("problem"):
            s = dict(state="bad", note=r["problem"])
        elif no == "S26-1169" or self.saved:
            s = dict(state="same")
        elif no == "S26-1700":
            s = dict(state="changed", changes=[dict(field="amount", name="Amount", was="MYR 12.50", now="MYR 13.00")], linked=[SC + "4001"], link="check", contracts=[], options=[C1], note="26-4070 is not in the CRM.")
        elif no == "S26-1800":
            s.update(link="number", contracts=[SC + "4001"], warnings=["Above the contract: MYR 1,200.00 invoiced in total, contract MYR 1,000.00."])
        elif no == "S26-1802":
            s.update(link="check", options=[C1, C2], note="26-4070 is written differently in the CRM.")
        elif no == "S26-1803":
            s.update(link="check", note="26-4050 is not in the CRM. " + XSS)
        elif no == "IN/N/26-0091":
            s.update(link="number", contracts=[SC + "4060", SC + "4061"], category="New Machine")
        return dict({k: r[k] for k in ("invoiceNo", "date", "customer", "currency", "amount", "ref", "where")}, **s)

    def reply(self, action, q, b):
        if "token" in q or "token" in b or "sid" in q or "c" in q:
            return dict(ok=False, code="CONFLICT", error="Do not send a token with a session.")
        me = self.users.get(q.get("ses"))
        if not me:
            return dict(ok=False, code="AUTH_REQUIRED", error="Please sign in.")
        if action == "auth_me":
            pages = ["crm", "deals", "generator", "quickInquiry", "team"] + (["users", "today"] if me["role"] == "admin" else []) + (["invoices"] if me["canRecordInvoices"] or me["canRecordPayments"] else [])
            return dict(ok=True, user=me, exp=int(time.time() * 1000) + 3600000, pages=pages)
        if action == "auth_users":
            return dict(ok=True, users=[dict(u, status="active", created=1, approvedAt=1, lastLogin=1, sessions=[]) for u in self.users.values()])
        if action == "auth_agents":
            return dict(ok=True, agents={})
        if action == "crm_getReps":
            return dict(ok=True, reps=[dict(id="w", name="Wilson", isActive=True)])
        if action == "auth_update":
            u = next(x for x in self.users.values() if x["uid"] == b["uid"])
            for k in ("canRecordInvoices", "canRecordPayments"):
                u[k] = b.get(k, u[k])
            return dict(ok=True, user=u)
        if not (action or "").startswith("inv_"):
            return dict(ok=True, contracts=[], customers=[], invoices=[], tasks=[], followups=[], stages=[], stuck=[], settings={}, records=[])
        if not me["canRecordPayments"] if action in ("inv_pay", "inv_unpay") else not (me["canRecordInvoices"] or (me["canRecordPayments"] and action in ("inv_list", "inv_totals"))):
            return dict(ok=False, code="FORBIDDEN", error="Not available for your account.")
        if action == "inv_check":
            return dict(ok=True, items=[self.item(r) for r in b["rows"]], gone=[dict(invoiceNo="S26-1790", date="2026-11-01", customer="IRIS", currency="MYR", amount=5)])
        if action == "inv_save":
            n = 0 if self.saved else len([r for r in b["rows"] if self.item(r)["state"] == "new"])
            self.saved = True
            return dict(ok=True, added=n, changed=len(b["accept"]), same=len(b["rows"]) - n, notAccepted=0, notRead=0)
        if action == "inv_form":
            return dict(ok=True, today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat(), customers=["PEONY SDN BHD"], contracts=[])
        if action == "inv_list":
            return dict(ok=True, invoices=[self.out(i, me) for i in self.invoices], rates=dict(USD=4.7))
        if action in ("inv_pay", "inv_unpay"):
            i = next(x for x in self.invoices if x["invoiceNo"] == b["invoiceNo"])
            ps = i.setdefault("payments", [])
            if action == "inv_unpay":
                i["payments"] = [p for p in ps if p["id"] != b["paymentId"]]
            elif not any(p["id"] == "p_" + b["requestId"] for p in ps):
                ps.append(dict(id="p_" + b["requestId"], date=b["date"], amount=b["amount"], ref=b["ref"], by=me["name"], at="2026-12-22T04:00:00Z", short=b.get("shortBy", 0), reason=b.get("shortReason", "")))
            got = sum(p["amount"] + p["short"] for p in i["payments"])
            i["payment"] = "Paid" if got >= i["amount"] else "Partial" if got else "Not recorded"
            return dict(ok=True, invoice=self.out(i, me))
        if action == "inv_find":
            return dict(ok=True, contracts=[C1, C2] if "4070" in q["q"] or "violet" in q["q"].lower() else [], more=False)
        if action == "inv_link":
            next(i for i in self.invoices if i["invoiceNo"] == b["invoiceNo"])["contracts"] = b["contracts"]
            return dict(ok=True, invoiceNo=b["invoiceNo"], contracts=b["contracts"])
        if action == "inv_totals":
            row = lambda c, inv, **k: dict(dict(c, invoiced=inv, difference=round(c["amount"] - inv, 2), above=inv > c["amount"], shared=False, otherCurrency=False, open=not c["status"].startswith("Closed"),
                                                invoices=[dict(invoiceNo="S26-1", date="2026-10-02", currency=c["currency"], amount=inv, shared=False)]), **k)
            return dict(ok=True, contracts=[row(C1, 41400), row(C2, 41400), row(dict(C1, contractNo=SC + "4050", customer="FERN", currency="SGD", amount=125), 0, otherCurrency=True)])
        return dict(ok=False, code="BAD_REQUEST", error="Unknown action")

    def out(self, i, me):
        i = dict(i)
        ps = i.pop("payments", [])
        if me["canRecordPayments"]:
            paid = i["amount"] if i["payment"] == "Paid" and not ps else sum(p["amount"] for p in ps)
            i.update(payments=ps, paid=paid, left=0 if i["payment"] == "Paid" else round(i["amount"] - paid, 2))
        return i

    def last(self, action):
        return [c for c in self.calls if c["action"] == action][-1]

    def count(self, action):
        return len([c for c in self.calls if c["action"] == action])


class Env:
    def __init__(self, browser, base, sid="S-CLERK", size=(1366, 900)):
        self.ctx = browser.new_context(viewport=dict(width=size[0], height=size[1]))
        self.fake, self.base, self.console = Fake(), base, []
        self.ctx.route("https://script.google.com/**", self.fake.handle)
        self.ctx.route("https://fonts.googleapis.com/**", lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        self.page = self.ctx.new_page()
        self.page.on("console", lambda m: self.console.append(m.text))
        self.page.on("pageerror", lambda e: self.console.append("PAGEERROR " + str(e)))
        if sid:
            u = self.fake.users[sid]
            self.page.goto(base + "/privacy.html")
            self.page.evaluate("([s, sid, exp, u]) => { window[s].setItem('sen_sid', sid); window[s].setItem('sen_sid_exp', exp); window[s].setItem('sen_user', u); }",
                               ["sessionStorage" if u["role"] == "admin" else "localStorage", sid, str(int(time.time() * 1000) + 3600000), json.dumps(u)])

    def open(self, page="invoices.html", sel="#main:not([hidden])"):
        self.page.goto(self.base + "/" + page)
        self.page.wait_for_selector(sel)

    def give(self, data, name="listing.xlsx"):
        if self.page.is_visible("#to-add"):
            self.page.click("#to-add")
        self.page.set_input_files("#file", dict(name=name, mimeType="application/octet-stream", buffer=data))

    def close(self):
        bad = [c for c in self.console if "PAGEERROR" in c or "Content Security Policy" in c]
        xss = self.page.evaluate("window.__xss || 0")
        self.ctx.close()
        assert not bad, bad
        assert not xss, "a value was treated as HTML"


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


@test
def file_rows_are_read_exactly(browser, base):
    env = Env(browser, base)
    env.open()
    odd = listing([[datetime.datetime(2026, 11, 7), "S26-1810", "1,234.50", None, None, "ROSE", "07431"],     # a real Excel date, an amount typed as text, a leading zero
                   ["8/11/2026", "S26-1811", 7, None, None, "ROSE\nLABELS", None], ["31.02.2026", "S26-1812", 7, None, None, "ROSE", None],
                   ["09.11.2026", "S26-1813", 7, 8, None, "ROSE", None], [None, None, 55, None, None, None, None], ["10.11.2026", "S26-1814", 0, None, None, "ROSE", None], ["10.11.2026", "S26-1816", "1e3", None, None, "ROSE", None], ["10.11.2026", "S26-1817", "1,2,3", None, None, "ROSE", None],
                   ["11.01.2027", "S27-1815", 9, None, None, "ROSE", "PO: 1"]])
    env.give(book({"Nov'26": NOV, "Dec'26": odd, "Notes": [["nothing to see"]]}))
    env.page.wait_for_selector(".nums")
    rows = env.fake.last("inv_check")["body"]["rows"]
    got = [(r["invoiceNo"], r["date"], r["currency"], r["amount"], r["customer"], r["ref"]) for r in rows]
    assert got == [
        ("S26-1800", "2026-11-02", "MYR", 1000, "ORCHID", SC + "4001"), ("S26-1801", "2026-11-03", "MYR", 321, "DAISY", "PO: 07042"), ("S26-1802", "2026-11-04", "USD", 41400, "VIOLET", SC + "4070"),
        ("S26-1803", "2026-11-05", "MYR", 500, "FERN", SC + "4050"), ("S26-1169", "2026-11-06", "MYR", 543, "OLD CUSTOMER", ""), ("IN/N/26-0091", "2026-11-30", "SGD", 10440, "TULIP (DP)", SC + "4060 & 26-4061"),
        ("S26-1810", "2026-11-07", "MYR", 1234.5, "ROSE", "07431"), ("S26-1811", "2026-11-08", "MYR", 7, "ROSE LABELS", ""), ("S26-1812", "", "MYR", 7, "ROSE", ""),
        ("S26-1813", "2026-11-09", "MYR", 7, "ROSE", ""), ("S26-1814", "2026-11-10", "MYR", 0, "ROSE", ""), ("S26-1816", "2026-11-10", "MYR", 0, "ROSE", ""), ("S26-1817", "2026-11-10", "MYR", 0, "ROSE", ""), ("S27-1815", "2027-01-11", "MYR", 9, "ROSE", "PO: 1")], got
    assert [r.get("problem") for r in rows if r["invoiceNo"] == "S26-1813"] == ["Two amounts on one line."] and rows[0]["where"] == "Nov'26, row 5"
    assert "2 sheets" in env.page.inner_text("#check .lead"), "the sheet without a listing is not counted"
    env.close()


@test
def check_screen_then_save(browser, base):
    env = Env(browser, base)
    env.open()
    assert "does not issue an invoice" in env.page.inner_text("main .lead") and "MyInvois" in env.page.inner_text("main .lead")
    nov = NOV + [HEAD, ["20.10.2026", "S26-1700", 13, None, None, "X", None]]
    env.give(book({"Nov'26": nov}))
    env.page.wait_for_selector("#btn-save")
    assert [env.page.locator(".num b").nth(i).inner_text() for i in range(4)] == ["3", "2", "1", "1"]
    assert env.fake.count("inv_save") == 0 and "Nothing is saved yet" in env.page.inner_text(".save")
    assert "S26-1790 IRIS" in env.page.inner_text("#check") and "Above the contract" in env.page.inner_text("#check")
    env.page.screenshot(path=str(SHOTS / "check.png"), full_page=True)
    q = env.page.locator('[data-inv="S26-1802"]')
    assert q.locator("input").nth(2).is_checked(), "default: leave it for later"
    q.get_by_text("4070(B)").click()
    ch = env.page.locator('[data-inv="S26-1700"]')
    assert "Keep the present link: " + SC + "4001" in ch.inner_text() and ch.locator("input[type=radio]").last.is_checked()
    ch.locator("input[type=checkbox]").check()
    assert env.page.inner_text("#btn-save") == "Save 5 new invoices and 1 change", env.page.inner_text("#btn-save")
    env.page.fill("#rate-USD", "")
    env.page.fill("#rate-SGD", "3.2")
    env.page.click("#btn-save")
    assert "1 USD" in env.page.inner_text("#msg") and env.fake.count("inv_save") == 0
    env.page.fill("#rate-USD", "4.05")
    env.page.click("#btn-save")
    env.page.wait_for_selector("#msg.ok")
    b = env.fake.last("inv_save")["body"]
    assert b["links"] == {"S26-1802": [SC + "4070(B)"]} and b["accept"] == ["S26-1700"] and b["rates"] == dict(USD=4.05, SGD=3.2) and len(b["rows"]) == 7, b
    assert "5 new invoices, 1 change" in env.page.inner_text("#msg")
    env.give(book({"Nov'26": NOV}))                       # the same file again
    env.page.wait_for_selector("#check .msg.ok")
    assert "already recorded" in env.page.inner_text("#check") and env.page.locator("#btn-save").count() == 0
    env.close()


@test
def lost_answer_and_double_click(browser, base):
    env = Env(browser, base)
    env.open()
    env.fake.broken["inv_save"] = ["abort-after-save"]
    env.give(book({"Nov'26": NOV}))
    env.page.wait_for_selector("#btn-save")
    env.page.fill("#rate-SGD", "3.2")
    env.page.evaluate("() => { const b = document.getElementById('btn-save'); b.click(); b.click(); b.click(); }")
    env.page.wait_for_selector("#msg:has-text('Not sure if it saved')")
    assert env.fake.count("inv_save") == 1, "a double click sends one request"
    env.page.click("#btn-save")
    env.page.wait_for_selector("#msg.ok")
    assert "0 new invoices" in env.page.inner_text("#msg") and "already recorded" in env.page.inner_text("#msg")
    env.close()


@test
def files_that_are_not_a_listing(browser, base):
    env = Env(browser, base)
    env.open()
    for data, text in ((b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "old .xls"), (b"hello", "could not be read"), (b"PK\x05\x06" + b"\xff" * 18, "could not be read"), (book({"A": [["Name", "Total"], ["x", 1]]}), "No invoices found")):
        env.give(data)
        env.page.wait_for_selector("#msg:has-text('%s')" % text)
        assert env.fake.count("inv_check") == 0 and env.page.locator("#btn-save").count() == 0
    env.close()


@test
def list_filters_and_link(browser, base):
    env = Env(browser, base)
    env.open()
    env.page.click("[data-p=list]")
    env.page.wait_for_selector("#l-box table")
    n = lambda: env.page.locator("#l-box tbody tr").count()
    assert n() == 4 and "Not recorded" in env.page.inner_text("#l-box") and "02/10/2026" in env.page.inner_text("#l-box")
    env.page.select_option("#l-month", "2026-10"); assert n() == 3
    env.page.select_option("#l-cat", "Refurb Machine"); assert n() == 1
    env.page.select_option("#l-cat", ""); env.page.select_option("#l-link", "po"); assert n() == 1
    env.page.select_option("#l-link", "check"); assert n() == 1
    env.page.click("#l-box tbody button")
    env.page.fill("tr.link input", "4070")
    env.page.press("tr.link input", "Enter")
    env.page.click("tr.link button:has-text('Choose') >> nth=1")
    env.page.screenshot(path=str(SHOTS / "link.png"))
    env.page.click("tr.link button:has-text('Save link')")
    env.page.wait_for_selector("#msg.ok")
    assert env.fake.last("inv_link")["body"] == dict(action="inv_link", invoiceNo="S26-1700", contracts=[SC + "4070(B)"])
    env.page.select_option("#l-link", ""); env.page.select_option("#l-month", ""); env.page.fill("#l-q", "peony"); assert n() == 1
    env.close()


@test
def by_contract(browser, base):
    env = Env(browser, base, sid="S-ADMIN")
    env.open()
    env.page.click("[data-p=con]")
    env.page.wait_for_selector("#c-box table")
    n = lambda: env.page.locator("#c-box tbody tr").count()
    assert n() == 3 and "Different currency" in env.page.inner_text("#c-box")
    env.page.select_option("#c-show", "above"); assert n() == 1 and "Above the contract" in env.page.inner_text("#c-box") and "-20,700.00" in env.page.inner_text("#c-box")
    env.page.select_option("#c-show", "open"); assert n() == 1 and env.page.is_visible("#c-note")
    assert "(1)" in env.page.locator("#c-show option").nth(2).inner_text()
    assert not any(c["method"] == "POST" for c in env.fake.calls), "looking changes nothing"
    env.close()


@test
def who_may_open(browser, base):
    env = Env(browser, base, sid="S-SALES")
    env.open(sel="#blocked:not([hidden])")
    assert "Not available" in env.page.inner_text("#blocked") and env.page.is_hidden("#main") and not any((c["action"] or "").startswith("inv_") for c in env.fake.calls)
    assert "Invoices" not in env.page.inner_text(".sh-nav")
    env.close()
    env = Env(browser, base, sid=None)
    env.page.goto(base + "/invoices.html")
    env.page.wait_for_url(re.compile(r"/login\.html\?next=invoices\.html"))
    env.ctx.close()


@test
def users_page_switch(browser, base):
    env = Env(browser, base, sid="S-ADMIN")
    env.open("users.html")
    env.page.click(".subtabs .tab[data-view=active]")
    card = env.page.locator('.user[data-uid="u5"]')
    assert "Can record invoices" not in card.inner_text() and "Can record invoices" in env.page.locator('.user[data-uid="u4"]').inner_text()
    card.get_by_text("Change role").click()
    assert not card.locator("#can-inv").is_checked(), "off by default"
    card.locator("#can-inv").check()
    env.page.screenshot(path=str(SHOTS / "users_switch.png"))
    card.get_by_text("Save role").click()
    env.page.wait_for_function("() => document.querySelector('.user[data-uid=\"u5\"]').innerText.includes('Can record invoices') && !document.querySelector('#can-inv')")
    assert env.fake.last("auth_update")["body"] == dict(action="auth_update", uid="u5", role="sales", reps=["Wilson"], agentId="", canRecordInvoices=True)
    env.close()


@test
def users_page_payment_switch(browser, base):
    env = Env(browser, base, sid="S-ADMIN")
    env.open("users.html")
    env.page.click(".subtabs .tab[data-view=active]")
    pill = lambda uid: "Can record payments" in env.page.locator('.user[data-uid="%s"] .pill' % uid).all_inner_texts()
    assert pill("u6") and not pill("u4") and not pill("u5")
    card = env.page.locator('.user[data-uid="u4"]')
    card.get_by_text("Change role").click()
    assert card.locator("#can-inv").is_checked() and not card.locator("#can-pay").is_checked(), "off by default, independent"
    card.locator("#can-pay").check()
    card.locator("#can-pay").scroll_into_view_if_needed()
    env.page.screenshot(path=str(SHOTS / "users_payment_switch.png"))
    card.get_by_text("Save role").click()
    env.page.wait_for_function("() => !document.querySelector('#can-pay')")
    assert env.fake.last("auth_update")["body"] == dict(action="auth_update", uid="u4", role="sales", reps=["Wilson"], agentId="", canRecordPayments=True)
    card = env.page.locator('.user[data-uid="u6"]')              # no rep name: fine for the accountant, not for others
    card.get_by_text("Change role").click()
    card.get_by_text("Save role").click()
    env.page.wait_for_function("() => !document.querySelector('#can-pay')")
    assert env.fake.last("auth_update")["body"] == dict(action="auth_update", uid="u6", role="sales", reps=[], agentId="")
    env.close()


def boxes_fit(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1 && [...document.querySelectorAll('tr.link input, tr.link .btn')].every(x => x.getBoundingClientRect().right <= innerWidth && x.getBoundingClientRect().height >= 36)")


@test
def record_payment(browser, base):
    for name, size in (("desktop", (1366, 900)), ("phone", (390, 844))):
        env = Env(browser, base, sid="S-PAYER", size=size)
        env.open()
        p = env.page
        p.wait_for_selector("#l-box tbody tr")
        assert p.is_hidden("[data-p=add]") and p.is_hidden("#p-add") and p.input_value("#l-pay") == "not"
        assert p.locator("#l-box tbody tr").count() == 3 and p.inner_text("#l-sum") == "Not yet recorded as paid: MYR 111.50 · USD 41,400.00 (3 invoices)", p.inner_text("#l-sum")
        assert "Not recorded" in p.inner_text("#l-box") and not re.search("Unpaid|Overdue|owes", p.inner_text("#main")) and p.get_by_role("button", name="Link").count() == 0
        p.fill("#l-q", "daisy")
        p.fill("#l-q", "")
        env.fake.broken["inv_pay"] = ["abort-after-save"]
        row = p.locator("#l-box tr", has_text="S26-1701").first
        row.locator(".btn.pay").click()
        ins = p.locator("tr.link input")
        assert ins.nth(0).input_value() == "99.00" and ins.nth(1).input_value() == ins.nth(1).get_attribute("max") and boxes_fit(p)
        ins.nth(1).fill("2026-12-05"); assert "Date in the bank: 5 Dec 2026" in p.inner_text("tr.link"); ins.nth(1).fill(ins.nth(1).get_attribute("max"))
        ins.nth(0).fill("0"); p.click("tr.link .btn.go")
        assert "above zero" in p.inner_text("tr.link") and env.fake.count("inv_pay") == 0
        ins.nth(0).fill("99"); ins.nth(2).fill(XSS)
        lists = env.fake.count("inv_list")
        p.click("tr.link .btn.go")
        p.wait_for_function("() => /Not sure/.test(document.querySelector('tr.link').innerText)")
        p.click("tr.link .btn:has-text('Close')"); row.locator(".btn.pay").click()              # closed and opened: still the same payment
        p.locator("tr.link input").nth(2).fill(XSS); p.click("tr.link .btn.go")
        p.wait_for_selector("tr.done")
        a, b = [c["body"] for c in env.fake.calls if c["action"] == "inv_pay"]
        assert a == b and a["amount"] == 99 and a["currency"] == "MYR" and len(env.fake.invoices[3]["payments"]) == 1, (a, b)
        assert "Paid" in p.inner_text("tr.done") and "MYR 99.00" in p.inner_text("tr.done") and p.locator("tr.done .btn.pay").count() == 0
        assert p.locator("#l-box tbody tr").count() == 3 and env.fake.count("inv_list") == lists, "the list is not loaded again"
        assert "(2 invoices)" in p.inner_text("#l-sum") and p.input_value("#l-pay") == "not"
        # part payment, then short, then undo
        row = p.locator("#l-box tr", has_text="IN/R/26-0090").first
        row.locator(".btn.pay").click(); p.locator("tr.link input").nth(0).fill("41,380.00")
        assert "Part payment. USD 20.00 stays open." in p.inner_text(".ask") and p.locator(".ask select").is_hidden()
        p.get_by_text("Paid in full, short by USD 20.00").click()
        p.locator("tr.link").scroll_into_view_if_needed(); p.screenshot(path=str(SHOTS / ("short_%s.png" % name)))
        p.dblclick("tr.link .btn.go"); p.wait_for_function("() => /Closed, short by USD 20.00: Bank charges/.test(document.querySelector('#l-box').innerText)")
        x = env.fake.last("inv_pay")["body"]
        assert (x["shortBy"], x["shortReason"], "overBy" in x) == (20, "Bank charges", False) and env.fake.count("inv_pay") == 3, "a double tap sends once"
        row.get_by_role("button", name="Undo").click(); p.click(".ask .btn:has-text('Yes, undo')")
        assert "choose why" in p.inner_text(".ask") and env.fake.count("inv_unpay") == 0
        p.select_option(".ask select", "Wrong invoice"); p.screenshot(path=str(SHOTS / ("undo_%s.png" % name))); p.click(".ask .btn:has-text('Yes, undo')")
        p.wait_for_function("() => /41,400.00 \\(2|USD 41,400.00/.test(document.querySelector('#l-sum').innerText)")
        assert env.fake.last("inv_unpay")["body"]["why"] == "Wrong invoice" and row.locator(".btn.pay").count() == 1
        row.locator(".btn.pay").click(); p.locator("tr.link input").nth(0).fill("41500"); p.click("tr.link .btn.go")   # too much
        assert "tick the box" in p.inner_text("tr.link") and env.fake.count("inv_pay") == 3
        p.click(".ask input"); p.click("tr.link .btn.go"); p.wait_for_function("() => /USD 41,500.00/.test(document.querySelector('#l-box').innerText)")
        assert env.fake.last("inv_pay")["body"]["overBy"] == 100
        env.close()


@test
def one_after_another_in_a_long_list(browser, base):
    for size in ((1366, 900), (390, 844)):
        env = Env(browser, base, sid="S-PAYER", size=size)
        env.fake.invoices = [dict(invoiceNo="S26-%d" % (2000 + n), date="2026-%02d-%02d" % (10 + n % 2, 1 + n % 28), customer="ROSE %d" % n, category="Parts/Consumables", currency="MYR", amount=10 + n, contracts=[], ref="", link="po", payment="Not recorded") for n in range(80)]
        env.open()
        p = env.page
        p.wait_for_selector("#l-box tbody tr")
        p.fill("#l-q", "rose"); p.select_option("#l-month", "2026-11")
        order = p.locator("#l-box tbody tr").evaluate_all("l => l.map(r => /S26-[0-9]+/.exec(r.innerText)[0])")
        assert len(order) == 40
        for n in (15, 16):
            row = p.locator("#l-box tr", has_text=order[n]).first
            if n == 15:
                row.locator(".btn.pay").click()
            else:                                       # after a save the next button has the focus: Enter is enough
                assert p.evaluate("document.activeElement.getAttribute('aria-label')") == "Record payment for " + order[n]
                p.keyboard.press("Enter")
            sv = p.locator("tr.link .btn.go"); sv.scroll_into_view_if_needed()
            top = "n => [...document.querySelectorAll('#l-box tr')].find(r => r.innerText.includes(n)).getBoundingClientRect().top"
            y, t, u = p.evaluate("scrollY"), p.evaluate(top, order[n]), p.evaluate(top, order[n + 1])
            sv.focus(); p.keyboard.press("Enter")
            p.wait_for_function("n => [...document.querySelectorAll('tr.done')].some(r => r.innerText.includes(n))", arg=order[n])
            t2, u2 = p.evaluate(top, order[n]), p.evaluate(top, order[n + 1])
            assert y > 200 and 0 <= t2 < size[1] and (abs(t2 - t) < 5 or abs(u2 - u) < 5), (size, y, t, t2, u, u2)   # the saved row or the one after it stays put, and the saved row is on screen
        assert p.locator("#l-box tbody tr").evaluate_all("l => l.map(r => /S26-[0-9]+/.exec(r.innerText)[0])") == order, "same rows, same order"
        assert p.input_value("#l-q") == "rose" and p.input_value("#l-month") == "2026-11" and env.fake.count("inv_list") == 1 and "(38 invoices)" in p.inner_text("#l-sum")
        env.close()


@test
def payments_are_not_for_the_clerk(browser, base):
    env = Env(browser, base)
    env.open()
    assert env.page.is_visible("#p-new")
    env.page.click("[data-p=list]"); env.page.wait_for_selector("#l-box tbody tr")
    assert env.page.locator(".btn.pay").count() == 0 and env.page.is_hidden("#l-sum") and "Paid" in env.page.inner_text("#l-box") and env.page.get_by_role("button", name="Undo").count() == 0
    env.page.select_option("#l-pay", "not"); assert env.page.locator("#l-box tbody tr").count() == 3
    env.page.select_option("#l-pay", "paid"); assert env.page.locator("#l-box tbody tr").count() == 1
    env.page.click("[data-p=con]"); env.page.wait_for_selector("#c-box table"); assert "Received" not in env.page.inner_text("#c-box")
    env.close()


@test
def customer_page_button(browser, base):
    assert "'crm_updateInvoice'" not in (ROOT / "crm.html").read_text(encoding="utf-8") + (ROOT / "crm-c.html").read_text(encoding="utf-8")
    show = """() => { INVOICES_STATE.loaded = true; INVOICES_STATE.invoices = [{ invoiceNo: 'S26-1701', date: '2026-10-21', customer: 'DAISY', currency: 'MYR', amount: 100, valueRM: 100, paidAmount: 1, status: 'Partial' }, { invoiceNo: 'Z', customer: 'DAISY', currency: 'MYR', amount: 100, valueRM: 100, paidAmount: 90, status: 'Paid' }];
        const c = { company: 'DAISY', contracts: [], tel: '', country: '' }; STATE.customers = [c]; STATE.activeCustomer = 'DAISY'; renderCustomerDetail(c, []); return [document.querySelector('#customer-detail').innerHTML.includes('+ Payment'), document.querySelector('#customer-detail').innerHTML.includes('S26-1701'), invoiceCollectionStats('').outstandingRM]; }"""
    for page in ("crm.html?classic=1", "crm-c.html"):
        for sid, want in (("S-ADMIN", True), ("S-PAYER", True), ("S-CLERK", False), ("S-SALES", False)):
            env = Env(browser, base, sid=sid)
            env.page.goto(base + "/" + page + "#customers"); env.page.wait_for_selector(".sh-nav a.on"); env.page.wait_for_timeout(400)
            got = env.page.evaluate(show)
            assert got == [want, True, 99], (page, sid, got)
            if sid == "S-ADMIN":
                env.page.evaluate("recordInvoicePayment('S26-1701')")
                env.page.wait_for_selector("tr.link[data-pay]")
                assert "S26-1701" in env.page.inner_text("tr.link") and env.page.input_value("#l-q") == "S26-1701" and "?" not in env.page.url
            env.ctx.close()
    env = Env(browser, base, sid=None)              # an old-key device
    env.page.goto(base + "/privacy.html"); env.page.evaluate("localStorage.setItem('sen_api_token', 'x')")
    env.page.goto(base + "/crm-c.html"); env.page.wait_for_function("typeof renderCustomerDetail === 'function'"); env.page.wait_for_timeout(400)
    assert env.page.evaluate(show)[:2] == [False, True]
    env.ctx.close()


@test
def crm_link_and_statistics(browser, base):
    for page in ("crm.html", "crm-c.html"):
        src = (ROOT / page).read_text(encoding="utf-8")
        assert src.count('href="invoices.html"') == 1 and src.count('data-sen-nav="invoices" style="display:none"') == 1   # v2.80: one tab instead of a button and a tab
        assert not re.search(r"crm_addInvoice|crm_nextInvoiceNo|saveNewInvoice|inv-save-btn", src), "the old form that gave out numbers is gone"
    env = Env(browser, base, sid="S-ADMIN")
    env.page.goto(base + "/crm-c.html#customers")
    env.page.wait_for_selector('.sh-nav a[href="invoices.html"]')
    env.page.wait_for_timeout(500)
    r = env.page.evaluate("""() => { INVOICES_STATE.loaded = true; INVOICES_STATE.invoices = [
        { invoiceNo: 'A', date: '2026-11-01', customer: 'X', currency: 'MYR', amount: 100, valueRM: 100, paidAmount: 40, status: 'Partial' },
        { invoiceNo: 'B', date: '2026-11-01', customer: 'X', currency: 'MYR', amount: 900, valueRM: 900, paidAmount: 0, status: 'Not recorded' }];
        return invoiceCollectionStats(''); }""")
    s = r
    assert (s["invoicedRM"], s["collectedRM"], s["outstandingRM"], s["unknownRM"], s["count"]) == (1000, 40, 60, 900, 2), s
    env.page.click('.sh-nav a[href="invoices.html"]')
    env.page.wait_for_url("**/invoices.html")
    env.ctx.close()
    env = Env(browser, base, sid="S-SALES")
    env.page.goto(base + "/crm-c.html#customers")
    env.page.wait_for_selector(".sh-nav a.on")
    assert all(not x.is_visible() for x in env.page.locator('[data-sen-nav="invoices"], .sh-nav a[href="invoices.html"]').all())
    env.ctx.close()


@test
def same_size_and_look_as_contracts(browser, base):
    want = {390: "1.15", 979: "1.15", 980: "1", 1199: "1", 1200: "1.2", 1366: "1.2", 1499: "1.2", 1500: "1.35", 1920: "1.35"}
    look = "() => { const g = (q, p) => getComputedStyle(document.querySelector(q))[p]; return [g('body','zoom'), g('body','fontFamily'), g('body','fontSize'), g('body','backgroundColor'), g('h1,h2','fontSize'), g('main','maxWidth'), g('.card','borderRadius'), document.documentElement.scrollWidth <= innerWidth]; }"
    for w, z in want.items():
        env = Env(browser, base, size=(w, 900))
        env.open()
        mine = env.page.evaluate(look)
        assert mine[0] == z and mine[-1], (w, mine)
        if w >= 980:
            env.page.goto(base + "/contracts.html")
            env.page.wait_for_selector("#main:not([hidden])")
            assert env.page.evaluate(look)[:7] == mine[:7], (w, mine, env.page.evaluate(look))
        env.close()


@test
def static_rules(browser, base):
    src = PAGE.read_text(encoding="utf-8") + "".join((ROOT / n).read_text(encoding="utf-8") for n in ("invoice-import.js", "invoice-export.js", "invoice-entry.js"))
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "sen_api_token", "token="):
        assert bad not in src, bad
    html = re.sub(r"<script>.*?</script>", "", PAGE.read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"\son[a-z]+=", html) and not re.search(r'\sstyle="', html)
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', src).group(1)
    assert "default-src 'none'" in csp and "unsafe" not in csp and "sha256-" in csp, csp
    assert not fix_csp(True), "CSP hashes stale: run tests/invoices_test.py --fix-csp"


def main():
    srv, base = start_server()
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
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
