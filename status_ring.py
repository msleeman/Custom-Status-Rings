#!/usr/bin/env python
"""
status_ring.py - make a plate of custom condition / status rings for Bambu Studio.

Type up to 21 words (one per ring). They are repeated until the plate is
full: 24 rings on the A1 by default (hang-off letters; 35 with letters on the ring).

The ring:
  * flat ring, 26.4 mm inside diameter (fits a 1 inch / 25.4 mm base with 1 mm to spare),
    38.1 mm (1.5 inch) outside diameter, 0.8 mm thick (0.6 to 2.0 mm per ring)
  * the word printed twice, at 12 and 6 o'clock, raised 1.9 mm (2.7 mm total),
    3.35 mm cap height, letter tops pointing at the center
  * long words are squeezed sideways so the two copies never meet
  * "hang off" style (the default): bigger 4.5 mm letters centered on the
    outer edge, half on the ring and half off it; those letters print as solid columns from the bed
  * the font is always Tahoma Bold (choosing a font was removed: it made the
    tool less usable)

Output is a Bambu Studio 3MF: every ring is one object with two parts,
"ring" and "text". Each ring can use any of the 4 filaments (AMS slots) for
its ring and for its letters; the default is ring = 1, letters = 2.

Printer: only the Bambu Lab A1 for now (256 x 256 mm plate, 24 rings when full with the
default hang-off letters, 35 when every ring has its letters on the ring; the top-left spot is kept for the
prime tower). Each 3MF is a full Bambu project: A1 printer, 0.20mm Standard, 4 x
Bambu PLA Basic in your AMS colors, and the prime tower placed in that spot.
In the window, "AMS colors..." sets what is in each AMS slot (for the preview
only), "Fill A1 plate" repeats your rings until the plate is full, and
"Preview plate..." shows the whole plate.

Install once (PowerShell or CMD):
    py -m pip install numpy shapely trimesh mapbox-earcut fonttools

Use:
    py status_ring.py                                   (opens the window)
    py status_ring.py HASTE SLOWED HEX                  (24 rings = full A1 plate, 8 of each)
    py status_ring.py HASTE@3/2 SLOWED@4/2 HEX@1/3      (word@RING/LETTERS filaments)
    py status_ring.py HASTE@3/2/onring HEX              (HASTE with its letters on the ring)
    py status_ring.py "BARDIC INSPIRATION@1/2/hang"     (letters hang off the edge)
    py status_ring.py HASTE SLOWED --ring-filament 4 --text-filament 2
    py status_ring.py HASTE SLOWED HEX --count 9 --out buffs.3mf
    py status_ring.py --list my_conditions.txt          (lines: word | ring | letters | style | thickness)
    py status_ring.py HASTE --no-fill                   (just one ring)
"""
from __future__ import annotations

import argparse
import functools
import json
import logging
import math
import os
import re
import string
import sys
import uuid
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NamedTuple

try:
    import numpy as np
    import shapely
    import shapely.affinity
    from shapely.geometry import MultiPolygon, Point, Polygon
    from shapely.ops import unary_union
    import trimesh
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTCollection, TTFont
except ImportError as exc:  # pragma: no cover
    sys.exit(
        f"Missing dependency ({exc.name}). Run:\n"
        "  py -m pip install numpy shapely trimesh mapbox-earcut fonttools"
    )

PLATE_SIZE = 21               # slots in the window
# Ring thickness (the flat ring under the letters), settable per ring.
DEFAULT_THICKNESS = 0.8       # mm, four 0.2 mm layers
DEFAULT_HANG = True           # letters hang half off the edge by default; "on ring" is an Advanced option
APP_NAME = "Custom Status Rings"
APP_VERSION = "1.0.0"         # shown by --version; installer/build.ps1 reads it for the setup file
MIN_THICKNESS, MAX_THICKNESS = 0.6, 2.0
THICKNESS_STEP = 0.2          # mm: 0.6, 0.8, 1.0 ... 2.0 - one 0.2 mm layer per step, so it prints exactly
MAX_FILAMENTS = 4              # AMS slots to choose from (raise this if you have more)
DEFAULT_RING_FILAMENT = 4      # empty slots and words without @: a 4 Black ring ...
DEFAULT_TEXT_FILAMENT = 3      # ... with 3 White letters (the AMS order in Default.txt / DEFAULT_AMS)

# Only the Bambu Lab A1 is supported for now: its bed is 256 x 256 mm.
PRINTER_NAME = "Bambu Lab A1"
A1_BED = 256.0

# Filament colors for the preview only (the real color is whatever is loaded in the AMS).
# Approximate Bambu PLA Basic colors; "Custom..." in the window picks any other color.
FILAMENT_COLORS = {
    "Black": "#1a1a1a", "White": "#f5f5f5", "Gray": "#8e9089", "Light Gray": "#d1d3d5",
    "Silver": "#a6a9aa", "Brown": "#9d432c", "Beige": "#f7e6de", "Red": "#c12e1f",
    "Orange": "#ff6a13", "Yellow": "#f4ee2a", "Gold": "#e4bd68", "Green": "#00ae42",
    "Cyan": "#0086d6", "Blue": "#0a2989", "Purple": "#5e43b7", "Pink": "#f55a74",
    "Magenta": "#ec008c",
}
DEFAULT_AMS = [("Red", "#c12e1f"), ("Green", "#00ae42"), ("White", "#f5f5f5"), ("Black", "#1a1a1a")]  # as Default.txt
SETTINGS_FILE = Path.home() / ".status_ring_settings.json"
ICON_ICO = Path(__file__).resolve().parent / "assets" / "icon.ico"
ICON_PNG = Path(__file__).resolve().parent / "assets" / "icon.png"
# The rings the window starts with when nothing was ever loaded or typed (or every slot was left
# empty). It is an ordinary ring list - edit it (or Save list... over it) to change the default.
DEFAULT_LIST = Path(__file__).resolve().parent / "Default.txt"



# --------------------------------------------------------------------------
# Parameters
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class RingParams:
    inner_r: float = 13.20          # mm  (26.4 mm hole)
    outer_r: float = 19.05          # mm  (38.1 mm across)
    base_height: float = 0.80       # mm, the flat ring
    text_height: float = 1.90       # mm the letters stand above the ring
    cap_height: float = 3.35        # mm, letter height
    baseline_r: float = 18.55       # mm, radius of the letter baseline (letter bottoms)
    letter_spacing: float = 0.75    # mm extra between letters
    copies: int = 2                 # word printed this many times around the ring (1 or 2)
    # The ring is built with the words at 3 and 9 o'clock and
    # then turned by this many degrees: -90 = a quarter turn clockwise, so the words sit at
    # 12 and 6 o'clock, in the previews, on the plate and in the 3MF.
    rotation: float = -90.0
    # "hang off" style: bigger letters centered on the outer edge, half on the ring and half off it.
    # The letters then print as solid columns from the bed, so the part off the ring is supported.
    hang_off: bool = False
    hang_cap_height: float = 4.50   # mm, letter height in the hang-off style
    hang_fraction: float = 0.50     # share of the letter height that sticks out past the edge
    min_condense: float = 0.55      # never squeeze letters narrower than this
    segments: int = 256             # facets on the full circle
    curve_steps: int = 8            # segments per font curve
    uppercase: bool = True
    font_path: str | None = None

    @property
    def total_height(self) -> float:
        return self.base_height + self.text_height

    def hanging(self) -> "RingParams":
        """These settings in the hang-off style (bigger letters, baseline outside the ring)."""
        if self.hang_off:
            return self
        return replace(self, hang_off=True, cap_height=self.hang_cap_height,
                       baseline_r=self.outer_r + self.hang_cap_height * self.hang_fraction)


