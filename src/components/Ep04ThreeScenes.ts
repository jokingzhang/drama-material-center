import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

export const WIDTH = 1440;
export const HEIGHT = 1920;
export const FPS = 30;

// Exact 30fps frame counts synced to ops-workspace/content/ep04-hd-video/audio/tts_v3_manbo/tts_manifest.json
export const ep04ThreeScenes = [
  { id: "ep04_3d_roadmap", label: "S01 3D三步路线图（选模型/写词/导出）", frames: 188 },
  { id: "ep04_3d_step1_model", label: "S02 3D像素水箱 + 3D废片抽卡 + 3D旋转木马三档展台", frames: 1147 },
  { id: "ep04_3d_step2_prompt", label: "S03 3D 85mm景别框 + 3D暖光激光扫光", frames: 559 },
  { id: "ep04_3d_step3_export", label: "S04 3D 60帧激光腰斩 + 3D剪映参数台", frames: 520 },
] as const;

export type Ep04ThreeSceneId = typeof ep04ThreeScenes[number]["id"];

const PI = Math.PI;
const FONT = '"PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif';
const FONT_MONO = '"SF Mono", Menlo, Monaco, monospace';

const ASSET_FILES: Record<string, string> = {
  capy: "ep04-hd-video/assets/capybara.png",
  seedance720: "ep04-hd-video/assets/ice_spear_seedance_720p.png",
  magi1080: "ep04-hd-video/assets/ice_spear_magi2_1080p.png",
  u07Flash: "ep04-hd-video/assets/u07_flash_2k.png",
  u14Flat: "ep04-hd-video/assets/u14_flat_before.jpg",
  u14Warm: "ep04-hd-video/assets/u14_warm_after.png",
  u14Closeup: "ep04-hd-video/assets/u14_closeup_2k.png",
};

const GOLD = 0xf0a850;
const CYAN = 0x38bdf8;
const JADE = 0x22c58b;
const RED = 0xe84840;

type Position = [number, number, number];
type Textures = Record<string, T.Texture>;
type Animate = (t: number) => void;

function clamp01(v: number) { return Math.max(0, Math.min(1, v)); }
function mix(a: number, b: number, t: number) { return a + (b - a) * clamp01(t); }
function easeOutCubic(t: number) { const c = clamp01(t); return 1 - Math.pow(1 - c, 3); }
function easeOutExpo(t: number) { const c = clamp01(t); return c === 1 ? 1 : 1 - Math.pow(2, -10 * c); }
function easeOutBack(t: number) {
  const c = clamp01(t);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}
function snap(t: number, at: number, dur = 0.42) { return easeOutExpo((t - at) / dur); }
function pop(t: number, at: number, dur = 0.42) { return easeOutBack((t - at) / dur); }

function material(color: number, metalness = 0.3, roughness = 0.34) {
  return new T.MeshStandardMaterial({ color, metalness, roughness });
}
function ink(color: number) {
  return new T.MeshBasicMaterial({ color, toneMapped: false });
}
function glass(color: number, opacity = 0.32) {
  return new T.MeshPhysicalMaterial({
    color, roughness: 0.12, metalness: 0.14, clearcoat: 1,
    transparent: true, opacity, depthWrite: false,
  });
}
function group(parent: T.Object3D) { const g = new T.Group(); parent.add(g); return g; }
function mesh(parent: T.Object3D, geo: T.BufferGeometry, mat: T.Material | T.Material[], x = 0, y = 0, z = 0) {
  const m = new T.Mesh(geo, mat);
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}
function box(parent: T.Object3D, w: number, h: number, d: number, mat: T.Material, x = 0, y = 0, z = 0) {
  return mesh(parent, new T.BoxGeometry(w, h, d), mat, x, y, z);
}
function ring(parent: T.Object3D, r: number, tube: number, mat: T.Material) {
  return mesh(parent, new T.TorusGeometry(r, tube, 14, 96), mat);
}
function aim(camera: T.PerspectiveCamera, pos: Position, target: Position) {
  camera.position.set(...pos);
  camera.lookAt(...target);
}

function makeLabelTex(w: number, h: number, drawFn: (ctx: CanvasRenderingContext2D, w: number, h: number) => void) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d")!;
  drawFn(ctx, w, h);
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

function makeSlabCard(parent: T.Object3D, w: number, h: number, depth: number, borderColor: number, faceTex: T.Texture) {
  const g = group(parent);
  const body = mesh(g, new RoundedBoxGeometry(w + 0.14, h + 0.14, depth, 3, 0.045), material(0x1f2533, 0.52, 0.30));
  const rim = box(body, w + 0.05, h + 0.05, 0.024, material(borderColor, 0.45, 0.25), 0, 0, depth / 2 + 0.01);
  mesh(rim, new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: faceTex, toneMapped: false }), 0, 0, 0.014);
  return { g, rim };
}

function makePodium(parent: T.Object3D, x: number, y: number, z: number, r: number, color: number) {
  const s = group(parent);
  s.position.set(x, y, z);
  mesh(s, new T.CylinderGeometry(r, r * 1.07, 0.22, 72), material(0x232938, 0.55, 0.34));
  mesh(s, new T.CylinderGeometry(r * 0.93, r, 0.08, 72), material(0x3a4358, 0.42, 0.28), 0, 0.13);
  const rMesh = ring(s, r, 0.016, ink(color));
  rMesh.rotation.x = PI / 2;
  rMesh.position.y = 0.095;
  return s;
}

function makeLaser(parent: T.Object3D, length: number, color: number, vertical = false) {
  const beam = group(parent);
  const dims: [number, number] = vertical ? [0.018, length] : [length, 0.018];
  box(beam, dims[0], dims[1], 0.02, ink(0xfff1dc));
  for (const [spread, op] of [[0.055, 0.80], [0.14, 0.26]]) {
    const gw = vertical ? spread : length;
    const gh = vertical ? length : spread;
    box(beam, gw, gh, 0.014, new T.MeshBasicMaterial({
      color, transparent: true, opacity: op, blending: T.AdditiveBlending, depthWrite: false,
    }), 0, 0, -0.002);
  }
  return beam;
}

