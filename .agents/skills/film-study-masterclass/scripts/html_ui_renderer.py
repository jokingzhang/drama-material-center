#!/usr/bin/env python3
"""v3.5 Editorial Cinema & Color-Suite HTML/CSS UI Renderer for film-study-masterclass.

Upgraded aesthetics for 16:9 widescreen cinema viewing:
- Editorial triple-font system: Songti SC (cinematic serif headlines) + PingFang SC (crisp body) + SF Mono (tabular technical metadata)
- Subtle inline SVG film-grain texture + ambient scene color bleed + ultra-fine champagne-gold (#DFB164) specular edge highlights
- Frameless monitor viewfinders with delicate corner reticles & deep studio drop shadows
- Accordion-focus 36:64 split_prompt layout putting storyboard prompts front-and-center with refined semantic highlights
- 100% backward-compatible with existing study-script JSON schemas.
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
DEFAULT_BRAND_LOGO = "ops-workspace/brand/capybara-director.png"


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
        # Highlight 【...】 with champagne-gold editorial marker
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
        for kw in ("不要背景音乐", "不要字幕", "不使用配乐"):
            s = s.replace(kw, f'<mark class="hl-rose">{kw}</mark>')

        # Highlight shot prefix: 镜头01｜00:00.0—00:03.0｜...
        m = re.match(r"^(镜头\d+\s*[｜|]\s*[0-9:\.—\-]+)\s*[｜|]\s*(.*)$", s)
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


# Ultra-subtle SVG film grain data URI
FILM_GRAIN_SVG = (
    "data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E"
    "%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E"
    "%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.5'/%3E%3C/svg%3E"
)

BASE_CSS = f"""
@charset "UTF-8";
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
:root {{
  --bg: #07080B;
  --surface-1: rgba(18, 20, 25, 0.74);
  --surface-2: rgba(25, 28, 36, 0.84);
  --surface-elev: rgba(30, 33, 43, 0.88);
  --hairline: rgba(255, 255, 255, 0.065);
  --specular: rgba(255, 255, 255, 0.13);
  --text-pri: #F4F1EA;
  --text-sec: #B2B6C2;
  --text-dim: #686E7F;
  --gold: #DFB164;
  --gold-bright: #F3D192;
  --gold-soft: rgba(223, 177, 100, 0.13);
  --cyan: #72B8D4;
  --cyan-soft: rgba(114, 184, 212, 0.13);
  --rose: #D9727F;
  --rose-soft: rgba(217, 114, 127, 0.15);
  --emerald: #67C09C;
  --emerald-soft: rgba(103, 192, 156, 0.14);
  --font-serif: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
  --font-sans: "PingFang SC", -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
  --font-mono: "SF Mono", "SFNSMono", ui-monospace, Menlo, monospace;
}}

html, body {{
  width: 1920px;
  height: 1080px;
  overflow: hidden;
  background: var(--bg);
  color: var(--text-pri);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}}

.stage {{
  position: relative;
  width: 1920px;
  height: 1080px;
  overflow: hidden;
  background: radial-gradient(1100px 620px at 14% 8%, rgba(223, 177, 100, 0.065), transparent 60%),
              radial-gradient(960px 640px at 88% 88%, rgba(114, 184, 212, 0.055), transparent 62%),
              #07080B;
}}

.ambient-bg {{
  position: absolute;
  inset: -60px;
  background-size: cover;
  background-position: center;
  filter: blur(72px) saturate(1.1) brightness(0.22);
  opacity: 0.72;
  transform: scale(1.12);
  pointer-events: none;
}}

.film-grain {{
  position: absolute;
  inset: 0;
  background-image: url("{FILM_GRAIN_SVG}");
  background-size: 180px 180px;
  opacity: 0.036;
  mix-blend-mode: overlay;
  pointer-events: none;
  z-index: 30;
}}

.vignette {{
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse at center, transparent 38%, rgba(4, 5, 8, 0.82) 100%);
  pointer-events: none;
}}

/* Refined minimal editorial topbar */
.topbar {{
  position: relative;
  z-index: 10;
  height: 66px;
  padding: 0 44px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: linear-gradient(180deg, rgba(7, 8, 11, 0.88) 0%, rgba(7, 8, 11, 0.25) 100%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
}}
.topbar-progress {{
  position: absolute;
  top: 0;
  left: 0;
  height: 2px;
  background: linear-gradient(90deg, rgba(223, 177, 100, 0.35) 0%, #F3D192 100%);
  box-shadow: 0 0 14px rgba(223, 177, 100, 0.55);
}}
.topbar-left {{
  display: flex;
  align-items: center;
  gap: 18px;
}}
.ep-tag {{
  font-family: var(--font-mono);
  font-size: 17px;
  font-weight: 600;
  letter-spacing: 0.12em;
  color: var(--gold);
}}
.top-divider {{
  width: 1px;
  height: 18px;
  background: rgba(255, 255, 255, 0.16);
}}
.chapter-title {{
  font-family: var(--font-serif);
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: var(--text-pri);
}}
.topbar-right {{
  display: flex;
  align-items: center;
  gap: 24px;
}}
.timecode {{
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 18px;
  color: var(--text-sec);
  letter-spacing: 0.06em;
}}
.brand-pill {{
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 15px 4px 6px;
  border-radius: 999px;
  background: rgba(18, 20, 26, 0.72);
  border: 1px solid rgba(223, 177, 100, 0.28);
  backdrop-filter: blur(12px);
}}
.brand-pill img {{
  width: 30px;
  height: 30px;
  border-radius: 50%;
  object-fit: cover;
}}
.brand-pill span {{
  font-size: 18px;
  font-weight: 500;
  color: var(--text-pri);
  letter-spacing: 0.04em;
}}

/* Refined cinema subtitle (40px crisp, generous breathing room) */
.subtitle-wrap {{
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 108px;
  z-index: 20;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding-bottom: 24px;
  background: linear-gradient(180deg, rgba(7, 8, 11, 0) 0%, rgba(7, 8, 11, 0.84) 64%, rgba(7, 8, 11, 0.96) 100%);
  pointer-events: none;
}}
.subtitle-text {{
  font-size: 40px;
  font-weight: 500;
  color: #FAF7F0;
  letter-spacing: 0.035em;
  line-height: 1.25;
  text-shadow: 0 3px 18px rgba(0, 0, 0, 0.94), 0 1px 3px rgba(0, 0, 0, 0.96);
  max-width: 1740px;
  text-align: center;
}}

/* Main content safe area */
.main {{
  position: relative;
  z-index: 5;
  width: 1920px;
  height: 912px;
  padding: 26px 44px 14px 44px;
}}

/* Studio glass surface with Leica-style subtle top specular hairline */
.glass-panel {{
  background: var(--surface-1);
  border: 1px solid var(--hairline);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.48), inset 0 1px 0 var(--specular);
  backdrop-filter: blur(22px);
}}

/* Cinema viewfinder monitor */
.monitor-card {{
  position: relative;
  border-radius: 14px;
  overflow: hidden;
  background: #040507;
  box-shadow: 0 22px 56px rgba(0, 0, 0, 0.65), 0 0 0 1px rgba(255, 255, 255, 0.09);
}}
.monitor-card img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}}
/* Delicate camera corner reticles */
.reticle {{
  position: absolute;
  width: 14px;
  height: 14px;
  pointer-events: none;
  border-color: rgba(255, 255, 255, 0.28);
  border-style: solid;
  border-width: 0;
}}
.reticle.tl {{ top: 10px; left: 10px; border-top-width: 1.5px; border-left-width: 1.5px; }}
.reticle.tr {{ top: 10px; right: 10px; border-top-width: 1.5px; border-right-width: 1.5px; }}
.reticle.bl {{ bottom: 10px; left: 10px; border-bottom-width: 1.5px; border-left-width: 1.5px; }}
.reticle.br {{ bottom: 10px; right: 10px; border-bottom-width: 1.5px; border-right-width: 1.5px; }}

