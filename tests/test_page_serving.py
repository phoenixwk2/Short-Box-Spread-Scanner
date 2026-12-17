"""The backend serves the scanner page (and only that file), with a policy that confines it to this machine."""
from fastapi.testclient import TestClient

from backend.app import PAGE_CSP, create_app
from backend.providers.demo import DemoProvider


def client():
    return TestClient(create_app(provider_factory=DemoProvider, allowed_origins=[]))


def test_root_and_index_serve_the_page_with_the_marker():
    c = client()
    for path in ("/", "/index.html"):
        r = c.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert 'name="sbs-served-by-backend"' in r.text and "Short Box Spread Scanner" in r.text
        assert r.text.count('<meta name="sbs-served-by-backend"') == 1


def test_security_headers():
    h = client().get("/").headers
    assert h["content-security-policy"] == PAGE_CSP
    assert "default-src 'none'" in PAGE_CSP and "connect-src http://127.0.0.1:* http://localhost:*" in PAGE_CSP
    assert "http://" not in PAGE_CSP.replace("http://127.0.0.1:*", "").replace("http://localhost:*", "")
    assert h["cache-control"] == "no-store" and h["x-content-type-options"] == "nosniff"


def test_no_other_files_are_served():
    c = client()
    for path in ("/README.md", "/.env", "/.env.example", "/backend/app.py", "/requirements.txt", "/LICENSE",
                 "/docs/how-it-works.md", "/../.env", "/%2e%2e/.env", "/assets/fonts/OFL.txt", "/tests/test_app.py"):
        assert c.get(path).status_code == 404, path


def test_page_only_answers_get_and_local_hosts():
    c = client()
    assert c.post("/").status_code == 405
    assert c.get("/", headers={"host": "evil.example"}).status_code == 400


def test_page_has_no_third_party_urls():
    html = client().get("/").text
    import re
    urls = set(re.findall(r"https?://[A-Za-z0-9.\-]+", html))
    assert urls <= {"http://127.0.0.1", "http://localhost", "http://"}, urls
