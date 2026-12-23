"""Tests for "Copy = followed up" (crm.html v2.79) against a FAKE backend: the "Follow up today" card and Follow-up scripts > Copy.
All customers are invented; nothing real is called.   Run:  python tests/followday_test.py [screenshot_dir]"""
import datetime, glob, json, os, pathlib, sys, time, traceback

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import auth_f3_test as f3

SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}
DAY = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
XSS = "<img src=x onerror=\"window.__xss=1\">'\"&"
AT = DAY + "T03:32:00.000Z"      # 11:32 in Malaysia


def item(n, co, line, why, draft, zh, to, **k):
    return dict(dict(key="K%d" % n, customer=co, contractNo="SEN/SC/NR/26-90%02d" % n, line=line, why=why, draft=draft, zh=zh, to=to, warn=""), **k)


ITEMS = [
    item(1, "Acme Labels Sdn Bhd", "Acme Labels · Sen FX-330 · MYR 185,000（26-9001）", "报价发了，他说要问老板。21 天没谈了", "Hi Mr Tan,\nhas your boss seen the FX-330 quote? Which jobs will run on it first?", "老板看过 FX-330 的报价了吗？先印哪些产品？", "Mr Tan"),
    item(2, "Rose Printing", "Rose Printing · Sen SMP-320 · USD 98,000（26-9002）", "他要 6 色，问交期。18 天没谈了", "Hello Ms Lee, is 6 colours still what you need? I can check the delivery date for you.", "还是要 6 色吗？我帮你查交期", "Ms Lee"),
    item(3, "Lily Packaging", "Lily Packaging · 翻新 SHIKI PH-3525 模切机 · USD 41,500（26-9003）", "看过照片，没回。16 天没谈了", "Hi Mr Kumar, did the photos of the Shiki show what you wanted to see?", "照片够清楚吗？", "Mr Kumar", warn="提到了照片，先确认真的发过"),
    item(4, "Evil Co", "Evil " + XSS, XSS, "Hi " + XSS, XSS, XSS),
    item(5, "No Name Co", "No Name Co · Sen FX-350 · USD 120,000（26-9005）", "通讯录没有名字。15 天没谈了", "", "", ""),
]
CLIP = """window.__clip=[];window.__mode='ok';
Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText(t){const inTap=!!(window.event&&window.event.type==='click');
 if(window.__mode!=='ok')return Promise.reject(new DOMException('refused','NotAllowedError'));window.__clip.push({t,inTap});return Promise.resolve();}}});
document.execCommand=function(){return window.__mode==='old';};"""


class Fake(f3.Fake):
    def __init__(self, items=ITEMS):
        super().__init__({})
        self.items, self.rows, self.fail, self.sent = items, {}, [], []

    def reply(self, method, action, q, b, kind, role):
        if not (action or "").startswith("crm_fu"):
            return super().reply(method, action, q, b, kind, role)
        if role != "admin":
            return dict(ok=False, code="FORBIDDEN", error="This action is not allowed for your account.") if kind == "session" else dict(error="This action is not allowed for your account.")
        if action == "crm_fuDay":
            return dict(ok=True, date=DAY, list=None if self.items is None else dict(savedAt=AT, owe=[], items=[dict(x, done=self.rows.get(x["customer"])) for x in self.items]))
        self.sent.append((action, b))
        if self.fail:
            return self.fail.pop(0)
        if action == "crm_fuUndo":
            hit = [k for k, v in self.rows.items() if v["id"] == b["id"]]
            for k in hit:
                del self.rows[k]
            return dict(ok=True, already=not hit)
        co = next((x["customer"] for x in self.items or [] if x["key"] == b.get("key")), b.get("customer"))
        assert b["date"] == DAY and co and b["via"] == "CRM" and b["rid"], b
        old = self.rows.get(co)
        if old:
            return dict(old, ok=True, already=True)
        self.rows[co] = dict(id="fc_%s_%016d" % (DAY, len(self.sent)), at=AT, via="CRM")
        return dict(self.rows[co], ok=True, already=False)


