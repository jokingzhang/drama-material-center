import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrayBufferTarget, Muxer } from "webm-muxer";
import {
  buildEp04ThreeStage,
  ep04ThreeScenes,
  FPS,
  HEIGHT,
  WIDTH,
  type Ep04ThreeSceneId,
} from "../components/Ep04ThreeScenes";
import { studioOpsPath } from "../lib/routes";

type Result = { ok: boolean; bytes: number; path: string };

declare global {
  interface Window {
    __renderEp04Three?: (id: Ep04ThreeSceneId) => Promise<Result>;
    __renderAllEp04Three?: () => Promise<Array<Result & { id: Ep04ThreeSceneId }>>;
    __ep04ThreeReady?: boolean;
  }
}

async function encodeFrames(
  canvas: HTMLCanvasElement,
  totalFrames: number,
  draw: (t: number) => void,
  progress: (f: number, total: number) => void,
  signal: AbortSignal,
) {
  const config: VideoEncoderConfig = {
    codec: "vp09.00.41.08",
    width: WIDTH,
    height: HEIGHT,
    framerate: FPS,
    bitrate: 28_000_000,
    latencyMode: "realtime",
  };
  const muxer = new Muxer({
    target: new ArrayBufferTarget(),
    video: { codec: "V_VP9", width: WIDTH, height: HEIGHT, frameRate: FPS },
  });
  let error: Error | undefined;
  let wake: (() => void) | undefined;
  let chunks = 0;
  const encoder = new VideoEncoder({
    output(chunk, meta) {
      muxer.addVideoChunk(chunk, meta);
      chunks++;
    },
    error(e) {
      error = e;
      wake?.();
    },
  });
  try {
    encoder.configure(config);
    for (let i = 0; i < totalFrames; i++) {
      signal.throwIfAborted();
      if (error) throw error;
      draw(i / FPS);
      const ts = Math.round((i * 1e6) / FPS);
      const frame = new VideoFrame(canvas, {
        timestamp: ts,
        duration: Math.round(((i + 1) * 1e6) / FPS) - ts,
      });
      try {
        encoder.encode(frame, { keyFrame: i % 60 === 0 });
      } finally {
        frame.close();
      }
      if (encoder.encodeQueueSize >= 6) {
        await new Promise<void>(resolve => {
          const done = () => {
            encoder.removeEventListener("dequeue", done);
            signal.removeEventListener("abort", done);
            resolve();
          };
          encoder.addEventListener("dequeue", done, { once: true });
          signal.addEventListener("abort", done, { once: true });
          wake = done;
        });
        wake = undefined;
      }
      if (i % 30 === 0) progress(i, totalFrames);
    }
    signal.throwIfAborted();
    if (error) throw error;
    await encoder.flush();
    if (chunks !== totalFrames) throw new Error(`Expected ${totalFrames} frames, got ${chunks}`);
    muxer.finalize();
    return new Blob([muxer.target.buffer], { type: "video/webm" });
  } finally {
    if (encoder.state !== "closed") encoder.close();
  }
}

