import type { SceneReadModel, StoryAssetLink } from "../types/story";

export const compareAssetNames = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" }).compare;
const shotTokenPattern = /(?:^|[-_/])U(\d+)([A-Z]?)(?=[-_.]|$)/i;
const transitionTokenPattern = /(?:^|[-_/])T(\d+)(?=[-_.]|$)/i;
const specialSegmentPattern = /(?:^|[-_/])(KLING\d+)(?=[-_.]|$)/i;
const shotDurationPattern = /总时长\s*[:：]\s*(?:约\s*)?(\d+(?:\.\d+)?)\s*秒/i;

function isCurrentAsset(asset: StoryAssetLink | undefined): asset is StoryAssetLink {
  return Boolean(asset)
    && asset?.materialType !== "media.reference"
    && asset?.status !== "REFERENCE"
    && asset?.status !== "SUPERSEDED"
    && !asset?.status.startsWith("REJECTED");
}

export function deduplicateCurrentStoryAssets(assets: Array<StoryAssetLink | undefined>) {
  const unique = new Map<string, StoryAssetLink>();
  for (const asset of assets) {
    if (!isCurrentAsset(asset)) continue;
    unique.set(asset.assetId, asset);
  }
  return [...unique.values()];
}

function shotTokenFor(asset: StoryAssetLink) {
  const match = `${asset.path}/${asset.name}`.match(shotTokenPattern);
  if (!match) return undefined;
  return { number: Number.parseInt(match[1], 10), suffix: match[2].toUpperCase(), token: `U${match[1]}${match[2].toUpperCase()}` };
}

function specialSegmentFor(asset: StoryAssetLink) {
  return `${asset.unitId ?? ""}/${asset.path}/${asset.name}`.match(specialSegmentPattern)?.[1]?.toUpperCase();
}

export function shotPromptLabel(asset: StoryAssetLink) {
  const token = shotTokenFor(asset)?.token;
  const special = specialSegmentFor(asset);
  const transition = `${asset.path}/${asset.name}`.match(transitionTokenPattern)?.[1];
  if (special && token) return `专项 ${special} · ${token}`;
  if (transition && token) return `转场 T${transition} · ${token}`;
  if (transition) return `转场 T${transition}`;
  return token ? `片段 ${token}` : "分镜提示词";
}

export function shotPromptDuration(content: string) {
  const duration = content.match(shotDurationPattern)?.[1];
  return duration ? `${duration} 秒` : undefined;
}

const versionTokenPattern = /(?:^|[-_.])(v\d{2,})(?=[-_.]|$)/i;
const sceneAngleMap: Array<[RegExp, string]> = [
  [/(?:^|[-_])OBLIQUE45(?:[-_.]|$)/i, "斜向 45°"],
  [/(?:^|[-_])REVERSE(?:[-_.]|$)/i, "反向视角"],
  [/(?:^|[-_])FRONT(?:[-_.]|$)/i, "正面主视角"],
  [/(?:^|[-_])TOP(?:[-_.]|$)/i, "俯视平面"],
  [/(?:^|[-_])LEFT(?:[-_.]|$)/i, "左侧视角"],
  [/(?:^|[-_])RIGHT(?:[-_.]|$)/i, "右侧视角"],
  [/(?:^|[-_])NIGHT[-_]?WORK(?:[-_.]|$)/i, "夜班氛围"],
  [/(?:^|[-_])NIGHT(?:[-_.]|$)/i, "夜景"],
  [/(?:^|[-_])DOOR[-_]?OPEN(?:[-_.]|$)/i, "开门视角"],
  [/(?:^|[-_])CONVERSATION(?:[-_.]|$)/i, "对话区视角"],
  [/(?:^|[-_])MASTER(?:[-_.]|$)/i, "场景母版"],
  [/(?:^|[-_])WIDE(?:[-_.]|$)/i, "全景"],
  [/(?:^|[-_])CLOSE(?:[-_.]|$)/i, "近景"],
];

export function assetVersionTag(name: string) {
  return name.match(versionTokenPattern)?.[1]?.toLowerCase();
}

export function sceneViewBadge(name: string) {
  for (const [pattern, label] of sceneAngleMap) {
    if (pattern.test(name)) return label;
  }
  const stem = name.replace(/\.[^.]+$/, "").replace(versionTokenPattern, "");
  const parts = stem.split(/[-_]+/).filter(Boolean);
  const tail = parts.at(-1);
  if (tail && /^[A-Z0-9]{2,16}$/i.test(tail) && !/^EP\d+$/i.test(tail)) return tail.toUpperCase();
  return undefined;
}

