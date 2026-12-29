# 超写实真人感法则：妆容、光学、动作与音频

本手册沉淀自本仓库多轮 Muse 实测（含高真实感通过片、AI 感复盘片与真人感对标视频拆解）。**为什么同一模型、同一角色、同样 2K 超分，有的片像真人发的朋友圈，有的片一眼 AI？核心差距全在下面四件事。**

---

## 一、妆容与肤质法则（占比 ~60%｜第一决定因素）

真实短视频里出镜的高颜值女生几乎全部**「打了日常妆」**，且镜头拉近时必然带有**真实的皮脂光泽、轻微毛孔颗粒与唇纹**。反过来，AI 最容易生成“无妆感、无阴影、均匀反光”的 3D 瓷娃娃皮肤。

### 1.1 必须拉黑的“塑料瓷娃词”

在 Flow 生底图和 Muse 生视频提示词中，**严禁**出现以下词汇：
- ❌ `fair porcelain skin` / `porcelain-smooth skin` / `flawless skin` / `glass skin`
- ❌ `airbrushed` / `doll-like` / `perfect symmetrical face` / `glowing ethereal skin`
- ❌ `soft beauty filter` / `studio softbox beauty lighting`

### 1.2 必须写进底图与视频词的「真妆 6 要素」

1. **底妆与真实肤质**：轻薄哑光/半哑光粉底质感，保留可见的细微毛孔、额头/鼻梁/苹果肌处自然的 T 区微油光与真实皮肤纹理（`natural matte-to-satin foundation with visible fine skin pores, subtle real T-zone sheen and faint natural forehead/cheek micro-texture`）。
2. **眉眼骨架**：根根分明的自然野生灰棕眉（边缘带轻微毛绒，不是死板黑块）；贴睫毛根部的极细深棕内眼线、外眼角自然拉长；上眼皮暖棕大地色轻扫 + 眼皮中央极细碎珠光提亮。
3. **睫毛与卧蚕（抖音/小红书真人感灵魂）**：根根分明/微簇状分段太阳花睫毛 + 轻扫下睫毛；下睑自然的卧蚕微提亮与淡淡的卧蚕下阴影（`delicate defined aegyo-sal with subtle lower-lash shadow and pinpoint inner shimmer`）。
4. **面中氛围腮红**：蜜桃粉/玫瑰豆沙粉腮红从眼下过渡扫至苹果肌与颧骨外侧，形成自然的面部色彩分区，打破全脸死白。
5. **雾面真实唇纹**：柔雾豆沙粉/低饱和珊瑚粉口红，保留清晰可见的纵向细唇纹与自然唇峰边缘（`soft velvety matte dusty-rose lips with real vertical lip lines, never glossy CGI lips`）。
6. **发丝不完美感**：允许 2–4 缕不听话的碎发自然垂落在额角、眉前或脸颊上，并随呼吸/微风轻晃。

### 1.3 四套可直接复用的妆造提示词模块

#### 预设 M1｜夜拍/自拍网感真实日常妆（对标高真人感标杆）
> 适用：9:16 抖音/小红书竖屏、夜市/路灯/咖啡馆/车内近景自拍或男友视角。
```text
Authentic everyday East Asian beauty makeup (never bare-faced CGI porcelain): natural semi-matte foundation revealing subtle real skin pores, tiny natural texture on the forehead, and soft organic sheen along the nose bridge and cheekbones; softly feathered dark-brown brows with visible individual hairs; thin tightlined dark-brown eyeliner subtly extended at the outer corners, warm taupe-brown matte eyeshadow with a faint pinpoint satin shimmer at the center of the eyelids, separated wispy curled upper and lower lashes, and realistic subtle under-eye aegyo-sal shadow; soft rosy-peach blush blended beneath the eyes across the apples of the cheeks; velvety matte coral-rose lipstick showing real fine vertical lip lines; a few stray wavy dark hair strands falling loosely across her forehead and cheek.
```

