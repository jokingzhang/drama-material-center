import { describe, expect, it } from "vitest";
import type { StoryAssetLink } from "../types/story";
import { formatReviewDuration, roughCutReviewQueue, shotReviewQueue, stepShotReview } from "./shotReview";

function take(id: string, status = "ACCEPTED"): StoryAssetLink {
  return {
    assetId: id, name: id + ".mp4", path: id + ".mp4", url: "/file/" + id,
    kind: "video", materialType: "video.shot", status, legacyPath: false,
  };
}

function prompt(unitId: string, ...linkedVideos: StoryAssetLink[]): StoryAssetLink {
  return {
    assetId: "prompt-" + unitId, name: unitId + ".md", path: unitId + ".md", unitId,
    kind: "story", materialType: "prompt.video", status: "DRAFT", legacyPath: false, linkedVideos,
  };
}

describe("shotReviewQueue", () => {
  it("follows the episode card order across scenes, skipping gaps and duplicates", () => {
    const first = prompt("EP01-S01-U04", take("first"), take("another-version"));
    const sample = prompt("EP01-S03-U01", take("sample", "DRAFT"));
    const queue = shotReviewQueue([first, prompt("EP01-S02-U01"), first, sample], {});
    expect(queue.map((clip) => [clip.label, clip.video.assetId])).toEqual([
      ["EP01-S01-U04", "first"], ["EP01-S03-U01", "sample"],
    ]);
  });

  it("uses the chosen take for each shot and falls back to server order if a take disappears", () => {
    const shot = prompt("EP01-S01-U01", take("default"), take("alternate", "DRAFT"));
    expect(shotReviewQueue([shot], { [shot.path]: "alternate" })[0].video.assetId).toBe("alternate");
    expect(shotReviewQueue([shot], { [shot.path]: "missing" })[0].video.assetId).toBe("default");
  });

  it("does not queue missing files, bad bindings, rejected or historical takes", () => {
    const shot = prompt("EP01-S01-U01",
      { ...take("missing"), url: undefined },
      { ...take("stale"), bindingState: "STALE_BINDING" },
      take("blocked", "BLOCKED"), take("old", "SUPERSEDED"), take("failed", "REJECTED_CONTINUITY"),
    );
    expect(shotReviewQueue([shot], {})).toEqual([]);
  });
});

describe("roughCutReviewQueue", () => {
  it("picks playable episode rough cuts newest-version-first and ignores unrelated or discarded files", () => {
    const v1: StoryAssetLink = {
      ...take("EP09-ROUGH-CUT-v01", "DRAFT"),
      name: "EP09-ROUGH-CUT-v01.mp4",
      path: "视频/剧情/EP09/EP09-ROUGH-CUT-v01.mp4",
      durationSeconds: 256.2,
    };
    const v2: StoryAssetLink = {
      ...take("EP09-ROUGH-CUT-v02", "DRAFT"),
      name: "EP09-ROUGH-CUT-v02.mp4",
      path: "视频/剧情/EP09/EP09-ROUGH-CUT-v02.mp4",
      durationSeconds: 248.0,
    };
    const superseded: StoryAssetLink = { ...v1, assetId: "old-cut", status: "SUPERSEDED" };
    const nonRoughShot: StoryAssetLink = take("EP09-S01-U01-v05", "ACCEPTED");
    const queue = roughCutReviewQueue([v1, superseded, nonRoughShot, v2], "EP09");
    expect(queue.map((item) => [item.label, item.video.assetId])).toEqual([
      ["EP09 · 粗剪试看", "EP09-ROUGH-CUT-v02"],
      ["EP09 · 粗剪试看", "EP09-ROUGH-CUT-v01"],
    ]);
  });

  it("formats review durations cleanly in m:ss", () => {
    expect(formatReviewDuration(256.2)).toBe("4:16");
    expect(formatReviewDuration(8.4)).toBe("0:08");
    expect(formatReviewDuration(undefined)).toBeUndefined();
  });
});

describe("stepShotReview", () => {
  it("advances at the end only in continuous mode and still permits manual navigation", () => {
    expect(stepShotReview(1, 3, "ended", true)).toBe(2);
    expect(stepShotReview(1, 3, "ended", false)).toBe(1);
    expect(stepShotReview(1, 3, "next", false)).toBe(2);
    expect(stepShotReview(1, 3, "previous", false)).toBe(0);
  });

  it("stops at the boundaries without wrapping or restarting a single clip", () => {
    expect(stepShotReview(0, 3, "previous", true)).toBe(0);
    expect(stepShotReview(2, 3, "ended", true)).toBe(2);
    expect(stepShotReview(0, 1, "ended", true)).toBe(0);
  });
});
