import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { PromptReferenceStrip, isPlayablePromptReference, type PromptReference } from "./PromptReferenceStrip";
import { ReferenceHoverPreview } from "./ReferenceHoverPreview";
import { VideoPreview } from "./MediaPreview";

// Render the hover portal inline in Vitest's Node environment.
vi.mock("react-dom", async (importOriginal) => ({
  ...await importOriginal<typeof import("react-dom")>(),
  createPortal: (children: React.ReactNode) => children,
}));

const video = {
  reference: "{{Mixed 5}}",
  label: "屏幕录制",
  kind: "video",
  resolution: "RESOLVED",
  url: "/api/projects/sample/file?path=screen.mp4",
} satisfies PromptReference;

function strip(reference: PromptReference) {
  return renderToStaticMarkup(
    <PromptReferenceStrip references={[reference]} onOpen={vi.fn()} onHover={vi.fn()} onHoverEnd={vi.fn()} />,
  );
}

describe("video prompt references", () => {
  it("shows a paused thumbnail and keeps the copy button separate", () => {
    const html = strip(video);
    expect(html).toContain("播放视频 {{Mixed 5}}");
    expect(html).toContain('class="prompt-reference-token"');
    expect(html).toContain('<video');
    expect(html).toContain('preload="metadata"');
    expect(html).not.toMatch(/autoplay|disabled/i);
  });

  it("loops silently on hover without player controls", () => {
    const anchor = { closest: () => ({}) } as unknown as HTMLElement;
    const html = renderToStaticMarkup(<ReferenceHoverPreview reference={video} anchor={anchor} />);
    const tag = html.match(/<video[^>]+>/)?.[0] ?? "";
    for (const attribute of ["muted", "autoplay", "loop", "playsinline"]) expect(tag.toLowerCase()).toContain(attribute);
    expect(tag).not.toContain("controls");
    expect(tag).toContain(video.url);
  });

  it("only starts the full player automatically when requested", () => {
    const props = { src: video.url, name: video.label };
    const player = renderToStaticMarkup(<VideoPreview {...props} autoPlay />);
    expect(player).toMatch(/<video[^>]+controls/);
    expect(player).toMatch(/<video[^>]+autoplay/i);
    expect(renderToStaticMarkup(<VideoPreview {...props} />)).not.toMatch(/autoplay/i);
  });

  it("does not load a missing, unverified or unsupported reference", () => {
    for (const reference of [
      { ...video, url: undefined },
      { ...video, resolution: "MISSING_FILE" },
      { ...video, resolution: "VERSION_MISMATCH" },
      { ...video, kind: "other" },
    ] as const) {
      expect(isPlayablePromptReference(reference)).toBe(false);
      expect(strip(reference)).not.toContain("<video");
    }
  });
});
