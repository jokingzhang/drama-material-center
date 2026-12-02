import { lstat, mkdir, readFile, readdir, realpath, rename, writeFile } from "node:fs/promises";
import { basename, extname, join, relative, resolve, sep } from "node:path";

export type StudioOpsTone = "neutral" | "info" | "warning" | "danger" | "success";
export type StudioOpsColor = "purple" | "blue" | "amber" | "green" | "rose" | "neutral";
export type StudioOpsTodoBucket = "now" | "waiting" | "decide" | "later";
export type StudioOpsTodoStatus = "todo" | "in_progress" | "done";
export type StudioOpsTodoTimeSlot = "fragment" | "deep" | "any";

export interface StudioOpsMetric {
  id: string;
  label: string;
  value: string;
  detail?: string;
  dueDate?: string;
  badge?: string;
  tone?: StudioOpsTone;
}

export interface StudioOpsProject {
  id: string;
  name: string;
  workspaceProjectId?: string;
  stage: string;
  tone?: StudioOpsTone;
  summary: string;
  nextAction?: string;
  blocker?: string;
  platforms?: string[];
  tags?: string[];
  docPath?: string;
  updatedAt?: string;
}

export interface StudioOpsAccountHandle {
  platform: string;
  handle?: string;
  followers?: string;
  likes?: string;
  primary?: boolean;
}

export interface StudioOpsPlatformStat {
  label: string;
  value: string;
  delta?: string;
  deltaTone?: "up" | "down" | "flat";
}

export interface StudioOpsPlatformRecentPost {
  title: string;
  metricsText?: string;
  updatedAt?: string;
}

export interface StudioOpsPlatformSnapshot {
  platform: string;
  accountName?: string;
  accountHandle?: string;
  status?: string;
  primary?: boolean;
  bio?: string;
  followers: number;
  followerTarget?: number;
  following?: number;
  likes?: number;
  likesLabel?: string;
  period?: string;
  syncedAt?: string;
  metrics?: StudioOpsPlatformStat[];
  recentPost?: StudioOpsPlatformRecentPost;
  creatorUrl?: string;
}

export interface StudioOpsAccount {
  id: string;
  name: string;
  role: string;
  status: string;
  tone?: StudioOpsTone;
  platforms: string[];
  avatar?: string;
  bio?: string;
  handles?: StudioOpsAccountHandle[];
  platformSnapshots?: StudioOpsPlatformSnapshot[];
  followers?: string;
  summary?: string;
  positioning: string;
  monetization?: string;
  currentStatus?: string[];
  problems?: string[];
  nextPlans?: string[];
  nextAction?: string;
  docPath?: string;
}

export interface StudioOpsState {
  schemaVersion: 1;
  studioName: string;
  tagline?: string;
  focusSummary: string;
  updatedAt: string;
  metrics: StudioOpsMetric[];
  projects: StudioOpsProject[];
  accounts: StudioOpsAccount[];
}

export interface StudioOpsTodo {
  id: string;
  title: string;
  detail?: string;
  docPath?: string;
  category?: string;
  color?: StudioOpsColor;
  bucket: StudioOpsTodoBucket;
  status: StudioOpsTodoStatus;
  timeSlot?: StudioOpsTodoTimeSlot;
  dueDate?: string;
  workspaceProjectId?: string;
  projectId?: string;
  accountId?: string;
  tags?: string[];
  completedAt?: string;
}

export interface StudioOpsTodosFile {
  schemaVersion: 1;
  updatedAt: string;
  items: StudioOpsTodo[];
}

export interface StudioOpsDocumentSummary {
  path: string;
  title: string;
  category: string;
  updatedAt: string;
}

export interface StudioOpsDocumentDetail extends StudioOpsDocumentSummary {
  content: string;
}

export type StudioOpsDeckAspect = "9:16" | "3:4" | "16:9";

export type StudioOpsDeckSlideType =
  | "cold-open"
  | "stat-monolith"
  | "vs-split"
  | "redline-rewrite"
  | "media-compare"
  | "workflow-steps"
  | "outro-cta";

export interface StudioOpsDeckSlide {
  id: string;
  type: StudioOpsDeckSlideType;
  kicker?: string;
  durationSec?: number;
  voiceover?: string;
  cueNote?: string;
  // cold-open
  boringTitle?: string;
  boringSubtitle?: string;
  hookTitle?: string;
  hookAccent?: string;
  hookSubtitle?: string;
  // stat-monolith
  heroValue?: string;
  heroUnit?: string;
  headline?: string;
  subline?: string;
  milestones?: Array<{ label: string; value: string; note?: string; highlight?: boolean }>;
  // vs-split
  cards?: Array<{
    badge: string;
    title: string;
    accent?: "neutral" | "red" | "amber" | "green";
    quote?: string;
    quoteSource?: string;
    points: Array<{ kind: "pro" | "con" | "note"; text: string }>;
  }>;
  // redline-rewrite
  rewrites?: Array<{
    beforeLabel: string;
    beforeText: string;
    beforeIssue?: string;
    afterLabel: string;
    afterText: string;
    ruleTag?: string;
  }>;
  // media-compare
  mediaCompare?: {
    headline: string;
    subline?: string;
    before: { label: string; badge?: string; src: string; kind: "image" | "video"; caption?: string };
    after: { label: string; badge?: string; src: string; kind: "image" | "video"; caption?: string };
  };
  // workflow-steps
  steps?: Array<{
    num: string;
    title: string;
    detail: string;
    tag?: string;
  }>;
  // outro-cta
  packTitle?: string;
  packSubtitle?: string;
  packItems?: string[];
  ctaBadge?: string;
  question?: string;
  footnote?: string;
}

