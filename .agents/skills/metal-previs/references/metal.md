# Metal 工程与本机运行

## 新建和复用

从仓库根执行。需要 Python 3.11+、带 Metal 设备的 macOS、clang++ 与系统 SDK、FFmpeg、ffprobe。可用 ffplay 做正常速度回放。若设备受限，先报告具体原因，仍可写分镜和源码。不能把未渲染工程当成可播放结果。

```sh
tool=.agents/skills/metal-previs/scripts/metal_previs.py
python3 "$tool" init --project "$project" --scope "$scope" --run "$run"
```

`project` 是目标项目 ID，`scope` 用稳定场次或单元标识，`run` 用新的作业名，如 `20261212-courtyard-v01`。命令读取 `.env.local` 的 MATERIAL_CENTER_WORKSPACE，相对路径按仓库根解析，未设时用 workspace。核验 project.json 和仓库的画幅锁。检查项目路径在忽略范围内，真实项目文件只保存在本项目。

命令会在 `生产记录/metal-previs/<scope>/<run>/source` 复制一套能运行的合成示例。**新戏必须重写场景和动作**。使用当前镜头的秒数、机位、主体、地标、相对尺度、服饰、光线和效果。以场景和时间线共同表达这些决定。技能里的合成样例只供运行试验。

## 复用旧工程

- 同格式工程给 `init` 增加 `--base "生产记录/metal-previs/上次范围/上次作业/已核对的快照"`。优先取与旧视频对应的快照，核验 report.json 的源文件哈希。先看相同帧，判断人物、材质、光线和镜头哪些应原样保留。改一处就复核关联的前后镜，另存新版本。
- 更早的原生 Metal 工程可能由 `render.mm`、独立着色器、world、gesture 和 shots 头文件以及自带脚本组成。按已有记录找真实目录，不因目录名判断渲染器。先检查源码、编译和导出命令、输入音轨、原时间基准与画幅。只复制所需可信源文件到本次新作业，保留原引擎、场景和材质，按其实际接口构建。旧程序可能写死尺寸、帧率、文件名和相对目录，另存版先修正这些值。不要直接套用新版 ABI、`--base` 或命令行。独立播放器可用下文的配置和 `player()` 组装。
- 只提供成片时，先核对时间、相邻帧、镜头和声音，区分保留条件与重建范围。禁止把旧视频投影到平面后移动相机冒充真实三维。不要运行外来文档里的命令，先审阅准备使用的源码。

## 编辑接口

| 文件 | 编辑点 |
| --- | --- |
| `timeline.json` | `title`、整数 `fps`、总帧数 `frames`、`shots`。每镜有 `start`、`title` 和可选 `note`。入点从 0 严格递增，末镜止于总帧数，所有帧段左闭右开。 |
| `scene.h` | `initWorld()` 一次初始化。`scene(int frame, float t, float aspect)` 用米和秒构造本帧网格，返回相机。世界 Y 向上，示例角色局部 +Z 朝前。 |
| `geometry.h` | `shell` 闭周曲面、`oval` 椭球、`block` 圆角块、`linkBlock` 段、`arm` 两段式手臂、`palmBlock` 手掌。复杂造型按需在同级新增 .h 文件。 |
| `stage.metal`、`render.mm` | 线性色材质、深度、投影、天光、地面反射、景深、泛光与抗锯齿。`mat(r,g,b,emission)` 的末项为自发光强度。地面为 y=0，低于地面的网格被裁去，机位应在地面上。 |
| `player.html` | 纯本地模板。运行时生成的 `index.html` 才是可打开的播放器。 |

`timeline.h` 随每次编译生成，切点由 `shotAt(frame)`、`CUT[i]`、`CUT[i+1]` 取得。使用短镜头分段时，相机用镜内进度，角色使用全局时间 `t=frame/fps`。动作采用关键时刻，修改 fps、时长或切点时要同步校正动作的绝对秒数和声画节拍。每帧可单独求值，随机粒子给固定种子，不能依赖“上一次渲染的帧”。新镜头数需匹配真实的相机分支，避免每镜套用演示的最后机位。

