import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

export const WIDTH = 1440;
export const HEIGHT = 1920;
export const FPS = 30;

// Exact 30fps frame-locked durations synced to audio/tts_v6_ep01pace/tts_manifest.json
export const scenes = [
  { id: "ep02_act00_intro", label: "系列片头", seconds: 3.0 },
  { id: "ep02_act01_hook", label: "两张翻车标本", seconds: 23.2 },
  { id: "ep02_act02_formula", label: "碎裂破局与四段公式", seconds: 23.8 },
  { id: "ep02_act03_model", label: "模型与选角走廊", seconds: 422 / 30 },
  { id: "ep02_act04b_fail2_i2i", label: "叠改激光+双图融合+光影扇", seconds: 708 / 30 },
  { id: "ep02_act05b_outro", label: "16角巨幕与片尾", seconds: 153 / 30 },
] as const;

export type Ep02SceneId = typeof scenes[number]["id"];
type Position = [number, number, number];
type Animate = (t: number) => void;

const cast = [
  "f-vface", "f-square", "f-fox", "f-cat", "f-hk", "f-fragile", "f-rabbit", "f-oval",
  "f-villain", "m-youth", "m-villain", "m-ceo", "m-ancient", "m-badboy", "m-tough", "m-glasses",
];
const lightPhotos = ["backlight", "cinema", "butterfly", "rim"];
const lightLabels = ["逆光胶片壁纸", "伦勃朗电影光", "蝴蝶光特写", "电影轮廓光"];
const galleryLabels = ["巴掌小V · 校园女主", "电影方圆 · 大银幕女主", "清冷狐系 · 高智御姐", "灵动猫系 · 甜酷女主"];
const sample = "ep02-face-studio/samples/";
const bad = "ep02-video/bad_cases/";
const files = Object.fromEntries([
  ...cast.map(id => [id, sample + id + ".png"]),
  ...lightPhotos.map(id => [id, sample + "lights/f-vface-" + id + ".png"]),
  ["badge", sample + "capybara-icon.png"],
  ["plastic", bad + "bad_case_01_candB_ai_plastic.png"],
  ["moire", bad + "bad_case_01_candA_subtle_moire.png"],
  ["neon", bad + "bad_case_02_overedit_v02.png"],
]);

const PI = Math.PI, TAU = PI * 2;
const FONT = '"PingFang SC", "Hiragino Sans GB", -apple-system, sans-serif';
const FONT_MONO = '"SF Mono", Menlo, monospace';

// Dual-mood studio palette: Warm Charcoal Dark (fails) -> Editorial Warm Paper (solutions!)
const DARK_BG = new T.Color(0x141219);
const DARK_FLOOR = new T.Color(0x1b1822);
const DARK_RIB = new T.Color(0x282433);
const DARK_RIB_LINE = new T.Color(0x4b445e);
const PAPER_BG = new T.Color(0xf2ebe0);
const PAPER_FLOOR = new T.Color(0xe6dccb);
const PAPER_RIB = new T.Color(0xd7cab6);
const PAPER_RIB_LINE = new T.Color(0xc2a882);

const gold = 0xd98d44, blue = 0x2d6ef0, red = 0xdc3830, jade = 0x16a37f;
const mix = T.MathUtils.lerp;

function clamp01(v: number) { return Math.max(0, Math.min(1, v)); }
function easeOutExpo(t: number) {
  const c = clamp01(t);
  return c === 1 ? 1 : 1 - Math.pow(2, -10 * c);
}
function easeOutCubic(t: number) {
  const c = clamp01(t);
  return 1 - Math.pow(1 - c, 3);
}
function easeOutBack(t: number) {
  const c = clamp01(t);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}
function snap(t: number, start: number, dur = 0.45) {
  return easeOutExpo((t - start) / dur);
}
function pop(t: number, start: number, dur = 0.42) {
  return easeOutBack((t - start) / dur);
}
function seed(i: number) {
  return T.MathUtils.euclideanModulo(Math.sin(i * 127.1 + 311.7) * 43758.5453, 1);
}

function material(color: number, metalness = 0.2) {
  return new T.MeshStandardMaterial({ color, roughness: 0.36, metalness });
}
function ink(color: number) {
  return new T.MeshBasicMaterial({ color, toneMapped: false });
}
function mesh(parent: T.Object3D, geo: T.BufferGeometry, mat: T.Material | T.Material[], x = 0, y = 0, z = 0) {
  const item = new T.Mesh(geo, mat);
  item.position.set(x, y, z);
  parent.add(item);
  return item;
}
function box(parent: T.Object3D, w: number, h: number, d: number, mat: T.Material, x = 0, y = 0, z = 0) {
  return mesh(parent, new T.BoxGeometry(w, h, d), mat, x, y, z);
}
function ring(parent: T.Object3D, r: number, tube: number, mat: T.Material) {
  return mesh(parent, new T.TorusGeometry(r, tube, 12, 96), mat);
}
function group(parent: T.Object3D) { const g = new T.Group(); parent.add(g); return g; }
function glass(color: number, alpha: number) {
  return new T.MeshPhysicalMaterial({
    color, roughness: 0.14, metalness: 0.18, clearcoat: 1,
    transparent: true, opacity: alpha, depthWrite: false,
  });
}
function outline(item: T.Mesh, color: number) {
  item.add(new T.LineSegments(new T.EdgesGeometry(item.geometry, 32), new T.LineBasicMaterial({ color })));
}

