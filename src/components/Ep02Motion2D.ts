export const WIDTH = 1440;
export const HEIGHT = 1920;
export const FPS = 30;

// Exact 30fps frame counts locked to audio/tts_v7_motion2d/tts_manifest.json
export const motionScenes = [
  { id: "m01_hook_prompt_fail", label: "01 开场钩子与先词后图反例", frames: 612 },
  { id: "m02_formula_prompt_result", label: "02 四段公式先词后图拆解", frames: 766 },
  { id: "m03_model_choice", label: "03 同词跨模型对照", frames: 432 },
  { id: "m04a_card", label: "04A 章节场记板03", frames: 26 },
  { id: "m04b_fail2_i2i", label: "04B 五轮叠改链+双图融合+单步光影", frames: 698 },
  { id: "m05b_cheatsheet_outro", label: "05B 截图速查卡与收口", frames: 257 },
] as const;

export type Ep02MotionId = typeof motionScenes[number]["id"];

const FONT = '"PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif';
const FONT_MONO = '"SF Mono", Menlo, monospace';

// 兜导AIGC Original Palette: Warm Espresso Charcoal Softbox + Clapperboard Red + Caramel Gold + Cobalt + Jade
const C = {
  bgDeep: "#141218",
  bgGlowWarm: "rgba(92, 68, 48, 0.34)",
  bgGlowCobalt: "rgba(38, 62, 108, 0.22)",
  panelDark: "rgba(26, 24, 34, 0.92)",
  panelBorder: "rgba(226, 158, 84, 0.36)",
  slateNavy: "#182032",
  red: "#DC3830",
  redSoft: "rgba(220, 56, 48, 0.16)",
  gold: "#E29E54",
  goldLight: "#F5D0A2",
  cobalt: "#3B82F6",
  jade: "#22C58B",
  jadeSoft: "rgba(34, 197, 139, 0.16)",
  ivory: "#F6EFE2",
  muted: "#B5ACA0",
  ink: "#221A14",
};

const ASSET_MAP: Record<string, string> = {
  capy: "ep02-face-studio/samples/capybara-icon.png",
  plastic: "ep02-video/bad_cases/bad_case_01_candB_ai_plastic.png",
  moire: "ep02-video/bad_cases/bad_case_01_candA_subtle_moire.png",
  neon: "ep02-video/bad_cases/bad_case_02_overedit_v02.png",
  vface: "ep02-face-studio/samples/f-vface.png",
  fsquare: "ep02-face-studio/samples/f-square.png",
  ffox: "ep02-face-studio/samples/f-fox.png",
  fcat: "ep02-face-studio/samples/f-cat.png",
  fhk: "ep02-face-studio/samples/f-hk.png",
  mceo: "ep02-face-studio/samples/m-ceo.png",
  mvillain: "ep02-face-studio/samples/m-villain.png",
  backlight: "ep02-face-studio/samples/lights/f-vface-backlight.png",
  cinema: "ep02-face-studio/samples/lights/f-vface-cinema.png",
  butterfly: "ep02-face-studio/samples/lights/f-vface-butterfly.png",
  rim: "ep02-face-studio/samples/lights/f-vface-rim.png",
};

type ImgMap = Record<string, HTMLImageElement>;

function clamp01(v: number) { return Math.max(0, Math.min(1, v)); }
function easeOutCubic(t: number) { const c = clamp01(t); return 1 - Math.pow(1 - c, 3); }
function easeOutExpo(t: number) { const c = clamp01(t); return c === 1 ? 1 : 1 - Math.pow(2, -10 * c); }
function easeOutBack(t: number) {
  const c = clamp01(t); const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}
function snap(t: number, at: number, dur = 0.28) { return easeOutExpo((t - at) / dur); }
function pop(t: number, at: number, dur = 0.30) { return easeOutBack((t - at) / dur); }

// --- SHARED DRAWING PRIMITIVES ---
function drawSoftboxBg(ctx: CanvasRenderingContext2D, t: number) {
  ctx.fillStyle = C.bgDeep;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Warm softbox spotlight from upper-left + subtle cobalt studio rim bottom-right
  const g1 = ctx.createRadialGradient(WIDTH * 0.32 + Math.sin(t * 0.4) * 40, HEIGHT * 0.26, 60, WIDTH * 0.4, HEIGHT * 0.3, 1180);
  g1.addColorStop(0, C.bgGlowWarm);
  g1.addColorStop(1, "rgba(20, 18, 24, 0)");
  ctx.fillStyle = g1;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  const g2 = ctx.createRadialGradient(WIDTH * 0.85, HEIGHT * 0.78, 40, WIDTH * 0.8, HEIGHT * 0.78, 920);
  g2.addColorStop(0, C.bgGlowCobalt);
  g2.addColorStop(1, "rgba(20, 18, 24, 0)");
  ctx.fillStyle = g2;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Subtle architectural studio hairline grid (4% opacity — crisp, zero bitrate noise)
  ctx.save();
  ctx.strokeStyle = "rgba(246, 239, 226, 0.035)";
  ctx.lineWidth = 1.5;
  for (let x = 120; x < WIDTH; x += 180) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, HEIGHT); ctx.stroke();
  }
  for (let y = 160; y < HEIGHT; y += 180) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(WIDTH, y); ctx.stroke();
  }
  ctx.restore();
}

function drawBrandHeader(ctx: CanvasRenderingContext2D, imgs: ImgMap, rightText = "EP02 · AI选脸指南") {
  ctx.save();
  // Top-left mini Capybara + 兜导AIGC
  const capy = imgs.capy;
  if (capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(64, 52, 48, 48, 13); ctx.clip();
    ctx.drawImage(capy, 64, 52, 48, 48);
    ctx.restore();
    ctx.strokeStyle = "rgba(226, 158, 84, 0.7)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(64, 52, 48, 48, 13); ctx.stroke();
  }
  ctx.font = `700 28px ${FONT}`;
  ctx.fillStyle = "rgba(246, 239, 226, 0.88)";
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText("兜导AIGC", 126, 77);

  ctx.textAlign = "right";
  ctx.font = `600 26px ${FONT_MONO}`;
  ctx.fillStyle = "rgba(226, 158, 84, 0.82)";
  ctx.fillText(rightText, WIDTH - 64, 77);
  ctx.restore();
}

