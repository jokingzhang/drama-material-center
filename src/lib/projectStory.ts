import type { ProjectStoryReadModel, PromptReferencePreview, StoryAssetLink } from "../types/story";
import { responseError } from "./http";
import { projectLibraryPath } from "./routes";

const STORY_CACHE_PREFIX = "dmc:story:v1:";
const MAX_LOCAL_STORAGE_CHARS = 900_000;
const MAX_MEMORY_ENTRIES = 24;
const storyMemoryCache = new Map<string, ProjectStoryReadModel>();
const storyShellCache = new Map<string, ProjectStoryReadModel>();
const inFlightStoryRequests = new Map<string, Promise<ProjectStoryReadModel>>();

function storyCacheKey(projectId: string, episodeId?: string) {
  return `${projectId}\u0000${episodeId ?? ""}`;
}

function storageKey(projectId: string, episodeId?: string) {
  return `${STORY_CACHE_PREFIX}${projectId}:${episodeId ?? ""}`;
}

function readLocalStoryCache(projectId: string, episodeId?: string): ProjectStoryReadModel | undefined {
  if (typeof window === "undefined") return undefined;
  try {
    const raw = window.localStorage.getItem(storageKey(projectId, episodeId));
    if (!raw) return undefined;
    const parsed = JSON.parse(raw) as ProjectStoryReadModel;
    if (parsed && parsed.project?.id === projectId) return parsed;
  } catch {
    // Ignore corrupt or unavailable localStorage entries.
  }
  return undefined;
}

function writeStoryCache(projectId: string, episodeId: string | undefined, model: ProjectStoryReadModel) {
  // Keep navigation responsive, but never persist an episode's document IDs:
  // they are positions in a mutable index and can point at an obsolete draft.
  storyShellCache.set(projectId, model);
  if (episodeId) return;
  const key = storyCacheKey(projectId, episodeId);
  storyMemoryCache.delete(key);
  storyMemoryCache.set(key, model);
  if (storyMemoryCache.size > MAX_MEMORY_ENTRIES) {
    storyMemoryCache.delete(storyMemoryCache.keys().next().value!);
  }
  if (typeof window === "undefined") return;
  try {
    const serialized = JSON.stringify(model);
    if (serialized.length <= MAX_LOCAL_STORAGE_CHARS) {
      window.localStorage.setItem(storageKey(projectId, episodeId), serialized);
    }
  } catch {
    // Quota errors on large projects are expected and safely skipped.
  }
}

export function peekProjectStoryCache(projectId: string, episodeId?: string): ProjectStoryReadModel | undefined {
  if (episodeId) return undefined;
  const key = storyCacheKey(projectId, episodeId);
  const inMemory = storyMemoryCache.get(key);
  if (inMemory) return inMemory;
  const persisted = readLocalStoryCache(projectId, episodeId);
  if (persisted) {
    storyMemoryCache.set(key, persisted);
    if (!storyShellCache.has(projectId)) storyShellCache.set(projectId, persisted);
  }
  return persisted;
}

export function peekProjectStoryShell(projectId: string): ProjectStoryReadModel | undefined {
  return storyShellCache.get(projectId) ?? peekProjectStoryCache(projectId);
}

export async function getProjectStory(projectId: string, episodeId?: string, signal?: AbortSignal) {
  const key = storyCacheKey(projectId, episodeId);
  const existing = inFlightStoryRequests.get(key);
  if (existing && !signal) return existing;

  const suffix = episodeId ? `/episodes/${encodeURIComponent(episodeId)}` : "";
  const request = (async () => {
    const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}/story${suffix}`, {
      cache: "no-store",
      signal,
    });
    if (!response.ok) throw await responseError(response, "无法读取项目剧本业务索引。");
    const model = await response.json() as ProjectStoryReadModel;
    signal?.throwIfAborted();
    writeStoryCache(projectId, episodeId, model);
    return model;
  })();

  if (!signal) {
    const tracked = request.finally(() => {
      if (inFlightStoryRequests.get(key) === tracked) inFlightStoryRequests.delete(key);
    });
    inFlightStoryRequests.set(key, tracked);
    return tracked;
  }
  return request;
}

export async function getPromptReferences(projectId: string, path: string, signal?: AbortSignal) {
  const query = new URLSearchParams({ path });
  const response = await fetch(`/api/projects/${encodeURIComponent(projectId)}/prompt-references?${query}`, {
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw await responseError(response, "无法读取提示词引用素材。");
  return response.json() as Promise<PromptReferencePreview>;
}

export function storyAssetLibraryPath(projectId: string, asset: Pick<StoryAssetLink, "path">) {
  const separator = asset.path.lastIndexOf("/");
  const directory = separator < 0 ? "" : asset.path.slice(0, separator);
  const search = new URLSearchParams({ file: asset.path, preview: "dialog" });
  return `${projectLibraryPath(projectId, directory)}?${search}`;
}
