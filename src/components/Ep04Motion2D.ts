export const WIDTH = 1440;
export const HEIGHT = 1920;
export const FPS = 30;

// Exact 30fps frame counts locked to ops-workspace/content/ep04-hd-video/audio/tts_v1_manbo/tts_manifest.json
export const ep04Scenes = [
  { id: "s01_hook_compare", label: "S01 开场钩子：720P vs 1080P 真原片直切", frames: 327 },
  { id: "s02_bpp_and_85mm", label: "S02 参数拆解：像素网格注水仪 + 85mm 扫描框", frames: 822 },
  { id: "s03_save_credits", label: "S03 选模型省积分：废片烧钱陷阱 + 三档漏斗", frames: 656 },
  { id: "s04_prompt_switches", label: "S04 提示词三开关：85mm + 暖光卷帘 + 控噪点", frames: 597 },
  { id: "s05_post_upscale_export", label: "S05 后期闭环：2K 放大镜 + 60帧腰斩 + 剪映5参数", frames: 842 },
  { id: "s06_outro_showcase", label: "S06 2K成片高光 + 兜导片尾收口", frames: 339 },
] as const;

export type Ep04SceneId = typeof ep04Scenes[number]["id"];

const FONT = '"PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif';
const FONT_MONO = '"SF Mono", Menlo, Monaco, monospace';

// Tech-Cinema Lab Palette (clean dark slate, high contrast, zero bitrate-eating noise)
const C = {
  bg: "#0E1117",
  panel: "rgba(21, 26, 36, 0.94)",
  panel2: "rgba(30, 37, 50, 0.92)",
  border: "rgba(130, 152, 190, 0.24)",
  gold: "#F2A949",
  goldLight: "#FBE0B4",
  cyan: "#38BDF8",
  cyanSoft: "rgba(56, 189, 248, 0.16)",
  jade: "#22C58B",
  jadeSoft: "rgba(34, 197, 139, 0.16)",
  red: "#EF4444",
  redSoft: "rgba(239, 68, 68, 0.18)",
  ivory: "#F6F4EE",
  muted: "#9AA5B8",
  ink: "#12161F",
};

const ASSET_MAP: Record<string, string> = {
  capy: "ep04-hd-video/assets/capybara.png",
  seedance720: "ep04-hd-video/assets/ice_spear_seedance_720p.png",
  magi1080: "ep04-hd-video/assets/ice_spear_magi2_1080p.png",
  u07Flash: "ep04-hd-video/assets/u07_flash_2k.png",
  u14Flat: "ep04-hd-video/assets/u14_flat_before.jpg",
  u14Warm: "ep04-hd-video/assets/u14_warm_after.png",
  u14Vid720: "ep04-hd-video/assets/u14_vid_720p.png",
  u14Vid2k: "ep04-hd-video/assets/u14_vid_2k.png",
  u14Closeup: "ep04-hd-video/assets/u14_closeup_2k.png",
  poster: "ep04-hd-video/assets/ep01_poster_3x4.png",
};

type ImgMap = Record<string, HTMLImageElement>;

function clamp01(v: number) { return Math.max(0, Math.min(1, v)); }
function easeOutCubic(t: number) { const c = clamp01(t); return 1 - Math.pow(1 - c, 3); }
function easeOutExpo(t: number) { const c = clamp01(t); return c === 1 ? 1 : 1 - Math.pow(2, -10 * c); }
function easeOutBack(t: number) {
  const c = clamp01(t);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}
function snap(t: number, at: number, dur = 0.30) { return easeOutExpo((t - at) / dur); }
function pop(t: number, at: number, dur = 0.34) { return easeOutBack((t - at) / dur); }
function lerp(a: number, b: number, t: number) { return a + (b - a) * clamp01(t); }

function drawLabBg(ctx: CanvasRenderingContext2D, t: number) {
  ctx.fillStyle = C.bg;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  const g1 = ctx.createRadialGradient(
    WIDTH * 0.25 + Math.sin(t * 0.5) * 36, HEIGHT * 0.22, 40,
    WIDTH * 0.25, HEIGHT * 0.22, 1100,
  );
  g1.addColorStop(0, "rgba(56, 189, 248, 0.14)");
  g1.addColorStop(1, "rgba(14, 17, 23, 0)");
  ctx.fillStyle = g1;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  const g2 = ctx.createRadialGradient(WIDTH * 0.82, HEIGHT * 0.72, 40, WIDTH * 0.82, HEIGHT * 0.72, 920);
  g2.addColorStop(0, "rgba(242, 169, 73, 0.12)");
  g2.addColorStop(1, "rgba(14, 17, 23, 0)");
  ctx.fillStyle = g2;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  ctx.save();
  ctx.strokeStyle = "rgba(255, 255, 255, 0.032)";
  ctx.lineWidth = 1.5;
  for (let x = 120; x < WIDTH; x += 180) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, HEIGHT); ctx.stroke();
  }
  for (let y = 160; y < HEIGHT; y += 180) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(WIDTH, y); ctx.stroke();
  }
  ctx.restore();
}

function drawHeader(ctx: CanvasRenderingContext2D, imgs: ImgMap, rightText = "EP04 · AI视频高清与省积分") {
  ctx.save();
  const capy = imgs.capy;
  if (capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(64, 52, 50, 50, 14); ctx.clip();
    ctx.drawImage(capy, 64, 52, 50, 50);
    ctx.restore();
    ctx.strokeStyle = "rgba(242, 169, 73, 0.78)";
    ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.roundRect(64, 52, 50, 50, 14); ctx.stroke();
  }
  ctx.font = `700 28px ${FONT}`;
  ctx.fillStyle = "rgba(246, 244, 238, 0.90)";
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText("兜导AIGC", 128, 77);

  ctx.textAlign = "right";
  ctx.font = `600 25px ${FONT_MONO}`;
  ctx.fillStyle = "rgba(242, 169, 73, 0.88)";
  ctx.fillText(rightText, WIDTH - 64, 77);
  ctx.restore();
}