export interface StudioOpsDeckSummary {
  id: string;
  episode: string;
  title: string;
  subtitle?: string;
  seriesName?: string;
  authorHandle?: string;
  aspectRatio: StudioOpsDeckAspect;
  slideCount: number;
  estimatedSeconds: number;
  updatedAt: string;
}

export interface StudioOpsDeckDetail extends StudioOpsDeckSummary {
  slides: StudioOpsDeckSlide[];
}

export interface StudioOpsStatus {
  available: boolean;
}

export interface StudioOpsOverview {
  available: boolean;
  state: StudioOpsState;
  todos: StudioOpsTodosFile;
  documents: StudioOpsDocumentSummary[];
  analyticsByAccount?: Record<string, StudioOpsAccountAnalytics>;
  issues: string[];
}

export interface StudioOpsHistoryPlatformPoint {
  followers?: number;
  exposure?: number;
  views?: number;
  visitors?: number;
  interactions?: number;
}

export interface StudioOpsHistoryPoint {
  date: string;
  milestone?: string;
  platforms: Record<string, StudioOpsHistoryPlatformPoint>;
}

export interface StudioOpsPostPlatformMetric {
  platform: string;
  views: number;
  likes: number;
  collects?: number;
  comments?: number;
  shares?: number;
  ctr?: string;
  completionRate?: string;
  bounce2s?: string;
  newFollowers?: number;
  visibility?: "public" | "private";
  url?: string;
}

export interface StudioOpsPostEntry {
  id: string;
  title: string;
  publishedAt: string;
  duration?: string;
  series?: string;
  cover?: string;
  url?: string;
  takeaway?: string;
  platforms: StudioOpsPostPlatformMetric[];
}

export interface StudioOpsSeriesEpisode {
  code: string;
  title: string;
  angle: string;
  status: "published" | "in_progress" | "planned";
  postId?: string;
}

export interface StudioOpsDiagnostic {
  tone: StudioOpsTone;
  metric: string;
  insight: string;
}

export interface StudioOpsAccountAnalytics {
  schemaVersion: 1;
  accountId: string;
  syncedAt: string;
  history: StudioOpsHistoryPoint[];
  posts: StudioOpsPostEntry[];
  seriesName?: string;
  seriesEpisodes?: StudioOpsSeriesEpisode[];
  diagnostics?: StudioOpsDiagnostic[];
}

export class StudioOpsError extends Error {
  constructor(
    readonly code:
      | "ops_unavailable"
      | "invalid_path"
      | "doc_not_found"
      | "deck_not_found"
      | "asset_not_found"
      | "account_not_found"
      | "todo_not_found"
      | "invalid_payload"
      | "invalid_data",
    message: string,
  ) {
    super(message);
    this.name = "StudioOpsError";
  }
}

const VALID_TONES = new Set<StudioOpsTone>(["neutral", "info", "warning", "danger", "success"]);
const VALID_COLORS = new Set<StudioOpsColor>(["purple", "blue", "amber", "green", "rose", "neutral"]);
const VALID_BUCKETS = new Set<StudioOpsTodoBucket>(["now", "waiting", "decide", "later"]);
const VALID_STATUSES = new Set<StudioOpsTodoStatus>(["todo", "in_progress", "done"]);
const VALID_TIME_SLOTS = new Set<StudioOpsTodoTimeSlot>(["fragment", "deep", "any"]);
const VALID_ASPECTS = new Set<StudioOpsDeckAspect>(["9:16", "3:4", "16:9"]);
const VALID_SLIDE_TYPES = new Set<StudioOpsDeckSlideType>([
  "cold-open",
  "stat-monolith",
  "vs-split",
  "redline-rewrite",
  "media-compare",
  "workflow-steps",
  "outro-cta",
]);

const IGNORED_NAMES = new Set([".gitkeep", ".DS_Store", "Thumbs.db"]);
const IMAGE_CONTENT_TYPES: Record<string, string> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
};
const CONTENT_TYPE_EXTENSIONS: Record<string, string> = {
  "image/png": ".png",
  "image/jpeg": ".jpg",
  "image/jpg": ".jpg",
  "image/webp": ".webp",
  "image/gif": ".gif",
};
const MAX_AVATAR_BYTES = 10 * 1024 * 1024;

function asOptionalMultilineString(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined;
  const trimmed = value.replace(/\r\n/g, "\n").trim();
  return trimmed ? trimmed : undefined;
}

function asOptionalNumber(value: unknown): number | undefined {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const num = Number(value.replace(/,/g, "").trim());
    if (Number.isFinite(num)) return num;
  }
  return undefined;
}

function asDeltaTone(value: unknown): "up" | "down" | "flat" | undefined {
  if (value === "up" || value === "down" || value === "flat") return value;
  return undefined;
}

function asPlatformStats(value: unknown): StudioOpsPlatformStat[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry) => ({
      label: asString(entry.label, ""),
      value: asString(entry.value, ""),
      delta: asOptionalString(entry.delta),
      deltaTone: asDeltaTone(entry.deltaTone),
    }))
    .filter((entry) => entry.label.length > 0 && entry.value.length > 0);
}

function asPlatformRecentPost(value: unknown): StudioOpsPlatformRecentPost | undefined {
  if (!value || typeof value !== "object") return undefined;
  const obj = value as Record<string, unknown>;
  const title = asString(obj.title, "");
  if (!title) return undefined;
  return {
    title,
    metricsText: asOptionalString(obj.metricsText),
    updatedAt: asOptionalString(obj.updatedAt),
  };
}

