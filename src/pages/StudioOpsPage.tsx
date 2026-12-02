import {
  Archive,
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  BrainCircuit,
  CalendarClock,
  Camera,
  Check,
  ChevronDown,
  Clapperboard,
  Clock3,
  Coffee,
  Compass,
  Copy,
  FileText,
  Flame,
  HelpCircle,
  Hourglass,
  Layers,
  RefreshCw,
  Target,
  TrendingDown,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ChangeEvent, type CSSProperties } from "react";
import ReactMarkdown from "react-markdown";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import { BrandMark } from "../components/BrandMark";
import { StudioOpsAccountAnalyticsPanel } from "../components/StudioOpsAccountAnalytics";
import { ThemeToggle } from "../components/ThemeToggle";
import { projectStoryOverviewPath, studioOpsAccountPath, studioOpsDeckPath, studioOpsPath } from "../lib/routes";
import { updateSpotlightPosition } from "../lib/studioMotion";
import {
  formatDaysUntil,
  getCachedStudioOpsAccountAnalytics,
  getCachedStudioOpsOverview,
  getStudioOpsAccountAnalytics,
  getStudioOpsDocument,
  getStudioOpsOverview,
  setCachedStudioOpsOverview,
  studioOpsAssetUrl,
  updateStudioOpsTodoStatus,
  uploadStudioOpsAccountAvatar,
  type StudioOpsAccount,
  type StudioOpsAccountAnalytics,
  type StudioOpsColor,
  type StudioOpsDocumentDetail,
  type StudioOpsOverview,
  type StudioOpsPlatformSnapshot,
  type StudioOpsTodo,
  type StudioOpsTodoBucket,
  type StudioOpsTodoTimeSlot,
  type StudioOpsTone,
} from "../lib/studioOps";
import "../studioOps.css";

type OpsTab = "todos" | "accounts";

const OPEN_ACCOUNTS_STORAGE_KEY = "drama-material-center:studio-ops-open-accounts";

function readStoredOpenAccounts(): string[] {
  try {
    const raw = window.sessionStorage.getItem(OPEN_ACCOUNTS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is string => typeof item === "string" && item.trim().length > 0);
  } catch {
    return [];
  }
}