interface Set3D {
  root: T.Group;
  textures: Textures;
  camera: T.PerspectiveCamera;
  keyLight: T.DirectionalLight;
}

// =========================================================================
// 1. 3D ROADMAP (6.27s): 3 Floating Beveled 3D Cards ("选模型 / 写词 / 导出")
// =========================================================================
function buildRoadmap({ root, camera }: Set3D): Animate {
  const items = [
    { num: "01", title: "选对模型", sub: "别迷信 1080P · 三档最省积分", col: "#F0A850", hex: GOLD, at: 2.35 },
    { num: "02", title: "写好提示词", sub: "85mm 特写 + 光影防糊开关", col: "#38BDF8", hex: CYAN, at: 3.10 },
    { num: "03", title: "超分与导出", sub: "先剪后超 2K + 锁 30 帧不压糊", col: "#22C58B", hex: JADE, at: 3.85 },
  ];

  const cards = items.map((it, idx) => {
    const tex = makeLabelTex(880, 340, (ctx, w, h) => {
      ctx.fillStyle = "#161B26";
      ctx.fillRect(0, 0, w, h);
      const gr = ctx.createLinearGradient(0, 0, w, h);
      gr.addColorStop(0, "rgba(255,255,255,0.06)");
      gr.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = gr;
      ctx.fillRect(0, 0, w, h);

      ctx.fillStyle = it.col;
      ctx.fillRect(0, 0, 22, h);

      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.font = `900 120px ${FONT_MONO}`;
      ctx.fillStyle = it.col;
      ctx.fillText(it.num, 64, h * 0.50);

      ctx.font = `900 72px ${FONT}`;
      ctx.fillStyle = "#F6F4EE";
      ctx.fillText(it.title, 250, h * 0.38);

      ctx.font = `600 36px ${FONT}`;
      ctx.fillStyle = "#B4C0D4";
      ctx.fillText(it.sub, 250, h * 0.70);
    });
    const slab = makeSlabCard(root, 3.65, 1.42, 0.18, it.hex, tex);
    slab.g.position.set(0, 1.65 - idx * 1.68, -0.4);
    return { ...slab, ...it };
  });

  const halo = ring(root, 3.2, 0.022, ink(GOLD));
  halo.position.set(0, 0.25, -4.2);

  return t => {
    halo.rotation.set(0.32 + Math.sin(t * 1.1) * 0.1, t * 0.45, 0.2);
    cards.forEach((c, idx) => {
      const enter = snap(t, 0.12 + idx * 0.18, 0.55);
      const active = snap(t, c.at, 0.36);
      const baseY = 1.62 - idx * 1.62;
      c.g.position.set(
        mix(idx % 2 ? 2.4 : -2.4, 0, enter),
        baseY + Math.sin(t * 2.0 + idx) * 0.045,
        mix(-2.6, 0.0, enter) + active * 0.48,
      );
      c.g.rotation.set(
        mix(0.18, 0.04, enter),
        mix(idx % 2 ? -0.45 : 0.45, -0.10 + idx * 0.05 + Math.sin(t * 1.2 + idx) * 0.04, enter),
        0,
      );
    });
    aim(camera, [Math.sin(t * 0.7) * 0.55, 0.22, 11.4 - easeOutCubic(t / 6.0) * 0.55], [0, 0.08, 0]);
  };
}

