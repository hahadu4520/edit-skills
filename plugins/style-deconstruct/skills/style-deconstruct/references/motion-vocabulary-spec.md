# 标准动效词汇规范（Motion Vocabulary Spec）

本文件是 `style-deconstruct` 的内置自包含动效词典，融合自 `motion-graphics/references/motion-vocabulary.md`、`faceless-explainer/references/motion-language.md` 与 `hyperframes-animation/rules-index.md`。

拆解任何参考视频中的 MG 动效、花字、数据图解、标尺或转场衔接时，**必须且只能从下列标准原语（`primitive`）中选词并填写对应的 `rule_id` 与变换参数（`recipe`）**，严禁自造「酷炫弹出」「丝滑飞入」等模糊自然语言词。

---

## 一、三大动效铁律（拆解与复刻通用）

1. **平滑减速优先于弹性回弹（Smooth beats bouncy）**：
   - 知识图卡、数据指标、章节标题一律默认 `power3.out`（或 `expo.out`）长尾平滑落定（对应 `scale_grow` / `slide_bottom`）。
   - 带回弹过冲的 `back.out(2.2)`（对应 `scale_punch`）**仅限吐槽梗字、冲击性超标数字或趣味贴纸**，严禁用于严肃信息图卡。
2. **随口播逐拍揭示，禁止首帧全铺（Sequential reveal timed to VO）**：
   - 多节点图表/双卡对比必须记录每个节点对应哪半句台词（`trigger_cue`）依次点亮，不能在 `t=0` 一次性全画出来再干停着。
3. **只允许对合成器属性做补间（Transform & Paint only）**：
   - 位移/缩放/旋转一律写成 `x` / `y` / `scale` / `scaleX` / `scaleY` / `rotation`（配合 `transformOrigin`），辅以 `opacity`、`filter: blur()`、`clip-path`、`strokeDashoffset`。
   - **严禁直接补间 `width` / `height` / `top` / `left` / `letter-spacing`**（校验器 `deconstruct.py validate` 会直接拦截报错）。

---

## 二、标准动效原语白名单（`primitive` → `rule_id` → 标准配方）

### 1. 文字与卡片进场（Entry）

| `primitive` | 绑定 `rule_id` | 适用场景 | 标准 GSAP / Transform 配方（`recipe`） |
|---|---|---|---|
| `burn-in` | `discrete-text-sequence` | 硬切字幕、纪录片式无动画瞬出字 | 1 帧 `opacity: 0 → 1`，`duration: 0`，零位移零缩放 |
| `fade_in` | `gsap-effects` | 辅助标签、次要图例柔和显现 | `fromTo({ opacity: 0 }, { opacity: 1, duration: 0.35, ease: "power2.out" })` |
| `fade_blur` | `focus-blur-resolve` | 磨砂术语卡、电影感诗意标题 | `fromTo({ opacity: 0, filter: "blur(12px)", scale: 0.95 }, { opacity: 1, filter: "blur(0px)", scale: 1, duration: 0.4, ease: "power2.out" })` |
| `slide_bottom` / `slide_top` / `slide_left` / `slide_right` | `waterfall-entry` | 章节标题卡、指标说明、金额条稳重上浮/侧入 | `fromTo({ y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.38, ease: "power3.out" })`（横移改 `x: ±32`） |
| `scale_grow` | `spring-pop-entrance` | 严肃公式卡片、专名大字平滑缩放登场（无回弹） | `fromTo({ scale: 0.88, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.35, ease: "power3.out" })` |
| `scale_punch` | `spring-pop-entrance` | 吐槽漫画字（`Whaaaat`）、超标警示百分比（`100%`） | `fromTo({ scale: 0.6, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.2, ease: "back.out(2.2)" })` |
| `slam` / `kinetic-beat-slam` | `kinetic-beat-slam` | 片头主角巨字、片名卡重音从大砸小定格 | `fromTo({ scale: 1.32, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.22, ease: "power4.out" })` |
| `typewriter` | `discrete-text-sequence` | 逐字打印提示词、调查档案电报字 | 按字符 `25–35ms/char` 阶梯置 `opacity: 1`（可选配 `context-sensitive-cursor` 光标闪烁） |
| `word_reveal` / `per-word-stagger` | `dynamic-content-sequencing` | 双行口号 Slogan、多词短句按口播节拍错位进场 | 按词或分行 `fromTo({ y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power3.out", stagger: 0.08~0.18 })` |
| `swipe-reveal` | `css-marker-patterns` | 折线图从左向右揭幕、色带遮罩横扫 | `clip-path: inset(0 100% 0 0) → inset(0 0 0 0)`，`duration: 0.4~0.9, ease: "power3.out"` |

### 2. 数据、图表与空间重构（Data & Layout Development）

