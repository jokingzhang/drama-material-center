# Muse 六段式提示词模板与实操避坑

> **写作原则**：Muse 对**独立成段的硬约束**和**分时段具体物理动作**响应最好；对藏在长句里的委婉提醒（如“尽量不要…”）经常直接忽略。所有发往 Muse 的提示词默认使用精准英文，仅在必须说中文短台词时嵌入中文原文与拼音标注。

---

## 一、六段式通用骨架

每条发给 Muse 的完整指令都按以下 6 段组织：

1. **任务头 + 防历史会话串台声明（Anti-Contamination Header）**
   - 明确画幅（`9:16 vertical` / `16:9 horizontal widescreen`）、时长（`~10 seconds`）、直接出片不反问。
   - **在同一个 Muse 对话线程里切换新选题时，必须点名排除上一轮的衣服与场景**（实测 Muse 会把前一条聊天的毛衣/风衣/雪景偷偷带进新视频）。
2. **输入图读取与身份/真妆/穿搭锁（Fidelity & Makeup Lock）**
   - 声明是“单帧全画幅”还是“4 宫格角色卡”。
   - 逐字锁定骨相、特征点（如左眼下唯一泪痣）、具体日常妆层次（见 [realism-and-makeup.md](realism-and-makeup.md)）和穿搭材质。
3. **不完美光学与布光（Imperfect Optics & Lighting）**
   - 指定具体拍摄设备感（iPhone 夜景前置/后置、日常手持）与不完美光照（路灯硬鼻影、发丝投影、高 ISO 微噪点、无棚拍柔光）。
4. **0–10s 分段物理微动作节拍（Action & Micro-Expression Progression）**
   - 按 `0.0s–3.0s` / `3.0s–6.5s` / `6.5s–10.0s` 切成 3 拍；每拍只安排 **1–2 个有物理因果的微动作**，拒绝塞满大调度。
5. **原生环境音与 BGM 开关（Native Audio & BGM Switch）**
   - 写具体实景环境底噪；若后期要铺剪映/抖音 BGM，强制写 `STRICTLY NO background music`。
6. **独立硬禁令区（Standalone Negative Guardrails）**
   - 单列 `### Strict Guardrails` 用大写 `NO ...` 列出底线（无分屏、无文字水印、无瓷娃磨皮、无双泪痣、无背景汉字标牌等）。

---

## 二、四套即用模板

### 模板 A｜10s 9:16 竖屏手机夜景自拍 / 男友视角（真人感最强主力）

