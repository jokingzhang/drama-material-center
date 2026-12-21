import { Frustum, Matrix4, OrthographicCamera, PerspectiveCamera, Vector3 } from "three";

// Metres, Y up. Both doll and lens bearings use 0° north (-Z), 90° east (+X).
export type Point = { x: number; z: number };
export type Room = { width: number; depth: number; height: number };
export const kinds = { actor: "角色", door: "门", window: "窗", table: "桌", column: "柱" };
export type Item = Point & { id: string; kind: keyof typeof kinds; name: string; yaw: number; color: string };
export const lenses = [24, 35, 50, 85] as const;
export type Camera = {
  target: Point & { y: number }; yaw: number; pitch: number; distance: number; focal: typeof lenses[number];
};
export type Layout = { version: 1; room: Room; items: Item[]; camera: Camera; safe: boolean };
export const colors = ["#1261d5", "#e44a21", "#03866d", "#873dd4", "#cf2474", "#df9504", "#155568", "#582b24"];
export const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(n, max));
export const bearing = (degrees: number) => ((degrees % 360) + 360) % 360;
export const rad = Math.PI / 180;
export const aspect = 16 / 9;
const radius = 0.32;
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.z - b.z);
export const onWall = (item: Item) => item.kind === "door" || item.kind === "window";
export const span = (item: Item) => item.kind === "window" ? 1.5 : 1;
export const itemHeight = (item: Item, room: Room) =>
  ({ actor: 1.7, table: .78, column: room.height, door: 2.12, window: 2.18 })[item.kind];

function fit(item: Item, room: Room): Item {
  const w = room.width / 2, d = room.depth / 2;
  const { x, z, kind } = item;
  if (onWall(item)) {
    const r = span(item) / 2;
    return w - Math.abs(x) < d - Math.abs(z)
      ? { ...item, x: x < 0 ? -w : w, z: clamp(z, r - d, d - r), yaw: x < 0 ? 90 : 270 }
      : { ...item, z: z < 0 ? -d : d, x: clamp(x, r - w, w - r), yaw: z < 0 ? 180 : 0 };
  }
  const yaw = bearing(item.yaw);
  const c = Math.abs(Math.cos(yaw * rad)), s = Math.abs(Math.sin(yaw * rad));
  const edge = (a: number, b: number) =>
    kind === "actor" ? radius : kind === "table" ? .65 * a + .38 * b : .22 * (a + b);
  const dx = w - edge(c, s), dz = d - edge(s, c);
  return { ...item, yaw, x: clamp(x, -dx, dx), z: clamp(z, -dz, dz) };
}

function occupied(item: Item, items: Item[]) {
  return items.some(other => item.id !== other.id && other.kind === "actor" && distance(item, other) < 2 * radius);
}

// Prefer unobstructed positions on insertion. A director can still drag a prop
// close to a character, e.g. to stage someone leaning against a desk.
function freeSpace(item: Item, others: Item[]) {
  const clearance = (i: Item) => i.kind === "table" ? .76 : radius;
  return !others.some(i => {
    if (onWall(item)) return item.yaw === i.yaw && onWall(i) && distance(item, i) < (span(item) + span(i)) / 2;
    return !onWall(i) && distance(item, i) < clearance(item) + clearance(i);
  });
}

function place(item: Item, room: Room, others: Item[], adding = false): Item | undefined {
  const preferred = fit(item, room);
  if (adding && freeSpace(preferred, others)) return preferred;
  if (!adding && (item.kind !== "actor" || !occupied(preferred, others))) return preferred;
  let best: Item | undefined;
  for (let x = -room.width / 2; x <= room.width / 2; x += .4) {
    for (let z = -room.depth / 2; z <= room.depth / 2; z += .4) {
      const p = fit({ ...item, x, z }, room);
      if (best && distance(preferred, p) >= distance(preferred, best)) continue;
      if (adding ? freeSpace(p, others) : !occupied(p, others)) best = p;
    }
  }
  return best ?? (adding ? place(item, room, others) : undefined);
}

export function updateItem(layout: Layout, id: string, patch: Partial<Pick<Item, "x" | "z" | "yaw" | "name">>): Layout {
  const items = layout.items.map(item => {
    if (item.id !== id) return item;
    const next = fit({ ...item, ...patch }, layout.room);
    return next.kind === "actor" && occupied(next, layout.items) ? item : next;
  });
  return { ...layout, items };
}

export function addItem(layout: Layout, kind: Item["kind"]): Layout {
  const { items, room } = layout;
  if (items.length >= 64) return layout;
  const color = kind === "actor" ? colors.find(c => !items.some(i => i.kind === "actor" && i.color === c)) : "#bdc6d0";
  if (!color) return layout;
  let n = 1;
  while (items.some(i => i.id === kind + n || i.name === kinds[kind] + n)) n++;
  const item = { kind, id: kind + n, name: kinds[kind] + n, color, yaw: 0, x: 0, z: 0 };
  const spot = onWall(item) ? { x: 0, z: -room.depth / 2 } : { x: 0, z: room.depth / 4 };
  const next = place({ ...item, ...spot }, room, items, true);
  return next ? { ...layout, items: [...items, next] } : layout;
}

