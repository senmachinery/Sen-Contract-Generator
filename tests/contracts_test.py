"""Tests for the Contracts page (contracts.html, contracts.js, shell.js, home.js) in real browsers against the REAL backend code running in a fake Apps Script.
Every company, contract and file is invented; nothing real is called. The backend lives outside this public repository:

  CTR_BRIDGE=<folder>/contracts_bridge.js BACKEND_DIR=<backend folder>/ python tests/contracts_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit
"""
import functools, http.server, io, json, os, pathlib, re, socketserver, subprocess, sys, threading, time, traceback, urllib.request, zipfile
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRIDGE = os.environ.get("CTR_BRIDGE")
if not BRIDGE:
    sys.exit("CTR_BRIDGE is not set: the backend is not part of this repository.")
ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
ARGS = [a for a in sys.argv[1:] if not a.startswith("only=")]
SHOTS = pathlib.Path(ARGS[0] if ARGS else ROOT / "tests" / "_shots_contracts")
SHOTS.mkdir(parents=True, exist_ok=True)
NOW = "2027-01-15T04:00:00Z"
SC = "SEN/SC/NR/"
DESK = dict(viewport=dict(width=1900, height=1000))
PHONE = dict(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True, device_scale_factor=2)
SMALL = dict(viewport=dict(width=360, height=740), is_mobile=True, has_touch=True, device_scale_factor=2)
BOTH = ((DESK, "desktop"), (PHONE, "phone"))
node = subprocess.Popen(["node", BRIDGE], stdout=subprocess.PIPE, text=True)
INFO = json.loads(node.stdout.readline())
B = "http://127.0.0.1:%d" % INFO["port"]
PDF = b"%PDF-1.4 signed copy"


def xlsx():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", "<workbook/>")
    return b.getvalue()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % srv.server_address[1]


def back(path, data=None):
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(B + path, data=data, method="POST" if data is not None else "GET")) as r:
        return json.loads(r.read())


def cells(no):
    return next((r for r in back("/peek")["contracts"] if r[0] == SC + no), None)


def other(who, no, was, now, n=[0]):   # another person changes the same contract
    n[0] += 1
    r = back("/post", dict(who=who, body=dict(action="ctr_edit", requestId="other-%06d" % n[0], contractNo=SC + no, was=was, now=now)))
    assert r["ok"], r


class Env:
    def __init__(self, br, who="sales", opt=DESK, page="contracts.html", many=False, now=None, reset=True):
        if reset:
            back("/reset", dict(many=many, now=now))
        self.name, self.calls, self.broken, self.log, self.slow = br.browser_type.name, [], {}, [], {}
        self.ctx = br.new_context(accept_downloads=True, **opt)
        self.ctx.route("https://script.google.com/**", self.handle)
        self.ctx.route("https://fonts.googleapis.com/**", lambda r, q: r.fulfill(status=200, content_type="text/css", body=""))
        self.ctx.add_init_script("""if (location.protocol.startsWith('http')) { const s = %s ? sessionStorage : localStorage; if (!s.getItem('sen_sid')) { s.setItem('sen_sid', '%s'); s.setItem('sen_sid_exp', '%d'); s.setItem('sen_user', JSON.stringify({ role: '%s', name: 'x' })); } }""" % (
            "true" if who == "admin" else "false", INFO["sid"][who], int(time.time() * 1000) + 40 * 86400000, who if who in ("admin", "agent") else "sales"))
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: self.log.append("PAGEERROR " + str(e)))
        self.p.on("console", lambda m: self.log.append(m.text) if "content security" in m.text.lower() and "kaspersky" not in m.text.lower() else None)
        self.p.clock.set_fixed_time(now or NOW)
        self.p.set_default_timeout(9000)
        if page:
            self.p.goto(BASE + page)
            if page.startswith("contracts") and who != "agent":
                self.p.wait_for_selector("tr.r")

    def handle(self, route, req):
        q = {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}
        body = json.loads(req.post_data or "{}") if req.method == "POST" else {}
        a = body.get("action") or q.get("action")
        self.calls.append((a, body))
        kind = self.broken.get(a) and self.broken[a].pop(0)
        if kind == "down":
            return route.abort("internetdisconnected")
        with urllib.request.urlopen(urllib.request.Request(B + "/?" + urlparse(req.url).query, data=(req.post_data or "").encode() if req.method == "POST" else None, method=req.method)) as r:
            out = r.read()
        if kind == "lost":   # the backend did it, the answer never came
            return route.abort("internetdisconnected")
        if self.slow.get(a):
            time.sleep(self.slow[a])
        route.fulfill(status=200, content_type="application/json", body=out)

    def count(self, a):
        return len([1 for c in self.calls if c[0] == a])

    def row(self, no):
        return self.p.locator("tr.r[data-no='%s']" % (SC + no))

    def open(self, no):
        self.row(no).locator("button").click()
        self.p.wait_for_selector("tr.ed .files .btn")
        self.until("!document.querySelector('tr.ed .files .st')")

    def f(self, label):
        return self.p.locator("tr.ed .f").filter(has=self.p.locator("label,.lb", has_text=re.compile("^" + re.escape(label)))).first

    def said(self, label, text):
        self.f(label).locator(".st", has_text=text).wait_for()

    def until(self, js):   # wait_for_function is refused by the page's own policy
        for _ in range(90):
            if self.p.evaluate(js):
                return
            self.p.wait_for_timeout(100)
        raise AssertionError("never true: " + js)

    def text(self, sel):
        return re.sub(r"\s+", " ", self.p.locator(sel).first.inner_text())

    def nos(self):
        return [x.replace("Q ", "") for x in self.p.locator("tr.r td.no").all_inner_texts()]

    def shot(self, name, full=True):
        n = len(self.log); self.p.screenshot(path=str(SHOTS / ("%s_%s.png" % (name, self.name))), full_page=full)
        self.log[n:] = [x for x in self.log[n:] if "apply a stylesheet" not in x]   # WebKit's screenshot adds a style of its own, which the page's policy refuses

    def fits(self):
        assert self.p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "wider than the screen"

    def end(self):
        self.ctx.close()
        assert not self.log, self.log


TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def table(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt, many=True); n = e.nos()
        assert n[:4] == ["27-0010", "27-0010", "27-0009", "27-0008"] or n[0].startswith("27-0010"), n[:5]
        assert len(n) == 50 and "50 of" in e.text(".foot"), len(n)
        e.p.click("text=Show 50 more"); assert len(e.nos()) > 50
        t = e.text("#box"); assert "SECRET" not in t and "Closed (Won)" not in t and "Overdue" not in e.text("body")
        assert "26-2001" not in e.nos() and e.p.locator("tr.r", has_text="26-2700").count() == 1, "this year, and from before only what is still open"
        e.p.fill("#q", "ombak"); e.until("document.querySelectorAll('tr.r').length === 1"); assert e.nos() == ["26-2700"]
        e.p.fill("#q", "26-2004"); e.until("document.querySelectorAll('tr.r').length === 1 && document.querySelector('tr.r').innerText.includes('26-2004')"); assert "Paid" in e.text("tr.r"), "a search looks in all years"
        e.p.fill("#q", ""); e.until("document.querySelectorAll('tr.r').length === 50"); e.p.select_option("#f-yr", "2026"); assert all(x.startswith("26-") for x in e.nos())
        e.p.select_option("#f-st", "signed"); assert e.nos() == ["26-2702"], e.nos()
        e.p.select_option("#f-yr", "all"); assert set(e.nos()) == {"26-2702", "27-0002", "27-0006"}
        e.p.fill("#q", "zzz"); e.p.wait_for_selector("text=No contract found."); e.fits(); e.end()
        e = Env(br, opt=opt); e.fits(); e.shot("1_table_" + name, full=False); e.end()


