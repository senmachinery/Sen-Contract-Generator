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



def book(path, sheets):
    import openpyxl
    w = openpyxl.Workbook(); w.remove(w.active)
    for name, rows in sheets:
        t = w.create_sheet(name)
        for r in rows:
            t.append(r)
    w.save(path); return str(path)


H = ["Code", "Date ", "Supplier", "Inv No.", "Particulars", "Model", "Serial No", "Mfg Year", "Colour", "Price USD/ SGD", "Rate", "Price (MYR)", "Custom Tax"]


@test
def out_to_excel_and_back(br):
    import openpyxl
    seed(); post("admin", action="stk_add", kind="machine", name="=1+1", code="@x", group="Onda", qty=1, cost=None, extra=dict(arrived="2024-05-01", serial="00123", price="USD 1,000.00 @ 4.2"))
    e = go(br, "clerk"); p = e.p; p.wait_for_selector(".it")
    with p.expect_download() as d:
        p.click("#xl-out")
    f = str(SHOTS / ("out_%s.xlsx" % br.browser_type.name)); d.value.save_as(f); assert d.value.suggested_filename == "Sen Labels - Stock List - 2027-01-15.xlsx", d.value.suggested_filename
    w = openpyxl.load_workbook(f); assert w.sheetnames == ["Machines", "Ink", "Spare parts"]; r = [[c.value for c in x] for x in w["Machines"].iter_rows()]; assert r[3][:6] == ["Code", "Group", "Particulars", "Model", "Qty", "Unit"] and "Price (MYR)" in r[3] and len(r) == 8, r
    x = [i for i in r if i[0] == "@x"][0]; assert x[2] == "=1+1" and x[6] == "00123" and x[9].strftime("%Y-%m-%d") == "2024-05-01" and w["Machines"].cell(5, 3).data_type == "s", x
    p.set_input_files("#file", f); p.wait_for_selector(".xl"); t = e.text(".xl"); assert "6 lines are the same" in t and "new" not in t and "different" not in t and "cannot" not in t and "not in this Excel" not in t, t; e.end()
    e = go(br, "sales"); p = e.p; p.wait_for_selector(".it"); assert not p.locator("#xl-in").is_visible()
    with p.expect_download() as d:
        p.click("#xl-out")
    d.value.save_as(f); t = str([[c.value for c in x] for s in openpyxl.load_workbook(f) for x in s.iter_rows()]); assert "SECRET" not in t and "44" not in t.replace("2044", "") and "Supplier" not in t and "MYR" not in t and "JB 900" in t, t; e.end()


@test
def in_from_excel(br):
    for opt, name in BOTH:
        seed(); f = book(SHOTS / ("in_%s_%s.xlsx" % (br.browser_type.name, name)), [
            ("Shiki", [["SEN LABELS MACHINERY SDN BHD"], [], ["STOCK LIST - SHIKI"], H, ["JB900", "01.02.2024", "New Sup", "I-9", "Shiki PC 30 <b>x</b>", "PC 30", 1354, "2009", 4, "USD 10,000.00", 4.4, 45000, None], ["JB 950", None, None, None, "Shiki PC 45", "PC 45", None, 2011, 5, None, None, "12,000.50", None], [], ["STOCK LIST - ONDA"], H, ["JB 901", None, None, None, "Onda 250", "OPM", None, "2009", "4", None, None, None, None], ["JB 901", None, None, None, "Onda again", None, None, None, None, None, None, None, None]]),
            ("UV Ink", [["No.", "Item", "Qty", "Unit"], [1, "UV ink Cyan", 9.5, "Kg"], [2, "UV ink Magenta", "3", "Kg"], [3, "UV ink Black", None, "Kg"], [None, "Total", 12.5, None]]),
            ("Vorey", [["Parts - Vorey VP-320 Digital Printing Machine"], ["No.", "Model", "Description", "Pcs", "B/F", "Stock Balance"], ["1.", "20.01.0003", "Toner", "Pcs", 16, 14], ["2.", None, "Drum", "Pcs", 11, 11]]),
            ("Sheet4", [["Description", "Qty"], ["Something", 2]]), ("Empty", [])])
        e = go(br, "clerk", opt); p = e.p; p.wait_for_selector(".it"); p.set_input_files("#file", f); p.wait_for_selector(".xl"); t = e.text(".xl")
        for x in ("4 new lines: add", "2 lines are different", "2 lines are the same", "1 line is in the CRM but not in this Excel", "2 lines cannot be used", "Please check what this is."):
            assert x in t, (x, t)
        p.evaluate("document.querySelectorAll('.xl details').forEach(d => { d.open = true; })")
        t = e.text(".xl"); assert "JB 901 Onda again is in the Excel twice" in t and "UV ink Black has no quantity" in t and "How many: 12.5 → 9.5" in t and "Cost: 44000 → 45000" in t and "Buying price: (empty) → USD 10,000.00 @ 4.4" in t and "JB 902" in t and "Spare parts: 20.01.0003 · Toner · 14 Pcs" in t, t
        e.shot("46_excel_" + name); e.fits() if name == "phone" else None; p.select_option(".xl .tb:has-text('Sheet4') select", ""); assert "3 new lines" in e.text(".xl") and "Save 7 lines" in e.text(".xl .acts"), e.text(".xl")
        p.click(".xl .ck:has-text('not in this Excel')"); assert "Save 8 lines" in e.text(".xl .acts"); p.click(".xl .btn.go"); p.wait_for_selector("#msg:has-text('Saved: 3 new, 2 changed, 2 checked, 1 gone.')"); e.shot("47_saved_" + name)
        r = {x["code"] or x["name"]: x for x in back("/key", dict(action="crm_stock_read"))["items"]}; a = r["JB 900"]; assert a["cost"] == 45000 and a["extra"]["arrived"] == "2024-02-01" and a["extra"]["serial"] == "1354" and r["JB 902"]["qty"] == 0 and r["JB 950"]["cost"] == 12000.5 and r["JB 950"]["group"] == "Shiki" and r["INK-C"]["qty"] == 9.5 and r["20.01.0003"]["group"].startswith("Vorey"), r
        p.on("dialog", lambda d: d.accept()) if False else None; p.evaluate("window.confirm = () => true"); p.click(".it .hd"); p.click(".it .hd"); p.reload(); p.wait_for_selector("#last:has-text('Last Excel: in_')"); p.evaluate("window.confirm = () => true"); p.click("text=Undo the whole upload"); p.wait_for_selector("#msg:has-text('8 lines are as before the upload.')"); assert not p.locator("#last").is_visible()
        r = {x["code"] or x["name"]: x for x in back("/key", dict(action="crm_stock_read"))["items"]}; assert r["JB 900"]["cost"] == 44000 and r["JB 902"]["qty"] == 1 and r["INK-C"]["qty"] == 12.5 and r["JB 950"]["state"] == "removed", r; e.end()