class Env(f3.Env):
    def __init__(self, br, fake, ident="admin", phone=True, page="crm-c.html"):
        f3.DESKTOP, keep = (PHONE if phone else {"viewport": {"width": 1440, "height": 900}}), f3.DESKTOP
        try:
            super().__init__(br, fake, ident)
        finally:
            f3.DESKTOP = keep
        self.ctx.add_init_script(CLIP)
        self.page.set_default_timeout(15000)
        self.page.goto(BASE + page)
        self.page.wait_for_selector("#customer-list .customer-item", state="attached")
        self.page.wait_for_timeout(300)

    def row(self, n):
        return self.page.locator("#fu5 .fu5-i[data-k=K%d]" % n)

    def tap(self, loc):
        loc.scroll_into_view_if_needed()
        loc.click()
        self.page.wait_for_timeout(250)

    def clip(self):
        return self.page.evaluate("window.__clip")

    def end(self):
        bad = self.errors + self.csp()
        assert not bad, bad
        assert not self.page.evaluate("window.__xss"), "XSS ran"
        assert not any(c["token"] for c in self.fake.calls if c["kind"] == "session")
        self.close()

    def shot(self, name, full=False):
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(SHOTS / name), full_page=full)


TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def one_tap_copies_and_records(br):
    f = Fake(); e = Env(br, f)
    assert e.page.inner_text("#fu5 .fu5-h") .replace("\n", " ") == "Follow up today 5 of 5 left", e.page.inner_text("#fu5 .fu5-h")
    assert "21 天没谈了" in e.row(1).inner_text() and "has your boss seen" in e.row(1).inner_text() and "Send to Mr Tan" in e.row(1).inner_text()
    b = e.row(1).locator("button").bounding_box()
    assert b["height"] >= 48 and b["width"] > 250, b
    e.shot("crm_card_phone_before.png")
    e.tap(e.row(1).get_by_role("button", name="Copy"))
    assert e.clip() == [dict(t=ITEMS[0]["draft"], inTap=True)], e.clip()          # inside the tap, line break kept
    assert len(f.sent) == 1 and f.sent[0][1]["key"] == "K1"
    t = e.row(1).inner_text()
    assert "Followed up 11:32" in t and "Undo" in t and "4 of 5 left" in e.page.inner_text("#fu5 .fu5-h"), t
    e.page.wait_for_timeout(3200)
    e.page.evaluate("scrollTo(0,0)")
    e.shot("crm_card_phone.png")
    e.shot("crm_card_phone_full.png", True)
    e.tap(e.row(1).get_by_role("button", name="Copy again"))                      # copies, records nothing new
    assert len(e.clip()) == 2 and len(f.sent) == 1
    e.tap(e.row(1).get_by_role("button", name="Undo"))
    assert f.sent[-1][0] == "crm_fuUndo" and not f.rows and e.row(1).get_by_role("button", name="Copy").count() == 1
    assert e.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "sideways scroll"
    e.end()


@test
def double_tap_is_one_record(br):
    f = Fake(); e = Env(br, f)
    e.row(2).locator("button").dblclick()
    e.page.wait_for_timeout(400)
    assert [a for a, _ in f.sent] == ["crm_fuCopy"] and len(f.rows) == 1, f.sent
    e.end()


