import { Clapperboard, Maximize2, MonitorPlay, PictureInPicture2, SkipBack, SkipForward, X } from "lucide-react";
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { formatReviewDuration, roughCutReviewQueue, shotReviewQueue, stepShotReview, type ReviewQueueItem } from "../lib/shotReview";
import { assetVersionTag, deduplicateCurrentStoryAssets } from "../lib/storyAssets";
import type { StoryAssetLink } from "../types/story";

export type ReviewPlayerMode = "shots" | "roughcut";

interface ShotReviewControls {
  playable: number;
  total: number;
  roughCutCount: number;
  primaryRoughCut?: StoryAssetLink & { url: string };
  roughCuts: Array<StoryAssetLink & { url: string }>;
  activeMode?: ReviewPlayerMode;
  selections: Record<string, string>;
  select: (path: string, videoId: string) => void;
  start: (prompt?: StoryAssetLink, inline?: HTMLVideoElement | null) => void;
  startRoughCut: (assetId?: string) => void;
}

interface ReviewSession {
  mode: ReviewPlayerMode;
  queue: ReviewQueueItem[];
  index: number;
  resume?: { time: number; muted: boolean; volume: number; rate: number };
}

export const ShotReviewContext = createContext<ShotReviewControls | null>(null);

export function ShotReviewProvider({
  prompts,
  roughCuts = [],
  episodeId,
  children,
}: {
  prompts: StoryAssetLink[];
  roughCuts?: StoryAssetLink[];
  episodeId?: string;
  children: ReactNode;
}) {
  const [selections, setSelections] = useState<Record<string, string>>({});
  const [session, setSession] = useState<ReviewSession>();

  const queue = useMemo(() => shotReviewQueue(prompts, selections), [prompts, selections]);
  const roughQueue = useMemo(() => roughCutReviewQueue(roughCuts, episodeId), [roughCuts, episodeId]);

  const controls = useMemo<ShotReviewControls>(() => ({
    playable: queue.length,
    total: deduplicateCurrentStoryAssets(prompts).filter((prompt) => prompt.materialType === "prompt.video").length,
    roughCutCount: roughQueue.length,
    primaryRoughCut: roughQueue[0]?.video,
    roughCuts: roughQueue.map((item) => item.video),
    activeMode: session?.mode,
    selections,
    select(path, videoId) {
      setSelections((previous) => ({ ...previous, [path]: videoId }));
    },
    start(prompt, inline) {
      // Freeze the chosen versions across filtering and focus refreshes.
      const index = prompt ? queue.findIndex((clip) => clip.promptPath === prompt.path) : 0;
      if (!queue[index]) return;
      const resume = inline ? {
        time: inline.ended ? 0 : inline.currentTime,
        muted: inline.muted,
        volume: inline.volume,
        rate: inline.playbackRate,
      } : undefined;
      inline?.pause();
      setSession({ mode: "shots", queue, index, resume });
    },
    startRoughCut(assetId) {
      const found = assetId ? roughQueue.findIndex((item) => item.video.assetId === assetId) : 0;
      const index = found >= 0 ? found : 0;
      if (!roughQueue[index]) return;
      setSession({ mode: "roughcut", queue: roughQueue, index });
    },
  }), [prompts, selections, queue, roughQueue, session?.mode]);

  return (
    <ShotReviewContext.Provider value={controls}>
      {children}
      {session && (
        <ShotReviewPlayer
          session={session}
          hasShots={queue.length > 0}
          hasRoughCut={roughQueue.length > 0}
          onSwitchMode={(mode) => {
            if (mode === "roughcut" && roughQueue[0]) setSession({ mode: "roughcut", queue: roughQueue, index: 0 });
            else if (mode === "shots" && queue[0]) setSession({ mode: "shots", queue, index: 0 });
          }}
          onChange={setSession}
        />
      )}
    </ShotReviewContext.Provider>
  );
}

export function ShotReviewButton() {
  const review = useContext(ShotReviewContext);
  if (!review) return null;
  const { playable, total, activeMode } = review;
  const hint = playable ? "从本集第一条可播放分镜开始" : "本集暂无可播放的分镜视频";
  return (
    <button
      type="button"
      className={`shot-review-start${activeMode === "shots" ? " is-active" : ""}`}
      disabled={playable === 0}
      aria-pressed={activeMode === "shots"}
      title={`本集共 ${total} 镜，${playable} 镜可播放。${hint}`}
      onClick={() => review.start()}
    >
      <MonitorPlay size={15} aria-hidden="true" />摸鱼审片
      <span>{playable}/{total}</span>
    </button>
  );
}

