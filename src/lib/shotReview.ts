import type { StoryAssetLink } from "../types/story";
import { assetVersionTag, compareAssetNames, deduplicateCurrentStoryAssets, shotUnitCode } from "./storyAssets";

const roughCutPattern = /(?:rough[-_ ]?cut|粗剪|试剪|试看)/i;

export interface ReviewQueueItem {
  promptPath: string;
  label: string;
  video: StoryAssetLink & { url: string };
}

function isPlayableVideo(video: StoryAssetLink): video is StoryAssetLink & { url: string } {
  return video.kind === "video" && Boolean(video.url) && !video.bindingState && video.status !== "BLOCKED";
}

export function isRoughCutVideo(asset: StoryAssetLink) {
  return roughCutPattern.test(`${asset.path} ${asset.name} ${asset.note ?? ""}`);
}

export function formatReviewDuration(seconds?: number) {
  if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds <= 0) return undefined;
  const rounded = Math.round(seconds);
  const minutes = Math.floor(rounded / 60);
  const remain = rounded % 60;
  return `${minutes}:${String(remain).padStart(2, "0")}`;
}

export function playableShotVideos(prompt: StoryAssetLink) {
  return deduplicateCurrentStoryAssets(prompt.linkedVideos ?? []).filter(isPlayableVideo);
}

// Keep the scene/card order. The server ranks takes within each shot, not across shots.
export function shotReviewQueue(prompts: StoryAssetLink[], selections: Record<string, string>): ReviewQueueItem[] {
  return deduplicateCurrentStoryAssets(prompts).flatMap((prompt) => {
    if (prompt.materialType !== "prompt.video") return [];
    const videos = playableShotVideos(prompt);
    const video = videos.find((candidate) => candidate.assetId === selections[prompt.path]) ?? videos[0];
    if (!video) return [];
    return [{ promptPath: prompt.path, label: prompt.unitId || shotUnitCode(prompt) || prompt.name, video }];
  });
}

// Rank episode-level rough cuts (newest version first) so "粗剪试看" plays the latest cut immediately.
export function roughCutReviewQueue(assets: StoryAssetLink[], episodeId?: string): ReviewQueueItem[] {
  const playable = deduplicateCurrentStoryAssets(assets)
    .filter(isPlayableVideo)
    .filter((video) => isRoughCutVideo(video) || video.materialType === "video.final");

  const sorted = [...playable].sort((left, right) => {
    const leftRough = isRoughCutVideo(left) ? 1 : 0;
    const rightRough = isRoughCutVideo(right) ? 1 : 0;
    if (leftRough !== rightRough) return rightRough - leftRough;
    const leftVersion = assetVersionTag(left.name) ?? "";
    const rightVersion = assetVersionTag(right.name) ?? "";
    const versionDiff = compareAssetNames(rightVersion, leftVersion);
    if (versionDiff !== 0) return versionDiff;
    const timeDiff = (right.updatedAt ?? "").localeCompare(left.updatedAt ?? "");
    if (timeDiff !== 0) return timeDiff;
    return compareAssetNames(left.name, right.name);
  });

  const prefix = episodeId ? `${episodeId} · ` : "";
  return sorted.map((video) => ({
    promptPath: video.path,
    label: `${prefix}${isRoughCutVideo(video) ? "粗剪试看" : "整集成片"}`,
    video,
  }));
}

export function stepShotReview(index: number, count: number, action: "previous" | "next" | "ended", continuous: boolean) {
  if (action === "ended" && !continuous) return index;
  const next = index + (action === "previous" ? -1 : 1);
  return next >= 0 && next < count ? next : index;
}
