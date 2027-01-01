"""Write build/cabinet3d.html: a rough, interactive 3D view of the cabinet wiring.

Positions and cable paths come straight from scripts/routing.py; cable type,
gauge, colours and sheet length from harness/*.yml. Each path is drawn the way
routing.py measures it: Manhattan legs between waypoints (down first when a
leg descends, horizontal first when it climbs). The page loads three.js from a
pinned CDN version and embeds the data as JSON.

Stdlib only, so it runs on the plain mise-managed Python.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routing  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
THREE = "0.160.0"

# --- Cabinet shell (mm, routing.py coordinates; rough) ------------------------------------
CABINET = {
    "length": 1270, "width": 585, "wall": 18,
    "h_front": 600, "h_rear": 700,           # inside height of the side walls
    "playfield": [40, 1150, 480, 590],       # x0, x1, z at x0, z at x1 (TV underside)
    "backbox": [1090, 1370, 700, 1450],      # x0, x1, z0, z1
}
# The real-mech add-on braces, front to rear: name, x0, x1, y0, y1, z0, z1.
BRACES = [
    ("Board shelf 585×150", 35, 185, 0, 585, 282, 300),
    ("Flipper shelf 585×100", 200, 300, 0, 585, 222, 240),
    ("Front bumper row 585×100", 560, 660, 0, 585, 365, 383),
    ("Rear bumper row 550×82", 899, 981, 17.5, 567.5, 425, 443),
]

LANES = {
    "1": "L1 · Mains (rear floor)",
    "2a": "L2a · 5 V + LED (right wall)",
    "2b": "L2b · Toy power (left wall)",
    "3": "L3 · Audio, USB, video (centre)",
    "4": "L4 · Signals (front wall)",
}
SHEET_LANE = {"01": "1", "02": "3", "03": "2a", "04": "2a", "05": "2b", "06": "3", "07": "3", "08": "1", "09": "2b"}

GROUPS = {
    "power": "Power & fuses", "pe": "Protective earth", "led": "LEDs", "toys": "Toys & coils",
    "av": "PC, audio, video, fans", "inputs": "Inputs & boards", "neck": "Backbox neck",
}
GROUP_RULES = [  # first match wins
    ("pe", r"PE_BAR"),
    ("power", r"PSU|^FB|INLET|STRIP_CORD|^SW\d|MASTER|^AO\d"),
    ("neck", r"^NECK"),
    ("led", r"^P\d|STROBE|SIDE|^UC_|MXB"),
    ("toys", r"BUNNY|^X_|BUMP|FLIPPER|SLING|^PTC_|SPLICE|GEAR|SHAKER_MOTOR|CHIMES|BELL|PERSPEX|INTERLOCK"),
    ("av", r"AMP|SOUNDCARD|SUB|BST|EXC|OLED|BG_IN|DMD_IN|PC_IO|FAN|THERM"),
    ("inputs", r"SDC|PC_POWER"),
]
LABELS = {
    "SDC": "Super Dude's Cab", "BUNNY1": "BUNNY 1 (coils)", "BUNNY2": "BUNNY 2 (12 V toys)",
    "LAMP_SPLICE": "Lamp splice", "AMP": "SSF amp", "SOUNDCARD": "USB sound card",
    "X_FLIP_L": "Left flipper/sling block", "X_FLIP_R": "Right flipper/sling block",
    "FLIP_SPLICE": "Flipper 24 V splice", "INTERLOCK": "Coin door interlock",
    "PERSPEX_L": "Perspex light L", "PERSPEX_R": "Perspex light R",
    "X_BUMP_F": "Front bumper row block", "X_BUMP_R": "Rear bumper row block",
    "GEAR": "Gear motor", "SHAKER_MOTOR": "Shaker motor", "BST1": "BST-1 bass shaker",
    "SUB": "6.5\" sub", "CHIMES": "Chime unit", "BELL_L": "Shell bell L", "BELL_S": "Shell bell S",
    "PSU12_DC": "12 V PSU (RSP-320-12)", "PSU24_DC": "24 V PSU (RSP-500-24)",
    "PSU5_DC": "5 V PSU (RSP-320-5)", "FB12": "12 V fuse block", "FB24": "24 V fuse block",
    "FB5": "5 V fuse block", "PC_IO": "PC (rear I/O)", "FAN_HUB": "Fan hub",
    "AMP_PSU": "Amp power brick", "DMD_PSU": "DMD charger", "INLET": "Mains inlet",
    "STRIP_CORD": "Strip cord", "PE_BAR": "Earth bar", "MASTER": "Strip master",
    "OLED_IN": "Playfield OLED input", "THERM": "Thermistor",
    "MXB_MAGNA_R": "MX Buttons (right magna)", "FAN_FRONT": "Front fan",
    "PC_POWER_BTN": "PC power button", "UC_HOLE_R": "Under-cab hole R",
    "UC_HOLE_L": "Under-cab hole L", "UC_SPLICE": "Under-cab splice",
    "NECK_R": "Neck R (5 V / LED)", "NECK_L": "Neck L (toys, audio, video)",
    "BG_IN": "Backglass input", "DMD_IN": "DMD input",
    "FAN_REAR_L": "Rear exhaust fan L", "FAN_REAR_R": "Rear exhaust fan R",
    "STROBE_L": "DTG strobe L", "STROBE_R": "DTG strobe R",
    "SIDE_L_BACK": "Side strip L (rear)", "SIDE_R_BACK": "Side strip R (rear)",
    "SIDE_FRONT_L": "Side strip L (front)", "SIDE_FRONT_R": "Side strip R (front)",
    "EXC_TOP_L": "Exciter top L", "EXC_TOP_R": "Exciter top R",
    "EXC_BOT_L": "Exciter bottom L", "EXC_BOT_R": "Exciter bottom R",
}


def group(name):
    return next((g for g, rule in GROUP_RULES if re.search(rule, name)), "inputs")


def label(name):
    if name in LABELS:
        return LABELS[name]
    if re.fullmatch(r"P\d", name):
        return f"HD backboard panel {name}"
    m = re.fullmatch(r"BUMP_([FR])_([LMR])", name)
    if m:
        row = {"F": "front", "R": "rear"}[m.group(1)]
        return f"Pop bumper, {row} row {dict(L='left', M='middle', R='right')[m.group(2)]}"
    m = re.fullmatch(r"(FLIPPER|SLING|PTC)_([LR])", name)
    if m:
        side = "left" if m.group(2) == "L" else "right"
        return {"FLIPPER": f"Flipper, {side}", "SLING": f"Slingshot, {side}", "PTC": f"Flipper PTC (RUEF160), {side}"}[m.group(1)]
    if name.startswith("SPL_BUMP_"):
        return f"+24 V bumper splice ({'front' if name.endswith('F') else 'rear'})"
    if re.fullmatch(r"(SW|AO)\d", name):
        return f"Strip outlet {name}"
    return name


def lane(key, path):
    """The tray a cable rides in, from its first tray waypoint; else its sheet's lane."""
    for w in path:
        if isinstance(w, str):
            continue
        x, y, z = w
        if x == 1250 and z == 10:
            return "1"
        if y == 575:
            return "2a"
        if y == 10:
            return "2b"
        if (y == 220 and z == 10) or (x >= 1225 and y == 60):
            return "3"
    return SHEET_LANE.get(key[:2], "4")


