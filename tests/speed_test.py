"""The last lists first, the newest right after (auth.js v1.2, shell.js v1.3, crm-c.html v2.87) against a FAKE backend that answers as slowly as the real one. Invented data.
Run:  python tests/speed_test.py [only=name]        FU_BROWSERS=chromium,webkit"""
import base64, copy, glob, gzip, json, os, sys, time, traceback

from playwright.sync_api import sync_playwright

ONLY = [a[5:] for a in sys.argv if a.startswith("only=")]; sys.argv = sys.argv[:1]
import auth_f3_test as f3
import calm_test as ct

fd = ct.fd
DELAY = dict(crm_getAllContracts=4200, crm_getTasks=3500, crm_getFollowups=3500, customerDB=2700, crm_getInvoices=6000, inv_list=6000, crm_snap=1200, auth_me=1500)
SLOW = """(()=>{const D=%s,F=window.fetch.bind(window);window.fetch=(u,i)=>{const s=String(u&&u.url||u),m=/[?&]action=([a-zA-Z_]+)/.exec(s);let d=m&&D[m[1]]||0;if(/customer=/.test(s))d=300;
  if(!/script\\.google/.test(s))return F(u,i);return F(u,i).then(r=>new Promise(ok=>setTimeout(()=>ok(r),d)))}})();""" % json.dumps(DELAY)
GROUPS = ["crm_getAllContracts", "crm_getTasks", "crm_getFollowups", "customerDB", "crm_getInvoices", "inv_list", "ctr_list"]


class Fake(ct.Fake):
    def __init__(self):
        super().__init__(); self.seen, self.asked, self.extra, self.fail, self.inv = {}, [], [], set(), copy.deepcopy(ct.ht.INVOICES)

    def reply(self, method, action, q, b, kind, role):
        self.asked.append(action)
        if action == "crm_snap":
            return dict(ok=True, lists={n: dict(at=1, z=base64.b64encode(gzip.compress(self.seen[n].encode())).decode()) for n in q["lists"].split(",") if n in self.seen})
        if action in self.fail:
            return dict(ok=False, error="The system is busy")
        if action == "crm_getAllContracts":
            return dict(ok=True, contracts=[dict(c) for c in ct.CONTRACTS] + self.extra)
        return super().reply(method, action, q, b, kind, role)

    def remember(self):   # what the account saw in an earlier visit
        for a in GROUPS:
            r = self.reply("GET", a, {}, {}, "session", "admin")
            if r and r.get("ok") is not False:
                self.seen[a] = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
        self.asked = []


class Env(ct.Env):
    def __init__(self, br, fake, page, wait, phone=False):
        self.first = (page, wait); self.skip = True
        super().__init__(br, fake, "admin", phone=phone, page=page, wait=wait)

    def go(self, page, wait):
        if self.skip:
            self.ctx.add_init_script(SLOW); self.skip = False
        t = time.time(); self.page.goto(fd.BASE + page); self.page.wait_for_selector(wait, state="attached"); self.took = time.time() - t

    def until(self, js, ms):   # wait_for_function needs eval, which the pages forbid
        end = time.time() + ms / 1000
        while not self.page.evaluate("!!(" + js + ")"):
            assert time.time() < end, "waited too long: " + js
            self.page.wait_for_timeout(60)

    def names(self):
        return self.page.evaluate("STATE.customers.map(c=>c.company)")


ROW = "#customer-list .customer-item, #customer-list [onclick*=selectCustomer]"
CRM = "crm-c.html#customers"
new = lambda: ct.con("27-0099", "Brand New Label", "New Sen FX-330", "MYR", 5000, days=0)


def first_visit_waits_as_before(br):
    f = Fake(); e = Env(br, f, CRM, ROW); assert e.took > 3.5, e.took; print("     nothing kept: %.1f s" % e.took); e.close()


def backend_copy_first_then_newest(br):
    f = Fake(); f.remember(); f.extra = [new()]; e = Env(br, f, CRM, ROW); print("     copy of the backend: %.1f s" % e.took)
    assert e.took < 3, e.took; assert "Brand New Label" not in e.names(); assert "Updating" in e.page.inner_text("#refresh-btn")
    e.until("STATE.customers.some(c=>c.company==='Brand New Label')", 9000); e.until("!document.getElementById('refresh-btn').disabled", 9000)
    assert f.asked.count("crm_getAllContracts") == 1 and f.asked.count("crm_getTasks") == 1, f.asked
    bad = e.errors + e.csp(); assert not bad, bad; e.close()