type Textures = Record<string, T.Texture>;
function photo(parent: T.Object3D, tex: T.Texture, accent = gold, width = 2.25) {
  const object = group(parent);
  const h = width * 4 / 3;
  const frame = mesh(object, new RoundedBoxGeometry(width + 0.14, h + 0.14, 0.14, 2, 0.045), material(0x28232e, 0.52));
  const bevel = box(frame, width + 0.052, h + 0.052, 0.028, material(accent, 0.42), 0, 0, 0.078);
  const face = new T.MeshBasicMaterial({ map: tex, toneMapped: false });
  mesh(bevel, new T.PlaneGeometry(width, h), face, 0, 0, 0.016);
  for (const dx of [-0.31, 0.31]) box(object, 0.012, h * 0.78, 0.009, material(accent), dx * width, 0, -0.075);
  return object;
}
function podium(parent: T.Object3D, x: number, y: number, z: number, r: number, color: number) {
  const stand = group(parent);
  stand.position.set(x, y, z);
  mesh(stand, new T.CylinderGeometry(r, r * 1.05, 0.22, 80), material(0x2e2a36, 0.48));
  mesh(stand, new T.CylinderGeometry(r * 0.94, r, 0.08, 80), material(0x4a4352, 0.3), 0, 0.14);
  const rim = ring(stand, r, 0.014, ink(color));
  rim.rotation.x = PI / 2; rim.position.y = 0.095;
  return stand;
}
function laser(parent: T.Object3D, width: number, color = red) {
  const beam = group(parent);
  box(beam, width, 0.014, 0.016, ink(0xffe5d8));
  for (const [height, opacity] of [[0.048, 0.78], [0.11, 0.22]]) {
    box(beam, width, height, 0.012, new T.MeshBasicMaterial({
      color, transparent: true, opacity, blending: T.AdditiveBlending, depthWrite: false,
    }), 0, 0, -0.002);
  }
  return beam;
}
function medallion(parent: T.Object3D, tex: T.Texture) {
  const badge = group(parent);
  const backing = mesh(badge, new T.CylinderGeometry(0.87, 0.87, 0.13, 96), material(gold, 0.56));
  backing.rotation.x = PI / 2;
  mesh(badge, new T.CircleGeometry(0.815, 80), ink(0xf5ebd6), 0, 0, 0.072);
  mesh(badge, new T.CircleGeometry(0.79, 80), new T.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false }), 0, 0, 0.079);
  const halo = [ring(badge, 1.12, 0.032, material(blue)), ring(badge, 1.24, 0.022, material(gold))];
  return (t: number) => {
    halo[0].rotation.set(0.54 + 0.16 * Math.sin(t * 2.1), 0.32, t * 1.1);
    halo[1].rotation.set(-0.42, 0.64, -t * 0.85);
    badge.rotation.y = 0.12 * Math.sin(t * 2.4);
  };
}
function tileField(parent: T.Object3D, tex: T.Texture, cols: number, rows: number, w: number, h: number, depth: number, sideColor: number) {
  const edge = material(sideColor, 0.35);
  const face = new T.MeshBasicMaterial({ map: tex, toneMapped: false });
  return Array.from({ length: cols * rows }, (_, i) => {
    const c = i % cols, r = Math.floor(i / cols);
    const g = new T.BoxGeometry(w / cols * 0.995, h / rows * 0.995, depth);
    const uv = g.getAttribute("uv");
    for (let v = 16; v < 20; v++) uv.setXY(v, (c + uv.getX(v)) / cols, (rows - 1 - r + uv.getY(v)) / rows);
    const x = (c + 0.5 - cols / 2) * w / cols, y = (rows / 2 - r - 0.5) * h / rows;
    return { tile: mesh(parent, g, [edge, edge, edge, edge, face, edge], x, y), x, y };
  });
}

interface Set3D {
  root: T.Group;
  textures: Textures;
  camera: T.PerspectiveCamera;
  key: T.DirectionalLight;
  setMood: (bright01: number) => void;
}
function aim(camera: T.PerspectiveCamera, position: Position, target: Position) {
  camera.position.set(...position); camera.lookAt(...target);
}

// ============================================================================
// 0. SERIES INTRO (3.0s) — Iconic EP01 Continuity on Rich Dark Charcoal Studio
// ============================================================================
function intro({ root, textures, camera, setMood }: Set3D): Animate {
  const crest = group(root);
  crest.position.set(0, 1.15, 0.3);
  const spin = medallion(crest, textures.badge);
  const slabs = Array.from({ length: 14 }, (_, i) => {
    const m = box(root, 0.79, 1.38, 0.14, glass(i % 3 ? 0x2a4a75 : 0x7c4a26, 0.82));
    outline(m, i % 3 ? 0x5c89c9 : 0xd98d44);
    return m;
  });
  const horizon = laser(root, 13);
  horizon.position.set(0, 0.04, -1.5);
  return t => {
    setMood(0);
    spin(t);
    slabs.forEach((s, i) => {
      const a = i * TAU / 14;
      const p = snap(t, (i % 4) * 0.03, 0.65);
      const radius = mix(0.26, 2.45 + (i % 3) * 0.54, p);
      s.position.set(radius * Math.cos(a), 0.8 + radius * Math.sin(a), mix(1.2, -1.4 - (i % 3) * 0.62, p));
      s.rotation.set(0.19 + i * 0.04, a * 0.8 + t * 0.25, 0.15 * Math.sin(i) + p * 0.18);
    });
    crest.scale.setScalar(0.55 + 0.45 * pop(t, 0, 0.42));
    aim(camera, [0.14 * Math.sin(t * 1.4), 0.06, 7.6 - 0.5 * easeOutCubic(t / 1.2)], [0, 0, 0]);
  };
}

