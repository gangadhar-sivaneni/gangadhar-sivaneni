"""Draws skin-coloured GitHub cards (stats, top languages, commit map) as SVG.

Runs inside the GitHub Action (stdlib only):
  python cards.py --user NAME --out dist --bg 0d1117 --title 39d353 --text c9d1d9 --icon 39d353 \
                  --muted 7d8590 --dots "#161b22,#0e4429,#006d32,#26a641,#39d353" --font mono
Needs env GITHUB_TOKEN.  Use --demo to render with made-up data (no token).
"""
import argparse, json, os, random, urllib.request
from base64 import b64encode
from datetime import date, timedelta
from html import escape
from pathlib import Path

FONTS = dict(mono="'JetBrains Mono','Cascadia Code',Consolas,'Courier New',monospace",
             sans="'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif",
             serif="'Palatino Linotype','Book Antiqua',Palatino,Georgia,serif")
PAPER = ('<filter id="paper" x="0" y="0" width="100%" height="100%">'
         '<feTurbulence type="fractalNoise" baseFrequency=".012" numOctaves="3" seed="2" result="blot"/>'
         '<feColorMatrix in="blot" type="matrix" values="0 0 0 0 .52 0 0 0 0 .34 0 0 0 0 .14 1.3 0 0 0 -.55" result="stain"/>'
         '<feTurbulence type="fractalNoise" baseFrequency=".75" numOctaves="2" seed="5" result="fine"/>'
         '<feColorMatrix in="fine" type="matrix" values="0 0 0 0 .35 0 0 0 0 .24 0 0 0 0 .1 .5 0 0 0 -.2" result="grain"/>'
         '<feMerge result="tex"><feMergeNode in="stain"/><feMergeNode in="grain"/></feMerge>'
         '<feComposite in="tex" in2="SourceGraphic" operator="in" result="t2"/>'
         '<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="t2"/></feMerge></filter>')
QUERY = """query($login:String!){user(login:$login){name login followers{totalCount} pullRequests{totalCount}
 issues{totalCount}
 repositories(ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:STARGAZERS,direction:DESC}){totalCount
  nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
 contributionsCollection{totalCommitContributions restrictedContributionsCount
  contributionCalendar{totalContributions weeks{contributionDays{contributionCount date weekday}}}}}}"""


