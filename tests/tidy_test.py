"""Tests for CRM v2.80 (five tabs + More; the Inquiries list of people waiting) against a FAKE backend.
All customers are invented; nothing real is called.   Run:  python tests/tidy_test.py [screenshot_dir]"""
import glob, json, os, pathlib, re, sys, time, traceback

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import auth_f3_test as f3
from followday_test import CLIP, PHONE as PHONE0, XSS

SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
PHONE = dict(PHONE0, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
DESK = {"viewport": {"width": 1440, "height": 900}}
H, DAY = 3600e3, 86400e3
NOW = lambda: int(time.time() * 1000)
iso = lambda ms: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ms / 1000))


def person(n, name, days, group="lead", **k):
    t = NOW() - int(days * DAY)
    return dict(dict(id="L%d" % n, name=name, company="", country="India", want="要 6 色柔版机", said="What is the price for 6 colours?", channels=["WhatsApp"], ch="WhatsApp", group=group, state="open", since=t, last=t, at=0,
                     times=1, draft="Hi, thanks for asking. What labels do you print, and how wide?", draftZh="问他印什么标签、多宽", phone="9100000000%02d" % n, mail="", url="", refs=[]), **k)


def inq(no, customer, days, cat=False, **k):
    notes = dict(dict(customer=customer, machine="Sen FX-330", country="Malaysia", email="", tel="", source="Website catalogue" if cat else "Website", detail="", images=[]), **k)
    return dict(id="t_" + no, title=notes["machine"], customer=customer, contractNo=no, dueDate="", priority="normal", status="pending", notes=json.dumps(notes), createdAt=iso(NOW() - days * DAY), createdBy="website", completedAt="")


GMAIL, META = "https://mail.google.com/mail/#search/", "https://business.facebook.com/latest/inbox/messenger"
PEOPLE = lambda: [
    person(1, "Priya Sharma", 1, company="Rose Labels", times=2),
    person(2, "Mark Lim", 4, channels=["Website"], ch="Website", want="官网表单要报价", said="", phone="", mail="mark@lily.example", url=GMAIL + "mark%40lily.example", refs=["INQ-26-0101"], country="Malaysia"),
    person(3, "Ana Cruz", 2, channels=["Facebook"], ch="Facebook", phone="", url=META, country="Philippines", want="问模切机价钱", said="Hi po, how much is the die cutter?"),
    person(4, "Mr Tan", 6, "customer", company="Acme Labels", want="要买刮刀", said="Need doctor blade 2 rolls", country="Malaysia"),
    person(5, "Evil " + XSS, 3, "customer", company=XSS, want=XSS, said=XSS, draft="Hi " + XSS, draftZh=XSS, country=XSS),
    person(6, "Ravi", 2, "media", want="语音", said="", draft="", draftZh=""),
    person(7, "Lena", 3, "catalog", channels=["Website"], ch="Website", phone="", mail="lena@x.example", url=GMAIL + "lena%40x.example", refs=["INQ-26-0103"], want="下载了 FX-450", draft=""),
    person(8, "Joko", 9, state="replied", at=NOW() - 2 * int(DAY), country="Indonesia"),
]
TASKS = lambda: [inq("INQ-26-0101", "Lily Packaging", 4, email="mark@lily.example", detail="Need 4 colours"), inq("INQ-26-0102", "Bold Printing", 8, email="b@bold.example"),
                 inq("INQ-26-0103", "Lena", 3, cat=True, email="lena@x.example"), inq("INQ-26-0104", "Only Catalogue Co", 2, cat=True), inq("INQ-26-0105", "Manual " + XSS, 1, tel="012-3456789", detail=XSS)]
WEB = lambda: {"INQ-26-0101": dict(s="waiting", at=0), "INQ-26-0102": dict(s="replied", at=NOW() - 3 * int(DAY)), "INQ-26-0103": dict(s="aside", at=0)}


