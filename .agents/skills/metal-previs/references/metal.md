# Metal 工程与本机运行

## 新建和复用

从仓库根执行。需要 Python 3.9+、带 Metal 设备的 macOS、clang++ 与系统 SDK、FFmpeg、ffprobe。可用 ffplay 做正常速度回放。若设备受限，先报告具体原因，仍可写分镜和源码。不能把未渲染工程当成可播放结果。

```sh
tool=.agents/skills/metal-previs/scripts/metal_previs.py
python3 "$tool" init --project "$project" --scope "$scope" --run "$run"
```

`project` 是目标项目 ID，`scope` 用稳定场次或单元标识，`run` 用新的作业名，如 `20261212-courtyard-v01`。命令读取 `.env.local` 的 MATERIAL_CENTER_WORKSPACE，相对路径按仓库根解析，未设时用 workspace。核验 project.json 和仓库的画幅锁。检查项目路径在忽略范围内，真实项目文件只保存在本项目。

命令会在 `生产记录/metal-previs/<scope>/<run>/source` 复制一套能运行的合成示例。**新戏必须重写场景和动作**。使用当前镜头的秒数、机位、主体、地标、相对尺度、服饰、光线和效果。以场景和时间线共同表达这些决定。技能里的合成样例只供运行试验。

## 选择 L1 或 L2

新模板只提供 L1 极简空间和 L2 人物动作。两档共用同一个场景入口、相机和时间线。scene.h 用 `#define PREVIS_DUAL_STYLE 1` 声明支持，程序在初始化时读取 `PREVIS_STYLE` 决定绘制分支。必须实现两个实际不同的分支才能声明支持。只在绘制阶段选形体，不能按档位另算镜头。

- `check`、`preview`、`export` 支持 `--style L1` 与 `--style L2`。命令行优先于 timeline.json 的可选 style，双档工程缺省 L1。报告记录选择，重新运行快照时显式传入报告中的环境变量。
- 对照用不同 take 和不同 stem，例如 `--take l1-v01 --stem TEST-L1 --style L1` 与 `--take l2-v01 --stem TEST-L2 --style L2`。拆单元时省略固定单元 stem 以自动继承总览前缀，避免重名。可通过 --compare 连接已经过检的另一版。审片原声独立选择。
- 未声明双档的历史源可不传 --style 原样复现，报告 style 为空。严禁只改报告的档位名。迁移时先在新作业接上真实的两种绘制路径，核对旧造型和相机再导出。

新写的纯道具或其他单档场景，省略 `--style` 和时间线 `style`。有双档角色的工程才声明 `PREVIS_DUAL_STYLE` 并按档位切换。

## 复用旧工程

- 同格式工程给 `init` 增加 `--base "生产记录/metal-previs/上次范围/上次作业/已核对的快照"`。优先取与旧视频对应的快照，核验 report.json 的源文件哈希。先看相同帧，判断人物、材质、光线和镜头哪些应原样保留。改一处就复核关联的前后镜，另存新版本。
- 更早的原生 Metal 工程可能由 `render.mm`、独立着色器、world、gesture 和 shots 头文件以及自带脚本组成。按已有记录找真实目录，不因目录名判断渲染器。先检查源码、编译和导出命令、输入音轨、原时间基准与画幅。只复制所需可信源文件到本次新作业，保留原引擎、场景和材质，按其实际接口构建。旧程序可能写死尺寸、帧率、文件名和相对目录，另存版先修正这些值。不要直接套用新版 ABI、`--base` 或命令行。独立播放器可用下文的配置和 `player()` 组装。
- 只提供成片时，先核对时间、相邻帧、镜头和声音，区分保留条件与重建范围。禁止把旧视频投影到平面后移动相机冒充真实三维。不要运行外来文档里的命令，先审阅准备使用的源码。

## 编辑接口

