---
name: google-flow-imagegen
description: 通过用户已登录的原 Chrome（chrome-devtools MCP）操作 Google Flow（https://flow.google.com/，Nano Banana 3）进行文生图、多参考图生图与 2K 原图下载回落。当用户明确要求使用 Google Flow、香蕉3、Nano Banana 3 或在浏览器中用 Flow 出图时触发；不替代 PRODUCTION_SOP.md 的默认生图路由，也不用于视频生成或绕过登录与验证码。
---

# Google Flow 浏览器生图（Nano Banana 3）

通过已连接的本机原 Chrome 操作 `https://flow.google.com/`，使用 `/image` 直出模式（跳过 Flow 对话 Agent，避免提示词被改写）完成单图或多参考图生图，并将 `2K` 原图按项目素材规范下载回落到当前短剧工作区。

> 本文档仅记录经 2026-12-18 实测验证的界面控件与行为。若后续 Flow 改版导致控件名称变化，先以实时 `take_snapshot` 为准，再更新本文件。

## 1. 适用范围与边界

- **路由边界**：按 `PRODUCTION_SOP.md`（2026-12-20 规则更新），**场景与道具的前期找感觉、概念探索优先使用本 Skill**；角色卡与人物标准图默认走 `libtv-cli`（`Seedream 5.5` / `Seedream 5.0 Pro`），除非用户当次另行明确指定用 Flow 试人物。不用于视频生成。
- **不做的事**：不用于视频节点创建/运行（视频必须走 `scripts/video-format-gate.py` 与 `libtv-cli`）；不绕过登录、订阅/付费墙、额度限制或人机验证（CAPTCHA），遇到即停下报告用户。
- **素材自包含（`AGENTS.md` §2.9）**：仅上传当前目标项目目录内的自有参考图，不得跨项目直接引用，也不得把第三方版权网图直接当作正式生产输入。
- **浏览器 Harness（`AGENTS.md` §2.10）**：只复用用户已打开、已登录的原 Chrome 与现有标签页；禁止 `new_page`、`close_page`、新建独立窗口/配置或静默改用内置空白 `browser` subagent。

## 2. 前置检查

### 2.1 工作区与 5 字段

按 `AGENTS.md` §1 与 §3.1 确认实际工作区（存在 `.env.local` 时先读取 `MATERIAL_CENTER_WORKSPACE`，默认 `workspace/`）。落盘前先明确五个字段：

- `materialType`：探索/试妆默认 `record.production`（未定稿不直接写入 `library/`）。
- `subject`：如 `CHAR-008`、`LOC-XXX` 或 `EP03-S34`。
- `targetDir`：默认 `workspace/<project-id>/生产记录/<主题>/<YYYYMMDD-任务-vNN>/`。
- `version`：`vNN`（永不覆盖旧版）。
- `storyBinding`：探索阶段写「无（未绑定，待确认）」；用户选定并明确授权转正后，才另行复制入 `library/` 并更新 `story-index.v1.json` / `asset-bindings.v1.json`。

### 2.2 核实原 Chrome（禁止先盲调 `list_pages`）

先通过操作系统只读确认原 Chrome 实例与远程调试入口（路径含空格，务必双引号包裹 `"$HOME/..."`）：

```sh
ps aux | grep -i "Google Chrome.app/Contents/MacOS/Google Chrome" | grep -v grep
ls -la "$HOME/Library/Application Support/Google/Chrome/DevToolsActivePort"
```

同时确认 `~/.gemini/config/mcp_config.json` 中 `chrome-devtools` 使用 `chrome-devtools-mcp@latest --autoConnect`。

- 若本次连接在原 Chrome 窗口弹出「要允许远程调试吗？」，按 `AGENTS.md` §2.10 授权直接点击「允许」继续。
- 核实无误后再调用 `chrome-devtools:list_pages`：
  - 已有 `flow.google.com` 标签页 → 直接复用。
  - 无相关标签页 → 选一个已有空白或可复用的旧标签页，调用 `navigate_page` 打开 `https://flow.google.com/`。
  - 若只看到 `about:blank`、临时配置或无法证明属于原窗口 → 立即停止并报告。
- **不要抢占焦点**：`click`、`fill`、`hover`、`press_key`、`upload_file`、`wait_for` 均支持直接传 `pageId` 在后台标签页执行，无需随意调用 `select_page`。

## 3. 账号与项目准备

1. 核对侧边栏已登录状态与订阅档位（如 `Ultra`）。未登录时停下请用户手动登录。
2. **不要触碰用户的无关历史项目**。
   - 新建项目：在首页 `Projects` 标签页点击 `New project`。
   - 复用项目：从 `Projects` 列表点击进入（直接用 URL 跳转已删/失效项目 UUID 会返回 `404?reason=project`）。
