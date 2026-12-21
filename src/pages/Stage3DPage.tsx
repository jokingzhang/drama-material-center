import { useEffect, useEffectEvent, useRef, useState, type PointerEvent } from "react";
import { Link } from "react-router-dom";
import { Vector2, Vector3 } from "three";
import {
  ArrowLeft, Box, Camera as Lens, Clipboard, Compass, Download, Eye, FileDown, FileUp,
  Grid2X2, Move, Orbit, Plus, Repeat2, Scan, Trash2, ZoomIn, ZoomOut,
} from "lucide-react";
import { constrainPitch, dragCamera, dragItem, makeStage } from "../components/Stage3DScene";
import {
  addItem, cameraDraft, cameraPosition, clamp, compass, cutAway, defaultLayout, itemHeight, kinds, lenses,
  onWall, parseLayout, pitchLabel, preset, projection, readout, resizeRoom, reverse, serializeLayout,
  updateItem, zones, type Camera, type Item, type Layout,
} from "../lib/stage3d";
import "../stage3d.css";

function download(blob: Blob, ext: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `stage3d-${Date.now()}.${ext}`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

function Measure({ label, value, min, max, change }: {
  label: string; value: number; min: number; max: number; change: (value: number) => void;
}) {
  return <label>{label}<input key={value} type="number" min={min} max={max} step=".1" defaultValue={+value.toFixed(2)}
    onKeyDown={e => { if (e.key === "Enter") e.currentTarget.blur(); }}
    onBlur={e => {
      const field = e.currentTarget;
      const next = Number.isFinite(field.valueAsNumber) ? clamp(field.valueAsNumber, min, max) : value;
      // If the requested value is rejected (e.g. occupied position), restore the model value.
      field.value = String(+value.toFixed(2));
      if (next !== +value.toFixed(2)) change(next);
    }} /></label>;
}

function StageLabels({ room, camera, current }: Pick<Layout, "room" | "camera"> & { current: Item }) {
  const w = room.width / 2, d = room.depth / 2, lens = projection(camera);
  const walls: [string, number, number][] = [["北", 0, -d], ["南", 0, d], ["西", -w, 0], ["东", w, 0]];
  const point = new Vector3(current.x, itemHeight(current, room), current.z).project(lens);
  const inFrame = Math.max(Math.abs(point.x), Math.abs(point.y), Math.abs(point.z)) < 1;
  const label = inFrame && (camera.pitch === 90 || !cutAway(current, lens.position));
  return <>{walls.map(([name, x, z]) => {
    const near = (lens.position.x - x) * x + (lens.position.z - z) * z > 0;
    const p = new Vector3(x, near ? .05 : room.height - .2, z).project(lens);
    if (Math.abs(p.z) > 1 || Math.abs(p.x) > 1 || Math.abs(p.y) > 1) return null;
    return <span key={name} className="s3-wall" style={{
      left: `${clamp(50 * (1 + p.x), 5, 95)}%`, top: `${clamp(50 * (1 - p.y), 7, 93)}%`,
    }}>{name}</span>;
  })}
    {label && <span className="s3-label" style={{
      left: `${clamp(50 * (1 + point.x), 15, 85)}%`, top: `${clamp(50 * (1 - point.y), 17, 95)}%`,
      borderColor: current.color,
    }}>{current.name}</span>}
  </>;
}

function pointer(e: PointerEvent<HTMLCanvasElement>) {
  const rect = e.currentTarget.getBoundingClientRect();
  return new Vector2(2 * (e.clientX - rect.left) / rect.width - 1, 1 - 2 * (e.clientY - rect.top) / rect.height);
}

export default function Stage3DPage() {
  const [layout, setLayout] = useState(defaultLayout);
  const [selected, select] = useState(layout.items[0].id);
  const [pan, setPan] = useState(false);
  const [empty, setEmpty] = useState(true);
  const [notice, setNotice] = useState("");
  const [fallback, setFallback] = useState(false);
  const [error, setError] = useState("");
  const canvas = useRef<HTMLCanvasElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const stage = useRef<ReturnType<typeof makeStage> | null>(null);
  const drag = useRef<{ id: number; origin: Vector2; item?: Item; camera: Camera; pan: boolean } | null>(null);
  const { room, items, camera, safe } = layout;
  const current = items.find(i => i.id === selected) ?? items[0];
  const count = items.filter(i => i.kind === "actor").length;
  const view = readout(layout);
  const position = cameraPosition(camera);

  function zoom(factor: number) {
    setLayout(prev => ({ ...prev, camera: constrainPitch({ ...prev.camera, distance: clamp(prev.camera.distance * factor, .25, 600) }) }));
  }

  const draw = useEffectEvent(() => stage.current?.render(layout, selected));
  useEffect(() => {
    const node = canvas.current!;
    try {
      stage.current = makeStage(node);
    } catch {
      setError("当前环境无法启动 WebGL 2。仍可编辑布局和复制机位草稿。");
    }
    function wheel(e: WheelEvent) {
      e.preventDefault();
      zoom(Math.exp(clamp(e.deltaY, -120, 120) * .002));
    }
    node.addEventListener("wheel", wheel, { passive: false });
    const resize = new ResizeObserver(() => draw());
    resize.observe(node);
    return () => {
      resize.disconnect();
      node.removeEventListener("wheel", wheel);
      stage.current?.dispose();
      stage.current = null;
    };
  }, []);

  useEffect(() => { draw(); }, [layout, selected]);

  useEffect(() => {
    if (!notice) return;
    const timeout = setTimeout(() => setNotice(""), 3500);
    return () => clearTimeout(timeout);
  }, [notice]);

  function start(e: PointerEvent<HTMLCanvasElement>) {
    if (!e.isPrimary) return;
    const origin = pointer(e);
    const move = pan || e.shiftKey || e.button !== 0;
    const hit = move ? undefined : stage.current?.pick(camera, origin);
    const item = items.find(i => i.id === hit);
    if (item) select(item.id);
    drag.current = { origin, id: e.pointerId, camera, pan: move, item };
    e.currentTarget.setPointerCapture(e.pointerId);
  }

  function move(e: PointerEvent<HTMLCanvasElement>) {
    const initial = drag.current;
    if (!initial || e.pointerId !== initial.id) return;
    const delta = pointer(e).sub(initial.origin);
    const { item } = initial;
    if (item) {
      const next = dragItem(initial.camera, item, delta);
      if (next) setLayout(prev => updateItem(prev, item.id, next));
    } else {
      const next = dragCamera(initial.camera, delta, initial.pan);
      setLayout(prev => ({ ...prev, camera: next }));
    }
  }

  function add(kind: Item["kind"]) {
    const next = addItem(layout, kind);
    if (next === layout) return setNotice("已达到数量上限或空间不足");
    select(next.items.at(-1)!.id);
    setLayout(next);
    setPan(false);
  }

  function remove() {
    const remaining = items.filter(i => i.id !== selected);
    select(remaining[0].id);
    setLayout({ ...layout, items: remaining });
  }

  async function restore(input: File) {
    try {
      if (input.size > 256 * 1024) throw new Error("布局文件过大");
      const next = parseLayout(await input.text());
      setLayout(next);
      select(next.items[0].id);
      setPan(false);
      setNotice("已载入房间和机位");
    } catch (reason) {
      setNotice(reason instanceof SyntaxError ? "无法读取布局 JSON" : String(reason));
    }
  }

  async function exportImage() {
    if (!stage.current) return;
    try {
      download(await stage.current.png(layout, selected, empty), "png");
      setNotice("已导出 1920 × 1080 PNG");
    } catch { setNotice("导出失败，请检查 WebGL 是否可用"); }
  }

  async function copy() {
    const draft = cameraDraft(layout);
    try {
      await navigator.clipboard.writeText(draft);
      setFallback(false);
      setNotice("已复制机位、朝向和构图草稿");
    } catch { setFallback(true); }
  }

  function aim(next: Camera) { setLayout({ ...layout, camera: next }); }
  const change = (patch: Parameters<typeof updateItem>[2]) => setLayout(prev => updateItem(prev, selected, patch));

  return <main className="s3">
    <header className="s3-header">
      <div className="s3-row">
        <Link to="/" aria-label="返回项目首页"><ArrowLeft size={19} /></Link>
        <h1><Box size={21} />3D 机位白模台</h1>
      </div>
      <div className="s3-row">
        <input type="file" ref={file} hidden accept=".json,application/json" onChange={e => {
          const input = e.target.files?.[0];
          if (input) void restore(input);
          e.target.value = "";
        }} />
        <button onClick={() => file.current?.click()}><FileUp />导入布局</button>
        <button onClick={() => download(new Blob([serializeLayout(layout)], { type: "application/json" }), "json")}><FileDown />导出 JSON</button>
        <button className="s3-primary" disabled={!!error} onClick={exportImage}><Download />导出干净白模图</button>
      </div>
    </header>
    <div className="s3-body">
      <div className="s3-work">
        <div className="s3-toolbar">
          <div className="s3-row">
            <button onClick={() => aim(preset(room, "eye", camera.focal))}><Eye />1.5 m 成人平视</button>
            <button onClick={() => aim(preset(room, "high", camera.focal))}><Box />高机位 3/4 全景</button>
            <button onClick={() => aim(preset(room, "top", camera.focal))}><Grid2X2 />俯视平面</button>
            <button className="s3-reverse" onClick={() => aim(reverse(camera))}><Repeat2 />反打 180°</button>
          </div>
          <div className="s3-row">
            <button aria-pressed={!pan} onClick={() => setPan(false)}><Orbit />环绕</button>
            <button aria-pressed={pan} onClick={() => setPan(true)}><Move />平移</button>
            <button aria-label="拉远" onClick={() => zoom(1.15)}><ZoomOut /></button>
            <button aria-label="推近" onClick={() => zoom(1 / 1.15)}><ZoomIn /></button>
          </div>
        </div>
        <div className="s3-frame">
          <canvas ref={canvas} aria-label="三维房间与机位" style={{ cursor: pan ? "move" : "grab" }}
            onContextMenu={e => e.preventDefault()} onPointerDown={start} onPointerMove={move}
            onLostPointerCapture={() => { drag.current = null; }} />
          {safe && <div className="s3-safe" />}
          <StageLabels room={room} camera={camera} current={current} />
          {error && <p role="alert">{error}</p>}
        </div>
        <div className="s3-toolbar">
          <div className="s3-row"><Lens />
            {lenses.map(focal => <button key={focal} aria-pressed={camera.focal === focal}
              onClick={() => aim({ ...camera, focal })}>{focal} mm</button>)}
          </div>
          <div className="s3-row"><Scan />16:9
            <label><input type="checkbox" checked={safe} onChange={() => setLayout({ ...layout, safe: !safe })} />9:16 安全线</label>
            <label><input type="checkbox" checked={empty} onChange={() => setEmpty(!empty)} />导出时隐藏人偶</label>
          </div>
        </div>
        <div className="s3-readout">
          <div className="s3-toolbar">
            <h2><Compass size={17} />机位在{view.station} · 镜头朝{view.direction}</h2>
            <button onClick={copy}><Clipboard />复制机位三要素</button>
          </div>
          <p>机高 {position.y.toFixed(2)} m　{camera.pitch === 90 ? `正交俯视 · 上方朝${compass(camera.yaw)}` :
            `方位角 ${camera.yaw.toFixed(1)}° · ${pitchLabel(camera.pitch)}`}　{camera.focal} mm</p>
          <div className="s3-thirds">
            {zones.map((zone, i) => <div key={zone}><small>{["画左", "正中", "画右"][i]}</small><strong>{view[zone].join("、") || "—"}</strong></div>)}
          </div>
          {view.outside.length > 0 && <p>画外或切除墙面　{view.outside.join("、")}</p>}
          <p>按横屏三等分读取对象中轴，前后遮挡请对照画面核验。</p>
          {fallback && <textarea aria-label="手动复制机位草稿" readOnly value={cameraDraft(layout)} onFocus={e => e.target.select()} />}
        </div>
      </div>

      <aside>
        <section>
          <h2>房间尺寸 <small>米</small></h2>
          <div className="s3-inputs">
            {(["width", "depth", "height"] as const).map((key, i) => <Measure key={key} label={["长 · 东西", "宽 · 南北", "高"][i]}
              value={room[key]} min={i === 2 ? 2.3 : 3} max={i === 2 ? 10 : 30}
              change={v => setLayout(resizeRoom(layout, { ...room, [key]: v }))} />)}
          </div>
        </section>
        <section>
          <h2>角色与地标 <small>{count} / 8 人</small></h2>
          <div className="s3-row">
            {(Object.keys(kinds) as Item["kind"][]).map(kind => <button key={kind} disabled={kind === "actor" && count >= 8}
              onClick={() => add(kind)}><Plus />{kinds[kind]}</button>)}
          </div>
          <div className="s3-list">
            {items.map(i => <button key={i.id} aria-pressed={i.id === selected} onClick={() => select(i.id)}>
              <i style={{ background: i.color }} /><span>{i.name}</span><small>{onWall(i) ? compass(i.yaw + 180) + "墙" : kinds[i.kind]}</small>
            </button>)}
          </div>
        </section>
        <section>
          <h2>编辑{kinds[current.kind]}</h2>
          <div className="s3-edit">
            <input aria-label="对象名称" key={selected + current.name} defaultValue={current.name} maxLength={32}
              onKeyDown={e => { if (e.key === "Enter" && !e.nativeEvent.isComposing) e.currentTarget.blur(); }}
              onBlur={e => {
                const name = e.currentTarget.value.trim();
                if (!name) e.currentTarget.value = current.name;
                else change({ name });
              }} />
            <button aria-label="删除所选对象" disabled={current.kind === "actor" && count === 1} onClick={remove}><Trash2 /></button>
          </div>
          <div className="s3-inputs">
            <Measure label="X · 东为正" value={current.x} min={-room.width / 2} max={room.width / 2} change={x => change({ x })} />
            <Measure label="Z · 南为正" value={current.z} min={-room.depth / 2} max={room.depth / 2} change={z => change({ z })} />
          </div>
          {onWall(current) ? <p>拖至目标墙面即可吸附，建议使用俯视平面。</p> :
            <label className="s3-yaw">朝向 {compass(current.yaw)} · {Math.round(current.yaw)}°
              <input type="range" min={0} max={359} value={current.yaw} onChange={e => change({ yaw: +e.target.value })} />
            </label>}
        </section>
        <section className="s3-tips">
          <p>拖动物体调整站位，拖空白处环绕。按住 Shift 或右键拖动平移，滚轮推拉机位。</p>
          <p>每格 0.5 m，人偶高 1.7 m。布局仅保留在当前页面，离开前可导出 JSON。</p>
        </section>
      </aside>
    </div>
    {notice && <output role="status">{notice}</output>}
  </main>;
}
