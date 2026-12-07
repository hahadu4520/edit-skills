# 动效积木库（`templates/blocks/`）

与 `templates/shots/`（静态版式排版）平级，存放**从不同风格参考视频中拆解并验证通过的 L2 语义动效积木**。

- **结构与皮肤解耦**：每块积木只定义信息结构、L1 动效时序与 `props_schema`；视觉皮肤由 `styles/<风格>.json` 里的 `motion` 与 `tokens` 决定。
- **验收晋升制（沿用 `edit-skills` 规范）**：先在 `tools/ref-ingest/compare.html` 中与原片左右逐帧对比挑刺，确认过关后再从 `△` 转 `✓` 写入正片风格配置。

## 已入库 L2 积木（首批 3 件套）

| id | 中文名 | 口播触发语义 | 默认时长 | L1 原语 | `pixel` | `koubo` |
| --- | --- | --- | --- | --- | --- | --- |
| `roster-spotlight` | 多对象聚光灯点名台 | 列举 2~4 个工具/模型/方案并逐一点名对比 | 5.0s | `pedestalRise` / `spotlightCycle` / `reticleLock` | ✓ | △ |
| `metric-ticket-shift` | 指标/工单状态跳变警示卡 | 数据反差、成本暴涨、参数失误翻车告警 | 6.0s | `popIn` / `typingCursor` / `stateFlash` / `itemStreamAndStack` / `numberRoll` | ✓ | △ |
| `node-flow-graph` | 动态节点协作拓扑图 | 多角色分工、系统架构、工作流管线与重排 | 10.0s | `popIn` / `pathDraw` / `packetTravel` / `radialBadges` / `layoutMorph` | ✓ | △ |
