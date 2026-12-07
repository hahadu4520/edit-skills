# shared/motion（L0–L3 动效积木基础引擎）

与 `shared/templates/`（版式模板引擎）、`shared/music/`、`shared/review/` 平级，是 `edit-skills` 用来承载**“参考视频拆解 → 跨风格动效积木复用”**的基础组件层：

- **L0 · 视觉皮肤与舞台**：读取仓库根目录 `styles/<风格>.json` 里的 `motion` 与 `tokens`（如 `styles/pixel.json` 的 `pixel_bevel_6px`、`styles/koubo.json` 的 `newcut_editorial`）。
- **L1 · 底层动效原语**：[`primitives.js`](primitives.js)（弹簧/缓动曲线、6px 立体倒角像素框、5×7 点阵像素字模、四角瞄准框等）。
- **L2 · 语义动效积木**：存放在根目录 [`templates/blocks/`](../../templates/blocks/README.md)，按 `styles/<风格>.json` 中的 `templates.blocks` 开关（`✓` / `△`）按需分发。
- **L3 · 串排与总装**：[`render_block.py`](render_block.py) 把 `(block_id + style.json + props)` 确定性逐帧渲染成 MP4，供各风格插件剪辑或 `templates/sequences/` 直接合成。

## 快速使用

```bash
# 查看所有可用 L2 积木
python3 shared/motion/render_block.py --list

# 按指定风格皮肤把积木渲染成 MP4
python3 shared/motion/render_block.py --block metric-ticket-shift --style pixel --out /tmp/ticket.mp4
```

改了正本后运行 `bash shared/sync.sh` 自动同步到所有开放了 `templates.blocks` 的风格插件。