class Fake(f3.Fake):
    def __init__(self, people=PEOPLE, age=2 * H):
        super().__init__({})
        self.tasks, self.marks, self.sent, self.fail, self.get_fail, self.slow = TASKS(), {}, [], [], None, 0
        self.list = None if people is None else dict(readAt=NOW() - int(age), items=people(), web=WEB())

    def reply(self, method, action, q, b, kind, role):
        if action == "crm_getTasks":
            return dict(ok=True, tasks=self.tasks)
        if action == "crm_updateTask":
            next(t for t in self.tasks if t["id"] == b["id"]).update(b["updates"])
            return dict(ok=True)
        if not (action or "").startswith("crm_lead"):
            return super().reply(method, action, q, b, kind, role)
        if action == "crm_leads":
            if self.get_fail:
                return self.get_fail
            if kind == "session" and role == "sales":
                rep = {k: v["at"] for k, v in WEB().items() if v["s"] == "replied"}
                rep.update({k: m["at"] for k, m in self.marks.items() if m["s"] == "replied" and k[0] == "I"})
                return dict(ok=True, replied=rep)
            return dict(ok=True, list=self.list, marks=json.loads(json.dumps(self.marks))) if role == "admin" else dict(ok=False, code="FORBIDDEN", error="This action is not allowed for your account.")
        assert role == "admin" and action == "crm_leadMark" and b["keys"] and b["rid"], (role, b)
        self.sent.append((b["keys"], b["mark"]))
        if self.fail:
            return self.fail.pop(0)
        at = NOW()
        if all(self.marks.get(k, {}).get("s") == b["mark"] for k in b["keys"]):
            return dict(ok=True, already=True, at=self.marks[b["keys"][0]]["at"])
        self.marks.update({k: dict(s=b["mark"], at=at) for k in b["keys"]})
        return dict(ok=True, already=False, at=at)


class Env(f3.Env):
    def __init__(self, br, fake, ident="admin", phone=False, page="crm-c.html#snapshot", wait=True):
        f3.DESKTOP, keep = (PHONE if phone else DESK), f3.DESKTOP
        try:
            super().__init__(br, fake, ident)
        finally:
            f3.DESKTOP = keep
        self.ctx.add_init_script(CLIP + "window.__opened=[];window.open=function(u){__opened.push(u);return null};")
        self.page.set_default_timeout(15000)
        self.outside = []
        self.page.on("request", lambda r: self.outside.append(r.url) if re.search(r"jsdelivr|three", r.url) else None)
        self.page.goto(BASE + page)
        if wait:
            self.page.wait_for_selector("#customer-list .customer-item", state="attached")
            self.page.wait_for_timeout(500)

    def inq(self):
        self.page.evaluate("document.querySelector('.tab[data-tab=inquiries]').click()"); self.page.wait_for_timeout(300)
        return self

    def card(self, key):
        return self.page.locator('#inquiries-list .ld-c[data-k="%s"]' % key)

    def count(self):
        return self.page.inner_text("#inquiries-count")

    def names(self, head):   # the names under one heading, in order
        return self.page.evaluate("""h => { const out = []; let on = false; for (const e of document.getElementById('inquiries-list').children) {
            if (e.tagName === 'H2') on = e.textContent.startsWith(h);
            else if (e.tagName === 'DETAILS') { on = false; if (e.querySelector('summary').textContent.startsWith(h)) e.querySelectorAll('.ld-h b,.inquiry-customer').forEach(b => out.push(b.textContent.trim())); }
            else if (on) { const b = e.querySelector('.ld-h b,.inquiry-customer'); if (b) out.push(b.textContent.trim()); } } return out; }""", head)

    def end(self):
        bad = self.errors + self.csp() + self.outside
        assert not bad, bad
        assert not self.page.evaluate("window.__xss"), "XSS ran"
        assert self.page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "sideways scroll"
        self.close()

    def shot(self, name, full=False):
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True)
            self.page.evaluate("scrollTo(0,0)"); self.page.wait_for_timeout(100)
            self.page.screenshot(path=str(SHOTS / name), full_page=full)


TESTS = []
test = lambda f: TESTS.append(f) or f
PAGES = {"admin": ["deals", "users", "invoices"], "sales": ["deals"], "agent": []}