.shot-badge {{
  position: absolute;
  top: 16px;
  left: 18px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 500;
  letter-spacing: 0.04em;
  color: var(--gold-bright);
  background: rgba(10, 12, 16, 0.72);
  border: 1px solid rgba(223, 177, 100, 0.42);
  backdrop-filter: blur(10px);
  padding: 5px 14px;
  border-radius: 999px;
}}
.shot-badge-dot {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--gold);
  box-shadow: 0 0 8px var(--gold);
}}

/* ================= 1. SPLIT PROMPT (36:64 Editorial Prompt Cinema) ================= */
.sp-grid {{
  display: grid;
  grid-template-columns: 656px 1fr;
  gap: 32px;
  height: 100%;
  min-height: 0;
}}
.sp-left {{
  display: flex;
  flex-direction: column;
  gap: 18px;
  height: 100%;
  min-height: 0;
}}
.sp-monitor {{
  width: 656px;
  height: 304px;
  flex-shrink: 0;
}}
.param-strip {{
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 18px;
  border-radius: 12px;
  background: rgba(16, 18, 23, 0.75);
  border: 1px solid var(--hairline);
}}
.param-label {{
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.1em;
  color: var(--cyan);
  background: var(--cyan-soft);
  padding: 4px 10px;
  border-radius: 5px;
  white-space: nowrap;
}}
.param-val {{
  font-family: var(--font-mono);
  font-size: 17px;
  color: var(--text-sec);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}

.director-note {{
  position: relative;
  flex: 1;
  min-height: 0;
  border-radius: 16px;
  padding: 28px 32px 24px 34px;
  background: linear-gradient(155deg, rgba(28, 26, 23, 0.86) 0%, rgba(15, 17, 22, 0.88) 100%);
  border: 1px solid rgba(223, 177, 100, 0.22);
  box-shadow: 0 22px 50px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(243, 209, 146, 0.16);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
}}
.director-note::before {{
  content: "";
  position: absolute;
  left: 0;
  top: 24px;
  bottom: 24px;
  width: 3px;
  border-radius: 3px;
  background: linear-gradient(180deg, transparent 0%, var(--gold) 22%, var(--gold) 78%, transparent 100%);
}}
.dn-kicker {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.12em;
  color: var(--gold);
  margin-bottom: 14px;
  text-transform: uppercase;
}}
.dn-headline {{
  font-family: var(--font-serif);
  font-size: 33px;
  font-weight: 700;
  line-height: 1.38;
  color: var(--text-pri);
  margin-bottom: 16px;
  letter-spacing: 0.015em;
}}
.dn-body {{
  font-size: 25px;
  font-weight: 400;
  line-height: 1.62;
  color: #CBCFD9;
}}
.dn-refs {{
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  display: flex;
  align-items: center;
  gap: 10px;
}}
.dn-refs-lbl {{
  font-family: var(--font-mono);
  font-size: 15px;
  letter-spacing: 0.08em;
  color: var(--text-dim);
  margin-right: 4px;
}}
.mini-ref {{
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 4px 11px 4px 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.045);
  border: 1px solid rgba(255, 255, 255, 0.06);
}}
.mini-ref img {{
  width: 26px;
  height: 26px;
  border-radius: 50%;
  object-fit: cover;
}}
.mini-ref span {{
  font-size: 16px;
  color: var(--text-sec);
}}

/* Right giant editorial prompt panel */
.sp-right {{
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  border-radius: 18px;
  overflow: hidden;
}}
.sp-right-head {{
  padding: 20px 34px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}}
.sp-right-title {{
  font-family: var(--font-serif);
  font-size: 28px;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--text-pri);
}}
.sp-right-meta {{
  font-family: var(--font-mono);
  font-size: 15px;
  letter-spacing: 0.12em;
  color: var(--gold);
  opacity: 0.9;
}}
.accordion-list {{
  flex: 1;
  min-height: 0;
  padding: 22px 30px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}}
.acc-collapsed {{
  height: 54px;
  padding: 0 22px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.015);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  color: var(--text-dim);
}}
.acc-collapsed .acc-tag {{
  font-size: 21px;
  font-weight: 400;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.acc-collapsed .acc-status {{
  font-family: var(--font-mono);
  font-size: 15px;
  letter-spacing: 0.08em;
  color: rgba(255, 255, 255, 0.24);
  white-space: nowrap;
  flex-shrink: 0;
}}
.acc-expanded {{
  position: relative;
  flex: 1;
  min-height: 0;
  padding: 32px 38px;
  border-radius: 16px;
  background: linear-gradient(165deg, rgba(28, 31, 41, 0.92) 0%, rgba(17, 19, 26, 0.94) 100%);
  border: 1px solid rgba(223, 177, 100, 0.28);
  box-shadow: 0 18px 42px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(243, 209, 146, 0.18);
  display: flex;
  flex-direction: column;
  justify-content: center;
  overflow: hidden;
}}
.acc-expanded::before {{
  content: "";
  position: absolute;
  left: 0;
  top: 28px;
  bottom: 28px;
  width: 3px;
  border-radius: 3px;
  background: linear-gradient(180deg, transparent 0%, var(--gold) 20%, var(--gold) 80%, transparent 100%);
}}
.acc-exp-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
  padding-bottom: 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}}