export function RoughCutReviewButton() {
  const review = useContext(ShotReviewContext);
  if (!review || review.roughCutCount === 0 || !review.primaryRoughCut) return null;
  const { primaryRoughCut, roughCutCount, activeMode } = review;
  const badge = formatReviewDuration(primaryRoughCut.durationSeconds)
    ?? assetVersionTag(primaryRoughCut.name)
    ?? String(roughCutCount);
  const detail = primaryRoughCut.note ? ` · ${primaryRoughCut.note}` : "";
  return (
    <button
      type="button"
      className={`shot-review-start is-roughcut${activeMode === "roughcut" ? " is-active" : ""}`}
      aria-pressed={activeMode === "roughcut"}
      title={`播放本集剪映粗剪试看（${primaryRoughCut.name}${detail}）`}
      onClick={() => review.startRoughCut()}
    >
      <Clapperboard size={15} aria-hidden="true" />粗剪试看
      <span>{badge}</span>
    </button>
  );
}

export function RoughCutReviewBanner({ onOpenModal }: { onOpenModal?: (video: StoryAssetLink) => void }) {
  const review = useContext(ShotReviewContext);
  if (!review || !review.primaryRoughCut) return null;
  const { primaryRoughCut, roughCuts, activeMode } = review;
  const version = assetVersionTag(primaryRoughCut.name);
  const duration = formatReviewDuration(primaryRoughCut.durationSeconds);

  return (
    <div className="rough-cut-banner" role="region" aria-label="本集粗剪试看">
      <div className="rough-cut-banner-copy">
        <div className="rough-cut-banner-title">
          <span className="rough-cut-pill"><Clapperboard size={13} aria-hidden="true" />剪映粗剪试看</span>
          {version && <span className="story-video-spec-pill">{version}</span>}
          {primaryRoughCut.resolution && <span className="story-video-spec-pill">{primaryRoughCut.resolution}</span>}
          {duration && <span className="story-video-spec-pill">{duration}</span>}
        </div>
        <p>{primaryRoughCut.note || "已按剧本叙事顺序完成交叉剪辑、首尾去废帧与声画过渡，可直接在右下角摸鱼小窗或画中画连续试看。"}</p>
      </div>
      <div className="rough-cut-banner-actions">
        {roughCuts.length > 1 ? (
          roughCuts.map((cut) => {
            const cutVer = assetVersionTag(cut.name) ?? cut.name;
            return (
              <button
                key={cut.assetId}
                type="button"
                className="shot-review-start is-roughcut"
                onClick={() => review.startRoughCut(cut.assetId)}
              >
                <Clapperboard size={15} aria-hidden="true" />试看 {cutVer}
              </button>
            );
          })
        ) : (
          <button
            type="button"
            className={`shot-review-start is-roughcut${activeMode === "roughcut" ? " is-active" : ""}`}
            onClick={() => review.startRoughCut(primaryRoughCut.assetId)}
          >
            <Clapperboard size={15} aria-hidden="true" />
            {activeMode === "roughcut" ? "正在小窗试看" : "粗剪试看"}
            {duration && <span>{duration}</span>}
          </button>
        )}
        {onOpenModal && (
          <button
            type="button"
            className="rough-cut-expand-btn"
            title="在大窗口打开粗剪视频"
            onClick={() => onOpenModal(primaryRoughCut)}
          >
            <Maximize2 size={14} aria-hidden="true" />大窗播放
          </button>
        )}
      </div>
    </div>
  );
}

const modeKey = "material-center:shot-review-mode:v1";

function prefersContinuousPlayback() {
  try { return localStorage.getItem(modeKey) !== "single"; }
  catch { return true; }
}

