#!/usr/bin/env python3
"""Download the official source archives and verify their SHA-256 against manifest.json.

Reproducibility anchor: this repo does NOT redistribute the source PDFs. This script fetches them
from the official whitehouse.gov URLs and checks the exact bytes. If a hash does not match, the
official file has changed since analysis — stop and note it.

An archive already in the corpus folder with the right SHA-256 is used as it is, without asking the
site. To check the official files themselves, start with an empty corpus folder: the weekly CI run does.

Usage:
    python scripts/fetch_sources.py            # -> ./corpus (or $EI_CORPUS)
"""
import os, sys, json, time, hashlib, shutil, urllib.error, urllib.request, zipfile

if sys.version_info < (3, 11):
    sys.exit("Python >= 3.11 required (zip entry names are decoded as UTF-8 via metadata_encoding).")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CORPUS = os.environ.get("EI_CORPUS") or os.path.join(os.getcwd(), "corpus")
WORKSPACE = os.environ.get("EI_WORKSPACE") or os.getcwd()
EXTRACT = os.path.join(WORKSPACE, "extracted")
MANIFEST = os.path.join(ROOT, "manifest.json")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

ATTEMPTS = 3        # per archive; only temporary failures are tried again
RETRY_WAIT = 30     # seconds before the second attempt, doubled before the third
PAUSE = 5           # seconds between two downloads

def download(url, dest):
    """Fetch url into dest. Return None, or the reason it could not be fetched."""
    part = dest + ".part"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:
                shutil.copyfileobj(r, f)
                want = r.headers.get("Content-Length")
            if want is None or os.path.getsize(part) == int(want):
                os.replace(part, dest)
                return None
            reason, temporary = "download was cut short", True
        except urllib.error.HTTPError as e:
            reason, temporary = f"HTTP {e.code}", e.code == 429 or e.code >= 500
        except OSError as e:  # URLError, timeouts, dropped connections
            reason, temporary = str(e), True
        if os.path.exists(part):
            os.remove(part)
        if not temporary or attempt == ATTEMPTS:
            return reason
        time.sleep(RETRY_WAIT * attempt)

def main():
    man = json.load(open(MANIFEST, encoding="utf-8"))
    os.makedirs(CORPUS, exist_ok=True)
    ok = True
    downloads = 0
    for a in man["source_archives"]:
        dest = os.path.join(CORPUS, a["filename"])
        if not os.path.exists(dest) or sha256(dest) != a["sha256"]:
            print(f"downloading {a['filename']} ...", flush=True)
            if downloads:
                time.sleep(PAUSE)
            downloads += 1
            reason = download(a["url"], dest)
            if reason:
                ok = False
                print(f"  NOT FETCHED  {a['filename']}: {reason}")
                continue
        got = sha256(dest)
        size = os.path.getsize(dest)
        match = (got == a["sha256"]) and (size == a["bytes"])
        ok = ok and match
        print(f"  {'OK ' if match else 'MISMATCH'}  {a['filename']}")
        if not match:
            print(f"     expected {a['sha256']} ({a['bytes']} bytes)\n     got      {got} ({size} bytes)")
    if not ok:
        print("\nWARNING: one or more archives did not match or could not be fetched — NOT extracting.")
        sys.exit(1)
    print("\nAll archives verified. Extracting (preserving macOS residue) ...")
    os.makedirs(EXTRACT, exist_ok=True)
    for a in man["source_archives"]:
        # metadata_encoding: some entries lack the zip UTF-8 flag; without this, Python
        # decodes their names as cp437 and "China's" becomes mojibake in every output path.
        with zipfile.ZipFile(os.path.join(CORPUS, a["filename"]), metadata_encoding="utf-8") as zf:
            try:
                zf.extractall(EXTRACT)
            except (FileNotFoundError, OSError):
                # The archives contain ~70-char folder names + ~80-char filenames; on
                # Windows a deep EI_WORKSPACE overflows MAX_PATH (260) and extraction
                # dies with a misleading FileNotFoundError.
                if os.name == "nt" and len(os.path.abspath(EXTRACT)) > 100:
                    sys.exit(f"Extraction failed — the workspace path is likely too deep for "
                             f"Windows MAX_PATH (extracted paths exceed 260 chars).\n"
                             f"Use a shorter EI_WORKSPACE (e.g. C:\\ei) or enable Windows "
                             f"long paths, then re-run.\nWorkspace: {EXTRACT}")
                raise
    print(f"Extracted to {EXTRACT}\nNext: set EI_WORKSPACE={WORKSPACE} and run the analysis scripts.")
    sys.exit(0)

if __name__ == "__main__":
    main()
