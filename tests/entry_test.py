"""Tests for typing invoices (invoices.html + invoice-entry.js + invoice-export.js, find.js, generator) in real browsers against the REAL backend code running in a
fake Apps Script. Every company, contract and invoice is invented; nothing real is called. The backend lives outside this public repository:

  INV_BRIDGE=<folder>/typed_bridge.js BACKEND_DIR=<backend folder>/ python tests/entry_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit
"""
import base64, datetime, functools, http.server, io, json, os, pathlib, re, socketserver, subprocess, sys, threading, time, traceback, urllib.request
from urllib.parse import urlparse, parse_qs

import openpyxl
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRIDGE = os.environ.get("INV_BRIDGE")
if not BRIDGE:
    sys.exit("INV_BRIDGE is not set: the backend is not part of this repository.")
ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
ARGS = [a for a in sys.argv[1:] if not a.startswith("only=")]
SHOTS = pathlib.Path(ARGS[0] if ARGS else ROOT / "tests" / "_shots_invoices")
SHOTS.mkdir(parents=True, exist_ok=True)
NOW = "2027-01-15T04:00:00Z"
SC = "SEN/SC/NR/"
DESK = dict(viewport=dict(width=1900, height=1000))
PHONE = dict(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True, device_scale_factor=2)
BOTH = ((DESK, "desktop"), (PHONE, "phone"))
node = subprocess.Popen(["node", BRIDGE], stdout=subprocess.PIPE, text=True, env=dict(os.environ, INV_NOW=NOW))
INFO = json.loads(node.stdout.readline())
B = "http://127.0.0.1:%d" % INFO["port"]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % srv.server_address[1]


def back(path, data=None):
    with urllib.request.urlopen(urllib.request.Request(B + path, data=data, method="POST" if data is not None else "GET")) as r:
        return r.read()


def peek():
    return json.loads(back("/peek"))


def row(no):
    return next((r for r in peek()["rows"] if r[0] == no), None)


def status(no):
    return next(c for c in peek()["contracts"] if c[0] == SC + no)[6]


class Env:
    def __init__(self, br, who="clerk", opt=DESK, page="invoices.html"):
        back("/reset")
        self.name = br.browser_type.name
        self.ctx = br.new_context(accept_downloads=True, **opt)
        self.calls, self.broken, self.log = [], {}, []
        self.ctx.route("https://script.google.com/**", self.handle)
        self.ctx.route("https://fonts.googleapis.com/**", lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        role = who if who in ("admin", "agent") else "sales"
        self.ctx.add_init_script("""window.__ms = 0; { const f = window.fetch; window.fetch = async (...a) => { if (window.__ms) await new Promise(r => setTimeout(r, window.__ms)); return f(...a); }; }   // a slow line
            if (location.protocol.startsWith('http')) { const s = %s ? sessionStorage : localStorage; if (!s.getItem('sen_sid')) { s.setItem('sen_sid', '%s'); s.setItem('sen_sid_exp', '%d'); s.setItem('sen_user', JSON.stringify({ role: '%s', name: 'x' })); } }""" % (
            "true" if role == "admin" else "false", INFO["sid"][who], int(time.time() * 1000) + 40 * 86400000, role))
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: self.log.append("PAGEERROR " + str(e)))
        self.p.on("console", lambda m: self.log.append(m.text) if "content security" in m.text.lower() else None)
        self.p.clock.set_fixed_time(NOW)
        self.p.set_default_timeout(9000)
        if page:
            self.go(page)

    def go(self, page="invoices.html"):
        self.p.goto(BASE + page)
        if page == "invoices.html":
            self.p.wait_for_selector("#main:not([hidden])")
            if self.p.locator("#e-form").is_visible():
                self.p.wait_for_selector("#e-month h4, #e-month .empty:has-text('No invoice')")

    def handle(self, route, req):
        q = {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}
        body = json.loads(req.post_data or "{}") if req.method == "POST" else {}
        a = body.get("action") or q.get("action")
        self.calls.append((a, body))
        kind = self.broken.get(a) and self.broken[a].pop(0)
        if kind == "down":
            return route.abort("internetdisconnected")
        out = back("/?" + urlparse(req.url).query, (req.post_data or "").encode() if req.method == "POST" else None)
        if kind == "lost":   # the backend did it, the answer never came
            return route.abort("internetdisconnected")
        route.fulfill(status=200, content_type="application/json", body=out)

    def count(self, a):
        return len([1 for c in self.calls if c[0] == a])

    def fill(self, cust=None, con=None, amt=None, cur="MYR", no=None, date=None, po=None):
        p = self.p
        if date:
            p.fill("#e-date", date)
        if no:
            p.fill("#e-no", no)
        if cust:
            p.fill("#e-cust", cust)
        if con:
            self.pick(con)
        if po:
            p.fill("#e-po", po)
        if amt:
            p.fill("#e-" + cur, str(amt))

    def pick(self, con):
        self.p.fill("#e-con", con)
        self.p.locator(".pick:visible .opt").first.click()

    def save(self, no):
        self.p.click("#e-save")
        self.saved(no)

    def saved(self, no):
        self.p.wait_for_selector("#e-month tr[data-no='%s']" % no)

    def say(self, text):
        self.p.wait_for_selector("text=" + text)

    def line(self, no, button):
        self.p.locator("tr[data-no='%s'] button" % no, has_text=button).click()

    def void(self, why="Other"):
        self.p.click(".void summary"); self.p.select_option(".void select", why); self.p.click(".void button")

    def text(self, sel):
        return re.sub(r"\s+", " ", self.p.inner_text(sel))

    def err(self):
        return self.text("#e-form .bad") if self.p.locator("#e-form .bad:not(:empty)").count() else ""

    def shot(self, name, full=True):
        n = len(self.log); self.p.screenshot(path=str(SHOTS / ("%s_%s.png" % (name, self.name))), full_page=full)
        self.log[n:] = [x for x in self.log[n:] if "apply a stylesheet" not in x]   # WebKit's screenshot adds a style of its own, which the page's policy refuses: not a fault of the page

    def fits(self):
        assert self.p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "wider than the screen"

    def end(self):
        xss = self.p.evaluate("window.__xss || 0")
        self.ctx.close()
        assert not self.log, self.log
        assert not xss