export function readableAssetTitle(asset: StoryAssetLink, customLabel?: string) {
  if (asset.materialType === "image.scene") {
    const view = sceneViewBadge(asset.name);
    const base = customLabel?.replace(/\s*·\s*场景图片$/, "").trim();
    if (base && view) return `${base} · ${view}`;
    if (view) return view;
  }
  if (asset.materialType === "image.prop" && (!customLabel || /道具图片|图片素材/.test(customLabel))) {
    const stem = asset.name
      .replace(/\.[^.]+$/, "")
      .replace(versionTokenPattern, "")
      .replace(/^(?:[A-Z0-9]+-)?(?:EP\d+-)?PROP-/i, "")
      .replace(/-(?:STANDARD|CLEAN|DETAIL)$/i, "");
    if (stem) return stem;
  }
  if (customLabel && customLabel.trim()) return customLabel.trim();
  return asset.name.replace(/\.[^.]+$/, "");
}

export function shotUnitCode(asset: StoryAssetLink) {
  const token = shotTokenFor(asset)?.token;
  const special = specialSegmentFor(asset);
  const transition = `${asset.path}/${asset.name}`.match(transitionTokenPattern)?.[1];
  if (special && token) return `${special}·${token}`;
  if (transition && token) return `T${transition}·${token}`;
  if (transition) return `T${transition}`;
  return token;
}

export function hasLinkedVideo(asset: StoryAssetLink | undefined) {
  return Boolean(asset?.linkedVideos?.some((video) => Boolean(video.url)));
}

export function summarizeShotVideoProgress(assets: Array<StoryAssetLink | undefined>) {
  const prompts = deduplicateCurrentStoryAssets(assets).filter((asset) => asset.materialType === "prompt.video");
  let withVideo = 0;
  let acceptedVideo = 0;
  for (const prompt of prompts) {
    const playable = (prompt.linkedVideos ?? []).filter((video) => Boolean(video.url));
    if (playable.length > 0) {
      withVideo += 1;
      if (playable.some((video) => video.status === "ACCEPTED")) acceptedVideo += 1;
    }
  }
  return {
    total: prompts.length,
    withVideo,
    acceptedVideo,
    pending: prompts.length - withVideo,
  };
}

export function sortCurrentShotPrompts(assets: Array<StoryAssetLink | undefined>) {
  return deduplicateCurrentStoryAssets(assets)
    .filter((asset) => asset.materialType === "prompt.video")
    .sort((left, right) => {
      const leftTransition = transitionTokenPattern.test(`${left.path}/${left.name}`);
      const rightTransition = transitionTokenPattern.test(`${right.path}/${right.name}`);
      if (leftTransition !== rightTransition) return leftTransition ? 1 : -1;
      const leftSpecial = Boolean(specialSegmentFor(left));
      const rightSpecial = Boolean(specialSegmentFor(right));
      if (leftSpecial !== rightSpecial) return leftSpecial ? 1 : -1;
      const leftToken = shotTokenFor(left);
      const rightToken = shotTokenFor(right);
      if (leftToken && rightToken) {
        if (leftToken.number !== rightToken.number) return leftToken.number - rightToken.number;
        const suffixOrder = compareAssetNames(leftToken.suffix, rightToken.suffix);
        if (suffixOrder !== 0) return suffixOrder;
      } else if (leftToken) {
        return -1;
      } else if (rightToken) {
        return 1;
      }
      return compareAssetNames(left.path, right.path);
    });
}

type SceneDedicatedSource = Pick<SceneReadModel, "relatedFiles" | "assets" | "derivedAssets" | "props">;

export function collectSceneDedicatedAssets(scene: SceneDedicatedSource) {
  const textAssets = sortCurrentShotPrompts(scene.relatedFiles);
  const imageAssets = deduplicateCurrentStoryAssets([
    ...deduplicateCurrentStoryAssets([...scene.derivedAssets, ...scene.assets])
      .filter((asset) => asset.materialType === "image.derived" && asset.kind === "image"),
    ...scene.props.flatMap((prop) => prop.assets)
      .filter((asset) => asset.materialType === "image.prop" && asset.kind === "image"),
  ]);
  const textLabels = Object.fromEntries(textAssets.map((asset) => [asset.assetId, shotPromptLabel(asset)]));
  return { textAssets, textLabels, imageAssets };
}
