# 剧本围读与 2D 故事板

在仓库根目录运行。Python 3.10+、FFmpeg、ffprobe。离线围读只用标准库。生成视频另需 Pillow、中文字体及带 libx264 的 FFmpeg。沿用剪映环境可直接用 `ops-workspace/.jy-venv/bin/python`。部署到新机时为这一环境安装 `websockets>=14` 和 `Pillow>=10`，保留仓库内的剪映适配器或设 `JY_SKILL_ROOT` 指向本机 jianying-editor 目录。

## 三个入口

下列变量由调用者指向剧本、音色配置、本次新输出目录和共享缓存。同一项目的结果和缓存均放在该项目的生产记录里。

```sh
PY=ops-workspace/.jy-venv/bin/python
CLI=scripts/table_read/cli.py
"$PY" -B "$CLI" plan "$SCRIPT" --config "$CAST"
"$PY" -B "$CLI" read "$SCRIPT" --config "$CAST" --out "$OUT" --cache "$CACHE" --engine sami
"$PY" -B "$CLI" board "$OUT" --images "$IMAGES"
```

- `plan` 检查原文行号、说话人、音色、提示与逐句哈希，不联网。也可加 `--output 新文件.json`。
- `read` 默认离线。用 `--wav-dir 录音目录` 提供 `<哈希>.wav` 或 `D001.wav` 等文件，后者按台词顺序匹配，改稿后须核对。已有 SAMI 缓存优先。显式传 `--engine sami` 会经剪映将缺失句发送给 SAMI，禁用其他语音服务回退。语音按 SHA-256(`音色ID|逐字台词`) 复用。换稿复用同一缓存，可带 `--images` 一并出片。
- `board` 按原文行号换图，输出 `storyboard.mp4` 和同名 JSON。重做用 `--name 新片名.mp4`。可用 `--font` 指向中文字体。动作长文只在视频里节选。

## 输入约定

场头和下方首个小标题都有时间段时，按小标题计算预算。场头中紧跟在星期、早晚时段或日期后的时刻按剧情时间处理。片长预算推荐单列三级标题。

场头用 `## 5-1 车站` 或 `### 场次 5-1｜车站`，时间窗用 `### 00:00–00:24 候车`。缺预算留空。动作行以 △ 起头。对白用 `**旅客**（低声）` 后换行写台词，也支持 `**旅客**：台词`。屏显不读。动作中的冒号引语先按句首角色推断，检查 `plan` 后对歧义处用行号指定说话人，或设为 false 保留在动作里。

```json
{"voices":{"旅客":"BV021_streaming","广播":"BV001_fast_streaming"},"inline":{"18":"广播","26":false},"actionSeconds":{"35":1.2}}
```

图片表的键须是动作或台词正文行号，第一张对齐起点。图片相对图片表定位。可选 `zoom` 从 1 到 5，`pan` 的两个值从 0 到 1，依次为由左到右、由上到下的取景位置。

```json
{"4":"场景.png","19":{"image":"候车.png","zoom":1.3,"pan":[0.6,0.4],"note":"入口方向"}}
```

## 复跑与核查

同一配方可一行复跑。配方内路径相对 JSON，自建 `replay-v02` 起的新目录，默认只读本地缓存。新稿请重做行号映射，避免沿用旧稿的内嵌台词配置。

```sh
"$PY" -B "$CLI" run "$PRESET"
"$PY" -B -m unittest discover -s scripts/table_read -v
```

```json
{"script":"剧本.md","config":"音色.json","images":"图片.json","cache":"cache","gap":0.25}
```

读取 `report.md` 查逐场超时，`report.json` 保留采样数和逐行时序，`readthrough.wav` 与 `readthrough.srt` 可直接交接。长句内部分段按字数分摊，非逐字对齐。净对白按原速 PCM 实测，动作留白可调，不自动加速或填满预算。剪映试听音色只用于估时。工具无需旧预演蓝图或 Codex 会话。
