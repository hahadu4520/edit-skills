# hahadu 剪辑技能合集（edit-skills）

让 Claude Code、Codex 等 AI Agent 按固定风格帮你剪视频。每种剪辑风格是一个独立的技能，想用哪个装哪个。装好后**重启一次 Claude Code**，然后直接给它视频开剪：第一次用时它会自己检查并装好 ffmpeg、Python 环境和模型（约 5–15 分钟），不用你手动装依赖。

**先看 [剪辑维度配置表](DIMENSIONS.md)**：它把一条剪辑拆成 14 个维度（排版、镜头、运镜、转场、字幕、配乐卡点……），列出每个维度能改什么、怎么改。下面每个风格都是这张表里的一组取值，审片时也按维度定点修改。

## 包含哪些风格

| 风格 | 插件名 | 适合什么视频 | 出什么 |
|---|---|---|---|
| 参考视频拆解与新片策划器（上游底座） | `style-deconstruct` | 上传参考视频拆风格 + 上传自己口播片排标准分镜 | 四层拆解报告 + 标准风格单 `style.json` + 经五道代码门禁校验的**带实渲关键帧两层新片分镜表** |
| 深度商业/财经解说剪辑 | `financial-explainer-edit` | 商业拆解、宏观财经、深度科普（小Lin说 × Bloomberg 混剪风） | 16:9 浅色冷铂 3D 实盘沙盘 + `30fps` 真动态实景混剪（`3s/刀`）+ 报刊研报原件荧光笔划线 + BGM 反转急停 |
| 朴素版口播 | `koubo-edit` | 真人口播，想快速出一条干净的成片 | 粗剪去停顿口误、整条字幕（可中英双语）、花字和编号清单、限流词哔声打码、3 版 3:4 封面 |
| 像素风剪辑 | `pixel-edit` | 讲概念的口播，想加有记忆点的画面 | 星露谷式像素 B-roll、像素 Agent 界面卡片、3:4 竖版 + 16:9 双语横版、各平台封面 |
| 横版课程剪辑 | `course-landscape-edit` | 讲课、教程，带操作录屏和提示词 | 16:9 课程视频：左课件/录屏/动效卡 + 右人像小窗、开场效果对比、顶部章节进度条、中英双语字幕 |
| vlog 卡点剪辑（△ 试用） | `vlog-beat-edit` | 旅行、日常的手机素材，想要 ins 感快剪开头 | 9:16 vlog 开头：钩子停在前奏、落点后每半拍硬切、细衬线英文大标题（可字在人后）、原片色调；配乐现场合成或用你的歌测节拍。另有「城市电影感」模板：按素材之间的关系排一座城市的风景人文；「拼贴清单开场」模板：团建、朋友出游，定格拼贴 + 地点清单快闪 + 致谢卡 |
| 竖版实操教程 | `tutorial-portrait-edit` | 软件操作、AI 工具教程，沿用 Vlog＋Agent 第六版风格 | 3:4 视频、真实录屏、下方满宽人像两侧虚化、右下圆窗、双语字幕和蓝色步骤标签 |
| 动效口播拆解剪辑 | `motion-koubo-edit` | AI/商业案例拆解、爆款复盘与方法论口播 | 3:4 深灰网格桌面 × 暖白纯中文纸艺卡 + RVM 人像后置大字 + 9 块跨风格 L2 积木 + 一镜一文件增量渲染 + L3 统一 SRT 双语字幕 |
| 3D 人像创意特效 | `festive-3d-vfx` | 任意真人口播/出镜视频叠加 3D 节日或创意特效（支持换皮扩展） | RVM 全分辨率人像分层 + 4 大 3D 特效（手心道具弹开 / 肩线 3D 前后环绕 / 正面载具沿雪道滑行+头饰 / 高空俯瞰定格微笑飞行），内置圣诞主题包 |

每个风格的样片截图和详细说明，见各自目录里的 README：[style-deconstruct](plugins/style-deconstruct/skills/style-deconstruct/README.md) · [financial-explainer-edit](plugins/financial-explainer-edit/skills/financial-explainer-edit/README.md) · [koubo-edit](plugins/koubo-edit/skills/koubo-edit/README.md) · [pixel-edit](plugins/pixel-edit/skills/pixel-edit/README.md) · [course-landscape-edit](plugins/course-landscape-edit/skills/course-landscape-edit/README.md) · [vlog-beat-edit](plugins/vlog-beat-edit/skills/vlog-beat-edit/README.md) · [tutorial-portrait-edit](plugins/tutorial-portrait-edit/skills/tutorial-portrait-edit/README.md)。

## 安装

### Claude Code

```
/plugin marketplace add hahadu4520/edit-skills
/plugin install course-landscape-edit@hahadu-edit-skills
```

把 `course-landscape-edit` 换成上表里的插件名，就是装别的风格；要几个就装几个。

