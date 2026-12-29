"""Tests for several trade-in machines (generator v13.48), against a FAKE backend; every name is invented, nothing real is called.
Run:  python tests/tradein_test.py [screenshot_dir] [only=name]     FU_BROWSERS=chromium,webkit     BASE_REF=origin/main (the version to compare with)"""
import io, itertools, json, os, pathlib, subprocess, sys, tarfile, tempfile, traceback

from playwright.sync_api import sync_playwright

ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]
sys.argv = [a for a in sys.argv if not a.startswith("only=")]
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
sys.argv = sys.argv[:1]
import year_test as yt

PAGES = ("generator.html", "index.html?classic=1")
GRAB = """async (st) => {
  if (st) { loadStateJSON({files:[new File([JSON.stringify(st)], 's.json', {type:'application/json'})]}); await new Promise(r => setTimeout(r, 900)); }
  saveCurrentMachineToState(); updatePreview();
  const out = {paper: buildContractHTML(), terms: buildPayCondText(), state: JSON.stringify(state)};
  const B = window.Blob; window.Blob = function (p, o) { if (o && o.type === 'application/msword') out.word = p.join(''); return new B(p, o); };
  window.XLSX = {utils: {aoa_to_sheet: r => { out.excel = JSON.stringify(r.map(x => x.map(c => c && typeof c === 'object' ? c.v : c))); return {}; }, book_new: () => ({}), book_append_sheet() {}, encode_cell: () => 'A1', encode_range: () => 'A1'}, writeFile() {}};
  const ok = window.confirm; window.confirm = () => true;
  try { exportToWord(); } catch (e) { out.werr = String(e); }
  try { (typeof exportToExcel_v1331_ === 'function' ? exportToExcel_v1331_ : exportToExcel)(); } catch (e) { out.xerr = String(e); }
  window.Blob = B; window.confirm = ok; return out; }"""
TWO = [{"desc": "Shiki <b>PRO</b> 2008", "value": 20000}, {"desc": "Iwasaki LR3", "value": 15000.5}]


def open_(br, page, base=None, dev=yt.DESK):
    e = yt.Env(br, page=page, base=base, wait="#f-contract-no", dev=dev)
    # the C page asks before an export when something looks unusual: not what is tested here
    e.ctx.route("**/generator.html*", lambda rt: (lambda x: rt.fulfill(response=x, body=x.text().replace("guard('exportToWord');", "")))(rt.fetch()))
    e.page.reload(wait_until="domcontentloaded"); e.page.wait_for_selector("#f-contract-no", state="attached"); e.page.wait_for_timeout(1200); return e


def state(e, **k):
    s = json.loads(e.page.evaluate("JSON.stringify(state)"))
    s.update(contractNo=yt.SC + "26-9001", company="Test Co", currency="USD", **k)
    s["machines"][0].update(customTitle="New Sen FX-330", unitPrice=200000, unitQty=1, sellPrice=200000)
    return s


def rows(html):
    import re
    return [re.sub(r"<[^>]+>", "", " | ".join(re.findall(r"<td.*?</td>", r, re.S))).strip() for r in re.findall(r"<tr>.*?</tr>", html, re.S) if "~ " in r]


CASES = [dict(payCond=c, depositZero=z, tradeinDesc=d, tradeinValue=v, balanceLabel=b)
         for c, z, (d, v), b in itertools.product(("30/70", "full", "tradein"), (False, True), (("", 0), ("Old SMP-300", 12000), ("No value", 0), ("", 500)), ("", "Before Shipment"))]
TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def one_or_none_is_the_same_as_before(br):
    for page in PAGES:
        old, new = open_(br, page, OLD), open_(br, page)
        for parts in (False, True):
            for c in CASES:
                s = state(old, **c)
                if parts:
                    s["machines"][0].update(machineType="parts", partItems=[{"name": "Belt", "qty": 2, "price": 500, "unitPrice": 500}])
                a, b = old.page.evaluate(GRAB, s), new.page.evaluate(GRAB, s)
                assert a.get("word") and a.get("excel"), a.get("werr", "") + a.get("xerr", "")
                for k in a:
                    assert a[k] == b.get(k), (page, parts, c, k)
        s = state(old, tradeinDesc="Old one", tradeinValue=9000, installmentEnabled=True, installmentCount=3)
        assert old.page.evaluate(GRAB, s) == new.page.evaluate(GRAB, s)
        old.end(); new.end()