function drawHeadline(ctx: CanvasRenderingContext2D, title: string, accentWord?: string, y = 178, alpha = 1) {
  ctx.save();
  ctx.globalAlpha = clamp01(alpha);
  ctx.font = `800 58px ${FONT}`;
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  if (accentWord && title.includes(accentWord)) {
    const idx = title.indexOf(accentWord);
    const before = title.slice(0, idx);
    const after = title.slice(idx + accentWord.length);
    let x = 68;
    ctx.fillStyle = C.ivory; ctx.fillText(before, x, y);
    x += ctx.measureText(before).width;
    ctx.fillStyle = C.gold; ctx.fillText(accentWord, x, y);
    x += ctx.measureText(accentWord).width;
    ctx.fillStyle = C.ivory; ctx.fillText(after, x, y);
  } else {
    ctx.fillStyle = C.ivory;
    ctx.fillText(title, 68, y);
  }
  ctx.restore();
}

function drawImageCover(
  ctx: CanvasRenderingContext2D, img: HTMLImageElement,
  x: number, y: number, w: number, h: number,
  radius = 22, border?: string, borderW = 3.5, focusY = 0.22, zoom = 1.0,
  filter?: string,
) {
  ctx.save();
  ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.clip();
  if (filter) ctx.filter = filter;
  const ir = img.width / img.height;
  const tr = w / h;
  let sw = img.width, sh = img.height;
  if (ir > tr) sw = img.height * tr; else sh = img.width / tr;
  sw /= zoom; sh /= zoom;
  const sx = (img.width - sw) * 0.5;
  const sy = clamp01(focusY) * (img.height - sh);
  ctx.drawImage(img, sx, sy, sw, sh, x, y, w, h);
  ctx.filter = "none";
  ctx.restore();
  if (border) {
    ctx.save();
    ctx.strokeStyle = border; ctx.lineWidth = borderW;
    ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.stroke();
    ctx.restore();
  }
}

function drawPill(ctx: CanvasRenderingContext2D, cx: number, cy: number, text: string, bg: string, fg: string, fontSize = 30, padX = 28) {
  ctx.save();
  ctx.font = `700 ${fontSize}px ${FONT}`;
  const tw = ctx.measureText(text).width;
  const w = tw + padX * 2, h = fontSize + 24;
  ctx.beginPath(); ctx.roundRect(cx - w / 2, cy - h / 2, w, h, 14);
  ctx.fillStyle = bg; ctx.fill();
  ctx.fillStyle = fg; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(text, cx, cy + 1);
  ctx.restore();
}

function drawPromptTerminal(
  ctx: CanvasRenderingContext2D,
  x: number, y: number, w: number, h: number,
  tag: string, lines: string[],
  charProgress: number,
  borderColor = C.panelBorder,
  tagColor = C.gold,
  strikeProgress = 0,
  highlightWords: string[] = [],
) {
  ctx.save();
  ctx.beginPath(); ctx.roundRect(x, y, w, h, 24);
  ctx.fillStyle = C.panelDark; ctx.fill();
  ctx.strokeStyle = borderColor; ctx.lineWidth = 3; ctx.stroke();

  // Header strip
  ctx.fillStyle = "rgba(255,255,255,0.04)";
  ctx.beginPath(); ctx.roundRect(x + 2, y + 2, w - 4, 58, [22, 22, 0, 0]); ctx.fill();
  // Traffic dots (subtle studio console vibe)
  ["#DC3830", "#E29E54", "#22C58B"].forEach((col, i) => {
    ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x + 34 + i * 24, y + 31, 6.5, 0, Math.PI * 2); ctx.fill();
  });
  ctx.font = `700 26px ${FONT}`; ctx.fillStyle = tagColor;
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText(tag, x + 114, y + 31);

  // Typed text
  const fullLen = lines.join("").length;
  let rem = Math.floor(fullLen * clamp01(charProgress));
  ctx.font = `700 38px ${FONT}`;
  lines.forEach((line, idx) => {
    const shown = line.slice(0, Math.max(0, rem));
    rem -= line.length;
    const ly = y + 106 + idx * 58;
    // Draw with optional highlight words
    let cx = x + 38;
    if (highlightWords.length > 0 && shown.length > 0) {
      let rest = shown;
      while (rest.length > 0) {
        let hitWord = ""; let hitPos = rest.length;
        for (const hw of highlightWords) {
          const p = rest.indexOf(hw);
          if (p !== -1 && p < hitPos) { hitPos = p; hitWord = hw; }
        }
        if (hitPos > 0) {
          const seg = rest.slice(0, hitPos);
          ctx.fillStyle = C.ivory; ctx.fillText(seg, cx, ly);
          cx += ctx.measureText(seg).width;
          rest = rest.slice(hitPos);
        }
        if (hitWord) {
          const hwW = ctx.measureText(hitWord).width;
          ctx.fillStyle = "rgba(226, 158, 84, 0.22)";
          ctx.beginPath(); ctx.roundRect(cx - 6, ly - 24, hwW + 12, 48, 8); ctx.fill();
          ctx.fillStyle = C.goldLight; ctx.fillText(hitWord, cx, ly);
          cx += hwW;
          rest = rest.slice(hitWord.length);
        }
      }
    } else {
      ctx.fillStyle = C.ivory;
      ctx.fillText(shown, cx, ly);
    }

    // Blinking cursor on active line
    if (charProgress < 0.99 && rem <= 0 && rem > -line.length) {
      ctx.fillStyle = C.gold;
      ctx.fillRect(cx + 6, ly - 20, 4, 40);
    }

    // Optional red pen strikethrough
    if (strikeProgress > 0.01 && shown.length > 0) {
      const lw = ctx.measureText(line).width;
      ctx.save();
      ctx.strokeStyle = "#FF3B30"; ctx.lineWidth = 10; ctx.lineCap = "round";
      ctx.shadowColor = "rgba(255, 59, 48, 0.8)"; ctx.shadowBlur = 14;
      ctx.beginPath();
      ctx.moveTo(x + 30, ly + 4);
      ctx.lineTo(x + 30 + (lw + 18) * clamp01(strikeProgress * 1.4 - idx * 0.25), ly - 4);
      ctx.stroke();
      ctx.restore();
    }
  });
  ctx.restore();
}

