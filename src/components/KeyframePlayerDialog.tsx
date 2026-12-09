import { ChevronLeft, ChevronRight, ImageOff, Maximize2, Minimize2, Pause, Play, Repeat2, X } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate } from "react-router-dom";
import { stepFrameIndex, type Keyframe } from "../lib/keyframePlayer";
import { FilePreviewDialog } from "./FilePreviewDialog";

const durations = [0.8, 1.5, 1.8, 2.5, 4];

export function KeyframePlayerButton({ frames, scope, label = "关键帧试片", title = label, defaultLoop = true }: {
  frames: Keyframe[];
  scope: string;
  label?: string;
  title?: string;
  defaultLoop?: boolean;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const search = new URLSearchParams(location.search);
  const open = search.get("animatic") === scope && !search.has("preview");
  if (frames.length < 2) return null;

  function setOpen(value: boolean) {
    const params = new URLSearchParams(location.search);
    if (value) params.set("animatic", scope);
    else params.delete("animatic");
    navigate({ pathname: location.pathname, search: params.toString(), hash: location.hash }, { replace: !value });
  }

  return <>
    <button type="button" className="studio-subtle-btn keyframe-trigger" aria-haspopup="dialog" title={title} onClick={() => setOpen(true)}>
      <Play size={13} fill="currentColor" aria-hidden="true" />{label}（{frames.length} 帧）
    </button>
    {open && <KeyframePlayerDialog frames={frames} title={title} defaultLoop={defaultLoop} onClose={() => setOpen(false)} />}
  </>;
}

interface KeyframePlayerDialogProps {
  frames: Keyframe[];
  title: string;
  defaultLoop: boolean;
  onClose: () => void;
}

export function KeyframePlayerDialog({ frames, title, defaultLoop, onClose }: KeyframePlayerDialogProps) {
  const playerRef = useRef<HTMLDivElement>(null);
  const stripRef = useRef<HTMLDivElement>(null);
  const activeThumbRef = useRef<HTMLButtonElement>(null);
  const fullScreenOwner = useRef(false);
  const exitingWithControl = useRef(false);
  const [expanded, setExpanded] = useState(false);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [loop, setLoop] = useState(defaultLoop);
  const [seconds, setSeconds] = useState(1.8);
  const [loaded, setLoaded] = useState<{ url: string; failed: boolean }>();
  const last = frames.length - 1;
  const current = Math.min(index, last);
  const frame = frames[current];
  const next = stepFrameIndex(current, frames.length, 1, loop);
  const previous = stepFrameIndex(current, frames.length, -1, loop);
  const nextUrl = frames[next].url;
  const settled = loaded?.url === frame.url;
  const failed = settled && loaded.failed;
  const draft = frame.status === "DRAFT" || /imagegen|codex/i.test(frame.tool ?? "");
  const digits = Math.max(2, String(frames.length).length);

  function seek(to: number) {
    setIndex(to);
    if (!loop && to === last) setPlaying(false);
  }

  useEffect(() => {
    if (nextUrl === frame.url) return;
    const image = new Image();
    image.src = nextUrl;
    void image.decode().catch(() => { /* A failed frame is reported on stage. */ });
  }, [frame.url, nextUrl]);

  useEffect(() => {
    if (!playing || !settled) return;
    const timer = window.setTimeout(() => {
      if (!loop && current === last) setPlaying(false);
      else setIndex(next);
    }, seconds * 1000);
    return () => window.clearTimeout(timer);
  }, [current, last, loop, next, playing, seconds, settled]);

  useEffect(() => {
    const strip = stripRef.current;
    const thumb = activeThumbRef.current;
    if (!strip || !thumb) return;
    const center = () => strip.scrollTo({ left: thumb.offsetLeft - (strip.clientWidth - thumb.offsetWidth) / 2 });
    center();
    const observer = new ResizeObserver(center);
    observer.observe(strip);
    return () => observer.disconnect();
  }, [current]);

  useEffect(() => {
    function syncFullscreen() {
      const active = document.fullscreenElement === playerRef.current;
      if (!active && fullScreenOwner.current && !exitingWithControl.current) onClose();
      fullScreenOwner.current = active;
      exitingWithControl.current = false;
      setExpanded(active);
    }
    document.addEventListener("fullscreenchange", syncFullscreen);
    return () => document.removeEventListener("fullscreenchange", syncFullscreen);
  }, [onClose]);

  async function toggleFullscreen() {
    const player = playerRef.current;
    if (!player) return;
    if (document.fullscreenElement === player) {
      exitingWithControl.current = true;
      try { await document.exitFullscreen(); }
      catch { exitingWithControl.current = false; }
    } else if (expanded) {
      setExpanded(false);
    } else {
      try { await player.requestFullscreen(); }
      catch { setExpanded(true); } // Fill the viewport when native fullscreen is unavailable.
    }
  }

  function togglePlayback() {
    if (!playing && !loop && current === last) setIndex(0);
    setPlaying(!playing);
  }

  function toggleLoop() {
    if (loop && current === last) setPlaying(false);
    setLoop(!loop);
  }

  function handleKey(event: KeyboardEvent) {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    switch (event.key.toLowerCase()) {
      case " ": if (!event.repeat) togglePlayback(); break;
      case "arrowleft": seek(previous); break;
      case "arrowright": seek(next); break;
      case "f": if (!event.repeat) void toggleFullscreen(); break;
      case "escape": onClose(); break;
      default: return;
    }
    event.preventDefault();
    event.stopPropagation();
  }

  return createPortal(
    <FilePreviewDialog assetName={title} className={`keyframe-dialog${expanded ? " is-expanded" : ""}`} onClose={onClose}>
      <div className="keyframe-player" ref={playerRef} onKeyDown={handleKey}>
        <div className="keyframe-stage">
          <img src={frame.url} alt={frame.name} style={{ visibility: failed ? "hidden" : undefined }}
            onLoad={() => setLoaded({ url: frame.url, failed: false })}
            onError={() => setLoaded({ url: frame.url, failed: true })} />
          {failed && <span className="keyframe-load-error" role="status"><ImageOff size={22} />此帧图片未能加载</span>}
          <div className="keyframe-overlay">
            <div className="keyframe-caption">
              <span className="keyframe-counter">{String(current + 1).padStart(digits, "0")} / {String(frames.length).padStart(digits, "0")}</span>
              <strong title={frame.name}>{frame.name}</strong>
              <span className={`story-state-pill state-${frame.status.toLowerCase()}`}><i className="state-dot" />{frame.status}</span>
            </div>
            {draft && <small className="keyframe-quality">草图试片（成片前需 LibTV 高清重制）</small>}
          </div>
        </div>
        <div className="keyframe-deck">
          <input className="keyframe-progress" type="range" min={1} max={frames.length} value={current + 1}
            aria-label="试片进度" aria-valuetext={`第 ${current + 1} 帧，共 ${frames.length} 帧`}
            onChange={(event) => seek(event.currentTarget.valueAsNumber - 1)} />
          <div className="keyframe-controls">
            <div className="keyframe-transport">
              <button type="button" aria-label="上一帧" title="上一帧（←）" disabled={!loop && current === 0} onClick={() => seek(previous)}><ChevronLeft /></button>
              <button type="button" className="keyframe-play" aria-label={playing ? "暂停" : "播放"} title={playing ? "暂停（Space）" : "播放（Space）"} onClick={togglePlayback}>
                {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
              </button>
              <button type="button" aria-label="下一帧" title="下一帧（→）" disabled={!loop && current === last} onClick={() => seek(next)}><ChevronRight /></button>
            </div>
            <div className="keyframe-speeds" role="group" aria-label="每帧时长">
              {durations.map((duration) => <button type="button" key={duration} aria-pressed={duration === seconds} title={`每帧 ${duration} 秒`}
                onClick={() => setSeconds(duration)}>{duration.toFixed(1)}s</button>)}
            </div>
            <div className="keyframe-actions">
              <button type="button" aria-label="循环播放" aria-pressed={loop} title={loop ? "关闭循环" : "开启循环"} onClick={toggleLoop}><Repeat2 size={18} /></button>
              <button type="button" aria-label={expanded ? "退出全屏" : "全屏"} title="切换全屏（F）" onClick={() => void toggleFullscreen()}>
                {expanded ? <Minimize2 size={17} /> : <Maximize2 size={17} />}
              </button>
              <button type="button" aria-label="关闭试片" title="关闭试片（Esc）" onClick={onClose}><X size={18} /></button>
            </div>
          </div>
          <div className="keyframe-filmstrip" ref={stripRef} role="group" aria-label="缩略图胶片条">
            {frames.map((item, i) => <button type="button" key={`${i}-${item.assetId}`} ref={i === current ? activeThumbRef : undefined}
              aria-current={i === current ? "true" : undefined} aria-label={`第 ${i + 1} 帧，${item.name}`}
              title={item.name} onClick={() => seek(i)}>
              <img src={item.url} alt="" loading="lazy" decoding="async" fetchPriority="low" />
              <span>{String(i + 1).padStart(digits, "0")}</span>
            </button>)}
          </div>
        </div>
      </div>
    </FilePreviewDialog>, document.body,
  );
}