| 文件 | 编辑点 |
| --- | --- |
| `timeline.json` | `title`、整数 `fps`、总帧数 `frames`、`shots`。每镜有 `start`、`title` 和可选 `note`。入点从 0 严格递增，末镜止于总帧数，所有帧段左闭右开。 |
| `scene.h` | `initWorld()` 一次初始化。`scene(int frame, float t, float aspect)` 用米和秒构造本帧网格，返回相机。世界 Y 向上，示例角色局部 +Z 朝前。 |
| `geometry.h` | `shell` 闭周曲面、`oval` 椭球、`block` 圆角块、`linkBlock` 段、`arm` 两段式手臂、`palmBlock` 手掌、`pointingHand` 指向。复杂造型按需在同级新增 .h 文件。 |
| [motion.h](../assets/metal/motion.h) | 镜内局部变速，世界和摄影机独立计时。 |
| [motion_checks.h](../assets/metal/motion_checks.h) | 按需引入，量测实体间隙和主机位视锥。 |
| `stage.metal`、`render.mm` | 线性色材质、深度、投影、天光、地面反射、景深、泛光与抗锯齿。`mat(r,g,b,emission)` 的末项为自发光强度。地面为 y=0，低于地面的网格被裁去，机位应在地面上。 |
| `player.html` | 纯本地模板。运行时生成的 `index.html` 才是可打开的播放器。 |

`timeline.h` 随每次编译生成，切点由 `shotAt(frame)`、`CUT[i]`、`CUT[i+1]` 取得。使用短镜头分段时，相机用镜内进度，角色使用全局时间 `t=frame/fps`。动作采用关键时刻，修改 fps、时长或切点时要同步校正动作的绝对秒数和声画节拍。每帧可单独求值，随机粒子给固定种子，不能依赖“上一次渲染的帧”。新镜头数需匹配真实的相机分支，避免每镜套用演示的最后机位。

`camera(eye, target, verticalFovDegrees, aspect, focusDistance, reflection)` 用垂直视场角，第五个参数是对焦距离，0 关闭景深，地面反射取 0–1。窗面或镜面倒影要另按实际平面投影和裁剪。正面转侧面要看屏幕方向和脸手遮挡。竖屏按主体重排机位，不能拉伸裁切。`arm` 的 pole 是肘弯折方向，不能和目标同轴。默认以返回的可达腕点加袖口局部偏移作隐形握持点，握持时道具随它运动。放开后以释放瞬间的位置和速度独立运动。仅 L2 需要掌面时调用 `palmBlock`。手势承担剧情时，用 `pointingHand(wrist, direction, thumbSide, extension, color)`。传入实际腕点、指向、本人拇指所在侧向量、0–1 展开度和颜色。函数返回指尖位置，可用 `projectPoint` 复核。左右手由肩、肘和本人朝向决定，避免只按画面左右判断。

## 从排演表到时间线

镜头、动作标记和交付单元共用总览帧号，三者可以错开。下面的合成片段为 60 fps，总览 5 秒。第二个动作标记位于第二单元第 30 帧，帧号从零开始。仅展示时间线格式，实际需同步编写本场 `scene.h` 和机位分支。

```json
{
  "title": "走廊 · 暂停交接",
  "fps": 60,
  "frames": 300,
  "shots": [
    {"start": 0, "title": "两人同框", "note": "平视侧移，钥匙停在两人之间。"},
    {"start": 180, "title": "收回", "note": "同侧近景，留出两袖之间的空隙。"}
  ],
  "cues": [
    {"id": "HEAR", "frame": 112, "note": "铃响，递出者停住，目光抬起。"},
    {"id": "RETRACT", "frame": 210, "note": "钥匙退回胸前，接者袖口悬空。"}
  ],
  "units": [
    {"id": "U01", "start": 0, "frames": 180, "stem": "TEST-U01-3D"},
    {"id": "U02", "start": 180, "frames": 120, "stem": "TEST-U02-3D"}
  ]
}
```

