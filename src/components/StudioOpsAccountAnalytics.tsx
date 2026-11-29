import {
  Activity,
  ArrowUpRight,
  Award,
  EyeOff,
  Film,
  Flag,
  Layers,
  Play,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useMemo, useState } from "react";
import { updateSpotlightPosition } from "../lib/studioMotion";
import {
  studioOpsAssetUrl,
  type StudioOpsAccountAnalytics,
  type StudioOpsHistoryPoint,
  type StudioOpsPostEntry,
} from "../lib/studioOps";

type ChartMetricKey = "exposure" | "followers" | "visitors" | "interactions";
type PostSortKey = "views" | "date" | "engagement";

const METRIC_OPTIONS: Array<{ key: ChartMetricKey; label: string; unit: string }> = [
  { key: "exposure", label: "曝光 / 播放", unit: "" },
  { key: "followers", label: "粉丝成长", unit: "粉" },
  { key: "visitors", label: "主页访客", unit: "人" },
  { key: "interactions", label: "互动增量", unit: "" },
];

const SERIES_STATUS_META = {
  published: { label: "已发布", cls: "is-published" },
  in_progress: { label: "制作中", cls: "is-progress" },
  planned: { label: "排期中", cls: "is-planned" },
} as const;

function formatNumber(n: number): string {
  return new Intl.NumberFormat("zh-CN").format(n);
}

function platformAccentClass(platform: string): string {
  if (platform.includes("小红书")) return "is-xhs";
  if (platform.includes("抖音")) return "is-douyin";
  return "is-generic";
}

function platformStrokeColor(platform: string): string {
  if (platform.includes("小红书")) return "var(--ops-xhs)";
  if (platform.includes("抖音")) return "var(--ops-douyin)";
  return "var(--ops-accent)";
}

function readPointValue(point: StudioOpsHistoryPoint, platform: string, metric: ChartMetricKey): number {
  const entry = point.platforms[platform];
  if (!entry) return 0;
  if (metric === "exposure") return entry.exposure ?? entry.views ?? 0;
  if (metric === "followers") return entry.followers ?? 0;
  if (metric === "visitors") return entry.visitors ?? 0;
  return entry.interactions ?? 0;
}

function postTotalViews(post: StudioOpsPostEntry, platformFilter: string): number {
  return post.platforms
    .filter((p) => platformFilter === "all" || p.platform === platformFilter)
    .reduce((sum, p) => sum + p.views, 0);
}

function postTotalEngagement(post: StudioOpsPostEntry, platformFilter: string): number {
  return post.platforms
    .filter((p) => platformFilter === "all" || p.platform === platformFilter)
    .reduce((sum, p) => sum + p.likes + (p.collects ?? 0) + (p.comments ?? 0) + (p.shares ?? 0), 0);
}

interface StudioOpsAccountAnalyticsPanelProps {
  analytics: StudioOpsAccountAnalytics | null;
  loading?: boolean;
}

