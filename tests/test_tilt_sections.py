"""Tilt sections: one tilt set per quarter of the disc (app/tilt_sections.py, POST /api/generate/tilt `sections`).

Run: HOLOBURN_DATA_DIR=/tmp/hd-test python -m pytest -q tests/test_tilt_sections.py
"""

import io
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("HOLOBURN_DATA_DIR", tempfile.mkdtemp(prefix="hd-test-"))

import tilt_sections as ts  # noqa: E402


# ── parsing and geometry ──


def parse(*items):
    return ts.parse_sections(json.dumps(list(items)))


def test_positions_map_to_clock_angles():
    secs = parse(*({"position": p, "library_item_ids": ["a"]} for p in ("12", "3", "6", "9")))
    assert [s.angle for s in secs] == [0, 90, 180, 270]
    assert [s.label() for s in secs] == ["12 o'clock", "3 o'clock", "6 o'clock", "9 o'clock"]
    assert [s.axis() for s in secs] == ["left/right", "toward/away", "left/right", "toward/away"]


def test_names_and_angles_are_the_same_spot():
    a, b, c = parse({"position": "top", "library_item_ids": ["x"]}, {"angle": -270, "library_item_ids": ["x"], "radius": 50},
                    {"position": "9 o'clock", "library_item_ids": ["x"]})
    assert (a.angle, b.angle, c.angle) == (0, 90, 270)


def test_move_is_in_the_engine_frame():
    s12, s3, s6, s9 = parse(*({"position": p, "library_item_ids": ["a"]} for p in ("12", "3", "6", "9")))
    # Engine move (0, 0) is 41 mm above the centre; default radius is 40 mm.
    assert s12.move() == pytest.approx((0, -1))
    assert s3.move() == pytest.approx((40, -41))
    assert s6.move() == pytest.approx((0, -81))
    assert s9.move() == pytest.approx((-40, -41))


@pytest.mark.parametrize("bad,msg", [
    ("not json", "not valid JSON"),
    ("[]", "at least one"),
    (json.dumps([{"position": "12", "library_item_ids": ["a"]}] * 5), "at most 4 sections"),
    (json.dumps([{"position": "5", "library_item_ids": ["a"]}]), "position must be"),
    (json.dumps([{"library_item_ids": ["a"]}]), "position"),
    (json.dumps([{"position": "12"}]), "give 1-4 pictures"),
    (json.dumps([{"position": "12", "library_item_ids": list("abcde")}]), "at most 4 pictures"),
    (json.dumps([{"position": "12", "library_item_ids": ["a"], "sample_images": ["b"]}]), "not both"),
    (json.dumps([{"position": "12", "library_item_ids": ["a"], "colour": 1}]), "unknown field"),
    (json.dumps([{"position": "12", "library_item_ids": ["a"], "width": 500}]), "'width' must be between"),
    (json.dumps([{"position": "12", "library_item_ids": ["a"], "radius": "far"}]), "'radius' must be a number"),
])
def test_bad_input(bad, msg):
    with pytest.raises(ts.SectionsError, match=msg):
        ts.parse_sections(bad)


def test_overlapping_sections_are_refused():
    with pytest.raises(ts.SectionsError, match="overlap"):
        parse({"position": "12", "library_item_ids": ["a"], "width": 60, "radius": 30},
              {"position": "3", "library_item_ids": ["a"], "width": 60, "radius": 30})


@pytest.mark.parametrize("radius", [26, 30, 35])
def test_square_boxes_that_meet_near_the_hub_are_refused(radius):
    # 36 mm boxes at 12 and 3 o'clock overlap on both axes whenever they are closer than 36 mm to the centre.
    with pytest.raises(ts.SectionsError, match="overlap"):
        parse({"position": "12", "library_item_ids": ["a"], "radius": radius},
              {"position": "3", "library_item_ids": ["a"], "radius": radius})


def test_turned_pictures_need_more_room():
    flat = [{"position": "12", "library_item_ids": ["a"], "radius": 40}, {"position": "3", "library_item_ids": ["a"], "radius": 40}]
    parse(*flat)
    with pytest.raises(ts.SectionsError, match="overlap"):
        parse(*({**f, "rotate": 45} for f in flat))