export function resizeRoom(layout: Layout, room: Room): Layout {
  const items: Item[] = [];
  for (const i of layout.items) {
    const p = onWall(i) ? { ...i, x: i.x * room.width / layout.room.width, z: i.z * room.depth / layout.room.depth } : i;
    const next = place(p, room, items);
    if (!next) return layout;
    items.push(next);
  }
  return { ...layout, items, room };
}

export function preset(room: Room, view: "eye" | "high" | "top", focal: Camera["focal"]): Camera {
  const { width, height, depth } = room;
  const target = { x: 0, y: view === "eye" ? 1.5 : height * .4, z: 0 };
  if (view === "eye") return { target, yaw: 0, pitch: 0, distance: depth / 2 - .28, focal };
  const top = view === "top";
  const yaw = top ? 0 : 32, pitch = top ? 90 : 33;
  // Fit all eight corners, including the near upper edge, at the selected focal length.
  const lens = focal / 18, c = Math.cos(yaw * rad), s = Math.sin(yaw * rad);
  let distance = 0;
  for (const x of [-width / 2, width / 2]) for (const z of [-depth / 2, depth / 2]) {
    for (const y of [-target.y, height - target.y]) {
      const along = s * x - c * z;
      const depthOffset = top ? 0 : along * Math.cos(pitch * rad) - y * Math.sin(pitch * rad);
      const up = y * Math.cos(pitch * rad) + along * Math.sin(pitch * rad);
      distance = Math.max(distance, Math.max(Math.abs(c * x + s * z), aspect * Math.abs(up)) * lens * 1.12 - depthOffset);
    }
  }
  return { target, yaw, pitch, distance, focal };
}

export function defaultLayout(): Layout {
  const room = { width: 6, depth: 4, height: 3 };
  return {
    version: 1, room, camera: preset(room, "high", 24), safe: false,
    items: [
      { id: "actor1", kind: "actor", name: "角色 A", x: -1.12, z: 0, yaw: 90, color: colors[0] },
      { id: "actor2", kind: "actor", name: "角色 B", x: 1.12, z: 0, yaw: 270, color: colors[1] },
      { id: "table1", kind: "table", name: "长桌", x: 0, z: 0, yaw: 0, color: "#bdc6d0" },
      { id: "door1", kind: "door", name: "入口", x: -1.85, z: -2, yaw: 180, color: "#bdc6d0" },
      { id: "window1", kind: "window", name: "大窗", x: 1.45, z: -2, yaw: 180, color: "#bdc6d0" },
    ],
  };
}

export function reverse(camera: Camera): Camera {
  return { ...camera, yaw: bearing(camera.yaw + 180) };
}

export function cameraPosition({ target, yaw, pitch, distance }: Camera) {
  // In plan view distance controls orthographic scale. The lens remains
  // above even the tallest allowed room when zooming in on a face.
  if (pitch === 90) return { ...target, y: Math.max(11, target.y + distance) };
  const ground = distance * Math.cos(pitch * rad);
  return { x: target.x - Math.sin(yaw * rad) * ground, y: target.y + Math.sin(pitch * rad) * distance,
    z: target.z + Math.cos(yaw * rad) * ground };
}

// A single lens model drives the renderer, picking, export and text readout.
export function projection(camera: Camera) {
  const { yaw, pitch, target, distance, focal } = camera;
  const half = distance * 18 / focal;
  const lens = pitch === 90
    ? new OrthographicCamera(-half, half, half / aspect, -half / aspect, .01, 2000)
    : new PerspectiveCamera(2 * Math.atan(18 / (aspect * focal)) / rad, aspect, .01, 2000);
  const p = cameraPosition(camera);
  lens.position.set(p.x, p.y, p.z);
  if (pitch === 90) lens.up.set(Math.sin(yaw * rad), 0, -Math.cos(yaw * rad));
  lens.lookAt(target.x, target.y, target.z);
  lens.updateMatrixWorld();
  return lens;
}

export function cutAway(item: Item, p: Point) {
  return onWall(item) && (p.x - item.x) * Math.sin(item.yaw * rad) - (p.z - item.z) * Math.cos(item.yaw * rad) < -1e-6;
}

export const compass = (yaw: number) => ["北", "东北", "东", "东南", "南", "西南", "西", "西北"][Math.round(bearing(yaw) / 45) % 8];
export const zones = ["left", "center", "right"] as const;

