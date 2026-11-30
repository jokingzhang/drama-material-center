#!/usr/bin/env python3
"""Manage raw styling sources, publish reviewed cards, and export a local dual atlas."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
from contextlib import contextmanager
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[4]
VALID_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def read_env_var(name: str) -> str | None:
    env_file = REPO / ".env.local"
    if not env_file.is_file():
        return None
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key.strip() == name:
            return val.strip().strip('"').strip("'")
    return None


def resolve_ops_dir() -> Path:
    val = read_env_var("MATERIAL_CENTER_OPS_DIR")
    if val:
        p = Path(val)
        return p if p.is_absolute() else (REPO / p).resolve()
    return (REPO / "ops-workspace").resolve()


def resolve_workspace_dir() -> Path:
    val = read_env_var("MATERIAL_CENTER_WORKSPACE")
    if val:
        p = Path(val)
        return p if p.is_absolute() else (REPO / p).resolve()
    return (REPO / "workspace").resolve()


def resolve_lib_root(override: str | None = None) -> Path:
    if override:
        return Path(override).expanduser().resolve()
    return resolve_ops_dir() / "style-library"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def detect_ext(data: bytes, fallback: str = ".jpg") -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return fallback if fallback in VALID_EXTS else ".jpg"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def split_csv(val: str | None) -> list[str]:
    if not val:
        return []
    parts = re.split(r"[,，、;；]+", val)
    seen: list[str] = []
    for p in parts:
        t = p.strip()
        if t and t not in seen:
            seen.append(t)
    return seen


KINDS = ("costumes", "hairs")
COMMON = ("id", "title", "gender", "styles", "hooks", "prompt", "rawSourceId", "likes", "collects")
SPECIFIC = {"costumes": ("season", "scene", "archetype", "category", "colors"),
            "hairs": ("length", "bangs", "texture", "updo", "accessory", "back", "side", "headMasterSha256")}


def confined(base, relative):
    rel = Path(relative)
    if rel.is_absolute() or not rel.parts or ".." in rel.parts:
        raise ValueError(f"越界路径 {relative}")
    path = base / rel
    if path.resolve() != base.resolve() / rel:
        raise ValueError(f"路径包含符号链接 {relative}")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


def write(path, data):
    atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def digest(path):
    return sha256_bytes(path.read_bytes())


def immutable(path, data):
    if path.exists():
        if digest(path) != sha256_bytes(data):
            raise ValueError(f"已有其他内容，请增加版本 {path}")
    else:
        atomic(path, data)
    if digest(path) != sha256_bytes(data):
        raise ValueError(f"复制校验失败 {path}")


@contextmanager
def lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with confined(root, ".catalog.lock").open("a") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX)
        yield


def catalog(root, kind):
    name = "raw-catalog" if kind == "raw" else kind
    return confined(root, f"{kind}/{name}.json")


def items(root, kind):
    return read(catalog(root, kind))["items"]


def initialize(root):
    for kind in ("raw", *KINDS):
        for folder in (("images",) if kind == "raw" else ("full", "thumbs")):
            confined(root, f"{kind}/{folder}").mkdir(parents=True, exist_ok=True)
        path = catalog(root, kind)
        if not path.exists():
            write(path, {"schemaVersion": 2, "items": []})
    confined(root, "atlas").mkdir(exist_ok=True)
    old = confined(root, "catalog.json")
    if not old.exists():
        return
    path = catalog(root, "raw")
    data = read(path)
    known = {x["id"] for x in data["items"]}
    for row in read(old)["items"]:
        if row["id"] in known:
            continue
        rel = row.get("image") or row.get("localImage")
        src = confined(root, rel)
        target = confined(root / "raw", "images/" + src.name)
        content = src.read_bytes()
        if row.get("sha256") and row["sha256"] != sha256_bytes(content):
            raise ValueError(f"旧图哈希不符 {src}")
        immutable(target, content)
        data["items"].append(dict(row, image=str(target.relative_to(root / "raw")),
                                  sha256=digest(target), review="unreviewed", legacyCollects=row.get("collects"),
                                  collects=row.get("collects") or None))
    write(path, data)


def official_url(row):
    link = row.get("sourceUrl", "")
    url = urlparse(link)
    hosts = {"xiaohongshu": ("xiaohongshu.com", "xhslink.com"), "douyin": ("douyin.com",)}
    if row.get("platform") == "user" and not link:
        return ""
    if url.scheme != "https" or not any(url.hostname == h or (url.hostname or "").endswith("." + h)
                                        for h in hosts.get(row.get("platform"), ())):
        raise ValueError(f"原帖链接无效 {row['id']}")
    return link


def add_raw(root, args):
    path = catalog(root, "raw")
    data = read(path)
    content = Path(args.image).read_bytes()
    checksum = sha256_bytes(content)
    for row in data["items"]:
        if row.get("sha256") == checksum or args.source_url and row.get("sourceUrl") == args.source_url:
            print(row["id"])
            return
    number = max((int(x["id"][4:]) for x in data["items"] if re.fullmatch("RAW-[0-9]+", x["id"])), default=0) + 1
    raw_id = f"RAW-{number:04d}"
    rel = "images/" + raw_id + detect_ext(content)
    row = dict(id=raw_id, title=args.title, author=args.author, platform=args.platform, scene=args.scene,
               sourceUrl=args.source_url, likes=args.likes, collects=args.collects, image=rel, sha256=checksum,
               review="unreviewed", capturedOn=now_iso())
    official_url(row)
    dimensions(Path(args.image))
    immutable(confined(root / "raw", rel), content)
    data["items"].append(row)
    write(path, data)
    print(raw_id)


def dimensions(path):
    value = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height", "-of", "csv=p=0:s=x", str(path)], text=True)
    w, h = map(int, value.strip().split("x"))
    if min(w, h) < 1:
        raise ValueError(f"无效图片 {path}")
    return w, h


def canonical_gender(value):
    return {"女": "female", "女生": "female", "男": "male", "男生": "male"}.get(value, value)


def hair_master(data, row):
    gender = canonical_gender(row.get("gender"))
    if gender not in ("female", "male"):
        raise ValueError(f"发卡性别无效 {row.get('id')}")
    return data.get("maleHeadMaster" if gender == "male" else "headMaster")


def role_group(row):
    if "生活配角/长辈" in row["archetype"]:
        return "生活配角"
    if row.get("roleGroup"):
        return row["roleGroup"]
    if row.get("season") == "晚宴":
        return "奇幻礼服"
    if any(word in scene for scene in row["scene"] for word in ("居家", "通勤", "职场", "卧室", "医院")):
        return "居家职场"
    return "主角爆款"


def validate_metadata(a, kind, sources, master):
    for key in (*COMMON, *SPECIFIC[kind]):
        if key not in a or key not in ("likes", "collects") and not a[key]:
            raise ValueError(f"{a.get('id')} 缺少 {key}")
    prefix = "C" if kind == "costumes" else "H"
    if not re.fullmatch(prefix + r"-[0-9]{3,}", a["id"]):
        raise ValueError(f"编号无效 {a['id']}")
    if not all(isinstance(a[k], list) and all(isinstance(v, str) and v for v in a[k])
               for k in (("styles", "hooks", "colors", "scene", "archetype") if kind == "costumes" else ("styles", "hooks"))):
        raise ValueError(f"标签无效 {a['id']}")
    if not all(a["prompt"].get(k) for k in ("zh", "en")):
        raise ValueError(f"缺少双语提示词 {a['id']}")
    src = sources[a["rawSourceId"]]
    official_url(src)
    if a.get("sourceTileImage") and not any(t["image"] == a["sourceTileImage"] for t in src.get("tiles", [])):
        raise ValueError(f"来源单格未登记 {a['id']}")
    if src.get("review") not in ("selected", "supplementary"):
        raise ValueError(f"原料未筛选 {src['id']}")
    for key in ("likes", "collects"):
        if a[key] != src.get(key) or a[key] is not None and (type(a[key]) is not int or a[key] < 0):
            raise ValueError(f"原帖热度不一致 {a['id']} {key}")
    if kind == "hairs" and (not master or a["headMasterSha256"] != master["sha256"]):
        raise ValueError(f"头模未锁定 {a['id']}")


def publish(root, args):
    kind = args.kind
    path = catalog(root, kind)
    data = read(path)
    a = read(Path(args.metadata))
    sources = {s["id"]: s for s in items(root, "raw")}
    validate_metadata(a, kind, sources, hair_master(data, a) if kind == "hairs" else None)
    if kind == "hairs" and canonical_gender(a["gender"]) == "male":
        check_master(root, data, "maleHeadMaster")
    source = Path(args.image)
    w, h = dimensions(source)
    if w * 4 != h * 3:
        raise ValueError(f"须为 3:4，实际 {w}×{h}")
    content = source.read_bytes()
    id_ = a["id"]
    a.update(image=f"full/{id_}{detect_ext(content)}", thumb=f"thumbs/{id_}.webp",
             sha256=sha256_bytes(content), width=w, height=h, visualReview="passed")
    prior = next((row for row in data["items"] if row["id"] == id_), None)
    if prior and prior != a:
        raise ValueError(f"资产编号已存在 {id_}")
    if any(row["id"] != id_ and row["sha256"] == a["sha256"] for row in data["items"]):
        raise ValueError(f"重复资产 {id_}")
    target = confined(root / kind, a["image"])
    immutable(target, content)
    thumb = confined(root / kind, a["thumb"])
    with tempfile.TemporaryDirectory(dir=thumb.parent) as td:
        out = Path(td) / "thumb.webp"
        subprocess.run(["cwebp", "-quiet", "-q", "84", "-resize", "300", "400", str(target), "-o", str(out)], check=True)
        immutable(thumb, out.read_bytes())
    if not prior:
        data["items"].append(a)
        data["items"].sort(key=lambda row: row["id"])
        write(path, data)


def atlas(root, args):
    raw = {a["id"]: a for a in items(root, "raw")}
    data = {}
    out = confined(root, args.out or "atlas/index.html")
    for kind in KINDS:
        data[kind] = []
        for a in items(root, kind):
            src = raw[a["rawSourceId"]]
            row = dict(a, source=dict(platform=src["platform"], title=src["title"], author=src.get("author"),
                                      review=src.get("review"), url=official_url(src)))
            row["gender"] = canonical_gender(a["gender"])
            if kind == "costumes":
                row["roleGroup"] = role_group(a)
            for k in ("image", "thumb"):
                row[k] = os.path.relpath(confined(root / kind, a[k]), out.parent)
            data[kind].append(row)
    template = Path(__file__).with_name("atlas.html").read_text()
    encoded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    atomic(out, template.replace("__ATLAS_DATA__", encoded).encode())
    print(out)


def mask_hair_face(source: Path, dest: Path, gender: str):
    """Generate a soft-feathered face-masked copy of a hair card to prevent face identity drift."""
    sex = canonical_gender(gender)
    if sex == "male":
        cx, cy, rx, ry = 0.50, 0.468, 0.185, 0.145
    else:
        cx, cy, rx, ry = 0.50, 0.478, 0.168, 0.135
    vf = (
        f"split[orig][m];"
        f"[m]format=rgba,geq=r=214:g=214:b=214:"
        f"a='if(lte(pow((X-W*{cx})/(W*{rx}),2)+pow((Y-H*{cy})/(H*{ry}),2),1),255,0)',"
        f"gblur=sigma=14[mask];"
        f"[orig][mask]overlay=0:0:format=auto"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".tmp-facemask-", suffix=".png", delete=False) as f:
        tmp = Path(f.name)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(source), "-vf", vf, str(tmp)],
            check=True,
        )
        data = tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)
    immutable(dest, data)


def import_assets(root, args):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.project_id):
        raise ValueError("项目 ID 无效")
    for value in (args.character_id, args.look_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("角色或造型 ID 无效")
    if not re.fullmatch(r"v[0-9]{2,}", args.version):
        raise ValueError("版本无效")
    project = confined(resolve_workspace_dir(), args.project_id)
    read(confined(project, "project.json"))
    lookup = {a["id"]: (kind, a) for kind in KINDS for a in items(root, kind)}
    copies = []
    for key in dict.fromkeys(split_csv(args.ids)):
        kind, a = lookup[key]
        source = confined(root / kind, a["image"])
        if digest(source) != a["sha256"]:
            raise ValueError(f"源文件校验失败 {key}")
        name = f"{args.project_id}-{args.character_id}-{args.look_id}-{key}-{args.version}{source.suffix}"
        dest = confined(project, f"library/图片/参考/{name}")
        if dest.exists() and digest(dest) != a["sha256"]:
            raise ValueError(f"版本冲突 {dest}")
        mask_dest = None
        if kind == "hairs" and getattr(args, "mask_hair_face", True):
            mask_name = f"{args.project_id}-{args.character_id}-{args.look_id}-{key}-FACEMASK-{args.version}.png"
            mask_dest = confined(project, f"library/图片/参考/{mask_name}")
        copies.append((source, dest, mask_dest, a.get("gender", "female")))
    for source, dest, mask_dest, gender in copies:
        immutable(dest, source.read_bytes())
        print(dest.relative_to(project))
        if mask_dest is not None:
            if not mask_dest.exists():
                mask_hair_face(source, mask_dest, gender)
            print(mask_dest.relative_to(project))


def check_master(root, data, key):
    master = data.get(key)
    if not master:
        raise ValueError(f"缺少已锁定头模 {key}")
    for image, sha in (("image", "sha256"), ("originalImage", "originalSha256")):
        if image in master and digest(confined(root / "hairs", master[image])) != master[sha]:
            raise ValueError(f"头模校验失败 {key}/{image}")
    if key == "maleHeadMaster" and data.get("maleHeadMasterSha256") != master["sha256"]:
        raise ValueError("男发底模锁与登记哈希不一致")


def verify(root):
    raw = items(root, "raw")
    sources = {s["id"]: s for s in raw}
    if len(sources) != len(raw):
        raise ValueError("原料编号重复")
    for s in raw:
        if s.get("originalImage") and s.get("originalSha256") and digest(confined(root / "raw", s["originalImage"])) != s["originalSha256"]:
            raise ValueError(f"原始整图校验失败 {s['id']}")
        for img in [s, *s.get("tiles", [])]:
            if digest(confined(root / "raw", img["image"])) != img["sha256"]:
                raise ValueError(f"原图校验失败 {s['id']}")
    for kind in KINDS:
        data = read(catalog(root, kind))
        if kind == "hairs":
            for key in ("headMaster", "maleHeadMaster"):
                if key in data:
                    check_master(root, data, key)
        seen = set()
        for a in data["items"]:
            validate_metadata(a, kind, sources, hair_master(data, a) if kind == "hairs" else None)
            full = confined(root / kind, a["image"])
            thumb = confined(root / kind, a["thumb"])
            w, h = dimensions(full)
            if (a["id"] in seen or a["sha256"] in seen or digest(full) != a["sha256"] or
                    w * 4 != h * 3 or dimensions(thumb) != (300, 400) or thumb.read_bytes()[8:12] != b"WEBP"):
                raise ValueError(f"资产校验失败 {a['id']}")
            seen.update((a["id"], a["sha256"]))
    print("原料、拆格、标准图与缩略图校验通过")


def main():
    parser = argparse.ArgumentParser(description="本地衣装与发型双图鉴")
    parser.add_argument("--lib-root")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("init", "stats", "verify"):
        sub.add_parser(name)
    review = sub.add_parser("review-raw")
    review.add_argument("--id", required=True)
    review.add_argument("--status", choices=("selected", "supplementary", "preview-only", "archived"), required=True)
    add = sub.add_parser("add")
    for key in ("image", "title", "platform"):
        add.add_argument("--" + key, required=True)
    for key in ("author", "source-url", "scene"):
        add.add_argument("--" + key, default="")
    for key in ("likes", "collects"):
        add.add_argument("--" + key, type=int)
    pub = sub.add_parser("publish")
    pub.add_argument("--kind", choices=KINDS, required=True)
    for key in ("metadata", "image"):
        pub.add_argument("--" + key, required=True)
    pub.add_argument("--visually-reviewed", action="store_true", required=True)
    for name in ("build-picker", "build-atlas"):
        sub.add_parser(name).add_argument("--out", help="私库内相对路径")
    q = sub.add_parser("search")
    q.add_argument("--kind", choices=("raw", *KINDS), default="costumes")
    for key in ("query", "season", "style", "hook", "platform", "gender", "ids"):
        q.add_argument("--" + key, default="")
    q.add_argument("--min-likes", type=int, default=0)
    q.add_argument("--limit", type=int, default=100)
    imp = sub.add_parser("import-to-project")
    for key in ("ids", "project-id", "character-id", "look-id"):
        imp.add_argument("--" + key, required=True)
    imp.add_argument("--version", default="v01")
    imp.add_argument("--mask-hair-face", action=argparse.BooleanOptionalAction, default=True,
                     help="导入发卡时自动附带生成五官柔边遮罩版防串脸（默认开启）")
    args = parser.parse_args()
    root = resolve_lib_root(args.lib_root)
    with lock(root):
        if args.cmd == "init":
            initialize(root)
        elif args.cmd == "verify":
            verify(root)
        elif args.cmd == "stats":
            for k in ("raw", *KINDS):
                rows = items(root, k)
                if k == "raw":
                    print(k, len(rows), dict(Counter(a.get("platform") for a in rows)),
                          dict(Counter(a.get("review") for a in rows)))
                else:
                    print(k, len(rows), dict(Counter(canonical_gender(a["gender"]) for a in rows)),
                          dict(Counter(a.get("season", a.get("updo")) for a in rows)))
        elif args.cmd == "review-raw":
            path = catalog(root, "raw")
            data = read(path)
            row = {r["id"]: r for r in data["items"]}[args.id]
            if digest(confined(root / "raw", row["image"])) != row["sha256"]:
                raise ValueError("原图与登记哈希不一致")
            row["review"] = args.status
            write(path, data)
        elif args.cmd == "add":
            add_raw(root, args)
        elif args.cmd == "publish":
            publish(root, args)
        elif args.cmd in ("build-atlas", "build-picker"):
            atlas(root, args)
        elif args.cmd == "import-to-project":
            import_assets(root, args)
        else:
            found = []
            for a in items(root, args.kind):
                terms = json.dumps(a, ensure_ascii=False).casefold()
                if (all(v.casefold() in terms for v in (args.query, args.style, args.hook, args.platform, args.season) if v and v != "all")
                        and (args.gender in ("", "all", "全部") or canonical_gender(a.get("gender")) == canonical_gender(args.gender))
                        and (not args.ids or a["id"] in split_csv(args.ids)) and (a.get("likes") or 0) >= args.min_likes):
                    found.append(a)
            print(json.dumps(found[:args.limit], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
