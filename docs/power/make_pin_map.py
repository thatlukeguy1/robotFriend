#!/usr/bin/env python3
"""Riley's Pi header: every pin and what's on it.  python docs/power/make_pin_map.py  (pin-map.svg)"""
from pathlib import Path

DEV = {"screen": "#2f6fd0", "touch": "#7a4fc9", "mic": "#d9822b", "amp": "#c0392b",
       "servo board": "#1f8a5b", "button": "#8a6d1f", "ground": "#222", "power": "#d33", "free": "#bbb"}
# pin: (device, label)
P = {1: ("mic", "mic VDD (3.3 V)"), 3: ("servo board", "servo SDA"), 5: ("servo board", "servo SCL + wake button"),
     9: ("mic", "mic GND"), 12: ("mic", "mic SCK + amp BCLK"), 14: ("button", "wake button GND"),
     15: ("touch", "touch T_IRQ"), 16: ("screen", "screen LED"), 17: ("servo board", "servo VCC (3.3 V)"),
     18: ("screen", "screen DC"), 19: ("screen", "screen SDI + touch T_DIN"), 20: ("screen", "screen GND"),
     21: ("touch", "touch T_DO"), 22: ("screen", "screen RESET"), 23: ("screen", "screen SCK + touch T_CLK"),
     24: ("screen", "screen CS"), 25: ("servo board", "servo GND"), 26: ("touch", "touch T_CS"),
     4: ("screen", "screen VCC (5 V)"), 34: ("mic", "mic L/R"), 35: ("mic", "mic WS + amp LRC"),
     38: ("mic", "mic SD"), 39: ("amp", "amp GAIN"), 40: ("amp", "amp DIN")}
GROUND = {6, 9, 14, 20, 25, 30, 34, 39}
FIVE, THREE = {2, 4}, {1, 17}

W, H = 1400, 980
x0, dx = 230, 47
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif">',
       f'<rect width="{W}" height="{H}" fill="#fff"/>',
       '<text x="40" y="52" font-size="34" font-weight="bold">Riley · Raspberry Pi pin map</text>',
       '<text x="40" y="86" font-size="19" fill="#555">Hold the Pi with its USB sockets on your RIGHT. The header is the double row along the top edge.</text>',
       f'<rect x="{x0-30}" y="300" width="{dx*20+20}" height="110" rx="10" fill="#1f1f1f"/>',
       f'<text x="{x0 + dx*20}" y="250" font-size="17" fill="#888">board edge ↑</text>',
       f'<text x="{x0 + dx*20 + 20}" y="370" font-size="17" fill="#888">USB →</text>',
       f'<text x="{x0-40}" y="335" font-size="15" fill="#888" text-anchor="end">edge row</text>',
       f'<text x="{x0-40}" y="390" font-size="15" fill="#888" text-anchor="end">inner row</text>']
for n in range(1, 41):
    col = (n - 1) // 2
    x = x0 + col * dx
    y = 330 if n % 2 == 0 else 385
    dev, label = P.get(n, (None, None))
    colour = DEV[dev] if dev else ("#555" if n in GROUND else "#d6b44a" if n not in FIVE | THREE else "#e55")
    svg.append(f'<rect x="{x-14}" y="{y-14}" width="28" height="28" rx="4" fill="{colour}" stroke="#fff" stroke-width="1.5"/>')
    svg.append(f'<text x="{x}" y="{y+6}" font-size="13" font-weight="bold" fill="#fff" text-anchor="middle">{n}</text>')
    if label:
        if n % 2 == 0:   # labels above, angled
            svg.append(f'<text transform="translate({x+4},{y-22}) rotate(-50)" font-size="15" fill="{colour}">{label}</text>')
        else:
            svg.append(f'<text transform="translate({x-4},{y+22}) rotate(50)" font-size="15" fill="{colour}">{label}</text>')
# notes
notes = [("power", "Pins 2 and 4 = 5 V, 1 and 17 = 3.3 V. The amp's VIN and GND go on the POWER RAIL, not the Pi."),
         ("ground", "Dark grey = a ground pin. Free ones left: 6 and 30. Any ground works for any GND wire."),
         ("free", "Gold = free. Shared pins (12, 19, 23, 35, 5) take two wires: use a Y-splice or breadboard."),
         ("servo board", "Servo board: SDA 3, SCL 5, VCC 17, GND 25. Its V+ header pin: leave EMPTY (power comes from the rail)."),
         ("mic", "Mic L/R on 34 (a ground), NEVER on pin 5. Pi power: USB-C lead from the rail.")]
for i, (dev, t) in enumerate(notes):
    y = 760 + i * 36
    svg.append(f'<rect x="40" y="{y-17}" width="22" height="22" rx="4" fill="{DEV[dev] if dev != "free" else "#d6b44a"}"/>')
    svg.append(f'<text x="74" y="{y}" font-size="18">{t}</text>')
for i, (dev, c) in enumerate([(k, v) for k, v in DEV.items() if k not in ("free", "power", "ground")]):
    svg.append(f'<rect x="{40 + i*200}" y="{690}" width="22" height="22" rx="4" fill="{c}"/><text x="{70 + i*200}" y="707" font-size="18">{dev}</text>')
svg.append("</svg>")
out = Path(__file__).with_name("pin-map.svg")
out.write_text("\n".join(svg))
print("Wrote", out)