// ============================================================================
// 1. ACT 1 HOOK (23.20s) — Pure Fail Showcase, Snappy 0.45s Cuts, NO Split-Screen!
// ============================================================================
function hook({ root, textures, camera, setMood }: Set3D): Animate {
  const stand = group(root);
  podium(stand, 0, -1.45, 0, 1.55, red);
  const hero = photo(stand, textures.plastic, red, 2.32);
  hero.position.y = 0.42;

  const corridor = group(root);
  for (let i = 0; i < 14; i++) {
    const side = i % 2 ? 1 : -1;
    const plaque = photo(corridor, textures.plastic, red, 2.05);
    plaque.position.set(side * 1.72, 0.34, -i * 1.85);
    plaque.rotation.y = -side * 0.52;
    box(corridor, 0.025, 4.6, 0.08, ink(i % 3 ? 0x82423a : red), side * 2.8, 0.2, -i * 1.85);
  }

  const exam = group(root);
  const skin = photo(exam, textures.moire, red, 2.52);
  skin.position.y = 0.55;
  const scanner = laser(skin, 2.5);
  scanner.rotation.z = -0.15;

  return t => {
    setMood(0);
    // Exact cues from tts_v6_ep01pace:
    // 0.00..12.09: Plastic fail specimen + Error Prompt Card & Red Slash
    // 12.09..14.79: High-speed 3D Clone Corridor ("一部剧十个人长得像亲姐妹")
    // 14.79..23.20: Moire fail close-up + Red Scanner + 2 Root Causes Card
    stand.visible = t < 12.09;
    corridor.visible = t >= 12.09 && t < 14.79;
    exam.visible = t >= 14.79;

    if (stand.visible) {
      const enter = snap(t, 0, 0.48);
      const punch = snap(t, 9.45, 0.38);
      const a = mix(-0.42, 0.08, enter) + 0.07 * Math.sin(t * 1.3);
      const d = mix(7.6, 5.85, enter) - 0.55 * punch;
      hero.rotation.y = 0.09 * Math.sin(t * 1.4);
      hero.position.y = 0.38 + 0.04 * Math.sin(t * 1.8);
      aim(camera, [d * Math.sin(a), 0.32, d * Math.cos(a)], [0, 0.25, 0]);
    } else if (corridor.visible) {
      const p = clamp01((t - 12.09) / 2.7);
      const z = 3.2 - 22.0 * easeOutCubic(p);
      aim(camera, [0.22 * Math.sin(p * 12), 0.28, z], [0.16 * Math.sin(p * 12 + 0.5), 0.32, z - 4.4]);
    } else {
      const local = t - 14.79;
      const enter = snap(local, 0, 0.42);
      const zoomIn = snap(local, 0.5, 0.55);
      const liftForCard = snap(local, 1.99, 0.45); // at 16.78s when Root Cause card pops below!
      const a = mix(-0.48, 0.06, enter) + 0.05 * Math.sin(local * 1.2);
      const d = mix(6.8, 4.45, zoomIn) + 1.15 * liftForCard;
      scanner.visible = local < 5.5;
      scanner.position.set(0, mix(1.05, -0.55, (local * 0.48) % 1), 0.12);
      exam.position.set(0, 0.38 * liftForCard, 0);
      aim(camera, [d * Math.sin(a), 0.48, d * Math.cos(a)], [0, 0.32 - 0.28 * liftForCard, 0]);
    }
  };
}

// ============================================================================
// 2. ACT 2 FORMULA (23.80s) — Explosive Dark->Bright Warm Paper Shatter + 4-Part Monolith!
// ============================================================================
function formula({ root, textures, camera, setMood }: Set3D): Animate {
  const slab = group(root);
  slab.position.set(0.18, 0.62, -0.35);
  slab.rotation.set(-0.02, -0.14, -0.04);
  mesh(slab, new RoundedBoxGeometry(3.15, 4.1, 0.32, 2, 0.045), material(0xfffbf4, 0.05));
  for (let i = 0; i < 4; i++) {
    box(slab, 0.36, 0.022, 0.04, material(0x9e8c74), 1.32, -1.18 + i * 0.74, 0.17);
  }
  const pillar = mesh(slab, new T.CylinderGeometry(0.065, 0.08, 1, 28), material(red, 0.3), 1.34, -1.78, 0.24);
  pillar.geometry.translate(0, 0.5, 0);
  const cap = mesh(slab, new T.SphereGeometry(0.082, 20, 12), ink(0xff7d62));

  const hero = photo(slab, textures["f-vface"], gold, 2.08);
  hero.position.set(-0.14, 0.18, 0.2);

  const sight = ring(hero, 0.105, 0.011, ink(red));
  sight.position.set(0.126, 0.365, 0.12);

  const square = photo(root, textures["f-square"], gold, 1.56);
  square.position.set(-1.68, 0.74, 0.25);
  square.rotation.y = 0.24;

  const fail = photo(root, textures.moire, red, 1.56);
  fail.position.set(-1.68, 0.74, 0.25);
  fail.rotation.y = 0.24;

  // Dual 85mm skin loupes
  const loupes = group(root);
  for (const [i, tex] of [textures.moire, textures["f-vface"]].entries()) {
    const lens = group(loupes);
    lens.position.x = (i - 0.5) * 1.12;
    const surface = new T.CircleGeometry(0.50, 80);
    const uv = surface.getAttribute("uv");
    for (let v = 0; v < uv.count; v++) {
      uv.setXY(v, (i ? 0.534 : 0.637) + (uv.getX(v) - 0.5) * 0.135, (i ? 0.602 : 0.535) + (uv.getY(v) - 0.5) * 0.10125);
    }
    mesh(lens, surface, new T.MeshBasicMaterial({ map: tex, toneMapped: false }));
    ring(lens, 0.512, 0.022, material(i ? jade : red, 0.45));
  }

  // 24-tile 3D shattering plastic portrait block
  const field = group(root);
  field.position.set(0, 0.45, 1.5);
  const tiles = tileField(field, textures.plastic, 4, 6, 3.1, 4.13, 0.18, 0x9b7e64);

  return t => {
    // Explosive DARK -> BRIGHT WARM PAPER mood switch right during shatter (0.20s -> 0.75s)!
    const bright = snap(t, 0.22, 0.55);
    setMood(bright);

    // 24-tile shatter finishes fast and clean (0.20s -> 1.15s)
    field.visible = t < 1.35;
    if (field.visible) {
      tiles.forEach(({ tile, x, y }, i) => {
        const dt = Math.max(0, t - 0.20 - Math.hypot(x, y) * 0.035);
        tile.position.set(x + x * 5.8 * dt, y + y * 5.2 * dt - 2.4 * dt * dt, (3.2 + 3.0 * seed(i)) * dt);
        tile.rotation.set(dt * (seed(i + 11) - 0.5) * 9, dt * (seed(i + 45) - 0.5) * 10, x * dt * 1.6);
      });
    }

    // Rising crimson pillar steps snappily on exact v6 cues: 5.09, 9.73, 18.05, 20.82
    const step = [5.09, 9.73, 18.05, 20.82].reduce((sum, at) => sum + snap(t, at, 0.40), 0);
    pillar.scale.y = 0.34 + step * 0.78;
    cap.position.set(1.34, -1.78 + pillar.scale.y, 0.24);

    // Part 1: Bone comparison (6.65..9.73s)
    const showSquare = t >= 6.50 && t < 9.73;
    square.visible = showSquare;
    if (showSquare) {
      const sp = pop(t, 6.50, 0.38);
      square.scale.setScalar(sp);
      square.position.x = mix(-2.6, -1.52, sp);
    }

    // Part 2: Fast zoom onto eye/tear-mole anchor (12.40..17.85s)
    const eyeIn = snap(t, 12.20, 0.45);
    const eyeOut = snap(t, 17.65, 0.40);
    const eye = eyeIn * (1 - eyeOut);
    sight.visible = eye > 0.3;
    sight.scale.setScalar(1 + Math.sin(t * 9) * 0.12);

    // Part 4: Skin comparison & loupes (20.65..23.80s)
    const skinP = snap(t, 20.65, 0.42);
    fail.visible = t >= 1.2 && !showSquare && eye < 0.5;
    if (fail.visible) {
      const fp = snap(t, 1.2, 0.45);
      fail.position.set(mix(-2.8, -1.62, fp) + skinP * 0.35, 0.74, -0.15 + skinP * 0.65);
      fail.scale.setScalar(1 - eye * 0.4);
    }
    loupes.visible = skinP > 0.02;
    loupes.scale.setScalar(pop(t, 20.75, 0.42));
    loupes.position.set(-0.08, 0.52, 1.48);

    // Camera choreography: fast, purposeful, keeps upper/mid frame clear of bottom checklist card!
    const camX = -0.18 + 0.58 * eye - 0.15 * skinP + 0.08 * Math.sin(t * 1.1);
    const camY = 0.18 + 0.62 * eye;
    const camZ = 8.1 - 3.65 * eye - 1.15 * skinP;
    const lookY = -0.08 + 0.85 * eye + 0.25 * skinP;
    aim(camera, [camX, camY, camZ], [0.05 * eye, lookY, 0]);
  };
}

