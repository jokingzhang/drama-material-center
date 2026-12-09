import { describe, expect, it } from "vitest";
import type { StoryAssetLink } from "../types/story";
import { episodeKeyframes, galleryKeyframes, stepFrameIndex } from "./keyframePlayer";

function image(name: string, overrides: Partial<StoryAssetLink> = {}): StoryAssetLink {
  return { assetId: name, name, path: name, kind: "image", materialType: "image.derived",
    url: `/file/${name}`, status: "DRAFT", legacyPath: false, ...overrides };
}

describe("keyframe playlists", () => {
  it("sorts mixed padding, frame numbers and versions naturally without changing gallery order", () => {
    const names = ["KF14.png", "KF2-v10.png", "KF10.png", "KF01.png", "KF2-v02.png", "KF2-v1.png"];
    const assets = names.map((name) => image(name));
    expect(galleryKeyframes(assets).map((f) => f.name)).toEqual([
      "KF01.png", "KF2-v1.png", "KF2-v02.png", "KF2-v10.png", "KF10.png", "KF14.png",
    ]);
    expect(assets.map((f) => f.name)).toEqual(names);
  });

  it("counts only current, distinct gallery images with a preview URL", () => {
    const draft = image("draft.png");
    const accepted = image("look.png", { materialType: "image.character", status: "ACCEPTED" });
    expect(galleryKeyframes([
      accepted, draft, draft, image("missing.png", { url: undefined }),
      image("old.png", { status: "SUPERSEDED" }), image("rejected.png", { status: "REJECTED_CONTINUITY" }),
      image("clip.mp4", { kind: "video" }), image("voice.wav", { kind: "audio" }),
      image("ref.png", { materialType: "media.reference" }),
    ])).toEqual([draft, accepted]);
  });

  it("keeps script scene order, sorts within each scene, and appends episode-only keyframes once", () => {
    const a = image("KF2.png", { path: "S02/KF2.png" });
    const b = image("KF10.png", { path: "S02/KF10.png" });
    const c = image("KF1.png", { path: "S01/KF1.png" });
    const extra = image("KF11-episode.png");
    const prop = image("prop.png", { materialType: "image.prop" });
    const list = episodeKeyframes({
      scenes: [
        { id: "S02", heading: "开场", derivedAssets: [b, a], assets: [a, prop], relatedFiles: [] },
        { id: "S01", heading: "回忆", derivedAssets: [], assets: [c], relatedFiles: [] },
        { id: "S03", heading: "尾声", derivedAssets: [], assets: [prop], relatedFiles: [] },
      ],
      assets: [extra, a, prop], relatedFiles: [extra],
    });
    expect(list.scenes.map((g) => g.frames)).toEqual([[a, b], [c], []]);
    expect(list.frames).toEqual([a, b, c, extra]);
  });

  it("excludes unnumbered shot references, camera views and end cards from episode playback", () => {
    const references = [
      image("EP01-S01-U01-KF-v02.png"), image("EP01-S01-T01-TITLE-CARD-v03.jpg"),
      image("EP01-S04-ENDCARD-v01.png"), image("EP01-KF01-prop.png", { materialType: "image.prop" }),
      image("LOC-CAM-REVERSE-v01.png", { materialType: "image.scene" }),
    ];
    const scene = { id: "S01", heading: "", derivedAssets: references, assets: [], relatedFiles: [] };
    expect(episodeKeyframes({ scenes: [scene], assets: references, relatedFiles: [] }).frames).toEqual([]);

    const numbered = image("EP02-S02-KF06-睡梦代答卷-v01.png");
    const classroom = image("EP02-S02-CLASSROOM-POSSESSION-KF-v01.png");
    const ep02 = episodeKeyframes({ scenes: [{ ...scene, derivedAssets: [classroom, numbered] }], assets: [], relatedFiles: [] });
    expect(ep02.scenes[0].frames).toEqual([numbered]);
    expect(ep02.frames).toEqual([numbered]);
  });

  it("plays a recurring image at each bound scene, including a scene with a single frame", () => {
    const shared = image("KF01.png");
    const scene = { id: "S01", heading: "开场", derivedAssets: [shared], assets: [shared], relatedFiles: [] };
    const list = episodeKeyframes({ scenes: [scene, { ...scene, id: "S02" }], assets: [shared], relatedFiles: [] });
    expect(list.frames).toEqual([shared, shared]);
  });
});

describe("keyframe navigation", () => {
  it("steps both ways and wraps only when looping", () => {
    for (const loop of [false, true]) {
      expect(stepFrameIndex(1, 4, 1, loop)).toBe(2);
      expect(stepFrameIndex(1, 4, -1, loop)).toBe(0);
    }
    expect(stepFrameIndex(3, 4, 1, true)).toBe(0);
    expect(stepFrameIndex(0, 4, -1, true)).toBe(3);
    expect(stepFrameIndex(3, 4, 1, false)).toBe(3);
    expect(stepFrameIndex(0, 4, -1, false)).toBe(0);
  });

  it.each([0, 1])("stays at zero with %i playable frames", (count) => {
    expect(stepFrameIndex(0, count, -1, true)).toBe(0);
    expect(stepFrameIndex(0, count, 1, false)).toBe(0);
  });
});
