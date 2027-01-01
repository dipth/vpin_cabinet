"""Cover for the inside of a Schurter 6765 C14 inlet, with cable-gland holes.

Prints open side down (ears on the bed), no supports. z = 0 is the cabinet panel.
Seen from the top in the slicer you are looking at the panel from inside the cabinet:
  +x = right, toward the cabinet side wall (22 mm free beside the inlet body)
  -x = left, open space
  +y = up, away from the power strip
  -y = down, toward the power strip (only 6 mm free below the inlet body)
Both glands go through the roof, straight above the inlet's tabs; one ear on each long side.
Measured: body 27 x 47 mm, sticking out 14 mm from the panel, no screws beside it.

Run:  python c14_cover_glands.py            (needs: pip install trimesh manifold3d networkx)
"""
import math
from pathlib import Path
import numpy as np
import trimesh
from trimesh.creation import box, cylinder, cone

# ---- measure and adjust -----------------------------------------------------
BODY_W, BODY_L, BODY_H = 27.0, 47.0, 14.0   # inlet body behind the panel
GAP = 2.0          # clearance around the body
INNER_W = BODY_W + 2 * GAP
INNER_L = BODY_L + 2 * GAP
CLEAR_H = 40.0     # measured: spade splitter + receptacles + cables need this from the panel
GLAND_TAIL = 10.0  # gland thread + locknut hanging down under the roof
INNER_H = CLEAR_H + GLAND_TAIL
WALL = 2.4         # glands clamp on this
ROOF = 3.0
MEMBRANE = 0.4     # holes start this far above the inside of the roof, so the roof's first
                   # layers bridge unbroken (no floating cantilever); cut it out after printing
EAR_LEN = 9.0      # screw hole centre, measured from the outside of the wall
EAR_W = 14.0
EAR_T = 4.0
SCREW_D = 4.5      # wood screw clearance (4 mm countersunk screws)
HEAD_D = 8.5       # countersink top diameter

HOLE = {"M12": 12.5, "M16": 16.5, "M20": 20.5, "M25": 25.5}   # thread clearance
NUT_AC = {"M12": 17.5, "M16": 22.5, "M20": 28.0, "M25": 33.0}  # locknut across corners

POWER = "M20"      # 8 mm strip cord, at the bottom, nearest the strip
EARTH = "M12"      # 2.5 mm2 earth wire, at the top
SIDE_ROOM = 22.0   # measured: body edge to cabinet side wall
BOTTOM_ROOM = 6.0  # measured: body edge to power strip
# ----------------------------------------------------------------------------

OW, OL, OH = INNER_W + 2 * WALL, INNER_L + 2 * WALL, INNER_H + ROOF
U = dict(engine="manifold")
rot = trimesh.transformations.rotation_matrix


def ear(cx, cy, dx, dy):
    """Screw ear sticking out of the wall at (cx, cy) in direction (dx, dy)."""
    ang = math.atan2(dy, dx)
    e = box([EAR_LEN + WALL, EAR_W, EAR_T])
    e.apply_translation([(EAR_LEN - WALL) / 2, 0, EAR_T / 2])
    tip = cylinder(radius=EAR_W / 2, height=EAR_T, sections=96)
    tip.apply_translation([EAR_LEN, 0, EAR_T / 2])
    g = box([4, EAR_W, 4]); g.apply_transform(rot(math.pi / 4, [0, 1, 0]))
    g.apply_translation([0, 0, EAR_T])
    h = cylinder(radius=SCREW_D / 2, height=40, sections=48); h.apply_translation([EAR_LEN, 0, 0])
    cs = cone(radius=HEAD_D / 2, height=HEAD_D / 2, sections=48)
    cs.apply_transform(rot(math.pi, [1, 0, 0])); cs.apply_translation([EAR_LEN, 0, EAR_T + 0.01])
    T = trimesh.transformations.translation_matrix([cx, cy, 0]) @ rot(ang, [0, 0, 1])
    for m in (e, tip, g, h, cs):
        m.apply_transform(T)
    return [e, tip, g], [h, cs]


# Ears: one in the middle of each long side, straight across from each other.
EARS = [(-OW / 2, 0, -1, 0), (OW / 2, 0, 1, 0)]


def gland_positions():
    """(size, y) for each gland in the roof, each locknut tucked against an end wall."""
    return [(size, sgn * (INNER_L / 2 - NUT_AC[size] / 2 - 0.5))
            for size, sgn in ((POWER, -1), (EARTH, 1))]


def build():
    outer = box([OW, OL, OH]); outer.apply_translation([0, 0, OH / 2])
    inner = box([INNER_W, INNER_L, INNER_H + 1]); inner.apply_translation([0, 0, (INNER_H - 1) / 2])
    parts, cuts = [outer], [inner]
    for e in EARS:
        p, c = ear(*e)
        parts += p; cuts += c
    for size, y in gland_positions():
        hh = ROOF - MEMBRANE + 1
        h = cylinder(radius=HOLE[size] / 2, height=hh, sections=96)
        h.apply_translation([0, y, INNER_H + MEMBRANE + hh / 2])
        cuts.append(h)
    body = trimesh.boolean.union(parts, **U)
    return trimesh.boolean.difference([body] + cuts, **U)


def check():
    (s1, y1), (s2, y2) = gland_positions()
    assert abs(y2 - y1) >= (NUT_AC[s1] + NUT_AC[s2]) / 2 + 1, "locknuts overlap"
    for s, y in gland_positions():
        assert NUT_AC[s] <= INNER_W, f"{s} locknut is wider than the cavity"
    assert (OW - BODY_W) / 2 + EAR_LEN + EAR_W / 2 <= SIDE_ROOM, "right ear hits the side wall"
    assert (OL - BODY_L) / 2 <= BOTTOM_ROOM, "bottom wall hits the power strip"


if __name__ == "__main__":
    check()
    m = build()
    out = Path(__file__).parent / f"C14 Cover Schurter 6765 - {POWER}+{EARTH} glands - roof, side ears.stl"
    m.export(out)
    print(out.name, "watertight" if m.is_watertight else "NOT watertight",
          "size", np.round(m.extents, 1))
    print("cavity", INNER_W, "x", INNER_L, "x", INNER_H,
          "| right ear reaches", (OW - BODY_W) / 2 + EAR_LEN + EAR_W / 2, "mm of", SIDE_ROOM,
          "| bottom wall", (OL - BODY_L) / 2, "mm of", BOTTOM_ROOM)
    for s, y in gland_positions():
        print(f"{s}: y={y:.1f}")