@test
def tabs_for_every_role(br):
    """v2.83: the old tabs are only for a device with the old access key; signed-in accounts have the shared menu (tests/home_test.py)"""
    keep = {k: list(v) for k, v in f3.PAGES_OF.items()}
    try:
        for ident, nav, more in [("legacy-admin", True, 4)]:
            who = "sales" if ident == "clerk" else ident
            if who in f3.PAGES_OF:
                f3.PAGES_OF[who] = [p for p in keep[who] if p != "invoices"] + (["invoices"] if nav else [])
            for phone in (False, True):
                e = Env(br, Fake(), who, phone)
                tabs = [t.strip() for t in e.page.evaluate("[...document.querySelectorAll('.tab-bar > *')].filter(x=>x.offsetParent).map(x=>x.innerText.replace(/[\\d—]+$/,'').replace(/[^\\w ]/g,''))")]
                tabs = [re.sub(r"\s*\d*$", "", t).strip() for t in tabs]
                deals = ["Deals"] if ident != "agent" else []
                assert tabs == ["Today"] + deals + ["Customers", "Inquiries"] + (["Invoices"] if nav else []) + ["More"], (ident, phone, tabs)
                e.page.click("#more-btn")
                got = e.page.evaluate("[...document.querySelectorAll('#more-menu .tab')].filter(x=>x.offsetParent).map(x=>x.dataset.tab)")
                assert got == ["target", "dashboard", "funnel", "reps"][:more], (ident, got)
                assert e.page.locator(".topbar a[href='invoices.html']").count() == 0
                m = e.page.evaluate("(r=>[r.left,innerWidth-r.right])(document.getElementById('more-menu').getBoundingClientRect())"); assert min(m) >= 0, ("menu off the screen", ident, phone, m)
                if ident in ("admin", "sales"):
                    e.shot("menu_%s_%s.png" % (ident, "phone" if phone else "desktop"))
                e.page.keyboard.press("Escape"); assert not e.page.is_visible("#more-menu")
                e.page.click("#more-btn"); e.page.click("#more-menu .tab[data-tab=dashboard]")
                assert not e.page.is_visible("#more-menu") and "Dashboard" in e.page.inner_text("#more-btn") and e.page.is_visible("#tab-dashboard")
                e.page.click(".tab[data-tab=crm]"); assert e.page.inner_text("#more-btn").strip() == "More"
                e.end()
    finally:
        f3.PAGES_OF.update(keep)


@test
def no_dead_clicks(br):
    """click everything visible on every tab, phone and desktop: something must happen or be possible, and nothing may break"""
    for phone in (False, True):
        e = Env(br, Fake(), "admin", phone)
        clicked = 0
        for t in ["snapshot", "crm", "inquiries", "target", "dashboard", "funnel", "reps"]:
            go = "document.querySelector('button.tab[data-tab=\"%s\"]').click()" % t
            e.page.evaluate(go); e.page.wait_for_timeout(300)
            if t == "crm":
                e.page.evaluate("[...document.querySelectorAll('.customer-item')].find(x=>/Bold/.test(x.textContent)).click()"); e.page.wait_for_timeout(500)
            n = e.page.evaluate("t=>[...document.querySelectorAll('#tab-'+t+' button,#tab-'+t+' a,#tab-'+t+' summary,#tab-'+t+' [onclick]')].filter(x=>x.offsetParent&&!x.disabled).length", t)
            for i in range(min(n, 70)):
                what = e.page.evaluate("""([t,i])=>{const x=[...document.querySelectorAll('#tab-'+t+' button,#tab-'+t+' a,#tab-'+t+' summary,#tab-'+t+' [onclick]')].filter(x=>x.offsetParent&&!x.disabled)[i];
                    if(!x)return null; const s=(x.getAttribute('onclick')||'')+(x.getAttribute('href')||''); if(x.tagName==='A'&&!x.getAttribute('onclick')){const h=x.getAttribute('href')||'';return /^(https:|tel:|\\.?\\/?[\\w-]+\\.html|#)/.test(h)&&h!=='#'?'link '+h:'DEAD '+x.outerHTML.slice(0,120);}
                    if(!x.getAttribute('onclick')&&x.tagName!=='SUMMARY'&&!x.onclick)return 'DEAD '+x.outerHTML.slice(0,120);
                    for(const m of s.matchAll(/data-tab=[^a-z]*([a-z0-9]+)/g))if(!document.querySelector('button.tab[data-tab="'+m[1]+'"]'))return 'DEAD tab '+m[1];
                    x.click();return 'ok '+s.slice(0,60);}""", [t, i])
                assert not (what or "").startswith("DEAD"), (t, what)
                clicked += 1
                e.page.wait_for_timeout(15)
                e.page.evaluate("closeModal()")
                if not e.page.evaluate("t=>document.getElementById('tab-'+t).classList.contains('active')", t):
                    e.page.evaluate(go)
            assert not e.errors, (t, e.errors[:3])
        assert clicked > 80, clicked
        assert e.page.evaluate("[...document.querySelectorAll('.tab-content.active')].length") == 1
        e.end()