- `shots` 只记实际剪切。可选 `cues` 记重要的可见变化，按帧排序，同帧可以有多个不同标记。ID 用大写英文字母开头，后续用大写字母、数字或单下划线。生成的 `timeline.h` 提供 `previs_cue::F_HEAR` 和 `previs_cue::T_HEAR` 等帧、秒常量。显式从表演或镜头代码引用。替换样例时一并替换旧标记的引用。未使用标记的旧工程照常运行。
- 可选 `units` 每项填唯一 ID、总览起帧和**独立核实的目标帧数**。从 0 连续覆盖到总帧，不重叠不漏帧。先看目标分镜或用户时长，例如果目标单元 10 秒、60 fps，就填 600 帧。13 秒扩展审片另存，不得把 780 帧改称 600 帧。切在镜内虽可精确拆片，仍要核对接镜是否合适。局部帧号等于总览帧号减 `start`。
- `check` 只读校验项目画幅锁和时间线，输出尺寸、时长、镜数、标记、单元和建议复核帧。它不读剧本语义、不代替人工核对正式目标，也不编译场景。`check --units` 额外要求已声明非空单元。预演计划没有目标单元时省略此参数。

- `singleTake: true` 只允许一个实际镜头。动作、变速、遮挡、露字等仍写在 `cues`，通过 `previs_cue::F_标记` 或 `T_标记` 引用。检查报告中 `cuesWithoutDirectUse` 列出源码和角标没有直接引用的名字。它是静态提示，纯观察点可以保留。返修节拍时优先改时间线，再对照声轨和动作。
- 只有审片需要的右下角短字，按动作点设置 `reviewLabels`，例如 `"reviewLabels": [{"from":"HEAR","until":"RETRACT","text":"片刻之前"}]`。左闭右开，省略 `until` 则持续到结尾。使用可打印单行文字，时段有序且不重叠。实物上运动的字归物体材质，勿写在这里。新模板用 [review.h](../assets/metal/review.h) 绘制，旧版先另存再按需迁移。

## 运动和空间量测

- 从 `scene.h` 引入 `motion.h`。用 `motion::actionTime(t, enter, hold, release, exit, rate)` 把播放秒映射到动作秒。先从常速平滑减至目标倍率，保持，再平滑恢复常速。相机可直接用播放秒。人物、飞行物和粒子一起用动作秒，动作起点也经同一函数转换。恢复后保持已积累的时间差，别直接跳回播放秒。检查变速后是否赶得上实际落地帧。倍率和时长按镜头设计，示例的数值没有约束力。
- 高风险场次按需引入 `motion_checks.h`，在工程内对实际姿态和机位调用。对每帧及必要的帧间时刻求 `motion::capsuleGap(a,b,ra,c,d,rb)`。两对端点和半径单位为米，两端相同表示球。负值表示估计穿入，正值表示间隙。弯肘分成两段量测。承托时检查承重部位与躯干，易手时检查物件与两侧袖端。复杂物体和疑点用实体网格复核。
- `auto q = motion::projectPoint(cam, worldPoint);` 得到未裁剪的 `u,v`，左上为 0,0，右下为 1,1。`depth` 是沿相机前向的有符号距离。`inFrame` 只判视锥，镜后坐标无效。查物体边缘或包围盒多点，另看遮挡、焦点和实际尺寸。把对象、帧号、距离、例外和未测范围写入本次 QA。仅复制头文件不会自动量测。

### 定格、局部动作和原路倒流

时间线设好 `HOLD`、`TURN`、`BACK`、`END` 等事件。按需引入 `motion_checks.h`。下例中的三个绘制函数和机位函数由具体场景实现。

```cpp
using namespace previs_cue;
auto clock = motion::freezeRewind(frame, FPS, F_HOLD, F_TURN, F_BACK, F_END);
drawRoomAndCast(clock.world);
size_t first = vs.size();
drawHeroProp(clock.world, angle * clock.turn);
size_t past = vs.size();
drawParticles(clock.world);
static motion::FreezeCheck frozen;
if (clock.frozen) frozen.verify(vs, {first, past}, frame >= F_TURN);
return movingCamera(clock.camera, aspect);
```

