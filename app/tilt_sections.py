"""Tilt sections: one tilt set (1-4 pictures) per quarter of the disc.

Why (see docs/wiki/Tilt-Sections.md): the engine's tilt layout (HoloStudio3D `TiltImageLayout`) picks a grating for
every 0.1 mm cell from its position only, and a grating runs along the track. So a picture placed anywhere on the
disc is written, and what makes it light up is the disc's tilt ACROSS its local track direction:

  12 and 6 o'clock   tracks run left to right   -> tilt the disc left/right
   3 and 9 o'clock   tracks run top to bottom   -> tilt the disc toward/away from you

Each slot (image 1-4) of the engine is one full 120 mm canvas. A sections disc builds slot k as ONE canvas that holds
picture k of every section, so up to 4 sections x 4 levels = 16 pictures go through the unchanged engine.

Frames: `angle` is clockwise from 12 o'clock on the disc as you look at it (3 o'clock = 90). The engine's picture
frame has move (0, 0) at 41 mm above the centre, so a spot at radius r and angle a has move_x = r sin a and
move_y = r cos a - 41.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

POSITIONS = {
    "12": 0.0, "top": 0.0,
    "3": 90.0, "right": 90.0,
    "6": 180.0, "bottom": 180.0,
    "9": 270.0, "left": 270.0,
}
MAX_SECTIONS = 4
MAX_LEVELS = 4
DEFAULT_WIDTH_MM = 36.0
DEFAULT_RADIUS_MM = 40.0
# Disc geometry the warnings use: the engine writes data from about this radius out to the rim.
INNER_EDGE_MM = 22.0
OUTER_EDGE_MM = 58.0
# A picture reads cleanly while all of it stays within this many degrees of its own cardinal point.
CLEAN_HALF_SPAN_DEG = 30.0


class SectionsError(ValueError):
    """The `sections` field is wrong. The message goes to the user as a 400."""


@dataclass
class Section:
    angle: float
    width: float = DEFAULT_WIDTH_MM
    radius: float = DEFAULT_RADIUS_MM
    rotate: float = 0.0
    library_item_ids: list[str] = field(default_factory=list)
    sample_images: list[str] = field(default_factory=list)

    @property
    def levels(self) -> int:
        return max(len(self.library_item_ids), len(self.sample_images))

    def move(self) -> tuple[float, float]:
        """(move_x, move_y) in the engine's picture frame."""
        a = math.radians(self.angle)
        return self.radius * math.sin(a), self.radius * math.cos(a) - 41.0

    def label(self) -> str:
        clock = round(self.angle / 30.0) % 12 or 12
        return f"{clock} o'clock" if abs(self.angle / 30.0 - round(self.angle / 30.0)) < 0.02 else f"{self.angle:g} deg"

    def axis(self) -> str:
        """Which way to tip the disc to light this section."""
        a = math.radians(self.angle)
        if abs(math.cos(a)) >= 0.9:
            return "left/right"
        if abs(math.sin(a)) >= 0.9:
            return "toward/away"
        return "both"

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"angle": self.angle, "width": self.width, "radius": self.radius, "rotate": self.rotate}
        if self.library_item_ids:
            d["library_item_ids"] = list(self.library_item_ids)
        if self.sample_images:
            d["sample_images"] = list(self.sample_images)
        return d


def _num(obj: dict[str, Any], key: str, default: float, lo: float, hi: float, where: str) -> float:
    v = obj.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise SectionsError(f"{where}: '{key}' must be a number.")
    if not lo <= v <= hi:
        raise SectionsError(f"{where}: '{key}' must be between {lo:g} and {hi:g}.")
    return float(v)


def _names(obj: dict[str, Any], key: str, where: str) -> list[str]:
    v = obj.get(key) or []
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise SectionsError(f"{where}: '{key}' must be a list of names.")
    if len(v) > MAX_LEVELS:
        raise SectionsError(f"{where}: at most {MAX_LEVELS} pictures per section.")
    return [x.strip() for x in v]