.acc-exp-tag {{
  font-family: var(--font-serif);
  font-size: 30px;
  font-weight: 700;
  color: var(--gold-bright);
  letter-spacing: 0.02em;
}}
.acc-exp-pill {{
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.12em;
  color: var(--gold);
  background: rgba(223, 177, 100, 0.12);
  border: 1px solid rgba(223, 177, 100, 0.35);
  padding: 4px 12px;
  border-radius: 999px;
}}
.prompt-body {{
  font-size: 32px;
  line-height: 1.66;
  color: #F4F1EA;
  font-weight: 400;
  overflow-wrap: break-word;
  word-break: normal;
}}
.prompt-body.dense {{
  font-size: 29px;
  line-height: 1.58;
}}
.p-line {{ margin-bottom: 14px; }}
.p-spacer {{ height: 10px; }}
.p-subhead {{
  font-family: var(--font-serif);
  font-size: 28px;
  font-weight: 700;
  color: var(--cyan);
  margin: 12px 0 8px 0;
}}
.node-chip {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-family: var(--font-mono);
  font-size: 25px;
  font-weight: 500;
  color: #A9DDF2;
  background: rgba(114, 184, 212, 0.12);
  border: 1px solid rgba(114, 184, 212, 0.30);
  padding: 1px 12px 2px 10px;
  border-radius: 7px;
  margin: 0 4px 4px 0;
}}
.node-dot {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--cyan);
}}
mark.hl-gold {{
  background: linear-gradient(180deg, rgba(223, 177, 100, 0.14) 0%, rgba(223, 177, 100, 0.26) 100%);
  color: #FCE2B0;
  padding: 2px 10px;
  border-radius: 6px;
  font-weight: 600;
  border-bottom: 1.5px solid rgba(243, 209, 146, 0.72);
}}
mark.hl-rose {{
  background: rgba(217, 114, 127, 0.20);
  color: #F8C9CF;
  padding: 2px 10px;
  border-radius: 6px;
  font-weight: 600;
  border-bottom: 1.5px solid rgba(217, 114, 127, 0.72);
}}
.hl-quote {{
  color: #F3D192;
  font-weight: 500;
}}
.shot-line {{
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 16px 22px;
  margin-bottom: 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-left: 3px solid var(--cyan);
}}
.shot-tc {{
  font-family: var(--font-mono);
  font-size: 21px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--cyan);
}}
.shot-desc {{
  font-size: 30px;
  line-height: 1.5;
  color: var(--text-pri);
}}
.num-line {{
  display: flex;
  gap: 14px;
  margin-bottom: 12px;
  align-items: flex-start;
}}
.num-idx {{
  font-family: var(--font-mono);
  font-weight: 600;
  color: var(--gold);
  min-width: 38px;
}}

/* ================= 2. ASSET BOARD ================= */
.ab-grid {{
  display: grid;
  grid-template-columns: 700px 1fr;
  gap: 30px;
  height: 100%;
  min-height: 0;
}}
.ab-left {{
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-height: 0;
}}
.ab-monitor {{
  width: 700px;
  height: 310px;
  flex-shrink: 0;
}}
.ab-detail {{
  position: relative;
  flex: 1;
  min-height: 0;
  border-radius: 16px;
  padding: 34px 36px;
  background: linear-gradient(160deg, rgba(26, 28, 35, 0.88) 0%, rgba(14, 16, 21, 0.90) 100%);
  border: 1px solid rgba(223, 177, 100, 0.24);
  box-shadow: 0 22px 50px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(243, 209, 146, 0.18);
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  gap: 24px;
}}
.ab-detail::before {{
  content: "";
  position: absolute;
  top: 0;
  left: 36px;
  width: 96px;
  height: 2.5px;
  background: linear-gradient(90deg, var(--gold) 0%, transparent 100%);
}}
.ab-detail-title {{
  font-family: var(--font-serif);
  font-size: 34px;
  font-weight: 700;
  line-height: 1.32;
  color: var(--text-pri);
}}
.ab-field-lbl {{
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.1em;
  color: var(--cyan);
  margin-bottom: 10px;
}}
.ab-field-lbl.tip {{ color: var(--gold); }}
.ab-field-val {{
  font-size: 28px;
  line-height: 1.54;
  color: #ECE9E2;
  overflow-wrap: break-word;
  word-break: normal;
}}
.ab-field-val.sec {{
  font-size: 25px;
  color: var(--text-sec);
}}
.ab-cards {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
  height: 100%;
  min-height: 0;
}}
.asset-card {{
  min-height: 0;
  border-radius: 16px;
  padding: 18px 20px;
  background: rgba(16, 18, 24, 0.68);
  border: 1px solid rgba(255, 255, 255, 0.055);
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow: hidden;
}}
.asset-card.active {{
  background: linear-gradient(165deg, rgba(30, 33, 43, 0.92) 0%, rgba(18, 20, 27, 0.94) 100%);
  border: 1.5px solid rgba(223, 177, 100, 0.68);
  box-shadow: 0 0 42px rgba(223, 177, 100, 0.12), 0 20px 44px rgba(0, 0, 0, 0.48), inset 0 1px 0 rgba(243, 209, 146, 0.22);
}}
.asset-card.dim {{ opacity: 0.42; filter: saturate(0.55); }}
.asset-card-head {{
  display: flex;
  align-items: baseline;
  gap: 12px;
}}
.asset-num {{
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  color: var(--gold);
}}
.asset-name {{
  font-family: var(--font-serif);
  font-size: 24px;
  font-weight: 700;
  color: var(--text-pri);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.asset-imgs {{
  flex: 1;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  min-height: 0;
}}
.asset-imgs.single {{ grid-template-columns: 1fr; }}
.asset-img-box {{
  border-radius: 10px;
  overflow: hidden;
  background: #050609;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.asset-img-box img {{
  width: 100%;
  height: 100%;
  object-fit: contain;
}}

/* ================= 3. AB COMPARE ================= */
.cmp-grid {{
  display: grid;
  grid-template-columns: 970px 1fr;
  gap: 30px;
  height: 100%;
  min-height: 0;
}}
.cmp-left {{
  display: flex;
  flex-direction: column;
  gap: 18px;
  height: 100%;
  min-height: 0;
}}
.cmp-mon-wrap {{
  flex: 1;
  min-height: 0;
  border-radius: 16px;
  overflow: hidden;
  background: #06070A;
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  flex-direction: column;
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.5);
}}
.cmp-mon-wrap.rose {{ border-color: rgba(217, 114, 127, 0.36); }}
.cmp-mon-wrap.emerald {{ border-color: rgba(103, 192, 156, 0.40); }}
.cmp-mon-bar {{
  height: 48px;
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: rgba(20, 22, 29, 0.94);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}}
.cmp-mon-bar-left {{
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}}
.status-chip {{
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.08em;
  padding: 4px 11px;
  border-radius: 5px;
  white-space: nowrap;
}}
.status-chip.rose {{ background: var(--rose-soft); color: var(--rose); border: 1px solid rgba(217, 114, 127, 0.32); }}
.status-chip.emerald {{ background: var(--emerald-soft); color: var(--emerald); border: 1px solid rgba(103, 192, 156, 0.32); }}
.cmp-mon-lbl {{
  font-size: 20px;
  font-weight: 500;
  color: var(--text-pri);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.cmp-tc {{
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  color: var(--gold);
}}
.cmp-mon-img {{
  flex: 1;
  min-height: 0;
  overflow: hidden;
  position: relative;
}}
.cmp-mon-img img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
}}
.cmp-right {{
  border-radius: 18px;
  padding: 32px 36px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 28px;
}}
.cmp-side-title {{
  font-family: var(--font-serif);
  font-size: 36px;
  font-weight: 700;
  color: var(--gold-bright);
  padding-bottom: 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}}
.cmp-bullet {{
  position: relative;
  padding-left: 22px;
}}
.cmp-bullet::before {{
  content: "";
  position: absolute;
  left: 0;
  top: 6px;
  bottom: 6px;
  width: 2.5px;
  background: linear-gradient(180deg, var(--cyan) 0%, rgba(114, 184, 212, 0.2) 100%);
}}
.cmp-bullet-head {{
  font-family: var(--font-mono);
  font-size: 26px;
  font-weight: 600;
  color: var(--cyan);
  margin-bottom: 8px;
}}
.cmp-bullet-body {{
  font-size: 26px;
  line-height: 1.54;
  color: #EAE7DF;
}}

/* ================= 4. AUDIO LAB ================= */
.au-grid {{
  display: grid;
  grid-template-columns: 1050px 1fr;
  gap: 30px;
  height: 100%;
  min-height: 0;
}}
.au-left {{
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-height: 0;
}}
.au-monitor {{
  width: 1050px;
  height: 448px;
  flex-shrink: 0;
}}
.on-air-pill {{
  position: absolute;
  top: 18px;
  left: 20px;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--cyan);
  background: rgba(9, 12, 17, 0.78);
  border: 1px solid rgba(114, 184, 212, 0.55);
  backdrop-filter: blur(12px);
  padding: 7px 18px;
  border-radius: 999px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
}}
.on-air-pill.gold {{ color: var(--gold-bright); border-color: rgba(223, 177, 100, 0.55); }}
.on-air-dot {{
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--cyan);
  box-shadow: 0 0 10px var(--cyan);
}}
.on-air-pill.gold .on-air-dot {{ background: var(--gold); box-shadow: 0 0 10px var(--gold); }}