// ============================================================================
// 3. ACT 3 MODEL (14.07s) — Bright Warm Paper Studio + Fast Whip-Orbit + Cast Gallery
// ============================================================================
function model({ root, textures, camera, setMood }: Set3D): Animate {
  const rotunda = group(root);
  const gallery = group(root);

  for (const [i, angle] of [-PI / 4, PI / 4].entries()) {
    const site = group(rotunda);
    site.position.set(2.05 * Math.sin(angle), 0.72, 2.05 * Math.cos(angle));
    site.rotation.y = angle;
    const color = i ? jade : red;
    const p = photo(site, textures[i ? "f-vface" : "plastic"], color, 2.08);
    const casing = box(p, 2.38, 3.12, 0.42, glass(color, 0.14), 0, 0, 0.02);
    outline(casing, color);
  }

  for (let i = 0; i < 4; i++) {
    const a = -0.96 + i * 0.64;
    const s = photo(gallery, textures[cast[i]], jade, 2.32);
    s.position.set(Math.sin(a) * 5.2, 0.62, -Math.cos(a) * 5.2);
    s.rotation.y = -a;
  }

  return t => {
    setMood(1);
    // 0.00..9.39s: Prism showdown (snap from bad -> whip to Seedream at 8.75s)
    // 9.39..14.07s: Fast curved 3D Cast Gallery sweep!
    const inGallery = t >= 9.39;
    rotunda.visible = !inGallery;
    gallery.visible = inGallery;

    if (!inGallery) {
      const enter = snap(t, 0, 0.42);
      const whip = snap(t, 8.65, 0.55);
      const a = mix(-0.98, -PI / 4, enter) + (PI / 2) * whip + 0.05 * Math.sin(t * 1.3);
      const d = 7.7 - 0.65 * whip;
      aim(camera, [Math.sin(a) * d, 0.65, Math.cos(a) * d], [2.05 * Math.sin(a), 0.25, 2.05 * Math.cos(a)]);
    } else {
      const local = t - 9.39;
      const prog = clamp01(local / 4.68);
      // Fast stepped sweeps across the 4 characters so every face pauses sharply!
      const idx = Math.min(3, Math.floor(prog * 4));
      const stepLocal = (prog * 4) - idx;
      const smoothIdx = idx - 1 + snap(stepLocal, 0, 0.35);
      const clampedIdx = idx === 0 ? 0 : smoothIdx;
      const a = -0.96 + clampedIdx * 0.64;
      aim(camera, [Math.sin(a) * 0.2, 0.52, -Math.cos(a) * 0.2], [Math.sin(a) * 5.2, 0.18, -Math.cos(a) * 5.2]);
    }
  };
}

