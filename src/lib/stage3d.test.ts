import { Vector2, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { constrainPitch, dragCamera, dragItem } from "../components/Stage3DScene";
import {
  addItem, cameraDraft, cameraPosition, defaultLayout, parseLayout, preset, projection, readout, resizeRoom,
  reverse, serializeLayout, updateItem, type Camera, type Item, type Layout,
} from "./stage3d";

function actors(layout: Layout) {
  return layout.items.filter((item) => item.kind === "actor");
}

function checkBlocking(layout: Layout, count: number) {
  const cast = actors(layout);
  expect(cast).toHaveLength(count);
  expect(new Set(cast.map((item) => item.id)).size).toBe(count);
  expect(new Set(cast.map((item) => item.color)).size).toBe(count);
  cast.forEach(({ x, z }, i) => {
    expect(Math.abs(x) + 0.32).toBeLessThanOrEqual(layout.room.width / 2 + 1e-8);
    expect(Math.abs(z) + 0.32).toBeLessThanOrEqual(layout.room.depth / 2 + 1e-8);
    for (const other of cast.slice(0, i)) {
      expect(Math.hypot(x - other.x, z - other.z)).toBeGreaterThanOrEqual(0.64 - 1e-8);
    }
  });
}

describe("stage blocking", () => {
  it("clamps both axes, preserves the previous layout and rejects dropping onto another actor", () => {
    const layout = defaultLayout();
    const original = structuredClone(layout);
    expect(layout.room).toEqual({ width: 6, depth: 4, height: 3 });
    const [a, b] = actors(layout);
    const moved = updateItem(layout, a.id, { x: -100, z: 100, yaw: 90 });
    const actor = actors(moved)[0];
    expect(actor.x).toBeCloseTo(-2.68);
    expect(actor.z).toBeCloseTo(1.68);
    expect(actor.yaw).toBe(90);
    expect(layout).toEqual(original);
    expect(updateItem(moved, a.id, { x: b.x, z: b.z })).toEqual(moved);
  });

  it("fits eight distinct actors after a manual move and keeps them apart on resize", () => {
    let layout = defaultLayout();
    layout = updateItem(layout, actors(layout)[0].id, { x: 0, z: 1 });
    expect(actors(layout)[0]).toMatchObject({ x: 0, z: 1 });
    for (let count = 3; count <= 8; count++) {
      layout = addItem(layout, "actor");
      checkBlocking(layout, count);
    }
    expect(addItem(layout, "actor")).toEqual(layout);
    const smaller = resizeRoom(layout, { width: 3, depth: 3, height: 2.5 });
    expect(smaller.room.width).toBe(3);
    checkBlocking(smaller, 8);
  });

  it("swaps a rectangular table's wall clearances on a quarter turn", () => {
    const layout = addItem(defaultLayout(), "table");
    const id = layout.items.at(-1)!.id;
    const corner = updateItem(layout, id, { x: 100, z: 100, yaw: 0 });
    const rotated = updateItem(corner, id, { x: 100, z: 100, yaw: 90 });
    const a = corner.items.at(-1)!;
    const b = rotated.items.at(-1)!;
    expect(3 - a.x).toBeGreaterThan(2 - a.z);
    expect(3 - b.x).toBeCloseTo(2 - a.z);
    expect(2 - b.z).toBeCloseTo(3 - a.x);
  });

  it("snaps an opening to the nearest wall and retains that wall when resized", () => {
    const layout = addItem(defaultLayout(), "door");
    const id = layout.items.at(-1)!.id;
    const moved = updateItem(layout, id, { x: 2.9, z: -1.8 });
    expect(moved.items.at(-1)).toMatchObject({ x: 3, z: -1.5, yaw: 270 });
    const wider = resizeRoom(moved, { ...layout.room, width: 8 });
    expect(wider.items.at(-1)).toMatchObject({ x: 4, z: -1.5, yaw: 270 });
  });

  it("gives new landmarks distinct positions and avoids occupied furniture", () => {
    let layout = addItem(addItem(defaultLayout(), "door"), "door");
    const doors = layout.items.filter(i => i.kind === "door");
    expect(new Set(doors.map(i => [i.x, i.z].join())).size).toBe(3);
    layout = addItem(addItem(layout, "table"), "actor");
    const actor = layout.items.at(-1)!;
    for (const table of layout.items.filter(i => i.kind === "table")) {
      expect(Math.hypot(table.x - actor.x, table.z - actor.z)).toBeGreaterThanOrEqual(1.08);
    }
  });
});

function stage(yaw: number): Layout {
  const layout = defaultLayout();
  const [a, b] = actors(layout);
  const pillar: Item = { ...a, id: "pillar", kind: "column", name: "中柱", x: 0, z: 0 };
  const items = yaw === 0
    ? [{ ...a, name: "甲", x: -1, z: 0 }, pillar, { ...b, name: "乙", x: 1, z: 0 }]
    : [{ ...a, name: "甲", x: 0, z: -1 }, pillar, { ...b, name: "乙", x: 0, z: 1 }];
  return { ...layout, items, camera: { target: { x: 0, y: 1, z: 0 }, yaw, pitch: 0, distance: 3, focal: 35 } };
}

describe("camera and screen direction", () => {
  it("drags below eye level and describes an upward angle without a negative sign", () => {
    const layout = stage(0);
    const camera = dragCamera(layout.camera, new Vector2(0, .2), false);
    expect(camera.pitch).toBe(-15);
    expect(cameraPosition(camera).y).toBeLessThan(camera.target.y);
    const draft = cameraDraft({ ...layout, camera });
    expect(draft).toContain("仰角 15.0°");
    expect(draft).not.toContain("俯角 -");
    expect(cameraDraft(layout)).toContain("平视");
    expect(cameraDraft({ ...layout, camera: preset(layout.room, "top", 24) })).toContain("正交俯视");
  });

  it("limits low shots by lens height during orbit, pan and zoom, and never exceeds 80° upward", () => {
    const { camera } = stage(0);
    const tilt = new Vector2(0, 2);
    const low = dragCamera(camera, tilt, false);
    const lowerTarget = dragCamera(low, tilt, true);
    const farther = constrainPitch({ ...low, distance: 6 });
    for (const view of [low, lowerTarget, farther]) {
      expect(view.pitch).toBeLessThan(0);
      expect(cameraPosition(view).y).toBeGreaterThanOrEqual(.12);
      expect(cameraPosition(view).y).toBeCloseTo(.12, 8);
    }
    expect(dragCamera({ ...camera, distance: .5 }, tilt, false).pitch).toBe(-80);
  });

  it("keeps actor notes separate from the empty background in a reversed draft", () => {
    const layout = stage(0);
    const draft = cameraDraft({ ...layout, camera: reverse(layout.camera) });
    expect(draft).toContain("机位在房间北");
    expect(draft).toContain("镜头朝南");
    expect(draft).toContain("画左 —，正中 中柱，画右 —");
    expect(draft).toContain("画左 乙，正中 —，画右 甲");
  });

  it("projects a screen drag back to the floor for eye, high and plan views", () => {
    const { room, items } = defaultLayout();
    for (const view of ["eye", "high", "top"] as const) {
      const camera = preset(room, view, 24);
      const lens = projection(camera);
      const from = new Vector3(items[0].x, 0, items[0].z).project(lens);
      const to = new Vector3(.5, 0, -.8).project(lens);
      const moved = dragItem(camera, items[0], new Vector2(to.x - from.x, to.y - from.y));
      expect(moved?.x).toBeCloseTo(.5);
      expect(moved?.z).toBeCloseTo(-.8);
      const pan = dragCamera(camera, new Vector2(.1, 0), true);
      expect(pan.yaw).toBe(camera.yaw);
      expect(pan.target.x).toBeLessThan(camera.target.x);
    }
    const close = { ...preset(room, "top", 24), distance: .25 };
    expect(cameraPosition(close).y).toBeGreaterThan(room.height);
  });
  it.each([
    [0, "南", "北"],
    [90, "西", "东"],
  ] as const)("reads the screen thirds from yaw %i and reverses left/right without moving landmarks", (yaw, from, to) => {
    const layout = stage(yaw);
    expect(readout(layout)).toMatchObject({
      station: from, direction: to, left: ["甲"], center: ["中柱"], right: ["乙"], outside: [],
    });
    expect(readout({ ...layout, camera: reverse(layout.camera) })).toMatchObject({
      station: to, direction: from, left: ["乙"], center: ["中柱"], right: ["甲"], outside: [],
    });
  });

  it("orbits around the panned target, preserving lens, altitude and pitch", () => {
    const camera: Camera = { target: { x: 1, y: 1.2, z: -0.75 }, yaw: 45, pitch: 30, focal: 50, distance: 4 };
    const flipped = reverse(camera);
    const before = cameraPosition(camera);
    const after = cameraPosition(flipped);
    expect(before.y).toBeCloseTo(3.2);
    expect(after.y).toBeCloseTo(before.y);
    expect(before.x + after.x).toBeCloseTo(2);
    expect(before.z + after.z).toBeCloseTo(-1.5);
    expect(flipped).toMatchObject({ focal: 50, pitch: 30, yaw: 225, target: camera.target });
    expect(reverse(flipped)).toEqual(camera);
  });

  it("distinguishes the camera corner from its heading and accounts for perspective", () => {
    const layout = stage(0);
    const [a, b] = actors(layout);
    const camera = { ...layout.camera, target: { x: 1, y: 1, z: -0.6 }, distance: 2.2 };
    const items = [{ ...a, x: 1.45, z: 0.1 }, { ...b, x: 1.45, z: -1.4 }];
    expect(readout({ ...layout, camera, items })).toMatchObject({
      station: "东南", direction: "北", left: [], center: ["乙"], right: ["甲"],
    });
  });

  it("excludes off-frame and behind-camera objects, keeping the portrait guides opt-in only", () => {
    const layout = stage(0);
    const tight = { ...layout, camera: { ...layout.camera, focal: 85 as const } };
    expect(readout(tight)).toMatchObject({ left: [], center: ["中柱"], right: [] });
    expect(readout(tight).outside.sort()).toEqual(["乙", "甲"]);
    expect(readout({ ...layout, safe: true })).toEqual(readout({ ...layout, safe: false }));
    const behind = { ...layout.items[0], x: 0, z: 1.5 };
    expect(readout({ ...layout, items: [behind], camera: { ...layout.camera, distance: 1 } }).outside).toEqual(["甲"]);
  });

  it("restores eye level and preserves a stable screen axis directly overhead", () => {
    const layout = defaultLayout();
    const eye = preset(layout.room, "eye", 24);
    expect(cameraPosition(eye).y).toBeCloseTo(1.5);
    expect(eye.pitch).toBe(0);
    const high = preset(layout.room, "high", 24);
    expect(cameraPosition(high).y).toBeGreaterThan(1.5);
    expect(readout({ ...layout, camera: reverse(high) }).outside).toContain("大窗");
    const camera = preset(layout.room, "top", 24);
    expect(camera.pitch).toBe(90);
    expect(readout({ ...layout, camera })).toMatchObject({
      station: "中央", direction: "垂直向下", left: ["入口"], right: ["大窗"],
    });
    expect(readout({ ...layout, camera: reverse(camera) })).toMatchObject({ left: ["大窗"], right: ["入口"] });
  });

  it("fits all eight corners of a deep room into the wide and telephoto overview presets", () => {
    const room = { width: 4, depth: 20, height: 6 };
    for (const view of ["top", "high"] as const) for (const focal of [24, 85] as const) {
      const lens = projection(preset(room, view, focal));
      for (const x of [-2, 2]) for (const y of [0, 6]) for (const z of [-10, 10]) {
        const point = new Vector3(x, y, z).project(lens);
        expect(Math.max(Math.abs(point.x), Math.abs(point.y), Math.abs(point.z))).toBeLessThan(1);
      }
    }
  });
});

describe("portable stage layouts", () => {
  it("round-trips custom labels, prop positions, framing and camera settings", () => {
    let layout = addItem(defaultLayout(), "window");
    layout = updateItem(layout, actors(layout)[0].id, { name: "演员 · 甲", yaw: 35 });
    layout = { ...layout, safe: true, camera: reverse(preset(layout.room, "high", 85)) };
    const restored = parseLayout(serializeLayout(layout));
    expect(restored).toEqual(layout);
    expect(readout(restored)).toEqual(readout(layout));
  });

  it("rejects bad versions, impossible rooms, unsupported lenses, duplicate ids and missing actors", () => {
    const layout = defaultLayout();
    expect(() => parseLayout("{")).toThrow();
    for (const patch of [
      { version: 2 },
      { room: { ...layout.room, width: -1 } },
      { camera: { ...layout.camera, focal: 90 } },
      { camera: { ...layout.camera, distance: null } },
      { items: layout.items.map((item) => ({ ...item, id: "same" })) },
      { items: [{ ...actors(layout)[0], x: 200 }] },
      { items: actors(layout).map((item) => ({ ...item, x: 0, z: 0 })) },
      { items: layout.items.filter((item) => item.kind !== "actor") },
    ]) {
      expect(() => parseLayout(JSON.stringify({ ...layout, ...patch }))).toThrow();
    }
  });
});
