import { createHash, randomUUID } from "node:crypto";
import { createReadStream, type BigIntStats } from "node:fs";
import { lstat, readFile, readdir, realpath, rename, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, extname, isAbsolute, join, relative, resolve, sep } from "node:path";
import type {
  CharacterReadModel,
  EpisodeProductionStage,
  EpisodeDetailReadModel,
  EpisodeSummaryReadModel,
  LocationReadModel,
  ProductionScheduleReadModel,
  ProjectStoryReadModel,
  SceneReadModel,
  StoryAssetKind,
  StoryAssetLink,
  StoryCompletion,
  StoryObjectStatus,
  StoryRequirementResult,
} from "../src/types/story.ts";
import { createProjectWorkspace, ProjectWorkspaceError } from "./projectWorkspace.ts";

interface RawSubject {
  characterId?: string;
  lookId?: string;
  episodeId?: string;
  episodeIds?: string[];
  sceneId?: string;
  locationId?: string;
  propId?: string;
  state?: string;
  shotId?: string;
  unitId?: string;
}

interface RawAssetBinding {
  assetId: string;
  materialType: string;
  path: string;
  role: string;
  subject?: RawSubject;
  status: string;
  sha256?: string;
  legacyPath?: boolean;
  bindingState?: "STALE_BINDING" | "CONFLICT";
  verification?: { kind?: string; verifiedAt?: string };
  sourcePromptAssetId?: string;
  sourceAssetIds?: string[];
  note?: string;
  notes?: string;
  durationSeconds?: number;
  resolution?: string;
  width?: number;
  height?: number;
}

interface RawRequirement {
  id: string;
  label?: string;
  milestoneId?: string;
  role: string;
  subject?: RawSubject;
  required?: boolean;
  bindingAssetIds?: string[];
}

interface RawLook {
  id: string;
  name: string;
  kind: "primary" | "alternate" | "story-required";
  applicableEpisodeIds?: string[];
}

interface RawCharacter {
  id: string;
  name: string;
  kind: "human" | "creature" | "other";
  storyRole: string;
  oneLineSetting: string;
  personality?: string[];
  biography: string;
  defaultLookId?: string;
  cardImageAssetId?: string;
  looks?: RawLook[];
}

interface RawLocation {
  id: string;
  name: string;
  oneLineSetting?: string;
  description?: string;
  cardImageAssetId?: string;
  aliasLocationIds?: string[];
}

interface RawScene {
  id: string;
  heading: string;
  summary?: string;
  locationId?: string;
  locationName?: string;
  scriptExcerpt?: string;
  cast?: Array<{ characterId: string; lookId?: string; speaks?: boolean }>;
  propIds?: string[];
  requirementIds?: string[];
}

interface RawEpisode {
  id: string;
  title: string;
  summary: string;
  summaryStatus?: string;
  productionPreparation?: {
    status: "AWAITING_PRODUCTION";
    confirmedAt?: string;
    note?: string;
  };
  productionCompletion?: {
    status: string;
    confirmedAt?: string;
    note?: string;
  };
  scenes?: RawScene[];
}

interface RawStoryIndex {
  schemaVersion: 1;
  sourceBindings?: RawDocumentBinding[];
  documentBindings?: RawDocumentBinding[];
  story: ProjectStoryReadModel["story"];
  currentMilestone?: ProjectStoryReadModel["currentMilestone"];
  productionSchedule?: ProductionScheduleReadModel;
  requirements?: RawRequirement[];
  characters?: RawCharacter[];
  locations?: RawLocation[];
  episodes?: RawEpisode[];
}

interface RawAssetIndex {
  schemaVersion: 1;
  assets?: RawAssetBinding[];
}

interface RawDocumentBinding {
  materialType: string;
  kind?: string;
  path: string;
  subject?: RawSubject;
  decisionStatus?: string;
  sha256?: string;
  legacyPath?: boolean;
}

const subjectKeysByRole: Record<string, Array<keyof RawSubject>> = {
  "character-standard": ["characterId", "lookId"],
  "voice-anchor": ["characterId"],
  "scene-master": ["locationId"],
  "prop-standard": ["propId", "state"],
};

function subjectMatches(requirement: RawRequirement, asset: RawAssetBinding) {
  const keys = subjectKeysByRole[requirement.role]
    ?? (["characterId", "lookId", "episodeId", "sceneId", "locationId", "propId", "shotId"] satisfies Array<keyof RawSubject>);
  return keys.every((key) => requirement.subject?.[key] === undefined || requirement.subject?.[key] === asset.subject?.[key]);
}

function assetAppliesToEpisodeScene(asset: RawAssetBinding, episodeId: string, sceneId: string) {
  const subject = asset.subject;
  if (subject?.episodeId && subject.episodeId !== episodeId) return false;
  if (subject?.episodeIds?.length && !subject.episodeIds.includes(episodeId)) return false;
  if (subject?.sceneId && subject.sceneId !== sceneId) return false;
  return true;
}

type AssetProblem = "INVALID_PATH" | "MISSING_FILE" | "HASH_MISMATCH";

async function sha256File(path: string) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk as Buffer);
  return hash.digest("hex");
}

function aggregateCompletion(requirements: StoryRequirementResult[]): StoryCompletion {
  const due = requirements.filter((requirement) => requirement.status !== "NOT_DUE");
  const counts = {
    ready: due.filter((requirement) => requirement.status === "READY").length,
    required: due.length,
    missing: due.filter((requirement) => requirement.status === "MISSING").length,
    inProgress: due.filter((requirement) => requirement.status === "IN_PROGRESS").length,
    blocked: due.filter((requirement) => requirement.status === "BLOCKED").length,
  };
  const status: StoryObjectStatus = counts.required === 0
    ? "NOT_DUE"
    : counts.blocked > 0
      ? "BLOCKED"
      : counts.missing > 0
        ? "MISSING"
        : counts.inProgress > 0
          ? "IN_PROGRESS"
          : "READY";
  return { status, ...counts };
}

function kindForMaterialType(materialType: string): StoryAssetKind {
  if (materialType.startsWith("image.")) return "image";
  if (materialType.startsWith("video.")) return "video";
  if (materialType.startsWith("audio.")) return "audio";
  if (materialType.startsWith("story.") || materialType.startsWith("plan.") || materialType.startsWith("contract.") || materialType.startsWith("prompt.")) return "story";
  return "other";
}

function kindForPath(path: string): StoryAssetKind {
  const extension = extname(path).toLowerCase();
  if ([".png", ".jpg", ".jpeg", ".webp", ".gif"].includes(extension)) return "image";
  if ([".mp4", ".mov", ".mkv", ".webm"].includes(extension)) return "video";
  if ([".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"].includes(extension)) return "audio";
  if ([".md", ".txt"].includes(extension)) return "story";
  return "other";
}

function isDiscardedStatus(status: string) {
  return status === "SUPERSEDED" || status.startsWith("REJECTED");
}

function isCurrentStoryAsset(asset: StoryAssetLink | undefined): asset is StoryAssetLink {
  return asset !== undefined
    && asset.materialType !== "media.reference"
    && asset.status !== "REFERENCE"
    && !isDiscardedStatus(asset.status);
}

function publicStoryMetadata(raw: ProjectStoryReadModel["story"]): Omit<ProjectStoryReadModel["story"], "source"> {
  return {
    title: raw.title,
    genre: raw.genre,
    totalEpisodes: raw.totalEpisodes,
    ...(raw.aspectRatio !== undefined ? { aspectRatio: raw.aspectRatio } : {}),
    ...(raw.productionScope !== undefined ? { productionScope: raw.productionScope } : {}),
    logline: raw.logline,
    synopsis: raw.synopsis,
    ...(raw.coreConflict !== undefined ? { coreConflict: raw.coreConflict } : {}),
    ...(raw.relationshipArc !== undefined ? { relationshipArc: raw.relationshipArc } : {}),
    ...(raw.worldRules !== undefined ? { worldRules: raw.worldRules } : {}),
    summaryStatus: raw.summaryStatus,
  };
}

function assertUniqueStableIds(label: string, ids: unknown[]) {
  const values = new Set<string>();
  for (const id of ids) {
    if (typeof id !== "string" || !id.trim() || values.has(id)) {
      throw new ProjectWorkspaceError("invalid_index", `${label} 必须存在且保持唯一。`);
    }
    values.add(id);
  }
}

function publicProductionSchedule(raw: ProductionScheduleReadModel | undefined): ProductionScheduleReadModel | undefined {
  if (!raw) return undefined;
  if (typeof raw.title !== "string" || !raw.title.trim()
    || typeof raw.timezone !== "string" || !raw.timezone.trim()
    || !Array.isArray(raw.phases) || raw.phases.length === 0) {
    throw new ProjectWorkspaceError("invalid_index", "排期计划必须包含标题、时区和至少一个阶段。");
  }
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: raw.timezone }).format();
  } catch {
    throw new ProjectWorkspaceError("invalid_index", `排期计划时区 ${raw.timezone} 无效。`);
  }
  assertUniqueStableIds("schedule phase id", raw.phases.map((phase) => phase.id));
  const isoDatePattern = /^\d{4}-\d{2}-\d{2}$/;
  for (const phase of raw.phases) {
    if (!isoDatePattern.test(phase.startDate) || !isoDatePattern.test(phase.endDate) || phase.startDate > phase.endDate
      || typeof phase.title !== "string" || !phase.title.trim()
      || !Array.isArray(phase.items) || phase.items.length === 0
      || phase.items.some((item) => typeof item !== "string" || !item.trim())) {
      throw new ProjectWorkspaceError("invalid_index", `排期阶段 ${phase.id} 的日期或内容无效。`);
    }
  }
  return {
    title: raw.title,
    timezone: raw.timezone,
    phases: raw.phases.map((phase) => ({ ...phase, items: [...phase.items] })),
  };
}

