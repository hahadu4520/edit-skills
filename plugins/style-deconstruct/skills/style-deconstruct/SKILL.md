---
name: style-deconstruct
description: 「参考视频风格拆解器」（edit-skills 上游基础技能）：当用户上传或指定一条参考视频，要求拆解其剪辑风格、拉片分析、提取动效与镜头模板，或准备按参考视频风格复刻包装自己的口播/教程/解说视频时使用。严格产出「全局底座表 + 语义镜头拆解表（100%完整台词 + 素材来源构成 + motion-vocabulary 动效原语）+ style_pack.json」。
---

# 参考视频剪辑与动效风格拆解（`style-deconstruct`）

本技能是 `edit-skills` 的**上游生产底座**：把用户给的任意参考视频，精确拆解为**机器可复刻的双层结构化数据（`breakdown.json` + `style_pack.json`）**与**人可审阅的四层标准拆解报告（`.md`）**。

**核心禁令（任何 Agent 必须严格遵守）**：
- **严禁手敲自由格式的 Markdown 表格代替脚本渲染**！最终报告必须且只能由 `deconstruct.py render` 从通过校验的 `breakdown.json` 生成。
- **严禁把「物理换画面」直接当成「一个镜头」**！必须按下方「语义 + 画面闭环」4 条硬规则聚合成语义镜头。
- **严禁缩写、概括或用省略号截断台词**！每个镜头必须保留 100% 完整逐字台词。
- **严禁只看单张截帧猜测动效**！凡标记含 `MG动效` 的镜头，必须先跑 `inspect-mg` 抽逐秒序列图并用读图工具查看后，再从 [motion-vocabulary-spec.md](references/motion-vocabulary-spec.md) 白名单选原语填写。

`<SKILL>` 指本 `SKILL.md` 所在目录。统一入口：`python <SKILL>/scripts/deconstruct.py <子命令> ...`（脚本会自动寻找并切换至可用 `venv`）。

---

## 第 0 步：自检依赖（每次开始前必做）

运行 `bash <SKILL>/check.sh`（Windows：`powershell -ExecutionPolicy Bypass -File <SKILL>\check.ps1`）。
- 输出 `OK`：直接进入第 1 步。
- 缺依赖：**不要让用户手动装**，直接运行 `install.sh` / `install.ps1` 装好后再跑一次 `check` 确认。

---

## 四步硬门禁拆解流程（严禁跳步）

### 第 1 步：确定性物理提取（`prep`）

```bash
python <SKILL>/scripts/deconstruct.py prep <参考视频.mp4> <workdir>
```

脚本会自动完成三件事并写入 `<workdir>/atoms.json`：
1. **剥离录屏黑边与静态 UI**：利用多帧时域方差自动识别正片有效区域 `active_crop`（例如竖屏手机录下的 16:9 横版正片会自动裁去上下黑边与点赞栏）。
2. **词级时间戳转写与声音包络**：输出每句原文、字词秒数、语速（字/秒）及静音气口的响度变化（区分「BGM 推高间奏」与「骤停静音留白」）。
3. **排除字幕区的物理切刀与总览图**：输出 `raw_cuts[]` 与 `<workdir>/overview/overview_*.jpg`。

**Agent 动作**：用读图工具查看全部 `overview_*.jpg`，并阅读 `atoms.json` 中的 `utterances` 与 `audio_summary`。

---

### 第 2 步：按「语义 + 画面闭环」聚合成语义镜头并生成草稿（`scaffold`）

不要把 `atoms.json` 里的几百个物理切刀直接当镜头！对照台词与总览图，按以下 **4 条定界规则** 将全片切分为语义镜头（10 分钟视频通常收敛为 **20–35 镜**）：

