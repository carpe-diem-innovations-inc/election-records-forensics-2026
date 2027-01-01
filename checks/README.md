# Checks added after the first release

| File | Contents |
|---|---|
| `image_layers.json` | Result of `scripts/image_layers.py`: every black area in the 58 PDFs that is painted over an image, with file, page, position and the brightness of the image under it; the characters found inside black areas; the rule and its limits in words. |

**Why it is not under `data/`.** `manifest.json` lists every file under `data/`, and
`manifest.json.ots` proves that this exact manifest existed in July 2026. A new file under `data/`
would change the manifest and break that proof. This test was written in December 2026, so its result
stands here, outside the manifest and outside the July proof.

**How to check it.** `python scripts/trust_but_verify.py` (also with `--fast`) runs the test again on
the source archives and compares the result with this file. What must be equal and what has a small
tolerance is in [METHODOLOGY](../METHODOLOGY.md), step 4.
