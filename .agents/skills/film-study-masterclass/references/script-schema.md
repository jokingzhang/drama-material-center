# 双源拉片脚本 JSON Schema 参考（`render_study_video.py` v2）

## 顶层字段

```json
{
  "title": "《作品名》双源拉片 · 第X幕：标题",
  "episodeCode": "EP02-S01",
  "sourceRangeLabel": "00:00.0 — 00:35.0",
  "speaker": "ICL_zh_male_momodianying",
  "fps": 30,
  "width": 1920,
  "height": 1080,
  "letterboxCrop": "auto",
  "brandBadge": {
    "text": "兜导AIGC",
    "logoPath": "ops-workspace/brand/capybara-director.png"
  },
  "bgmPath": "ops-workspace/content/ep01-script-models/audio/7546546694282676275_Neon Reflections.m4a",
  "assets": {
    "final_mp4": "workspace/film-study/library/视频/参考/EP02/EP02-REF-FULL-v01.mp4",
    "clip_A": "workspace/film-study/library/视频/参考/EP02/canvas_clips/v-xxxx.mp4",
    "img_scene": "workspace/film-study/library/图片/参考/EP02/..."
  },
  "segments": [ ... ]
}
```

- `letterboxCrop`（可选，默认 `"auto"`）：当版式或 cue 设置 `cropLetterbox: true` 时生效：
  - `"auto"`：首次读取该视频时自动用 `ffmpeg cropdetect` 探测并缓存黑边裁剪框（兼容 `1024×576`、`1920×1080`、`2560×1440` 等任意分辨率，无黑边则自动不裁）；
  - `"w:h:x:y"`：强制指定精确裁剪框；
  - `"none"`：显式禁用黑边裁剪。
- `brandBadge`：省略时自动回退为 `{"text": "兜导AIGC", "logoPath": "ops-workspace/brand/capybara-director.png"}`；禁止将 `text` 设为空字符串（`--validate-only` 会阻断）。
- 所有路径均为相对于仓库根目录的路径；`--validate-only` 会校验 `assets` 中全部文件存在且 `segments` 中所有引用键均已在 `assets` 声明。

---

## 7 种内置版式（`segments[].layout`）

### 1. `title_overview`（片头总览 + 公开信息声明，每集首幕 S01 必含）
- 必填：`id`, `chapterLabel`, `headline`, `subheadline`, `cues`
- 可选：`badge`, `bgAssetKey`, `metrics`（最多 4 张卡，含 `value` / `label` / `accent`）, `footnote`, `showDisclaimer`（默认 `true`）, `disclaimer`（自定义公开信息声明文本，省略时自动使用标准公开信息声明）。

### 2. `cinema_watch`（影院全屏原片播放 / 实时透视标注二刷）
- 必填：`id`, `chapterLabel`, `videoKey`, `cues`
- 可选：`questionBanner`, `liveAnnotations`（数组：`{"from": 0.0, "to": 11.2, "badge": "...", "color": "cyan|amber|emerald|rose|blue"}`）
- Cue 规则：
  - 导语 cue：`narration` 非空，`videoSpeed: 0.0`, `sourceAudioGain: 0.0`（定格首帧播导语）；
  - 纯看原片 cue：`narration: ""`, `pureWatchDuration: <秒>`, `videoStart: <秒>`, `videoSpeed: 1.0`, `sourceAudioGain: 1.0`, `hideSubtitles: true`（`--validate-only` 强校验 `pureWatchDuration` 必带 `hideSubtitles: true` 且空口播；渲染器自动静音 BGM 并完整保留原片 16:9 与底栏字幕）。

### 3. `split_prompt`（黄金分屏：左上实播 + 左下节点参数与参考图 + 右侧分色高亮 Prompt）
- 必填：`id`, `chapterLabel`, `videoKey`, `modelPill`, `promptTitle`, `promptBlocks`, `cues`
- 可选：`cropLetterbox`（`final_mp4` 含上下黑边时设 `true`；原生 21:9 画布视频设 `false`）, `refThumbs`（`[{"assetKey": "...", "tag": "..."}]`，建议 4~6 张）
- `promptBlocks`：`[{"id": "b1", "tag": "...", "color": "blue|amber|emerald|rose|cyan", "text": "..."}]`
- Cue 可选：`videoKey`（单 cue 覆写视频源）, `cropLetterbox`, `highlightBlock`（对应 `promptBlocks[].id`）, `videoStart`, `videoEnd`, `sourceAudioGain`（建议 `0.06~0.10`）, `shotBadge`。

### 4. `asset_board`（2×2 图片资产全解剖板）
- 必填：`id`, `chapterLabel`, `videoKey`, `cards`（最多 4 组，每组含 `id`, `assetKey`, 可选 `secondAssetKey`, `title`, `role`, `detail`）, `cues`
- Cue 必填：`focusCard`（对应 `cards[].id`）, `videoStart`, `videoEnd`, `sourceAudioGain`。

### 5. `ab_compare`（21:9 上下双轨法医对照 + 右侧拆解）
- 必填：`id`, `chapterLabel`, `topVideoKey`, `bottomVideoKey`, `topLabel`, `bottomLabel`, `sideTitle`, `sideBullets`（`[{"head": "...", "body": "..."}]`）, `cues`
- 可选：`topStatus`（红标如 `CUT OUT` / `LOGIC BUG` / `ALTERNATE`）, `bottomStatus`（绿标如 `ADOPTED` / `RETAKE FIX` / `FINAL`）, `topCropLetterbox`, `bottomCropLetterbox`, `extraThumb`（`{"assetKey": "...", "caption": "..."}`）
- Cue 必填：`topStart`, `bottomStart`, `durationHint`, `sourceAudioGain`（对照讲解通常为 `0.0`）。

### 6. `audio_lab`（双轨真实音频波形 + 直出干声/成片混音实听）
- 必填：`id`, `chapterLabel`, `rawVideoKey`, `finalVideoKey`, `rawWaveformRange`（`[startSec, durSec]`）, `finalWaveformRange`（`[startSec, durSec]`）, `rawTrackTitle`, `finalTrackTitle`, `notes`（建议 3 条：`{"id": "...", "tag": "...", "body": "..."}`）, `cues`
- 可选：`rawOnAirLabel`, `finalOnAirLabel`, `notesTitle`
- Cue 字段：`activeTrack`（`"raw"` / `"dub"` / `"final_shift"`）, `highlightNote`, `videoKey`, `cropLetterbox`, `videoStart`, `videoEnd`（讲解时）或 `pureWatchDuration` + `hideSubtitles: true` + `sourceAudioGain: 1.0`（纯实听时，系统自动静音 BGM 并驱动实时白色播放头）。

### 7. `takeaway_card`（本幕导演铁律速查卡）
- 必填：`id`, `chapterLabel`, `headline`, `subheadline`, `rules`（3~5 条：`{"num": "01", "title": "...", "desc": "..."}`）, `cues`。