@test
def titles_between_and_gone_machines(br):
    seed(); e = go(br, "clerk"); p = e.p; p.wait_for_selector(".it"); i = p.evaluate("Auth.get('stk_list', {}).then(r => r.items.filter(x => x.code === 'JB 901')[0])"); post("admin", action="stk_move", id=i["id"], rev=i["rev"], dir="out", qty=1, text="sold")
    f = book(SHOTS / "titles.xlsx", [("Ink list", [["Item", "Code", "Qty"], ["UV ink Cyan", "INK-C", 12.5], ["INK - WATER"], ["Water ink Red", "W1", 4], ["Parts: small"], ["Tube", "T1", 2]]), ("Machines", [["Code", "Particulars", "Model"], ["JB 900", "Shiki PC 30 <b>x</b>", "PC 30"], ["JB 901", "Onda 250", "OPM 2"], ["JB 902", "Onda 250", "OPM"]]), ("Prices", [["a", "b"], ["c", "d"]])])
    p.set_input_files("#file", f); p.wait_for_selector(".xl"); p.evaluate("document.querySelectorAll('.xl details').forEach(d => { d.open = true; })"); t = e.text(".xl")
    for x in ("2 new lines", "Ink: W1 · Water ink Red · 4 Kg", "Spare parts: T1 · Tube · 2 Pcs", "1 line is different", "Model: OPM → OPM 2", "3 lines are the same", "1 machine is gone in the CRM but still in this Excel", "Prices: 2 lines were not read"):
        assert x in t, (x, t)
    assert "Back in stock" not in t, t; p.click(".xl .ck:has-text('still in this Excel')"); assert "Save 6 lines" in e.text(".xl .acts"), e.text(".xl .acts"); p.click(".xl .btn.go"); p.wait_for_selector("#msg:has-text('Saved: 2 new, 1 changed, 3 checked.')")
    r = {x["code"]: x for x in back("/key", dict(action="crm_stock_read"))["items"]}; assert r["JB 901"]["qty"] == 1 and r["JB 901"]["model"] == "OPM 2" and r["W1"]["kind"] == "ink" and r["T1"]["kind"] == "part", r; e.end()


@test
def wrong_files(br):
    seed(); e = go(br, "clerk"); p = e.p; p.wait_for_selector(".it"); f = SHOTS / "bad.xlsx"; f.write_text("no excel"); p.set_input_files("#file", str(f)); p.wait_for_selector("#msg:has-text('could not be read as an Excel workbook')")
    p.set_input_files("#file", book(SHOTS / "none.xlsx", [("A", [["Hello"], ["Name", "Phone"], ["x", 1]])])); p.wait_for_selector("#msg:has-text('No stock list was found')")
    p.set_input_files("#file", book(SHOTS / "one.xlsx", [("Ink", [["Item", "Qty"], ["Ink A", 1]])])); p.wait_for_selector(".xl"); e.broken["stk_excel"] = ["lost"]; p.click(".xl .btn.go"); p.wait_for_selector(".xl .st.bad:has-text('Not sure')"); p.click(".xl .btn.go"); p.wait_for_selector("#msg:has-text('Saved.')")
    r = back("/key", dict(action="crm_stock_read"))["items"]; assert len([x for x in r if x["name"] == "Ink A"]) == 1; e.end()


import atexit
atexit.register(node.kill)
RUNNER = pathlib.Path(__file__).with_name("proforma_test.py").read_text(encoding="utf-8")
exec(RUNNER[RUNNER.index("fails = []"):])