def manhattan_legs(points):
    """Expand a waypoint list into axis-aligned legs."""
    out = [list(points[0])]
    for a, b in zip(points, points[1:]):
        cur = list(a)
        order = (2, 1, 0) if b[2] < a[2] else (0, 1, 2)
        for axis in order:
            if cur[axis] != b[axis]:
                cur[axis] = b[axis]
                out.append(list(cur))
    return out


# --- Harness YAML (just enough of it, without a YAML library) -----------------------------
def yaml_blocks(text):
    """Map every 2-space-indented block to (anchor, merges, scalar fields at 4 spaces)."""
    blocks, anchors, section, cur = {}, {}, None, None
    for line in text.split("\n"):
        if re.match(r"^\S", line):
            section, cur = line.split(":")[0], None
            continue
        m = re.match(r"^  ([\w.-]+):\s*(?:&(\S+))?\s*$", line)
        if m:
            cur = {"merges": [], "fields": {}}
            if section == "cables":
                blocks[m.group(1)] = cur
            if m.group(2):
                anchors[m.group(2)] = cur
            continue
        m = re.match(r"^    (<<|\w+):\s*(.*?)\s*$", line)
        if cur is not None and m:
            key, val = m.groups()
            if key == "<<":
                cur["merges"].append(val.lstrip("*"))
            elif val and not val.startswith((">", "|", "&")):
                cur["fields"][key] = val.strip("\"'")
    return blocks, anchors


