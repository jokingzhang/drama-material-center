import type { EpisodeDetailReadModel, SceneReadModel, StoryAssetLink } from "../types/story";
import { compareAssetNames, deduplicateCurrentStoryAssets } from "./storyAssets";

export type Keyframe = StoryAssetLink & { url: string; tool?: string };

export function galleryKeyframes(assets: StoryAssetLink[]): Keyframe[] {
  return deduplicateCurrentStoryAssets(assets)
    .filter((asset): asset is Keyframe => asset.kind === "image" && Boolean(asset.url))
    .sort((a, b) => compareAssetNames(a.name, b.name) || compareAssetNames(a.path, b.path));
}

type SceneImages = Pick<SceneReadModel, "id" | "heading" | "assets" | "derivedAssets" | "relatedFiles">;
type EpisodeImages = Pick<EpisodeDetailReadModel, "assets" | "relatedFiles"> & { scenes: SceneImages[] };

export function numberedKeyframes(assets: StoryAssetLink[]) {
  // A scene can also contain isolated shot references, title cards and other derived images.
  const sequenceToken = /(?:^|[-_])KF\d+(?=[-_.]|$)/i;
  return galleryKeyframes(assets.filter((asset) => asset.materialType === "image.derived" && sequenceToken.test(asset.name)));
}

export function episodeKeyframes(episode: EpisodeImages) {
  const scenes = episode.scenes.map((scene) => ({
    id: scene.id,
    heading: scene.heading,
    frames: numberedKeyframes([...scene.derivedAssets, ...scene.assets, ...scene.relatedFiles]),
  }));
  // Keep script order even when different scenes reuse the same frame numbers.
  const sceneFrames = scenes.flatMap((scene) => scene.frames);
  const scenePaths = new Set(sceneFrames.map((frame) => frame.path));
  const episodeOnly = numberedKeyframes([...episode.assets, ...episode.relatedFiles])
    .filter((frame) => !scenePaths.has(frame.path));
  return { scenes, frames: [...sceneFrames, ...episodeOnly] };
}

export function stepFrameIndex(index: number, count: number, direction: -1 | 1, loop: boolean) {
  if (count <= 1) return 0;
  const next = index + direction;
  return loop ? (next + count) % count : Math.max(0, Math.min(next, count - 1));
}
