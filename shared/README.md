# shared（跨插件共用核心正本）

各剪辑插件共用的引擎、模板和校验器正本统一维护在此目录。由于单个插件安装时只拷贝各自 `plugins/<插件名>/` 目录，修改此处任何正本后请运行：

```bash
python3 shared/sync.py
```

脚本会自动按各插件 `style.json` 的配置把对应模块打包进 `plugins/*/skills/*/scripts/`。

| 目录 | 职责 | 分发范围 |
|---|---|---|
| `plan/` | 统一双层分镜策划与五道 Anti-AI/Anti-PPT 代码门禁（`plan.py`、`anti_ai_lint.py`、`plan.schema.json`、`style.schema.json`） | 全部插件 |
| `templates/` | 公共非对称结构模板库（`shots/`、`sequences/`）与通用版式渲染器 `engine.py` | 按各插件 `style.json` 勾选清单按需分发 |
| `motion/` | L0–L2 动效积木基础引擎（`primitives.js` L1 原语库 + `render_block.py` 渲染器）：按各插件 `style.json` 皮肤渲染 `templates/blocks/` 里的动效积木 | 按各插件 `style.json` 中 `templates.blocks` 清单按需分发 |
| `broll/` | `30fps` 动态实景视频无掉帧序列预解工具 `unpack_videos.py` | `financial-explainer-edit`、`vlog-beat-edit` |
| `music/` | 免版权配乐合成 `beatgen.py`、节拍检测 `beats.py` | `vlog-beat-edit` |
| `review/` | 浏览器多轨审片台 `review.py` + `page.html`（原生支持 `plan.json` 与既有工程格式） | 全部下游剪辑插件 |