#### 预设 M2｜冬日/校园清冷微醺纯欲妆
> 适用：圣诞夜景、雪地蓝调、秋冬室内暖光、校园清甜人设（如白七七）。
```text
Delicate natural winter daily makeup on realistic young East Asian skin (strictly NO airbrushed porcelain look): sheer natural base with subtle fine skin texture, authentic cold-weather rosy flush blended gently across the cheeks, under-eyes, and nose tip; soft natural dark-brown brows, crisp ultra-fine brown inner eyeliner, separated curled lashes with light lower-lash definition, faint warm-taupe eyelid shading and subtle natural aegyo-sal; soft blurred matte berry-rose / peach-pink lip tint preserving natural fine lip texture; realistic stray wispy bangs and baby hairs.
```

#### 预设 M3｜素雅通勤/生活流轻妆
> 适用：书店、地铁、写字楼、日常碎片 Vlog。
```text
Understated real-life daily makeup: lightweight natural skin-finish foundation with faint real pores and gentle T-zone oil sheen, subtle under-eye contour (not erased flat), neatly brushed natural brows, ultra-thin brown lash-line definition without heavy glam, muted rose-brown blush, and soft matte MLBB (my-lips-but-better) rose-beige lipstick with realistic lip creases.
```

#### 预设 M4｜情绪戏/微疲惫电影写实妆
> 适用：分别、淋雨、深夜独处等克制情绪戏。
```text
Restrained lived-in natural makeup with slight emotional realism: thin natural foundation showing subtle pores, faint natural under-eye depth, softly flushed nose tip and lower eyelids, thin smudged brown lash line, natural slightly dry matte muted-rose lips with visible lip lines, and a few wind-tousled hair strands sticking lightly near the cheek.
```

---

## 二、光学与布光法则（反“AI 电影大片滤镜”）

AI 模型的默认舒适区是：**35mm f/1.4 奶油虚化 + 均匀金色逆光 + 无死角柔光脸 + 一尘不染的精致服装**。这套组合叠加在一起，观众大脑 0.5 秒就会判定“AI 生成的”。

### 2.1 用「不完美硬光 + 真实投影」击穿 AI 味

- **保留脸上真实硬影**：斜上方路灯在鼻梁一侧投下的**锐利鼻影**、额前垂发在脸颊投下的**丝丝分明发丝影**、半边脸自然落入暗部——越不“影楼打光”，越像真人手机随手拍。
- **接纳手机光学缺陷**：iPhone 前置/后置近距离手持时的轻微广角透视、靠近镜头时的轻微对焦呼吸与微糊、夜晚高 ISO 的细腻暗部噪点与略欠曝夜空、背景普通路灯的橙黄色光斑。
- **克制穿搭道具**：日常暗色毛绒针织衫、普通大衣、真实起褶的棉麻/羊毛纹理、极简细银戒/细耳圈，远比一尘不染的精致 JK/Cosplay 制服更容易建立真实感。

### 2.2 四套实拍光学预设

