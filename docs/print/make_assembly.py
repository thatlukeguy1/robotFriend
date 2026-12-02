#!/usr/bin/env python3
"""
The printed body's assembly booklet: every step, which parts and screws, and where they go.

    python docs/print/make_parts.py && python docs/print/make_assembly.py && node docs/print/assembly.js

This writes assembly.json (the steps, and every part and screw in its place); assembly.html draws
one step, and assembly.js draws them all into assembly.pdf. Every position comes from
make_parts.py, so the booklet always matches the parts.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import make_parts as P  # noqa: E402

PRINT_BEIGE, PRINT_GOLD, BLACK = "#e8dcc0", "#d4aa3a", "#16181c"
SERVO_BLUE, BOARD_GREEN, PCA_BLUE, METAL = "#2f6fd8", "#2f8a46", "#3d6db5", "#a7abb0"


def box(lo, hi, colour):
    return {"kind": "box", "min": list(map(float, lo)), "max": list(map(float, hi)), "colour": colour}


def cyl(p0, p1, d, colour):
    return {"kind": "cyl", "p0": list(map(float, p0)), "p1": list(map(float, p1)), "r": d / 2, "colour": colour}


def screw(head, direction, length, d=2.0, label=""):
    """A screw whose head sits at `head`, pointing `direction` (into the hole)."""
    return {"kind": "screw", "head": list(map(float, head)), "dir": list(map(float, direction)), "len": float(length),
            "d": float(d), "label": label}


def items():
    n = P.neck_world()
    t = P.tilt_servo_x()
    s = P.screen_layout()
    c = P.chin_layout()
    cy = P.NECK_Y
    hx, hy, hz = 0.0, cy - P.PIVOT_STATIONS[1], n["pivot_z"] + P.LUG_DROP      # head coordinates -> world
    H = lambda x, y, z: (x + hx, y + hy, z + hz)                                  # noqa: E731
    out = {}
    # the printed parts, where make_parts.py put them
    parts, _ = P.build()
    for name, (m, at) in parts.items():
        x0, y0, z0, x1, y1, z1 = m.translate(at).bounding_box()
        out[name] = {"kind": "stl", "file": f"stl/_world_{name}.stl", "offset": [(x0 + x1) / 2, (y0 + y1) / 2, z0],
                     "colour": P.PRINT[name][1] if P.PRINT[name][1] != "#c9a227" else PRINT_GOLD}
    fw = P.FACE_WALL
    # --- the base
    lay = P.base_layout()
    px, py = P.PI_AT
    sz = P.FLOOR_T + P.STANDOFF
    out["Pi"] = box((px, py, sz), (px + 85, py + 56, sz + 1.6), BOARD_GREEN)
    out["Pi ports"] = box((px + 66, py + 2, sz + 1.6), (px + 88, py + 54, sz + 16), METAL)
    for i, (ax, ay) in enumerate(P.PI_HOLES):
        out[f"Pi screw {i}"] = screw((px + ax, py + ay, sz + 1.6), (0, 0, -1), 6, 2.5, "M2.5 × 6")
    bx0, by0, bx1, by1, *_ = lay["servo_board"]
    out["servo board"] = box((bx0, by0, sz), (bx1, by1, sz + 1.6), PCA_BLUE)
    bcx, bcy = (bx0 + bx1) / 2, (by0 + by1) / 2
    w, l = P.SERVO_BOARD_HOLES
    for i, (dx, dy) in enumerate([(-w / 2, -l / 2), (w / 2, -l / 2), (-w / 2, l / 2), (w / 2, l / 2)]):
        out[f"board screw {i}"] = screw((bcx + dx, bcy + dy, sz + 1.6), (0, 0, -1), 6, 2.5, "M2.5 × 6")
    ax0, ay0, ax1, ay1, *_ = lay["amp"]
    out["amp"] = box((ax0, ay0, P.FLOOR_T + 1), (ax1, ay1, P.FLOOR_T + 2.6), "#6b3fa0")
    spx0, spy0, spx1, spy1, spz0, spz1 = lay["speaker"]
    out["speaker"] = box((spx0, spy0, spz0), (spx1, spy1, spz1), "#1b1b1b")
    for i, dx in enumerate((-P.SPEAKER_HOLES / 2, P.SPEAKER_HOLES / 2)):
        out[f"speaker bolt {i}"] = screw((dx, spy0, P.FLOOR_T + P.SPEAKER[1] / 2), (0, 1, 0), 25, 3.0, "M3 bolt")
    # --- the pan servo, under the deck
    sx0, sy0, sx1, sy1, sz0_, sz1_ = P.pan_servo_box()
    tab = (P.SERVO["tabs"] - P.SERVO["length"]) / 2
    out["pan servo"] = box((sx0, sy0, sz0_), (sx1, sy1, sz1_), SERVO_BLUE)
    out["pan servo tabs"] = box((sx0 - tab, sy0, n["tabs_top"] - 3), (sx1 + tab, sy1, n["tabs_top"]), SERVO_BLUE)
    out["pan servo shaft"] = cyl((0, cy, sz1_), (0, cy, n["shaft_top"]), 5, "#f1f1f1")
    case_c = (sx0 + sx1) / 2
    for i, dx in enumerate((-P.SERVO["hole_spacing"] / 2, P.SERVO["hole_spacing"] / 2)):
        out[f"pan tab screw {i}"] = screw((case_c + dx, cy, n["tabs_top"] - 3), (0, 0, 1), 6, 2.0, "M2 × 6")
    # --- the bearing
    q = P.BEARING["square"] / 2
    out["bearing"] = box((-q, cy - q, n["deck_top"]), (q, cy + q, n["disc_z"]), "#b9bdc2")
    r = P.BEARING["bottom_holes"] * math.sqrt(0.5)
    for i, (sx, sy) in enumerate([(-1, -1), (1, -1), (1, 1), (-1, 1)]):
        out[f"bearing bolt {i}"] = screw((sx * r, cy + sy * r, n["deck_top"] + 1.5), (0, 0, -1), 10, 3.0, "M3 × 10 + nut")
    # --- hub, horn, disc
    hb = n["hub_bottom"]
    out["pan horn"] = cyl((0, cy, hb - 1.6), (0, cy, hb), P.HORN["diameter"], "#f1f1f1")
    for i, dx in enumerate((-P.HORN["hole_r"], P.HORN["hole_r"])):
        out[f"horn screw {i}"] = screw((dx, cy, hb - 1.6), (0, 0, 1), 4, 1.6, "horn screw")
    dz1 = n["disc_z"] + P.DISC_T
    for i in range(3):
        a = math.radians(90 + i * 120)
        out[f"hub screw {i}"] = screw((10.5 * math.cos(a), cy + 10.5 * math.sin(a), dz1), (0, 0, -1), 10, 2.0, "M2 × 10")
    r = P.BEARING["top_holes"]
    for i in range(4):
        a = math.radians(45 + i * 90)
        out[f"disc bolt {i}"] = screw((r * math.cos(a), cy + r * math.sin(a), dz1), (0, 0, -1), 10, 3.0, "M3 × 10 + nut")
    out["pan centre screw"] = screw((0, cy, dz1), (0, 0, -1), 14, 2.0, "horn's centre screw")
    # --- the deck onto the pillars
    for i, (x, y) in enumerate(P.pillar_xy()):
        out[f"deck screw {i}"] = screw((x, y, P.BASE[2]), (0, 0, -1), 10, 3.0, "M3 × 10")
    # --- inside the head
    x0, x1 = s["pcb_x"]; z0, z1 = s["pcb_z"]
    gy = fw + P.SCREEN_GLASS_DEPTH
    out["screen"] = box(H(x0, gy, z0), H(x1, gy + 1.6, z1), "#2a6db0")
    gw = s["glass"][0]
    out["screen glass"] = box(H(-gw / 2, fw, z0), H(gw / 2, gy, z1), "#111318")
    for i, (x, z) in enumerate([(x0 + P.SCREEN_HOLES[0], z0 + P.SCREEN_HOLES[1]), (x1 - P.SCREEN_HOLES[0], z0 + P.SCREEN_HOLES[1]),
                                (x0 + P.SCREEN_HOLES[0], z1 - P.SCREEN_HOLES[1]), (x1 - P.SCREEN_HOLES[0], z1 - P.SCREEN_HOLES[1])]):
        out[f"screen screw {i}"] = screw(H(x, gy + 1.6, z), (0, -1, 0), 5, 2.0, "M2 × 5")
    cam_y = fw + P.CAMERA_LENS
    out["camera"] = box(H(-P.CAMERA[0] / 2, cam_y, c["board_bottom"]), H(P.CAMERA[0] / 2, cam_y + 1, c["board_top"]), BOARD_GREEN)
    out["camera lens"] = box(H(-4.25, fw + 0.2, c["lens_z"] - 4.25), H(4.25, cam_y, c["lens_z"] + 4.25), "#0c0c0e")
    hx0, hy0, hdx, hdy = P.CAMERA_HOLES
    k = 0
    for x in (-P.CAMERA[0] / 2 + hx0, -P.CAMERA[0] / 2 + hx0 + hdx):
        for z in (c["board_top"] - hy0, c["board_top"] - hy0 - hdy):
            out[f"camera screw {k}"] = screw(H(x, cam_y + 1, z), (0, -1, 0), 5, 2.0, "M2 × 5")
            k += 1
    out["mic"] = cyl(H(-P.CHIN_X, fw + 0.05, c["lens_z"]), H(-P.CHIN_X, fw + 1.2, c["lens_z"]), P.MIC_BOARD, "#2d2d7a")
    out["light"] = cyl(H(P.CHIN_X, fw + 1, c["lens_z"]), H(P.CHIN_X, fw + 9, c["lens_z"]), 5, "#e0e8e0")
    hw = P.HEAD[0]
    for i, sx in enumerate((-1, 1)):
        out[f"head screw {i}"] = screw(H(sx * hw / 2, P.BEZEL_DEPTH + 2.5, P.RIB_Z), (-sx, 0, 0), 6, 2.0, "M2 × 6")
    # --- the tilt
    pz = n["pivot_z"]
    case_t = pz - (P.SERVO["length"] / 2 - P.SERVO["shaft_from_end"])
    out["tilt servo"] = box((t["shaft_top"] + 3, cy - 6, case_t - 11.5), (t["body_out"], cy + 6, case_t + 11.5), SERVO_BLUE)
    out["tilt servo tabs"] = box((t["tabs_in"], cy - 6, case_t - 16), (t["arm_in"], cy + 6, case_t + 16), SERVO_BLUE)
    out["tilt servo shaft"] = cyl((t["shaft_top"], cy, pz), (t["shaft_top"] + 3, cy, pz), 5, "#f1f1f1")
    for i, dz in enumerate((-P.SERVO["hole_spacing"] / 2, P.SERVO["hole_spacing"] / 2)):
        out[f"tilt tab screw {i}"] = screw((t["tabs_in"], cy, case_t + dz), (1, 0, 0), 6, 2.0, "M2 × 6")
    lug_out = P.LUG_X + P.LUG_T / 2
    out["tilt horn"] = cyl((lug_out, cy, pz), (lug_out + 1.6, cy, pz), P.HORN["diameter"], "#f1f1f1")
    for i, dz in enumerate((-P.HORN["hole_r"], P.HORN["hole_r"])):
        out[f"tilt horn screw {i}"] = screw((lug_out + 1.6, cy, pz + dz), (-1, 0, 0), 4, 1.6, "horn screw")
    out["tilt centre screw"] = screw((lug_out - P.LUG_T, cy, pz), (1, 0, 0), 6, 2.0, "horn's centre screw")
    arm_out = -(P.LUG_X + P.LUG_T / 2 + P.WASHER + P.ARM_T)
    out["hinge bolt"] = screw((arm_out, cy, pz), (1, 0, 0), 16, 3.0, "M3 × 16")
    out["pencil"] = cyl((-60, hy + P.PIVOT_STATIONS[1], hz - P.LUG_DROP), (60, hy + P.PIVOT_STATIONS[1], hz - P.LUG_DROP), 7, "#f2c230")
    return out


def names(prefix, n):
    return [f"{prefix} {i}" for i in range(n)]


BASE = ["base_frame", "Pi", "Pi ports", "servo board", "amp", "speaker"]
DECK = ["base_deck", "pan servo", "pan servo tabs", "pan servo shaft", "bearing"]
DISC = ["horn_hub", "pan horn", "drive_disc"]
HEAD_IN = ["screen", "screen glass", "camera", "camera lens", "mic", "light"]
HEAD = ["head_front", "face_plate", "head_back"]
TILT = ["tilt servo", "tilt servo tabs", "tilt servo shaft"]
CENTRE = ("Centre the servos first", "cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.servos centre")


def steps():
    up = lambda d: [0, 0, d]      # noqa: E731
    S = []

    def step(title, text, new, context=(), view=(-1.0, -1.25, 0.95), hardware=(), command=None, note=None, focus=None):
        S.append({"title": title, "text": text, "new": new, "context": list(context), "view": list(view),
                  "hardware": [list(h) for h in hardware], "command": command, "note": note, "focus": focus})

    step("The base: the Pi",
         "Stand the Pi on its 4 posts: USB and network sockets to the RIGHT, the pins along the BACK. One screw in each corner.",
         {"Pi": up(30), "Pi ports": up(30), **{k: up(55) for k in names("Pi screw", 4)}}, ["base_frame"],
         hardware=[("4×", "M2.5 × 6 self-tapping")])
    step("The servo board, the amp, the speaker",
         "Servo board on its 4 posts (its pins to the back). The amp in its tray on foam tape. The speaker faces FORWARD on its bracket, rubber washers between them.",
         {"servo board": up(25), **{k: up(45) for k in names("board screw", 4)}, "amp": up(25), "speaker": [0, -40, 0],
          **{k: [0, -62, 0] for k in names("speaker bolt", 2)}}, ["base_frame", "Pi", "Pi ports"],
         hardware=[("4×", "M2.5 × 6 self-tapping"), ("2×", "M3 bolt + nut, long enough for your speaker"), ("4×", "rubber washer"), ("", "foam tape")])
    step("Wire the power and the boards now",
         "Follow the power booklet (docs/power): the fuse, the rail, the servo board and the Pi's USB-C lead all live on this floor. Easier now than with the deck on.",
         {}, BASE, note="Power booklet, steps 1 to 8")
    step("The pan servo, under the deck",
         "Turn the deck over. Push the servo's case into its pocket, shaft through the round hole, and screw its tabs to the two blocks.",
         {"pan servo": up(-35), "pan servo tabs": up(-35), "pan servo shaft": up(-35), **{k: up(-55) for k in names("pan tab screw", 2)}},
         ["base_deck"], view=(-1.0, -1.25, -0.8), hardware=[("2×", "M2 × 6 self-tapping")])
    step("The bearing, on top of the deck",
         "Bolt the bearing's bottom plate to the deck, the nuts underneath.",
         {"bearing": up(25), **{k: up(45) for k in names("bearing bolt", 4)}}, ["base_deck", "pan servo", "pan servo tabs", "pan servo shaft"],
         hardware=[("4×", "M3 × 10 bolt + nut")])
    step("The horn onto the hub, the hub onto the disc",
         "Screw the round horn to the bottom of the hub with the horn's own little screws. Then the hub to the bottom of the disc: 3 screws down through the disc.",
         {"horn_hub": up(-18), "pan horn": up(-42), **{k: up(-58) for k in names("horn screw", 2)}, **{k: up(30) for k in names("hub screw", 3)}},
         ["drive_disc"], view=(-1.0, -1.25, -0.55), hardware=[("2×", "horn screw (in the servo's bag)"), ("3×", "M2 × 10 self-tapping")],
         focus=["horn_hub", "drive_disc", "pan horn"])
    step("The disc onto the bearing",
         "Centre the pan servo (below). Lower the disc so the horn pushes onto the shaft with the yoke's arms straight across, side to side. Bolt the disc to the bearing's top plate, then the horn's centre screw goes in through the hole in the middle.",
         {"drive_disc": up(35), "horn_hub": up(35), "pan horn": up(35), **{k: up(60) for k in names("disc bolt", 4)}, "pan centre screw": up(70)},
         DECK, hardware=[("4×", "M3 × 10 bolt + nut"), ("1×", "horn's centre screw")], command=CENTRE)
    step("The deck onto the base",
         "Feed the pan servo's lead down to the servo board (channel 0), and the head's leads down through the slot behind the bearing. Then screw the deck onto the 4 pillars.",
         {**{k: up(45) for k in DECK + DISC}, **{k: up(70) for k in names("deck screw", 4)}}, BASE,
         hardware=[("4×", "M3 × 10 self-tapping")])
    step("Inside the face: screen, camera, mic, light",
         "Seen from behind, so left and right are swapped in the picture. The screen face-down on its 4 posts. Under it: the camera, lens into its hole; the mic in its ring (foam behind it); the light in its sleeve.",
         {"screen": [0, 25, 0], "screen glass": [0, 25, 0], **{k: [0, 45, 0] for k in names("screen screw", 4)},
          "camera": [0, 25, 0], "camera lens": [0, 25, 0], **{k: [0, 45, 0] for k in names("camera screw", 4)},
          "mic": [0, 22, 0], "light": [0, 22, 0]}, ["head_front"], view=(0.75, 1.3, 0.55),
         hardware=[("8×", "M2 × 5 self-tapping"), ("", "foam tape")])
    step("The black face plate",
         "A thin line of clear glue round the back edge of the plate, then press it on: its window, lens, mic and light holes over the face's. Leave the glue to set.",
         {"face_plate": [0, -30, 0]}, ["head_front"], view=(-0.7, -1.4, 0.5), hardware=[("", "clear glue (epoxy)")])
    step("Join the head's halves",
         "Bring all the head's leads out through the hole underneath the back half. Slide the back half onto the front half's lip, one screw in each side.",
         {"head_back": [0, 40, 0], **{f"head screw {i}": [(-1, 1)[i] * 22, 0, 0] for i in range(2)}},
         ["head_front", "face_plate"], view=(-1.3, 0.6, 0.6), hardware=[("2×", "M2 × 6 self-tapping")])
    step("Find her balance",
         "Rest the finished head on a pencil through each of the 3 hinge holes in turn. Use the hole she hangs most level from.",
         {"pencil": [0, 0, 0], **{k: [0, 0, 0] for k in HEAD}}, [], view=(-1.4, -0.35, 0.25), note="Front heavy? Use a hole nearer the face.")
    step("The tilt servo, into the right arm",
         "Centre the tilt servo (below). From the inside, pass its body out through the window in the right arm, and screw its tabs to the arm.",
         {**{k: [-30, 0, 0] for k in TILT}, **{k: [-38, 0, 0] for k in names("tilt tab screw", 2)}},
         ["drive_disc"], view=(0.9, -1.25, 0.6), hardware=[("2×", "M2 × 6 self-tapping")], command=CENTRE)
    step("Hang the head",
         "Screw the second round horn to the head's right lug, at the hole you chose. Lower the head between the arms, push that horn onto the tilt servo's shaft (head looking straight ahead), centre screw in from the inside. The left side: the M3 bolt through the arm and the lug, a washer either side, lock nut just snug: the head must swing freely.",
         {**{k: up(45) for k in HEAD}, "tilt horn": [15, 0, 45], **{k: [30, 0, 45] for k in names("tilt horn screw", 2)},
          "tilt centre screw": [-12, 0, 45], "hinge bolt": [-30, 0, 0]},
         ["drive_disc", "horn_hub", *TILT], view=(-1.0, -1.25, 0.7),
         hardware=[("2×", "horn screw (in the servo's bag)"), ("1×", "horn's centre screw"), ("1×", "M3 × 16 bolt, 2 washers, nylon lock nut")])
    step("Riley!",
         "Plug the tilt servo into the servo board (channel 1), power up, and try the slow sweep: python -m bolt_body.servos sweep pan, then sweep tilt. If one turns the wrong way, set SERVO_PAN_REVERSE=1 or SERVO_TILT_REVERSE=1 in bolt.env.",
         {k: [0, 0, 0] for k in BASE + DECK + DISC + HEAD + TILT + ["tilt horn"]}, [], view=(-1.0, -1.35, 0.6))
    return S


def main():
    data = {"items": items(), "steps": steps()}
    (HERE / "assembly.json").write_text(json.dumps(data, indent=1))
    print("Wrote", HERE / "assembly.json", f"({len(data['steps'])} steps)")


if __name__ == "__main__":
    main()