export function StudioOpsAccountAnalyticsPanel({ analytics, loading }: StudioOpsAccountAnalyticsPanelProps) {
  const [metricKey, setMetricKey] = useState<ChartMetricKey>("exposure");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [postPlatform, setPostPlatform] = useState<string>("all");
  const [postSort, setPostSort] = useState<PostSortKey>("date");
  const [showPrivatePosts, setShowPrivatePosts] = useState(false);

  const history = analytics?.history ?? [];
  const posts = analytics?.posts ?? [];
  const episodes = analytics?.seriesEpisodes ?? [];
  const diagnostics = analytics?.diagnostics ?? [];

  const chartPlatforms = useMemo(() => {
    const set = new Set<string>();
    for (const point of history) {
      for (const key of Object.keys(point.platforms)) {
        set.add(key);
      }
    }
    return Array.from(set);
  }, [history]);

  const postPlatforms = useMemo(() => {
    const set = new Set<string>();
    for (const post of posts) {
      for (const p of post.platforms) {
        set.add(p.platform);
      }
    }
    return Array.from(set);
  }, [posts]);

  const privatePostCount = useMemo(
    () => posts.filter((post) => post.platforms.every((p) => p.visibility === "private")).length,
    [posts],
  );

  const filteredPosts = useMemo(() => {
    const list = posts.filter((post) => {
      const isAllPrivate = post.platforms.length > 0 && post.platforms.every((p) => p.visibility === "private");
      if (!showPrivatePosts && isAllPrivate) return false;
      if (postPlatform !== "all" && !post.platforms.some((p) => p.platform === postPlatform)) return false;
      return true;
    });
    return [...list].sort((a, b) => {
      if (postSort === "date") return b.publishedAt.localeCompare(a.publishedAt);
      if (postSort === "engagement") return postTotalEngagement(b, postPlatform) - postTotalEngagement(a, postPlatform);
      return postTotalViews(b, postPlatform) - postTotalViews(a, postPlatform);
    });
  }, [posts, postPlatform, postSort, showPrivatePosts]);

  const chartGeometry = useMemo(() => {
    if (history.length === 0 || chartPlatforms.length === 0) return null;
    const width = 760;
    const height = 216;
    const padL = 44;
    const padR = 20;
    const padT = 22;
    const padB = 34;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    let maxVal = 0;
    for (const point of history) {
      for (const plat of chartPlatforms) {
        const v = readPointValue(point, plat, metricKey);
        if (v > maxVal) maxVal = v;
      }
    }
    const showTarget500 = metricKey === "followers" && maxVal > 0 && maxVal < 550;
    const yCeiling = showTarget500 ? 520 : Math.max(4, Math.ceil(maxVal * 1.18));

    const xAt = (index: number) =>
      history.length === 1 ? padL + plotW / 2 : padL + (index / (history.length - 1)) * plotW;
    const yAt = (value: number) => padT + plotH - (value / yCeiling) * plotH;

    const series = chartPlatforms.map((platform) => {
      const coords = history.map((point, index) => ({
        x: xAt(index),
        y: yAt(readPointValue(point, platform, metricKey)),
        value: readPointValue(point, platform, metricKey),
        date: point.date,
      }));
      const linePath = coords.map((c, idx) => `${idx === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
      const areaPath =
        coords.length > 1
          ? `${linePath} L${coords[coords.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${coords[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`
          : "";
      return { platform, coords, linePath, areaPath };
    });

    const yTicks = [0, Math.round(yCeiling * 0.5), yCeiling];
    const target500Y = showTarget500 ? yAt(500) : null;

    return { width, height, padL, padR, padT, padB, plotW, plotH, xAt, yAt, series, yTicks, target500Y };
  }, [history, chartPlatforms, metricKey]);

  const activePointIndex = hoverIdx !== null && history[hoverIdx] ? hoverIdx : history.length - 1;
  const activePoint = history[activePointIndex];
  const milestones = useMemo(() => history.filter((item) => Boolean(item.milestone)), [history]);

  if (loading && !analytics) {
    return (
      <div className="ops-analytics-skeleton">
        正在加载历史成长曲线与作品复盘数据…
      </div>
    );
  }

  if (!analytics) {
    return null;
  }

  const activeMetricMeta = METRIC_OPTIONS.find((item) => item.key === metricKey) ?? METRIC_OPTIONS[0];

  return (
    <div className="ops-analytics-stack">
      {/* 1. Historical Growth & Trend Chart */}
      {history.length > 0 && chartGeometry && (
        <article
          className="ops-chart-card ops-spotlight"
          onPointerMove={updateSpotlightPosition}
        >
          <header className="ops-chart-head">
            <div className="ops-detail-section-title">
              <span className="ops-section-icon is-status">
                <TrendingUp size={15} />
              </span>
              <div>
                <h2>历史成长趋势</h2>
                <span className="ops-chart-sub">
                  已沉淀 {history.length} 个时间节点 · 每次从浏览器同步自动追加
                </span>
              </div>
            </div>

            <div className="ops-segmented" role="group" aria-label="切换趋势指标">
              {METRIC_OPTIONS.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  className={`ops-seg-btn${metricKey === opt.key ? " is-active" : ""}`}
                  onClick={() => setMetricKey(opt.key)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </header>

          {activePoint && (
            <div className="ops-chart-readout">
              <span className="ops-readout-date ops-mono">{activePoint.date}</span>
              <div className="ops-readout-series">
                {chartPlatforms.map((plat) => (
                  <span className={`ops-readout-item ${platformAccentClass(plat)}`} key={plat}>
                    <i className="ops-legend-dot" />
                    <span>{plat}</span>
                    <strong className="ops-mono">
                      {formatNumber(readPointValue(activePoint, plat, metricKey))}
                      {activeMetricMeta.unit}
                    </strong>
                  </span>
                ))}
              </div>
              {activePoint.milestone && (
                <span className="ops-readout-milestone">
                  <Flag size={11} />
                  {activePoint.milestone}
                </span>
              )}
            </div>
          )}

          <div className="ops-chart-canvas-wrap">
            <svg
              className="ops-chart-svg"
              viewBox={`0 0 ${chartGeometry.width} ${chartGeometry.height}`}
              role="img"
              aria-label={`账号历史${activeMetricMeta.label}趋势图`}
              onMouseLeave={() => setHoverIdx(null)}
            >
              <defs>
                {chartGeometry.series.map((s, idx) => (
                  <linearGradient key={s.platform} id={`ops-area-${idx}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={platformStrokeColor(s.platform)} stopOpacity="0.24" />
                    <stop offset="100%" stopColor={platformStrokeColor(s.platform)} stopOpacity="0.01" />
                  </linearGradient>
                ))}
              </defs>

              {/* Horizontal grid lines */}
              {chartGeometry.yTicks.map((tick) => {
                const y = chartGeometry.yAt(tick);
                return (
                  <g key={tick}>
                    <line
                      x1={chartGeometry.padL}
                      x2={chartGeometry.width - chartGeometry.padR}
                      y1={y}
                      y2={y}
                      className="ops-chart-gridline"
                    />
                    <text x={chartGeometry.padL - 8} y={y + 4} textAnchor="end" className="ops-chart-axis">
                      {formatNumber(tick)}
                    </text>
                  </g>
                );
              })}

              {/* 500-follower milestone dashed line */}
              {chartGeometry.target500Y !== null && (
                <g>
                  <line
                    x1={chartGeometry.padL}
                    x2={chartGeometry.width - chartGeometry.padR}
                    y1={chartGeometry.target500Y}
                    y2={chartGeometry.target500Y}
                    className="ops-chart-target-line"
                  />
                  <text
                    x={chartGeometry.width - chartGeometry.padR}
                    y={chartGeometry.target500Y - 5}
                    textAnchor="end"
                    className="ops-chart-target-label"
                  >
                    500 粉门槛
                  </text>
                </g>
              )}

              {/* Active vertical guide */}
              {activePoint && (
                <line
                  x1={chartGeometry.xAt(activePointIndex)}
                  x2={chartGeometry.xAt(activePointIndex)}
                  y1={chartGeometry.padT}
                  y2={chartGeometry.padT + chartGeometry.plotH}
                  className="ops-chart-cursor"
                />
              )}

              {/* Area fills & lines */}
              {chartGeometry.series.map((s, idx) => (
                <g key={s.platform}>
                  {s.areaPath && <path d={s.areaPath} fill={`url(#ops-area-${idx})`} />}
                  {s.coords.length > 1 && (
                    <path
                      d={s.linePath}
                      fill="none"
                      stroke={platformStrokeColor(s.platform)}
                      strokeWidth="2.4"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  )}
                  {s.coords.map((c, ptIdx) => (
                    <circle
                      key={`${s.platform}-${c.date}`}
                      cx={c.x}
                      cy={c.y}
                      r={ptIdx === activePointIndex ? 5 : 3.2}
                      fill={platformStrokeColor(s.platform)}
                      className="ops-chart-dot"
                    />
                  ))}
                </g>
              ))}

              {/* Milestone pins & X labels & invisible hover hit zones */}
              {history.map((point, idx) => {
                const x = chartGeometry.xAt(idx);
                const colW = history.length > 1 ? chartGeometry.plotW / (history.length - 1) : chartGeometry.plotW;
                return (
                  <g key={point.date}>
                    {point.milestone && (
                      <circle
                        cx={x}
                        cy={chartGeometry.padT + 2}
                        r={4.5}
                        className="ops-chart-milestone-dot"
                      />
                    )}
                    <text
                      x={x}
                      y={chartGeometry.height - 10}
                      textAnchor="middle"
                      className={`ops-chart-axis${idx === activePointIndex ? " is-active" : ""}`}
                    >
                      {point.date.slice(5)}
                    </text>
                    <rect
                      x={x - colW / 2}
                      y={chartGeometry.padT}
                      width={colW}
                      height={chartGeometry.plotH + 24}
                      fill="transparent"
                      style={{ cursor: "crosshair" }}
                      onMouseEnter={() => setHoverIdx(idx)}
                    />
                  </g>
                );
              })}
            </svg>
          </div>

          {milestones.length > 0 && (
            <div className="ops-milestone-strip">
              {milestones.map((m) => (
                <span className="ops-milestone-pill" key={`${m.date}-${m.milestone}`}>
                  <Flag size={11} />
                  <strong className="ops-mono">{m.date.slice(5)}</strong>
                  <span>{m.milestone}</span>
                </span>
              ))}
            </div>
          )}
        </article>
      )}

      {/* 2. Cross-Platform Post Performance Board */}
      {posts.length > 0 && (
        <article className="ops-posts-card">
          <header className="ops-posts-head">
            <div className="ops-detail-section-title">
              <span className="ops-section-icon is-plan">
                <Film size={15} />
              </span>
              <div>
                <h2>作品表现与双端复盘</h2>
                <span className="ops-chart-sub">
                  同题双端对照 · 识别高点击/高完播爆款规律
                </span>
              </div>
            </div>

            <div className="ops-posts-controls">
              <div className="ops-segmented" role="group" aria-label="按平台筛选作品">
                <button
                  type="button"
                  className={`ops-seg-btn${postPlatform === "all" ? " is-active" : ""}`}
                  onClick={() => setPostPlatform("all")}
                >
                  全部
                </button>
                {postPlatforms.map((plat) => (
                  <button
                    key={plat}
                    type="button"
                    className={`ops-seg-btn${postPlatform === plat ? " is-active" : ""}`}
                    onClick={() => setPostPlatform(plat)}
                  >
                    {plat}
                  </button>
                ))}
              </div>

              <div className="ops-segmented" role="group" aria-label="作品排序方式">
                <button
                  type="button"
                  className={`ops-seg-btn${postSort === "date" ? " is-active" : ""}`}
                  onClick={() => setPostSort("date")}
                >
                  最新
                </button>
                <button
                  type="button"
                  className={`ops-seg-btn${postSort === "views" ? " is-active" : ""}`}
                  onClick={() => setPostSort("views")}
                >
                  高流量
                </button>
                <button
                  type="button"
                  className={`ops-seg-btn${postSort === "engagement" ? " is-active" : ""}`}
                  onClick={() => setPostSort("engagement")}
                >
                  高互动
                </button>
              </div>

              {privatePostCount > 0 && (
                <button
                  type="button"
                  className={`ops-tool-btn${showPrivatePosts ? " is-active" : ""}`}
                  onClick={() => setShowPrivatePosts((prev) => !prev)}
                >
                  <EyeOff size={12} />
                  {showPrivatePosts ? "含已隐藏" : `隐藏帖(${privatePostCount})`}
                </button>
              )}
            </div>
          </header>

          <div className="ops-posts-list">
            {filteredPosts.map((post) => {
              const visiblePlatforms = post.platforms.filter(
                (p) => postPlatform === "all" || p.platform === postPlatform,
              );
              const isPrivate = post.platforms.every((p) => p.visibility === "private");
              const primaryUrl = post.url || visiblePlatforms.find((p) => Boolean(p.url))?.url;
              const coverSrc = post.cover ? studioOpsAssetUrl(post.cover, analytics.syncedAt) : undefined;

              return (
                <article className={`ops-post-card${isPrivate ? " is-private" : ""}`} key={post.id}>
                  <div className="ops-post-media-col">
                    {primaryUrl ? (
                      <a
                        className="ops-post-thumb"
                        href={primaryUrl}
                        target="_blank"
                        rel="noreferrer"
                        title={`打开原作品：${post.title}`}
                      >
                        {coverSrc ? (
                          <img src={coverSrc} alt={post.title} loading="lazy" />
                        ) : (
                          <span className="ops-post-thumb-fallback"><Film size={20} /></span>
                        )}
                        <span className="ops-post-thumb-play" aria-hidden="true">
                          <Play size={14} fill="currentColor" />
                        </span>
                        {post.duration && <span className="ops-post-duration ops-mono">{post.duration}</span>}
                      </a>
                    ) : (
                      <div className="ops-post-thumb is-static">
                        {coverSrc ? (
                          <img src={coverSrc} alt={post.title} loading="lazy" />
                        ) : (
                          <span className="ops-post-thumb-fallback"><Film size={20} /></span>
                        )}
                        {post.duration && <span className="ops-post-duration ops-mono">{post.duration}</span>}
                      </div>
                    )}
                  </div>

                  <div className="ops-post-content-col">
                    <div className="ops-post-header-row">
                      <div className="ops-post-title-group">
                        {post.series && (
                          <span className={`ops-post-series${post.series.includes("王牌") ? " is-hero" : ""}`}>
                            {post.series.includes("王牌") && <Award size={11} />}
                            {post.series}
                          </span>
                        )}
                        {primaryUrl ? (
                          <a className="ops-post-title-link" href={primaryUrl} target="_blank" rel="noreferrer">
                            <h3>{post.title}</h3>
                            <ArrowUpRight size={13} />
                          </a>
                        ) : (
                          <h3>{post.title}</h3>
                        )}
                      </div>
                      <span className="ops-post-meta ops-mono">{post.publishedAt}</span>
                    </div>

                    {post.takeaway && <p className="ops-post-takeaway">{post.takeaway}</p>}

                    <div className="ops-post-table">
                      {visiblePlatforms.map((pm) => {
                        const accent = platformAccentClass(pm.platform);
                        return (
                          <div className={`ops-post-plat-grid ${accent}`} key={`${post.id}-${pm.platform}`}>
                            <div className="ops-post-col-plat">
                              <span className={`ops-platform-badge ${accent}`}>{pm.platform}</span>
                            </div>

                            <div className="ops-post-stat-cell ops-mono">
                              <strong>{formatNumber(pm.views)}</strong>
                              <small>{pm.platform === "小红书" ? "观看" : "播放"}</small>
                            </div>
                            <div className="ops-post-stat-cell ops-mono">
                              <strong>{formatNumber(pm.likes)}</strong>
                              <small>点赞</small>
                            </div>
                            <div className="ops-post-stat-cell ops-mono">
                              <strong>{typeof pm.collects === "number" ? formatNumber(pm.collects) : "—"}</strong>
                              <small>收藏</small>
                            </div>
                            <div className="ops-post-stat-cell ops-mono">
                              <strong>{typeof pm.comments === "number" ? formatNumber(pm.comments) : "—"}</strong>
                              <small>评论</small>
                            </div>
                            <div className="ops-post-stat-cell ops-mono">
                              <strong>{typeof pm.shares === "number" ? formatNumber(pm.shares) : "—"}</strong>
                              <small>分享</small>
                            </div>

                            <div className="ops-post-col-rates ops-mono">
                              {pm.ctr && <span className="ops-rate-pill is-good">CTR {pm.ctr}</span>}
                              {pm.completionRate && <span className="ops-rate-pill">完播 {pm.completionRate}</span>}
                              {pm.bounce2s && <span className="ops-rate-pill is-warn">2s跳出 {pm.bounce2s}</span>}
                              {typeof pm.newFollowers === "number" && pm.newFollowers > 0 && (
                                <span className="ops-rate-pill is-fans">+{pm.newFollowers} 粉</span>
                              )}
                              {pm.visibility === "private" && <span className="ops-rate-pill">仅自己可见</span>}
                            </div>

                            <div className="ops-post-col-link">
                              {pm.url && (
                                <a
                                  className="ops-post-open-btn"
                                  href={pm.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  title={`打开${pm.platform}原作品`}
                                >
                                  原片 <ArrowUpRight size={12} />
                                </a>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </article>
      )}

      {/* 3. Series Content Pipeline + Data-Backed Diagnostics */}
      {(episodes.length > 0 || diagnostics.length > 0) && (
        <div className={`ops-ops-split${episodes.length > 0 && diagnostics.length > 0 ? "" : " is-single"}`}>
          {episodes.length > 0 && (
            <article className="ops-bento-card ops-spotlight" onPointerMove={updateSpotlightPosition}>
              <header className="ops-detail-section-head">
                <div className="ops-detail-section-title">
                  <span className="ops-section-icon is-plan">
                    <Layers size={15} />
                  </span>
                  <div>
                    <h2>内容系列排期</h2>
                    {analytics.seriesName && <span className="ops-chart-sub">{analytics.seriesName}</span>}
                  </div>
                </div>
                <span className="ops-count-pill ops-mono">{episodes.length} 期</span>
              </header>

              <div className="ops-series-grid">
                {episodes.map((ep) => {
                  const statusMeta = SERIES_STATUS_META[ep.status];
                  return (
                    <div className={`ops-episode-card ${statusMeta.cls}`} key={ep.code}>
                      <div className="ops-episode-top">
                        <span className="ops-episode-code ops-mono">{ep.code}</span>
                        <span className={`ops-episode-status ${statusMeta.cls}`}>
                          {ep.status === "in_progress" && <span className="ops-pulse-dot" />}
                          {statusMeta.label}
                        </span>
                      </div>
                      <strong>{ep.title}</strong>
                      {ep.angle && <p>{ep.angle}</p>}
                    </div>
                  );
                })}
              </div>
            </article>
          )}

          {diagnostics.length > 0 && (
            <article className="ops-bento-card ops-spotlight" onPointerMove={updateSpotlightPosition}>
              <header className="ops-detail-section-head">
                <div className="ops-detail-section-title">
                  <span className="ops-section-icon is-problem">
                    <Activity size={15} />
                  </span>
                  <div>
                    <h2>数据复盘诊断</h2>
                    <span className="ops-chart-sub">基于当前双端实测指标生成</span>
                  </div>
                </div>
                <span className="ops-count-pill ops-mono">{diagnostics.length}</span>
              </header>

              <div className="ops-diag-list">
                {diagnostics.map((diag, idx) => (
                  <div className={`ops-diag-item ops-tone-${diag.tone}`} key={idx}>
                    <div className="ops-diag-metric ops-mono">
                      <Sparkles size={12} />
                      <span>{diag.metric}</span>
                    </div>
                    <p>{diag.insight}</p>
                  </div>
                ))}
              </div>
            </article>
          )}
        </div>
      )}
    </div>
  );
}