更新：`/plugin marketplace update hahadu-edit-skills`。

### Codex、Cursor 等其他 Agent

macOS / Linux：

```bash
git clone https://github.com/hahadu4520/edit-skills.git ~/.edit-skills && bash ~/.edit-skills/install.sh koubo-edit
```

Windows（PowerShell，需要先装好 Git）：

```powershell
git clone https://github.com/hahadu4520/edit-skills.git "$HOME\.edit-skills"; powershell -ExecutionPolicy Bypass -File "$HOME\.edit-skills\install.ps1" koubo-edit
```

把最后的 `koubo-edit` 换成上表里的其他插件名（`pixel-edit`、`course-landscape-edit`、`vlog-beat-edit`）就是装对应风格；要几个就各跑一次。不带风格名运行 `install.sh` 会列出所有可装的风格。之前从 koubo-edit 旧仓库装过的不用重装，旧仓库照常能用和更新。

更新：`cd ~/.edit-skills && git pull`。

## 提示缺少依赖怎么办

对 Agent 说“运行技能目录里的 check.sh 检查依赖，缺什么就运行 install.sh 装好”。也可以自己在终端运行：

```bash
bash ~/.edit-skills/plugins/koubo-edit/skills/koubo-edit/check.sh     # 只检查，1 秒
bash ~/.edit-skills/plugins/koubo-edit/skills/koubo-edit/install.sh   # 安装缺的
```

（其他风格把路径里的两处 `koubo-edit` 换成对应插件名；Windows 用同目录的 `check.ps1` / `install.ps1`。）还是装不上，把 install 的报错截图发给作者。

## 仓库结构

```
.claude-plugin/marketplace.json        插件市场清单，每个风格在这里登记一行
plugins/
  style-deconstruct/                   参考视频拆解与新片两层分镜策划器（上游底座）
  financial-explainer-edit/            深度商业/财经解说剪辑（浅色冷铂+动态实景混剪）
  koubo-edit/                          朴素版口播
  pixel-edit/                          像素风剪辑
  course-landscape-edit/               横版课程剪辑
  vlog-beat-edit/                      vlog 卡点剪辑
  tutorial-portrait-edit/              竖版实操教程
    .claude-plugin/plugin.json         插件信息
    hooks/hooks.json                   每次打开 Claude Code 时自检依赖，缺了就提醒 Agent 先安装
    skills/<插件名>/
      style.json                       本风格机器可读参数单（v2.0，收口全部全局维度与防 AI 门禁阈值）
      SKILL.md                         给 Agent 的操作手册（第 0 步是自检依赖）
      AGENTS.md / README.md            给其他 Agent（Codex / 豆包工作 / Cursor）的入口 / 给人看的说明
      check.sh / install.sh            依赖自检 / 一键安装（Windows 是 .ps1）
      scripts/                         样板片的完整剪辑工程，新片照着改
      fonts/  examples/                字体 / 样板片的时间轴和截图
DIMENSIONS.md                          剪辑维度配置表：所有风格和审片台的总表
shared/                                各插件共用的核心正本（运行 python3 shared/sync.py 自动分发到各插件）：
  plan/                                全风格统一双层分镜策划与 Anti-AI 代码门禁（plan.py / anti_ai_lint.py）
  templates/                           公共非对称版式模板库（shots/、sequences/）与渲染器 engine.py
  motion/                              L0-L2 动效积木基础引擎（primitives.js 原语库 + render_block.py）
  vfx3d/                               跨风格 3D 人像特效底座（RVM 自动人体锚点 + 4 大可换皮 3D 特效 render_vfx.py）
  broll/  music/  review/              30fps 动态视频帧预解组件、配乐卡点与急停混音、多轨审片台
templates/blocks/                      L2 跨风格动效积木库（roster-spotlight / metric-ticket-shift / node-flow-graph）
tools/ref-ingest/                      参考视频拆解与积木入库工具（自动裁黑边 + 高密抽帧 + 左右对比台）
install.sh / install.ps1               非 Claude Code 的安装脚本：install.sh <插件名>
```

每个风格的目录结构相同，都是 `plugins/<插件名>/skills/<插件名>/` 下放 SKILL.md、脚本和依赖脚本。

加新风格：复制一个 `plugins/<风格>/` 目录，改 SKILL.md、plugin.json 和 check.sh 里要检查的依赖，在 marketplace.json 里加一行，README 的「包含哪些风格」表格和仓库结构各加一行，DIMENSIONS.md 的「风格组合」表加一列。**每个风格都必须带 check + install，SKILL.md 第 0 步先自检、缺了由 Agent 自己装**，不能把装依赖留给用户。

## 版权

代码 MIT。字体按各自的 SIL Open Font License。样板里的棕色小熊是 hahadu 的频道形象，请在你的视频里换成自己的。