```text
Let's make a BRAND-NEW standalone 9:16 vertical ultra-photorealistic candid smartphone video (~10 seconds, highest available quality, synchronized native realistic ambient audio, STRICTLY NO spoken dialogue and STRICTLY NO background music) starting DIRECTLY from this newly attached single-frame 2K keyframe `<ASCII_FILENAME.jpg>`.

IMPORTANT: Completely ignore ALL previous outfits, hairstyles, and scenes from earlier messages in this chat (strictly NO <点名排除上一轮造型/场景>). This attached image is ALREADY a clean single full-frame 9:16 vertical live-action photo (NOT a multi-panel grid — do NOT crop into panels or split screen). Please go ahead and run the video generation directly now without asking follow-up questions, and share the finished downloadable 9:16 vertical MP4 here.

### 1. Strict Character, Everyday Makeup & Skin Fidelity Lock
- Exact same young East Asian woman from frame 0 of `<ASCII_FILENAME.jpg>` (preserve her exact facial structure, <特征点如 ONE single tiny dark beauty mark strictly under her left eye only>, and exact outfit: <极简日常衣着与配饰>).
- Preserve her authentic everyday makeup and real human skin texture throughout all 10 seconds: semi-matte natural foundation with visible fine pores and slight T-zone/cheekbone sheen, feathered dark-brown brows, thin brown tightlined eyeliner, separated wispy curled lashes with subtle under-eye aegyo-sal shadow, soft rosy-peach blush across the cheeks, and velvety matte coral-rose lipstick with real fine vertical lip lines — strictly NEVER smooth her face into porcelain CGI skin.

### 2. Imperfect Smartphone Night Optics & Lighting
- Authentic unedited iPhone handheld night selfie / close friend POV video. Close arm's-length framing with subtle natural smartphone wide-angle perspective, slight organic autofocus breathing and realistic handheld micro-sway, natural high-ISO low-light fine grain and subtle motion softness.
- Uneven overhead warm amber streetlamp casts a realistic crisp shadow along one side of her nose and delicate shifting shadows of loose dark wavy hair strands across her cheek as she moves, mixed with faint cool phone-screen fill light. Dark underexposed city street night background with ordinary warm orange streetlamp bokeh. Zero studio softbox lighting, zero glossy cinema grading.

### 3. Single Continuous 10s Unposed Micro-Action Progression
- **0.0s–2.8s (Relaxed check-in & leaning closer)**: Starting strictly from frame 0, she looks naturally into the camera lens like checking her reflection on a phone screen, leaning subtly closer with relaxed unposed eyes; faint night breeze lightly shifts a couple of loose dark wavy hair strands near her cheek.
- **2.8s–6.0s (Natural hair-tuck & warm intimate smile)**: She lifts her right hand naturally to brush a loose strand of dark wavy hair behind her ear and lightly graze her jawline/cheek, breaking into an unforced, genuinely warm slight smile that faintly parts her lips to show a hint of natural upper teeth; her eyes crinkle softly as the streetlamp and hair shadows shift authentically across her face.
- **6.0s–10.0s (Gentle pull-back & playful head tilt)**: She eases slightly back to arm's length, tilts her head softly to one side with a brief relaxed blink and lingering affectionate eye contact, lips resting in a tiny natural half-smile while city night lights softly blur behind her.

### 4. Synchronized Native Ambient Audio (NO DIALOGUE, NO BGM)
- Pure hyper-real quiet city night street phone-mic recording ONLY: gentle soft outdoor night breeze and very faint, distant muffled city traffic hum.
- **STRICTLY NO spoken words, NO voiceover, NO background music, NO piano/guitar/soundtrack.**

### 5. Strict Guardrails
- STRICTLY 9:16 vertical full-frame candid video ONLY; NO horizontal letterboxing, NO split screen, NO grid, NO borders, NO text, NO subtitles, NO watermarks, NO readable street signs, NO porcelain airbrushed skin, NO warped fingers or extra rings, NO studio rim light, NO previous chat outfits.
```

---

### 模板 B｜10–12s 物理互动 + 现场光影突变一镜到底

> 适用：圣诞树点灯、吹蜡烛、雪地写字、拉开窗帘、端热饮起雾等“动作直接改变光影或材质”的强物理实拍片（已验证极易出高真实感）。

在模板 A 结构基础上替换第 3、4 段核心逻辑：
- **0.0s–4.0s（中景/中全景交代完整物理动作）**：手指/肢体真实接触物体并产生可观测形变（松枝弹动、雪面压出凹槽与雪脊、窗帘拉动带动尘埃与衣摆）。
- **4.0s–7.5s（触发光影或介质状态突变）**：按下开关灯串瞬间亮起（全脸从冷暗光切为暖钨丝光）、吹灭蜡烛冒出一缕轻烟、或呼出真实白气；镜头顺势缓慢靠近。
- **7.5s–10.0s/12.0s（中近景熟人回眸收尾）**：察觉镜头在拍，自然转头对视、眼神带真实光源反光点，配一个收尾微动作（拢围巾/拂指尖雪粒/轻挥手），**全程 0 台词 + 物理拟音（开关咔哒、踩雪声、轻笑气声）**。

---

### 模板 C｜多段 10s 叙事短片连续生成（拼 15–30s）

