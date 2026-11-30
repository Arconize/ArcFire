#!/usr/bin/env python3
import datetime
import math
import time


def scalloped_path(cx=100, cy=100, r_base=84, amp=5.5, lobes=12, steps=180):
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        r = r_base + amp * math.cos(lobes * a)
        x = cx + r * math.cos(a)
        y = cy + r * math.sin(a)
        pts.append(f"{'M' if i == 0 else 'L'}{x:.2f},{y:.2f}")
    return " ".join(pts) + " Z"


SCALLOP = scalloped_path()


def hand_xy(angle_deg, length, cx=100, cy=100):
    rad = math.radians(angle_deg - 90)
    return cx + length * math.cos(rad), cy + length * math.sin(rad)


def render(path):
    now = datetime.datetime.now()
    h = (now.hour % 12) + now.minute / 60.0
    m = now.minute + now.second / 60.0
    s = now.second

    hx, hy = hand_xy(h * 30.0, 44)
    mx, my = hand_xy(m * 6.0, 62)
    sx, sy = hand_xy(s * 6.0, 68)

    ticks = []
    for i in range(12):
        tx, ty = hand_xy(i * 30.0, 72)
        r = 2.6 if i % 3 == 0 else 1.5
        col = "#D0BCFF" if i % 3 == 0 else "#938F99"
        ticks.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="{r}" fill="{col}" />')

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200">
  <path d="{SCALLOP}" fill="#1D1B20" fill-opacity="0.82" stroke="#D0BCFF" stroke-opacity="0.32" stroke-width="2.2"/>
  <circle cx="100" cy="100" r="78" fill="#2B2930" fill-opacity="0.38"/>
  {"".join(ticks)}
  <line x1="100" y1="100" x2="{hx:.1f}" y2="{hy:.1f}" stroke="#D0BCFF" stroke-width="10" stroke-linecap="round"/>
  <line x1="100" y1="100" x2="{mx:.1f}" y2="{my:.1f}" stroke="#EADDFF" stroke-width="6.5" stroke-linecap="round"/>
  <line x1="100" y1="100" x2="{sx:.1f}" y2="{sy:.1f}" stroke="#EFB8C8" stroke-width="2.2" stroke-linecap="round"/>
  <circle cx="100" cy="100" r="6" fill="#4F378B" stroke="#EADDFF" stroke-width="2"/>
</svg>'''

    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)


if __name__ == "__main__":
    flip = 0
    while True:
        # Alternating /tmp path forces Eww/GTK to refresh the crisp SVG every second
        out_path = f"/tmp/md3-analog-clock-{flip}.svg"
        render(out_path)
        print(out_path, flush=True)
        flip = 1 - flip
        time.sleep(1.0)
