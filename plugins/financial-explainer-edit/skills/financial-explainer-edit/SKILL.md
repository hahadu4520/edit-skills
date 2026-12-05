---
name: financial-explainer-edit
description: 「深度商业/财经解说剪辑」（小Lin说 × Bloomberg 浅色冷铂实盘混剪风）：将口播原片或文稿剪成 16:9 高密度商业财经视频，融合无页眉浅色冷铂 3D 实盘分时/K线沙盘、30fps 真动态实景视频高频混剪（2.5~4.5s/刀）、真实报刊/做空研报荧光笔划线、非对称数据可视化模板与 BGM 反转急停。
---

# 深度商业/财经解说剪辑（`financial-explainer-edit`）

本技能的所有全局皮肤、开放模板与代码级禁令唯一定义在同目录的 [style.json](style.json) 中，严禁在渲染脚本里私自硬编码异色底板或破坏禁令。

## 第 0 步：自检依赖（每次开始前必做）
- Windows：`powershell -ExecutionPolicy Bypass -File <SKILL>\check.ps1`
- macOS / Linux：`bash <SKILL>/check.sh`
若提示 `MISSING`，直接运行同目录的 `install.ps1` / `install.sh` 自动装齐。

---

## 四阶硬门禁制作流程（逐级确认，严禁跳步直出全片）

### 阶段 1：生成预填草稿 + 准备真动态视频与实盘数据
1. **切分 100% 逐字稿与子切刀骨架**：
   ```bash
   python <SKILL>/scripts/plan/plan.py scaffold <口播原片_或_字幕.srt_或_文稿.txt> financial-explainer <workdir>
   ```
2. **拉取实盘市场曲线与真动态视频（严禁静态图慢推充当实物！）**：
   - 凡涉及美股/亚太/A股/大宗商品走势，拉取真实分钟线或日 K 序列内嵌进瓷白板；
   - 凡涉及地标、交易员、货币、金条、芯片硬件等具象名词，下载 `.mp4` 真动态视频放入 `<workdir>/videos/`，并**强制运行双帧运动核验**：
     ```bash
     python <SKILL>/scripts/plan/plan.py inspect-broll <workdir> --dir <workdir>/videos
     ```
     **必须用读图工具打开 `<workdir>/broll_inspect/broll_sheet.jpg` 逐个肉眼确认：① 画面内容准确对题；② `0.25s → 2.0s` 前后帧确有真实运动。**

### 阶段 2：实渲关键帧 → 过五道代码门禁 → 导出标准两层分镜表（交用户确认）
1. 完善 `<workdir>/plan.json`，选用 [style.json](style.json) 开放的非对称财经模板（如 `stat-scale-plus-gauge`、`breadth-matrix-100`、`slant-dual-hypothesis`、`chapter-parallax-left`、`doc-cutout-highlighter`、`scale-bar-tower`），以及**5 个标准口播精剪模板**（按需选用，**不设全局抠像预处理**，仅在用到人像前后遮挡/换景的镜头内按需执行抠像）：
   - `portrait-auto-zoom`：模拟双机位推拉（保留完整原声，平滑 1.0x ↔ 1.28x 推拉）
   - `portrait-bg-swap`：人像抠像换景（暗调渐变 / f/1.4 浅景深实景工作室 + 微视差）
   - `portrait-text-behind`：人物背后大字（清晰原背景 + 得意黑纯白描边 + 零阴影 + 稳固静止不晃动）
   - `portrait-gesture-apple-card`：手势触发弹窗（清晰原背景 + Apple 浅色磨砂玻璃卡片 + iOS 圆角图标 + 弹窗轻音效）
   - `portrait-orbit-covers-3d`：肩部大椭圆 3D 杂志/电影封面环绕（清晰原背景 + 避开人脸围绕双肩旋转 + 前后真遮挡）
   先把每镜关键帧渲染至 `<workdir>/keyframes/` 供确认。
2. **强制过代码铁闸并导出标准分镜表（严禁手敲 Markdown 表格！）**：
   ```bash
   python <SKILL>/scripts/plan/plan.py validate <workdir>/plan.json --workdir <workdir> --markup <渲染脚本.js>
   python <SKILL>/scripts/plan/plan.py render   <workdir>/plan.json --workdir <workdir> --markup <渲染脚本.js> --out <workdir>/分镜策划表.md
   ```
   把生成的 `分镜策划表.md`（自带第一层全局表 + 第二层实渲关键帧与子切刀序列）交给用户审阅确认。

### 阶段 3：前 60~75 秒动态样片试渲与抽帧核验（交用户确认）
1. 运行 `python <SKILL>/scripts/broll/unpack_videos.py <workdir>/videos <workdir>/vframes` 将动态视频预解为 `30fps` 序列帧（配合浏览器 `img.decode()` 彻底杜绝 `<video>` 寻帧掉帧）。
2. 先渲染前 `60~75s` 样片，从编码后的 `.mp4` 抽取全切点总览图用读图工具自检（查文字不换行溢出、无黑帧、开场第 1 秒即有动态画面），发给用户确认节奏与质感。

### 阶段 4：全片合成、双情绪 BGM 骤停混音与审片台交付
1. 混音遵循「冷调危机调查脉冲 → 反转词（如“结果呢？”/“双杀”）BGM 硬切静音留白 → 破局建议段切暖调分解和弦」，均值响度控制在 `-16 ~ -21 dB`、峰值 `≤ -3 dB`。
2. 导出全片 `.mp4` 后再次从成片实抽校验图核验，并可启动 `python <SKILL>/scripts/review/review.py serve <workdir>` 供用户在审片台按子切刀定点微调。

---

## 必须死守的 6 条「去 AI 味 / 去 PPT 感」铁律（`plan.py validate` 自动拦截）
1. **禁开场假死**：第 1 镜钩子句必须先走 `1.2~1.4s/刀` 动态实景快切，数据词发声第 1 帧再切入 3D 沙盘立即画线。
2. **禁单侧粗色条边框**：全片严禁 `border-left / border-top >= 3px solid` 这类典型 AI 卡片样式！统一使用四边等宽 `1~1.5px` 细描边 + 自然圆角毛玻璃胶囊（`border-radius: 14~999px`）或圆角瓷白板（`border-radius: 18~20px`）。
3. **禁正中裸放明黄大数字 / 正中单行干字**：严禁 `#FFE600` 居中裸字；报大数字必须绑定体量参照条、百格占比矩阵、历代柱体对比或 3D 表盘。
4. **禁强隐喻实景叠同义大字**：过山车俯冲/蹦极等隐喻动态实拍上严禁再砸「高开蹦极！」大字解释画面。
5. **禁跨镜重复页眉母版与长镜钉死**：取消顶部固定 `.hud-top` 页眉栏；单子切刀严格 `≤ 5.5s`（平均 `3.2s/刀`）。
6. **禁单一斜角疲劳**：斜侧 3D 沙盘全片限用 `≤ 2 次`，其余交替切换平视中轴柱、Z 轴景深叠压、穿框隧道与斜切实景分屏。
