import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { StudioOpsDeckSlideType } from "../lib/studioOps";

interface DeckThreeStageProps {
  slideType: StudioOpsDeckSlideType;
  beat: number;
  slideIndex: number;
}

interface TileState {
  mesh: THREE.Mesh;
  homePos: THREE.Vector3;
  explodePos: THREE.Vector3;
  explodeRot: THREE.Euler;
  delay: number;
}

interface ShardState {
  mesh: THREE.Mesh;
  chaoticPos: THREE.Vector3;
  chaoticRot: THREE.Euler;
  orderedPos: THREE.Vector3;
}

export function DeckThreeStage({ slideType, beat, slideIndex }: DeckThreeStageProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const targetRef = useRef({ slideType, beat, slideIndex });

  useEffect(() => {
    targetRef.current = { slideType, beat, slideIndex };
  }, [slideType, beat, slideIndex]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    const bgColor = new THREE.Color("#f7f7f4");
    scene.background = bgColor;
    scene.fog = new THREE.FogExp2("#0a0c10", 0.045);

    const camera = new THREE.PerspectiveCamera(42, 9 / 16, 0.1, 100);
    camera.position.set(0, 0, 7.6);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    container.appendChild(renderer.domElement);

    const resize = () => {
      const w = Math.max(container.clientWidth, 1);
      const h = Math.max(container.clientHeight, 1);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(container);

    // Lighting rig
    const ambient = new THREE.AmbientLight(0xffffff, 0.72);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xfff4e6, 2.2);
    keyLight.position.set(4, 7, 6);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x5288ff, 1.35);
    rimLight.position.set(-5, 3, -4);
    scene.add(rimLight);

    const vermilionSpot = new THREE.PointLight(0xe54834, 4.5, 22, 1.6);
    vermilionSpot.position.set(1.8, -1.2, 3.2);
    scene.add(vermilionSpot);

    const emeraldSpot = new THREE.PointLight(0x10b981, 0, 18, 1.6);
    emeraldSpot.position.set(-2.2, 2.0, 2.8);
    scene.add(emeraldSpot);

    // Subtle atmospheric particle field (floating cinema dust / light streaks)
    const dustCount = 260;
    const dustPositions = new Float32Array(dustCount * 3);
    for (let i = 0; i < dustCount; i++) {
      dustPositions[i * 3] = (Math.random() - 0.5) * 14;
      dustPositions[i * 3 + 1] = (Math.random() - 0.5) * 16;
      dustPositions[i * 3 + 2] = (Math.random() - 0.5) * 10 - 1;
    }
    const dustGeo = new THREE.BufferGeometry();
    dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPositions, 3));
    const dustMat = new THREE.PointsMaterial({
      color: 0xf4e8d8,
      size: 0.045,
      transparent: true,
      opacity: 0.45,
      depthWrite: false,
    });
    const dustPoints = new THREE.Points(dustGeo, dustMat);
    scene.add(dustPoints);

    // =========================================================================
    // 1. COLD-OPEN GROUP: Shattering white "boring slide" ceramic grid
    // =========================================================================
    const coldGroup = new THREE.Group();
    scene.add(coldGroup);

    const tiles: TileState[] = [];
    const cols = 4;
    const rows = 6;
    const tileW = 1.65;
    const tileH = 1.65;
    const tileGeo = new THREE.BoxGeometry(tileW * 0.992, tileH * 0.992, 0.14);
    const tileMat = new THREE.MeshStandardMaterial({
      color: 0xf8f7f3,
      roughness: 0.32,
      metalness: 0.05,
    });

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const mesh = new THREE.Mesh(tileGeo, tileMat);
        const x = (c - (cols - 1) / 2) * tileW;
        const y = ((rows - 1) / 2 - r) * tileH;
        const dist = Math.hypot(x, y);
        const angle = Math.atan2(y, x);
        const homePos = new THREE.Vector3(x, y, 0.4);
        const explodePos = new THREE.Vector3(
          x * 1.9 + Math.cos(angle) * (1.2 + Math.random() * 1.4),
          y * 1.7 + Math.sin(angle) * (1.0 + Math.random() * 1.4),
          -2.4 - Math.random() * 4.5,
        );
        const explodeRot = new THREE.Euler(
          (Math.random() - 0.5) * 2.2,
          (Math.random() - 0.5) * 2.4,
          (Math.random() - 0.5) * 1.2,
        );
        mesh.position.copy(homePos);
        coldGroup.add(mesh);
        tiles.push({ mesh, homePos, explodePos, explodeRot, delay: dist * 0.055 });
      }
    }

    // Glowing vermilion horizon beam revealed behind shattered tiles
    const beamGeo = new THREE.PlaneGeometry(10, 0.055);
    const beamMat = new THREE.MeshBasicMaterial({ color: 0xe54834, transparent: true, opacity: 0.0 });
    const coldBeam = new THREE.Mesh(beamGeo, beamMat);
    coldBeam.position.set(0, -0.78, -1.6);
    coldGroup.add(coldBeam);

    // =========================================================================
    // 2. STAT-MONOLITH GROUP: Heroic angled slab + rising vermilion bar
    // =========================================================================
    const monolithGroup = new THREE.Group();
    monolithGroup.visible = false;
    scene.add(monolithGroup);

    const slabGeo = new THREE.BoxGeometry(3.8, 8.2, 0.42);
    const slabMat = new THREE.MeshStandardMaterial({
      color: 0xe9e6df,
      roughness: 0.42,
      metalness: 0.08,
    });
    const slabMesh = new THREE.Mesh(slabGeo, slabMat);
    slabMesh.position.set(-0.35, -0.35, -1.2);
    slabMesh.rotation.set(0.14, 0.36, -0.09);
    monolithGroup.add(slabMesh);

    // Engraved horizontal milestone lines on monolith face
    const lineMat = new THREE.MeshBasicMaterial({ color: 0x9ca3af, transparent: true, opacity: 0.42 });
    for (let i = -3; i <= 3; i++) {
      const rule = new THREE.Mesh(new THREE.BoxGeometry(3.55, 0.018, 0.02), lineMat);
      rule.position.set(0, i * 1.05, 0.22);
      slabMesh.add(rule);
    }

    // Rising glossy vermilion pillar (homage to The Last Boring Slide's red bar!)
    const barGeo = new THREE.CylinderGeometry(0.068, 0.068, 1, 20);
    barGeo.translate(0, 0.5, 0);
    const barMat = new THREE.MeshStandardMaterial({
      color: 0xe54834,
      emissive: 0x8f1d10,
      emissiveIntensity: 0.85,
      roughness: 0.18,
      metalness: 0.25,
    });
    const monolithBar = new THREE.Mesh(barGeo, barMat);
    monolithBar.position.set(1.18, -3.6, 0.27);
    slabMesh.add(monolithBar);

    const capSphere = new THREE.Mesh(new THREE.SphereGeometry(0.092, 18, 18), barMat);
    capSphere.position.set(1.18, -3.6, 0.27);
    slabMesh.add(capSphere);

    // =========================================================================
    // 3. VS-SPLIT GROUP: Two opposing sculptural translucent prisms
    // =========================================================================
    const vsGroup = new THREE.Group();
    vsGroup.visible = false;
    scene.add(vsGroup);

    const prismAGeo = new THREE.BoxGeometry(2.8, 3.6, 0.18);
    const prismAMat = new THREE.MeshPhysicalMaterial({
      color: 0x1e293b,
      emissive: 0x0b3b2e,
      emissiveIntensity: 0.4,
      roughness: 0.2,
      metalness: 0.35,
      transparent: true,
      opacity: 0.72,
    });
    const prismA = new THREE.Mesh(prismAGeo, prismAMat);
    prismA.position.set(-1.35, 1.35, -2.1);
    vsGroup.add(prismA);

    const prismBMat = new THREE.MeshPhysicalMaterial({
      color: 0x26181a,
      emissive: 0x6b1810,
      emissiveIntensity: 0.45,
      roughness: 0.2,
      metalness: 0.35,
      transparent: true,
      opacity: 0.72,
    });
    const prismB = new THREE.Mesh(prismAGeo, prismBMat);
    prismB.position.set(1.35, -1.45, -2.1);
    vsGroup.add(prismB);

    const frameWireGeo = new THREE.EdgesGeometry(prismAGeo);
    prismA.add(new THREE.LineSegments(frameWireGeo, new THREE.LineBasicMaterial({ color: 0x34d399, transparent: true, opacity: 0.45 })));
    prismB.add(new THREE.LineSegments(frameWireGeo, new THREE.LineBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.45 })));

    // =========================================================================
    // 4. REDLINE-REWRITE GROUP: Chaotic cubes -> crimson laser -> ordered grid
    // =========================================================================
    const redlineGroup = new THREE.Group();
    redlineGroup.visible = false;
    scene.add(redlineGroup);

    const shards: ShardState[] = [];
    const shardGeo = new THREE.BoxGeometry(0.42, 0.42, 0.42);
    const shardMat = new THREE.MeshStandardMaterial({
      color: 0x2a2f3b,
      emissive: 0x141820,
      roughness: 0.28,
      metalness: 0.65,
    });
    for (let i = 0; i < 16; i++) {
      const mesh = new THREE.Mesh(shardGeo, shardMat);
      const col = i % 4;
      const row = Math.floor(i / 4);
      const orderedPos = new THREE.Vector3((col - 1.5) * 0.72, (1.5 - row) * 0.72, -2.3);
      const chaoticPos = new THREE.Vector3(
        (Math.random() - 0.5) * 4.4,
        (Math.random() - 0.5) * 5.2,
        -1.6 - Math.random() * 2.5,
      );
      const chaoticRot = new THREE.Euler(Math.random() * 3, Math.random() * 3, Math.random() * 3);
      mesh.position.copy(chaoticPos);
      redlineGroup.add(mesh);
      shards.push({ mesh, chaoticPos, chaoticRot, orderedPos });
    }

    const laserGeo = new THREE.BoxGeometry(7.2, 0.038, 0.038);
    const laserMat = new THREE.MeshBasicMaterial({ color: 0xff3b2f, transparent: true, opacity: 0.9 });
    const laserBar = new THREE.Mesh(laserGeo, laserMat);
    laserBar.rotation.z = -0.18;
    laserBar.position.set(0, 0.1, -0.9);
    redlineGroup.add(laserBar);

    // =========================================================================
    // 5. WORKFLOW-STEPS GROUP: Connected 3D octagonal nodes + conduit beam
    // =========================================================================
    const workflowGroup = new THREE.Group();
    workflowGroup.visible = false;
    scene.add(workflowGroup);

    const conduit = new THREE.Mesh(
      new THREE.CylinderGeometry(0.032, 0.032, 4.6, 12),
      new THREE.MeshStandardMaterial({ color: 0x3b4252, emissive: 0x3b1814, roughness: 0.3, metalness: 0.7 }),
    );
    conduit.position.set(-1.55, 0, -2.2);
    workflowGroup.add(conduit);

    const workflowNodes: THREE.Mesh[] = [];
    const nodeGeo = new THREE.OctahedronGeometry(0.36, 0);
    for (let i = 0; i < 3; i++) {
      const mat = new THREE.MeshStandardMaterial({
        color: 0x282d38,
        emissive: 0xe54834,
        emissiveIntensity: 0.15,
        roughness: 0.22,
        metalness: 0.75,
      });
      const node = new THREE.Mesh(nodeGeo, mat);
      node.position.set(-1.55, 1.9 - i * 1.9, -2.1);
      workflowGroup.add(node);
      workflowNodes.push(node);
    }

    // =========================================================================
    // 6. OUTRO / MEDIA-COMPARE GROUP: 3D studio floor grid + floating cards
    // =========================================================================
    const outroGroup = new THREE.Group();
    outroGroup.visible = false;
    scene.add(outroGroup);

    const studioGrid = new THREE.GridHelper(18, 22, 0xe54834, 0x242834);
    studioGrid.position.set(0, -3.1, -2.4);
    outroGroup.add(studioGrid);

    const fanCards: THREE.Mesh[] = [];
    const cardGeo = new THREE.BoxGeometry(2.1, 2.85, 0.06);
    for (let i = 0; i < 3; i++) {
      const cMat = new THREE.MeshPhysicalMaterial({
        color: i === 1 ? 0x1b1f29 : 0x14171f,
        emissive: i === 1 ? 0x3a120d : 0x0c1018,
        roughness: 0.22,
        metalness: 0.32,
        transparent: true,
        opacity: 0.82,
      });
      const card = new THREE.Mesh(cardGeo, cMat);
      card.position.set((i - 1) * 0.85, 0.4 - Math.abs(i - 1) * 0.25, -2.4 - Math.abs(i - 1) * 0.45);
      card.rotation.set(0.08, (i - 1) * -0.24, (i - 1) * -0.09);
      card.add(
        new THREE.LineSegments(
          new THREE.EdgesGeometry(cardGeo),
          new THREE.LineBasicMaterial({ color: i === 1 ? 0xf2b354 : 0x475569, transparent: true, opacity: 0.5 }),
        ),
      );
      outroGroup.add(card);
      fanCards.push(card);
    }

    // Smooth animation state
    let shatterProgress = 0;
    let barScale = 0.05;
    let orderProgress = 0;
    const camTargetPos = new THREE.Vector3(0, 0, 7.6);
    const camLookTarget = new THREE.Vector3(0, 0, 0);
    const currentLook = new THREE.Vector3(0, 0, 0);
    const desiredBg = new THREE.Color("#f7f7f4");

    const clock = new THREE.Clock();
    let rafId = 0;

    const animate = () => {
      rafId = window.requestAnimationFrame(animate);
      const dt = Math.min(clock.getDelta(), 0.05);
      const elapsed = clock.getElapsedTime();
      const { slideType: st, beat: b } = targetRef.current;

      // Toggle scene groups
      const isColdBoring = st === "cold-open" && b === 0;
      coldGroup.visible = st === "cold-open";
      monolithGroup.visible = st === "stat-monolith";
      vsGroup.visible = st === "vs-split";
      redlineGroup.visible = st === "redline-rewrite";
      workflowGroup.visible = st === "workflow-steps";
      outroGroup.visible = st === "outro-cta" || st === "media-compare";

      // Target background palette & camera choreography per scene
      if (isColdBoring) {
        desiredBg.set("#f7f7f4");
        camTargetPos.set(0, 0, 7.6);
        camLookTarget.set(0, 0, 0);
        ambient.intensity = THREE.MathUtils.lerp(ambient.intensity, 1.45, dt * 4);
        vermilionSpot.intensity = THREE.MathUtils.lerp(vermilionSpot.intensity, 0.2, dt * 4);
        emeraldSpot.intensity = THREE.MathUtils.lerp(emeraldSpot.intensity, 0, dt * 4);
        dustMat.opacity = THREE.MathUtils.lerp(dustMat.opacity, 0.0, dt * 5);
      } else if (st === "stat-monolith") {
        desiredBg.set("#11192a");
        camTargetPos.set(Math.sin(elapsed * 0.35) * 0.28 + 0.55, -0.55 + b * 0.22, 6.2 - b * 0.25);
        camLookTarget.set(-0.25, -0.1 + b * 0.3, -1.2);
        ambient.intensity = THREE.MathUtils.lerp(ambient.intensity, 0.85, dt * 4);
        vermilionSpot.intensity = THREE.MathUtils.lerp(vermilionSpot.intensity, 6.0, dt * 4);
        emeraldSpot.intensity = THREE.MathUtils.lerp(emeraldSpot.intensity, 0.4, dt * 4);
        dustMat.opacity = THREE.MathUtils.lerp(dustMat.opacity, 0.55, dt * 4);
      } else {
        desiredBg.set("#0a0c11");
        ambient.intensity = THREE.MathUtils.lerp(ambient.intensity, 0.65, dt * 4);
        vermilionSpot.intensity = THREE.MathUtils.lerp(vermilionSpot.intensity, st === "redline-rewrite" ? 6.5 : 4.2, dt * 4);
        emeraldSpot.intensity = THREE.MathUtils.lerp(
          emeraldSpot.intensity,
          st === "vs-split" || (st === "redline-rewrite" && b >= 2) ? 3.5 : 0.8,
          dt * 4,
        );
        dustMat.opacity = THREE.MathUtils.lerp(dustMat.opacity, 0.42, dt * 4);

        if (st === "cold-open") {
          camTargetPos.set(Math.sin(elapsed * 0.4) * 0.35, Math.cos(elapsed * 0.3) * 0.2, 6.3);
          camLookTarget.set(0, 0, -1.2);
        } else if (st === "vs-split") {
          camTargetPos.set(b >= 1 ? 0.55 : -0.55, Math.sin(elapsed * 0.4) * 0.2, 6.6);
          camLookTarget.set(0, 0, -2.0);
        } else if (st === "redline-rewrite") {
          camTargetPos.set(Math.sin(elapsed * 0.5) * 0.3, 0.1, b >= 1 ? 6.1 : 6.7);
          camLookTarget.set(0, 0, -2.0);
        } else if (st === "workflow-steps") {
          const stepY = 1.4 - Math.min(b, 2) * 1.4;
          camTargetPos.set(0.4, stepY * 0.35, 6.4);
          camLookTarget.set(-0.4, stepY * 0.25, -2.0);
        } else {
          camTargetPos.set(Math.sin(elapsed * 0.35) * 0.45, 0.25, 6.6);
          camLookTarget.set(0, -0.1, -2.2);
        }
      }

      bgColor.lerp(desiredBg, dt * 4.5);
      if (scene.fog instanceof THREE.FogExp2) {
        scene.fog.color.copy(bgColor);
      }

      camera.position.lerp(camTargetPos, dt * 3.2);
      currentLook.lerp(camLookTarget, dt * 3.6);
      camera.lookAt(currentLook);

      // Animate dust gently rising
      dustPoints.rotation.y = elapsed * 0.03;
      dustPoints.position.y = Math.sin(elapsed * 0.25) * 0.25;

      // 1. Cold-open shatter choreography
      const targetShatter = st === "cold-open" && b >= 1 ? 1 : 0;
      shatterProgress = THREE.MathUtils.lerp(shatterProgress, targetShatter, dt * 3.8);
      if (coldGroup.visible) {
        for (const t of tiles) {
          const p = THREE.MathUtils.clamp((shatterProgress - t.delay) / Math.max(0.25, 1 - t.delay), 0, 1);
          const ease = 1 - Math.pow(1 - p, 3);
          t.mesh.position.lerpVectors(t.homePos, t.explodePos, ease);
          t.mesh.rotation.set(
            t.explodeRot.x * ease + (ease > 0.2 ? Math.sin(elapsed + t.delay * 10) * 0.08 * ease : 0),
            t.explodeRot.y * ease,
            t.explodeRot.z * ease,
          );
        }
        beamMat.opacity = THREE.MathUtils.lerp(beamMat.opacity, targetShatter ? 0.45 : 0, dt * 4);
        coldBeam.scale.x = 0.2 + shatterProgress * 0.95;
      }

      // 2. Stat-monolith rising vermilion bar
      if (monolithGroup.visible) {
        const targetBar = 1.9 + Math.min(b, 2) * 2.45;
        barScale = THREE.MathUtils.lerp(barScale, targetBar, dt * 3.5);
        monolithBar.scale.y = barScale;
        capSphere.position.y = -3.6 + barScale;
        slabMesh.rotation.y = 0.34 + Math.sin(elapsed * 0.4) * 0.04;
      }

      // 3. VS-split opposing prisms
      if (vsGroup.visible) {
        prismA.rotation.y = 0.28 + Math.sin(elapsed * 0.6) * 0.08;
        prismA.rotation.x = -0.08 + Math.cos(elapsed * 0.5) * 0.04;
        prismB.rotation.y = -0.32 + Math.cos(elapsed * 0.6) * 0.08;
        prismB.rotation.x = 0.08 + Math.sin(elapsed * 0.5) * 0.04;
        const focusB = b >= 1 ? 1 : 0;
        prismAMat.emissiveIntensity = THREE.MathUtils.lerp(prismAMat.emissiveIntensity, focusB ? 0.18 : 0.65, dt * 4);
        prismBMat.emissiveIntensity = THREE.MathUtils.lerp(prismBMat.emissiveIntensity, focusB ? 0.72 : 0.22, dt * 4);
      }

      // 4. Redline-rewrite chaotic cubes -> crimson laser -> ordered grid
      if (redlineGroup.visible) {
        const isOrdered = b % 2 === 1 || b >= 2;
        orderProgress = THREE.MathUtils.lerp(orderProgress, isOrdered ? 1 : 0, dt * 3.5);
        for (let i = 0; i < shards.length; i++) {
          const s = shards[i];
          s.mesh.position.lerpVectors(s.chaoticPos, s.orderedPos, orderProgress);
          s.mesh.rotation.set(
            THREE.MathUtils.lerp(s.chaoticRot.x + elapsed * 0.4, 0, orderProgress),
            THREE.MathUtils.lerp(s.chaoticRot.y + elapsed * 0.35, Math.sin(elapsed * 0.8 + i) * 0.12, orderProgress),
            THREE.MathUtils.lerp(s.chaoticRot.z, 0, orderProgress),
          );
        }
        laserBar.scale.x = THREE.MathUtils.lerp(laserBar.scale.x, b >= 1 ? 1 : 0.001, dt * 7);
        laserMat.opacity = b >= 1 ? 0.75 + Math.sin(elapsed * 8) * 0.18 : 0;
      }

      // 5. Workflow-steps nodes
      if (workflowGroup.visible) {
        workflowNodes.forEach((node, idx) => {
          const active = idx <= b;
          node.rotation.y = elapsed * (active ? 1.1 : 0.35) + idx;
          node.rotation.x = Math.sin(elapsed * 0.7 + idx) * 0.25;
          const targetScale = idx === Math.min(b, 2) ? 1.28 : active ? 1.0 : 0.78;
          node.scale.setScalar(THREE.MathUtils.lerp(node.scale.x, targetScale, dt * 5));
          const mat = node.material as THREE.MeshStandardMaterial;
          mat.emissiveIntensity = THREE.MathUtils.lerp(mat.emissiveIntensity, active ? 1.15 : 0.12, dt * 5);
        });
      }

      // 6. Outro floating fan cards
      if (outroGroup.visible) {
        fanCards.forEach((card, idx) => {
          card.position.y = 0.4 - Math.abs(idx - 1) * 0.25 + Math.sin(elapsed * 1.2 + idx * 1.1) * 0.11;
          card.rotation.y = (idx - 1) * -0.24 + Math.sin(elapsed * 0.5 + idx) * 0.05;
        });
        studioGrid.position.z = -2.4 + ((elapsed * 0.35) % 0.8);
      }

      renderer.render(scene, camera);
    };

    animate();

    return () => {
      window.cancelAnimationFrame(rafId);
      observer.disconnect();
      renderer.dispose();
      dustGeo.dispose();
      dustMat.dispose();
      tileGeo.dispose();
      tileMat.dispose();
      beamGeo.dispose();
      beamMat.dispose();
      slabGeo.dispose();
      slabMat.dispose();
      lineMat.dispose();
      barGeo.dispose();
      barMat.dispose();
      prismAGeo.dispose();
      prismAMat.dispose();
      prismBMat.dispose();
      frameWireGeo.dispose();
      shardGeo.dispose();
      shardMat.dispose();
      laserGeo.dispose();
      laserMat.dispose();
      nodeGeo.dispose();
      cardGeo.dispose();
      if (renderer.domElement.parentElement === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return <div className="deck-three-canvas" ref={containerRef} aria-hidden="true" />;
}
