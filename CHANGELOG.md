# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/); versioning is date-based.

## [Unreleased]
### Added
- `scripts/image_layers.py`, an image-layer test: it finds black areas painted over a page image and measures what the
  image holds under them. Its result is `checks/image_layers.json`. `trust_but_verify.py` runs it in both modes and
  compares the result; METHODOLOGY step 4 says what must be equal and what has a tolerance. The file is outside `data/`,
  so `manifest.json` and its timestamp proof do not change.
- `.verify/config.json` declares a `reproduce` block (command, `--fast` variant, requirements, manifest, hardware class) so any fresh-clone runner can re-run `trust_but_verify.py` and re-check the published files' manifest hashes in the clone.
### Fixed
- Corrected on 2026-12-27: from v1.0.0 (2026-07-19) until this correction, FINDINGS, LIMITATIONS, METHODOLOGY and
  RED-TEAM said that an image-layer test had been run. No script here performed it. The `v1.0.0` tag keeps the old text.
  - Two statements were also wrong for one document, the NICA of 19 August 2020, which is filed twice: that scanned
    redactions are "single flattened images" (FINDINGS and the dashboard), and that pages with several images hold only
    logos and seals, not redaction boxes over a page image (the dashboard).
  - How it was found: an automated review of this repository on 2026-12-26.
  - What the new test shows: in that document several dozen black areas are separate objects over the page image. The
    image under them shows no dark marks where it was measured (darkest pixel 197 of 255). No other document has a
    redaction of this kind among the marks the test can see: black, and at least about 8 by 6 points.
  - The conclusion stands: no meaningful text was recoverable under redaction marks. FINDINGS, METHODOLOGY,
    LIMITATIONS and the dashboard now state what was tested and what was found; RED-TEAM keeps its July wording with a
    dated correction below it.
- The weekly CI run now downloads the four source archives again and compares them with `manifest.json`. Before, it
  could reuse a cached copy, and then it did not contact the source site and could not notice a changed or removed
  file. Manual runs also download; push runs still use the cache.
- `fetch_sources.py` waits between downloads, tries a temporary failure at most three times, and checks all four
  archives before it stops, naming each one that is missing or different.
- `consolidate.py` stops if a PDF could not be read, instead of counting it as a file without findings. No published
  record has such an error.
- `pdf_forensics.py` fills in a missing time of day as 00:00:00, not 01:01:01. No published record had one.
- The final check for withheld files in `trust_but_verify.py` knows every name that `scrub_and_pack.py` leaves out.
### Changed
- `.verify/config.json`: the local check now runs in an environment built from this `requirements.txt` and fails if an
  installed version differs from its pin; the receipt shows the Pillow version it ran on.