@test
def two_and_three_machines(br):
    for page, dev in itertools.product(PAGES, (yt.DESK, yt.PHONE)):
        e = open_(br, page, dev=dev); p = e.page
        p.evaluate(GRAB, state(e, payCond="30/70"))
        if dev is yt.PHONE:
            p.evaluate("document.getElementById('price-advanced').style.display='block'")
        put = lambda sel, v, i=0: p.locator(sel).nth(i).evaluate("(x, v) => { x.value = v; x.dispatchEvent(new Event('input', {bubbles:true})); }", v)
        put("#f-tradein-desc", TWO[0]["desc"]); put("#f-tradein-value", "20000")
        assert len([r for r in rows(p.evaluate("buildContractHTML()")) if "Trade-In" in r]) == 1 and "tradeins" not in json.loads(p.evaluate("JSON.stringify(state)"))
        p.evaluate("document.getElementById('tradein-add').click()")
        put(".ti-desc", TWO[1]["desc"]); put(".ti-value", "15000.5")
        g = p.evaluate(GRAB, None); r = rows(g["paper"])
        assert [x for x in r if "Trade-In" in x][0].endswith("20,000.00") and "15,000.50" in [x for x in r if "Trade-In" in x][1], r
        assert "Deposit" in r[-4] and "60,000.00" in r[-4] and "104,999.50" in r[-1], r                  # 200,000 - 60,000 - 35,000.50
        assert "<b>PRO" not in g["paper"] and g["word"].count("~ Trade-In :") == 2 and g["excel"].count("~ Trade-In :") == 2 and "104,999.50" in g["word"] and "104,999.50" in g["excel"]
        st = json.loads(g["state"]); assert st["tradeinValue"] == 35000.5 and st["tradeinDesc"] == "Shiki <b>PRO</b> 2008 + Iwasaki LR3" and len(st["tradeins"]) == 2
        assert "35,000.50" in p.text_content("#tradein-total") and "2 lines" in p.text_content("#tradein-total")
        put(".ti-value", ""); assert "(1 line on" in p.text_content("#tradein-total") and "without a value" in p.text_content("#tradein-total")
        put(".ti-value", "15000.5"); put(".ti-desc", ""); put("#f-tradein-desc", ""); assert "Type the machine names" in p.text_content("#tradein-total") and "~ Trade-In" not in p.evaluate("buildContractHTML()")
        put(".ti-desc", TWO[1]["desc"]); put("#f-tradein-desc", TWO[0]["desc"])
        p.evaluate("tiAdd_()"); put(".ti-desc", "Third", 1); put(".ti-value", "1000", 1)
        g3 = p.evaluate(GRAB, None); assert g3["paper"].count("~ Trade-In :") == 3 and "103,999.50" in g3["paper"]
        if SHOTS and page == PAGES[0]:
            SHOTS.mkdir(parents=True, exist_ok=True); p.evaluate("[...document.querySelectorAll('*')].filter(e => !e.children.length && e.textContent.trim() === 'Price').forEach(e => e.click()); try{switchTab('price')}catch(x){}; document.getElementById('price-advanced').style.display='block'; document.getElementById('tradein-add').scrollIntoView({block:'center'})")
            p.wait_for_timeout(800); p.screenshot(path=str(SHOTS / ("tradein_%s.png" % ("phone" if dev is yt.PHONE else "desk"))))
        # an empty extra line changes nothing; removing goes back to one
        p.evaluate("tiAdd_()"); assert p.evaluate(GRAB, None)["paper"] == g3["paper"]
        for _ in range(3):
            p.evaluate("document.querySelector('.ti-del').click()")
        st = json.loads(p.evaluate(GRAB, None)["state"]); assert "tradeins" not in st and st["tradeinValue"] == 20000, st.get("tradeins")
        e.end()