当用户需要 >10 秒的完整小剧情时（Muse 单条硬上限 10–12 秒）：
1. **先拆节拍**：按每段 ≤10 秒拆出 2–3 个清晰镜头（例如 S1 中近景情绪起 → S2 中景动作转 → S3 特写/离开收），每个镜头独立准备 1 张严格统一的 2K 首帧（同一套 Flow 妆容与光线提示词批量产出）。
2. **逐字复用身份锁**：S1、S2、S3 的 `Strict Character, Makeup & Outfit Fidelity Lock` 必须**逐字拷贝同一段**，严禁换同义词描述发型或服装。
3. **明确每镜禁区**：
   - 远/中景切换时，强调人物面部仍保留清晰轮廓与同一特征点，并控制远景在成片中的剪辑保留时长（2–3 秒）；
   - 车门/玻璃/站台类镜头，在 Guardrails 显式禁汉字标牌（`NO Chinese text or signage on glass doors`）；
   - 移动交通工具窗景镜头，用**扫过面部的明暗光影 + 玻璃轻反光 + 车厢颠簸呼吸感**替代“清晰窗外匀速平移”。
4. **全片统一无 BGM**：所有分段全部锁死 `STRICTLY NO background music`，到剪映再通铺一整首主歌/BGM，并用原生转场接顺。

---

### 模板 D｜可选短台词（≤ 8 字）避险写法

> 默认**不推荐**在超写实近景片里让 Muse 说中文台词；若剧情确需 1 句核心钩子台词，严格按以下护栏降低破功概率：

- **长度红线**：单镜最多 1 句，**不超过 6–8 个汉字**（如「车来了，你回去吧。」），安排在 `3.0s–6.5s` 中段（留出开场 2.5s 稳定首帧和结尾 3s 情绪余韵）。
- **伴随动作遮掩**：说话前安排一个自然过渡动作（摘单侧耳机、低头关手机再抬眼、转身停步），避免全片僵直站桩开口。
- **提示词写法**：
  ```text
  Speaking softly and naturally in a real young Chinese woman's quiet conversational voice (warm slight breathiness, natural everyday cadence, zero announcer/broadcast tone), she says ONLY this one short Mandarin line with natural subtle lip and cheek movement: 「<中文原句>」 (pronounced naturally: "<拼音标注>").
  ```
- **交付口径**：必须提前告知用户，中文口型自然度与音色还原属于 Muse 能力边界项，生成后需由用户实听实看终验；若音色不合，可在剪映静音原声改配音或删去对白段。

---

### 模板 E｜12s 多参真一镜到底（含定向物理特效防糊防挡脸写法）

> 适用：需要 0 切镜、0 拼接的 12 秒完整一镜到底（如「空镜起幅 → 人物入画蹲看 → 抄起手机无缝摇升进自拍 → 吃东西/吹寒气结霜/微表情收尾」）。

1. **三图全 2K 角色分工**（全部 `1530×2720` 等清实拍，严禁混入模糊全身裁图）：
   - 图 1（`01-opening.jpg`）：精确第 0 帧空镜（0 人物）；
   - 图 2（`02-squat-or-mid.jpg`）：精确中景/蹲姿全身与道具参考（脸部必须超清无码）；
   - 图 3（`03-closeup-prop.jpg`）：精确大近景人脸、妆容光影、背景与同款无字道具参考。
2. **禁止拆段拼接声明（必写）**：
   - `Call media.generate_single_video ONCE for ONE raw unbroken 12-second continuous take using ALL 3 attached 2K photos together (STRICTLY ZERO edit cuts, ZERO splices, ZERO ffmpeg joining/crossfading).`
3. **定向物理特效（吹气/寒雾/水花）三把锁**：
   - **空间几何锁**：明确物体举至嘴正前方 `10–12 cm` 居中（`NOT off to the side`）、目光直视目标、气流从嘴唇笔直正中物体表面并紧贴包裹，显式禁止往胸口/空气乱吹；
   - **极短时长锁**：压缩为 **`~0.8s` 利落短吹**（`SHORT and SNAPPY ~0.8s puff, NOT a long drawn-out blow`）且雾气立刻消散，避免长时间雾气和大动态引发视频模型时域柔化、拉低原片动态码率；
   - **色彩与防挡脸锁**：`strictly pure translucent white mist, ZERO purple/violet/blue glow, NEVER drifting upward over her forehead, bangs, or eyes`；同时控制 12 秒内动作密度，为高光微表情留出至少 2.5–3 秒平稳特写。
