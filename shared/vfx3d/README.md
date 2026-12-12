# shared/vfx3d（跨风格 3D 人像特效渲染引擎）

与 `shared/motion/`（HTML/Canvas 动效积木引擎）、`shared/templates/`、`shared/music/` 平级，是 `edit-skills` 用来承载**“RVM 全分辨率人像分层 + 3D 立体道具/载具/粒子特效”**的通用底座。

## 核心设计（结构 × 主题解耦）
- **分辨率与原片无关**：自动用 `ffprobe` 读取任意输入视频的宽高与帧率（兼容 3:4、9:16、16:9），所有特效尺寸按画幅比例缩放，并自动预留底部 14% 字幕安全区。
- **人体锚点自动检测**：基于 `rvm_mobilenetv3_fp32.onnx` 逐帧人像 `alpha` 轮廓，自动测算新视频中的**头顶帽位**、**肩线高度与环绕半径**、**手部跟随区域**，换任意人物口播原片都能开箱即用。
- **数据驱动换皮（Theme Pack）**：每种节日/创意主题只需一个 `theme.json` + 透明 3D PNG/背景 JPG（如圣诞主题、新年灯笼/财神主题、魔法主题），无需改动渲染代码。

## 内置 4 大标准 3D 人像特效

| 特效 ID (`--effect`) | 视觉效果 | 默认圣诞主题映射 |
| --- | --- | --- |
| `prop_burst` | 手部区域 3D 道具弹性弹开 + 金光星尘迸发 | 3D 红金圣诞礼盒弹开 |
| `orbit_3d` | RVM 人像置中 + 4 个 3D 物件沿肩线真 3D 前后轨道环绕 | 4 只 3D 麋鹿前后景环绕 + 金光带 |
| `vehicle_road` | 正面载具沿实景雪道由远及近顺坡滑下 + 自动戴 3D 头饰 | 空座红金雪橇 + 头顶 3D 圣诞帽 |
| `vehicle_sky` | 高空俯瞰全景 + 定格灿烂微笑驾驶飞行 + 穿云星尘彗尾 | 高空极光圣诞小镇空中雪橇飞行 |

## 统一 CLI 用法

```bash
# 查看可用特效与主题
python shared/vfx3d/render_vfx.py --list

# 给任意视频片段加 3D 特效（输出标准无音轨 MP4 + 6 帧动作质检图）
python shared/vfx3d/render_vfx.py \
  --effect orbit_3d --theme christmas \
  --input my_video.mp4 --start 2.7 --duration 2.9 \
  --out renders/N02.mp4 --qa-strip renders/_qa_N02.jpg
```

修改正本后运行 `python shared/sync.py` 自动同步至 `festive-3d-vfx` 及所有声明启用 `vfx3d` 的风格插件。