// --- 兜导 ORIGINAL CLAPPERBOARD CHAPTER CARD (0.85s — 100% distinct from 影核!) ---
function drawClapperChapter(ctx: CanvasRenderingContext2D, imgs: ImgMap, num: string, title: string, sub: string, t: number) {
  ctx.fillStyle = C.slateNavy;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Subtle warm-gold radial studio backlight
  const g = ctx.createRadialGradient(WIDTH * 0.5, HEIGHT * 0.45, 50, WIDTH * 0.5, HEIGHT * 0.45, 900);
  g.addColorStop(0, "rgba(226, 158, 84, 0.22)");
  g.addColorStop(1, "rgba(24, 32, 50, 0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  // Signature Clapperboard diagonal stripe bar along top!
  const clp = snap(t, 0, 0.24);
  ctx.save();
  ctx.translate(0, (1 - clp) * -120);
  ctx.fillStyle = C.ivory;
  ctx.fillRect(0, 0, WIDTH, 92);
  ctx.fillStyle = C.red;
  for (let x = -120; x < WIDTH + 120; x += 140) {
    ctx.beginPath();
    ctx.moveTo(x, 0); ctx.lineTo(x + 70, 0); ctx.lineTo(x + 25, 92); ctx.lineTo(x - 45, 92);
    ctx.closePath(); ctx.fill();
  }
  ctx.restore();

  // Big editorial chapter number + title
  const p = snap(t, 0.06, 0.28);
  ctx.save();
  ctx.globalAlpha = p;
  ctx.translate(0, (1 - p) * 32);

  // Viewfinder reticle on right
  ctx.strokeStyle = "rgba(226, 158, 84, 0.42)"; ctx.lineWidth = 4;
  const rx = 1090, ry = 690, r = 135;
  ctx.beginPath(); ctx.arc(rx, ry, 72, 0, Math.PI * 2); ctx.stroke();
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sy]) => {
    ctx.beginPath();
    ctx.moveTo(rx + sx * r, ry + sy * (r - 48));
    ctx.lineTo(rx + sx * r, ry + sy * r);
    ctx.lineTo(rx + sx * (r - 48), ry + sy * r);
    ctx.stroke();
  });

  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.font = `900 220px ${FONT_MONO}`;
  ctx.fillStyle = C.gold;
  ctx.fillText(num, 108, 690);

  ctx.font = `900 104px ${FONT}`;
  ctx.fillStyle = C.ivory;
  ctx.fillText(title, 108, 935);

  ctx.fillStyle = C.red;
  ctx.fillRect(108, 1020, 140, 10);

  ctx.font = `600 44px ${FONT}`;
  ctx.fillStyle = C.muted;
  ctx.fillText(sub, 108, 1095);

  // Mini Capybara stamp bottom-right
  if (imgs.capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(WIDTH - 220, HEIGHT - 390, 116, 116, 28); ctx.clip();
    ctx.drawImage(imgs.capy, WIDTH - 220, HEIGHT - 390, 116, 116);
    ctx.restore();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.roundRect(WIDTH - 220, HEIGHT - 390, 116, 116, 28); ctx.stroke();
  }
  ctx.restore();
}