function asPlatformSnapshots(value: unknown): StudioOpsPlatformSnapshot[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry) => {
      const metrics = asPlatformStats(entry.metrics);
      const recentPost = asPlatformRecentPost(entry.recentPost);
      return {
        platform: asString(entry.platform, ""),
        accountName: asOptionalString(entry.accountName),
        accountHandle: asOptionalString(entry.accountHandle),
        status: asOptionalString(entry.status),
        ...(entry.primary === true ? { primary: true } : {}),
        bio: asOptionalMultilineString(entry.bio),
        followers: asOptionalNumber(entry.followers) ?? 0,
        followerTarget: asOptionalNumber(entry.followerTarget),
        following: asOptionalNumber(entry.following),
        likes: asOptionalNumber(entry.likes),
        likesLabel: asOptionalString(entry.likesLabel),
        period: asOptionalString(entry.period),
        syncedAt: asOptionalString(entry.syncedAt),
        ...(metrics.length > 0 ? { metrics } : {}),
        ...(recentPost ? { recentPost } : {}),
        creatorUrl: asOptionalString(entry.creatorUrl),
      };
    })
    .filter((entry) => entry.platform.length > 0);
}

function asHandles(value: unknown): StudioOpsAccountHandle[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry) => ({
      platform: asString(entry.platform, ""),
      handle: asOptionalString(entry.handle),
      followers: asOptionalString(entry.followers),
      likes: asOptionalString(entry.likes),
      ...(entry.primary === true ? { primary: true } : {}),
    }))
    .filter((entry) => entry.platform.length > 0);
}

function isIgnoredName(name: string): boolean {
  return IGNORED_NAMES.has(name) || name.startsWith(".");
}

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value.trim() : fallback;
}

function asOptionalString(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined;
  const trimmed = value.trim();
  return trimmed ? trimmed : undefined;
}

function asStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string" && item.trim().length > 0).map((item) => item.trim());
}

function asTone(value: unknown): StudioOpsTone {
  return typeof value === "string" && VALID_TONES.has(value as StudioOpsTone) ? (value as StudioOpsTone) : "neutral";
}

function asColor(value: unknown): StudioOpsColor | undefined {
  return typeof value === "string" && VALID_COLORS.has(value as StudioOpsColor) ? (value as StudioOpsColor) : undefined;
}

function asBucket(value: unknown): StudioOpsTodoBucket {
  return typeof value === "string" && VALID_BUCKETS.has(value as StudioOpsTodoBucket) ? (value as StudioOpsTodoBucket) : "now";
}

function asStatus(value: unknown): StudioOpsTodoStatus {
  return typeof value === "string" && VALID_STATUSES.has(value as StudioOpsTodoStatus) ? (value as StudioOpsTodoStatus) : "todo";
}

function asTimeSlot(value: unknown): StudioOpsTodoTimeSlot | undefined {
  return typeof value === "string" && VALID_TIME_SLOTS.has(value as StudioOpsTodoTimeSlot)
    ? (value as StudioOpsTodoTimeSlot)
    : undefined;
}

function normalizeRelativePath(input: string): string {
  return input.replaceAll("\\", "/").replace(/^\/+/, "");
}

function isInsideRoot(root: string, candidate: string): boolean {
  return candidate === root || candidate.startsWith(`${root}${sep}`);
}

function parseAccountAnalytics(raw: unknown, fallbackAccountId: string): StudioOpsAccountAnalytics {
  if (!raw || typeof raw !== "object") {
    throw new StudioOpsError("invalid_data", "账号分析数据必须是 JSON 对象。");
  }
  const obj = raw as Record<string, unknown>;
  const historyRaw = Array.isArray(obj.history) ? obj.history : [];
  const postsRaw = Array.isArray(obj.posts) ? obj.posts : [];
  const episodesRaw = Array.isArray(obj.seriesEpisodes) ? obj.seriesEpisodes : [];
  const diagnosticsRaw = Array.isArray(obj.diagnostics) ? obj.diagnostics : [];

  const history: StudioOpsHistoryPoint[] = historyRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry) => {
      const platformsRaw = entry.platforms && typeof entry.platforms === "object" ? (entry.platforms as Record<string, unknown>) : {};
      const platforms: Record<string, StudioOpsHistoryPlatformPoint> = {};
      for (const [key, val] of Object.entries(platformsRaw)) {
        if (!val || typeof val !== "object") continue;
        const p = val as Record<string, unknown>;
        platforms[key] = {
          ...(asOptionalNumber(p.followers) !== undefined ? { followers: asOptionalNumber(p.followers) } : {}),
          ...(asOptionalNumber(p.exposure) !== undefined ? { exposure: asOptionalNumber(p.exposure) } : {}),
          ...(asOptionalNumber(p.views) !== undefined ? { views: asOptionalNumber(p.views) } : {}),
          ...(asOptionalNumber(p.visitors) !== undefined ? { visitors: asOptionalNumber(p.visitors) } : {}),
          ...(asOptionalNumber(p.interactions) !== undefined ? { interactions: asOptionalNumber(p.interactions) } : {}),
        };
      }
      return {
        date: asString(entry.date, ""),
        milestone: asOptionalString(entry.milestone),
        platforms,
      };
    })
    .filter((entry) => entry.date.length > 0);

  const posts: StudioOpsPostEntry[] = postsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index) => {
      const platList = Array.isArray(entry.platforms) ? entry.platforms : [];
      const platforms: StudioOpsPostPlatformMetric[] = platList
        .filter((p): p is Record<string, unknown> => Boolean(p && typeof p === "object"))
        .map((p): StudioOpsPostPlatformMetric => {
          const visibility: "public" | "private" | undefined =
            p.visibility === "private" ? "private" : p.visibility === "public" ? "public" : undefined;
          return {
            platform: asString(p.platform, ""),
            views: asOptionalNumber(p.views) ?? 0,
            likes: asOptionalNumber(p.likes) ?? 0,
            collects: asOptionalNumber(p.collects),
            comments: asOptionalNumber(p.comments),
            shares: asOptionalNumber(p.shares),
            ctr: asOptionalString(p.ctr),
            completionRate: asOptionalString(p.completionRate),
            bounce2s: asOptionalString(p.bounce2s),
            newFollowers: asOptionalNumber(p.newFollowers),
            visibility,
            url: asOptionalString(p.url),
          };
        })
        .filter((p) => p.platform.length > 0);
      return {
        id: asString(entry.id, `post-${index + 1}`),
        title: asString(entry.title, "未命名作品"),
        publishedAt: asString(entry.publishedAt, ""),
        duration: asOptionalString(entry.duration),
        series: asOptionalString(entry.series),
        cover: asOptionalString(entry.cover),
        url: asOptionalString(entry.url),
        takeaway: asOptionalString(entry.takeaway),
        platforms,
      };
    });

  const seriesEpisodes: StudioOpsSeriesEpisode[] = episodesRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index): StudioOpsSeriesEpisode => {
      const status: StudioOpsSeriesEpisode["status"] =
        entry.status === "published" || entry.status === "in_progress" || entry.status === "planned"
          ? entry.status
          : "planned";
      return {
        code: asString(entry.code, `EP${String(index + 1).padStart(2, "0")}`),
        title: asString(entry.title, ""),
        angle: asString(entry.angle, ""),
        status,
        postId: asOptionalString(entry.postId),
      };
    })
    .filter((entry) => entry.title.length > 0);

  const diagnostics: StudioOpsDiagnostic[] = diagnosticsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry) => ({
      tone: asTone(entry.tone),
      metric: asString(entry.metric, ""),
      insight: asString(entry.insight, ""),
    }))
    .filter((entry) => entry.insight.length > 0);

  return {
    schemaVersion: 1,
    accountId: asString(obj.accountId, fallbackAccountId),
    syncedAt: asString(obj.syncedAt, new Date().toISOString()),
    history,
    posts,
    seriesName: asOptionalString(obj.seriesName),
    ...(seriesEpisodes.length > 0 ? { seriesEpisodes } : {}),
    ...(diagnostics.length > 0 ? { diagnostics } : {}),
  };
}

