"""Tests for the stock page (stock.html, stock.js), its line under More and its switch on Users, in real browsers against the REAL backend code in a fake Apps Script. Invented data only.

  CTR_BRIDGE=<folder>/contracts_bridge.js BACKEND_DIR=<backend folder>/ python tests/stock_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit
"""
import pathlib

exec(pathlib.Path(__file__).with_name("contracts_test.py").read_text(encoding="utf-8").split("TESTS = []")[0])   # the same server, bridge and Env
TESTS = []
test = lambda f: TESTS.append(f) or f
CLERK = "u000000000002"
N = [0]


def post(who, **b):
    N[0] += 1
    r = back("/post", dict(who=who, body=dict(dict(requestId="seed%06d" % N[0]), **b))); assert r.get("ok"), r
    return r


def seed(keeper=True):
    back("/reset", {})
    if keeper:
        post("admin", action="auth_update", uid=CLERK, canEditStock=True)
    for i in range(3):
        post("admin", action="stk_add", kind="machine", name="Shiki PC 30 <b>x</b>" if i == 0 else "Onda 250", model="PC 30" if i == 0 else "OPM", code="JB 90%d" % i, group="Shiki" if i == 0 else "Onda", qty=1, cost=44000 + i, extra=dict(year="2009", colours="4", supplier="SECRET-SUP"))
    post("admin", action="stk_add", kind="ink", name="UV ink Cyan", code="INK-C", unit="Kg", qty=12.5, cost=31.5, group="Ipuv", extra={})
    post("admin", action="stk_add", kind="part", name="Drum", code="", unit="Pcs", qty=11, cost=None, group="Vorey", extra={})


def go(br, who, opt=None, name="stock.html"):
    return Env(br, who=who, opt=opt, page=name, reset=False) if opt else Env(br, who=who, page=name, reset=False)


@test
def keeper_moves_stock(br):
    for opt, name in BOTH:
        seed(); e = go(br, "clerk", opt); p = e.p; p.wait_for_selector(".it"); assert p.locator(".it").count() == 3 and "Shiki PC 30 <b>x</b>" in e.text("#box") and "Machines (3)" in e.text("#kinds"), e.text("#box")
        e.shot("41_machines_" + name); p.click("#kinds button:has-text('Ink')"); p.wait_for_selector(".it:has-text('UV ink Cyan')"); assert "12.5 Kg" in e.text("#box"); p.click(".it .hd"); p.wait_for_selector(".lg b:has-text('Added')")
        p.click("text=− Out"); p.fill("[aria-label='How many']", "100"); p.fill("[aria-label='For whom']", "Tulip Label"); p.click(".mv .btn.go"); p.wait_for_selector(".mv .st.bad:has-text('Only 12.5 Kg')")
        p.fill("[aria-label='How many']", "2.5"); e.shot("42_out_" + name); p.keyboard.press("Enter"); p.wait_for_selector("#msg:has-text('UV ink Cyan: 10 Kg now.')"); p.wait_for_selector(".lg b:has-text('Out -2.5 → 10')"); assert "Tulip Label" in e.text(".lg"); e.shot("43_after_" + name)
        p.click("text=Undo"); p.click("text=Keep it"); p.click("text=Undo"); p.click("text=Yes, undo"); p.wait_for_selector("#msg:has-text('Undone.')"); p.wait_for_selector(".it:has-text('12.5')"); p.wait_for_selector(".lg .u:has-text('Out')"); assert p.locator(".lg button").count() == 1, e.text(".lg")
        p.click("text=Count"); p.fill("[aria-label='How many']", "0"); p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('0 Kg now')"); p.wait_for_selector(".empty"); p.select_option("#f-st", "none"); p.wait_for_selector(".it"); e.fits() if name == "phone" else None; e.end()


@test
def machine_leaves_and_comes_back(br):
    seed(); e = go(br, "clerk"); p = e.p; p.fill("#q", "jb 901"); p.wait_for_function if False else None; e.until("document.querySelectorAll('.it').length === 1"); p.click(".it .hd"); p.click("text=Sold or gone"); assert p.locator("[aria-label='How many']").count() == 0
    p.click(".mv .btn.go"); p.wait_for_selector(".st.bad:has-text('who it went to')"); p.fill("[aria-label='For whom']", "Sold to Rose Labels"); p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('gone')")
    p.select_option("#f-st", "none"); p.click(".it .hd") if not p.locator(".in").count() else None; p.wait_for_selector(".lg:has-text('Sold to Rose Labels')"); p.click("text=Back in stock"); p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('in stock')"); e.end()


@test
def add_and_edit(br):
    for opt, name in BOTH:
        seed(); e = go(br, "clerk", opt); p = e.p; p.click("#kinds button:has-text('Spare parts')"); p.click("#add"); p.click("#form .btn.go"); p.wait_for_selector("#form .st.bad"); p.fill("#form [aria-label='What is it']", "Fuser"); p.fill("#form [aria-label='How many']", "3"); p.fill("#form [aria-label='Cost in RM, each']", "1,250.50")
        e.shot("44_add_" + name); e.fits() if name == "phone" else None; p.click("#form .btn.go"); p.wait_for_selector("#msg:has-text('Added: Fuser.')"); p.wait_for_selector(".it:has-text('Fuser') .in"); assert "1,250.50" in e.text(".it:has-text('Fuser') .dt"), e.text("#box")
        p.click(".in .btn:has-text('Edit')"); p.fill(".mv [aria-label^=Note]", "shelf 3"); p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('Saved.')"); assert "shelf 3" in e.text(".in"); e.end()


