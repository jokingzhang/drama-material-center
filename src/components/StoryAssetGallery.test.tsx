import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { StoryAssetLink } from "../types/story";
import { StoryAssetGallery } from "./StoryAssetGallery";

describe("StoryAssetGallery linked video cards", () => {
  it("renders inline video preview for linked prompt nodes and distinguishes ungenerated nodes", () => {
    const linkedPrompt: StoryAssetLink = {
      assetId: "PROMPT-S01-U01",
      materialType: "prompt.video",
      path: "剧情/分集/EP09/分镜/EP09-S01-U01-PROMPT-LIBTV-v05.md",
      name: "EP09-S01-U01-PROMPT-LIBTV-v05.md",
      kind: "story",
      url: "/api/projects/demo/file?path=prompt-u01.md",
      status: "ACCEPTED",
      legacyPath: false,
      unitId: "EP09-S01-U01",
      linkedVideos: [
        {
          assetId: "VIDEO-S01-U01",
          materialType: "video.shot",
          path: "视频/剧情/EP09/EP09-S01/EP09-S01-U01-VIDEO-1080P-v05.mp4",
          name: "EP09-S01-U01-VIDEO-1080P-v05.mp4",
          kind: "video",
          url: "/api/projects/demo/file?path=video-u01.mp4",
          status: "ACCEPTED",
          legacyPath: false,
          resolution: "1080p",
          durationSeconds: 12.24,
          note: "1080P 开头成片已验收",
        },
      ],
    };

    const pendingPrompt: StoryAssetLink = {
      assetId: "PROMPT-S04-U02A",
      materialType: "prompt.video",
      path: "剧情/分集/EP09/分镜/EP09-S04-U02A-PROMPT-LIBTV-v01.md",
      name: "EP09-S04-U02A-PROMPT-LIBTV-v01.md",
      kind: "story",
      url: "/api/projects/demo/file?path=prompt-u02a.md",
      status: "DRAFT",
      legacyPath: false,
      unitId: "EP09-S04-U02A",
    };

    const html = renderToStaticMarkup(
      <MemoryRouter>
        <StoryAssetGallery
          projectId="demo"
          assets={[linkedPrompt, pendingPrompt]}
          labels={{
            "PROMPT-S01-U01": "片段 U01",
            "PROMPT-S04-U02A": "片段 U02A",
          }}
          onOpen={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(html).toContain("has-linked-video is-video-accepted");
    expect(html).toContain('data-video-state="accepted"');
    expect(html).toContain("已定视频");
    expect(html).toContain("1080p");
    expect(html).toContain("12.2s");
    expect(html).toContain("1080P 开头成片已验收");
    expect(html).toContain('<video src="/api/projects/demo/file?path=video-u01.mp4" controls="" playsInline="" preload="metadata"');
    expect(html).toContain("大图预览 片段 U01 视频");

    expect(html).toContain("is-pending-video");
    expect(html).toContain('data-video-state="pending"');
    expect(html).toContain("待生成");
    expect(html.match(/<video /g)?.length).toBe(1);
  });
});