@test
def add_one(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); p = e.p; p.click("#add"); p.wait_for_selector("#form b:has-text('27-0011')")
        p.click("#form .go"); assert "customer" in e.text("#form .say") and e.count("ctr_add") == 0
        p.fill("#n-company", "KIRANA PACK"); assert p.input_value("#n-rep") == "Wilson", "the sales rep comes from the customer's file"
        p.fill("#n-company", "Fresh Label Sdn Bhd"); assert "New customer" in e.text("#form") and p.input_value("#n-rep") == ""
        p.fill("#n-company", "HARBOR LABEL CO"); p.fill("#n-item", "New Sen FX-330 4C Latest Model"); p.select_option("#n-currency", "USD"); p.fill("#n-amount", "90,000"); assert p.input_value("#n-rep") == "Max"
        assert not p.locator("#n-signed").is_visible(); p.select_option("#n-status", "signed"); assert p.input_value("#n-signed") == "2027-01-15"
        p.fill("#n-port", "CIF Manila"); p.set_input_files("#n-file", dict(name="old form.xlsx", mimeType="application/octet-stream", buffer=xlsx())); e.fits(); e.shot("2_add_" + name)
        p.click("#form .go"); p.wait_for_selector("#form.done b:has-text('27-0011')"); p.wait_for_selector("text=File added.")
        c = cells("27-0011"); assert c[2] == "HARBOR LABEL CO" and c[5] == 90000 and c[6] == "Closed (Won)" and c[8] == "CIF Manila" and c[11] == "Max", c
        assert "Signed" in e.row("27-0011").inner_text() and "SEN/SC/NR/27-0011" in e.text("#form") and back("/peek")["files"][0]["name"].endswith(".contract.xlsx")
        e.fits(); e.shot("3_added_" + name, full=False); p.click("text=Add another contract"); p.wait_for_selector("#form b:has-text('27-0012')"); p.click("text=Cancel"); assert not p.locator("#form").is_visible(); e.end()


@test
def number_taken(br):
    e = Env(br); p = e.p; p.click("#add"); p.wait_for_selector("#form b:has-text('27-0011')")
    p.fill("#n-company", "HARBOR LABEL CO"); p.fill("#n-item", "Roller"); p.fill("#n-amount", "10")
    back("/post", dict(who="admin", body=dict(action="save", record=dict(contractNo=SC + "27-0011", recordId="r_gen", date="2027-01-15", company="SURYA PACK", machineTitle="Generator", currency="USD", amount=5, status="Quotation Sent"))))
    p.click("#form .go"); p.wait_for_selector("#form .say:has-text('27-0011 is already used: SURYA PACK')"); t = e.text("#form"); assert "Your number is now 27-0012" in t and e.text("#form b") == "27-0012"; e.shot("4_number_taken")
    p.click("#form .go"); p.wait_for_selector("#form.done b:has-text('27-0012')"); assert cells("27-0011")[2] == "SURYA PACK" and cells("27-0012")[2] == "HARBOR LABEL CO"; e.end()
    # midnight of New Year between opening the form and saving
    e = Env(br, now="2026-12-31T15:50:00Z"); p = e.p; p.click("#add"); p.wait_for_selector("#form b:has-text('26-2703')"); p.fill("#n-company", "HARBOR LABEL CO"); p.fill("#n-item", "Roller"); p.fill("#n-amount", "10"); p.fill("#n-date", "2026-12-31")
    back("/clock", dict(now="2026-12-31T16:10:00Z")); p.click("#form .go"); p.wait_for_selector("text=A new year has begun"); assert e.text("#form b") == "27-0011"; e.end()


@test
def own_number(br):
    e = Env(br); p = e.p; p.click("#add"); p.wait_for_selector("#form b:has-text('27-0011')"); p.click("text=I already have a number")
    p.fill("#n-company", "HARBOR LABEL CO"); p.fill("#n-item", "Roller"); p.fill("#n-amount", "10"); own = "#form .num input"
    p.fill(own, "27-3"); p.click("#form .go"); p.wait_for_selector("#form .say:has-text('27-0003 is already used: TROPIKA LABEL SDN BHD')"); e.shot("5_duplicate")
    p.fill(own, "hello"); p.click("#form .go"); p.wait_for_selector("text=not understood")
    p.fill(own, "27-0111"); p.click("#form .go"); p.wait_for_selector("text=the next number is 27-0011"); p.click("text=Yes, save 27-0111"); p.wait_for_selector("#form.done b:has-text('27-0111')"); assert cells("27-0111"); e.end()


