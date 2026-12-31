# Muse 落盘双检、本地 2K 超分与剪映交付交接指南

本指南打通 Muse 原片下载后的全套本地收尾闭环：**落盘 → 抽帧听音双检 → `smpte170m → bt709` 预处理 → `video-super-resolution` 本地 2K 超分 → `jianying-editor` 自动剪辑与抖音交付**。

---

## 一、原片落盘与本地抽帧听音双检

### 1.1 规范落盘（不直接覆盖 `library/`）

1. 将用户下载的 Muse 原片复制到当前项目生产记录目录（保留源文件不移动删除）：
   `workspace/<project-id>/生产记录/<主题>/<YYYYMMDD-任务-vNN>/raw/<PROJECT-SUBJECT-SHOT-v01>.mp4`
2. 同步落盘：
   - `prompts-v01.md`（实际发送给 Muse 的逐字提示词）；
   - `inputs/`（实际上传的 ASCII 底图原件）；
   - `manifest-v01.json`（含五字段、像素、帧率、色彩空间、音频参数、SHA-256）。

### 1.2 本地双检命令（纯只读 `ffprobe` + `ffmpeg`）

```sh
RAW="<项目内原片路径.mp4>"
QA_DIR="<任务目录>/qa/<shot-name>"
mkdir -p "$QA_DIR/frames"

# 1) 技术参数（重点看 width/height/fps/duration/color_space/audio）
ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,color_space,color_primaries,color_transfer,color_range,sample_rate,channels -of json "$RAW"

# 2) 均匀抽取 12 帧 + 3x4 接触表（用于肉眼全片巡检）
DUR=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$RAW")
python3 - "$RAW" "$QA_DIR" "$DUR" <<'PY'
import subprocess, sys, os
raw, qa, dur = sys.argv[1], sys.argv[2], float(sys.argv[3])
n = 12
for i in range(n):
    t = min(max(0.0, dur * i / (n - 1)), max(0.0, dur - 0.05))
    out = os.path.join(qa, "frames", f"f_{i:02d}_{t:05.2f}s.jpg")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", raw, "-frames:v", "1", "-q:v", "2", out], check=True)
subprocess.run([
    "ffmpeg", "-y", "-v", "error",
    "-pattern_type", "glob", "-i", os.path.join(qa, "frames", "f_*.jpg"),
    "-filter_complex", "tile=4x3:margin=6:padding=6",
    "-q:v", "2", os.path.join(qa, "contact_sheet_12f.jpg")
], check=True)
PY

# 3) 提取原声用于试听（核对是否偷加 BGM、有无怪异杂音、台词是否清晰）
ffmpeg -y -v error -i "$RAW" -vn -acodec libmp3lame -q:a 2 "$QA_DIR/audio.mp3"
```

### 1.3 四维肉眼 + 听音必查表

必须用 `read_file` 查看 `contact_sheet_12f.jpg` + 至少 **2 张近景原尺寸单帧**，并实听 `audio.mp3`：

1. **真实感与妆容肤质**：皮肤是否掉回瓷娃娃塑料感？妆容（眉/眼线/睫毛/卧蚕/腮红/唇纹）和光线阴影在运动中是否稳住？
2. **身份与特征点**：人脸有无漂移？固定特征点（如左眼下唯一泪痣）有无消失或变双痣？衣服有无被上一轮聊天污染？
3. **穿帮扫雷**：手指数量与关节、近景玻璃/指示牌有无 AI 乱码汉字、尾帧是否突然变形或画面突变。
4. **音频核查**：要求无 BGM 时是否真的干净无乐声？环境音是否贴合场景？若有短台词，明确标注需用户人工终验口型与音色。

---

## 二、对接 `video-super-resolution`（必做色彩预转换）

> 调用前先按需阅读 `.agents/skills/video-super-resolution/SKILL.md`。

### 2.1 必踩的 `smpte170m` 色彩坑与标准解法

- **原因**：Meta Muse 导出 MP4 的视频流实测为 `color_space=smpte170m`、`color_primaries=bt709`、`color_transfer=bt709`、`color_range=tv`。本仓库 `upscale.py` 严格要求输入全量 BT.709，直接喂入会被拒绝。
- **正确做法**：做**真正的颜色矩阵转换**（将 YUV 像素矩阵从 `smpte170m` 正确转换为 `bt709`，绝不靠只改 bitstream tag 伪造合规），音轨直接 `-c:a copy` 无损透传：

