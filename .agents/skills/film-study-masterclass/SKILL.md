---
name: film-study-masterclass
description: AI 短剧「双源拉片大师课」全流程生产 SOP 与通用工具链（成片 MP4 × 原作者公开 LibTV 画布）。用于新建或续跑 `workspace/film-study`（页面名「拉片」）中的全片从头到尾超详细拉片讲解视频，涵盖全画布采集、跨分组 2fps 像素级对齐与同哈希重名防呆、音画分离取证、数据驱动 16:9 双态视频渲染、公开信息声明、右上角「兜导AIGC」品牌标识位、一键分幕质检、无损整集合龙与 Codex↔主验收交接协议。不用于原创短剧正片创作或 90 秒短视频营销教程。
---

# AI 短剧「双源拉片大师课」生产 SOP（v4 · 动态电影开场 & HTML 精排定型版）

本 Skill 用于生产**纯干货、高信息密度、从头到尾覆盖原片每一帧、总时长严控 1 小时以内（适配抖音上传上限）**的 `16:9 (1920×1080 @ 30fps)` 双源拉片大师课视频。通过将**终剪成片 MP4**与**原作者公开分享的 LibTV 工程画布**做像素级与音轨级法医对齐，把设计思路、图片资产、真实模型与参数、分镜提示词骨架、多版本拼接/废片重拍以及直出干声 vs 后期配乐彻底剖开。

---

## 一、不可妥协原则（北极星与红线）

1. **纯为学习吸收，零流量妥协**：
   - 不做 90 秒短视频阉割，不加廉价综艺音效或标题党；
   - 按成片时间线**从 `00:00.000` 到片尾最后一帧全部讲透**，相邻两幕时间码严丝合缝，不得跳段、不得偷减深度。
2. **双源实证与学术诚实红线（EP01 实战总结）**：
   - **以成片时间线为主轴，不盲信画布分组名**：画布分组经常与终剪穿插（如群像平行剪辑跨多幕插入、下一幕开头来自上一分组），遇到未命中段必须跨分组（`--groups` / `--all-groups`）复查；
   - **同 SHA-256 多节点共享防误判**：若画布里两条提示词不同的节点指向同一份 MP4 文件，必须如实保留双重归属，禁止擅自只认其中一条 Prompt；
   - **画面与声音分开取证**：画面来自 A 节点不代表对白一定来自 A 节点（常见跨版本“借对白”剪法），必须分别核对画面帧和音轨相关性；
   - **证据边界如实声明**：画布缺失原始提示词、某短区间无法唯一确认来源节点、或片尾字卡无法确认制作来源时，**明确标出“未能唯一确认”**，严禁脑补。
3. **公开信息声明 + 全程右上角品牌标识位（强制）**：
   - **开篇声明**：每集首幕（`S01`）的 `title_overview` 必须展示「公开信息声明」卡片，且首段口播明确声明本拉片基于原作者公开分享的成片与公开画布制作，仅作 AI 影视技法学习交流，原片及素材版权归原作者所有；`S02+` 不必重复朗读长声明，但全程保持统一风格；
   - **右上角标识位**：渲染引擎在全部 7 种版式的右上角固定渲染 **`「兜导AIGC」+ 圆形小 LOGO`**（默认读取 `ops-workspace/brand/capybara-director.png`），严禁取消或遮挡。
4. **项目边界与版本纪律**：
   - 所有成果归属本地项目 `workspace/film-study/`（页面名 **`拉片`**），严守根 `AGENTS.md` 3.1 规范与 `16:9 (1920×1080)` 画幅锁；
   - 新版本一律使用 `vNN` 递增，**永不覆盖或删除旧版**；
   - 每次交付前必须运行 `npm run audit:git-boundary`，严禁项目素材进入 Git。

---

## 二、标准六阶作业流水线（官方工具链）

脚本统一位于本 Skill 的 `scripts/` 目录；Python 统一使用已配齐依赖的 `ops-workspace/.jy-venv/bin/python3`。

### Stage 1｜素材入库与全画布采集（每集执行一次）

1. 将本地原片 MP4 **复制并校验 SHA-256** 至 `workspace/film-study/library/视频/参考/<EP>/<EP>-REF-<SLUG>-FULL-v01.mp4`（不动原文件）；
2. 用官方 `libtv` CLI 采集全量画布节点、连线、分组与全部原始参考图：
   ```bash
   python3 .agents/skills/film-study-masterclass/scripts/ingest_libtv_canvas.py \
     --project-uuid <LIBTV_PROJECT_UUID> \
     --out-record-dir workspace/film-study/创作记录/<ep-lower>-canvas \
     --out-image-dir workspace/film-study/library/图片/参考/<EP>
   ```
3. 生成全集分幕总图 `workspace/film-study/library/剧情/分集/<EP>/剧本/<EP>-全片画布总图与拉片目录-v01.md`，规划 `S01..SNN` 从 `00:00` 到片尾的连续覆盖区间。

