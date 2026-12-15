#!/usr/bin/env python3
"""v5 · 兜导拉片工坊 / 电影剪辑台. Offline 1920×1080 study plates.

The lower 108px belong to subtitles. Video, waveform and motion slots are
measured in CSS pixels and repainted by render_study_video at 30 fps.
"""
from __future__ import annotations

import base64
import html
import mimetypes
import os
import re
from pathlib import Path

W, H = 1920, 1080
DEFAULT_BRAND_TEXT = "兜导AIGC"
DEFAULT_BRAND_LOGO = str(Path(__file__).resolve().parents[4] / "ops-workspace/brand/capybara-director.png")


def _file_data_uri(path: str | None) -> str:
    if not path or not os.path.exists(path):
        return ""
    mime, _ = mimetypes.guess_type(path)
    mime = mime or "image/png"
    raw = Path(path).read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _esc(text: str) -> str:
    return html.escape(text or "")


def format_prompt_html(raw: str) -> str:
    """Turn raw storyboard prompt text into rich cinema-highlighted HTML."""
    lines_out: list[str] = []
    for line in (raw or "").split("\n"):
        if not line.strip():
            lines_out.append('<div class="p-spacer"></div>')
            continue
        s = _esc(line)
        if s.startswith("### "):
            lines_out.append(f'<div class="p-subhead">{s[4:]}</div>')
            continue

        # Highlight {{Node xxx}} chips
        s = re.sub(
            r"\{\{Node\s+([^}]+)\}\}",
            r'<span class="node-chip"><span class="node-dot"></span>\1</span>',
            s,
        )
        # Highlight 【...】 with an amber paper marker
        s = re.sub(
            r"【([^】]+)】",
            r'<mark class="hl-gold">\1</mark>',
            s,
        )
        # Highlight 「...」 with subtle warm tint
        s = re.sub(
            r"「([^」]+)」",
            r'<span class="hl-quote">「\1」</span>',
            s,
        )
        # Highlight hard-rule audio phrases
        for kw in ("不要背景音乐", "不要字幕", "不使用配乐", "严禁背景音乐", "禁止硬切"):
            s = s.replace(kw, f'<mark class="hl-rose">{kw}</mark>')

        # Highlight shot prefix: 镜头01｜00:00.0—00:03.0｜...
        m = re.match(r"^(镜头\d+\s*[｜|]\s*[0-9:.–—\-]+s?)\s*[｜|]\s*(.*)$", s)
        if m:
            lines_out.append(
                f'<div class="shot-line"><span class="shot-tc">{m.group(1)}</span>'
                f'<span class="shot-desc">{m.group(2)}</span></div>'
            )
            continue

        # Highlight numbered lock items: 1. ...
        m_num = re.match(r"^(\d+\.)\s*(.*)$", s)
        if m_num:
            lines_out.append(
                f'<div class="num-line"><span class="num-idx">{m_num.group(1)}</span>'
                f'<span class="num-body">{m_num.group(2)}</span></div>'
            )
            continue

        lines_out.append(f'<div class="p-line">{s}</div>')
    return "\n".join(lines_out)


# All decoration is local. The SVG tiles do not participate in layout or slot measurement.
def _svg_tile(width: int, height: int, drawing: str) -> str:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">{drawing}</svg>'
    return "url(data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii") + ")"


FILM_GRAIN_SVG = _svg_tile(180, 180, """
    <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".82"
        numOctaves="3" stitchTiles="stitch"/></filter>
    <rect width="100%" height="100%" filter="url(#grain)"/>
""")
PERFS = _svg_tile(16, 32, '<rect x="2" y="3" width="12" height="18" rx="3" fill="#FFE1A1"/>')
BLUEPRINT = _svg_tile(424, 260, """
    <g stroke="#FFE1A1" stroke-width="1.5" fill="none">
      <path d="M0 120h72m10 0c65 0 32-72 94-72h42m0 0c60 0 15 90 92 90h36m10 0c36 0 22-18 68-18
        M82 120c60 0 30 86 110 86h46m10 0c73 0 18-68 98-68"/>
      <rect x="176" y="28" width="42" height="40" rx="4"/>
      <rect x="192" y="187" width="46" height="38" rx="4"/>
      <circle cx="77" cy="120" r="5"/><circle cx="243" cy="206" r="5"/><circle cx="351" cy="138" r="5"/>
      <path d="M182 56l10-13 9 7 5-7 7 13zM205 200l19 7-19 7z"/>
    </g>
""")

# A printed projector seal recurs on the director's notes, contact sheet and rule cards.
PROJECTOR = """<svg class="projector" viewBox="0 0 52 52" aria-hidden="true" fill="none"
    stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
  <circle cx="26" cy="26" r="24"/><circle cx="26" cy="26" r="21" stroke-dasharray="1 3" opacity=".6"/>
  <circle cx="18" cy="18" r="6.2"/><circle cx="31.5" cy="17" r="5"/>
  <path d="M18 17.8v.4M31.5 16.8v.4M33 27l7-3v10l-7-3M23 35l-5 6m7-6 5 6"/>
  <rect x="13" y="24.5" width="19" height="10" rx="2"/><path d="M17 29.5h5"/>
</svg>"""