// ============================================================================
// 4B. ACT 4B REPAIR (23.60s) — Dark Fail2 Laser Cut -> Instant Bright Warm Paper I2I!
// ============================================================================
function repair({ root, textures, camera, key, setMood }: Set3D): Animate {
  const echoes = group(root), streams = group(root), fan = group(root);

  // Phase 1: Fail 2 (Neon smile + 5 degraded Z layers + crimson laser shatter!)
  const master = photo(echoes, textures.neon, red, 2.05);
  const layers = Array.from({ length: 4 }, (_, i) => {
    const stack = group(echoes);
    const pieces = tileField(stack, textures.neon, 3, 4, 2.05, 2.05 * 4 / 3, 0.08, 0x475363);
    const face = (pieces[0].tile.material as T.Material[])[4] as T.MeshBasicMaterial;
    face.color.setScalar(0.84 - i * 0.13);
    return { stack, pieces };
  });
  const sweep = laser(echoes, 7.8);

  // Phase 2: Dual-Image Borrow Bone + Aura (ZERO empty screen — snaps right in!)
  const donors = ["f-square", "f-fox"].map(id => photo(streams, textures[id], gold, 1.56));
  const fusion = photo(streams, textures["f-cat"], jade, 1.72);
  const beads = new T.InstancedMesh(new T.IcosahedronGeometry(0.032, 1), ink(0xd98d44), 120);
  beads.frustumCulled = false;
  streams.add(beads);
  const dot = new T.Object3D();

  // Phase 3: Single-step Lighting Fan on Bright Warm Paper Studio
  const original = photo(fan, textures["f-vface"], gold, 1.54);
  original.position.set(-1.32, 0.68, 0.45);
  original.rotation.y = 0.20;
  const lights = lightPhotos.map(id => photo(fan, textures[id], jade, 1.72));
  const temperatures = [0xffcf87, 0xeea15e, 0xfff5ec, 0x9ce2f2].map(n => new T.Color(n));

  return t => {
    // Local timeline inside 4B (starts at Act 4 offset 12.267s):
    // 0.00..10.34s: Fail 2 (Dark studio!) — laser shatter at 7.30s
    // 10.34..18.27s: Dual-image fusion (Bright warm paper studio!)
    // 18.27..23.60s: Single-step 4-lighting fan (Bright warm paper studio!)
    echoes.visible = t < 10.34;
    streams.visible = t >= 10.34 && t < 18.27;
    fan.visible = t >= 18.27;

    if (echoes.visible) {
      setMood(0);
      const enter = snap(t, 0, 0.40);
      const spread = snap(t, 2.20, 0.65);
      master.position.set(-0.55 * spread, 0.62, mix(-1.2, 0.55 * spread, enter));
      layers.forEach(({ stack, pieces }, i) => {
        const n = i + 1;
        stack.position.set((-0.55 + n * 0.48) * spread, 0.62 + n * 0.11 * spread, -n * (0.12 + 0.40 * spread));
        pieces.forEach(({ tile, x, y }, j) => {
          const dt = Math.max(0, t - (7.35 + 0.10 * n - 0.14 * y));
          tile.position.set(x + (x + 0.35 * n) * dt * 3.4, y + (0.9 + seed(j)) * dt - 4.2 * dt * dt, (0.6 + seed(n + j)) * dt);
          tile.rotation.set(dt * (j % 3 - 1) * 4.5, dt * (n - 2.1) * 3.5, x * dt * 1.8);
        });
      });
      sweep.visible = t >= 7.15 && t < 8.15;
      sweep.position.set(0, mix(2.2, -1.2, snap(t, 7.15, 0.65)), 0.85);
      sweep.rotation.z = 0.08;
      aim(camera, [mix(-0.2, 2.4, spread), 0.72, 6.75 + 0.55 * spread], [0.18, 0.25, -0.25]);
    } else if (streams.visible) {
      // Instant bright warm paper studio — zero empty gap!
      setMood(1);
      const local = t - 10.34;
      const enter = snap(local, 0, 0.38);
      const converge = snap(local, 2.35, 0.55);
      const result = pop(local, 3.65, 0.48);

      donors.forEach((d, i) => {
        const side = i ? 1 : -1;
        // Already inside frame at local=0 (x = ±1.45), snaps cleanly to ±1.20!
        d.position.set(side * mix(1.55, 1.18, enter), 1.25 + converge * 0.15, mix(-0.6, 0.1, enter) - result * 0.6);
        d.rotation.y = -side * 0.24;
        d.scale.setScalar(0.88 + 0.12 * enter);
      });
      fusion.position.set(0, -0.18, 0.75);
      fusion.scale.setScalar(Math.max(0.001, result));
      fusion.visible = result > 0.02;

      beads.visible = local > 0.8;
      for (let i = 0; i < beads.count; i++) {
        const u = (i / 60 + local * 0.85) % 1, side = i < 60 ? -1 : 1;
        const a = u * TAU * 2.0 + local * 4.5 + side * 1.57;
        const radius = 0.22 * Math.sin(u * PI);
        dot.position.set(side * (1.15 * (1 - u)) + Math.cos(a) * radius, mix(1.15, -0.15, u) + Math.sin(a) * radius, 0.25 + u * 0.5);
        dot.scale.setScalar(0.65 + 0.7 * seed(i));
        dot.updateMatrix();
        beads.setMatrixAt(i, dot.matrix);
      }
      beads.instanceMatrix.needsUpdate = true;
      aim(camera, [0.15 * Math.sin(local * 1.1), 0.38, 7.65 - 0.55 * clamp01(result)], [0, 0.15, 0]);
    } else {
      setMood(1);
      const local = t - 18.27;
      const slotDur = 1.32;
      const index = Math.min(3, Math.floor(local / slotDur));
      const stepP = snap(local % slotDur, 0, 0.30);
      key.color.copy(temperatures[Math.max(0, index - 1)]).lerp(temperatures[index], stepP);
      const spread = snap(local, 0, 0.42);

      lights.forEach((card, i) => {
        const isCur = i === index;
        const priority = isCur ? stepP : (i === index - 1 ? 1 - stepP : 0);
        const a = (-0.72 + i * 0.46) * spread;
        card.position.set(
          mix(0.88 + Math.sin(a) * 0.92, 0.92, priority),
          0.68 + (i - 1.5) * 0.14 * spread + priority * 0.1,
          -0.65 - i * 0.12 + Math.cos(a) * 0.52 + priority * 1.25,
        );
        card.rotation.set(0, -0.22 - a * 0.42, -a * 0.18);
        card.scale.setScalar(0.80 + priority * 0.28);
      });
      aim(camera, [0.06 * Math.sin(local), 0.42, 7.75], [0, 0.22, 0]);
    }
  };
}

// ============================================================================
// 5B. ACT 5B OUTRO (5.10s) — Bright Warm Paper 16-Cast Curved Wall + Capybara Sign-off
// ============================================================================
function outro({ root, textures, camera, setMood }: Set3D): Animate {
  const wall = group(root);
  cast.forEach((id, i) => {
    const c = i % 4, r = Math.floor(i / 4), a = (c - 1.5) * 0.34;
    const panel = photo(wall, textures[id], i < 9 ? gold : blue, 1.48);
    panel.position.set(Math.sin(a) * 4.95, (1.5 - r) * 2.1 + 0.55, (1 - Math.cos(a)) * 4.95);
    panel.rotation.y = -a;
  });
  const badge = group(root);
  const spin = medallion(badge, textures.badge);

  return t => {
    setMood(1);
    // Seamless continuation from warm-paper webpage recording!
    const pull = snap(t, 0, 1.35);
    const end = pop(t, 2.75, 0.55);
    wall.position.set(0, 0.25, -clamp01(end) * 3.8);
    badge.visible = end > 0.02;
    badge.position.set(0, 0.72, mix(1.4, 4.7, clamp01(end)));
    badge.scale.setScalar(Math.max(0.001, end) * 1.85);
    spin(t);
    aim(camera, [0.35 * Math.sin(t * 0.9), 0.45, mix(7.8, 13.8, pull)], [0, 0.25, 0]);
  };
}

// ============================================================================
// EP01-STYLE HIGH-CRAFT 2K EDITORIAL INFO CARDS (Zero overlap with bottom subtitles!)
// ============================================================================
function drawCardBox(
  ctx: CanvasRenderingContext2D,
  x: number, y: number, w: number, h: number,
  bg: string, border: string, radius = 28,
) {
  ctx.save();
  ctx.shadowColor = "rgba(18, 14, 24, 0.22)";
  ctx.shadowBlur = 32;
  ctx.shadowOffsetY = 12;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, radius);
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.shadowColor = "transparent";
  ctx.strokeStyle = border;
  ctx.lineWidth = 3.5;
  ctx.stroke();
  ctx.restore();
}

