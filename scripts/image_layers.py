"""Image-layer test: is a black mark a separate object painted over a page image, and what is under it?

redaction.py looks for selectable text under drawn rectangles. This script looks at the finished page
instead, so it also sees marks that are drawn another way (as a font character, for example), and it
measures the image that lies under them. For every page of every PDF in $EI_WORKSPACE/extracted:
  A. find the solid black areas on the finished page;
  B. for every image placed on the page, find the black areas that the image itself does not hold, so
     something painted later covers it, and measure the brightness of the covered image there;
  C. read the characters (visible or invisible text) that lie inside a solid black area.

Output: $EI_WORKSPACE/data/image_layers.json. The published copy is checks/image_layers.json.
Same input, same output. The full rule and its limits are in RULE and LIMITS below and in the output.
"""
import os, sys, json, hashlib
import cv2, fitz
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WS = os.environ.get("EI_WORKSPACE") or os.getcwd()
EXTRACT = os.path.join(WS, "extracted")
DATA = os.path.join(WS, "data")
os.makedirs(DATA, exist_ok=True)

DPI = 150
Z = DPI / 72  # PDF points to pixels

RULE = [
    "Each page is drawn at 150 dpi in shades of grey, 0 = black and 255 = white.",
    "A black area is a connected group of pixels darker than 40, wide and high enough that a block of "
    "16 x 12 pixels (about 8 x 6 points) fits. Large black letters and table bars count too, not only "
    "redactions.",
    "A covered area is a part of a black area where an image placed on the page is itself brighter than 90, "
    "so something painted later hides the image. Dark strokes narrower than 9 pixels inside it are kept as "
    "part of it. A block of 12 x 8 pixels must fit in it and it must hold at least 150 pixels.",
    "brightness describes the covered image inside the area, 6 pixels (about 3 points) in from the edge, "
    "because image compression blurs the edge: darkest pixel, brightest pixel, and spread (standard "
    "deviation). Black writing under a mark gives a dark darkest pixel and a large spread. null means the "
    "area is too small to measure.",
    "box is left, top, right, bottom in PDF points from the top left corner of the page. image is the "
    "image's position in the drawing order of the page, from 0.",
    "characters_in_black_areas lists text whose centre lies inside a black area, one entry per area, font "
    "and colour, with all its characters.",
]
LIMITS = [
    "Marks that are not black are not seen.",
    "Black areas smaller than about 8 x 6 points are not seen.",
    "Where the image is dark under a mark, the area counts as part of the image, not as covered.",
    "Image masks without colour of their own are skipped and counted.",
    "Images are measured after resampling to 150 dpi, not at their own resolution.",
    "Images are laid out by their bounding box, as upright, unclipped and opaque.",
    "The figures do not read the image. They show whether dark marks are present under the area.",
    "The number of covered areas depends on this rule. A rule that takes smaller pieces counts more.",
]

def gray(pix):
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]

def points(st):
    """Bounding box of a connected component, in PDF points."""
    x, y, w, h = (int(v) for v in st[:4])
    return [round(q / Z) for q in (x, y, x + w, y + h)]

counts = {"pdfs": 0, "pages": 0, "placed_images": 0, "image_masks_skipped": 0, "black_areas": 0}
covered, groups, hashes = [], {}, {}

