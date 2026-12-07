"""Render the profile cards (light and dark SVG) and README.md from profile.json.

Standard library only. Activity data comes from the GitHub GraphQL API when GITHUB_TOKEN
is set, otherwise from the cached assets/src/activity.json.

    python scripts/build.py
"""

import base64
import hashlib
import datetime as dt
import json
import math
import os
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "src"
OUT = ROOT / "assets"

PROFILE = json.loads((ROOT / "profile.json").read_text())
METRICS = json.loads((SRC / "metrics.json").read_text())
ICONS = json.loads((SRC / "icons.json").read_text())
SIGNATURE = json.loads((SRC / "signature.json").read_text())
FONTS = {name: base64.b64encode((SRC / f"{name}.woff2").read_bytes()).decode() for name in ("sans", "mono")}

WIDTH = 840
PAIR_WIDTH = 412
RADIUS = 28
EASE = "cubic-bezier(.2,.7,.2,1)"
SPRING = "cubic-bezier(.34,1.56,.64,1)"

THEMES = {
    "light": {
        "card": "#f5f5f7",
        "tile": "#ffffff",
        "text": "#1d1d1f",
        "muted": "#6e6e73",
        "faint": "#86868b",
        "line": "#d2d2d7",
        "accent": "#0071e3",
        "accentText": "#ffffff",
        "green": "#28a745",
        "amber": "#c77700",
        "bezel": "#1d1d1f",
        "bezelEdge": "#1d1d1f",
        "heat": ["#e3e3e8", "#b5d3f5", "#7ab2ee", "#3a8de6", "#0071e3"],
        "shadow": 0.16,
        "glow": 0.17,
    },
    "dark": {
        "card": "#1c1c1e",
        "tile": "#2c2c2e",
        "text": "#f5f5f7",
        "muted": "#a1a1a6",
        "faint": "#8d8d93",
        "line": "#3a3a3c",
        "accent": "#2997ff",
        "accentText": "#ffffff",
        "green": "#30d158",
        "amber": "#ffb340",
        "bezel": "#000000",
        "bezelEdge": "#48484a",
        "heat": ["#2c2c2e", "#103a66", "#185a9e", "#1f7ad6", "#2997ff"],
        "shadow": 0.45,
        "glow": 0.16,
    },
}


# Text measurement and layout

def text_width(text, size, weight=400, family="sans", tracking=0.0):
    table = METRICS[family][str(weight)]
    units = sum(table.get(char, 600) for char in text)
    return units * size / 1000 + tracking * size * len(text)


def wrap(text, size, max_width, weight=400, family="sans"):
    lines = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and text_width(candidate, size, weight, family) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def text(x, y, content, size, fill, weight=400, family="sans", tracking=0.0, anchor="start", extra=""):
    family_class = ' class="m"' if family == "mono" else ""
    letter_spacing = f' letter-spacing="{tracking}em"' if tracking else ""
    text_anchor = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}"'
        f"{family_class}{letter_spacing}{text_anchor}{extra}>{escape(content)}</text>"
    )


def paragraph(x, y, content, size, max_width, line_height, fill, weight=400):
    lines = wrap(content, size, max_width, weight)
    parts = [text(x, y + index * line_height, line, size, fill, weight) for index, line in enumerate(lines)]
    return "".join(parts), y + (len(lines) - 1) * line_height


def eyebrow(x, y, content, fill):
    return text(x, y, content, 13, fill, 700)


# Drawing primitives

def icon(name, x, y, size, fill):
    data = ICONS[name]
    return (
        f'<svg x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" viewBox="{data["viewBox"]}">'
        f'<path d="{data["d"]}" fill="{fill}"/></svg>'
    )


def linkedin_icon(x, y, size, fill, background):
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="{size * 0.22:.1f}" fill="{fill}"/>'
        + text(x + size * 0.5, y + size * 0.76, "in", size * 0.7, background, 700, anchor="middle", tracking=-0.02)
    )


def any_icon(name, x, y, size, fill, background):
    if name == "linkedin":
        return linkedin_icon(x, y, size, fill, background)
    return icon(name, x, y, size, fill)


def image_data(name, theme):
    data = base64.b64encode((SRC / "img" / f"{name}-{theme}.jpg").read_bytes()).decode()
    return f"data:image/jpeg;base64,{data}"


def rise(content, delay, distance=""):
    variant = f" r{distance}" if distance else ""
    return f'<g class="r{variant}" style="animation-delay:{delay:.2f}s">{content}</g>'


def spring(content, delay):
    return f'<g class="s" style="animation-delay:{delay:.2f}s">{content}</g>'


def odometer(x, y, value, size, fill, delay, clip_id, weight=700, tracking=-0.04):
    """Digits roll up into place like a mechanical counter. Without animation the final value shows."""
    line = size * 1.2
    parts = [f'<clipPath id="{clip_id}"><rect x="{x - 4:.1f}" y="{y - size:.1f}" width="{text_width(value, size, weight, tracking=tracking) + 12:.1f}" height="{size * 1.25:.1f}"/></clipPath>']
    parts.append(f'<g clip-path="url(#{clip_id})">')
    cursor = x
    for index, char in enumerate(value):
        width = text_width(char, size, weight, tracking=tracking)
        if char.isdigit():
            target = 10 + int(char)
            column = "".join(text(cursor, y + row * line, str(row % 10), size, fill, weight, tracking=tracking) for row in range(target + 1))
            parts.append(
                f'<g class="odo" transform="translate(0 {-target * line:.1f})" style="animation-delay:{delay + index * 0.12:.2f}s">{column}</g>'
            )
        else:
            parts.append(text(cursor, y, char, size, fill, weight, tracking=tracking))
        cursor += width
    parts.append("</g>")
    return "".join(parts)


