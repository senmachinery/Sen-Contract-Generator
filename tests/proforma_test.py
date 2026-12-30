"""Tests for the proforma page (proforma.html, proforma.js) and its ways in, in real browsers against the REAL backend code running in a fake Apps Script. Everything is invented; nothing real is called.

  CTR_BRIDGE=<folder>/contracts_bridge.js BACKEND_DIR=<backend folder>/ python tests/proforma_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit
"""
import pathlib

exec(pathlib.Path(__file__).with_name("contracts_test.py").read_text(encoding="utf-8").split("TESTS = []")[0])   # the same server, bridge and Env
TESTS = []
test = lambda f: TESTS.append(f) or f
HOLD = "(ms) => { const f = window.fetch; window.fetch = (u, i) => i && String(i.body).includes('pi_save') ? new Promise(r => setTimeout(r, ms)).then(() => f(u, i)) : f(u, i); }"


def made():
    return back("/peek")["proformas"][1:]


@test
def from_a_contract(br):
    for opt, name in BOTH:
        e = Env(br, who="clerk", opt=opt, page="proforma.html"); p = e.p; p.wait_for_selector("text=None yet."); p.fill("#view input[type=search]", "harbor"); p.wait_for_selector(".hit"); assert p.locator(".hit").count() == 1; e.fits(); e.shot("30_choose_" + name, full=False)
        p.click(".hit"); p.wait_for_selector(".pay label.on:has-text('Deposit 25%')"); t = e.text("#paper-box"); assert "(when saved)" in t and "USD 25,000.00" in t and "secret" in t and "80000798" not in t, t
        assert p.locator(".pay label").count() == 4 and "Balance" in e.text(".pay"), e.text(".pay"); e.fits() if name == "phone" else None; e.shot("31_form_" + name)
        p.fill("#p-addr", "1 Quay Road\nManila"); p.fill("#p-attn", "Mr Test"); p.evaluate(HOLD, 700); p.click(".btn.go"); p.wait_for_selector("button:has-text('Saving')"); assert p.locator("#p-addr").is_disabled()
        p.wait_for_selector("h2:has-text('Saved: Proforma 27-0001')"); p.wait_for_selector(".bk img[src^='blob:']"); t = e.text("#paper-box")
        for w in ("27-0001", "15-01-2027", "SEN/SC/NR/27-0001", "HARBOR LABEL CO", "1 Quay Road", "Mr Test", "New Sen FX-330", "DEPOSIT 25% : TO T/T", "25,000.00", "100,000.00", "800007984740", "CIBBMYKL", "CIF Manila", "EXCLUDE BANK CHARGES"):
            assert w in t, (w, t)
        assert "SECRET" not in t and p.title() == "Sen Labels - HARBOR LABEL CO - Proforma Invoice 27-0001", p.title(); e.shot("32_saved_" + name)
        if br.browser_type.name == "chromium":
            f = SHOTS / ("pi_%s.pdf" % name); p.pdf(path=str(f), prefer_css_page_size=True, print_background=True); import fitz
            d = fitz.open(str(f)); assert len(d) == 1, len(d); x = d[0].get_text(); assert "PROFORMA" in x and "800007984740" in x and "Save as PDF" not in x and "Home" not in x; d[0].get_pixmap(dpi=80).save(str(SHOTS / ("pi_%s.png" % name)))
        p.evaluate("window.print = () => { window.__p = 1; }"); p.click("text=Save as PDF"); assert p.evaluate("window.__p") == 1
        p.click("text=Make another"); p.wait_for_selector(".li:has-text('27-0001')"); p.click(".li"); p.wait_for_selector("h2:has-text('Proforma 27-0001')"); assert "Mr Test" in e.text("#paper-box"); assert len(made()) == 1; e.end()


@test
def balance_other_and_again(br):
    e = Env(br, page=None); p = e.p; p.goto(BASE + "proforma.html#no=" + "SEN%2FSC%2FNR%2F27-0001"); p.wait_for_selector(".pay label"); p.click(".pay label:has-text('Balance')"); assert "BALANCE : TO T/T" in e.text("#paper-box") and "75,000.00" in e.text(".tot")
    p.click(".pay .oth"); p.keyboard.type("120000"); p.click(".btn.go"); p.wait_for_selector(".say:has-text('cannot be more than USD 100,000.00')"); assert not e.count("pi_save")
    p.fill(".oth", "10,000"); assert "PART PAYMENT : TO T/T" in e.text("#paper-box"); e.broken["pi_save"] = ["lost"]; p.click(".btn.go"); p.wait_for_selector(".say:has-text('Not sure if it was saved')"); assert p.locator("#p-addr").is_disabled(); e.shot("33_not_sure", full=False)
    p.click(".btn.go"); p.wait_for_selector("h2:has-text('Proforma 27-0001')"); assert len(made()) == 1 and "10,000.00" in e.text(".tot"), "never made twice"
    p.goto(BASE + "home.html"); p.goto(BASE + "proforma.html#no=SEN%2FSC%2FNR%2F27-0001"); p.wait_for_selector("text=Already made for this contract"); p.click(".btn.go"); p.wait_for_selector("h2:has-text('Proforma 27-0001-2')"); e.end()