def fetch(user):
    req = urllib.request.Request("https://api.github.com/graphql",
                                 data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
                                 headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"})
    data = json.load(urllib.request.urlopen(req))
    if data.get("errors"):
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def demo(user):
    rng, start = random.Random(1), date.today() - timedelta(days=364)
    days = [{"contributionCount": max(0, int(rng.gauss(3, 4))), "date": str(start + timedelta(d)),
             "weekday": (start + timedelta(d)).isoweekday() % 7} for d in range(365)]
    langs = [("Python", "#3572A5", 50), ("JavaScript", "#f1e05a", 30), ("Java", "#b07219", 20),
             ("HTML", "#e34c26", 12), ("CSS", "#563d7c", 8), ("C", "#555555", 5)]
    return {"name": user, "login": user, "followers": {"totalCount": 42}, "pullRequests": {"totalCount": 37},
            "issues": {"totalCount": 12},
            "repositories": {"totalCount": 24, "nodes": [{"stargazerCount": 15, "languages": {"edges": [
                {"size": s, "node": {"name": n, "color": c}} for n, c, s in langs]}}]},
            "contributionsCollection": {"totalCommitContributions": 812, "restrictedContributionsCount": 0,
                                        "contributionCalendar": {"totalContributions": sum(d["contributionCount"] for d in days),
                                                                 "weeks": [{"contributionDays": days[i:i + 7]} for i in range(0, 365, 7)]}}}


def card(w, h, a, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<style>text{{font-family:{FONTS[a.font]}}}.t{{fill:#{a.title};font-weight:800;font-size:18px}}'
            f'.x{{fill:#{a.text};font-size:14px}}.v{{fill:#{a.title};font-size:14px;font-weight:700}}'
            f'.mu{{fill:#{a.muted};font-size:11px}}'
            '.in{opacity:0;animation:in .5s ease forwards}@keyframes in{to{opacity:1}}</style>'
            + (f'<defs>{PAPER}</defs>' if getattr(a, "paper", False) else "")
            + f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="#{a.bg}" stroke="#{a.muted}" stroke-opacity=".35"'
            + (' filter="url(#paper)"/>' if getattr(a, "paper", False) else "/>")
            + f'{body}</svg>\n')


def stats_card(u, a):
    cc = u["contributionsCollection"]
    rows = [("Total stars", sum(r["stargazerCount"] for r in u["repositories"]["nodes"])),
            ("Commits (last year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
            ("Pull requests", u["pullRequests"]["totalCount"]), ("Issues", u["issues"]["totalCount"]),
            ("Public repos", u["repositories"]["totalCount"]), ("Followers", u["followers"]["totalCount"])]
    body = f'<text x="24" y="38" class="t">{escape(u["name"] or u["login"])} · GitHub Stats</text>'
    for i, (k, v) in enumerate(rows):
        y = 72 + i * 22
        body += (f'<g class="in" style="animation-delay:{i * .12:.2f}s"><circle cx="30" cy="{y - 5}" r="4" fill="#{a.icon}"/>'
                 f'<text x="44" y="{y}" class="x">{k}</text><text x="426" y="{y}" class="v" text-anchor="end">{v:,}</text></g>')
    return card(450, 210, a, body)


def langs_card(u, a):
    tot = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            tot.setdefault(n, [0, e["node"]["color"] or f"#{a.icon}"])[0] += e["size"]
    top = sorted(tot.items(), key=lambda kv: -kv[1][0])[:6]
    s = sum(v[0] for _, v in top) or 1
    body, x = '<text x="24" y="38" class="t">Top Languages</text><clipPath id="bar"><rect x="24" y="56" width="402" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">', 24.0
    for n, (size, c) in top:
        w = 402 * size / s
        body += f'<rect x="{x:.1f}" y="56" width="{w:.1f}" height="10" fill="{c}"/>'
        x += w
    body += "</g>"
    for i, (n, (size, c)) in enumerate(top):
        cx, cy = 24 + (i % 2) * 210, 98 + (i // 2) * 30
        body += (f'<g class="in" style="animation-delay:{i * .12:.2f}s"><circle cx="{cx + 6}" cy="{cy - 5}" r="6" fill="{c}"/>'
                 f'<text x="{cx + 20}" y="{cy}" class="x">{escape(n)} <tspan class="mu">{100 * size / s:.1f}%</tspan></text></g>')
    return card(450, 210, a, body)


def commits_card(u, a):
    cal = u["contributionsCollection"]["contributionCalendar"]
    dots = a.dots.split(",")
    counts = sorted(d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"] if d["contributionCount"])
    q = [counts[int(len(counts) * f)] for f in (.25, .5, .75)] if counts else [1, 2, 3]
    lvl = lambda n: 0 if n == 0 else 1 + sum(n > t for t in q)
    body, months = (f'<text x="24" y="34" class="t">Commit Map</text>'
                    f'<text x="876" y="34" class="x" text-anchor="end">{cal["totalContributions"]:,} contributions in the last year</text>'), ""
    seen = None
    for wi, w in enumerate(cal["weeks"]):
        x = 40 + wi * 15.5
        m = date.fromisoformat(w["contributionDays"][0]["date"]).strftime("%b")
        if m != seen and wi < len(cal["weeks"]) - 2:
            months += f'<text x="{x:.1f}" y="62" class="mu">{m}</text>'
            seen = m
        for d in w["contributionDays"]:
            body += (f'<rect class="in" style="animation-delay:{wi * .02:.2f}s" x="{x:.1f}" y="{72 + d["weekday"] * 15.5:.1f}" '
                     f'width="12" height="12" rx="3" fill="{dots[lvl(d["contributionCount"])]}">'
                     f'<title>{d["contributionCount"]} on {d["date"]}</title></rect>')
    legend = "".join(f'<rect x="{770 + i * 16}" y="190" width="12" height="12" rx="3" fill="{c}"/>' for i, c in enumerate(dots))
    return card(900, 215, a, body + months
                + '<text x="10" y="99" class="mu">Mon</text><text x="10" y="130" class="mu">Wed</text><text x="10" y="161" class="mu">Fri</text>'
                + f'<text x="762" y="200" class="mu" text-anchor="end">Less</text>{legend}<text x="854" y="200" class="mu">More</text>')



# ---------------------------------------------------------- quest style ---
def torn_rect(x, y, w, h, seed=1, amp=3.2, step=7):
    """A rectangle with hand-torn edges, as a fixed path (replaces the displacement filter)."""
    g, pts = random.Random(seed), []
    for (x0, y0, x1, y1) in ((x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)):
        n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / step))
        nx, ny = (0, 1) if y0 == y1 else (1, 0)
        for k in range(n):
            j = g.uniform(-amp, amp) + (g.uniform(-amp * 1.6, amp * 1.6) if g.random() < .15 else 0)
            pts.append((x0 + (x1 - x0) * k / n + nx * j, y0 + (y1 - y0) * k / n + ny * j))
    return "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in pts) + "Z"


INK, RED, GOLD, FADE = "#3d2d20", "#733c35", "#a68455", "#6e5440"
PARCHMENT, PANEL, PANEL_EDGE = "#ddc093", "#eeddbd", "#806248"
CHART_TONE = (
    '<filter id="chart-tone" color-interpolation-filters="sRGB">'
    '<feColorMatrix type="matrix" values="'
    '.78 .18 .04 0 .003  .11 .83 .06 0 .012  .09 .27 .64 0 .004  0 0 0 1 0"/>'
    '</filter>'
)


def nautical_background(w, h, outline, image_uri):
    """Draw the card's own artwork inside its torn-paper outline."""
    return (f'<defs><clipPath id="nautical-chart-edge"><path d="{outline}"/></clipPath>{CHART_TONE}</defs>'
            f'<path d="{outline}" fill="{PARCHMENT}"/>'
            '<g clip-path="url(#nautical-chart-edge)">'
            f'<image x="0" y="0" width="{w}" height="{h}" '
            f'preserveAspectRatio="none" opacity=".92" filter="url(#chart-tone)" xlink:href="{image_uri}"/></g>')


def cartouche(x, y, w, h, corner=12, opacity=".76"):
    def bevel(inset, cut):
        left, top = x + inset, y + inset
        right, bottom = x + w - inset, y + h - inset
        return (f"M{left + cut} {top}H{right - cut}L{right} {top + cut}V{bottom - cut}"
                f"L{right - cut} {bottom}H{left + cut}L{left} {bottom - cut}V{top + cut}Z")

    return (f'<path d="{bevel(0, corner)}" fill="{PANEL}" fill-opacity="{opacity}" '
            f'stroke="{PANEL_EDGE}" stroke-opacity=".66" stroke-width="1.2"/>'
            f'<path d="{bevel(6, corner - 4)}" fill="none" stroke="#f3e3c7" stroke-opacity=".68" stroke-width="1"/>')


def jpeg_asset(filename):
    artwork = Path(__file__).resolve().parents[1] / "assets" / filename
    return "data:image/jpeg;base64," + b64encode(artwork.read_bytes()).decode("ascii")


def scroll(name, w, h, a, defs, body):
    outline = torn_rect(10, 8, w - 20, h - 16, seed=w + h)
    image_uri = jpeg_asset(f"{name}-background.jpg")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<style>text{{font-family:{FONTS[a.font]}}}'
            '.in{opacity:0;animation:in .45s ease forwards}@keyframes in{to{opacity:1}}</style>'
            + (f'<defs>{defs}</defs>' if defs else "")
            + f'{nautical_background(w, h, outline, image_uri)}'
            f'<g clip-path="url(#nautical-chart-edge)">{body}</g></svg>\n')


def days_of(u):
    return [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]


def streak(counts):
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not done yet: streak can still be alive from yesterday
        i -= 1
    cur = 0
    while i >= 0 and counts[i] > 0:
        cur, i = cur + 1, i - 1
    return cur


def short(n):
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def count_up(n, b, size, fill, y=0):
    """Number that ticks up from 0 to n (frames of live text)."""
    return "".join(
        f'<text y="{y}" text-anchor="middle" font-size="{size}" font-weight="700" fill="{fill}" opacity="0">'
        f'{short(round(n * k / 12))}<set attributeName="opacity" to="1" begin="{b + k * .08:.2f}s"/>'
        + (f'<set attributeName="opacity" to="0" begin="{b + (k + 1) * .08:.2f}s"/>' if k < 12 else "") + '</text>'
        for k in range(1, 13))


def deeds_card(u, a):
    """The GitHub totals on aged, torn canvas banners hung from a sagging rope."""
    cc = u["contributionsCollection"]
    items = [("COMMITS", "this year", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
             ("REPOSITORIES", "built &amp; kept", u["repositories"]["totalCount"]),
             ("PULL REQUESTS", "sent into battle", u["pullRequests"]["totalCount"])]
    X0, X1, YR, SAG = 70, 830, 50, 30
    rope_y = lambda x: YR + SAG * 4 * ((x - X0) / (X1 - X0)) * (1 - (x - X0) / (X1 - X0))
    rope = f"M{X0} {YR}Q450 {YR + 2 * SAG} {X1} {YR}"
    hc = (f'<path d="M34 86C34 56 56 34 86 34M46 76C48 60 60 48 76 46" fill="none" stroke="{GOLD}" stroke-width="2"/>'
          f'<circle cx="52" cy="52" r="5" fill="none" stroke="{GOLD}" stroke-width="2"/>')
    body = (f'<rect x="30" y="28" width="840" height="284" fill="none" stroke="{INK}" stroke-opacity=".4" stroke-width="1.2"/>'
            f'<rect x="38" y="36" width="824" height="268" fill="none" stroke="{INK}" stroke-opacity=".24"/>'
            + "".join(f'<g transform="{tr}">{hc}</g>' for tr in
                      ("translate(0 -4)", "translate(900 -4) scale(-1 1)", "translate(0 344) scale(1 -1)", "translate(900 344) scale(-1 -1)"))
            + f'<path d="{rope}" fill="none" stroke="#715e53" stroke-width="4" stroke-linecap="round"/>'
            f'<path d="{rope}" fill="none" stroke="#ad9b89" stroke-width="4" stroke-dasharray="3 3"/>'
            f'<path d="{rope}" fill="none" stroke="{INK}" stroke-width=".8" stroke-dasharray="1 5" stroke-dashoffset="2"/>'
            + "".join(f'<circle cx="{x}" cy="{YR}" r="7" fill="#3a3a3a" stroke="#1a1a1a"/><circle cx="{x - 2}" cy="{YR - 2}" '
                      f'r="2" fill="#9a9a9a"/>' for x in (X0, X1)))
    fabric_width = 184
    cloth_defs = (f'<image id="cloth-atlas" width="{fabric_width * len(items)}" height="204" preserveAspectRatio="none" '
                  f'xlink:href="{jpeg_asset("deeds-canvas.jpg")}"/>')
    for i, (label, sub, n) in enumerate(items):
        cx, b, tilt = 210 + i * 240, .3 + i * .3, (-1.4, .9, -1.1)[i]
        top = rope_y(cx) + 10
        fold = (7, -5, 3)[i]
        rng = random.Random(67 + i)
        frayed_hem = [
            (x, 191 + round(fold * x / 88) + rng.randint(-6, 6))
            for x in range(84, -85, -6)
        ]
        frayed_hem[6 + i * 5] = (frayed_hem[6 + i * 5][0], 171)
        tear = 76 + i * 8
        edge = ("M-88 5Q-48 14 0 8T88 4L85 37L88 44L82 49L87 55"
                f"L87 {tear}L66 {tear + 12}L87 {tear + 19}L84 158L88 182"
                + "".join(f"L{x} {y}" for x, y in frayed_hem)
                + "L-87 184L-83 164L-88 157L-80 149L-88 145L-87 112"
                  "L-80 109L-88 102L-85 75L-88 68L-85 49Z")
        stitches = "M-82 14Q-45 24 0 17T81 13M-81 17Q-79 89-81 174M81 16Q84 87 79 174"
        hem = f"M-82 179Q-52 181-38 184T20 182Q56 {190 + fold} 83 178"
        yarn = "".join(f"M-75 {y}Q-42 {y+1} 0 {y-1}T75 {y}" for y in range(23, 171, 4))
        repair_x, repair_y = (-67, 63, -63)[i], (45, 139, 131)[i]
        patch = "M-8 -10Q-1 -13 9 -9L8 9Q0 12-8 8Z"
        repair = (
            f'<g transform="translate({repair_x} {repair_y}) rotate({(-12, 9, -7)[i]})">'
            f'<path d="{patch}" fill="#a38660" fill-opacity=".28" stroke="#886b49" stroke-opacity=".53" stroke-width=".65"/>'
            '<path d="M-6-8Q1-10 6-7L6 7Q0 9-6 7Z" fill="none" stroke="#f3dbad" stroke-width=".72" stroke-dasharray="1.3 1.05"/>'
            '</g>'
        )
        fibres = "".join(
            f"M{x} {y - 3}q{rng.randint(-3, 3)} 4 {rng.randint(-3, 3)} {rng.randint(4, 10)}"
            for x, y in frayed_hem
        )
        body += (f'<clipPath id="cloth-{i}"><path d="{edge}"/></clipPath>'
                 f'<g transform="translate({cx} {top:.1f})"><g opacity="0">'
                 f'<animate attributeName="opacity" from="0" to="1" begin="{b:.2f}s" dur=".3s" fill="freeze"/>'
                 f'<animateTransform attributeName="transform" type="translate" values="0 -18;0 3;0 0" keyTimes="0;.7;1" '
                 f'begin="{b:.2f}s" dur=".6s" fill="freeze"/>'
                 f'<g><animateTransform attributeName="transform" type="rotate" values="{tilt};{tilt + 1.3};{tilt - .7};{tilt}" '
                 f'dur="{5.5 + i * .7:.1f}s" repeatCount="indefinite"/>'
                 f'<path d="{edge}" fill="{INK}" opacity=".19" transform="translate(3 4)"/>'
                 f'<path d="{edge}" fill="#f3e6ca" stroke="{PANEL_EDGE}" stroke-width="1.35"/>'
                 f'<g clip-path="url(#cloth-{i})">'
                 f'<use class="deeds-cloth-texture" x="{-fabric_width / 2 - i * fabric_width:g}" '
                 'xlink:href="#cloth-atlas" opacity=".45"/>'
                 f'<path d="M-76 12Q-54 17-41 15Q-51 69-42 157L-45 185L-63 185'
                 f'Q-59 104-73 61ZM24 10Q39 10 61 8Q50 64 64 124L60 184L44 184Q45 103 31 58Z" '
                 f'fill="#b19369" opacity=".17"/>'
                 f'<path d="M-30 16Q-20 19-12 17Q-15 68-5 113L-4 184L-20 187Q-23 130-33 71ZM66 11L78 11'
                 f'Q73 85 73 132L77 178L68 180Q61 119 66 11Z" fill="#fbecd0" opacity=".45"/>'
                 f'<path d="{yarn}" fill="none" stroke="#f5e2bd" stroke-width=".34" stroke-opacity=".35"/>'
                 f'{repair}'
                 f'<path d="M-64 20Q-49 83-60 157M54 17Q65 77 55 166" fill="none" '
                 f'stroke="#77583a" stroke-opacity=".25" stroke-width="3.6"/>'
                 f'<path d="{stitches} {hem}" fill="none" stroke="#77583a" stroke-opacity=".8" '
                 f'stroke-width=".75" stroke-dasharray="2.1 2.2"/>'
                 f'<path d="{hem}" fill="none" stroke="#f6e3be" stroke-opacity=".68" transform="translate(0 2)"/>'
                 f'<path d="M-86 154Q-74 161-77 172T-62 192L-87 199Z M62 179Q74 165 90 176V201H69Z" '
                 f'fill="#795434" opacity=".19"/></g>'
                 f'<path d="{fibres}" fill="none" stroke="#9a774b" stroke-opacity=".75" stroke-width=".73" stroke-linecap="round"/>'
                 + count_up(n, b + .6, 50, INK, y=102)
                 + f'<path d="M-40 120H40" stroke="{GOLD}" stroke-width="1.2"/>'
                 f'<path d="M0 116L4 120L0 124L-4 120Z" fill="{RED}"/>'
                 f'<text y="145" text-anchor="middle" font-size="12.5" letter-spacing="3" fill="{RED}" font-weight="700">{label}</text>'
                 f'<text y="165" text-anchor="middle" font-size="12" font-style="italic" fill="{FADE}">{sub}</text>'
                 + "".join(f'<circle cx="{x}" cy="11" r="4.1" fill="#9a7548" stroke="#6e4f32"/>'
                           f'<circle cx="{x}" cy="11" r="1.65" fill="#49362a"/>' for x in (-62, 62))
                 + "</g></g></g>"
                 + "".join(f'<path d="M{cx + x - 4} {rope_y(cx + x - 4):.1f}Q{cx + x - 9} {top + 20:.1f} '
                           f'{cx + x} {top + 11:.1f}Q{cx + x + 8} {top + 5:.1f} {cx + x + 4} {rope_y(cx + x + 4):.1f}" '
                           f'fill="none" stroke="#795f49" stroke-width="1.7"/>' for x in (-62, 62)))
    return scroll("deeds", 900, 340, a, cloth_defs, body)


def campaign_snake(columns, x0, y0, step, seed):
    """Use two sets of calendar lanes for a closed, varied route."""
    if columns < 4:
        return ""

    rng = random.Random(seed)

    def sweep(start, end, row, lanes):
        col, direction = start, 1 if end > start else -1
        points = [(col, row)]
        while col != end:
            col += direction * min(abs(end - col), rng.randint(3, 7))
            points.append((col, row))
            if col != end:
                row = rng.choice([lane for lane in lanes if lane != row])
                points.append((col, row))
        return points

    right = columns - 2
    waypoints = sweep(1, right, 2, (1, 2, 3)) + sweep(right, 1, 5, (4, 5, 6))
    points = [(x0 + c * step - 1.6, y0 + r * step - 1.6) for c, r in waypoints]
    first, second = points[:2]
    # Close the loop along a straight lane so the head keeps its direction at the seam.
    seam = ((first[0] + second[0]) / 2, first[1])
    route = f"M{seam[0]:.2f} {seam[1]:.2f}"
    corner = 1.5
    closed = points + points[:2]
    for start, bend, end in zip(closed, closed[1:], closed[2:]):
        x, y = bend
        dx, dy = x - start[0], y - start[1]
        length_in = abs(dx) + abs(dy)
        before = x - corner * dx / length_in, y - corner * dy / length_in
        dx, dy = end[0] - x, end[1] - y
        length_out = abs(dx) + abs(dy)
        after = x + corner * dx / length_out, y + corner * dy / length_out
        route += f"L{before[0]:.2f} {before[1]:.2f}Q{x:.2f} {y:.2f} {after[0]:.2f} {after[1]:.2f}"
    route += f"L{seam[0]:.2f} {seam[1]:.2f}Z"

    length = sum(abs(a - c) + abs(b - d) for (a, b), (c, d) in zip(points, points[1:] + points[:1]))
    # The rounded corners make the rendered route slightly shorter than the lane distances.
    length -= len(points) * corner * .38
    travel = max(4.0, length / 51)
    speed = length / travel
    head = (
        '<path d="M-4 -1.6Q-3 -3.4 1.5 -3.2Q5.2 -3.2 6.5 -1.2V1.2Q5.2 3.2 1.5 3.2Q-3 3.4-4 1.6Z" '
        'fill="#121010" stroke="#0c0b0b" stroke-width=".5"/>'
        '<path d="M-2 -1.85Q1 -2.65 3.6 -2.15" fill="none" stroke="#746964" stroke-width=".55"/>'
        '<circle cx="3.9" cy="-1.55" r=".66" fill="#d5a65b"/><circle cx="3.9" cy="1.55" r=".66" fill="#d5a65b"/>'
        '<path d="M3.9 -2v.9m0 2.2v.9" stroke="#090808" stroke-width=".43"/>'
        '<path d="M6.5 0h3.4l1.7-1.15m-1.7 1.15 1.7 1.15" fill="none" stroke="#8b493e" stroke-width=".65">'
        '<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.12;.23;.31;1" dur="1.3s" repeatCount="indefinite"/></path>'
    )
    segments = [head]
    for radius in (2.2, 2.4, 2.55, 2.6, 2.62, 2.62, 2.56, 2.48, 2.39, 2.3, 2.16, 2.02, 1.9, 1.72, 1.52, 1.26, 1.03, .76):
        segments.append(
            f'<ellipse rx="{max(1.3, radius):.2f}" ry="{radius:.2f}" fill="#191616"/>'
            f'<path d="M-1 -{radius * .60:.2f}L.1 -{radius * .8:.2f}L1.1 -{radius * .60:.2f}" '
            'fill="none" stroke="#665b56" stroke-opacity=".57" stroke-width=".44"/>'
        )
    pieces = []
    for index, art in reversed(list(enumerate(segments))):
        # Start each piece partway through the same loop, already spaced behind the head.
        phase = (44 - index * 2.15) / speed
        pieces.append(
            f'<g><animateMotion rotate="auto" dur="{travel:.2f}s" begin="-{phase:.3f}s" '
            'calcMode="paced" repeatCount="indefinite">'
            '<mpath xlink:href="#snake-route"/></animateMotion>'
            f'{art}</g>'
        )
    return (f'<defs><path id="snake-route" d="{route}"/></defs><g id="campaign-snake">'
            + "".join(pieces) + '</g>')


def campaign_naval_scene():
    """The ship glides toward shore, then a fixed cannon sends one shot into its bow wave."""
    cycle = 11.5
    approach, fire, splash = ".46", ".62", ".682"
    ship = (
        '<g id="campaign-boat" transform="translate(557 333)">'
        '<animateTransform attributeName="transform" type="translate" values="557 333;702 333;702 333" '
        f'keyTimes="0;{approach};1" dur="{cycle}s" repeatCount="indefinite"/>'
        '<animate attributeName="opacity" values="1;1;0;0" '
        f'keyTimes="0;.94;.985;1" dur="{cycle}s" repeatCount="indefinite"/>'
        '<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -1.25;0 1.1;0 0" '
        'dur="2.3s" repeatCount="indefinite"/>'
        f'<path d="M-16 -2Q-9 0 7-2L16-4L12 3Q7 7-9 6Z" fill="#644529" stroke="{INK}" stroke-width=".8"/>'
        f'<path d="M-12 1Q0 3 11 0L8 3H-8Z" fill="#ad8555"/><path d="M1-2V-24M-8-2V-16" stroke="{INK}" stroke-width="1.05"/>'
        f'<path d="M2 -22Q8-16 12-6Q6-8 2-7Z M-1-20L-9-7Q-4-8-1-6Z M-9-15L-14-6H-9Z" '
        f'fill="#e3c491" stroke="#795b3d" stroke-width=".85"/><path d="M1-24l7-1.5-2.5 2.5L1-22Z" fill="{RED}"/>'
        '<path d="M-27 5Q-18 3-13 5M-28 8Q-17 7-12 8M-7 8Q2 9 9 6M12 6l8-2" '
        'fill="none" stroke="#80674b" stroke-opacity=".72" stroke-width=".85"/></g></g>'
    )
    cannon = (
        '<g id="campaign-cannon" transform="translate(825 332)">'
        f'<ellipse cy="9" rx="27" ry="5" fill="#c9ab7e" stroke="{INK}" stroke-opacity=".5"/>'
        f'<path d="M-12 6L11 6L7-3H-7Z" fill="#6b4220" stroke="{INK}" stroke-width=".9"/>'
        f'<path d="M-28 -9L2-7Q7-6 6-3Q6 .4 1 1L-26 0Z" fill="#363332" stroke="{INK}" stroke-width=".9"/>'
        '<path d="M-21-6L1-5M-26-9v9" stroke="#8d7f6b" stroke-width=".95"/>'
        + "".join(f'<g transform="translate({x} 6)"><circle r="4.5" fill="#69472b" stroke="#382b20" stroke-width=".85"/>'
                  '<path d="M-3.1 0h6.2m-3.1-3.1v6.2" stroke="#34251b" stroke-width=".7"/></g>' for x in (-7, 7))
        + '</g>'
    )
    effects = (
        '<g id="campaign-cannon-shot">'
        '<path d="M797 328L786 324L789 328L783 332L791 331L789 336Z" fill="#e8ab52" opacity="0">'
        f'<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;.609;{fire};.65;1" dur="{cycle}s" repeatCount="indefinite"/></path>'
        '<circle cx="791" cy="325" r="3" fill="#82796e" opacity="0" filter="url(#mist)">'
        f'<animate attributeName="opacity" values="0;0;.55;0;0" keyTimes="0;.609;{fire};.79;1" dur="{cycle}s" repeatCount="indefinite"/>'
        f'<animate attributeName="r" values="3;3;10;10" keyTimes="0;{fire};.79;1" dur="{cycle}s" repeatCount="indefinite"/>'
        f'<animate attributeName="cy" values="325;325;314;314" keyTimes="0;{fire};.79;1" dur="{cycle}s" repeatCount="indefinite"/></circle>'
        '<circle id="campaign-ball" r="2.3" fill="#302a27" opacity="0">'
        '<animateMotion path="M797 328Q758 308 723 336" keyPoints="0;0;1;1" '
        f'keyTimes="0;{fire};{splash};1" dur="{cycle}s" calcMode="linear" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0;1;0;0" keyTimes="0;{fire};{splash};1" dur="{cycle}s" '
        'calcMode="discrete" repeatCount="indefinite"/></circle>'
        '<g transform="translate(723 336)" opacity="0">'
        f'<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;.679;{splash};.76;1" dur="{cycle}s" repeatCount="indefinite"/>'
        '<path d="M-1 0l-6-7m8 7 3-9m-2 9 7-5M-8 2Q0 5 8 2" fill="none" stroke="#856147" stroke-width="1.2"/>'
        '</g></g>'
    )
    return ship + cannon + effects


def war_card(u, a):
    """Your contribution graph drawn as an old campaign map: one continent of days (the squares never
    move), a snake winding between the calendar cells, a clock tower firing at a squad, and a ship."""
    import random as _r
    weeks = u["contributionsCollection"]["contributionCalendar"]["weeks"]
    total = u["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    days = days_of(u)
    counts = sorted(d["contributionCount"] for d in days if d["contributionCount"])
    q = [counts[int(len(counts) * f)] for f in (.25, .5, .75)] if counts else [1, 2, 3]
    lvl = lambda n: 0 if n == 0 else 1 + sum(n > t for t in q)
    quiet = "#ddc9a7"
    shades = [quiet, "#c7a38e", "#a97865", "#895347", "#67382e"]
    S = 15.2
    X0 = 462 - (len(weeks) * S - 2.2) / 2
    Y0 = 128
    pos, cells, months, seen = {}, "", "", None
    for wi, w in enumerate(weeks):
        x = X0 + wi * S
        m = date.fromisoformat(w["contributionDays"][0]["date"]).strftime("%b")
        if m != seen and wi < len(weeks) - 2:
            months += (f'<text x="{x:.1f}" y="{Y0 + 7 * S + 16:.1f}" font-size="10.5" letter-spacing="1.5" fill="{FADE}">'
                       f'{m.upper()}</text>')
            seen = m
        for d in w["contributionDays"]:
            y, n = Y0 + d["weekday"] * S, d["contributionCount"]
            pos[d["date"]] = (x + 6, y + 6)
            if n:
                cells += (f'<rect x="{x + .5:.1f}" y="{y + .5:.1f}" width="11" height="11" rx="2" fill="{shades[lvl(n)]}" '
                          f'stroke="{INK}" stroke-opacity=".28"><title>{n} on {d["date"]}</title></rect>')
            else:
                cells += (f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="10" height="10" rx="2" fill="{quiet}" stroke="{INK}" '
                          f'stroke-opacity=".16"><title>0 on {d["date"]}</title></rect>')
    best = max((d for d in days if d["contributionCount"]), key=lambda d: d["contributionCount"], default=None)
    best_ring, note = "", ""
    route_seed = date.fromisoformat(days[-1]["date"]).toordinal() if days else 0
    snake = campaign_snake(len(weeks), X0, Y0, S, route_seed)
    if best:
        bx, by = pos[best["date"]]
        best_ring = f'<rect x="{bx - 9:.1f}" y="{by - 9:.1f}" width="18" height="18" rx="4" fill="none" stroke="{GOLD}" stroke-width="2.2"/>'
        note = (f'<text x="56" y="318" font-size="12.5" font-style="italic" fill="{INK}">⚑ Greatest battle · '
                f'<tspan fill="{RED}" font-weight="700">{best["contributionCount"]} contributions</tspan> on '
                f'{date.fromisoformat(best["date"]).strftime("%d %B %Y")}</text>')
    legend = "".join(f'<rect x="{x}" y="330" width="11" height="11" rx="2" fill="{c}" stroke="{INK}" stroke-opacity=".35"/>'
                     f'<text x="{x + 15}" y="340" font-size="11" fill="{FADE}">{n}</text>'
                     for x, c, n in ((56, quiet, "Quiet"), (106, shades[1], "Skirmish"), (178, shades[2], "Battle"),
                                     (238, shades[3], "Siege"), (290, shades[4], "Great war")))
    cart = (cartouche(270, 20, 360, 52, corner=10)
            + f'<text x="450" y="45" text-anchor="middle" font-size="17" letter-spacing="6" fill="{RED}">THE CAMPAIGN MAP</text>'
            f'<text x="450" y="60" text-anchor="middle" font-size="11.5" font-style="italic" fill="{INK}">{total:,} contributions · the last twelve months</text>')
    # Scale bar for the calendar.
    scale = (f'<g transform="translate(436 322)"><path d="M0 0H88" stroke="{INK}" stroke-width="1.2"/>'
             + "".join(f'<rect x="{k * 22}" y="-4" width="22" height="5" fill="{INK if k % 2 == 0 else PANEL}" stroke="{INK}" stroke-width=".8"/>'
                       for k in range(4))
             + f'<text x="0" y="16" font-size="9.5" fill="{FADE}">0</text><text x="88" y="16" text-anchor="end" font-size="9.5" '
               f'fill="{FADE}">4 weeks</text></g>')
    rng = _r.Random(4)
    waves = "".join(f'<path d="M{x:.0f} {y:.0f}q5 -4 10 0q5 -4 10 0" fill="none" stroke="#4a6b7a" stroke-opacity=".4" stroke-width="1.2">'
                    f'<animateTransform attributeName="transform" type="translate" values="0 0;6 0;0 0" dur="{rng.uniform(3, 5):.1f}s" '
                    f'repeatCount="indefinite"/></path>'
                    for x, y in ([(rng.uniform(640, 790), rng.uniform(28, 74)) for _ in range(4)]
                                 + [(rng.uniform(370, 580), rng.uniform(310, 342)) for _ in range(4)]
                                 + [(rng.uniform(780, 860), rng.uniform(306, 330)) for _ in range(3)]))
    # top-left: a stone watchtower with an archer loosing arrows over a column of marching soldiers
    tower = (f'<g><ellipse cx="60" cy="76" rx="27" ry="5" fill="#ead8a6" stroke="{INK}" stroke-opacity=".5"/>'
             f'<path d="M48 76L50 37H70L72 76Z" fill="#d9c9a0" stroke="{INK}" stroke-width="1.2"/>'
             + "".join(f'<path d="M{49.4 - (y - 37) * .05:.1f} {y}H{70.6 + (y - 37) * .05:.1f}" stroke="{INK}" stroke-opacity=".35" stroke-width=".7"/>'
                       for y in range(43, 76, 6))
             + "".join(f'<path d="M{x} {y}v6" stroke="{INK}" stroke-opacity=".3" stroke-width=".6"/>'
                       for k, y in enumerate(range(37, 73, 6)) for x in ((54, 62, 68) if k % 2 else (52, 58, 65)))
             + f'<path d="M46 37V29H50V32H54V29H58V32H62V29H66V32H70V29H74V37Z" fill="#cbb98c" stroke="{INK}" stroke-width="1.1"/>'
               f'<path d="M57 76V67Q60 63 63 67V76Z" fill="#3a2a1a"/><rect x="59" y="48" width="2" height="7" fill="#3a2a1a"/>'
               f'<line x1="60" y1="29" x2="60" y2="15" stroke="{INK}" stroke-width="1.1"/>'
               f'<path fill="{RED}"><animate attributeName="d" dur="1.2s" repeatCount="indefinite" '
               f'values="M60 15Q65 13 70 16L67 18.5L70 21Q65 19 60 21Z;M60 15Q65 17 70 15L67 18L70 20Q65 22 60 21Z;M60 15Q65 13 70 16L67 18.5L70 21Q65 19 60 21Z"/></path>'
               f'<circle cx="67" cy="25.5" r="1.7" fill="#e8c9a0" stroke="{INK}" stroke-width=".4"/>'
               f'<path d="M70 22Q73 26 70 30" fill="none" stroke="#5a3a1e" stroke-width=".9"/>'
             + f'<circle cx="60" cy="43" r="6.2" fill="#e6c990" stroke="{INK}" stroke-width=".85"/>'
               f'<path d="M60 39.5V43L62.8 44.5" fill="none" stroke="{INK}" stroke-width=".85" stroke-linecap="round"/>'
               f'<path d="M60 37.5v1.1m0 8.8v1.1m-5.5 -5.5h1.1m8.8 0h1.1" stroke="{INK}" stroke-width=".65"/></g>')

    duration, start_x, hit_x, spacing = 11.3, 293, 103, 21

    def cue(seconds):
        return f"{seconds / duration:.4f}"

    arrival, approach_start, ready = cue(5.2), cue(.18), cue(5.0)
    spear = ('<path d="M-8 0H9" stroke="#6d4b2f" stroke-width="1.35" stroke-linecap="round"/>'
             f'<path d="M14 0L8 2.05V-2.05Z" fill="#a19783" stroke="{INK}" stroke-width=".65"/>')

    def soldier(release, lead=False):
        legs = (f'<path d="M0 -7L-2.6 0M0 -7L2.6 0" stroke="{INK}" fill="none" stroke-width="1.1" stroke-linecap="round">'
                f'<animate attributeName="d" dur=".68s" repeatCount="indefinite" '
                'values="M0 -7L-3 0M0 -7L3 0;M0 -7L0 -1.5M0 -7L0 0;'
                'M0 -7L3 0M0 -7L-3 0;M0 -7L0 0M0 -7L0 -1.5;M0 -7L-3 0M0 -7L3 0"/>'
                f'<animate attributeName="opacity" values="1;0;0" keyTimes="0;{arrival};1" calcMode="discrete" '
                f'dur="{duration}s" repeatCount="indefinite"/></path>'
                f'<path d="M-1 -7L-1.4 0M1 -7L1.4 0" stroke="{INK}" stroke-width="1.1" stroke-linecap="round" opacity="0">'
                f'<animate attributeName="opacity" values="0;1;1" keyTimes="0;{arrival};1" calcMode="discrete" '
                f'dur="{duration}s" repeatCount="indefinite"/></path>')
        gear = (f'<line x1="0" y1="-11" x2="1" y2="-30" stroke="{INK}" stroke-width=".9"/>'
                f'<path fill="{RED}"><animate attributeName="d" dur="1s" repeatCount="indefinite" '
                f'values="M1 -30Q6 -31 11 -29L8 -27L11 -25Q6 -26 1 -25Z;M1 -30Q6 -28 11 -30L8 -28L11 -26Q6 -24 1 -25Z;'
                f'M1 -30Q6 -31 11 -29L8 -27L11 -25Q6 -26 1 -25Z"/></path>' if lead else
                f'<circle cx="-3.2" cy="-10" r="3" fill="{GOLD}" stroke="{INK}" stroke-width=".6"/><circle cx="-3.2" cy="-10" r=".8" fill="{INK}"/>')
        windup, recovery = cue(release - .206), cue(release + .404)
        release = cue(release)
        throw = (
            '<g class="campaign-throw-arm" transform="translate(4 -11)">'
            '<g class="campaign-held-spear" transform="rotate(-73)">'
            f'<animate attributeName="opacity" values="1;0;0" keyTimes="0;{release};1" '
            f'calcMode="discrete" dur="{duration}s" repeatCount="indefinite"/>'
            f'<animateTransform attributeName="transform" type="rotate" values="-73;-73;-134;0;0" '
            f'keyTimes="0;{ready};{windup};{release};1" dur="{duration}s" repeatCount="indefinite"/>'
            f'{spear}</g>'
            '<path d="M-3 0Q-2 2 0 0" fill="none" stroke="#59422e" stroke-width="1.15" stroke-linecap="round">'
            '<animate attributeName="d" values="M-3 0Q-2 2 0 0;M-3 0Q-2 2 0 0;M-3 0Q-4-3 0 0;'
            'M-7 0Q-4-1 0 0;M-3 0Q-2 2 0 0;M-3 0Q-2 2 0 0" '
            f'keyTimes="0;{ready};{windup};{release};{recovery};1" dur="{duration}s" repeatCount="indefinite"/>'
            '</path>'
            f'<animateTransform attributeName="transform" type="translate" values="4 -11;4 -11;-2 -16;8 -12;4 -11;4 -11" '
            f'keyTimes="0;{ready};{windup};{release};{recovery};1" dur="{duration}s" repeatCount="indefinite"/>'
            '</g>'
        )
        return (f'<g>{legs}'
                f'<path d="M-3 -13.5H3L3.6 -6.5H-3.6Z" fill="{RED}" stroke="{INK}" stroke-width=".5"/>'
                f'<circle cy="-16" r="2.1" fill="#e8c9a0" stroke="{INK}" stroke-width=".4"/>'
                f'<path d="M-2.5 -16.4A2.5 2.5 0 0 1 2.5 -16.4Z" fill="#8a8a8a" stroke="{INK}" stroke-width=".3"/>{gear}{throw}</g>')
    # The line approaches together, then each arrow has its own flight, impact and fall.
    squad, volley, counterattack = [], [], []
    for member in range(5):
        x = hit_x + member * spacing
        release = 5.40 + member * .86
        launch = release + .14
        impact = launch + .593
        spear_end = release + .35 + member * .077
        fall = impact + .465
        fade = fall + .817
        squad.append(
            f'<g class="campaign-soldier" transform="translate({member * spacing} 0) scale(-1 1)"><g>'
            f'<animateTransform attributeName="transform" type="rotate" values="0;0;{-78 + 3 * member};-87" '
            f'keyTimes="0;{cue(impact)};{cue(fall)};1" dur="{duration}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;{cue(fall)};{cue(fade)};1" '
            f'dur="{duration}s" repeatCount="indefinite"/>{soldier(release, lead=member == 0)}</g></g>'
        )
        counterattack.append(
            f'<g class="campaign-spear" opacity="0"><animateMotion path="M{x - 8} 62'
            f'Q{(x + 74) / 2:.1f} {44 - member * 2} 83 {51 + member * 2}" '
            f'keyPoints="0;0;1;1" keyTimes="0;{cue(release)};{cue(spear_end)};1" calcMode="linear" rotate="auto" '
            f'dur="{duration}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;{cue(release)};{cue(spear_end)};{cue(spear_end + .327)};1" '
            f'calcMode="discrete" dur="{duration}s" repeatCount="indefinite"/>{spear}</g>'
        )
        volley.append(
            f'<g class="campaign-arrow" opacity="0"><animateMotion path="M71 25Q{(71 + x) / 2:.1f} {13 + member} {x} 63" '
            f'keyPoints="0;0;1;1" keyTimes="0;{cue(launch)};{cue(impact)};1" calcMode="linear" rotate="auto" '
            f'dur="{duration}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;{cue(launch)};{cue(impact)};{cue(fall)};1" '
            f'calcMode="discrete" dur="{duration}s" repeatCount="indefinite"/>'
            f'<path d="M-9 0H0M0 0L-3 -1.75M0 0L-3 1.75M-8 0L-10 -1.3M-8 0L-10 1.3" '
            f'fill="none" stroke="{INK}" stroke-width="1.15" stroke-linecap="round"/></g>'
            f'<path d="M{x-4} 60l-2 -2m6 1v-3m4 4l2 -2" '
            'fill="none" stroke="#b1854f" stroke-width="1.05" opacity="0">'
            f'<animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;{cue(impact - .103)};{cue(impact)};{cue(fall)};1" '
            f'dur="{duration}s" repeatCount="indefinite"/></path>'
        )
    # The title plaque masks the line until each soldier passes its left edge.
    troops = ('<g clip-path="url(#campaign-title-exit)">'
              f'<g id="campaign-squad" transform="translate({start_x} 70)">'
              f'<animateTransform attributeName="transform" type="translate" '
              f'values="{start_x} 70;{start_x} 70;{hit_x} 74;{hit_x} 74" '
              f'keyTimes="0;{approach_start};{arrival};1" calcMode="spline" '
              f'keySplines="0 0 1 1;.32 .14 .68 .88;0 0 1 1" dur="{duration}s" repeatCount="indefinite"/>'
              + "".join(squad) + '</g></g><g id="campaign-volley">' + "".join(volley)
              + '</g><g id="campaign-spears">' + "".join(counterattack) + "</g>")
    naval_scene = campaign_naval_scene()
    gulls = "".join(f'<g><animateMotion path="M{cx} {cy}a{r} {r * .45:.0f} 0 1 1 0.1 0" dur="{d}s" begin="{-k * 2}s" repeatCount="indefinite"/>'
                    f'<path fill="none" stroke="{INK}" stroke-width="1.2" stroke-linecap="round"><animate attributeName="d" dur=".7s" '
                    f'repeatCount="indefinite" values="M-5 0q2.5 -4 5 0q2.5 -4 5 0;M-5 -2q2.5 2 5 2q2.5 0 5 -2;M-5 0q2.5 -4 5 0q2.5 -4 5 0"/></path></g>'
                    for k, (cx, cy, r, d) in enumerate(((720, 46, 36, 11), (700, 50, 26, 8))))
    defs = ('<filter id="mist" x="-40%" y="-80%" width="180%" height="260%">'
            '<feGaussianBlur stdDeviation="7"/></filter>'
            '<clipPath id="campaign-title-exit"><path d="M0 20H280L270 30V62L280 72V85H0Z"/></clipPath>')
    body = (f'<rect x="22" y="16" width="856" height="334" fill="none" stroke="{INK}" stroke-width="1.2" stroke-opacity=".4"/>'
            f'<rect x="30" y="23" width="840" height="320" fill="none" stroke="{INK}" stroke-opacity=".24"/>'
            + cartouche(40, 300, 824, 48, corner=10)
            + waves + tower + troops + gulls + naval_scene
            + f'<path d="{torn_rect(X0 - 48, 90, len(weeks) * S + 81, 198, seed=9, amp=5, step=10)}" fill="{INK}" opacity=".14"/>'
              f'<path d="{torn_rect(X0 - 46, 88, len(weeks) * S + 76, 196, seed=9, amp=5, step=10)}" fill="{PANEL}" '
              f'fill-opacity=".79" stroke="{PANEL_EDGE}" stroke-width="1.2" stroke-opacity=".57"/>'
            + cells + months + best_ring + snake
            + cart + scale + note + legend)
    return scroll("war", 900, 360, a, defs, body)


def main():
    p = argparse.ArgumentParser()
    for k in ("user", "out", "bg", "title", "text", "icon", "muted", "dots"):
        p.add_argument(f"--{k}", required=True)
    p.add_argument("--font", default="mono", choices=FONTS)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--paper", action="store_true", help="parchment texture")
    p.add_argument("--style", default="classic", choices=("classic", "quest"))
    a = p.parse_args()
    u = demo(a.user) if a.demo else fetch(a.user)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in STYLES[a.style]:
        (out / f"{name}.svg").write_text(fn(u, a), encoding="utf-8")
    print("cards written to", out)


STYLES = dict(classic=(("stats", stats_card), ("langs", langs_card), ("commits", commits_card)),
              quest=(("deeds", deeds_card), ("war", war_card)))

if __name__ == "__main__":
    main()