// =========================================================================
// 2. 3D STEP 1 MODEL (30.63s):
//    Act A (0..16.2s): 3D Glass Water Tanks (1080P vs 720P BPP = 2.85x)
//    Act B (16.2..21.7s): 3D Flipping 10-Take Credit Burn + Vertical Gauge
//    Act C (21.7..30.63s): 3D Stepped Model Gallery (Flash / 2.5 / 1080P)
// =========================================================================
function buildStep1Model({ root, textures, camera }: Set3D): Animate {
  // --- ACT A: 3D GLASS PIXEL WATER TANKS ---
  const actA = group(root);
  makePodium(actA, -1.32, -1.72, 0, 1.18, RED);
  makePodium(actA, 1.32, -1.72, 0, 1.18, GOLD);

  const tankW = 1.62, tankH = 2.55, tankD = 1.25;
  const makeTank = (x: number, accent: number, cols: number, rows: number) => {
    const tg = group(actA);
    tg.position.set(x, -0.25, 0);

    // Outer glass shell + bright wireframe edges
    const shell = mesh(tg, new T.BoxGeometry(tankW, tankH, tankD), glass(accent, 0.14));
    shell.add(new T.LineSegments(new T.EdgesGeometry(shell.geometry), new T.LineBasicMaterial({ color: accent })));

    // Internal 3D pixel lattice dividers
    const gridMat = new T.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.14 });
    for (let c = 1; c < cols; c++) {
      const gx = -tankW / 2 + (tankW * c) / cols;
      box(tg, 0.012, tankH * 0.96, 0.012, gridMat, gx, 0, tankD / 2 - 0.02);
    }
    for (let r = 1; r < rows; r++) {
      const gy = -tankH / 2 + (tankH * r) / rows;
      box(tg, tankW * 0.96, 0.012, 0.012, gridMat, 0, gy, tankD / 2 - 0.02);
    }

    // Rising glowing volumetric liquid cube
    const liqGeo = new T.BoxGeometry(tankW - 0.08, 1.0, tankD - 0.08);
    const liqMat = new T.MeshPhysicalMaterial({
      color: accent, emissive: accent, emissiveIntensity: 0.42,
      roughness: 0.18, metalness: 0.12, transparent: true, opacity: 0.86,
    });
    const liq = mesh(tg, liqGeo, liqMat, 0, -tankH / 2, 0);

    // Bright liquid surface cap
    const cap = mesh(tg, new T.PlaneGeometry(tankW - 0.09, tankD - 0.09), ink(accent));
    cap.rotation.x = -PI / 2;
    tg.add(cap);

    // Pouring stream from top
    const stream = mesh(tg, new T.CylinderGeometry(0.055, 0.085, 2.2, 20), new T.MeshBasicMaterial({
      color: accent, transparent: true, opacity: 0.85, blending: T.AdditiveBlending, depthWrite: false,
    }), 0, tankH / 2 + 0.85, 0);

    return { tg, liq, cap, stream };
  };

  const leftTank = makeTank(-1.32, RED, 9, 10);
  const rightTank = makeTank(1.32, GOLD, 5, 6);

  // 3D Floating 2.85x Medallion Ring
  const burstGroup = group(actA);
  burstGroup.position.set(1.32, 1.92, 0.35);
  const burstRing = ring(burstGroup, 0.68, 0.032, ink(GOLD));
  const burstTex = makeLabelTex(512, 512, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#F0A850";
    ctx.beginPath(); ctx.arc(w / 2, h / 2, 238, 0, PI * 2); ctx.fill();
    ctx.fillStyle = "#161B26";
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `900 132px ${FONT_MONO}`;
    ctx.fillText("2.85×", w / 2, h * 0.44);
    ctx.font = `800 52px ${FONT}`;
    ctx.fillText("像素密度", w / 2, h * 0.72);
  });
  mesh(burstGroup, new T.CircleGeometry(0.59, 64), new T.MeshBasicMaterial({ map: burstTex, transparent: true, toneMapped: false }));

  // --- ACT B: 3D FLIPPING 10-TAKE CREDIT BURN ---
  const actB = group(root);
  const badSet = new Set([0, 1, 3, 4, 6, 7, 8]);
  const badCardTex = makeLabelTex(360, 440, (ctx, w, h) => {
    ctx.fillStyle = "#2A151B"; ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#EF4444"; ctx.lineWidth = 14; ctx.strokeRect(8, 8, w - 16, h - 16);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `900 96px ${FONT}`; ctx.fillStyle = "#EF4444"; ctx.fillText("废片", w / 2, h * 0.45);
    ctx.font = `700 40px ${FONT}`; ctx.fillStyle = "#FCA5A5"; ctx.fillText("高倍烧积分", w / 2, h * 0.70);
  });
  const okCardTex = makeLabelTex(360, 440, (ctx, w, h) => {
    ctx.fillStyle = "#112922"; ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#22C58B"; ctx.lineWidth = 14; ctx.strokeRect(8, 8, w - 16, h - 16);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `900 96px ${FONT}`; ctx.fillStyle = "#22C58B"; ctx.fillText("保留", w / 2, h * 0.45);
    ctx.font = `700 40px ${FONT}`; ctx.fillStyle = "#A7F3D0"; ctx.fillText("仅留 1 条", w / 2, h * 0.70);
  });
  const backCardTex = makeLabelTex(360, 440, (ctx, w, h) => {
    ctx.fillStyle = "#1B2230"; ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#526382"; ctx.lineWidth = 10; ctx.strokeRect(8, 8, w - 16, h - 16);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `800 64px ${FONT_MONO}`; ctx.fillStyle = "#94A3B8"; ctx.fillText("1080P", w / 2, h * 0.5);
  });

  const burnCards = Array.from({ length: 10 }, (_, i) => {
    const col = i % 5, row = Math.floor(i / 5);
    const cg = group(actB);
    const isBad = badSet.has(i);
    const gBox = new T.BoxGeometry(0.84, 1.06, 0.08);
    const side = material(isBad ? 0x6b2024 : 0x1b4d3e, 0.4);
    const front = new T.MeshBasicMaterial({ map: backCardTex, toneMapped: false });
    const back = new T.MeshBasicMaterial({ map: isBad ? badCardTex : okCardTex, toneMapped: false });
    mesh(cg, gBox, [side, side, side, side, front, back]);
    const bx = (col - 2) * 0.98;
    const by = (row === 0 ? 1.15 : -0.15);
    cg.position.set(bx, by, -Math.abs(col - 2) * 0.16);
    return { cg, bx, by, isBad };
  });

  // Credit battery bar below
  const gaugeBg = mesh(actB, new RoundedBoxGeometry(4.4, 0.34, 0.24, 3, 0.06), glass(0xffffff, 0.14), 0, -1.52, 0.2);
  gaugeBg.add(new T.LineSegments(new T.EdgesGeometry(gaugeBg.geometry), new T.LineBasicMaterial({ color: RED })));
  const gaugeFill = mesh(actB, new T.BoxGeometry(4.2, 0.24, 0.18), new T.MeshStandardMaterial({
    color: RED, emissive: RED, emissiveIntensity: 0.55,
  }), 0, -1.52, 0.2);

  // --- ACT C: 3D ROTATING CAROUSEL TURNTABLE (Active card ALWAYS rotates to Front & Center!) ---
  const actC = group(root);
  const carouselCenterZ = -1.75;
  const carouselRadius = 2.55;

  // Big glowing turntable floor ring
  const trackRing = ring(actC, carouselRadius, 0.028, ink(GOLD));
  trackRing.rotation.x = PI / 2;
  trackRing.position.set(0, -1.72, carouselCenterZ);
  const innerRing = ring(actC, carouselRadius * 0.58, 0.016, ink(CYAN));
  innerRing.rotation.x = PI / 2;
  innerRing.position.set(0, -1.70, carouselCenterZ);

  const tierDefs = [
    { tex: textures.u07Flash, col: JADE, angleOffset: 0 },
    { tex: textures.seedance720, col: CYAN, angleOffset: (2 * PI) / 3 },
    { tex: textures.u14Closeup, col: GOLD, angleOffset: (4 * PI) / 3 },
  ];
  const tierFrames = tierDefs.map(td => {
    const holder = group(actC);
    makePodium(holder, 0, -1.68, 0, 1.15, td.col);
    const card = makeSlabCard(holder, 2.72, 1.68, 0.18, td.col, td.tex);
    card.g.position.y = 0.08;
    return { holder, card: card.g, td };
  });

  return t => {
    // Synced to tts_v3_manbo/tts_manifest.json (s02 local t = s02_t - 0.87s):
    // Act A: 0.00..19.85s (Why we dropped MAGI-2: 3D Water Tanks + 2.85x)
    // Act B: 19.85..26.20s (10-take 1080P credit burn)
    // Act C: 26.20..38.23s (3D Rotating Carousel: Seedance 2.5 family 3 tiers)
    actA.visible = t < 19.85;
    actB.visible = t >= 19.85 && t < 26.20;
    actC.visible = t >= 26.20;

    if (actA.visible) {
      // Left MAGI-2 tank pours 10.1..15.2s; Right Seedance 2.5 tank pours 15.6..18.4s
      const fillL = mix(0.04, 0.22, (t - 10.0) / 3.4);
      const fillR = mix(0.04, 0.86, (t - 15.4) / 2.4);

      const updateTank = (tk: typeof leftTank, fill: number, pouring: boolean) => {
        const h = Math.max(0.05, tankH * fill);
        tk.liq.scale.y = h;
        tk.liq.position.y = -tankH / 2 + h / 2 + 0.03;
        tk.cap.position.y = -tankH / 2 + h + 0.035;
        tk.stream.visible = pouring;
        tk.tg.rotation.y = Math.sin(t * 0.7) * 0.14;
      };
      updateTank(leftTank, fillL, t >= 9.8 && t <= 14.5);
      updateTank(rightTank, fillR, t >= 15.2 && t <= 18.8);

      const bs = t >= 16.4 ? pop(t, 16.4, 0.4) : 0;
      burstGroup.visible = bs > 0.01;
      burstGroup.scale.setScalar(Math.max(0.001, bs));
      burstRing.rotation.set(0.3, t * 1.8, 0);

      const camX = mix(-0.42, 0.48, easeOutCubic((t - 8.0) / 10.5));
      aim(camera, [camX, 0.55 + Math.sin(t * 0.8) * 0.12, 11.2 - easeOutCubic(t / 18.0) * 0.65], [0, -0.12, 0]);
    } else if (actB.visible) {
      const lt = t - 19.85;
      const burnP = clamp01((lt - 0.5) / 4.2);
      burnCards.forEach((bc, i) => {
        const flip = snap(lt, 0.5 + i * 0.36, 0.45);
        bc.cg.rotation.y = flip * PI;
        const drop = bc.isBad ? snap(lt, 1.05 + i * 0.36, 0.5) * 0.28 : 0;
        bc.cg.position.y = bc.by - drop;
        bc.cg.rotation.x = bc.isBad ? drop * 0.65 : 0;
      });
      const rem = mix(1.0, 0.14, burnP);
      gaugeFill.scale.x = rem;
      gaugeFill.position.x = -2.1 * (1 - rem);
      aim(camera, [Math.sin(lt * 0.9) * 0.42, 0.28, 11.1], [0, -0.05, 0]);
    } else {
      const lt = t - 26.20;
      // Smooth 3D turntable rotation:
      // 0.0..5.6s -> Tier 1 (0 rad) Front & Center!
      // 5.6..8.4s -> Spin -120° -> Tier 2 Front & Center!
      // 8.4..12.0s -> Spin -240° -> Tier 3 Front & Center!
      const introSpin = mix(0.65, 0.0, easeOutCubic(lt / 1.3));
      const spin12 = easeOutCubic((lt - 5.35) / 0.85);
      const spin23 = easeOutCubic((lt - 8.20) / 0.85);
      const baseAngle = introSpin - spin12 * ((2 * PI) / 3) - spin23 * ((2 * PI) / 3);

      tierFrames.forEach((tf, i) => {
        const ang = baseAngle + tf.td.angleOffset;
        const x = Math.sin(ang) * carouselRadius;
        const z = carouselCenterZ + Math.cos(ang) * carouselRadius;
        // Frontness 0..1 (1 = dead front closest to camera, 0 = far back)
        const frontness = (Math.cos(ang) + 1) * 0.5;
        const sc = mix(0.74, 1.12, Math.pow(frontness, 1.6));
        tf.holder.position.set(x, mix(-0.18, 0.30, frontness), z);
        tf.holder.scale.setScalar(sc);
        // Subtle gentle facing toward camera so side cards show 3D perspective cleanly
        tf.holder.rotation.y = -Math.sin(ang) * 0.30;
        tf.card.position.y = 0.08 + Math.sin(lt * 2.2 + i) * 0.04;
      });

      innerRing.rotation.z = lt * 0.6;
      aim(camera, [Math.sin(lt * 0.7) * 0.28, 0.62, 8.65], [0, 0.05, -0.8]);
    }
  };
}