@test
def everybody_else_only_looks(br):
    seed(); e = go(br, "sales"); p = e.p; p.wait_for_selector(".it"); t = e.text("main"); assert "RM" not in t and not p.locator("#add").is_visible(), t; p.click(".it .hd"); p.wait_for_selector(".lg b"); t = e.text("main")
    assert "SECRET" not in t and "44,0" not in t and p.locator(".in button").count() == 0, t; assert [o for o in p.locator("#f-st option").all_inner_texts()] == ["In stock", "Gone", "All"]; e.shot("45_others"); e.end()
    e = go(br, "agent"); p = e.p; p.wait_for_selector("#blocked:not([hidden])"); assert not p.locator("#main").is_visible(); e.end()


@test
def two_people_and_lost_answers(br):
    seed(); e = go(br, "clerk"); p = e.p; p.click("#kinds button:has-text('Spare parts')"); p.click(".it .hd"); p.click("text=+ In"); p.fill("[aria-label='How many']", "5")
    i = back("/post", dict(who="admin", body=dict(action="stk_add", kind="part", name="x", qty=1, requestId="probe00001")))["item"]; assert i["qty"] == 1
    lst = p.evaluate("Auth.get('stk_list', {}).then(r => r.items.filter(x => x.name === 'Drum')[0])"); post("admin", action="stk_move", id=lst["id"], rev=lst["rev"], dir="out", qty=1)
    p.fill("[aria-label=Note]", "typed"); p.click(".mv .btn.go"); p.wait_for_selector(".mv .st.bad:has-text('there are 10 Pcs now')"); assert p.input_value("[aria-label=Note]") == "typed"
    e.broken["stk_move"] = ["lost"]; p.click(".mv .btn.go"); p.wait_for_selector(".st.bad:has-text('Not sure if it was saved')"); p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('15 Pcs now')")
    p.click("text=− Out"); p.fill("[aria-label='How many']", "1,5"); p.click(".mv .btn.go"); p.wait_for_selector(".st.bad:has-text('write a number')"); p.fill("[aria-label='How many']", "1"); e.broken["stk_move"] = ["lost"]; p.click(".mv .btn.go"); p.wait_for_selector(".st.bad:has-text('Not sure')")
    p.fill("[aria-label='How many']", "3"); p.click(".mv .btn.go"); p.wait_for_selector(".mv .st.bad:has-text('there are 14 Pcs now')"); p.click("text=Cancel"); e.end()   # another number is another saving, and the first one is told


@test
def two_people_edit(br):
    seed(); e = go(br, "clerk"); p = e.p; p.click("#kinds button:has-text('Ink')"); p.click(".it .hd"); p.click(".in .btn:has-text('Edit')"); p.fill(".mv [aria-label=Model]", "X9")
    it = p.evaluate("Auth.get('stk_list', {}).then(r => r.items.filter(x => x.name === 'UV ink Cyan')[0])"); post("admin", action="stk_edit", id=it["id"], rev=it["rev"], name="UV ink Cyan", code="INK-C", group="Ipuv", model="", unit="Kg", note="", cost=40, extra={})
    p.click(".mv .btn.go"); p.wait_for_selector(".mv .st.bad:has-text('What you typed is still here')"); assert p.input_value(".mv [aria-label=Model]") == "X9" and p.input_value(".mv [aria-label='Cost in RM, each']") == "40"
    p.click(".mv .btn.go"); p.wait_for_selector("#msg:has-text('Saved.')"); t = e.text(".it .dt"); assert "X9" in t and "40.00" in t, t; e.end()


@test
def removed_and_put_back(br):
    seed(); e = go(br, "clerk"); p = e.p; p.click("#kinds button:has-text('Spare parts')"); p.click(".it .hd"); p.click("text=Remove this line"); p.fill("[aria-label=Why]", "typed twice"); p.click(".mv .btn.k"); p.wait_for_selector("#msg:has-text('Removed.')"); p.select_option("#f-st", "removed")
    p.click(".it .hd"); assert p.locator(".in .btn").count() == 1; p.click("text=Put back in the list"); p.wait_for_selector("#msg:has-text('Back in the list.')"); p.wait_for_selector(".it:has-text('11 Pcs')"); e.end()


@test
def first_list_is_checked(br):
    seed(); r = back("/key", dict(action="crm_stockImport", items=[dict(kind="machine", name="Iwasaki LR25", code="JB 950", group="Iwasaki", qty=1, cost=82666, extra=dict(year="1999"))])); assert r.get("added") == 1, r
    e = go(br, "clerk"); p = e.p; p.wait_for_selector(".cnt:has-text('1 not checked yet')"); p.select_option("#f-st", "check"); e.until("document.querySelectorAll('.it').length === 1"); p.click(".it .hd"); p.click("text=Checked, this is right"); p.wait_for_selector(".empty"); assert "not checked" not in e.text(".cnt"); e.end()


@test
def ways_in(br):
    seed(keeper=False); e = go(br, "sales", name="more.html"); p = e.p; p.click("text=Machines, ink and spare parts"); p.wait_for_selector(".it"); e.end()
    e = go(br, "agent", name="more.html"); e.p.wait_for_timeout(2500); assert "spare parts" not in e.text("main"), e.text("main"); print("     agent sees:", e.text("main")[:160].replace(chr(10), " | ")); e.end()


import atexit
atexit.register(node.kill)
RUNNER = pathlib.Path(__file__).with_name("proforma_test.py").read_text(encoding="utf-8")
exec(RUNNER[RUNNER.index("fails = []"):])