// ============================================================================
// SCENE 1: m01_hook_prompt_fail (20.40s / 612f)
// ============================================================================
function drawScene1(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  // 0.00..5.45s: Full-bleed film hero hook (ZERO baggage!)
  if (t < 5.45) {
    const z = 1.0 + 0.045 * (t / 5.45);
    drawImageCover(ctx, imgs.backlight, 0, 0, WIDTH, HEIGHT, 0, undefined, 0, 0.20, z);
    // Clean top header vignette + bottom cinema vignette
    const topGrad = ctx.createLinearGradient(0, 0, 0, 210);
    topGrad.addColorStop(0, "rgba(20,18,24,0.78)");
    topGrad.addColorStop(1, "rgba(20,18,24,0)");
    ctx.fillStyle = topGrad; ctx.fillRect(0, 0, WIDTH, 210);

    const grad = ctx.createLinearGradient(0, 920, 0, HEIGHT);
    grad.addColorStop(0, "rgba(20,18,24,0)");
    grad.addColorStop(0.55, "rgba(20,18,24,0.78)");
    grad.addColorStop(1, "rgba(20,18,24,0.96)");
    ctx.fillStyle = grad; ctx.fillRect(0, 920, WIDTH, HEIGHT - 920);

    drawBrandHeader(ctx, imgs, "从零做AI短剧 · EP02");

    const pTitle = snap(t, 0.15, 0.32);
    ctx.save();
    ctx.globalAlpha = pTitle; ctx.translate(0, (1 - pTitle) * 28);
    ctx.textAlign = "left";
    ctx.font = `900 84px ${FONT}`; ctx.fillStyle = C.gold;
    ctx.fillText("做AI短剧捏角色", 74, 1215);
    ctx.font = `900 72px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText("为什么你总出塑料网红脸？", 74, 1320);
    ctx.restore();

    // At 3.55s ("你一跑全是塑料网红脸"): crisp small fail inset card pops in upper-right!
    if (t >= 3.55) {
      const sp = pop(t, 3.55, 0.28);
      ctx.save();
      ctx.translate(WIDTH - 255, 420); ctx.scale(sp, sp);
      drawImageCover(ctx, imgs.plastic, -185, -245, 370, 490, 22, C.red, 5, 0.20);
      drawPill(ctx, 0, 225, "× 塑料网红脸", C.red, "#fff", 28, 22);
      ctx.restore();
    }
    return;
  }

  // 5.45..20.40s: Warm Charcoal Softbox Studio -> PROMPT FIRST -> ACTUAL FAIL OUTPUTS!
  drawSoftboxBg(ctx, t);
  drawBrandHeader(ctx, imgs);

  // 5.45..14.95s: Prompt Terminal types out first -> then glides up & reveals 2 fail results!
  if (t < 14.95) {
    drawHeadline(ctx, "先看新手最常写的提示词", "提示词", 178, snap(t, 5.45, 0.25));
    const moveUp = snap(t, 10.50, 0.30);
    const termY = 480 - moveUp * 235;
    const typeP = clamp01((t - 6.0) / 3.8);
    drawPromptTerminal(
      ctx, 68, termY, WIDTH - 136, 250,
      "提示词 · 典型错误写法",
      ["绝美少女，精致五官，高鼻梁大眼睛，", "完美奶油肌，仙气飘飘，氛围感拉满，高清大片"],
      typeP, "rgba(220, 56, 48, 0.72)", "#F87171",
    );

    // At 10.60s: Left fail result pops in!
    if (t >= 10.60) {
      const pL = pop(t, 10.60, 0.28);
      ctx.save();
      ctx.translate(384, 980); ctx.scale(pL, pL);
      drawImageCover(ctx, imgs.plastic, -310, -415, 620, 830, 24, C.red, 5, 0.20);
      drawPill(ctx, 0, 385, "× 结果 1：塑料油光脸", C.red, "#fff", 30, 26);
      ctx.restore();
    }
    // At 12.85s: Right fail result pops in!
    if (t >= 12.85) {
      const pR = pop(t, 12.85, 0.28);
      ctx.save();
      ctx.translate(1056, 980); ctx.scale(pR, pR);
      drawImageCover(ctx, imgs.moire, -310, -415, 620, 830, 24, C.red, 5, 0.20);
      drawPill(ctx, 0, 385, "× 结果 2：脸上假网格", C.red, "#fff", 30, 26);
      ctx.restore();
    }
    return;
  }

  // 14.95..17.45s: 6-Card Same-Face Proof ("一部剧十个人长得像亲姐妹")
  if (t < 17.45) {
    drawHeadline(ctx, "同一段词抽六张：张张全撞脸", "全撞脸", 178, 1);
    const local = t - 14.95;
    const cw = 408, ch = 500;
    for (let i = 0; i < 6; i++) {
      const sp = pop(local, i * 0.09, 0.24);
      if (sp <= 0.01) continue;
      const col = i % 3, row = Math.floor(i / 3);
      const cx = 68 + col * 448 + cw / 2;
      const cy = 265 + row * 535 + ch / 2;
      ctx.save();
      ctx.translate(cx, cy); ctx.scale(sp, sp);
      drawImageCover(ctx, imgs.plastic, -cw / 2, -ch / 2, cw, ch, 20, C.red, 4, 0.20, 1.0 + (i % 3) * 0.05);
      drawPill(ctx, -cw / 2 + 78, -ch / 2 + 36, `出图 ${i + 1}`, "rgba(20,18,24,0.85)", C.ivory, 24, 16);
      ctx.restore();
    }
    if (local >= 0.75) {
      const sp = pop(local, 0.75, 0.26);
      ctx.save();
      ctx.translate(WIDTH / 2, 1385); ctx.rotate(-0.03); ctx.scale(sp, sp);
      drawPill(ctx, 0, 0, "一部剧十个人，全长一张网红平均脸", C.red, "#fff", 42, 42);
      ctx.restore();
    }
    return;
  }

  // 17.45..20.40s: Red Strikethrough Essence Verdict
  const local = t - 17.45;
  drawHeadline(ctx, "本质原因：写错了词", "写错了词", 178, 1);
  const strike = snap(local, 0.35, 0.38);
  drawPromptTerminal(
    ctx, 68, 340, WIDTH - 136, 265,
    "抽象形容词 = 无效信息",
    ["绝美少女，精致五官，高鼻梁大眼睛，", "完美奶油肌，仙气飘飘，氛围感拉满，高清大片"],
    1.0, C.red, "#F87171", strike,
  );
  const pV = snap(local, 0.85, 0.30);
  ctx.save();
  ctx.globalAlpha = pV; ctx.translate(0, (1 - pV) * 28);
  ctx.textAlign = "center";
  ctx.font = `900 72px ${FONT}`; ctx.fillStyle = C.ivory;
  ctx.fillText("抽象词越多", WIDTH / 2, 820);
  ctx.font = `900 80px ${FONT}`; ctx.fillStyle = C.gold;
  ctx.fillText("AI 越只能吐平均网红脸", WIDTH / 2, 935);
  drawPill(ctx, WIDTH / 2, 1085, "必须换成 AI 听得懂的具体视觉锚点", C.slateNavy, C.goldLight, 36, 38);
  ctx.restore();
}

// ============================================================================
// SCENE 2: m02_formula_prompt_result (25.53s / 766f)
// ============================================================================
function drawScene2(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.85) {
    drawClapperChapter(ctx, imgs, "01", "提示词四段公式", "告别写作文 · 每段只给具体锚点", t);
    return;
  }

  drawSoftboxBg(ctx, t);
  drawBrandHeader(ctx, imgs, "01 · 提示词四段公式");

  // 0.85..3.65s: 4-Module Overview Grid
  if (t < 3.65) {
    drawHeadline(ctx, "写词别写作文，就这四段", "就这四段", 178, 1);
    const mods = [
      ["01", "骨相轮廓", "具体脸型 + 下颌线"],
      ["02", "五官 + 记忆点", "1 个防撞脸硬锚点"],
      ["03", "素衣正面平光", "干净底子 · 禁滤镜"],
      ["04", "85mm 真实肤质", "毛孔与自然碎发"],
    ];
    mods.forEach(([num, tt, desc], i) => {
      const p = pop(t, 0.95 + i * 0.22, 0.26);
      const col = i % 2, row = Math.floor(i / 2);
      const x = 68 + col * 668, y = 310 + row * 410, w = 636, h = 365;
      ctx.save();
      ctx.globalAlpha = clamp01(p);
      ctx.translate(x + w / 2, y + h / 2); ctx.scale(0.85 + 0.15 * p, 0.85 + 0.15 * p);
      ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 26);
      ctx.fillStyle = C.panelDark; ctx.fill();
      ctx.strokeStyle = i === 0 ? C.gold : C.panelBorder; ctx.lineWidth = 3.5; ctx.stroke();
      ctx.textAlign = "left";
      ctx.font = `900 72px ${FONT_MONO}`; ctx.fillStyle = C.gold; ctx.fillText(num, -w / 2 + 42, -h / 2 + 88);
      ctx.font = `800 50px ${FONT}`; ctx.fillStyle = C.ivory; ctx.fillText(tt, -w / 2 + 42, -h / 2 + 195);
      ctx.font = `600 34px ${FONT}`; ctx.fillStyle = C.muted; ctx.fillText(desc, -w / 2 + 42, -h / 2 + 275);
      ctx.restore();
    });
    return;
  }

  // 3.65..8.15s: Part 1 — Bone Structure (Prompt First -> 2 Real Bone Photos!)
  if (t < 8.15) {
    drawHeadline(ctx, "01 · 第一段：直接锁死骨相轮廓", "骨相轮廓", 178, 1);
    drawPromptTerminal(
      ctx, 68, 250, WIDTH - 136, 195,
      "第 1 段提示词（二选一示例）",
      ["A：极瘦巴掌小V脸，柔和下颌线   /   B：电影方圆骨相，清晰下颌折角"],
      clamp01((t - 3.7) / 1.4), C.gold, C.gold, 0, ["巴掌小V脸", "电影方圆骨相"],
    );
    const p1 = pop(t, 5.15, 0.28), p2 = pop(t, 6.25, 0.28);
    if (p1 > 0.01) {
      ctx.save(); ctx.translate(384, 960); ctx.scale(p1, p1);
      drawImageCover(ctx, imgs.vface, -310, -430, 620, 860, 24, C.gold, 4.5, 0.20);
      drawPill(ctx, 0, 395, "巴掌小V脸 · 清瘦柔下颌", C.gold, C.ink, 30, 24);
      ctx.restore();
    }
    if (p2 > 0.01) {
      ctx.save(); ctx.translate(1056, 960); ctx.scale(p2, p2);
      drawImageCover(ctx, imgs.fsquare, -310, -430, 620, 860, 24, C.gold, 4.5, 0.20);
      drawPill(ctx, 0, 395, "电影方圆骨相 · 清晰折角", C.gold, C.ink, 30, 24);
      ctx.restore();
    }
    return;
  }

  // 8.15..13.90s: Part 2 — Facial Features + 1 Memory Anchor (Zoomed Eye Callout!)
  if (t < 13.90) {
    drawHeadline(ctx, "02 · 第二段：五官 + 唯一记忆点", "唯一记忆点", 178, 1);
    drawPromptTerminal(
      ctx, 68, 250, WIDTH - 136, 195,
      "第 2 段提示词（防撞脸锚点）",
      ["水润清亮杏眼，微翘自然鼻尖，左眼下方一颗极小自然泪痣"],
      clamp01((t - 8.2) / 1.8), C.gold, C.gold, 0, ["左眼下方一颗极小自然泪痣"],
    );
    const pL = snap(t, 8.5, 0.30);
    const pZ = pop(t, 10.80, 0.30);
    // Left portrait
    ctx.save(); ctx.globalAlpha = pL;
    drawImageCover(ctx, imgs.vface, 68, 510, 560, 870, 24, C.panelBorder, 4, 0.20);
    // Highlight box around left eye (viewer's right eye)
    ctx.strokeStyle = C.red; ctx.lineWidth = 4;
    ctx.strokeRect(322, 745, 118, 108);
    ctx.restore();

    // Right 2.8x Macro Eye Zoom
    if (pZ > 0.01) {
      ctx.save();
      ctx.strokeStyle = C.gold; ctx.lineWidth = 3.5; ctx.setLineDash([10, 8]);
      ctx.beginPath(); ctx.moveTo(440, 799); ctx.lineTo(680, 799); ctx.stroke();
      ctx.setLineDash([]);
      ctx.translate(1026, 860); ctx.scale(pZ, pZ);
      // Crop tightly around eyes & under-eye
      ctx.save();
      ctx.beginPath(); ctx.roundRect(-346, -290, 692, 580, 26); ctx.clip();
      ctx.drawImage(imgs.vface, imgs.vface.width * 0.22, imgs.vface.height * 0.25, imgs.vface.width * 0.56, imgs.vface.height * 0.35, -346, -290, 692, 580);
      ctx.restore();
      ctx.strokeStyle = C.gold; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.roundRect(-346, -290, 692, 580, 26); ctx.stroke();
      // Red anchor ring directly beneath her left eye (viewer's right eye)
      ctx.strokeStyle = C.red; ctx.lineWidth = 7;
      ctx.beginPath(); ctx.arc(46, -34, 54, 0, Math.PI * 2); ctx.stroke();
      drawPill(ctx, 0, 345, "全剧防撞脸，靠这 1 个硬锚点", C.red, "#fff", 32, 28);
      ctx.restore();
    }
    return;
  }

  // 13.90..19.55s: Part 3 — Neutral Grey Tee Flat Light vs Neon Smile Bad Base!
  if (t < 19.55) {
    drawHeadline(ctx, "03 · 第三段：素灰圆领 + 正面平光", "素灰圆领 + 正面平光", 178, 1);
    // 3 Checkmark pills across top
    const checks = ["✓ 正面平视", "✓ 素灰圆领", "✓ 表情克制无滤镜"];
    checks.forEach((ck, i) => {
      const cp = pop(t, 14.0 + i * 0.25, 0.24);
      if (cp > 0.01) {
        ctx.save(); ctx.translate(275 + i * 445, 295); ctx.scale(cp, cp);
        drawPill(ctx, 0, 0, ck, C.jadeSoft, "#6EE7B7", 32, 28);
        ctx.restore();
      }
    });

    const pL = snap(t, 14.2, 0.28), pR = pop(t, 16.55, 0.28);
    ctx.save(); ctx.globalAlpha = pL;
    drawImageCover(ctx, imgs.vface, 68, 390, 620, 960, 24, C.jade, 5, 0.20);
    drawPill(ctx, 378, 1315, "✓ 干净母版 · 随便换衣换光", C.jade, C.ink, 30, 24);
    ctx.restore();

    if (pR > 0.01) {
      ctx.save(); ctx.translate(1062, 870); ctx.scale(pR, pR);
      drawImageCover(ctx, imgs.neon, -310, -480, 620, 960, 24, C.red, 5, 0.20);
      drawPill(ctx, 0, 445, "× 彩光大笑 · 后面必漂脸", C.red, "#fff", 30, 24);
      ctx.restore();
    }
    return;
  }

  // 19.55..25.53s: Part 4 — 85mm Macro Skin Texture Comparison (Micro-zoom like 影核!)
  drawHeadline(ctx, "04 · 第四段：85mm 镜头 + 真实肤质", "真实肤质", 178, 1);
  drawPromptTerminal(
    ctx, 68, 250, WIDTH - 136, 185,
    "第 4 段提示词（去塑料感关键）",
    ["85mm 人像镜头，柔和漫射光，保留真实皮肤微理与自然碎发，拒绝磨皮"],
    clamp01((t - 19.6) / 1.4), C.jade, C.jade, 0, ["85mm 人像镜头", "真实皮肤微理与自然碎发"],
  );
  const pM = snap(t, 20.4, 0.30);
  const pZ = snap(t, 22.30, 0.35);
  // Left macro: Moire fake skin
  ctx.save(); ctx.globalAlpha = pM;
  ctx.save();
  ctx.beginPath(); ctx.roundRect(68, 495, 620, 860, 24); ctx.clip();
  const zm = 1.0 + pZ * 1.45;
  drawImageCover(ctx, imgs.moire, 68, 495, 620, 860, 0, undefined, 0, 0.42, zm);
  ctx.restore();
  ctx.strokeStyle = C.red; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.roundRect(68, 495, 620, 860, 24); ctx.stroke();
  drawPill(ctx, 378, 1320, "× 假网格 · 塑料磨皮肌", C.red, "#fff", 30, 24);

  // Right macro: Seedream 5.5 real pores & hair strands
  ctx.save();
  ctx.beginPath(); ctx.roundRect(752, 495, 620, 860, 24); ctx.clip();
  drawImageCover(ctx, imgs.vface, 752, 495, 620, 860, 0, undefined, 0, 0.40, zm);
  ctx.restore();
  ctx.strokeStyle = C.jade; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.roundRect(752, 495, 620, 860, 24); ctx.stroke();
  drawPill(ctx, 1062, 1320, "✓ 真实毛孔 · 自然碎发", C.jade, C.ink, 30, 24);
  ctx.restore();
}

// ============================================================================
// SCENE 3: m03_model_choice (14.40s / 432f)
// ============================================================================
function drawScene3(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.85) {
    drawClapperChapter(ctx, imgs, "02", "选对审美底座", "同一段提示词 · 不同模型天差地别", t);
    return;
  }

  drawSoftboxBg(ctx, t);
  drawBrandHeader(ctx, imgs, "02 · 选对审美底座");

  if (t < 9.70) {
    drawHeadline(ctx, "同一段四段词，换个模型差距有多大？", "换个模型", 178, 1);
    drawPromptTerminal(
      ctx, 68, 250, WIDTH - 136, 175,
      "控制变量 · 完全相同的四段骨相词",
      ["极瘦巴掌小V脸 + 左眼下小泪痣 + 素灰圆领平光 + 85mm 真实肤质"],
      1.0, C.panelBorder, C.gold,
    );
    const pL = pop(t, 5.15, 0.28), pR = pop(t, 7.25, 0.28);
    if (pL > 0.01) {
      ctx.save(); ctx.translate(378, 925); ctx.scale(pL, pL);
      drawImageCover(ctx, imgs.plastic, -310, -445, 620, 890, 24, C.red, 5, 0.20);
      drawPill(ctx, 0, -405, "欧美写实底座", "rgba(20,18,24,0.88)", "#FCA5A5", 28, 22);
      drawPill(ctx, 0, 410, "× 易拉长变圆 · 废图率高", C.red, "#fff", 29, 22);
      ctx.restore();
    }
    if (pR > 0.01) {
      ctx.save(); ctx.translate(1062, 925); ctx.scale(pR, pR);
      drawImageCover(ctx, imgs.vface, -310, -445, 620, 890, 24, C.jade, 5, 0.20);
      drawPill(ctx, 0, -405, "国产 Seedream 5.5", "rgba(20,18,24,0.88)", "#6EE7B7", 28, 22);
      drawPill(ctx, 0, 410, "✓ 原生东亚骨相 · 一次出片", C.jade, C.ink, 29, 22);
      ctx.restore();
    }
    return;
  }

  // 9.70..14.40s: 2x2 Seedream 5.5 Real Cast Grid
  const local = t - 9.70;
  drawHeadline(ctx, "Seedream 5.5 实测：先省掉八成废图", "省掉八成废图", 178, 1);
  const quad: Array<[string, string]> = [
    ["ffox", "清冷狐系御姐"], ["mceo", "禁欲冰山霸总"],
    ["fhk", "港风复古美人"], ["mvillain", "冷峻病娇狼尾"],
  ];
  quad.forEach(([k, lbl], i) => {
    const sp = pop(local, i * 0.22, 0.26);
    if (sp <= 0.01) return;
    const col = i % 2, row = Math.floor(i / 2);
    const w = 620, h = 540;
    const cx = 68 + col * 664 + w / 2, cy = 265 + row * 572 + h / 2;
    ctx.save(); ctx.translate(cx, cy); ctx.scale(sp, sp);
    drawImageCover(ctx, imgs[k], -w / 2, -h / 2, w, h, 22, C.gold, 4, 0.18);
    drawPill(ctx, 0, h / 2 - 42, lbl, "rgba(20,18,24,0.88)", C.goldLight, 28, 24);
    ctx.restore();
  });
}

// ============================================================================
// SCENE 4A CARD: m04a_card (0.867s / 26f)
// ============================================================================
function drawScene4aCard(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  drawClapperChapter(ctx, imgs, "03", "文生 + 图生配合", "先定永久母版 · 再单步图生直出", t);
}

// ============================================================================
// SCENE 4B: m04b_fail2_i2i (23.27s / 698f)
// Local t=0 corresponds to Act 4 offset 13.133s (line 05 starts at local t=0.28s)
// ============================================================================
function drawScene4b(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  drawSoftboxBg(ctx, t);
  drawBrandHeader(ctx, imgs, "03 · 文生与图生配合");

  // 0.00..10.15s: 5-Step Horizontal Over-Edit Chain (inspired by 影核's crystal-clear diagram!)
  if (t < 10.15) {
    drawHeadline(ctx, "血泪翻车例 2：改一次，叠一次", "改一次，叠一次", 178, 1);

    const steps = ["彩光大笑起手", "改发型", "换衣服", "换场景", "叠到第 5 轮"];
    const cardW = 240, cardH = 315, gap = 26;
    const startX = 68;
    steps.forEach((lbl, i) => {
      const sp = pop(t, 0.35 + i * 0.95, 0.25);
      if (sp <= 0.01) return;
      const cx = startX + i * (cardW + gap) + cardW / 2;
      const cy = 435;
      // Progressive degradation filter (photocopy decay!)
      const degFilter = i === 0 ? undefined : `saturate(${Math.max(0.25, 1 - i * 0.18)}) contrast(${1 + i * 0.14}) blur(${i * 0.55}px)`;
      ctx.save(); ctx.translate(cx, cy); ctx.scale(sp, sp);
      drawImageCover(ctx, imgs.neon, -cardW / 2, -cardH / 2, cardW, cardH, 16, i === 4 ? C.red : C.panelBorder, i === 4 ? 5 : 3, 0.20, 1.0 + i * 0.04, degFilter);
      drawPill(ctx, 0, cardH / 2 + 34, lbl, i === 4 ? C.red : C.slateNavy, i === 4 ? "#fff" : C.ivory, 23, 14);
      ctx.restore();
      if (i > 0 && sp > 0.5) {
        ctx.fillStyle = C.red; ctx.font = `900 34px ${FONT}`; ctx.textAlign = "center";
        ctx.fillText("→", startX + i * (cardW + gap) - gap / 2, cy);
      }
    });

    // At 7.10s ("脸直接漂没，皮肤全长蜡像假纹"): Big Macro Degradation Comparison + Red X!
    if (t >= 6.85) {
      const mp = pop(t, 6.85, 0.28);
      ctx.save(); ctx.globalAlpha = clamp01(mp);
      // Left: Clean Master vs Right: 5-Round Degraded Cheek
      drawImageCover(ctx, imgs.vface, 68, 700, 620, 620, 24, C.jade, 4.5, 0.34, 1.55);
      drawPill(ctx, 378, 1282, "✓ 永久脸母版", C.jade, C.ink, 30, 26);

      drawImageCover(ctx, imgs.moire, 752, 700, 620, 620, 24, C.red, 5, 0.38, 1.85, "contrast(1.18) saturate(0.85)");
      drawPill(ctx, 1062, 1282, "× 叠改 5 轮：长出蜡像假纹", C.red, "#fff", 29, 22);

      // Red X over degraded card
      const xp = snap(t, 7.6, 0.25);
      if (xp > 0.01) {
        ctx.strokeStyle = "#FF3B30"; ctx.lineWidth = 14; ctx.lineCap = "round";
        ctx.beginPath(); ctx.moveTo(850, 790); ctx.lineTo(850 + 420 * xp, 790 + 420 * xp); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(1270, 790); ctx.lineTo(1270 - 420 * xp, 790 + 420 * xp); ctx.stroke();
      }
      ctx.restore();
    }
    return;
  }

  // 10.15..17.90s: I2I Step 1 — Dual-Image Borrow Bone + Aura (Zero empty frames!)
  if (t < 17.90) {
    const local = t - 10.15;
    drawHeadline(ctx, "图生图 ①：文生抽不到 → 双图借骨借气", "双图借骨借气", 178, 1);

    const pTop = pop(local, 0.05, 0.28);
    // Top-left Donor 1 (Bone)
    ctx.save(); ctx.translate(390, 520); ctx.scale(pTop, pTop);
    drawImageCover(ctx, imgs.fsquare, -250, -250, 500, 500, 24, C.gold, 4.5, 0.22);
    drawPill(ctx, 0, 220, "图1 · 借骨相脸型", C.gold, C.ink, 30, 24);
    ctx.restore();

    // Plus badge
    ctx.save(); ctx.globalAlpha = clamp01(pTop);
    ctx.font = `900 72px ${FONT}`; ctx.fillStyle = C.gold; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("+", WIDTH / 2, 520);
    ctx.restore();

    // Top-right Donor 2 (Aura)
    ctx.save(); ctx.translate(1050, 520); ctx.scale(pTop, pTop);
    drawImageCover(ctx, imgs.ffox, -250, -250, 500, 500, 24, C.gold, 4.5, 0.22);
    drawPill(ctx, 0, 220, "图2 · 借眼神气质", C.gold, C.ink, 30, 24);
    ctx.restore();

    // Animated dashed merge lines flowing down to merged result!
    const pMerge = snap(local, 2.35, 0.35);
    const pRes = pop(local, 2.75, 0.30);
    if (pMerge > 0.01) {
      ctx.save();
      ctx.strokeStyle = C.gold; ctx.lineWidth = 5; ctx.setLineDash([12, 10]);
      ctx.beginPath(); ctx.moveTo(390, 775); ctx.lineTo(390 + (WIDTH / 2 - 390) * pMerge, 775 + 105 * pMerge); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(1050, 775); ctx.lineTo(1050 - (1050 - WIDTH / 2) * pMerge, 775 + 105 * pMerge); ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    }
    if (pRes > 0.01) {
      ctx.save(); ctx.translate(WIDTH / 2, 1145); ctx.scale(pRes, pRes);
      drawImageCover(ctx, imgs.fcat, -290, -260, 580, 520, 26, C.jade, 5.5, 0.20);
      drawPill(ctx, 0, 232, "✓ 融出一张全新的主角脸", C.jade, C.ink, 32, 30);
      ctx.restore();
    }
    return;
  }

  // 17.90..23.27s: I2I Step 2 — Permanent Master -> Single-Step 4 Real Lights!
  const local = t - 17.90;
  drawHeadline(ctx, "图生图 ②：永远从永久母版单步直出", "单步直出", 178, 1);

  const lights: Array<[string, string]> = [
    ["backlight", "逆光胶片壁纸"],
    ["cinema", "伦勃朗电影光"],
    ["butterfly", "蝴蝶光特写"],
    ["rim", "电影轮廓光"],
  ];
  const idx = Math.min(3, Math.floor(local / 1.32));
  const stepPop = pop(local % 1.32, 0, 0.22);

  // Left: Pinned permanent master
  drawImageCover(ctx, imgs.vface, 68, 300, 560, 860, 24, C.gold, 4.5, 0.20);
  drawPill(ctx, 348, 1122, "永久脸母版（绝不叠改）", C.gold, C.ink, 28, 22);

  // Center arrow
  ctx.fillStyle = C.jade; ctx.font = `900 58px ${FONT}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText("→", 686, 730);

  // Right: Snappy single-step real lighting output
  ctx.save();
  ctx.translate(1062, 730); ctx.scale(0.94 + 0.06 * stepPop, 0.94 + 0.06 * stepPop);
  drawImageCover(ctx, imgs[lights[idx][0]], -310, -430, 620, 860, 24, C.jade, 5.5, 0.20);
  drawPill(ctx, 0, 392, `✓ 单步直出 · ${lights[idx][1]}`, C.jade, C.ink, 30, 24);
  ctx.restore();

  // Bottom 4-dot light indicator pills
  lights.forEach(([, nm], i) => {
    const active = i === idx;
    drawPill(ctx, 218 + i * 334, 1295, nm, active ? C.jade : C.slateNavy, active ? C.ink : C.muted, 26, 22);
  });
}

// ============================================================================
// SCENE 5B: m05b_cheatsheet_outro (8.57s / 257f) — Screenshot Cheat Sheets + Sign-off!
// ============================================================================
function drawScene5b(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  drawSoftboxBg(ctx, t);

  // 0.00..6.45s: 2 Warm-Paper Clapperboard Cheat-Sheet Cards ("截图直接用"!)
  if (t < 6.45) {
    drawBrandHeader(ctx, imgs, "截图直接用 · 干货速查");
    const isCard2 = t >= 3.25;
    const p = snap(isCard2 ? t - 3.25 : t, 0, 0.28);

    ctx.save();
    ctx.globalAlpha = p; ctx.translate((1 - p) * 90, 0);
    // Warm Paper Card
    const x = 84, y = 185, w = WIDTH - 168, h = 1230;
    ctx.beginPath(); ctx.roundRect(x, y, w, h, 30);
    ctx.fillStyle = C.ivory; ctx.fill();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 4; ctx.stroke();

    // Clapperboard top stripe inside card
    ctx.save();
    ctx.beginPath(); ctx.roundRect(x, y, w, 46, [30, 30, 0, 0]); ctx.clip();
    ctx.fillStyle = C.slateNavy; ctx.fillRect(x, y, w, 46);
    ctx.fillStyle = C.red;
    for (let sx = x - 60; sx < x + w + 60; sx += 96) {
      ctx.beginPath();
      ctx.moveTo(sx, y); ctx.lineTo(sx + 48, y); ctx.lineTo(sx + 26, y + 46); ctx.lineTo(sx - 22, y + 46);
      ctx.closePath(); ctx.fill();
    }
    ctx.restore();

    // Card header
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.font = `900 58px ${FONT}`; ctx.fillStyle = C.ink;
    ctx.fillText(isCard2 ? "选模型 & 文生图生避坑表" : "四段式选脸提示词模板", x + 56, y + 125);
    drawPill(ctx, x + w - 160, y + 125, isCard2 ? "速查 2/2" : "速查 1/2", C.slateNavy, C.goldLight, 30, 26);

    ctx.fillStyle = "rgba(34,26,20,0.14)";
    ctx.fillRect(x + 56, y + 182, w - 112, 3);

    const rows: Array<[string, string, string]> = isCard2
      ? [
          ["1  东亚主角底座", "首选国产 Seedream 5.5，", "避开硬怼欧美写实模型"],
          ["2  文生定母版", "四段词一次抽 4 张，", "挑正面素衣平光锁为「永久脸母版」"],
          ["3  抽不到用双图", "图 1 借脸型骨相 + 图 2 借眼神气质，", "一步融出全新主角脸"],
          ["4  严禁多轮叠改", "换衣服、换场景、换电影光影，", "永远从永久母版单步直出"],
        ]
      : [
          ["1  骨相轮廓", "写具体脸型 + 下颌折角", "（例：巴掌小V脸 / 电影方圆骨相）"],
          ["2  五官 + 记忆点", "写眼鼻特征 + 1 个唯一防撞脸锚点", "（例：左眼下泪痣 / 鼻梁淡雀斑）"],
          ["3  素衣正面平光", "素灰圆领、正面平视、表情克制，", "第一张绝不大笑也不加浓滤镜"],
          ["4  镜头与肤质", "85mm 人像镜头、自然漫射光，", "保留真实皮肤微理与自然碎发"],
        ];

    rows.forEach(([hd, line1, line2], i) => {
      const ry = y + 255 + i * 212;
      ctx.font = `800 44px ${FONT}`; ctx.fillStyle = i === 3 && isCard2 ? C.red : "#B45309";
      ctx.fillText(hd, x + 56, ry);
      ctx.font = `600 36px ${FONT}`; ctx.fillStyle = "#3A2F27";
      ctx.fillText(line1, x + 56, ry + 62);
      ctx.fillText(line2, x + 56, ry + 114);
    });

    // Footer tip inside card
    ctx.beginPath(); ctx.roundRect(x + 56, y + h - 122, w - 112, 74, 16);
    ctx.fillStyle = "rgba(24, 32, 50, 0.08)"; ctx.fill();
    ctx.textAlign = "center"; ctx.font = `700 32px ${FONT}`; ctx.fillStyle = C.slateNavy;
    ctx.fillText("2D 捏脸布光小工具 + 完整选脸 Skill 已放粉丝群自取", x + w / 2, y + h - 85);
    ctx.restore();
    return;
  }

  // 6.45..8.57s: Clean Brand Sign-Off
  const local = t - 6.45;
  drawImageCover(ctx, imgs.backlight, 0, 0, WIDTH, HEIGHT, 0, undefined, 0, 0.20, 1.03, "brightness(0.32)");
  const p = pop(local, 0, 0.30);
  ctx.save();
  ctx.translate(WIDTH / 2, 680); ctx.scale(p, p);
  if (imgs.capy) {
    ctx.save(); ctx.beginPath(); ctx.roundRect(-120, -120, 240, 240, 52); ctx.clip();
    ctx.drawImage(imgs.capy, -120, -120, 240, 240); ctx.restore();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.roundRect(-120, -120, 240, 240, 52); ctx.stroke();
  }
  ctx.restore();

  ctx.textAlign = "center";
  ctx.font = `900 76px ${FONT}`; ctx.fillStyle = C.ivory;
  ctx.fillText("兜导AIGC", WIDTH / 2, 915);
  ctx.font = `700 40px ${FONT}`; ctx.fillStyle = C.goldLight;
  ctx.fillText("从零做 AI 短剧 · 全流程实战", WIDTH / 2, 995);
  drawPill(ctx, WIDTH / 2, 1135, "写词还是漂脸？评论区聊聊", C.red, "#fff", 38, 40);
}

export async function buildMotion2DEngine(canvas: HTMLCanvasElement, signal: AbortSignal) {
  const entries = await Promise.all(
    Object.entries(ASSET_MAP).map(
      ([k, rel]) =>
        new Promise<[string, HTMLImageElement]>((resolve, reject) => {
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => resolve([k, img]);
          img.onerror = () => reject(new Error(`Failed to load ${rel}`));
          img.src = "/api/studio-ops/asset?path=" + encodeURIComponent("content/" + rel);
        }),
    ),
  );
  if (signal.aborted) throw new DOMException("Aborted", "AbortError");
  const imgs: ImgMap = Object.fromEntries(entries);
  const ctx = canvas.getContext("2d", { alpha: false })!;

  function draw(id: Ep02MotionId, t: number) {
    switch (id) {
      case "m01_hook_prompt_fail": drawScene1(ctx, imgs, t); break;
      case "m02_formula_prompt_result": drawScene2(ctx, imgs, t); break;
      case "m03_model_choice": drawScene3(ctx, imgs, t); break;
      case "m04a_card": drawScene4aCard(ctx, imgs, t); break;
      case "m04b_fail2_i2i": drawScene4b(ctx, imgs, t); break;
      case "m05b_cheatsheet_outro": drawScene5b(ctx, imgs, t); break;
    }
  }
  return { draw };
}