@test
def lost_answer(br):
    e = Env(br); p = e.p; p.click("#add"); p.wait_for_selector("#form b:has-text('27-0011')"); p.fill("#n-company", "HARBOR LABEL CO"); p.fill("#n-item", "Roller"); p.fill("#n-amount", "10")
    e.broken["ctr_add"] = ["lost"]; p.click("#form .go"); p.wait_for_selector("text=Not sure if it was saved"); p.click("#form .go"); p.wait_for_selector("#form.done b:has-text('27-0011')")
    assert len([1 for r in back("/peek")["contracts"] if r[0] == SC + "27-0011"]) == 1 and not cells("27-0012"); p.click("#form button:text-is('Close')")
    # the page is left while the form is half filled
    p.click("#add"); p.fill("#n-company", "SURYA PACK"); p.fill("#n-item", "Half typed"); p.reload(); p.wait_for_selector("tr.r"); p.click("#add"); assert p.input_value("#n-company") == "SURYA PACK" and p.input_value("#n-item") == "Half typed"; p.click("text=Cancel")
    e.open("27-0003"); e.broken["ctr_edit"] = ["lost"]; e.f("Port").locator("input").fill("Johor"); e.p.keyboard.press("Tab"); e.said("Port", "Not sure if it was saved"); e.f("Port").locator("button", has_text="Try again").click(); e.said("Port", "Saved")
    assert cells("27-0003")[8] == "Johor" and len([1 for r in back("/peek")["log"] if r[4] == "port"]) == 1, "once"
    e.broken["ctr_edit"] = ["down"]; e.f("Port").locator("input").fill("Penang"); p.keyboard.press("Tab"); e.said("Port", "Not sure"); assert e.f("Port").locator("input").input_value() == "Penang" and cells("27-0003")[8] == "Johor"; e.end()


@test
def edit_a_row(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); p = e.p; e.open("27-0003")
        e.f("Sales rep").locator("select").select_option("Wilson"); e.said("Sales rep", "Saved"); assert cells("27-0003")[11] == "Wilson" and "Wilson" in e.row("27-0003").inner_text()
        e.f("Sales rep").locator("text=Undo").click(); e.said("Sales rep", "Undone"); assert cells("27-0003")[11] == "Max"
        e.f("Machine").locator("input").fill("Ceramic anilox roller 400 LPI"); p.keyboard.press("Tab"); e.said("Machine", "Saved")
        e.f("Amount").locator("input").fill("3,500.50"); p.keyboard.press("Tab"); e.said("Amount", "Saved"); assert cells("27-0003")[5] == 3500.5 and "MYR 3,500.50" in e.row("27-0003").inner_text()
        e.f("Deposit").locator("select").select_option("pct"); e.f("Deposit").locator("input").fill("25"); p.keyboard.press("Tab"); e.said("Deposit", "Saved"); e.f("Notes").locator("textarea").fill("Ask for the PO"); p.keyboard.press("Tab"); e.said("Notes", "Saved")
        x = json.loads(next(r for r in back("/peek")["extra"] if r[0] == SC + "27-0003")[1]); assert x["dep"] == {"pct": 25} and x["note"] == "Ask for the PO", x
        e.f("Amount").locator("input").fill("12 or so"); p.keyboard.press("Tab"); e.said("Amount", "plain number"); assert e.f("Amount").locator("input").input_value() == "12 or so"; e.f("Amount").locator("text=Put back").click(); assert e.f("Amount").locator("input").input_value() == "3,500.50"
        e.f("Status").locator("select").select_option("signed"); e.f("Status").locator("input[type=date]").fill("2027-01-14"); p.click("text=Save as signed"); e.said("Status", "Saved"); assert cells("27-0003")[6] == "Closed (Won)" and "14/01/2027" in e.row("27-0003").inner_text()
        assert e.f("Signed on").is_visible() and e.f("Signed on").locator("input").input_value() == "2027-01-14"
        p.click("tr.ed summary"); p.wait_for_selector(".h:has-text('Status: Quoted → Signed, signed on 14/01/2027')"); h = p.locator(".h"); assert h.count() == 7 and "Seller" in h.first.inner_text(), h.all_inner_texts()
        e.fits(); e.shot("6_edit_" + name)
        h.first.locator("text=Undo").click(); p.wait_for_selector(".h:has-text('Undone: Status')"); assert cells("27-0003")[6] == "Quotation Sent" and e.f("Status").locator("select").input_value() == "quoted"
        e.end()


@test
def generator_contract(br):
    e = Env(br); p = e.p; e.open("27-0001"); t = e.text("tr.ed"); assert "open the contract" in t and "25 %" in t and not e.p.locator("tr.ed label:text-is('Customer')").count() and not e.p.locator("tr.ed label:text-is('Amount')").count(), t
    e.shot("7_from_generator", full=False)
    with e.ctx.expect_page() as w:
        p.click("text=Open contract")
    w.value.wait_for_url("**/generator.html*", wait_until="commit"); assert "generator.html?contract=SEN%2FSC%2FNR%2F27-0001&load=true" in w.value.url; w.value.close()
    e.f("Port").locator("input").fill("FOB Shanghai"); p.keyboard.press("Tab"); e.said("Port", "Saved"); assert cells("27-0001")[8] == "FOB Shanghai"
    e.row("27-0004").locator("button").click(); p.wait_for_selector("tr.ed"); assert not p.locator("tr.ed label:text-is('Amount')").count() and "Paid" in e.f("Status").inner_text(), "paid: nothing to change but rep, port, notes"
    e.row("27-0008").locator("button").click(); assert "can only be read" in e.text("tr.ed") and not p.locator("tr.ed input:visible, tr.ed select").count(); e.row("27-0010").first.locator("button").click(); assert "more than once" in e.text("tr.ed"); e.log.clear(); e.end()


