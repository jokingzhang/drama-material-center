# 本地审片与取证

从仓库根目录运行，使用 Python 3.10+ 和 PATH 中的 FFmpeg、ffprobe。FFmpeg 需支持 libx264、AAC 和常用滤镜。无需安装 Python 包，无需联网。命令只读指定的本地源片与清单，不查找项目、不写选片索引，也不调用生成服务。

每次用 `--out` 指定一个新目录。工具先在目录内临时制作，发布前检查全部目标文件。若有重名则整批拒绝，只有显式传 `--overwrite` 才替换同名输出，仍禁止替换输入文件或输出符号链接。其他文件保留，重跑取证时以本次 `evidence.json` 列出的帧为准。以下示例的目录和文件名均为示意。

## 接镜窗口

```bash
python3 -B scripts/shot_review/cli.py window prev.mp4 candidate.mp4 next.mp4 \
  --range tail=1.2 --range 0.3:2.6 --range head=1.2 --out review/cut-v01
```

按顺序给 2–3 段视频。不传 `--range` 时取各段全长，传入时每段对应一项。`起点:终点` 用原片秒数，起点包含、终点不含。`:` 取全段，`head=N` 或 `tail=N` 取首尾 N 秒。也可用下节的 `--manifest` 自定义角标和区间，`start`、`end` 分别是 `trimStart`、`trimEnd` 的简写。

- `window-review.mp4` 按首段显示分辨率和帧率等比缩放，必要时补边。左上角显示段名、版本和原片时间码。时码按裁切起点加归一化帧间隔计算，变帧率片段逐帧核对用 `evidence`。
- `cut-contact-sheet.jpg` 每个切点占一行，左三帧在切前，右三帧在切后，覆盖切点两侧各约 0.5 秒。极短段可能复用边界帧。
- `report.json` 记录各段源编码、裁切区间、拼接时间线、实际输出参数与切点采样秒数。`cuts[].frameTimes` 使用拼接后的时间线。

## 粗剪换版

```bash
python3 -B scripts/shot_review/cli.py roughcut U01.mp4 U02-v1.mp4 --out review/rough-v01
python3 -B scripts/shot_review/cli.py roughcut --manifest picks.json --out review/rough-v02
```

`picks.json` 可直接写成数组，也可用 `{"clips": [...]}`。相对路径按清单所在目录解析。`trimStart` 默认 0，`trimEnd` 默认片尾，表示原片结束秒数。切换 U02 时同时更换 `path` 和 `version`。

```json
[
  {"unitId": "U01", "path": "U01.mp4", "version": "v1", "trimStart": 0.2, "trimEnd": 1.8},
  {"unitId": "U02", "path": "U02-v2.mp4", "version": "v2"}
]
```

输出 `roughcut.mp4` 与可作为下次输入的 `manifest.json`。两种拼接命令都保留首条原声轨，统一为 48 kHz 双声道 AAC，无音轨时补静音，边界做最多 5 毫秒淡入淡出。角标默认取文件名，最多 24 个字符。macOS 可用系统 CoreText 渲染中文，缺少该能力时非 ASCII 段名显示为 U01 等序号，清单保留完整段名。

## 动作与字幕取证

```bash
python3 -B scripts/shot_review/cli.py evidence reference.mp4 --out review/action-v01
python3 -B scripts/shot_review/cli.py evidence reference.mp4 \
  --start 4.2 --end 12.8 --ocr --out review/action-v02
```

默认全片。按原片时间戳抽取 80×45 灰度帧，最高每秒 10 帧，长片自适应降采样。约每 4 秒一组，最多 60 组。滑窗排序后去掉两次最大变化，降低单次硬切或闪白的权重。每组保留动作前、峰值、动作后，并补充首尾与稀疏区间。静止段按时间分布取样，极短区间缺失的前后帧用 `null` 表示。

- `frame-0001.jpg` 等为独立帧，`contact-sheet.jpg` 按时间从左至右、从上至下排列。
- `evidence.json` 中 `frames[].seconds` 是该帧相对原片起点的秒数，`role` 为 `before / peak / after / fill`。`groups` 记录每组三联帧时间和动作分数。
- `--ocr` 仅通过 macOS 原生 Vision 扫描所抽帧底部 30%，连续重复字幕去重写入 `captions`。`ocrStatus` 的 `disabled` 表示未开启，`ok` 表示已运行，`unavailable` 表示系统、权限或识别服务不可用，保留全部画面证据。瞬时字幕、画面外文字或弱动作可能漏取。

角标视频、联系表和 OCR 仅供内部判断，仍需按原片连续播放和试听核验。

## 自测

```bash
python3 -B -m unittest discover -s scripts/shot_review -p 'test_*.py' -v
```

测试只使用临时目录与合成视频。
