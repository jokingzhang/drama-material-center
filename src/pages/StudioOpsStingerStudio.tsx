import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as THREE from "three";
import { studioOpsPath } from "../lib/routes";

export type StingerId =
  | "generic_intro_bg"
  | "generic_vs_bg"
  | "generic_outro_bg"
  | "stinger_01_intro"
  | "stinger_02_setup"
  | "stinger_03_diagnosis"
  | "stinger_04_redline"
  | "stinger_05_outro";

export type AspectPresetId = "3:4" | "1:1" | "9:16";

interface AspectPreset {
  id: AspectPresetId;
  label: string;
  width: number;
  height: number;
  cssAspect: string;
}

const ASPECT_PRESETS: AspectPreset[] = [
  { id: "3:4", label: "3:4 2K (1440×1920 · 推荐)", width: 1440, height: 1920, cssAspect: "3 / 4" },
  { id: "1:1", label: "1:1 2K (1440×1440 · 方屏)", width: 1440, height: 1440, cssAspect: "1 / 1" },
  { id: "9:16", label: "9:16 1080p (1080×1920 · 兼容)", width: 1080, height: 1920, cssAspect: "9 / 16" },
];

interface StingerConfig {
  id: StingerId;
  label: string;
  durationSec: number;
  generic?: boolean;
}

const STINGERS: StingerConfig[] = [
  { id: "generic_intro_bg", label: "通用 · 开场3D圆环无字底片", durationSec: 5.0, generic: true },
  { id: "generic_vs_bg", label: "通用 · 红绿3D对比无字底片", durationSec: 6.0, generic: true },
  { id: "generic_outro_bg", label: "通用 · 3D卡片收尾无字底片", durationSec: 5.0, generic: true },
  { id: "stinger_01_intro", label: "EP01 · 01 开场片头 + 卡皮巴拉", durationSec: 7.7 },
  { id: "stinger_02_setup", label: "EP01 · 02 第1关剧本台词", durationSec: 10.3 },
  { id: "stinger_03_diagnosis", label: "EP01 · 03 3D 棱镜对比", durationSec: 10.7 },
  { id: "stinger_04_redline", label: "EP01 · 04 红激光去AI味", durationSec: 20.1 },
  { id: "stinger_05_outro", label: "EP01 · 05 收尾互动", durationSec: 12.2 },
];

const W = 1080;
const H = 1920;

const FONT_SANS = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, sans-serif';
const FONT_MONO = '"SF Mono", "JetBrains Mono", Menlo, monospace';

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v));
}

function easeOutCubic(t: number) {
  const c = clamp01(t);
  return 1 - Math.pow(1 - c, 3);
}

function easeOutBack(t: number) {
  const c = clamp01(t);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}

function easeInOutCubic(t: number) {
  const c = clamp01(t);
  return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function drawPill(
  ctx: CanvasRenderingContext2D,
  text: string,
  cx: number,
  cy: number,
  bg: string,
  fg: string,
  border?: string,
  fontSize = 30,
) {
  ctx.save();
  ctx.font = `700 ${fontSize}px ${FONT_SANS}`;
  const metrics = ctx.measureText(text);
  const padX = 32;
  const w = metrics.width + padX * 2;
  const h = fontSize + 28;
  roundRect(ctx, cx - w / 2, cy - h / 2, w, h, h / 2);
  ctx.fillStyle = bg;
  ctx.fill();
  if (border) {
    ctx.strokeStyle = border;
    ctx.lineWidth = 2.5;
    ctx.stroke();
  }
  ctx.fillStyle = fg;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, cx, cy + 2);
  ctx.restore();
}

function drawCapybaraBadge(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement | null,
  cx: number,
  cy: number,
  size: number,
  alpha: number,
  rotationRad: number,
  scale: number,
) {
  if (!img || !img.complete || alpha <= 0.01 || scale <= 0.01) return;
  ctx.save();
  ctx.globalAlpha = clamp01(alpha);
  ctx.translate(cx, cy);
  ctx.rotate(rotationRad);
  ctx.scale(scale, scale);

  // Warm paper shadow + rounded app-icon clip
  ctx.shadowColor = "rgba(8, 12, 24, 0.55)";
  ctx.shadowBlur = 36;
  ctx.shadowOffsetY = 16;

  const r = size * 0.22;
  roundRect(ctx, -size / 2, -size / 2, size, size, r);
  ctx.fillStyle = "#f5ebd6";
  ctx.fill();

  ctx.shadowColor = "transparent";
  ctx.save();
  roundRect(ctx, -size / 2, -size / 2, size, size, r);
  ctx.clip();
  ctx.drawImage(img, -size / 2, -size / 2, size, size);
  ctx.restore();

  roundRect(ctx, -size / 2, -size / 2, size, size, r);
  ctx.strokeStyle = "rgba(245, 235, 214, 0.9)";
  ctx.lineWidth = 6;
  ctx.stroke();
  ctx.restore();
}

interface ThreeSceneRig {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  resize: (width: number, height: number) => void;
  renderAt: (stingerId: StingerId, t: number, duration: number) => void;
  dispose: () => void;
}