@test
def refused_clipboard_records_nothing(br):
    f = Fake(); e = Env(br, f)
    e.page.evaluate("window.__mode='no'")
    e.tap(e.row(2).get_by_role("button", name="Copy"))
    t = e.row(2).inner_text()
    assert "nothing was recorded" in t and not f.sent and "5 of 5 left" in e.page.inner_text("#fu5 .fu5-h"), t
    assert e.page.evaluate("(()=>{const a=document.activeElement;return a.tagName==='TEXTAREA'&&a.value.slice(a.selectionStart,a.selectionEnd)})()") == ITEMS[1]["draft"], "text not selected"
    e.shot("crm_card_phone_refused.png")
    e.page.evaluate("window.__mode='old'")                                          # the older way of copying works
    e.tap(e.row(2).get_by_role("button", name="Copy"))
    assert len(f.sent) == 1 and "Followed up" in e.row(2).inner_text()
    e.end()


@test
def not_recorded_is_said_and_retry_works(br):
    f = Fake(); e = Env(br, f)
    f.fail = [dict(ok=False, code="BUSY", error="The system is busy. Please try again.")]
    e.tap(e.row(1).get_by_role("button", name="Copy"))
    assert "Copied, but not recorded: The system is busy" in e.row(1).inner_text() and "5 of 5 left" in e.page.inner_text("#fu5 .fu5-h")
    e.shot("crm_card_phone_not_recorded.png")
    e.page.route("https://script.google.com/**", lambda r, q: r.abort("internetdisconnected") if q.method == "POST" else r.fallback())
    e.tap(e.row(1).get_by_role("button", name="Retry"))
    assert "Copied, but not recorded: no connection" in e.row(1).inner_text(), e.row(1).inner_text()
    e.page.unroute("https://script.google.com/**")
    e.tap(e.row(1).get_by_role("button", name="Retry"))
    assert "Followed up 11:32" in e.row(1).inner_text() and len(e.clip()) == 1
    rids = {b["rid"] for a, b in f.sent}
    assert len(rids) == 1, "Retry must send the same request id"
    f.fail = [dict(ok=False, code="BUSY", error="The system is busy. Please try again.")]
    e.tap(e.row(1).get_by_role("button", name="Undo"))
    assert "Followed up 11:32" in e.row(1).inner_text() and "Not undone" in e.page.inner_text("#toast")
    e.end()


@test
def jarvis_mark_shows_and_text_is_escaped(br):
    f = Fake(); f.rows["Rose Printing"] = dict(id="fc_x", at=AT, via="Jarvis"); e = Env(br, f)
    assert "Followed up 11:32 in Jarvis" in e.row(2).inner_text()
    assert XSS in e.row(4).inner_text() and "Check before sending: 提到了照片" in e.row(3).inner_text()
    assert e.row(5).locator("button").count() == 0 and "No message was written" in e.row(5).inner_text()
    f.rows["Lily Packaging"] = dict(id="fc_y", at=AT, via="Jarvis")                  # marked in Jarvis meanwhile
    e.page.evaluate("FU5.at=1;document.dispatchEvent(new Event('visibilitychange'))"); e.page.wait_for_timeout(300)
    assert "in Jarvis" in e.row(3).inner_text()
    e.end()


@test
def a_slow_reload_does_not_take_the_mark_away(br):
    f = Fake(); e = Env(br, f); held = []
    e.page.route("https://script.google.com/**", lambda r, q: held.append(r) if "crm_fuDay" in q.url else r.fallback())
    old = f.reply("GET", "crm_fuDay", {}, {}, "session", "admin")
    e.page.evaluate("void fu5Load()"); e.page.wait_for_timeout(150)
    e.tap(e.row(1).get_by_role("button", name="Copy"))
    held[0].fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(old)); e.page.wait_for_timeout(200)
    assert "Followed up" in e.row(1).inner_text()
    e.end()


@test
def no_list_empty_list_and_errors(br):
    for items, want in ((None, "No list yet today"), ([], "Nobody to follow up today")):
        e = Env(br, Fake(items)); assert want in e.page.inner_text("#fu5"), e.page.inner_text("#fu5"); e.end()
    e = Env(br, Fake()); e.page.route("https://script.google.com/**", lambda r, q: r.abort() if "crm_fuDay" in q.url else r.fallback())
    e.page.evaluate("fu5Load()"); e.page.wait_for_timeout(300)
    assert "Could not load the list" in e.page.inner_text("#fu5") and e.row(1).count() == 1
    e.end()