@test
def gone_means_gone(br):
    for page in ("crm-c.html", "crm.html"):
        src = (f3.ROOT / page).read_text(encoding="utf-8")
        for w in ("jsdelivr", "importmap", "factory3d", "f3dOpen", 'data-tab="pipeline"', 'data-tab="tasks"', 'data-tab="packs"', 'id="tab-invoices"', "tasks-count", "pipeline-count"):
            assert w not in src, (page, w)
    for h in ("#pipeline", "#tasks", "#nonsense", '#"]x', ""):   # a part that is gone: the first screen
        e = Env(br, Fake(), page="crm-c.html" + h, wait=False); e.page.wait_for_url("**/home.html"); e.end()
        e = Env(br, Fake(), "legacy-admin", page="crm-c.html" + h); assert e.page.is_visible("#tab-snapshot"), h; e.end()
    for h, t in (("#inquiries", "inquiries"), ("#customers", "crm"), ("#funnel", "funnel")):
        e = Env(br, Fake(), page="crm-c.html" + h); assert e.page.is_visible("#tab-" + t) and (t != "inquiries" or e.card("L1").count() == 1), h; e.end()
    e = Env(br, Fake(), "sales", page="crm-c.html#reps"); assert e.page.is_visible("#tab-snapshot"); e.end()
    e = Env(br, Fake()); t = e.page.inner_text("#tab-snapshot"); assert "Tasks" not in t and "TASKS" not in t and "Waiting Inquiries" in t, t[:300]
    e.page.click("#tab-snapshot >> text=Open Inquiries"); assert e.page.is_visible("#tab-inquiries"); e.end()


@test
def the_list(br):
    for phone in (True, False):
        f = Fake(); e = Env(br, f, phone=phone)
        assert e.count() == "6", e.count()          # Priya, Mark, Ana, manual inquiry + two customers; not voice, catalogue or replied
        e.inq()
        new, cust = e.names("New enquiries"), e.names("Customers waiting")
        assert [n.split()[0] for n in new if "Manual" not in n] == ["Priya", "Ana", "Mark"] and any("Manual" in n for n in new) and len(new) == 4, new
        assert [n.split()[0] for n in cust] == ["Evil", "Mr"], cust
        assert [re.sub(r"^\W+", "", n) for n in e.names("Replied")] == ["Joko", "Bold Printing"] and e.names("Unclear") == ["Ravi"], (e.names("Replied"), e.names("Unclear"))
        assert len(e.names("Only downloaded")) == 2 and not e.page.is_visible('details[data-s=catalog] .ld-c') and not e.page.is_visible('details[data-s=aside] .ld-c')
        body = e.page.inner_text("#inquiries-list")
        assert body.count("INQ-26-0101") == 1 and "Lily Packaging" not in [n.strip() for n in new], "the website inquiry is shown once, inside Mark's card"
        heads = e.page.evaluate("[...document.querySelectorAll('#inquiries-list h2,#inquiries-list summary')].map(x=>x.textContent)")
        assert heads == ["New enquiries 4", "Customers waiting for you 2", "Replied 2", "Unclear, voice only or set aside 1", "Only downloaded a catalogue 2"], heads
        p = e.card("L1").inner_text()
        assert all(x in p for x in ("Rose Labels", "India", "WhatsApp", "Waiting 1 day", "6 colours", "What labels do you print")), p
        assert "late" not in e.card("L1").locator(".ld-w").get_attribute("class") and "late" not in e.card("L4").locator(".ld-w").get_attribute("class") and "Waiting" in e.card("L4").inner_text()   # v2.85: days without red
        assert "late" not in e.card("L8").locator(".ld-w").get_attribute("class") and "Replied" in e.card("L8").inner_text() and e.card("L8").get_by_role("button", name="Undo").count() == 0
        bold = e.page.locator(".inquiry-card", has_text="Bold Printing"); assert "overdue" not in bold.get_attribute("class") and "Replied" in bold.inner_text()
        wa = e.card("L1").locator("a.ld-b").get_attribute("href")
        assert wa.startswith("https://wa.me/910000000001?text=Hi" if phone else "https://web.whatsapp.com/send?phone=910000000001&text=Hi"), wa
        assert e.card("L2").locator("a.ld-b").inner_text() == "Open Gmail" and e.card("L3").locator("a.ld-b").inner_text() == "Open Meta inbox"
        e.card("L1").get_by_role("button", name="Copy").click(); e.page.wait_for_timeout(200)
        assert e.page.evaluate("__clip") == [dict(t=PEOPLE()[0]["draft"], inTap=True)] and not f.sent
        assert e.card("L1").locator("button").first.bounding_box()["height"] >= 46
        e.page.wait_for_timeout(3000)
        if SHOTS:
            f.list["items"] = [x for x in f.list["items"] if x["id"] != "L5"]; f.tasks = [t for t in f.tasks if "Manual" not in t["customer"]]
            e.page.evaluate("TASKS_STATE.tasks=TASKS_STATE.tasks.filter(t=>!/Manual/.test(t.customer));rebuildInquiriesFromTasks();leadsLoad()"); e.page.wait_for_timeout(400)
            e.shot("inquiries_%s.png" % ("phone" if phone else "desktop")); e.shot("inquiries_%s_full.png" % ("phone" if phone else "desktop"), True)
            e.page.evaluate("document.querySelector('.tab[data-tab=snapshot]').click()"); e.page.wait_for_timeout(200); e.shot("today_%s.png" % ("phone" if phone else "desktop"), True)
        e.end()