```sh
ffmpeg -y -i "<raw-muse-720p.mp4>" \
  -vf "colorspace=ispace=smpte170m:iprimaries=bt709:itrc=bt709:irange=tv:all=bt709:range=tv:format=yuv420p" \
  -c:v libx264 -crf 10 -preset medium -pix_fmt yuv420p \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv \
  -c:a copy -movflags +faststart \
  "<videos-bt709/shot-bt709-v01.mp4>"
```

### 2.2 执行本地 2× 超分

1. 先用 `--dry-run` 预检项目画幅锁、色彩与磁盘空间：
   ```sh
   python3 .agents/skills/video-super-resolution/scripts/upscale.py \
     --project <project-id> --scope <SCOPE-ID> \
     --input '<项目内相对路径/shot-bt709-v01.mp4>' \
     --target 2k --quality master --dry-run
   ```
2. 预检无误且已获用户超分授权后，去掉 `--dry-run` 执行，生成 `2560×1440`（16:9）或 `1440×2560`（9:16）高码率 2K 中间片，并查看 `manifest-v01.json` 确认 `status: "VERIFIED"` 及 `log` 中的分块重叠区误差（`MAE` 应接近 `0.00000`）。
3. **关键预期管理与“原片更自然”现象（2026-12-29 实测）**：
   - 如果发现 720p 原片已经像 AI，**不要浪费时间靠超分补救**——先回 [realism-and-makeup.md](realism-and-makeup.md) 修底图妆容和光线重出片。
   - **为何有时肉眼觉得 720p 原片比 2K 超分更“顺眼”**：Apple VideoToolbox 2× 超分在拉锐草帽/睫毛/五官边缘的同时，会轻度洗掉 720p 自带的柔和颗粒感，并把原片里藏在低分辨率下的轻微小瑕疵放大（大屏近看略带一丝数码锐化感）。因此验收时应同时看 **RAW 720p vs 2K SR** 1:1 对照；上抖音等平台时仍建议交 2K/1080p 抗服务端二压，但如用户更偏好原片胶片柔感，可按需提供低锐化/保留细颗粒版本，绝不武断宣称“超分一定全面好于原片”。

---

## 三、对接 `jianying-editor` 与短视频宣发交付

> 调用前先按需阅读 `.agents/skills/jianying-editor/SKILL.md`。

### 3.1 `pyJianYingDraft` 剪辑避坑清单（已踩坑实证）

1. **严禁对裁剪片段使用 `KFTypeAlpha` 透明度关键帧**
   - `pyJianYingDraft` 中 `KFTypeAlpha` 的 `time_offset` 是相对**源素材 0 秒起点**计算的，而不是相对裁剪后入点 `src_start`！当某镜头从源片第 3 秒开始裁剪时，设在片段末端的 `0.0` 透明度关键帧可能提前落在裁剪段开头，导致**整段镜头黑屏**。
   - **安全替代**：片尾渐黑一律改用剪映原生免费出场动画 **`OutroType.渐隐`**（如 `duration="0.6s"`），绝不手写 `KFTypeAlpha`；字幕淡入淡出若需要也用原生动画，并务必用 `draft_inspector.py` + 剪映实际预览确认无黑屏。
2. **仅使用剪映免费原生资源**
   - 转场优先原生免费 `叠化` / 干净硬切，片尾用免费 `OutroType.渐隐`，不强绑 VIP 特效或滤镜导致导出受阻。
3. **外挂抖音/热歌 BGM 混音**
   - 若多镜 Muse 素材全程按 `NO BGM` 生成，保留 30%–65% 实景环境音（车厢声、风声、开关声）作底层临场感，对白处对主歌 BGM 做平滑音量下压（ducking），并确保音频轨首尾淡入淡出、无爆音。
4. **交付画幅门禁边界**
   - 短剧独立 2K 宣发短片（如 `2560×1440`）交付至 `workspace/<project-id>/交付包/宣发/<主题>-vNN/`；使用 `python3 scripts/video-format-gate.py media --project-dir <项目目录> --file <相对路径>` 校验真实比例匹配剧级画幅锁（不拿 2K 宣发片去强闯 1080p 正片 `--final` 交付锁，避免误报失败）。

### 3.2 抖音 / 小红书发布文案与封面规范

- **去营销号土味**：短句留白、像本人随手发的备忘录或一句情绪旁白；避免“家人们谁懂啊”“绝绝子”“AI 彻底颠覆影视圈”等浮夸口吻。
- **封面选择**：优先从 2K 成片/首帧里挑眼神光最稳、妆容最真实、无文字穿帮的干净单帧导出 2K 封面，不要贴花哨大字报。
- **标签按需挂载**：用户指定 `#muse` 等标签时精确挂全，控制在 4–6 个高相关精准标签内。