def same_lists_are_not_drawn_again(br):
    f = Fake(); f.remember(); e = Env(br, f, CRM, ROW); e.page.evaluate("()=>{const r=renderCustomerList;window.__n=0;renderCustomerList=function(){window.__n++;return r.apply(this,arguments)}}")
    e.until("!document.getElementById('refresh-btn').disabled", 9000); assert e.page.evaluate("window.__n") == 0, e.page.evaluate("window.__n"); e.close()


def this_tab_is_instant(br):
    f = Fake(); e = Env(br, f, CRM, ROW); e.until("!document.getElementById('refresh-btn').disabled", 9000); e.page.wait_for_timeout(800)
    e.go("more.html", "h1"); f.extra = [new()]; e.go(CRM, ROW); print("     same tab: %.1f s" % e.took); assert e.took < 1.5, e.took
    e.until("STATE.customers.some(c=>c.company==='Brand New Label')", 9000); e.close()


def saving_meanwhile_asks_again(br):
    f = Fake(); f.remember(); e = Env(br, f, CRM, ROW); e.page.evaluate("apiPost('crm_addTask',{title:'x'})"); e.page.wait_for_timeout(300); f.extra = [new()]
    e.until("!document.getElementById('refresh-btn').disabled", 20000)
    assert "Brand New Label" in e.names() and f.asked.count("crm_getAllContracts") == 2, f.asked
    e.page.evaluate("Auth.post('crm_addTask',{title:'y'})"); e.page.wait_for_timeout(600); assert e.page.evaluate("Object.keys(sessionStorage).filter(k=>k.startsWith('sen_q_')).length") == 0; e.close()


def open_customer_and_typing(br):
    f = Fake(); f.remember(); f.extra = [ct.con("27-0098", "Big Label", "New Sen FX-450", "MYR", 7777, days=0)]; e = Env(br, f, CRM, ROW)
    e.page.evaluate("selectCustomer('Big Label')"); e.page.wait_for_selector("#customer-detail h2"); e.until("INVOICES_STATE.loaded", 9000); e.page.wait_for_timeout(200); e.page.evaluate("()=>{const t=document.createElement('textarea');t.id='zz';document.getElementById('customer-detail').appendChild(t);t.value='typed'}")
    e.until("!document.getElementById('refresh-btn').disabled", 9000); assert e.page.evaluate("(document.getElementById('zz')||{}).value") == "typed"; e.close()
    f = Fake(); f.remember(); f.extra = [ct.con("27-0098", "Big Label", "New Sen FX-450", "MYR", 7777, days=0)]; e = Env(br, f, CRM, ROW)
    e.page.evaluate("selectCustomer('Big Label')"); e.page.wait_for_selector("#customer-detail h2"); e.until("document.getElementById('customer-detail').innerText.includes('27-0098')", 9000); e.close()


def newest_fails_old_stays(br):
    f = Fake(); f.remember(); f.fail = {"crm_getAllContracts", "crm_getFollowups"}; e = Env(br, f, CRM, ROW); n = len(e.names())
    e.until("!document.getElementById('refresh-btn').disabled", 15000); assert len(e.names()) == n and "Full contract list" in e.page.inner_text("body"), e.names(); e.close()


def invoices_page(br):
    f = Fake(); f.remember(); assert "inv_list" in f.seen; e = Env(br, f, "invoices.html", "#parts")
    t = time.time(); e.page.evaluate("document.querySelector('#parts [data-p=list]').click()"); e.page.wait_for_selector("#l-box table", timeout=12000); print("     invoice list: %.1f s" % (time.time() - t)); assert time.time() - t < 4.5
    e.page.evaluate("()=>{const r=document.createElement('tr');r.className='link';r.innerHTML='<td><input id=zz></td>';document.querySelector('#l-box tbody, #l-box table').appendChild(r)}"); n = f.inv
    e.page.wait_for_timeout(6500); assert e.page.locator("#zz").count() == 1; bad = e.errors + e.csp(); assert not bad, bad; e.close()


def changed_account_is_opened_again(br):
    f = Fake(); e = Env(br, f, "more.html", "h1"); e.page.wait_for_timeout(2500); e.page.evaluate("()=>{const k='sen_pages',p=JSON.parse(sessionStorage.getItem(k));p.push('made-up');sessionStorage.setItem(k,JSON.stringify(p))}")
    f.asked = []; e.go("home.html", "h1, h2"); e.page.wait_for_timeout(4500); assert f.asked.count("auth_me") == 2, (f.asked, e.page.evaluate("[sessionStorage.getItem('sen_pages'), sessionStorage.getItem('sen_user'), performance.getEntriesByType('navigation')[0].type]")); assert "made-up" not in e.page.evaluate("sessionStorage.getItem('sen_pages')"); e.close()


