# 手机屏幕演播台 v04

一份 `screens.json` 驱动全部画面。Pillow 按秒绘制，FFmpeg 本地编码。离线 HTML 直接播放导出物，未出视频的镜头以切点静帧预览。无需旧交付包、浏览器自动化、服务端或云账号。

## 快速上手

从仓库根运行。使用 Python 3.10+、Pillow 10+，导出或复核视频需要 FFmpeg 和 FFprobe，Node 仅用于页面回归。优先系统冬青黑体，Linux 可用 Noto Sans CJK，Windows 可用微软雅黑。也可用环境变量 `PHONE_FONT` 指定本地中文字体。不同机型要得到相同像素，请固定字体文件及 Pillow 和 FFmpeg 版本。

```sh
PY=ops-workspace/.jy-venv/bin/python
CLI=scripts/phone_studio/cli.py
DIR=workspace/<项目ID>/生产记录/手机屏幕演播台/<范围>
CFG="$DIR/<已有版本>/screens.json"

"$PY" -B "$CLI" check "$CFG"
"$PY" -B "$CLI" frame "$CFG" <镜头ID> 1.2 --out "$DIR/<新版本>/检查帧.png"
"$PY" -B "$CLI" build "$CFG" --videos sample --mode clean --out "$DIR/<新导出目录>"
"$PY" -B "$CLI" verify "$DIR/<新导出目录>/screens.json"
"$PY" -B -m unittest discover -s scripts/phone_studio -v
```

请把尖括号项替换为实际值。项目包中的运行说明附有可直接复制的命令。指定一个不存在的导出目录可避免覆盖。首次在仅含配置和引用素材的目录原地构建时，文件名应为 `screens.json`。

- `--videos` 接受 `sample`、`none`、`all`、分集号或英文逗号分隔的镜头 ID。默认只渲染 `sample: true`，没有勾选则仅出静帧。所有镜头都保留代表 PNG 与切点 PNG。
- `--mode clean` 输出 1080×1920 竖屏净屏，`preview` 输出 1920×1080 中置机框预览，`both` 同出两种。净屏用于四角跟踪，横版仅看尺寸和比例。两种视频都是无声 H.264、BT.709、yuv420p。单帧命令也可用 `--mode preview`。
- 打开 `index.html`，选分集、点状态、拖时间。空格切换播放，左右键逐帧，双击切换净屏，Esc 返回。可在文件名后加 `#镜头ID` 定位。移动时保留整个目录。
- `manifest.json` 记录配置、媒体、静帧和视频 SHA-256，以及每条视频的解码帧数、抽样帧号、与源图的 RGB 平均绝对差。抽样覆盖首尾、代表、切点前后与动画中段。超过 4/255 或帧数、色彩、画幅异常即报错。磁盘不足 15.1 GiB 时停止导出视频。代码不会清除失败现场，修正后用新目录重建。

## 最小可运行配置

```json
{
  "schemaVersion": 4,
  "fps": 30,
  "shots": [{
    "id": "TEST-01", "episode": "TEST", "title": "交互演示", "kind": "debt",
    "clock": "09:30", "seconds": 4, "poster": 3, "sample": true,
    "cues": [
      {"at": 0, "view": "offer", "title": "临时任务", "button": "确认", "debt": 10, "delta": 5},
      {"at": 2, "view": "debt", "title": "处理中", "debt": 10, "to": 15, "ramp": 0.8}
    ]
  }]
}
```

将上面内容存为项目内 `screens.json` 即可运行。镜头字段 `device / source / note` 仅用于预览和来源记录。可选 `media` 对象从名称映射到配置所在目录下的图片相对路径，禁止外链、越界及符号链接。键 `logo` 作为应用图标，未提供时回退 AI 字标。镜头 `kind` 用于分类，允许 install、task、debt、permanent、phone、warning。

切点 `at` 从 0 递增，单位秒，必须落在整数帧。每个切点完整声明一个画面，持续到下一切点。文字可用 `title / line / label / alert / button`，过长不能安全显示会报错。未给 `clock` 的界面不猜时间。切点可覆盖镜头的 clock。预览时长不等于正式分镜预算。

| view | 显示规则 |
| --- | --- |
| install | 下载与安装使用薄荷绿环，`progress: [起,止]` 和 `ramp` 秒数，100% 只代表文件就绪 |
| home、voice、offer、task | 首页、语音、报价、本单状态。offer 用 `delta` 显示预计新增，`debt` 显示原累计，`pressed` 标记按下 |
| debt | 底部数条。可用 `to` 和 `ramp` 指定涨幅与用时。warning 切红，readOnly 禁止确认 |
| permanent、locked | 暗紫确认框必须在 99% 出现。本人按下用 `pressed: true`，紧邻后续 `locked` 要有 `confirmed: true` 及 `debt: 100`。普通涨条不允许抵达 100% |
| power、off、alert、lock | 滑动关机、黑屏、系统警示、锁屏。可加 `broken: true` 模拟裂屏。关机不会清除同镜头累计 |
| message、transfer、call | 语音与输入框、转账、电话。用 draft 与 ramp 控制输入，deleting 反向删除。转账金额用 amount |
| timer、score、photo、album | counter 倒计时或 time 固定时间，amount 成绩，media 相册图片，album 为视频留位 |

每个镜头独立计账。反打和插叙要明确设定起始数字。控件变体在 JSON 中调整，HTML 不另外保存剧本或推演业务状态。
