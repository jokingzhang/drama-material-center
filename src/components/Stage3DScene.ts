import * as T from "three";
import {
  bearing, clamp, cutAway, itemHeight, onWall, projection, rad, span,
  type Camera, type Item, type Layout, type Room,
} from "../lib/stage3d";

function box(group: T.Group, color: string, x: number, y: number, z: number, w: number, h: number, d: number) {
  const mesh = new T.Mesh(new T.BoxGeometry(w, h, d), new T.MeshStandardMaterial({ color }));
  mesh.position.set(x, y, z);
  mesh.castShadow = mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
}

function mannequin(group: T.Group, color: string) {
  const part = (geometry: T.BufferGeometry, x: number, y: number, z: number, tint = color) => {
    const mesh = new T.Mesh(geometry, new T.MeshStandardMaterial({ color: tint, roughness: .7 }));
    mesh.castShadow = true;
    mesh.position.set(x, y, z);
    group.add(mesh);
    return mesh;
  };
  part(new T.CapsuleGeometry(.17, .29), 0, 1.13, 0).scale.set(1.06, 1, .76);
  part(new T.SphereGeometry(.14), 0, 1.56, 0);
  for (const side of [-1, 1]) {
    part(new T.CapsuleGeometry(.083, .65), side * .098, .49, 0);
    part(new T.CapsuleGeometry(.067, .45), side * .221, 1.05, 0).rotation.x = .1;
    part(new T.SphereGeometry(.08), side * .098, .06, -.05, "#273449").scale.set(1, .75, 1.62);
    part(new T.SphereGeometry(.021), side * .05, 1.57, -.127, "#ffffff");
  }
  part(new T.ConeGeometry(.05, .13, 12), 0, 1.54, -.17, "#253249").rotation.x = -Math.PI / 2;
  // A contrasting chevron also makes the bearing readable directly overhead.
  part(new T.ConeGeometry(.085, .14, 3), 0, .018, -.24, color).rotation.x = -Math.PI / 2;
}

function buildItem(item: Item, room: Room) {
  const g = new T.Group();
  if (item.kind === "actor") mannequin(g, item.color);
  if (item.kind === "column") box(g, "#c6ced8", 0, room.height / 2, 0, .44, room.height, .44);
  if (item.kind === "table") {
    const height = itemHeight(item, room);
    box(g, "#e3e7eb", 0, height - .045, 0, 1.3, .09, .76);
    for (const x of [-.54, .54]) for (const z of [-.28, .28]) box(g, "#b4bfcb", x, .35, z, .08, .7, .08);
  }
  if (onWall(item)) {
    const door = item.kind === "door", w = span(item), h = door ? 2.12 : 1.22, y = (door ? 0 : .96) + h / 2;
    box(g, "#8f9dab", 0, y, -.045, w, h, .09);
    box(g, door ? "#c0cbd6" : "#e4f6fc", 0, y, -.096, w - .12, h - .12, .022);
    if (door) box(g, "#59697b", .32, .99, -.14, .16, .035, .07);
    else {
      box(g, "#96a9b8", 0, y, -.126, .04, h, .04);
      box(g, "#b1bfcb", 0, .96, -.12, w, .05, .23);
    }
  }
  g.userData.id = item.id;
  return g;
}

function shell(room: Room) {
  const { width: w, depth: d, height: h } = room;
  const g = new T.Group();
  const surface = (x: number, y: number, z: number, width: number, height: number, angle: number, color: string) => {
    const mesh = new T.Mesh(new T.PlaneGeometry(width, height), new T.MeshStandardMaterial({ color }));
    mesh.position.set(x, y, z);
    mesh.rotation.y = angle;
    mesh.receiveShadow = true;
    g.add(mesh);
    return mesh;
  };
  // Inward-facing planes automatically open the near walls when the camera travels outside.
  surface(0, 0, 0, w, d, 0, "#dce1e8").rotation.x = -Math.PI / 2;
  surface(0, h / 2, -d / 2, w, h, 0, "#f6f7fa");
  surface(0, h / 2, d / 2, w, h, Math.PI, "#edf0f6");
  surface(-w / 2, h / 2, 0, d, h, Math.PI / 2, "#e5e9f0");
  surface(w / 2, h / 2, 0, d, h, -Math.PI / 2, "#e5e9f0");
  const points: T.Vector3[] = [];
  for (let x = -Math.floor(w); x <= w; x++) points.push(new T.Vector3(x / 2, .005, -d / 2), new T.Vector3(x / 2, .005, d / 2));
  for (let z = -Math.floor(d); z <= d; z++) points.push(new T.Vector3(-w / 2, .005, z / 2), new T.Vector3(w / 2, .005, z / 2));
  const grid = new T.LineSegments(new T.BufferGeometry().setFromPoints(points),
    new T.LineBasicMaterial({ color: "#607692", opacity: .3, transparent: true }));
  g.add(grid);
  return { group: g, grid };
}

