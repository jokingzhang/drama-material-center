import { responseError } from "./http";
import type {
  StudioOpsAccount,
  StudioOpsAccountAnalytics,
  StudioOpsDeckDetail,
  StudioOpsDeckSummary,
  StudioOpsDocumentDetail,
  StudioOpsOverview,
  StudioOpsStatus,
  StudioOpsTodo,
  StudioOpsTodoStatus,
} from "../../server/studioOpsCatalog";

export type {
  StudioOpsAccount,
  StudioOpsAccountAnalytics,
  StudioOpsAccountHandle,
  StudioOpsColor,
  StudioOpsDeckAspect,
  StudioOpsDeckDetail,
  StudioOpsDeckSlide,
  StudioOpsDeckSlideType,
  StudioOpsDeckSummary,
  StudioOpsDiagnostic,
  StudioOpsDocumentDetail,
  StudioOpsDocumentSummary,
  StudioOpsHistoryPlatformPoint,
  StudioOpsHistoryPoint,
  StudioOpsMetric,
  StudioOpsOverview,
  StudioOpsPlatformRecentPost,
  StudioOpsPlatformSnapshot,
  StudioOpsPlatformStat,
  StudioOpsPostEntry,
  StudioOpsPostPlatformMetric,
  StudioOpsProject,
  StudioOpsSeriesEpisode,
  StudioOpsState,
  StudioOpsStatus,
  StudioOpsTodo,
  StudioOpsTodoBucket,
  StudioOpsTodoStatus,
  StudioOpsTodoTimeSlot,
  StudioOpsTodosFile,
  StudioOpsTone,
} from "../../server/studioOpsCatalog";

const OVERVIEW_CACHE_KEY = "drama-material-center:studio-ops-overview-cache:v3";
let memoryOverviewCache: StudioOpsOverview | null = null;
const analyticsMemoryCache = new Map<string, StudioOpsAccountAnalytics | null>();

function persistAnalyticsCache(accountId: string, analytics: StudioOpsAccountAnalytics | null) {
  analyticsMemoryCache.set(accountId, analytics);
  try {
    window.localStorage.setItem(
      `drama-material-center:studio-ops-analytics:${accountId}`,
      JSON.stringify(analytics),
    );
  } catch {
    // Ignore storage failures.
  }
}

