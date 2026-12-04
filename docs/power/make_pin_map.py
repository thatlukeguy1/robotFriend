#!/usr/bin/env python3
"""Riley's Pi header as a big, upright chart: every pin and what's on it.
    python docs/power/make_pin_map.py      (pin-map.svg; pin-map.png via a browser screenshot)"""
from pathlib import Path

COL = {"Screen": "#2563c9", "Touch": "#7c4dcc", "Mic": "#d97716", "Amp": "#c62828",
       "Servo board": "#15803d", "Wake button": "#7a5c10"}
# pin: [(device, what)]  (a shared pin has two)
USE = {
    1: [("Mic", "VDD")], 3: [("Servo board", "SDA")], 4: [("Screen", "VCC")],
    5: [("Servo board", "SCL"), ("Wake button", "one leg")], 9: [("Mic", "GND")],
    12: [("Mic", "SCK"), ("Amp", "BCLK")], 14: [("Wake button", "other leg")], 15: [("Touch", "T_IRQ")],
 17: [("Servo board", "VCC")], 18: [("Screen", "DC")],
    19: [("Screen", "SDI"), ("Touch", "T_DIN")], 20: [("Screen", "GND")], 21: [("Touch", "T_DO")],
    22: [("Screen", "RESET")], 23: [("Screen", "SCK"), ("Touch", "T_CLK")], 24: [("Screen", "CS")],
    25: [("Servo board", "GND")], 26: [("Touch", "T_CS")], 34: [("Mic", "L/R")], 32: [("Screen", "LED (dimming)")],
    35: [("Mic", "WS"), ("Amp", "LRC")], 38: [("Mic", "SD")], 39: [("Amp", "GAIN")], 40: [("Amp", "DIN")]}
KIND = {1: "3.3V", 17: "3.3V", 2: "5V", 4: "5V", 6: "GND", 9: "GND", 14: "GND", 20: "GND", 25: "GND",
        30: "GND", 34: "GND", 39: "GND"}

W, ROW, TOP = 1240, 62, 400
CX = W / 2
pinx = {1: CX - 34, 0: CX + 34}            # odd pins left, even right
s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{TOP + 20*ROW + 260}" font-family="Helvetica,Arial,sans-serif">',
     f'<rect width="100%" height="100%" fill="#fff"/>',
     '<text x="40" y="60" font-size="40" font-weight="bold">Riley · which wire goes on which Pi pin</text>',
     '<text x="40" y="100" font-size="22" fill="#444">Turn the Pi so the pin header runs DOWN its right-hand side and the USB sockets point TOWARDS you:</text>',
     '<text x="40" y="130" font-size="22" fill="#444">then the pins sit exactly like this chart. Pin 1 is the top-left one (it has a square pad underneath).</text>']
# little orientation sketch
ox, oy = 40, 160
s += [f'<rect x="{ox}" y="{oy}" width="110" height="150" rx="8" fill="#2f8a46"/>',
      f'<rect x="{ox+88}" y="{oy+8}" width="14" height="100" rx="2" fill="#222"/>',
      f'<circle cx="{ox+91}" cy="{oy+13}" r="3" fill="#ffcc00"/>',
      f'<rect x="{ox+8}" y="{oy+128}" width="26" height="26" fill="#b9bcc0"/><rect x="{ox+42}" y="{oy+128}" width="26" height="26" fill="#b9bcc0"/>',
      f'<rect x="{ox+76}" y="{oy+128}" width="26" height="26" fill="#b9bcc0"/>',
      f'<text x="{ox+130}" y="{oy+30}" font-size="18" fill="#444">← header on the right, pin 1 (yellow) at the top</text>',
      f'<text x="{ox+130}" y="{oy+145}" font-size="18" fill="#444">← USB and network sockets facing you</text>']
for r in range(20):
    y = TOP + r * ROW
    if r % 2 == 0:
        s.append(f'<rect x="20" y="{y-ROW/2+6}" width="{W-40}" height="{ROW}" fill="#f6f6f4"/>')
s.append(f'<rect x="{CX-62}" y="{TOP-30}" width="124" height="{20*ROW+12}" rx="12" fill="#1c1c1c"/>')
for r in range(20):
    y = TOP + r * ROW + 6
    for n, side in ((2*r + 1, -1), (2*r + 2, 1)):
        x = pinx[n % 2]
        use = USE.get(n)
        kind = KIND.get(n, "")
        if use:
            fill = COL[use[0][0]]
        elif kind == "GND":
            fill = "#555"
        elif kind in ("5V", "3.3V"):
            fill = "#e05a5a"
        else:
            fill = "#e6e3da"
        s.append(f'<circle cx="{x}" cy="{y}" r="24" fill="{fill}" stroke="#fff" stroke-width="2"/>')
        s.append(f'<text x="{x}" y="{y+8}" font-size="22" font-weight="bold" text-anchor="middle" fill="{"#333" if fill=="#e6e3da" else "#fff"}">{n}</text>')
        anchor = "end" if side < 0 else "start"
        tx = x + side * 44
        if use:
            words = "  +  ".join(f"{d} {w}" for d, w in use)
            # first device's colour for the text, a pill behind it
            parts = []
            for i, (d, w) in enumerate(use):
                parts.append(f'<tspan fill="{COL[d]}" font-weight="bold">{d}</tspan><tspan fill="#222"> {w}</tspan>')
            sep = '<tspan fill="#999">   +   </tspan>'
            body = sep.join(parts)
            note = f'<tspan fill="#999" font-size="17">   ({kind})</tspan>' if kind else ""
            if side < 0:
                s.append(f'<text x="{tx}" y="{y+8}" font-size="23" text-anchor="end">{note if False else ""}{body}</text>')
                if kind:
                    s.append(f'<text x="{tx}" y="{y+27}" font-size="15" text-anchor="end" fill="#888">{kind} pin</text>')
            else:
                s.append(f'<text x="{tx}" y="{y+8}" font-size="23" text-anchor="start">{body}</text>')
                if kind:
                    s.append(f'<text x="{tx}" y="{y+27}" font-size="15" text-anchor="start" fill="#888">{kind} pin</text>')
        else:
            label = {"GND": "spare ground", "5V": "5 V (spare)", "3.3V": "3.3 V"}.get(kind, "")
            if label:
                s.append(f'<text x="{tx}" y="{y+8}" font-size="19" text-anchor="{anchor}" fill="#aaa">{label}</text>')
yb = TOP + 20 * ROW + 20
notes = [("#c62828", "The AMP's VIN and GND go on the POWER RAIL (lever connectors), not on the Pi."),
         ("#15803d", "The SERVO BOARD's V+ header pin stays EMPTY: its power comes from the rail."),
         ("#555", "Pins with two wires (5, 12, 19, 23, 35): use a Y-splice or a breadboard row."),
         ("#d97716", "Mic L/R goes on 34, a ground pin. NEVER on pin 5."),
         ("#e05a5a", "The Pi itself is powered by the USB-C lead from the rail.")]
for i, (c, t) in enumerate(notes):
    y = yb + 30 + i * 40
    s.append(f'<rect x="40" y="{y-20}" width="24" height="24" rx="5" fill="{c}"/><text x="80" y="{y}" font-size="22">{t}</text>')
s.append("</svg>")
out = Path(__file__).with_name("pin-map.svg")
out.write_text("\n".join(s))
print("Wrote", out)
