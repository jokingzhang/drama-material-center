import { afterEach, describe, expect, it, vi } from "vitest";
import { getProjectStory, peekProjectStoryCache, peekProjectStoryShell } from "./projectStory";

afterEach(() => vi.unstubAllGlobals());

describe("story cache", () => {
  it("never offers old episode cards while loading a fresh index, even on a second visit", async () => {
    const project = { id: "preview-test" };
    const oldEpisode = { project, episode: { id: "EP02" }, assets: [{ path: "old.md" }] };
    const current = { ...oldEpisode, assets: [{ path: "current.md" }] };
    const localStorage = {
      getItem: vi.fn(() => JSON.stringify(oldEpisode)),
      setItem: vi.fn(),
    };
    vi.stubGlobal("window", { localStorage });
    vi.stubGlobal("fetch", vi.fn(async () => Response.json(current)));
    expect(peekProjectStoryCache(project.id, "EP02")).toBeUndefined();
    expect(await getProjectStory(project.id, "EP02")).toEqual(current);
    expect(peekProjectStoryShell(project.id)).toEqual(current);
    expect(peekProjectStoryCache(project.id, "EP02")).toBeUndefined();
    expect(localStorage.getItem).not.toHaveBeenCalled();
    expect(localStorage.setItem).not.toHaveBeenCalled();
  });

  it("keeps the project overview available during navigation", async () => {
    const overview = { project: { id: "overview-test" }, episodes: [{ id: "EP01" }] };
    vi.stubGlobal("window", { localStorage: { getItem: () => JSON.stringify(overview) } });
    expect(peekProjectStoryCache(overview.project.id)).toEqual(overview);
  });
});