export function getCachedStudioOpsOverview(): StudioOpsOverview | null {
  if (memoryOverviewCache) return memoryOverviewCache;
  try {
    const raw = window.localStorage.getItem(OVERVIEW_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StudioOpsOverview;
    if (parsed && typeof parsed === "object" && typeof parsed.available === "boolean") {
      memoryOverviewCache = parsed;
      if (parsed.analyticsByAccount) {
        for (const [accountId, data] of Object.entries(parsed.analyticsByAccount)) {
          analyticsMemoryCache.set(accountId, data);
        }
      }
      return parsed;
    }
  } catch {
    // Ignore storage parse failures.
  }
  return null;
}

export function setCachedStudioOpsOverview(next: StudioOpsOverview) {
  memoryOverviewCache = next;
  if (next.analyticsByAccount) {
    for (const [accountId, data] of Object.entries(next.analyticsByAccount)) {
      persistAnalyticsCache(accountId, data);
    }
  }
  try {
    window.localStorage.setItem(OVERVIEW_CACHE_KEY, JSON.stringify(next));
  } catch {
    // Ignore quota/privacy storage errors.
  }
}

export async function getStudioOpsStatus(signal?: AbortSignal): Promise<StudioOpsStatus> {
  const response = await fetch("/api/studio-ops/status", { signal, cache: "no-store" });
  if (!response.ok) return { available: false };
  return (await response.json()) as StudioOpsStatus;
}

export async function getStudioOpsOverview(signal?: AbortSignal): Promise<StudioOpsOverview> {
  const response = await fetch("/api/studio-ops/overview?lite=1&includeAnalytics=1", { signal, cache: "no-store" });
  if (!response.ok) throw await responseError(response, "无法读取运营管家数据");
  const data = (await response.json()) as StudioOpsOverview;
  setCachedStudioOpsOverview(data);
  return data;
}

export async function getStudioOpsDocument(path: string, signal?: AbortSignal): Promise<StudioOpsDocumentDetail> {
  const response = await fetch(`/api/studio-ops/doc?path=${encodeURIComponent(path)}`, { signal, cache: "no-store" });
  if (!response.ok) throw await responseError(response, "无法读取运营文档");
  return (await response.json()) as StudioOpsDocumentDetail;
}

export async function getStudioOpsDecks(signal?: AbortSignal): Promise<{ available: boolean; decks: StudioOpsDeckSummary[] }> {
  const response = await fetch("/api/studio-ops/decks", { signal, cache: "no-store" });
  if (!response.ok) throw await responseError(response, "无法读取分享演播模板列表");
  return (await response.json()) as { available: boolean; decks: StudioOpsDeckSummary[] };
}

export async function getStudioOpsDeck(deckId: string, signal?: AbortSignal): Promise<StudioOpsDeckDetail> {
  const response = await fetch(`/api/studio-ops/decks/${encodeURIComponent(deckId)}`, { signal, cache: "no-store" });
  if (!response.ok) throw await responseError(response, "无法读取分享演播模板");
  return (await response.json()) as StudioOpsDeckDetail;
}

export async function updateStudioOpsTodoStatus(todoId: string, status: StudioOpsTodoStatus): Promise<StudioOpsTodo> {
  const response = await fetch(`/api/studio-ops/todos/${encodeURIComponent(todoId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!response.ok) throw await responseError(response, "更新待办状态失败");
  const payload = (await response.json()) as { item: StudioOpsTodo };
  return payload.item;
}

export function studioOpsAssetUrl(path: string, version?: string): string {
  const params = new URLSearchParams({ path });
  if (version) params.set("v", version);
  return `/api/studio-ops/asset?${params.toString()}`;
}

export async function uploadStudioOpsAccountAvatar(
  accountId: string,
  file: File,
): Promise<{ account: StudioOpsAccount; avatarPath: string }> {
  const response = await fetch(`/api/studio-ops/accounts/${encodeURIComponent(accountId)}/avatar`, {
    method: "POST",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
  if (!response.ok) throw await responseError(response, "上传账号头像失败");
  return (await response.json()) as { account: StudioOpsAccount; avatarPath: string };
}

export function getCachedStudioOpsAccountAnalytics(accountId: string): StudioOpsAccountAnalytics | null | undefined {
  if (analyticsMemoryCache.has(accountId)) {
    return analyticsMemoryCache.get(accountId);
  }
  try {
    const raw = window.localStorage.getItem(`drama-material-center:studio-ops-analytics:${accountId}`);
    if (!raw) return undefined;
    const parsed = JSON.parse(raw) as StudioOpsAccountAnalytics | null;
    analyticsMemoryCache.set(accountId, parsed);
    return parsed;
  } catch {
    return undefined;
  }
}

export async function getStudioOpsAccountAnalytics(
  accountId: string,
  signal?: AbortSignal,
): Promise<StudioOpsAccountAnalytics | null> {
  const response = await fetch(`/api/studio-ops/accounts/${encodeURIComponent(accountId)}/analytics`, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await responseError(response, "无法读取账号历史分析数据");
  const payload = (await response.json()) as { analytics: StudioOpsAccountAnalytics | null };
  persistAnalyticsCache(accountId, payload.analytics);
  return payload.analytics;
}

export function formatDaysUntil(dueDate?: string, now = new Date()): { label: string; overdue: boolean } | undefined {
  if (!dueDate || !/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) return undefined;
  const [year, month, day] = dueDate.split("-").map(Number);
  const targetUtc = Date.UTC(year, month - 1, day);
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const diffDays = Math.round((targetUtc - todayUtc) / (24 * 60 * 60 * 1000));
  if (diffDays === 0) return { label: "就是今天", overdue: false };
  if (diffDays > 0) return { label: `还有 ${diffDays} 天`, overdue: false };
  return { label: `已过 ${Math.abs(diffDays)} 天`, overdue: true };
}