function drawClapperboard(ctx: CanvasRenderingContext2D, imgs: ImgMap, num: string, title: string, sub: string, t: number) {
  drawLabBg(ctx, t);
  const p = pop(t, 0.02, 0.34);
  ctx.save();
  ctx.translate(WIDTH / 2, HEIGHT * 0.45);
  ctx.scale(p, p);

  const w = 1120, h = 560, x = -w / 2, y = -h / 2;
  ctx.fillStyle = "#161C28";
  ctx.beginPath(); ctx.roundRect(x, y, w, h, 36); ctx.fill();
  ctx.strokeStyle = "rgba(242, 169, 73, 0.55)";
  ctx.lineWidth = 4;
  ctx.stroke();

  // Top diagonal stripe clapper bar
  ctx.save();
  ctx.beginPath(); ctx.roundRect(x, y, w, 92, [36, 36, 0, 0]); ctx.clip();
  ctx.fillStyle = "#1E2636";
  ctx.fillRect(x, y, w, 92);
  ctx.fillStyle = C.red;
  for (let sx = x - 120; sx < x + w + 120; sx += 110) {
    ctx.beginPath();
    ctx.moveTo(sx, y); ctx.lineTo(sx + 54, y);
    ctx.lineTo(sx + 18, y + 92); ctx.lineTo(sx - 36, y + 92);
    ctx.closePath(); ctx.fill();
  }
  ctx.restore();

  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.font = `900 120px ${FONT_MONO}`;
  ctx.fillStyle = C.gold;
  ctx.fillText(num, x + 76, y + 235);

  ctx.font = `800 66px ${FONT}`;
  ctx.fillStyle = C.ivory;
  ctx.fillText(title, x + 76, y + 365);

  ctx.font = `600 34px ${FONT}`;
  ctx.fillStyle = C.muted;
  ctx.fillText(sub, x + 76, y + 450);

  if (imgs.capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(x + w - 210, y + h - 210, 156, 156, 34); ctx.clip();
    ctx.drawImage(imgs.capy, x + w - 210, y + h - 210, 156, 156);
    ctx.restore();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.roundRect(x + w - 210, y + h - 210, 156, 156, 34); ctx.stroke();
  }
  ctx.restore();
}

function drawImageCover(
  ctx: CanvasRenderingContext2D, img: HTMLImageElement,
  x: number, y: number, w: number, h: number,
  radius = 24, border?: string, borderW = 3, focusX = 0.5, focusY = 0.5, zoom = 1.0,
) {
  ctx.save();
  ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.clip();
  const ir = img.width / img.height;
  const tr = w / h;
  let sw = img.width, sh = img.height;
  if (ir > tr) sw = img.height * tr; else sh = img.width / tr;
  sw /= zoom; sh /= zoom;
  const sx = Math.max(0, Math.min(img.width - sw, (img.width - sw) * focusX));
  const sy = Math.max(0, Math.min(img.height - sh, (img.height - sh) * focusY));
  ctx.drawImage(img, sx, sy, sw, sh, x, y, w, h);
  ctx.restore();
  if (border) {
    ctx.save();
    ctx.strokeStyle = border; ctx.lineWidth = borderW;
    ctx.beginPath(); ctx.roundRect(x, y, w, h, radius); ctx.stroke();
    ctx.restore();
  }
}

function drawPill(ctx: CanvasRenderingContext2D, cx: number, cy: number, text: string, bg: string, fg: string, fontSize = 32, padX = 28, padY = 14) {
  ctx.save();
  ctx.font = `700 ${fontSize}px ${FONT}`;
  const tw = ctx.measureText(text).width;
  const w = tw + padX * 2, h = fontSize + padY * 2;
  ctx.fillStyle = bg;
  ctx.beginPath(); ctx.roundRect(cx - w / 2, cy - h / 2, w, h, h / 2); ctx.fill();
  ctx.fillStyle = fg;
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(text, cx, cy + 1);
  ctx.restore();
}

function drawHeadline(ctx: CanvasRenderingContext2D, title: string, accent?: string, y = 174, alpha = 1) {
  ctx.save();
  ctx.globalAlpha = clamp01(alpha);
  ctx.font = `800 58px ${FONT}`;
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  if (accent && title.includes(accent)) {
    const i = title.indexOf(accent);
    const a = title.slice(0, i), b = title.slice(i + accent.length);
    let x = 68;
    ctx.fillStyle = C.ivory; ctx.fillText(a, x, y); x += ctx.measureText(a).width;
    ctx.fillStyle = C.gold; ctx.fillText(accent, x, y); x += ctx.measureText(accent).width;
    ctx.fillStyle = C.ivory; ctx.fillText(b, x, y);
  } else {
    ctx.fillStyle = C.ivory;
    ctx.fillText(title, 68, y);
  }
  ctx.restore();
}

// =========================================================================
// S01: HOOK — 720P vs 1080P Split-Screen Comparison + Kinetic Title
// =========================================================================
function drawS01(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  drawLabBg(ctx, t);
  drawHeader(ctx, imgs, "从零做AI短剧 · EP04");

  const cardX = 64, cardW = WIDTH - 128, cardH = 668;
  const topY = 138, botY = 858;
  const z = 1.0 + 0.04 * clamp01(t / 10.9);

  drawImageCover(ctx, imgs.seedance720, cardX, topY, cardW, cardH, 28, "rgba(34, 197, 139, 0.82)", 4, 0.5, 0.45, z);
  drawImageCover(ctx, imgs.magi1080, cardX, botY, cardW, cardH, 28, "rgba(239, 68, 68, 0.72)", 4, 0.52, 0.40, z);

  // Corner badges
  drawPill(ctx, cardX + 215, topY + 52, "Seedance 2.5 · 标称 720P", "rgba(18, 22, 31, 0.86)", C.jade, 28, 22, 10);
  drawPill(ctx, cardX + 195, botY + 52, "MAGI-2 · 标称 1080P", "rgba(18, 22, 31, 0.86)", "#FF8A8A", 28, 22, 10);

  // Center VS badge pops at 0.2s
  const vsScale = pop(t, 0.15, 0.35);
  ctx.save();
  ctx.translate(WIDTH / 2, (topY + cardH + botY) / 2);
  ctx.scale(vsScale, vsScale);
  drawPill(ctx, 0, 0, "同一句提示词 · 720P 反杀 1080P ？", C.gold, C.ink, 34, 34, 14);
  ctx.restore();

  // Headline banner at bottom-above-subtitle safe area (t >= 0.4s)
  const hAlpha = snap(t, 0.35, 0.35);
  ctx.save();
  ctx.globalAlpha = hAlpha;
  ctx.fillStyle = "rgba(14, 17, 23, 0.84)";
  ctx.beginPath(); ctx.roundRect(64, 1554, WIDTH - 128, 128, 24); ctx.fill();
  ctx.strokeStyle = "rgba(242, 169, 73, 0.55)"; ctx.lineWidth = 2.5; ctx.stroke();
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `900 54px ${FONT}`;
  ctx.fillStyle = C.ivory;
  ctx.fillText("别再被 1080P 骗了！", WIDTH / 2, 1598);
  ctx.font = `600 29px ${FONT}`;
  ctx.fillStyle = C.goldLight;
  ctx.fillText("4 个通俗视频参数，教你出真高清 + 省一半积分", WIDTH / 2, 1648);
  ctx.restore();
}

