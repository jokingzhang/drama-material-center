import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { StoryAssetLink } from "../types/story";
import { RoughCutReviewBanner, RoughCutReviewButton, ShotReviewButton, ShotReviewProvider } from "./ShotReviewPlayer";

function shot(id: string, ...linkedVideos: StoryAssetLink[]): StoryAssetLink {
  return {
    assetId: id, name: id + ".md", path: id + ".md", kind: "story",
    materialType: "prompt.video", status: "DRAFT", legacyPath: false, linkedVideos,
  };
}

function sample(id: string): StoryAssetLink {
  return {
    assetId: id, name: id + ".mp4", path: id + ".mp4", url: "/file/" + id,
    kind: "video", materialType: "video.shot", status: "DRAFT", legacyPath: false,
  };
}

describe("ShotReviewButton", () => {
  it.each([
    { prompts: [], count: "0/0", disabled: true },
    {
      prompts: [shot("u1", { ...sample("blocked"), status: "BLOCKED" }), shot("u2")],
      count: "0/2", disabled: true,
    },
    { prompts: [shot("u1", sample("v1"))], count: "1/1", disabled: false },
    { prompts: [shot("u1", sample("v1"), sample("v2")), shot("u2")], count: "1/2", disabled: false },
  ])("shows $count playable shots with disabled=$disabled", ({ prompts, count, disabled }) => {
    const html = renderToStaticMarkup(
      <ShotReviewProvider prompts={prompts}>
        <ShotReviewButton />
      </ShotReviewProvider>,
    );
    expect(html).toContain("摸鱼审片");
    expect(html).toContain(`>${count}</span>`);
    expect(/<button\b[^>]*\sdisabled=/.test(html)).toBe(disabled);
  });
});

describe("RoughCutReviewButton & RoughCutReviewBanner", () => {
  it("hides rough-cut controls when no episode rough cut exists", () => {
    const html = renderToStaticMarkup(
      <ShotReviewProvider prompts={[shot("u1", sample("v1"))]} roughCuts={[]} episodeId="EP09">
        <RoughCutReviewButton />
        <RoughCutReviewBanner />
      </ShotReviewProvider>,
    );
    expect(html).toBe("");
  });

  it("renders rough-cut button with duration badge and banner note when rough cut is registered", () => {
    const roughCut: StoryAssetLink = {
      ...sample("DEMO-EP09-ROUGH-CUT-V01"),
      name: "EP09-ROUGH-CUT-v01.mp4",
      path: "视频/剧情/EP09/EP09-ROUGH-CUT-v01.mp4",
      durationSeconds: 256.2,
      resolution: "1080p",
      note: "剪映粗剪示例（含转场与配乐）",
    };
    const html = renderToStaticMarkup(
      <ShotReviewProvider prompts={[shot("u1", sample("v1"))]} roughCuts={[roughCut]} episodeId="EP09">
        <RoughCutReviewButton />
        <RoughCutReviewBanner />
      </ShotReviewProvider>,
    );
    expect(html).toContain("粗剪试看");
    expect(html).toContain(">4:16</span>");
    expect(html).toContain("剪映粗剪试看");
    expect(html).toContain("剪映粗剪示例");
  });
});