.wave-panel {{
  flex: 1;
  min-height: 0;
  border-radius: 18px;
  padding: 18px 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.wave-track {{
  flex: 1;
  min-height: 0;
  border-radius: 14px;
  padding: 14px 22px;
  background: rgba(10, 12, 16, 0.75);
  border: 1px solid rgba(255, 255, 255, 0.045);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.wave-track.active-cyan {{
  background: linear-gradient(180deg, rgba(19, 28, 36, 0.85) 0%, rgba(12, 16, 22, 0.90) 100%);
  border: 1px solid rgba(114, 184, 212, 0.48);
  box-shadow: inset 0 1px 0 rgba(114, 184, 212, 0.22);
}}
.wave-track.active-gold {{
  background: linear-gradient(180deg, rgba(33, 27, 19, 0.85) 0%, rgba(16, 15, 14, 0.90) 100%);
  border: 1px solid rgba(223, 177, 100, 0.48);
  box-shadow: inset 0 1px 0 rgba(243, 209, 146, 0.22);
}}
.wave-title {{
  font-size: 20px;
  font-weight: 500;
  color: var(--text-dim);
}}
.wave-track.active-cyan .wave-title {{ color: var(--cyan); }}
.wave-track.active-gold .wave-title {{ color: var(--gold-bright); }}
.wave-bars {{
  height: 88px;
  display: flex;
  align-items: center;
  gap: 5px;
}}
.wbar {{
  flex: 1;
  border-radius: 99px;
  background: rgba(255, 255, 255, 0.12);
}}
.active-cyan .wbar {{ background: rgba(114, 184, 212, 0.34); }}
.active-cyan .wbar.passed {{ background: var(--cyan); box-shadow: 0 0 10px rgba(114, 184, 212, 0.55); }}
.active-gold .wbar {{ background: rgba(223, 177, 100, 0.34); }}
.active-gold .wbar.passed {{ background: var(--gold); box-shadow: 0 0 10px rgba(223, 177, 100, 0.55); }}

.au-right {{
  border-radius: 18px;
  padding: 26px 30px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}}
.au-right-title {{
  font-family: var(--font-serif);
  font-size: 32px;
  font-weight: 700;
  color: var(--gold-bright);
  padding-bottom: 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}}

/* ================= 5. TAKEAWAY CARD ================= */
.tk-wrap {{
  height: 100%;
  padding: 8px 48px 10px 48px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}}
.tk-head {{
  position: relative;
  padding-bottom: 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}}
.tk-head::after {{
  content: "";
  position: absolute;
  bottom: -1px;
  left: 0;
  width: 180px;
  height: 2px;
  background: linear-gradient(90deg, var(--gold) 0%, transparent 100%);
}}
.tk-head h1 {{
  font-family: var(--font-serif);
  font-size: 48px;
  font-weight: 700;
  color: var(--text-pri);
  letter-spacing: 0.025em;
}}
.tk-head p {{
  font-size: 23px;
  color: var(--text-sec);
  margin-top: 8px;
  letter-spacing: 0.03em;
}}
.tk-list {{
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 14px;
}}
.tk-row {{
  position: relative;
  flex: 1;
  border-radius: 14px;
  padding: 0 34px;
  background: rgba(18, 20, 26, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.045);
  display: flex;
  align-items: center;
  gap: 32px;
}}
.tk-row.active {{
  background: linear-gradient(95deg, rgba(38, 32, 22, 0.90) 0%, rgba(20, 22, 30, 0.88) 100%);
  border: 1px solid rgba(223, 177, 100, 0.45);
  box-shadow: 0 16px 38px rgba(0, 0, 0, 0.40), inset 0 1px 0 rgba(243, 209, 146, 0.20);
}}
.tk-row.active::before {{
  content: "";
  position: absolute;
  left: 0;
  top: 18px;
  bottom: 18px;
  width: 3px;
  border-radius: 3px;
  background: linear-gradient(180deg, transparent 0%, var(--gold) 25%, var(--gold) 75%, transparent 100%);
}}
.tk-num {{
  font-family: var(--font-mono);
  font-size: 42px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.18);
  min-width: 68px;
}}
.tk-row.active .tk-num {{ color: var(--gold-bright); }}
.tk-text h2 {{
  font-family: var(--font-serif);
  font-size: 32px;
  font-weight: 700;
  color: var(--text-pri);
  margin-bottom: 6px;
  letter-spacing: 0.015em;
}}
.tk-text p {{
  font-size: 24px;
  color: var(--text-sec);
}}
.tk-row.active .tk-text p {{ color: #E5E0D5; }}
/* ================= 6. TITLE OVERVIEW ================= */
.to-wrap {{
  height: 100%;
  padding: 26px 64px 16px 64px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.to-kicker {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.14em;
  color: var(--gold);
  background: rgba(223, 177, 100, 0.12);
  border: 1px solid rgba(223, 177, 100, 0.35);
  padding: 6px 18px;
  border-radius: 999px;
  width: fit-content;
  margin-bottom: 22px;
}}
.to-h1 {{
  font-family: var(--font-serif);
  font-size: 74px;
  font-weight: 700;
  letter-spacing: 0.025em;
  color: var(--text-pri);
  line-height: 1.15;
  margin-bottom: 18px;
}}
.to-sub {{
  font-size: 29px;
  color: var(--text-sec);
  letter-spacing: 0.02em;
  padding-bottom: 24px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  position: relative;
}}
.to-sub::after {{
  content: "";
  position: absolute;
  left: 0;
  bottom: -1px;
  width: 240px;
  height: 2px;
  background: linear-gradient(90deg, var(--gold) 0%, transparent 100%);
}}
.to-metrics {{
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 26px;
  margin: 24px 0;
}}
.to-mcard {{
  position: relative;
  border-radius: 16px;
  padding: 28px 30px;
  background: rgba(18, 20, 26, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.07);
  box-shadow: 0 18px 42px rgba(0, 0, 0, 0.4), inset 0 1px 0 rgba(255, 255, 255, 0.10);
}}
.to-mcard::before {{
  content: "";
  position: absolute;
  top: 0;
  left: 30px;
  width: 56px;
  height: 3px;
  border-radius: 2px;
  background: var(--m-acc, var(--gold));
}}
.to-mval {{
  font-family: var(--font-mono);
  font-size: 62px;
  font-weight: 700;
  color: var(--m-acc, var(--gold));
  line-height: 1.1;
  margin-bottom: 12px;
}}
.to-mlbl {{
  font-size: 23px;
  color: var(--text-sec);
}}
.to-banners {{
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.to-banner {{
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 18px 24px;
  border-radius: 14px;
  background: rgba(18, 21, 28, 0.80);
  border: 1px solid rgba(114, 184, 212, 0.28);
}}
.to-banner.warn {{
  border-color: rgba(223, 177, 100, 0.28);
  background: rgba(20, 19, 17, 0.82);
}}
.to-btag {{
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 600;
  color: var(--cyan);
  background: var(--cyan-soft);
  padding: 5px 14px;
  border-radius: 999px;
  white-space: nowrap;
}}
.to-banner.warn .to-btag {{
  color: var(--gold);
  background: var(--gold-soft);
}}
.to-btxt {{
  font-size: 22px;
  line-height: 1.48;
  color: #E2E0DA;
}}

/* ================= 7. CINEMA WATCH TOP OVERLAY ================= */
.cw-overlay {{
  width: 1920px;
  height: 92px;
  padding: 0 36px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: linear-gradient(180deg, rgba(7, 8, 11, 0.96) 0%, rgba(7, 8, 11, 0.86) 100%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  position: relative;
}}
.cw-left {{
  display: flex;
  align-items: center;
  gap: 18px;
  min-width: 0;
  flex: 1;
  margin-right: 24px;
}}
.cw-chip {{
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--gold-bright);
  background: rgba(223, 177, 100, 0.14);
  border: 1px solid rgba(223, 177, 100, 0.42);
  padding: 6px 16px;
  border-radius: 999px;
  white-space: nowrap;
}}
.cw-q {{
  font-size: 23px;
  font-weight: 500;
  color: var(--text-pri);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
"""


def _reticles_html() -> str:
    return (
        '<div class="reticle tl"></div><div class="reticle tr"></div>'
        '<div class="reticle bl"></div><div class="reticle br"></div>'
    )


def _shell_html(
    spec: dict,
    chapter: str,
    cur_s: float,
    total_s: float,
    body_html: str,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    bb = spec.get("brandBadge") or {}
    brand_text = bb.get("text") or DEFAULT_BRAND_TEXT
    logo_uri = _file_data_uri(bb.get("logoPath") or DEFAULT_BRAND_LOGO)
    amb_uri = _file_data_uri(ambient_path)
    pct = min(100.0, max(0.0, (cur_s / max(1e-3, total_s)) * 100.0))
    tc = f"{int(cur_s // 60):02d}:{int(cur_s % 60):02d} / {int(total_s // 60):02d}:{int(total_s % 60):02d}"
    amb_div = f'<div class="ambient-bg" style="background-image:url(\'{amb_uri}\')"></div>' if amb_uri else ""
    logo_img = f'<img src="{logo_uri}" alt="">' if logo_uri else ""
    sub_div = f'<div class="subtitle-wrap"><div class="subtitle-text">{_esc(subtitle)}</div></div>' if subtitle else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>{BASE_CSS}</style>
</head>
<body>
<div class="stage">
  {amb_div}
  <div class="vignette"></div>
  <div class="film-grain"></div>
  <header class="topbar">
    <div class="topbar-progress" style="width:{pct:.2f}%"></div>
    <div class="topbar-left">
      <span class="ep-tag">{_esc(spec.get('episodeCode', 'EP01'))}</span>
      <span class="top-divider"></span>
      <span class="chapter-title">{_esc(chapter)}</span>
    </div>
    <div class="topbar-right">
      <span class="timecode">{tc}</span>
      <div class="brand-pill">{logo_img}<span>{_esc(brand_text)}</span></div>
    </div>
  </header>
  <main class="main">{body_html}</main>
  {sub_div}
</div>
</body>
</html>"""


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
    refs_html = f'<div class="dn-refs"><span class="dn-refs-lbl">ASSETS</span>{"".join(ref_chips)}</div>' if ref_chips else ""

    if not director_note:
        nar = (cue.get("narration") or "").strip()
        director_note = nar[:92] + ("…" if len(nar) > 92 else "")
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
            <div class="acc-expanded">
              <div class="acc-exp-header">
                <span class="acc-exp-tag">{_esc(blk['tag'])}</span>
                <span class="acc-exp-pill">PART 0{idx}</span>
              </div>
              <div class="prompt-body{dense_cls}">{rich}</div>
            </div>""")
        else:
            acc_items.append(f"""
            <div class="acc-collapsed">
              <span class="acc-tag">{_esc(blk['tag'])}</span>
              <span class="acc-status">0{idx} / 0{len(blocks)}</span>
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
        <div class="director-note">
          <div>
            <div class="dn-kicker">DIRECTOR'S NOTE · 导演批注</div>
            <div class="dn-headline">{_esc(director_headline)}</div>
            <div class="dn-body">{_esc(director_note)}</div>
          </div>
          {refs_html}
        </div>
      </div>
      <div class="sp-right glass-panel">
        <div class="sp-right-head">
          <span class="sp-right-title">{_esc(seg.get('promptTitle', '分镜提示词精读'))}</span>
          <span class="sp-right-meta">SCRIPT DECONSTRUCTION · 0{active_num} / 0{len(blocks)}</span>
        </div>
        <div class="accordion-list">
          {''.join(acc_items)}
        </div>
      </div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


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
        u1, u2 = _file_data_uri(p1), _file_data_uri(p2)
        if u1 and u2:
            imgs_html = f'<div class="asset-imgs"><div class="asset-img-box"><img src="{u1}"></div><div class="asset-img-box"><img src="{u2}"></div></div>'
        else:
            imgs_html = f'<div class="asset-imgs single"><div class="asset-img-box"><img src="{u1}"></div></div>'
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
        <div class="ab-detail">
          <div class="ab-detail-title">{_esc(act.get('title', ''))}</div>
          <div>
            <div class="ab-field-lbl">ROLE · 核心分工</div>
            <div class="ab-field-val">{_esc(act.get('role', ''))}</div>
          </div>
          <div>
            <div class="ab-field-lbl tip">CRAFT · 实战细节与避坑</div>
            <div class="ab-field-val sec">{_esc(act.get('detail', ''))}</div>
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
        f'<div class="cmp-bullet"><div class="cmp-bullet-head">{_esc(b["head"])}</div><div class="cmp-bullet-body">{_esc(b["body"])}</div></div>'
        for b in seg.get("sideBullets", [])
    )
    body = f"""
    <div class="cmp-grid">
      <div class="cmp-left">
        <div class="cmp-mon-wrap rose">
          <div class="cmp-mon-bar">
            <div class="cmp-mon-bar-left">
              <span class="status-chip rose">{_esc(seg.get('topStatus', 'TAKE A'))}</span>
              <span class="cmp-mon-lbl">{_esc(seg.get('topLabel', ''))}</span>
            </div>
            <span class="cmp-tc">{float(cue.get('topStart', 0.0)):04.1f}s</span>
          </div>
          <div class="cmp-mon-img" data-slot="top">{f'<img src="{top_uri}" alt="">' if top_uri else ''}{_reticles_html()}</div>
        </div>
        <div class="cmp-mon-wrap emerald">
          <div class="cmp-mon-bar">
            <div class="cmp-mon-bar-left">
              <span class="status-chip emerald">{_esc(seg.get('bottomStatus', 'TAKE B'))}</span>
              <span class="cmp-mon-lbl">{_esc(seg.get('bottomLabel', ''))}</span>
            </div>
            <span class="cmp-tc">{float(cue.get('bottomStart', 0.0)):04.1f}s</span>
          </div>
          <div class="cmp-mon-img" data-slot="bot">{f'<img src="{bot_uri}" alt="">' if bot_uri else ''}{_reticles_html()}</div>
        </div>
      </div>
      <div class="cmp-right glass-panel">
        <div class="cmp-side-title">{_esc(seg.get('sideTitle', '对照拆解'))}</div>
        {bullets_html}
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
            <div class="acc-expanded">
              <div class="acc-exp-header">
                <span class="acc-exp-tag">{_esc(n['tag'])}</span>
                <span class="acc-exp-pill">TRACK 0{idx}</span>
              </div>
              <div class="prompt-body dense">{_esc(n['body'])}</div>
            </div>""")
        else:
            notes_html.append(f"""
            <div class="acc-collapsed">
              <span class="acc-tag">{_esc(n['tag'])}</span>
              <span class="acc-status">0{idx} / 0{len(notes)}</span>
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
        <div class="wave-panel glass-panel">
          <div class="wave-track {'active-cyan' if is_raw else ''}">
            <div class="wave-title">{_esc(seg.get('rawTrackTitle', '轨道 A · 模型直出干声（0 配乐）'))}</div>
            <div class="wave-bars" data-wave="raw">{bars_html(raw_wave, is_raw)}</div>
          </div>
          <div class="wave-track {'' if is_raw else 'active-gold'}">
            <div class="wave-title">{_esc(seg.get('finalTrackTitle', '轨道 B · 终剪成片混音'))}</div>
            <div class="wave-bars" data-wave="final">{bars_html(final_wave, not is_raw)}</div>
          </div>
        </div>
      </div>
      <div class="au-right glass-panel">
        <div class="au-right-title">{_esc(seg.get('notesTitle', '声音与配乐拆解'))}</div>
        {''.join(notes_html)}
      </div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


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
        <div class="tk-row{cls}">
          <div class="tk-num">{_esc(r['num'])}</div>
          <div class="tk-text">
            <h2>{_esc(r['title'])}</h2>
            <p>{_esc(r['desc'])}</p>
          </div>
        </div>""")
    body = f"""
    <div class="tk-wrap">
      <div class="tk-head">
        <h1>{_esc(seg.get('headline', ''))}</h1>
        <p>{_esc(seg.get('subheadline', ''))}</p>
      </div>
      <div class="tk-list">{''.join(rows)}</div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def build_kinetic_intro_chrome_html(spec: dict, seg: dict) -> str:
    """Transparent RGBA top HUD + cinema directional scrim for the live sizzle-reel intro."""
    bb = spec.get("brandBadge") or {}
    brand_text = bb.get("text") or DEFAULT_BRAND_TEXT
    logo_uri = _file_data_uri(bb.get("logoPath") or DEFAULT_BRAND_LOGO)
    logo_img = f'<img src="{logo_uri}" alt="">' if logo_uri else ""
    ep_code = spec.get("episodeCode", "")
    disclaimer = seg.get("disclaimer")
    if disclaimer is None and seg.get("showDisclaimer", True):
        disclaimer = "基于原作者公开成片与公开画布整理 · 仅作 AI 影视视听与工作流交流学习，原素材版权归原作者所有"
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{BASE_CSS}
html, body {{
  width: 1920px; height: 1080px; background: transparent !important; overflow: hidden;
}}
.ki-scrim {{
  position: absolute; inset: 0;
  background:
    radial-gradient(ellipse 82% 72% at 72% 38%, rgba(7, 8, 12, 0.04) 0%, rgba(7, 8, 12, 0.56) 64%, rgba(5, 6, 9, 0.88) 100%),
    linear-gradient(90deg, rgba(6, 7, 11, 0.86) 0%, rgba(6, 7, 11, 0.56) 38%, rgba(6, 7, 11, 0.14) 68%, rgba(6, 7, 11, 0.28) 100%),
    linear-gradient(180deg, rgba(5, 6, 10, 0.72) 0%, rgba(5, 6, 10, 0.0) 18%, rgba(5, 6, 10, 0.0) 58%, rgba(5, 6, 10, 0.92) 96%, rgba(5, 6, 10, 0.98) 100%);
}}
.ki-frame {{
  position: absolute;
  inset: 22px 28px 22px 28px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: 10px;
  pointer-events: none;
}}
.ki-corner {{
  position: absolute; width: 26px; height: 26px;
  border-color: rgba(223, 177, 100, 0.72);
  border-style: solid; border-width: 0;
}}
.ki-corner.tl {{ top: 20px; left: 26px; border-top-width: 2px; border-left-width: 2px; }}
.ki-corner.tr {{ top: 20px; right: 26px; border-top-width: 2px; border-right-width: 2px; }}
.ki-corner.bl {{ bottom: 20px; left: 26px; border-bottom-width: 2px; border-left-width: 2px; }}
.ki-corner.br {{ bottom: 20px; right: 26px; border-bottom-width: 2px; border-right-width: 2px; }}
.ki-top {{
  position: absolute; top: 36px; left: 54px; right: 54px;
  display: flex; align-items: center; justify-content: space-between;
}}
.ki-top-left {{
  display: flex; align-items: center; gap: 16px;
}}
.ki-ep-badge {{
  font-family: var(--font-mono); font-size: 16px; font-weight: 700;
  letter-spacing: 0.14em; color: #0B0D12;
  background: linear-gradient(135deg, #F5D594 0%, #D9A452 100%);
  padding: 5px 14px; border-radius: 5px;
  box-shadow: 0 4px 18px rgba(223, 177, 100, 0.36);
}}
.ki-live-slot {{
  width: 470px; height: 34px;
}}
.ki-disc {{
  position: absolute; left: 56px; bottom: 108px;
  font-size: 15px; font-weight: 400; letter-spacing: 0.04em;
  color: rgba(212, 216, 226, 0.56);
  text-shadow: 0 2px 10px rgba(0, 0, 0, 0.9);
}}
</style></head>
<body>
  <div class="ki-scrim"></div>
  <div class="ki-frame"></div>
  <div class="ki-corner tl"></div><div class="ki-corner tr"></div>
  <div class="ki-corner bl"></div><div class="ki-corner br"></div>
  <div class="ki-top">
    <div class="ki-top-left">
      <span class="ki-ep-badge">{_esc(ep_code or 'FILM STUDY')}</span>
      <div class="ki-live-slot" data-slot="hud_live"></div>
    </div>
    <div class="brand-pill">{logo_img}<span>{_esc(brand_text)}</span></div>
  </div>
  <div class="ki-disc">{_esc(disclaimer or '')}</div>
</body></html>"""


def build_kinetic_intro_hero_html(spec: dict, seg: dict) -> str:
    """Transparent RGBA monumental cinema main-title lockup for Cue 1 (slides & fades over live montage)."""
    badge = seg.get("badge") or "FILM STUDY MASTERCLASS · 双源深度拉片"
    headline = seg.get("headline") or seg.get("heroTitle") or spec.get("title", "")
    accent_tag = seg.get("heroTag") or "第 1 集 · 全画布 69 节点实测拆解"
    sub = seg.get("subheadline") or seg.get("heroSubtitle") or ""
    hook_chips = seg.get("hookChips") or [
        "Seedance 2.5 主力 30s 长镜",
        "16 张资产卡零漏讲",
        "5 组废片 & 彩蛋 AB 揭秘",
    ]
    chips_html = "".join(
        f'<span class="kh-chip"><span class="kh-dot"></span>{_esc(ch)}</span>'
        for ch in hook_chips
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{BASE_CSS}
html, body {{
  width: 1920px; height: 1080px; background: transparent !important; overflow: hidden;
}}
.kh-wrap {{
  position: absolute;
  left: 72px; top: 270px; width: 1120px;
  display: flex; flex-direction: column; gap: 22px;
}}
.kh-kicker {{
  display: inline-flex; align-items: center; gap: 10px;
  align-self: flex-start;
  font-family: var(--font-mono); font-size: 16px; font-weight: 600;
  letter-spacing: 0.16em; color: var(--gold-bright);
  padding: 7px 18px; border-radius: 999px;
  background: rgba(16, 18, 26, 0.72);
  border: 1px solid rgba(223, 177, 100, 0.48);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
}}
.kh-kdot {{
  width: 8px; height: 8px; border-radius: 50%;
  background: #F4C469; box-shadow: 0 0 12px #F4C469;
}}
.kh-h1 {{
  font-family: var(--font-serif);
  font-size: 84px; font-weight: 700; line-height: 1.08;
  letter-spacing: 0.03em;
  color: #FAF6EE;
  text-shadow: 0 10px 38px rgba(0, 0, 0, 0.82), 0 2px 6px rgba(0, 0, 0, 0.9);
}}
.kh-tag-row {{
  display: flex; align-items: center; gap: 18px;
}}
.kh-gold-tag {{
  font-size: 28px; font-weight: 700; letter-spacing: 0.06em;
  color: #101218;
  background: linear-gradient(135deg, #F8DC9E 0%, #DFB164 55%, #C8923E 100%);
  padding: 7px 22px; border-radius: 8px;
  box-shadow: 0 10px 30px rgba(223, 177, 100, 0.34);
}}
.kh-sub {{
  font-size: 26px; font-weight: 500; line-height: 1.45;
  color: rgba(244, 241, 234, 0.90);
  text-shadow: 0 4px 18px rgba(0, 0, 0, 0.85);
  max-width: 980px;
}}
.kh-rule {{
  width: 680px; height: 3px; border-radius: 2px;
  background: linear-gradient(90deg, rgba(243, 209, 146, 0.95) 0%, rgba(223, 177, 100, 0.35) 68%, transparent 100%);
}}
.kh-chips {{
  display: flex; flex-wrap: wrap; gap: 14px; margin-top: 6px;
}}
.kh-chip {{
  display: inline-flex; align-items: center; gap: 9px;
  font-size: 20px; font-weight: 500; color: #F4F1EA;
  padding: 9px 18px; border-radius: 10px;
  background: rgba(14, 17, 24, 0.68);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.12);
}}
.kh-dot {{
  width: 7px; height: 7px; border-radius: 50%;
  background: #72B8D4; box-shadow: 0 0 8px #72B8D4;
}}
</style></head>
<body>
  <div class="kh-wrap">
    <div class="kh-kicker"><span class="kh-kdot"></span>{_esc(badge)}</div>
    <h1 class="kh-h1">{_esc(headline)}</h1>
    <div class="kh-tag-row"><span class="kh-gold-tag">{_esc(accent_tag)}</span></div>
    <div class="kh-rule" data-slot="gold_rule"></div>
    <div class="kh-sub">{_esc(sub)}</div>
    <div class="kh-chips">{chips_html}</div>
  </div>
</body></html>"""


def build_kinetic_intro_specs_html(spec: dict, seg: dict, active_idx: int = 0) -> str:
    """Transparent RGBA translucent frosted-glass HUD telemetry deck for Cue 2 (sequential spotlight over live video)."""
    headline = seg.get("headline") or seg.get("heroTitle") or spec.get("title", "")
    metrics = seg.get("metrics", [])
    acc_map = {
        "amber": "#F3D192",
        "cyan": "#7AD0EE",
        "emerald": "#73DCAD",
        "rose": "#F08A98",
        "blue": "#8BB8F5",
    }
    default_accents = ["amber", "cyan", "emerald", "rose"]
    cards_html = []
    for idx, m in enumerate(metrics):
        acc = acc_map.get(m.get("accent", default_accents[idx % len(default_accents)]), "#F3D192")
        cls = " active" if idx == active_idx else ""
        note = m.get("note", "")
        cards_html.append(f"""
        <div class="ks-card{cls}" style="--acc:{acc}">
          <div class="ks-top-bar"></div>
          <div class="ks-head-row">
            <span class="ks-idx">SPEC 0{idx+1}</span>
            <span class="ks-lbl">{_esc(m.get('label', ''))}</span>
          </div>
          <div class="ks-val">{_esc(m.get('value', ''))}</div>
          <div class="ks-note">{_esc(note)}</div>
        </div>""")

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{BASE_CSS}
html, body {{
  width: 1920px; height: 1080px; background: transparent !important; overflow: hidden;
}}
.ks-header {{
  position: absolute; left: 72px; top: 122px;
  display: flex; flex-direction: column; gap: 10px;
}}
.ks-kicker {{
  font-family: var(--font-mono); font-size: 16px; font-weight: 600;
  letter-spacing: 0.16em; color: var(--gold-bright);
}}
.ks-title {{
  font-family: var(--font-serif); font-size: 46px; font-weight: 700;
  color: #FAF6EE; letter-spacing: 0.03em;
  text-shadow: 0 6px 24px rgba(0, 0, 0, 0.88);
}}
.ks-rule {{
  width: 440px; height: 2px;
  background: linear-gradient(90deg, rgba(243, 209, 146, 0.9) 0%, transparent 100%);
}}
.ks-deck {{
  position: absolute;
  left: 64px; right: 64px; bottom: 152px;
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 22px;
}}
.ks-card {{
  position: relative; overflow: hidden;
  border-radius: 16px; padding: 24px 24px 22px 24px;
  background: rgba(11, 14, 21, 0.68);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.56), inset 0 1px 0 rgba(255, 255, 255, 0.10);
  transition: none;
}}
.ks-card.active {{
  background: linear-gradient(155deg, rgba(28, 24, 18, 0.88) 0%, rgba(14, 17, 26, 0.86) 100%);
  border-color: var(--acc);
  transform: translateY(-10px);
  box-shadow: 0 26px 56px rgba(0, 0, 0, 0.72), 0 0 28px rgba(223, 177, 100, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.22);
}}
.ks-top-bar {{
  position: absolute; top: 0; left: 0; right: 0; height: 3px;
  background: var(--acc); opacity: 0.35;
}}
.ks-card.active .ks-top-bar {{
  height: 4px; opacity: 1.0;
  box-shadow: 0 0 16px var(--acc);
}}
.ks-head-row {{
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 12px;
}}
.ks-idx {{
  font-family: var(--font-mono); font-size: 14px; font-weight: 700;
  letter-spacing: 0.14em; color: var(--acc);
}}
.ks-lbl {{
  font-size: 17px; font-weight: 500; color: rgba(235, 238, 246, 0.82);
}}
.ks-val {{
  font-family: var(--font-mono); font-size: 40px; font-weight: 700;
  color: #FAF6EE; letter-spacing: -0.01em; line-height: 1.15;
  margin-bottom: 10px;
}}
.ks-card.active .ks-val {{
  color: var(--acc);
  text-shadow: 0 0 22px rgba(243, 209, 146, 0.28);
}}
.ks-note {{
  font-size: 18px; font-weight: 400; line-height: 1.4;
  color: rgba(214, 219, 230, 0.82);
}}
.ks-card.active .ks-note {{
  color: #F4F1EA;
}}
</style></head>
<body>
  <div class="ks-header">
    <div class="ks-kicker">TECHNICAL TELEMETRY · 画布底层 69 节点实测参数</div>
    <div class="ks-title">{_esc(headline)}</div>
    <div class="ks-rule" data-slot="gold_rule"></div>
  </div>
  <div class="ks-deck">{''.join(cards_html)}</div>
</body></html>"""


def build_title_overview_html(
    spec: dict,
    seg: dict,
    cur_s: float,
    total_s: float,
    subtitle: str = "",
    ambient_path: str | None = None,
) -> str:
    acc_map = {
        "amber": "#DFB164",
        "cyan": "#72B8D4",
        "emerald": "#67C09C",
        "rose": "#D9727F",
        "blue": "#7AA8E8",
    }
    metrics = seg.get("metrics", [])
    m_html = "".join(
        f'<div class="to-mcard" style="--m-acc:{acc_map.get(m.get("accent", "amber"), "#DFB164")}">'
        f'<div class="to-mval">{_esc(m["value"])}</div>'
        f'<div class="to-mlbl">{_esc(m["label"])}</div></div>'
        for m in metrics
    )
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
        <div class="to-kicker">{_esc(seg.get('badge', 'FILM STUDY LAB'))}</div>
        <h1 class="to-h1">{_esc(seg.get('headline', ''))}</h1>
        <div class="to-sub">{_esc(seg.get('subheadline', ''))}</div>
      </div>
      <div class="to-metrics">{m_html}</div>
      <div class="to-banners">{fn_html}{dc_html}</div>
    </div>"""
    return _shell_html(spec, seg["chapterLabel"], cur_s, total_s, body, subtitle=subtitle, ambient_path=ambient_path)


def build_cinema_watch_topbar_html(spec: dict, seg: dict, cur_s: float, total_s: float) -> str:
    bb = spec.get("brandBadge") or {}
    brand_text = bb.get("text") or DEFAULT_BRAND_TEXT
    logo_uri = _file_data_uri(bb.get("logoPath") or DEFAULT_BRAND_LOGO)
    logo_img = f'<img src="{logo_uri}" alt="">' if logo_uri else ""
    pct = min(100.0, max(0.0, (cur_s / max(1e-3, total_s)) * 100.0))
    q = seg.get("questionBanner", "")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{BASE_CSS}
html, body {{ width: 1920px; height: 92px; background: transparent; }}
</style></head>
<body>
<div class="cw-overlay">
  <div class="topbar-progress" style="width:{pct:.2f}%"></div>
  <div class="cw-left">
    <span class="cw-chip">{_esc(seg.get('chapterLabel', ''))}</span>
    <span class="cw-q">{_esc(q)}</span>
  </div>
  <div class="brand-pill">{logo_img}<span>{_esc(brand_text)}</span></div>
</div>
</body></html>"""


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