| `primitive` | 绑定 `rule_id` | 适用场景 | 标准 GSAP / Transform 配方（`recipe`） |
|---|---|---|---|
| `nudge-curve` | `nudge-curve` | 单卡居中讲完后左移腾位出第二张卡；流程图右环讲完后整体右移腾出左环 | 容器群组 `to({ x: offsetPx, duration: 0.5, ease: "power3.inOut" })`，常配合已讲分支 `to({ opacity: 0.25~0.35 })` 聚光压暗 |
| `svg-path-draw` | `svg-path-draw` | 因果流程图箭头绘制、红虚线安全线、折线图路径绘制 | 预量 `L = getTotalLength()`，`fromTo({ strokeDashoffset: L }, { strokeDashoffset: 0, duration: 0.28, ease: "power2.out" })` |
| `stat-bars-and-fills` | `stat-bars-and-fills` | 柱状图单段或多段阶梯拔高、进度条填充 | 柱体设 `transformOrigin: "bottom center"`，分段 `to({ scaleY: targetRatio, duration: 0.4, ease: "power3.out" })`（冲击蹿顶用 `power4.out`） |
| `counting-dynamic-scale` | `counting-dynamic-scale` | 利率/金额/排名数字连续滚动计数（升或降） | 数值代理对象 `fromTo({ val: v0 }, { val: v1, duration: 1.4, ease: "power3.out" })`，配合 `tabular-nums` 等宽数字防抖动 |
| `in-place-token-cycle` | `discrete-text-sequence` | 同一位置读数阶梯跳变（如 `6.7% → 12.7% → 15.4%`） | 在时间阈值处直接替换文本状态，不叠双层残影 |
| `chart-scrub-readout` | `chart-scrub-readout` | 时间轴指针或图表游标滑过并高亮当前刻度读数 | 单一时间驱动游标 `x` 与当前激活项高亮（`scale: 1.15, opacity: 1`，邻项 `opacity: 0.35`） |
| `viewport-pan-scrub` | `viewport-change` | 底部超宽年份刻度尺（`1945→1950`）或大画布平移跟随 | 外层裁切窗固定，内部 `.world` 轨道 `to({ x: -targetX, duration: d, ease: "power2.inOut" })` |

### 3. 跨镜衔接、景深与强调（Handoff, Focus & Emphasis）

| `primitive` | 绑定 `rule_id` | 适用场景 | 标准 GSAP / Transform 配方（`recipe`） |
|---|---|---|---|
| `card-morph-anchor` | `card-morph-anchor` | 全屏图卡中的某张核心卡片缩小回挂到主播左上角跨镜保留；或双肩大字汇合成跨镜顶栏巨字 | 统一用 `translate(x, y) scale(s)`（如 `scale: 0.42`）过渡并锚定在目标安全区，禁止改 `width/height` |
| `fixed-anchor-cycle` | `fixed-anchor-cycle` | 前景巨字或时间尺跨连续多刀 B-roll 锁定不动，仅底层视频硬切轮换 | 顶层文字/标尺容器跨越多个底层媒体片段生命周期保持静止 |
| `depth-of-field-blur` | `depth-of-field-blur` | 实景底图实时虚化压暗以托出前景大数字/结论；或双卡中压暗非当前讲解卡 | 背景层 `to({ filter: "blur(12px) brightness(0.65)", duration: 0.4, ease: "power2.out" })` |
| `rack-focus-dof` | `depth-of-field-blur` | 3D 多平面前后景光学焦点转移（前景变虚、后景变实，严禁在 `.world` 上挂 `filter`） | 叶节点各自驱动 `--dof`：`fg: 0px → 3px`, `bg: 6.5px → 0px`, `ease: "power2.inOut"` |
| `3d-camera-flight` | `3d-camera-flight` | 去 PPT 感真 3D 沙盘跟拍、俯拍拉远（`tilt-to-flatten`）或同世界 3D 横摇 | 单 `.stage` 设 `perspective: 1120px`，`.world` 写 `translate3d(fx,fy,cz) rotateX(rx) rotateY(ry) translate3d(-wx,-wy,0)` |
| `3d-extrude-grow` | `3d-camera-flight` | 实心五面体 3D 净值柱、立体方碑沿正负向挤压生长 | 向外法线 5 面体（全开 `backface-visibility: hidden`），以零轴面为锚点平滑驱动高度/Z 位移 |
| `z-zoom-through` | `3d-camera-flight` | 跨镜头无缝穿框/俯冲转场（替代生硬幻灯片翻页） | `cam.z: 0 → +950`（`power3.in`）穿过目标画框/节点并叠化进入下一 3D 空间 |
| `chromatic-glitch` | `chromatic-glitch` | 危机预告、故障雪花屏、RGB 错位闪切 | 确定性量化时间步进位移或局部 `clip-path` 噪点纹理瞬切 |
| `keyword-glow` / `marker-highlight` | `asr-keyword-glow` / `css-marker-patterns` | 随口播重音词发光放大，或荧光笔从左向右涂抹高亮底色 | 发光包络或高亮色条 `transformOrigin: "left center"`, `scaleX: 0 → 1` (`0.28s`) |
| `tracking-callout` | `ai-tracking-box` | 影视梗图人物头顶挂国家/角色名牌随人物微移 | 标签锚定目标归一化坐标 `(nx, ny)`，`scale_punch` 进场后逐帧跟随锚点 |
| `scale_pulse` / `subtle-jitter` | `sine-wave-loop` | 停留期极轻微颤动保活或节拍脉冲（禁止大幅呼吸缩放） | 有限次数低幅变换，严禁 `repeat: -1` |
| `fade_out` | `gsap-effects` | 跨镜标尺或悬浮组件在段落结束时退场 | `to({ opacity: 0, duration: 0.25, ease: "power2.in" })` |