def resolve(block, anchors, depth=0):
    out = {}
    for name in block["merges"]:
        if name in anchors and depth < 8:
            out.update(resolve(anchors[name], anchors, depth + 1))
    out.update(block["fields"])
    return out


def harness_info():
    common = (ROOT / "harness" / "_common.yml").read_text(encoding="utf-8")
    _, common_anchors = yaml_blocks(common)
    sheets, cables = {}, {}
    for path in sorted((ROOT / "harness").glob("[0-9]*.yml")):
        text = path.read_text(encoding="utf-8")
        sheet = path.name[:2]
        title = re.search(r"^  title:\s*(.*)$", text, re.M)
        sheets[sheet] = title.group(1).strip() if title else path.stem
        blocks, anchors = yaml_blocks(text)
        anchors = {**common_anchors, **anchors}
        for name, block in blocks.items():
            f = resolve(block, anchors)
            colors = re.findall(r"[A-Z]{2}", f.get("colors", ""))
            cables[f"{sheet}/{name}"] = {
                "type": f.get("type", ""), "gauge": f.get("gauge", "").replace("mm2", "mm²"), "colors": colors,
                "harness_length": float(f["length"]) if re.fullmatch(r"[\d.]+", f.get("length", "")) else None,
            }
    return sheets, cables


def data():
    sheets, info = harness_info()
    components = [
        {"id": k, "label": label(k), "group": group(k), "pos": list(v)} for k, v in routing.P.items()
    ]
    cables = []
    routed = [(k, p, False) for k, p in routing.PATHS.items()]
    local = [(k, p, True) for k, p in getattr(routing, "LOCAL", {}).items()]
    for key, path, is_local in routed + local:
        sheet, name = key.split("/")
        pts = [list(routing.pt(p)) for p in path]
        extra = info.get(key, {"type": "", "gauge": "", "colors": [], "harness_length": None})
        cables.append({
            "id": key, "sheet": sheet, "name": name, "lane": lane(key, path), "local": is_local,
            "length": extra["harness_length"] if is_local else routing.length_m(path),
            "report_only": key in routing.REPORT_ONLY,
            "via": [p if isinstance(p, str) else None for p in path],
            "waypoints": pts, "points": manhattan_legs(pts), **extra,
        })
    return {
        "cabinet": CABINET,
        "braces": [dict(zip(("name", "x0", "x1", "y0", "y1", "z0", "z1"), b)) for b in BRACES],
        "sheets": {s: t for s, t in sheets.items() if any(c["sheet"] == s for c in cables)},
        "lanes": list(LANES.items()), "groups": list(GROUPS.items()), "components": components, "cables": cables,
    }


def main():
    payload = json.dumps(data(), ensure_ascii=False).replace("</", "<\\/")
    page = (Path(__file__).resolve().parent / "cabinet3d.template.html").read_text(encoding="utf-8")
    page = page.replace("__THREE__", THREE).replace("__DATA__", payload)
    BUILD.mkdir(exist_ok=True)
    out = BUILD / "cabinet3d.html"
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out} ({len(routing.P)} components, {len(routing.PATHS)} routed + {len(routing.LOCAL)} local cables)")


if __name__ == "__main__":
    main()