# --------------------------------------------------------------------------
# Font: locked to Tahoma Bold
# --------------------------------------------------------------------------
# NOTE: choosing a font was removed on purpose - it made the tool less usable. There used to be
# a "Choose font..." window (a list of the installed Windows fonts), "Use Tahoma Bold" and
# "Font file..." buttons, a font label, and --font / --list-fonts on the command line.
# The font is now always Tahoma Bold (regular Tahoma's strokes are too thin to print this small).
# RingParams.font_path is kept only for developer tests with another font file.
FONT_NAME = "Tahoma Bold"
# The Windows font folder, from the system variable (usually C:\Windows\Fonts).
WINDOWS_FONTS = os.path.join(os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows", "Fonts")
_TAHOMA_BOLD = [
    os.path.join(WINDOWS_FONTS, "tahomabd.ttf"),          # Windows (comes with it)
    "/System/Library/Fonts/Supplemental/Tahoma Bold.ttf",  # macOS
    "/Library/Fonts/Tahoma Bold.ttf",
]


def find_font(font_path: str | None = None) -> str:
    """Tahoma Bold. (font_path is only for the developer tools.)"""
    if font_path:
        if os.path.isfile(font_path):
            return font_path
        raise FileNotFoundError(f"Font not found: {font_path}")
    for cand in _TAHOMA_BOLD:
        if os.path.isfile(cand):
            return cand
    raise FileNotFoundError(f"{FONT_NAME} (tahomabd.ttf) was not found in {WINDOWS_FONTS}. "
                            "It comes with Windows; reinstall it to make rings.")


logging.getLogger("fontTools").setLevel(logging.ERROR)   # odd font headers are harmless here


@functools.lru_cache(maxsize=16)
def _load_font(path: str) -> TTFont:
    if path.lower().endswith((".ttc", ".otc")):
        return TTCollection(path).fonts[0]
    return TTFont(path)


def _char_map(font: TTFont) -> dict:
    """Character -> glyph name."""
    return font.getBestCmap() or {}


class _FlattenPen(BasePen):
    """Collects glyph outlines as polylines (curves are sampled)."""

    def __init__(self, glyph_set, steps: int):
        super().__init__(glyph_set)
        self.steps = steps
        self.contours: list[list[tuple[float, float]]] = []
        self._cur: list[tuple[float, float]] = []

    def _moveTo(self, pt):
        self._cur = [pt]

    def _lineTo(self, pt):
        self._cur.append(pt)

    def _curveToOne(self, p1, p2, p3):
        p0 = self._cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t**2, t**3
            self._cur.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                              a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

    def _qCurveToOne(self, p1, p2):
        p0 = self._cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t**2
            self._cur.append((a * p0[0] + b * p1[0] + c * p2[0],
                              a * p0[1] + b * p1[1] + c * p2[1]))

    def _closePath(self):
        if len(self._cur) >= 3:
            self.contours.append(self._cur)
        self._cur = []

    _endPath = _closePath


def _signed_area(pts) -> float:
    a = np.asarray(pts)
    x, y = a[:, 0], a[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _contours_to_geom(contours):
    """Even/odd style fill: a contour is a hole if it sits inside an odd number of others.
    (Works for TrueType and CFF fonts regardless of their winding convention.)"""
    polys = [Polygon(c).buffer(0) for c in contours]
    polys = [p for p in polys if not p.is_empty and p.area > 1e-9]
    if not polys:
        return None
    geom = None
    order = sorted(range(len(polys)), key=lambda i: -polys[i].area)
    for i in order:
        p = polys[i]
        depth = sum(1 for j in order if j != i and polys[j].area > p.area
                    and polys[j].contains(p.representative_point()))
        if geom is None:
            geom = p
        elif depth % 2 == 0:
            geom = geom.union(p)
        else:
            geom = geom.difference(p)
    return geom if geom is not None and not geom.is_empty else None


@dataclass
class TextLayout:
    glyphs: list                 # shapely geometries in (u, v) mm, u along the baseline
    width: float                 # mm along the baseline, first ink to last ink
    missing: list = field(default_factory=list)


@functools.lru_cache(maxsize=512)
def _glyph_outline(font_path: str, name: str, steps: int):
    font = _load_font(font_path)
    pen = _FlattenPen(font.getGlyphSet(), steps)
    font.getGlyphSet()[name].draw(pen)
    return _contours_to_geom(pen.contours)


def layout_text(text: str, p: RingParams) -> TextLayout:
    path = find_font(p.font_path)
    font = _load_font(path)
    cmap = _char_map(font)
    gs = font.getGlyphSet()

    # Cap height in font units: prefer OS/2, else measure an 'H'.
    cap_units = getattr(font["OS/2"], "sCapHeight", 0) if "OS/2" in font else 0
    if not cap_units and ord("H") in cmap:
        pen = _FlattenPen(gs, 4)
        gs[cmap[ord("H")]].draw(pen)
        cap_units = max(y for c in pen.contours for _, y in c)
    if not cap_units:
        cap_units = font["head"].unitsPerEm * 0.7
    scale = p.cap_height / cap_units

    glyphs, x, missing = [], 0.0, []
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            missing.append(ch)
            continue
        adv = font["hmtx"][name][0] * scale
        if not ch.isspace():
            geom = _glyph_outline(path, name, p.curve_steps)
            if geom is not None:
                geom = shapely.affinity.scale(geom, scale, scale, origin=(0, 0))
                glyphs.append(shapely.affinity.translate(geom, xoff=x))
        x += adv + p.letter_spacing
    if glyphs:
        # measure and center on the ink, so side bearings do not shift the word
        x0 = min(g.bounds[0] for g in glyphs)
        x1 = max(g.bounds[2] for g in glyphs)
        glyphs = [shapely.affinity.translate(g, xoff=-x0) for g in glyphs]
        width = x1 - x0
    else:
        width = 0.0
    return TextLayout(glyphs, width, missing)


# --------------------------------------------------------------------------
# 2D shapes
# --------------------------------------------------------------------------
def ring_outline(p: RingParams):
    """Top-down outline of the flat ring: a plain annulus."""
    res = max(16, p.segments // 4)
    return Point(0, 0).buffer(p.outer_r, quad_segs=res).difference(
        Point(0, 0).buffer(p.inner_r, quad_segs=res))


def _arc_limit(p: RingParams) -> float:
    """Degrees one copy of the word may span: just enough to keep the copies apart."""
    return 340.0 / max(1, int(p.copies)) - 15.0


def bend_text(layout: TextLayout, p: RingParams):
    """Wrap the flat word around the ring, once per copy.
    Returns (polygons, arc_degrees_per_copy, condense, shrink).

    Too long for its space: first squeeze the letters sideways (down to
    min_condense), then make the whole word smaller (shrink < 1)."""
    R = p.baseline_r
    copies = max(1, int(p.copies))
    limit = _arc_limit(p)
    arc = math.degrees(layout.width / R)
    condense = shrink = 1.0
    if arc > limit:
        condense = max(limit / arc, p.min_condense)
        arc = math.degrees(layout.width * condense / R)
    if arc > limit:
        shrink = limit / arc
        arc = limit
    centers = [math.radians(360.0 * k / copies) for k in range(copies)]   # 0 deg (and 180 deg)

    polys = []
    for c in centers:
        start = c - math.radians(arc) / 2

        def to_ring(coords, start=start):
            u = coords[:, 0] * condense * shrink
            v = coords[:, 1] * shrink
            theta = start + u / R          # counter-clockwise
            r = R - v                      # letter tops point at the ring center
            return np.column_stack((r * np.cos(theta), r * np.sin(theta)))

        for g in layout.glyphs:
            g = shapely.segmentize(g, 0.2)  # straight edges must become arcs
            g = shapely.transform(g, to_ring).buffer(0)
            if not g.is_empty:
                polys.append(g)
    return polys, arc, condense, shrink


# --------------------------------------------------------------------------
# Meshes
# --------------------------------------------------------------------------
def _parts(geom):
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon) and not g.is_empty]


def _extrude(poly: Polygon, height: float) -> trimesh.Trimesh | None:
    """Extrude a polygon. Retries with light simplification if the triangulator
    produces a leaky mesh (near-collinear points are the usual culprit)."""
    best = None
    for tol in (0.0, 0.002, 0.01, 0.03):
        q = poly.simplify(tol, preserve_topology=True) if tol else poly
        if q.is_empty or not isinstance(q, Polygon) or q.area < 1e-4:
            continue
        mesh = trimesh.creation.extrude_polygon(q, height)
        if mesh.is_watertight:
            return mesh
        best = best or mesh
    return best


def _extrude_all(geom, height: float, z0: float) -> trimesh.Trimesh | None:
    pieces = [m for m in (_extrude(g, height) for g in _parts(geom)) if m is not None]
    if not pieces:
        return None
    mesh = trimesh.util.concatenate(pieces)
    mesh.apply_translation([0, 0, z0])
    mesh.merge_vertices()
    return mesh


@dataclass
class RingBuild:
    text: str
    ring: trimesh.Trimesh
    lettering: trimesh.Trimesh | None
    outline: object              # shapely geometry of the ring (top view)
    letters: object              # shapely geometry of the text (top view)
    arc_degrees: float
    condense: float
    shrink: float                # < 1 when the word had to be made smaller to fit
    cap_height: float            # mm, final letter height
    clipped: float               # mm^2 of lettering cut off because it hung off the ring
    missing: list
    label: str = ""              # name shown in Bambu Studio
    hang: bool = DEFAULT_HANG    # True for the hang-off letter style (the default)
    thickness: float = DEFAULT_THICKNESS   # mm, the flat ring
    footprint: object = None     # Footprint on the plate (None: from the outline)

    def __post_init__(self):
        if not self.label:
            self.label = string.capwords(self.text.lower())

    @property
    def half_x(self) -> float:
        if self.footprint is not None:
            return float(self.footprint.half_x)
        return float(max(abs(self.outline.bounds[0]), abs(self.outline.bounds[2])))

    @property
    def half_y(self) -> float:
        if self.footprint is not None:
            return float(self.footprint.half_y)
        return float(max(abs(self.outline.bounds[1]), abs(self.outline.bounds[3])))


class RingShapes(NamedTuple):
    """Top view of one ring, without the 3D meshes (fast; used by the previews)."""
    text: str                    # the word as printed (upper case unless keep-case)
    label: str                   # the word as typed
    outline: object              # shapely geometry of the ring
    letters: object              # shapely geometry of the letters (None if no letters)
    arc_degrees: float
    condense: float
    shrink: float
    clipped: float
    missing: list


@functools.lru_cache(maxsize=256)
def ring_shapes(text: str, p: RingParams = RingParams()) -> RingShapes:
    label = " ".join(text.split())
    text = label.upper() if p.uppercase else label
    if not text:
        raise ValueError("Type at least one character.")
    layout = layout_text(text, p)
    polys, arc, condense, shrink = bend_text(layout, p)
    outline = ring_outline(p)
    if p.hang_off:
        # letters may stick out past the rim, but never into the hole:
        # the same outline with the rim pushed out past the letters
        allowed = ring_outline(replace(p, outer_r=p.baseline_r + p.cap_height))
    else:
        allowed = outline                       # never let letters hang over the edge
    letters = unary_union(polys) if polys else None
    clipped = 0.0
    if letters is not None:
        kept = letters.intersection(allowed)
        clipped = letters.area - kept.area
        letters = kept if not kept.is_empty else None
    # turn the finished ring so the words sit at 12 and 6 o'clock
    outline = _turn(outline, p)
    letters = _turn(letters, p) if letters is not None else None
    return RingShapes(text, label, outline, letters, arc, condense, shrink, clipped, list(layout.missing))


def _turn(geom, p: RingParams):
    return shapely.affinity.rotate(geom, p.rotation, origin=(0, 0)) if p.rotation else geom


def shown_outline(p: RingParams = RingParams()):
    """The ring outline as it is printed and shown (turned by p.rotation)."""
    return _turn(ring_outline(p), p)


def build_ring(text: str, p: RingParams = RingParams()) -> RingBuild:
    s = ring_shapes(text, p)
    if p.hang_off and s.letters is not None:
        # hang-off: the letters are solid columns from the bed to the top (so the part past
        # the rim is supported), and the ring has matching cut-outs so the parts never overlap
        ring = _extrude_all(s.outline.difference(s.letters), p.base_height, 0.0)
        lettering = _extrude_all(s.letters, p.total_height, 0.0)
    else:
        ring = _extrude_all(s.outline, p.base_height, 0.0)
        lettering = _extrude_all(s.letters, p.text_height, p.base_height) if s.letters is not None else None
    return RingBuild(s.text, ring, lettering, s.outline, s.letters, s.arc_degrees, s.condense, s.shrink,
                     p.cap_height * s.shrink, s.clipped, list(s.missing), s.label,
                     footprint=ring_footprint(p))


class Footprint(NamedTuple):
    """Half width / half depth of a ring on the plate (mm)."""
    half_x: float
    half_y: float


def ring_footprint(p: RingParams = RingParams()) -> Footprint:
    """Space one ring needs on the plate. Hang-off rings are bigger: their letters reach out to
    the baseline (plus a little for round letters), as far round as the longest allowed word."""
    b = ring_outline(p).bounds                 # worked out before the ring is turned
    hx, hy = max(abs(b[0]), abs(b[2])), max(abs(b[1]), abs(b[3]))
    if p.hang_off:
        reach = p.baseline_r + 0.05 * p.cap_height
        half_arc = math.radians(min(_arc_limit(p), 180.0) / 2)
        hx = max(hx, reach)
        hy = max(hy, reach * math.sin(half_arc))
    if round(p.rotation / 90) % 2:             # a quarter turn swaps width and depth
        hx, hy = hy, hx
    return Footprint(hx, hy)


def full_plate_count(p: RingParams = RingParams(), bed: float = A1_BED) -> int:
    """How many rings fit on one plate (35 on the A1 with the default ring: a 6 x 6 grid with the
    top-left spot kept for the prime tower)."""
    cols, rows, *_ = plate_capacity([ring_footprint(p)], bed)
    return cols * rows - (1 if PRIME_TOWER_SPOT else 0)


# --------------------------------------------------------------------------
# Ring list: up to 21 entries, repeated to fill the plate (36 on the A1)
# --------------------------------------------------------------------------
class RingSpec(NamedTuple):
    """One ring to print: its word, the filament (AMS slot) for the ring and for the
    letters, whether the letters hang off the edge, and how thick the flat ring is
    (mm; the letters always stand text_height above it)."""
    word: str
    ring: int = DEFAULT_RING_FILAMENT
    text: int = DEFAULT_TEXT_FILAMENT
    hang: bool = DEFAULT_HANG
    thickness: float = DEFAULT_THICKNESS


# Words older list files and command lines used for a setting that no longer exists; they are
# accepted and ignored so those files still load.
_OLD_WORDS = {"notch", "notches", "notched", "no notch", "no-notch", "nonotch", "no notches",
              "no-notches", "none", "plain", "yes", "y", "1", "no", "n", "0"}
_HANG_WORDS = {"hang": True, "hang off": True, "hang-off": True, "hangoff": True, "hanging": True,
               "on ring": False, "on-ring": False, "onring": False, "flat": False}


def _parse_filament(field: str, default: int, src: str) -> int:
    """'3' or '3 Red' (the color name is only a reminder) -> 3."""
    field = field.strip()
    if not field:
        return default
    m = re.match(r"^(\d+)\b", field)
    if not m:
        raise ValueError(f"{src!r}: filament should start with a number 1 to {MAX_FILAMENTS}")
    f = int(m.group(1))
    if not 1 <= f <= MAX_FILAMENTS:
        raise ValueError(f"{src!r}: filament must be 1 to {MAX_FILAMENTS}")
    return f


def _thickness_choices() -> str:
    n = int(round((MAX_THICKNESS - MIN_THICKNESS) / THICKNESS_STEP))
    return ", ".join(f"{MIN_THICKNESS + i * THICKNESS_STEP:.1f}" for i in range(n + 1))


def snap_thickness(t: float) -> float:
    """The nearest allowed thickness: kept to MIN..MAX and rounded to the 0.2 mm step
    (halves round up, so 0.9 -> 1.0 and 1.1 -> 1.2)."""
    t = min(MAX_THICKNESS, max(MIN_THICKNESS, float(t)))
    k = math.floor((t - MIN_THICKNESS) / THICKNESS_STEP + 0.5 + 1e-9)
    return round(MIN_THICKNESS + k * THICKNESS_STEP, 1)


def check_thickness(t: float, src: str = "") -> float:
    """A ring thickness in mm as typed in a list file or on the command line: it must be one of
    MIN_THICKNESS..MAX_THICKNESS in THICKNESS_STEP steps (0.6, 0.8, 1.0 ... 2.0)."""
    t = float(t)
    where = f"{src}: " if src else ""
    if not MIN_THICKNESS - 1e-9 <= t <= MAX_THICKNESS + 1e-9:
        raise ValueError(f"{where}ring thickness {t:g} mm should be {MIN_THICKNESS:g} to {MAX_THICKNESS:g} mm")
    if abs(snap_thickness(t) - t) > 1e-6:
        raise ValueError(f"{where}ring thickness {t:g} mm should be in {THICKNESS_STEP:g} mm steps: "
                         f"{_thickness_choices()}")
    return snap_thickness(t)


_THICK_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*mm$")


def _parse_options(fields: list[str], hang: bool, thickness: float,
                   src: str) -> tuple[bool, float]:
    """The optional words after the filaments, in any order: 'hang off' / 'on ring' and a
    ring thickness like '1.2 mm'."""
    for field in fields:
        key = " ".join(field.strip().lower().split())
        if not key:
            continue
        m = _THICK_RE.match(key)
        if m:
            thickness = check_thickness(float(m.group(1)), repr(src))
        elif key in _HANG_WORDS:
            hang = _HANG_WORDS[key]
        elif key not in _OLD_WORDS:
            raise ValueError(f"{src!r}: {field.strip()!r} should be 'hang off', "
                             "'on ring' or a thickness like '1.2 mm'")
    return hang, thickness


def parse_spec(s: str, ring: int = DEFAULT_RING_FILAMENT, text: int = DEFAULT_TEXT_FILAMENT,
               hang: bool = DEFAULT_HANG, thickness: float = DEFAULT_THICKNESS) -> RingSpec:
    """Read one ring entry.

    'Haste'                          -> default filaments, letters hanging off
    'Haste | 3 | 1'                  -> ring filament 3, letters filament 1
    'Haste | 3 Red | 1 Gray | hang off | 0.8 mm'  (list files; color names are ignored)
    'Haste@3/1'  'Haste@3/1/onring'  'Haste@3/1/1.2mm'  (command line)"""
    src = s
    s = s.strip()
    if "|" in s:
        word, *rest = [f.strip() for f in s.split("|")]
        rest = [x for f in rest for x in f.split(",")]     # 'Slowed | 4, 1' works too
    else:
        m = re.match(r"^(.*)@(\s*\d[^@]*)$", s)        # last '@' followed by a filament number
        word, rest = (m.group(1), re.split(r"[/,]", m.group(2))) if m else (s, [])
    word = word.strip()
    if len(word) >= 2 and word[0] == word[-1] and word[0] in "\"'":
        word = word[1:-1].strip()             # "Hunter's Mark" typed with quotes in a list file
    rest += [""] * (2 - len(rest))
    hang, thickness = _parse_options(rest[2:], hang, thickness, src)
    return RingSpec(word, _parse_filament(rest[0], ring, src), _parse_filament(rest[1], text, src),
                    hang, thickness)


def format_spec(s: RingSpec, ams=None) -> str:
    """'Haste | 3 Red | 1 Gray | on ring | 0.8 mm' (color names only when ams is given)."""
    def fil(k):
        return f"{k} {ams[k - 1][0]}" if ams and k <= len(ams) else str(k)
    return (f"{s.word} | {fil(s.ring)} | {fil(s.text)}"
            f" | {'hang off' if s.hang else 'on ring'} | {s.thickness:g} mm")


def plan_plate(specs: list, count: int = PLATE_SIZE, fill: bool = True) -> list[RingSpec]:
    """Turn the typed words into the list of rings to print.

    specs: RingSpec items (plain strings are accepted and get the defaults).
    fill=True : repeat the entries until there are `count` rings, as evenly as
                possible (earlier entries get the extra ring when it does not divide).
    fill=False: one ring per entry.
    Repeats of an entry are kept next to each other on the plate."""
    specs = [s if isinstance(s, RingSpec) else RingSpec(str(s)) for s in specs]
    specs = [s._replace(word=s.word.strip()) for s in specs if s.word and s.word.strip()]
    if not specs:
        return []
    if not fill or len(specs) >= count:
        return specs
    base, extra = divmod(count, len(specs))
    out = []
    for i, s in enumerate(specs):
        out += [s] * (base + (1 if i < extra else 0))
    return out


def _spec_tags(s: RingSpec) -> str:
    return (("" if s.hang else ", on ring")
            + ("" if s.thickness == DEFAULT_THICKNESS else f", {s.thickness:g} mm"))


def summarize(plan: list[RingSpec]) -> str:
    seen: dict[RingSpec, int] = {}
    for s in plan:
        seen[s] = seen.get(s, 0) + 1
    return ", ".join(f"{s.word}{f' x{n}' if n > 1 else ''} [{s.ring}/{s.text}{_spec_tags(s)}]"
                     for s, n in seen.items())


def spec_params(spec: RingSpec, p: RingParams) -> RingParams:
    """The ring settings for one entry: p with its thickness, in the hang-off style
    when the entry asks for it."""
    q = p
    if spec.thickness != q.base_height:
        q = replace(q, base_height=spec.thickness)
    return q.hanging() if spec.hang else q


def plate_fit(specs: list, p: RingParams = RingParams(), bed: float = A1_BED) -> int:
    """How many rings fit on one plate for these entries (35 on the A1, 24 with hang-off rings;
    one grid spot is kept for the prime tower)."""
    kinds = {s.hang for s in specs if isinstance(s, RingSpec) and s.word.strip()} or {DEFAULT_HANG}
    fps = [ring_footprint(spec_params(RingSpec("x", hang=h), p)) for h in kinds]
    cols, rows, *_ = plate_capacity(fps, bed)
    return cols * rows - (1 if PRIME_TOWER_SPOT else 0)


_AMS_LINE = re.compile(r"^#\s*ams\s+(\d+)\s*\|\s*([^|]*?)\s*\|\s*(#[0-9a-fA-F]{6})\s*$", re.I)
_SETTING_LINE = re.compile(r"^#\s*setting\s+([^|]+?)\s*\|\s*(.*?)\s*$", re.I)
MAX_SPACING = 1.5             # mm, the letter spacing slider's range is 0 to this


class PlateOptions(NamedTuple):
    """The window's settings that are not per ring. rings=None means a full plate."""
    advanced: bool = False       # Advanced switch (only shows / hides the Hang off and Thick mm columns)
    copies: int = 2              # word printed twice (2) or once (1)
    spacing: float = RingParams.letter_spacing   # mm extra between letters
    repeat: bool = True          # "Repeat the slots to make N rings"
    rings: int | None = None     # N; None = a full plate (follows what fits)


def _clean_options(o: PlateOptions) -> PlateOptions:
    rings = o.rings if isinstance(o.rings, int) and o.rings >= 1 else None
    return PlateOptions(bool(o.advanced), 1 if o.copies == 1 else 2,
                        round(min(MAX_SPACING, max(0.0, float(o.spacing))), 2), bool(o.repeat), rings)


def _on_off(v: str) -> bool | None:
    v = v.strip().lower()
    return True if v in ("on", "yes", "true", "1") else False if v in ("off", "no", "false", "0") else None


def read_list_options(path: str) -> PlateOptions:
    """The '#setting name | value' lines of a list file. Settings a file does not have (older lists)
    get the defaults."""
    o = PlateOptions()._asdict()
    for ln in Path(path).read_text(encoding="utf-8-sig").splitlines():
        m = _SETTING_LINE.match(ln.strip())
        if not m:
            continue
        key, val = " ".join(m.group(1).lower().split()), m.group(2).strip().lower()
        if key == "advanced" and _on_off(val) is not None:
            o["advanced"] = _on_off(val)
        elif key == "word printed" and val in ("twice", "once"):
            o["copies"] = 2 if val == "twice" else 1
        elif key == "letter spacing":
            mm = re.match(r"^(\d+(?:\.\d+)?)\s*(mm)?$", val)
            if mm:
                o["spacing"] = float(mm.group(1))
        elif key == "repeat" and _on_off(val) is not None:
            o["repeat"] = _on_off(val)
        elif key == "rings":
            if val in ("full", "full plate"):
                o["rings"] = None
            elif re.match(r"^\d+$", val):
                o["rings"] = int(val)
    return _clean_options(PlateOptions(**o))


def format_options(o: PlateOptions) -> list[str]:
    o = _clean_options(o)
    return ["# Window settings (Load list puts these back too):",
            f"#setting advanced | {'on' if o.advanced else 'off'}",
            f"#setting word printed | {'twice' if o.copies == 2 else 'once'}",
            f"#setting letter spacing | {o.spacing:g} mm",
            f"#setting repeat | {'on' if o.repeat else 'off'}",
            f"#setting rings | {'full plate' if o.rings is None else o.rings}"]


def read_list_file(path: str, ring: int = DEFAULT_RING_FILAMENT, text: int = DEFAULT_TEXT_FILAMENT,
                   hang: bool = DEFAULT_HANG, thickness: float = DEFAULT_THICKNESS) -> list[RingSpec]:
    """One ring per line: 'Haste' or 'Haste | ring | letters | hang off | 1.2 mm'.
    # starts a comment."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    return [parse_spec(ln, ring, text, hang, thickness) for ln in lines
            if ln.strip() and not ln.lstrip().startswith("#")]


def read_list_colors(path: str) -> dict[int, tuple[str, str]]:
    """The AMS colors saved in a list file ('#ams 1 | Gray | #8e9089' lines), {slot: (name, hex)}."""
    out = {}
    for ln in Path(path).read_text(encoding="utf-8-sig").splitlines():
        m = _AMS_LINE.match(ln.strip())
        if m and 1 <= int(m.group(1)) <= MAX_FILAMENTS:
            out[int(m.group(1))] = (m.group(2) or f"Filament {m.group(1)}", m.group(3).lower())
    return out


def write_list_file(path: str, specs: list[RingSpec], ams=None, options: PlateOptions | None = None) -> None:
    """Save the rings, with the ring and letter colors (ams: [[name, hex], ...] per AMS slot) and
    the window's plate options."""
    out = ["# Status rings - one ring per line: word | ring filament | letters filament | style"
           " | ring thickness",
           "# (the color names after the filament numbers are only reminders)"]
    if ams:
        out.append("# AMS colors (the window's preview loads these back):")
        out += [f"#ams {k} | {name} | {hx}" for k, (name, hx) in enumerate(ams, start=1)]
    if options is not None:
        out += format_options(options)
    out += [format_spec(s, ams) for s in specs]
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# 3MF writer (same layout Bambu Studio itself writes)
# --------------------------------------------------------------------------
_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
_NS = (f'xmlns="{_CORE}" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
       f'xmlns:p="{_PROD}" requiredextensions="p"')
_MODEL_REL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
_IDENTITY4 = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"


def _xml_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&apos;"))


def _mesh_object_xml(oid: int, mesh: trimesh.Trimesh) -> str:
    out = [f'  <object id="{oid}" p:UUID="{uuid.uuid4()}" type="model">', '   <mesh>', '    <vertices>']
    out += [f'     <vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in mesh.vertices]
    out += ['    </vertices>', '    <triangles>']
    out += [f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in mesh.faces]
    out += ['    </triangles>', '   </mesh>', '  </object>']
    return "\n".join(out)


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _.\-']+", "", text).strip().replace(" ", "_") or "ring"


def plate_capacity(builds: list[RingBuild], bed: float, gap: float = 2.0, margin: float = 6.0):
    px = 2 * max(b.half_x for b in builds) + gap
    py = 2 * max(b.half_y for b in builds) + gap
    cols = max(1, int((bed - 2 * margin + gap) // px))
    rows = max(1, int((bed - 2 * margin + gap) // py))
    return cols, rows, px, py


# The top-left spot of the grid stays empty for the prime tower (Bambu's A1 default puts the
# tower there too), so a full A1 plate is one ring short of the grid: 35 rings, 24 hang-off.
PRIME_TOWER_SPOT = True
PRIME_TOWER_WIDTH = 35.0          # mm, Bambu's A1 default
PRIME_TOWER_DEPTH_GUESS = 25.0    # mm, about what Bambu makes for 4 filaments (it sizes the tower itself)
PRIME_TOWER_BRIM = 3.0            # mm, the template's prime_tower_brim_width


def _layout_grid(builds, bed: float, gap: float = 2.0):
    """Grid spots centered on the bed (rows fill left to right, top to bottom); spot 0 is top left."""
    cols, rows, px, py = plate_capacity(builds, bed, gap)
    n = len(builds)
    spots = n + (1 if PRIME_TOWER_SPOT else 0)
    if spots > cols * rows:
        extra = " (one spot is kept for the prime tower)" if PRIME_TOWER_SPOT else ""
        raise ValueError(f"{n} rings do not fit on a {bed:.0f} mm bed (max {cols * rows - (spots - n)}){extra}.")
    cols = min(cols, spots)
    rows_used = math.ceil(spots / cols)
    x0 = bed / 2 - (cols - 1) * px / 2
    y0 = bed / 2 + (rows_used - 1) * py / 2
    return [(x0 + (i % cols) * px, y0 - (i // cols) * py) for i in range(spots)], px, py


def _layout_positions(builds, bed: float, gap: float = 2.0):
    """Where each ring goes on the plate (the top-left spot is left for the prime tower)."""
    spots, *_ = _layout_grid(builds, bed, gap)
    return spots[1:] if PRIME_TOWER_SPOT else spots


def prime_tower_box(builds, bed: float = A1_BED, gap: float = 2.0, clearance: float = 3.0):
    """(x, y, width, depth) of the prime tower in the free top-left spot, x/y being its front-left
    corner as Bambu's wipe_tower_x / wipe_tower_y. Uses the room up to the bed edges and keeps
    `clearance` mm plus the brim away from the neighbouring rings."""
    spots, px, py = _layout_grid(builds, bed, gap)
    hx = max(b.half_x for b in builds)
    hy = max(b.half_y for b in builds)
    cx, cy = spots[0]
    rings = spots[1:]
    right = [x - hx for x, y in rings if abs(y - cy) < py / 2 and x > cx]
    below = [y + hy for x, y in rings if abs(x - cx) < px / 2 and y < cy]
    x_lo, x_hi = 2.0, (min(right) - clearance if right else bed - 2.0)
    y_lo, y_hi = (max(below) + clearance if below else 2.0), bed - 2.0
    b = PRIME_TOWER_BRIM
    room_w, room_d = x_hi - x_lo - 2 * b, y_hi - y_lo - 2 * b
    w = max(10.0, min(PRIME_TOWER_WIDTH, room_w))
    d = PRIME_TOWER_DEPTH_GUESS
    x = x_lo + b + max(0.0, (room_w - w) / 2)
    y = y_lo + b + max(0.0, (room_d - d) / 2)
    return round(x, 2), round(y, 2), round(w, 2), d


def _with_filaments(builds, ring_extruder: int, text_extruder: int):
    """Accept plain RingBuilds or (RingBuild, ring_filament, text_filament) tuples."""
    return [b if isinstance(b, tuple) else (b, ring_extruder, text_extruder) for b in builds]


def write_3mf(builds: list, path: str, bed: float = A1_BED,
              ring_extruder: int = DEFAULT_RING_FILAMENT, text_extruder: int = DEFAULT_TEXT_FILAMENT,
              ams=None) -> None:
    """builds: RingBuild, or (RingBuild, ring_filament, text_filament) to pick filaments per ring.
    ams: [[name, "#rrggbb"], ...] per AMS slot - the filament colors written into the project."""
    rings = _with_filaments(builds, ring_extruder, text_extruder)
    pos = _layout_positions([b for b, *_ in rings], bed)
    top_objects, items, rels, cfg_objects, instances = [], [], [], [], []
    files: dict[str, str] = {}
    oid = 0
    for idx, ((b, ring_extruder, text_extruder), (x, y)) in enumerate(zip(rings, pos), start=1):
        ring_id, text_id, asm_id = oid + 1, oid + 2, oid + 3
        oid += 3
        sub = f"3D/Objects/ring_{idx}.model"
        sub_objs = [_mesh_object_xml(ring_id, b.ring)]
        parts = [(ring_id, "ring", ring_extruder, len(b.ring.faces))]
        if b.lettering is not None:
            sub_objs.append(_mesh_object_xml(text_id, b.lettering))
            parts.append((text_id, "text", text_extruder, len(b.lettering.faces)))
        files[sub] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_NS}>\n'
                      ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n'
                      + "\n".join(sub_objs) + '\n </resources>\n <build/>\n</model>\n')
        rels.append(f' <Relationship Target="/{sub}" Id="rel-{idx}" Type="{_MODEL_REL}"/>')
        comps = "\n".join(
            f'    <component p:path="/{sub}" objectid="{pid}" p:UUID="{uuid.uuid4()}" '
            f'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' for pid, *_ in parts)
        top_objects.append(f'  <object id="{asm_id}" p:UUID="{uuid.uuid4()}" type="model">\n'
                           f'   <components>\n{comps}\n   </components>\n  </object>')
        items.append(f'  <item objectid="{asm_id}" p:UUID="{uuid.uuid4()}" '
                     f'transform="1 0 0 0 1 0 0 0 1 {x:.4f} {y:.4f} 0" printable="1"/>')

        name = _xml_escape(f"Ring - {b.label}{_build_tags(b)}")
        part_xml = "".join(
            f'    <part id="{pid}" subtype="normal_part">\n'
            f'      <metadata key="name" value="{pname}"/>\n'
            f'      <metadata key="matrix" value="{_IDENTITY4}"/>\n'
            f'      <metadata key="extruder" value="{ext}"/>\n'
            f'      <mesh_stat face_count="{nf}" edges_fixed="0" degenerate_facets="0" facets_removed="0" '
            f'facets_reversed="0" backwards_edges="0"/>\n'
            f'    </part>\n' for pid, pname, ext, nf in parts)
        cfg_objects.append(
            f'  <object id="{asm_id}">\n'
            f'    <metadata key="name" value="{name}"/>\n'
            f'    <metadata key="extruder" value="{ring_extruder}"/>\n'
            f'    <metadata face_count="{sum(nf for *_, nf in parts)}"/>\n{part_xml}  </object>')
        instances.append(
            f'    <model_instance>\n      <metadata key="object_id" value="{asm_id}"/>\n'
            f'      <metadata key="instance_id" value="0"/>\n'
            f'      <metadata key="identify_id" value="{1000 + idx}"/>\n    </model_instance>')

    model_xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_NS}>\n'
        f' <metadata name="Application">BambuStudio-{BAMBU_VERSION}</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        ' <metadata name="Title">Status rings</metadata>\n'
        ' <resources>\n' + "\n".join(top_objects) + '\n </resources>\n'
        f' <build p:UUID="{uuid.uuid4()}">\n' + "\n".join(items) + '\n </build>\n</model>\n')
    config_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "\n".join(cfg_objects) + '\n'
        '  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n'
        '    <metadata key="locked" value="false"/>\n' + "\n".join(instances) + '\n  </plate>\n</config>\n')
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '</Types>\n')
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        f' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="{_MODEL_REL}"/>\n</Relationships>\n')
    model_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        + "\n".join(rels) + '\n</Relationships>\n')

    # A full Bambu project config: without it Bambu Studio says the file is from "an old version",
    # loads only the geometry and keeps the open project's filaments (so only 2 colors show).
    project = bambu_project_settings(ams, prime_tower_box([b for b, *_ in rings], bed))
    if project is not None:
        config_xml = config_xml.replace(
            '    <metadata key="locked" value="false"/>\n',
            '    <metadata key="locked" value="false"/>\n'
            '    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
            f'    <metadata key="filament_maps" value="{" ".join(["1"] * MAX_FILAMENTS)}"/>\n', 1)
    slice_info = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <header>\n'
        '    <header_item key="X-BBL-Client-Type" value="slicer"/>\n'
        f'    <header_item key="X-BBL-Client-Version" value="{BAMBU_VERSION}"/>\n'
        '  </header>\n</config>\n')

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("3D/3dmodel.model", model_xml)
        z.writestr("3D/_rels/3dmodel.model.rels", model_rels)
        for name, data in files.items():
            z.writestr(name, data)
        z.writestr("Metadata/model_settings.config", config_xml)
        if project is not None:
            z.writestr("Metadata/project_settings.config", json.dumps(project, indent=4))
        z.writestr("Metadata/slice_info.config", slice_info)