1. **同质连切必合并**：同一句群/同一修辞目的下，连续多刀同类 B-roll（如开场 4 刀海岛风景、6 刀黑白历史战争画面）合并为 **1 个语义镜头**，将单刀切换写成镜内的频率规则（如 `同主题空镜轮播 4 刀，1.5–2s/刀`）。
2. **「口播↔素材」论点闭环必合并**：一个完整小论点内，主播起句 → 句中关键词穿插几刀新闻/实景或反应梗佐证 → 切回主播收句，合并为 **1 个复合夹心镜头**。
3. **跨镜持续图层必合并**：前景挂着同一个未消失的视觉组件（如跨 3 刀锁定的巨型标题字、跨多刀滚动的底部年份尺、围绕同一张指标小卡的连续推演），在语义未断时归入同一镜头单元。
4. **开新镜触发器**：当出现「叙事功能换挡」「全屏章节大标题卡」「>1.2s 音乐间奏留白」或「视觉体系整体切换（如进入全屏深色图解长推演）」时，切开为新镜头。

将切好的镜头边界写成 `<workdir>/shots_plan.json`（只需填 `[{"id": "S01", "t0": 0.0, "t1": 6.8, "semantic_role": "..."}, ...]`，确保首尾从 `0.0` 无缝接续到视频总长），然后运行：

```bash
python <SKILL>/scripts/deconstruct.py scaffold <workdir> <workdir>/shots_plan.json
```

`scaffold` 会自动把每个时间段内的 100% 原始逐字台词与气口留白切进 `<workdir>/breakdown.draft.json` 的 `verbatim_script` 中。Agent 后续只需修正 ASR 同音错字（如人名、专有名词），**严禁删减句子或加省略号**。

---

### 第 3 步：MG 动效逐秒抽帧核验（`inspect-mg`）与双层配置填写

1. **动效必检门禁**：凡是包含花字、标题卡、数据图表、标尺、分屏小窗或故障遮罩等 **MG 动效** 的镜头，**必须先逐个运行**：

   ```bash
   python <SKILL>/scripts/deconstruct.py inspect-mg <workdir> <镜号如S16> [--t0 起始秒 --t1 结束秒] --fps 1.5
   ```

   **并用读图工具打开生成的 `<workdir>/mg_inspect/<镜号>_seq.jpg` 逐帧观察**（看清元素是居中弹出再平移腾位、还是背景实时景深虚化、还是柱体分段 `scaleY` 生长），严禁只凭单张静态帧脑补动效！`validate` 会检查 `receipts.json`，没跑 `inspect-mg` 的镜头不允许标 `MG动效`。

2. **阅读动效词典并完成 `<workdir>/breakdown.json`**：
   先读 [references/motion-vocabulary-spec.md](references/motion-vocabulary-spec.md) 与 [schemas/breakdown.schema.json](schemas/breakdown.schema.json)，基于 `breakdown.draft.json` 补全 `<workdir>/breakdown.json`：
   - **第一层 `global`**：填清画幅、安全区、全局字幕（位置/字体/描边/跨刀不断句规则/进场原语）、进度条开关、实拍 vs 图卡色板、人像机位与跳切策略、语速与配乐闪避策略。
   - **第二层 `shots[]`**（每镜必填）：
     - `verbatim_script`：校对同音错字后的 **100% 完整台词**；
     - `asset_mix`：严格六选一（`纯口播` / `纯外部素材` / `口播 + 外部素材` / `口播 + MG动效` / `外部素材 + MG动效` / `口播 + 外部素材 + MG动效`），并与 `sources.{aroll, broll, mg_layer}` 严格对应；
     - `visual_flow` & `camera_and_transition`：写清镜内几刀怎么交替、切在句中关键词还是句末、用什么运镜与转场；
     - `mg_animations[]`：无动效写 `[]`；有动效则逐个元素填 `target`、`phase`、白名单内的 `primitive`、绑定的 `rule_id`、`trigger_cue`（第几秒哪个词触发）与 `recipe`（确定性 GSAP/Transform 参数，禁补间 `width/height/top/left`）。
   - **配方聚类 `patterns[]`**：将全片语义镜头按编排同构性归并为 `5–8` 种标准镜头配方 `P1..Pn`，并**为每种含外部素材的配方写明 `fallback_when_no_broll`**（当普通用户手头只有一条口播原片、没有新闻/实景素材时的自动降级包装方案）。