@test
def replied_not_a_lead_and_undo(br):
    f = Fake(); e = Env(br, f).inq()
    e.card("L1").get_by_role("button", name="Replied").dblclick(); e.page.wait_for_timeout(300)
    assert f.sent == [(["L1"], "replied")] and e.count() == "5" and "Priya Sharma" in e.names("Replied"), (f.sent, e.count())
    e.shot("after_replied_desktop.png")
    e.card("L1").get_by_role("button", name="Undo").click(); e.page.wait_for_timeout(300)
    assert e.count() == "6" and "Priya Sharma" in e.names("New enquiries") and f.marks["L1"]["s"] == "open"
    e.card("L2").get_by_role("button", name="Not a lead").click(); e.page.wait_for_timeout(300)
    assert f.sent[-1] == (["L2", "INQ-26-0101"], "notlead") and e.count() == "5" and "Mark Lim" in e.names("Unclear")
    e.page.locator(".ld-note").get_by_role("button", name="Undo").click(); e.page.wait_for_timeout(300)
    assert e.count() == "6" and e.page.locator(".ld-note").count() == 0
    m = e.page.locator(".inquiry-card", has_text="Manual"); m.get_by_role("button", name="Replied").click(); e.page.wait_for_timeout(300)
    assert f.sent[-1] == (["INQ-26-0105"], "replied") and e.count() == "5" and "Replied" in e.page.locator(".inquiry-card", has_text="Manual").inner_text()
    f.fail = [dict(ok=False, code="BUSY", error="The system is busy. Please try again.")]
    e.card("L3").get_by_role("button", name="Replied").click(); e.page.wait_for_timeout(300)
    assert e.count() == "5" and "Not saved" in e.page.inner_text("#toast") and e.card("L3").get_by_role("button", name="Replied").is_enabled()
    e.end()
    f.list["items"][3]["last"] = NOW() + 1000; f.marks["L4"] = dict(s="replied", at=NOW() - 5000)     # wrote again after the press
    e = Env(br, f).inq(); assert "Mr Tan" in e.names("Customers waiting") and e.count() == "5" and any("Manual" in n for n in e.names("Replied")); e.end()