### Security
- `Pillow` 12.3.0 -> 13.0.0 in `requirements.txt`. Pillow is a dependency of `rapidocr-onnxruntime` and `pikepdf`; no
  script here imports it.
  - What was run: on 2026-12-24, in a fresh environment with 13.0.0, the 12 unit tests and the full pipeline including OCR.
    All 25 regenerated files (8 metadata files, 16 OCR files and `SCRUB_LOG.json`) are byte-identical to the published
    ones. The 26th file in `manifest.json` is `data/README.md`, which the pipeline does not generate.
    This was one full run, on the owner's own computer (Windows, Zen 5, Python 3.14.7); other processors not yet re-run.
  - What did not change: `data/` and `manifest.json`. The published results, and the runs recorded in the README's tables
    before this date, used 12.3.0. To build that original pinned set, check out `v1.0.0`.
  - 13.0.0 fixes 43 security advisories, the ones GitHub had open against the 12.3.0 pin with 13.0.0 as the fixed version:
    5 critical:
    GHSA-332p-7hrc-92wf, GHSA-5x8w-8jj5-q52h, GHSA-8g5g-8vmr-9782, GHSA-v9pv-5gc8-w2m6, GHSA-w889-685w-c8fh;
    24 high:
    GHSA-22hg-r758-rrw9, GHSA-27h8-gf7j-v5hc, GHSA-3j72-p6qg-6xp7, GHSA-58r4-6rv3-gfh8, GHSA-5xm2-6676-qcp9,
    GHSA-65qm-jvmh-6pqg, GHSA-78g4-xqwv-q3g8, GHSA-7mwm-ghpf-9vrm, GHSA-9v9v-9qvf-h2hj, GHSA-c6hw-5grf-ff96,
    GHSA-cp9v-662q-vvx9, GHSA-f2g6-542v-9j58, GHSA-g4qv-2jxx-769h, GHSA-g7cr-3p24-7wf7, GHSA-g842-9rc4-69pw,
    GHSA-gg2r-wvfm-q9rx, GHSA-j4m9-6w36-pw47, GHSA-jg86-v3jv-hrpm, GHSA-mrfp-p49p-3hf2, GHSA-p4wg-p73j-c528,
    GHSA-pchr-8j38-3x4p, GHSA-q45j-58j2-45rg, GHSA-xcvg-w56q-r89m, GHSA-xvh5-g6gv-559v;
    14 medium:
    GHSA-24rc-8hj2-v98c, GHSA-254f-3936-288h, GHSA-4558-3h8r-v8xp, GHSA-462x-pgg6-55fp, GHSA-4rm8-3hmm-39fg,
    GHSA-4rr5-89j8-mwwm, GHSA-654x-cwwv-5j9c, GHSA-74r2-7ff9-mjj2, GHSA-fc9g-5qg7-mf45, GHSA-p8hx-v2p6-rp84,
    GHSA-rfgq-q3w2-pmv2, GHSA-vx6w-vv9f-6gvg, GHSA-wqgw-9xfh-qf2g, GHSA-xgh8-jp6q-p5x8.
  - One stays open, with no fixed version listed by GitHub on 2026-12-24: GHSA-rr9w-vmjp-9cg9 (medium).

## [1.0.0] — 2026-07-19
### Added
- Initial public release: reproducible verification kit for the `whitehouse.gov/election-integrity`
  document archives (released 2026-07-16).
- Forensic scripts (`scripts/`): inventory + hashing, macOS/AppleDouble + `.DS_Store` decoding, PDF
  /Info + XMP metadata, redaction-integrity and revision-recovery tests, OCR, consolidation, state
  correlation, publish-scrub, manifest regeneration.
- `scripts/trust_but_verify.py`: one-command end-to-end verification — fetch, hash-check, re-run the
  pipeline, compare against the published dataset.
- Continuous verification: GitHub Actions workflow re-runs the full pipeline on push and weekly
  (canary for silent changes to the official source files); unit tests for the parsing primitives.
- Published dataset (`data/`): PII-free forensic metadata (incl. `dsstore.json` and XMP fields such as
  the Hewlett-Packard MFP scanner fingerprint) + scrubbed intelligence OCR.
- `manifest.json` anchoring reproducibility to the official source archives (URL + SHA-256) and listing
  the hash of every published file.
- Documentation: README, METHODOLOGY, FINDINGS (tiered, with full Sources list), LIMITATIONS, RED-TEAM,
  CONTRIBUTING.
- `docs/` visual dashboard + discoverability (JSON-LD, sitemap, robots).
- Claims lint (`scripts/claims_lint.py` + `tests/claims_map.json`, run by pytest in CI): every
  load-bearing number in README/FINDINGS/dashboard is asserted against the committed data, and the
  per-PDF metadata is checked for internal date/tool coherence — the prose cannot drift from the data.
- METHODOLOGY: chain-of-custody and standards-conformance section (acquisition record, pinned tooling,
  Berkeley Protocol / SWGDE mapping, scope + falsification statement for the provenance findings).
- README/CONTRIBUTING: explicit invitation for adversarial review and independent SHA-256 attestations
  of the source archives.
- Independent archive anchoring: `external_archives.json` (carried into `manifest.json` by
  `make_manifest.py`) records Internet Archive captures of the four source ZIPs + landing page; the raw
  archived bytes hash-match the `source_archives` SHA-256 values (verified 2026-07-18).
- OpenTimestamps proof `manifest.json.ots`: Bitcoin-anchored timestamp that the manifest (hashes,
  findings anchors, archive captures) existed by this date.
- Signed releases: tags signed with the project release key (fingerprint in README "Verifying releases").
### Notes
- Raw source PDFs and Michigan witness-interview OCR are intentionally not redistributed (see README /
  data/README.md).