// =========================================================================
// S02: WATER-IN-GRID BPP VISUALIZER + 85mm FACE PIXEL SCANNER
// =========================================================================
function drawTankGrid(
  ctx: CanvasRenderingContext2D,
  x: number, y: number, w: number, h: number,
  cols: number, rows: number, fillRatio: number,
  accent: string, softFill: string,
  title: string, resLabel: string, mbpsText: string, bppText: string, badge: string,
  t: number,
) {
  ctx.save();
  // Card shell
  ctx.fillStyle = C.panel;
  ctx.beginPath(); ctx.roundRect(x, y, w, h, 28); ctx.fill();
  ctx.strokeStyle = accent; ctx.lineWidth = 3; ctx.stroke();

  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `800 38px ${FONT}`; ctx.fillStyle = C.ivory;
  ctx.fillText(title, x + w / 2, y + 54);
  ctx.font = `600 26px ${FONT_MONO}`; ctx.fillStyle = C.muted;
  ctx.fillText(resLabel, x + w / 2, y + 100);

  // Glass tank area
  const tx = x + 44, ty = y + 148, tw = w - 88, th = 420;
  ctx.save();
  ctx.beginPath(); ctx.roundRect(tx, ty, tw, th, 18); ctx.clip();
  ctx.fillStyle = "#0B0E14";
  ctx.fillRect(tx, ty, tw, th);

  // Liquid rising with gentle wave
  const waterH = th * clamp01(fillRatio);
  const wy = ty + th - waterH;
  ctx.fillStyle = softFill;
  ctx.beginPath();
  ctx.moveTo(tx, ty + th);
  ctx.lineTo(tx, wy);
  for (let px = 0; px <= tw; px += 16) {
    const wave = Math.sin(px * 0.045 + t * 5.2) * (waterH > 8 ? 6 : 1);
    ctx.lineTo(tx + px, wy + wave);
  }
  ctx.lineTo(tx + tw, ty + th);
  ctx.closePath();
  ctx.fill();

  // Bright meniscus line
  if (waterH > 4) {
    ctx.strokeStyle = accent;
    ctx.lineWidth = 4;
    ctx.beginPath();
    for (let px = 0; px <= tw; px += 16) {
      const wave = Math.sin(px * 0.045 + t * 5.2) * 6;
      if (px === 0) ctx.moveTo(tx + px, wy + wave);
      else ctx.lineTo(tx + px, wy + wave);
    }
    ctx.stroke();
  }

  // Pixel grid cells overlay
  ctx.strokeStyle = "rgba(255, 255, 255, 0.16)";
  ctx.lineWidth = 1.4;
  for (let c = 1; c < cols; c++) {
    const gx = tx + (tw * c) / cols;
    ctx.beginPath(); ctx.moveTo(gx, ty); ctx.lineTo(gx, ty + th); ctx.stroke();
  }
  for (let r = 1; r < rows; r++) {
    const gy = ty + (th * r) / rows;
    ctx.beginPath(); ctx.moveTo(tx, gy); ctx.lineTo(tx + tw, gy); ctx.stroke();
  }
  ctx.restore();

  // Tank border
  ctx.strokeStyle = "rgba(255, 255, 255, 0.25)";
  ctx.lineWidth = 2.5;
  ctx.beginPath(); ctx.roundRect(tx, ty, tw, th, 18); ctx.stroke();

  // Stats below tank
  ctx.font = `700 30px ${FONT_MONO}`; ctx.fillStyle = C.ivory;
  ctx.fillText(`码率 ${mbpsText}`, x + w / 2, y + 618);

  ctx.font = `900 58px ${FONT_MONO}`; ctx.fillStyle = accent;
  ctx.fillText(bppText, x + w / 2, y + 694);

  drawPill(ctx, x + w / 2, y + 772, badge, softFill, accent, 28, 26, 10);
  ctx.restore();
}