# --------------------------------------------------------------------------
# Bambu project settings (printer, process, 4 filaments, prime tower)
# --------------------------------------------------------------------------
BAMBU_VERSION = "02.09.02.62"
PROJECT_TEMPLATE = Path(__file__).resolve().parent / "templates" / "bambu_a1_project_settings.json"


@functools.lru_cache(maxsize=1)
def _project_template():
    try:
        return json.loads(PROJECT_TEMPLATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _luma(hx: str) -> float:
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _flush_volume(src: str, dst: str) -> int:
    """mm3 to purge going from color src to dst. Rough fit to Bambu's numbers for the A1
    (black -> white 677, white -> black 197); press "Flushing volumes" in Bambu to recalculate."""
    if src.lower() == dst.lower():
        return 0
    return int(round(197 + 480 * max(0.0, _luma(dst) - _luma(src))))


def bambu_project_settings(ams=None, tower=None, n: int = MAX_FILAMENTS) -> dict | None:
    """The Bambu Studio project config for an A1 with n filaments in the AMS colors.

    Made from templates/bambu_a1_project_settings.json (a real A1 project, see
    tools/make_project_template.py): every per-filament setting is grown from the template's
    filaments to n, the colors are set, and the prime tower goes where `tower` says
    ((x, y, width, depth) from prime_tower_box). Returns None if the template is missing."""
    t = _project_template()
    if t is None:
        return None
    s = json.loads(json.dumps(t["settings"]))            # deep copy
    k0 = t["source_filaments"]

    def grow(v, chunk=1):
        v = list(v)
        last = v[-chunk:]
        while len(v) < n * chunk:
            v += last
        return v[:n * chunk]

    for k in t["per_filament"]:
        if isinstance(s.get(k), list):
            s[k] = grow(s[k])
    for k, chunk in t["per_filament_chunks"].items():
        if isinstance(s.get(k), list):
            s[k] = grow(s[k], chunk)
    if isinstance(s.get("filament_dev_value_count"), list):   # 'name:4,4' -> 'name:4,4,4,4'
        s["filament_dev_value_count"] = [
            f"{e.split(':')[0]}:{','.join([e.split(':')[1].split(',')[-1]] * n)}" if ":" in e else e
            for e in s["filament_dev_value_count"]]
    for k in ("different_settings_to_system", "inherits_group"):   # [process, filament..., printer]
        v = s.get(k)
        if isinstance(v, list) and len(v) == k0 + 2:
            fil = v[1:-1]
            s[k] = [v[0]] + (fil + [fil[-1]] * n)[:n] + [v[-1]]

    colors = [(ams[i][1] if ams and i < len(ams) else DEFAULT_AMS[i % len(DEFAULT_AMS)][1]).upper()
               for i in range(n)]
    s["filament_colour"] = colors
    s["filament_multi_colour"] = list(colors)
    s["filament_colour_type"] = ["1"] * n
    s["default_filament_colour"] = [""] * n
    s["filament_self_index"] = [str(i + 1) for i in range(n)]
    s["filament_map"] = ["1"] * n
    s["flush_volumes_matrix"] = [str(_flush_volume(a, b)) for a in colors for b in colors]
    s["flush_volumes_vector"] = ["140"] * (2 * n)

    if tower is not None:
        x, y, w, _d = tower
        s["enable_prime_tower"] = "1"
        s["wipe_tower_x"] = [f"{x:g}"]
        s["wipe_tower_y"] = [f"{y:g}"]
        if abs(w - float(s.get("prime_tower_width", w))) > 1e-6:
            s["prime_tower_width"] = f"{w:g}"
            diffs = s.get("different_settings_to_system")
            if isinstance(diffs, list) and diffs and "prime_tower_width" not in diffs[0].split(";"):
                diffs[0] = ";".join(filter(None, diffs[0].split(";") + ["prime_tower_width"]))
    s["version"] = BAMBU_VERSION
    return s


def write_plates(builds: list, path: str, bed: float, **kw) -> list[str]:
    """Write one 3MF, or several (name_plate1.3mf, ...) if the rings do not fit one bed."""
    cols, rows, *_ = plate_capacity([b[0] if isinstance(b, tuple) else b for b in builds], bed)
    per = cols * rows - (1 if PRIME_TOWER_SPOT else 0)
    if len(builds) <= per:
        write_3mf(builds, path, bed, **kw)
        return [path]
    stem, ext = os.path.splitext(path)
    out = []
    for i in range(0, len(builds), per):
        pth = f"{stem}_plate{i // per + 1}{ext or '.3mf'}"
        write_3mf(builds[i:i + per], pth, bed, **kw)
        out.append(pth)
    return out


def build_plan(plan: list[RingSpec], p: RingParams):
    """Build each distinct (word, hang, thickness) once.
    Returns ([(RingBuild, ring_f, text_f), ...], {(word, hang, thickness): RingBuild})."""
    cache: dict[tuple, RingBuild] = {}
    rings = []
    for s in plan:
        key = (s.word, s.hang, s.thickness)
        if key not in cache:
            cache[key] = build_ring(s.word, spec_params(s, p))
            cache[key].hang, cache[key].thickness = s.hang, s.thickness
        rings.append((cache[key], s.ring, s.text))
    return rings, cache


def _build_tags(b: RingBuild) -> str:
    """' (on ring, 1.2 mm)' etc. for names and messages."""
    tags = (([] if b.hang else ["on ring"])
            + ([f"{b.thickness:g} mm"] if b.thickness != DEFAULT_THICKNESS else []))
    return f" ({', '.join(tags)})" if tags else ""


def write_stls(b: RingBuild, stem: str) -> list[str]:
    out = [f"{stem}_ring.stl"]
    b.ring.export(out[0])
    if b.lettering is not None:
        out.append(f"{stem}_text.stl")
        b.lettering.export(out[1])
    return out


def describe(b: RingBuild) -> str:
    msg = f"{b.text!r}{_build_tags(b)}: {b.arc_degrees:.0f} deg per copy"
    if b.condense < 1:
        msg += f", letters squeezed to {b.condense:.0%}"
    if b.shrink < 1:
        msg += f", letters made smaller ({b.cap_height:.1f} mm tall) to fit"
        if b.cap_height < 2.2:
            msg += " - WARNING: probably too small to read, use a shorter word"
    if b.clipped > 0.05:
        msg += f", WARNING {b.clipped:.1f} mm2 of lettering cut off (too long, shorten it)"
    if b.missing:
        msg += f", font has no glyph for: {' '.join(b.missing)}"
    return msg


# --------------------------------------------------------------------------
# Window (tkinter ships with Python on Windows)
# --------------------------------------------------------------------------
def _load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:                          # noqa: BLE001  (missing or damaged: start fresh)
        return {}


def _save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


def _saved_slots(saved: dict, ring_default: int, text_default: int) -> list[RingSpec] | None:
    """The rings saved when the window last closed, or None when there are none (or all slots
    were empty). Slots are {"word", "ring", "letters", "hang", "thickness"}; older settings
    files used lists [word, ring, letters, (unused), hang, thickness]."""
    ok = range(1, MAX_FILAMENTS + 1)
    out = []
    try:
        for e in saved.get("slots") or []:
            if isinstance(e, dict):
                w, r, t, h, th = (e.get("word", ""), e.get("ring"), e.get("letters"),
                                  e.get("hang", DEFAULT_HANG), e.get("thickness", DEFAULT_THICKNESS))
            else:
                w, r, t = e[0], e[1], e[2]
                h = e[4] if len(e) > 4 else DEFAULT_HANG
                th = e[5] if len(e) > 5 else DEFAULT_THICKNESS
            r = int(r) if r is not None and int(r) in ok else ring_default
            t = int(t) if t is not None and int(t) in ok else text_default
            out.append(RingSpec(str(w), r, t, bool(h), snap_thickness(float(th))))
    except Exception:                          # noqa: BLE001  (damaged settings: ignore them)
        return None
    return out if any(sp.word.strip() for sp in out) else None


def _saved_options(saved: dict) -> PlateOptions:
    """The plate options saved when the window last closed (defaults for any not saved)."""
    d = PlateOptions()
    try:
        rings = saved.get("rings", "full")
        return _clean_options(PlateOptions(bool(saved.get("advanced", d.advanced)), int(saved.get("copies", d.copies)),
                                           float(saved.get("spacing", d.spacing)), bool(saved.get("repeat", d.repeat)),
                                           None if rings in (None, "full") else int(rings)))
    except (TypeError, ValueError):
        return d


def _valid_hex(c) -> bool:
    return isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) is not None


