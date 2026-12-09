#!/usr/bin/env python3
"""Ingest a LibTV canvas completely via official `libtv` CLI and download image assets locally."""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path


def run_libtv(args: list[str]) -> dict:
    proc = subprocess.run(
        ["libtv", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def safe_filename(text: str, max_len: int = 48) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", (text or "unnamed").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return (cleaned or "unnamed")[:max_len]


def download_file(url: str, dest: Path) -> tuple[bool, str]:
    if dest.exists() and dest.stat().st_size > 0:
        return True, "cached"
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            tmp = dest.with_suffix(dest.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return True, f"downloaded ({len(data)} bytes)"
        except Exception as exc:
            if attempt == 2:
                return False, str(exc)
    return False, "unknown"


def extract_node_summary(node_detail: dict, group_name: str) -> dict:
    nk = node_detail.get("nodeKey") or node_detail.get("id")
    data = node_detail.get("data", {})
    params = data.get("params", {}) or {}
    tracking = ((data.get("taskInfo") or {}).get("tracking") or {}).get("commonParams") or {}
    settings = params.get("settings") or {}
    urls = data.get("url") or []
    if isinstance(urls, str):
        urls = [urls]
    meta_items = (data.get("resourceMeta") or {}).get("items") or []
    first_meta = meta_items[0] if meta_items else {}
    return {
        "nodeKey": nk,
        "type": node_detail.get("nodeType") or data.get("type"),
        "name": node_detail.get("name") or data.get("name") or "",
        "group": group_name,
        "action": data.get("action"),
        "model": tracking.get("model_name") or params.get("model") or "",
        "modelVersionId": tracking.get("model_version_id") or "",
        "modeType": params.get("modeType") or "",
        "settings": settings,
        "durationSec": first_meta.get("durationSec") or settings.get("duration") or params.get("duration"),
        "width": first_meta.get("width"),
        "height": first_meta.get("height"),
        "byteSize": first_meta.get("byteSize"),
        "prompt": params.get("prompt") or "",
        "textContent": data.get("content") if (node_detail.get("nodeType") == "text" or data.get("type") == "text") else None,
        "imageInputs": [
            {
                "nodeId": x.get("nodeId"),
                "label": x.get("label"),
                "url": x.get("url"),
                "width": x.get("width"),
                "height": x.get("height"),
            }
            for x in (params.get("imageList") or [])
        ],
        "videoInputs": [
            {
                "nodeId": x.get("nodeId"),
                "label": x.get("label"),
                "url": x.get("url"),
                "durationSec": x.get("durationSec"),
            }
            for x in (params.get("videoList") or [])
        ],
        "audioInputs": params.get("audioList") or [],
        "urls": urls,
        "submittedAtMs": ((data.get("taskInfo") or {}).get("tracking") or {}).get("submittedAtMs"),
        "updatedAtMs": data.get("_updatedAtMs"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-uuid", required=True)
    parser.add_argument("--out-record-dir", required=True)
    parser.add_argument("--out-image-dir", required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    rec_dir = Path(args.out_record_dir)
    img_dir = Path(args.out_image_dir)
    rec_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] Fetching canvas graph & groups for {args.project_uuid}...", flush=True)
    graph = run_libtv(["project", args.project_uuid])
    groups_resp = run_libtv(["group", "list", "-p", args.project_uuid])
    groups = groups_resp.get("groups", [])

    node_to_group = {}
    for g in groups:
        gname = g.get("name") or g.get("groupNodeKey")
        for cid in g.get("childNodeIds", []):
            node_to_group[cid] = gname

    (rec_dir / "canvas_graph.json").write_text(
        json.dumps({"graph": graph, "groups": groups}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    non_group_nodes = [n for n in graph.get("nodes", []) if n.get("type") != "group"]
    print(f"[2/4] Fetching full details for {len(non_group_nodes)} non-group nodes...", flush=True)

    full_raw = {}
    summaries = []
    errors = []

    def fetch_one(node: dict):
        nid = node["id"]
        detail = run_libtv(["node", "-p", args.project_uuid, nid])
        return nid, detail

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(fetch_one, n): n for n in non_group_nodes}
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            n = futs[fut]
            try:
                nid, detail = fut.result()
                full_raw[nid] = detail
                summaries.append(extract_node_summary(detail, node_to_group.get(nid, "未分组")))
            except Exception as exc:
                errors.append({"id": n["id"], "error": str(exc)})
            if done % 30 == 0 or done == len(non_group_nodes):
                print(f"    fetched {done}/{len(non_group_nodes)} nodes...", flush=True)

    summaries.sort(key=lambda x: (x["group"], x["type"] or "", x["submittedAtMs"] or 0, x["nodeKey"]))
    (rec_dir / "canvas_nodes_full.json").write_text(
        json.dumps({"projectUuid": args.project_uuid, "count": len(summaries), "errors": errors, "nodes": summaries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (rec_dir / "canvas_nodes_raw.json").write_text(
        json.dumps(full_raw, ensure_ascii=False),
        encoding="utf-8",
    )

    # Download all image nodes
    img_nodes = [n for n in summaries if n["type"] == "image" and n["urls"]]
    print(f"[3/4] Downloading {len(img_nodes)} image assets...", flush=True)
    asset_manifest = {}

    def dl_img(n: dict):
        url = n["urls"][0]
        ext = Path(urllib.parse.urlparse(url).path).suffix or ".png"
        if ext.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            ext = ".png"
        gfolder = safe_filename(n["group"], 24)
        fname = f"{n['nodeKey']}_{safe_filename(n['name'], 36)}{ext}"
        dest = img_dir / gfolder / fname
        ok, info = download_file(url, dest)
        return n["nodeKey"], str(dest), ok, info

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for nk, path_str, ok, info in pool.map(dl_img, img_nodes):
            asset_manifest[nk] = {"localPath": path_str, "ok": ok, "status": info}

    (rec_dir / "image_asset_manifest.json").write_text(
        json.dumps(asset_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Write concise markdown inventory
    print("[4/4] Writing markdown inventory...", flush=True)
    by_group: dict[str, list[dict]] = {}
    for s in summaries:
        by_group.setdefault(s["group"], []).append(s)

    lines = [
        f"# LibTV 画布全量资产与节点清单（`{args.project_uuid}`）",
        "",
        f"- 节点总数（不含分组）：**{len(summaries)}**（采集失败：{len(errors)}）",
        f"- 分组总数：**{len(groups)}**",
        f"- 边总数：**{len(graph.get('edges', []))}**",
        f"- 已下载图片数：**{sum(1 for v in asset_manifest.values() if v['ok'])}/{len(img_nodes)}**",
        "",
    ]
    for gname, items in sorted(by_group.items()):
        imgs = [x for x in items if x["type"] == "image"]
        vids = [x for x in items if x["type"] == "video"]
        txts = [x for x in items if x["type"] == "text"]
        lines.append(f"## 分组：{gname}（图 {len(imgs)} / 视频 {len(vids)} / 文 {len(txts)}）")
        lines.append("")
        for x in items:
            if x["type"] == "text":
                lines.append(f"- `{x['nodeKey']}` [文本] `{x['name']}`")
            elif x["type"] == "image":
                p = (x["prompt"] or "").replace("\n", " ")[:120]
                lines.append(f"- `{x['nodeKey']}` [图片] `{x['name']}` | 模型: `{x['model'] or '上传/MJ'}` | 尺寸: `{x['width']}x{x['height']}`" + (f" | Prompt: {p}" if p else ""))
            elif x["type"] == "video":
                p = (x["prompt"] or "").replace("\n", " ")[:140]
                lines.append(
                    f"- `{x['nodeKey']}` [视频] `{x['name']}` | `{x['model']}` | `{x['durationSec']}s` | 图入边:{len(x['imageInputs'])} 视入边:{len(x['videoInputs'])} | {p}"
                )
        lines.append("")

    (rec_dir / "canvas_inventory.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"[DONE] Saved {len(summaries)} nodes, downloaded {sum(1 for v in asset_manifest.values() if v['ok'])}/{len(img_nodes)} images.", flush=True)


if __name__ == "__main__":
    main()