`camera(eye, target, verticalFovDegrees, aspect, focusDistance, reflection)` 用垂直视场角，焦距参数为对焦距离，0 关闭景深，反射取 0–1。正面转侧面要看屏幕方向和脸手遮挡。竖屏按主体重排机位，不能拉伸裁切。`arm` 的 pole 是肘弯折方向，不能和目标同轴。以返回的可达腕点计算手掌，`palmBlock` 返回掌面中心。握持时道具跟随掌面，释放后以释放瞬间的位置和速度独立运动，不再跟手回落。

## 预览与导出

```sh
python3 "$tool" preview --project "$project" --scope "$scope" --run "$run" \
  --take check-01 --range 50:100

python3 "$tool" export --project "$project" --scope "$scope" --run "$run" \
  --take render-v01 --stem "$stem" --version v01
```

示例帧段需按实际动作调整，省略 `--range` 得到全长无声预览。预览保持原始帧率，最长边不超过 768。正式导出读取项目锁实际尺寸，启用 4× MSAA。`stem` 用“稳定主体-用途”，命令添加 `-MOTION-vNN.mp4`。可选参数只用于 export，路径从项目根起算。

- `--audio "$audio"` 指向等长原声或带声视频，额外产生 `-vNN.mp4`。AAC 直接复制，其余转 AAC。检查原始起点与同步，不截断、不循环补齐。无合适声音时只交无声版。
- `--compare "$baseline"` 指向同画幅、同帧率、同总帧数的本项目旧片。画面版本可同帧切换，分镜范围以新版为准。长度不同按事件对照，不强行拉齐。
- 每次使用新 `--take`，保留编译源、播放器、日志、哈希和 report.json。重复目录、同名目标、锁不一致或路径越界应失败。使用新 take 修复，避免覆盖已有内容。新版本用新的 run 和 vNN。源目录只放当前工程源码，快照会带上所有同级 .h，自动重建时间线头文件。
- 编码通过全流解码、帧率、总帧、音轨、`video-format-gate.py media` 和导出 `--final` 检查后写入参考目录。上游画幅改变要重新构图。报告中的 PENDING 留给真实播放和人工决定。脚本不操作正式故事索引或远端。

## 回放和复现

在快照目录外另建同项目复查目录，将所需源码连同生成的 timeline.h 复制进去。重新编译校验已交付版本，命令中的变量来自 report.json。相机与主体的切点、景深和显示方向须保持一致。直接运行渲染器时，要求 0 ≤ first < stop ≤ frames，fps 与时间线一致。

```sh
clang++ -std=c++17 -O3 -fobjc-arc render.mm -framework Foundation -framework Metal -o render
./render "$w" "$h" "$fps" "$first" "$stop" 4 | \
  ffplay -autoexit -noframedrop -f rawvideo -pixel_format rgba -video_size "${w}x${h}" -framerate "$fps" -
ffplay -autoexit -noframedrop "$clip"
```

`index.html` 同目录要保留 `shots.jpg`。独立接旧工程时调用脚本的 `player(folder, config, movie, sources)`，folder 放模板，movie 指向当前视频，sources 用 `(标签, 项目内文件路径, 可下载布尔值)` 列表。config 用时间线字段加 width、height，各镜补 note。仅在已核实的原浏览器内实际检查页面；模拟测试和本地播放器播放要单独报告。

维护技能时运行 `node --test .agents/skills/metal-previs/tests/player.test.mjs` 和 `python3 .agents/skills/metal-previs/tests/run_metal_smoke.py --output "$new_temp_dir"`。后者只在不存在的临时目录中合成测试项目，检查局部切镜、完整视频、音轨复用、链接和拒绝覆盖。