def home_starts_at_once(br):
    f = Fake(); e = Env(br, f, "home.html", "h1, h2"); e.page.wait_for_timeout(2500); f.asked = []; t = time.time(); e.go("more.html", "h1"); e.go("home.html", "h1, h2")
    while "mon_home" not in f.asked: assert time.time() - t < 4; e.page.wait_for_timeout(40)
    print("     Home asks for its lists after %.1f s (before: after the sign-in check, 1.5 s more)" % (time.time() - t)); e.close()


def changed_rights_drop_the_lists(br):
    f = Fake(); e = Env(br, f, CRM, ROW); e.until("!document.getElementById('refresh-btn').disabled", 9000); e.page.wait_for_timeout(900)
    e.page.evaluate("()=>{const k='sen_user',u=JSON.parse(sessionStorage.getItem(k));u.reps=['Somebody'];sessionStorage.setItem(k,JSON.stringify(u))}")
    assert e.page.evaluate("Sen.oldLists(['crm_getAllContracts']).then(x=>Object.keys(x).length)") == 0, "made for other rights"; e.close()


def storage_full_reloads_once(br):
    f = Fake(); e = Env(br, f, "more.html", "h1"); e.page.wait_for_timeout(2500); e.ctx.add_init_script("(()=>{const s=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k==='sen_user'||k==='sen_pages')throw new Error('full');return s.call(this,k,v)}})()")
    e.page.evaluate("()=>{const k='sen_pages',p=JSON.parse(sessionStorage.getItem(k));p.push('made-up');delete Storage.prototype.x;sessionStorage.setItem(k,JSON.stringify(p))}"); f.asked = []; e.go("home.html", "h1, h2"); e.page.wait_for_timeout(7000); assert f.asked.count("auth_me") == 2, f.asked.count("auth_me"); e.close()


def address_of_something_new(br):
    f = Fake(); f.remember(); f.extra = [new()]; e = Env(br, f, "crm-c.html?customer=Brand%20New", ROW); assert "Brand New Label" not in e.names()
    e.until("document.getElementById('customer-detail').innerText.includes('Brand New Label')", 12000); e.close()


def inquiry_waits_for_the_newest(br):
    f = Fake(); f.remember(); f.asked = []; e = Env(br, f, CRM, ROW)
    got = e.page.evaluate("()=>{const a=newestFirst_(),b=newestFirst_();return Promise.all([a,b]).then(r=>[r, !document.getElementById('refresh-btn').disabled])}"); assert got == [[True, False], True], got; assert e.page.evaluate("newestFirst_()") is True; e.close()


def signed_out_leaves_nothing(br):
    f = Fake(); e = Env(br, f, CRM, ROW); e.until("!document.getElementById('refresh-btn').disabled", 9000); e.page.wait_for_timeout(800)
    assert e.page.evaluate("Object.keys(sessionStorage).filter(k=>k.startsWith('sen_q_z_')).length") == 4; f.sessions.clear(); e.go("more.html", "body"); e.page.wait_for_url("**/login.html*", timeout=15000)
    assert e.page.evaluate("Object.keys(sessionStorage).concat(Object.keys(localStorage)).filter(k=>k.startsWith('sen_q_')).length") == 0; e.close()


TESTS = [first_visit_waits_as_before, backend_copy_first_then_newest, same_lists_are_not_drawn_again, this_tab_is_instant, saving_meanwhile_asks_again, open_customer_and_typing, newest_fails_old_stays, invoices_page, changed_account_is_opened_again, home_starts_at_once, changed_rights_drop_the_lists, storage_full_reloads_once, address_of_something_new, inquiry_waits_for_the_newest, signed_out_leaves_nothing]
if __name__ == "__main__":
    fd.BASE, bad = f3.serve(f3.ROOT), 0
    with sync_playwright() as p:
        for name in os.environ.get("FU_BROWSERS", "chromium,webkit").split(","):
            try:
                br = getattr(p, name).launch()
            except Exception:
                br = p.chromium.launch(executable_path=sorted(glob.glob(os.path.expanduser(r"~/AppData/Local/ms-playwright/chromium-*/chrome-win*/chrome.exe")))[-1])
            for t in [t for t in TESTS if not ONLY or t.__name__ in ONLY]:
                try:
                    t(br); print("  PASS %s %s" % (name, t.__name__), flush=True)
                except Exception:
                    bad += 1; print("  FAIL %s %s\n%s" % (name, t.__name__, traceback.format_exc()[-900:]), flush=True)
            br.close()
    print("%d tests, %d failed" % (len(TESTS), bad)); sys.exit(1 if bad else 0)