def _load_ams(saved: dict) -> list[list[str]]:
    """The AMS colors from the settings file, falling back to DEFAULT_AMS slot by slot."""
    got = saved.get("ams") if isinstance(saved.get("ams"), list) else []
    out = []
    for k in range(MAX_FILAMENTS):
        d = DEFAULT_AMS[k] if k < len(DEFAULT_AMS) else (f"Filament {k + 1}", "#888888")
        try:
            name, hx = got[k]
            out.append([str(name)[:24] or d[0], hx if _valid_hex(hx) else d[1]])
        except Exception:                      # noqa: BLE001
            out.append(list(d))
    return out


def _draw_geom(canvas, geom, color, hole_color, tf, outline=None):
    """Draw shapely polygons on a Tk canvas; tf maps (x, y) mm to canvas px."""
    for poly in _parts(geom):
        canvas.create_polygon([c for xy in poly.exterior.coords for c in tf(*xy)],
                              fill=color, outline=outline or color)
        for hole in poly.interiors:
            canvas.create_polygon([c for xy in hole.coords for c in tf(*xy)],
                                  fill=hole_color, outline=outline or hole_color)


def _draw_letters(canvas, sh, color, ring_color, bg, tf):
    """Draw the letters; the holes in letters like A and O show the ring where they are over
    it and the background where they hang off the edge."""
    for poly in _parts(sh.letters):
        canvas.create_polygon([c for xy in poly.exterior.coords for c in tf(*xy)], fill=color, outline=color)
        for hole in poly.interiors:
            h = Polygon(hole)
            _draw_geom(canvas, h.intersection(sh.outline), ring_color, bg, tf)
            _draw_geom(canvas, h.difference(sh.outline), bg, bg, tf)