function writeStoredOpenAccounts(ids: string[]) {
  try {
    window.sessionStorage.setItem(OPEN_ACCOUNTS_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Ignore storage write failures in restricted environments.
  }
}

const BUCKET_META: Array<{
  key: StudioOpsTodoBucket;
  label: string;
  description: string;
  icon: typeof Flame;
}> = [
  { key: "now", label: "近期必做", description: "当前最优先推进的动作", icon: Flame },
  { key: "waiting", label: "外部等待", description: "等审核意见、平台反馈或前置条件", icon: Hourglass },
  { key: "decide", label: "待调研 / 拍板", description: "想清楚或验证后再重投入", icon: HelpCircle },
  { key: "later", label: "中长期池", description: "先记下不遗漏，暂不占当下精力", icon: Layers },
];

const TIME_SLOT_LABELS: Record<StudioOpsTodoTimeSlot, string> = {
  fragment: "摸鱼碎片 10~20m",
  deep: "整块时间 1~2h",
  any: "随时可做",
};

function resolveTodoColor(item: StudioOpsTodo): StudioOpsColor {
  if (item.color) return item.color;
  const label = (item.category ?? "").toLowerCase();
  if (label.includes("短剧") || label.includes("剧") || label.includes("制作")) return "purple";
  if (label.includes("调研") || label.includes("对标") || label.includes("研究")) return "blue";
  if (label.includes("账号") || label.includes("运营")) return "amber";
  if (label.includes("宣发") || label.includes("引流") || label.includes("变现")) return "green";
  if (label.includes("审核") || label.includes("版权") || label.includes("平台")) return "rose";
  return "neutral";
}

function toneClass(tone?: StudioOpsTone) {
  return `ops-tone-${tone ?? "neutral"}`;
}

function formatUpdatedAt(value?: string) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function formatCompactNumber(value: number): string {
  return new Intl.NumberFormat("zh-CN").format(value);
}

function parseTab(value: string | null): OpsTab {
  if (value === "accounts") return "accounts";
  return "todos";
}

function getAccountInitials(name: string): string {
  const cleaned = name.replace(/[（(].*?[）)]/g, "").trim();
  return Array.from(cleaned).slice(0, 2).join("") || "账";
}

function platformAccentClass(platform: string): string {
  if (platform.includes("小红书")) return "is-xhs";
  if (platform.includes("抖音")) return "is-douyin";
  return "is-generic";
}

function computeAggregateStats(snapshots: StudioOpsPlatformSnapshot[]) {
  const totalFollowers = snapshots.reduce((sum, item) => sum + (item.followers || 0), 0);
  const totalLikes = snapshots.reduce((sum, item) => sum + (item.likes || 0), 0);
  const latestSync = snapshots.map((item) => item.syncedAt).filter(Boolean).sort().pop();
  return { totalFollowers, totalLikes, latestSync };
}

function staggerStyle(index: number): CSSProperties {
  return { "--stagger-index": index } as CSSProperties;
}

export function StudioOpsPage() {
  const navigate = useNavigate();
  const { accountId: rawAccountId } = useParams();
  const [searchParams] = useSearchParams();
  const selectedAccountId = rawAccountId ? decodeURIComponent(rawAccountId) : "";
  const activeTab: OpsTab = selectedAccountId ? "accounts" : parseTab(searchParams.get("tab"));
  const activeNavKey = selectedAccountId ? `account:${selectedAccountId}` : activeTab;

  const [overview, setOverview] = useState<StudioOpsOverview | null>(() => getCachedStudioOpsOverview());
  const [loading, setLoading] = useState(() => !getCachedStudioOpsOverview());
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const [savingTodoId, setSavingTodoId] = useState("");
  const [uploadingAvatarId, setUploadingAvatarId] = useState("");
  const [avatarBust, setAvatarBust] = useState<Record<string, string>>({});
  const [copiedBioKey, setCopiedBioKey] = useState("");
  const [activeBioPlatform, setActiveBioPlatform] = useState<string>("");

  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [bucketFilter, setBucketFilter] = useState<StudioOpsTodoBucket | "all">("all");
  const [slotFilter, setSlotFilter] = useState<StudioOpsTodoTimeSlot | "all">("all");
  const [doneDrawerOpen, setDoneDrawerOpen] = useState(false);

  const [selectedTodoId, setSelectedTodoId] = useState<string>("");
  const [todoDrawerDoc, setTodoDrawerDoc] = useState<StudioOpsDocumentDetail | null>(null);
  const [todoDrawerLoading, setTodoDrawerLoading] = useState(false);
  const [todoDrawerError, setTodoDrawerError] = useState("");

  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archiveDoc, setArchiveDoc] = useState<StudioOpsDocumentDetail | null>(null);
  const [archiveLoading, setArchiveLoading] = useState(false);
  const [archiveError, setArchiveError] = useState("");
  const [accountAnalytics, setAccountAnalytics] = useState<StudioOpsAccountAnalytics | null>(() =>
    selectedAccountId ? (getCachedStudioOpsAccountAnalytics(selectedAccountId) ?? null) : null,
  );
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [openAccountIds, setOpenAccountIds] = useState<string[]>(() => {
    const stored = readStoredOpenAccounts();
    if (selectedAccountId && !stored.includes(selectedAccountId)) {
      return [...stored, selectedAccountId];
    }
    return stored;
  });

  const tabsListRef = useRef<HTMLDivElement | null>(null);
  const tabItemRefs = useRef<Record<string, HTMLElement | null>>({});
  const [tabIndicator, setTabIndicator] = useState<{ left: number; width: number; ready: boolean }>({
    left: 0,
    width: 0,
    ready: false,
  });

  const refresh = useCallback(async () => {
    setSyncing(true);
    setError("");
    try {
      const next = await getStudioOpsOverview();
      setOverview(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法读取运营管家数据");
    } finally {
      setLoading(false);
      setSyncing(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const hasCache = Boolean(getCachedStudioOpsOverview());
    if (!hasCache) setLoading(true);
    setSyncing(true);
    setError("");
    getStudioOpsOverview(controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) setOverview(next);
      })
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "无法读取运营管家数据");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
          setSyncing(false);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    setArchiveOpen(false);
    setArchiveDoc(null);
    setArchiveError("");
    setActiveBioPlatform("");
  }, [selectedAccountId]);

  useEffect(() => {
    if (!selectedAccountId) {
      setAccountAnalytics(null);
      setAnalyticsLoading(false);
      return;
    }
    const bundled = overview?.analyticsByAccount?.[selectedAccountId];
    if (bundled) {
      setAccountAnalytics(bundled);
      setAnalyticsLoading(false);
      return;
    }
    const cached = getCachedStudioOpsAccountAnalytics(selectedAccountId);
    if (cached !== undefined) {
      setAccountAnalytics(cached);
      setAnalyticsLoading(false);
    } else {
      setAccountAnalytics(null);
      setAnalyticsLoading(true);
    }
    const controller = new AbortController();
    getStudioOpsAccountAnalytics(selectedAccountId, controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) setAccountAnalytics(next);
      })
      .catch(() => {
        // Non-fatal: account can still render overview cards without historical file.
      })
      .finally(() => {
        if (!controller.signal.aborted) setAnalyticsLoading(false);
      });
    return () => controller.abort();
  }, [selectedAccountId, overview?.analyticsByAccount]);

  useEffect(() => {
    writeStoredOpenAccounts(openAccountIds);
  }, [openAccountIds]);

  useEffect(() => {
    if (!selectedAccountId) return;
    setOpenAccountIds((current) => (current.includes(selectedAccountId) ? current : [...current, selectedAccountId]));
  }, [selectedAccountId]);

  useEffect(() => {
    if (!overview?.available) return;
    const validIds = new Set(overview.state.accounts.map((account) => account.id));
    setOpenAccountIds((current) => {
      const filtered = current.filter((id) => validIds.has(id));
      return filtered.length === current.length ? current : filtered;
    });
  }, [overview?.available, overview?.state.accounts]);

  const openAccountTabs = useMemo(() => {
    const accounts = overview?.state.accounts ?? [];
    const byId = new Map(accounts.map((account) => [account.id, account]));
    return openAccountIds
      .map((id) => byId.get(id))
      .filter((account): account is StudioOpsAccount => Boolean(account));
  }, [overview?.state.accounts, openAccountIds]);

  const syncTabIndicator = useCallback(() => {
    const listEl = tabsListRef.current;
    const activeEl = tabItemRefs.current[activeNavKey];
    if (!listEl || !activeEl) {
      setTabIndicator((current) => (current.ready ? { ...current, ready: false } : current));
      return;
    }
    const listRect = listEl.getBoundingClientRect();
    const itemRect = activeEl.getBoundingClientRect();
    setTabIndicator({
      left: itemRect.left - listRect.left + listEl.scrollLeft,
      width: itemRect.width,
      ready: true,
    });
  }, [activeNavKey]);

  useLayoutEffect(() => {
    syncTabIndicator();
  }, [syncTabIndicator, overview?.available, openAccountTabs.length, overview?.todos.items.length]);

  useEffect(() => {
    const listEl = tabsListRef.current;
    if (!listEl || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => syncTabIndicator());
    observer.observe(listEl);
    window.addEventListener("resize", syncTabIndicator);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", syncTabIndicator);
    };
  }, [syncTabIndicator]);

  function closeAccountTab(accountId: string) {
    const currentIndex = openAccountIds.indexOf(accountId);
    const nextIds = openAccountIds.filter((id) => id !== accountId);
    setOpenAccountIds(nextIds);

    if (selectedAccountId === accountId) {
      const fallbackId = nextIds[Math.max(0, currentIndex - 1)] ?? nextIds[0];
      if (fallbackId) {
        navigate(studioOpsAccountPath(fallbackId));
      } else {
        navigate(studioOpsPath("accounts"));
      }
    }
  }

  const selectedAccountEntry = useMemo(() => {
    if (!selectedAccountId || !overview?.state.accounts.length) return null;
    const index = overview.state.accounts.findIndex((candidate) => candidate.id === selectedAccountId);
    if (index === -1) return null;
    return { account: overview.state.accounts[index], index };
  }, [overview?.state.accounts, selectedAccountId]);

  const selectedTodo = useMemo(() => {
    if (!selectedTodoId || !overview?.todos.items.length) return null;
    return overview.todos.items.find((candidate) => candidate.id === selectedTodoId) ?? null;
  }, [overview?.todos.items, selectedTodoId]);

  useEffect(() => {
    if (activeTab !== "todos" && selectedTodoId) {
      setSelectedTodoId("");
    }
  }, [activeTab, selectedTodoId]);

  useEffect(() => {
    if (!selectedTodo) {
      setTodoDrawerDoc(null);
      setTodoDrawerLoading(false);
      setTodoDrawerError("");
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSelectedTodoId("");
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selectedTodo]);

  useEffect(() => {
    const docPath = selectedTodo?.docPath;
    if (!docPath || !overview?.available) {
      setTodoDrawerDoc(null);
      setTodoDrawerLoading(false);
      setTodoDrawerError("");
      return;
    }
    const controller = new AbortController();
    setTodoDrawerDoc(null);
    setTodoDrawerLoading(true);
    setTodoDrawerError("");
    getStudioOpsDocument(docPath, controller.signal)
      .then((detail) => {
        if (!controller.signal.aborted) setTodoDrawerDoc(detail);
      })
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setTodoDrawerError(reason instanceof Error ? reason.message : "读取配套详细方案失败");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setTodoDrawerLoading(false);
      });
    return () => controller.abort();
  }, [selectedTodo?.docPath, overview?.available, overview?.todos.updatedAt]);

  useEffect(() => {
    const docPath = selectedAccountEntry?.account.docPath;
    if (!archiveOpen || !docPath || !overview?.available) {
      return;
    }
    const controller = new AbortController();
    setArchiveLoading(true);
    setArchiveError("");
    getStudioOpsDocument(docPath, controller.signal)
      .then((detail) => {
        if (!controller.signal.aborted) setArchiveDoc(detail);
      })
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setArchiveError(reason instanceof Error ? reason.message : "读取账号补充笔记失败");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setArchiveLoading(false);
      });
    return () => controller.abort();
  }, [archiveOpen, selectedAccountEntry?.account.docPath, overview?.available, overview?.state.updatedAt]);

  function switchTab(nextTab: OpsTab) {
    navigate(studioOpsPath(nextTab));
  }

  async function toggleTodo(item: StudioOpsTodo) {
    const nextStatus = item.status === "done" ? "todo" : "done";
    setSavingTodoId(item.id);
    setError("");
    try {
      const updated = await updateStudioOpsTodoStatus(item.id, nextStatus);
      setOverview((current) => {
        if (!current) return current;
        const nextOverview: StudioOpsOverview = {
          ...current,
          todos: {
            ...current.todos,
            updatedAt: new Date().toISOString(),
            items: current.todos.items.map((candidate) => (candidate.id === updated.id ? updated : candidate)),
          },
        };
        setCachedStudioOpsOverview(nextOverview);
        return nextOverview;
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "更新待办状态失败");
    } finally {
      setSavingTodoId("");
    }
  }

  async function handleAvatarChange(accountId: string, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setUploadingAvatarId(accountId);
    setError("");
    try {
      const result = await uploadStudioOpsAccountAvatar(accountId, file);
      const stamp = String(Date.now());
      setAvatarBust((current) => ({ ...current, [accountId]: stamp }));
      setOverview((current) => {
        if (!current) return current;
        const nextOverview: StudioOpsOverview = {
          ...current,
          state: {
            ...current.state,
            updatedAt: new Date().toISOString(),
            accounts: current.state.accounts.map((acc) =>
              acc.id === accountId ? { ...acc, avatar: result.avatarPath } : acc,
            ),
          },
        };
        setCachedStudioOpsOverview(nextOverview);
        return nextOverview;
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "上传账号头像失败");
    } finally {
      setUploadingAvatarId("");
    }
  }

  async function handleCopyBio(key: string, bio: string) {
    try {
      await navigator.clipboard.writeText(bio);
      setCopiedBioKey(key);
      window.setTimeout(() => {
        setCopiedBioKey((current) => (current === key ? "" : current));
      }, 2000);
    } catch {
      setError("复制失败，请手动选中简介复制");
    }
  }

  const accountNames = useMemo(() => {
    const map = new Map<string, string>();
    for (const account of overview?.state.accounts ?? []) {
      map.set(account.id, account.name);
    }
    return map;
  }, [overview?.state.accounts]);

  const categories = useMemo(() => {
    const seen = new Map<string, StudioOpsColor>();
    for (const item of overview?.todos.items ?? []) {
      if (item.status === "done") continue;
      const label = item.category || "未分类";
      if (!seen.has(label)) {
        seen.set(label, resolveTodoColor(item));
      }
    }
    return Array.from(seen.entries()).map(([label, color]) => ({ label, color }));
  }, [overview?.todos.items]);

  const { pendingTodos, doneTodos } = useMemo(() => {
    const items = overview?.todos.items ?? [];
    const matchesFilters = (item: StudioOpsTodo) => {
      const itemCategory = item.category || "未分类";
      if (categoryFilter !== "all" && itemCategory !== categoryFilter) return false;
      if (bucketFilter !== "all" && item.bucket !== bucketFilter) return false;
      if (slotFilter !== "all" && item.timeSlot !== slotFilter) return false;
      return true;
    };
    const pending: StudioOpsTodo[] = [];
    const done: StudioOpsTodo[] = [];
    for (const item of items) {
      if (item.status === "done") {
        done.push(item);
      } else if (matchesFilters(item)) {
        pending.push(item);
      }
    }
    return { pendingTodos: pending, doneTodos: done };
  }, [overview?.todos.items, categoryFilter, bucketFilter, slotFilter]);

  const todoTelemetry = useMemo(() => {
    const items = overview?.todos.items ?? [];
    const openItems = items.filter((item) => item.status !== "done");
    const done = items.length - openItems.length;
    const countsByBucket: Record<StudioOpsTodoBucket, number> = { now: 0, waiting: 0, decide: 0, later: 0 };
    for (const item of openItems) {
      countsByBucket[item.bucket] += 1;
    }
    return {
      total: items.length,
      done,
      open: openItems.length,
      countsByBucket,
    };
  }, [overview?.todos.items]);

  function resolveAvatarSrc(account: StudioOpsAccount): string | undefined {
    if (!account.avatar) return undefined;
    return studioOpsAssetUrl(account.avatar, avatarBust[account.id] ?? overview?.state.updatedAt);
  }

  function renderAvatar(account: StudioOpsAccount, size: "xs" | "md" | "lg") {
    const src = resolveAvatarSrc(account);
    const initials = getAccountInitials(account.name);
    return (
      <span className={`ops-avatar ops-avatar-${size} ${toneClass(account.tone)}`} aria-hidden={size === "xs"}>
        {src ? <img src={src} alt={account.name} loading="lazy" /> : <span className="ops-avatar-fallback">{initials}</span>}
      </span>
    );
  }

  function renderTodoItem(item: StudioOpsTodo, index: number, options?: { showAccountLink?: boolean }) {
    const isDone = item.status === "done";
    const isSelected = selectedTodoId === item.id;
    const hasDoc = Boolean(item.docPath);
    const color = resolveTodoColor(item);
    const categoryLabel = item.category || "未分类";
    const countdown = !isDone ? formatDaysUntil(item.dueDate) : undefined;
    const linkedAccount = options?.showAccountLink && item.accountId ? accountNames.get(item.accountId) : undefined;
    const secondaryTags = [
      item.timeSlot ? TIME_SLOT_LABELS[item.timeSlot] : undefined,
      ...(item.tags ?? []),
    ].filter((value): value is string => Boolean(value));

    const openDrawer = () => setSelectedTodoId(item.id);

    return (
      <li
        className={`ops-todo-item ops-cat-${color} is-clickable${isDone ? " is-done" : ""}${isSelected ? " is-selected" : ""}`}
        style={staggerStyle(Math.min(index, 8))}
        key={item.id}
      >
        <button
          type="button"
          className={`ops-todo-check${isDone ? " is-done" : ""}`}
          aria-label={isDone ? `恢复待办：${item.title}` : `标记完成：${item.title}`}
          aria-pressed={isDone}
          disabled={savingTodoId === item.id}
          onClick={() => void toggleTodo(item)}
        >
          <Check size={13} strokeWidth={3} />
        </button>
        <div
          className="ops-todo-body"
          role="button"
          tabIndex={0}
          aria-label={`查看待办详情：${item.title}`}
          onClick={openDrawer}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              openDrawer();
            }
          }}
        >
          <div className="ops-todo-head">
            <span className={`ops-cat-indicator ops-cat-${color}`}>
              <span className="ops-cat-dot" aria-hidden="true" />
              {categoryLabel}
            </span>
            <span className="ops-todo-title">{item.title}</span>
            {item.status === "in_progress" && (
              <span className="ops-status-pill ops-tone-info">
                <span className="ops-pulse-dot" aria-hidden="true" />
                进行中
              </span>
            )}
            {countdown && (
              <span className={`ops-status-pill ${countdown.overdue ? "ops-tone-danger" : "ops-tone-warning"}`}>
                <CalendarClock size={11} />
                {item.dueDate} · {countdown.label}
              </span>
            )}
          </div>
          {item.detail && <p className={`ops-todo-detail${hasDoc ? " is-clamped" : ""}`}>{item.detail}</p>}
          {(secondaryTags.length > 0 || linkedAccount || item.workspaceProjectId || hasDoc) && (
            <div className="ops-todo-meta">
              {secondaryTags.length > 0 && (
                <span className="ops-todo-meta-text">{secondaryTags.join(" · ")}</span>
              )}
              <div className="ops-todo-links" onClick={(event) => event.stopPropagation()}>
                {hasDoc && (
                  <button
                    type="button"
                    className="ops-link-chip is-doc"
                    onClick={openDrawer}
                  >
                    <FileText size={11} />
                    完整方案
                  </button>
                )}
                {linkedAccount && item.accountId && (
                  <Link className="ops-link-chip" to={studioOpsAccountPath(item.accountId)}>
                    @{linkedAccount}
                  </Link>
                )}
                {item.workspaceProjectId && (
                  <Link className="ops-link-chip is-project" to={projectStoryOverviewPath(item.workspaceProjectId)}>
                    短剧项目 <ArrowRight size={11} />
                  </Link>
                )}
              </div>
            </div>
          )}
        </div>
      </li>
    );
  }

  function renderPlatformCard(snapshot: StudioOpsPlatformSnapshot, index: number) {
    const progressPct =
      snapshot.followerTarget && snapshot.followerTarget > 0
        ? Math.min(100, Math.round((snapshot.followers / snapshot.followerTarget) * 100))
        : undefined;
    const accent = platformAccentClass(snapshot.platform);

    return (
      <article
        key={`${snapshot.platform}-${snapshot.accountHandle ?? index}`}
        className={`ops-platform-card ${accent}${snapshot.primary ? " is-primary" : ""} ops-spotlight`}
        style={staggerStyle(index)}
        onPointerMove={updateSpotlightPosition}
      >
        <header className="ops-platform-head">
          <div className="ops-platform-brand">
            <span className={`ops-platform-badge ${accent}`}>{snapshot.platform}</span>
            {snapshot.primary && <span className="ops-primary-chip">主阵地</span>}
            {snapshot.accountHandle && <code className="ops-handle-code">@{snapshot.accountHandle}</code>}
          </div>
          <div className="ops-platform-head-right">
            {snapshot.period && <span className="ops-period-tag ops-mono">{snapshot.period}</span>}
            {snapshot.creatorUrl && (
              <a
                className="ops-ext-link"
                href={snapshot.creatorUrl}
                target="_blank"
                rel="noreferrer"
                title={`打开${snapshot.platform}创作者后台`}
              >
                后台 <ArrowUpRight size={12} />
              </a>
            )}
          </div>
        </header>

        <div className="ops-platform-core-stats">
          <div className="ops-core-stat">
            <strong className="ops-mono">{formatCompactNumber(snapshot.followers)}</strong>
            <span>粉丝数</span>
          </div>
          {typeof snapshot.likes === "number" && (
            <div className="ops-core-stat">
              <strong className="ops-mono">{formatCompactNumber(snapshot.likes)}</strong>
              <span>{snapshot.likesLabel || "获赞"}</span>
            </div>
          )}
          {typeof snapshot.following === "number" && (
            <div className="ops-core-stat">
              <strong className="ops-mono">{formatCompactNumber(snapshot.following)}</strong>
              <span>关注</span>
            </div>
          )}
          {snapshot.status && (
            <div className="ops-core-status">
              <span className="ops-platform-state-dot" aria-hidden="true" />
              <span>{snapshot.status}</span>
            </div>
          )}
        </div>

        {progressPct !== undefined && snapshot.followerTarget && (
          <div className="ops-milestone-bar">
            <div className="ops-milestone-meta">
              <span>500 有效粉门槛进度</span>
              <strong className="ops-mono">
                {formatCompactNumber(snapshot.followers)} / {formatCompactNumber(snapshot.followerTarget)} ({progressPct}%)
              </strong>
            </div>
            <div className="ops-progress-track">
              <span className={`ops-progress-fill ${accent}`} style={{ width: `${Math.max(progressPct, snapshot.followers > 0 ? 3 : 0)}%` }} />
            </div>
          </div>
        )}

        {snapshot.metrics && snapshot.metrics.length > 0 && (
          <div className="ops-metrics-grid">
            {snapshot.metrics.map((metric) => (
              <div className="ops-metric-tile" key={metric.label}>
                <span className="ops-metric-label">{metric.label}</span>
                <div className="ops-metric-val-row">
                  <strong className="ops-mono">{metric.value}</strong>
                  {metric.delta && (
                    <span className={`ops-delta is-${metric.deltaTone ?? "flat"} ops-mono`}>
                      {metric.deltaTone === "up" && <TrendingUp size={11} />}
                      {metric.deltaTone === "down" && <TrendingDown size={11} />}
                      {metric.delta}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {snapshot.recentPost && (
          <div className="ops-recent-post">
            <span className="ops-recent-tag">最近发布</span>
            <span className="ops-recent-title" title={snapshot.recentPost.title}>{snapshot.recentPost.title}</span>
            {snapshot.recentPost.metricsText && (
              <span className="ops-recent-meta">{snapshot.recentPost.metricsText}</span>
            )}
          </div>
        )}
      </article>
    );
  }

  return (
    <div className="app-shell ops-shell ops-console">
      <header className="app-header ops-console-header">
        <div className="brand-block">
          <BrandMark />
          <div>
            <strong>{overview?.available ? overview.state.studioName : "运营管家"}</strong>
            <span>{overview?.state.tagline || "DIRECTOR OPS CONSOLE · LOCAL TRUTH SOURCE"}</span>
          </div>
        </div>
        <div className="header-actions">
          <ThemeToggle />
          <Link className="course-link" to={studioOpsDeckPath()}>
            <Clapperboard size={17} />
            <span className="responsive-action-label" data-compact-label="演播台">3D 演播台</span>
          </Link>
          <Link className="course-link" to="/knowledge">
            <BrainCircuit size={17} />
            <span className="responsive-action-label" data-compact-label="知识库">导演知识库</span>
          </Link>
          <Link className="course-link" to="/">
            <ArrowLeft size={17} />
            <span className="responsive-action-label" data-compact-label="项目">所有项目</span>
          </Link>
          <button className="secondary-button" type="button" disabled={syncing} onClick={() => void refresh()}>
            <RefreshCw size={16} className={syncing ? "spinning" : ""} />
            <span className="responsive-action-label" data-compact-label="刷新">刷新</span>
          </button>
        </div>
      </header>

      <main className="ops-page">
        <div className="ops-container">
          {error && <div className="ops-alert-banner" role="alert">{error}</div>}
          {overview?.issues.map((issue) => (
            <div className="ops-alert-banner" key={issue} role="status">{issue}</div>
          ))}

          {loading && !overview ? (
            <div className="ops-loading-panel">
              <RefreshCw size={20} className="spinning" />
              <span>正在同步本地运营控制台…</span>
            </div>
          ) : !overview?.available ? (
            <section className="ops-empty-state">
              <Compass size={38} strokeWidth={1.4} />
              <strong>本地运营数据目录尚未初始化</strong>
              <p>
                当前 <code>ops-workspace/</code> 不存在或为空，因此首页已自动隐藏「运营管家」入口。
                从移动硬盘导入私人数据目录，或在对话中调用 <code>studio-ops-assistant</code> 初始化后即可启用。
              </p>
              <Link className="primary-button" to="/"><ArrowLeft size={17} />返回所有项目</Link>
            </section>
          ) : (
            <>
              <nav className="ops-tabs-bar" aria-label="运营管家板块切换">
                <div className="ops-tabs" role="tablist" ref={tabsListRef}>
                  <span
                    className={`ops-tab-indicator${tabIndicator.ready ? " is-ready" : ""}`}
                    aria-hidden="true"
                    style={{
                      width: `${tabIndicator.width}px`,
                      transform: `translate3d(${tabIndicator.left}px, 0, 0)`,
                    }}
                  />
                  <button
                    ref={(el) => {
                      tabItemRefs.current.todos = el;
                    }}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "todos"}
                    className={`ops-tab${activeTab === "todos" ? " is-active" : ""}`}
                    onClick={() => switchTab("todos")}
                  >
                    <Target size={15} />
                    <span>接下来要做</span>
                    <span className="ops-tab-count">{todoTelemetry.open}</span>
                  </button>
                  <button
                    ref={(el) => {
                      tabItemRefs.current.accounts = el;
                    }}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "accounts" && !selectedAccountId}
                    className={`ops-tab${activeTab === "accounts" && !selectedAccountId ? " is-active" : ""}`}
                    onClick={() => switchTab("accounts")}
                  >
                    <Users size={15} />
                    <span>账号数据矩阵</span>
                    <span className="ops-tab-count">{overview.state.accounts.length}</span>
                  </button>
                  {openAccountTabs.map((account) => {
                    const isActiveAccount = selectedAccountId === account.id;
                    const navKey = `account:${account.id}`;
                    return (
                      <div
                        key={account.id}
                        ref={(el) => {
                          tabItemRefs.current[navKey] = el;
                        }}
                        className={`ops-account-tab${isActiveAccount ? " is-active" : ""}`}
                      >
                        <button
                          type="button"
                          role="tab"
                          aria-selected={isActiveAccount}
                          className="ops-account-tab-main"
                          title={account.name}
                          onClick={() => navigate(studioOpsAccountPath(account.id))}
                        >
                          {renderAvatar(account, "xs")}
                          <span className="ops-account-tab-label">{account.name}</span>
                        </button>
                        <button
                          type="button"
                          className="ops-account-tab-close"
                          aria-label={`关闭 ${account.name} 标签`}
                          title="关闭标签"
                          onClick={() => closeAccountTab(account.id)}
                        >
                          <X size={12} />
                        </button>
                      </div>
                    );
                  })}
                </div>

                {overview.state.updatedAt && (
                  <span className="ops-tabs-meta">
                    <span className={`ops-live-dot${syncing ? " is-syncing" : ""}`} aria-hidden="true" />
                    SYNC {formatUpdatedAt(overview.state.updatedAt)}
                  </span>
                )}
              </nav>

              {activeTab === "todos" && (
                <section className="ops-view-stage ops-bucket-stack" key="view-todos" aria-label="接下来要做的事情">
                  <div className="ops-toolbar">
                    <div className="ops-segmented" role="group" aria-label="按推进阶段筛选">
                      <button
                        type="button"
                        className={`ops-seg-btn${bucketFilter === "all" ? " is-active" : ""}`}
                        onClick={() => setBucketFilter("all")}
                      >
                        全部待做
                        <span className="ops-seg-count">{todoTelemetry.open}</span>
                      </button>
                      {BUCKET_META.map((bucket) => (
                        <button
                          key={bucket.key}
                          type="button"
                          className={`ops-seg-btn${bucketFilter === bucket.key ? " is-active" : ""}`}
                          onClick={() => setBucketFilter(bucket.key)}
                        >
                          {bucket.label}
                          {todoTelemetry.countsByBucket[bucket.key] > 0 && (
                            <span className="ops-seg-count">{todoTelemetry.countsByBucket[bucket.key]}</span>
                          )}
                        </button>
                      ))}
                    </div>

                    <div className="ops-toolbar-controls">
                      <button
                        type="button"
                        className={`ops-tool-btn${slotFilter === "fragment" ? " is-active" : ""}`}
                        onClick={() => setSlotFilter((prev) => (prev === "fragment" ? "all" : "fragment"))}
                      >
                        <Coffee size={13} />
                        摸鱼碎片
                      </button>
                      <button
                        type="button"
                        className={`ops-tool-btn${slotFilter === "deep" ? " is-active" : ""}`}
                        onClick={() => setSlotFilter((prev) => (prev === "deep" ? "all" : "deep"))}
                      >
                        <Clock3 size={13} />
                        整块时间
                      </button>
                    </div>
                  </div>

                  {categories.length > 0 && (
                    <div className="ops-category-rail" aria-label="按事项类型筛选">
                      <button
                        type="button"
                        className={`ops-cat-filter${categoryFilter === "all" ? " is-active" : ""}`}
                        onClick={() => setCategoryFilter("all")}
                      >
                        全部类型
                      </button>
                      {categories.map((cat) => (
                        <button
                          key={cat.label}
                          type="button"
                          className={`ops-cat-filter ops-cat-${cat.color}${categoryFilter === cat.label ? " is-active" : ""}`}
                          onClick={() => setCategoryFilter((prev) => (prev === cat.label ? "all" : cat.label))}
                        >
                          <span className="ops-cat-dot" aria-hidden="true" />
                          {cat.label}
                        </button>
                      ))}
                    </div>
                  )}

                  {pendingTodos.length === 0 ? (
                    <div className="ops-empty-state">
                      <Check size={30} />
                      <strong>当前筛选下没有未完成事项</strong>
                      <p>可以切换阶段或时段筛选，或者在对话里安排接下来的推进任务。</p>
                    </div>
                  ) : (
                    BUCKET_META.filter((bucket) => bucketFilter === "all" || bucketFilter === bucket.key).map(
                      (bucket, bucketIndex) => {
                        const items = pendingTodos.filter((item) => item.bucket === bucket.key);
                        if (!items.length) return null;
                        const Icon = bucket.icon;
                        return (
                          <article
                            className={`ops-bucket-card ops-bucket-${bucket.key}`}
                            style={staggerStyle(bucketIndex)}
                            key={bucket.key}
                          >
                            <header className="ops-bucket-header">
                              <div className="ops-bucket-title">
                                <span className="ops-bucket-icon">
                                  <Icon size={15} />
                                </span>
                                <h2>{bucket.label}</h2>
                                <span>{bucket.description}</span>
                              </div>
                              <span className="ops-count-pill ops-mono">{items.length}</span>
                            </header>
                            <ul className="ops-todo-list">
                              {items.map((item, itemIndex) => renderTodoItem(item, itemIndex, { showAccountLink: true }))}
                            </ul>
                          </article>
                        );
                      },
                    )
                  )}

                  {doneTodos.length > 0 && (
                    <section className={`ops-archive-drawer${doneDrawerOpen ? " is-open" : ""}`}>
                      <button
                        type="button"
                        className="ops-archive-summary"
                        aria-expanded={doneDrawerOpen}
                        onClick={() => setDoneDrawerOpen((prev) => !prev)}
                      >
                        <span className="ops-archive-summary-label">
                          <Archive size={15} />
                          <span>已完成归档</span>
                          <span className="ops-count-pill ops-mono">{doneTodos.length}</span>
                        </span>
                        <ChevronDown size={16} className="ops-archive-chevron" />
                      </button>
                      <div className="ops-archive-collapse">
                        <div className="ops-archive-collapse-inner">
                          <ul className="ops-todo-list">
                            {doneTodos.map((item, idx) => renderTodoItem(item, idx, { showAccountLink: true }))}
                          </ul>
                        </div>
                      </div>
                    </section>
                  )}
                </section>
              )}

              {activeTab === "accounts" && !selectedAccountId && (
                <section className="ops-view-stage ops-bucket-stack" key="view-accounts" aria-label="账号列表">
                  {overview.state.accounts.length === 0 ? (
                    <div className="ops-empty-state">
                      <Users size={34} />
                      <strong>还没有登记中的自媒体账号</strong>
                      <p>可以在对话中让助理向 <code>ops-workspace/state.json</code> 增减任意数量的账号。</p>
                    </div>
                  ) : (
                    <div className="ops-card-grid">
                      {overview.state.accounts.map((account, index) => {
                        const snapshots = account.platformSnapshots ?? [];
                        const { totalFollowers, totalLikes, latestSync } = computeAggregateStats(snapshots);
                        const problemCount = account.problems?.length ?? 0;
                        const planCount = account.nextPlans?.length ?? 0;
                        const bioText = account.bio || account.summary || account.positioning;

                        return (
                          <Link
                            className="ops-account-card ops-spotlight"
                            key={account.id}
                            to={studioOpsAccountPath(account.id)}
                            style={staggerStyle(index)}
                            onPointerMove={updateSpotlightPosition}
                          >
                            <header className="ops-account-card-head">
                              <div className="ops-account-identity">
                                {renderAvatar(account, "md")}
                                <div className="ops-account-titles">
                                  <h2>{account.name}</h2>
                                  <p className="ops-entity-sub">{account.role}</p>
                                </div>
                              </div>
                              <span className={`ops-status-pill ${toneClass(account.tone)}`}>{account.status}</span>
                            </header>

                            {snapshots.length > 0 && (
                              <div className="ops-roster-totals">
                                <div className="ops-roster-total-cell">
                                  <strong className="ops-mono">{formatCompactNumber(totalFollowers)}</strong>
                                  <span>全网粉丝</span>
                                </div>
                                <div className="ops-roster-total-cell">
                                  <strong className="ops-mono">{formatCompactNumber(totalLikes)}</strong>
                                  <span>全网赞藏</span>
                                </div>
                                <div className="ops-roster-total-cell">
                                  <strong className="ops-mono">{snapshots.length} 平台</strong>
                                  <span>{latestSync ? `实测 ${latestSync.slice(5)}` : "筹备规划"}</span>
                                </div>
                              </div>
                            )}

                            {snapshots.length > 0 ? (
                              <div className="ops-roster-platforms">
                                {snapshots.map((snap) => {
                                  const pct =
                                    snap.followerTarget && snap.followerTarget > 0
                                      ? Math.min(100, Math.round((snap.followers / snap.followerTarget) * 100))
                                      : undefined;
                                  const accent = platformAccentClass(snap.platform);
                                  const topMetrics = (snap.metrics ?? []).slice(0, 2);
                                  return (
                                    <div className={`ops-roster-plat-row ${accent}`} key={snap.platform}>
                                      <div className="ops-roster-plat-left">
                                        <span className={`ops-platform-badge ${accent}`}>{snap.platform}</span>
                                        <strong className="ops-mono">
                                          {formatCompactNumber(snap.followers)}
                                          {snap.followerTarget ? <small>/{snap.followerTarget} 粉</small> : <small> 粉</small>}
                                        </strong>
                                        {pct !== undefined && (
                                          <span className="ops-mini-bar" aria-hidden="true">
                                            <span className={`ops-mini-bar-fill ${accent}`} style={{ width: `${Math.max(pct, snap.followers > 0 ? 5 : 0)}%` }} />
                                          </span>
                                        )}
                                      </div>
                                      <div className="ops-roster-plat-right ops-mono">
                                        {topMetrics.map((m) => (
                                          <span key={m.label}>
                                            {m.label} <b>{m.value}</b>
                                          </span>
                                        ))}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            ) : (
                              account.followers && <p className="ops-handle-fallback">{account.followers}</p>
                            )}

                            {bioText && (
                              <div className="ops-bio-preview">
                                <span className="ops-micro-label">{account.bio ? "主页简介 BIO" : "账号定位"}</span>
                                <p className="ops-bio-lines">{bioText}</p>
                              </div>
                            )}

                            <footer className="ops-account-card-foot">
                              <div className="ops-foot-counters ops-mono">
                                {problemCount > 0 && <span>卡点 {problemCount}</span>}
                                {planCount > 0 && <span>规划 {planCount}</span>}
                              </div>
                              <span className="ops-enter-cta">
                                查看多平台数据驾驶舱
                                <ArrowRight size={14} />
                              </span>
                            </footer>
                          </Link>
                        );
                      })}
                    </div>
                  )}
                </section>
              )}

              {activeTab === "accounts" && selectedAccountId && (
                <section className="ops-view-stage ops-bucket-stack" key={`view-account-${selectedAccountId}`} aria-label="账号详情">
                  {!selectedAccountEntry ? (
                    <div className="ops-empty-state">
                      <Users size={34} />
                      <strong>未找到对应账号</strong>
                      <p>当前链接中的账号 <code>{selectedAccountId}</code> 不存在，可能已更名或移除。</p>
                      <Link className="primary-button" to={studioOpsPath("accounts")}>
                        <ArrowLeft size={16} /> 返回账号矩阵
                      </Link>
                    </div>
                  ) : (
                    (() => {
                      const { account } = selectedAccountEntry;
                      const snapshots = account.platformSnapshots ?? [];
                      const { totalFollowers, totalLikes, latestSync } = computeAggregateStats(snapshots);
                      const isUploading = uploadingAvatarId === account.id;

                      const bioVariants = snapshots
                        .filter((snap) => Boolean(snap.bio))
                        .map((snap) => ({ key: snap.platform, label: snap.platform, text: snap.bio! }));
                      const fallbackBio = account.bio
                        ? [{ key: "default", label: "通用简介", text: account.bio }]
                        : [];
                      const effectiveBios = bioVariants.length > 0 ? bioVariants : fallbackBio;
                      const currentBioEntry =
                        effectiveBios.find((entry) => entry.key === activeBioPlatform) ?? effectiveBios[0];
                      const isCopied = Boolean(currentBioEntry && copiedBioKey === `${account.id}:${currentBioEntry.key}`);

                      return (
                        <>
                          <article
                            className="ops-account-hero ops-spotlight"
                            onPointerMove={updateSpotlightPosition}
                          >
                            <div className="ops-hero-crumbbar">
                              <Link className="ops-back-link" to={studioOpsPath("accounts")}>
                                <ArrowLeft size={14} />
                                返回账号矩阵
                              </Link>
                              <div className="ops-hero-crumb-right">
                                {(accountAnalytics?.syncedAt || latestSync) && (
                                  <span className="ops-sync-badge ops-mono">
                                    <BarChart3 size={12} />
                                    实测同步 {accountAnalytics?.syncedAt || latestSync}
                                  </span>
                                )}
                                <span className={`ops-status-pill ${toneClass(account.tone)}`}>{account.status}</span>
                              </div>
                            </div>

                            <div className={`ops-hero-body${currentBioEntry ? "" : " is-single"}`}>
                              <div className="ops-hero-left">
                                <div className="ops-hero-profile">
                                  <label
                                    className={`ops-avatar-upload${isUploading ? " is-uploading" : ""}`}
                                    title="点击上传或更换本地头像"
                                  >
                                    {renderAvatar(account, "lg")}
                                    <span className="ops-avatar-upload-overlay">
                                      {isUploading ? <RefreshCw size={15} className="spinning" /> : <Camera size={15} />}
                                      <span>{isUploading ? "上传中" : "换头像"}</span>
                                    </span>
                                    <input
                                      type="file"
                                      accept="image/png,image/jpeg,image/webp,image/gif"
                                      className="sr-only"
                                      disabled={isUploading}
                                      onChange={(event) => void handleAvatarChange(account.id, event)}
                                    />
                                  </label>

                                  <div className="ops-hero-identity">
                                    <h1 className="ops-account-hero-title">{account.name}</h1>
                                    <p className="ops-hero-role">{account.role}</p>
                                    {snapshots.length > 0 && (
                                      <div className="ops-hero-aggregate ops-mono">
                                        <span>全网粉丝 <b>{formatCompactNumber(totalFollowers)}</b></span>
                                        <i>·</i>
                                        <span>全网赞藏 <b>{formatCompactNumber(totalLikes)}</b></span>
                                        <i>·</i>
                                        <span><b>{snapshots.length}</b> 平台</span>
                                      </div>
                                    )}
                                  </div>
                                </div>

                                {(account.monetization || account.positioning) && (
                                  <div className="ops-hero-meta-compact">
                                    {account.positioning && (
                                      <span><b>定位</b> {account.positioning}</span>
                                    )}
                                    {account.monetization && (
                                      <span><b>变现</b> {account.monetization}</span>
                                    )}
                                  </div>
                                )}
                              </div>

                              {currentBioEntry && (
                                <div className="ops-bio-card">
                                  <div className="ops-bio-card-head">
                                    <div className="ops-bio-tabs">
                                      <span className="ops-micro-label">在线主页简介</span>
                                      {effectiveBios.length > 1 &&
                                        effectiveBios.map((entry) => (
                                          <button
                                            key={entry.key}
                                            type="button"
                                            className={`ops-bio-tab${currentBioEntry.key === entry.key ? " is-active" : ""}`}
                                            onClick={() => setActiveBioPlatform(entry.key)}
                                          >
                                            {entry.label}
                                          </button>
                                        ))}
                                    </div>
                                    <button
                                      type="button"
                                      className={`ops-copy-btn${isCopied ? " is-copied" : ""}`}
                                      onClick={() => void handleCopyBio(`${account.id}:${currentBioEntry.key}`, currentBioEntry.text)}
                                    >
                                      {isCopied ? <Check size={12} /> : <Copy size={12} />}
                                      {isCopied ? "已复制" : "复制"}
                                    </button>
                                  </div>
                                  <p className="ops-bio-lines is-full">{currentBioEntry.text}</p>
                                </div>
                              )}
                            </div>
                          </article>

                          {snapshots.length > 0 && (
                            <section className="ops-platform-section" aria-label="多平台数据表现">
                              <div className="ops-platform-grid">
                                {snapshots.map((snapshot, snapIdx) => renderPlatformCard(snapshot, snapIdx))}
                              </div>
                            </section>
                          )}

                          <StudioOpsAccountAnalyticsPanel
                            analytics={accountAnalytics}
                            loading={analyticsLoading}
                          />

                          {account.docPath && (
                            <section className={`ops-archive-drawer${archiveOpen ? " is-open" : ""}`}>
                              <button
                                type="button"
                                className="ops-archive-summary"
                                aria-expanded={archiveOpen}
                                onClick={() => setArchiveOpen((prev) => !prev)}
                              >
                                <span className="ops-archive-summary-label">
                                  <FileText size={15} />
                                  <span>展开完整账号档案笔记</span>
                                  <code>{account.docPath}</code>
                                </span>
                                <ChevronDown size={16} className="ops-archive-chevron" />
                              </button>
                              <div className="ops-archive-collapse">
                                <div className="ops-archive-collapse-inner">
                                  <div className="ops-archive-body">
                                    {archiveLoading ? (
                                      <div className="ops-loading-inline">
                                        <RefreshCw size={16} className="spinning" />
                                        正在读取笔记…
                                      </div>
                                    ) : archiveError ? (
                                      <div className="ops-alert-banner" role="alert">{archiveError}</div>
                                    ) : archiveDoc ? (
                                      <div className="ops-markdown">
                                        <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}>{archiveDoc.content}</ReactMarkdown>
                                      </div>
                                    ) : null}
                                  </div>
                                </div>
                              </div>
                            </section>
                          )}
                        </>
                      );
                    })()
                  )}
                </section>
              )}
            </>
          )}
        </div>
      </main>

      {selectedTodo && (() => {
        const isDone = selectedTodo.status === "done";
        const color = resolveTodoColor(selectedTodo);
        const bucketInfo = BUCKET_META.find((b) => b.key === selectedTodo.bucket);
        const countdown = !isDone ? formatDaysUntil(selectedTodo.dueDate) : undefined;
        const linkedAccount = selectedTodo.accountId ? accountNames.get(selectedTodo.accountId) : undefined;

        return (
          <div
            className="ops-todo-drawer-backdrop"
            role="presentation"
            onClick={() => setSelectedTodoId("")}
          >
            <aside
              className="ops-todo-drawer"
              role="dialog"
              aria-modal="true"
              aria-labelledby="ops-todo-drawer-title"
              onClick={(event) => event.stopPropagation()}
            >
              <header className="ops-todo-drawer-header">
                <div className="ops-todo-drawer-header-left">
                  <span className={`ops-cat-indicator ops-cat-${color}`}>
                    <span className="ops-cat-dot" aria-hidden="true" />
                    {selectedTodo.category || "未分类"}
                  </span>
                  {bucketInfo && (
                    <span className="ops-drawer-meta-pill">{bucketInfo.label}</span>
                  )}
                  {selectedTodo.status === "in_progress" && (
                    <span className="ops-status-pill ops-tone-info">
                      <span className="ops-pulse-dot" aria-hidden="true" />
                      进行中
                    </span>
                  )}
                  {isDone && (
                    <span className="ops-status-pill ops-tone-success">已完成</span>
                  )}
                  {countdown && (
                    <span className={`ops-status-pill ${countdown.overdue ? "ops-tone-danger" : "ops-tone-warning"}`}>
                      <CalendarClock size={11} />
                      {selectedTodo.dueDate} · {countdown.label}
                    </span>
                  )}
                </div>
                <div className="ops-todo-drawer-header-actions">
                  <button
                    type="button"
                    className={`ops-drawer-toggle-btn${isDone ? " is-done" : ""}`}
                    disabled={savingTodoId === selectedTodo.id}
                    onClick={() => void toggleTodo(selectedTodo)}
                  >
                    <Check size={13} strokeWidth={2.6} />
                    {isDone ? "恢复待办" : "标记完成"}
                  </button>
                  <button
                    type="button"
                    className="ops-drawer-close-btn"
                    aria-label="关闭待办详情抽屉"
                    onClick={() => setSelectedTodoId("")}
                  >
                    <X size={16} />
                  </button>
                </div>
              </header>

              <div className="ops-todo-drawer-body">
                <h2 id="ops-todo-drawer-title" className="ops-todo-drawer-title">
                  {selectedTodo.title}
                </h2>

                <div className="ops-todo-drawer-meta-row">
                  {selectedTodo.timeSlot && (
                    <span className="ops-drawer-meta-pill">
                      {selectedTodo.timeSlot === "fragment" ? <Coffee size={11} /> : <Clock3 size={11} />}
                      {TIME_SLOT_LABELS[selectedTodo.timeSlot]}
                    </span>
                  )}
                  {linkedAccount && selectedTodo.accountId && (
                    <Link
                      className="ops-link-chip"
                      to={studioOpsAccountPath(selectedTodo.accountId)}
                      onClick={() => setSelectedTodoId("")}
                    >
                      @{linkedAccount}
                    </Link>
                  )}
                  {selectedTodo.workspaceProjectId && (
                    <Link
                      className="ops-link-chip is-project"
                      to={projectStoryOverviewPath(selectedTodo.workspaceProjectId)}
                      onClick={() => setSelectedTodoId("")}
                    >
                      短剧项目 <ArrowRight size={11} />
                    </Link>
                  )}
                  {selectedTodo.docPath && (
                    <span className="ops-drawer-doc-path ops-mono">
                      <FileText size={11} />
                      {selectedTodo.docPath}
                    </span>
                  )}
                </div>

                {selectedTodo.tags && selectedTodo.tags.length > 0 && (
                  <div className="ops-todo-drawer-tags">
                    {selectedTodo.tags.map((tag) => (
                      <span className="ops-drawer-tag" key={tag}>#{tag}</span>
                    ))}
                  </div>
                )}

                {selectedTodo.detail && (
                  <section className="ops-todo-drawer-summary" aria-label="执行摘要">
                    <span className="ops-micro-label">执行摘要 SUMMARY</span>
                    <div className="ops-todo-drawer-summary-text">{selectedTodo.detail}</div>
                  </section>
                )}

                {selectedTodo.docPath && (
                  <section className="ops-todo-drawer-doc" aria-label="配套完整方案">
                    {todoDrawerLoading ? (
                      <div className="ops-loading-inline">
                        <RefreshCw size={16} className="spinning" />
                        正在加载完整方案文档…
                      </div>
                    ) : todoDrawerError ? (
                      <div className="ops-alert-banner" role="alert">{todoDrawerError}</div>
                    ) : todoDrawerDoc ? (
                      <div className="ops-markdown">
                        <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}>
                          {todoDrawerDoc.content}
                        </ReactMarkdown>
                      </div>
                    ) : null}
                  </section>
                )}
              </div>
            </aside>
          </div>
        );
      })()}
    </div>
  );
}