function publicVerification(raw: RawAssetBinding["verification"]): StoryAssetLink["verification"] | undefined {
  if (!raw) return undefined;
  return {
    ...(typeof raw.kind === "string" ? { kind: raw.kind } : {}),
    ...(typeof raw.verifiedAt === "string" ? { verifiedAt: raw.verifiedAt } : {}),
  };
}

const fullUnitIdPattern = /\b(EP\d{2}-(?:S\d+|T\d+|KLING\d+)-U\d+[A-Z]?)\b/i;
const localShotTokenPattern = /(?:^|[-_/])(U\d+[A-Z]?)(?=[-_.]|$)/i;
const specialUnitPattern = /(?:^|[-_/])(KLING\d+|T\d+)(?=[-_.]|$)/i;

function canonicalUnitId(subject?: RawSubject, pathOrName?: string): string | undefined {
  const explicit = subject?.unitId?.trim() || subject?.shotId?.trim();
  if (explicit) return explicit.toUpperCase();
  const matched = pathOrName?.match(fullUnitIdPattern)?.[1];
  return matched ? matched.toUpperCase() : undefined;
}

function sceneLocalShotToken(pathOrName?: string): string | undefined {
  if (!pathOrName || specialUnitPattern.test(pathOrName)) return undefined;
  const matched = pathOrName.match(localShotTokenPattern)?.[1];
  return matched ? matched.toUpperCase() : undefined;
}

function resolutionTagFor(asset: RawAssetBinding): string | undefined {
  if (typeof asset.resolution === "string" && asset.resolution.trim()) {
    return asset.resolution.trim();
  }
  if (typeof asset.height === "number" && asset.height > 0) {
    if (asset.height >= 2160) return "4K";
    if (asset.height >= 1080) return "1080p";
    if (asset.height >= 720) return "720p";
    if (asset.height >= 480) return "480p";
    if (typeof asset.width === "number" && asset.width > 0) return `${asset.width}×${asset.height}`;
  }
  return undefined;
}

function resolutionRank(resolution?: string): number {
  const normalized = resolution?.toLowerCase() ?? "";
  if (normalized.includes("4k") || normalized.includes("2160")) return 4;
  if (normalized.includes("1080")) return 3;
  if (normalized.includes("720")) return 2;
  if (normalized.includes("480")) return 1;
  return 0;
}

function compareLinkedVideos(left: StoryAssetLink, right: StoryAssetLink): number {
  const leftAccepted = left.status === "ACCEPTED" ? 1 : 0;
  const rightAccepted = right.status === "ACCEPTED" ? 1 : 0;
  if (leftAccepted !== rightAccepted) return rightAccepted - leftAccepted;
  const rankDiff = resolutionRank(right.resolution) - resolutionRank(left.resolution);
  if (rankDiff !== 0) return rankDiff;
  const timeDiff = (right.updatedAt ?? "").localeCompare(left.updatedAt ?? "");
  if (timeDiff !== 0) return timeDiff;
  return left.assetId.localeCompare(right.assetId);
}

async function walkFiles(directory: string): Promise<string[]> {
  const entries = await readdir(directory, { withFileTypes: true });
  const nested = await Promise.all(entries
    .filter((entry) => !entry.name.startsWith(".") && !entry.isSymbolicLink())
    .map(async (entry) => {
      const path = resolve(directory, entry.name);
      return entry.isDirectory() ? walkFiles(path) : [path];
    }));
  return nested.flat();
}

const SHA256_CACHE_PATH = join(tmpdir(), "drama-material-center-sha256-cache.v1.json");
const MAX_PERSISTENT_DIGEST_ENTRIES = 50_000;
const RESOLVED_TMP_DIR = resolve(tmpdir());
const PERSISTENT_DIGESTS = new Map<string, { fingerprint: string; digest: string }>();
let persistentDigestsLoadPromise: Promise<void> | undefined;
let persistentDigestsFlushTimer: ReturnType<typeof setTimeout> | undefined;
let persistentDigestsDirty = false;
const PARSED_INDEX_CACHE = new Map<string, { fingerprint: string; value: unknown }>();
const MAX_PARSED_INDEX_ENTRIES = 64;

function statFingerprint(stat: BigIntStats) {
  return `${stat.dev}:${stat.ino}:${stat.size}:${stat.mtimeNs}:${stat.ctimeNs}`;
}

function isInsideTmpdir(targetPath: string) {
  const normalized = resolve(targetPath);
  return normalized === RESOLVED_TMP_DIR
    || normalized.startsWith(`${RESOLVED_TMP_DIR}${sep}`)
    || normalized.startsWith(`/private${RESOLVED_TMP_DIR}${sep}`);
}

async function ensurePersistentDigestsLoaded() {
  if (!persistentDigestsLoadPromise) {
    persistentDigestsLoadPromise = (async () => {
      try {
        const raw = await readFile(SHA256_CACHE_PATH, "utf8");
        const parsed = JSON.parse(raw) as { version?: number; entries?: Record<string, { fingerprint?: string; digest?: string }> };
        if (parsed?.version !== 1 || !parsed.entries || typeof parsed.entries !== "object") return;
        for (const [filePath, entry] of Object.entries(parsed.entries)) {
          if (entry && typeof entry.fingerprint === "string" && typeof entry.digest === "string") {
            PERSISTENT_DIGESTS.set(filePath, { fingerprint: entry.fingerprint, digest: entry.digest });
          }
        }
      } catch {
        // Missing or unreadable cache file is harmless; it will be rebuilt lazily.
      }
    })();
  }
  await persistentDigestsLoadPromise;
}

function schedulePersistentDigestsFlush() {
  persistentDigestsDirty = true;
  if (persistentDigestsFlushTimer) return;
  persistentDigestsFlushTimer = setTimeout(() => {
    persistentDigestsFlushTimer = undefined;
    if (!persistentDigestsDirty) return;
    persistentDigestsDirty = false;
    const entries: Record<string, { fingerprint: string; digest: string }> = {};
    for (const [filePath, entry] of PERSISTENT_DIGESTS.entries()) {
      entries[filePath] = entry;
    }
    const payload = JSON.stringify({ version: 1, entries });
    const tempPath = `${SHA256_CACHE_PATH}.${process.pid}.${randomUUID()}.tmp`;
    void writeFile(tempPath, payload, "utf8")
      .then(() => rename(tempPath, SHA256_CACHE_PATH))
      .catch(() => rm(tempPath, { force: true }).catch(() => undefined));
  }, 600);
  persistentDigestsFlushTimer.unref();
}

async function mapWithConcurrency<T, R>(
  items: readonly T[],
  concurrency: number,
  worker: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  if (!items.length) return [];
  const results = new Array<R>(items.length);
  let cursor = 0;
  const limit = Math.min(concurrency, items.length);
  await Promise.all(Array.from({ length: limit }, async () => {
    while (true) {
      const index = cursor;
      cursor += 1;
      if (index >= items.length) return;
      results[index] = await worker(items[index]!, index);
    }
  }));
  return results;
}

function pushGrouped<K, V>(map: Map<K, V[]>, key: K, value: V) {
  const bucket = map.get(key);
  if (bucket) bucket.push(value);
  else map.set(key, [value]);
}

async function readJson<T>(path: string): Promise<T> {
  return JSON.parse(await readFile(path, "utf8")) as T;
}

async function readProjectIndex<T>(workspaceRoot: string, projectId: string, fileName: string): Promise<T> {
  const projectRoot = await realpath(join(workspaceRoot, projectId));
  const candidate = join(projectRoot, "production", fileName);
  try {
    const fileStat = await lstat(candidate, { bigint: true });
    const resolvedCandidate = await realpath(candidate);
    if (!fileStat.isFile() || fileStat.isSymbolicLink() || !resolvedCandidate.startsWith(`${projectRoot}${sep}`)) {
      throw new ProjectWorkspaceError("invalid_path", "剧本业务索引路径超出了当前项目。");
    }
    const fingerprint = statFingerprint(fileStat);
    const cached = PARSED_INDEX_CACHE.get(resolvedCandidate);
    if (cached?.fingerprint === fingerprint) {
      return cached.value as T;
    }
    const parsed = await readJson<T>(resolvedCandidate);
    PARSED_INDEX_CACHE.set(resolvedCandidate, { fingerprint, value: parsed });
    if (PARSED_INDEX_CACHE.size > MAX_PARSED_INDEX_ENTRIES) {
      PARSED_INDEX_CACHE.delete(PARSED_INDEX_CACHE.keys().next().value!);
    }
    return parsed;
  } catch (error) {
    if (error instanceof ProjectWorkspaceError) throw error;
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      throw new ProjectWorkspaceError("material_not_found", "项目还没有剧本业务索引。");
    }
    throw error;
  }
}

type CheckOutcome<T> = { ok: true; value: T } | { ok: false; error: unknown };