function drawS02(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.80) {
    drawClapperboard(ctx, imgs, "01", "为什么 720P 反而更清？", "BPP 单像素密度 · 一桶水倒进格子秒懂", t);
    return;
  }
  drawLabBg(ctx, t);
  drawHeader(ctx, imgs, "01 · BPP 单像素密度揭秘");

  if (t < 19.60) {
    drawHeadline(ctx, "同样倒水进格子，谁分得满？", "谁分得满", 174, snap(t, 0.85));

    // Formula bar
    ctx.save();
    ctx.fillStyle = C.panel2;
    ctx.beginPath(); ctx.roundRect(68, 232, WIDTH - 136, 98, 22); ctx.fill();
    ctx.strokeStyle = "rgba(56, 189, 248, 0.45)"; ctx.lineWidth = 2; ctx.stroke();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `800 34px ${FONT_MONO}`; ctx.fillStyle = C.cyan;
    ctx.fillText("BPP = 视频码率 ÷ (宽 × 高 × 帧率)", WIDTH / 2, 266);
    ctx.font = `600 26px ${FONT}`; ctx.fillStyle = C.muted;
    ctx.fillText("通俗讲：每一格像素分到的“信息水量”", WIDTH / 2, 306);
    ctx.restore();

    // Animated fill progress synced to voiceover:
    // Left 1080P fills around 8.8..12.8s; Right 720P fills around 14.0..17.2s
    const fillLeft = lerp(0.05, 0.24, (t - 8.5) / 3.2);
    const fillRight = lerp(0.05, 0.86, (t - 13.8) / 3.0);

    const colW = 620, colH = 825, topY = 368;
    drawTankGrid(
      ctx, 68, topY, colW, colH,
      14, 10, fillLeft,
      C.red, "rgba(239, 68, 68, 0.34)",
      "MAGI-2（标称 1080P）", "207 万像素 · 格子多 2.25 倍",
      "7.79 Mbps", "0.150 bpp", "水位太浅 · 涂抹发糊",
      t,
    );
    drawTankGrid(
      ctx, WIDTH - 68 - colW, topY, colW, colH,
      8, 6, fillRight,
      C.gold, "rgba(242, 169, 73, 0.42)",
      "Seedance 2.5（720P）", "92 万像素 · 格子紧凑",
      "9.46 Mbps", "0.428 bpp", "水量拉满 · 锐利通透",
      t,
    );

    // 2.85x burst badge at 16.8s
    if (t >= 16.7) {
      const s = pop(t, 16.7, 0.38);
      ctx.save();
      ctx.translate(WIDTH / 2, 1345);
      ctx.scale(s, s);
      ctx.fillStyle = C.gold;
      ctx.beginPath(); ctx.roundRect(-520, -82, 1040, 164, 30); ctx.fill();
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.font = `900 58px ${FONT}`; ctx.fillStyle = C.ink;
      ctx.fillText("实测结论：单像素密度 = 2.85 倍！", 0, -18);
      ctx.font = `700 32px ${FONT}`; ctx.fillStyle = "#3B2810";
      ctx.fillText("720P 码率更高 + 格子更紧 → 肉眼完胜伪 1080P", 0, 40);
      ctx.restore();
    } else {
      ctx.save();
      ctx.fillStyle = C.panel;
      ctx.beginPath(); ctx.roundRect(68, 1255, WIDTH - 136, 168, 26); ctx.fill();
      ctx.strokeStyle = C.border; ctx.lineWidth = 2; ctx.stroke();
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.font = `700 36px ${FONT}`; ctx.fillStyle = C.ivory;
      ctx.fillText("ffprobe 原片拆包实测中…", WIDTH / 2, 1316);
      ctx.font = `600 28px ${FONT}`; ctx.fillStyle = C.muted;
      ctx.fillText("27 MB (7.79 Mbps) vs 32 MB (9.46 Mbps)", WIDTH / 2, 1372);
      ctx.restore();
    }
    return;
  }

  // 19.60..27.40s: 85mm Effective Face Pixel Scanner on real 18.5s frames
  const lt = t - 19.60;
  drawHeadline(ctx, "第二刀：85mm 特写 vs 偷懒全景", "85mm 特写", 174, snap(lt, 0));

  const x = 68, w = WIDTH - 136, h = 610;
  const y1 = 236, y2 = 918;
  drawImageCover(ctx, imgs.seedance720, x, y1, w, h, 26, C.jade, 4, 0.5, 0.45, 1.0);
  drawImageCover(ctx, imgs.magi1080, x, y2, w, h, 26, C.red, 4, 0.5, 0.45, 1.0);

  drawPill(ctx, x + 235, y1 + 48, "Seedance 2.5 · 严格 85mm 特写", "rgba(14,17,23,0.88)", C.jade, 26, 20, 9);
  drawPill(ctx, x + 235, y2 + 48, "MAGI-2 · 偷懒拍成全景站桩", "rgba(14,17,23,0.88)", "#FF8A8A", 26, 20, 9);

  // Face bounding scan box (Top: huge face area)
  const scanP = snap(lt, 1.4, 0.45);
  if (scanP > 0) {
    ctx.save();
    ctx.globalAlpha = scanP;
    // Top face box
    ctx.strokeStyle = C.jade; ctx.lineWidth = 5;
    ctx.strokeRect(x + w * 0.42, y1 + h * 0.16, w * 0.25, h * 0.52);
    drawPill(ctx, x + w * 0.80, y1 + h * 0.36, "人脸占满核心像素", C.jade, C.ink, 28, 22, 10);

    // Bottom tiny face box + 320% zoomed inset!
    const bx = x + w * 0.545, by = y2 + h * 0.20, bw = w * 0.105, bh = h * 0.20;
    ctx.strokeStyle = C.red; ctx.lineWidth = 5;
    ctx.strokeRect(bx, by, bw, bh);

    // Callout magnified face inset on bottom-right
    const magP = pop(lt, 3.2, 0.35);
    if (magP > 0) {
      const mx = x + w - 330, my = y2 + h - 310, mw = 290, mh = 270;
      ctx.save();
      ctx.strokeStyle = C.red; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(bx + bw, by + bh / 2); ctx.lineTo(mx, my + 70); ctx.stroke();

      ctx.beginPath(); ctx.roundRect(mx, my, mw, mh, 20); ctx.clip();
      const s = imgs.magi1080;
      ctx.drawImage(s, s.width * 0.54, s.height * 0.19, s.width * 0.11, s.height * 0.21, mx, my, mw, mh);
      ctx.restore();
      ctx.strokeStyle = C.red; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.roundRect(mx, my, mw, mh, 20); ctx.stroke();
      drawPill(ctx, mx + mw / 2, my + mh - 28, "指甲盖大 · 五官糊掉", C.red, "#fff", 24, 16, 7);
    }
    ctx.restore();
  }
}

