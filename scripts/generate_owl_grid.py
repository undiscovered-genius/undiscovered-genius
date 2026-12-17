#!/usr/bin/env python3
"""
Generate an animated "contribution skyline" SVG for a GitHub profile README.

* Fetches the last year of contributions from GitHub's GraphQL API.
* Colours: no contributions = black, few = white, most = blue.
* Cells glow and dim; a wave of glow follows an owl flying left to right.
* The owl image (assets/owl.png) is embedded as base64 so it works inside <img>.

Usage (CI):   GITHUB_TOKEN=... python scripts/generate_owl_grid.py --user undiscovered-genius
Preview:      python scripts/generate_owl_grid.py --demo
"""
import argparse
import base64
import io
import json
import os
import random
import urllib.request
from datetime import date

# ── Theme ──────────────────────────────────────────────────────────────────
BG = "#0D1117"
NULL_FILL = "#0A0E14"      # no contributions → black
NULL_STROKE = "#1B2736"
LOW = (234, 243, 255)      # few contributions → white
HIGH = (41, 121, 255)      # most contributions → blue
TITLE = "#58A6FF"
MUTED = "#6E7F95"

# ── Layout ─────────────────────────────────────────────────────────────────
CELL, GAP = 12, 3
PITCH = CELL + GAP
LEFT, RIGHT = 44, 24
OWL_H = 40                        # owl flies directly over the heatmap
GRID_TOP = 56
TRAVEL_SECONDS = 14

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
  }
}
"""


def fetch_calendar(user, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "owl-grid-generator"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise SystemExit(f"GitHub API error: {payload['errors']}")
    cal = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[(d["date"], d["contributionCount"], d["weekday"]) for d in w["contributionDays"]]
             for w in cal["weeks"]]
    return weeks, cal["totalContributions"]


def demo_calendar():
    """Random but plausible data, only for previewing the design."""
    rnd = random.Random(7)
    weeks, total = [], 0
    from datetime import timedelta
    start = date.today() - timedelta(days=52 * 7 + date.today().weekday() + 1)
    for w in range(53):
        days = []
        for d in range(7):
            day = start + timedelta(days=w * 7 + d)
            if day > date.today():
                break
            n = 0 if rnd.random() < 0.38 else int(rnd.expovariate(0.28))
            total += n
            days.append((day.isoformat(), n, d))
        weeks.append(days)
    return weeks, total


def mix(t):
    t = max(0.0, min(1.0, t))
    return "#%02X%02X%02X" % tuple(round(LOW[i] + (HIGH[i] - LOW[i]) * t) for i in range(3))


def load_owl(path, height=OWL_H):
    """Return (svg_fragment, width). Falls back to a drawn owl if no image."""
    if path and os.path.exists(path):
        raw = open(path, "rb").read()
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            w = max(1, round(im.width * height / im.height))
            im = im.resize((w * 2, height * 2), Image.LANCZOS)   # 2x for crisp retina
            buf = io.BytesIO()
            im.save(buf, "PNG", optimize=True)
            raw = buf.getvalue()
        except Exception:
            from struct import unpack
            w_px, h_px = unpack(">II", raw[16:24])
            w = max(1, round(w_px * height / h_px))
        b64 = base64.b64encode(raw).decode()
        return (f'<image width="{w}" height="{height}" href="data:image/png;base64,{b64}"/>', w)
    # Fallback: a small vector owl so the animation works before owl.png is added.
    owl = f"""
    <g>
      <path d="M6 14 L10 3 L16 10 Z M34 14 L30 3 L24 10 Z" fill="#1F6FEB"/>
      <ellipse cx="20" cy="26" rx="15" ry="15" fill="#2F81F7"/>
      <ellipse cx="20" cy="30" rx="9" ry="9" fill="#BBD7FF"/>
      <circle cx="13.5" cy="19" r="6" fill="#fff"/><circle cx="26.5" cy="19" r="6" fill="#fff"/>
      <circle cx="13.5" cy="19" r="2.8" fill="#0D1117"/><circle cx="26.5" cy="19" r="2.8" fill="#0D1117"/>
      <path d="M17.5 23 L22.5 23 L20 28 Z" fill="#FFB84D"/>
    </g>"""
    return owl, 40


def build_svg(weeks, total, owl_svg, owl_w, user):
    cols = len(weeks)
    grid_w = cols * PITCH - GAP
    width = LEFT + grid_w + RIGHT
    height = GRID_TOP + 7 * PITCH - GAP + 34
    grid_left = LEFT
    counts = [c for w in weeks for (_, c, _) in w]
    mx = max(counts) if counts and max(counts) > 0 else 1

    # Owl flies from just off the left edge to just past the right edge of the grid.
    x_start, x_end = grid_left - owl_w, grid_left + grid_w
    span = x_end - x_start
    # Vertically centred on the 7 rows, so the owl glides across the cells themselves.
    owl_y = round(GRID_TOP + (7 * PITCH - GAP) / 2 - OWL_H / 2)

    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
      f'height="{height}" role="img" aria-label="Animated contribution skyline for {user}">')
    a("<defs>"
      '<filter id="glow" x="-80%" y="-80%" width="260%" height="260%">'
      '<feGaussianBlur stdDeviation="2.6" result="b"/>'
      '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
      '<filter id="owlshadow" x="-40%" y="-40%" width="180%" height="190%">'
      '<feDropShadow dx="0" dy="3" stdDeviation="2.5" flood-color="#000" flood-opacity="0.85"/></filter>'
      '<linearGradient id="edge" x1="0" x2="1"><stop offset="0" stop-color="#0D47A1"/>'
      '<stop offset="1" stop-color="#58A6FF"/></linearGradient></defs>')
    a(f'<rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" rx="14" fill="{BG}" '
      f'stroke="url(#edge)" stroke-opacity="0.55"/>')
    a(f'<text x="{LEFT}" y="24" fill="{TITLE}" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
      f'font-size="14" font-weight="600">{total:,} contributions in the last year</text>')

    # Month labels
    last_month = None
    for ci, w in enumerate(weeks):
        if not w:
            continue
        d = date.fromisoformat(w[0][0])
        if d.month != last_month and ci < cols - 2:
            a(f'<text x="{grid_left + ci*PITCH}" y="{GRID_TOP-6}" fill="{MUTED}" '
              f'font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="10">{d.strftime("%b")}</text>')
            last_month = d.month
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        a(f'<text x="{LEFT-8}" y="{GRID_TOP + r*PITCH + 10}" text-anchor="end" fill="{MUTED}" '
          f'font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="9">{lab}</text>')

    # Grid: one group per column → owl-following glow wave
    rnd = random.Random(42)
    for ci, w in enumerate(weeks):
        cx = grid_left + ci * PITCH + CELL / 2
        f = (cx - owl_w / 2 - x_start) / span          # moment (0..1) the owl is overhead
        f = max(0.02, min(0.98, f))
        kt = [0, max(0, f - 0.07), f, min(1, f + 0.16), 1]
        kt = [round(max(0, min(1, k)), 4) for k in kt]
        a(f'<g opacity="0.72"><animate attributeName="opacity" values="0.72;0.72;1;0.72;0.72" '
          f'keyTimes="{";".join(map(str, kt))}" dur="{TRAVEL_SECONDS}s" repeatCount="indefinite"/>')
        for (day, n, wd) in w:
            x = grid_left + ci * PITCH
            y = GRID_TOP + wd * PITCH
            tip = f"<title>{n} contribution{'s' if n != 1 else ''} on {day}</title>"
            if n == 0:
                a(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="3" fill="{NULL_FILL}" '
                  f'stroke="{NULL_STROKE}">{tip}</rect>')
            else:
                t = (n / mx) ** 0.6
                glow = ' filter="url(#glow)"' if t > 0.55 else ""
                dur = round(rnd.uniform(2.4, 5.2), 2)
                begin = round(rnd.uniform(0, 4), 2)
                a(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="3" fill="{mix(t)}"{glow}>'
                  f'<animate attributeName="opacity" values="0.82;1;0.82" dur="{dur}s" begin="{begin}s" '
                  f'repeatCount="indefinite"/>{tip}</rect>')
        a("</g>")

    # Legend
    lx = width - RIGHT - 5 * PITCH - 70
    ly = height - 22
    a(f'<text x="{lx-6}" y="{ly+10}" text-anchor="end" fill="{MUTED}" '
      f'font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="10">Less</text>')
    legend = [(NULL_FILL, NULL_STROKE)] + [(mix(t), "none") for t in (0.1, 0.35, 0.65, 1.0)]
    for i, (fill, stroke) in enumerate(legend):
        a(f'<rect x="{lx + i*PITCH}" y="{ly}" width="{CELL}" height="{CELL}" rx="3" fill="{fill}" stroke="{stroke}"/>')
    a(f'<text x="{lx + 5*PITCH + 4}" y="{ly+10}" fill="{MUTED}" '
      f'font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="10">More</text>')

    # Owl: flies left → right OVER the heatmap, bobbing; fades at the ends, then loops.
    a(f'<g opacity="0"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.04;0.96;1" '
      f'dur="{TRAVEL_SECONDS}s" repeatCount="indefinite"/>'
      f'<animateTransform attributeName="transform" type="translate" '
      f'values="{x_start},{owl_y};{x_end},{owl_y}" dur="{TRAVEL_SECONDS}s" repeatCount="indefinite"/>'
      f'<g filter="url(#owlshadow)"><animateTransform attributeName="transform" type="translate" values="0,0;0,-4;0,0" '
      f'dur="0.9s" repeatCount="indefinite"/>{owl_svg}</g></g>')

    a("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="undiscovered-genius")
    ap.add_argument("--owl", default="assets/owl.png")
    ap.add_argument("--out", default="assets/contribution-owl.svg")
    ap.add_argument("--demo", action="store_true", help="use random sample data")
    args = ap.parse_args()

    if args.demo:
        weeks, total = demo_calendar()
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Set GITHUB_TOKEN (or use --demo).")
        weeks, total = fetch_calendar(args.user, token)

    owl_svg, owl_w = load_owl(args.owl)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(build_svg(weeks, total, owl_svg, owl_w, args.user))
    print(f"Wrote {args.out} ({total} contributions, {len(weeks)} weeks)")


if __name__ == "__main__":
    main()