function defaultState(): StudioOpsState {
  return {
    schemaVersion: 1,
    studioName: "运营管家",
    focusSummary: "暂未填写本周焦点，可在对话中与运营助理更新 state.json。",
    updatedAt: new Date().toISOString(),
    metrics: [],
    projects: [],
    accounts: [],
  };
}

function defaultTodos(): StudioOpsTodosFile {
  return {
    schemaVersion: 1,
    updatedAt: new Date().toISOString(),
    items: [],
  };
}

function parseState(raw: unknown): StudioOpsState {
  if (!raw || typeof raw !== "object") {
    throw new StudioOpsError("invalid_data", "state.json 必须是 JSON 对象。");
  }
  const obj = raw as Record<string, unknown>;
  const metricsRaw = Array.isArray(obj.metrics) ? obj.metrics : [];
  const projectsRaw = Array.isArray(obj.projects) ? obj.projects : [];
  const accountsRaw = Array.isArray(obj.accounts) ? obj.accounts : [];

  const metrics: StudioOpsMetric[] = metricsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index) => ({
      id: asString(entry.id, `metric-${index + 1}`),
      label: asString(entry.label, "指标"),
      value: asString(entry.value, "—"),
      detail: asOptionalString(entry.detail),
      dueDate: asOptionalString(entry.dueDate),
      badge: asOptionalString(entry.badge),
      tone: asTone(entry.tone),
    }));

  const projects: StudioOpsProject[] = projectsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index) => ({
      id: asString(entry.id, `project-${index + 1}`),
      name: asString(entry.name, "未命名项目"),
      workspaceProjectId: asOptionalString(entry.workspaceProjectId),
      stage: asString(entry.stage, "规划中"),
      tone: asTone(entry.tone),
      summary: asString(entry.summary, ""),
      nextAction: asOptionalString(entry.nextAction),
      blocker: asOptionalString(entry.blocker),
      platforms: asStringArray(entry.platforms),
      tags: asStringArray(entry.tags),
      docPath: asOptionalString(entry.docPath),
      updatedAt: asOptionalString(entry.updatedAt),
    }));

  const accounts: StudioOpsAccount[] = accountsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index) => {
      const currentStatus = asStringArray(entry.currentStatus);
      const problems = asStringArray(entry.problems);
      const nextPlans = asStringArray(entry.nextPlans);
      const handles = asHandles(entry.handles);
      const platformSnapshots = asPlatformSnapshots(entry.platformSnapshots);
      return {
        id: asString(entry.id, `account-${index + 1}`),
        name: asString(entry.name, "未命名账号"),
        role: asString(entry.role, "自媒体账号"),
        status: asString(entry.status, "规划中"),
        tone: asTone(entry.tone),
        platforms: asStringArray(entry.platforms),
        avatar: asOptionalString(entry.avatar),
        bio: asOptionalMultilineString(entry.bio),
        ...(handles.length > 0 ? { handles } : {}),
        ...(platformSnapshots.length > 0 ? { platformSnapshots } : {}),
        followers: asOptionalString(entry.followers),
        summary: asOptionalString(entry.summary),
        positioning: asString(entry.positioning, ""),
        monetization: asOptionalString(entry.monetization),
        ...(currentStatus.length > 0 ? { currentStatus } : {}),
        ...(problems.length > 0 ? { problems } : {}),
        ...(nextPlans.length > 0 ? { nextPlans } : {}),
        nextAction: asOptionalString(entry.nextAction),
        docPath: asOptionalString(entry.docPath),
      };
    });

  return {
    schemaVersion: 1,
    studioName: asString(obj.studioName, "运营管家"),
    tagline: asOptionalString(obj.tagline),
    focusSummary: asString(obj.focusSummary, ""),
    updatedAt: asString(obj.updatedAt, new Date().toISOString()),
    metrics,
    projects,
    accounts,
  };
}