@test
def two_people(br):
    e = Env(br); p = e.p; e.open("27-0003"); other("clerk", "27-0003", {"rep": "Max"}, {"rep": "Manoel"})
    e.f("Sales rep").locator("select").select_option("Wilson"); e.said("Sales rep", "changed meanwhile by Clerk"); assert e.f("Sales rep").locator("select").input_value() == "Manoel" and cells("27-0003")[11] == "Manoel" and "Manoel" in e.row("27-0003").inner_text(); e.shot("8_changed_meanwhile", full=False)
    # someone changes the note while this one is still typing in it, and another field is saved in between
    n = e.f("Notes").locator("textarea"); n.focus(); n.type("my words"); other("clerk", "27-0003", {"note": ""}, {"note": "their words"}); p.evaluate("document.querySelector('tr.ed select').focus()"); e.said("Notes", "changed meanwhile by Clerk"); assert n.input_value() == "their words"
    e.end()
    # really at the same time, in two browsers
    a = Env(br); b = Env(br, who="clerk", reset=False)
    for x in (a, b):
        x.p.click("#add"); x.p.wait_for_selector("#form b:has-text('27-0011')"); x.p.fill("#n-company", "HARBOR LABEL CO"); x.p.fill("#n-item", "Roller"); x.p.fill("#n-amount", "10")
    a.p.evaluate("document.querySelector('#form .go').click()"); b.p.evaluate("document.querySelector('#form .go').click()")
    a.p.wait_for_selector("#form.done"); b.p.wait_for_selector("text=Your number is now 27-0012"); a.end(); b.end()


@test
def files(br):
    e = Env(br); p = e.p; e.open("27-0003")
    p.set_input_files("tr.ed input[type=file]", dict(name="notes.txt", mimeType="text/plain", buffer=b"x")); p.wait_for_selector("text=Only the Excel file or the signed contract")
    p.set_input_files("tr.ed input[type=file]", dict(name="fake.pdf", mimeType="application/pdf", buffer=b"<html>")); e.until("document.querySelector('tr.ed').innerText.includes('as PDF can be added.')")
    p.set_input_files("tr.ed input[type=file]", dict(name="signed.pdf", mimeType="application/pdf", buffer=PDF)); p.wait_for_selector("tr.ed .files .fi:has-text('Signed contract · signed.pdf')")
    p.set_input_files("tr.ed input[type=file]", dict(name="old form.xlsx", mimeType="application/octet-stream", buffer=xlsx())); p.wait_for_selector("tr.ed .files .fi:has-text('Excel file · old form.xlsx')")
    with p.expect_download() as d:
        p.click("tr.ed .files .fi:has-text('Excel file') .btn")
    got = pathlib.Path(d.value.path()).read_bytes(); assert d.value.suggested_filename == "Contract 27-0003.xlsx" and zipfile.ZipFile(io.BytesIO(got)).read("xl/workbook.xml") == b"<workbook/>", (d.value.suggested_filename, got[:20]); e.log.clear(); e.end()


def real_pdf():
    from PIL import Image
    b = io.BytesIO(); a = Image.new("RGB", (600, 850), "#cfe3ff"); a.save(b, "PDF", save_all=True, append_images=[Image.new("RGB", (600, 850), "#ffe0cf")]); return b.getvalue()