// =========================================================================
// 3. 3D STEP 2 PROMPT (18.63s):
//    Act A (0..11.2s): 3D Tilted 85mm vs Wide-Shot Frames + 3D Pop-Out Face Magnifier
//    Act B (11.2..18.63s): 3D Cinema Screen + Golden Volumetric Laser Warm-Light Wipe
// =========================================================================
function buildStep2Prompt({ root, textures, camera }: Set3D): Animate {
  // --- ACT A: 3D 85mm vs WIDE SHOT ---
  const actA = group(root);
  const topSlab = makeSlabCard(actA, 3.85, 2.15, 0.16, JADE, textures.seedance720);
  topSlab.g.position.set(0, 1.38, 0);

  const botSlab = makeSlabCard(actA, 3.85, 2.15, 0.16, RED, textures.magi1080);
  botSlab.g.position.set(0, -1.18, 0);

  // 3D floating green reticle on top face
  const greenBox = new T.LineSegments(
    new T.EdgesGeometry(new T.BoxGeometry(0.96, 1.08, 0.06)),
    new T.LineBasicMaterial({ color: JADE }),
  );
  greenBox.position.set(0.22, 0.16, 0.16);
  topSlab.g.add(greenBox);

  // Red mini reticle on bottom face + 3D pop-out zoomed face cube!
  const redBox = new T.LineSegments(
    new T.EdgesGeometry(new T.BoxGeometry(0.42, 0.44, 0.06)),
    new T.LineBasicMaterial({ color: RED }),
  );
  redBox.position.set(0.36, 0.42, 0.16);
  botSlab.g.add(redBox);

  // Cropped blurred face texture for the 3D pop-out magnifier slab
  const zoomTex = textures.magi1080.clone();
  zoomTex.repeat.set(0.12, 0.21);
  zoomTex.offset.set(0.545, 0.59);
  zoomTex.needsUpdate = true;
  const magSlab = makeSlabCard(botSlab.g, 1.24, 1.18, 0.14, RED, zoomTex);
  magSlab.g.position.set(1.22, -0.45, 0.55);
  magSlab.g.rotation.y = -0.22;

  // --- ACT B: 3D WARM-LIGHT LASER WIPE ---
  const actB = group(root);
  const wipeTexCanvas = document.createElement("canvas");
  wipeTexCanvas.width = 1280;
  wipeTexCanvas.height = 720;
  const wipeCtx = wipeTexCanvas.getContext("2d")!;
  const wipeTex = new T.CanvasTexture(wipeTexCanvas);
  wipeTex.colorSpace = T.SRGBColorSpace;
  wipeTex.anisotropy = 4;

  const bigSlab = makeSlabCard(actB, 4.25, 2.45, 0.20, GOLD, wipeTex);
  bigSlab.g.position.set(0, 0.48, 0);
  const scanBeam = makeLaser(bigSlab.g, 2.75, GOLD, true);
  scanBeam.position.z = 0.20;

  // Two floating 3D glass switch chips below
  const makeChip = (x: number, title: string, sub: string, hex: number, colStr: string) => {
    const tex = makeLabelTex(540, 220, (ctx, w, h) => {
      ctx.fillStyle = "#161B26"; ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = colStr; ctx.fillRect(0, 0, w, 14);
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.font = `900 50px ${FONT}`; ctx.fillStyle = "#F6F4EE"; ctx.fillText(title, w / 2, h * 0.44);
      ctx.font = `700 32px ${FONT}`; ctx.fillStyle = colStr; ctx.fillText(sub, w / 2, h * 0.76);
    });
    const chip = makeSlabCard(actB, 1.98, 0.82, 0.14, hex, tex);
    chip.g.position.set(x, -1.48, 0.35);
    return chip.g;
  };
  const chip1 = makeChip(-1.08, "冷暖光影 + 虚化", "告别平光贴片感", GOLD, "#F0A850");
  const chip2 = makeChip(1.08, "少碎雪 / 少乱晃", "码率全留给主角", JADE, "#22C58B");

  return t => {
    actA.visible = t < 11.2;
    actB.visible = t >= 11.2;

    if (actA.visible) {
      const sway = Math.sin(t * 1.0) * 0.12;
      topSlab.g.rotation.set(0.05, sway * 0.8, 0);
      botSlab.g.rotation.set(-0.05, -sway * 0.8, 0);
      greenBox.visible = t >= 4.2;
      redBox.visible = t >= 5.8;
      const ms = t >= 6.8 ? pop(t, 6.8, 0.4) : 0;
      magSlab.g.visible = ms > 0.01;
      magSlab.g.scale.setScalar(Math.max(0.001, ms));
      aim(camera, [Math.sin(t * 0.8) * 0.52, 0.22, 11.2 - easeOutCubic(t / 11.0) * 0.45], [0, 0.02, 0]);
    } else {
      const lt = t - 11.2;
      const wipeP = easeOutCubic((lt - 0.5) / 3.2);
      const splitPx = Math.round(1280 * mix(0.06, 0.94, wipeP));
      const flatImg = textures.u14Flat.image as HTMLImageElement | undefined;
      const warmImg = textures.u14Warm.image as HTMLImageElement | undefined;
      if (flatImg && warmImg) {
        wipeCtx.drawImage(flatImg, 0, 0, 1280, 720);
        wipeCtx.save();
        wipeCtx.beginPath(); wipeCtx.rect(0, 0, splitPx, 720); wipeCtx.clip();
        wipeCtx.drawImage(warmImg, 0, 0, 1280, 720);
        wipeCtx.restore();
        wipeTex.needsUpdate = true;
      }
      scanBeam.position.x = -4.25 / 2 + 4.25 * (splitPx / 1280);
      scanBeam.visible = lt >= 0.4 && lt <= 4.3;

      bigSlab.g.rotation.set(0.05, mix(-0.22, 0.14, easeOutCubic(lt / 6.5)), 0);
      chip1.scale.setScalar(Math.max(0.001, pop(lt, 0.6, 0.36)));
      chip2.scale.setScalar(Math.max(0.001, pop(lt, 3.3, 0.36)));
      aim(camera, [Math.sin(lt * 0.9) * 0.45, 0.26, 10.9], [0, -0.18, 0]);
    }
  };
}