def parse_sections(raw: Any) -> list[Section]:
    """The `sections` form field (a JSON list, or the list itself) as validated Sections, or raise SectionsError."""
    if isinstance(raw, (str, bytes)):
        try:
            raw = json.loads(raw)
        except ValueError as exc:
            raise SectionsError(f"sections is not valid JSON: {exc}") from exc
    if not isinstance(raw, list) or not raw:
        raise SectionsError("sections must be a list with at least one section.")
    if len(raw) > MAX_SECTIONS:
        raise SectionsError(f"sections: at most {MAX_SECTIONS} sections.")
    out: list[Section] = []
    for i, item in enumerate(raw, start=1):
        where = f"section {i}"
        if not isinstance(item, dict):
            raise SectionsError(f"{where} must be an object.")
        unknown = set(item) - {"position", "angle", "width", "radius", "rotate", "library_item_ids", "sample_images"}
        if unknown:
            raise SectionsError(f"{where}: unknown field {sorted(unknown)[0]!r}.")
        if "angle" in item:
            angle = _num(item, "angle", 0.0, -360.0, 360.0, where) % 360.0
        elif "position" in item:
            key = str(item["position"]).strip().lower().replace(" o'clock", "").replace("oclock", "")
            if key not in POSITIONS:
                raise SectionsError(f"{where}: position must be 12, 3, 6, 9 (or top, right, bottom, left); use angle for others.")
            angle = POSITIONS[key]
        else:
            raise SectionsError(f"{where}: give a position (12, 3, 6, 9) or an angle.")
        sec = Section(
            angle=angle,
            width=_num(item, "width", DEFAULT_WIDTH_MM, 10.0, 116.0, where),
            radius=_num(item, "radius", DEFAULT_RADIUS_MM, 0.0, 58.0, where),
            rotate=_num(item, "rotate", 0.0, -360.0, 360.0, where),
            library_item_ids=_names(item, "library_item_ids", where),
            sample_images=_names(item, "sample_images", where),
        )
        if sec.library_item_ids and sec.sample_images:
            raise SectionsError(f"{where}: use library_item_ids or sample_images, not both.")
        if not (sec.library_item_ids or sec.sample_images):
            raise SectionsError(f"{where}: give 1-{MAX_LEVELS} pictures (library_item_ids or sample_images).")
        out.append(sec)
    for i, a in enumerate(out):
        for j in range(i + 1, len(out)):
            b = out[j]
            (ax, ay), (bx, by) = _centre(a), _centre(b)
            reach = _half_extent(a) + _half_extent(b)
            if abs(ax - bx) < reach and abs(ay - by) < reach:
                raise SectionsError(
                    f"sections {i + 1} and {j + 1} overlap ({a.label()} and {b.label()}). "
                    "Make the pictures narrower, move them further out or choose different positions."
                )
    return out


def _half_extent(sec: Section) -> float:
    """Half the side of the square that holds the picture's box (width x width, turned by rotate), in mm.
    Square, so a picture of any shape fits inside: the check can refuse a narrow picture that would fit, never pass an overlap."""
    t = math.radians(sec.rotate)
    return sec.width / 2.0 * (abs(math.cos(t)) + abs(math.sin(t)))


def _centre(sec: Section) -> tuple[float, float]:
    a = math.radians(sec.angle)
    return sec.radius * math.sin(a), sec.radius * math.cos(a)


def warnings_for(sections: list[Section]) -> list[str]:
    """Plain-language problems that do not stop the build."""
    out: list[str] = []
    for sec in sections:
        name = sec.label()
        off = abs(((sec.angle + 45.0) % 90.0) - 45.0)  # degrees from the nearest 12/3/6/9
        half = math.degrees(math.atan2(sec.width / 2.0, max(sec.radius, 1.0)))
        if sec.axis() == "both":
            out.append(f"{name}: the tracks there run diagonally, so tipping the disc either way lights it. Expect it to show at two tilts.")
        elif off + half > CLEAN_HALF_SPAN_DEG:
            out.append(f"{name}: the picture reaches {off + half:.0f} deg from its 12/3/6/9 line; its far side may also light when you tip the other way.")
        if sec.radius - sec.width / 2.0 < INNER_EDGE_MM and sec.radius > 0:
            out.append(f"{name}: the inner edge is close to the hub (under {INNER_EDGE_MM:g} mm from the centre) and may be cut off.")
        if sec.radius + sec.width / 2.0 > OUTER_EDGE_MM:
            out.append(f"{name}: the outer edge is past {OUTER_EDGE_MM:g} mm from the centre and may be cut off at the rim.")
    return out


def guide_text(sections: list[Section], levels: int, tilts: tuple[int, ...] = (15, 23, 31, 40)) -> str:
    """The viewing guide written next to the ISO."""
    lines = [
        "TILT SECTIONS - how to look at this disc",
        "",
        "Use one small light in a dark room. Hold the disc flat, with the light close to your head, so that you see",
        "the light's reflection in the hub: you then look straight down at the disc.",
        "Tip the disc slowly. Picture 1 of a section lights first, at about "
        f"{tilts[0]} degrees of tilt; picture {min(levels, 4)} lights last, at about {tilts[min(levels, 4) - 1]} degrees.",
        "If you look at the disc from in front instead of from above, 3 and 9 o'clock can show their pictures in",
        "the opposite order (last picture first) as you tip the disc toward you.",
        "",
    ]
    for axis, text in (
        ("left/right", "Tip the disc LEFT or RIGHT"),
        ("toward/away", "Tip the disc TOWARD you or AWAY from you"),
        ("both", "Tip either way (diagonal spot)"),
    ):
        mine = [s for s in sections if s.axis() == axis]
        if mine:
            lines.append(f"{text}: " + ", ".join(f"{s.label()} ({s.levels} picture{'s' if s.levels != 1 else ''})" for s in mine))
    lines += [
        "",
        "Sections on the same line (12 and 6, or 3 and 9) light at the same time, at the same tilt.",
        "Sections on different lines (12 and 3) never light together: tip the other way to switch.",
    ]
    return "\n".join(lines) + "\n"