### Stage 2｜跨分组法医对齐与声画初筛（每一幕 `Sxx` 必跑）

```bash
ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/align_segment.py \
  --nodes-json workspace/film-study/创作记录/<ep-lower>-canvas/canvas_nodes_full.json \
  --groups "<主分组>" "<候选跨分组>" \
  --final-mp4 workspace/film-study/library/视频/参考/<EP>/<EP>-REF-<SLUG>-FULL-v01.mp4 \
  --start <成片起始秒> --duration <成片持续秒> --fps 2 \
  --crop-filter auto --audio-check \
  --clips-dir workspace/film-study/library/视频/参考/<EP>/canvas_clips \
  --out-json workspace/film-study/创作记录/<ep-lower>-canvas/align_seg<XX>.json
```

- `--crop-filter auto` 会自动通过 `cropdetect` 探测黑边（兼容任意分辨率 16:9 / 21:9 嵌黑边 / 全画面片源，不再写死尺寸）；
- 如出现大段 `UNMATCHED`，直接改用 `--all-groups` 全画布复查；
- 务必查看输出里的 `duplicateFileGroups`（同 SHA-256 共享文件节点）与 `audioCheck`（直出干声 vs 终混相关性），再结合人工抽帧与完整 Prompt 阅读，写清本幕的 5 项真相（画面来源、资产分工、提示词骨架、废片/重拍对照、声画剥离）。

### Stage 3｜超详细数据驱动编稿与静态门禁

1. **编写拉片分镜脚本与四条 v4 硬标准**：
   - 脚本落盘 `workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-<Sxx>-拉片分镜脚本-vNN.json`（字段见 [references/script-schema.md](./references/script-schema.md)），整集总长严格控制在 **30–55 分钟（`< 1 小时`）**，全口语真人导演视角，严禁 GPT 论文腔；
   - **零漏卡 / 零漏块硬约束（`--validate-only` 自动拦截）**：每一个 `asset_board` 中的全部卡片（`01–04`）和每一个 `split_prompt` 中的全部 `promptBlocks` 必须逐一配独立 cue 高亮并口播讲透，严禁画出来却跳讲；
   - **真实模型与参数必填**：每个拆解的视频节点必须在 `modelPill` 与口播中交代从 `canvas_nodes_full.json` 核实的真实参数（模型名、模式如 `mixed2video`、画幅与分辨率如 `16:9 720p` / `480p 4s 试跑`、时长、原生声开关与多模态输入数量）；
   - **取消拆后二刷回放**：每幕不再安排“拆完后再完整回放一遍原片”的注水段，把篇幅全部留给高密度分镜提示词精读（占比 ≥ 40%）、AB 废片对照与音画实验室；
2. **每幕标准入脑闭环（`S01` 首位用 v4 动态电影混剪开场）**：
   - `S01` 首位 `title_overview` 默认启用 **`kineticIntro: true` + 6–8 镜 `reelClips` 高光混剪**（Ken Burns 缓推 + 叠化闪白 + 实跳 `REC` 帧码 + 20 柱实时音频频谱 + 随口播依次点亮的磨砂玻璃参数卡 + 公开信息角注），彻底淘汰静态黑底 PPT 开场；
   - 每幕流程：`盲看设问 (cinema_watch)` → `图片/角色/场景资产全解剖 (asset_board，4张全讲)` → `真实长提示词逐块高亮精读 (split_prompt，含模型参数)` → `多版拼接/废片与重拍对比 (ab_compare)` → `直出干声 vs 成片终混实听 (audio_lab)` → `可抄导演铁律卡 (takeaway_card)`；
3. **运行静态校验门禁（不通过禁止生成语音）**：
   ```bash
   ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/render_study_video.py \
     --script workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-<Sxx>-拉片分镜脚本-v01.json \
     --validate-only
   ```
4. **口播与 TTS 防误读规范**：
   - **硬禁令（门禁自动拦截）**：`narration` 中绝不放随机节点哈希（`v-xxx`/`i-xxx`/`t-xxx`）与非 BMP 4 字节 Emoji，所有悬空 `assetKey`/`videoKey` 必须清零，`pureWatchDuration` 段必须设置 `hideSubtitles: true`；
   - **自然朗读习惯**：避免生硬书面简称造成 TTS 同音歧义（例如优先写「背景底乐」「集装箱区」「原速播放」，而非易听混的单字简称「底乐」「箱区」）。

### Stage 4｜导师 TTS 合成与 16:9 流式渲染

1. 合成沉稳影视解说男声（统一 `ICL_zh_male_momodianying`，SHA-256 增量缓存 + 去首尾静音 + `-16 LUFS` 归一化）：
   ```bash
   ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/generate_mentor_tts.py \
     --script workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-<Sxx>-拉片分镜脚本-v01.json \
     --out-dir workspace/film-study/library/音频/剧情/<EP>/<EP>-<Sxx>/tts \
     --manifest workspace/film-study/library/音频/剧情/<EP>/<EP>-<Sxx>/tts_manifest.json
   ```