@test
def without_a_contract(br):
    for opt, name in BOTH:
        e = Env(br, who="clerk", opt=opt, page="proforma.html"); p = e.p; p.click("text=Make one without a contract"); p.click(".btn.go"); p.wait_for_selector(".say:has-text('enter the customer')")
        p.fill("#p-customer", "KIRANA PACK"); p.locator("#p-customer").blur(); e.until("document.querySelector('#p-addr').value === 'secret address'"); p.fill("[aria-label=Item]", "Blade <b>x</b>"); p.fill("[aria-label=Quantity]", "4"); p.fill("[aria-label='Unit price']", "1,250.50")
        p.click("text=Add another item"); p.locator("[aria-label=Item]").nth(1).fill("Lamp"); p.click(".btn.go"); p.wait_for_selector(".say:has-text('price of item 2')"); p.locator("[aria-label='Unit price']").nth(1).fill("98"); p.select_option("#p-currency", "SGD"); assert "SGD 5,100.00" in e.text(".pay"); e.fits() if name == "phone" else None; e.shot("34_parts_" + name)
        p.click(".btn.go"); p.wait_for_selector("h2:has-text('Proforma PI27-0001')"); t = e.text("#paper-box"); assert "800014193602" in t and "Blade <b>x</b>" in t and "5,002.00" in t and "CONTRACT :" not in t, t; e.end()


@test
def refused(br):
    e = Env(br, page=None); p = e.p; p.goto(BASE + "proforma.html#no=SEN%2FSC%2FNR%2F27-0009"); p.wait_for_selector("#msg:has-text('This contract is lost')"); e.end()
    e = Env(br, page=None); p = e.p; p.goto(BASE + "proforma.html#no=SEN%2FSC%2FNR%2F27-0003"); p.wait_for_selector(".pay label"); assert "are not shown" in e.text("#view") and "Full payment" in e.text(".pay")
    r = back("/post", dict(who="sales", body=dict(action="ctr_edit", requestId="chg-000001", contractNo=SC + "27-0003", was={"amount": 3250, "currency": "MYR"}, now={"amount": 4000, "currency": "MYR"}))); assert r["ok"], r
    p.click(".btn.go"); p.wait_for_selector("text=changed meanwhile"); p.click("text=Read the contract again"); p.wait_for_selector(".pay label:has-text('4,000.00')"); e.end()
    e = Env(br, who="agent", page="proforma.html"); p = e.p; p.wait_for_selector("#blocked:not([hidden])"); assert not p.locator("#main").is_visible(); e.end()
    back("/reset", {}); back("/nostamp", {}); e = Env(br, page="proforma.html", reset=False); p = e.p; p.fill("#view input[type=search]", "harbor"); p.click(".hit"); p.click(".btn.go"); p.wait_for_selector("text=The company stamp is missing"); assert p.locator("button:has-text('Save as PDF')").is_enabled(); e.end()


@test
def ways_in(br):
    e = Env(br); p = e.p; e.open("27-0003"); assert p.locator("tr.ed a:has-text('Proforma invoice')").get_attribute("href").endswith("27-0003"); e.open("27-0009"); assert not p.locator("tr.ed a:has-text('Proforma invoice')").count(); e.end()
    pdf = "JVBERi0xLjQgeA=="   # signed, no day of signing known: the signed copy puts it on Ms Chong's list
    for opt, name in BOTH:
        back("/reset", {}); r = back("/post", dict(who="sales", body=dict(action="ctr_file", requestId="file-000001", contractNo=SC + "27-0006", name="a.pdf", base64=pdf))); assert r["ok"], r
        e = Env(br, who="clerk", opt=opt, page="invoices.html", reset=False); p = e.p; p.wait_for_selector("#e-todo details[open] .li:has-text('27-0006')"); assert "15/01/2027" in e.text("#e-todo .li:has-text('27-0006')"), e.text("#e-todo"); e.fits(); e.shot("35_invoices_" + name, full=False)
        p.locator("#e-todo .li", has_text="27-0006").locator("text=Proforma").click(); p.wait_for_url("**/proforma.html*"); p.wait_for_selector(".pay label"); assert "ZEPHYRA" in e.text("#view"); e.log.clear(); e.end()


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