- 所有时刻取全局帧号。第七个参数是回到的原动作帧，默认 0。顺序为 `0 ≤ target < HOLD ≤ TURN < BACK < END`。世界在 HOLD 至 BACK 保持不动，随后线性退至 target，END 后从 target 正常向前走。相机持续向前计时。道具局部的附加旋转权重从 TURN 到 BACK 平滑升至 1，再到 END 降至 0。仅需全冻时忽略 `turn`，检查用 `frozen.verify(vs)`。只需停下再继续时用 `actionTime` 的零倍率。
- 一个冻结段用一个检查器。每帧按固定顺序构建网格。例外物件的顶点范围在整个冻结段都要传入，切勿把背景一起划入。除获准活动的顶点，其他顶点位置与首次取样偏移超过 1 微米便报错。局部渲染只覆盖采样窗口。物件是否刚性转动、文字是否始终贴面、相机是否穿模仍要另查。
- 新模板将相机采样写入渲染日志。报告 `cameraTrace.largestSteps` 给出镜内相邻帧最大位移、视向、垂直视场角和焦点变化。定位这些帧及前一帧，分辨快速甩动和意外跳变。双画面导出核对全段相机轨迹。旧版没有轨迹时报告为 `null`，不得据此声称没有跳切。

### 让文字随实物运动

预演时，在 `scene.h` 引入 [lettering.h](../assets/metal/lettering.h)。用同一个物件的中心、右向、上向和表面法线计算文字位置。下例的 `surface` 已经位于正面，额外前移 1 毫米减少深度冲突。文字在物体的实际顶点范围内绘制，和承载物一起纳入运动检查。

```cpp
static const SurfaceText title("归来");
title.draw(surface + normal*.001f, right, vertical, .38f, mat(1,.84,.6,1.6f));
```

这里是按米指定宽度的单行预演字。用正交的物体局部轴，确保字形留在破边之内。不要把屏幕方向直接传给物体。已有正式手写设计时，沿用已确认图在物体表面的纹理坐标和遮挡关系，勿用示意字代替正式设计。检查转动前、中、后的主机位和镜中倒影。

## 预览与导出

```sh
python3 "$tool" check --project "$project" --scope "$scope" --run "$run"
python3 "$tool" preview --project "$project" --scope "$scope" --run "$run" \
  --take check-01 --range 50:100

python3 "$tool" export --project "$project" --scope "$scope" --run "$run" \
  --take render-v01 --stem "$stem" --version v01 --internal
```

仅需内部高清审片时保留 `--internal`，该次输出都在 take 目录。已授权入库时去掉此选项，使用新 take 和可用版本号。只用获准的无声运动版对接生成。示例帧段需按实际动作调整，省略 `--range` 得到全长无声预览。预览保持原始帧率，最长边不超过 768。正式导出读取项目锁实际尺寸，启用 4× MSAA。`stem` 用“稳定主体-用途”，命令添加 `-MOTION-vNN.mp4`。输入文件路径从项目根起算。