@test
def saved_and_opened_again(br):
    for page in PAGES:
        e = open_(br, page); p = e.page
        for c, z in itertools.product(("30/70", "full", "tradein"), (False, True)):
            s = state(e, payCond=c, depositZero=z, tradeins=TWO, tradeinDesc="Shiki <b>PRO</b> 2008 + Iwasaki LR3", tradeinValue=35000.5)
            g = p.evaluate(GRAB, s)
            assert g["paper"].count("~ Trade-In :") == g["word"].count("~ Trade-In :") == g["excel"].count("~ Trade-In :") == 2, (c, z)
            again = p.evaluate(GRAB, json.loads(g["state"])); assert again["paper"] == g["paper"] and json.loads(again["state"])["tradeins"] == TWO
            assert p.locator(".ti-row").count() == 1 and p.input_value("#f-tradein-desc") == TWO[0]["desc"]
        # the total changed without the list (an older page, a script): the total wins, the paper and the balance agree
        g = p.evaluate(GRAB, dict(s, tradeinValue=30000)); assert g["paper"].count("~ Trade-In :") == 1 and "30,000.00" in g["paper"] and "tradeins" not in json.loads(g["state"])
        for bad in ("x", [None, 1], [{"desc": "a"}, {"value": 2}], {}):
            assert p.evaluate(GRAB, dict(s, tradeins=bad))["paper"].count("~ Trade-In :") == 1
        # the next contract starts clean
        p.evaluate(GRAB, s); p.evaluate("newContract()"); p.wait_for_timeout(1500)
        st = json.loads(p.evaluate(GRAB, None)["state"]); assert not st.get("tradeins") and not st["tradeinDesc"] and p.locator(".ti-row").count() == 0
        p.evaluate(GRAB, s); p.evaluate(GRAB, state(e, tradeinDesc="Only one", tradeinValue=5)); assert p.locator(".ti-row").count() == 0
        e.end()


@test
def instalments_and_the_draft(br):
    for page in PAGES:
        e = open_(br, page); p = e.page
        s = state(e, payCond="30/70", tradeins=TWO, tradeinDesc="Shiki <b>PRO</b> 2008 + Iwasaki LR3", tradeinValue=35000.5, installmentEnabled=True, installmentCount=3)
        p.evaluate(GRAB, s); p.evaluate("document.getElementById('f-inst-start').value='2027-01-01'")
        assert abs(p.evaluate("instCalcRows_().reduce((t, x) => t + x.total, 0)") - 104999.5) < 0.02
        # first name emptied: the other machine is the only one left
        p.evaluate("(() => { for (const i of ['f-tradein-desc','f-tradein-value']) { document.getElementById(i).value=''; } })()")
        st = json.loads(p.evaluate(GRAB, None)["state"]); assert st["tradeinDesc"] == "Iwasaki LR3" and st["tradeinValue"] == 15000.5 and "tradeins" not in st
        e.end()


if __name__ == "__main__":
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ti_old_"))
    tarfile.open(fileobj=io.BytesIO(subprocess.run(["git", "archive", os.environ.get("BASE_REF", "origin/main")], cwd=yt.ROOT, capture_output=True, check=True).stdout)).extractall(tmp, filter="data")
    yt.BASE, OLD, bad = yt.f3.serve(yt.ROOT), yt.f3.serve(tmp), 0
    with sync_playwright() as pw:
        for name in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
            br = pw.chromium.launch(channel="chrome") if name == "chromium" else getattr(pw, name).launch()
            for t in [t for t in TESTS if not ONLY or t.__name__ in ONLY]:
                try:
                    t(br); print("  PASS %s %s" % (name, t.__name__), flush=True)
                except Exception:
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1500:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.stdout.flush(); os._exit(1 if bad else 0)