@test
def only_the_admin_sees_it(br):
    for who in ("sales", "agent", "legacy-agent"):
        f = Fake(); e = Env(br, f, who)
        assert not e.page.is_visible("#fu5"), who
        if who != "legacy-agent":
            assert not any((c["action"] or "").startswith("crm_fu") for c in f.calls), who
        co = e.page.evaluate("STATE.customers.find(c=>c.contracts.length).company")
        e.page.evaluate("c=>openScriptModal(c)", co); e.tap(e.page.locator("#modal-body button", has_text="Copy").first)
        assert len(e.clip()) == 1 and not f.sent and e.page.inner_text("#script-st-0") == "", who     # just copies, as before
        e.end()
    f = Fake(); e = Env(br, f, "legacy-admin"); assert e.row(1).count() == 1; e.tap(e.row(1).locator("button")); assert len(f.rows) == 1; e.end()


@test
def scripts_copy_records_for_that_customer(br):
    f = Fake(); e = Env(br, f, phone=False)
    e.page.evaluate("openScriptModal('Delta Pack Sdn Bhd')")
    text = e.page.inner_text("#script-text-0")
    e.tap(e.page.locator("#modal-body button", has_text="Copy").first)
    b = f.sent[0][1]
    assert e.clip() == [dict(t=text, inTap=True)] and b["customer"] == "Delta Pack Sdn Bhd" and b["contractNo"] == "SEN/SC/NR/26-9006" and "key" not in b, b
    assert "Followed up 11:32" in e.page.inner_text("#script-st-0"); e.shot("crm_script_desktop.png")
    e.tap(e.page.locator("#script-st-0 button")); assert not f.rows and "Undone" in e.page.inner_text("#script-st-0")
    f.fail = [dict(error="Server error, please try again.")]
    e.tap(e.page.locator("#modal-body button", has_text="Copy").first)
    assert "Copied, but not recorded" in e.page.inner_text("#script-st-0"); e.tap(e.page.locator("#script-st-0 button")); assert "Followed up" in e.page.inner_text("#script-st-0")
    n = len(f.sent); e.page.evaluate("window.__mode='no'"); e.tap(e.page.locator("#modal-body button", has_text="Copy").first)
    assert len(f.sent) == n and "nothing was recorded" in e.page.inner_text("#script-st-0") and e.page.evaluate("getSelection().toString()").strip() == text.strip()
    e.page.evaluate("window.__mode='ok';openScriptModal('Acme Labels Sdn Bhd')")                        # on today's list → the same record
    e.tap(e.page.locator("#modal-body button", has_text="Copy").first)
    assert f.sent[-1][1]["key"] == "K1"; e.page.evaluate("closeModal()"); assert "Followed up" in e.row(1).inner_text()
    e.end()


@test
def phone_numbers_and_lists_record_nothing(br):
    f = Fake(); e = Env(br, f, phone=False)
    e.page.evaluate("copyText('60123456789','Phone copied')")
    e.page.evaluate("copyPackContactsToClipboard()"); e.page.evaluate("copyPackForWhatsApp()"); e.page.wait_for_timeout(200)
    assert len(e.clip()) == 3 and not f.sent
    e.end()


@test
def classic_page_and_desktop(br):
    e = Env(br, Fake(), phone=False); e.page.evaluate("scrollTo(0,0)"); e.shot("crm_card_desktop.png"); e.end()
    f = Fake(); e = Env(br, f, page="crm.html?classic=1"); e.tap(e.row(1).locator("button")); assert "Followed up" in e.row(1).inner_text(); e.end()


if __name__ == "__main__":
    BASE, bad = f3.serve(f3.ROOT), 0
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
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-900:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