function parseTodos(raw: unknown): StudioOpsTodosFile {
  if (!raw || typeof raw !== "object") {
    throw new StudioOpsError("invalid_data", "todos.json 必须是 JSON 对象。");
  }
  const obj = raw as Record<string, unknown>;
  const itemsRaw = Array.isArray(obj.items) ? obj.items : [];
  const items: StudioOpsTodo[] = itemsRaw
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
    .map((entry, index) => ({
      id: asString(entry.id, `todo-${index + 1}`),
      title: asString(entry.title, "未命名事项"),
      detail: asOptionalString(entry.detail),
      docPath: asOptionalString(entry.docPath),
      category: asOptionalString(entry.category),
      color: asColor(entry.color),
      bucket: asBucket(entry.bucket),
      status: asStatus(entry.status),
      timeSlot: asTimeSlot(entry.timeSlot),
      dueDate: asOptionalString(entry.dueDate),
      workspaceProjectId: asOptionalString(entry.workspaceProjectId),
      projectId: asOptionalString(entry.projectId),
      accountId: asOptionalString(entry.accountId),
      tags: asStringArray(entry.tags),
      completedAt: asOptionalString(entry.completedAt),
    }));

  return {
    schemaVersion: 1,
    updatedAt: asString(obj.updatedAt, new Date().toISOString()),
    items,
  };
}