// =========================================================================
// S03: CREDIT BURN TRAP + 3-TIER CREDIT-SAVING FUNNEL
// =========================================================================
function drawS03(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.80) {
    drawClapperboard(ctx, imgs, "02", "怎么选模型最省积分？", "废片全在烧钱 · 三档分层法", t);
    return;
  }
  drawLabBg(ctx, t);
  drawHeader(ctx, imgs, "02 · 高清又省积分的分层法");

  if (t < 8.35) {
    // Error Trap: Rolling 1080P across the whole drama burns credits on discarded takes
    drawHeadline(ctx, "误区：全剧无脑开 1080P 抽卡", "1080P 抽卡", 174, snap(t, 0.85));

    const burnProg = clamp01((t - 2.6) / 4.2);
    const drawn = Math.floor(burnProg * 10);
    const badIdx = new Set([0, 1, 3, 4, 6, 7, 8]); // 7 out of 10 discarded

    // 10 take cards (2 rows x 5 cols)
    const startX = 76, startY = 270, cw = 236, ch = 280, gap = 26;
    for (let i = 0; i < 10; i++) {
      const col = i % 5, row = Math.floor(i / 5);
      const cx = startX + col * (cw + gap);
      const cy = startY + row * (ch + 30);
      const revealed = i < drawn;
      const isBad = badIdx.has(i);

      ctx.save();
      ctx.fillStyle = !revealed ? C.panel : (isBad ? "rgba(239, 68, 68, 0.20)" : "rgba(34, 197, 139, 0.20)");
      ctx.beginPath(); ctx.roundRect(cx, cy, cw, ch, 22); ctx.fill();
      ctx.strokeStyle = !revealed ? C.border : (isBad ? C.red : C.jade);
      ctx.lineWidth = revealed ? 4 : 2; ctx.stroke();

      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.font = `700 28px ${FONT_MONO}`; ctx.fillStyle = C.muted;
      ctx.fillText(`第 ${i + 1} 抽`, cx + cw / 2, cy + 56);

      if (revealed) {
        ctx.font = `900 44px ${FONT}`;
        ctx.fillStyle = isBad ? C.red : C.jade;
        ctx.fillText(isBad ? "废片" : "保留", cx + cw / 2, cy + 150);
        ctx.font = `600 24px ${FONT}`;
        ctx.fillStyle = isBad ? "#FCA5A5" : "#A7F3D0";
        ctx.fillText(isBad ? "高倍积分打水漂" : "仅留 1 条", cx + cw / 2, cy + 220);
      } else {
        ctx.font = `700 32px ${FONT_MONO}`; ctx.fillStyle = "rgba(255,255,255,0.22)";
        ctx.fillText("1080P", cx + cw / 2, cy + 155);
      }
      ctx.restore();
    }

    // Credit bar draining fast
    const barX = 76, barY = 935, barW = WIDTH - 152, barH = 260;
    ctx.save();
    ctx.fillStyle = C.panel;
    ctx.beginPath(); ctx.roundRect(barX, barY, barW, barH, 28); ctx.fill();
    ctx.strokeStyle = C.red; ctx.lineWidth = 3; ctx.stroke();

    const rem = Math.round(lerp(100, 14, burnProg));
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.font = `800 40px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText("账号剩余积分槽", barX + 48, barY + 66);
    ctx.textAlign = "right";
    ctx.font = `900 48px ${FONT_MONO}`; ctx.fillStyle = C.red;
    ctx.fillText(`${rem}%`, barX + barW - 48, barY + 66);

    ctx.fillStyle = "#11151E";
    ctx.beginPath(); ctx.roundRect(barX + 48, barY + 118, barW - 96, 48, 24); ctx.fill();
    ctx.fillStyle = C.red;
    ctx.beginPath(); ctx.roundRect(barX + 48, barY + 118, (barW - 96) * (rem / 100), 48, 24); ctx.fill();

    ctx.textAlign = "center";
    ctx.font = `700 34px ${FONT}`; ctx.fillStyle = "#FCA5A5";
    ctx.fillText("抽 10 条废 7 条 → 70% 算力全烧在了废片上！", WIDTH / 2, barY + 214);
    ctx.restore();
    return;
  }

  // 8.35..21.87s: 3-Tier Smart Model Strategy with real EP01 frames
  drawHeadline(ctx, "实战三档省钱法：好钢花在刀刃上", "三档省钱法", 174, snap(t, 8.35));

  const tiers = [
    {
      at: 10.2,
      tag: "日常聊天 · 占 70%",
      model: "Seedance 2.5 Flash · 720P",
      metric: "实测 0.398 bpp · 照样碾压伪 1080P",
      color: C.jade,
      img: imgs.u07Flash,
    },
    {
      at: 15.5,
      tag: "打戏名场面 · 占 25%",
      model: "Seedance 2.5 · 720P",
      metric: "实测 0.428 bpp · 电影景深与动作稳",
      color: C.cyan,
      img: imgs.seedance720,
    },
    {
      at: 18.2,
      tag: "封面大特写 · 占 5%",
      model: "Seedance 2.5 · 原生 1080P",
      metric: "只在最吸睛的情绪大特写单开高档",
      color: C.gold,
      img: imgs.u14Closeup,
    },
  ];

  tiers.forEach((tr, idx) => {
    const p = snap(t, tr.at, 0.38);
    const y = 258 + idx * 412;
    ctx.save();
    ctx.globalAlpha = Math.max(0.18, p);
    const slideX = (1 - p) * 60;
    ctx.translate(slideX, 0);

    ctx.fillStyle = C.panel;
    ctx.beginPath(); ctx.roundRect(68, y, WIDTH - 136, 372, 28); ctx.fill();
    ctx.strokeStyle = p > 0.5 ? tr.color : C.border;
    ctx.lineWidth = p > 0.5 ? 4 : 2; ctx.stroke();

    // Real shot thumbnail on left
    drawImageCover(ctx, tr.img, 96, y + 32, 480, 308, 20, tr.color, 3, 0.5, 0.45);

    // Right copy
    const rx = 616;
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    drawPill(ctx, rx + 148, y + 74, tr.tag, "rgba(255,255,255,0.08)", tr.color, 26, 20, 8);
    ctx.font = `900 42px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText(tr.model, rx, y + 168);
    ctx.font = `700 30px ${FONT}`; ctx.fillStyle = tr.color;
    ctx.fillText(tr.metric, rx, y + 242);

    // Budget dots indicator
    ctx.font = `600 26px ${FONT}`; ctx.fillStyle = C.muted;
    ctx.fillText(idx === 0 ? "积分消耗：★☆☆（超省）" : idx === 1 ? "积分消耗：★★☆（高性价比）" : "积分消耗：★★★（点睛之笔）", rx, y + 308);
    ctx.restore();
  });
}