---

### 第 4 步：硬规则校验与四层报告导出（`validate` → `render`）

```bash
python <SKILL>/scripts/deconstruct.py validate <workdir>/breakdown.json --workdir <workdir>
python <SKILL>/scripts/deconstruct.py render   <workdir>/breakdown.json --workdir <workdir> --out <输出报告路径.md>
```

- 如果 `validate` 报错，按报错提示逐条修复 `breakdown.json` 后重跑，直到打印 `✅ OK`。
- `render` 会自动截取每镜的 `[起 → 承 → 合]` 三联帧，输出：
  1. **四层标准拆解报告 `.md`**（全局属性表 → 全台词/素材源/动效原语分镜表 → 全片素材筹备统计 → 本片动效原语字典与标准配方表）；
  2. **`<workdir>/style_pack.json`**：可直接交给 `edit-skills` 下游剪辑技能或通用包装引擎去包装用户自己的视频。

---

## 与 `edit-skills` 其他技能的协同关系

1. **上游提取 → 下游路由**：
   - 若拆出的 `style_pack.json` 命中已有成熟预置风格（如竖屏全屏口播花字清单 → `koubo-edit`；16:9 左课件录屏+右小窗+顶部进度条 → `course-landscape-edit`；9:16 节拍快切 → `vlog-beat-edit`），可直接把配置映射过去走预置高速管线。
   - 若属于全新风格（如知识解说素材流、商业人物访谈等），直接按 `patterns[]` 把用户新文案切意群对位排成逐镜表，MG 层按 `motion_primitives` 调用动效生成能力（如 `hyperframes-animation` / `create-motion-graphics` 或 `shared/templates/engine.py`）合成出片，送入 `shared/review/review.py` 审片台精调。
2. **新风格沉淀**：经用户实测满意的 `breakdown.json` + `style_pack.json`，可直接沉淀为 `edit-skills/styles/<style_id>.json` 与新的 `plugins/<style_id>-edit` 插件。

---

## 第二阶段：用归纳出的风格为用户新口播原片策划「标准两层分镜表」（代码铁闸约束）

当用户完成参考视频拆解并获得 `<参考workdir>/style.json` 后，继续上传**自己的口播原片（或字幕/文稿）**要求按该风格策划新片分镜表时，**严禁靠自然语言自由手敲 Markdown 分镜表**！必须执行以下四步代码门禁：

```bash
# 1. 转写用户口播原片 100% 逐字稿，结合 style.json 生成焊死第一层全局表的填空草稿
python <SKILL>/scripts/deconstruct.py plan-scaffold <用户口播原片_或_字幕> <参考workdir>/style.json <新片workdir>

# 2. 若包含动态实景视频 (.mp4)，抽双帧核验运动差与画面对题性（严禁拿静态图缩放充当实物！）
python <SKILL>/scripts/deconstruct.py inspect-broll <新片workdir> --dir <新片workdir>/videos

# 3. 完善 <新片workdir>/plan.json（拆出 ≤5.5s 的动态子切刀 sub_cuts），并先把每镜关键帧真实渲染至 keyframes/*.jpg，跑五道门禁验货
python <SKILL>/scripts/deconstruct.py plan-validate <新片workdir>/plan.json --workdir <新片workdir>

# 4. 校验绿灯后，由程序确定性印出带实渲关键帧的标准两层 Markdown 分镜表
python <SKILL>/scripts/deconstruct.py plan-render   <新片workdir>/plan.json --workdir <新片workdir> --out <新片workdir>/新片分镜策划表.md
```

这套机制确保在 **豆包工作、Codex、Claude Code、Antigravity、Cursor** 等所有本地 Agent 中产出的新片分镜表 **100% 结构统一、零漏词、必带实渲关键帧、自动拦截单侧粗边框与 PPT 长死镜**。