BASE_CSS = f"""
:root {{
  --grain: {FILM_GRAIN_SVG};
  --perfs: {PERFS};
  --blueprint: {BLUEPRINT};
  --safe: 108px;
  --w: {W}px; --h: {H}px;
}}
""" + """
* { box-sizing: border-box; margin: 0; padding: 0; min-width: 0; }
:root {
  --night: #060D1C; --velvet: #0B1730; --paper: #FAF3E3;
  --gold: #F2BA54; --light: #FFE1A1; --red: #D84339;
  --cobalt: #2A63D4; --blue: #6EA4FF;
  --secondary: #C9D4E5; --dim: #96A7C0;
  --edge: rgba(184,205,239,.19); --brass: rgba(242,186,84,.52);
  --foil: linear-gradient(109deg,#E5A84A,#FFE1A1 34%,#F2BA54 78%,#FADB90);
  --deck: linear-gradient(145deg,rgba(24,44,76,.95),rgba(10,24,47,.96) 85%);
  --lift: inset 0 1px 0 rgba(250,243,227,.11), 0 12px 30px -12px #010617;
  --focus: inset 0 1px 0 #FFE1A18A, 0 12px 30px -12px #010512, 0 0 23px #F2BA5410;
  --serif: "Songti SC", STSong, Georgia, serif;
  --sans: "PingFang SC", -apple-system, BlinkMacSystemFont, sans-serif;
  --mono: "SF Mono", SFNSMono, Menlo, monospace;
}
html, body {
  width: var(--w); height: var(--h); overflow: hidden; background: var(--night);
  color: var(--paper); font: 500 26px/1.42 var(--sans);
  -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility;
  overflow-wrap: anywhere;
}
.stage {
  position: relative; width: 100%; height: 100%; isolation: isolate;
  background: radial-gradient(ellipse 880px 610px at 3% 28%,#F2BA541A,transparent 83%),
              radial-gradient(ellipse 980px 800px at 82% 25%,#2A63D41A,transparent),
              linear-gradient(115deg,var(--night),var(--velvet) 56%,var(--night));
}
.ambient-bg {
  position: absolute; inset: 0; background: center / cover no-repeat;
  filter: blur(78px) saturate(.75); opacity: .075;
}
.stage::before, .stage::after, .film-grain, .blueprint {
  content: ""; position: absolute; pointer-events: none;
}
.stage::before, .stage::after {
  width: 16px; top: 105px; bottom: calc(var(--safe) + 14px);
  background: var(--perfs) repeat-y; opacity: .06;
}
.stage::before { left: 12px; }
.stage::after { right: 12px; }
.film-grain { inset: 0; background: var(--grain); opacity: .045; }
.blueprint {
  top: 0; right: 0; width: 66%; height: 74%; background: var(--blueprint);
  opacity: .05; transform: skewY(-9deg);
}
.main { position: absolute; inset: 108px 52px calc(var(--safe) + 16px); }
.subtitle-wrap {
  position: absolute; inset: auto 0 0; height: var(--safe); font-size: 40px;
  display: grid; place-items: center; text-align: center; text-shadow: 0 2px 5px black;
  background: linear-gradient(transparent,rgba(2,6,15,.7));
}

/* The top strip is also rendered alone into a 92px crop for cinema_watch. */
.topbar, .cw-overlay, .ki-top, .slate, .brand-plate, .topbar-right {
  display: flex; align-items: center;
}
.topbar, .cw-overlay {
  position: relative; height: 86px; padding: 4px 52px 0; gap: 28px;
  background: linear-gradient(105deg,#101F38,#09162B 50%,#060D1C);
  border-bottom: 1px solid #FFE1A133; box-shadow: 0 8px 24px #02071542;
}
.topbar-progress { position: absolute; left: 0; top: 0; height: 3px; background: var(--foil); }
.slate { gap: 16px; flex: none; font: 600 18px/1 var(--mono); letter-spacing: 1px; color: var(--light); }
.scene {
  padding: 10px 21px; color: #121C2C; background: var(--foil);
  clip-path: polygon(0 0,100% 0,100% 100%,0 100%,0 74%,4% 62%,4% 38%,0 26%);
}
.slate .ep { border-right: 1px solid #FFE1A145; padding: 4px 22px 4px 0; }
.chapter-title { font-size: 29px; font-weight: 600; line-height: 1.25; letter-spacing: .6px; }
.topbar-right { margin-left: auto; gap: 28px; flex: none; }
.timecode { color: var(--secondary); font: 500 18px/1 var(--mono); letter-spacing: .04em; }
.timecode b { color: var(--gold); font-weight: 500; }
.brand-plate {
  position: relative; flex: none; height: 54px; padding: 0 18px 0 6px; gap: 12px;
  border: 1px solid transparent; border-radius: 28px 7px 7px 28px;
  background: linear-gradient(118deg,#172947,#0A152A 76%) padding-box,
              linear-gradient(117deg,#F2BA54,#FFF2CD 21%,#73624A 61%,#FADCA2) border-box;
  box-shadow: inset 0 2px 0 #FFFFFF16,0 5px 14px #02071280;
  font: 700 22px/1 var(--sans); letter-spacing: 1px;
}
.brand-plate::before {
  content: ""; position: absolute; inset: 1px; border-radius: inherit;
  background: repeating-linear-gradient(#FFFFFF06 0 1px,transparent 1px 3px);
}
.brand-plate img {
  width: 42px; height: 42px; border-radius: 50%; border: 1px solid var(--light);
}
.slashes {
  width: 6px; height: 19px; transform: skewX(-29deg); margin: 0 3px 0 13px;
  background: var(--paper); box-shadow: -10px 0 var(--red),10px 0 var(--red);
}
.cw-overlay { height: 92px; gap: 20px; }
.cw-left { flex: none; display: grid; justify-items: start; gap: 6px; }
.cw-left .slate { font-size: 15px; }
.cw-left .scene { padding: 4px 14px; }
.cw-left .ep { border: none; padding: 0; }
.cw-label { font-size: 20px; color: var(--light); line-height: 1.2; }
.cw-q { flex: 1; font-size: 23px; line-height: 1.36; border-left: 1px solid var(--brass); padding-left: 24px; }
.cw-questions { display: flex; gap: 24px; align-items: center; }
.cw-questions strong { flex: none; color: var(--light); }
.cw-questions p::first-letter { color: var(--gold); }

/* A video paste covers the entire measured box. Keep bezels and ticks outside. */
.monitor-card, .cmp-mon-img {
  position: relative; background: #040A16; box-shadow: 0 0 0 1px #FFE1A14A, var(--lift);
}
.monitor-card::after, .cmp-mon-img::after {
  content: ""; position: absolute; left: 40%; width: 20%; height: 5px; top: -6px;
  background: repeating-linear-gradient(90deg,var(--light) 0 1px,transparent 1px 10px);
  opacity: .54;
}
.monitor-card img, .cmp-mon-img img { display: block; width: 100%; height: 100%; object-fit: cover; }
.au-monitor img { object-fit: contain; }
.reticle { position: absolute; width: 19px; height: 19px; border: 0 solid #FFF3D4A6; }
.tl { top: 10px; left: 10px; border-width: 2px 0 0 2px; }
.tr { top: 10px; right: 10px; border-width: 2px 2px 0 0; }
.bl { bottom: 10px; left: 10px; border-width: 0 0 2px 2px; }
.br { bottom: 10px; right: 10px; border-width: 0 2px 2px 0; }
.shot-badge, .on-air-pill {
  position: absolute; left: 18px; top: 16px; padding: 5px 15px; font-size: 17px;
  background: #071228DC; color: var(--light); border: 1px solid var(--brass); border-radius: 5px;
}
.shot-badge-dot, .on-air-dot, .node-dot {
  display: inline-block; width: .38em; height: .38em; margin: 0 .45em .12em 0;
  background: currentColor; border-radius: 50%;
}
.on-air-dot { color: var(--red); }
.sp-grid, .ab-grid, .cmp-grid, .au-grid { display: grid; height: 100%; grid-template-rows: minmax(0,1fr); gap: 28px; }
.sp-left, .ab-left, .au-left, .cmp-left { display: grid; min-height: 0; gap: 18px; }
.director-note, .ab-detail, .cmp-right, .wave-panel, .asset-card, .cmp-mon-wrap {
  position: relative; border-radius: 10px; border: 1px solid var(--edge);
  background: var(--deck); box-shadow: var(--lift);
}
.director-note, .ab-detail, .cmp-right {
  padding: 23px 28px; background: radial-gradient(ellipse at top left,#F2BA5415,transparent 64%),var(--deck);
}
.stamp { display: flex; align-items: center; gap: 13px; color: var(--light); }
.projector { width: 43px; height: 43px; flex: none; }
.paper-tag {
  background: var(--foil); color: #111B2E; font: 700 20px/1 var(--sans);
  letter-spacing: 2px; padding: 7px 21px 7px 14px;
  clip-path: polygon(0 0,100% 0,95% 50%,100% 100%,0 100%);
}
.imprint { color: var(--light); font: 500 15px/1.2 var(--mono); letter-spacing: .13em; }
.stamp::after { content: ""; flex: 1; height: 1px; background: linear-gradient(90deg,var(--brass),transparent); }

/* Prompt desk. Body always keeps 1172px out of 1920px. */
.sp-grid { grid-template-columns: 616px 1fr; }
.sp-left { grid-template-rows: 346px auto minmax(0,1fr); gap: 14px; }
.param-strip {
  padding: 12px 16px; display: flex; align-items: center; gap: 15px; font-size: 20px;
  background: linear-gradient(115deg,#2A63D432,#2A63D413); border-left: 3px solid var(--blue);
  color: #D8E6FF; line-height: 1.42;
}
.param-val { text-wrap: balance; }
.param-label {
  font: 700 15px/1 var(--mono); letter-spacing: 1px; flex: none; color: #BED6FF;
  border: 1px solid #6EA4FF99; border-radius: 4px; padding: 7px 9px; background: #2A63D439;
}
.director-note { display: flex; flex-direction: column; gap: 14px; }
.dn-headline { margin: 15px 0 10px; font: 700 33px/1.34 var(--serif); color: var(--light); text-wrap: pretty; }
.dn-body { color: #E2E9F3; line-height: 1.54; font-size: 26px; }
.dn-refs { display: flex; gap: 18px; align-items: center; margin-top: auto; padding-top: 13px; border-top: 1px solid var(--edge); }
.mini-ref { display: flex; align-items: center; gap: 9px; font-size: 18px; color: var(--secondary); }
.mini-ref img { flex: none; width: 68px; height: 42px; object-fit: cover; border-radius: 4px; }
.dn-refs:has(:nth-child(4)) .mini-ref img { width: 48px; }
.sp-right, .au-right { display: flex; flex-direction: column; gap: 18px; min-height: 0; }
.sp-right-head { display: flex; align-items: center; gap: 18px; justify-content: space-between; padding: 2px 4px 4px; }
.sp-right-title { font: 700 36px/1.3 var(--serif); }
.sp-right-meta { flex: none; color: var(--light); font: 600 18px/1 var(--mono); letter-spacing: 1px; }
.accordion-list { min-height: 0; display: flex; flex: 1; flex-direction: column; gap: 12px; }
.acc-collapsed, .acc-exp-header { display: flex; align-items: center; gap: 16px; }
.acc-collapsed {
  padding: 0 26px; color: #BDCAE0; min-height: 68px; background: linear-gradient(90deg,#192E50AA,#10203A66);
  border-bottom: 1px solid var(--edge); border-radius: 4px;
}
.acc-tag { font-size: 25px; line-height: 1.32; }
.acc-collapsed::after { content: ""; margin-left: auto; flex: none; width: 16px; height: 2px; background: #B7C9E36E; }
.acc-expanded {
  flex: 1; min-height: 0; padding: 25px 32px; border: 1px solid var(--brass); border-radius: 9px;
  box-shadow: var(--focus); position: relative; display: flex; flex-direction: column; gap: 20px;
  background: radial-gradient(ellipse at top left,#F2BA5421,transparent 64%),linear-gradient(140deg,#162842,#0B1A32 85%);
}
.acc-expanded::before, .asset-card.active::before {
  content: ""; position: absolute; top: -1px; left: 2%; width: 40%; height: 2px;
  background: linear-gradient(90deg,transparent,var(--light) 35%,var(--gold) 65%,transparent);
}
.acc-exp-header { border-bottom: 1px solid #FFE1A139; padding-bottom: 19px; justify-content: space-between; }
.acc-exp-tag { font: 650 31px/1.36 var(--sans); color: var(--light); text-wrap: balance; }
.acc-exp-pill { flex: none; color: var(--light); font: 600 16px/1.2 var(--mono); letter-spacing: 1.4px; }
.prompt-body { font-size: 36px; line-height: 1.6; margin-block: auto; }
.prompt-body.dense { font-size: 32px; line-height: 1.54; }
.prompt-body > * + * { margin-top: .4em; }
.p-subhead { font-weight: 700; color: var(--light); }
.p-spacer { height: .2em; }
mark, .node-chip {
  box-decoration-break: clone; -webkit-box-decoration-break: clone; border-radius: .13em;
  padding: .035em .25em; margin-right: .24em; font-weight: 650;
}
.hl-gold { color: #142034; background: var(--foil); font-size: .88em; }
.hl-rose { background: #D843393D; color: #FFB8AB; box-shadow: inset 3px 0 var(--red); }
.hl-quote { color: #FFF9EE; font-family: var(--serif); font-weight: 700; text-shadow: 0 1px 8px #FFE1A129; }
.node-chip {
  font: 600 .8em/1.3 var(--mono); color: #D3E4FF; padding: .12em .36em;
  background: linear-gradient(135deg,#2A63D475,#18387880); border: 1px solid #6EA4FF99;
  box-shadow: inset 0 1px 0 #BFD8FF36;
}
.node-dot { color: var(--blue); }
.shot-line, .num-line { display: flex; align-items: baseline; gap: .5em; }
.shot-tc, .num-idx { flex: none; font: 600 .77em/1.4 var(--mono); color: var(--light); }

/* Contact sheet. Preserve the full reference, including multi-view boards. */
.ab-grid { grid-template-columns: 672px 1fr; }
.ab-left { grid-template-rows: 378px minmax(0,1fr); }
.ab-detail { display: flex; flex-direction: column; justify-content: space-between; gap: 12px; }
.ab-detail-title { color: var(--light); font: 700 31px/1.32 var(--serif); }
.ab-field-lbl { color: #A8C7FF; font: 600 17px/1.35 var(--mono); letter-spacing: 1px; margin-bottom: 6px; }
.ab-field-lbl.tip { color: var(--light); }
.ab-field-val { font-size: 24px; line-height: 1.46; }
.ab-field-val.sec { color: var(--secondary); }
.ab-cards { display: grid; grid-template: repeat(2,minmax(0,1fr)) / 1fr 1fr; gap: 18px; }
.asset-card { padding: 0 14px 14px; display: grid; grid-template-rows: auto minmax(0,1fr); }
.asset-card.active {
  background: linear-gradient(135deg,#F2BA541F,transparent 70%),var(--deck);
  border-color: var(--gold); box-shadow: var(--focus);
}
.asset-card-head { display: flex; align-items: center; gap: 14px; padding: 12px 2px; min-height: 66px; }
.asset-num {
  flex: none; white-space: nowrap;
  font: 600 19px/1 var(--mono); padding: 6px 9px; background: #A7BBDF1F; color: var(--secondary);
  border-radius: 3px; letter-spacing: 1px;
}
.asset-name { font-size: 22px; letter-spacing: -.015em; line-height: 1.3; color: var(--secondary); }
.active .asset-num { background: var(--foil); color: var(--night); }
.active .asset-name { color: var(--light); font-weight: 650; }
.asset-imgs { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 8px; }
.asset-imgs.wide { grid-auto-flow: row; grid-auto-rows: 1fr; }
.asset-img-box {
  position: relative; background: #060E1D; border-radius: 4px;
  box-shadow: 0 0 0 1px #C5D4E52A, inset 0 2px 8px #0008;
}
.asset-img-box img { position: absolute; width: 100%; height: 100%; object-fit: contain; }
.dim .asset-img-box img { filter: saturate(.82) brightness(.82); }

/* Synchronized A/B monitors with edit notes. */
.cmp-grid { grid-template-columns: 896px 1fr; gap: 32px; }
.cmp-left { grid-template-rows: repeat(2,minmax(0,1fr)); gap: 20px; }
.cmp-mon-wrap { display: grid; grid-template-rows: 53px minmax(0,1fr); padding: 0 9px 9px; }
.cmp-mon-wrap.take-b { border-color: var(--brass); }
.cmp-mon-bar, .cmp-mon-bar-left { display: flex; gap: 13px; align-items: center; }
.cmp-mon-bar { justify-content: space-between; padding: 0 7px; }
.status-chip {
  flex: none; font: 600 16px/1 var(--mono); padding: 7px 11px;
  border-left: 3px solid var(--red); color: #FFC4B8; background: #D8433924;
}
.take-b .status-chip { border-color: var(--gold); color: var(--light); background: #F2BA541F; }
.cmp-mon-lbl { font-size: 19px; line-height: 1.25; }
.cmp-tc { color: var(--secondary); font: 500 17px/1 var(--mono); flex: none; }
.cmp-right { padding: 30px 38px; display: flex; flex-direction: column; gap: 18px; }
.cmp-side-title, .au-right-title { font: 700 42px/1.34 var(--serif); text-wrap: balance; }
.cmp-list { display: flex; flex-direction: column; flex: 1; justify-content: space-evenly; }
.cmp-bullet { border-top: 1px solid var(--edge); padding: 21px 0 0 62px; position: relative; }
.cmp-index {
  position: absolute; top: 18px; left: 0; color: var(--gold); font: italic 600 33px/1.2 Georgia,serif;
}
.cmp-bullet-head { font: 650 28px/1.4 var(--sans); color: var(--light); }
.cmp-bullet-body { color: #D7E1F1; line-height: 1.52; margin-top: 10px; font-size: 26px; }

/* Monitoring desk. Waveforms reserve the actual pixel area repainted by the mixer. */
.au-grid { grid-template-columns: 928px 1fr; gap: 36px; }
.au-left { grid-template-rows: 522px minmax(0,1fr); }
.wave-panel { display: grid; grid-template-rows: 1fr 1fr; padding: 6px 20px; }
.wave-track { display: flex; flex-direction: column; justify-content: center; gap: 10px; padding: 8px; }
.wave-track + .wave-track { border-top: 1px solid var(--edge); }
.wave-title { font-size: 21px; color: var(--dim); }
.wave-bars { height: 76px; display: flex; align-items: center; gap: 5px; background: #09162B; }
.wbar { flex: 1; background: #536886; border-radius: 2px; }
.active-blue { --signal: var(--blue); }
.active-gold { --signal: var(--gold); }
:is(.active-blue,.active-gold) .wave-title { color: var(--signal); }
:is(.active-blue,.active-gold) .wbar { background: var(--signal); opacity: .42; }
:is(.active-blue,.active-gold) .wbar.passed { opacity: 1; }
.au-right { padding: 18px 0 0; gap: 26px; }
.au-right-title { margin-bottom: 10px; }
.au-right .acc-collapsed { padding: 28px; border: 1px solid var(--edge); }
.au-right .acc-tag { font-size: 26px; }
.au-right .acc-expanded { padding: 36px; gap: 32px; flex: 1 1 auto; }
.au-right .acc-exp-tag { font-size: 28px; }
.au-right .prompt-body { font-size: 34px; line-height: 1.68; margin: 0; }
.audio-scale {
  margin-top: auto; height: 20px; flex: none; opacity: .45;
  background: repeating-linear-gradient(90deg,var(--light) 0 2px,transparent 2px 80px),
              repeating-linear-gradient(90deg,var(--light) 0 1px,transparent 1px 8px) bottom/100% 8px no-repeat;
}

/* Director's pull sheet. A broad film leader crosses the negative space. */
.tk-wrap, .to-wrap { height: 100%; margin: auto; width: 1660px; display: flex; flex-direction: column; }
.tk-head { position: relative; padding: 10px 0 26px; }
.tk-head .stamp { width: 520px; }
.tk-head h1 { font: 700 52px/1.3 var(--serif); margin: 15px 0 7px; }
.tk-head p, .to-sub { color: var(--secondary); font-size: 25px; }
.leader { position: absolute; top: -12px; right: 0; width: 450px; height: 204px; z-index: -1; }
.tk-list { flex: 1; display: grid; grid-auto-rows: minmax(0,1fr); border-bottom: 1px solid var(--edge); }
.tk-row {
  position: relative; display: flex; align-items: center; gap: 42px; padding: 0 36px;
  border-top: 1px solid #ABBED445;
}
.tk-num {
  flex: none; width: 104px; color: var(--dim); font: italic 500 65px/1 Georgia,serif;
  font-variant-numeric: lining-nums tabular-nums; text-align: center;
}
.tk-text { border-left: 1px solid var(--edge); padding-left: 38px; }
.tk-text h2 { font-size: 33px; line-height: 1.31; font-weight: 600; }
.tk-text p { font-size: 26px; line-height: 1.42; margin-top: 8px; color: var(--secondary); }
.tk-row.active {
  border: 1px solid var(--gold); border-radius: 6px; box-shadow: var(--focus);
  background: linear-gradient(110deg,#322B24,#15253E 47%,#11213E);
}
.tk-row.active::after {
  content: ""; width: 16px; height: 100%; position: absolute; right: 15px;
  background: var(--perfs) repeat-y center; opacity: .24;
}
.tk-row.active .tk-num { color: var(--gold); }
.tk-row.active h2 { color: var(--light); }
.tk-row.active .tk-text { border-color: var(--brass); }
.tk-row.active p { color: var(--paper); }
.tk-list:has(:nth-child(5)) h2 { font-size: 29px; }
.tk-list:has(:nth-child(5)) p { font-size: 23px; }

/* Independent RGBA plates. Keep moving elements clear of the 30/40px slide-in. */
.ki-scrim {
  position: absolute; inset: 0;
  background: linear-gradient(90deg,#040B1BF5 0%,#061127C7 34%,#08162C78 58%,#060D1C0A 82%),
              linear-gradient(180deg,#03091AD9,transparent 26%,transparent 48%,#060D1CCD 78%,#050A17 90%);
}
.ki-frame { position: absolute; inset: auto 26px calc(var(--safe) + 8px); height: 56px; }
.ki-frame .reticle { width: 30px; height: 30px; border-color: var(--gold); }
.ki-top { position: absolute; top: 19px; left: 64px; right: 44px; gap: 20px; }
.ki-top .brand-plate { margin-left: auto; }
.ki-live-slot { width: 830px; height: 34px; }
.ki-disc {
  position: absolute; left: 71px; right: 71px; bottom: calc(var(--safe) + 21px);
  color: #CCD4E4; font-size: 18px; letter-spacing: .035em; text-shadow: 0 2px 8px black;
}
.kh-wrap {
  position: absolute; top: 162px; left: 92px; bottom: 222px; width: 1130px;
  display: flex; flex-direction: column; gap: 23px; justify-content: center;
  text-shadow: 0 3px 12px #000B;
}
.kh-kicker, .to-kicker, .ks-kicker {
  display: flex; gap: 18px; align-items: center; color: var(--light);
  font: 600 18px/1.3 var(--mono); letter-spacing: 2px;
}
.workshop { font: 700 27px/1.32 var(--serif); letter-spacing: .15em; }
.kh-h1, .ks-title, .to-h1 {
  font: 800 104px/1.36 var(--serif); color: var(--paper); letter-spacing: .03em; text-wrap: balance;
  text-shadow: 0 3px 0 #8156264A,0 5px 24px #000B;
}
.bookend { color: var(--gold); font-size: .86em; font-feature-settings: "halt"; }
.kh-gold-tag { font-size: 34px; font-weight: 650; color: var(--light); letter-spacing: .07em; }
.gold-rule { height: 3px; flex: none; width: 78%; background: linear-gradient(90deg,var(--gold),#FFE1A18F 67%,transparent); }
.kh-sub {
  color: var(--paper); max-width: 930px; text-wrap: balance; font-size: 30px; line-height: 1.5;
  text-shadow: 0 2px 4px #000, 0 3px 12px #000;
}
.kh-chips { display: flex; flex-wrap: wrap; gap: 13px; margin-top: 9px; }
.kh-chip {
  font-size: 20px; padding: 11px 17px; color: var(--paper);
  border-left: 3px solid var(--gold); background: linear-gradient(120deg,#152949E6,#0A1528CE);
  box-shadow: var(--lift);
}
.ks-header {
  position: absolute; top: 148px; left: 80px; width: 1140px;
  display: grid; gap: 16px; text-shadow: 0 3px 12px #000C;
}
.ks-title { font-size: 66px; }
.ks-header .gold-rule { width: 54%; }
.ks-deck, .to-metrics { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 20px; }
.ks-deck { position: absolute; left: 68px; right: 68px; bottom: 213px; }
.ks-card {
  position: relative; padding: 24px 25px 28px; border-radius: 9px; border: 1px solid #C9D9EE4A;
  background: linear-gradient(145deg,#1A3350D9,#08132BF5 75%),var(--grain);
  box-shadow: inset 0 1px 0 #FAF3E33D,0 16px 36px #02091570;
}
.ks-card.active {
  background: linear-gradient(127deg,#3C3022F5,#0D1C32EE 89%),var(--grain);
  border-color: var(--gold); transform: translateY(-12px); box-shadow: var(--focus);
}
.ks-card::before {
  content: ""; position: absolute; left: 24px; top: -2px; height: 4px; width: 62px;
  background: var(--accent,var(--blue));
}
.ks-card.active::before { width: 120px; background: var(--foil); }
.ks-head-row { display: flex; align-items: center; gap: 15px; }
.ks-idx { color: var(--light); font: 600 17px/1 var(--mono); }
.ks-lbl { font-size: 23px; color: #E4EBF5; }
.ks-val { font: 700 42px/1.28 var(--mono); letter-spacing: -.03em; margin: 19px 0 13px; }
.active .ks-val { color: var(--light); }
.ks-note { font-size: 21px; line-height: 1.48; color: #D6E1F1; text-wrap: balance; }
.phrase { display: inline-block; max-width: 100%; vertical-align: top; }
.to-wrap { justify-content: space-evenly; gap: 20px; }
.to-h1 { font-size: 78px; margin: 18px 0; }
.to-banner { display: flex; align-items: center; gap: 22px; padding: 16px 0; border-top: 1px solid var(--edge); }
.to-btag { flex: none; color: var(--light); font-size: 21px; }
.to-btxt { font-size: 22px; color: var(--secondary); }
"""