@test
def upload_bar(br):
    f = dict(name="signed.pdf", mimeType="application/pdf", buffer=real_pdf()); pick = "tr.ed input[type=file]"
    for opt, name in BOTH:
        e = Env(br, opt=opt); p = e.p; e.open("27-0003"); p.evaluate("(ms) => { const f = window.fetch; window.fetch = (u, i) => i && String(i.body).includes('ctr_file') ? new Promise(r => setTimeout(r, ms)).then(() => f(u, i)) : f(u, i); }", 2500); p.set_input_files(pick, f)
        p.wait_for_selector("tr.ed .up [role=progressbar]"); assert "Adding signed.pdf" in e.text("tr.ed .up") and "KB" in e.text("tr.ed .up") and p.locator("tr.ed .files > .btn").is_disabled(); e.fits(); e.shot("20_adding_" + name, full=False)
        p.wait_for_selector("tr.ed .up.ok:has-text('File added.')"); p.wait_for_selector("tr.ed .fi:has-text('signed.pdf')"); assert not p.locator("tr.ed .up [role=progressbar]").count() and p.locator("tr.ed .files > .btn").is_enabled(); e.fits(); e.shot("21_added_" + name, full=False)
        for sel in ("tr.ed .up.ok .btn", "tr.ed .fi .btn"):
            if name == "desktop" and p.evaluate("navigator.pdfViewerEnabled !== false && matchMedia('(pointer:fine)').matches"):
                p.click(sel); p.wait_for_selector("dialog.pv iframe[src^='blob:']"); assert p.locator("dialog.pv a").count() == 2; p.wait_for_timeout(600); e.shot("22_preview_" + name, full=False); p.keyboard.press("Escape"); e.until("!document.querySelector('dialog')")
            else:
                with e.ctx.expect_page() as w:
                    p.click(sel)
                e.until("!document.querySelector('dialog') || !!document.querySelector('dialog a')"); w.value.close(); p.evaluate("document.querySelector('dialog') && document.querySelector('dialog').close()")
        e.log.clear(); e.end()
    # not added, and what then
    e = Env(br); p = e.p; e.open("27-0003"); p.set_input_files(pick, dict(name="big.pdf", mimeType="application/pdf", buffer=b"%PDF-" + b"0" * (6 * 1024 * 1024 + 1))); p.wait_for_selector(".up.bad:has-text('too large')"); assert not e.count("ctr_file")
    e.broken["ctr_file"] = ["lost"]; p.set_input_files(pick, f); p.wait_for_selector(".up.bad:has-text('Not sure if the file was added.')"); e.shot("23_not_sure", full=False); p.click(".up.bad .btn"); p.wait_for_selector(".up.ok"); p.wait_for_selector("tr.ed .fi"); assert p.locator("tr.ed .fi").count() == 1, "never twice"
    ids = [b["requestId"] for a, b in e.calls if a == "ctr_file"]; assert len(ids) == 2 and ids[0] == ids[1]
    # the row is closed while it is on its way: the result stands at the top
    p.evaluate("(ms) => { const f = window.fetch; window.fetch = (u, i) => i && String(i.body).includes('ctr_file') ? new Promise(r => setTimeout(r, ms)).then(() => f(u, i)) : f(u, i); }", 1500); p.set_input_files(pick, dict(name="two.pdf", mimeType="application/pdf", buffer=f["buffer"] + b" ")); p.wait_for_selector(".up [role=progressbar]"); e.row("27-0003").locator("button").click(); p.wait_for_selector("#msg.good:has-text('File added. two.pdf')")
    # closed and opened again while it is on its way: the row shows the new file too
    e.open("27-0003"); n = p.locator("tr.ed .fi").count(); p.set_input_files(pick, dict(name="three.pdf", mimeType="application/pdf", buffer=f["buffer"] + b"  ")); p.wait_for_selector(".up [role=progressbar]"); e.row("27-0003").locator("button").click(); e.row("27-0003").locator("button").click(); p.wait_for_selector("tr.ed .fi:has-text('three.pdf')"); assert p.locator("tr.ed .fi").count() == n + 1; e.row("27-0003").locator("button").click()
    e.open("27-0003"); e.broken["ctr_fileGet"] = ["down"]
    if p.evaluate("navigator.pdfViewerEnabled !== false && matchMedia('(pointer:fine)').matches"):
        p.locator("tr.ed .fi .btn").first.click(); p.wait_for_selector("dialog .up.bad:has-text('Could not open the file.')"); p.click("dialog .up.bad .btn"); p.wait_for_selector("dialog iframe"); p.click("dialog button:has-text('Close')"); e.until("!document.querySelector('dialog')")
    e.log.clear(); e.end()


