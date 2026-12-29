# Muse 底图门禁与 Google Flow（Nano Banana 3）配对规范

> **核心结论**：Muse 动画化非常忠实于输入首帧的皮肤质感、妆容、布光和构图。**底图如果是“素颜瓷娃 + 完美棚拍柔光”，Muse 几乎不可能自己洗成真人，后期 2K 超分更不可能。**

---

## 一、喂给 Muse 前的 6 项底图硬检（Keyframe Gate）

每次准备上传图片到 Muse 之前，必须先用 `read_file` 原图目检，逐项过门禁：

| 检查项 | 通过标准 | 不通过表现（需先补图/洗底图） |
| --- | --- | --- |
| **1. 妆容层次** | 能清晰看到眉毛毛流、内眼线/睫毛、卧蚕阴影、腮红过渡与雾面唇纹 | 素颜/淡妆发白、无卧蚕、嘴唇像光滑贴图 |
| **2. 皮肤与光影** | 有真实肤质微粒、鼻侧或发丝的自然阴影、轻度 T 区油光 | 全脸均匀无影柔光、奶油瓷娃磨皮脸 |
| **3. 穿搭与生活感** | 日常针织/外套/自然褶皱，材质经得起近看 | 一尘不染的塑料感制服、过度精修的影楼服装 |
| **4. 画幅与占比** | 与目标视频画幅严格一致（9:16 竖图或 16:9 横图）；人物特写/中近景占画充分 | 拿竖图硬跑横屏、或人物太小导致 720p 下五官崩坏 |
| **5. 版式形态** | 优先**单帧全画幅 2K 图**；若用 4 宫格角色卡，需确认该卡妆容光影已足够自然，并在提示词显式要求裁取单格 | 4 宫格未声明裁格导致视频直接出分屏 |
| **6. 穿帮雷区** | 近景无大片可读文字标牌、无多指/畸形饰品、特征点（如左眼下唯一泪痣）准确 | 玻璃门/背景带清晰汉字、左右脸双泪痣、手部结构错误 |

---

## 二、用 `google-flow-imagegen` 给已有角色“洗出真人感首帧”

当项目里已有角色标准图/角色卡（五官对但偏“素颜平光棚拍风”）时，**不要直接把标准图喂给 Muse**，先走一次 `google-flow-imagegen`（Nano Banana 3 · 2K · 0 积分核验）生成真实感首帧：

### 操作要点
1. 从角色卡裁出**单张正面清晰脸部/半身参考图**（避免让 Flow 学到四宫格排版），按 `google-flow-imagegen` 技能规范通过临时目录上传。
2. 在 Flow 的 `/image` 直出模式（跳过对话 Agent 改写）里，同时锁定两件事：
   - **锁住角色骨相与标志特征**（例如白七七左眼下唯一细小泪痣、脸型、眼型）；
   - **重铸妆容 + 手机不完美光影 + 日常私服**（绝不保留标准图的棚拍平光和素颜瓷肌）。

### Flow 真人感首帧提示词模板（以 9:16 夜间街头手机自拍为例）

```text
Candid vertical 9:16 raw smartphone night selfie photo of the exact same 19-year-old East Asian young woman from the reference image (preserving her exact facial bone structure, dark almond eyes, nose shape, and ONE single tiny dark beauty mark strictly under her left eye only — viewer's right side; keep right cheek clean).

[Real Everyday Makeup & Skin]: Upgrade her look to authentic modern East Asian everyday beauty makeup on real human skin (strictly NO porcelain doll smoothness, NO beauty filter): light semi-matte foundation revealing subtle real skin pores, tiny natural micro-texture on the forehead, and organic T-zone/cheekbone sheen; softly feathered natural dark-brown eyebrows with visible individual hairs; thin dark-brown tightlined eyeliner, subtle warm-taupe matte eyeshadow with a tiny satin shimmer at the center of the eyelids, separated wispy curled upper and lower lashes, and natural subtle under-eye aegyo-sal shadow; soft rosy-peach blush swept under the eyes and across the apples of the cheeks; velvety matte dusty coral-rose lipstick with visible natural vertical lip lines.

[Hair & Everyday Outfit]: Long dark brown-black loose wavy hair with natural volume and 2–3 stray wispy strands falling casually across her forehead and cheek. Wearing a simple cozy black fuzzy knit sweater, tiny thin silver hoop earrings, and one delicate thin silver ring on her finger.

[Imperfect Smartphone Night Optics]: Shot up close at arm's length on an iPhone front/rear camera on a quiet city street at night. Uneven overhead warm amber streetlamp casts a crisp realistic shadow down one side of her nose and delicate shadows of loose hair strands onto her cheek, mixed with faint cool phone-screen fill light. Slightly underexposed dark night street background with ordinary warm orange streetlamp bokeh, subtle high-ISO smartphone grain, slight natural handheld softness. Indistinguishable from a real unedited WeChat Moment / Douyin photo — strictly NO studio lighting, NO cinematic teal-orange grading, NO text, NO borders, NO multi-panel grid.
```