def document(width, height, body, theme, title, extra_css="", card=True, gutter=0, offset=0):
    palette = THEMES[theme]
    background = (
        f'<rect width="{width}" height="{height}" rx="{RADIUS}" fill="{palette["card"]}"/>' if card else ""
    )
    clip_open = f'<g clip-path="url(#card)">' if card else "<g>"
    css = (
        'text{font-family:S,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-kerning:none;white-space:pre}'
        '.m{font-family:M,ui-monospace,SFMono-Regular,monospace}'
        f".r{{animation:rise 1s {EASE} both}}"
        f".r2{{animation-name:rise2;animation-duration:1.2s}}"
        f".p{{animation:pop .9s {EASE} both;transform-box:fill-box;transform-origin:center}}"
        f".s{{animation:spring .8s {SPRING} both;transform-box:fill-box;transform-origin:center}}"
        ".float{animation:float 5s ease-in-out infinite alternate}"
        ".ping{transform-box:fill-box;transform-origin:center;animation:ping 2s ease-out infinite}"
        f".odo{{animation:roll 1.8s cubic-bezier(.16,1,.3,1) both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(14px)}}"
        "@keyframes rise2{from{opacity:0;transform:translateY(48px)}}"
        "@keyframes pop{from{opacity:0;transform:scale(.86)}}"
        "@keyframes spring{from{opacity:0;transform:scale(.6)}}"
        "@keyframes float{to{transform:translateY(-9px)}}"
        "@keyframes ping{from{opacity:.6;transform:scale(1)}to{opacity:0;transform:scale(2.8)}}"
        "@keyframes roll{from{transform:translateY(0)}}"
        "@keyframes cycle{0%,44%{opacity:0;transform:translateY(14px)}52%,94%{opacity:1;transform:none}100%{opacity:0;transform:none}}"
        + extra_css
        + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    fonts = "".join(
        f'@font-face{{font-family:{family};src:url(data:font/woff2;base64,{FONTS[name]}) format("woff2");font-weight:100 900}}'
        for name, family in (("sans", "S"), ("mono", "M"))
        if (name == "sans" and "<text" in body) or 'class="m"' in body
    )
    css = fonts + css
    outer = width + gutter
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{outer}" height="{height}" viewBox="0 0 {outer} {height}" '
        f'role="img" aria-label="{escape(title)}" fill="none">'
        f"<title>{escape(title)}</title><style>{css}</style>"
        f'<defs><clipPath id="card"><rect width="{width}" height="{height}" rx="{RADIUS}"/></clipPath>'
        f'<filter id="shadow" x="-30%" y="-30%" width="160%" height="160%">'
        f'<feDropShadow dx="0" dy="14" stdDeviation="16" flood-color="#000" flood-opacity="{palette["shadow"]}"/></filter></defs>'
        f'<g transform="translate({offset} 0)">{background}{clip_open}{body}</g></g></svg>'
    )


# Cards

def asset_data(file_name):
    mime = {"jpg": "image/jpeg", "webp": "image/webp", "png": "image/png"}[file_name.rsplit(".", 1)[1]]
    data = base64.b64encode((SRC / "img" / file_name).read_bytes()).decode()
    return f"data:{mime};base64,{data}"