export function createProjectStoryCatalog(workspaceRoot: string) {
  const workspace = createProjectWorkspace(workspaceRoot);
  // Cache bytes' digests, not binding decisions. Paths and current index hashes
  // are still validated on every request, including after a file is replaced.
  const digests = new Map<string, { fingerprint: string; digest: Promise<string> }>();
  const inFlightStories = new Map<string, Promise<ProjectStoryReadModel>>();

  async function verifiedDigest(path: string, initialStat?: BigIntStats) {
    await ensurePersistentDigestsLoaded();
    const stat = initialStat ?? await lstat(path, { bigint: true });
    const fingerprint = statFingerprint(stat);
    const cached = digests.get(path);
    if (cached?.fingerprint === fingerprint) return cached.digest;
    const persisted = PERSISTENT_DIGESTS.get(path);
    if (persisted?.fingerprint === fingerprint) {
      digests.set(path, { fingerprint, digest: Promise.resolve(persisted.digest) });
      if (digests.size > 10000) digests.delete(digests.keys().next().value!);
      return persisted.digest;
    }
    const digest = (async () => {
      const result = await sha256File(path);
      const after = await lstat(path, { bigint: true });
      if (statFingerprint(after) !== fingerprint) {
        throw new ProjectWorkspaceError("invalid_index", "素材在校验期间发生变化，请重试。");
      }
      if (!isInsideTmpdir(path)) {
        PERSISTENT_DIGESTS.set(path, { fingerprint, digest: result });
        if (PERSISTENT_DIGESTS.size > MAX_PERSISTENT_DIGEST_ENTRIES) {
          PERSISTENT_DIGESTS.delete(PERSISTENT_DIGESTS.keys().next().value!);
        }
        schedulePersistentDigestsFlush();
      }
      return result;
    })();
    const entry = { fingerprint, digest };
    digests.set(path, entry);
    if (digests.size > 10000) digests.delete(digests.keys().next().value!);
    try {
      return await digest;
    } catch (error) {
      if (digests.get(path) === entry) digests.delete(path);
      throw error;
    }
  }

  function createStrictFileResolver(projectId: string, libraryRoot: string, resolvedLibraryRoot: string | undefined) {
    const dirChecks = new Map<string, Promise<CheckOutcome<void>>>();
    const fileChecks = new Map<string, Promise<CheckOutcome<{ resolvedPath: string; updatedAt: string; stat: BigIntStats }>>>();

    function checkDirectory(dirPath: string): Promise<CheckOutcome<void>> {
      const existing = dirChecks.get(dirPath);
      if (existing) return existing;
      const check = (async (): Promise<CheckOutcome<void>> => {
        try {
          const entryStat = await lstat(dirPath);
          if (entryStat.isSymbolicLink()) {
            return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定不能经过符号链接。") };
          }
          if (!entryStat.isDirectory()) {
            return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定必须指向普通文件。") };
          }
          return { ok: true, value: undefined };
        } catch (error) {
          const code = (error as NodeJS.ErrnoException).code;
          if (code === "ENOENT") {
            return { ok: false, error: new ProjectWorkspaceError("material_not_found", "素材不存在。") };
          }
          if (code === "ENOTDIR") {
            return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定必须指向普通文件。") };
          }
          return { ok: false, error };
        }
      })();
      dirChecks.set(dirPath, check);
      return check;
    }

    return async function resolveStrictMaterialFile(materialPath: string) {
      const rawSegments = materialPath.split("/");
      if (!materialPath || isAbsolute(materialPath) || materialPath.includes("\\")
        || rawSegments.some((segment) => !segment || segment === "." || segment === ".." || segment.startsWith("."))) {
        throw new ProjectWorkspaceError("invalid_path", "素材绑定必须使用不含隐藏段或路径跳转的相对路径。");
      }
      if (!resolvedLibraryRoot) {
        throw new ProjectWorkspaceError("invalid_path", "素材库必须是项目内的普通目录。");
      }

      const candidate = resolve(libraryRoot, materialPath);
      const relativeCandidate = relative(libraryRoot, candidate);
      if (!relativeCandidate || relativeCandidate.startsWith(`..${sep}`) || isAbsolute(relativeCandidate)) {
        throw new ProjectWorkspaceError("invalid_path", "素材绑定必须指向项目素材库内的普通文件。");
      }

      let pending = fileChecks.get(relativeCandidate);
      if (!pending) {
        pending = (async (): Promise<CheckOutcome<{ resolvedPath: string; updatedAt: string; stat: BigIntStats }>> => {
          const segments = relativeCandidate.split(sep);
          let cursor = libraryRoot;
          for (let index = 0; index < segments.length - 1; index += 1) {
            cursor = join(cursor, segments[index]!);
            const outcome = await checkDirectory(cursor);
            if (!outcome.ok) return outcome;
          }
          cursor = join(cursor, segments[segments.length - 1]!);
          try {
            const entryStat = await lstat(cursor, { bigint: true });
            if (entryStat.isSymbolicLink()) {
              return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定不能经过符号链接。") };
            }
            if (!entryStat.isFile()) {
              return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定必须指向普通文件。") };
            }
            const resolvedPath = join(resolvedLibraryRoot, relativeCandidate);
            if (!resolvedPath.startsWith(`${resolvedLibraryRoot}${sep}`)) {
              return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材路径超出了当前项目。") };
            }
            return {
              ok: true,
              value: {
                resolvedPath,
                updatedAt: entryStat.mtime.toISOString(),
                stat: entryStat,
              },
            };
          } catch (error) {
            const code = (error as NodeJS.ErrnoException).code;
            if (code === "ENOENT") {
              return { ok: false, error: new ProjectWorkspaceError("material_not_found", `项目 ${projectId} 中素材不存在。`) };
            }
            if (code === "ENOTDIR") {
              return { ok: false, error: new ProjectWorkspaceError("invalid_path", "素材绑定必须指向普通文件。") };
            }
            return { ok: false, error };
          }
        })();
        fileChecks.set(relativeCandidate, pending);
      }

      const outcome = await pending;
      if (!outcome.ok) throw outcome.error;
      return outcome.value;
    };
  }

  async function assetLink(
    projectId: string,
    asset: RawAssetBinding,
    assetProblems: Map<string, AssetProblem>,
    resolveStrictMaterialFile: (materialPath: string) => Promise<{ resolvedPath: string; updatedAt: string; stat: BigIntStats }>,
  ): Promise<StoryAssetLink> {
    let url: string | undefined;
    let updatedAt: string | undefined;
    let safePath = asset.path;
    const verification = publicVerification(asset.verification);
    const expectedSha256 = asset.sha256?.toLowerCase();
    if (expectedSha256 !== undefined && !/^[a-f0-9]{64}$/.test(expectedSha256)) {
      throw new ProjectWorkspaceError("invalid_index", `素材 ${asset.assetId} 的 sha256 格式无效。`);
    }
    try {
      const resolvedFile = await resolveStrictMaterialFile(asset.path);
      url = `/api/projects/${encodeURIComponent(projectId)}/file?path=${encodeURIComponent(asset.path)}`;
      updatedAt = resolvedFile.updatedAt;
      if (expectedSha256 !== undefined && await verifiedDigest(resolvedFile.resolvedPath, resolvedFile.stat) !== expectedSha256) {
        assetProblems.set(asset.assetId, "HASH_MISMATCH");
      }
    } catch (error) {
      if (!(error instanceof ProjectWorkspaceError)) throw error;
      if (error.code === "invalid_index") throw error;
      const problem = error.code === "invalid_path" || isAbsolute(asset.path) ? "INVALID_PATH" : "MISSING_FILE";
      assetProblems.set(asset.assetId, problem);
      if (problem === "INVALID_PATH") safePath = "[已拒绝的不安全路径]";
    }
    const bindingState = asset.bindingState
      ?? (assetProblems.get(asset.assetId) === "HASH_MISMATCH" ? "CONFLICT" : undefined);
    const status = isDiscardedStatus(asset.status)
      ? asset.status
      : assetProblems.has(asset.assetId) ? "BLOCKED" : asset.status;
    const unitId = canonicalUnitId(asset.subject, asset.path);
    const note = typeof asset.note === "string" && asset.note.trim()
      ? asset.note.trim()
      : typeof asset.notes === "string" && asset.notes.trim()
        ? asset.notes.trim()
        : undefined;
    const durationSeconds = typeof asset.durationSeconds === "number" && Number.isFinite(asset.durationSeconds) && asset.durationSeconds > 0
      ? asset.durationSeconds
      : undefined;
    const resolution = resolutionTagFor(asset);
    return {
      assetId: asset.assetId,
      materialType: asset.materialType,
      path: safePath,
      name: basename(asset.path),
      kind: kindForMaterialType(asset.materialType),
      ...(url ? { url } : {}),
      ...(updatedAt ? { updatedAt } : {}),
      status,
      legacyPath: asset.legacyPath === true,
      ...(bindingState ? { bindingState } : {}),
      ...(verification ? { verification } : {}),
      ...(unitId ? { unitId } : {}),
      ...(note ? { note } : {}),
      ...(durationSeconds !== undefined ? { durationSeconds } : {}),
      ...(resolution ? { resolution } : {}),
    };
  }

  async function computeProjectStory(projectId: string, selection?: { episodeId?: string }): Promise<ProjectStoryReadModel> {
    const project = (await workspace.listProjects()).find((candidate) => candidate.id === projectId);
    if (!project) throw new ProjectWorkspaceError("project_not_found", "项目不存在。");

    const libraryRootPath = resolve(workspaceRoot, projectId, "library");
    const [storyIndex, assetIndex, resolvedLibraryRoot] = await Promise.all([
      readProjectIndex<RawStoryIndex>(workspaceRoot, projectId, "story-index.v1.json"),
      readProjectIndex<RawAssetIndex>(workspaceRoot, projectId, "asset-bindings.v1.json"),
      (async () => {
        try {
          const libraryStat = await lstat(libraryRootPath);
          if (!libraryStat.isDirectory() || libraryStat.isSymbolicLink()) return undefined;
          return await realpath(libraryRootPath);
        } catch {
          return undefined;
        }
      })(),
    ]);
    if (storyIndex.schemaVersion !== 1 || assetIndex.schemaVersion !== 1) {
      throw new Error("项目剧本索引版本不受支持。");
    }

    const rawAssets = assetIndex.assets ?? [];
    const requirements = storyIndex.requirements ?? [];
    const rawCharacters = storyIndex.characters ?? [];
    const rawLocations = storyIndex.locations ?? [];
    const rawEpisodes = storyIndex.episodes ?? [];
    assertUniqueStableIds("assetId", rawAssets.map((asset) => asset.assetId));
    assertUniqueStableIds("requirement id", requirements.map((requirement) => requirement.id));
    assertUniqueStableIds("character id", rawCharacters.map((character) => character.id));
    assertUniqueStableIds("location id", rawLocations.map((location) => location.id));
    assertUniqueStableIds("episode id", rawEpisodes.map((episode) => episode.id));
    assertUniqueStableIds("scene id", rawEpisodes.flatMap((episode) => (episode.scenes ?? []).map((scene) => scene.id)));
    const productionSchedule = publicProductionSchedule(storyIndex.productionSchedule);
    const episodeIds = new Set(rawEpisodes.map((episode) => episode.id));
    for (const episode of rawEpisodes) {
      if (episode.productionPreparation && episode.productionPreparation.status !== "AWAITING_PRODUCTION") {
        throw new ProjectWorkspaceError("invalid_index", `分集 ${episode.id} 的准备状态无效。`);
      }
      if (episode.productionCompletion && episode.productionCompletion.status !== "USER_CONFIRMED_COMPLETE") {
        throw new ProjectWorkspaceError("invalid_index", `分集 ${episode.id} 的完成确认状态无效。`);
      }
    }
    for (const asset of rawAssets) {
      assertUniqueStableIds("asset subject episode id", asset.subject?.episodeIds ?? []);
      for (const episodeId of asset.subject?.episodeIds ?? []) {
        if (!episodeIds.has(episodeId)) {
          throw new ProjectWorkspaceError("invalid_index", `素材 ${asset.assetId} 绑定了不存在的分集 ${episodeId}。`);
        }
      }
    }
    for (const character of rawCharacters) {
      assertUniqueStableIds("look id", (character.looks ?? []).map((look) => look.id));
    }
    const canonicalLocationIdByAlias = new Map(rawLocations.map((location) => [location.id, location.id] as const));
    for (const location of rawLocations) {
      assertUniqueStableIds("location alias id", location.aliasLocationIds ?? []);
      for (const aliasLocationId of location.aliasLocationIds ?? []) {
        const existing = canonicalLocationIdByAlias.get(aliasLocationId);
        if (existing && existing !== location.id) {
          throw new ProjectWorkspaceError("invalid_index", `地点别名 ${aliasLocationId} 同时指向多个地点家族。`);
        }
        canonicalLocationIdByAlias.set(aliasLocationId, location.id);
      }
    }
    const canonicalLocationId = (locationId: string) => canonicalLocationIdByAlias.get(locationId) ?? locationId;

    const resolveStrictMaterialFile = createStrictFileResolver(projectId, libraryRootPath, resolvedLibraryRoot);
    const linkedAssets = new Map<string, StoryAssetLink>();
    const assetProblems = new Map<string, AssetProblem>();
    const rawDocuments = [
      ...(storyIndex.sourceBindings ?? []).map((binding, index) => ({ binding, assetId: `SOURCE:${index + 1}` })),
      ...(storyIndex.documentBindings ?? []).map((binding, index) => ({ binding, assetId: `DOCUMENT:${index + 1}` })),
    ];
    const linkedDocuments = new Map<string, StoryAssetLink>();

    // Validate assets, documents, and scan library directory concurrently with bounded worker pools.
    const libraryScanPromise = (async () => {
      const scanRoot = resolvedLibraryRoot ?? await workspace.resolveMaterialPath(projectId);
      return { scanRoot, files: await walkFiles(scanRoot) };
    })();

    await mapWithConcurrency(rawAssets, 32, async (asset) => {
      linkedAssets.set(asset.assetId, await assetLink(projectId, asset, assetProblems, resolveStrictMaterialFile));
    });
    await mapWithConcurrency(rawDocuments, 32, async ({ binding, assetId }) => {
      const documentAsset: RawAssetBinding = {
        assetId,
        materialType: binding.materialType,
        path: binding.path,
        role: binding.materialType,
        subject: binding.subject,
        status: binding.decisionStatus ?? "DRAFT",
        sha256: binding.sha256,
        legacyPath: binding.legacyPath,
      };
      linkedDocuments.set(assetId, await assetLink(projectId, documentAsset, assetProblems, resolveStrictMaterialFile));
    });

    const currentMilestoneId = storyIndex.currentMilestone?.id;
    const currentMilestoneEpisodeIds = new Set(storyIndex.currentMilestone?.episodeIds ?? []);
    const episodeIdBySceneId = new Map<string, string>();
    const characterAppearancesByCharId = new Map<string, Array<{ episodeId: string; sceneId: string }>>();
    const locationAppearancesByLocId = new Map<string, Array<{ episodeId: string; sceneId: string }>>();
    for (const episode of rawEpisodes) {
      for (const scene of episode.scenes ?? []) {
        episodeIdBySceneId.set(scene.id, episode.id);
        if (scene.locationId) {
          pushGrouped(locationAppearancesByLocId, canonicalLocationId(scene.locationId), { episodeId: episode.id, sceneId: scene.id });
        }
        if (scene.cast?.length) {
          const seenCharIds = new Set<string>();
          for (const member of scene.cast) {
            if (!seenCharIds.has(member.characterId)) {
              seenCharIds.add(member.characterId);
              pushGrouped(characterAppearancesByCharId, member.characterId, { episodeId: episode.id, sceneId: scene.id });
            }
          }
        }
      }
    }

    // Pre-build O(1) indexes over assets, characters, requirements, and documents.
    const rawCharacterById = new Map(rawCharacters.map((character) => [character.id, character] as const));
    const rawAssetById = new Map<string, RawAssetBinding>();
    const rawAssetsByRole = new Map<string, RawAssetBinding[]>();
    const charStandardAssetsByCharLook = new Map<string, RawAssetBinding[]>();
    const voiceAssetsByCharId = new Map<string, RawAssetBinding[]>();
    const sceneImagesByLocId = new Map<string, RawAssetBinding[]>();
    const ambientAudioByLocId = new Map<string, RawAssetBinding[]>();
    const propStandardAssetsByPropId = new Map<string, RawAssetBinding[]>();
    const assetsBySceneId = new Map<string, RawAssetBinding[]>();
    const episodeLevelAssetsByEpId = new Map<string, RawAssetBinding[]>();
    const usableShotAssetsByEpId = new Map<string, RawAssetBinding[]>();
    const usableFinalAssetsByEpId = new Map<string, RawAssetBinding[]>();
    const registeredPaths = new Set<string>();

    for (const asset of rawAssets) {
      rawAssetById.set(asset.assetId, asset);
      registeredPaths.add(asset.path);
      pushGrouped(rawAssetsByRole, asset.role, asset);

      const subject = asset.subject;
      if (asset.materialType === "image.character" && asset.role === "character-standard" && subject?.characterId && subject.lookId) {
        pushGrouped(charStandardAssetsByCharLook, `${subject.characterId}\0${subject.lookId}`, asset);
      } else if (asset.materialType === "audio.voice" && subject?.characterId) {
        pushGrouped(voiceAssetsByCharId, subject.characterId, asset);
      } else if (asset.materialType === "image.scene" && subject?.locationId) {
        pushGrouped(sceneImagesByLocId, subject.locationId, asset);
      } else if (asset.materialType === "audio.ambient" && subject?.locationId) {
        pushGrouped(ambientAudioByLocId, subject.locationId, asset);
      } else if (asset.materialType === "image.prop" && asset.role === "prop-standard" && subject?.propId) {
        pushGrouped(propStandardAssetsByPropId, subject.propId, asset);
      }

      if (subject?.sceneId) {
        pushGrouped(assetsBySceneId, subject.sceneId, asset);
      } else if (subject?.episodeId) {
        pushGrouped(episodeLevelAssetsByEpId, subject.episodeId, asset);
      }

      if (asset.materialType === "video.shot" || asset.materialType === "video.final") {
        const linked = linkedAssets.get(asset.assetId);
        const boundEpisodeId = subject?.episodeId ?? (subject?.sceneId ? episodeIdBySceneId.get(subject.sceneId) : undefined);
        if (boundEpisodeId
          && Boolean(linked?.url)
          && !linked?.bindingState
          && !["BLOCKED", "REFERENCE"].includes(linked?.status ?? "")
          && !isDiscardedStatus(linked?.status ?? "")) {
          if (asset.materialType === "video.shot") pushGrouped(usableShotAssetsByEpId, boundEpisodeId, asset);
          else pushGrouped(usableFinalAssetsByEpId, boundEpisodeId, asset);
        }
      }
    }
    for (const { binding } of rawDocuments) registeredPaths.add(binding.path);

    const sortedAssets = (assets: RawAssetBinding[]) => (
      assets.length <= 1 ? assets : [...assets].sort((left, right) => left.assetId.localeCompare(right.assetId))
    );
    const sortedAssetsByRole = new Map<string, RawAssetBinding[]>();
    for (const [role, bucket] of rawAssetsByRole.entries()) {
      sortedAssetsByRole.set(role, sortedAssets(bucket));
    }

    const requirementById = new Map<string, RawRequirement>();
    const requirementsBySceneId = new Map<string, RawRequirement[]>();
    const requirementsByEpisodeId = new Map<string, RawRequirement[]>();
    const requirementsByCharacterId = new Map<string, RawRequirement[]>();
    const eligibleRequirementsByRole = new Map<string, RawRequirement[]>();
    for (const requirement of requirements) {
      requirementById.set(requirement.id, requirement);
      if (requirement.subject?.sceneId) pushGrouped(requirementsBySceneId, requirement.subject.sceneId, requirement);
      if (requirement.subject?.episodeId) pushGrouped(requirementsByEpisodeId, requirement.subject.episodeId, requirement);
      if (requirement.subject?.characterId) pushGrouped(requirementsByCharacterId, requirement.subject.characterId, requirement);
      if (requirement.required !== false && (!requirement.milestoneId || requirement.milestoneId === currentMilestoneId)) {
        pushGrouped(eligibleRequirementsByRole, requirement.role, requirement);
      }
    }

    const isReadyAsset = (asset: RawAssetBinding) => {
      const linked = linkedAssets.get(asset.assetId);
      return asset.status === "ACCEPTED" && Boolean(linked?.url) && !linked?.bindingState && !assetProblems.has(asset.assetId);
    };

    const evaluatedRequirementCache = new WeakMap<RawRequirement, StoryRequirementResult>();
    function evaluateRequirement(requirement: RawRequirement): StoryRequirementResult {
      const cached = evaluatedRequirementCache.get(requirement);
      if (cached) return cached;
      const result = computeRequirementEvaluation(requirement);
      evaluatedRequirementCache.set(requirement, result);
      return result;
    }

    function computeRequirementEvaluation(requirement: RawRequirement): StoryRequirementResult {
      const characterName = requirement.subject?.characterId
        ? rawCharacterById.get(requirement.subject.characterId)?.name
        : undefined;
      const label = requirement.label
        ?? (requirement.role === "voice-anchor" && characterName ? `${characterName}对白声音` : requirement.role);
      const requirementEpisodeId = requirement.subject?.episodeId
        ?? (requirement.subject?.sceneId ? episodeIdBySceneId.get(requirement.subject.sceneId) : undefined);
      const outsideCurrentMilestone = currentMilestoneEpisodeIds.size > 0
        && requirementEpisodeId !== undefined
        && !currentMilestoneEpisodeIds.has(requirementEpisodeId);
      if (requirement.required === false
        || (requirement.milestoneId && requirement.milestoneId !== currentMilestoneId)
        || outsideCurrentMilestone) {
        return {
          id: requirement.id,
          label,
          role: requirement.role,
          status: "NOT_DUE",
          reason: "不属于当前里程碑。",
        };
      }

      const explicitAssetIds = requirement.bindingAssetIds ?? [];
      const usesExplicitBindings = explicitAssetIds.length > 0;
      const explicitlyBound = explicitAssetIds
        .map((assetId) => rawAssetById.get(assetId))
        .filter((asset): asset is RawAssetBinding => Boolean(asset));
      const roleSortedCandidates = sortedAssetsByRole.get(requirement.role) ?? [];
      const candidates = usesExplicitBindings
        ? explicitlyBound
        : roleSortedCandidates.filter((asset) => subjectMatches(requirement, asset));
      if (!candidates.length) {
        return {
          id: requirement.id,
          label,
          role: requirement.role,
          status: usesExplicitBindings ? "BLOCKED" : "MISSING",
          reason: usesExplicitBindings ? "显式绑定的素材登记不存在。" : "没有可用绑定。",
          ...(usesExplicitBindings ? { reasonCode: "MISSING_FILE" as const } : {}),
        };
      }

      const resultBase = {
        id: requirement.id,
        label,
        role: requirement.role,
      };
      if (usesExplicitBindings && explicitlyBound.length !== explicitAssetIds.length) {
        return { ...resultBase, status: "BLOCKED", reason: "部分显式绑定的素材登记不存在。", reasonCode: "MISSING_FILE" };
      }
      const roleConflict = candidates.find((asset) => asset.role !== requirement.role);
      const subjectConflict = candidates.find((asset) => !subjectMatches(requirement, asset));
      const conflicting = roleConflict ?? subjectConflict;
      if (conflicting) {
        const asset = linkedAssets.get(conflicting.assetId);
        return { ...resultBase, ...(asset ? { asset } : {}), status: "BLOCKED", reason: "当前绑定与所需职责、人物、造型或场景主体不匹配。", reasonCode: "SUBJECT_CONFLICT" };
      }
      const bindingConflict = candidates.find((asset) => asset.bindingState);
      if (bindingConflict) {
        const asset = linkedAssets.get(bindingConflict.assetId);
        const suggested = roleSortedCandidates.find((candidate) =>
          candidate.assetId !== bindingConflict.assetId
          && subjectMatches(requirement, candidate)
          && isReadyAsset(candidate),
        );
        return {
          ...resultBase,
          ...(asset ? { asset } : {}),
          status: "BLOCKED",
          reason: bindingConflict.bindingState === "STALE_BINDING" ? "当前仍绑定旧素材，可改绑但不会自动替换。" : "当前绑定存在冲突。",
          reasonCode: bindingConflict.bindingState === "STALE_BINDING" ? "STALE_BINDING" : "STATUS_CONFLICT",
          ...(suggested ? { suggestedAsset: linkedAssets.get(suggested.assetId) } : {}),
        };
      }

      const orderedCandidates = usesExplicitBindings ? sortedAssets(candidates) : candidates;
      const accepted = orderedCandidates.find(isReadyAsset);
      if (accepted) {
        const asset = linkedAssets.get(accepted.assetId);
        return { ...resultBase, ...(asset ? { asset } : {}), status: "READY", reason: "绑定文件存在，职责匹配且已验收。" };
      }
      const unavailable = orderedCandidates.find((asset) => assetProblems.has(asset.assetId));
      if (unavailable) {
        const linked = linkedAssets.get(unavailable.assetId);
        const reasonCode = assetProblems.get(unavailable.assetId) ?? "MISSING_FILE";
        return {
          ...resultBase,
          ...(linked ? { asset: linked } : {}),
          status: "BLOCKED",
          reason: reasonCode === "INVALID_PATH"
            ? "绑定路径超出当前项目素材库，已拒绝。"
            : reasonCode === "HASH_MISMATCH"
              ? "绑定文件内容与登记的 SHA-256 不一致。"
              : "绑定文件缺失。",
          reasonCode,
        };
      }
      const rejected = orderedCandidates.find((asset) => isDiscardedStatus(asset.status));
      if (rejected) {
        const asset = linkedAssets.get(rejected.assetId);
        return { ...resultBase, ...(asset ? { asset } : {}), status: "BLOCKED", reason: `绑定素材状态为 ${rejected.status}。`, reasonCode: "STATUS_CONFLICT" };
      }
      const selected = orderedCandidates[0]!;
      const linked = linkedAssets.get(selected.assetId);
      return { ...resultBase, ...(linked ? { asset: linked } : {}), status: "IN_PROGRESS", reason: `已有素材，当前状态为 ${selected.status}。` };
    }

    function matchingRequirement(role: string, subject: RawSubject, sceneId: string, episodeId: string) {
      const bucket = eligibleRequirementsByRole.get(role);
      if (!bucket?.length) return undefined;
      const keys = subjectKeysByRole[role]
        ?? (["characterId", "lookId", "episodeId", "sceneId", "locationId", "propId", "shotId"] satisfies Array<keyof RawSubject>);
      return bucket.find((candidate) =>
        (!candidate.subject?.sceneId || candidate.subject.sceneId === sceneId)
        && (!candidate.subject?.episodeId || candidate.subject.episodeId === episodeId)
        && keys.every((key) => candidate.subject?.[key] === subject[key]));
    }

    const sceneRequirementsCache = new Map<string, RawRequirement[]>();
    function rawRequirementsForScene(episodeId: string, scene: RawScene) {
      const cached = sceneRequirementsCache.get(scene.id);
      if (cached) return cached;
      const selected = new Map<string, RawRequirement>();
      for (const requirementId of scene.requirementIds ?? []) {
        const requirement = requirementById.get(requirementId);
        selected.set(requirementId, requirement ?? {
          id: requirementId,
          label: `缺失的需求登记 ${requirementId}`,
          role: "missing-requirement-registration",
          subject: { episodeId, sceneId: scene.id },
          bindingAssetIds: [`MISSING:${requirementId}`],
        });
      }
      for (const requirement of requirementsBySceneId.get(scene.id) ?? []) {
        selected.set(requirement.id, requirement);
      }

      const addExpected = (suffix: string, role: string, label: string, subject: RawSubject) => {
        const existing = matchingRequirement(role, subject, scene.id, episodeId);
        const requirement = existing ?? {
          id: `INFERRED:${scene.id}:${suffix}`,
          label,
          role,
          subject: { ...subject, episodeId, sceneId: scene.id },
          required: true,
        };
        selected.set(requirement.id, requirement);
      };

      if (scene.locationId) {
        const locationId = canonicalLocationId(scene.locationId);
        addExpected(`LOCATION:${locationId}`, "scene-master", `${scene.locationName ?? scene.locationId}场景母版`, { locationId });
      }
      for (const member of scene.cast ?? []) {
        const characterName = rawCharacterById.get(member.characterId)?.name ?? member.characterId;
        if (member.lookId) {
          addExpected(`LOOK:${member.characterId}:${member.lookId}`, "character-standard", `${characterName}本场造型`, {
            characterId: member.characterId,
            lookId: member.lookId,
          });
        } else {
          selected.set(`INFERRED:${scene.id}:LOOK:${member.characterId}:UNASSIGNED`, {
            id: `INFERRED:${scene.id}:LOOK:${member.characterId}:UNASSIGNED`,
            label: `${characterName}本场造型未指定`,
            role: "character-standard",
            subject: { episodeId, sceneId: scene.id, characterId: member.characterId, lookId: "UNASSIGNED" },
            required: true,
          });
        }
        if (member.speaks === true) {
          addExpected(`VOICE:${member.characterId}`, "voice-anchor", `${characterName}对白声音`, { characterId: member.characterId });
        }
      }
      for (const propId of scene.propIds ?? []) {
        addExpected(`PROP:${propId}`, "prop-standard", `${propId}关键道具`, { propId });
      }
      const list = [...selected.values()];
      sceneRequirementsCache.set(scene.id, list);
      return list;
    }

    function requirementsForScene(episodeId: string, scene: RawScene) {
      return rawRequirementsForScene(episodeId, scene).map(evaluateRequirement);
    }

    const allSceneRequirements = new Map<string, RawRequirement>();
    const sceneRequirementsByCharacterId = new Map<string, RawRequirement[]>();
    for (const episode of rawEpisodes) {
      for (const scene of episode.scenes ?? []) {
        for (const requirement of rawRequirementsForScene(episode.id, scene)) {
          if (!allSceneRequirements.has(requirement.id)) {
            allSceneRequirements.set(requirement.id, requirement);
            if (requirement.subject?.characterId) {
              pushGrouped(sceneRequirementsByCharacterId, requirement.subject.characterId, requirement);
            }
          }
        }
      }
    }

    const { scanRoot: libraryRoot, files: walkedFiles } = await libraryScanPromise;
    const unregisteredFiles = walkedFiles
      .map((filePath) => ({ filePath, path: relative(libraryRoot, filePath).split(sep).join("/") }))
      .filter(({ path }) => !registeredPaths.has(path));
    const unregisteredAssets: StoryAssetLink[] = (await mapWithConcurrency(unregisteredFiles, 32, async ({ filePath, path }) => ({
      path,
      updatedAt: (await lstat(filePath)).mtime.toISOString(),
    })))
      .sort((left, right) => left.path.localeCompare(right.path, "zh-CN", { numeric: true }))
      .map(({ path, updatedAt }) => ({
        assetId: `UNREGISTERED:${path}`,
        materialType: "unregistered",
        path,
        name: basename(path),
        kind: kindForPath(path),
        url: `/api/projects/${encodeURIComponent(projectId)}/file?path=${encodeURIComponent(path)}`,
        updatedAt,
        status: "UNREGISTERED",
        legacyPath: false,
      }));

    // Index usable shot videos so prompt.video cards can associate directly with their confirmed/generated clips.
    const shotVideosByPromptPath = new Map<string, StoryAssetLink[]>();
    const shotVideosByEpisodeUnit = new Map<string, StoryAssetLink[]>();
    const shotVideosBySceneToken = new Map<string, StoryAssetLink[]>();
    for (const [epId, shotAssets] of usableShotAssetsByEpId.entries()) {
      for (const rawVideo of shotAssets) {
        const videoLink = linkedAssets.get(rawVideo.assetId);
        if (!videoLink) continue;
        const promptSourceIds = [
          ...(rawVideo.sourcePromptAssetId ? [rawVideo.sourcePromptAssetId] : []),
          ...(rawVideo.sourceAssetIds ?? []),
        ];
        for (const sourceId of promptSourceIds) {
          const sourceAsset = rawAssetById.get(sourceId);
          if (sourceAsset?.materialType === "prompt.video") {
            pushGrouped(shotVideosByPromptPath, sourceAsset.path, videoLink);
          }
        }
        const unitId = canonicalUnitId(rawVideo.subject, rawVideo.path);
        if (unitId) {
          pushGrouped(shotVideosByEpisodeUnit, `${epId}\0${unitId}`, videoLink);
        }
        if (rawVideo.subject?.sceneId) {
          const localToken = sceneLocalShotToken(rawVideo.path);
          if (localToken && !specialUnitPattern.test(unitId ?? "")) {
            pushGrouped(shotVideosBySceneToken, `${rawVideo.subject.sceneId}\0${localToken}`, videoLink);
          }
        }
      }
    }

    function linkedVideosForPrompt(binding: RawDocumentBinding, link: StoryAssetLink): StoryAssetLink[] | undefined {
      if (binding.materialType !== "prompt.video") return undefined;
      const matched = new Map<string, StoryAssetLink>();
      for (const video of shotVideosByPromptPath.get(binding.path) ?? []) {
        matched.set(video.assetId, video);
      }
      const promptEpisodeId = binding.subject?.episodeId
        ?? (binding.subject?.sceneId ? episodeIdBySceneId.get(binding.subject.sceneId) : undefined);
      const promptUnitId = canonicalUnitId(binding.subject, binding.path);
      if (promptEpisodeId && promptUnitId) {
        for (const video of shotVideosByEpisodeUnit.get(`${promptEpisodeId}\0${promptUnitId}`) ?? []) {
          matched.set(video.assetId, video);
        }
      }
      if (matched.size === 0 && binding.subject?.sceneId && !specialUnitPattern.test(promptUnitId ?? "")) {
        const localToken = sceneLocalShotToken(binding.path);
        if (localToken) {
          for (const video of shotVideosBySceneToken.get(`${binding.subject.sceneId}\0${localToken}`) ?? []) {
            matched.set(video.assetId, video);
          }
        }
      }
      if (matched.size === 0) return undefined;
      return [...matched.values()].sort(compareLinkedVideos);
    }

    // Pre-index document bindings by scope and episode readiness in a single pass.
    const documentsByScopeKey = new Map<string, StoryAssetLink[]>();
    const scriptReadyEpisodeIds = new Set<string>();
    const storyboardReadyEpisodeIds = new Set<string>();
    const documentBindings = storyIndex.documentBindings ?? [];
    for (let index = 0; index < documentBindings.length; index += 1) {
      const binding = documentBindings[index]!;
      const rawLink = linkedDocuments.get(`DOCUMENT:${index + 1}`);
      const linkedVideos = rawLink ? linkedVideosForPrompt(binding, rawLink) : undefined;
      const link = rawLink && linkedVideos ? { ...rawLink, linkedVideos } : rawLink;
      if (link && rawLink && linkedVideos) {
        linkedDocuments.set(`DOCUMENT:${index + 1}`, link);
      }
      if (link && isCurrentStoryAsset(link)) {
        const scopeKey = binding.subject?.sceneId
          ? `scene:${binding.subject.sceneId}`
          : binding.subject?.episodeId
            ? `episode:${binding.subject.episodeId}`
            : binding.subject?.characterId
              ? `character:${binding.subject.characterId}`
              : binding.subject?.locationId
                ? `location:${binding.subject.locationId}`
                : "project:";
        pushGrouped(documentsByScopeKey, scopeKey, link);
      }
      const docEpisodeId = binding.subject?.episodeId;
      if (docEpisodeId
        && Boolean(link?.url)
        && !link?.bindingState
        && link?.status !== "BLOCKED"
        && !isDiscardedStatus(link?.status ?? "")) {
        if (binding.materialType === "story.episode-script" && link?.status === "ACCEPTED") {
          scriptReadyEpisodeIds.add(docEpisodeId);
        } else if (binding.materialType === "prompt.video" && !binding.subject?.sceneId && !binding.subject?.shotId) {
          storyboardReadyEpisodeIds.add(docEpisodeId);
        }
      }
    }

    function documentsFor(kind: "project" | "character" | "location" | "episode" | "scene", id?: string) {
      return documentsByScopeKey.get(`${kind}:${id ?? ""}`) ?? [];
    }

    function assetCollectionStatus(assets: StoryAssetLink[]): StoryObjectStatus {
      if (assets.some((asset) => asset.status === "ACCEPTED" && asset.url && !asset.bindingState)) return "READY";
      if (assets.some((asset) => asset.bindingState || !asset.url || isDiscardedStatus(asset.status))) return "BLOCKED";
      return assets.length ? "IN_PROGRESS" : "MISSING";
    }

    function preferredRawAsset(assets: RawAssetBinding[]) {
      const ordered = sortedAssets(assets).filter((asset) => asset.materialType !== "media.reference"
        && asset.status !== "REFERENCE"
        && !isDiscardedStatus(asset.status));
      return ordered.find(isReadyAsset)
        ?? ordered.find((asset) => linkedAssets.get(asset.assetId)?.url && !linkedAssets.get(asset.assetId)?.bindingState)
        ?? ordered[0];
    }

    function preferredAsset(assets: RawAssetBinding[]) {
      const selected = preferredRawAsset(assets);
      return selected ? linkedAssets.get(selected.assetId) : undefined;
    }

    function lookStatus(look: RawLook, assets: StoryAssetLink[]): StoryObjectStatus {
      const due = look.kind === "primary"
        || (look.kind === "story-required" && (!look.applicableEpisodeIds?.length || look.applicableEpisodeIds.some((episodeId) => currentMilestoneEpisodeIds.has(episodeId))));
      if (!due) return "NOT_DUE";
      return assetCollectionStatus(assets);
    }

    const characters: CharacterReadModel[] = rawCharacters.map((character) => {
      const appearances = characterAppearancesByCharId.get(character.id) ?? [];
      const hasExplicitCardImage = Boolean(character.cardImageAssetId);
      const defaultLookCardCandidates = !hasExplicitCardImage && character.defaultLookId
        ? (charStandardAssetsByCharLook.get(`${character.id}\0${character.defaultLookId}`) ?? [])
        : [];
      const rawCardImage = hasExplicitCardImage
        ? rawAssetById.get(character.cardImageAssetId!)
        : preferredRawAsset(defaultLookCardCandidates);
      const cardMatchesCharacter = Boolean(rawCardImage
        && rawCardImage.materialType === "image.character"
        && rawCardImage.role === "character-standard"
        && rawCardImage.subject?.characterId === character.id);
      const linkedCardImage = rawCardImage ? linkedAssets.get(rawCardImage.assetId) : undefined;
      const cardImageProblem = rawCardImage ? assetProblems.get(rawCardImage.assetId) : undefined;
      const rawVoiceAssets = voiceAssetsByCharId.get(character.id) ?? [];
      const voiceAssets = rawVoiceAssets
        .map((asset) => linkedAssets.get(asset.assetId))
        .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset));
      const selectedVoice = preferredAsset(rawVoiceAssets);
      const characterRequirements = new Map<string, RawRequirement>();
      for (const requirement of requirementsByCharacterId.get(character.id) ?? []) {
        characterRequirements.set(requirement.id, requirement);
      }
      for (const requirement of sceneRequirementsByCharacterId.get(character.id) ?? []) {
        characterRequirements.set(requirement.id, requirement);
      }
      const evaluatedCharacterRequirements = [...characterRequirements.values()].map(evaluateRequirement);
      const cardImageStatus: StoryObjectStatus = !rawCardImage
        ? hasExplicitCardImage ? "BLOCKED" : "MISSING"
        : !cardMatchesCharacter || linkedCardImage?.bindingState || !isCurrentStoryAsset(linkedCardImage) || !linkedCardImage.url
          ? "BLOCKED"
          : rawCardImage.status === "ACCEPTED"
            ? "READY"
            : "IN_PROGRESS";
      const cardImageReason = !rawCardImage
        ? hasExplicitCardImage
          ? "角色卡绑定的素材登记不存在。"
          : character.defaultLookId
            ? "默认主造型还没有人物标准图候选。"
            : "尚未设置角色卡图片或默认主造型。"
          : !cardMatchesCharacter
            ? "角色卡绑定与当前角色或人物图片职责不匹配。"
            : linkedCardImage?.bindingState
              ? cardImageProblem === "HASH_MISMATCH" ? "角色卡图片内容与登记的 SHA-256 不一致。" : "角色卡图片绑定存在冲突。"
              : rawCardImage.status === "REFERENCE"
                ? "角色卡图片仅为参考，不作为当前人物图。"
                : isDiscardedStatus(rawCardImage.status)
                  ? `角色卡图片状态为 ${rawCardImage.status}。`
                  : !linkedCardImage?.url
                    ? "角色卡图片路径不可用。"
                    : rawCardImage.status === "ACCEPTED"
                      ? hasExplicitCardImage ? "角色卡图片已验收。" : "已从默认主造型选择验收图片。"
                      : hasExplicitCardImage ? `角色卡图片状态为 ${rawCardImage.status}。` : `默认主造型候选状态为 ${rawCardImage.status}。`;
      return {
        id: character.id,
        name: character.name,
        kind: character.kind,
        storyRole: character.storyRole,
        oneLineSetting: character.oneLineSetting,
        personality: character.personality ?? [],
        biography: character.biography,
        ...(character.defaultLookId ? { defaultLookId: character.defaultLookId } : {}),
        ...(rawCardImage && cardMatchesCharacter && !linkedCardImage?.bindingState
          && isCurrentStoryAsset(linkedCardImage)
          ? { cardImage: linkedCardImage }
          : {}),
        cardImageStatus,
        cardImageReason,
        looks: (character.looks ?? []).map((look) => {
          const rawLookAssets = charStandardAssetsByCharLook.get(`${character.id}\0${look.id}`) ?? [];
          const assets = rawLookAssets
            .map((asset) => linkedAssets.get(asset.assetId))
            .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset));
          const selectedAsset = preferredAsset(rawLookAssets);
          return {
            id: look.id,
            name: look.name,
            kind: look.kind,
            applicableEpisodeIds: look.applicableEpisodeIds ?? [],
            assets,
            ...(selectedAsset ? { preferredAsset: selectedAsset } : {}),
            status: lookStatus(look, assets),
          };
        }),
        voiceAssets,
        ...(selectedVoice ? { preferredVoice: selectedVoice } : {}),
        episodeIds: [...new Set(appearances.map((appearance) => appearance.episodeId))],
        sceneCount: appearances.length,
        relatedFiles: documentsFor("character", character.id),
        requirements: evaluatedCharacterRequirements,
        completion: aggregateCompletion(evaluatedCharacterRequirements),
      };
    });

    const locationSeeds = new Map<string, RawLocation>();
    for (const location of rawLocations) locationSeeds.set(location.id, location);
    for (const episode of rawEpisodes) {
      for (const scene of episode.scenes ?? []) {
        if (!scene.locationId) continue;
        const locationId = canonicalLocationId(scene.locationId);
        if (locationSeeds.has(locationId)) continue;
        locationSeeds.set(locationId, {
          id: locationId,
          name: scene.locationName ?? scene.locationId,
        });
      }
    }
    for (const asset of rawAssets) {
      const locationId = asset.subject?.locationId ? canonicalLocationId(asset.subject.locationId) : undefined;
      if (locationId && !locationSeeds.has(locationId)) locationSeeds.set(locationId, { id: locationId, name: locationId });
    }
    for (const binding of documentBindings) {
      const locationId = binding.subject?.locationId ? canonicalLocationId(binding.subject.locationId) : undefined;
      if (locationId && !locationSeeds.has(locationId)) locationSeeds.set(locationId, { id: locationId, name: locationId });
    }

    const locations: LocationReadModel[] = [...locationSeeds.values()].map((location) => {
      const appearances = locationAppearancesByLocId.get(location.id) ?? [];
      const rawImages = sceneImagesByLocId.get(location.id) ?? [];
      const images = rawImages
        .map((asset) => linkedAssets.get(asset.assetId))
        .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset));
      const hasExplicitCardImage = Boolean(location.cardImageAssetId);
      const rawCardImage = hasExplicitCardImage
        ? rawAssetById.get(location.cardImageAssetId!)
        : preferredRawAsset(rawImages);
      const linkedCardImage = rawCardImage ? linkedAssets.get(rawCardImage.assetId) : undefined;
      const cardMatchesLocation = Boolean(rawCardImage
        && rawCardImage.materialType === "image.scene"
        && rawCardImage.subject?.locationId === location.id);
      const rawAmbientAudio = ambientAudioByLocId.get(location.id) ?? [];
      const ambientAudio = rawAmbientAudio
        .map((asset) => linkedAssets.get(asset.assetId))
        .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset));
      const selectedAmbientAudio = preferredAsset(rawAmbientAudio);
      const cardImageStatus: StoryObjectStatus = !rawCardImage
        ? hasExplicitCardImage ? "BLOCKED" : "MISSING"
        : !cardMatchesLocation || linkedCardImage?.bindingState || !linkedCardImage?.url
            || !isCurrentStoryAsset(linkedCardImage)
          ? "BLOCKED"
          : rawCardImage.status === "ACCEPTED" ? "READY" : "IN_PROGRESS";
      const cardImageReason = !rawCardImage
        ? hasExplicitCardImage ? "场景卡绑定的素材登记不存在。" : "尚未登记场景母版图片。"
        : !cardMatchesLocation
          ? "场景卡绑定与当前场景或场景图片职责不匹配。"
          : linkedCardImage?.bindingState
            ? "场景卡图片绑定存在冲突。"
            : rawCardImage.status === "REFERENCE"
              ? "场景卡图片仅为参考，不作为当前场景图。"
              : isDiscardedStatus(rawCardImage.status)
                ? `场景卡图片状态为 ${rawCardImage.status}。`
                : !linkedCardImage?.url
                  ? "场景卡图片路径不可用。"
                  : rawCardImage.status === "ACCEPTED" ? "场景母版图片已验收。" : `场景母版图片状态为 ${rawCardImage.status}。`;
      return {
        id: location.id,
        name: location.name,
        ...(location.oneLineSetting ? { oneLineSetting: location.oneLineSetting } : {}),
        ...(location.description ? { description: location.description } : {}),
        ...(rawCardImage && cardMatchesLocation && !linkedCardImage?.bindingState
          && isCurrentStoryAsset(linkedCardImage)
          ? { cardImage: linkedCardImage }
          : {}),
        cardImageStatus,
        cardImageReason,
        images,
        ambientAudio,
        ...(selectedAmbientAudio ? { preferredAmbientAudio: selectedAmbientAudio } : {}),
        relatedFiles: documentsFor("location", location.id),
        episodeIds: [...new Set(appearances.map((appearance) => appearance.episodeId))],
        sceneCount: appearances.length,
      };
    });

    const episodeRequirements = (episode: RawEpisode) => {
      const selected = new Map<string, RawRequirement>();
      for (const requirement of requirementsByEpisodeId.get(episode.id) ?? []) {
        selected.set(requirement.id, requirement);
      }
      for (const scene of episode.scenes ?? []) {
        for (const requirement of requirementsBySceneId.get(scene.id) ?? []) {
          selected.set(requirement.id, requirement);
        }
        for (const requirement of rawRequirementsForScene(episode.id, scene)) {
          selected.set(requirement.id, requirement);
        }
      }
      return [...selected.values()];
    };
    const episodes: EpisodeSummaryReadModel[] = rawEpisodes.map((episode) => {
      const evaluated = episodeRequirements(episode).map(evaluateRequirement);
      return {
        id: episode.id,
        title: episode.title,
        summary: episode.summary,
        summaryStatus: episode.summaryStatus ?? "DRAFT_SUMMARY",
        sceneCount: episode.scenes?.length ?? 0,
        characterIds: [...new Set((episode.scenes ?? []).flatMap((scene) => scene.cast?.map((member) => member.characterId) ?? []))],
        locationIds: [...new Set((episode.scenes ?? []).flatMap((scene) => scene.locationId ? [canonicalLocationId(scene.locationId)] : []))],
        requirements: evaluated,
        completion: aggregateCompletion(evaluated),
      };
    });
    const projectRequirements = new Map<string, RawRequirement>();
    for (const requirement of requirements) projectRequirements.set(requirement.id, requirement);
    for (const requirement of allSceneRequirements.values()) projectRequirements.set(requirement.id, requirement);
    const currentMilestoneCompletion = aggregateCompletion([...projectRequirements.values()].map(evaluateRequirement));

    const productionEpisodes = rawEpisodes.map((rawEpisode) => {
      const scriptReady = scriptReadyEpisodeIds.has(rawEpisode.id);
      const storyboardReady = storyboardReadyEpisodeIds.has(rawEpisode.id);
      const shotAssets = usableShotAssetsByEpId.get(rawEpisode.id) ?? [];
      const finalAssets = usableFinalAssetsByEpId.get(rawEpisode.id) ?? [];
      const humanReviewedFinalAsset = finalAssets.find((asset) => {
        const linked = linkedAssets.get(asset.assetId);
        return asset.status === "ACCEPTED" && linked?.verification?.kind === "human-playback";
      });
      const finalAccepted = Boolean(humanReviewedFinalAsset);
      const userConfirmedComplete = rawEpisode.productionCompletion?.status === "USER_CONFIRMED_COMPLETE";
      const completionEvidence = humanReviewedFinalAsset
        ? {
            kind: "human-playback" as const,
            ...(humanReviewedFinalAsset.verification?.verifiedAt
              ? { verifiedAt: humanReviewedFinalAsset.verification.verifiedAt }
              : {}),
          }
        : userConfirmedComplete
          ? {
              kind: "user-confirmation" as const,
              ...(rawEpisode.productionCompletion?.confirmedAt
                ? { verifiedAt: rawEpisode.productionCompletion.confirmedAt }
                : {}),
              ...(rawEpisode.productionCompletion?.note ? { note: rawEpisode.productionCompletion.note } : {}),
            }
          : undefined;
      const stage: EpisodeProductionStage = completionEvidence
        ? "COMPLETED"
        : finalAssets.length > 0
          ? "FINAL_REVIEW"
          : shotAssets.length > 0
            ? "SHOT_PRODUCTION"
            : rawEpisode.productionPreparation?.status === "AWAITING_PRODUCTION"
              ? "AWAITING_PRODUCTION"
              : currentMilestoneEpisodeIds.has(rawEpisode.id)
                ? "PREPRODUCTION"
                : storyboardReady
                  ? "STORYBOARD_DRAFT"
                  : scriptReady
                    ? "SCRIPT_READY"
                    : "NOT_STARTED";
      return {
        id: rawEpisode.id,
        title: rawEpisode.title,
        stage,
        current: currentMilestoneEpisodeIds.has(rawEpisode.id),
        scriptReady,
        storyboardReady,
        shotProduced: shotAssets.length > 0,
        finalAccepted,
        ...(completionEvidence ? { completionEvidence } : {}),
      };
    });
    const stageCounts: Record<EpisodeProductionStage, number> = {
      NOT_STARTED: Math.max(storyIndex.story.totalEpisodes - productionEpisodes.length, 0),
      SCRIPT_READY: 0,
      STORYBOARD_DRAFT: 0,
      AWAITING_PRODUCTION: 0,
      PREPRODUCTION: 0,
      SHOT_PRODUCTION: 0,
      FINAL_REVIEW: 0,
      COMPLETED: 0,
    };
    for (const episodeProgress of productionEpisodes) stageCounts[episodeProgress.stage] += 1;
    const completedEpisodes = stageCounts.COMPLETED;
    const production = {
      completedEpisodes,
      totalEpisodes: storyIndex.story.totalEpisodes,
      percentage: storyIndex.story.totalEpisodes > 0
        ? Math.round((completedEpisodes / storyIndex.story.totalEpisodes) * 100)
        : 0,
      pipeline: {
        scriptReady: productionEpisodes.filter((episodeProgress) => episodeProgress.scriptReady).length,
        storyboardReady: productionEpisodes.filter((episodeProgress) => episodeProgress.storyboardReady).length,
        shotProduced: productionEpisodes.filter((episodeProgress) => episodeProgress.shotProduced).length,
        finalAccepted: productionEpisodes.filter((episodeProgress) => episodeProgress.finalAccepted).length,
      },
      stageCounts,
      episodes: productionEpisodes.map(({ id, title, stage, current, completionEvidence }) => ({
        id,
        title,
        stage,
        current,
        ...(completionEvidence ? { completionEvidence } : {}),
      })),
    };

    const reusableMaterialTypes = new Set([
      "image.character",
      "audio.voice",
      "image.scene",
      "audio.ambient",
      "image.prop",
    ]);

    let episode: EpisodeDetailReadModel | undefined;
    if (selection?.episodeId) {
      const rawEpisode = rawEpisodes.find((candidate) => candidate.id === selection.episodeId);
      const summary = episodes.find((candidate) => candidate.id === selection.episodeId);
      if (!rawEpisode || !summary) throw new ProjectWorkspaceError("material_not_found", "分集不存在。");
      const characterById = new Map(characters.map((candidate) => [candidate.id, candidate] as const));
      const scenes: SceneReadModel[] = (rawEpisode.scenes ?? []).map((scene) => {
        const sceneRequirements = requirementsForScene(rawEpisode.id, scene);
        const sceneAssets = assetsBySceneId.get(scene.id) ?? [];
        return {
          id: scene.id,
          heading: scene.heading,
          ...(scene.summary ? { summary: scene.summary } : {}),
          ...(scene.locationId ? { locationId: scene.locationId } : {}),
          ...(scene.locationName ? { locationName: scene.locationName } : {}),
          ...(scene.scriptExcerpt ? { scriptExcerpt: scene.scriptExcerpt } : {}),
          cast: (scene.cast ?? []).map((member) => {
            const character = characterById.get(member.characterId);
            const look = character?.looks.find((candidate) => candidate.id === member.lookId);
            return {
              characterId: member.characterId,
              characterName: character?.name ?? member.characterId,
              ...(member.lookId ? { lookId: member.lookId } : {}),
              ...(look ? { lookName: look.name } : {}),
              speaks: member.speaks === true,
            };
          }),
          propIds: scene.propIds ?? [],
          props: (scene.propIds ?? []).map((propId) => {
            const candidates = (propStandardAssetsByPropId.get(propId) ?? [])
              .filter((asset) => assetAppliesToEpisodeScene(asset, rawEpisode.id, scene.id));
            const assets = candidates
              .map((asset) => linkedAssets.get(asset.assetId))
              .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset));
            const asset = preferredAsset(candidates);
            return {
              id: propId,
              status: assetCollectionStatus(assets),
              assets,
              ...(asset ? { asset } : {}),
            };
          }),
          requirements: sceneRequirements,
          completion: aggregateCompletion(sceneRequirements),
          assets: sceneAssets
            .filter((asset) => !reusableMaterialTypes.has(asset.materialType))
            .map((asset) => linkedAssets.get(asset.assetId))
            .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset)),
          derivedAssets: sceneAssets
            .filter((asset) => asset.materialType === "image.derived" || asset.materialType === "video.shot")
            .map((asset) => linkedAssets.get(asset.assetId))
            .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset)),
          relatedFiles: documentsFor("scene", scene.id),
        };
      });
      const episodeDocs = documentsFor("episode", rawEpisode.id);
      const script = episodeDocs.find((file) => file.materialType === "story.episode-script" && file.url);
      episode = {
        ...summary,
        ...(script?.url && isCurrentStoryAsset(script) ? { script } : {}),
        relatedFiles: episodeDocs.filter((file) => file.materialType !== "story.episode-script" || !file.url),
        assets: (episodeLevelAssetsByEpId.get(rawEpisode.id) ?? [])
          .filter((asset) => !reusableMaterialTypes.has(asset.materialType))
          .map((asset) => linkedAssets.get(asset.assetId))
          .filter((asset): asset is StoryAssetLink => Boolean(asset) && isCurrentStoryAsset(asset)),
        scenes,
      };
    }

    const sourceIndex = (storyIndex.sourceBindings ?? []).findIndex((binding) => binding.materialType === "story.source");
    const source = sourceIndex >= 0 ? linkedDocuments.get(`SOURCE:${sourceIndex + 1}`) : undefined;
    const allAssets = [
      ...linkedAssets.values(),
      ...linkedDocuments.values(),
    ].filter(isCurrentStoryAsset);

    return {
      project: {
        id: project.id,
        name: project.name,
        ...(project.description ? { description: project.description } : {}),
      },
      story: { ...publicStoryMetadata(storyIndex.story), ...(source?.url && isCurrentStoryAsset(source) ? { source } : {}) },
      currentMilestone: storyIndex.currentMilestone
        ? {
            id: storyIndex.currentMilestone.id,
            ...(storyIndex.currentMilestone.name ? { name: storyIndex.currentMilestone.name } : {}),
            episodeIds: storyIndex.currentMilestone.episodeIds,
          }
        : { id: "UNSPECIFIED", episodeIds: [] },
      ...(productionSchedule ? { productionSchedule } : {}),
      currentMilestoneCompletion,
      production,
      characters,
      locations,
      episodes,
      ...(episode ? { episode } : {}),
      relatedFiles: documentsFor("project"),
      unregisteredAssets,
      assets: allAssets,
    };
  }

  return {
    async readProjectStory(projectId: string, selection?: { episodeId?: string }): Promise<ProjectStoryReadModel> {
      const requestKey = `${projectId}\0${selection?.episodeId ?? ""}`;
      const existing = inFlightStories.get(requestKey);
      if (existing) return existing;
      const promise = computeProjectStory(projectId, selection).finally(() => {
        if (inFlightStories.get(requestKey) === promise) inFlightStories.delete(requestKey);
      });
      inFlightStories.set(requestKey, promise);
      return promise;
    },
  };
}
