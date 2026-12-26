"""The source check, tested against a small web server on this computer (no outside network)."""
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import threading
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_zip(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.txt", text)
    return buf.getvalue()


ORIGINAL = {f"{n}.zip": make_zip(f"original {n}") for n in "abcd"}


@pytest.fixture
def site(tmp_path, monkeypatch):
    """fetch_sources.py pointed at a local site that serves four small archives."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.lstrip("/")
            site.requests.append(name)
            queue = site.failures.get(name)
            status = queue.pop(0) if queue else 200
            body = site.files.get(name, b"")
            if name not in site.files:
                status = 404
            self.send_response(status)
            self.send_header("Content-Length", str(len(body) if status == 200 else 0))
            self.end_headers()
            if status == 200:
                self.wfile.write(body[:site.cut] if site.cut else body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    spec = importlib.util.spec_from_file_location("fetch_sources", os.path.join(ROOT, "scripts", "fetch_sources.py"))
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    site.files, site.requests, site.failures, site.cut = dict(ORIGINAL), [], {}, None

    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"source_archives": [
        {"filename": n, "url": f"http://127.0.0.1:{server.server_port}/{n}",
         "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in ORIGINAL.items()]}))
    monkeypatch.setattr(site, "MANIFEST", str(manifest))
    monkeypatch.setattr(site, "CORPUS", str(tmp_path / "corpus"))
    monkeypatch.setattr(site, "EXTRACT", str(tmp_path / "extracted"))
    site.waits = []
    monkeypatch.setattr(site.time, "sleep", site.waits.append)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield site
    server.shutdown()
    server.server_close()


def run(site):
    with pytest.raises(SystemExit) as e:
        site.main()
    return e.value.code


def test_empty_corpus_downloads_each_archive_once_with_pauses(site):
    assert run(site) == 0
    assert site.requests == list(ORIGINAL)
    assert site.waits == [site.PAUSE] * 3


def test_filled_corpus_never_asks_the_site(site):
    """Why the scheduled run must start without the cache."""
    assert run(site) == 0
    site.requests.clear()
    site.files["b.zip"] = make_zip("changed")
    del site.files["c.zip"]
    assert run(site) == 0
    assert site.requests == []


def test_changed_archive_fails(site, capsys):
    site.files["b.zip"] = make_zip("changed")
    assert run(site) == 1
    assert "MISMATCH  b.zip" in capsys.readouterr().out
    assert not os.path.exists(site.EXTRACT)


def test_removed_archive_fails_without_retry_and_the_others_are_checked(site, capsys):
    del site.files["b.zip"]
    assert run(site) == 1
    out = capsys.readouterr().out
    assert "NOT FETCHED  b.zip: HTTP 404" in out
    assert "OK   d.zip" in out
    assert site.requests == list(ORIGINAL)


def test_temporary_failure_is_tried_again(site):
    site.failures["a.zip"] = [503, 503]
    assert run(site) == 0
    assert site.requests.count("a.zip") == 3
    assert site.waits[:2] == [30, 60]


def test_lasting_failure_stops_after_three_attempts(site):
    site.failures["a.zip"] = [503] * 9
    assert run(site) == 1
    assert site.requests.count("a.zip") == 3


def test_cut_download_is_not_reported_as_a_changed_file(site, capsys):
    site.cut = 10
    assert run(site) == 1
    out = capsys.readouterr().out
    assert "cut short" in out and "MISMATCH" not in out
    assert os.listdir(site.CORPUS) == []


def test_workflow_skips_the_cache_on_scheduled_and_manual_runs():
    with open(os.path.join(ROOT, ".github", "workflows", "verify.yml"), encoding="utf-8") as f:
        steps = re.split(r"\n      - ", f.read())
    cache = [s for s in steps if "uses: actions/cache@" in s]
    assert len(cache) == 1
    assert "if: github.event_name != 'schedule' && github.event_name != 'workflow_dispatch'" in cache[0]


def test_consolidate_stops_on_a_pdf_that_could_not_be_read(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "inventory.csv").write_text("kind,sha256\n")
    (data / "duplicates.json").write_text("{}")
    (data / "macos_xattrs.json").write_text("[]")
    (data / "pdf_metadata.json").write_text("[]")
    (data / "redaction_leaks.json").write_text(json.dumps(
        [{"relpath": "x/broken.pdf", "filename": "broken.pdf", "error": "bad file",
          "leak_span_count": 0, "leaked_char_count": 0}]))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "consolidate.py")],
                       env=dict(os.environ, EI_WORKSPACE=str(tmp_path)), capture_output=True, text=True)
    assert r.returncode != 0
    assert "broken.pdf" in r.stderr
    assert not (data / "consolidated_findings.json").exists()