def _shade(hx: str, f: float) -> str:
    """Darken (f < 1) or lighten (f > 1) a #rrggbb color, for edges in the previews."""
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    if f < 1:
        r, g, b = (int(v * f) for v in (r, g, b))
    else:
        r, g, b = (int(v + (255 - v) * (f - 1)) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def run_gui(base: RingParams, initial: list[RingSpec] | None = None, bed: float = A1_BED,
            ring_default: int = DEFAULT_RING_FILAMENT, text_default: int = DEFAULT_TEXT_FILAMENT) -> None:
    import tkinter as tk
    from tkinter import colorchooser, filedialog, messagebox, ttk

    if sys.platform == "win32":                # sharp text on scaled (125%/150%) displays
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            # its own taskbar entry, so the taskbar shows our icon instead of Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CustomStatusRings.App")
        except Exception:                      # noqa: BLE001
            pass
    root = tk.Tk()
    root.title(f"{APP_NAME} ({PRINTER_NAME})")
    try:                                       # the black ring with "CUSTOM STATUS" (tools/make_icon.py)
        # iconphoto only: on Windows, using iconbitmap as well makes the title bar fall back to
        # the generic program icon (tested with Tk 9.0). icon.ico is for shortcuts.
        if ICON_PNG.is_file():
            root._icon = tk.PhotoImage(file=str(ICON_PNG))
            root.iconphoto(True, root._icon)
    except tk.TclError:
        pass
    saved = _load_settings()
    ams = _load_ams(saved)                     # [[name, "#rrggbb"], ...] one per AMS slot
    start_opts = _saved_options(saved)         # Advanced, word printed, spacing, repeat, ring count
    if initial is None:                        # what was in the window last time (the last list loaded)
        initial = _saved_slots(saved, ring_default, text_default)
    if initial is None and DEFAULT_LIST.is_file():     # nothing remembered: start from Default.txt
        try:
            initial = read_list_file(DEFAULT_LIST, ring_default, text_default)[:PLATE_SIZE] or None
            start_opts = read_list_options(DEFAULT_LIST)
            if not saved.get("ams"):           # its AMS colors too, unless you set your own
                for k, (name, hx) in read_list_colors(DEFAULT_LIST).items():
                    ams[k - 1] = [name[:24], hx]
        except (OSError, ValueError):          # a broken Default.txt: start with empty slots
            initial = None
    # the font is locked to Tahoma Bold (font selection was removed: it made the tool less usable)
    state = {"focus": 0, "job": None, "plate": None}

    full = full_plate_count(base, A1_BED)      # 36 normal rings fill an A1 plate (fewer if hang-off)
    dpi = root.winfo_fpixels("1i") / 96
    S = int(400 * dpi)                         # preview canvas px, scaled with the display
    scale = S / (2 * base.hanging().baseline_r + 4)   # px per mm, room for hang-off letters
    BG = "#d9d4c7"
    SW = int(14 * dpi)                         # color swatch size

    def fil_label(k: int) -> str:
        return f"{k} {ams[k - 1][0]}"

    def fil_num(s: str, default: int) -> int:
        try:
            k = int(str(s).split()[0])
            return k if 1 <= k <= MAX_FILAMENTS else default
        except (ValueError, IndexError):
            return default

    def fil_values():
        return [fil_label(k) for k in range(1, MAX_FILAMENTS + 1)]

    main = ttk.Frame(root, padding=10)
    main.pack(fill="both", expand=True)
    ttk.Style().configure("Panel.TLabelframe.Label", font=("Segoe UI", 10, "bold"))   # bold panel titles
    slots = []                                 # (word, ring, letters, hang-off) vars
    combos = []
    swatch_painters = []
    ams_rows = []                              # (name var, swatch button) per AMS slot
    thick_vars = []                            # ring thickness (mm) per slot

    def thick_num(var) -> float:
        """The slot's ring thickness, snapped to the 0.2 mm steps (0.8 if unreadable)."""
        try:
            return snap_thickness(float(var.get()))
        except (ValueError, tk.TclError):
            return DEFAULT_THICKNESS
    ams_busy = [False]                         # stops the name/color traces calling each other

    # ---- top: AMS colors -----------------------------------------------
    amsf = ttk.LabelFrame(main, text="AMS colors - what is loaded in each slot (click a swatch for any color)",
                          style="Panel.TLabelframe",
                          padding=8)
    amsf.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

    def set_ams(k, name=None, hx=None):
        if name is not None:
            ams[k][0] = name.strip()[:24] or f"Filament {k + 1}"
        if hx is not None and _valid_hex(hx):
            ams[k][1] = hx
        ams_changed()

    for k in range(MAX_FILAMENTS):
        cell = ttk.Frame(amsf)
        cell.pack(side="left", padx=(0 if k == 0 else 24, 0))
        ttk.Label(cell, text=f"Slot {k + 1}").pack(side="left", padx=(0, 6))
        name_var = tk.StringVar(value=ams[k][0])
        cb = ttk.Combobox(cell, textvariable=name_var, values=list(FILAMENT_COLORS), width=12)
        cb.pack(side="left")
        sw = tk.Button(cell, width=3, bg=ams[k][1], activebackground=ams[k][1], relief="groove")
        sw.pack(side="left", padx=(6, 0))

        def on_name(*_a, k=k, name_var=name_var):
            if ams_busy[0]:
                return
            name = name_var.get()
            set_ams(k, name, FILAMENT_COLORS.get(name.strip().title()))

        def pick(k=k, name_var=name_var):
            got = colorchooser.askcolor(color=ams[k][1], title=f"Color in AMS slot {k + 1}", parent=root)
            if got and got[1]:
                name = name_var.get().strip()
                set_ams(k, "Custom" if name.title() in FILAMENT_COLORS else name, got[1])

        name_var.trace_add("write", on_name)
        sw.configure(command=pick)
        ams_rows.append((name_var, sw))


    # ---- left: 21 slots -------------------------------------------------
    left = ttk.LabelFrame(main, text=f"Rings (up to {PLATE_SIZE}; blank slots are skipped)", padding=8,
                          style="Panel.TLabelframe")
    left.grid(row=1, column=0, sticky="nsew")

    def swatch(parent, var, default):
        cv = tk.Canvas(parent, width=SW, height=SW, highlightthickness=1, highlightbackground="#999")

        def paint(*_):
            try:
                cv.configure(bg=ams[fil_num(var.get(), default) - 1][1])
            except tk.TclError:
                pass
        var.trace_add("write", paint)
        paint()
        swatch_painters.append(paint)
        return cv

    rows_per_col = math.ceil(PLATE_SIZE / 2)
    advanced_widgets = []                      # Hang off and Thick mm: shown only with Advanced on
    for col in range(2):
        c0 = col * 8
        for j, hdr in ((1, "Text"), (2, "Ring"), (4, "Letters"), (6, "Hang off"), (7, "Thick mm")):
            lbl = ttk.Label(left, text=hdr, foreground="#555")
            lbl.grid(row=0, column=c0 + j, columnspan=2 if j in (2, 4) else 1, sticky="w", padx=(0, 2))
            if j in (6, 7):
                advanced_widgets.append(lbl)
    for i in range(PLATE_SIZE):
        spec = initial[i] if initial and i < len(initial) else RingSpec("", ring_default, text_default)
        wv = tk.StringVar(value=spec.word)
        rv = tk.StringVar(value=fil_label(spec.ring))
        tv = tk.StringVar(value=fil_label(spec.text))
        hv = tk.BooleanVar(value=spec.hang)
        thv = tk.StringVar(value=f"{spec.thickness:.1f}")
        r, c0 = 1 + i % rows_per_col, (i // rows_per_col) * 8
        ttk.Label(left, text=f"{i + 1:2d}").grid(row=r, column=c0, sticky="e", padx=(14 if c0 else 0, 4), pady=1)
        e = ttk.Entry(left, textvariable=wv, width=16, font=("Segoe UI", 11))
        e.grid(row=r, column=c0 + 1, sticky="w", pady=1, padx=(0, 6))
        for k, (var, default) in enumerate(((rv, ring_default), (tv, text_default))):
            cb = ttk.Combobox(left, textvariable=var, values=fil_values(), width=9, state="readonly")
            cb.grid(row=r, column=c0 + 2 + 2 * k, sticky="w")
            cb.bind("<<ComboboxSelected>>", lambda _e, i=i: (state.__setitem__("focus", i), schedule()))
            combos.append(cb)
            swatch(left, var, default).grid(row=r, column=c0 + 3 + 2 * k, sticky="w", padx=(2, 8))
        chk = ttk.Checkbutton(left, variable=hv, command=lambda i=i: (state.__setitem__("focus", i), schedule()))
        chk.grid(row=r, column=c0 + 6, sticky="w", padx=(4, 8))
        advanced_widgets.append(chk)
        sp = ttk.Spinbox(left, textvariable=thv, from_=MIN_THICKNESS, to=MAX_THICKNESS, increment=THICKNESS_STEP,
                         format="%.1f", width=4,
                         command=lambda i=i: (state.__setitem__("focus", i), schedule()))
        sp.grid(row=r, column=c0 + 7, sticky="w", padx=(0, 8))
        advanced_widgets.append(sp)
        sp.bind("<KeyRelease>", lambda _e, i=i: (state.__setitem__("focus", i), schedule()))
        sp.bind("<FocusOut>", lambda _e, v=thv: v.set(f"{thick_num(v):.1f}"))   # tidy what was typed
        e.bind("<FocusIn>", lambda _e, i=i: (state.__setitem__("focus", i), schedule()))
        wv.trace_add("write", lambda *_a, i=i: (state.__setitem__("focus", i), schedule()))
        slots.append((wv, rv, tv, hv))
        thick_vars.append(thv)

    # bottom of the Rings panel: the Advanced switch and Clear
    advanced_var = tk.BooleanVar(value=start_opts.advanced)
    bar = ttk.Frame(left)
    bar.grid(row=rows_per_col + 1, column=0, columnspan=16, sticky="ew", pady=(10, 0))
    SWW, SWH = int(38 * dpi), int(20 * dpi)
    switch = tk.Canvas(bar, width=SWW, height=SWH, highlightthickness=0, cursor="hand2",
                       bg=ttk.Style().lookup("TFrame", "background") or "#f0f0f0")
    switch.pack(side="left")
    adv_lbl = ttk.Label(bar, text="Advanced (hang off, ring thickness)", cursor="hand2")
    adv_lbl.pack(side="left", padx=(6, 0))
    adv_note = tk.StringVar()                  # "3 rings use advanced settings" while they are hidden
    ttk.Label(bar, textvariable=adv_note, foreground="#a15c00").pack(side="left")

    def draw_switch():
        switch.delete("all")
        on = advanced_var.get()
        col = "#0a64d8" if on else "#9aa0a6"
        r = SWH / 2
        switch.create_oval(1, 1, SWH - 1, SWH - 1, fill=col, outline=col)
        switch.create_oval(SWW - SWH + 1, 1, SWW - 1, SWH - 1, fill=col, outline=col)
        switch.create_rectangle(r, 1, SWW - r, SWH - 1, fill=col, outline=col)
        k = SWW - SWH + 3 if on else 3
        switch.create_oval(k, 3, k + SWH - 6, SWH - 3, fill="white", outline="white")

    def apply_advanced():
        for w in advanced_widgets:
            if advanced_var.get():
                w.grid()
            else:
                w.grid_remove()
        draw_switch()
        schedule()

    def toggle_advanced(_e=None):
        advanced_var.set(not advanced_var.get())
        apply_advanced()

    switch.bind("<Button-1>", toggle_advanced)
    adv_lbl.bind("<Button-1>", toggle_advanced)
    # Clear: every slot empty, with an AMS slot 1 ring and AMS slot 2 letters
    ttk.Button(bar, text="Clear", command=lambda: set_specs([], (1, 2))).pack(side="right")

    # ---- right: ring preview --------------------------------------------
    right = ttk.LabelFrame(main, text="Ring Preview", padding=8, style="Panel.TLabelframe")
    right.grid(row=1, column=1, rowspan=3, sticky="n", padx=(12, 0))
    canvas = tk.Canvas(right, width=S, height=S, bg=BG, highlightthickness=0)
    canvas.pack()
    info_var = tk.StringVar()
    ttk.Label(right, textvariable=info_var, wraplength=S, justify="left").pack(anchor="w", pady=(6, 0))

    # ---- plate options --------------------------------------------------
    opts = ttk.LabelFrame(main, text=f"Plate - {PRINTER_NAME} only for now ({A1_BED:.0f} x {A1_BED:.0f} mm)",
                          style="Panel.TLabelframe",
                          padding=8)
    opts.grid(row=2, column=0, sticky="ew", pady=(10, 0))      # same width as the Rings panel
    # A saved ring count is kept only when it is less than a full plate ("full plate" follows
    # what fits, so an old count can never leave spots of a full plate empty)
    fill_var = tk.BooleanVar(value=start_opts.repeat)
    count_var = tk.IntVar(value=full if start_opts.rings is None else start_opts.rings)
    spacing_var = tk.DoubleVar(value=start_opts.spacing)
    copies_var = tk.IntVar(value=start_opts.copies)
    ttk.Checkbutton(opts, text="Repeat the slots to make", variable=fill_var,
                    command=lambda: schedule()).grid(row=0, column=0, sticky="w")
    ttk.Spinbox(opts, from_=1, to=full, textvariable=count_var, width=4,
                command=lambda: schedule()).grid(row=0, column=1, sticky="w", padx=4)
    ttk.Label(opts, text="rings").grid(row=0, column=2, sticky="w")

    def fill_plate():
        fill_var.set(True)
        count_var.set(full)                    # trimmed to what fits (fewer with hang-off rings)
        schedule()

    fill_btn = ttk.Button(opts, text=f"Fill A1 plate ({full} rings)", command=fill_plate)
    fill_btn.grid(row=0, column=3, sticky="w", padx=(20, 0))
    ttk.Label(opts, text=f"repeats the rings you entered until the {A1_BED:.0f} mm A1 plate is full",
              foreground="#555").grid(row=0, column=4, columnspan=3, sticky="w", padx=(8, 0))
    spacing_txt = tk.StringVar()
    ttk.Label(opts, textvariable=spacing_txt).grid(row=1, column=0, sticky="w", pady=(6, 0))
    ttk.Scale(opts, from_=0, to=1.5, variable=spacing_var, length=180,
              command=lambda _e: schedule()).grid(row=1, column=1, columnspan=2, sticky="w", pady=(6, 0))
    ttk.Label(opts, text="Word printed").grid(row=1, column=3, sticky="w", padx=(20, 4), pady=(6, 0))
    cf = ttk.Frame(opts)
    cf.grid(row=1, column=4, columnspan=3, sticky="w", pady=(6, 0))
    ttk.Radiobutton(cf, text="twice", value=2, variable=copies_var, command=lambda: schedule()).pack(side="left")
    ttk.Radiobutton(cf, text="once", value=1, variable=copies_var, command=lambda: schedule()).pack(side="left")

    def params() -> RingParams:
        return replace(base, letter_spacing=round(spacing_var.get(), 2), copies=copies_var.get())

    def get_options() -> PlateOptions:
        """The window's plate options now (rings=None when the count is a full plate)."""
        try:
            n = int(count_var.get())
        except (tk.TclError, ValueError):
            n = None
        n_fit = fit()
        return _clean_options(PlateOptions(advanced_var.get(), copies_var.get(), spacing_var.get(),
                                           fill_var.get(), None if n is None or n >= n_fit else n))

    def set_options(o: PlateOptions):
        o = _clean_options(o)
        advanced_var.set(o.advanced)
        copies_var.set(o.copies)
        spacing_var.set(o.spacing)
        fill_var.set(o.repeat)
        if o.rings is None:
            count_var.set(fit())
            state["last_fit"] = None           # the next redraw sets it to what fits now
        else:
            count_var.set(o.rings)
            state["last_fit"] = -1             # a chosen count: do not follow the plate size
        apply_advanced()

    def raw_specs() -> list[RingSpec]:
        """What is in the slots, including the hidden Advanced settings."""
        return [RingSpec(wv.get(), fil_num(rv.get(), ring_default), fil_num(tv.get(), text_default),
                         bool(hv.get()), thick_num(thv))
                for (wv, rv, tv, hv), thv in zip(slots, thick_vars)]

    def specs() -> list[RingSpec]:
        """What gets printed: every slot's own settings. The Advanced switch only shows or hides
        the Hang off / Thick mm columns - each ring keeps its values either way (so a
        loaded list with different thicknesses prints them, Advanced on or off)."""
        return raw_specs()

    def hidden_note() -> str:
        """With Advanced off: how many rings use non-default advanced settings."""
        n = sum(1 for sp in raw_specs() if sp.word.strip() and
                (sp.hang != DEFAULT_HANG or sp.thickness != DEFAULT_THICKNESS))
        return "" if advanced_var.get() or not n else f"  -  {n} ring{'s' if n > 1 else ''} use advanced settings"

    def fit() -> int:
        """Rings that fit on the A1 plate for what is entered (35, or 24 with hang-off rings)."""
        return plate_fit(specs(), params(), A1_BED)

    def ring_count() -> int:
        try:
            n = int(count_var.get())
        except (tk.TclError, ValueError):
            n = full
        return min(fit(), max(1, n))

    def current_plan():
        return plan_plate(specs(), ring_count(), fill_var.get())[:fit()]

    def schedule(*_):
        if state["job"]:
            root.after_cancel(state["job"])
        state["job"] = root.after(120, redraw)

    def redraw():
        state["job"] = None
        canvas.delete("all")
        p = params()
        spacing_txt.set(f"Letter spacing: {p.letter_spacing:.2f} mm")
        n_fit = fit()
        fill_btn.configure(text=f"Fill A1 plate ({n_fit} rings)")
        adv_note.set(hidden_note())
        try:                                   # keep the count box honest: a full plate follows the plate
            cur = int(count_var.get())         # size (35, or 24 with hang-off rings); never more than fits
        except (tk.TclError, ValueError):
            cur = n_fit
        if cur > n_fit or cur == state.get("last_fit") or state.get("last_fit", 0) is None:
            count_var.set(n_fit)
        state["last_fit"] = n_fit
        all_specs = specs()
        spec = all_specs[state["focus"]]
        if not spec.word.strip():
            spec = next((s for s in all_specs if s.word.strip()), spec)
        ring_col, text_col = ams[spec.ring - 1][1], ams[spec.text - 1][1]
        C = S / 2

        def tf(x, y):
            return C + x * scale, C - y * scale
        q = spec_params(spec, p)               # this slot's thickness and letter style
        _draw_geom(canvas, shown_outline(q), ring_col, BG, tf)
        text = spec.word.strip()
        if state["plate"]:
            state["plate"]()
        if not text:
            info_var.set("Click a slot and type a word to preview it.")
            return
        try:
            sh = ring_shapes(text, q)
        except Exception as exc:                      # noqa: BLE001
            info_var.set(str(exc))
            return
        _draw_letters(canvas, sh, text_col, ring_col, BG, tf)
        msg = (f"Preview: {sh.text}  |  ring {fil_label(spec.ring)}, letters {fil_label(spec.text)}"
               f"  |  letters {'hang off the edge' if spec.hang else 'on the ring'}"
               f"  |  ring {spec.thickness:g} mm thick, {spec.thickness + q.text_height:g} mm with letters"
               f"  |  {sh.arc_degrees:.0f} deg per copy")
        if spec.ring == spec.text:
            msg += "  |  ring and letters use the same filament, the word will not stand out"
        if sh.condense < 1:
            msg += f"  |  letters squeezed to {sh.condense:.0%} to fit"
        if sh.shrink < 1:
            msg += f"  |  letters made smaller ({q.cap_height * sh.shrink:.1f} mm tall)"
            if q.cap_height * sh.shrink < 2.2:
                msg += " - too small, use a shorter word"
        if sh.missing:
            msg += f"  |  font has no glyph for: {' '.join(sh.missing)}"
        info_var.set(msg)

    # ---- AMS colors ------------------------------------------------------
    def ams_changed():
        """After the AMS colors change: relabel the pickers ("1 Gray"), repaint swatches, redraw."""
        vals = fil_values()
        for cb in combos:
            cb.configure(values=vals)
        for wv, rv, tv, hv in slots:
            rv.set(fil_label(fil_num(rv.get(), ring_default)))
            tv.set(fil_label(fil_num(tv.get(), text_default)))
        for paint in swatch_painters:
            paint()
        ams_busy[0] = True
        try:
            for k, (name_var, sw) in enumerate(ams_rows):
                if name_var.get() != ams[k][0]:
                    name_var.set(ams[k][0])
                sw.configure(bg=ams[k][1], activebackground=ams[k][1])
        finally:
            ams_busy[0] = False
        schedule()

    # ---- plate preview window ---------------------------------------------
    def plate_preview():
        if state["plate"]:                     # already open: bring it forward
            state["plate_win"].lift()
            return
        win = tk.Toplevel(root)
        win.title(f"Plate preview - {PRINTER_NAME} ({A1_BED:.0f} x {A1_BED:.0f} mm)")
        P = int(620 * dpi)
        m = 10 * dpi                            # px margin around the plate
        s = (P - 2 * m) / A1_BED
        pc = tk.Canvas(win, width=P, height=P, bg="#f0f0f0", highlightthickness=0)
        pc.pack(padx=8, pady=(8, 0))
        pinfo = tk.StringVar()
        ttk.Label(win, textvariable=pinfo, wraplength=P, justify="left").pack(anchor="w", padx=8, pady=6)
        pb = ttk.Frame(win, padding=(8, 0, 8, 8))
        pb.pack(fill="x")
        ttk.Button(pb, text="Close", command=lambda: close()).pack(side="right")
        ttk.Button(pb, text="Export 3MF...", command=lambda: export()).pack(side="right", padx=6)
        BED = "#4a4d52"                         # dark textured plate

        def tfp(cx, cy):
            return lambda x, y: (m + (cx + x) * s, m + (A1_BED - (cy + y)) * s)

        def draw_plate():
            pc.delete("all")
            pc.create_rectangle(m, m, m + A1_BED * s, m + A1_BED * s, fill=BED, outline="#222")
            for g in range(0, int(A1_BED) + 1, 50):   # 50 mm grid like the slicer
                pc.create_line(m + g * s, m, m + g * s, m + A1_BED * s, fill="#5a5e64")
                pc.create_line(m, m + g * s, m + A1_BED * s, m + g * s, fill="#5a5e64")
            p = params()
            plan = current_plan()
            if not plan:
                pinfo.set("Type at least one word.")
                return
            try:                                # same layout as the 3MF export
                fps = [ring_footprint(spec_params(sp, p)) for sp in plan]
                pos = _layout_positions(fps, A1_BED)
                tower = prime_tower_box(fps, A1_BED)
            except ValueError as exc:
                pinfo.set(str(exc))
                return
            tx, ty, tw, td = tower                # the prime tower in the top-left spot
            pc.create_rectangle(m + tx * s, m + (A1_BED - ty - td) * s, m + (tx + tw) * s,
                                m + (A1_BED - ty) * s, fill="#6b6f75", outline="#9aa0a6", dash=(4, 3))
            pc.create_text(m + (tx + tw / 2) * s, m + (A1_BED - ty - td / 2) * s, text="prime\ntower",
                           fill="#e8e8e8", justify="center", font=("Segoe UI", 8))
            for spec, (cx, cy) in zip(plan, pos):
                try:
                    sh = ring_shapes(spec.word, spec_params(spec, p))
                except Exception:              # noqa: BLE001
                    continue
                rc, tc = ams[spec.ring - 1][1], ams[spec.text - 1][1]
                _draw_geom(pc, sh.outline, rc, BED, tfp(cx, cy), outline=_shade(rc, 0.6))
                _draw_letters(pc, sh, tc, rc, BED, tfp(cx, cy))
            used = sorted({f for sp in plan for f in (sp.ring, sp.text)})
            pinfo.set(f"{len(plan)} of {fit()} rings on the A1 plate. Filaments: "
                      + ", ".join(fil_label(k) for k in used)
                      + ". Updates as you edit the main window.")

        def close():
            state["plate"] = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close)
        state["plate"] = draw_plate
        state["plate_win"] = win
        draw_plate()

    # ---- files ------------------------------------------------------------
    def set_specs(lst, empty=None):
        """Put these rings in the slots, replacing everything; the slots after them are emptied.
        empty: (ring, letters) filaments for the emptied slots (default: Black ring, White letters)."""
        empty_ring, empty_text = empty or (ring_default, text_default)
        for i, (wv, rv, tv, hv) in enumerate(slots):
            if i < len(lst):
                s = lst[i] if isinstance(lst[i], RingSpec) else RingSpec(lst[i], ring_default, text_default)
                wv.set(s.word)
                rv.set(fil_label(s.ring))
                tv.set(fil_label(s.text))
                hv.set(s.hang)
                thick_vars[i].set(f"{s.thickness:.1f}")
            else:                              # empty slot: back to the defaults
                wv.set("")
                rv.set(fil_label(empty_ring))
                tv.set(fil_label(empty_text))
                hv.set(DEFAULT_HANG)
                thick_vars[i].set(f"{DEFAULT_THICKNESS:.1f}")
        state["focus"] = 0
        schedule()

    def load_list(path=None):
        # opens where Default.txt is, with it selected (the examples folder is next to it,
        # which matters for the installed program, where that folder is hard to find)
        f = path or filedialog.askopenfilename(title="Load ring list",
                                               initialdir=str(DEFAULT_LIST.parent),
                                               initialfile=DEFAULT_LIST.name,
                                               filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not f:
            return
        try:
            loaded = read_list_file(f, ring_default, text_default)[:PLATE_SIZE]
            colors = read_list_colors(f)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not load list", str(exc))
            return
        if colors:                             # the list remembers the AMS colors it was saved with
            for k, (name, hx) in colors.items():
                ams[k - 1] = [name[:24], hx]
            ams_changed()
        set_specs(loaded)
        set_options(read_list_options(f))      # Advanced, word printed, spacing, repeat, ring count

    def save_list(path=None):
        f = path or filedialog.asksaveasfilename(title="Save ring list", defaultextension=".txt",
                                                 filetypes=[("Text", "*.txt")])
        if f:
            write_list_file(f, [s for s in specs() if s.word.strip()], ams, get_options())

    def export():
        plan = current_plan()
        if not plan:
            messagebox.showwarning("Nothing to export", "Type at least one word.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".3mf", initialfile="status_rings.3mf",
                                            filetypes=[("3MF", "*.3mf")])
        if not path:
            return
        root.config(cursor="watch")
        root.update()
        try:
            rings, cache = build_plan(plan, params())
            written = write_plates(rings, path, A1_BED, ams=ams)
            used = sorted({f for s in plan for f in (s.ring, s.text)})
            names = ", ".join(os.path.basename(w) for w in written)
            bullets = [f"{len(plan)} rings ({len(cache)} different)"
                       + (f" on {len(written)} plates" if len(written) > 1 else ""),
                       "Filaments: " + ", ".join(fil_label(k) for k in used)]
            problems = [b.label for b in cache.values()
                        if b.missing or b.clipped > 0.05 or (b.shrink < 1 and b.cap_height < 2.2)]
            if problems:                           # only real problems, never the routine details
                bullets.append("Check: " + ", ".join(problems) + " (letters too small, cut off or missing)")
            bullets.append("Open it in Bambu Studio")
            messagebox.showinfo("Exported", f"Saved {names}.\n\n" + "\n".join(f"• {b}" for b in bullets))
        except Exception as exc:                      # noqa: BLE001
            messagebox.showerror("Export failed", str(exc))
        finally:
            root.config(cursor="")

    def save():
        o = get_options()
        _save_settings({"ams": ams, "advanced": o.advanced, "copies": o.copies, "spacing": o.spacing,
                        "repeat": o.repeat, "rings": "full" if o.rings is None else o.rings,
                        "slots": [{"word": s.word, "ring": s.ring, "letters": s.text, "hang": s.hang,
                                   "thickness": s.thickness} for s in raw_specs()]})

    def on_close():
        save()
        root.destroy()

    # ---- Manage Print: preview / export (emphasized) and the ring list files -----
    manage = ttk.LabelFrame(main, text="Manage Print", padding=8, style="Panel.TLabelframe")
    manage.grid(row=3, column=0, sticky="ew", pady=(10, 0))   # same width as the Rings panel
    ttk.Style().configure("Accent.TButton", font=("Segoe UI", 11, "bold"), padding=(16, 6))
    ttk.Button(manage, text="Preview plate...", style="Accent.TButton", command=plate_preview).pack(side="left")
    ttk.Button(manage, text="Export 3MF...", style="Accent.TButton", command=export).pack(side="left", padx=(8, 0))
    ttk.Button(manage, text="Save list...", command=save_list).pack(side="right")
    ttk.Button(manage, text="Load list...", command=load_list).pack(side="right", padx=(0, 6))

    root.protocol("WM_DELETE_WINDOW", on_close)
    apply_advanced()                           # show or hide Hang off / Thick mm
    # handles for tools/gui_screenshot.py
    root._status_ring = {"plate_preview": plate_preview, "fill_plate": fill_plate,
                         "save_list": save_list, "load_list": load_list, "slots": slots, "ams": ams,
                         "state": state, "redraw": schedule, "thick_vars": thick_vars,
                         "toggle_advanced": toggle_advanced, "specs": specs, "get_options": get_options, "clear": lambda: set_specs([], (1, 2))}
    redraw()
    root.mainloop()


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=f"Make a plate of 3D-printable status rings for the {PRINTER_NAME} "
                    f"({A1_BED:.0f} x {A1_BED:.0f} mm plate; other printers are not supported yet). "
                    "Fewer words than rings are repeated to fill the plate.")
    full = full_plate_count()
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    ap.add_argument("text", nargs="*",
                    help="ring words (quote ones with spaces: \"HUNTER'S MARK\"); add @RING/LETTERS to pick "
                         "filaments for that word, e.g. Haste@3/2; add /onring for letters on the ring and /1.2mm for "
                         "letters hanging off the edge: Haste@3/2/plain/hang")
    ap.add_argument("--list", help="text file, one ring per line: 'Haste' or 'Haste | 3 | 2 | hang off | 0.8 mm' "
                                   "(word | ring | letters | style | thickness); # starts a comment")
    ap.add_argument("--gui", action="store_true", help="open the window (default when no words are given)")
    ap.add_argument("--count", type=int, default=None,
                    help=f"rings on the plate (default: a full A1 plate, {full} rings or 24 with hang-off "
                         "rings; more go to _plate2.3mf)")
    ap.add_argument("--full-plate", action="store_true",
                    help=f"same as the default: repeat the words until the A1 plate is full ({full} rings)")
    ap.add_argument("--no-fill", action="store_true", help="one ring per word, do not repeat words")
    ap.add_argument("--out", default="status_rings.3mf", help="output .3mf path")
    ap.add_argument("--stl", action="store_true", help="also write <word>_ring.stl and <word>_text.stl")
    ap.add_argument("--on-ring", action="store_true",
                    help="letters on the ring instead of hanging off the edge (the default), for words "
                         "that do not say (per word: /onring or /hang)")
    ap.add_argument("--hang-off", action="store_true", help=argparse.SUPPRESS)   # old flag; now the default
    ap.add_argument("--thickness", type=float, default=DEFAULT_THICKNESS,
                    help=f"ring thickness in mm, {MIN_THICKNESS:g} to {MAX_THICKNESS:g} in {THICKNESS_STEP:g} mm steps "
                         f"(default {DEFAULT_THICKNESS:g}), "
                         "for words that do not say (per word: /1.2mm)")
    ap.add_argument("--spacing", type=float, default=None,
                    help=f"extra letter spacing in mm (default {RingParams.letter_spacing:g}, or the --list file's)")
    ap.add_argument("--once", action="store_true", help="print the word once instead of twice")
    ap.add_argument("--no-notches", action="store_true", help=argparse.SUPPRESS)   # old flag; does nothing
    ap.add_argument("--keep-case", action="store_true", help="do not force UPPERCASE")
    fil = list(range(1, MAX_FILAMENTS + 1))
    ap.add_argument("--ring-filament", type=int, default=DEFAULT_RING_FILAMENT, choices=fil,
                    help=f"filament for the ring of words without @ (default {DEFAULT_RING_FILAMENT})")
    ap.add_argument("--text-filament", type=int, default=DEFAULT_TEXT_FILAMENT, choices=fil,
                    help=f"filament for the letters of words without @ (default {DEFAULT_TEXT_FILAMENT})")
    a = ap.parse_args(argv)

    # a --list file's '#setting' lines (word printed, spacing, repeat, ring count), unless a flag says
    try:
        lo = read_list_options(a.list) if a.list else PlateOptions()
    except OSError as exc:
        ap.error(str(exc))
    spacing = a.spacing if a.spacing is not None else lo.spacing
    p = RingParams(letter_spacing=spacing, copies=1 if a.once else lo.copies,
                   uppercase=not a.keep_case)    # font: always Tahoma Bold (--font was removed)
    hang = not a.on_ring                       # default for entries that do not say
    try:
        thick = check_thickness(a.thickness, "--thickness")
        find_font()                            # Tahoma Bold must be installed
        specs = [parse_spec(w, a.ring_filament, a.text_filament, hang, thick) for w in a.text]
        if a.list:
            specs += read_list_file(a.list, a.ring_filament, a.text_filament, hang, thick)
    except FileNotFoundError as exc:
        ap.error(str(exc))
    except ValueError as exc:
        ap.error(str(exc))
    if a.gui or not specs:
        run_gui(p, specs or None, A1_BED, a.ring_filament, a.text_filament)
        return 0

    # AMS colors for the project: the window's saved colors, then any '#ams' lines in --list
    ams = _load_ams(_load_settings())
    if a.list:
        for k, (name, hx) in read_list_colors(a.list).items():
            ams[k - 1] = [name, hx]
    full = plate_fit(specs, p, A1_BED)          # 35, or 24 when there are hang-off rings
    if a.full_plate:
        count, fill = full, True
    else:
        count = a.count if a.count is not None else min(full, lo.rings or full)
        fill = lo.repeat and not a.no_fill
    plan = plan_plate(specs, count, fill)
    print(f"{len(plan)} rings for the {PRINTER_NAME} (a full plate is {full}) "
          f"[ring/letters filament]: {summarize(plan)}")
    rings, cache = build_plan(plan, p)
    for b in cache.values():
        print("  " + describe(b))
    used = sorted({f for s in plan for f in (s.ring, s.text)})
    print(f"Filaments used: {', '.join(map(str, used))}  |  AMS colors in the project: "
          + ", ".join(f"{k + 1} {nm}" for k, (nm, _hx) in enumerate(ams)))

    written = write_plates(rings, a.out, A1_BED, ams=ams)
    if a.stl:
        for b in cache.values():
            written += write_stls(b, _safe_name(b.text)
                                  + ("" if b.hang else "_on_ring")
                                  + ("" if b.thickness == DEFAULT_THICKNESS else f"_{b.thickness:g}mm"))
    print("Wrote:\n  " + "\n  ".join(written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