function createThreeRig(initW = 1440, initH = 1920): ThreeSceneRig {
  const glCanvas = document.createElement("canvas");
  glCanvas.width = initW;
  glCanvas.height = initH;

  const renderer = new THREE.WebGLRenderer({
    canvas: glCanvas,
    antialias: true,
    alpha: false,
    preserveDrawingBuffer: true,
    powerPreference: "high-performance",
  });
  renderer.setSize(initW, initH, false);
  renderer.setPixelRatio(1);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;

  const scene = new THREE.Scene();
  const bgColor = new THREE.Color("#0b111e");
  scene.background = bgColor;
  scene.fog = new THREE.FogExp2("#0b111e", 0.042);

  const camera = new THREE.PerspectiveCamera(42, initW / initH, 0.1, 100);
  camera.position.set(0, 0, 7.8);

  // Studio Lights matching Capybara Brand Palette (Warm Paper + Cobalt + Clapperboard Red + Caramel)
  const ambient = new THREE.AmbientLight(0xf5ebd6, 0.72);
  scene.add(ambient);

  const keyLight = new THREE.DirectionalLight(0xfff1dc, 2.3);
  keyLight.position.set(4, 7, 6);
  scene.add(keyLight);

  const cobaltRim = new THREE.DirectionalLight(0x2d6ef0, 1.9);
  cobaltRim.position.set(-5.5, 3, -3.5);
  scene.add(cobaltRim);

  const redSpot = new THREE.PointLight(0xdc3830, 5.2, 24, 1.5);
  redSpot.position.set(2.2, -1.6, 3.4);
  scene.add(redSpot);

  const goldSpot = new THREE.PointLight(0xd98d44, 3.2, 20, 1.6);
  goldSpot.position.set(-2.4, 2.6, 2.8);
  scene.add(goldSpot);

  // Floating cinema dust particles (deterministic pseudo-random)
  const dustCount = 240;
  const dustPositions = new Float32Array(dustCount * 3);
  const seed = (i: number) => {
    const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
  };
  for (let i = 0; i < dustCount; i++) {
    dustPositions[i * 3] = (seed(i * 3) - 0.5) * 14;
    dustPositions[i * 3 + 1] = (seed(i * 3 + 1) - 0.5) * 16;
    dustPositions[i * 3 + 2] = (seed(i * 3 + 2) - 0.5) * 10 - 1.5;
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPositions, 3));
  const dustMat = new THREE.PointsMaterial({
    color: 0xf5ebd6,
    size: 0.055,
    transparent: true,
    opacity: 0.45,
    depthWrite: false,
  });
  const dust = new THREE.Points(dustGeo, dustMat);
  scene.add(dust);

  // ---- GROUP 1: 3D FLOATING FILM REEL MONOLITHS (stinger_01_intro) ----
  const introGroup = new THREE.Group();
  scene.add(introGroup);
  interface Tile {
    mesh: THREE.Mesh;
    home: THREE.Vector3;
    target: THREE.Vector3;
    rot: THREE.Euler;
    delay: number;
  }
  const tiles: Tile[] = [];
  const tileGeo = new THREE.BoxGeometry(1.15, 1.65, 0.1);
  const tileMatA = new THREE.MeshPhysicalMaterial({
    color: 0x162544,
    emissive: 0x123a8a,
    emissiveIntensity: 0.42,
    roughness: 0.22,
    metalness: 0.45,
    transparent: true,
    opacity: 0.78,
  });
  const tileMatB = new THREE.MeshPhysicalMaterial({
    color: 0x261d18,
    emissive: 0x8a4d12,
    emissiveIntensity: 0.36,
    roughness: 0.28,
    metalness: 0.42,
    transparent: true,
    opacity: 0.75,
  });
  const tileEdgeA = new THREE.EdgesGeometry(tileGeo);
  const tileLineMatA = new THREE.LineBasicMaterial({ color: 0x60a5fa, transparent: true, opacity: 0.5 });
  const tileLineMatB = new THREE.LineBasicMaterial({ color: 0xd98d44, transparent: true, opacity: 0.55 });
  for (let i = 0; i < 14; i++) {
    const isWarm = i % 3 === 0;
    const mesh = new THREE.Mesh(tileGeo, isWarm ? tileMatB : tileMatA);
    mesh.add(new THREE.LineSegments(tileEdgeA, isWarm ? tileLineMatB : tileLineMatA));
    const angle = (i / 14) * Math.PI * 2;
    const radius = 2.6 + (i % 3) * 0.65;
    const home = new THREE.Vector3(
      Math.cos(angle) * radius * 0.35,
      (seed(i + 17) - 0.5) * 4.5,
      2.2 + seed(i + 29) * 1.8,
    );
    const target = new THREE.Vector3(
      Math.cos(angle) * radius,
      Math.sin(angle) * 2.9 + (seed(i + 41) - 0.5) * 0.9,
      -2.4 - (i % 4) * 0.85,
    );
    const rot = new THREE.Euler(
      (seed(i + 101) - 0.5) * 0.65,
      -angle * 0.35 + (seed(i + 137) - 0.5) * 0.5,
      (seed(i + 173) - 0.5) * 0.35,
    );
    introGroup.add(mesh);
    tiles.push({ mesh, home, target, rot, delay: i * 0.045 });
  }
  const introRing = new THREE.Mesh(
    new THREE.TorusGeometry(2.45, 0.048, 20, 96),
    new THREE.MeshStandardMaterial({ color: 0x2d6ef0, emissive: 0x1a56c4, emissiveIntensity: 1.05, roughness: 0.18, metalness: 0.4 }),
  );
  introRing.position.set(0, 0.65, -2.1);
  introGroup.add(introRing);

  const introGoldRing = new THREE.Mesh(
    new THREE.TorusGeometry(1.92, 0.03, 16, 80),
    new THREE.MeshStandardMaterial({ color: 0xd98d44, emissive: 0x9c5a18, emissiveIntensity: 0.8, roughness: 0.22, metalness: 0.65 }),
  );
  introGoldRing.position.set(0, 0.65, -2.0);
  introGroup.add(introGoldRing);

  const introBeam = new THREE.Mesh(
    new THREE.PlaneGeometry(10, 0.055),
    new THREE.MeshBasicMaterial({ color: 0xdc3830, transparent: true, opacity: 0.85 }),
  );
  introBeam.position.set(0, -1.0, -1.5);
  introGroup.add(introBeam);

  // ---- GROUP 2: TIMELINE PRISMS (stinger_02_setup) ----
  const setupGroup = new THREE.Group();
  scene.add(setupGroup);
  const trackGeoA = new THREE.BoxGeometry(2.9, 1.35, 0.28);
  const trackMatA = new THREE.MeshPhysicalMaterial({
    color: 0x1e293b,
    emissive: 0x334155,
    emissiveIntensity: 0.35,
    roughness: 0.22,
    metalness: 0.45,
    transparent: true,
    opacity: 0.85,
  });
  const trackA = new THREE.Mesh(trackGeoA, trackMatA);
  trackA.add(new THREE.LineSegments(new THREE.EdgesGeometry(trackGeoA), new THREE.LineBasicMaterial({ color: 0xd98d44 })));
  setupGroup.add(trackA);

  const trackGeoB = new THREE.BoxGeometry(3.4, 1.55, 0.32);
  const trackMatB = new THREE.MeshPhysicalMaterial({
    color: 0x0f2759,
    emissive: 0x1a56c4,
    emissiveIntensity: 0.55,
    roughness: 0.16,
    metalness: 0.35,
    transparent: true,
    opacity: 0.88,
  });
  const trackB = new THREE.Mesh(trackGeoB, trackMatB);
  trackB.add(new THREE.LineSegments(new THREE.EdgesGeometry(trackGeoB), new THREE.LineBasicMaterial({ color: 0x60a5fa })));
  setupGroup.add(trackB);

  const setupAxis = new THREE.Mesh(
    new THREE.CylinderGeometry(0.025, 0.025, 6.2, 16),
    new THREE.MeshStandardMaterial({ color: 0xd98d44, emissive: 0x8a4d12, roughness: 0.3, metalness: 0.7 }),
  );
  setupAxis.rotation.z = Math.PI / 2;
  setupAxis.position.set(0, 0.15, -2.5);
  setupGroup.add(setupAxis);

  // ---- GROUP 3: VS OPPOSING PRISMS (stinger_03_diagnosis) ----
  const diagGroup = new THREE.Group();
  scene.add(diagGroup);
  const slabGeo = new THREE.BoxGeometry(3.1, 2.2, 0.22);
  const badSlab = new THREE.Mesh(
    slabGeo,
    new THREE.MeshPhysicalMaterial({
      color: 0x2b1517,
      emissive: 0x7f1d1d,
      emissiveIntensity: 0.5,
      roughness: 0.25,
      metalness: 0.4,
      transparent: true,
      opacity: 0.82,
    }),
  );
  badSlab.add(new THREE.LineSegments(new THREE.EdgesGeometry(slabGeo), new THREE.LineBasicMaterial({ color: 0xef4444 })));
  diagGroup.add(badSlab);

  const goodSlab = new THREE.Mesh(
    slabGeo,
    new THREE.MeshPhysicalMaterial({
      color: 0x0e2a38,
      emissive: 0x0e6e59,
      emissiveIntensity: 0.5,
      roughness: 0.18,
      metalness: 0.35,
      transparent: true,
      opacity: 0.85,
    }),
  );
  goodSlab.add(new THREE.LineSegments(new THREE.EdgesGeometry(slabGeo), new THREE.LineBasicMaterial({ color: 0x34d399 })));
  diagGroup.add(goodSlab);

  // ---- GROUP 4: CHAOTIC CUBES -> LASER -> ORDERED GRID (stinger_04_redline) ----
  const redlineGroup = new THREE.Group();
  scene.add(redlineGroup);
  interface CubeShard {
    mesh: THREE.Mesh;
    chaoticPos: THREE.Vector3;
    chaoticRot: THREE.Euler;
    orderedPos: THREE.Vector3;
  }
  const shards: CubeShard[] = [];
  const shardGeo = new THREE.BoxGeometry(0.42, 0.42, 0.42);
  const shardMat = new THREE.MeshStandardMaterial({
    color: 0x263147,
    emissive: 0x102a5c,
    emissiveIntensity: 0.35,
    roughness: 0.24,
    metalness: 0.68,
  });
  const shardEdgeMat = new THREE.LineBasicMaterial({ color: 0x60a5fa, transparent: true, opacity: 0.55 });
  const shardEdgeGeo = new THREE.EdgesGeometry(shardGeo);
  for (let i = 0; i < 20; i++) {
    const mesh = new THREE.Mesh(shardGeo, shardMat);
    mesh.add(new THREE.LineSegments(shardEdgeGeo, shardEdgeMat));
    const col = i % 4;
    const row = Math.floor(i / 4);
    const orderedPos = new THREE.Vector3((col - 1.5) * 0.78, (2.0 - row) * 0.72 + 0.35, -2.4);
    const chaoticPos = new THREE.Vector3(
      (seed(i * 5 + 1) - 0.5) * 4.8,
      (seed(i * 5 + 2) - 0.5) * 5.8 + 0.3,
      -1.5 - seed(i * 5 + 3) * 2.8,
    );
    const chaoticRot = new THREE.Euler(seed(i * 7) * 3.1, seed(i * 7 + 1) * 3.1, seed(i * 7 + 2) * 3.1);
    redlineGroup.add(mesh);
    shards.push({ mesh, chaoticPos, chaoticRot, orderedPos });
  }
  const laser = new THREE.Mesh(
    new THREE.BoxGeometry(8.2, 0.05, 0.05),
    new THREE.MeshBasicMaterial({ color: 0xff3b30, transparent: true, opacity: 0 }),
  );
  laser.rotation.z = -0.22;
  laser.position.set(0, 0.4, -0.7);
  redlineGroup.add(laser);

  // ---- GROUP 5: 3D FANNED SKILL CARDS (stinger_05_outro) ----
  const outroGroup = new THREE.Group();
  scene.add(outroGroup);
  const cardGeo = new THREE.BoxGeometry(1.75, 2.35, 0.09);
  const outroCardColors = [0x1a56c4, 0xdc3830, 0xd98d44];
  const outroCards: THREE.Mesh[] = [];
  for (let i = 0; i < 3; i++) {
    const mat = new THREE.MeshPhysicalMaterial({
      color: 0x162033,
      emissive: outroCardColors[i],
      emissiveIntensity: 0.35,
      roughness: 0.22,
      metalness: 0.45,
      transparent: true,
      opacity: 0.88,
    });
    const card = new THREE.Mesh(cardGeo, mat);
    card.add(
      new THREE.LineSegments(
        new THREE.EdgesGeometry(cardGeo),
        new THREE.LineBasicMaterial({ color: outroCardColors[i] }),
      ),
    );
    outroGroup.add(card);
    outroCards.push(card);
  }

  const resize = (width: number, height: number) => {
    glCanvas.width = width;
    glCanvas.height = height;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  };

  const renderAt = (stingerId: StingerId, t: number, duration: number) => {
    const isGeneric = stingerId.startsWith("generic_");
    const mappedId =
      stingerId === "generic_intro_bg"
        ? "stinger_01_intro"
        : stingerId === "generic_vs_bg"
          ? "stinger_03_diagnosis"
          : stingerId === "generic_outro_bg"
            ? "stinger_05_outro"
            : stingerId;

    introGroup.visible = mappedId === "stinger_01_intro";
    setupGroup.visible = mappedId === "stinger_02_setup";
    diagGroup.visible = mappedId === "stinger_03_diagnosis";
    redlineGroup.visible = mappedId === "stinger_04_redline";
    outroGroup.visible = mappedId === "stinger_05_outro";

    // Disable bitrate-eating dust particles on clean 2K generic backgrounds
    dust.visible = !isGeneric;
    dust.rotation.y = t * 0.05;
    dust.position.y = Math.sin(t * 0.4) * 0.18;

    // Reset default dark cinema background
    const darkBg = new THREE.Color("#0b111e");

    if (mappedId === "stinger_01_intro") {
      scene.background = darkBg;
      (scene.fog as THREE.FogExp2).color.copy(darkBg);

      const burst = easeOutCubic(clamp01(t / 1.15));
      camera.position.set(Math.sin(t * 0.55) * 0.2, Math.cos(t * 0.42) * 0.12, 8.2 - burst * 0.9);
      camera.lookAt(0, 0.15, 0);

      for (let i = 0; i < tiles.length; i++) {
        const tile = tiles[i];
        const local = easeOutCubic((t - tile.delay) / 1.1);
        tile.mesh.position.lerpVectors(tile.home, tile.target, local);
        tile.mesh.position.y += Math.sin(t * 1.1 + i * 0.7) * 0.14 * local;
        tile.mesh.rotation.set(
          tile.rot.x + Math.sin(t * 0.6 + i) * 0.08,
          tile.rot.y + t * 0.14,
          tile.rot.z,
        );
        tile.mesh.scale.setScalar(0.25 + local * 0.75);
      }

      introRing.visible = true;
      introRing.rotation.x = 0.88 + Math.sin(t * 0.55) * 0.16;
      introRing.rotation.y = 0.36 + Math.cos(t * 0.42) * 0.24;
      introRing.rotation.z = t * 0.22;
      introRing.scale.setScalar(0.35 + easeOutBack(clamp01(t / 0.95)) * 0.75);

      introGoldRing.visible = true;
      introGoldRing.rotation.x = 1.18 - Math.cos(t * 0.48) * 0.18;
      introGoldRing.rotation.y = -0.42 + Math.sin(t * 0.38) * 0.22;
      introGoldRing.rotation.z = -t * 0.32;
      introGoldRing.scale.setScalar(0.32 + easeOutBack(clamp01((t - 0.15) / 0.95)) * 0.72);

      (introBeam.material as THREE.MeshBasicMaterial).opacity = burst * 0.78;
      introBeam.scale.x = 0.2 + burst * 1.1;
    } else if (mappedId === "stinger_02_setup") {
      scene.background = darkBg;
      (scene.fog as THREE.FogExp2).color.copy(darkBg);
      camera.position.set(Math.sin(t * 0.5) * 0.25, 0.08, 7.6);
      camera.lookAt(0, 0.2, 0);

      const p1 = easeOutBack(clamp01(t / 1.1));
      const p2 = easeOutBack(clamp01((t - 2.2) / 1.1));
      trackA.position.set(-0.95, 1.65 + Math.sin(t * 1.4) * 0.08, -1.8);
      trackA.rotation.set(0.12, 0.38 + Math.sin(t * 0.7) * 0.12, -0.04);
      trackA.scale.setScalar(0.01 + p1 * 0.99);

      trackB.position.set(0.82, -0.55 + Math.cos(t * 1.3) * 0.08, -1.4);
      trackB.rotation.set(-0.1, -0.34 + Math.cos(t * 0.65) * 0.12, 0.04);
      trackB.scale.setScalar(0.01 + p2 * 0.99);

      setupAxis.rotation.x = t * 0.5;
    } else if (mappedId === "stinger_03_diagnosis") {
      scene.background = darkBg;
      (scene.fog as THREE.FogExp2).color.copy(darkBg);
      camera.position.set(Math.sin(t * 0.45) * 0.22, 0, 7.5);
      camera.lookAt(0, 0.2, 0);

      const badIn = easeOutCubic(clamp01(t / 0.85));
      const goodIn = easeOutBack(clamp01((t - 7.4) / 1.0));
      const badTilt = easeInOutCubic(clamp01((t - 6.8) / 1.2));

      badSlab.position.set(-0.5 - badTilt * 0.65, 1.35 + badTilt * 0.45, -1.8 - badTilt * 1.4);
      badSlab.rotation.set(0.14 + badTilt * 0.35, 0.28 + Math.sin(t * 0.9) * 0.1, -0.06 - badTilt * 0.22);
      badSlab.scale.setScalar(0.1 + badIn * 0.9);

      goodSlab.position.set(0.35, -0.65 + goodIn * 0.55, -2.5 + goodIn * 1.3);
      goodSlab.rotation.set(-0.08, -0.24 + Math.cos(t * 0.8) * 0.1, 0.03);
      goodSlab.scale.setScalar(0.01 + goodIn * 1.04);
    } else if (mappedId === "stinger_04_redline") {
      scene.background = darkBg;
      (scene.fog as THREE.FogExp2).color.copy(darkBg);
      const orderMix = easeInOutCubic(clamp01((t - 11.8) / 2.2));
      camera.position.set(Math.sin(t * 0.42) * 0.24, 0.1, 7.8 - orderMix * 0.5);
      camera.lookAt(0, 0.25, 0);

      for (let i = 0; i < shards.length; i++) {
        const s = shards[i];
        const driftX = Math.sin(t * 1.1 + i) * 0.14 * (1 - orderMix);
        const driftY = Math.cos(t * 0.9 + i * 0.7) * 0.14 * (1 - orderMix);
        s.mesh.position.lerpVectors(s.chaoticPos, s.orderedPos, orderMix);
        s.mesh.position.x += driftX;
        s.mesh.position.y += driftY;
        s.mesh.rotation.set(
          s.chaoticRot.x * (1 - orderMix) + t * (0.45 * (1 - orderMix) + 0.12 * orderMix),
          s.chaoticRot.y * (1 - orderMix) + t * 0.35,
          s.chaoticRot.z * (1 - orderMix),
        );
      }

      const laserActive = clamp01((t - 4.7) / 0.35) * (1 - clamp01((t - 11.6) / 0.6));
      (laser.material as THREE.MeshBasicMaterial).opacity = laserActive * 0.95;
      laser.scale.x = 0.05 + clamp01((t - 4.7) / 0.5) * 1.05;
      laser.position.y = 0.55 + Math.sin(t * 14) * 0.015;
      redSpot.intensity = 4.2 + laserActive * 6.5;
    } else if (mappedId === "stinger_05_outro") {
      scene.background = darkBg;
      (scene.fog as THREE.FogExp2).color.copy(darkBg);
      camera.position.set(Math.sin(t * 0.45) * 0.2, 0.05, 7.7);
      camera.lookAt(0, 0.15, 0);

      const fan = easeOutBack(clamp01((t - 0.5) / 1.4));
      for (let i = 0; i < 3; i++) {
        const offset = i - 1;
        const card = outroCards[i];
        card.position.set(
          offset * 1.38 * fan,
          1.35 + Math.sin(t * 1.5 + i * 1.1) * 0.1 - Math.abs(offset) * 0.18,
          -2.1 - Math.abs(offset) * 0.45,
        );
        card.rotation.set(0.1, -offset * 0.32 * fan + Math.sin(t * 0.7 + i) * 0.08, -offset * 0.14 * fan);
        card.scale.setScalar(0.01 + fan * 0.99);
      }
      goldSpot.intensity = 4.2 + Math.sin(t * 2) * 0.6;
    }

    // Subtle outro fade-friendly light stability near end
    void duration;
    renderer.render(scene, camera);
  };

  const dispose = () => {
    renderer.dispose();
  };

  return { renderer, scene, camera, resize, renderAt, dispose };
}

