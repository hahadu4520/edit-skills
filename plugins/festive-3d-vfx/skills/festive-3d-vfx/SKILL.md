---
name: festive-3d-vfx
description: 3D 人像创意特效引擎（RVM 逐帧抠像分层 × 可换皮 3D 主题包）：当用户想给任意真人口播/出镜视频片段叠加 3D 节日或创意特效（如手心 3D 礼盒弹开、肩线 3D 麋鹿前后轨道环绕、坐进正面空座雪橇顺雪道滑行并戴圣诞帽、高空俯瞰圣诞小镇定格微笑飞行，或替换成新年/魔法等自定义主题）时使用。输出标准化无音轨 MP4（自动适配画幅/帧率、预留底部 14% 字幕安全区），可直接拼入 edit-skills 任意剪辑主时间线或导出 GIF。
---

# 3D 人像创意特效插件（`festive-3d-vfx`）

本插件基于 `edit-skills` 公共底座 [`scripts/vfx3d/`](scripts/vfx3d/README.md) 构建，完全采用开源本地 Python 管线（`ffmpeg` + `onnxruntime` + `RVM MobileNetV3` + `OpenCV/Pillow/SciPy`），兼容 Claude Code、Codex、Cursor、Gemini CLI 与 Antigravity。

## 第 0 步：自检依赖（每次开始前必做）
- Windows：`powershell -ExecutionPolicy Bypass -File <SKILL>\check.ps1`
- macOS / Linux：`bash <SKILL>/check.sh`
若提示 `MISSING`，运行同目录的 `install.ps1` / `install.sh` 自动安装 Python 依赖并下载 `rvm_mobilenetv3_fp32.onnx` 模型（约 14MB）。

---

## 内置 4 大标准 3D 特效（`--effect`）

| 特效 ID | 视觉效果与人体锚点 | 默认圣诞主题（`--theme christmas`） | 推荐时长 |
| :--- | :--- | :--- | :---: |
| `prop_burst` | 自动追踪下右/下左手部区域，3D 道具弹性弹开 + 金光星尘迸发 | 3D 红金圣诞礼盒弹开 | `2.5–3.5s` |
| `orbit_3d` | RVM 逐帧人像作为中间层，自动测算肩线高度，4 对象真 3D 前后轨道环绕 | 4 只 3D 麋鹿环绕 + 金光带 | `2.8–4.0s` |
| `vehicle_road` | 正面朝向空座 3D 载具沿实景道路由远及近顺坡滑下，自动贴合头顶 3D 头饰 | 正面空座红金雪橇 + 头顶 3D 圣诞帽 | `4.5–6.0s` |
| `vehicle_sky` | 高空俯瞰微缩全景，定格最灿烂微笑帧驾驶飞行 + 穿云 + 金色星尘彗尾 | 极光月夜圣诞小镇高空飞行（结束后可切回口播） | `6.0–8.0s` |

---

## 标准渲染命令

查看当前可用特效与主题包：
```bash
python <SKILL>/scripts/vfx3d/render_vfx.py --list
```

对任意新口播视频一键渲染（自动读取输入视频的分辨率与帧率，也可通过 `--width/--height/--fps/--frames` 强制对齐主时间线）：
```bash
# 1. 手部 3D 礼盒弹开
python <SKILL>/scripts/vfx3d/render_vfx.py \
  --effect prop_burst --theme christmas \
  --input "<原片.mp4>" --start 0.0 --duration 2.67 \
  --out "<workdir>/renders/N01.mp4" --qa-strip "<workdir>/renders/_qa_N01.jpg"

# 2. 肩线 3D 麋鹿前后景环绕
python <SKILL>/scripts/vfx3d/render_vfx.py \
  --effect orbit_3d --theme christmas \
  --input "<原片.mp4>" --start 2.67 --duration 2.90 \
  --out "<workdir>/renders/N02.mp4" --qa-strip "<workdir>/renders/_qa_N02.jpg"

# 3. 雪道正面空座雪橇滑行 + 头顶圣诞帽
python <SKILL>/scripts/vfx3d/render_vfx.py \
  --effect vehicle_road --theme christmas \
  --input "<原片.mp4>" --start 5.57 --duration 4.57 \
  --out "<workdir>/renders/N03.mp4" --qa-strip "<workdir>/renders/_qa_N03.jpg"

# 4. 高空俯瞰小镇定格微笑飞行（7 秒扩展版）
python <SKILL>/scripts/vfx3d/render_vfx.py \
  --effect vehicle_sky --theme christmas \
  --input "<原片.mp4>" --start 5.57 --duration 7.00 --freeze-at 3.7 \
  --out "<workdir>/renders/N03_sky.mp4" --qa-strip "<workdir>/renders/_qa_N03_sky.jpg"
```

---

## 视觉质检铁律（出片后必查）
1. **必看 6 帧质检条带**（`--qa-strip`）：确认人像发丝无闪烁、头饰戴在头顶发际线（不遮额头眉眼）、载具车头朝向与道路/航线物理一致、底部 14% 字幕安全区无遮挡。
2. **与 `edit-skills` 主时间线无缝拼接**：所有输出均为恒定帧率 `libx264 -crf 17 -pix_fmt yuv420p -an`，可直接交由 `motion-koubo-edit` / `koubo-edit` 的 L3 总装器拼接并统一烧录双语 SRT 字幕。

## 如何扩展自定义主题（新年 / 魔法 / 品牌换皮）
复制 `themes/christmas/` 为 `themes/<new_theme>/`，替换对应透明 PNG 与背景 JPG，修改 `theme.json` 中的文件名与轨道点位，传入 `--theme <new_theme>`（或直接传主题目录绝对路径）即可零代码复用全部 4 大 3D 特效。