// =========================================================================
// S04: 3 ANTI-BLUR PROMPT SWITCHES (85mm + U14 Warm Light Wipe + Noise Meter)
// =========================================================================
function drawS04(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.80) {
    drawClapperboard(ctx, imgs, "03", "提示词三个防糊开关", "焦段 · 光比浅景深 · 控背景噪点", t);
    return;
  }
  drawLabBg(ctx, t);
  drawHeader(ctx, imgs, "03 · 提示词三个防糊开关");

  const activeIdx = t < 9.0 ? 0 : t < 14.6 ? 1 : 2;
  drawHeadline(ctx, "写词开这 3 个开关，画质立刻透亮", "3 个开关", 174, snap(t, 0.85));

  // Top visual stage (y = 240..1080)
  const sx = 68, sy = 240, sw = WIDTH - 136, sh = 800;
  if (activeIdx === 0) {
    // Switch 1: 85mm framing focus
    const p = snap(t, 3.8, 0.65);
    drawImageCover(ctx, imgs.seedance720, sx, sy, sw, sh, 30, C.cyan, 4, 0.5, 0.45, lerp(1.0, 1.12, p));
    // Animated viewfinder corner brackets
    ctx.save();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 6;
    const bx = sx + 220, by = sy + 70, bw = sw - 440, bh = sh - 140;
    const cl = 58;
    [[bx, by, 1, 1], [bx + bw, by, -1, 1], [bx, by + bh, 1, -1], [bx + bw, by + bh, -1, -1]].forEach(([cx, cy, dx, dy]) => {
      ctx.beginPath(); ctx.moveTo(cx, cy + dy * cl); ctx.lineTo(cx, cy); ctx.lineTo(cx + dx * cl, cy); ctx.stroke();
    });
    drawPill(ctx, WIDTH / 2, sy + sh - 62, "写死 85mm f/1.4 特写 / 中近景 → 有效像素全砸在脸上", "rgba(14,17,23,0.88)", C.gold, 30, 28, 12);
    ctx.restore();
  } else if (activeIdx === 1) {
    // Switch 2: Silky before/after luminous wipe on real U14 flat vs Seedream 5.5 warm light!
    const wipeP = easeOutCubic((t - 9.4) / 3.4);
    const splitX = sx + sw * lerp(0.12, 0.88, wipeP);

    // Base: warm after on left of wipe, flat before on right of wipe
    drawImageCover(ctx, imgs.u14Flat, sx, sy, sw, sh, 30, C.border, 3, 0.5, 0.5);
    ctx.save();
    ctx.beginPath(); ctx.roundRect(sx, sy, sw, sh, 30); ctx.clip();
    ctx.beginPath(); ctx.rect(sx, sy, splitX - sx, sh); ctx.clip();
    drawImageCover(ctx, imgs.u14Warm, sx, sy, sw, sh, 0, undefined, 0, 0.5, 0.5);
    ctx.restore();

    // Glowing divider bar
    ctx.save();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(splitX, sy); ctx.lineTo(splitX, sy + sh); ctx.stroke();
    ctx.fillStyle = C.gold;
    ctx.beginPath(); ctx.arc(splitX, sy + sh / 2, 26, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = C.ink; ctx.font = `900 24px ${FONT_MONO}`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("<>", splitX, sy + sh / 2);
    ctx.restore();

    ctx.strokeStyle = C.gold; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.roundRect(sx, sy, sw, sh, 30); ctx.stroke();

    drawPill(ctx, sx + 220, sy + 56, "暖冷侧逆光 + 浅景深", "rgba(14,17,23,0.86)", C.gold, 28, 22, 10);
    drawPill(ctx, sx + sw - 185, sy + 56, "原冷灰平光底图", "rgba(14,17,23,0.86)", C.muted, 28, 22, 10);
  } else {
    // Switch 3: Bitrate eaten by heavy snow/shake vs clean controlled scene
    const halfW = (sw - 32) / 2;
    // Left box: noisy snowstorm eating bitrate
    ctx.save();
    ctx.fillStyle = C.panel;
    ctx.beginPath(); ctx.roundRect(sx, sy, halfW, sh, 28); ctx.fill();
    ctx.strokeStyle = C.red; ctx.lineWidth = 4; ctx.stroke();

    // Simulated heavy high-frequency snow noise
    ctx.save();
    ctx.beginPath(); ctx.roundRect(sx + 28, sy + 110, halfW - 56, 400, 20); ctx.clip();
    ctx.fillStyle = "#182030"; ctx.fillRect(sx + 28, sy + 110, halfW - 56, 400);
    ctx.fillStyle = "rgba(255,255,255,0.68)";
    for (let i = 0; i < 160; i++) {
      const px = sx + 28 + ((i * 97 + t * 220) % (halfW - 56));
      const py = sy + 110 + ((i * 53 + t * 340) % 400);
      ctx.fillRect(px, py, 5, 5);
    }
    ctx.restore();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `800 36px ${FONT}`; ctx.fillStyle = C.red;
    ctx.fillText("满屏狂雪 + 剧烈乱晃", sx + halfW / 2, sy + 60);
    ctx.font = `700 32px ${FONT}`; ctx.fillStyle = "#FCA5A5";
    ctx.fillText("80% 码率全被背景噪点吃光", sx + halfW / 2, sy + 585);
    drawPill(ctx, sx + halfW / 2, sy + 690, "人物只剩 20% 码率 → 发糊", C.redSoft, C.red, 28, 22, 10);

    // Right box: clean controlled bokeh
    const rx = sx + halfW + 32;
    ctx.fillStyle = C.panel;
    ctx.beginPath(); ctx.roundRect(rx, sy, halfW, sh, 28); ctx.fill();
    ctx.strokeStyle = C.jade; ctx.lineWidth = 4; ctx.stroke();
    drawImageCover(ctx, imgs.u14Warm, rx + 28, sy + 110, halfW - 56, 400, 20, C.jade, 2.5, 0.5, 0.45);
    ctx.font = `800 36px ${FONT}`; ctx.fillStyle = C.jade;
    ctx.fillText("背景柔焦 + 稳定缓推", rx + halfW / 2, sy + 60);
    ctx.font = `700 32px ${FONT}`; ctx.fillStyle = "#A7F3D0";
    ctx.fillText("85% 码率集中给主角五官", rx + halfW / 2, sy + 585);
    drawPill(ctx, rx + halfW / 2, sy + 690, "发丝与围巾纤毫毕现", C.jadeSoft, C.jade, 28, 22, 10);
    ctx.restore();
  }

  // Bottom 3 switch cards always visible, active one lights up!
  const swLabels = [
    ["开关 01", "锁 85mm / 中近景", "像素砸在脸上"],
    ["开关 02", "拉光比 + 浅景深", "告别贴纸平光"],
    ["开关 03", "少碎雪 / 少乱晃", "不让噪点吃码率"],
  ];
  const cardW = (sw - 40) / 3;
  swLabels.forEach(([num, main, sub], i) => {
    const cx = sx + i * (cardW + 20);
    const cy = 1096;
    const isOn = i <= activeIdx;
    const isCurrent = i === activeIdx;
    ctx.save();
    ctx.fillStyle = isCurrent ? "rgba(242, 169, 73, 0.16)" : C.panel;
    ctx.beginPath(); ctx.roundRect(cx, cy, cardW, 330, 24); ctx.fill();
    ctx.strokeStyle = isCurrent ? C.gold : (isOn ? C.jade : C.border);
    ctx.lineWidth = isCurrent ? 4 : 2; ctx.stroke();

    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.font = `800 28px ${FONT_MONO}`; ctx.fillStyle = isCurrent ? C.gold : C.muted;
    ctx.fillText(num, cx + 30, cy + 56);

    // Toggle pill top right
    ctx.fillStyle = isOn ? C.jade : "#273042";
    ctx.beginPath(); ctx.roundRect(cx + cardW - 104, cy + 38, 74, 36, 18); ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.beginPath(); ctx.arc(isOn ? cx + cardW - 48 : cx + cardW - 86, cy + 56, 13, 0, Math.PI * 2); ctx.fill();

    ctx.font = `900 38px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText(main, cx + 30, cy + 160);
    ctx.font = `600 28px ${FONT}`; ctx.fillStyle = isCurrent ? C.goldLight : C.muted;
    ctx.fillText(sub, cx + 30, cy + 240);
    ctx.restore();
  });
}

// =========================================================================
// S05: 720P vs 2K 250% MAGNIFIER + 60fps BITRATE HALVING + JIANYING 5 PARAMS
// =========================================================================
function drawS05(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 0.80) {
    drawClapperboard(ctx, imgs, "04", "先剪后超 + 剪映防压糊", "2K 超分放大镜 · 60帧真相 · 5个导出参数", t);
    return;
  }
  drawLabBg(ctx, t);
  drawHeader(ctx, imgs, "04 · 先剪后超与抗压码导出");

  // Part A (0.80..9.95s): Real 720P vs 2K 250% Dual Magnifier
  if (t < 9.95) {
    drawHeadline(ctx, "剪定再一键 2K 超分，废片 0 花费", "2K 超分", 174, snap(t, 0.85));

    const sx = 68, sy = 240, sw = WIDTH - 136, sh = 740;
    drawImageCover(ctx, imgs.u14Vid2k, sx, sy, sw, sh, 28, C.gold, 4, 0.5, 0.45);
    drawPill(ctx, WIDTH / 2, sy + 52, "《这个学妹不太冷》EP01 · 剪定 28 条后批量 2K 超分", "rgba(14,17,23,0.86)", C.goldLight, 26, 26, 10);

    // Side-by-side 250% zoomed loupes below (Eye/Lashes & Red Wool Scarf!)
    const scanT = clamp01((t - 2.0) / 6.8);
    // Focus glides smoothly from eyes (0.45, 0.42) to red scarf fibers (0.64, 0.58)
    const fx = lerp(0.42, 0.62, scanT);
    const fy = lerp(0.36, 0.56, scanT);

    // Crosshair on main image
    const cxMain = sx + sw * fx, cyMain = sy + sh * fy;
    ctx.save();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.arc(cxMain, cyMain, 48, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();

    // Two large side-by-side 250% zoom comparison boxes
    const boxW = (sw - 32) / 2, boxH = 490, boxY = 1020;
    const drawZoomBox = (img: HTMLImageElement, bx: number, title: string, accent: string, sharpHint: string) => {
      ctx.save();
      ctx.beginPath(); ctx.roundRect(bx, boxY, boxW, boxH, 26); ctx.clip();
      const cw = img.width * 0.24, ch = img.height * 0.34;
      const sx0 = Math.max(0, Math.min(img.width - cw, img.width * fx - cw / 2));
      const sy0 = Math.max(0, Math.min(img.height - ch, img.height * fy - ch / 2));
      ctx.drawImage(img, sx0, sy0, cw, ch, bx, boxY, boxW, boxH);
      ctx.restore();

      ctx.strokeStyle = accent; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.roundRect(bx, boxY, boxW, boxH, 26); ctx.stroke();
      drawPill(ctx, bx + boxW / 2, boxY + 46, title, "rgba(14,17,23,0.90)", accent, 28, 22, 9);
      drawPill(ctx, bx + boxW / 2, boxY + boxH - 44, sharpHint, accent, C.ink, 26, 20, 8);
    };

    drawZoomBox(imgs.u14Vid720, sx, "720P 原片 · 250% 放大", "#94A3B8", "边缘略软 · 够挑片省积分");
    drawZoomBox(imgs.u14Vid2k, sx + boxW + 32, "2K AI 超分 · 250% 放大", C.jade, "睫毛与围巾绒毛清晰暴涨");
    return;
  }

  // Part B (9.95..19.80s): "One Bowl Split Into Two" — 30fps vs 60fps Bitrate Halving!
  if (t < 19.80) {
    const lt = t - 9.95;
    drawHeadline(ctx, "发平台怕压糊？千万别乱插 60 帧！", "别乱插 60 帧", 174, snap(lt, 0));

    // Formula reminder
    ctx.save();
    ctx.fillStyle = C.panel2;
    ctx.beginPath(); ctx.roundRect(68, 236, WIDTH - 136, 108, 24); ctx.fill();
    ctx.strokeStyle = "rgba(242, 169, 73, 0.5)"; ctx.lineWidth = 2.5; ctx.stroke();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `800 38px ${FONT_MONO}`; ctx.fillStyle = C.gold;
    ctx.fillText("单帧清晰度 = 平台码率上限 ÷ 帧率", WIDTH / 2, 274);
    ctx.font = `600 26px ${FONT}`; ctx.fillStyle = C.muted;
    ctx.fillText("抖音 / 小红书的码率天花板基本固定", WIDTH / 2, 318);
    ctx.restore();

    // Big visual bowl / bitrate split animation
    const splitAnim = easeOutExpo((lt - 4.8) / 0.85);
    const panelY = 390, panelH = 1040;
    ctx.save();
    ctx.fillStyle = C.panel;
    ctx.beginPath(); ctx.roundRect(68, panelY, WIDTH - 136, panelH, 30); ctx.fill();
    ctx.strokeStyle = C.border; ctx.lineWidth = 2.5; ctx.stroke();

    // Left column: 30fps (Full bowl = 100% single-frame quality)
    const col1X = 148, colW = 480;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `900 54px ${FONT_MONO}`; ctx.fillStyle = C.jade;
    ctx.fillText("30 fps（推荐）", col1X + colW / 2, panelY + 86);
    ctx.font = `700 30px ${FONT}`; ctx.fillStyle = C.muted;
    ctx.fillText("一整碗码率全给单帧", col1X + colW / 2, panelY + 144);

    // Tall solid jade bar
    const barBaseY = panelY + 760, maxBarH = 520;
    ctx.fillStyle = "rgba(34, 197, 139, 0.25)";
    ctx.beginPath(); ctx.roundRect(col1X + 60, barBaseY - maxBarH, colW - 120, maxBarH, 24); ctx.fill();
    ctx.strokeStyle = C.jade; ctx.lineWidth = 5; ctx.stroke();
    ctx.font = `900 68px ${FONT_MONO}`; ctx.fillStyle = C.jade;
    ctx.fillText("100%", col1X + colW / 2, barBaseY - maxBarH / 2 - 20);
    ctx.font = `700 30px ${FONT}`; ctx.fillStyle = "#A7F3D0";
    ctx.fillText("单帧饱满锐利", col1X + colW / 2, barBaseY - maxBarH / 2 + 44);

    // Right column: 60fps — splits cleanly into two half-height bars!
    const col2X = WIDTH - 148 - colW;
    ctx.font = `900 54px ${FONT_MONO}`; ctx.fillStyle = splitAnim > 0.2 ? C.red : C.gold;
    ctx.fillText("60 fps（踩坑）", col2X + colW / 2, panelY + 86);
    ctx.font = `700 30px ${FONT}`; ctx.fillStyle = splitAnim > 0.2 ? "#FCA5A5" : C.muted;
    ctx.fillText("一碗饭硬拆成两碗！", col2X + colW / 2, panelY + 144);

    const hRight = lerp(maxBarH, maxBarH * 0.5, splitAnim);
    const gapSplit = lerp(0, 26, splitAnim);
    const subW = (colW - 120 - gapSplit) / 2;
    const rx0 = col2X + 60;
    if (splitAnim < 0.02) {
      ctx.fillStyle = "rgba(242, 169, 73, 0.25)";
      ctx.beginPath(); ctx.roundRect(rx0, barBaseY - maxBarH, colW - 120, maxBarH, 24); ctx.fill();
      ctx.strokeStyle = C.gold; ctx.lineWidth = 5; ctx.stroke();
    } else {
      for (let k = 0; k < 2; k++) {
        const bx = rx0 + k * (subW + gapSplit);
        ctx.fillStyle = "rgba(239, 68, 68, 0.26)";
        ctx.beginPath(); ctx.roundRect(bx, barBaseY - hRight, subW, hRight, 20); ctx.fill();
        ctx.strokeStyle = C.red; ctx.lineWidth = 4; ctx.stroke();
        ctx.font = `900 46px ${FONT_MONO}`; ctx.fillStyle = C.red;
        ctx.fillText("50%", bx + subW / 2, barBaseY - hRight / 2);
      }
      // Red dashed ceiling showing lost clarity
      ctx.setLineDash([12, 10]);
      ctx.strokeStyle = "rgba(239, 68, 68, 0.65)"; ctx.lineWidth = 3;
      ctx.strokeRect(rx0, barBaseY - maxBarH, colW - 120, maxBarH - hRight - 14);
      ctx.setLineDash([]);
      ctx.font = `700 30px ${FONT}`; ctx.fillStyle = "#FCA5A5";
      ctx.fillText("单帧清晰度", col2X + colW / 2, barBaseY - maxBarH + 92);
      ctx.font = `900 36px ${FONT}`; ctx.fillStyle = C.red;
      ctx.fillText("直接腰斩 -50%", col2X + colW / 2, barBaseY - maxBarH + 142);
    }

    // Bottom takeaway pill
    drawPill(ctx, WIDTH / 2, panelY + 915, "剧情/教学锁 30fps（或原生 24fps），把码率全留给单帧画质", "rgba(242, 169, 73, 0.16)", C.goldLight, 30, 34, 14);
    ctx.restore();
    return;
  }

  // Part C (19.80..28.07s): JianYing 5 Anti-Compression Export Dashboard
  const lt = t - 19.80;
  drawHeadline(ctx, "剪映导出抄这 5 个参数，抗压不糊", "5 个参数", 174, snap(lt, 0));

  const params = [
    { at: 2.1, k: "01 分辨率", v: "2K 或 4K", desc: "触发平台高档码率池，不被 1080P 低档压惨", color: C.gold },
    { at: 3.1, k: "02 视频编码", v: "HEVC (H.265)", desc: "同等码率细节比 H.264 多保留约 40%", color: C.cyan },
    { at: 4.1, k: "03 帧率", v: "30 fps（锁定）", desc: "不盲升 60 帧，守住每帧高 BPP", color: C.jade },
    { at: 5.4, k: "04 码率", v: "更高", desc: "拉高源片底子，给二次压码留足余量", color: C.gold },
    { at: 6.4, k: "05 整体调节", v: "锐化 +12", desc: "提前抵消平台压缩带来的边缘发软", color: C.cyan },
  ];

  params.forEach((p, idx) => {
    const a = snap(lt, p.at, 0.30);
    const y = 252 + idx * 242;
    ctx.save();
    ctx.globalAlpha = Math.max(0.24, a);
    ctx.translate((1 - a) * 44, 0);

    ctx.fillStyle = a > 0.5 ? C.panel2 : C.panel;
    ctx.beginPath(); ctx.roundRect(68, y, WIDTH - 136, 212, 26); ctx.fill();
    ctx.strokeStyle = a > 0.5 ? p.color : C.border;
    ctx.lineWidth = a > 0.5 ? 4 : 2; ctx.stroke();

    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.font = `700 30px ${FONT_MONO}`; ctx.fillStyle = C.muted;
    ctx.fillText(p.k, 114, y + 66);

    ctx.font = `900 50px ${FONT}`; ctx.fillStyle = p.color;
    ctx.fillText(p.v, 114, y + 142);

    ctx.textAlign = "right";
    ctx.font = `600 28px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText(p.desc, WIDTH - 114, y + 108);
    ctx.restore();
  });
}