// =========================================================================
// 4. 3D STEP 3 EXPORT (17.33s):
//    Act A (0..8.75s): 3D 30fps vs 60fps Energy Pillars + Red Laser Halving!
//    Act B (8.75..17.33s): 3D Stepped Glass JianYing 4-Parameter Console
// =========================================================================
function buildStep3Export({ root, camera }: Set3D): Animate {
  // --- ACT A: 3D ENERGY PILLARS LASER SLICE ---
  const actA = group(root);
  makePodium(actA, -1.25, -1.72, 0, 1.05, JADE);
  makePodium(actA, 1.25, -1.72, 0, 1.05, RED);

  const pillarH = 3.1;
  // Left intact 30fps pillar
  const pLeft = mesh(actA, new RoundedBoxGeometry(0.92, pillarH, 0.92, 3, 0.08), new T.MeshPhysicalMaterial({
    color: JADE, emissive: JADE, emissiveIntensity: 0.38, roughness: 0.16, metalness: 0.2, clearcoat: 1,
  }), -1.25, -1.72 + pillarH / 2 + 0.12, 0);
  pLeft.add(new T.LineSegments(new T.EdgesGeometry(pLeft.geometry), new T.LineBasicMaterial({ color: 0xa7f3d0 })));

  // Right pillar: starts whole, splits into two half-height red pillars on laser strike!
  const pRightA = mesh(actA, new RoundedBoxGeometry(0.56, pillarH, 0.72, 3, 0.06), new T.MeshPhysicalMaterial({
    color: GOLD, emissive: GOLD, emissiveIntensity: 0.38, roughness: 0.16, metalness: 0.2, clearcoat: 1,
  }), 1.25, -1.72 + pillarH / 2 + 0.12, 0);
  const pRightB = mesh(actA, new RoundedBoxGeometry(0.56, pillarH, 0.72, 3, 0.06), new T.MeshPhysicalMaterial({
    color: RED, emissive: RED, emissiveIntensity: 0.42, roughness: 0.16, metalness: 0.2, clearcoat: 1,
  }), 1.25, -1.72 + pillarH / 2 + 0.12, 0);

  const sliceBeam = makeLaser(actA, 3.2, RED, false);
  sliceBeam.position.set(1.25, -0.05, 0.75);

  // Dashed ghost ceiling showing lost 50% clarity
  const ghostBox = new T.LineSegments(
    new T.EdgesGeometry(new T.BoxGeometry(1.38, pillarH * 0.48, 0.76)),
    new T.LineBasicMaterial({ color: RED, transparent: true, opacity: 0.75 }),
  );
  ghostBox.position.set(1.25, -1.72 + pillarH * 0.76 + 0.12, 0);
  actA.add(ghostBox);

  // --- ACT B: 3D JIANYING 4-PARAM GLASS CONSOLE ---
  const actB = group(root);
  const pSpecs = [
    { num: "01", title: "分辨率：2K 或 4K", sub: "进平台高码率池，不被低档压糊", col: "#F0A850", hex: GOLD, at: 2.0 },
    { num: "02", title: "编码：HEVC (H.265)", sub: "同码率细节比 H.264 多留约 40%", col: "#38BDF8", hex: CYAN, at: 3.1 },
    { num: "03", title: "帧率：锁定 30 fps", sub: "拒绝盲插 60 帧，守住单帧画质", col: "#22C58B", hex: JADE, at: 4.3 },
    { num: "04", title: "码率更高 + 轻锐化", sub: "码率选更高 · 整体调节锐化 +12", col: "#F0A850", hex: GOLD, at: 5.5 },
  ];

  const paramSlabs = pSpecs.map((ps, i) => {
    const tex = makeLabelTex(960, 240, (ctx, w, h) => {
      ctx.fillStyle = "#161C28"; ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = ps.col; ctx.fillRect(0, 0, 20, h);
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.font = `900 84px ${FONT_MONO}`; ctx.fillStyle = ps.col; ctx.fillText(ps.num, 58, h * 0.5);
      ctx.font = `900 58px ${FONT}`; ctx.fillStyle = "#F6F4EE"; ctx.fillText(ps.title, 210, h * 0.36);
      ctx.font = `600 32px ${FONT}`; ctx.fillStyle = "#B4C0D4"; ctx.fillText(ps.sub, 210, h * 0.72);
    });
    const slab = makeSlabCard(actB, 4.05, 1.02, 0.16, ps.hex, tex);
    slab.g.position.set(0, 1.92 - i * 1.24, -0.4);
    return { ...slab, ...ps };
  });

  return t => {
    actA.visible = t < 8.75;
    actB.visible = t >= 8.75;

    if (actA.visible) {
      const splitP = easeOutExpo((t - 5.45) / 0.65);
      sliceBeam.visible = t >= 5.30 && t <= 6.05;
      sliceBeam.scale.x = snap(t, 5.30, 0.25);

      const hR = mix(1.0, 0.5, splitP);
      const sep = mix(0.0, 0.42, splitP);
      pRightA.scale.set(mix(1.5, 1.0, splitP), hR, 1);
      pRightA.position.set(1.25 - sep, -1.72 + (pillarH * hR) / 2 + 0.12, 0);
      const matA = pRightA.material as T.MeshPhysicalMaterial;
      matA.color.setHex(splitP > 0.1 ? RED : GOLD);
      matA.emissive.setHex(splitP > 0.1 ? RED : GOLD);

      pRightB.visible = splitP > 0.04;
      pRightB.scale.set(1.0, hR, 1);
      pRightB.position.set(1.25 + sep, -1.72 + (pillarH * hR) / 2 + 0.12, 0);

      ghostBox.visible = splitP > 0.2;
      pLeft.rotation.y = Math.sin(t * 0.9) * 0.15;
      aim(camera, [Math.sin(t * 0.75) * 0.52, 0.42, 11.0 - easeOutCubic(t / 8.5) * 0.4], [0, -0.15, 0]);
    } else {
      const lt = t - 8.75;
      paramSlabs.forEach((ps, i) => {
        const enter = snap(lt, 0.15 + i * 0.14, 0.45);
        const lit = snap(lt, ps.at, 0.35);
        ps.g.position.set(mix(1.8, 0, enter), 1.88 - i * 1.18, mix(-2.2, 0, enter) + lit * 0.46);
        ps.g.rotation.set(0.04, mix(-0.35, -0.06 + lit * 0.06, enter), 0);
      });
      aim(camera, [Math.sin(lt * 0.8) * 0.42, 0.20, 11.5], [0, 0.02, 0]);
    }
  };
}