for root, dirs, files in os.walk(EXTRACT):
    dirs.sort(); files.sort()  # deterministic traversal: NTFS returns sorted entries, ext4 does not
    if "__MACOSX" in root:
        continue
    for fn in files:
        if not fn.lower().endswith(".pdf"):
            continue
        full = os.path.join(root, fn)
        rel = os.path.relpath(full, EXTRACT).replace("\\", "/")
        with open(full, "rb") as f:
            hashes[rel] = hashlib.sha256(f.read()).hexdigest()
        counts["pdfs"] += 1
        doc = fitz.open(full)  # a PDF that cannot be read stops the run: it is not a PDF without findings
        for pno, page in enumerate(doc, 1):
            counts["pages"] += 1

            # A. solid black areas on the finished page
            shown = gray(page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False))
            solid = cv2.morphologyEx((shown < 40).astype(np.uint8), cv2.MORPH_OPEN, np.ones((12, 16), np.uint8))
            n_areas, labels, stats, _ = cv2.connectedComponentsWithStats(solid)
            counts["black_areas"] += n_areas - 1

            # B. what each placed image holds where the finished page is black
            for im in page.get_image_info(xrefs=True):
                pix = fitz.Pixmap(doc, im["xref"]) if im["xref"] else None
                if pix is None or pix.colorspace is None:
                    counts["image_masks_skipped"] += 1
                    continue
                counts["placed_images"] += 1
                pix = fitz.Pixmap(fitz.csGRAY, pix)
                if pix.alpha:
                    pix = fitz.Pixmap(pix, 0)
                # lay the image out on the page grid
                r = fitz.Rect(im["bbox"]) * fitz.Matrix(Z, Z)
                M = np.float32([[r.width / pix.width, 0, r.x0], [0, r.height / pix.height, r.y0]])
                layer = cv2.warpAffine(gray(pix), M, shown.shape[::-1], flags=cv2.INTER_AREA, borderValue=0)
                light = cv2.morphologyEx(((solid == 1) & (layer > 90)).astype(np.uint8), cv2.MORPH_CLOSE,
                                         np.ones((9, 9), np.uint8)) & solid  # keep dark letters inside the area
                hid = cv2.morphologyEx(light, cv2.MORPH_OPEN, np.ones((8, 12), np.uint8))
                inner = cv2.erode(hid, np.ones((13, 13), np.uint8))
                n_hid, labels2, stats2, _ = cv2.connectedComponentsWithStats(hid)
                for i in range(1, n_hid):
                    if stats2[i][4] < 150:
                        continue
                    v = layer[(labels2 == i) & (inner == 1)]
                    covered.append({
                        "file": rel, "page": pno, "image": im["number"], "box": points(stats2[i]),
                        "brightness": {"darkest": int(v.min()), "brightest": int(v.max()),
                                       "spread": round(float(v.std()), 1)} if v.size else None,
                    })

            # C. characters inside black areas
            for block in page.get_text("rawdict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        for ch in span["chars"]:
                            r = fitz.Rect(ch["bbox"])
                            x, y = int((r.x0 + r.x1) / 2 * Z), int((r.y0 + r.y1) / 2 * Z)
                            if (ch["c"].strip() and 0 <= y < solid.shape[0] and 0 <= x < solid.shape[1]
                                    and solid[y, x]):
                                box = tuple(points(stats[labels[y, x]]))
                                key = (rel, pno, box, span["font"], f"{span['color']:06x}")
                                groups.setdefault(key, []).append(ch["c"])
        doc.close()

counts["covered_areas"] = len(covered)
counts["characters_in_black_areas"] = sum(len(cs) for cs in groups.values())

per_file = []
for rel in sorted({c["file"] for c in covered}):
    mine = [c for c in covered if c["file"] == rel]
    darkest = [c["brightness"]["darkest"] for c in mine if c["brightness"]]
    per_file.append({"file": rel, "sha256": hashes[rel], "covered_areas": len(mine),
                     "pages": sorted({c["page"] for c in mine}), "not_measured": len(mine) - len(darkest),
                     "darkest_pixel_under_any_area": min(darkest) if darkest else None})

out = {
    "test": "black areas painted over a page image, and what the image holds under them",
    "script": "scripts/image_layers.py",
    "rule": RULE,
    "limits": LIMITS,
    "counts": counts,
    "files_with_covered_areas": per_file,
    "covered_areas": covered,
    "characters_in_black_areas": [
        {"file": rel, "page": pno, "box": list(box), "font": font, "colour": colour,
         "count": len(cs), "characters": "".join(cs)}
        for (rel, pno, box, font, colour), cs in groups.items()],
}
with open(os.path.join(DATA, "image_layers.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(out, f, indent=2)
    f.write("\n")

print(", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in counts.items()))
print("\n=== files with black areas painted over an image ===")
for r in per_file:
    print(f"  areas={r['covered_areas']:3d} pages={r['pages']} darkest pixel under any area="
          f"{r['darkest_pixel_under_any_area']}  {r['file'].split('/')[-1][:70]}")
