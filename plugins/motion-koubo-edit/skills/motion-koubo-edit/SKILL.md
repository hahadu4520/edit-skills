---
name: motion-koubo-edit
description: 动效口播拆解剪辑（3:4 深灰网格 × 暖白纸艺卡 × RVM 人像后置 × 9 块 L2 积木 + 一镜一文件增量渲染）
---

# 动效口播拆解剪辑（`motion-koubo-edit`）操作手册

## 第 0 步：自检依赖
先运行技能目录下的 `check.ps1`（Windows）或 `check.sh`（macOS/Linux），缺什么直接运行对应的 `install` 脚本补齐，不把装依赖留给用户。

## 核心工程铁律（杜绝卡顿、返工与字幕漂移）

1. **一镜一文件（Per-Shot Isolation），严禁多镜单体巨型脚本**
   - 严禁创建 `render_keyframes_v2.py`、`build_batch2.py` 这类把多个镜头硬塞进同一个大文件的脚本；
   - 工程目录固定为：
     - `work/<项目>/project.json`：全局配置（原片路径、SRT 路径、画幅、已用外部片花时间戳登记表 `used_broll_ranges`）；
     - `work/<项目>/shots/N01.json ... N22.json`：每镜 1 个独立轻量 JSON（仅 20–40 行，写 `block_id + props + t0/t1 + mascot`）；
   - 单点修改某一镜时，**只读只改对应的 `shots/Nxx.json`**，严禁牵连其他镜头。
2. **先全镜关键帧确认，再渲染视频（零盲渲返工）**
   - 先执行 `python shared/motion/render_shot.py --project work/<项目>/project.json --all --mode keyframe` 输出全片关键帧拼图给用户确认；
   - 关键帧未定稿前，严禁跑 30fps 视频渲染或 RVM 逐帧抠像。
   - 需精细调整的独立镜头，按单镜或 2–3 镜一组派发子代理并行修改各自的 `shots/Nxx.json`，保持主对话上下文轻量（`< 20 万 tokens`）。
3. **L2 积木与字幕彻底解耦（L3 唯一真源 SRT 总装）**
   - L2 积木严禁硬编码字幕，只预留底部 `14%` 安全区；
   - 全部中英双语字幕在最终总装 `python shared/motion/assemble.py --project work/<项目>/project.json --out final.mp4` 时统一读取 `.srt` 精确时间戳烧录，确保 100% 声画严丝合缝且改错字零重渲。

## 画面与合规硬红线（对照 `style.json`）

- **统一舞台**：全片 MG 镜头只用 `editorial_grid_dark`（深灰蓝双尺度网格），禁止黑格/蓝格/白格混用；
- **纯中文精炼卡片**：卡片内严禁塞英文副标、长段点评、顶部章节眉标或字幕上方重复标签；
- **人像防丑防怼脸**：严禁脑门黑遮罩（大字必须走 RVM 人像抠像后置）；画中画小窗锁死 `object-position: 50% 18%`、脸宽占框 45–55%；
- **防单调门禁**：全片（含结尾段）连续纯口播上限 **`12 秒`**，超过必须切入方法论卡 / 片花画中画 / 三折地图 / 终局公式板；
- **素材合规预处理**：截取原片强制裁去顶部社媒水印栏；报道/教程截图在渲染前扫描敏感词与外网平台名，通过 `blurBoxes[]` 或原图精准打码；引用外部片花前先查 `used_broll_ranges`，禁止重复引用同一片段；
- **小人首帧契约**：透明底 FFV1 Alpha 动态小人默认 `enter_t = 0.0`（首帧即在场），复杂多级动作（如三级跳）采用「单动作透明素材 + `parabolicHop` 抛物线复播」。

## 可用 L2 动效积木（`templates/blocks/`）

| 积木 ID | 触发语义 |
| :--- | :--- |
| `portrait-behind-cards` | 开场破题、金句结论、2–3 步方法论、干净收尾 |
| `cinema-pip-metrics` | 案例作品片花展示、大 IP 受众举证、结尾案例回扣 |
| `clipping-evidence-board` | 真实报道体量冲击、海外大咖背书、作者教程原件佐证 |
| `trifold-roadmap` | 一步一步的操作步骤、多路径/三大策略拆解 |
| `formula-stack-finale` | 终局公式收敛（`01 + 02 + 03 = 金标`）+ 欢呼小人 |
| `tearpaper-contrast-reveal` | 打破旧认知、传统套路 vs 电影级质感冷暖反转对比 |
| `venn-scale-compare` | 细分红海 vs 传统大盘体量对比与绕行蓝海路径 |
| `step-momentum-tower` | 三重热点/红利叠加阶梯势能塔 + 小人连跳登顶 |
| `paradigm-slash-shift` | 否定旧模式、旧范式划除 + 新范式金卡飞入 |