@test
def other_pages(br):
    for opt, name in ((DESK, "desktop"), (PHONE, "phone"), (SMALL, "small")):
        for who, n in (("sales", 5), ("clerk", 6), ("admin", 6)):
            e = Env(br, who=who, opt=opt); assert e.p.locator(".sh-nav a").count() == n and e.p.locator(".sh-nav a.on").inner_text().strip() == "Contracts"
            over = e.p.evaluate("[...document.querySelectorAll('.sh-nav a')].filter(a => a.querySelector('span').getBoundingClientRect().width > a.getBoundingClientRect().width + 1).length"); assert not over, (name, who); e.fits(); e.end()
    for old in ("deals.html", "team.html"):
        e = Env(br, page=old); e.p.wait_for_url("**/contracts.html"); e.p.wait_for_selector("tr.r"); e.end()
    e = Env(br, page="home.html"); e.p.wait_for_selector(".p-row"); e.shot("9_home_anise", full=False); e.p.click("text=Add a contract made in Excel"); e.p.wait_for_selector("#form b:has-text('27-0011')")
    e.p.fill("#n-company", "HARBOR LABEL CO"); e.p.fill("#n-item", "Roller"); e.p.fill("#n-amount", "10"); e.p.click("#form .go"); e.p.wait_for_selector("#form.done")
    e.p.goto(BASE + "home.html"); e.p.click(".p-row:has-text('27-0011')"); e.p.wait_for_url("**/contracts.html#no=*"); e.p.wait_for_selector("tr.ed"); assert e.nos() == ["27-0011"], "a contract without a paper opens its row"; e.end()
    e = Env(br, who="agent"); e.p.wait_for_selector("#blocked:not([hidden])"); assert "Not available" in e.text("#blocked") and not e.p.locator("#main").is_visible() and "Contracts" not in " ".join(e.p.locator(".sh-nav a").all_inner_texts()); e.end()


@test
def trouble(br):
    e = Env(br, page=None); e.broken["ctr_list"] = ["down"]; e.p.goto(BASE + "contracts.html"); e.p.wait_for_selector("text=Could not load the contracts"); e.p.click("button:text-is('Try again')"); e.p.wait_for_selector("tr.r"); e.end()
    e = Env(br); p = e.p; e.open("27-0009"); assert not p.evaluate("window.__xss || 0")
    other("clerk", "27-0009", {"note": ""}, {"note": "<img src=x onerror=window.__xss=1>"}); e.f("Sales rep").locator("select").select_option("Wilson"); e.said("Sales rep", "Saved"); assert e.f("Notes").locator("textarea").input_value().startswith("<img") and not p.evaluate("window.__xss || 0"); e.end()


@test
def remove_and_put_back(br):
    for opt, name in BOTH:
        e = Env(br, opt=opt); p = e.p; e.open("27-0003"); p.click("text=Remove this contract"); p.wait_for_selector(".rm.ask b:has-text('Remove 27-0003, TROPIKA LABEL SDN BHD?')"); assert cells("27-0003")[6] == "Quotation Sent"; e.fits(); e.shot("10_remove_" + name, full=False)
        p.click("text=Keep it"); assert p.locator(".rm.ask").count() == 0; p.click("text=Remove this contract"); p.click("text=Yes, remove it"); p.wait_for_selector("#msg:has-text('27-0003, TROPIKA LABEL SDN BHD was removed.')"); assert "27-0003" not in e.nos() and cells("27-0003")[6] == "Cancelled"
        p.select_option("#f-st", "removed"); p.wait_for_selector("tr.g"); t = e.text("tr.g"); assert "27-0003" in t and "TROPIKA" in t and "Seller · 15/01/2027" in t, t; e.fits(); e.shot("11_removed_list_" + name, full=False)
        p.click("tr.g button"); p.wait_for_selector("tr.r.new[data-no='SEN/SC/NR/27-0003']"); assert cells("27-0003")[6] == "Quotation Sent" and "is back in the list" in e.text("#msg"); p.select_option("#f-st", "removed"); p.wait_for_selector("text=No contract was removed."); e.end()
    e = Env(br); p = e.p; e.open("27-0002"); p.click("text=Remove this contract"); p.wait_for_selector("text=It is signed. Only Max can cancel it."); e.shot("12_refused", full=False); e.end()
    e = Env(br, who="admin"); p = e.p; e.open("27-0002"); p.click("text=Cancel this contract"); p.wait_for_selector(".rm.ask b:has-text('Cancel 27-0002')"); p.click("text=Yes, cancel it"); assert cells("27-0002")[6] == "Closed (Won)", "not without a reason"
    p.fill(".rm input", "Customer closed"); e.shot("13_cancel_signed", full=False); p.click("text=Yes, cancel it"); p.wait_for_selector("tr.ed .pill:has-text('Cancelled')"); assert "Customer closed" in e.text("tr.ed") and cells("27-0002")[6] == "Cancelled" and "27-0002" in e.nos()
    p.click("text=Put this contract back"); p.wait_for_selector("tr.r.open .pill:has-text('Signed')"); assert cells("27-0002")[6] == "Closed (Won)"; e.end()