function ShotReviewPlayer({
  session,
  hasShots,
  hasRoughCut,
  onSwitchMode,
  onChange,
}: {
  session: ReviewSession;
  hasShots: boolean;
  hasRoughCut: boolean;
  onSwitchMode: (mode: ReviewPlayerMode) => void;
  onChange: (next?: ReviewSession) => void;
}) {
  const [continuous, setContinuous] = useState(prefersContinuousPlayback);
  const [message, setMessage] = useState("");
  const videoRef = useRef<HTMLVideoElement>(null);
  const { mode, queue, index, resume } = session;
  const { video, label } = queue[index];
  const version = assetVersionTag(video.name);
  const isLast = index === queue.length - 1;
  const isRoughCut = mode === "roughcut";

  function step(action: "previous" | "next" | "ended") {
    const next = stepShotReview(index, queue.length, action, continuous);
    if (next !== index) onChange({ mode, queue, index: next });
  }

  function setMode(auto: boolean) {
    setContinuous(auto);
    try { localStorage.setItem(modeKey, auto ? "continuous" : "single"); }
    catch { /* The current session still works with storage disabled. */ }
  }

  // Retain the same video element for native picture-in-picture and volume across cuts.
  useEffect(() => {
    const player = videoRef.current!;
    let active = true;
    setMessage("");
    player.currentTime = resume?.time ?? 0;
    if (resume) {
      player.muted = resume.muted;
      player.volume = resume.volume;
      player.playbackRate = resume.rate;
    }
    void player.play().catch((error: DOMException) => {
      if (active && error.name !== "AbortError" && !player.error) setMessage("请点击播放继续审片");
    });
    return () => { active = false; };
  }, [session]);

  useEffect(() => {
    const player = videoRef.current!;
    function handlePlay(event: Event) {
      if (event.target === player) {
        document.querySelectorAll<HTMLMediaElement>(".story-shell video, .story-shell audio").forEach((media) => {
          if (!media.paused) media.pause();
        });
      } else if (event.target instanceof HTMLMediaElement && event.target.closest(".story-shell")) {
        player.pause();
      }
    }
    document.addEventListener("play", handlePlay, true);
    return () => {
      document.removeEventListener("play", handlePlay, true);
      player.pause();
      if (document.pictureInPictureElement === player) void document.exitPictureInPicture().catch(() => {});
    };
  }, []);

  async function togglePictureInPicture() {
    const player = videoRef.current!;
    try {
      if (document.pictureInPictureElement === player) await document.exitPictureInPicture();
      else await player.requestPictureInPicture();
      setMessage("");
    } catch {
      setMessage("暂时无法开启画中画，可在小窗继续播放");
    }
  }

  return createPortal(
    <aside
      className={`shot-review${isRoughCut ? " is-roughcut" : ""}`}
      aria-label={isRoughCut ? "粗剪试看" : "摸鱼审片"}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !document.fullscreenElement) onChange();
      }}
    >
      <header>
        <strong aria-live="polite" title={video.note || video.name}>{label}</strong>
        {version && <span>{version}</span>}
        {video.status !== "ACCEPTED" && <span className="shot-review-draft">{isRoughCut ? "试剪" : "样片"}</span>}
        <div className="shot-review-actions">
          {document.pictureInPictureEnabled && (
            <button type="button" title="画中画 · 切换标签页继续看" aria-label="切换画中画" onClick={() => void togglePictureInPicture()}>
              <PictureInPicture2 size={16} />
            </button>
          )}
          <button type="button" title="关闭审片" aria-label="关闭审片" onClick={() => onChange()}><X size={17} /></button>
        </div>
      </header>
      <video
        ref={videoRef}
        src={video.url}
        aria-label={`审片 ${label}`}
        controls
        playsInline
        onPlaying={() => setMessage("")}
        onError={() => setMessage("本镜无法播放，请检查视频文件")}
        onEnded={() => step("ended")}
      />
      {message && <p role="status">{message}</p>}
      <footer>
        {(!isRoughCut || queue.length > 1) ? (
          <>
            <button type="button" aria-label="上一镜" title="上一镜" disabled={index === 0} onClick={() => step("previous")}>
              <SkipBack size={15} />
            </button>
            <span>{index + 1} / {queue.length}</span>
            <button type="button" aria-label="下一镜" title="下一镜" disabled={isLast} onClick={() => step("next")}>
              <SkipForward size={15} />
            </button>
          </>
        ) : (
          <span className="shot-review-cut-meta">
            {video.resolution ?? "1080p"}{video.durationSeconds ? ` · ${formatReviewDuration(video.durationSeconds)}` : ""}
          </span>
        )}

        {hasShots && hasRoughCut ? (
          <div className="shot-review-mode" role="group" aria-label="审片源切换">
            <button type="button" aria-pressed={isRoughCut} onClick={() => onSwitchMode("roughcut")}>粗剪试看</button>
            <button type="button" aria-pressed={!isRoughCut} onClick={() => onSwitchMode("shots")}>逐镜连播</button>
          </div>
        ) : (
          <div className="shot-review-mode" role="group" aria-label="播放模式">
            <button type="button" aria-pressed={continuous} onClick={() => setMode(true)}>自动连播</button>
            <button type="button" aria-pressed={!continuous} onClick={() => setMode(false)}>只播当前</button>
          </div>
        )}
      </footer>
    </aside>,
    document.body,
  );
}