> **选图验收**：Flow 默认一次出 `x2`，下载 2K 原图后必须逐张 `read_file` 放大查验额头/鼻侧/嘴唇/眼神和特征点，选最像真人照片的一张再交给 Muse。

---

## 三、单帧图 vs 四宫格角色卡喂 Muse 策略

| 输入类型 | 什么时候用 | 提示词必须加的声明 |
| --- | --- | --- |
| **单帧 2K 首帧（推荐主力）** | 追求极致真人感、精确开场构图、多镜衔接 | `This attached image is ALREADY a clean single full-frame <9:16 / 16:9> live-action keyframe (NOT a multi-panel grid — do NOT crop into panels or split screen). Start DIRECTLY from frame 0 of this exact image.` |
| **4 宫格角色转面卡** | 需要展示从头到脚完整复杂穿搭（如圣诞树全身→近景），且暂无单帧首帧 | 明确说明左上/右上是高清无码正脸、左下/右下是全身穿搭（若右下脸有刻意打码务必注明 `DO NOT blur her face in the video!`），并请 Muse 在其环境内自行裁出单人参考再送入视频生成器，强锁 `STRICTLY NO split screen, NO 4-panel grid`。 |

---

## 四、文件命名与暂存铁律（防上游 HTTP 400）

- **全 ASCII 文件名**：任何要传给 Muse 的参考图，**绝对禁止包含中文、空格或全角符号**（实测中文文件名会被上游接口直接返回 HTTP 400 或上传失败）。
  - 正确：`CWR-CHAR002-NIGHT-SELFIE-S1-v01.jpg`
  - 错误：`白七七-夜景自拍-首帧.jpg`
- **项目内自包含**：参考图原件必须留在当前项目的 `workspace/<project-id>/生产记录/<主题>/<任务目录>/inputs/` 内；若通过 `chrome-devtools-mcp` 上传受 `workspace roots` 限制，仅在 `$TMPDIR` 下 `mktemp -d` 临时拷贝 ASCII 副本，确认页面上传完成后**立即 `rm -rf`** 删除临时目录。

---

## 五、多图参考（Multi-Ref）高清底图铁律（2026-12-29 实测沉淀）

用 Muse 跑 **12 秒多参一镜到底**（如「空镜首帧 + 蹲姿/中景 + 近景自拍/道具」）时，以下 4 条直接决定最终 2K 超分观感能不能拉满：

1. **全员 2K 等清底图律（木桶效应极强）**
   - 传给 Muse 的每一张参考图都必须是**原生 2K 清晰实拍图**（如 `1530×2720`）；**严禁为了省事混喂低分辨率或脸部打虚的四宫格全身裁图**。
   - **实测反例**：冰可乐 `v01` 第 2 张图误用了四宫格右下角 `880×1176` 且脸部高斯模糊的全身图，导致前半段蹲姿人脸高频锐度直接比吃桃暴跌 **32%**（`48.8` vs `71.3`）；用 Flow 0 积分补出一张 `1530×2720` 高清草地蹲姿可乐图替换后（`v02/v03`），蹲姿人脸锐度立刻回升并追平吃桃。
2. **绝不喂第三方陌生人参考图**
   - 复刻抖音/小红书爆款时，**只用文字拆解原片的运镜、节拍和构图**，绝不把原片陌生女生的人脸截图丢给 Flow 或 Muse（实测会直接把自家角色骨相拉偏为圆娃娃脸、肤色发黄）。
3. **道具前置去字、去异色美甲、锁初始物理态**
   - 玻璃瓶、杯具、书本等近景道具，务必先在 Flow（0 积分 2K）阶段基于自家清晰底图**原位替换成“无商标无字、自然裸甲手持、初始状态正确（如常温干透无霜）”的干净 2K 实拍图**，不要指望 Muse 自己擦掉网图商标或彩色美甲。
4. **人脸占画比例决定 720p→2K 观感上限**
   - Muse 原生仅输出 720p，同一分辨率下**人脸离镜头越近、像素占比越高，超分后越显锐利**；同时强日光下的细腻高光斑点（如草帽透光斑）会显著提升动态观看时的“心理清晰度”。远景/中景尽量压在 3 秒内，尽快摇入大近景特写。
5. **同机位多参必须锁死「地平线、远景地标、前景与景别」（防入画背景突变）**
   - 当图 1（空镜首帧）与图 2（人物入画蹲姿/站姿）共用同一固定机位时，**必须采用“先定图 2（人物在场 2K）→ 再基于图 2 原位抹除人物反推图 1（空镜）”的同源派生法**；
   - 若基于旧图 2 局部换道具（如把桃子换成可乐瓶）重出新图 2，**务必把新图 2 与图 1 并排核对地平线高度、远景树丛、前景草穗和云朵分布**——只要生图模型悄悄把机位拉远一步或重画了云层/地平线，Muse 在人物入画蹲下时就会强行把图 1 背景形变拉扯成图 2 背景（肉眼直接穿帮），而且机位拉远还会导致人物变小、720p 人脸像素减少从而显糊。