def test_warnings():
    clean = parse({"position": "12", "library_item_ids": ["a"]}, {"position": "3", "library_item_ids": ["a"]})
    assert ts.warnings_for(clean) == []
    diag = parse({"angle": 45, "library_item_ids": ["a"]})
    assert any("diagonally" in w for w in ts.warnings_for(diag))
    wide = parse({"position": "12", "library_item_ids": ["a"], "width": 70, "radius": 40})
    assert any("far side" in w for w in ts.warnings_for(wide))
    hub = parse({"position": "12", "library_item_ids": ["a"], "radius": 20})
    assert any("hub" in w for w in ts.warnings_for(hub))
    rim = parse({"position": "12", "library_item_ids": ["a"], "radius": 55})
    assert any("rim" in w for w in ts.warnings_for(rim))


def test_guide_groups_sections_by_tilt_direction():
    secs = parse({"position": "12", "library_item_ids": ["a", "b"]}, {"position": "3", "library_item_ids": ["a"]})
    text = ts.guide_text(secs, 2)
    assert "LEFT or RIGHT: 12 o'clock (2 pictures)" in text and "TOWARD you or AWAY from you: 3 o'clock (1 picture)" in text
    assert "about 15 degrees" in text and "about 23 degrees" in text
    assert "reflection in the hub" in text and "opposite order" in text


# ── the endpoint ──


def png(colour, size=(40, 40)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, colour).save(b, "PNG")
    return b.getvalue()


@pytest.fixture()
def api(monkeypatch):
    from fastapi.testclient import TestClient
    import server

    jobs = []

    class FakeJob:
        def __init__(self, cmd, meta):
            self.cmd, self.meta = cmd, meta

        def to_dict(self):
            return {"id": "x", "meta": self.meta}

    def start_job(kind, title, cmd, cwd, **kw):
        jobs.append(FakeJob(list(cmd), kw.get("meta") or {}))
        return jobs[-1]

    monkeypatch.setattr(server, "start_job", start_job)
    with TestClient(server.app) as c:
        c.jobs, c.srv = jobs, server
        yield c


def import_image(api, colour, name):
    r = api.post("/api/library/import", data={"name": name}, files=[("file", (f"{name}.png", png(colour), "image/png"))])
    assert r.status_code in (200, 201), r.text
    body = r.json()
    return (body.get("item") or body)["id"]


def sections_post(api, sections, **data):
    data.setdefault("name", f"sec-{uuid.uuid4().hex[:8]}")
    data["sections"] = json.dumps(sections)
    return api.post("/api/generate/tilt", data=data)