// =========================================================================
// CLEAN 2D EDITORIAL HUD LAYER OVER THREE.JS 3D CANVAS (Above Subtitle Zone!)
// =========================================================================
function drawHud(ctx: CanvasRenderingContext2D, capy: HTMLImageElement | undefined, id: Ep04ThreeSceneId, t: number) {
  ctx.save();
  // Subtle top dark scrim so header & headline ALWAYS stay razor-legible
  const topGrad = ctx.createLinearGradient(0, 0, 0, 290);
  topGrad.addColorStop(0, "rgba(16, 20, 30, 0.92)");
  topGrad.addColorStop(0.75, "rgba(16, 20, 30, 0.62)");
  topGrad.addColorStop(1, "rgba(16, 20, 30, 0)");
  ctx.fillStyle = topGrad;
  ctx.fillRect(0, 0, WIDTH, 290);

  // Subtle bottom dark scrim so bottom data & JianYing subtitle zone stay razor-legible
  const botGrad = ctx.createLinearGradient(0, 1280, 0, HEIGHT);
  botGrad.addColorStop(0, "rgba(16, 20, 30, 0)");
  botGrad.addColorStop(0.32, "rgba(16, 20, 30, 0.80)");
  botGrad.addColorStop(1, "rgba(16, 20, 30, 0.96)");
  ctx.fillStyle = botGrad;
  ctx.fillRect(0, 1280, WIDTH, HEIGHT - 1280);

  // Top brand header
  if (capy) {
    ctx.save();
    ctx.beginPath(); ctx.roundRect(64, 50, 50, 50, 14); ctx.clip();
    ctx.drawImage(capy, 64, 50, 50, 50);
    ctx.restore();
    ctx.strokeStyle = "#F0A850"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.roundRect(64, 50, 50, 50, 14); ctx.stroke();
  }
  ctx.font = `700 30px ${FONT}`; ctx.fillStyle = "#F6F4EE";
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillText("兜导AIGC", 130, 75);

  const rightMap: Record<Ep04ThreeSceneId, string> = {
    ep04_3d_roadmap: "从零做AI短剧 · EP04",
    ep04_3d_step1_model: "第一步 · 按镜头挑模型",
    ep04_3d_step2_prompt: "第二步 · 提示词两开关",
    ep04_3d_step3_export: "第三步 · 超分与防压糊",
  };
  ctx.textAlign = "right";
  ctx.font = `700 26px ${FONT}`; ctx.fillStyle = "#F0A850";
  ctx.fillText(rightMap[id], WIDTH - 64, 75);

  const drawTitle = (main: string, accent: string, sub?: string) => {
    ctx.textAlign = "left";
    ctx.font = `800 58px ${FONT}`;
    const i = main.indexOf(accent);
    if (i >= 0) {
      const a = main.slice(0, i), b = main.slice(i + accent.length);
      let x = 68;
      ctx.fillStyle = "#F6F4EE"; ctx.fillText(a, x, 174); x += ctx.measureText(a).width;
      ctx.fillStyle = "#F0A850"; ctx.fillText(accent, x, 174); x += ctx.measureText(accent).width;
      ctx.fillStyle = "#F6F4EE"; ctx.fillText(b, x, 174);
    } else {
      ctx.fillStyle = "#F6F4EE"; ctx.fillText(main, 68, 174);
    }
    if (sub) {
      ctx.font = `600 30px ${FONT}`; ctx.fillStyle = "#9AA5B8";
      ctx.fillText(sub, 68, 232);
    }
  };

  const drawBottomPill = (text: string, bg: string, fg: string) => {
    ctx.font = `800 34px ${FONT}`;
    const tw = ctx.measureText(text).width;
    const w = tw + 64, h = 68, y = 1546;
    ctx.fillStyle = bg;
    ctx.beginPath(); ctx.roundRect(WIDTH / 2 - w / 2, y - h / 2, w, h, h / 2); ctx.fill();
    ctx.fillStyle = fg; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(text, WIDTH / 2, y + 1);
  };

  if (id === "ep04_3d_roadmap") {
    drawTitle("今天只干一件事：三步出真高清", "三步出真高清", "不烧冤枉积分 · 直接照着抄作业");
    drawBottomPill("选模型  →  写词  →  超分导出", "rgba(240, 168, 80, 0.22)", "#FBE0B4");
  } else if (id === "ep04_3d_step1_model") {
    if (t < 19.85) {
      drawTitle("为啥放弃 MAGI-2？一桶水看懂", "放弃 MAGI-2", "标称 1080P 反而码率低 + 平光像贴片");
      // Dark rounded glass pill backing for both metrics
      for (const [cx, name, val, sub, col, nameCol] of [
        [WIDTH * 0.28, "MAGI-2 · 标称 1080P", "0.150 bpp", "7.79 Mbps · 平光像贴片发糊", "#EF4444", "#FCA5A5"],
        [WIDTH * 0.72, "Seedance 2.5 · 720P", "0.428 bpp", "9.46 Mbps · 密度 = 2.85 倍", "#F0A850", "#FBE0B4"],
      ] as const) {
        ctx.fillStyle = "rgba(18, 23, 34, 0.88)";
        ctx.beginPath(); ctx.roundRect(cx - 260, 1300, 520, 184, 24); ctx.fill();
        ctx.strokeStyle = col; ctx.lineWidth = 2.5; ctx.stroke();
        ctx.textAlign = "center";
        ctx.font = `800 34px ${FONT}`; ctx.fillStyle = nameCol; ctx.fillText(name, cx, 1340);
        ctx.font = `900 50px ${FONT_MONO}`; ctx.fillStyle = col; ctx.fillText(val, cx, 1402);
        ctx.font = `600 24px ${FONT}`; ctx.fillStyle = "#B4C0D4"; ctx.fillText(sub, cx, 1454);
      }
      if (t >= 16.4) drawBottomPill("实测结论：果断放弃 MAGI-2，720P 密度反杀 2.85 倍", "#F0A850", "#141820");
    } else if (t < 26.20) {
      drawTitle("千万别全剧无脑 1080P 抽卡", "1080P 抽卡", "抽 10 条废 7 条 · 70% 算力全烧在废片上");
      drawBottomPill("剩余积分疯狂掉血 → 必须按镜头分级选模型", "rgba(239, 68, 68, 0.24)", "#FCA5A5");
    } else {
      const lt = t - 26.20;
      drawTitle("新剧全用 Seedance 2.5 家族分三档", "Seedance 2.5", "放弃 MAGI-2 后 · 好钢花在刀刃上");
      if (lt < 5.5) {
        drawBottomPill("日常对话 70% → Flash 720P（0.398 bpp 超省）", "rgba(34, 197, 139, 0.24)", "#A7F3D0");
      } else if (lt < 8.4) {
        drawBottomPill("打戏名场面 25% → Seedance 2.5 720P（0.428 bpp）", "rgba(56, 189, 248, 0.24)", "#BAE6FD");
      } else {
        drawBottomPill("封面大特写 5% → 原生 1080P（点睛之笔）", "rgba(240, 168, 80, 0.26)", "#FBE0B4");
      }
    }
  } else if (id === "ep04_3d_step2_prompt") {
    if (t < 11.2) {
      drawTitle("开关 1：写死 85mm 特写 / 中近景", "85mm 特写", "上面把脸画满 · 下面偷懒给全景脸只剩指甲盖大");
      drawBottomPill("把有效像素全砸在人脸，别浪费在水泥墙上", "rgba(34, 197, 139, 0.22)", "#A7F3D0");
    } else {
      drawTitle("开关 2：拉光影虚化 + 少满屏碎雪", "拉光影虚化", "冷暖侧逆光去塑料感 · 控背景噪点保码率");
      drawBottomPill("底图光比立体 + 背景干净 = 编码器把码率全给主角", "rgba(240, 168, 80, 0.24)", "#FBE0B4");
    }
  } else if (id === "ep04_3d_step3_export") {
    if (t < 8.75) {
      drawTitle("发平台怕压糊？别盲目插 60 帧！", "别盲目插 60 帧", "单帧清晰度 = 平台码率上限 ÷ 帧率");
      for (const [cx, lbl, col] of [
        [WIDTH * 0.29, "30 fps · 100%", "#22C58B"],
        [WIDTH * 0.71, t >= 5.5 ? "60 fps · 腰斩 -50%" : "60 fps · 100%", t >= 5.5 ? "#EF4444" : "#F0A850"],
      ] as const) {
        ctx.fillStyle = "rgba(18, 23, 34, 0.90)";
        ctx.beginPath(); ctx.roundRect(cx - 245, 1370, 490, 92, 22); ctx.fill();
        ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.stroke();
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.font = `900 42px ${FONT_MONO}`; ctx.fillStyle = col;
        ctx.fillText(lbl, cx, 1416);
      }
      drawBottomPill("硬插 60 帧 = 一碗饭硬拆两碗，每帧画质少一半", "rgba(239, 68, 68, 0.24)", "#FCA5A5");
    } else {
      drawTitle("剪映直接抄这 4 个导出参数", "4 个导出参数", "拉高源片底子 + 触发平台高码率档位");
      drawBottomPill("2K/4K · HEVC(H.265) · 锁 30fps · 码率更高 + 锐化", "rgba(240, 168, 80, 0.24)", "#FBE0B4");
    }
  }
  ctx.restore();
}