def _reticles_html() -> str:
    return (
        '<div class="reticle tl"></div><div class="reticle tr"></div>'
        '<div class="reticle bl"></div><div class="reticle br"></div>'
    )


def _brand_html(spec: dict) -> str:
    badge = spec.get("brandBadge") or {}
    logo = _file_data_uri(badge.get("logoPath") or DEFAULT_BRAND_LOGO)
    image = f'<img src="{logo}" alt="">' if logo else ""
    name = _esc(badge.get("text") or DEFAULT_BRAND_TEXT)
    return f'<div class="brand-plate">{image}<span>{name}</span><i class="slashes"></i></div>'


def _slate(spec: dict, chapter: str) -> tuple[str, str]:
    # Use the actual chapter number. The episode code identifies the reel.
    code = _esc(spec.get("episodeCode") or "FILM STUDY")
    match = re.match(r"^(\d+)\s*[·｜|]\s*(.+)$", chapter)
    if match:
        number, chapter = match.groups()
        ticket = f'<span class="scene">SCENE {number.zfill(2)}</span><span class="ep">{code}</span>'
    else:
        ticket = f'<span class="scene">{code}</span>'
    return f'<div class="slate">{ticket}</div>', _esc(chapter)


def _stamp(label: str = "兜导批注", caption: str = "DIRECTOR'S NOTE") -> str:
    return (f'<div class="stamp">{PROJECTOR}<span class="paper-tag">{label}</span>'
            f'<span class="imprint">{caption}</span></div>')


