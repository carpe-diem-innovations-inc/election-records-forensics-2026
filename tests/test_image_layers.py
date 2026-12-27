"""The image-layer test, on small made-up PDFs, and the comparison of its result in trust_but_verify.py."""
import copy
import importlib.util
import json
import os
import subprocess
import sys

import fitz
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")

spec = importlib.util.spec_from_file_location("tbv_layers", os.path.join(SCRIPTS, "trust_but_verify.py"))
tbv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tbv)

MARK = fitz.Rect(60, 80, 240, 110)  # the black mark, in points on a 300 x 200 page


def page_image(text="", burned_in=False):
    """A scanned page: one flat image, with writing or a black mark that is part of the image."""
    doc = fitz.open()
    page = doc.new_page(width=300, height=200)
    if text:
        page.insert_text((70, 100), text, fontsize=14)
    if burned_in:
        page.draw_rect(MARK, color=(0, 0, 0), fill=(0, 0, 0))
    return page.get_pixmap(dpi=200)


def run_on(tmp_path, image, overlay, hidden_text=""):
    doc = fitz.open()
    page = doc.new_page(width=300, height=200)
    page.insert_image(page.rect, pixmap=image)
    if hidden_text:
        page.insert_text((70, 100), hidden_text, fontsize=14)
    if overlay:
        page.draw_rect(MARK, color=(0, 0, 0), fill=(0, 0, 0))
    folder = tmp_path / "extracted" / "section"
    folder.mkdir(parents=True)
    doc.save(str(folder / "made_up.pdf"))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "image_layers.py")],
                       env=dict(os.environ, EI_WORKSPACE=str(tmp_path)),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr
    return json.loads((tmp_path / "data" / "image_layers.json").read_text(encoding="utf-8"))


def test_writing_under_a_black_mark_is_found(tmp_path):
    out = run_on(tmp_path, page_image("HIDDEN WORDS"), overlay=True)
    assert out["counts"]["covered_areas"] == 1
    area = out["covered_areas"][0]
    assert (area["file"], area["page"]) == ("section/made_up.pdf", 1)
    assert all(abs(a - b) <= 1 for a, b in zip(area["box"], MARK))
    assert area["brightness"]["darkest"] < 60 and area["brightness"]["spread"] > 30
    assert out["files_with_covered_areas"][0]["darkest_pixel_under_any_area"] < 60


def test_blank_image_under_a_black_mark_is_blank(tmp_path):
    out = run_on(tmp_path, page_image(), overlay=True)
    assert out["counts"]["covered_areas"] == 1
    assert out["covered_areas"][0]["brightness"] == {"darkest": 255, "brightest": 255, "spread": 0.0}


def test_a_mark_that_is_part_of_the_image_is_not_an_overlay(tmp_path):
    out = run_on(tmp_path, page_image(burned_in=True), overlay=False)
    assert out["counts"]["black_areas"] == 1
    assert out["counts"]["covered_areas"] == 0 and out["covered_areas"] == []


def test_page_without_a_mark(tmp_path):
    out = run_on(tmp_path, page_image("open words"), overlay=False)
    assert out["counts"]["black_areas"] == 0 and out["counts"]["covered_areas"] == 0


def test_characters_inside_a_black_area_are_listed(tmp_path):
    out = run_on(tmp_path, page_image(), overlay=True, hidden_text="SECRET")
    assert out["counts"]["characters_in_black_areas"] == 6
    assert out["characters_in_black_areas"][0]["characters"] == "SECRET"


@pytest.fixture
def published():
    with open(os.path.join(ROOT, "checks", "image_layers.json"), encoding="utf-8") as f:
        return json.load(f)


def verdict(tmp_path, published, produced):
    a, b = tmp_path / "published.json", tmp_path / "produced.json"
    a.write_text(json.dumps(published), encoding="utf-8")
    b.write_text(json.dumps(produced), encoding="utf-8")
    results = []
    tbv.compare_image_layers("layers", str(a), str(b), results)
    return results[0][1]


def test_same_result_passes(tmp_path, published):
    assert verdict(tmp_path, published, published) == "PASS"


@pytest.mark.parametrize("name", ["pdfs", "pages", "placed_images", "image_masks_skipped", "black_areas",
                                  "covered_areas", "characters_in_black_areas"])
def test_a_changed_count_fails(tmp_path, published, name):
    produced = copy.deepcopy(published)
    produced["counts"][name] += 1
    assert verdict(tmp_path, published, produced) == "FAIL"


def test_missing_extra_or_moved_area_fails(tmp_path, published):
    missing, extra, moved, renamed = (copy.deepcopy(published) for _ in range(4))
    missing["covered_areas"].pop()
    extra["covered_areas"].append(extra["covered_areas"][5])
    moved["covered_areas"][5]["page"] += 1
    renamed["covered_areas"][5]["file"] += "x"
    for produced in (missing, extra, moved, renamed):
        assert verdict(tmp_path, published, produced) == "FAIL"


def test_brightness_and_box_have_a_small_tolerance(tmp_path, published):
    def shifted(grey, edge):
        produced = copy.deepcopy(published)
        area = produced["covered_areas"][5]
        area["brightness"]["darkest"] -= grey
        area["box"][0] += edge
        return produced
    assert verdict(tmp_path, published, shifted(tbv.LAYER_GREY_TOL, tbv.LAYER_BOX_TOL)) == "PASS"
    assert verdict(tmp_path, published, shifted(tbv.LAYER_GREY_TOL + 1, 0)) == "FAIL"
    assert verdict(tmp_path, published, shifted(0, tbv.LAYER_BOX_TOL + 1)) == "FAIL"


def test_changed_character_fails(tmp_path, published):
    produced = copy.deepcopy(published)
    produced["characters_in_black_areas"][0]["characters"] = "A"
    assert verdict(tmp_path, published, produced) == "FAIL"


def test_area_that_could_not_be_measured_is_not_equal_to_a_measured_one(tmp_path, published):
    produced = copy.deepcopy(published)
    produced["covered_areas"][5]["brightness"] = None
    assert verdict(tmp_path, published, produced) == "FAIL"