function drawPill2D(ctx: CanvasRenderingContext2D, cx: number, cy: number, text: string, bg: string, fg: string, fontSize = 30) {
  ctx.save();
  ctx.font = `700 ${fontSize}px ${FONT}`;
  const tw = ctx.measureText(text).width;
  const w = tw + 52, h = fontSize + 24;
  ctx.beginPath();
  ctx.roundRect(cx - w / 2, cy - h / 2, w, h, h / 2);
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.fillStyle = fg;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, cx, cy + 1);
  ctx.restore();
}

function drawEditorialOverlay(ctx: CanvasRenderingContext2D, id: Ep02SceneId, t: number) {
  // Subtle top brand micro-header (keeps series identity across all acts without colliding with JianYing top pill!)
  if (id !== "ep02_act00_intro") {
    const isBright = id === "ep02_act02_formula" ? t >= 0.45 : id === "ep02_act04b_fail2_i2i" ? t >= 10.34 : id !== "ep02_act01_hook";
    ctx.save();
    ctx.font = `700 24px ${FONT_MONO}`;
    ctx.fillStyle = isBright ? "rgba(44, 34, 26, 0.55)" : "rgba(245, 235, 214, 0.62)";
    ctx.textAlign = "left";
    ctx.fillText("兜导AIGC · EP02", 62, 82);
    ctx.textAlign = "right";
    ctx.fillStyle = isBright ? "rgba(176, 114, 48, 0.78)" : "rgba(217, 141, 68, 0.78)";
    ctx.fillText("AI 选脸实战", WIDTH - 62, 82);
    ctx.restore();
  }

  // --- ACT 0: ICONIC EP01-MATCHING SERIES TITLE CARD ---
  if (id === "ep02_act00_intro") {
    ctx.save();
    const grad = ctx.createLinearGradient(0, 930, 0, HEIGHT);
    grad.addColorStop(0, "rgba(20,18,25,0)");
    grad.addColorStop(0.62, "rgba(20,18,25,.92)");
    grad.addColorStop(1, "#141219");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 930, WIDTH, HEIGHT - 930);

    ctx.fillStyle = "#f5ebd6"; ctx.font = "600 32px " + FONT;
    ctx.fillText("兜导AIGC · 第 02 期", 72, 112);
    ctx.textAlign = "right"; ctx.fillStyle = "#dfad7b";
    ctx.fillText("从零做AI短剧·全流程实战", WIDTH - 72, 112);

    const p = snap(t, 0, 0.40);
    ctx.globalAlpha = 0.3 + 0.7 * p;
    ctx.translate(0, (1 - p) * 28);
    ctx.textAlign = "center";
    ctx.fillStyle = "#f5ebd6"; ctx.font = "800 98px " + FONT;
    ctx.fillText("做AI短剧", WIDTH / 2, 1168);
    ctx.font = "900 138px " + FONT;
    ctx.fillText("稳出顶级主角脸", WIDTH / 2, 1352);

    drawCardBox(ctx, 290, 1442, 860, 108, "rgba(26, 36, 56, 0.94)", "#d98d44", 18);
    ctx.font = "700 44px " + FONT; ctx.fillStyle = "#f4c897";
    ctx.fillText("提示词公式 + 模型选型 + 不漂脸", WIDTH / 2, 1512);
    ctx.restore();
    return;
  }

  // --- ACT 1: ERROR PROMPT CARD + RED SLASH + 2 ROOT CAUSES CARD ---
  if (id === "ep02_act01_hook") {
    // 4.30..12.09s: Frosted Crimson Error Prompt Card + Red Slash at 9.45s!
    if (t >= 4.25 && t < 12.09) {
      const a = snap(t, 4.25, 0.36);
      const slash = snap(t, 9.45, 0.35);
      ctx.save();
      ctx.globalAlpha = a;
      const y = 1175 + (1 - a) * 28;
      drawCardBox(ctx, 88, y, WIDTH - 176, 275, "rgba(32, 14, 19, 0.92)", "rgba(239, 68, 68, 0.85)", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#f87171"; ctx.font = "700 32px " + FONT;
      ctx.fillText("× 新手典型翻车词（纯抽象堆砌）", 136, y + 66);
      ctx.fillStyle = "#fff5f5"; ctx.font = "800 46px " + FONT;
      ctx.fillText("“绝美少女 · 精致五官 · 完美奶油肌", 136, y + 148);
      ctx.fillText("  氛围感拉满 · 高清大片”", 136, y + 216);

      if (slash > 0.01) {
        ctx.strokeStyle = "#ff3b30"; ctx.lineWidth = 14; ctx.lineCap = "round";
        ctx.shadowColor = "rgba(255,59,48,0.85)"; ctx.shadowBlur = 22;
        ctx.beginPath(); ctx.moveTo(126, y + 156); ctx.lineTo(126 + 1150 * slash, y + 128); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(126, y + 220); ctx.lineTo(126 + 640 * slash, y + 196); ctx.stroke();
        ctx.shadowBlur = 0;
      }
      ctx.restore();
    }
    // 12.09..14.79s: Clone corridor tag
    if (t >= 12.09 && t < 14.79) {
      const a = snap(t, 12.09, 0.25);
      ctx.save(); ctx.globalAlpha = a;
      drawPill2D(ctx, WIDTH / 2, 1380, "× 一部剧十个人，全长一张平均网红脸", "rgba(220, 56, 48, 0.94)", "#ffffff", 36);
      ctx.restore();
    }
    // 16.75..23.20s: 2 Root Causes Card
    if (t >= 16.75) {
      const a1 = snap(t, 16.75, 0.35);
      const a2 = snap(t, 20.10, 0.35);
      ctx.save();
      ctx.globalAlpha = a1;
      const y = 1165 + (1 - a1) * 28;
      drawCardBox(ctx, 88, y, WIDTH - 176, 295, "rgba(22, 18, 28, 0.92)", "#d98d44", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#f2b863"; ctx.font = "700 32px " + FONT;
      ctx.fillText("翻车的两个底层本质", 136, y + 64);

      ctx.fillStyle = "#ffffff"; ctx.font = "800 44px " + FONT;
      ctx.fillText("01  全写抽象词 → AI 只能吐平均网红脸", 136, y + 146);

      ctx.globalAlpha = a2;
      ctx.fillStyle = "#fca5a5"; ctx.font = "800 44px " + FONT;
      ctx.fillText("02  选错欧美底座 → 难出东亚骨相+假肌理", 136, y + 226);
      ctx.restore();
    }
    return;
  }

  // --- ACT 2: WARM-PAPER EDITORIAL 4-PART FORMULA CHECKLIST CARD ---
  if (id === "ep02_act02_formula" && t >= 2.2) {
    const aCard = snap(t, 2.2, 0.38);
    const activeIdx = t < 5.05 ? -1 : t < 9.70 ? 0 : t < 18.00 ? 1 : t < 20.78 ? 2 : 3;
    const rows = [
      ["01 骨相轮廓", "巴掌小V脸 / 电影方圆骨相"],
      ["02 五官+记忆点", "左眼下小泪痣 / 淡雀斑（防撞脸）"],
      ["03 母版铁律", "素灰圆领 · 正面平光 · 禁大笑滤镜"],
      ["04 镜头肤质", "85mm 人像 · 真实皮肤微理与发丝"],
    ];
    ctx.save();
    ctx.globalAlpha = aCard;
    const x = 84, y = 1095 + (1 - aCard) * 24, w = WIDTH - 168, h = 408;
    drawCardBox(ctx, x, y, w, h, "rgba(255, 251, 244, 0.94)", "#d4bfa2", 28);

    ctx.textAlign = "left";
    ctx.fillStyle = "#b86b28"; ctx.font = "800 30px " + FONT;
    ctx.fillText("四段式选脸硬公式（直接抄作业）", x + 44, y + 54);

    rows.forEach(([k, v], i) => {
      const ry = y + 92 + i * 76;
      const isCur = i === activeIdx;
      const isDone = i < activeIdx;
      if (isCur) {
        ctx.fillStyle = "rgba(220, 56, 48, 0.11)";
        ctx.beginPath(); ctx.roundRect(x + 28, ry - 8, w - 56, 62, 16); ctx.fill();
        ctx.strokeStyle = "rgba(220, 56, 48, 0.55)"; ctx.lineWidth = 2.5; ctx.stroke();
      }
      ctx.fillStyle = isCur ? "#c8231c" : isDone ? "#168062" : "#6b5e50";
      ctx.font = "800 34px " + FONT;
      ctx.fillText(k, x + 48, ry + 34);

      ctx.fillStyle = isCur ? "#1c1917" : isDone ? "#3f3830" : "#8c7f70";
      ctx.font = (isCur ? "800" : "600") + " 33px " + FONT;
      ctx.fillText(v, x + 328, ry + 34);
    });
    ctx.restore();
    return;
  }

  // --- ACT 3: MODEL SELECTION VERDICT CARD + GALLERY ROLE TAG ---
  if (id === "ep02_act03_model") {
    if (t < 9.39) {
      const a1 = snap(t, 2.8, 0.35);
      const a2 = snap(t, 6.8, 0.35);
      ctx.save();
      ctx.globalAlpha = a1;
      const y = 1175 + (1 - a1) * 24;
      drawCardBox(ctx, 84, y, WIDTH - 168, 295, "rgba(255, 251, 244, 0.94)", "#d4bfa2", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#b91c1c"; ctx.font = "800 38px " + FONT;
      ctx.fillText("× 欧美写实底座", 136, y + 76);
      ctx.fillStyle = "#443a31"; ctx.font = "600 34px " + FONT;
      ctx.fillText("天生把东亚小V脸拉长变圆 · 废图率高", 136, y + 130);

      ctx.globalAlpha = a2;
      ctx.fillStyle = "#0f766e"; ctx.font = "800 38px " + FONT;
      ctx.fillText("✓ 国产 Seedream 5.5 底座", 136, y + 206);
      ctx.fillStyle = "#1c1917"; ctx.font = "700 34px " + FONT;
      ctx.fillText("原生东亚骨相审美 · 先省掉 80% 废图", 136, y + 258);
      ctx.restore();
    } else {
      const idx = Math.min(3, Math.floor(((t - 9.39) / 4.68) * 4));
      drawPill2D(ctx, WIDTH / 2, 1385, `Seedream 5.5 实测 · ${galleryLabels[idx]}`, "#1c1917", "#f5ebd6", 34);
    }
    return;
  }

  // --- ACT 4B: FAIL 2 WARNING CARD -> TWO-STEP I2I WORKFLOW CARDS ---
  if (id === "ep02_act04b_fail2_i2i") {
    if (t < 10.34) {
      const a = snap(t, 1.8, 0.35);
      ctx.save(); ctx.globalAlpha = a;
      const y = 1215 + (1 - a) * 24;
      drawCardBox(ctx, 88, y, WIDTH - 176, 235, "rgba(34, 14, 19, 0.92)", "rgba(239, 68, 68, 0.85)", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#f87171"; ctx.font = "800 34px " + FONT;
      ctx.fillText("× 翻车例 2：错误母版 + 连续叠改 5 轮", 136, y + 66);
      ctx.fillStyle = "#fff5f5"; ctx.font = "700 38px " + FONT;
      ctx.fillText("霓虹彩光 + 大笑起手 → 越改越漂、长蜡像假纹", 136, y + 144);
      ctx.fillStyle = "#fbbf24"; ctx.font = "700 31px " + FONT;
      ctx.fillText("铁律：严禁在成图上套娃垫图！", 136, y + 202);
      ctx.restore();
    } else if (t < 18.27) {
      const a = snap(t, 10.34, 0.32);
      ctx.save(); ctx.globalAlpha = a;
      const y = 1235 + (1 - a) * 20;
      drawCardBox(ctx, 84, y, WIDTH - 168, 225, "rgba(255, 251, 244, 0.94)", "#d98d44", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#b86b28"; ctx.font = "800 34px " + FONT;
      ctx.fillText("图生图 ① · 双图「借骨借气」", 136, y + 66);
      ctx.fillStyle = "#1c1917"; ctx.font = "800 40px " + FONT;
      ctx.fillText("图1 借脸型骨相  +  图2 借眼神气质", 136, y + 136);
      ctx.fillStyle = "#574c41"; ctx.font = "600 30px " + FONT;
      ctx.fillText("纯文字两轮抽不中时，用双参考图一步融合定型", 136, y + 190);
      ctx.restore();
    } else {
      const idx = Math.min(3, Math.floor((t - 18.27) / 1.32));
      const a = snap(t, 18.27, 0.30);
      ctx.save(); ctx.globalAlpha = a;
      const y = 1235 + (1 - a) * 20;
      drawCardBox(ctx, 84, y, WIDTH - 168, 225, "rgba(255, 251, 244, 0.94)", "#16a37f", 28);
      ctx.textAlign = "left";
      ctx.fillStyle = "#0f766e"; ctx.font = "800 34px " + FONT;
      ctx.fillText(`图生图 ② · 母版单步直出（${lightLabels[idx]}）`, 136, y + 66);
      ctx.fillStyle = "#1c1917"; ctx.font = "800 40px " + FONT;
      ctx.fillText("换光影、换衣服 → 永远从永久脸母版出发", 136, y + 136);
      ctx.fillStyle = "#574c41"; ctx.font = "600 30px " + FONT;
      ctx.fillText("单步直出零漂脸 · 彻底告别塑料蜡像纹", 136, y + 190);
      ctx.restore();
    }
    return;
  }

  // --- ACT 5B: WARM-PAPER OUTRO SIGN-OFF CARD ---
  if (id === "ep02_act05b_outro") {
    const a = snap(t, 0.4, 0.40);
    ctx.save(); ctx.globalAlpha = a;
    const y = 1260 + (1 - a) * 22;
    drawCardBox(ctx, 110, y, WIDTH - 220, 196, "rgba(255, 251, 244, 0.94)", "#d98d44", 28);
    ctx.textAlign = "center";
    ctx.fillStyle = "#1c1917"; ctx.font = "800 42px " + FONT;
    ctx.fillText("2D 捏脸小工具 + 选脸 Skill 已放粉丝群", WIDTH / 2, y + 78);
    ctx.fillStyle = "#b86b28"; ctx.font = "700 34px " + FONT;
    ctx.fillText("你捏角色最容易翻车：写词还是漂脸？评论区聊聊", WIDTH / 2, y + 146);
    ctx.restore();
  }
}

export async function buildStage(canvas: HTMLCanvasElement, signal: AbortSignal) {
  const loader = new T.TextureLoader();
  const entries = await Promise.all(Object.entries(files).map(async ([key, path]) => {
    const tex = await loader.loadAsync("/api/studio-ops/asset?path=" + encodeURIComponent("content/" + path));
    tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 4;
    return [key, tex] as const;
  }));
  const textures = Object.fromEntries(entries);
  if (signal.aborted) { entries.forEach(([, tex]) => tex.dispose()); throw new DOMException("已离开片场", "AbortError"); }

  const renderer = new T.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setSize(WIDTH, HEIGHT, false);

  const scene = new T.Scene();
  const bgColor = DARK_BG.clone();
  const fog = new T.FogExp2(DARK_BG.getHex(), 0.036);
  scene.background = bgColor;
  scene.fog = fog;

  const camera = new T.PerspectiveCamera(39, WIDTH / HEIGHT, 0.06, 100);
  const hemi = new T.HemisphereLight(0xf6f0e6, 0x3b322d, 1.45);
  scene.add(hemi);
  const key = new T.DirectionalLight(0xffe5c2, 2.35);
  key.position.set(-4, 7, 5);
  scene.add(key);
  const rim = new T.DirectionalLight(0x6e9cf0, 1.9);
  rim.position.set(5, 3, -3);
  scene.add(rim);

  const floorMat = material(DARK_FLOOR.getHex(), 0.25);
  const floor = mesh(scene, new T.PlaneGeometry(180, 180), floorMat, 0, -2.64, 0);
  floor.rotation.x = -PI / 2;

  const trackMat = material(0x9a7750, 0.45);
  for (const x of [-4, -3.85, 3.85, 4]) box(scene, 0.018, 0.012, 72, trackMat, x, -2.62, -14);

  const ribMat = material(DARK_RIB.getHex(), 0.25);
  const ribLineMat = ink(DARK_RIB_LINE.getHex());
  for (let i = 0; i < 15; i++) {
    for (const side of [-1, 1]) {
      box(scene, 0.24, 12, 0.53, ribMat, side * (5.4 + i % 2 * 0.15), 1, -i * 3.3);
      box(scene, 0.018, 7.9, 0.035, ribLineMat, side * 5.25, 0.9, -i * 3.3 + 0.28);
    }
  }

  function setMood(bright01: number) {
    const b = clamp01(bright01);
    bgColor.copy(DARK_BG).lerp(PAPER_BG, b);
    fog.color.copy(bgColor);
    fog.density = mix(0.038, 0.022, b);
    floorMat.color.copy(DARK_FLOOR).lerp(PAPER_FLOOR, b);
    floorMat.roughness = mix(0.32, 0.72, b);
    ribMat.color.copy(DARK_RIB).lerp(PAPER_RIB, b);
    ribLineMat.color.copy(DARK_RIB_LINE).lerp(PAPER_RIB_LINE, b);
    hemi.intensity = mix(1.4, 2.05, b);
    rim.intensity = mix(1.9, 0.9, b);
  }

  const builders = [intro, hook, formula, model, repair, outro];
  const sets = scenes.map((s, i) => {
    const root = group(scene); root.visible = false;
    return { id: s.id, root, animate: builders[i]({ root, textures, camera, key, setMood }) };
  });

  const ctx = canvas.getContext("2d", { alpha: false })!;
  function draw(id: Ep02SceneId, t: number) {
    for (const set of sets) set.root.visible = set.id === id;
    floor.position.y = id === "ep02_act05b_outro" ? -5.25 : -2.64;
    key.color.setHex(0xffe5c2);
    sets.find(set => set.id === id)!.animate(t);
    renderer.render(scene, camera);
    ctx.drawImage(renderer.domElement, 0, 0);
    drawEditorialOverlay(ctx, id, t);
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
    entries.forEach(([, tex]) => tex.dispose());
    renderer.dispose();
    renderer.forceContextLoss();
  }
  return { draw, dispose };
}
