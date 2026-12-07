# 参考视频拆解与积木入库工具（`tools/ref-ingest/`）

用于把任意风格的参考视频（像素风、手绘风、杂志风、暗黑发布片等）拆解并沉淀成 `edit-skills` 的基础积木组件（L0 皮肤 + L1 原语 + L2 积木）。

## 标准 4 步流水线

1. **切片 + 自动裁黑边 + 动作期高密抽帧**
   ```bash
   python3 tools/ref-ingest/ingest.py /path/to/ref.mp4 \
     --id 011-brand-trait-card \
     --module-id brand_trait_card \
     --info-pattern brand_trait \
     --start 04:43 --end 04:53 \
     --auto-crop --dense
   ```
2. **填写 v2 积木规格书**：按 `schema/breakdown.schema.json` 补全 `split_into_blocks`（L1 原语 + L2 `props_schema` + 皮肤列表）。
3. **左右同步挑刺验收（`△` → `✓`）**：
   ```bash
   python3 -m http.server 8787 --bind 127.0.0.1 --directory tools/ref-ingest
   # 浏览器打开 http://127.0.0.1:8787/compare.html
   ```
4. **正式晋升入库并分发**：
   - 将验收通过的 `breakdown.json` + `replica.html` 放入 `templates/blocks/<block-id>/`（命名为 `block.json` + `block.html`）；
   - 在对应 `styles/<风格>.json` 的 `templates.blocks` 中登记；
   - 运行 `bash shared/sync.sh`，所有开放该积木的风格插件立即生效。