// =========================================================================
// S06: 2K SHOWCASE + CAPYBARA SIGN-OFF
// =========================================================================
function drawS06(ctx: CanvasRenderingContext2D, imgs: ImgMap, t: number) {
  if (t < 5.95) {
    drawLabBg(ctx, t);
    const z = 1.0 + 0.05 * clamp01(t / 5.95);
    drawImageCover(ctx, imgs.poster, 0, 0, WIDTH, HEIGHT, 0, undefined, 0, 0.5, 0.38, z);

    // Subtle dark gradient top & bottom for legibility
    const grad = ctx.createLinearGradient(0, HEIGHT * 0.55, 0, HEIGHT);
    grad.addColorStop(0, "rgba(14, 17, 23, 0)");
    grad.addColorStop(1, "rgba(14, 17, 23, 0.92)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, HEIGHT * 0.55, WIDTH, HEIGHT * 0.45);

    drawHeader(ctx, imgs, "全链路 4K 实战成片");

    const p = snap(t, 0.3, 0.4);
    ctx.save();
    ctx.globalAlpha = p;
    ctx.fillStyle = "rgba(14, 17, 23, 0.82)";
    ctx.beginPath(); ctx.roundRect(68, 1290, WIDTH - 136, 224, 28); ctx.fill();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 3; ctx.stroke();

    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `900 50px ${FONT}`; ctx.fillStyle = C.ivory;
    ctx.fillText("《这个学妹不太冷》EP01 · 6分钟 4K 原创剧", WIDTH / 2, 1366);
    ctx.font = `700 32px ${FONT}`; ctx.fillStyle = C.goldLight;
    ctx.fillText("@白七七 ｜ 实测 BPP 参数表 & 导出清单已放资料库", WIDTH / 2, 1446);
    ctx.restore();
    return;
  }

  // Clean brand sign-off
  const lt = t - 5.95;
  drawLabBg(ctx, t);
  const p = pop(lt, 0.0, 0.34);
  ctx.save();
  ctx.translate(WIDTH / 2, 660);
  ctx.scale(p, p);
  if (imgs.capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(-130, -130, 260, 260, 56); ctx.clip();
    ctx.drawImage(imgs.capy, -130, -130, 260, 260);
    ctx.restore();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.roundRect(-130, -130, 260, 260, 56); ctx.stroke();
  }
  ctx.restore();

  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `900 78px ${FONT}`; ctx.fillStyle = C.ivory;
  ctx.fillText("兜导AIGC", WIDTH / 2, 910);
  ctx.font = `700 38px ${FONT}`; ctx.fillStyle = C.goldLight;
  ctx.fillText("从零做 AI 短剧 · 全流程实战", WIDTH / 2, 992);

  const qScale = pop(lt, 0.35, 0.36);
  ctx.save();
  ctx.translate(WIDTH / 2, 1150);
  ctx.scale(qScale, qScale);
  drawPill(ctx, 0, 0, "人脸糊 还是 平台压糊？评论区聊聊", C.red, "#fff", 38, 42, 18);
  ctx.restore();
}

export async function buildEp04MotionEngine(canvas: HTMLCanvasElement, signal: AbortSignal) {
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

  function draw(id: Ep04SceneId, t: number) {
    switch (id) {
      case "s01_hook_compare": drawS01(ctx, imgs, t); break;
      case "s02_bpp_and_85mm": drawS02(ctx, imgs, t); break;
      case "s03_save_credits": drawS03(ctx, imgs, t); break;
      case "s04_prompt_switches": drawS04(ctx, imgs, t); break;
      case "s05_post_upscale_export": drawS05(ctx, imgs, t); break;
      case "s06_outro_showcase": drawS06(ctx, imgs, t); break;
    }
  }
  return { draw };
}