TESTS = []
test = lambda f: TESTS.append(f) or f


def pdf(text="PO 77-1042"):
    stream = "BT /F 24 Tf 40 100 Td (%s) Tj ET" % text
    o = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>", "<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
         "<</Length %d>>stream\n%s\nendstream" % (len(stream), stream), "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    s, at = "%PDF-1.4\n", []
    for i, x in enumerate(o):
        at.append(len(s)); s += "%d 0 obj%s endobj\n" % (i + 1, x)
    x = len(s)
    return (s + "xref\n0 6\n0000000000 65535 f \n" + "".join("%010d 00000 n \n" % a for a in at) + "trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x).encode()


def photo(w=3000, h=2200):
    im = Image.new("RGB", (w, h), "#f4f1ea"); d = ImageDraw.Draw(im)
    for y in range(100, h, 90):
        d.line((100, y, w - 100, y), fill="#445", width=6)
    ex = Image.Exif(); ex[0x010F] = "PLACE-SECRET"; b = io.BytesIO(); im.save(b, "JPEG", quality=95, exif=ex)
    return b.getvalue()


def as_file(name, data, kind="application/pdf"):
    return dict(name=name, mimeType=kind, buffer=data)


@test
def first_screen(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); no = lambda: e.p.input_value("#e-no")
        assert no() == "S27-1803" and e.p.input_value("#e-date") == "2027-01-15", "S goes on from S26-1802 with the new prefix"
        for kind, want in (("New machine", "IN/N/27-0092"), ("Refurbished", "IN/R/27-0101"), ("Parts", "S27-1803")):
            e.p.click(".seg button:has-text('%s')" % kind); assert no() == want, no()
        e.p.fill("#e-date", "2026-12-30"); assert no() == "S26-1803", "a late December invoice keeps S26-"
        e.p.fill("#e-date", "2027-01-15"); assert "No invoice in Jan 2027" in e.text("#e-month")
        t = e.text("#e-todo"); assert "Signed, no invoice yet (2)" in t and "PO missing" not in e.text("#e-lists"), t   # the old signed ones and the old PO lines are not poured out
        e.p.select_option("#e-ym", "2026-12"); assert "S26-1802" in e.text("#e-month") and "8,888.81" in e.text("#e-month")
        e.fits(); e.shot("entry_1_open_" + name); e.end()


@test
def with_a_contract(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt)
        e.p.fill("#e-cust", "tulip"); e.p.locator(".pick:visible .opt").first.click()
        assert e.p.input_value("#e-cust") == "TULIP LABEL SDN. BHD."
        e.p.wait_for_selector(".pick:visible .opt"); t = e.p.locator(".pick:visible").inner_text(); assert "27-0001" in t and "MYR 460,000.00" in t and "Quotation Sent" in t and "SECRET" not in t, t
        e.shot("entry_2_contracts_" + name, False)
        e.p.locator(".pick:visible .opt").first.click()
        assert e.p.input_value("#e-MYR") == "460,000.00", "currency and amount come from the contract"
        e.p.click(".seg button:has-text('New machine')"); assert e.p.input_value("#e-MYR") == "", "a machine without an invoice yet: no amount by itself"
        e.p.click("#e-save"); assert "enter the amount" in e.err() and not e.count("inv_add"); e.p.wait_for_selector("button:has-text('Deposit 40%: MYR 184,000.00')"); e.shot("entry_2b_deposit_" + name, name == "phone")
        e.p.click("button:has-text('Use MYR 460,000.00 (full)')"); assert e.p.input_value("#e-MYR") == "460,000.00"; e.p.click("button:has-text('Deposit 40%')"); assert e.p.input_value("#e-MYR") == "184,000.00", "the contract's own deposit"
        e.p.fill("#e-MYR", "138,000"); assert "27-0001 · TULIP LABEL SDN. BHD. · MYR 460,000.00" in e.text(".hint")
        e.save("IN/N/27-0092"); e.say("27-0001 is now marked signed, 15 Jan 2027.")
        assert status("27-0001") == "Closed (Won)" and row("IN/N/27-0092")[6] == 138000 and any(r[3] == "signed" and "2027-01-15" in r[7] for r in peek()["log"])
        assert e.p.input_value("#e-no") == "IN/N/27-0093" and e.p.input_value("#e-cust") == "", "ready for the next one"
        # the balance on the same contract; a bit too much is said, not stopped
        e.fill("TULIP LABEL SDN. BHD.", "27-0001"); assert e.p.input_value("#e-MYR") == "322,000.00" and "already invoiced 138,000.00, left 322,000.00" in e.text(".hint")
        e.p.fill("#e-MYR", "322001"); assert "27-0001 is MYR 1.00 above its amount" in e.text(".hint"); e.shot("entry_3_above_" + name)
        e.save("IN/N/27-0093"); assert row("IN/N/27-0093")[6] == 322001
        assert "460,001.00" in e.text("#e-month .tot"); e.fits(); e.shot("entry_4_saved_" + name); e.end()


@test
def five_in_a_row_by_keyboard(br):
    e = Env(br); e.p.evaluate("window.__ms = 900"); e.p.focus("#e-cust")
    for n in range(5):
        e.p.keyboard.type("INK HOUSE %d" % n)
        e.p.focus("#e-po"); e.p.keyboard.type("77%d" % n)
        e.p.focus("#e-MYR"); e.p.keyboard.type("1%d0.50" % n); e.p.keyboard.press("Enter")   # not waiting for the one before
        assert e.p.evaluate("document.activeElement.id") == "e-cust"
    assert e.p.input_value("#e-no") == "S27-1808" and "Saving…" in e.text("#e-queue"), e.text("#e-queue")
    e.shot("entry_5_five_waiting", False)
    for n in range(5):
        e.saved("S27-180%d" % (3 + n))
    got = [(r[0], r[3], r[6], r[18]) for r in peek()["rows"][-5:]]
    assert got == [("S27-180%d" % (3 + n), "INK HOUSE %d" % n, 100.5 + 10 * n, "PO: 77%d" % n) for n in range(5)], got
    assert e.count("inv_add") == 5 and "602.50" in e.text("#e-month .tot") and "PO missing (5)" in e.text("#e-lists"); e.end()


@test
def nothing_is_lost_without_a_network(br):
    e = Env(br); e.broken["inv_add"] = ["down"] * 9
    e.fill("INK HOUSE", amt=50, po="1"); e.p.click("#e-save"); e.fill("INK HOUSE TWO", amt=60, po="2"); e.p.click("#e-save"); e.fill("HALF TYPED", amt=70)
    e.say("Not sure if it saved"); e.shot("entry_6_no_network", False)
    assert not [r for r in peek()["rows"] if r[0].startswith("S27")]
    e.go(); assert e.p.input_value("#e-cust") == "HALF TYPED" and e.p.input_value("#e-MYR") == "70", "still there after closing the page"
    t = e.text("#e-queue"); assert "S27-1803" in t and "S27-1804" in t, t
    e.broken["inv_add"] = []; e.p.locator("#e-queue button", has_text="Try again").first.click(); e.saved("S27-1803"); e.saved("S27-1804")
    assert row("S27-1803")[3] == "INK HOUSE" and row("S27-1804")[6] == 60 and e.p.input_value("#e-cust") == "HALF TYPED" and e.p.input_value("#e-no") == "S27-1805"
    # the answer is lost after saving, the page is reloaded, pressed again: still one
    e.broken["inv_add"] = ["lost"]; e.p.click("#e-save"); e.say("Not sure if it saved"); assert row("S27-1805"); e.go(); e.p.locator("#e-queue button", has_text="Try again").click(); e.p.wait_for_selector("#e-queue .said")
    assert len([r for r in peek()["rows"] if r[0] == "S27-1805"]) == 1 and not e.p.evaluate("Object.keys(localStorage).filter(k => /draft/.test(k)).length"); e.end()


@test
def double_press_and_used_numbers(br):
    e = Env(br); e.p.evaluate("window.__ms = 400"); e.fill("INK HOUSE", amt=50); b = e.p.locator("#e-save").bounding_box()
    e.p.mouse.dblclick(b["x"] + 9, b["y"] + 9); e.saved("S27-1803"); e.p.wait_for_timeout(600)
    assert e.count("inv_add") == 1, "the second press finds an empty form"
    e.fill("INK HOUSE", amt=50, no="S26-1801"); assert "S26-1801 is already recorded: BLUEBELL, MYR 2,345.60, 28/12/2026" in e.text(".hint"); e.p.click("#e-save"); assert "already here" in e.err() and e.count("inv_add") == 1
    e.p.fill("#e-no", "s27-1806"); assert "2 numbers before this one are not here yet, from S27-1804" in e.text(".hint"); e.save("S27-1806"); assert "Not here yet: S27-1804, S27-1805" in e.text("#e-month")
    # somebody else recorded the number meanwhile: the backend refuses, the line stays and can be changed
    r = json.loads(back("/?ses=" + INFO["sid"]["admin"], json.dumps(dict(action="inv_add", requestId="other-person-1", invoiceNo="S27-1807", date="2027-01-15", customer="OTHER", currency="MYR", amount=1, contracts=[], po="")).encode())); assert r["ok"], r
    e.fill("INK HOUSE", amt=51); assert e.p.input_value("#e-no") == "S27-1807"; e.p.click("#e-save"); e.say("Not saved: S27-1807 is already recorded: OTHER"); e.shot("entry_7_number_used", False)
    e.p.locator("#e-queue button", has_text="Edit").click(); e.p.fill("#e-no", "S27-1808"); e.save("S27-1808"); assert row("S27-1808")[3] == "INK HOUSE" and row("S27-1807")[3] == "OTHER"
    for f, v, m in (("#e-MYR", "1e3", "amount"), ("#e-MYR", "0", "amount"), ("#e-no", "X", "invoice number"), ("#e-date", "", "date"), ("#e-date", "2027-01-16", "future"), ("#e-con", "4001", "choose the contract")):
        e.fill("INK HOUSE", amt=5, no="S27-1809", date="2027-01-15"); e.p.fill(f, v); e.p.click("#e-save"); assert m in e.err(), (f, v, e.err())
    e.end()


@test
def signed_on_the_day_of_the_first_invoice(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); e.fill("MARIGOLD PRESS SDN BHD", "26-5000"); e.p.click(".seg button:has-text('New machine')"); assert e.p.input_value("#e-MYR") == "322,000.00" and not e.p.locator(".offer").count(), "partly invoiced: the balance"
        e.save("IN/N/27-0092"); e.say("26-5000 is now marked signed, 14 Oct 2026."); assert any(r[3] == "signed" and '"signedDate":"2026-10-14"' in r[7] for r in peek()["log"]); e.shot("entry_15_first_invoice_" + name); e.end()


@test
def an_older_invoice_that_was_imported_later(br):
    e = Env(br); e.fill("TULIP LABEL SDN. BHD.", "27-0001", amt=1000); e.save("S27-1803"); e.say("marked signed, 15 Jan 2027.")
    r = json.loads(back("/?ses=" + INFO["sid"]["clerk"], json.dumps(dict(action="inv_save", rows=[dict(invoiceNo="IN/N/26-0095", date="2026-12-29", currency="MYR", amount=5, customer="TULIP LABEL", ref=SC + "27-0001", where="x")], accept=[], links={}, rates={})).encode())); assert r["ok"], r
    e.go(); assert "27-0001 counts as signed on 15 Jan 2027, its first invoice is from 29 Dec 2026." in e.text("#e-month"); e.p.locator("#e-month button", has_text="Correct the date").click(); e.say("marked signed, 29 Dec 2026."); assert "Correct the date" not in e.text("#e-month"); e.end()


@test
def amounts_that_are_not_clear(br):
    e = Env(br); e.fill("INK HOUSE", amt="12,50"); assert '"12,50" is not clear. Which one is it? MYR 12.50 MYR 1,250.00' in e.text(".hint"), e.text(".hint"); e.p.click("#e-save"); assert "choose which amount" in e.err() and not e.count("inv_add"); e.shot("entry_16_unclear_amount", False)
    e.p.click(".hint button:has-text('MYR 12.50')"); assert e.p.input_value("#e-MYR") == "12.50"; e.save("S27-1803"); assert row("S27-1803")[6] == 12.5
    for bad in ("1,23,4", "1.250,00", "12,5000", "1 250", "1,250.005"):
        e.fill("INK HOUSE", amt=bad); assert "is not clear" in e.text(".hint"), bad; e.p.click("#e-save"); assert e.err() and e.count("inv_add") == 1, bad
    e.p.fill("#e-MYR", "1,234,567.8"); e.save("S27-1804"); assert row("S27-1804")[6] == 1234567.8
    e.fill("PT IRIS GRAFIKA", "27-0002"); assert e.p.input_value("#e-USD") == "1,250.00" and not e.p.locator(".offer").count(), "parts: the full amount as before"
    e.p.click(".seg button:has-text('Refurbished')"); assert e.p.input_value("#e-USD") == "" and e.p.locator(".offer").count(); e.p.wait_for_selector("button:has-text('Deposit 30%: USD 375.00')"); e.end()


@test
def the_same_form_in_two_tabs(br):
    e = Env(br); e.fill("INK HOUSE", amt=50); p1 = e.p; p2 = e.ctx.new_page(); p2.clock.set_fixed_time(NOW); p2.set_default_timeout(9000); e.p = p2; e.go(); assert p2.input_value("#e-cust") == "INK HOUSE"
    e.p = p1; e.save("S27-1803"); e.p = p2; e.fill("TULIP HOUSE", amt=70); p2.click("#e-save"); e.say("S27-1803 was already saved")
    p2.locator("#e-queue button", has_text="Edit").click(); p2.fill("#e-no", "S27-1804"); e.save("S27-1804"); assert row("S27-1803")[3] == "INK HOUSE" and row("S27-1804")[3] == "TULIP HOUSE" and row("S27-1804")[6] == 70; e.end()


@test
def lost_and_on_hold_are_asked(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); e.fill("ROSE PRINTING SDN BHD", "3101"); assert 'is "On Hold" in the CRM. Did the customer go ahead' in e.text(".hint")
        e.p.click("#e-save"); assert "Please answer the question about 26-3101" in e.err(); e.shot("entry_8_question_" + name)
        e.p.click("text=No, leave the contract as it is"); e.save("S27-1803"); assert status("26-3101") == "On Hold" and "marked signed" not in e.text("#main"), "she said no: nothing more about it"
        e.fill("ROSE PRINTING SDN BHD", "3101", amt=10); e.p.click("text=Yes, mark it as signed"); e.save("S27-1804"); e.say("26-3101 is now marked signed"); assert status("26-3101") == "Closed (Won)"; e.end()


@test
def saved_but_the_contract_did_not_follow(br):
    e = Env(br); e.fill("LILY LABELS SDN BHD", "27-0003"); e.save("S27-1803")   # that contract is dated June: the signing day is refused
    e.say("The contract 27-0003 was not marked signed. Try again, and if it stays like this please tell Max."); t = e.text("#e-queue"); assert "S27-1803 is saved." in t and "Reason: The signing date is more than 30 days" in t, t
    assert "27-0003 is not marked signed." in e.text("#e-month"); e.shot("entry_9_not_marked", False); assert row("S27-1803") and status("27-0003") == "Quotation Sent"
    back("/set", json.dumps(dict(no=SC + "27-0003", date="2027-01-10")).encode()); e.p.locator("#e-queue button", has_text="Try again").click(); e.say("27-0003 is now marked signed")
    assert "was not marked" not in e.text("#e-queue") and "not marked signed" not in e.text("#e-month") and status("27-0003") == "Closed (Won)"; e.end()


@test
def two_contracts_two_currencies(br):
    e = Env(br); e.fill("ORCHID CONVERTERS SDN BHD", "4001"); e.pick("4002")
    assert e.p.input_value("#e-MYR") == "6,850.00"; e.save("S27-1803"); r = row("S27-1803"); assert r[8] == SC + "26-4001 & " + SC + "26-4002" and r[18] == r[8]
    e.say("26-4002 is now marked signed"); e.fill("PT IRIS GRAFIKA", "27-0002"); assert e.p.input_value("#e-USD") == "1,250.00" and e.p.input_value("#e-MYR") == ""
    e.p.fill("#e-MYR", "5,500"); assert e.p.input_value("#e-USD") == "" and "The contract is in USD, the invoice in MYR" in e.text(".hint"); e.p.fill("#e-USD", "1250"); e.save("S27-1804"); assert row("S27-1804")[5] == "USD" and row("S27-1804")[7] == 5875, row("S27-1804")
    e.fill(con="3103", cur="SGD", amt="9.9"); assert e.p.input_value("#e-cust") == "LILY LABELS SDN BHD", "the contract brings its customer"; e.save("S27-1805")
    e.fill("OTHER CO", "4003"); assert "belongs to another customer name" in e.text(".hint")
    e.p.click("[data-p=con]"); e.p.wait_for_selector("#c-box table"); assert "S27-1803" in e.text("#c-box"); e.end()


@test
def customer_po(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); pick = ".pofile input[type=file]"
        e.fill("INK / HOUSE <b>", amt=321.5, po="77-1042"); e.p.set_input_files(pick, as_file('scan "x" <1>.jpg', photo(), "image/jpeg")); e.p.wait_for_selector(".fn"); e.shot("entry_10_po_" + name)
        e.save("S27-1803"); e.say("PO file of S27-1803 is saved"); f = peek()["files"][0]
        assert f["type"] == "image/jpeg" and f["name"] == "INK _ HOUSE _b_ - PO 77-1042 - S27-1803.jpg" and f["size"] < 1500000, (f["name"], f["size"])
        assert b"PLACE-SECRET" not in base64.b64decode(f["b64"][:200000]), "where the photo was taken is not kept"
        assert "PO missing" not in e.text("#e-lists")
        e.fill("INK HOUSE 2", amt=20); e.save("S27-1804"); assert "PO missing (1)" in e.text("#e-lists"); e.p.click("#e-po summary"); e.shot("entry_11_po_missing_" + name)
        e.broken["inv_po"] = ["down"]; e.p.set_input_files("#e-po input[type=file]", as_file("po.pdf", pdf())); e.p.wait_for_selector("#e-po >> text=The PO file was not saved"); assert row("S27-1804")
        e.p.locator("#e-po button", has_text="Try again").click(); e.say("PO file of S27-1804 is saved"); assert "PO missing" not in e.text("#e-lists")
        e.fill("INK HOUSE 3", amt=20); n = e.count("inv_po")
        for bad, m in ((as_file("x.pdf", b"<html>"), "not a PDF"), (as_file("x.jpg", b"nope", "image/jpeg"), "could not be opened"), (as_file("big.pdf", b"%PDF-" + b"0" * 7000000), "too large")):
            e.p.set_input_files(pick, bad); e.p.wait_for_function("m => document.querySelector('#e-form .bad').textContent.includes(m)", arg=m)
        assert e.count("inv_po") == n
        with e.ctx.expect_page() as pg:   # a new tab with the content that came through the backend
            e.line("S27-1803", "Open PO")
        q = pg.value; q.wait_for_url(re.compile("^blob:"), wait_until="commit"); q.wait_for_function("document.images.length && document.images[0].naturalWidth === 2000"); q.close()
        e.p.goto(BASE + "find.html?q=INK%20HOUSE%202"); e.p.wait_for_selector("#f-inv"); assert e.p.locator("#f-inv button", has_text="Open PO").count() == 1; e.fits(); e.shot("find_po_" + name); e.end()


@test
def change_void_put_back(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); e.fill("TULIP LABEL SDN. BHD.", "27-0001", amt=1000); e.save("S27-1803"); e.say("27-0001 is now marked signed")
        e.p.fill("#e-cust", "HALF TYPED"); e.line("S27-1803", "Edit"); assert "Change S27-1803" in e.text("#e-form")
        e.p.locator(".con button", has_text="27-0001").click(); e.pick("27-0002"); e.p.fill("#e-cust", "PT IRIS GRAFIKA"); e.shot("entry_12_change_" + name)
        e.broken["inv_edit"] = ["lost"]; e.p.click("#e-save"); e.say("nothing is recorded twice"); e.p.click("#e-save"); e.say("S27-1803 is changed")
        assert status("27-0001") == "Quotation Sent" and status("27-0002") == "Closed (Won)" and row("S27-1803")[8] == SC + "27-0002", "the wrong contract goes back, the right one is signed"
        assert e.p.input_value("#e-cust") == "HALF TYPED", "what was half typed is back"; e.p.fill("#e-cust", "")
        e.line("S27-1803", "Edit"); e.p.click(".void summary"); e.p.click(".void button"); assert "Please choose why" in e.err()
        e.p.select_option(".void select", "Cancelled in AutoCount"); e.shot("entry_13_void_" + name); e.p.click(".void button"); e.p.wait_for_selector("tr.void")
        assert "Voided: Cancelled in AutoCount" in e.text("#e-month") and row("S27-1803")[12] == "Void" and row("S27-1803")[6] == 0 and status("27-0002") == "Quotation Sent" and 'is back to "Quotation Sent"' in e.text("#e-queue")
        e.shot("entry_14_voided_" + name); assert e.p.input_value("#e-no") == "S27-1804", "the number stays used"
        e.line("S27-1803", "Put back"); e.p.wait_for_selector("tr[data-no='S27-1803']:not(.void)"); assert row("S27-1803")[6] == 1000 and status("27-0002") == "Closed (Won)"
        e.p.click("[data-p=list]"); e.p.wait_for_selector("#l-box table"); e.fits(); e.p.locator("#l-box tr", has_text="S27-1803").locator("button", has_text="Edit").click(); e.say("Change S27-1803"); e.p.click("#e-form >> text=Cancel"); e.fits(); e.end()


@test
def export_and_read_back(br):
    e = Env(br); no = ["S27-1803", "S27-1804", "S27-1805", "IN/N/27-0092", "IN/R/27-0101"]
    for n, (co, con, a, cur, po) in zip(no, (('=HYPERLINK("http://x")', None, 100, "MYR", "+44"), ("@SUM(A1) & <b>", None, 20.05, "USD", "-1"), ("ORCHID CONVERTERS SDN BHD", "4001", 1000, "MYR", None), ("TULIP LABEL SDN. BHD. (DP)", "27-0001", 138000, "MYR", None), ("DAISY PACK SDN BHD", "4040", 9, "SGD", None))):
        e.fill(co, con, a, cur, n, po=po); e.save(n)
    e.line("S27-1804", "Edit"); e.void(); e.p.wait_for_selector("tr.void")

    def export(b):
        with e.p.expect_download() as d:
            e.p.click(b)
        data = pathlib.Path(d.value.path()).read_bytes(); (SHOTS / d.value.suggested_filename).write_bytes(data); return d.value.suggested_filename, data
    (n1, month), (n2, _) = export("#e-xm"), export("#e-xy"); assert (n1, n2) == ("Sales Record Listing - Jan 2027.xlsx", "Sales Record Listing - 2027.xlsx"), (n1, n2)
    ws = openpyxl.load_workbook(io.BytesIO(month))["Jan'27"]; v = [[c.value for c in r] for r in ws.iter_rows()]
    assert v[0][0] == "SEN LABELS MACHINERY SDN BHD" and v[1][0] == "Sales Record - Jan'2027 (Inv: S27-1803 ~ S27-1805)" and v[3] == ["Date", "Invoice", "Amount (MYR)", "Amount (USD)", "Amount (SGD)", "Customer", "Sales Contract"], v[:4]
    assert v[4] == [datetime.datetime(2027, 1, 15), "S27-1803", 100, None, None, '=HYPERLINK("http://x")', "PO: +44"] and ws["A5"].number_format.replace("\\", "") == "dd.mm.yyyy" and ws["F5"].data_type != "f" and "S27-1804" not in str(v), v[4]
    assert v[6][:5] == [None, None, "=SUM(C5:C6)", "=SUM(D5:D6)", "=SUM(E5:E6)"] and any("*Used/ Rfb machine" in str(r[0]) for r in v) and any("*New machine" in str(r[0]) for r in v), v[6]
    assert [c.data_type for r in ws.iter_rows() for c in r].count("f") == 9, "the only formulas are the totals"
    assert openpyxl.load_workbook(io.BytesIO(month), data_only=True)["Jan'27"]["C7"].value == 1100
    e.p.select_option("#e-ym", "2026-12"); _, old = export("#e-xy"); y = openpyxl.load_workbook(io.BytesIO(old)); assert y.sheetnames[-2:] == ["Nov'26", "Dec'26"] and "Jan'26" in y.sheetnames, y.sheetnames   # the imported ones too
    before = peek()["rows"]
    for data in (month, old):   # the page's own import reads the export: everything is there already, nothing differs
        e.go(); e.p.click("#to-add"); e.p.set_input_files("#file", as_file("x.xlsx", data, "application/octet-stream")); e.p.wait_for_selector("#check .msg.ok"); assert "Everything in this file is already recorded" in e.text("#check"), e.text("#check")
    items = [c for c in e.calls if c[0] == "inv_check"][0][1]["rows"]
    assert [(i["invoiceNo"], i["customer"], i["amount"]) for i in items] == [("S27-1803", '=HYPERLINK("http://x")', 100), ("S27-1805", "ORCHID CONVERTERS SDN BHD", 1000), ("IN/R/27-0101", "DAISY PACK SDN BHD", 9), ("IN/N/27-0092", "TULIP LABEL SDN. BHD. (DP)", 138000)], items
    assert peek()["rows"] == before; e.end()


@test
def who_sees_what(br):
    e = Env(br, "payer"); assert not e.p.is_visible("#e-form") and e.p.is_visible("#l-box") and e.p.locator("#parts button:visible").all_inner_texts() == ["All invoices", "By contract"] and not e.count("inv_form"); e.end()
    for who in ("sales", "agent"):
        e = Env(br, who, page=None); e.p.goto(BASE + "invoices.html"); e.p.wait_for_selector("#blocked:not([hidden])"); assert "Not available for your account" in e.text("#blocked") and not [c for c in e.calls if str(c[0]).startswith("inv_")]; e.end()
    e = Env(br, "admin"); e.fill("INK", amt=5); e.save("S27-1803"); e.p.click("[data-p=list]"); r = e.p.locator("#l-box tr", has_text="S27-1803").first; r.locator(".btn.pay").click(); e.p.wait_for_url("**/money.html?for=S27-1803"); e.p.wait_for_selector("button:has-text('Yes')"); e.p.get_by_role("button", name="Yes").first.click(); e.say("Saved."); e.go(); e.p.click("[data-p=list]"); e.p.wait_for_selector("#l-box tr:has-text('S27-1803'):has-text('Paid')")
    e.p.click("[data-p=new]"); e.saved("S27-1803"); e.line("S27-1803", "Edit"); e.void(); e.say("A payment is recorded for S27-1803"); e.end()


@test
def generator_without_invoice(br):
    opts = "Array.from(document.getElementById('f-doctype').options).map(o => o.value)"
    for page in ("generator.html", "index.html?classic=1"):
        e = Env(br, "admin", page=page); e.p.wait_for_timeout(1500); e.p.on("dialog", lambda d: d.accept())
        assert e.p.evaluate(opts) == ["Sales Contract", "Quotation", "Agent Price List"] and not e.p.locator("#gx-doc button[data-v=Invoice]").count(), page
        got = e.p.evaluate("""() => { const s = JSON.parse(JSON.stringify(state)); s.docType = 'Invoice'; s.contractNo = 'S26-0999'; s.company = 'OLD CO'; state = s; normalizeState(state); fillFormFromState_(); updatePreview(); saveCurrentMachineToState();
            return { t: state.docType, sel: document.getElementById('f-doctype').value, html: buildContractHTML(), pill: !!document.querySelector('#gx-doc button[data-v=Invoice]') }; }""")
        assert got["t"] == got["sel"] == "Invoice" and "Invoice No.: S26-0999" in got["html"] and got["pill"] == (page == "generator.html"), (got["t"], got["sel"], got["pill"])
        e.shot(page.split(".")[0] + "_old_invoice", False)
        e.p.evaluate("duplicateAsNew()"); assert e.p.evaluate("state.docType") == "Sales Contract" and "Invoice" not in e.p.evaluate(opts)
        e.p.evaluate("state.docType = 'Invoice'; fillFormFromState_(); newContract()"); assert e.p.evaluate("state.docType") == "Sales Contract" and "Invoice" not in e.p.evaluate(opts) and not e.p.locator("#gx-doc button[data-v=Invoice]").count()
        e.shot(page.split(".")[0] + "_doctype", False); e.end()


if __name__ == "__main__":
    bad = 0
    with sync_playwright() as p:
        for name in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
            br = p.chromium.launch(channel="chrome") if name == "chromium" else getattr(p, name).launch()
            for t in [t for t in TESTS if not ONLY or t.__name__ in ONLY]:
                try:
                    t(br); print("  PASS %s %s" % (name, t.__name__), flush=True)
                except Exception:
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1500:]), flush=True)
        node.terminate()
        print("%d failed" % bad, flush=True)
        os._exit(1 if bad else 0)   # WebKit's close() sometimes never returns; the browsers end with this process