| 预设 | 适用场景 | 核心光学写法（直接贴进 Prompt） |
| --- | --- | --- |
| **O1 手机夜景前置/近距手持**（最像真人） | 9:16 街头夜色、路边闲逛、男友/自拍视角 | `Raw candid iPhone front/rear camera night selfie video, close handheld framing with subtle smartphone wide-angle perspective, uneven overhead warm amber streetlamp casting a real crisp shadow along one side of her nose and delicate stray-hair shadows across her cheek, faint cool phone-screen fill light, natural high-ISO night grain, slight realistic motion softness and autofocus breathing, dark underexposed night street with ordinary orange streetlamp bokeh, zero studio lighting, zero cinema color grading.` |
| **O2 室内日常冷暖光突变**（圣诞树已验证） | 居家、卧室、咖啡馆、有明确开关灯/烛光动作 | `Authentic candid handheld iPhone 16 Pro / 35mm everyday footage inside a softly dim real apartment, natural organic low-light sensor grain and gentle handheld micro-sway, physically real lighting shift when the practical lamp/fairy lights switch on—washing warm tungsten glow and natural shadows across real skin texture and knit fabric, faint window reflections, zero artificial rim light.` |
| **O3 蓝调/阴天冷自然光**（雪地已验证） | 雪地、阴天街头、傍晚户外 | `Unstaged candid handheld outdoor footage in natural overcast / blue-hour twilight, soft directional cold ambient daylight balanced against distant warm amber streetlamps, fine natural sensor grain, authentic cold-reddened fingertips and nose tip, subtle visible warm breath in crisp air, zero oversaturated HDR.` |
| **O4 克制写实 35mm 手持**（慎用，必须加脏光） | 确实需要怀旧青春电影感时 | `Gritty lived-in handheld 35mm indie-film footage (NOT glossy commercial stock), natural uneven directional sunlight casting partial real shadows across the face, slight natural film grain and imperfect exposure, lived-in slightly wrinkled fabrics, stray windblown hairs—strictly NO glossy golden-hour perfection, NO plastic skin, NO artificial teal-orange LUT.` |

---

## 三、物理动作与破功黑名单

### 3.1 高真人感微动作白名单（Muse 强项）

1. **有真实物理反馈的手物触碰**：手指拨动松枝让枝条微弹、指尖戳进粉雪推出真实雪脊、按下电源开关触发全场冷暖光瞬间切换、撩起垂落的卷发轻触耳后/下颌。
2. **熟人松弛态微表情**：先对着镜头（像照手机屏幕）轻审视再微微凑近、自然抬手顺一下头发、嘴角轻扬微露一点点门牙笑、轻轻歪头眯一下眼、呼出一口极轻的白气。
3. **无意识小动作**：整理围巾边缘、拂去指尖碎雪、眼神短暂避开镜头再抬眼回看。

### 3.2 破功重灾区黑名单（能避就避）

| 破功元素 | 常见翻车表现 | 替代解法 |
| --- | --- | --- |
| **正面呆站 + 中文长台词** | 上半脸苹果肌/下颌肌肉联动弱，嘴动脸僵，立刻露馅 | 优先用 **0 台词 + 真实环境音 + 后期配乐/字幕**；必须开口时限制在 **≤ 6–8 字短句**，且配合转身/摘耳机/低头等自然微动作转移视线 |
| **近景中文字牌/指示牌/屏蔽门** | 必然生成扭曲乱码汉字（如站台屏蔽门玻璃字） | 构图避开文字面，或在负向禁令中显式写明 `NO readable text, NO Chinese characters, NO signage on glass/doors` |
| **车窗外匀速线性滚动背景** | 像贴图平移，暴露 CG 合成感 | 尽量做**人物侧脸与车窗玻璃反光/车厢晃动/光影扫过面部**，压低窗外景物清晰度并用真实颠簸感打破匀速感 |
| **静态全身远景站桩** | 720p 下五官像素不足，人脸易糊且超分也救不回 | 主体镜头保持**中近景到特写**（面部占画面高度 ≥ 25%），远景只做 ≤ 2.5 秒的过渡镜 |

---

## 四、音频真实感法则

- **纯实景底噪最提真**：夜晚街头微风 + 远处隐约车流、雪地指尖轻刮声、松枝沙沙声 + 塑料开关清脆一响——这些细腻环境音会让观众潜意识里把画面归类为「实拍原声」。
- **后期要铺抖音 BGM 时**：提示词中**必须单独强调** `STRICTLY NO background music, NO piano, NO guitar, NO soundtrack`，否则 Muse 极易自带一段廉价背景音乐，后期混音极难去干净。
- **人声策略**：非必要不强迫 Muse 现场说中文台词；若为了情绪钩子确需 1 句短台词，见 [prompt-template.md](prompt-template.md) 模板 D，并事先告知用户口型与音色需人工终验。
