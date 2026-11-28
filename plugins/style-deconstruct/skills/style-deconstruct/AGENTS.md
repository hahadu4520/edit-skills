# AGENTS.md

本目录是 `style-deconstruct`（参考视频剪辑与动效风格拆解器）技能，Claude Code、Codex、Cursor、Gemini CLI、Antigravity 等任何编程 Agent 均可直接调用。

- **完整流程与硬性约束**：见 [SKILL.md](SKILL.md)。当用户给出一条参考视频要求拆解剪辑风格、拉片、提取动效或复刻包装时，必须先完整阅读 `SKILL.md`、[references/motion-vocabulary-spec.md](references/motion-vocabulary-spec.md) 与 [schemas/breakdown.schema.json](schemas/breakdown.schema.json)。
- **禁止手写表格**：必须依次运行 `python scripts/deconstruct.py` 的 `prep` → `scaffold` → `inspect-mg` → `validate` → `render` 四步门禁生成标准四层拆解报告与 `style_pack.json`。
- **依赖自检**：开始前先运行 `bash check.sh`（Windows 运行 `powershell -ExecutionPolicy Bypass -File check.ps1`），缺依赖时直接运行 `install.sh` / `install.ps1` 自动装齐。