def _progress(cur_s: float, total_s: float) -> str:
    pct = min(100.0, max(0.0, 100 * cur_s / max(1e-3, total_s)))
    return f'<div class="topbar-progress" style="width:{pct:.2f}%"></div>'


# Fit the actual rendered lines, including mixed scripts and node chips. Do not
# discard copy or change video-slot geometry when a cue contains a long prompt.
FIT_SCRIPT = """<script>
for (const el of document.querySelectorAll('[data-fit]')) {
  const container = el.closest('[data-box]');
  let size = parseFloat(getComputedStyle(el).fontSize);
  while (size > Number(el.dataset.fit) &&
         (container.scrollHeight > container.clientHeight + 1 ||
          container.scrollWidth > container.clientWidth + 1)) {
    el.style.fontSize = --size + 'px';
  }
}
</script>"""


def _document(body: str, css: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{BASE_CSS}{css}</style></head>
<body>{body}{FIT_SCRIPT}</body></html>"""


def _shell_html(
    spec: dict,
    chapter: str,
    cur_s: float,
    total_s: float,
    body_html: str,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    slate, title = _slate(spec, chapter)
    amb_uri = _file_data_uri(ambient_path)
    amb_div = f'<div class="ambient-bg" style="background-image:url({amb_uri})"></div>' if amb_uri else ""
    sub_div = f'<div class="subtitle-wrap"><div class="subtitle-text">{_esc(subtitle)}</div></div>' if subtitle else ""
    now = f"{int(cur_s // 60):02d}:{int(cur_s % 60):02d}"
    end = f"{int(total_s // 60):02d}:{int(total_s % 60):02d}"
    return _document(f"""
<div class="stage">
  {amb_div}
  <div class="blueprint"></div>
  <div class="film-grain"></div>
  <header class="topbar" data-box>
    {_progress(cur_s, total_s)}
    {slate}
    <span class="chapter-title" data-fit="22">{title}</span>
    <div class="topbar-right">
      <span class="timecode"><b>{now}</b> / {end}</span>
      {_brand_html(spec)}
    </div>
  </header>
  <main class="main">{body_html}</main>
  {sub_div}
</div>""")


def build_split_prompt_html(
    spec: dict,
    seg: dict,
    cue: dict,
    video_frame_path: str,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    director_headline: str = "",
    director_note: str = "",
    ambient_path: str | None = None,
) -> str:
    frame_uri = _file_data_uri(video_frame_path)
    sb = cue.get("shotBadge") or ""
    sb_html = f'<div class="shot-badge"><span class="shot-badge-dot"></span>{_esc(sb)}</div>' if sb else ""

    active_id = cue.get("highlightBlock")
    blocks = seg.get("promptBlocks", [])
    if not active_id and blocks:
        active_id = blocks[0]["id"]
    active_num = next((i for i, b in enumerate(blocks, 1) if b["id"] == active_id), 1)

    ref_chips = []
    for t in (seg.get("refThumbs") or [])[:4]:
        p = spec.get("assets", {}).get(t["assetKey"], "")
        uri = _file_data_uri(p)
        if uri:
            ref_chips.append(f'<div class="mini-ref"><img src="{uri}"><span>{_esc(t.get("tag", ""))}</span></div>')
    refs_html = f'<div class="dn-refs">{"".join(ref_chips)}</div>' if ref_chips else ""

    if not director_note:
        director_note = cue.get("directorNote") or (cue.get("narration") or "").strip()
    director_headline = director_headline or cue.get("directorHeadline")
    if not director_headline:
        active_blk = next((b for b in blocks if b["id"] == active_id), None)
        director_headline = active_blk["tag"] if active_blk else "核心提示词拆解"

    acc_items = []
    for idx, blk in enumerate(blocks, 1):
        is_act = blk["id"] == active_id
        if is_act:
            rich = format_prompt_html(blk["text"])
            dense_cls = " dense" if len(blk["text"]) > 130 else ""
            acc_items.append(f"""
            <div class="acc-expanded" data-box>
              <div class="acc-exp-header">
                <span class="acc-exp-tag" data-fit="25">{_esc(blk['tag'])}</span>
                <span class="acc-exp-pill">PART {idx:02d}</span>
              </div>
              <div class="prompt-body{dense_cls}" data-fit="22">{rich}</div>
            </div>""")
        else:
            acc_items.append(f"""
            <div class="acc-collapsed">
              <span class="acc-tag">{_esc(blk['tag'])}</span>
            </div>""")

    body = f"""
    <div class="sp-grid">
      <div class="sp-left">
        <div class="monitor-card sp-monitor" data-slot="main">
          {f'<img src="{frame_uri}" alt="">' if frame_uri else ''}
          {_reticles_html()}
          {sb_html}
        </div>
        <div class="param-strip">
          <span class="param-label">NODE</span>
          <span class="param-val">{_esc(seg.get('modelPill', ''))}</span>
        </div>
        <div class="director-note" data-box>
          <div>
            {_stamp()}
            <div class="dn-headline" data-fit="27">{_esc(director_headline)}</div>
            <div class="dn-body" data-fit="20">{_esc(director_note)}</div>
          </div>
          {refs_html}
        </div>
      </div>
      <div class="sp-right">
        <div class="sp-right-head">
          <span class="sp-right-title">{_esc(seg.get('promptTitle', '分镜提示词精读'))}</span>
          <span class="sp-right-meta">{active_num:02d} / {len(blocks):02d}</span>
        </div>
        <div class="accordion-list">
          {''.join(acc_items)}
        </div>
      </div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def _contact_images(first: str, second: str) -> str:
    """Stack wide sheets, but put portrait references side by side."""
    from PIL import Image

    paths = [p for p in dict.fromkeys((first, second)) if p and Path(p).is_file()]
    wide = False
    if len(paths) == 2:
        with Image.open(paths[0]) as a, Image.open(paths[1]) as b:
            wide = a.width / a.height + b.width / b.height > 3
    images = "".join(
        f'<div class="asset-img-box"><img src="{_file_data_uri(path)}" alt=""></div>'
        for path in paths
    )
    return f'<div class="asset-imgs{" wide" if wide else ""}">{images}</div>'


def build_asset_board_html(
    spec: dict,
    seg: dict,
    cue: dict,
    video_frame_path: str,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    frame_uri = _file_data_uri(video_frame_path)
    cards = seg.get("cards", [])
    focus_id = cue.get("focusCard") or (cards[0]["id"] if cards else "")
    act = next((c for c in cards if c["id"] == focus_id), cards[0] if cards else {})

    cards_html = []
    for idx, c in enumerate(cards[:4], 1):
        is_act = c["id"] == focus_id
        cls = "active" if is_act else "dim"
        p1 = spec.get("assets", {}).get(c["assetKey"], "")
        p2 = spec.get("assets", {}).get(c.get("secondAssetKey", ""), "")
        imgs_html = _contact_images(p1, p2)
        cards_html.append(f"""
        <div class="asset-card {cls}">
          <div class="asset-card-head">
            <span class="asset-num">0{idx}</span>
            <span class="asset-name">{_esc(c['title'])}</span>
          </div>
          {imgs_html}
        </div>""")

    body = f"""
    <div class="ab-grid">
      <div class="ab-left">
        <div class="monitor-card ab-monitor" data-slot="main">
          {f'<img src="{frame_uri}" alt="">' if frame_uri else ''}
          {_reticles_html()}
          <div class="shot-badge"><span class="shot-badge-dot"></span>成片实景对照</div>
        </div>
        <div class="ab-detail" data-box>
          {_stamp("兜导批注", "CONTACT SHEET")}
          <div class="ab-detail-title" data-fit="26">{_esc(act.get('title', ''))}</div>
          <div>
            <div class="ab-field-lbl">ROLE · 核心分工</div>
            <div class="ab-field-val" data-fit="21">{_esc(act.get('role', ''))}</div>
          </div>
          <div>
            <div class="ab-field-lbl tip">CRAFT · 实战细节与避坑</div>
            <div class="ab-field-val sec" data-fit="21">{_esc(act.get('detail', ''))}</div>
          </div>
        </div>
      </div>
      <div class="ab-cards">{''.join(cards_html)}</div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def build_ab_compare_html(
    spec: dict,
    seg: dict,
    cue: dict,
    top_frame_path: str,
    bot_frame_path: str,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    top_uri = _file_data_uri(top_frame_path)
    bot_uri = _file_data_uri(bot_frame_path)
    bullets_html = "".join(
        f'<div class="cmp-bullet"><span class="cmp-index">{i:02d}</span>'
        f'<div class="cmp-bullet-head">{_esc(b["head"])}</div><div class="cmp-bullet-body">{_esc(b["body"])}</div></div>'
        for i, b in enumerate(seg.get("sideBullets", []), 1)
    )
    body = f"""
    <div class="cmp-grid">
      <div class="cmp-left">
        <div class="cmp-mon-wrap take-a">
          <div class="cmp-mon-bar">
            <div class="cmp-mon-bar-left">
              <span class="status-chip">{_esc(seg.get('topStatus', 'TAKE A'))}</span>
              <span class="cmp-mon-lbl">{_esc(seg.get('topLabel', ''))}</span>
            </div>
            <span class="cmp-tc">{float(cue.get('topStart', 0.0)):04.1f}s</span>
          </div>
          <div class="cmp-mon-img" data-slot="top">{f'<img src="{top_uri}" alt="">' if top_uri else ''}{_reticles_html()}</div>
        </div>
        <div class="cmp-mon-wrap take-b">
          <div class="cmp-mon-bar">
            <div class="cmp-mon-bar-left">
              <span class="status-chip">{_esc(seg.get('bottomStatus', 'TAKE B'))}</span>
              <span class="cmp-mon-lbl">{_esc(seg.get('bottomLabel', ''))}</span>
            </div>
            <span class="cmp-tc">{float(cue.get('bottomStart', 0.0)):04.1f}s</span>
          </div>
          <div class="cmp-mon-img" data-slot="bot">{f'<img src="{bot_uri}" alt="">' if bot_uri else ''}{_reticles_html()}</div>
        </div>
      </div>
      <div class="cmp-right" data-box>
        {_stamp("剪辑对照", "A / B CUT")}
        <div class="cmp-side-title" data-fit="32">{_esc(seg.get('sideTitle', '对照拆解'))}</div>
        <div class="cmp-list">{bullets_html}</div>
      </div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def build_audio_lab_html(
    spec: dict,
    seg: dict,
    cue: dict,
    video_frame_path: str,
    raw_wave: list[float],
    final_wave: list[float],
    play_frac: float,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    frame_uri = _file_data_uri(video_frame_path)
    active_tr = cue.get("activeTrack", "raw")
    is_raw = active_tr == "raw"

    def bars_html(bins: list[float], is_sel: bool) -> str:
        out = []
        n = max(1, len(bins))
        for i, v in enumerate(bins):
            h_pct = max(10, int(v * 100))
            passed = " passed" if (is_sel and play_frac >= 0 and (i / n) <= play_frac) else ""
            out.append(f'<div class="wbar{passed}" style="height:{h_pct}%"></div>')
        return "".join(out)

    hl_note = cue.get("highlightNote")
    notes = seg.get("notes", [])
    if not hl_note and notes:
        hl_note = notes[0]["id"]
    notes_html = []
    for idx, n in enumerate(notes, 1):
        if n["id"] == hl_note:
            notes_html.append(f"""
            <div class="acc-expanded" data-box>
              <div class="acc-exp-header">
                <span class="acc-exp-tag" data-fit="25">{_esc(n['tag'])}</span>
                <span class="acc-exp-pill">NOTE {idx:02d}</span>
              </div>
              <div class="prompt-body" data-fit="24">{_esc(n['body'])}</div>
              <div class="audio-scale"></div>
            </div>""")
        else:
            notes_html.append(f"""
            <div class="acc-collapsed">
              <span class="acc-tag">{_esc(n['tag'])}</span>
            </div>""")

    on_air_cls = "" if is_raw else " gold"
    on_air_lbl = "ON AIR · 模型直出干声（零配乐）" if is_raw else "ON AIR · 终剪成片混音"

    body = f"""
    <div class="au-grid">
      <div class="au-left">
        <div class="monitor-card au-monitor" data-slot="main">
          {f'<img src="{frame_uri}" alt="">' if frame_uri else ''}
          {_reticles_html()}
          <div class="on-air-pill{on_air_cls}"><span class="on-air-dot"></span>{on_air_lbl}</div>
        </div>
        <div class="wave-panel">
          <div class="wave-track {'active-blue' if is_raw else ''}">
            <div class="wave-title">{_esc(seg.get('rawTrackTitle', '轨道 A · 模型直出干声（0 配乐）'))}</div>
            <div class="wave-bars" data-wave="raw">{bars_html(raw_wave, is_raw)}</div>
          </div>
          <div class="wave-track {'' if is_raw else 'active-gold'}">
            <div class="wave-title">{_esc(seg.get('finalTrackTitle', '轨道 B · 终剪成片混音'))}</div>
            <div class="wave-bars" data-wave="final">{bars_html(final_wave, not is_raw)}</div>
          </div>
        </div>
      </div>
      <div class="au-right">
        {_stamp("声音实验室", "SOUND LAB")}
        <div class="au-right-title">{_esc(seg.get('notesTitle', '声音与配乐拆解'))}</div>
        {''.join(notes_html)}
      </div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


# A looping strip of 35mm leader is reserved for the recap, away from reading text.
LEADER = """<svg class="leader" viewBox="0 0 450 204" fill="none" aria-hidden="true">
  <defs>
    <linearGradient id="glint" x1="0%" y1="40%" x2="100%" y2="65%">
      <stop stop-color="#F2BA54" stop-opacity="0"/>
      <stop offset=".43" stop-color="#F2BA54" stop-opacity=".45"/>
      <stop offset=".7" stop-color="#FFE1A1" stop-opacity=".86"/>
      <stop offset="1" stop-color="#F2BA54" stop-opacity=".06"/>
    </linearGradient>
    <path id="curl" d="M4 130C146 178 185 12 313 52S331 202 225 148C153 111 289 42 450 102"/>
    <mask id="leader-mask">
      <use href="#curl" stroke="white" stroke-width="56"/>
      <use href="#curl" stroke="black" stroke-width="51" stroke-dasharray="7 5"/>
      <use href="#curl" stroke="white" stroke-width="41"/>
      <use href="#curl" stroke="black" stroke-width="37" stroke-dasharray="52 3"/>
    </mask>
  </defs>
  <use href="#curl" stroke="url(#glint)" opacity=".12" stroke-width="56"/>
  <rect width="450" height="204" fill="url(#glint)" mask="url(#leader-mask)"/>
</svg>"""


def build_takeaway_html(
    spec: dict,
    seg: dict,
    active_idx: int,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    rows = []
    for idx, r in enumerate(seg.get("rules", [])):
        cls = " active" if idx == active_idx else ""
        rows.append(f"""
        <div class="tk-row{cls}" data-box>
          <div class="tk-num">{_esc(r['num'])}</div>
          <div class="tk-text">
            <h2 data-fit="24">{_esc(r['title'])}</h2>
            <p data-fit="20">{_esc(r['desc'])}</p>
          </div>
        </div>""")
    body = f"""
    <div class="tk-wrap">
      <div class="tk-head">
        {LEADER}
        {_stamp("兜导拉片工坊", "DIRECTOR’S RULES")}
        <h1>{_esc(seg.get('headline', ''))}</h1>
        <p>{_esc(seg.get('subheadline', ''))}</p>
      </div>
      <div class="tk-list">{''.join(rows)}</div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


_TRANSPARENT = "html, body { background: transparent !important; }"


def _headline(spec: dict, seg: dict) -> str:
    title = _esc(seg.get("headline") or seg.get("heroTitle") or spec.get("title", ""))
    if title.startswith("《") and title.endswith("》"):
        return f'<span class="bookend">《</span>{title[1:-1]}<span class="bookend">》</span>'
    return title


def _phrases(text: str) -> str:
    """Prefer a line break at a field separator over splitting a short Chinese phrase."""
    parts = re.split(r"\s+(?=[·+]\s+)", text or "")
    return " ".join(f'<span class="phrase">{_esc(part)}</span>' for part in parts)


def _metrics(seg: dict, active_idx: int = -1) -> str:
    accents = {"amber": "gold", "cyan": "blue", "blue": "cobalt", "rose": "red", "emerald": "light"}
    cards = []
    for i, metric in enumerate(seg.get("metrics", [])):
        accent = accents.get(metric.get("accent"), "blue")
        cls = " active" if i == active_idx else ""
        cards.append(f"""
          <div class="ks-card{cls}" style="--accent:var(--{accent})">
            <div class="ks-head-row">
              <span class="ks-idx">{i + 1:02d} /</span>
              <span class="ks-lbl">{_esc(metric.get('label', ''))}</span>
            </div>
            <div class="ks-val">{_esc(metric.get('value', ''))}</div>
            <div class="ks-note">{_phrases(metric.get('note', ''))}</div>
          </div>""")
    return "".join(cards)


def _intro_disclosure(seg: dict) -> str:
    disclaimer = seg.get("disclaimer")
    if disclaimer is None and seg.get("showDisclaimer", True):
        disclaimer = "基于原作者公开成片与公开画布整理 · 仅作 AI 影视视听与工作流交流学习，原素材版权归原作者所有"
    return f'<div class="ki-disc">{_esc(disclaimer or "")}</div>'


def build_kinetic_ident_html(spec: dict, seg: dict) -> str:
    """Keep the signature and credit fixed across the projection cut."""
    return _document(f"""
      <div class="ki-top">{_brand_html(spec)}</div>
      {_intro_disclosure(seg)}""", _TRANSPARENT)


def build_kinetic_intro_chrome_html(spec: dict, seg: dict) -> str:
    """Persistent scrim, live timecode slot and disclosure above the source reel."""
    slate, _ = _slate(spec, seg.get("chapterLabel", ""))
    return _document(f"""
      <div class="ki-scrim"></div>
      <div class="film-grain"></div>
      <div class="ki-frame"><div class="reticle bl"></div><div class="reticle br"></div></div>
      <div class="ki-top">
        {slate}
        <div class="ki-live-slot" data-slot="hud_live"></div>
        {_brand_html(spec)}
      </div>
      {_intro_disclosure(seg)}""", _TRANSPARENT)


def build_kinetic_intro_hero_html(spec: dict, seg: dict) -> str:
    """Independent RGBA title layer. All factual copy comes from the current reel."""
    badge = _esc(seg.get("badge") or "FILM STUDY MASTERCLASS")
    tag = _esc(seg.get("heroTag") or "")
    sub = _phrases(seg.get("subheadline") or seg.get("heroSubtitle") or "")
    chips = "".join(f'<span class="kh-chip">{_esc(ch)}</span>' for ch in seg.get("hookChips") or [])
    return _document(f"""
      <div class="kh-wrap" data-box>
        <div class="kh-kicker">{PROJECTOR}<span class="workshop">兜导拉片工坊</span>{badge}</div>
        <h1 class="kh-h1" data-fit="56">{_headline(spec, seg)}</h1>
        {f'<div class="kh-gold-tag">{tag}</div>' if tag else ''}
        <div class="gold-rule" data-slot="gold_rule"></div>
        <div class="kh-sub" data-fit="24">{sub}</div>
        {f'<div class="kh-chips">{chips}</div>' if chips else ''}
      </div>""", _TRANSPARENT)


def build_kinetic_intro_specs_html(spec: dict, seg: dict, active_idx: int = 0) -> str:
    """Independent RGBA parameter deck with one illuminated card per beat."""
    return _document(f"""
      <div class="ks-header">
        <div class="ks-kicker">{PROJECTOR}<span class="workshop">兜导拉片工坊</span> 画布参数 / SPECS</div>
        <div class="ks-title">{_headline(spec, seg)}</div>
        <div class="gold-rule" data-slot="gold_rule"></div>
      </div>
      <div class="ks-deck">{_metrics(seg, active_idx)}</div>""", _TRANSPARENT)


def build_title_overview_html(
    spec: dict,
    seg: dict,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    m_html = _metrics(seg)
    fn = seg.get("footnote", "")
    fn_html = (
        f'<div class="to-banner"><span class="to-btag">工程发现</span><div class="to-btxt">{_esc(fn)}</div></div>'
        if fn
        else ""
    )
    disclaimer = seg.get("disclaimer")
    if disclaimer is None and seg.get("showDisclaimer", True):
        disclaimer = "本拉片基于原作者公开分享的作品成片与公开画布信息制作，仅用于 AI 影视创作技法交流与个人学习；原片及画布素材版权归原作者所有。"
    dc_html = (
        f'<div class="to-banner warn"><span class="to-btag">公开信息声明</span><div class="to-btxt">{_esc(disclaimer)}</div></div>'
        if disclaimer
        else ""
    )
    body = f"""
    <div class="to-wrap">
      <div>
        <div class="to-kicker">{PROJECTOR}<span class="workshop">兜导拉片工坊</span>{_esc(seg.get('badge', 'FILM STUDY LAB'))}</div>
        <h1 class="to-h1">{_headline(spec, seg)}</h1>
        <div class="to-sub">{_esc(seg.get('subheadline', ''))}</div>
      </div>
      <div class="to-metrics">{m_html}</div>
      <div class="to-banners">{fn_html}{dc_html}</div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def build_cinema_watch_topbar_html(spec: dict, seg: dict, cur_s: float, total_s: float) -> str:
    slate, chapter = _slate(spec, seg.get("chapterLabel", ""))
    question = _esc(seg.get("questionBanner", ""))
    pair = re.fullmatch(r"(.*?)\s*(①.*?)\s*(②.*)", question)
    if pair:
        lead, first, second = pair.groups()
        question = (f'<div class="cw-questions"><strong>{lead}</strong>'
                    f'<div><p>{first}</p><p>{second}</p></div></div>')
    return _document(f"""
      <div class="cw-overlay" data-box>
        {_progress(cur_s, total_s)}
        <div class="cw-left">{slate}<span class="cw-label">{chapter}</span></div>
        <div class="cw-q" data-fit="18">{question}</div>
        {_brand_html(spec)}
      </div>""", "html, body { height: 92px; }")


class HtmlRenderSession:
    """Persistent headless Chromium session for fast 1080p UI plate rendering + exact slot measurement."""

    def __init__(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True)
        self._page = self._browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)

    def close(self) -> None:
        try:
            self._browser.close()
        finally:
            self._pw.stop()

    def render_plate(
        self,
        html_str: str,
        height: int = H,
        transparent: bool = False,
    ) -> tuple["Image.Image", dict[str, tuple[int, int, int, int]]]:
        from io import BytesIO
        from PIL import Image

        if height != self._page.viewport_size["height"]:
            self._page.set_viewport_size({"width": W, "height": height})
        self._page.set_content(html_str, wait_until="load")
        slots_raw = self._page.evaluate("""() => {
            const out = {};
            document.querySelectorAll('[data-slot]').forEach(el => {
                const r = el.getBoundingClientRect();
                out['slot:' + el.getAttribute('data-slot')] = [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)];
            });
            document.querySelectorAll('[data-wave]').forEach(el => {
                const r = el.getBoundingClientRect();
                out['wave:' + el.getAttribute('data-wave')] = [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)];
            });
            return out;
        }""")
        png_bytes = self._page.screenshot(type="png", omit_background=transparent)
        im = Image.open(BytesIO(png_bytes)).convert("RGBA" if transparent else "RGB")
        slots = {k: tuple(v) for k, v in slots_raw.items()}
        return im, slots


def render_html_pages(jobs: list[tuple[str, Path]]) -> None:
    """Batch-render (html_string, out_image_path) pairs with one Playwright Chromium instance."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for html_str, out_path in jobs:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(html_str, wait_until="load")
            if str(out_path).lower().endswith(".jpg"):
                page.screenshot(path=str(out_path), type="jpeg", quality=94)
            else:
                page.screenshot(path=str(out_path), type="png")
        browser.close()
