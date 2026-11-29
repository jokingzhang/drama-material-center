import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrayBufferTarget, Muxer } from "webm-muxer";
import { buildMotion2DEngine, FPS, HEIGHT, motionScenes, WIDTH, type Ep02MotionId } from "../components/Ep02Motion2D";
import { studioOpsPath } from "../lib/routes";

type Result = { ok: boolean; bytes: number; path: string };
declare global {
  interface Window {
    __renderEp02Motion?: (id: Ep02MotionId) => Promise<Result>;
    __renderAllEp02Motion?: () => Promise<Array<Result & { id: Ep02MotionId }>>;
    __ep02MotionReady?: boolean;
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
    bitrate: 20_000_000,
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
    output(chunk, meta) { muxer.addVideoChunk(chunk, meta); chunks++; },
    error(e) { error = e; wake?.(); },
  });
  try {
    encoder.configure(config);
    for (let i = 0; i < totalFrames; i++) {
      signal.throwIfAborted();
      if (error) throw error;
      draw(i / FPS);
      const ts = Math.round((i * 1e6) / FPS);
      const frame = new VideoFrame(canvas, { timestamp: ts, duration: Math.round(((i + 1) * 1e6) / FPS) - ts });
      try { encoder.encode(frame, { keyFrame: i % 60 === 0 }); } finally { frame.close(); }
      if (encoder.encodeQueueSize >= 6) {
        await new Promise<void>(resolve => {
          const done = () => { encoder.removeEventListener("dequeue", done); signal.removeEventListener("abort", done); resolve(); };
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

export function Ep02MotionPage() {
  const [active, setActive] = useState<Ep02MotionId>(motionScenes[0].id);
  const [time, setTime] = useState(2.0);
  const [status, setStatus] = useState("加载 2K 动效资产中…");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const engineRef = useRef<Awaited<ReturnType<typeof buildMotion2DEngine>> | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const recRef = useRef(false);

  const selected = motionScenes.find(s => s.id === active)!;

  useEffect(() => {
    const ac = new AbortController();
    abortRef.current = ac;
    void buildMotion2DEngine(canvasRef.current!, ac.signal)
      .then(eng => {
        if (ac.signal.aborted) return;
        engineRef.current = eng;
        setReady(true);
        window.__ep02MotionReady = true;
        setStatus("v7 2D 动效片场就绪（1440×1920）");
      })
      .catch(e => { if (!ac.signal.aborted) setStatus(String(e)); });
    return () => { ac.abort(); window.__ep02MotionReady = false; engineRef.current = null; };
  }, []);

  useEffect(() => {
    if (ready && !recRef.current) engineRef.current?.draw(active, time);
  }, [ready, active, time, busy]);

  const render = useCallback(async (id: Ep02MotionId) => {
    const eng = engineRef.current, target = canvasRef.current, sig = abortRef.current?.signal;
    const spec = motionScenes.find(s => s.id === id);
    if (!eng || !target || !spec || !sig) throw new Error("Not ready");
    recRef.current = true; setBusy(true); setActive(id); setTime(0);
    try {
      const blob = await encodeFrames(target, spec.frames, t => eng.draw(id, t), (f, n) => setStatus(`${spec.label} ${f + 1}/${n}`), sig);
      const res = await fetch(`/api/studio-ops/render-output?dir=ep02-video&name=${id}_v7.webm`, {
        method: "POST", headers: { "Content-Type": "video/webm" }, body: blob, signal: sig,
      });
      if (!res.ok) throw new Error(await res.text());
      const out: Result = await res.json();
      setStatus(`已保存 ${id}_v7.webm (${(out.bytes / 1048576).toFixed(1)} MB)`);
      return out;
    } finally {
      recRef.current = false; setBusy(false);
    }
  }, []);

  useEffect(() => {
    window.__renderEp02Motion = render;
    window.__renderAllEp02Motion = async () => {
      const arr = [];
      for (const s of motionScenes) arr.push({ id: s.id, ...(await render(s.id)) });
      return arr;
    };
    return () => { delete window.__renderEp02Motion; delete window.__renderAllEp02Motion; };
  }, [render]);

  return (
    <main style={{ minHeight: "100vh", background: "#141218", color: "#F6EFE2", padding: "16px", textAlign: "center" }}>
      <header>
        <Link style={{ color: "#E29E54" }} to={studioOpsPath("accounts")}>← 返回运营工作台</Link>
        <h1 style={{ fontSize: 22, margin: "8px 0" }}>EP02 · v7 极简暖炭灰 2D 动效片场（3:4 2K）</h1>
      </header>
      <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 10 }}>
        <select value={active} disabled={busy} onChange={e => { setActive(e.target.value as Ep02MotionId); setTime(0); }}>
          {motionScenes.map(s => <option key={s.id} value={s.id}>{s.label} ({(s.frames / FPS).toFixed(2)}s)</option>)}
        </select>
        <input type="range" step={1 / FPS} min={0} max={selected.frames / FPS} value={time} onChange={e => setTime(Number(e.target.value))} />
        <output>{time.toFixed(2)}s</output>
        <button disabled={!ready || busy} onClick={() => void render(active)}>导出当前</button>
        <button disabled={!ready || busy} onClick={() => void window.__renderAllEp02Motion?.()}>导出全部 6 段</button>
        <span>{status}</span>
      </div>
      <canvas ref={canvasRef} width={WIDTH} height={HEIGHT} style={{ height: "min(78vh,126vw)", aspectRatio: "3/4", maxWidth: "100%" }} />
    </main>
  );
}