2. 流式渲染 `1920×1080 @ 30fps` 成品 MP4。默认 `--renderer html` 使用 **v5 兜导拉片工坊 · 电影剪辑台**。Playwright 无头 Chromium 负责渲染透明底板，使用前遵循仓库的浏览器授权要求。渲染器按需解码、逐 cue 混音，保留 `alimiter=0.84` 和 40px 无框电影字幕。
   ```bash
   ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/render_study_video.py \
     --script workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-<Sxx>-拉片分镜脚本-v01.json \
     --manifest workspace/film-study/library/音频/剧情/<EP>/<EP>-<Sxx>/tts_manifest.json \
     --out-mp4 workspace/film-study/library/视频/剧情/<EP>/<EP>-<Sxx>/<EP>-<Sxx>-拉片-<段名>-v01.mp4 \
     --renderer html
   ```
   如需 3D 工坊片头，在上述命令末尾追加 `--intro-3d`。仅用于首段是动态 `title_overview` 且首条 cue 长于 8.4 秒的场景。macOS 通过本机 Metal 和 `clang++` 离线渲染粒子、胶片与光圈，胶片从本期混剪素材取帧。特效占用原片头的前 8.4 秒，保留原音轨、字幕和整段时长。默认关闭。

### Stage 5｜一键单幕质检（`qa_segment.py`）

每完成一幕必须运行一站式质检脚本，自动完成流规范检查、削波检测（`<= -1.0 dBFS`）、`video-format-gate.py media`、覆盖全部版式的抽帧拼图以及每组 `audio_lab` 的 15 秒实听 MP3：

```bash
ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/qa_segment.py \
  --mp4 workspace/film-study/library/视频/剧情/<EP>/<EP>-<Sxx>/<EP>-<Sxx>-拉片-<段名>-v01.mp4 \
  --script workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-<Sxx>-拉片分镜脚本-v01.json \
  --manifest workspace/film-study/library/音频/剧情/<EP>/<EP>-<Sxx>/tts_manifest.json \
  --scene-tag <Sxx> \
  --out-dir workspace/film-study/生产记录/<ep-lower>-qa
```

### Stage 6｜整集无损合龙与最终审计

全部 `S01..SNN` 单幕自检通过后，顺序无损拼接并生成精确到毫秒（`HH:MM:SS.mmm`）的章节目录（自动校验拼接前后总帧数严格相等）：

```bash
ops-workspace/.jy-venv/bin/python3 .agents/skills/film-study-masterclass/scripts/concat_episode.py \
  --inputs workspace/film-study/library/视频/剧情/<EP>/<EP>-S01/*.mp4 ... \
  --scripts workspace/film-study/library/剧情/分集/<EP>/分镜/<EP>-S01-*.json ... \
  --manifests workspace/film-study/library/音频/剧情/<EP>/<EP>-S01/tts_manifest*.json ... \
  --out-mp4 workspace/film-study/library/视频/成片/<EP>/<EP>-FINAL-完整双源拉片-v01.mp4 \
  --chapters-md workspace/film-study/library/剧情/分集/<EP>/剧本/<EP>-全片时间码章节目录-v01.md

python3 scripts/video-format-gate.py media \
  --project-dir workspace/film-study \
  --file library/视频/成片/<EP>/<EP>-FINAL-完整双源拉片-v01.mp4 --final

npm run audit:git-boundary
```

---

## 三、批量执行方（Codex）与主验收方协作协议

| 角色 | 职责范围 | 必交/必查项 |
| :--- | :--- | :--- |
| **执行方（如 Codex）** | 批量跑通 `S02..SNN` 对齐、编稿、TTS、渲染、单幕 `qa_segment.py`、无损合龙、素材中心索引登记（新产出保持 **待人工验收**，绝不自行标 `ACCEPTED`） | 每幕独立 MP4、对齐实证 JSON、`<Sxx>_qa.json`、`<Sxx>_qa_sheet.jpg`、`<Sxx>_audio_lab_*_15s.mp3`、无损拼接总片、章节目录、`audit:git-boundary` 结果；若当前环境无法主观听音，**必须明确写清“主观听感留待主验”** |
| **主验收方（Reviewer Agent）** | 不轻信自报，独立复核 **5 道终验门禁** 后向用户出具结论 | ① 重跑 `test:skills` / `audit:git-boundary` / `video-format-gate --final` / 审计 Skill 代码改动；② 肉眼逐张审看全部 `<Sxx>_qa_sheet.jpg`；③ **补齐主观听感实听**（逐幕实听 `audio_lab` MP3 + 抽听总片随机口播与 `S01→S02` 切幕接缝）；④ 跑全脚本 `--validate-only` 并核查字数密度、时间线连续性与证据诚实度；⑤ 给出明确 PASS / 局部返修清单 |
