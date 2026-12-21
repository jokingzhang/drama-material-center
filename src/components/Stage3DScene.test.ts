import { Scene, Vector2, Vector3 } from "three";
import { expect, it, vi } from "vitest";
import { addItem, defaultLayout, preset, projection } from "../lib/stage3d";
import { makeStage } from "./Stage3DScene";

// Exercise actual Three geometry, raycasting and scene visibility in Node.
// Replace only the GPU boundary and canvas encoder.
vi.mock("three", async importOriginal => ({
  ...await importOriginal<typeof import("three")>(),
  WebGLRenderer: class {
    shadowMap = {};
    canvas: HTMLCanvasElement;
    constructor({ canvas }: { canvas: HTMLCanvasElement }) { this.canvas = canvas; }
    setSize(width: number, height: number) { Object.assign(this.canvas, { width, height }); }
    render(scene: Scene) {
      scene.updateMatrixWorld();
      frames.push({
        size: [this.canvas.width, this.canvas.height],
        guides: scene.children.some(o => o.type === "Mesh" && o.visible) ||
          !!scene.getObjectByProperty("type", "LineSegments")?.visible,
        items: scene.children.filter(o => o.userData.id && o.visible).map(o => o.userData.id),
      });
    }
    dispose() {}
  },
}));

const frames: { size: number[]; guides: boolean; items: string[] }[] = [];

it("picks a real mannequin and restores the preview after clean 1920×1080 captures", async () => {
  vi.stubGlobal("devicePixelRatio", 1);
  const canvas = {
    clientWidth: 800,
    toBlob: (accept: BlobCallback, type: string) => queueMicrotask(() => accept(new Blob(["test"], { type }))),
  } as HTMLCanvasElement;
  const scene = makeStage(canvas);
  try {
    const layout = addItem(defaultLayout(), "column");
    layout.camera = preset(layout.room, "top", 24);
    const [a] = layout.items;
    scene.render(layout, a.id);
    const target = new Vector3(a.x, 1.6, a.z).project(projection(layout.camera));
    expect(scene.pick(layout.camera, new Vector2(target.x, target.y))).toBe(a.id);
    const preview = frames.at(-1);
    expect(preview).toMatchObject({ size: [800, 450], guides: true });

    const capture = scene.png(layout, a.id, true);
    expect(canvas).toMatchObject({ width: 1920, height: 1080 });
    expect(frames.at(-1)).toEqual({ size: [1920, 1080], guides: false,
      items: layout.items.filter(i => i.kind !== "actor").map(i => i.id) });
    expect((await capture).type).toBe("image/png");
    expect(canvas).toMatchObject({ width: 800, height: 450 });
    expect(frames.at(-1)).toEqual(preview);

    const withCast = scene.png(layout, a.id, false);
    expect(frames.at(-1)).toMatchObject({ guides: false, items: expect.arrayContaining([a.id]) });
    await withCast;
    expect(frames.at(-1)).toEqual(preview);

    canvas.toBlob = accept => queueMicrotask(() => accept(null));
    await expect(scene.png(layout, a.id, true)).rejects.toThrow();
    expect(frames.at(-1)).toEqual(preview);
    canvas.toBlob = () => { throw new Error("encoder error"); };
    await expect(scene.png(layout, a.id, true)).rejects.toThrow();
    expect(frames.at(-1)).toEqual(preview);
  } finally {
    scene.dispose();
    vi.unstubAllGlobals();
  }
});