export function Ep04MotionPage() {
  const [active, setActive] = useState<Ep04ThreeSceneId>(ep04ThreeScenes[1].id);
  const [time, setTime] = useState(14.0);
  const [playing, setPlaying] = useState(false);
  const [status, setStatus] = useState("加载 EP04 Three.js 3D 动效片场中…");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<Awaited<ReturnType<typeof buildEp04ThreeStage>> | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const recRef = useRef(false);

  const selected = ep04ThreeScenes.find(s => s.id === active)!;
  const maxSec = selected.frames / FPS;

  useEffect(() => {
    const ac = new AbortController();
    abortRef.current = ac;
    void buildEp04ThreeStage(canvasRef.current!, ac.signal)
      .then(st => {
        if (ac.signal.aborted) {
          st.dispose();
          return;
        }
        stageRef.current = st;
        setReady(true);
        window.__ep04ThreeReady = true;
        setStatus("EP04 Three.js 3D 片场就绪（3:4 2K · 1440×1920 WebGL）");
      })
      .catch(e => {
        if (!ac.signal.aborted) setStatus(String(e));
      });
    return () => {
      ac.abort();
      window.__ep04ThreeReady = false;
      stageRef.current?.dispose();
      stageRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (ready && !recRef.current) stageRef.current?.draw(active, time);
  }, [ready, active, time, busy]);

  useEffect(() => {
    if (!playing || !ready || busy) return;
    let rafId = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      setTime(prev => (prev + dt >= maxSec ? 0 : prev + dt));
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [playing, ready, busy, maxSec]);

  const render = useCallback(async (id: Ep04ThreeSceneId) => {
    const st = stageRef.current, target = canvasRef.current, sig = abortRef.current?.signal;
    const spec = ep04ThreeScenes.find(s => s.id === id);
    if (!st || !target || !spec || !sig) throw new Error("3D stage not ready");
    setPlaying(false);
    recRef.current = true;
    setBusy(true);
    setActive(id);
    setTime(0);
    try {
      const blob = await encodeFrames(
        target,
        spec.frames,
        t => st.draw(id, t),
        (f, n) => setStatus(`3D 导出 ${spec.label} · ${f + 1}/${n}`),
        sig,
      );
      const res = await fetch(`/api/studio-ops/render-output?dir=ep04-hd-video&name=${id}_v2.webm`, {
        method: "POST",
        headers: { "Content-Type": "video/webm" },
        body: blob,
        signal: sig,
      });
      if (!res.ok) throw new Error(await res.text());
      const out: Result = await res.json();
      setStatus(`已保存 ${id}_v2.webm (${(out.bytes / 1048576).toFixed(1)} MB)`);
      return out;
    } finally {
      recRef.current = false;
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    window.__renderEp04Three = render;
    window.__renderAllEp04Three = async () => {
      const arr = [];
      for (const s of ep04ThreeScenes) arr.push({ id: s.id, ...(await render(s.id)) });
      return arr;
    };
    return () => {
      delete window.__renderEp04Three;
      delete window.__renderAllEp04Three;
    };
  }, [render]);

  return (
    <main style={{ minHeight: "100vh", background: "#10141E", color: "#F6F4EE", padding: "16px", textAlign: "center" }}>
      <header>
        <Link style={{ color: "#F0A850" }} to={studioOpsPath("accounts")}>← 返回运营工作台</Link>
        <h1 style={{ fontSize: 22, margin: "8px 0" }}>EP04 · Three.js 3D 电影参数可视化片场（3:4 2K WebGL）</h1>
      </header>
      <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
        <select
          value={active}
          disabled={busy}
          onChange={e => {
            setPlaying(false);
            setActive(e.target.value as Ep04ThreeSceneId);
            setTime(0);
          }}
        >
          {ep04ThreeScenes.map(s => (
            <option key={s.id} value={s.id}>
              {s.label} ({(s.frames / FPS).toFixed(2)}s)
            </option>
          ))}
        </select>
        <button disabled={!ready || busy} onClick={() => setPlaying(p => !p)}>
          {playing ? "暂停 3D 预览" : "播放 3D 预览"}
        </button>
        <input
          type="range"
          step={1 / FPS}
          min={0}
          max={maxSec}
          value={time}
          onChange={e => {
            setPlaying(false);
            setTime(Number(e.target.value));
          }}
          style={{ width: 260 }}
        />
        <output style={{ fontFamily: "monospace" }}>
          {time.toFixed(2)}s / {maxSec.toFixed(2)}s
        </output>
        <button disabled={!ready || busy} onClick={() => void render(active)}>
          导出当前 3D 2K
        </button>
        <button disabled={!ready || busy} onClick={() => void window.__renderAllEp04Three?.()}>
          一键导出全部 4 段 3D
        </button>
        <span style={{ color: "#FBE0B4", fontSize: 13 }}>{status}</span>
      </div>
      <canvas
        ref={canvasRef}
        width={WIDTH}
        height={HEIGHT}
        style={{ height: "min(78vh, 126vw)", aspectRatio: "3/4", maxWidth: "100%", borderRadius: 12, boxShadow: "0 14px 48px rgba(0,0,0,0.65)" }}
      />
    </main>
  );
}
