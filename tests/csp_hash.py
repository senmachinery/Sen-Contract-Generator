"""Recompute the CSP hashes of login.html / users.html (account login, package F1).

Usage:  python tests/csp_hash.py          -> rewrite the hashes in place
        python tests/csp_hash.py --check  -> exit 1 if a hash is stale
Browsers hash the inline block text after HTML input normalisation (CRLF -> LF), so we do the same.
"""
import base64, hashlib, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ["login.html", "users.html", "login-privacy.html"]


def h(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


def hashes(html):
    scripts = [h(m.group(1)) for m in re.finditer(r"<script>(.*?)</script>", html, re.S)]
    styles = [h(m.group(1)) for m in re.finditer(r"<style>(.*?)</style>", html, re.S)]
    return scripts, styles


def backend_dir():
    """connect-src is limited to the deployment folder of the backend URL fixed in auth.js."""
    src = (ROOT / "auth.js").read_text(encoding="utf-8")
    m = re.search(r"var BACKEND_URL = '(https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/)exec';", src)
    if not m:
        raise SystemExit("BACKEND_URL not found in auth.js")
    return m.group(1)


def fixed(html):
    scripts, styles = hashes(html)

    def repl(m):
        csp = m.group(1)
        csp = re.sub(r"script-src [^;]*", "script-src 'self' " + " ".join(scripts), csp)
        csp = re.sub(r"style-src [^;]*", "style-src 'self' " + " ".join(styles) + " https://fonts.googleapis.com", csp)
        csp = re.sub(r"connect-src [^;]*", "connect-src " + backend_dir() + " https://script.googleusercontent.com", csp)
        csp = csp.rstrip().rstrip(";") + ";"
        return '<meta http-equiv="Content-Security-Policy" content="' + csp + '">'

    return re.sub(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', repl, html, count=1)


def main():
    check = "--check" in sys.argv
    stale = []
    for name in FILES:
        p = ROOT / name
        raw = p.read_bytes().decode("utf-8")
        new = fixed(raw)
        if new != raw:
            stale.append(name)
            if not check:
                p.write_bytes(new.encode("utf-8"))
    if check:
        print("CSP hashes stale: " + ", ".join(stale) if stale else "CSP hashes OK")
        sys.exit(1 if stale else 0)
    print("updated: " + (", ".join(stale) or "nothing"))


if __name__ == "__main__":
    main()
