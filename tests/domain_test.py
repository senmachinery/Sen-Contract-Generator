"""The site on its own address https://crm.senmachinery.com/ : files of this folder, fake Google, fake backend (from auth_f1_test). Nothing real is called."""
import pathlib, sys
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import auth_f1_test as f1
from playwright.sync_api import sync_playwright

NEW, OLD = "https://crm.senmachinery.com", "https://senmachinery.github.io/Sen-Contract-Generator"
KIND = {".html": "text/html", ".js": "application/javascript", ".json": "application/json", ".png": "image/png"}


def run(browser, base, start, want):
    ctx, fake, seen = browser.new_context(viewport={"width": 1366, "height": 900}), f1.Fake(), []

    def files(r, q):
        u = urlparse(q.url)
        p = u.path[len(urlparse(base).path):].lstrip("/") or "index.html"
        f = f1.ROOT / p
        if not f.is_file():
            return r.fulfill(status=404, body="no " + p)
        r.fulfill(status=200, content_type=KIND.get(f.suffix, "text/plain"), body=f.read_bytes())

    def google(r, q):
        a = {k: v[0] for k, v in parse_qs(urlparse(q.url).query).items()}
        seen.append(a["redirect_uri"])
        r.fulfill(status=200, content_type="text/html", body="<script>location.replace('" + a["redirect_uri"] + "#id_token=GOOD_ADMIN&state=" + a["state"] + "')</script>")   # a 302 would leave the fake address
    ctx.route(base + "/**", files)
    ctx.route("https://script.google.com/**", fake.handle)
    ctx.route("https://accounts.google.com/**", google)
    pg, errs = ctx.new_page(), []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if "Content Security Policy" in m.text else None)
    pg.on("dialog", lambda d: d.dismiss())
    pg.goto(base + start)
    pg.wait_for_url("**/login.html*")
    pg.wait_for_timeout(700)
    pg.get_by_text("Sign in with Google").first.click()
    pg.wait_for_url(base + want, timeout=15000)
    pg.wait_for_timeout(1500)
    ok = seen == [base + "/login.html"] and pg.url == base + want and not errs
    print("PASS" if ok else "FAIL", base, start, "->", pg.url, seen, errs[:3])
    ctx.close()
    return ok


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    r = [run(b, NEW, "/users.html", "/users.html"), run(b, NEW, "/", "/crm-c.html"), run(b, NEW, "/crm.html", "/crm-c.html"),
         run(b, NEW, "/index.html", "/generator.html"), run(b, NEW, "/?contract=X1", "/generator.html?contract=X1"),
         run(b, OLD, "/users.html", "/users.html"), run(b, OLD, "/", "/generator.html")]
    b.close()
print(sum(r), "passed", len(r) - sum(r), "failed")
sys.exit(0 if all(r) else 1)