def github_get(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-build"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"bearer {token}"
    request = urllib.request.Request(f"https://api.github.com/{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def installer_downloads(releases, suffixes):
    """Release downloads of installers only: updater metadata like latest.yml is fetched on every update check."""
    return sum(
        asset["download_count"]
        for release in releases
        for asset in release["assets"]
        if asset["name"].lower().endswith(tuple(suffixes))
    )


def fetch_counters():
    cache = SRC / "counters.json"
    cached = json.loads(cache.read_text()) if cache.exists() else {}
    suffixes = PROFILE["downloads"]["files"]
    counters = {}
    for key in ("nuvo", "flexolotl"):
        repo = PROFILE[key]["repo"]
        try:
            info = github_get(f"repos/{repo}")
            releases = github_get(f"repos/{repo}/releases?per_page=100")
            published = [release for release in releases if not release["draft"] and not release["prerelease"]]
            counters[key] = {
                "downloads": installer_downloads(releases, suffixes),
                "stars": info["stargazers_count"],
                "version": published[0]["tag_name"] if published else "",
            }
        except (OSError, KeyError, ValueError):
            # Offline or rate limited: keep the last known numbers
            if key not in cached:
                raise
            counters[key] = cached[key]
    cache.write_text(json.dumps(counters, indent=2) + "\n")
    return counters


def facts_for(key, counters):
    values = counters[key]
    return [fact.format(version=values["version"], stars=values["stars"]) for fact in PROFILE[key]["facts"]]


def counter(right, y, value, label, fill, muted, delay, clip_id):
    number = f"{value:,}"
    size = 40
    x = right - text_width(number, size, 800, tracking=-0.04)
    return (
        odometer(x, y, number, size, fill, delay, clip_id, weight=800)
        + text(right, y + 20, label, 13, muted, 600, anchor="end")
    )


def render_hero(theme):
    hero = PROFILE["hero"]
    height = 462
    ink = "#0b1530"

    sky = f'<image href="{asset_data("sky.jpg")}" x="-20" y="-11" width="880" height="495" preserveAspectRatio="xMidYMid slice"/>'
    word = text(WIDTH / 2, 320, hero["word"], 318, "#ffffff", 800, tracking=-0.06, anchor="middle", extra=' fill-opacity=".45"')
    plane = (
        f'<g class="glide"><image href="{asset_data("plane.webp")}" x="535" y="110" width="216" height="245" '
        f'transform="rotate(172 643 232.5)"/></g>'
    )

    pills = ""
    pill_x = WIDTH - 22
    for label in reversed(hero["pills"]):
        width = text_width(label, 11, 700) + 22
        pill_x -= width
        pills = (
            f'<rect x="{pill_x:.1f}" y="17" width="{width:.1f}" height="25" rx="12.5" fill="#ffffff" fill-opacity=".85"/>'
            + text(pill_x + 11, 33.5, label, 11, ink, 700)
            + pills
        )
        pill_x -= 6

    note = text(23, 401, hero["lead"], 12, ink, 800) + text(23, 418, hero["note"], 12, ink, 400)
    meta = "".join(
        text(WIDTH - 23, 418 + index * 17 - (len(hero["meta"]) - 1) * 17, line, 12, ink, 700, anchor="end")
        for index, line in enumerate(hero["meta"])
    )

    body = (
        f'<g class="drift">{sky}</g>'
        + rise(word, 0.1, 2)
        + rise(plane, 0.3, 2)
        + rise(text(22, 34, hero["name"], 15, ink, 800, tracking=-0.02) + pills, 0.05)
        + rise(note + meta, 0.5)
    )
    extra_css = (
        ".drift{animation:drift 26s ease-in-out infinite alternate}"
        "@keyframes drift{to{transform:translate(14px,4px)}}"
        ".glide{animation:glide 6s ease-in-out infinite alternate}"
        "@keyframes glide{from{transform:translate(0,0)}to{transform:translate(10px,-14px)}}"
    )
    return document(WIDTH, height, body, theme, hero["alt"], extra_css)


def render_nuvo(theme, counters):
    nuvo = PROFILE["nuvo"]
    palette = THEMES[theme]
    height = 400
    ground = 196
    ink = palette["text"]

    # Streaming lives in the cloud; Nuvo pulls the music down to your own machine
    sky = (
        f'<clipPath id="skyband"><rect width="{WIDTH}" height="{ground}"/></clipPath>'
        f'<g clip-path="url(#skyband)"><image href="{asset_data("sky.jpg")}" x="-20" y="-150" width="880" height="495" preserveAspectRatio="xMidYMid slice"/></g>'
    )
    cloud = (
        f'<g clip-path="url(#skyband)"><image href="{asset_data("cloud.webp")}" x="-20" y="-150" width="880" height="495"/></g>'
    )
    size, gap, row_x = 80, 10, 360
    covers = ""
    for index in range(5):
        x = row_x + index * (size + gap)
        covers += (
            f'<g class="fall" style="animation-delay:{index * 0.45:.2f}s">'
            f'<clipPath id="c{index}"><rect x="{x}" y="{ground + 26}" width="{size}" height="{size}" rx="10"/></clipPath>'
            f'<image href="{asset_data(f"cover-{index}.jpg")}" x="{x}" y="{ground + 26}" width="{size}" height="{size}" clip-path="url(#c{index})"/></g>'
        )
    floor = f'<rect y="{ground}" width="{WIDTH}" height="{height - ground}" fill="{palette["card"]}"/>'

    headline = "".join(
        text(28, ground + 66 + index * 36, line, 32, ink, 800, tracking=-0.035) for index, line in enumerate(nuvo["headline"])
    )
    lines = wrap(nuvo["text"], 13, 300)
    description = "".join(text(28, ground + 136 + index * 18, line, 13, palette["muted"], 400) for index, line in enumerate(lines))
    pill_x, pills = 360, ""
    for fact in facts_for("nuvo", counters):
        width = text_width(fact, 11, 700) + 20
        pills += (
            f'<rect x="{pill_x:.1f}" y="{height - 46}" width="{width:.1f}" height="24" rx="12" fill="{palette["tile"]}"/>'
            + text(pill_x + 10, height - 30, fact, 11, ink, 700)
        )
        pill_x += width + 6
    name = text(WIDTH - 28, height - 29, nuvo["title"], 16, ink, 800, anchor="end", tracking=-0.02)

    downloads = counter(WIDTH - 28, 62, counters["nuvo"]["downloads"], PROFILE["downloads"]["label"], "#ffffff", "#ffffff", 0.4, "nuvoDownloads")
    body = (
        sky + floor + covers + cloud
        + rise(headline, 0.1) + rise(description, 0.2) + rise(pills + name, 0.3) + rise(downloads, 0.25)
    )
    extra_css = (
        # Each cover drops out of the cloud, lands on the shelf, then leaves for the next round
        ".fall{animation:fall 9s cubic-bezier(.3,.7,.3,1) infinite}"
        "@keyframes fall{0%{opacity:0;transform:translateY(-190px)}6%{opacity:1}22%,86%{opacity:1;transform:none}96%,100%{opacity:0;transform:none}}"
    )
    alt = f'{nuvo["title"]}: {" ".join(nuvo["headline"])} {nuvo["text"]} {counters["nuvo"]["downloads"]:,} downloads. {" · ".join(facts_for("nuvo", counters))}'
    return document(WIDTH, height, body, theme, alt, extra_css)


def render_flexolotl(theme, counters):
    flex = PROFILE["flexolotl"]
    palette = THEMES[theme]
    height = 400
    ink = palette["text"]
    paper = "#eae6de" if theme == "light" else "#1f1e1c"

    # The window is the profile card: white while only you see it, black once it goes live
    win_x, win_y, win_w = 520, 40, 270
    win_h = round(win_w * 751 / 480, 1)
    window = (
        f'<clipPath id="win"><rect x="{win_x}" y="{win_y}" width="{win_w}" height="{win_h}" rx="14"/></clipPath>'
        f'<clipPath id="live"><rect class="wipe" x="{win_x}" y="{win_y}" width="{win_w}" height="{win_h}"/></clipPath>'
        f'<g filter="url(#shadow)"><rect x="{win_x}" y="{win_y}" width="{win_w}" height="{win_h}" rx="14" fill="#fff"/></g>'
        f'<g clip-path="url(#win)"><image href="{asset_data("flex-white.jpg")}" x="{win_x}" y="{win_y}" width="{win_w}" height="{win_h}"/>'
        f'<g clip-path="url(#live)"><image href="{asset_data("flex-black.jpg")}" x="{win_x}" y="{win_y}" width="{win_w}" height="{win_h}"/></g></g>'
    )

    title = (
        f'<image href="{asset_data("flex-icon.webp")}" x="28" y="40" width="34" height="34"/>'
        + text(70, 64, flex["title"], 18, ink, 800, tracking=-0.02)
    )
    states = (
        f'<g class="off">{text(28, 186, flex["states"][0], 32, ink, 800, tracking=-0.035)}</g>'
        f'<g class="on">{text(28, 186, flex["states"][1], 32, ink, 800, tracking=-0.035)}</g>'
    )
    lines = wrap(flex["text"], 13, 400)
    description = "".join(text(28, 222 + index * 19, line, 13, palette["muted"], 400) for index, line in enumerate(lines))
    pill_x, pills = 28, ""
    for fact in facts_for("flexolotl", counters):
        width = text_width(fact, 11, 700) + 20
        pills += (
            f'<rect x="{pill_x:.1f}" y="{height - 50}" width="{width:.1f}" height="24" rx="12" fill="{palette["tile"]}"/>'
            + text(pill_x + 10, height - 34, fact, 11, ink, 700)
        )
        pill_x += width + 6

    body = (
        f'<rect width="{WIDTH}" height="{height}" fill="{paper}"/>'
        + rise(window, 0.15, 2) + rise(title, 0.05) + rise(states, 0.1) + rise(description + pills, 0.25)
        + rise(counter(470, 68, counters["flexolotl"]["downloads"], PROFILE["downloads"]["label"], ink, palette["muted"], 0.4, "flexDownloads"), 0.2)
    )
    extra_css = (
        ".wipe{transform-box:fill-box;transform-origin:50% 0;animation:wipe 8s cubic-bezier(.65,0,.35,1) infinite}"
        "@keyframes wipe{0%,30%{transform:scaleY(0)}45%,85%{transform:scaleY(1)}100%{transform:scaleY(0)}}"
        # Without motion the card rests on the live state
        ".on{animation:on 8s ease infinite}.off{opacity:0;animation:off 8s ease infinite}"
        "@keyframes on{0%,34%{opacity:0}44%,84%{opacity:1}94%,100%{opacity:0}}"
        "@keyframes off{0%,34%{opacity:1}44%,84%{opacity:0}94%,100%{opacity:1}}"
    )
    alt = f'{flex["title"]}: {flex["states"][1]} {flex["text"]} {counters["flexolotl"]["downloads"]:,} downloads. {" · ".join(facts_for("flexolotl", counters))}'
    return document(WIDTH, height, body, theme, alt, extra_css)


def link_width(link):
    return 16 + 18 + 9 + text_width(link["label"], 15, 500) + 8 + 14 + 16 + 8


def render_link(link, index, theme):
    palette = THEMES[theme]
    width = link_width(link)
    pill_width = width - 8
    label_x = 4 + 16 + 18 + 9
    arrow_x = 4 + pill_width - 16 - 14
    body = (
        f'<rect x="4" y="2" width="{pill_width:.1f}" height="44" rx="22" fill="{palette["card"]}"/>'
        + any_icon(link["icon"], 20, 15, 18, palette["text"], palette["card"])
        + text(label_x, 29.5, link["label"], 15, palette["text"], 500)
        + icon("ms-north_east", arrow_x, 17, 14, palette["faint"])
    )
    return document(round(width), 48, spring(body, 0.5 + index * 0.08), theme, link["label"], card=False)


def render_now(theme):
    palette = THEMES[theme]
    now = PROFILE["now"]
    parts = [rise(text(40, 60, now["title"], 26, palette["text"], 700, tracking=-0.02), 0.05)]
    y = 88
    for index, item in enumerate(now["items"]):
        row = (
            f'<rect x="24" y="{y}" width="{WIDTH - 48}" height="48" rx="16" fill="{palette["tile"]}"/>'
            f'<circle cx="52" cy="{y + 24}" r="14" fill="{palette["card"]}"/>'
            + icon(item["icon"], 43, y + 15, 18, palette["text"])
            + text(80, y + 29.5, item["label"], 15.5, palette["text"], 500)
        )
        if item.get("live"):
            label_width = text_width(item["live"], 13, 700)
            row += (
                f'<circle cx="{WIDTH - 52 - label_width - 14}" cy="{y + 24}" r="4" fill="{palette["green"]}"/>'
                f'<circle class="ping" cx="{WIDTH - 52 - label_width - 14}" cy="{y + 24}" r="4" fill="{palette["green"]}"/>'
                + text(WIDTH - 52, y + 29, item["live"], 13, palette["green"], 700, anchor="end")
            )
        parts.append(rise(row, 0.12 + index * 0.07))
        y += 56
    return document(WIDTH, y + 18, "".join(parts), theme, now["title"])


def project_text(project, x, y, max_width, title_size, palette):
    parts = [rise(eyebrow(x, y, project["eyebrow"], palette["accent"]), 0.05)]
    title_lines = wrap(project["title"], title_size, max_width, 700)
    title_y = y + title_size + 10
    for index, line in enumerate(title_lines):
        parts.append(rise(text(x, title_y + index * title_size * 1.1, line, title_size, palette["text"], 700, tracking=-0.03), 0.1))
    title_bottom = title_y + (len(title_lines) - 1) * title_size * 1.1
    body_size = 16 if title_size > 28 else 15
    body, last_y = paragraph(x, title_bottom + 32, project["text"], body_size, max_width, body_size * 1.5, palette["muted"])
    parts.append(rise(body, 0.16))
    stack_lines = wrap(project["stack"], 12.5, max_width, 500)
    stack_y = last_y + 30
    for index, line in enumerate(stack_lines):
        parts.append(rise(text(x, stack_y + index * 18, line, 12.5, palette["faint"], 500), 0.22))
    return "".join(parts), stack_y + (len(stack_lines) - 1) * 18


def render_label(label, theme):
    palette = THEMES[theme]
    parts = [rise(text(2, 40, label["title"], 30, palette["text"], 800, tracking=-0.03), 0.0)]
    parts.append(rise(text(4, 68, label["note"], 14, palette["muted"]), 0.08))
    return document(WIDTH, 84, "".join(parts), theme, f'{label["title"]}. {label["note"]}', card=False)


def pills(x, y, facts, fill, ink):
    parts = ""
    for fact in facts:
        width = text_width(fact, 11.5, 700) + 22
        parts += f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="26" rx="13" fill="{fill}"/>' + text(x + 11, y + 17.5, fact, 11.5, ink, 700)
        x += width + 6
    return parts


def render_bot(bot, theme, index):
    palette = THEMES[theme]
    width, height = 206, 300
    screen_w = width - 24
    screen = (
        f'<clipPath id="screen"><rect x="12" y="12" width="{screen_w}" height="214" rx="16"/></clipPath>'
        f'<g clip-path="url(#screen)"><g class="scroll" style="animation-delay:{-index * 2.5:.1f}s">'
        f'<image href="{image_data(bot["screen"], theme)}" x="12" y="12" width="{screen_w}" height="{screen_w * 2.1:.0f}" preserveAspectRatio="xMidYMin slice"/></g></g>'
        f'<rect x="12.5" y="12.5" width="{screen_w - 1}" height="213" rx="15.5" stroke="{palette["line"]}"/>'
    )
    words = (
        text(14, 252, bot["title"], 14.5, palette["text"], 700, tracking=-0.015)
        + text(14, 272, bot["handle"], 12, palette["muted"], 500)
    )
    css = ".scroll{animation:scroll 12s ease-in-out infinite alternate}@keyframes scroll{0%,20%{transform:none}80%,100%{transform:translateY(-120px)}}"
    body = rise(screen, 0.05 + index * 0.07, 2) + rise(words, 0.12 + index * 0.07)
    return document(width, height, body, theme, f'{bot["title"]}: {bot["text"]}. {bot["handle"]}', css, gutter=6, offset=3)


def render_bivo(theme):
    bivo = PROFILE["bivo"]
    height = 340
    white = "#ffffff"
    shot_w, shot_h = 680, 605
    # The editor is always dark, so the card is too
    shot = (
        f'<clipPath id="editor"><rect x="344" y="30" width="{WIDTH - 344}" height="{height - 30}" rx="14"/></clipPath>'
        f'<g clip-path="url(#editor)"><g class="lines"><image href="{asset_data("bivo.jpg")}" x="344" y="30" width="{shot_w}" height="{shot_h}"/></g></g>'
        f'<rect x="344" y="{height - 90}" width="{WIDTH - 344}" height="90" fill="url(#fade)"/>'
        '<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#121216" stop-opacity="0"/><stop offset="1" stop-color="#121216"/></linearGradient>'
    )
    words = (
        text(28, 54, bivo["title"], 18, white, 800, tracking=-0.02)
        + text(28, 134, bivo["lines"], 58, white, 800, tracking=-0.04)
        + text(28, 162, "lines open in one file", 14, white, 500, extra=' fill-opacity=".7"')
        + text(28, 214, bivo["headline"], 22, white, 800, tracking=-0.025)
    )
    for index, line in enumerate(wrap(bivo["text"], 13, 290)):
        words += text(28, 240 + index * 18, line, 13, white, 400, extra=' fill-opacity=".72"')
    words += pills(28, height - 48, bivo["facts"], "#ffffff26", white)
    body = f'<rect width="{WIDTH}" height="{height}" fill="#121216"/>' + rise(shot, 0.15) + rise(words, 0.05)
    css = ".lines{animation:lines 14s ease-in-out infinite alternate}@keyframes lines{from{transform:translateY(0)}to{transform:translateY(-100px)}}"
    alt = f'{bivo["title"]}: {bivo["headline"]} {bivo["text"]}'
    return document(WIDTH, height, body, theme, alt, css)


def render_zvukpad(theme):
    palette = THEMES[theme]
    zv = PROFILE["zvukpad"]
    height = 380
    ink = palette["text"]
    shot_w = 560
    shot = (
        f'<clipPath id="zshot"><rect x="28" y="214" width="{shot_w}" height="350" rx="14"/></clipPath>'
        f'<g class="glide"><g filter="url(#shadow)"><rect x="28" y="214" width="{shot_w}" height="350" rx="14" fill="{palette["tile"]}"/></g>'
        f'<image href="{image_data("zvukpad", theme)}" x="28" y="214" width="{shot_w}" height="{shot_w * 388 / 620:.0f}" clip-path="url(#zshot)"/></g>'
    )
    words = text(28, 54, zv["title"], 18, ink, 800, tracking=-0.02)
    for index, line in enumerate(wrap(zv["headline"], 24, PAIR_WIDTH - 56, 800)):
        words += text(28, 92 + index * 28, line, 24, ink, 800, tracking=-0.03)
    words += pills(PAIR_WIDTH - 28 - sum(text_width(f, 11.5, 700) + 28 for f in zv["facts"]) + 6, 34, zv["facts"], palette["tile"], ink)
    lines = wrap(zv["text"], 13, PAIR_WIDTH - 56)
    words += "".join(text(28, 166 + index * 18, line, 13, palette["muted"]) for index, line in enumerate(lines))
    body = rise(words, 0.05) + rise(shot, 0.15, 2)
    css = ".glide{animation:glide 7s ease-in-out infinite alternate}@keyframes glide{to{transform:translateY(-8px)}}"
    return document(PAIR_WIDTH, height, body, theme, f'{zv["title"]}: {zv["headline"]} {zv["text"]}', css, gutter=8, offset=0)


def render_lanito(theme):
    palette = THEMES[theme]
    lan = PROFILE["lanito"]
    height = 380
    ink = palette["text"]
    words = text(28, 54, lan["title"], 18, ink, 800, tracking=-0.02)
    for index, line in enumerate(wrap(lan["headline"], 24, PAIR_WIDTH - 56, 800)):
        words += text(28, 92 + index * 28, line, 24, ink, 800, tracking=-0.03)
    words += pills(PAIR_WIDTH - 28 - sum(text_width(f, 11.5, 700) + 28 for f in lan["facts"]) + 6, 34, lan["facts"], palette["tile"], ink)
    lines = wrap(lan["text"], 13, PAIR_WIDTH - 56)
    words += "".join(text(28, 166 + index * 18, line, 13, palette["muted"]) for index, line in enumerate(lines))

    # A sent message waits with no signal, then both ticks land once a device nearby carries it
    bubble_w = text_width(lan["bubble"], 16, 600) + 74
    bx, by = PAIR_WIDTH - 28 - bubble_w, 268
    bubble = (
        f'<rect x="{bx:.1f}" y="{by}" width="{bubble_w:.1f}" height="44" rx="22" fill="{palette["accent"]}"/>'
        + text(bx + 18, by + 28, lan["bubble"], 16, palette["accentText"], 600)
        + f'<g class="tick1"><path d="M{bx + bubble_w - 44:.1f} {by + 23}l4 4 8-9" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>'
        + f'<g class="tick2"><path d="M{bx + bubble_w - 36:.1f} {by + 23}l4 4 8-9" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>'
        + text(PAIR_WIDTH - 30, by + 66, "No internet · delivered by a device nearby", 12, palette["faint"], 500, anchor="end")
    )
    body = rise(words, 0.05) + rise(bubble, 0.25)
    css = (
        ".tick1{animation:tick 6s ease infinite}.tick2{animation:tick 6s ease infinite;animation-delay:.35s}"
        "@keyframes tick{0%,35%{opacity:0}45%,92%{opacity:1}100%{opacity:0}}"
    )
    return document(PAIR_WIDTH, height, body, theme, f'{lan["title"]}: {lan["headline"]} {lan["text"]}', css, gutter=8, offset=8)


def demo_frames(demo):
    """Field states for the inkey demo: (typed so far, fixed words, flash index)."""
    frames = []
    fixed = []
    for word in demo:
        for count in range(1, len(word["typed"]) + 1):
            frames.append((" ".join(fixed), word["typed"][:count], False))
        fixed.append(word["fixed"])
        frames.append((" ".join(fixed), "", True))
    return frames


def render_inkey(theme):
    palette = THEMES[theme]
    project = PROFILE["inkey"]
    parts = []
    block, bottom = project_text(project, 40, 58, 360, 34, palette)
    parts.append(block)
    cta_y = bottom + 34
    cta = (
        text(40, cta_y, project["cta"], 15, palette["accent"], 600)
        + icon("ms-north_east", 40 + text_width(project["cta"], 15, 600) + 4, cta_y - 13, 15, palette["accent"])
    )
    parts.append(rise(cta, 0.3))

    panel_x = 448
    panel_y = 40
    panel_width = WIDTH - panel_x - 40
    height = max(round(cta_y + 46), 300)
    panel_height = height - panel_y * 2
    field_y = panel_y + 66
    field_x = panel_x + 24
    field_width = panel_width - 48

    frames = demo_frames(project["demo"])
    step = 0.16
    hold_fixed = 0.9
    durations = [hold_fixed if flash else step for _, _, flash in frames]
    durations[-1] = 2.6
    lead = 0.6
    total = lead + sum(durations) + 0.4

    css = []
    frame_svgs = []
    start = lead
    space_times = []
    for index, (fixed, typed, flash) in enumerate(frames):
        end = start + durations[index]
        content_x = field_x + 18
        spans = []
        if fixed:
            spans.append(f'<tspan fill="{palette["text"]}">{escape(fixed)}</tspan>')
        if typed:
            prefix = " " if fixed else ""
            spans.append(f'<tspan fill="{palette["amber"]}">{escape(prefix + typed)}</tspan>')
        visible = (fixed + (" " if fixed and typed else "") + typed)
        caret_x = content_x + text_width(visible, 20, 500, "mono") + 2
        caret = f'<rect class="caret" x="{caret_x:.1f}" y="{field_y + 15}" width="2" height="24" rx="1" fill="{palette["accent"]}"/>'
        last = index == len(frames) - 1
        frame_svgs.append(
            f'<g class="f{index}" opacity="{1 if last else 0}">'
            f'<text x="{content_x}" y="{field_y + 34}" font-size="20" font-weight="500" class="m">{"".join(spans)}</text>{caret}</g>'
        )
        on = start / total * 100
        off = end / total * 100
        if last:
            css.append(f"@keyframes f{index}{{0%{{opacity:0}}{on:.2f}%{{opacity:1}}{(total - 0.3) / total * 100:.2f}%{{opacity:0}}}}")
        else:
            css.append(f"@keyframes f{index}{{0%{{opacity:0}}{on:.2f}%{{opacity:1}}{off:.2f}%{{opacity:0}}}}")
        css.append(f".f{index}{{animation:f{index} {total:.2f}s step-end infinite}}")
        if flash:
            space_times.append(start)
        start = end

    key_frames = ["0%{transform:none}"]
    fill_frames = ["0%{fill:var(--k)}"]
    for moment in space_times:
        on = moment / total * 100
        key_frames.append(f"{on - 0.4:.2f}%{{transform:none}}{on:.2f}%{{transform:translateY(3px)}}{on + 4:.2f}%{{transform:none}}")
        fill_frames.append(f"{on - 0.4:.2f}%{{fill:var(--k)}}{on:.2f}%{{fill:{palette['accent']}}}{on + 4:.2f}%{{fill:var(--k)}}")
    css.append(f"@keyframes key{{{''.join(key_frames)}}}")
    css.append(f".key{{--k:{palette['card']};animation:key {total:.2f}s linear infinite}}.key rect{{fill:var(--k);animation:inherit;animation-name:keyfill}}")
    css.append(f"@keyframes keyfill{{{''.join(fill_frames)}}}")
    css.append("@keyframes blink{50%{opacity:0}}.caret{animation:blink 1s step-end infinite}")
    css.append(f"@media (prefers-reduced-motion:reduce){{[class^=f]{{opacity:0}}.f{len(frames) - 1}{{opacity:1}}}}")

    key_width = 150
    key_x = panel_x + (panel_width - key_width) / 2
    key_y = field_y + 54 + 36
    panel = (
        f'<rect x="{panel_x}" y="{panel_y}" width="{panel_width}" height="{panel_height}" rx="22" fill="{palette["tile"]}"/>'
        + text(panel_x + 24, panel_y + 36, "Demo", 12.5, palette["faint"], 700)
        + text(panel_x + panel_width - 24, panel_y + 36, "EN layout → RU word", 12.5, palette["faint"], 500, anchor="end")
        + f'<rect x="{field_x}" y="{field_y}" width="{field_width}" height="54" rx="14" fill="{palette["card"]}" stroke="{palette["line"]}"/>'
        + "".join(frame_svgs)
        + f'<g class="key"><rect x="{key_x:.1f}" y="{key_y}" width="{key_width}" height="40" rx="10" stroke="{palette["line"]}"/>'
        + text(key_x + key_width / 2, key_y + 25, "space", 13, palette["muted"], 600, anchor="middle")
        + "</g>"
        + text(panel_x + panel_width / 2, key_y + 68, "The word is checked when you press space", 13, palette["faint"], 400, anchor="middle")
    )
    parts.append(rise(panel, 0.2))
    title = f'{project["title"]}. {project["text"]} Demo: typing ghbdtn gives привет.'
    return document(WIDTH, height, "".join(parts), theme, title, "".join(css))


def render_stack(theme):
    palette = THEMES[theme]
    stack = PROFILE["stack"]
    parts = [rise(text(40, 60, stack["title"], 26, palette["text"], 700, tracking=-0.02), 0.05)]
    y = 92
    chip_start = 176
    delay = 0.1
    for group in stack["groups"]:
        parts.append(rise(text(40, y + 22, group["title"], 13, palette["muted"], 700), delay))
        x = chip_start
        for icon_name, label in group["items"]:
            width = 12 + 16 + 8 + text_width(label, 14, 500) + 14
            if x + width > WIDTH - 40:
                x = chip_start
                y += 44
            chip = (
                f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="34" rx="10" fill="{palette["tile"]}"/>'
                + icon(icon_name, x + 12, y + 9, 16, palette["text"])
                + text(x + 36, y + 22, label, 14, palette["text"], 500)
            )
            parts.append(spring(chip, delay))
            delay += 0.03
            x += width + 8
        y += 46
    return document(WIDTH, y + 22, "".join(parts), theme, "Stack: " + ", ".join(
        label for group in stack["groups"] for _, label in group["items"]
    ))


# Activity

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def fetch_activity():
    cache = SRC / "activity.json"
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return json.loads(cache.read_text())
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": PROFILE["login"]}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-build"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    calendar = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [
        {"date": day["date"], "count": day["contributionCount"], "level": LEVELS[day["contributionLevel"]]}
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]
    activity = {"total": calendar["totalContributions"], "days": days}
    cache.write_text(json.dumps(activity, separators=(",", ":")) + "\n")
    return activity


def streaks(days, today):
    """Current streak counts back from today, or from yesterday if today has no contributions yet."""
    counts = {dt.date.fromisoformat(day["date"]): day["count"] for day in days}
    longest = 0
    run = 0
    for date in sorted(counts):
        run = run + 1 if counts[date] > 0 else 0
        longest = max(longest, run)
    cursor = today if counts.get(today, 0) > 0 else today - dt.timedelta(days=1)
    current = 0
    while counts.get(cursor, 0) > 0:
        current += 1
        cursor -= dt.timedelta(days=1)
    return current, longest


def render_activity(theme, activity):
    palette = THEMES[theme]
    copy = PROFILE["activity"]
    days = activity["days"]
    today = dt.date.fromisoformat(days[-1]["date"])
    current, longest = streaks(days, today)

    parts = [
        rise(text(40, 60, copy["title"], 26, palette["text"], 700, tracking=-0.02), 0.05),
    ]
    parts.append(odometer(40, 138, f'{activity["total"]:,}', 60, palette["text"], 0.3, "total"))
    parts.append(rise(text(40, 166, copy["contributions"], 15, palette["muted"]), 0.14))

    active_days = sum(1 for day in days if day["count"] > 0)
    # A streak of 0 or 1 says nothing, show how many days had contributions instead
    first_tile = (copy["current"], current) if current >= 2 else (copy["active"], active_days)
    for index, (label, value) in enumerate([first_tile, (copy["longest"], longest)]):
        x = 40 + index * 172
        unit = copy["days"] if value != 1 else copy["days"].rstrip("s")
        number_width = text_width(str(value), 30, 700, tracking=-0.03)
        tile = (
            f'<rect x="{x}" y="196" width="160" height="84" rx="18" fill="{palette["tile"]}"/>'
            + odometer(x + 18, 236, str(value), 30, palette["text"], 0.6 + index * 0.2, f"tile{index}", tracking=-0.03)
            + text(x + 18 + number_width + 6, 236, unit, 14, palette["muted"], 500)
            + text(x + 18, 262, label, 13, palette["muted"])
        )
        parts.append(rise(tile, 0.2 + index * 0.06))

    weeks = copy["weeks"]
    cell = 14
    gap = 4
    grid_width = weeks * (cell + gap) - gap
    grid_x = WIDTH - 40 - grid_width
    grid_y = 112
    # Align to whole weeks ending on the last day, Sunday first like GitHub
    last_date = today
    end_of_week = last_date + dt.timedelta(days=(5 - last_date.weekday()) % 7)
    start_date = end_of_week - dt.timedelta(days=weeks * 7 - 1)
    by_date = {day["date"]: day for day in days}
    cells = []
    month_labels = []
    previous_month = None
    for week in range(weeks):
        week_start = start_date + dt.timedelta(days=week * 7)
        if week_start.month != previous_month and week < weeks - 1:
            label_date = week_start if week_start.day <= 7 or week == 0 else None
            if label_date:
                month_labels.append(text(grid_x + week * (cell + gap), grid_y - 12, label_date.strftime("%b"), 11.5, palette["faint"], 500))
            previous_month = week_start.month
        for weekday in range(7):
            date = week_start + dt.timedelta(days=weekday)
            x = grid_x + week * (cell + gap)
            y = grid_y + weekday * (cell + gap)
            if date > last_date:
                cells.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" stroke="{palette["line"]}" stroke-dasharray="2 2"/>')
                continue
            day = by_date.get(date.isoformat(), {"count": 0, "level": 0})
            fill = palette["heat"][day["level"]]
            delay = 0.2 + (week + weekday) * 0.018
            # A slow diagonal wave passes over the grid after it has popped in
            wave = 2 + (week + weekday) * 0.06
            cells.append(
                f'<rect class="cell" style="animation-delay:{delay:.2f}s,{wave:.2f}s" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" fill="{fill}">'
                f'<title>{date.isoformat()}: {day["count"]}</title></rect>'
            )
            if date == last_date:
                cells.append(
                    f'<rect class="ping" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" stroke="{palette["accent"]}" stroke-width="1.5"/>'
                )
    parts.extend(month_labels)
    parts.extend(cells)

    legend_y = grid_y + 7 * (cell + gap) + 18
    legend_x = grid_x + grid_width - 5 * (cell + gap) + gap - 40
    legend = text(legend_x - 10, legend_y + 11, "Less", 11.5, palette["faint"], 500, anchor="end")
    for level in range(5):
        legend += f'<rect x="{legend_x + level * (cell + gap)}" y="{legend_y}" width="{cell}" height="{cell}" rx="4" fill="{palette["heat"][level]}"/>'
    legend += text(legend_x + 5 * (cell + gap) + 6, legend_y + 11, "More", 11.5, palette["faint"], 500)
    parts.append(rise(legend, 0.5))
    parts.append(text(WIDTH - 40, 58, copy["updated"], 12.5, palette["faint"], 500, anchor="end"))

    height = max(legend_y + cell + 40, 316)
    title = f'{activity["total"]} {copy["contributions"]}, {first_tile[0].lower()} {first_tile[1]}, longest streak {longest}'
    extra_css = (
        f".cell{{transform-box:fill-box;transform-origin:center;animation:spring .7s {SPRING} both,glint 7s ease-in-out infinite}}"
        "@keyframes glint{0%,10%,100%{opacity:1}5%{opacity:.35}}"
    )
    return document(WIDTH, height, "".join(parts), theme, title, extra_css)


def render_working(theme):
    palette = THEMES[theme]
    copy = PROFILE["working"]
    parts = [rise(text(40, 66, copy["title"], 34, palette["text"], 700, tracking=-0.03), 0.05)]
    body, last_y = paragraph(40, 102, copy["text"], 17, WIDTH - 80, 26, palette["muted"])
    parts.append(rise(body, 0.1))

    tile_y = last_y + 30
    tile_gap = 12
    tile_width = (WIDTH - 80 - tile_gap * 2) / 3
    tile_height = 128
    steps = len(copy["steps"])
    period = 2.6 * steps + 1.2
    segment_css = []
    for index, step in enumerate(copy["steps"]):
        x = 40 + index * (tile_width + tile_gap)
        lines, _ = paragraph(x + 20, tile_y + 82, step, 15, tile_width - 40, 21, palette["text"], 500)
        # Progress segments fill one after another, like stories, to show the order of the steps
        start = index * 2.6 / period * 100
        end = (index + 1) * 2.6 / period * 100
        segment_css.append(
            f"@keyframes seg{index}{{0%,{start:.1f}%{{transform:scaleX(0)}}{end:.1f}%,94%{{transform:scaleX(1)}}100%{{transform:scaleX(0)}}}}"
            f".seg{index}{{transform-box:fill-box;transform-origin:left center;animation:seg{index} {period:.1f}s linear infinite}}"
        )
        segment_width = tile_width - 40
        tile = (
            f'<rect x="{x:.1f}" y="{tile_y:.1f}" width="{tile_width:.1f}" height="{tile_height}" rx="18" fill="{palette["tile"]}"/>'
            f'<rect x="{x + 20:.1f}" y="{tile_y + 20:.1f}" width="{segment_width:.1f}" height="3" rx="1.5" fill="{palette["line"]}"/>'
            f'<rect class="seg{index}" x="{x + 20:.1f}" y="{tile_y + 20:.1f}" width="{segment_width:.1f}" height="3" rx="1.5" fill="{palette["accent"]}"/>'
            + text(x + 20, tile_y + 52, f"0{index + 1}", 13, palette["accent"], 700)
            + lines
        )
        parts.append(rise(tile, 0.16 + index * 0.08))

    button_y = tile_y + tile_height + 24
    button_width = 16 + 18 + 10 + text_width(copy["button"], 15, 600) + 22
    button = (
        f'<rect x="40" y="{button_y:.1f}" width="{button_width:.1f}" height="46" rx="23" fill="{palette["accent"]}"/>'
        + icon("ms-mail", 56, button_y + 14, 18, palette["accentText"])
        + text(84, button_y + 28.5, copy["button"], 15, palette["accentText"], 600)
    )
    parts.append(rise(button, 0.42))
    signature, signature_css = render_signature(WIDTH - 48, button_y + 44, 64, palette["text"])
    parts.append(signature)
    height = round(button_y + 46 + 40)
    title = f'{copy["title"]}. {copy["text"]} ' + " ".join(f"{index + 1}. {step}." for index, step in enumerate(copy["steps"]))
    return document(WIDTH, height, "".join(parts), theme, title, "".join(segment_css) + signature_css)


def render_signature(right, bottom, height, color):
    """Handwritten "Denys" drawn stroke by stroke, then held, then redrawn, like a pen signing."""
    left_x, top_y, right_x, bottom_y = SIGNATURE["box"]
    scale = height / (bottom_y - top_y)
    x = right - (right_x - left_x) * scale
    y = bottom - height
    total = sum(stroke["length"] for stroke in SIGNATURE["strokes"])
    draw = 2.6
    period = 11.0
    paths = []
    css = []
    elapsed = 0.6
    for index, stroke in enumerate(SIGNATURE["strokes"]):
        duration = draw * stroke["length"] / total
        start = elapsed / period * 100
        end = (elapsed + duration) / period * 100
        css.append(f"@keyframes pen{index}{{0%,{start:.2f}%{{stroke-dashoffset:1}}{end:.2f}%,100%{{stroke-dashoffset:0}}}}")
        css.append(f".pen{index}{{animation:pen{index} {period}s linear infinite}}")
        paths.append(
            f'<path class="pen{index}" d="{stroke["d"]}" pathLength="1" stroke-dasharray="1 1" stroke-dashoffset="0" '
            f'stroke="{color}" stroke-width="{2.2 / scale:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        elapsed += duration
    css.append(f".signature{{animation:signature {period}s linear infinite}}")
    css.append("@keyframes signature{0%,90%{opacity:1}97%,100%{opacity:0}}")
    group = (
        f'<g class="signature"><g transform="translate({x - left_x * scale:.1f} {y - top_y * scale:.1f}) scale({scale:.4f})">'
        + "".join(paths)
        + "</g></g>"
    )
    return group, "".join(css)


# README

def versioned(path):
    # GitHub serves README images through a cache keyed by URL, so a changed card needs a new URL
    digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()[:10]
    return f"{path}?v={digest}"


def picture(name, alt, width="100%"):
    return (
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{versioned(f"assets/{name}-dark.svg")}">'
        f'<img src="{versioned(f"assets/{name}-light.svg")}" width="{width}" alt="{escape(alt, {chr(34): "&quot;"})}"></picture>'
    )


def linked(url, content):
    return f'<a href="{url}">{content}</a>'


def render_readme():
    hero = PROFILE["hero"]
    total_links = sum(link_width(link) for link in PROFILE["links"])
    scale = min(1.0, WIDTH / total_links)
    links = "".join(
        linked(link["url"], picture(f"link-{index}", link["label"], f"{link_width(link) * scale / WIDTH * 100:.2f}%"))
        for index, link in enumerate(PROFILE["links"])
    )
    nuvo = PROFILE["nuvo"]
    flex = PROFILE["flexolotl"]
    inkey = PROFILE["inkey"]
    bivo = PROFILE["bivo"]
    zvukpad = PROFILE["zvukpad"]
    lanito = PROFILE["lanito"]
    label = PROFILE["bots_label"]
    bots = PROFILE["bots"]
    bot_rows = ["".join(linked(bot["url"], picture(f'bot-{bot["id"]}', f'{bot["title"]}: {bot["text"]}', "24.9%")) for bot in bots)]
    working = PROFILE["working"]

    blocks = [
        '<div align="center">',
        picture("hero", hero["alt"]),
        links,
        picture("now", PROFILE["now"]["title"] + ": " + "; ".join(item["label"] for item in PROFILE["now"]["items"])),
        linked(nuvo["url"], picture("project-nuvo", f'{nuvo["title"]}: {" ".join(nuvo["headline"])} {nuvo["text"]}')),
        linked(flex["url"], picture("project-flexolotl", f'{flex["title"]}: {flex["text"]}')),
        linked(inkey["url"], picture("project-inkey", f'{inkey["title"]}: {inkey["text"]}')),
        picture("project-bivo", f'{bivo["title"]}: {bivo["headline"]} {bivo["text"]}'),
        picture("project-zvukpad", f'{zvukpad["title"]}: {zvukpad["headline"]} {zvukpad["text"]}', "49.9%")
        + picture("project-lanito", f'{lanito["title"]}: {lanito["headline"]} {lanito["text"]}', "49.9%"),
        picture("bots-label", f'{label["title"]}. {label["note"]}'),
        *bot_rows,
        picture("stack", "Stack: " + ", ".join(label for group in PROFILE["stack"]["groups"] for _, label in group["items"])),
        picture("activity", "GitHub activity: contributions in the last year and streaks"),
        linked(working["url"], picture("working", f'{working["title"]}. {working["text"]} Email {working["button"]}')),
        '<sub>The cards are SVG, generated by <a href="scripts/build.py">scripts/build.py</a> from <a href="profile.json">profile.json</a>. Activity refreshes every hour.<br>'
        + PROFILE["credits"] + "</sub>",
        "</div>",
    ]
    return "\n\n".join(blocks) + "\n"


def main():
    activity = fetch_activity()
    counters = fetch_counters()
    for theme in THEMES:
        cards = {
            "hero": render_hero(theme),
            "now": render_now(theme),
            "project-nuvo": render_nuvo(theme, counters),
            "project-flexolotl": render_flexolotl(theme, counters),
            "project-inkey": render_inkey(theme),
            "project-bivo": render_bivo(theme),
            "project-zvukpad": render_zvukpad(theme),
            "project-lanito": render_lanito(theme),
            "bots-label": render_label(PROFILE["bots_label"], theme),
            "stack": render_stack(theme),
            "activity": render_activity(theme, activity),
            "working": render_working(theme),
        }
        for index, link in enumerate(PROFILE["links"]):
            cards[f"link-{index}"] = render_link(link, index, theme)
        for index, bot in enumerate(PROFILE["bots"]):
            cards[f'bot-{bot["id"]}'] = render_bot(bot, theme, index)
        for name, svg in cards.items():
            (OUT / f"{name}-{theme}.svg").write_text(svg)
    (ROOT / "README.md").write_text(render_readme())


if __name__ == "__main__":
    main()