function drawGenericCleanOverlay(
  ctx: CanvasRenderingContext2D,
  stingerId: StingerId,
  t: number,
  capyImg: HTMLImageElement | null,
  cw: number,
  ch: number,
  showCapybara: boolean,
) {
  // Subtle cinema vignette only — NO baked text so Jianying native vector typography stays razor sharp
  const grad = ctx.createRadialGradient(cw / 2, ch * 0.46, Math.min(cw, ch) * 0.14, cw / 2, ch * 0.46, Math.max(cw, ch) * 0.72);
  grad.addColorStop(0, "rgba(11, 17, 30, 0.04)");
  grad.addColorStop(1, "rgba(6, 9, 16, 0.56)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, cw, ch);

  // Occasional Capybara Director cameo on intro clean bg (never permanently pinned)
  if (showCapybara && stingerId === "generic_intro_bg") {
    const capyIn = easeOutBack((t - 0.25) / 0.45);
    const capyOut = 1 - easeInOutCubic((t - 3.2) / 0.45);
    const capyScale = capyIn * capyOut;
    const capyWobble = Math.sin(t * 7.2) * 0.05;
    const badgeSize = Math.round(Math.min(cw, ch) * 0.19);
    drawCapybaraBadge(ctx, capyImg, cw / 2, ch * 0.27, badgeSize, capyOut, capyWobble, capyScale);
  }
}

function drawOverlay2D(
  ctx: CanvasRenderingContext2D,
  stingerId: StingerId,
  t: number,
  capyImg: HTMLImageElement | null,
) {
  // Subtle film vignette so 3D geometry & foreground typography pop cleanly
  const grad = ctx.createRadialGradient(W / 2, H * 0.44, 180, W / 2, H * 0.44, 1180);
  grad.addColorStop(0, "rgba(11, 17, 30, 0.06)");
  grad.addColorStop(1, "rgba(6, 9, 16, 0.62)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, W, H);

  // Top studio micro-header (clean Chinese creator identity, no dev jargon)
  ctx.save();
  ctx.fillStyle = "rgba(245, 235, 214, 0.62)";
  ctx.font = `600 26px ${FONT_SANS}`;
  ctx.textAlign = "left";
  ctx.fillText("兜导AIGC · 第 01 期", 68, 128);
  ctx.textAlign = "right";
  ctx.fillStyle = "rgba(217, 141, 68, 0.86)";
  ctx.fillText("60 集短剧实测复盘", W - 68, 128);
  ctx.restore();

  // =========================================================================
  // STINGER 01: CINEMA INTRO + OCCASIONAL CAPYBARA CLAPPERBOARD
  // =========================================================================
  if (stingerId === "stinger_01_intro") {
    const a1 = easeOutCubic(t / 0.6);
    const ySlide = (1 - a1) * 48;

    // Occasional Capybara Director pops in cleanly at 0.25s -> exits at 4.0s
    const capyIn = easeOutBack((t - 0.25) / 0.5);
    const capyOut = 1 - easeInOutCubic((t - 4.0) / 0.5);
    const capyScale = capyIn * capyOut;
    const capyWobble = Math.sin(t * 7.2) * 0.06;
    drawCapybaraBadge(ctx, capyImg, W / 2, 425, 250, capyOut, capyWobble, capyScale);

    // Headline block
    ctx.save();
    ctx.globalAlpha = a1;
    drawPill(ctx, "60 集 AI 短剧 · 剧本与台词实测", W / 2, 642 + ySlide, "rgba(26, 86, 196, 0.92)", "#f5ebd6", "rgba(245,235,214,0.45)", 30);

    ctx.textAlign = "center";
    ctx.fillStyle = "#f5ebd6";
    ctx.font = `800 94px ${FONT_SANS}`;
    ctx.fillText("60 集短剧", W / 2, 784 + ySlide);
    ctx.fillStyle = "#f5ebd6";
    ctx.font = `800 84px ${FONT_SANS}`;
    ctx.fillText("写到一半换模型", W / 2, 892 + ySlide);

    // Second beat accent (when VO_01 sentence 3 lands ~3.5s)
    const a2 = easeOutCubic((t - 3.4) / 0.5);
    ctx.globalAlpha = a2;
    const cardY = 990 + (1 - a2) * 40;
    roundRect(ctx, 110, cardY, W - 220, 178, 28);
    ctx.fillStyle = "rgba(18, 30, 54, 0.86)";
    ctx.fill();
    ctx.strokeStyle = "rgba(217, 141, 68, 0.7)";
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.fillStyle = "#d98d44";
    ctx.font = `700 34px ${FONT_SANS}`;
    ctx.fillText("10 年程序员业余硬磕 · 真实对比", W / 2, cardY + 64);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 46px ${FONT_SANS}`;
    ctx.fillText("前后两段剧情，差距直接震住", W / 2, cardY + 128);
    ctx.restore();
    return;
  }

  // =========================================================================
  // STINGER 02: DUAL TIMELINE SETUP (NO CAPYBARA)
  // =========================================================================
  if (stingerId === "stinger_02_setup") {
    const aTop = easeOutCubic(t / 0.5);
    const aCard1 = easeOutCubic((t - 3.3) / 0.55);
    const aCard2 = easeOutCubic((t - 5.3) / 0.55);
    const aBottom = easeOutCubic((t - 7.1) / 0.5);

    ctx.save();
    ctx.globalAlpha = aTop;
    drawPill(ctx, "新手做短剧第 1 关 · 剧本与台词", W / 2, 315, "rgba(26, 86, 196, 0.36)", "#dbeafe", "rgba(96, 165, 250, 0.72)", 34);

    // Card 1: EP01-20
    ctx.globalAlpha = aCard1;
    const y1 = 415 + (1 - aCard1) * 40;
    roundRect(ctx, 96, y1, W - 192, 260, 32);
    ctx.fillStyle = "rgba(18, 25, 40, 0.86)";
    ctx.fill();
    ctx.strokeStyle = "rgba(217, 141, 68, 0.65)";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.fillStyle = "#d98d44";
    ctx.font = `700 32px ${FONT_MONO}`;
    ctx.fillText("EP01 ── EP20", 148, y1 + 68);
    ctx.fillStyle = "#f5ebd6";
    ctx.font = `800 62px ${FONT_SANS}`;
    ctx.fillText("豆包 + Codex", 148, y1 + 150);
    ctx.fillStyle = "rgba(245, 235, 214, 0.72)";
    ctx.font = `500 32px ${FONT_SANS}`;
    ctx.fillText("早期探索阶段 · 逐场磨台词", 148, y1 + 212);

    // VS divider
    ctx.globalAlpha = aCard2;
    drawPill(ctx, "VS", W / 2, 728, "#dc3830", "#ffffff", "#f5ebd6", 34);

    // Card 2: EP21-60
    const y2 = 782 + (1 - aCard2) * 40;
    roundRect(ctx, 96, y2, W - 192, 260, 32);
    ctx.fillStyle = "rgba(15, 36, 82, 0.88)";
    ctx.fill();
    ctx.strokeStyle = "rgba(96, 165, 250, 0.85)";
    ctx.lineWidth = 3.5;
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.fillStyle = "#60a5fa";
    ctx.font = `700 32px ${FONT_MONO}`;
    ctx.fillText("EP21 ── EP60", 148, y2 + 68);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 68px ${FONT_SANS}`;
    ctx.fillText("Gemini 主笔", 148, y2 + 152);
    ctx.fillStyle = "rgba(191, 219, 254, 0.88)";
    ctx.font = `500 32px ${FONT_SANS}`;
    ctx.fillText("后期换模型 · 跑通红果短剧节奏", 148, y2 + 214);

    // Direct sound preview callout
    ctx.globalAlpha = aBottom;
    const y3 = 1118 + (1 - aBottom) * 32;
    roundRect(ctx, 130, y3, W - 260, 146, 26);
    ctx.fillStyle = "rgba(220, 56, 48, 0.92)";
    ctx.fill();
    ctx.textAlign = "center";
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 44px ${FONT_SANS}`;
    ctx.fillText("🔊 下面直接放成片原声对比", W / 2, y3 + 62);
    ctx.fillStyle = "rgba(245, 235, 214, 0.92)";
    ctx.font = `600 30px ${FONT_SANS}`;
    ctx.fillText("先听早期 EP02 后台对峙", W / 2, y3 + 112);
    ctx.restore();
    return;
  }

  // =========================================================================
  // STINGER 03: DIAGNOSIS + BRIEF CAPYBARA ROAST PEEK
  // =========================================================================
  if (stingerId === "stinger_03_diagnosis") {
    const a1 = easeOutCubic(t / 0.5);
    const a2 = easeOutCubic((t - 2.3) / 0.5);
    const a3 = easeOutCubic((t - 7.8) / 0.55);

    ctx.save();
    ctx.globalAlpha = a1;
    drawPill(ctx, "刚才 EP02 听出问题了吗？", W / 2, 290, "rgba(220, 56, 48, 0.25)", "#fca5a5", "rgba(239, 68, 68, 0.7)", 32);

    // Diagnosis Card (Early Codex)
    roundRect(ctx, 88, 365, W - 176, 430, 32);
    ctx.fillStyle = "rgba(26, 15, 19, 0.88)";
    ctx.fill();
    ctx.strokeStyle = "rgba(239, 68, 68, 0.75)";
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.textAlign = "left";
    ctx.fillStyle = "#f87171";
    ctx.font = `700 32px ${FONT_SANS}`;
    ctx.fillText("早期 · 豆包 + Codex 写法的通病", 142, 438);

    ctx.fillStyle = "#f5ebd6";
    ctx.font = `800 54px ${FONT_SANS}`;
    ctx.fillText("不是不像人话，而是：", 142, 518);

    ctx.globalAlpha = a2;
    const bullets = [
      "❌ 动不动「站桩上价值」讲大道理",
      "❌ 靠「生硬尬吵」制造假冲突",
      "⚠️ 竖屏短剧前 5 秒就容易划走",
    ];
    bullets.forEach((line, idx) => {
      ctx.fillStyle = idx === 2 ? "#fbbf24" : "#ffffff";
      ctx.font = `700 40px ${FONT_SANS}`;
      ctx.fillText(line, 142, 606 + idx * 72);
    });

    // Transition to EP55 Gemini
    ctx.globalAlpha = a3;
    const yG = 860 + (1 - a3) * 44;
    roundRect(ctx, 88, yG, W - 176, 330, 32);
    ctx.fillStyle = "rgba(12, 42, 56, 0.9)";
    ctx.fill();
    ctx.strokeStyle = "rgba(52, 211, 153, 0.85)";
    ctx.lineWidth = 3.5;
    ctx.stroke();

    ctx.textAlign = "left";
    ctx.fillStyle = "#34d399";
    ctx.font = `700 32px ${FONT_SANS}`;
    ctx.fillText("那换到后期 Gemini 之后呢？", 142, yG + 74);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 56px ${FONT_SANS}`;
    ctx.fillText("直接看 EP55 发布会成片", 142, yG + 158);
    ctx.fillStyle = "rgba(209, 250, 229, 0.88)";
    ctx.font = `600 34px ${FONT_SANS}`;
    ctx.fillText("🔊 听对比：亮契约 → 拍案斩约 → 响指收工", 142, yG + 242);
    ctx.restore();

    // Occasional Capybara Director peeks briefly from bottom-right during roast (2.0s -> 6.8s)
    const capyIn = easeOutBack((t - 2.0) / 0.45);
    const capyOut = 1 - easeInOutCubic((t - 6.6) / 0.45);
    const peekX = W - 185 + (1 - capyIn * capyOut) * 260;
    const peekY = 1230;
    drawCapybaraBadge(ctx, capyImg, peekX, peekY, 210, capyOut, -0.14 + Math.sin(t * 6) * 0.05, capyIn * capyOut);
    return;
  }

  // =========================================================================
  // STINGER 04: 3-PHASE REDLINE LASER + TWO-STEP WORKFLOW + SUBTLE SKILL PROP
  // =========================================================================
  if (stingerId === "stinger_04_redline") {
    // Phase 1 (0 - 4.7s): Hongguo Punch celebration
    if (t < 4.7) {
      const aIn = easeOutCubic(t / 0.45);
      const aOut = 1 - easeInOutCubic((t - 4.2) / 0.45);
      ctx.save();
      ctx.globalAlpha = aIn * aOut;
      drawPill(ctx, "后期 Gemini 实测效果", W / 2, 360, "rgba(16, 185, 129, 0.26)", "#6ee7b7", "rgba(52, 211, 153, 0.75)", 34);
      ctx.textAlign = "center";
      ctx.fillStyle = "#f5ebd6";
      ctx.font = `800 78px ${FONT_SANS}`;
      ctx.fillText("瞬间有红果短剧", W / 2, 520);
      ctx.fillStyle = "#34d399";
      ctx.font = `800 84px ${FONT_SANS}`;
      ctx.fillText("那味儿了！", W / 2, 626);

      roundRect(ctx, 108, 710, W - 216, 360, 32);
      ctx.fillStyle = "rgba(15, 28, 48, 0.86)";
      ctx.fill();
      ctx.strokeStyle = "rgba(96, 165, 250, 0.6)";
      ctx.lineWidth = 3;
      ctx.stroke();

      const tags = [
        "✅ 去掉硬吵和说教废话",
        "✅ 道具（百日婚约）直接推进剧情",
        "✅ 动作卡点一刀切，爽感拉满",
      ];
      ctx.textAlign = "left";
      tags.forEach((line, idx) => {
        ctx.fillStyle = "#ffffff";
        ctx.font = `700 40px ${FONT_SANS}`;
        ctx.fillText(line, 164, 804 + idx * 96);
      });
      ctx.restore();
      return;
    }

    // Phase 2 (4.7 - 12.2s): Crimson Laser Slash on Gemini Raw Cringe
    if (t < 12.2) {
      const aIn = easeOutCubic((t - 4.7) / 0.45);
      const aOut = 1 - easeInOutCubic((t - 11.6) / 0.55);
      const slashProgress = easeOutCubic((t - 6.6) / 0.5);

      ctx.save();
      ctx.globalAlpha = aIn * aOut;
      drawPill(ctx, "⚠️ 但千万别让 Gemini 直接裸写！", W / 2, 310, "rgba(220, 56, 48, 0.92)", "#ffffff", "#f5ebd6", 34);

      // Bad Quote Box 1
      roundRect(ctx, 88, 410, W - 176, 260, 28);
      ctx.fillStyle = "rgba(32, 14, 18, 0.9)";
      ctx.fill();
      ctx.strokeStyle = "rgba(239, 68, 68, 0.8)";
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.textAlign = "left";
      ctx.fillStyle = "#f87171";
      ctx.font = `700 30px ${FONT_SANS}`;
      ctx.fillText("裸写雷区 01 · 抽象修饰", 140, 476);
      ctx.fillStyle = "#f5ebd6";
      ctx.font = `800 44px ${FONT_SANS}`;
      ctx.fillText("“声音如裹挟着西伯利亚", 140, 550);
      ctx.fillText("  寒流的冰刃……”", 140, 614);

      // Bad Quote Box 2
      roundRect(ctx, 88, 720, W - 176, 210, 28);
      ctx.fillStyle = "rgba(32, 14, 18, 0.9)";
      ctx.fill();
      ctx.strokeStyle = "rgba(239, 68, 68, 0.8)";
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.fillStyle = "#f87171";
      ctx.font = `700 30px ${FONT_SANS}`;
      ctx.fillText("裸写雷区 02 · 网文套话", 140, 786);
      ctx.fillStyle = "#f5ebd6";
      ctx.font = `800 48px ${FONT_SANS}`;
      ctx.fillText("“眼神中杀意弥漫、气场全开”", 140, 868);

      // Red Pen Strikethrough Slash across both boxes
      if (slashProgress > 0.01) {
        ctx.strokeStyle = "#ff3b30";
        ctx.lineWidth = 14;
        ctx.lineCap = "round";
        ctx.shadowColor = "rgba(255, 59, 48, 0.9)";
        ctx.shadowBlur = 24;

        ctx.beginPath();
        ctx.moveTo(118, 560);
        ctx.lineTo(118 + (W - 236) * slashProgress, 520);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(118, 862);
        ctx.lineTo(118 + (W - 236) * slashProgress, 824);
        ctx.stroke();
        ctx.shadowBlur = 0;
      }

      // Verdict callout
      const aVerdict = easeOutCubic((t - 9.4) / 0.45);
      ctx.globalAlpha = aIn * aOut * aVerdict;
      roundRect(ctx, 110, 995, W - 220, 195, 28);
      ctx.fillStyle = "rgba(18, 28, 48, 0.9)";
      ctx.fill();
      ctx.strokeStyle = "#d98d44";
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.textAlign = "center";
      ctx.fillStyle = "#fbbf24";
      ctx.font = `800 44px ${FONT_SANS}`;
      ctx.fillText("❌ AI 视频模型根本拍不出来", W / 2, 1074);
      ctx.fillStyle = "#f5ebd6";
      ctx.font = `600 34px ${FONT_SANS}`;
      ctx.fillText("配音一念还满屏中二尬味", W / 2, 1138);
      ctx.restore();
      return;
    }

    // Phase 3 (12.2 - 20.1s): Ordered Grid + Two-Step Shootable Workflow + Subtle Skill File Icon
    const a3 = easeOutCubic((t - 12.2) / 0.5);
    const aStep2 = easeOutCubic((t - 15.0) / 0.55);

    ctx.save();
    ctx.globalAlpha = a3;
    drawPill(ctx, "🛠️ 实测跑通的两步走办法", W / 2, 285, "rgba(26, 86, 196, 0.92)", "#ffffff", "#f5ebd6", 34);

    // Step 1 Card
    roundRect(ctx, 88, 360, W - 176, 260, 32);
    ctx.fillStyle = "rgba(15, 34, 74, 0.9)";
    ctx.fill();
    ctx.strokeStyle = "rgba(96, 165, 250, 0.85)";
    ctx.lineWidth = 3.5;
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.fillStyle = "#60a5fa";
    ctx.font = `800 30px ${FONT_SANS}`;
    ctx.fillText("第 1 步 · 搭强冲突骨架", 142, 424);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 52px ${FONT_SANS}`;
    ctx.fillText("先用 Gemini 拉冲突与反转", 142, 502);
    ctx.fillStyle = "rgba(191, 219, 254, 0.9)";
    ctx.font = `600 32px ${FONT_SANS}`;
    ctx.fillText("解决短剧平淡、前 5 秒留不住人的问题", 142, 574);

    // Step 2 Card + Natural Floating Markdown Skill File Icon (like benchmark subtle prop!)
    ctx.globalAlpha = aStep2;
    const yS2 = 665 + (1 - aStep2) * 36;
    roundRect(ctx, 88, yS2, W - 176, 540, 32);
    ctx.fillStyle = "rgba(12, 42, 38, 0.92)";
    ctx.fill();
    ctx.strokeStyle = "rgba(52, 211, 153, 0.9)";
    ctx.lineWidth = 3.5;
    ctx.stroke();

    // Sleek floating Markdown Skill Icon on top-right of Step 2 card
    const iconScale = easeOutBack((t - 15.2) / 0.55);
    ctx.save();
    ctx.translate(W - 210, yS2 + 106);
    ctx.rotate(0.06 + Math.sin(t * 3.2) * 0.03);
    ctx.scale(iconScale, iconScale);
    roundRect(ctx, -72, -72, 144, 144, 28);
    ctx.fillStyle = "#f5ebd6";
    ctx.fill();
    ctx.strokeStyle = "#10b981";
    ctx.lineWidth = 5;
    ctx.stroke();
    roundRect(ctx, -40, -48, 80, 62, 12);
    ctx.fillStyle = "#0f766e";
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 36px ${FONT_MONO}`;
    ctx.textAlign = "center";
    ctx.fillText("MD", 0, -4);
    ctx.fillStyle = "#0b111e";
    ctx.font = `800 22px ${FONT_SANS}`;
    ctx.fillText("去AI味 SKILL", 0, 48);
    ctx.restore();

    ctx.textAlign = "left";
    ctx.fillStyle = "#34d399";
    ctx.font = `800 30px ${FONT_SANS}`;
    ctx.fillText("第 2 步 · 过自写 Skill 清单", 142, yS2 + 64);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 48px ${FONT_SANS}`;
    ctx.fillText("去 AI 味 + 可拍性重写", 142, yS2 + 138);

    // Concrete rewrite mini-box
    roundRect(ctx, 136, yS2 + 206, W - 272, 280, 22);
    ctx.fillStyle = "rgba(7, 17, 26, 0.84)";
    ctx.fill();
    ctx.fillStyle = "#f87171";
    ctx.font = `600 34px ${FONT_SANS}`;
    ctx.fillText("删：西伯利亚寒流冰刃 / 杀意弥漫", 174, yS2 + 278);
    ctx.fillStyle = "#34d399";
    ctx.font = `700 38px ${FONT_SANS}`;
    ctx.fillText("改：压低声线 + 推近无笑意眼神", 174, yS2 + 354);
    ctx.fillText("   + 重锤拍案亮百日婚约协议", 174, yS2 + 418);
    ctx.restore();
    return;
  }

  // =========================================================================
  // STINGER 05: INTERACTIVE OPEN OUTRO (LET VIEWERS VOTE NEXT TOPIC!)
  // =========================================================================
  if (stingerId === "stinger_05_outro") {
    const a1 = easeOutCubic(t / 0.5);
    const a2 = easeOutCubic((t - 4.0) / 0.55);
    const a3 = easeOutCubic((t - 6.8) / 0.55);

    // Capybara Director returns cheerfully for finale
    const capyIn = easeOutBack((t - 0.2) / 0.55);
    const sway = Math.sin(t * 4.2) * 0.06;
    drawCapybaraBadge(ctx, capyImg, W / 2, 345, 236, 1, sway, capyIn);

    ctx.save();
    // Beat 1: Open topic chips (not locked in!)
    ctx.globalAlpha = a1;
    drawPill(ctx, "🎬 60 集短剧制作全流程复盘", W / 2, 522, "rgba(217, 141, 68, 0.94)", "#0b111e", "#f5ebd6", 32);

    roundRect(ctx, 88, 582, W - 176, 204, 28);
    ctx.fillStyle = "rgba(18, 30, 56, 0.92)";
    ctx.fill();
    ctx.strokeStyle = "rgba(217, 141, 68, 0.85)";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.textAlign = "center";
    ctx.fillStyle = "#f5ebd6";
    ctx.font = `800 44px ${FONT_SANS}`;
    ctx.fillText("分镜提示词 · 角色造型 · 剪辑避坑", W / 2, 668);
    ctx.fillStyle = "rgba(245, 235, 214, 0.78)";
    ctx.font = `600 32px ${FONT_SANS}`;
    ctx.fillText("后面都能按大家关心的一一拆解", W / 2, 734);

    // Beat 2: 60-episode review tease
    ctx.globalAlpha = a2;
    const yMid = 824 + (1 - a2) * 28;
    roundRect(ctx, 130, yMid, W - 260, 112, 24);
    ctx.fillStyle = "rgba(12, 42, 38, 0.9)";
    ctx.fill();
    ctx.strokeStyle = "rgba(52, 211, 153, 0.78)";
    ctx.lineWidth = 2.5;
    ctx.stroke();
    ctx.fillStyle = "#6ee7b7";
    ctx.font = `700 34px ${FONT_SANS}`;
    ctx.fillText("60 集短剧审核中 · 过审回来摊开聊", W / 2, yMid + 68);

    // Beat 3: Open interactive question (boosts comments + lets audience pick!)
    ctx.globalAlpha = a3;
    const yQ = 974 + (1 - a3) * 30;
    roundRect(ctx, 88, yQ, W - 176, 236, 30);
    ctx.fillStyle = "rgba(15, 30, 58, 0.92)";
    ctx.fill();
    ctx.strokeStyle = "rgba(96, 165, 250, 0.88)";
    ctx.lineWidth = 3.5;
    ctx.stroke();

    ctx.textAlign = "center";
    ctx.fillStyle = "#fbbf24";
    ctx.font = `800 40px ${FONT_SANS}`;
    ctx.fillText("💬 评论区聊聊", W / 2, yQ + 72);
    ctx.fillStyle = "#ffffff";
    ctx.font = `800 50px ${FONT_SANS}`;
    ctx.fillText("下一期你们最想先听什么？", W / 2, yQ + 148);
    ctx.fillStyle = "#60a5fa";
    ctx.font = `700 34px ${FONT_SANS}`;
    ctx.fillText("或者聊聊你写短剧常用哪个 AI 模型", W / 2, yQ + 206);
    ctx.restore();
  }
}

declare global {
  interface Window {
    __renderStinger?: (stingerId: StingerId, durationSec?: number) => Promise<{ ok: boolean; bytes: number; path: string }>;
    __renderAllStingers?: () => Promise<Array<{ id: StingerId; ok: boolean; bytes: number; path: string }>>;
    __stingerStudioReady?: boolean;
  }
}

export function StudioOpsStingerStudio() {
  const outputCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const rigRef = useRef<ThreeSceneRig | null>(null);
  const capyImgRef = useRef<HTMLImageElement | null>(null);
  const [aspectId, setAspectId] = useState<AspectPresetId>("3:4");
  const [activeId, setActiveId] = useState<StingerId>("generic_intro_bg");
  const [outputDir, setOutputDir] = useState("ep02-character-design");
  const [showCapybara, setShowCapybara] = useState(true);
  const [status, setStatus] = useState("准备就绪（3:4 2K · 1440×1920 无字纯净底片模式）");
  const [busy, setBusy] = useState(false);

  const preset = ASPECT_PRESETS.find((p) => p.id === aspectId) ?? ASPECT_PRESETS[0];

  const drawFrame = useCallback(
    (stingerId: StingerId, t: number, duration: number) => {
      const outCanvas = outputCanvasRef.current;
      const rig = rigRef.current;
      if (!outCanvas || !rig) return;
      const cw = preset.width;
      const ch = preset.height;
      if (outCanvas.width !== cw || outCanvas.height !== ch) {
        outCanvas.width = cw;
        outCanvas.height = ch;
      }
      rig.resize(cw, ch);
      rig.renderAt(stingerId, t, duration);
      const ctx = outCanvas.getContext("2d");
      if (!ctx) return;
      ctx.clearRect(0, 0, cw, ch);
      ctx.drawImage(rig.renderer.domElement, 0, 0, cw, ch);
      if (stingerId.startsWith("generic_")) {
        drawGenericCleanOverlay(ctx, stingerId, t, capyImgRef.current, cw, ch, showCapybara);
      } else {
        // Legacy EP01 stingers were authored on 1080x1920; center-scale cleanly when previewed on 3:4 or 1:1
        ctx.save();
        const scale = Math.min(cw / W, ch / H);
        ctx.translate((cw - W * scale) / 2, (ch - H * scale) / 2);
        ctx.scale(scale, scale);
        drawOverlay2D(ctx, stingerId, t, capyImgRef.current);
        ctx.restore();
      }
    },
    [preset.height, preset.width, showCapybara],
  );

  const renderStingerToDisk = useCallback(
    async (stingerId: StingerId, customDurationSec?: number) => {
      const cfg = STINGERS.find((s) => s.id === stingerId) ?? STINGERS[0];
      const durationSec = customDurationSec ?? cfg.durationSec;
      const canvas = outputCanvasRef.current;
      if (!canvas) throw new Error("Canvas not mounted");

      setActiveId(stingerId);
      setBusy(true);
      setStatus(`正在录制 ${stingerId} (${durationSec}s, ${preset.width}×${preset.height})...`);

      // Wait for capybara logo image if still loading
      const img = capyImgRef.current;
      if (img && !img.complete) {
        await new Promise<void>((resolve) => {
          img.onload = () => resolve();
          img.onerror = () => resolve();
        });
      }

      const stream = canvas.captureStream(30);
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
        ? "video/webm;codecs=vp9"
        : "video/webm;codecs=vp8";
      const recorder = new MediaRecorder(stream, {
        mimeType,
        videoBitsPerSecond: 22_000_000,
      });

      const chunks: Blob[] = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const stopped = new Promise<Blob>((resolve) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType }));
      });

      drawFrame(stingerId, 0, durationSec);
      recorder.start(250);

      const startMs = performance.now();
      await new Promise<void>((resolve) => {
        const tick = (now: number) => {
          const elapsedSec = (now - startMs) / 1000;
          if (elapsedSec >= durationSec) {
            drawFrame(stingerId, durationSec, durationSec);
            resolve();
            return;
          }
          drawFrame(stingerId, elapsedSec, durationSec);
          requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      });

      recorder.stop();
      const blob = await stopped;
      stream.getTracks().forEach((tr) => tr.stop());

      const safeDir = outputDir.trim() || (stingerId.startsWith("generic_") ? "ep02-character-design" : "ep01-script-models");
      const fileSuffix = preset.id.replace(":", "x");
      const filename = stingerId.startsWith("generic_") ? `${stingerId}_${fileSuffix}.webm` : `${stingerId}.webm`;

      setStatus(`正在保存 ${safeDir}/stingers/${filename} (${(blob.size / 1024 / 1024).toFixed(2)} MB)...`);
      const res = await fetch(
        `/api/studio-ops/render-output?dir=${encodeURIComponent(safeDir)}&name=${encodeURIComponent(filename)}`,
        {
          method: "POST",
          headers: { "Content-Type": "video/webm" },
          body: blob,
        },
      );
      if (!res.ok) {
        throw new Error(`Upload failed: ${res.status} ${await res.text()}`);
      }
      const data = (await res.json()) as { ok: boolean; bytes: number; path: string };
      setStatus(`已完成 ${filename} (${(data.bytes / 1024 / 1024).toFixed(2)} MB)`);
      setBusy(false);
      return data;
    },
    [drawFrame, outputDir, preset.height, preset.id, preset.width],
  );

  useEffect(() => {
    const rig = createThreeRig(preset.width, preset.height);
    rigRef.current = rig;

    let cancelled = false;
    const img = new Image();
    img.crossOrigin = "anonymous";
    capyImgRef.current = img;
    img.onload = () => {
      if (!cancelled) {
        drawFrame(activeId, 1.8, 5.0);
      }
    };
    img.src = "/api/studio-ops/asset?path=brand/capybara-director.png";

    return () => {
      cancelled = true;
      rig.dispose();
      rigRef.current = null;
    };
    // Create WebGL rig once on mount; resize handled cleanly in drawFrame
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const cfg = STINGERS.find((s) => s.id === activeId) ?? STINGERS[0];
    drawFrame(activeId, Math.min(2.2, cfg.durationSec * 0.35), cfg.durationSec);
    setStatus(`已切换：${cfg.label} · ${preset.width}×${preset.height}`);
  }, [activeId, drawFrame, preset.height, preset.width]);

  useEffect(() => {
    window.__renderStinger = renderStingerToDisk;
    window.__renderAllStingers = async () => {
      const results: Array<{ id: StingerId; ok: boolean; bytes: number; path: string }> = [];
      for (const s of STINGERS.filter((item) => item.generic)) {
        const r = await renderStingerToDisk(s.id, s.durationSec);
        results.push({ id: s.id, ...r });
      }
      return results;
    };
    window.__stingerStudioReady = true;

    return () => {
      window.__stingerStudioReady = false;
      delete window.__renderStinger;
      delete window.__renderAllStingers;
    };
  }, [renderStingerToDisk]);

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "#0b111e",
        color: "#f5ebd6",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        padding: "20px",
        gap: "14px",
        fontFamily: FONT_SANS,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap", justifyContent: "center" }}>
        <Link
          to={studioOpsPath("accounts")}
          style={{
            color: "#f5ebd6",
            textDecoration: "none",
            padding: "8px 14px",
            borderRadius: "999px",
            border: "1px solid rgba(245,235,214,0.25)",
          }}
        >
          ← 返回运营管家
        </Link>
        <strong>Three.js 3D 过场渲染台（{preset.label}）</strong>
        <span style={{ color: "#d98d44", fontSize: "14px" }}>{status}</span>
      </div>

      {/* Aspect ratio + output directory + Capybara toggle */}
      <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", justifyContent: "center", alignItems: "center" }}>
        {ASPECT_PRESETS.map((ap) => (
          <button
            key={ap.id}
            type="button"
            disabled={busy}
            onClick={() => setAspectId(ap.id)}
            style={{
              padding: "6px 12px",
              borderRadius: "999px",
              border: aspectId === ap.id ? "1.5px solid #60a5fa" : "1px solid rgba(245,235,214,0.2)",
              background: aspectId === ap.id ? "rgba(45,110,240,0.28)" : "rgba(255,255,255,0.05)",
              color: "#f5ebd6",
              cursor: "pointer",
              fontSize: "13px",
            }}
          >
            {ap.label}
          </button>
        ))}

        <label style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "13px", color: "#cbd5e1" }}>
          导出目录:
          <input
            type="text"
            value={outputDir}
            disabled={busy}
            onChange={(e) => setOutputDir(e.target.value)}
            style={{
              background: "rgba(255,255,255,0.08)",
              border: "1px solid rgba(245,235,214,0.25)",
              color: "#f5ebd6",
              borderRadius: "8px",
              padding: "5px 10px",
              width: "190px",
              fontSize: "13px",
            }}
          />
        </label>

        <label style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "13px", color: "#cbd5e1", cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={showCapybara}
            disabled={busy}
            onChange={(e) => setShowCapybara(e.target.checked)}
          />
          开场露卡皮巴拉
        </label>
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", justifyContent: "center", maxWidth: "1080px" }}>
        {STINGERS.map((s) => (
          <button
            key={s.id}
            type="button"
            disabled={busy}
            onClick={() => setActiveId(s.id)}
            style={{
              padding: "7px 13px",
              borderRadius: "10px",
              border: activeId === s.id ? "1.5px solid #d98d44" : "1px solid rgba(245,235,214,0.2)",
              background: activeId === s.id ? "rgba(217,141,68,0.22)" : s.generic ? "rgba(52,211,153,0.1)" : "rgba(255,255,255,0.05)",
              color: "#f5ebd6",
              cursor: "pointer",
              fontSize: "13px",
            }}
          >
            {s.label} ({s.durationSec}s)
          </button>
        ))}
        <button
          type="button"
          disabled={busy}
          onClick={() => void renderStingerToDisk(activeId)}
          style={{
            padding: "8px 16px",
            borderRadius: "10px",
            border: "none",
            background: "#dc3830",
            color: "#fff",
            fontWeight: 700,
            cursor: "pointer",
          }}
        >
          导出 2K 无字 3D 过场
        </button>
      </div>

      <canvas
        ref={outputCanvasRef}
        width={preset.width}
        height={preset.height}
        style={{
          height: "72vh",
          aspectRatio: preset.cssAspect,
          borderRadius: "18px",
          border: "1px solid rgba(245,235,214,0.22)",
          boxShadow: "0 24px 64px rgba(0,0,0,0.65)",
        }}
      />
    </div>
  );
}