function extractMarkdownTitle(content: string, fallbackName: string): string {
  for (const line of content.split(/\r?\n/)) {
    const match = line.match(/^#\s+(.+)$/);
    if (match?.[1]?.trim()) return match[1].replaceAll("`", "").trim();
  }
  return basename(fallbackName, extname(fallbackName));
}

function categorizeDocPath(relPath: string): string {
  const parts = relPath.split("/");
  if (parts.length === 1) {
    if (relPath === "roadmap.md") return "规划路线";
    if (relPath === "decisions.md") return "决策日志";
    return "总览文档";
  }
  const dir = parts[0];
  if (dir === "projects") return "项目档案";
  if (dir === "plans") return "运营预案";
  if (dir === "accounts") return "账号与对标";
  if (dir === "research") return "专题调研";
  if (dir === "reviews" || dir === "logs") return "复盘记录";
  return dir;
}

export function createStudioOpsCatalog(opsRootInput: string) {
  const opsRoot = resolve(opsRootInput);

  async function resolveSafeRoot(): Promise<string | undefined> {
    try {
      const stat = await lstat(opsRoot);
      if (!stat.isDirectory() || stat.isSymbolicLink()) return undefined;
      return await realpath(opsRoot);
    } catch {
      return undefined;
    }
  }

  async function hasAnyContent(root: string, current = root, depth = 0): Promise<boolean> {
    if (depth > 4) return false;
    let entries;
    try {
      entries = await readdir(current, { withFileTypes: true });
    } catch {
      return false;
    }
    for (const entry of entries) {
      if (isIgnoredName(entry.name) || entry.isSymbolicLink()) continue;
      const fullPath = join(current, entry.name);
      if (entry.isFile()) return true;
      if (entry.isDirectory()) {
        if (await hasAnyContent(root, fullPath, depth + 1)) return true;
      }
    }
    return false;
  }

  async function getStatus(): Promise<StudioOpsStatus> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) return { available: false };
    return { available: await hasAnyContent(safeRoot) };
  }

  async function scanMarkdownDocs(safeRoot: string, current = safeRoot, depth = 0): Promise<StudioOpsDocumentSummary[]> {
    if (depth > 4) return [];
    let entries;
    try {
      entries = await readdir(current, { withFileTypes: true });
    } catch {
      return [];
    }
    const docs: StudioOpsDocumentSummary[] = [];
    for (const entry of entries) {
      if (isIgnoredName(entry.name) || entry.isSymbolicLink()) continue;
      const fullPath = join(current, entry.name);
      if (entry.isDirectory()) {
        docs.push(...(await scanMarkdownDocs(safeRoot, fullPath, depth + 1)));
      } else if (entry.isFile() && extname(entry.name).toLowerCase() === ".md") {
        try {
          const fileStat = await lstat(fullPath);
          const content = await readFile(fullPath, "utf8");
          const relPath = normalizeRelativePath(relative(safeRoot, fullPath));
          docs.push({
            path: relPath,
            title: extractMarkdownTitle(content, entry.name),
            category: categorizeDocPath(relPath),
            updatedAt: fileStat.mtime.toISOString(),
          });
        } catch {
          // Skip unreadable files rather than failing the whole desk.
        }
      }
    }
    return docs.sort((a, b) => a.path.localeCompare(b.path, "zh-CN"));
  }

  async function getOverview(options?: { includeDocs?: boolean; includeAnalytics?: boolean }): Promise<StudioOpsOverview> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot || !(await hasAnyContent(safeRoot))) {
      return {
        available: false,
        state: defaultState(),
        todos: defaultTodos(),
        documents: [],
        issues: [],
      };
    }

    const issues: string[] = [];
    let state = defaultState();
    let todos = defaultTodos();

    const statePath = join(safeRoot, "state.json");
    try {
      const stateStat = await lstat(statePath);
      if (stateStat.isFile() && !stateStat.isSymbolicLink()) {
        state = parseState(JSON.parse(await readFile(statePath, "utf8")));
      }
    } catch (error) {
      if ((error as NodeJS.ErrnoException)?.code !== "ENOENT") {
        issues.push(`state.json 读取异常：${error instanceof Error ? error.message : "格式错误"}`);
      }
    }

    const todosPath = join(safeRoot, "todos.json");
    try {
      const todosStat = await lstat(todosPath);
      if (todosStat.isFile() && !todosStat.isSymbolicLink()) {
        todos = parseTodos(JSON.parse(await readFile(todosPath, "utf8")));
      }
    } catch (error) {
      if ((error as NodeJS.ErrnoException)?.code !== "ENOENT") {
        issues.push(`todos.json 读取异常：${error instanceof Error ? error.message : "格式错误"}`);
      }
    }

    const documents = options?.includeDocs === false ? [] : await scanMarkdownDocs(safeRoot);
    let analyticsByAccount: Record<string, StudioOpsAccountAnalytics> | undefined;
    if (options?.includeAnalytics && state.accounts.length > 0) {
      const entries = await Promise.all(
        state.accounts.map(async (account) => {
          try {
            const data = await readAccountAnalytics(account.id);
            return data ? ([account.id, data] as const) : null;
          } catch {
            return null;
          }
        }),
      );
      const map: Record<string, StudioOpsAccountAnalytics> = {};
      for (const entry of entries) {
        if (entry) map[entry[0]] = entry[1];
      }
      analyticsByAccount = map;
    }

    return {
      available: true,
      state,
      todos,
      documents,
      ...(analyticsByAccount ? { analyticsByAccount } : {}),
      issues,
    };
  }

  async function readDocument(requestedPath: string): Promise<StudioOpsDocumentDetail> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) {
      throw new StudioOpsError("ops_unavailable", "运营管家本地数据目录尚未初始化。");
    }
    const normalized = normalizeRelativePath(requestedPath.trim());
    if (!normalized || normalized.includes("..") || extname(normalized).toLowerCase() !== ".md") {
      throw new StudioOpsError("invalid_path", "只允许读取 ops-workspace 内的 Markdown 文档。");
    }
    const segments = normalized.split("/");
    if (segments.some((segment) => !segment || isIgnoredName(segment))) {
      throw new StudioOpsError("invalid_path", "文档路径包含不支持的隐藏或非法片段。");
    }

    const targetPath = resolve(safeRoot, normalized);
    if (!isInsideRoot(safeRoot, targetPath)) {
      throw new StudioOpsError("invalid_path", "文档路径超出了 ops-workspace 目录范围。");
    }

    let fileStat;
    try {
      fileStat = await lstat(targetPath);
    } catch {
      throw new StudioOpsError("doc_not_found", `未找到文档：${normalized}`);
    }
    if (!fileStat.isFile() || fileStat.isSymbolicLink()) {
      throw new StudioOpsError("doc_not_found", `文档不可读：${normalized}`);
    }

    const resolvedTarget = await realpath(targetPath);
    if (!isInsideRoot(safeRoot, resolvedTarget)) {
      throw new StudioOpsError("invalid_path", "文档真实路径超出了 ops-workspace 边界。");
    }

    const content = await readFile(resolvedTarget, "utf8");
    return {
      path: normalized,
      title: extractMarkdownTitle(content, basename(normalized)),
      category: categorizeDocPath(normalized),
      updatedAt: fileStat.mtime.toISOString(),
      content,
    };
  }

  async function updateTodoStatus(todoId: string, status: StudioOpsTodoStatus): Promise<StudioOpsTodo> {
    if (!VALID_STATUSES.has(status)) {
      throw new StudioOpsError("invalid_payload", "不支持的待办状态。");
    }
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) {
      throw new StudioOpsError("ops_unavailable", "运营管家本地数据目录尚未初始化。");
    }
    const todosPath = join(safeRoot, "todos.json");
    let raw;
    try {
      const stat = await lstat(todosPath);
      if (!stat.isFile() || stat.isSymbolicLink()) {
        throw new StudioOpsError("todo_not_found", "todos.json 不存在。");
      }
      raw = JSON.parse(await readFile(todosPath, "utf8"));
    } catch (error) {
      if (error instanceof StudioOpsError) throw error;
      throw new StudioOpsError("invalid_data", "读取 todos.json 失败，请检查文件格式。");
    }

    const parsed = parseTodos(raw);
    const index = parsed.items.findIndex((item) => item.id === todoId);
    if (index === -1) {
      throw new StudioOpsError("todo_not_found", `未找到待办项：${todoId}`);
    }

    const now = new Date().toISOString();
    const updatedItem: StudioOpsTodo = {
      ...parsed.items[index],
      status,
      ...(status === "done" ? { completedAt: now } : { completedAt: undefined }),
    };
    if (status !== "done") {
      delete updatedItem.completedAt;
    }

    const nextFile: StudioOpsTodosFile = {
      ...parsed,
      updatedAt: now,
      items: parsed.items.map((item, itemIndex) => (itemIndex === index ? updatedItem : item)),
    };

    await mkdir(safeRoot, { recursive: true });
    const tempPath = join(safeRoot, `.todos.json.${Date.now()}.tmp`);
    await writeFile(tempPath, `${JSON.stringify(nextFile, null, 2)}\n`, "utf8");
    await rename(tempPath, todosPath);
    return updatedItem;
  }

  async function readAsset(requestedPath: string): Promise<{ content: Buffer; contentType: string; updatedAt: string }> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) {
      throw new StudioOpsError("ops_unavailable", "运营管家本地数据目录尚未初始化。");
    }
    const normalized = normalizeRelativePath(requestedPath.trim());
    const ext = extname(normalized).toLowerCase();
    const contentType = IMAGE_CONTENT_TYPES[ext];
    if (!normalized || normalized.includes("..") || !contentType) {
      throw new StudioOpsError("invalid_path", "只允许读取 ops-workspace 内的图片资源。");
    }
    const segments = normalized.split("/");
    if (segments.some((segment) => !segment || isIgnoredName(segment))) {
      throw new StudioOpsError("invalid_path", "图片路径包含不支持的隐藏或非法片段。");
    }

    const targetPath = resolve(safeRoot, normalized);
    if (!isInsideRoot(safeRoot, targetPath)) {
      throw new StudioOpsError("invalid_path", "图片路径超出了 ops-workspace 目录范围。");
    }

    let fileStat;
    try {
      fileStat = await lstat(targetPath);
    } catch {
      throw new StudioOpsError("asset_not_found", `未找到图片：${normalized}`);
    }
    if (!fileStat.isFile() || fileStat.isSymbolicLink()) {
      throw new StudioOpsError("asset_not_found", `图片不可读：${normalized}`);
    }

    const resolvedTarget = await realpath(targetPath);
    if (!isInsideRoot(safeRoot, resolvedTarget)) {
      throw new StudioOpsError("invalid_path", "图片真实路径超出了 ops-workspace 边界。");
    }

    const content = await readFile(resolvedTarget);
    return {
      content,
      contentType,
      updatedAt: fileStat.mtime.toISOString(),
    };
  }

  async function updateAccountAvatar(
    accountId: string,
    bytes: Buffer,
    rawContentType: string,
  ): Promise<{ account: StudioOpsAccount; avatarPath: string }> {
    const mimeType = rawContentType.split(";")[0]?.trim().toLowerCase() ?? "";
    const ext = CONTENT_TYPE_EXTENSIONS[mimeType];
    if (!ext) {
      throw new StudioOpsError("invalid_payload", "仅支持 PNG、JPEG、WebP 或 GIF 头像图片。");
    }
    if (bytes.length === 0 || bytes.length > MAX_AVATAR_BYTES) {
      throw new StudioOpsError("invalid_payload", "头像文件为空或超过 10 MB 限制。");
    }

    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) {
      throw new StudioOpsError("ops_unavailable", "运营管家本地数据目录尚未初始化。");
    }

    const statePath = join(safeRoot, "state.json");
    let raw: Record<string, unknown>;
    try {
      const stat = await lstat(statePath);
      if (!stat.isFile() || stat.isSymbolicLink()) {
        throw new StudioOpsError("account_not_found", "state.json 不存在。");
      }
      const parsedRaw = JSON.parse(await readFile(statePath, "utf8"));
      if (!parsedRaw || typeof parsedRaw !== "object") {
        throw new StudioOpsError("invalid_data", "state.json 必须是 JSON 对象。");
      }
      raw = parsedRaw as Record<string, unknown>;
    } catch (error) {
      if (error instanceof StudioOpsError) throw error;
      throw new StudioOpsError("invalid_data", "读取 state.json 失败，请检查文件格式。");
    }

    const parsed = parseState(raw);
    const index = parsed.accounts.findIndex((item) => item.id === accountId);
    if (index === -1) {
      throw new StudioOpsError("account_not_found", `未找到账号：${accountId}`);
    }

    const safeSlug = accountId.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "") || `account-${index + 1}`;
    const avatarDir = join(safeRoot, "accounts", "avatars");
    await mkdir(avatarDir, { recursive: true });
    const fileName = `${safeSlug}${ext}`;
    const targetPath = join(avatarDir, fileName);
    const tempAvatarPath = join(avatarDir, `.${fileName}.${Date.now()}.tmp`);
    await writeFile(tempAvatarPath, bytes);
    await rename(tempAvatarPath, targetPath);

    const avatarPath = `accounts/avatars/${fileName}`;
    const now = new Date().toISOString();
    const rawAccounts = Array.isArray(raw.accounts) ? raw.accounts : [];
    const nextRawAccounts = rawAccounts.map((entry, entryIndex) => {
      if (entryIndex === index && entry && typeof entry === "object") {
        return { ...(entry as Record<string, unknown>), avatar: avatarPath };
      }
      return entry;
    });
    const nextRawState = {
      ...raw,
      updatedAt: now,
      accounts: nextRawAccounts,
    };

    const tempStatePath = join(safeRoot, `.state.json.${Date.now()}.tmp`);
    await writeFile(tempStatePath, `${JSON.stringify(nextRawState, null, 2)}\n`, "utf8");
    await rename(tempStatePath, statePath);

    const updatedAccount: StudioOpsAccount = {
      ...parsed.accounts[index],
      avatar: avatarPath,
    };
    return { account: updatedAccount, avatarPath };
  }

  async function readAccountAnalytics(accountId: string): Promise<StudioOpsAccountAnalytics | null> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) return null;
    const safeSlug = accountId.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "");
    if (!safeSlug) {
      throw new StudioOpsError("invalid_path", "账号标识不合法。");
    }
    const targetPath = resolve(safeRoot, "accounts", `${safeSlug}-analytics.json`);
    if (!isInsideRoot(safeRoot, targetPath)) {
      throw new StudioOpsError("invalid_path", "分析文件路径越界。");
    }
    let fileStat;
    try {
      fileStat = await lstat(targetPath);
    } catch {
      return null;
    }
    if (!fileStat.isFile() || fileStat.isSymbolicLink()) return null;
    const resolvedTarget = await realpath(targetPath);
    if (!isInsideRoot(safeRoot, resolvedTarget)) {
      throw new StudioOpsError("invalid_path", "分析文件真实路径越界。");
    }
    try {
      const raw = JSON.parse(await readFile(resolvedTarget, "utf8"));
      return parseAccountAnalytics(raw, accountId);
    } catch (error) {
      if (error instanceof StudioOpsError) throw error;
      throw new StudioOpsError("invalid_data", "读取账号分析数据失败，请检查 JSON 格式。");
    }
  }

  function parseDeckObject(raw: unknown, fallbackId: string, updatedAt: string): StudioOpsDeckDetail {
    if (!raw || typeof raw !== "object") {
      throw new StudioOpsError("invalid_data", "演示模板 JSON 必须是对象。");
    }
    const obj = raw as Record<string, unknown>;
    const rawSlides = Array.isArray(obj.slides) ? obj.slides : [];
    const slides: StudioOpsDeckSlide[] = rawSlides
      .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === "object"))
      .map((entry, index) => {
        const rawType = asString(entry.type, "cold-open") as StudioOpsDeckSlideType;
        const type = VALID_SLIDE_TYPES.has(rawType) ? rawType : "cold-open";
        const duration = typeof entry.durationSec === "number" && Number.isFinite(entry.durationSec) && entry.durationSec > 0
          ? entry.durationSec
          : undefined;
        return {
          ...(entry as unknown as StudioOpsDeckSlide),
          id: asString(entry.id, `slide-${index + 1}`),
          type,
          durationSec: duration,
        };
      });

    const aspectRaw = asString(obj.aspectRatio, "9:16") as StudioOpsDeckAspect;
    const aspectRatio = VALID_ASPECTS.has(aspectRaw) ? aspectRaw : "9:16";
    const estimatedSeconds = slides.reduce((sum, slide) => sum + (slide.durationSec ?? 10), 0);

    return {
      id: asString(obj.id, fallbackId),
      episode: asString(obj.episode, "EP01"),
      title: asString(obj.title, fallbackId),
      subtitle: asOptionalString(obj.subtitle),
      seriesName: asOptionalString(obj.seriesName),
      authorHandle: asOptionalString(obj.authorHandle),
      aspectRatio,
      slideCount: slides.length,
      estimatedSeconds,
      updatedAt: asString(obj.updatedAt, updatedAt),
      slides,
    };
  }

  async function listDecks(): Promise<{ available: boolean; decks: StudioOpsDeckSummary[] }> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) return { available: false, decks: [] };
    const decksDir = join(safeRoot, "decks");
    let entries;
    try {
      const dirStat = await lstat(decksDir);
      if (!dirStat.isDirectory() || dirStat.isSymbolicLink()) return { available: true, decks: [] };
      entries = await readdir(decksDir, { withFileTypes: true });
    } catch {
      return { available: true, decks: [] };
    }

    const decks: StudioOpsDeckSummary[] = [];
    for (const entry of entries) {
      if (isIgnoredName(entry.name) || entry.isSymbolicLink() || !entry.isFile()) continue;
      if (extname(entry.name).toLowerCase() !== ".json") continue;
      const fullPath = join(decksDir, entry.name);
      try {
        const resolvedFile = await realpath(fullPath);
        if (!isInsideRoot(safeRoot, resolvedFile)) continue;
        const fileStat = await lstat(fullPath);
        const parsed = parseDeckObject(
          JSON.parse(await readFile(resolvedFile, "utf8")),
          basename(entry.name, ".json"),
          fileStat.mtime.toISOString(),
        );
        const { slides: _slides, ...summary } = parsed;
        decks.push(summary);
      } catch {
        // Skip invalid deck JSON rather than breaking the listing.
      }
    }
    return {
      available: true,
      decks: decks.sort((a, b) => a.episode.localeCompare(b.episode, "zh-CN") || a.id.localeCompare(b.id, "zh-CN")),
    };
  }

  async function readDeck(deckId: string): Promise<StudioOpsDeckDetail> {
    const safeRoot = await resolveSafeRoot();
    if (!safeRoot) {
      throw new StudioOpsError("ops_unavailable", "运营管家本地数据目录尚未初始化。");
    }
    const cleanId = deckId.trim();
    if (!cleanId || !/^[a-zA-Z0-9_-]+$/.test(cleanId)) {
      throw new StudioOpsError("invalid_path", "演示模板 ID 包含非法字符。");
    }
    const targetPath = resolve(safeRoot, "decks", `${cleanId}.json`);
    if (!isInsideRoot(safeRoot, targetPath)) {
      throw new StudioOpsError("invalid_path", "演示模板路径超出了 ops-workspace 范围。");
    }
    let fileStat;
    try {
      fileStat = await lstat(targetPath);
    } catch {
      throw new StudioOpsError("deck_not_found", `未找到演示模板：${cleanId}`);
    }
    if (!fileStat.isFile() || fileStat.isSymbolicLink()) {
      throw new StudioOpsError("deck_not_found", `演示模板不可读：${cleanId}`);
    }
    const resolvedTarget = await realpath(targetPath);
    if (!isInsideRoot(safeRoot, resolvedTarget)) {
      throw new StudioOpsError("invalid_path", "演示模板真实路径超出了 ops-workspace 边界。");
    }
    let raw;
    try {
      raw = JSON.parse(await readFile(resolvedTarget, "utf8"));
    } catch {
      throw new StudioOpsError("invalid_data", `演示模板 JSON 格式错误：${cleanId}`);
    }
    return parseDeckObject(raw, cleanId, fileStat.mtime.toISOString());
  }

  return {
    opsRoot,
    getStatus,
    getOverview,
    readDocument,
    readAsset,
    readAccountAnalytics,
    updateTodoStatus,
    updateAccountAvatar,
    listDecks,
    readDeck,
  };
}