export async function buildEp04ThreeStage(canvas: HTMLCanvasElement, signal: AbortSignal) {
  const loader = new T.TextureLoader();
  const entries = await Promise.all(
    Object.entries(ASSET_FILES).map(async ([k, rel]) => {
      const tex = await loader.loadAsync("/api/studio-ops/asset?path=" + encodeURIComponent("content/" + rel));
      tex.colorSpace = T.SRGBColorSpace;
      tex.anisotropy = 4;
      return [k, tex] as const;
    }),
  );
  if (signal.aborted) {
    entries.forEach(([, tx]) => tx.dispose());
    throw new DOMException("Aborted", "AbortError");
  }
  const textures = Object.fromEntries(entries) as Textures;
  const capyImg = textures.capy.image as HTMLImageElement | undefined;

  const renderer = new T.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setSize(WIDTH, HEIGHT, false);

  const scene = new T.Scene();
  const bgHex = 0x10141e;
  scene.background = new T.Color(bgHex);
  scene.fog = new T.FogExp2(bgHex, 0.036);

  const camera = new T.PerspectiveCamera(40, WIDTH / HEIGHT, 0.08, 100);
  scene.add(new T.HemisphereLight(0xf6f0e6, 0x263147, 1.45));

  const keyLight = new T.DirectionalLight(0xffe6c4, 2.35);
  keyLight.position.set(-4.2, 7.2, 5.2);
  scene.add(keyLight);

  const rimLight = new T.DirectionalLight(0x4ea3ff, 1.95);
  rimLight.position.set(5.2, 3.2, -3.4);
  scene.add(rimLight);

  // Reflective dark cinema studio floor + subtle warm brass floor rails + architectural ribs
  const floor = mesh(scene, new T.PlaneGeometry(160, 160), material(0x161b26, 0.36, 0.28), 0, -2.52, 0);
  floor.rotation.x = -PI / 2;

  const railMat = material(0x9a7750, 0.55, 0.3);
  for (const rx of [-3.6, -3.45, 3.45, 3.6]) box(scene, 0.018, 0.012, 68, railMat, rx, -2.50, -14);

  const ribMat = material(0x1d2433, 0.3, 0.4);
  const ribGlow = ink(0x3a4a68);
  for (let i = 0; i < 14; i++) {
    for (const s of [-1, 1]) {
      box(scene, 0.24, 12, 0.52, ribMat, s * (5.3 + (i % 2) * 0.14), 1.0, -i * 3.2);
      box(scene, 0.018, 8.2, 0.035, ribGlow, s * 5.15, 0.9, -i * 3.2 + 0.26);
    }
  }

  const builders: Array<(ctx3: Set3D) => Animate> = [
    buildRoadmap,
    buildStep1Model,
    buildStep2Prompt,
    buildStep3Export,
  ];
  const sets = ep04ThreeScenes.map((s, idx) => {
    const root = group(scene);
    root.visible = false;
    return { id: s.id, root, animate: builders[idx]({ root, textures, camera, keyLight }) };
  });

  const ctx2d = canvas.getContext("2d", { alpha: false })!;

  function draw(id: Ep04ThreeSceneId, t: number) {
    for (const st of sets) st.root.visible = st.id === id;
    sets.find(st => st.id === id)!.animate(t);
    renderer.render(scene, camera);
    ctx2d.drawImage(renderer.domElement, 0, 0);
    drawHud(ctx2d, capyImg, id, t);
  }

  function dispose() {
    const mats = new Set<T.Material>();
    scene.traverse(o => {
      if (o instanceof T.Mesh || o instanceof T.LineSegments) {
        o.geometry.dispose();
        (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => mats.add(m));
      }
    });
    mats.forEach(m => m.dispose());
    entries.forEach(([, tx]) => tx.dispose());
    renderer.dispose();
    renderer.forceContextLoss();
  }

  return { draw, dispose };
}