export function readout({ items, room, camera }: Layout) {
  const lens = projection(camera), p = lens.position;
  const frustum = new Frustum().setFromProjectionMatrix(new Matrix4().multiplyMatrices(lens.projectionMatrix, lens.matrixWorldInverse));
  const station = Math.hypot(p.x, p.z) < .01 ? "中央" : compass(Math.atan2(p.x, -p.z) / rad);
  const direction = camera.pitch === 90 ? "垂直向下" : compass(camera.yaw);
  const result = { station, direction, left: [] as string[], center: [] as string[], right: [] as string[], outside: [] as string[] };
  // Clip the centreline before projection. A tight shot may show just a
  // face, or the camera may be below the top of a foreground column.
  const projected = items.map(i => {
    const top = new Vector3(i.x, itemHeight(i, room), i.z);
    const bottom = new Vector3(i.x, i.kind === "window" ? .96 : 0, i.z);
    const outside = { name: i.name, x: Infinity };
    if (camera.pitch !== 90 && cutAway(i, p)) return outside;
    for (const plane of frustum.planes) {
      const a = plane.distanceToPoint(top), b = plane.distanceToPoint(bottom);
      if (a < 0 && b < 0) return outside;
      if (a < 0) top.lerp(bottom, a / (a - b));
      if (b < 0) bottom.lerp(top, b / (b - a));
    }
    return { name: i.name, x: (top.project(lens).x + bottom.project(lens).x) / 2 };
  });
  for (const i of projected.sort((a, b) => a.x - b.x)) {
    result[!Number.isFinite(i.x) ? "outside" : i.x < -1 / 3 ? "left" : i.x > 1 / 3 ? "right" : "center"].push(i.name);
  }
  return result;
}

export const serializeLayout = (layout: Layout) => JSON.stringify(layout, null, 2);

export function parseLayout(text: string): Layout {
  const data = JSON.parse(text);
  const { room, camera, items } = data ?? {};
  const within = (n: number, min: number, max: number) => Number.isFinite(n) && n >= min && n <= max;
  if (data?.version !== 1 || typeof data.safe !== "boolean" || !within(room?.width, 3, 30)
    || !within(room.depth, 3, 30) || !within(room.height, 2.3, 10)
    || !within(camera?.yaw, 0, 360) || !within(camera.pitch, -80, 90) || !lenses.includes(camera.focal)
    || !within(camera.distance, .2, 600) || !["x", "y", "z"].every(k => within(camera.target?.[k], -100, 100))
    || !Array.isArray(items) || items.length > 64) throw new Error("布局版本、房间或机位参数有误");
  const actors = items.filter(i => i?.kind === "actor");
  if (!actors.length || actors.length > 8 || new Set(actors.map(i => i.color)).size !== actors.length
    || new Set(items.map(i => i?.id)).size !== items.length) throw new Error("请检查角色数量、身份色和对象编号");
  for (const item of items) {
    if (typeof item?.id !== "string" || !item.id || typeof item.name !== "string" || !item.name.trim() || item.name.length > 32
      || !Object.hasOwn(kinds, item.kind) || typeof item.kind !== "string" || typeof item.color !== "string"
      || !/^#[0-9a-f]{6}$/i.test(item.color) || !within(item.yaw, 0, 360) || !Number.isFinite(item.x) || !Number.isFinite(item.z)
      || distance(item, fit(item, room)) > 1e-6 || fit(item, room).yaw !== item.yaw
      || (item.kind === "actor" && (!colors.includes(item.color) || occupied(item, actors)))) {
      throw new Error("对象无效、越墙或角色重叠");
    }
  }
  return data;
}

export function pitchLabel(pitch: number) {
  if (pitch === 0) return "平视";
  return `${pitch < 0 ? "仰角" : "俯角"} ${Math.abs(pitch).toFixed(1)}°`;
}

export function cameraDraft(layout: Layout) {
  const { room, camera } = layout;
  const p = cameraPosition(camera);
  const scenery = readout({ ...layout, items: layout.items.filter(i => i.kind !== "actor") });
  const { station, direction } = scenery;
  const cast = readout({ ...layout, items: layout.items.filter(i => i.kind === "actor") });
  const sides = (r: typeof cast) => `画左 ${r.left.join("、") || "—"}，正中 ${r.center.join("、") || "—"}，画右 ${r.right.join("、") || "—"}`;
  const at = (v: Point) => `东西轴 ${v.x.toFixed(2)} m，南北轴 ${v.z.toFixed(2)} m`;
  const angle = camera.pitch === 90 ? `正交俯视，画面上方朝${compass(camera.yaw)}`
    : camera.pitch === 0 ? "平视，垂直线保持笔直" : pitchLabel(camera.pitch);
  const side = station === "中央" ? station : station + "侧";
  const cut = Math.abs(p.x) > room.width / 2 || Math.abs(p.z) > room.depth / 2;
  return [
    `机位在房间${side}${cut ? "（墙外剖视）" : ""}，以地面中心为原点，东、南为正，${at(p)}，高 ${p.y.toFixed(2)} m，等效 ${camera.focal} mm。`,
    `镜头朝${direction}，${angle}，方位角从正北顺时针 ${camera.yaw.toFixed(1)}°，对准${at(camera.target)}，高 ${camera.target.y.toFixed(2)} m。`,
    `固定地标按 16:9 构图，${sides(scenery)}。房间长宽高 ${room.width} × ${room.depth} × ${room.height} m，保持家具尺度、材质、光向和色温一致。`,
    "场景图为纯净空景，无人物、文字、标志、水印或拼板。",
    `内部站位核对（不入空景）　${sides(cast)}。`,
  ].join("\n");
}