@test
def removed_meanwhile(br):
    e = Env(br); p = e.p; e.open("27-0003"); r = back("/post", dict(who="clerk", body=dict(action="ctr_remove", requestId="other-remove1", contractNo=SC + "27-0003", sure=True, was="quoted"))); assert r["ok"]
    e.f("Sales rep").locator("select").select_option("Wilson"); p.wait_for_selector("#msg:has-text('27-0003 was removed by Clerk on 15/01/2027')"); assert "27-0003" not in e.nos() and not p.locator("tr.ed").count() and cells("27-0003")[11] == "Max"; e.shot("14_removed_meanwhile", full=False); e.end()
    e = Env(br); p = e.p; e.open("27-0003"); p.click("text=Remove this contract"); p.wait_for_selector(".rm.ask"); e.broken["ctr_remove"] = ["lost"]; p.click("text=Yes, remove it"); p.wait_for_selector("text=Not sure if it was saved"); p.click(".rm button:has-text('Try again')"); p.wait_for_selector("#msg:has-text('was removed.')"); assert len([1 for x in back("/peek")["log"] if x[4] == "removed"]) == 1; e.end()


@test
def after_the_review(br):
    e = Env(br, page="contracts.html"); p = e.p; assert "Not sure if signed" in e.text("#box") and "Not marked" not in e.text("body")
    e.open("27-0003"); r = back("/post", dict(who="sales", body=dict(action="ctr_edit", requestId="own-00000001", contractNo=SC + "27-0003", was={"item": "Ceramic anilox roller"}, now={"item": "Mine"}))); other("clerk", "27-0003", {"item": "Mine"}, {"item": "Theirs"})
    u = back("/post", dict(who="sales", body=dict(action="ctr_undo", requestId="own-00000002", id=r["logId"]))); assert u["error"] == "Somebody changed it after you, so it was not undone."; e.end()
    back("/reset", dict(blank="27-0003")); e = Env(br, reset=False); p = e.p; e.open("27-0003"); s = e.f("Amount").locator("select"); assert s.input_value() == "" and s.locator("option").first.inner_text() == "Choose", "a row without a currency: nothing is made up"
    s.select_option("USD"); e.said("Amount", "Saved"); assert cells("27-0003")[4] == "USD" and s.locator("option").count() == 4; e.end()
    e = Env(br, who="admin"); p = e.p; r = back("/post", dict(who="sales", body=dict(action="ctr_add", requestId="own-00000003", number=SC + "27-0011", auto=True, date="2027-01-14", company="HARBOR LABEL CO", item="Roller", currency="USD", amount=10, status="quoted", rep="Max"))); assert r["ok"], r
    p.goto(BASE + "crm-c.html#customers"); p.wait_for_timeout(2500)
    with e.ctx.expect_page() as w:
        p.evaluate("openContractPDF('SEN/SC/NR/27-0011')")
    w.value.wait_for_url("**/contracts.html#no=*", wait_until="commit"); w.value.close()
    with e.ctx.expect_page() as w:
        p.evaluate("openContractPDF('SEN/SC/NR/27-0001')")
    w.value.wait_for_url("**/generator.html?preview=*", wait_until="commit"); w.value.close(); e.log.clear(); e.end()


import atexit
atexit.register(node.kill)
fails = []
with sync_playwright() as pw:
    for name in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
        br = pw.chromium.launch(channel="chrome") if name == "chromium" else getattr(pw, name).launch()
        for t in TESTS:
            if ONLY and t.__name__ not in ONLY:
                continue
            try:
                t(br); print("PASS", name, t.__name__, flush=True)
            except Exception:
                fails.append((name, t.__name__)); print("FAIL", name, t.__name__, flush=True); traceback.print_exc()
        br.close()
node.kill()
print("%d failed" % len(fails), fails); sys.exit(1 if fails else 0)