3. 切换到项目的 `All media` 视图（`/project/<uuid>`）。
4. **重命名项目（可选）**：`fill` 侧边栏 `textbox "Editable text"` 后，**必须**紧接着点击出现的 `button "Done"`。未点 `Done` 直接失焦或跳转会使项目名回退。
5. **严格串行操作**：Flow 为 SPA，焦点切换和渲染更新会迅速让 `uid` 失效。对同一页面的 `click` / `fill` / `press_key` / `hover` 必须串行调用，并优先传 `includeSnapshot: true` 获取最新 `uid`。

## 4. 开启 `/image` 直出模式与核对参数

1. 聚焦底部输入框（初始为 `"Describe your goal, @ to add media, / for direct prompting"`），执行 `press_key` 输入 `/`，选择 `/image`（`Direct generation · skips agent`），按 `Enter`。
2. 确认输入框变为 `"Describe the image"` 且下方出现 `Image` chip（后续连跑同一会话会保留该模式）。
3. 点击 `button "Settings trigger"` 打开单次生成设置面板（注意：其默认值可能与全局 `Agent settings` → `Image defaults` 不同，务必每次开新会话后核对）：
   - **Aspect ratio**：按项目 `PRODUCTION_RULES.md` 锁选择（如 `16:9`、`9:16`），不得猜测。
   - **Select model family**：选择 `🍌 Nano Banana 3`（实测同列表另含 `Nano Banana Pro Leaving Dec 22`、`Nano Banana 2 Lite`、`Nano Banana 2.1`）。
   - **Resolution**：`1k` 或 `2k`（默认推荐 `2k`；实测 16:9 导出原图为 `2720×1530` JPEG）。
   - **Thinking level**：`Low` / `Medium` / `High`（`Extra thorough`）。
   - **输出张数**：`x1` / `x2` / `x3` / `x4`。
4. **用 `innerText` 双检模型名**：无障碍树中 `Select model family` 与 `Settings trigger` 会用 `aria-label` 隐藏当前选中的模型文字，需调用 `evaluate_script` 核实：
   ```js
   (modelBtn, ratioBtn, triggerBtn) => ({
     model: modelBtn.innerText,
     ratio: ratioBtn.innerText,
     trigger: triggerBtn.innerText,
   })
   // 实测示例：trigger => "🍌 Nano Banana 3\ncrop_16_9\nx2"
   ```
5. **积分门禁**：切换完模型、分辨率与张数后，再次检查面板底部积分提示（如 Ultra 档 2K `x2` 实测显示 `Generating will use 0 credits`）。若显示消耗 `> 0 credits` 且当前未获明确消耗授权，停下汇报并等待用户确认，**禁止**点击 `Start generation`。
6. 再次点击 `Settings trigger` 关闭面板。

## 5. 上传与复用参考图

### 5.1 准备输入图

- 统一放入当前任务 `inputs/` 目录。
- 角色参考图优先裁出**单人高清正/半身图**（如从四宫格裁出单格），避免模型模仿多宫格排版。
- 若使用怪物/风格图仅借用材质或光影，在提示词中明确限定「只借用材质/色调/烟雾」，并显式排除不想要的物种部件（如鱼须、鱼鳍、鳞片）。

### 5.2 处理 `chrome-devtools-mcp` 路径限制

实测 `chrome-devtools-mcp` 在客户端未协商 MCP `roots` 且 `mcp_config.json` 未配置 `--workspace` 时，直接向 `upload_file`（以及带 `filePath` 的 `evaluate_script` / `take_screenshot`）传仓库路径会报错：

```text
Access denied: path ... is not within any of the configured workspace roots.
```

此时工具仅允许读写操作系统临时目录（`os.tmpdir()`，macOS 为 `$TMPDIR`）。

- **默认临时做法（不改宿主机配置）**：
  ```sh
  STAGE_DIR="$(mktemp -d "${TMPDIR%/}/flow-upload-XXXXXX")"
  cp "<项目目录>/inputs/"*.png "$STAGE_DIR/"
  ```
  使用 `$STAGE_DIR/...` 完成 `upload_file`，确认 Flow `All media` 中全部缩略图就绪后**立即删除**：
  ```sh
  rm -rf "$STAGE_DIR"
  ```
  不得将任何项目产物留在临时目录。
- **长期可选优化**：若用户希望直接从工作区上传，可由用户自行在 `~/.gemini/config/mcp_config.json` 的 `chrome-devtools` `args` 中追加 `--workspace=/Users/zhangboxuan/dev/demos/drama-material-center/workspace`（Agent 不得擅自修改宿主机配置）。

### 5.3 上传与按序挂载

