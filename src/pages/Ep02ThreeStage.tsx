import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrayBufferTarget, Muxer } from "webm-muxer";
import { buildStage, FPS, HEIGHT, scenes, WIDTH, type Ep02SceneId } from "../components/Ep02StageScenes";
import { studioOpsPath } from "../lib/routes";

export type { Ep02SceneId };
type Result = { ok: boolean; bytes: number; path: string };
declare global {
  interface Window {
    __renderEp02Scene?: (id: Ep02SceneId) => Promise<Result>;
    __renderAllEp02?: () => Promise<Array<Result & { id: Ep02SceneId }>>;
    __ep02StageReady?: boolean;
  }
}

async function encode(canvas: HTMLCanvasElement, seconds: number, draw: (t: number) => void,
  progress: (frame: number, total: number) => void, signal: AbortSignal) {
  // Fixed presentation timestamps decouple camera/physics time from GPU speed and tab visibility.
  const config: VideoEncoderConfig = { codec: "vp09.00.41.08", width: WIDTH, height: HEIGHT, framerate: FPS,
    bitrate: 24_000_000, latencyMode: "realtime" };
  const muxer = new Muxer({ target: new ArrayBufferTarget(),
    video: {codec:"V_VP9", width:WIDTH, height:HEIGHT, frameRate:FPS} });
  let error: Error | undefined;
  let wake: (() => void) | undefined;
  let chunks = 0;
  const encoder = new VideoEncoder({
    output(chunk, metadata) {
      muxer.addVideoChunk(chunk, metadata);
      chunks++;
    },
    error(e) { error = e; wake?.(); },
  });
  const total = Math.ceil(seconds * FPS);
  try {
    encoder.configure(config);
    for (let i=0;i<total;i++) {
      signal.throwIfAborted();
      if (error) throw error;
      draw(i/FPS);
      const timestamp = Math.round(i*1e6/FPS);
      const frame = new VideoFrame(canvas, {timestamp, duration:Math.round((i+1)*1e6/FPS)-timestamp});
      try { encoder.encode(frame,{keyFrame:i%60===0}); } finally {frame.close();}
      if (encoder.encodeQueueSize >= 6) {
        await new Promise<void>(resolve => {
          encoder.addEventListener("dequeue", resolveQueue, {once:true});
          signal.addEventListener("abort", resolveQueue, {once:true});
          function resolveQueue() {
            encoder.removeEventListener("dequeue", resolveQueue);
            signal.removeEventListener("abort", resolveQueue);
            resolve();
          }
          wake = resolveQueue;
        });
        wake = undefined;
      }
      if (i%30===0) progress(i,total);
    }
    signal.throwIfAborted();
    if (error) throw error;
    await encoder.flush();
    if (chunks !== total) throw new Error(`期望 ${total} 帧，实际编码 ${chunks} 帧`);
    muxer.finalize();
    return new Blob([muxer.target.buffer],{type:"video/webm"});
  } finally { if (encoder.state !== "closed") encoder.close(); }
}

export function Ep02ThreeStage() {
  const [active, setActive] = useState<Ep02SceneId>(scenes[0].id);
  const [time, setTime] = useState(1.5);
  const [status, setStatus] = useState("加载已选纹理…");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const rig = useRef<Awaited<ReturnType<typeof buildStage>> | null>(null);
  const controller = useRef<AbortController | null>(null);
  const recording = useRef(false);
  const selected = scenes.find(s=>s.id===active)!;
  useEffect(() => {
    const work = new AbortController();
    controller.current = work;
    void buildStage(canvas.current!,work.signal).then(stage=>{
      if (work.signal.aborted) { stage.dispose(); return; }
      rig.current = stage;
      setReady(true); window.__ep02StageReady = true; setStatus("片场就绪");
    }).catch(e=>{ if (!work.signal.aborted) setStatus(String(e)); });
    return () => { work.abort(); window.__ep02StageReady=false; rig.current?.dispose(); rig.current=null; };
  },[]);
  useEffect(()=>{
    if (ready && !recording.current) rig.current?.draw(active,time);
  },[ready,active,time,busy]);
  const render = useCallback(async (id: Ep02SceneId) => {
    const stage = rig.current, target = canvas.current, signal = controller.current?.signal;
    const spec = scenes.find(s=>s.id===id);
    if (!stage || !target || !spec || !signal) throw new Error("场景尚未就绪");
    if (recording.current) throw new Error("当前场景正在导出");
    recording.current = true; setBusy(true); setActive(id); setTime(0);
    try {
      const blob = await encode(target, spec.seconds, t=>stage.draw(id,t),
        (f,n)=>setStatus(`导出${spec.label} · ${f+1}/${n} 帧`), signal);
      const response = await fetch(`/api/studio-ops/render-output?dir=ep02-video&name=${id}_v6.webm`,
        {method:"POST",headers:{"Content-Type":"video/webm"},body:blob,signal});
      if (!response.ok) throw new Error(await response.text());
      const result: Result = await response.json();
      if (!result.ok || result.bytes !== blob.size) throw new Error("写盘字节数不符");
      setStatus(`${spec.label}已保存 · ${(result.bytes/1048576).toFixed(1)} MB`); return result;
    } catch (e) {setStatus(String(e)); throw e;}
    finally {recording.current=false;setBusy(false);}
  },[]);
  useEffect(()=>{
    window.__renderEp02Scene=render;
    window.__renderAllEp02=async ()=>{
      const results = [];
      for (const s of scenes) results.push({id:s.id,...await render(s.id)});
      return results;
    };
    return ()=>{delete window.__renderEp02Scene; delete window.__renderAllEp02;};
  },[render]);
  return <main style={{minHeight:"100vh",background:"#0b111e",color:"#f5ebd6",padding:"16px",textAlign:"center"}}>
    <header><Link style={{color:"#d9b98e"}} to={studioOpsPath("accounts")}>返回运营工作台</Link>
      <h1 style={{fontSize:22,margin:"8px 0"}}>EP02 选脸片场</h1></header>
    <div style={{display:"flex",justifyContent:"center",alignItems:"center",gap:12,flexWrap:"wrap",marginBottom:10}}>
      <select aria-label="场景" value={active} disabled={busy} onChange={e=>{setActive(e.target.value as Ep02SceneId);setTime(0);}}>
        {scenes.map(s=><option key={s.id} value={s.id}>{s.label}</option>)}</select>
      <input aria-label="预览时间" disabled={!ready||busy} type="range" step={1/FPS} min={0} max={selected.seconds} value={time} onChange={e=>setTime(Number(e.target.value))}/>
      <output>{time.toFixed(1)} / {selected.seconds.toFixed(1)} s</output>
      <button disabled={!ready||busy} onClick={()=>void render(active).catch(()=>{})}>导出当前 WebM</button>
      <button id="exportAll" disabled={!ready||busy} onClick={()=>void window.__renderAllEp02?.().catch(()=>{})}>导出全部七段</button>
      <span role="status">{status}</span>
    </div>
    <canvas ref={canvas} width={WIDTH} height={HEIGHT} style={{height:"min(79vh,128vw)",aspectRatio:"3/4",maxWidth:"100%"}}/>
  </main>;
}