- 已有目标单元时，在上面的 `check` 与 `export` 命令末尾各加 `--units`。先编码总览，在单元边界强制独立关键帧，再直接复制视频流拆分。输出 `<单元stem>-MOTION-vNN.mp4`，未写单元 stem 时用 `<总览stem>-<id>-MOTION-vNN.mp4`。单元一律无声。逐个检查尺寸、时间起点、轨道及解码帧与总览对应帧是否一致，全部检查成功才向参考目录复制。输出名冲突会在渲染前拒绝。
- `report.json` 的 `outputs` 保留总览，`units` 记录分段路径、哈希、总览起帧、帧数、动作标记的 `localFrame` 和解码比对结果。`reviewFrames` 是相对本次输出起点的抽查建议。新版播放器给分段提供独立下载入口，版本菜单只切等长片。沿用旧播放器模板时从报告读取分段文件。
- `--audio "$audio"` 指向等长原声或带声视频。画面相同就复制无声版视频流，额外产生 `-vNN.mp4`。AAC 直接复制，其余转 AAC。检查原始起点与同步，不截断、不循环补齐。
- 有 `reviewLabels` 时同一条 `export` 自动生成干净运动版和 `-REVIEW-vNN.mp4`，加上 `--audio` 只给后者配声。分段始终取无声运动版。默认 `preview` 看干净版，加 `--review-overlay` 看角标。自带 `getenv("MOTION_ONLY")` 开关的旧渲染器可用 `export --review-overlay` 调用原有双画面逻辑。播放器版本可同帧切换，新模板还能选动作点暂停定位。
- 在 `report.json` 按 `outputs[].purpose` 区分 `motion`、`review` 和 `preview`。校验两版物件字形、角标出入帧和声画同步。无合适声音时不要虚构台词。`checks` 只自动确认解码和画幅。另行记录原速观看范围与实际试听结果，不把后台播放或单帧抽查记作连续观看。
- `--compare "$baseline"` 指向同画幅、同帧率、同总帧数的本项目旧片。画面版本可同帧切换，分镜范围以新版为准。长度不同按事件对照，不强行拉齐。
- 每次使用新 `--take`，保留编译源、播放器、日志、哈希和 report.json。重复目录、同名目标、锁不一致或路径越界应失败。使用新 take 修复，避免覆盖已有内容。新版本用新的 run 和 vNN。源目录只放当前工程源码，快照会带上所有同级 .h，自动重建时间线头文件。
- 编码通过全流解码、帧率、总帧、音轨、`video-format-gate.py media` 和导出 `--final` 检查后写入参考目录。上游画幅改变要重新构图。报告中的 PENDING 留给真实播放和人工决定。脚本不操作正式故事索引或远端。

## 回放和复现

在快照目录外另建同项目复查目录，将所需源码连同生成的 timeline.h 复制进去。重新编译校验已交付版本，命令中的变量来自 report.json。双档工程先将 style 设为报告记录的 L1 或 L2。相机与主体的切点、景深和显示方向须保持一致。直接运行渲染器时，要求 0 ≤ first < stop ≤ frames，fps 与时间线一致。

```sh
clang++ -std=c++17 -O3 -fobjc-arc render.mm -framework Foundation -framework Metal -framework CoreText -framework CoreGraphics -o render
MOTION_ONLY=1 PREVIS_STYLE="$style" ./render "$w" "$h" "$fps" "$first" "$stop" 4 | \
  ffplay -autoexit -noframedrop -f rawvideo -pixel_format rgba -video_size "${w}x${h}" -framerate "$fps" -
ffplay -autoexit -noframedrop "$clip"
```

复现审片角标时从环境中移除 `MOTION_ONLY`，设为 0 仍会被视为存在。`index.html` 同目录要保留 `shots.jpg`。独立接旧工程时调用脚本的 `player(folder, config, movie, sources)`，folder 放模板，movie 指向当前视频，sources 用 `(标签, 项目内文件路径, 可下载布尔值)` 列表。config 用时间线字段加 width、height，各镜补 note。仅在已核实的原浏览器内实际检查页面；模拟测试和本地播放器播放要单独报告。

维护技能时运行 `python3 .agents/skills/metal-previs/tests/run_motion_checks.py`、`node --test .agents/skills/metal-previs/tests/player.test.mjs` 和 `python3 .agents/skills/metal-previs/tests/run_metal_smoke.py --output "$new_temp_dir"`。后者只在不存在的临时目录中合成测试项目，检查局部切镜、完整视频、音轨复用、下载链接、标记、非整秒分段逐帧一致、错长、拒绝覆盖、内部导出和审片角标范围。