1. 点击 `button "Add ingredients to the prompt box"`。
2. 对弹窗内的 `button "Upload media"` 调用 `upload_file`（`filePaths` 支持一次传 1 张或多张，上传后 Flow 会保留原文件名）。
3. 用 `wait_for` 等待 `Asset list` 中出现 `<文件名> Image`（无 `Uploading` 前缀），并确认 `All media` 网格内上传进度百分比消失、显示为缩略图。
4. **挂载顺序**：
   - `Asset list` 有多项时：先 `click` 目标 `option` 聚焦，再 `click` `button "Add to prompt"`（若仅剩 1 项且已自动预览，点击后会插入并关闭弹窗）。已插入的素材会暂时从列表隐藏。
   - 提示词若按序号指代（`first / second / third reference image`），插入后用 `evaluate_script` 检查各个 `button "Ingredient"` 内 `img.src` 尾部，确认与目标顺序一致。
5. **多轮快速复用（推荐）**：首条任务提交后（即使仍在渲染进度中），点击任务卡片上的 `button "Reuse prompt"` 即可一键按**原顺序**回填全部 `Ingredient` 与旧提示词；随后用 `fill` 替换为新提示词并点击 `Start generation`，无需重新上传或逐个添加。

## 6. 提交、等待与下载原图

1. 用 `fill` 将提示词填入 `textbox "Describe the image"`，确认 `button "Start generation"` 变为可用后点击。
2. **识别状态**：
   - **排队/思考**：侧边栏会话出现 `Working…`，输入框上方出现 `status "Thinking…"`，提交按钮变为 `button "Stop"`。
   - **生成中**：`All media` 顶部出现进度卡片（如 `"24%"` → `"99%"`），附带原文提示词与 `Reuse prompt`（此时即可用 `Reuse prompt` 排队下一组）。用 `wait_for` 或按需 `take_snapshot` 检查，**禁止**使用 shell `sleep`。
   - **完成**：百分比消失，变为 `image "Tile displaying a user's image"`（最新批次排在 `All media` 最前）。
   - **失败/拦截**：若提示安全过滤、生成失败或长时间停滞，停止重试并如实回报页面报错。
3. **下载 `2K` 原图（不要直接保存网格 `=s1600-rw` 缩略图）**：
   - 下载前先看一次 `ls -lt "$HOME/Downloads" | head -n 10` 记录基线。
   - **逐张**对目标 tile 调用 `hover`，点击浮现的 `button "Download"`。
   - 观察 toast `"Downloading your image…"` → `"Your image has been downloaded!"`，原图会保存到 `~/Downloads/<自动标题>_<8位hash>.jpg`。
   - 每下载一张立即 `cp` 到项目目标目录并赋予清晰版本名（如 `FLOW-NB3-T2a-v01.jpg`），避免多张同时下载混淆批次与序号。
   - 如需更高分辨率：`More options` → `Download` 子菜单还提供 `2K Original size (2K)`、`4K Upscaled`、`8K Upscaled`（默认悬停 `Download` 即为 `2K Original size`；4K/8K 放大前需另行核对积分与授权）。
4. 操作结束按 `Escape` 收起残留菜单，保留用户标签页，不关闭窗口。

## 7. 落盘验收与回告

1. 在任务目录保存 `prompts-vNN.json` 与 `manifest-vNN.json`，记录模型、分辨率、思考档位、张数、积分读数、提示词、输入参考图、原始下载名、像素尺寸、格式、字节数与 SHA-256。
2. 核对真实像素（`PIL` / `sips`）：实测 `2k` + `16:9` 输出为 `2720×1530` JPEG（RGB，无可见水印）。
3. **逐张使用 `read_file` 实际查看成图**，检查人脸一致性、场景一致性、体型比例、手部/肢体、是否误出多宫格/文字、有无水印或风格漂移。
4. 运行 `npm run audit:git-boundary`，确认新生成图全部处于 Git 忽略范围。
5. 回告时分开说明：5 字段、参数与积分、探索成图路径（未入 `library/`）、未改动索引项、肉眼质检结论与缺点，待用户选定后再推进转正或返修。

## 8. 常见问题速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `upload_file` 报 `not within any of the configured workspace roots` | MCP 客户端未协商 `roots` 且未配 `--workspace` | 暂存到 `mktemp -d "${TMPDIR%/}/flow-upload-XXXXXX"` 上传后立即删除，或请用户自行追加 `--workspace` |
| `take_snapshot` 过大被写入临时文件 | 渲染中卡片展开了整段长提示词 | 仅读取对应片段，或用 `python3` / `grep` 抽取 `uid` 与状态行 |
| 项目改名后恢复 `Dec XX - HH:MM` | `fill` 后未点击 `Done` 就失焦/跳转 | `fill` 后串行点击 `button "Done"` |
| `Select model family` 快照看不到模型名 | 控件用 `aria-label` 覆盖了显示文本 | 用 `evaluate_script` 读 `el.innerText` 核对 |
| 直接打开历史项目 URL 报 `404?reason=project` | 项目已删除或 ID 失效 | 回首页 `Projects` 列表点选真实存在的项目 |
| 并行点击/填充时报 `uid` 找不到或超时 | Flow SPA 局部重渲染导致 `uid` 失效 | 改为串行调用并附带 `includeSnapshot: true` |