def arg(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_four_sections_four_levels_build_four_canvases(api):
    ids = [[import_image(api, (60 * (s + 1), 40 * (k + 1), 255 - 50 * k), f"s{s}k{k}") for k in range(4)] for s in range(4)]
    r = sections_post(api, [{"position": p, "library_item_ids": ids[i]} for i, p in enumerate(("12", "3", "6", "9"))])
    assert r.status_code == 200, r.text
    cmd = api.jobs[-1].cmd
    assert [f for f in cmd if f.startswith("--image")] == ["--image1", "--image2", "--image3", "--image4"]
    for k in range(4):
        canvas = np.asarray(Image.open(arg(cmd, f"--image{k + 1}")).convert("RGB")).astype(int)
        assert canvas.shape == (1200, 1200, 3)
        # Section centres on the 1200 px canvas (10 px per mm, centre 600,600; r = 40 mm).
        spots = {"12": (600, 200), "3": (1000, 600), "6": (600, 1000), "9": (200, 600)}
        for i, (name, (x, y)) in enumerate(spots.items()):
            want = (60 * (i + 1), 40 * (k + 1), 255 - 50 * k)
            assert tuple(canvas[y, x]) == pytest.approx(want, abs=2), (k, name)
        assert tuple(canvas[600, 600]) == (0, 0, 0)  # the hub area stays dark


def test_sections_with_fewer_levels_leave_their_spot_dark(api):
    a = [import_image(api, (200, 0, 0), "a1"), import_image(api, (250, 0, 0), "a2")]
    b = [import_image(api, (0, 200, 0), "b1")]
    r = sections_post(api, [{"position": "12", "library_item_ids": a}, {"position": "3", "library_item_ids": b}])
    assert r.status_code == 200, r.text
    cmd = api.jobs[-1].cmd
    assert "--image2" in cmd and "--image3" not in cmd
    one = np.asarray(Image.open(arg(cmd, "--image1")).convert("RGB")).astype(int)
    two = np.asarray(Image.open(arg(cmd, "--image2")).convert("RGB")).astype(int)
    assert one[600, 1000, 1] > 150 and two[600, 1000].max() == 0  # 3 o'clock lights at level 1 only
    assert two[200, 600, 0] > 200  # 12 o'clock has a level 2


def test_meta_guide_and_project_record_the_sections(api):
    ids = [import_image(api, (255, 255, 255), "m1"), import_image(api, (255, 255, 255), "m2")]
    r = sections_post(api, [{"position": "12", "library_item_ids": ids}, {"angle": 45, "library_item_ids": ids[:1], "radius": 45, "width": 20}])
    assert r.status_code == 200, r.text
    out = Path(api.srv.OUTPUTS_DIR) / api.jobs[-1].meta["output_dir"]
    meta = json.loads((out / "meta.json").read_text())
    assert [i["axis"] for i in meta["sections"]["items"]] == ["left/right", "both"]
    assert any("diagonally" in w for w in meta["sections"]["warnings"])
    assert "LEFT or RIGHT" in (out / "sections-guide.txt").read_text()
    params = json.loads((out / "project.json").read_text())["params"]
    assert json.loads(params["sections"])[0]["angle"] == 0
    assert api.jobs[-1].meta["tilt_sections"]["count"] == 2


def test_one_section_matches_a_plain_tilt_disc_at_the_same_spot(api):
    lid = import_image(api, (255, 255, 255), "same")
    r = sections_post(api, [{"position": "12", "library_item_ids": [lid], "width": 30, "radius": 41}])
    assert r.status_code == 200, r.text
    sec = np.asarray(Image.open(arg(api.jobs[-1].cmd, "--image1")).convert("L"))
    plain = api.post("/api/generate/tilt", data={"name": f"p-{uuid.uuid4().hex[:6]}", "library_item_id_1": lid, "width": "30", "move_x": "0", "move_y": "0"})
    assert plain.status_code == 200, plain.text
    old = np.asarray(Image.open(arg(api.jobs[-1].cmd, "--image1")).convert("L"))
    assert np.array_equal(sec, old)


@pytest.mark.parametrize("extra,msg", [
    ({"parallax_axis": "vertical"}, "Leave Parallax on horizontal"),
    ({"library_item_id_1": "x"}, "inside sections"),
    ({"sample_image1": "x"}, "inside sections"),
])
def test_conflicts_are_a_400_and_leave_no_job(api, extra, msg):
    lid = import_image(api, (255, 255, 255), "c1")
    before = len(api.jobs)
    r = sections_post(api, [{"position": "12", "library_item_ids": [lid]}], **extra)
    assert r.status_code == 400 and msg in r.text
    assert len(api.jobs) == before


def test_bad_sections_and_missing_pictures_are_a_400(api):
    assert sections_post(api, [{"position": "7", "library_item_ids": ["a"]}]).status_code == 400
    r = sections_post(api, [{"position": "12", "library_item_ids": ["does-not-exist"]}])
    assert r.status_code in (400, 404) and not api.jobs


def test_bdr_is_refused(api, monkeypatch):
    monkeypatch.setattr(api.srv, "is_bdr_preset", lambda *a, **k: True)
    lid = import_image(api, (255, 255, 255), "bd")
    r = sections_post(api, [{"position": "12", "library_item_ids": [lid]}])
    assert r.status_code == 400 and "DVD-R only" in r.text


def test_mixtape_reach_covers_every_section(api, monkeypatch):
    seen = {}

    def fake(out_dir, out_iso, preset, slug, form_enabled=True, covered=None, **kw):
        seen["covered"] = covered
        return None

    monkeypatch.setattr(api.srv, "_prepare_mixtape_splice_spec", fake)
    lid = import_image(api, (255, 255, 255), "mx")
    r = sections_post(api, [{"position": "12", "library_item_ids": [lid], "radius": 30, "width": 20},
                            {"position": "6", "library_item_ids": [lid], "radius": 50, "width": 20}], mixtape_enabled="true")
    assert r.status_code == 200, r.text
    near, far = seen["covered"][0], seen["covered"][1]
    assert near == pytest.approx(20, abs=1.5) and far == pytest.approx(60, abs=1.5)