4. **字符硬红线**：实发整段英文提示词务必控在 **`≤ 3500` 字符**，避免触发底层 4000 字符报错重提。

---

## 三、Muse 实测技术规格与网页操作避坑

### 3.1 实测输出规格（2026-12 验证）

| 项目 | 实测值 | 备注 |
| --- | --- | --- |
| 分辨率 | `720×1280`（9:16）或 `1280×720`（16:9） | 原生 720p，适合后续走本地 2× 超分至 2K |
| 帧率与时长 | `24fps`，约 `10.0s–12.0s` | 恒定帧率，单条硬上限约 10–12 秒 |
| 色彩空间 | **`color_space=smpte170m`**，`primaries/transfer=bt709`，`range=tv` | **坑点**：直接进 `video-super-resolution` 会被色彩校验拦截，必看 [postprod-handoff.md](postprod-handoff.md) |
| 音轨 | `48kHz` 立体声 AAC | 原生同步环境声/人声 |

### 3.2 浏览器实操踩坑清单（连接原 Chrome 时）

1. **React 输入框必须补按 `Space`**：`https://muse.ai/` 聊天框为 React `contentEditable`，自动化 `fill` 文本后内部状态可能未刷新，直接点发送会只发图片不带文字！**`fill` 完后务必补一次 `press_key("Space")`（并确认发送按钮激活且输入框有文本）再提交。**
2. **WebSocket 代理断连即停**：若页面一直转圈/卡死且控制台出现 `wss://hatch.metaaivm.com/v1/noise` → `net::ERR_CONNECTION_CLOSED`，属于当前网络/代理阻断长连接而非提示词错误。**不要盲目重复上传**，立即停下向用户说明原因，并直接打包交付「已改好 ASCII 文件名的底图路径 + 整段可直接复制的提示词」，由用户在自己浏览器中一键提交。
3. **同一线程防污染**：Muse 同一对话窗里会强记忆上一轮的角色衣服和场景；大换造型时，首选新开对话线程（经用户同意或由用户点击），若复用原线程必须在提示词第 1 段逐项点名排除上一轮服装与场景。
4. **文件名纯 ASCII**：上传前务必确认文件名不含任何中文或空格，避免静默 400 失败。
5. **多图参考 + 12s 单段一镜到底与 4000 字符上限（2026-12-28/29 实测）**：Muse 聊天框支持一次上传多张 ASCII 参考图（如空镜首帧 + 高清蹲姿 + 近景脸/道具图），底层 `media.generate_single_video` 支持单次生成最长 **12 秒**真正零切镜一镜到底；但其提示词存在 **4000 字符硬上限**，实发文本务必精简控制在 **≤ 3500 字符**（一次命中仅需 2–5 分钟；超长被 Agent 自动缩词重试会拉长至 10–12 分钟），并显式要求只调用一次单段生成、禁止拆段后用 ffmpeg 拼接。
6. **高清动态码率与视觉“显清”法则（2026-12-29 实测）**：同为 720p→2K 超分，**原生 720p 的帧间动态码率**直接决定播放时的肉眼清晰度（如纯晴天少动作吃桃 5–11s 可达 `16–19 Mbps`，含雾气折射与多动作切换的冰可乐 5–11s 约 `13–17 Mbps`）。想让 Muse 视频播起来最“显清”：① 多参全员用 2K 清晰实拍图；② 烟雾/特效尽量压缩在 `≤ 1s` 且不遮脸；③ 12s 内动作节拍控制在 3–4 拍以内，给大近景眼神和阳光高光留足平稳停留时间。
7. **弹窗下载与上游过载处理**：
   - Muse 视频预览弹窗中的「保存」菜单项在部分页面状态下会被 Portal/焦点拦截导致常规 `click` 超时，可直接用 `evaluate_script` 传入该 `menuitem` 的 `uid` 执行 `el.click()` 瞬时触发下载；
   - 返回 `the video model is overloaded` 属于上游算力临时拥挤而非账号周额度耗尽，切勿高频连点（反而浪费等待时间），可间隔 15–30 分钟点击页面自带 `Retry` 或切换另一干净账号立即执行。
