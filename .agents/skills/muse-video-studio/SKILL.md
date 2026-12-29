---
name: muse-video-studio
description: Meta Muse（https://muse.ai/）超写实真人感视频创作与闭环交付工作流。覆盖前期底图与真实日常妆门禁（配合 google-flow-imagegen）、六段式防串台提示词、不完美手机/实拍光学预设、Muse 生成实操与边界规避、抽帧听音双检、对接 video-super-resolution（含 smpte170m 转 bt709）与 jianying-editor 的后期交接，以及案例库持续沉淀。当用户要使用 Muse 生成真人感短片、角色宣发/抖音小视频、优化 Muse 写实度与妆容、或沉淀 Muse 提示词实验案例时使用；不替代 PRODUCTION_SOP.md 规定的正式短剧正片 LibTV 生产流。
---

# Muse Video Studio — 超写实真人感视频实战工作流

面向 Meta Muse（`https://muse.ai/`）的端到端实战闭环：**底图与妆造门禁 → 六段式提示词 → 生成执行 → 抽帧听音双检 → 后期超分/剪辑交接 → 案例沉淀**。核心目标是击穿“AI 瓷娃娃 / 完美大片滤镜”破绽，稳定产出接近真人手机实拍与生活流短片的质感。

## 适用边界与项目规范

- **适用场景**：角色宣发试片、抖音/小红书真人感 10–30 秒短片、生活流氛围镜头、Muse 提示词与写实度 A/B 实验。
- **不替代正式正片管线**：短剧正片分镜与视频生产仍按 `PRODUCTION_SOP.md`、`ai-director`、`libtv-cli` 与 `scripts/video-format-gate.py` 执行。
- **落盘位置（`AGENTS.md` §3.1）**：所有 Muse 实验与宣发中间素材属 `record.production`，默认落入 `workspace/<project-id>/生产记录/<主题>/<YYYYMMDD-任务-vNN>/`（五字段登记，不直接覆盖 `library/` 正式资产）；最终宣发成片可交付到 `workspace/<project-id>/交付包/宣发/<主题>-vNN/`。
- **浏览器 Harness（`AGENTS.md` §2.10）**：如需通过浏览器操作 `https://muse.ai/`，只连接用户已登录的原 Chrome 并复用现有标签页；禁止新建浏览器/窗口/标签页或静默切到空白会话。

## 五步闭环工作流（按需读取模块）

1. **底图与真实妆造门禁（决定 70% 上限）**
   - 先读 [realism-and-makeup.md](references/realism-and-makeup.md) 与 [keyframe-gate.md](references/keyframe-gate.md)。
   - 严禁把“素颜平滑瓷娃图”直接丢给 Muse 期待变真人；底图未过门禁时，先用 `google-flow-imagegen`（Nano Banana 3 · 2K）补一张带**真实日常妆、皮肤微纹理、不完美生活光影**的新首帧。
   - **多参全员 2K 等清铁律**：做 12s 多参一镜到底时，每一张参考图都必须是原生 2K 清晰实拍图（**严禁混入低分或脸部高斯模糊的四宫格全身裁图，也严禁喂第三方陌生人参考图**）；道具须先在 Flow 洗成无标无字与正确初始物理态。
   - 上传前把所有参考图复制为**纯 ASCII 文件名**（中文文件名易被上游拒绝）。
2. **撰写六段式提示词**
   - 读 [prompt-template.md](references/prompt-template.md) 选用对应场景模板（竖屏夜景自拍 / 物理触碰光影突变 / 多镜叙事 / 短台词避险 / **12s 多参一镜到底与定向特效防糊**）。
   - 强制包含：**防历史会话串台声明**、**真实妆容与皮肤颗粒词**（禁用 `porcelain skin`）、**不完美光学与硬光投影**、**0–12s 物理微动作节拍（控动作密度、特效短促不挡脸）**、**`NO BGM` 开关**（如需后期铺抖音原曲）、**独立硬禁令区**；单段生成实发文本**严格控在 `≤ 3500` 字符**（避开 `media.generate_single_video` 的 4000 字符硬上限）。
   - 先将定稿提示词与关键取舍发给用户确认，再执行或交由用户一键生成。
3. **Muse 生成与风控执行**
   - 单条严格控制在 **10–12 秒**；长片按节拍拆多段，跨段逐字复用人物/造型描述。
   - Web UI 实操避坑（React 输入框 `fill` 后补敲 `Space`、`wss://hatch.metaaivm.com` 代理断连即停并交包）见 [prompt-template.md](references/prompt-template.md)。
4. **本地抽帧 + 听音双检（未看未听绝不说没问题）**
   - 下载原片后先落盘，再按 [postprod-handoff.md](references/postprod-handoff.md) 用 `ffprobe` + 12 帧接触表 + 特写帧 + 音频轨道实查。
   - 分开报告**技术完整性**与**真人感/穿帮判定**（妆容肤质、特征点如泪痣、手指、背景汉字乱码、是否偷加 BGM）。
5. **后期交接与案例沉淀**
   - 如需超分或剪辑，按 [postprod-handoff.md](references/postprod-handoff.md) 交接给 `video-super-resolution`（必做 `smpte170m → bt709` 矩阵转换）与 `jianying-editor`（避开 `KFTypeAlpha` 裁剪黑屏坑）。
   - 无论成败，把本次提示词要点、偏差与教训沉淀为一张案例卡写入 [cases/INDEX.md](references/cases/INDEX.md) 对应的年度/项目案例文档中。

## 不可妥协铁律

1. **不虚报能力边界**：Muse 不保证 100% 绝对锁脸（大角度转身/远景易漂），中文长台词口型联动有限，近景汉字标牌大概率乱码；动手前先说清边界。
2. **绝不拿超分冒充写实优化**：Apple VideoToolbox 2× 超分只忠实提升清晰度，无法把 AI 塑料脸洗成真人；真实感必须在底图与提示词阶段解决。
3. **无实测不宣称可用**：每条生成视频必须实际抽帧目检、实际试听音频；未验收或有盲区的项必须明说，交用户终验。
4. **仓库边界绝对洁净**：`.agents/skills/muse-video-studio/` 内只存纯文本规则与案例卡，严禁放入任何视频、图片、音频或工作区私有文件；更新本技能后跑 `npm run audit:git-boundary`。

## 输出契约

每次任务结束时按以下四块简洁回告：
- **落盘清单**：五字段信息与 `file://` 链接（输入底图、定稿提示词、原片、可选超分/剪映成片）。
- **双检结论**：抽帧目检 + 原声试听结果（哪些吃进了提示词、哪些地方破功或需返修）。
- **需用户终验项**：如动态流畅度、口型自然度、音色匹配与发布观感。
- **案例更新**：本次是否已沉淀至 `references/cases/`（或建议沉淀哪条新规律）。