@test
def two_devices_and_a_slow_reload(br):
    f = Fake(); a, b = Env(br, f).inq(), Env(br, f, phone=True).inq()
    a.card("L1").get_by_role("button", name="Replied").click(); b.card("L1").get_by_role("button", name="Replied").click(); a.page.wait_for_timeout(300)
    assert f.marks["L1"]["s"] == "replied" and len(f.sent) == 2 and a.count() == b.count() == "5"
    a.page.evaluate("""() => { const old = apiGet; let go; window.__go = () => go(); apiGet = async (x, p) => { const r = await old(x, p); if (x === 'crm_leads') await new Promise(y => { go = y; }); return r; }; leadsLoad(); }""")
    a.page.wait_for_timeout(300); a.card("L3").get_by_role("button", name="Replied").click(); a.page.wait_for_timeout(300); a.page.evaluate("__go()"); a.page.wait_for_timeout(200)
    assert a.count() == "4" and "Ana Cruz" in a.names("Replied"), "an answer from before the press does not take it away"
    a.end(); b.end()


@test
def list_missing_old_or_refused(br):
    e = Env(br, Fake(None)).inq(); t = e.page.inner_text("#inquiries-list")
    assert "yet" in t and e.count() == "3" and "Lily Packaging" in t, (e.count(), t[:200]); e.end()     # website and manual inquiries still work
    e = Env(br, Fake(age=41 * H)).inq(); assert "This list is old" in e.page.inner_text("#inquiries-list .ld-bad") and e.count() == "6"; e.end()
    e = Env(br, Fake(age=39 * H)).inq(); assert e.page.locator("#inquiries-list .ld-bad").count() == 0; e.end()
    f = Fake(); f.get_fail = dict(ok=False, code="SERVER", error="Something went wrong."); e = Env(br, f).inq()
    assert "Could not load" in e.page.inner_text("#inquiries-list") and "Bold Printing" in e.page.inner_text("#inquiries-list")
    f.get_fail = None; e.page.click("text=Try again"); e.page.wait_for_timeout(300); assert e.count() == "6"; e.end()
    f = Fake(); f.list.update(items=[], web={}); f.tasks = []; e = Env(br, f).inq(); assert "Nobody is waiting" in e.page.inner_text("#inquiries-list") and e.count() == "0"; e.end()


@test
def staff_see_only_their_part(br):
    f = Fake(); f.marks["INQ-26-0101"] = dict(s="replied", at=NOW()); e = Env(br, f, "sales").inq(); t = e.page.inner_text("#inquiries-list") + e.page.content()
    assert not re.search(r"Priya|Ana Cruz|Mr Tan|Ravi|Joko", t) and e.page.locator(".ld-c[data-k]").count() == 0
    assert e.page.locator("#inquiries-list button", has_text="Replied").count() == 0 and e.page.locator("#inquiries-list button", has_text="Not a lead").count() == 0
    assert sorted(re.sub(r"^\W+", "", n) for n in e.names("Replied")) == ["Bold Printing", "Lily Packaging"] and e.count() == "1"
    if SHOTS:
        e.page.evaluate("TASKS_STATE.tasks=TASKS_STATE.tasks.filter(t=>!/Manual/.test(t.customer));loadInquiries()"); e.page.wait_for_timeout(3500)
    e.shot("inquiries_staff_desktop.png"); e.end()
    f = Fake(); e = Env(br, f, "agent").inq(); assert not any(c["action"] == "crm_leads" for c in f.calls) and "Priya" not in e.page.content(); e.end()


@test
def inquiry_actions_still_work(br):
    f = Fake(); e = Env(br, f).inq()
    e.card("L2").get_by_role("button", name="Convert to quote").click(); e.page.wait_for_timeout(400)
    assert f.tasks[0]["status"] == "done" and "generator.html?customer=Lily" in e.page.evaluate("__opened[0]") and e.card("L2").count() == 0 and e.count() == "5"
    e.page.click('[data-inq-filter="converted"]'); assert "Lily Packaging" in e.page.inner_text("#inquiries-list")
    e.page.click('[data-inq-filter="all"]'); assert e.page.locator(".inquiry-card").count() == 5
    e.page.click('[data-inq-filter="pending"]'); e.page.fill("#inquiry-search", "doctor"); assert e.page.locator("#inquiries-list .ld-c[data-k]").count() == 1
    e.page.fill("#inquiry-search", ""); e.end()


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
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-1100:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