function dispose(node: T.Object3D) {
  node.traverse(child => {
    if (child instanceof T.Mesh || child instanceof T.LineSegments) {
      child.geometry.dispose();
      child.material.dispose();
    }
  });
  node.removeFromParent();
}

export function makeStage(canvas: HTMLCanvasElement) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene();
  scene.background = new T.Color("#c6cfda");
  const key = new T.DirectionalLight(0xfff6ea, 2.1);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.normalBias = .012;
  scene.add(key, new T.HemisphereLight(0xf8fbff, 0xd5dcf2, 1.85));
  const selection = new T.Mesh(new T.RingGeometry(.355, .393, 48), new T.MeshBasicMaterial({ color: "#1261d5" }));
  selection.rotation.x = -Math.PI / 2;
  scene.add(selection);
  let previousRoom: Room | undefined;
  let room: ReturnType<typeof shell>;
  const objects = new Map<string, T.Group>();

  function render(layout: Layout, selected: string, clean = false, empty = false) {
    const lens = projection(layout.camera);
    if (previousRoom !== layout.room) {
      if (room) dispose(room.group);
      room = shell(layout.room);
      previousRoom = layout.room;
      scene.add(room.group);
      const size = Math.max(layout.room.width, layout.room.depth, layout.room.height);
      key.position.set(-size * .65, size * 1.6, size);
      Object.assign(key.shadow.camera, { left: -size, right: size, top: size, bottom: -size });
      key.shadow.camera.updateProjectionMatrix();
      objects.forEach(dispose);
      objects.clear();
    }
    room.grid.visible = !clean;
    selection.visible = false;
    for (const [id, group] of objects) {
      if (!layout.items.some(i => i.id === id)) { dispose(group); objects.delete(id); }
    }
    for (const item of layout.items) {
      let group = objects.get(item.id);
      if (!group) {
        group = buildItem(item, layout.room);
        scene.add(group);
        objects.set(item.id, group);
      }
      group.position.set(item.x, 0, item.z);
      group.rotation.y = -item.yaw * rad;
      group.visible = (layout.camera.pitch === 90 || !cutAway(item, lens.position)) && !(empty && item.kind === "actor");
      if (!clean && item.id === selected && group.visible) {
        selection.visible = true;
        selection.position.set(item.x, .012, item.z);
        selection.scale.setScalar(item.kind === "table" ? 1.95 : 1);
      }
    }
    const w = clean ? 1920 : Math.max(1, Math.round(canvas.clientWidth * Math.min(devicePixelRatio, 2)));
    const h = Math.round(w * 9 / 16);
    if (canvas.width !== w || canvas.height !== h) renderer.setSize(w, h, false);
    renderer.render(scene, lens);
  }

  return {
    render,
    pick(camera: Camera, ndc: T.Vector2) {
      const ray = new T.Raycaster();
      ray.setFromCamera(ndc, projection(camera));
      const hit = ray.intersectObjects([...objects.values()].filter(g => g.visible), true)[0];
      return hit?.object.parent?.userData.id as string | undefined;
    },
    async png(layout: Layout, selected: string, empty: boolean) {
      try {
        render(layout, "", true, empty);
        // Keep the clean canvas at export size until the encoder calls back.
        return await new Promise<Blob>((resolve, reject) =>
          canvas.toBlob(b => b ? resolve(b) : reject(new Error("无法编码 PNG")), "image/png"));
      } finally {
        render(layout, selected);
      }
    },
    dispose() {
      dispose(scene);
      key.shadow.dispose();
      renderer.dispose();
    },
  };
}

// Capture the original foot point, not the head or shoulder under the pointer.
export function dragItem(camera: Camera, item: Item, delta: T.Vector2) {
  const lens = projection(camera);
  const foot = new T.Vector3(item.x, 0, item.z).project(lens);
  const ray = new T.Raycaster();
  ray.setFromCamera(new T.Vector2(foot.x, foot.y).add(delta), lens);
  const hit = ray.ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), 0), new T.Vector3());
  return hit && { x: hit.x, z: hit.z };
}

export function constrainPitch(camera: Camera): Camera {
  // Lens height = target.y + distance * sin(pitch). Leave a rounding margin at the floor.
  const floorPitch = Math.asin(clamp((.12 - camera.target.y) / camera.distance, -1, 1)) / rad;
  return { ...camera, pitch: clamp(camera.pitch, Math.max(-80, floorPitch + 1e-10), 90) };
}

export function dragCamera(camera: Camera, delta: T.Vector2, pan: boolean): Camera {
  if (!pan) {
    return constrainPitch({ ...camera, yaw: bearing(camera.yaw + delta.x * 110), pitch: camera.pitch - delta.y * 75 });
  }
  const scale = camera.distance * 18 / camera.focal;
  const v = new T.Vector3(-delta.x * scale, -delta.y * scale * 9 / 16, 0).applyQuaternion(projection(camera).quaternion);
  const t = camera.target;
  const target = { x: clamp(t.x + v.x, -100, 100), y: clamp(t.y + v.y, .15, 100), z: clamp(t.z + v.z, -100, 100) };
  return constrainPitch({ ...camera, target });
}
