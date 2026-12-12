# 嘉立创EDA专业版 · 实测 API 行为档案

> 用户在 v1.0-rc1 后授权"嘉立创EDA（专业版）随便用，自己来实测样本"。
> 本文档记录在**真实 EDA 会话**中探查到的 API 行为、限制与避坑经验，
> 全部为实测结论（非文档推测），供后续迭代直接引用，避免重复踩坑。

## 会话隔离（重要）

| 会话 | 类型 | 工程 | 我的操作 |
|---|---|---|---|
| `b22eb880...` | GUI（origin=user） | 未打开工程，仅 Start Page | **从未写入**，实测确认无 PCB 标签 |
| `b7664cee...` | 无头（origin=cli） | 云工程"LCV探针临时工程" | 所有图元写入/写回/ECO 实测都在此，与用户工程隔离 |

**结论**：写回类实测必须在 CLI 自建的无头会话进行，绝不触碰用户 GUI 会话。

## 实测 API 行为

### 1. 制造包导出 `eda.pcb_ManufactureData.getGerberFile`
- **实测结果**：无头会话中始终返回 `undefined`，即使先 `activateDocument(PCB tabId)` + `waitForDocumentReady` 也无输出。
- `getNetlistFile` 可用（返回可 base64 编码的 blob）。
- **避坑**：不要依赖 `getGerberFile` 做双通道实测。改用 EDA 内部 API 路径（见下）。

### 2. 双通道实测的可用路径（两条独立 API）
- **通道 A**：`pcb_Primitive{Line,Via,Region,Component}.getAllPrimitiveId()` / `get()` —— 图元 get 接口。
- **通道 B**：`pcb_Net.getAllNetsName()` + `pcb_Net.getNetLength(name)` + 各类 `getAllPrimitiveId()` —— 网络/ID 接口。
- 两条路径互不复用，构成真正的交叉校验（实测 5 项指标一致）。

### 3. 文档激活要求 `DOCUMENT_NOT_ACTIVE`
- `sch_PrimitiveComponent.getAll()` 等图元接口会报 `DOCUMENT_NOT_ACTIVE`，需先：
  1. `eda.dmt_Schematic.getAllSchematicPagesInfo()` 取页面 uuid；
  2. `eda.dmt_EditorControl.openDocument(uuid)` + `waitForDocumentReady(uuid)`。
- `pcb_Net.getNetlist()` 同理：若当前焦点在原理图页，返回空字符串；必须先 `activateDocument(PCB tabId)`。
- 取 PCB tabId：`eda.dmt_EditorControl.getSplitScreenTree()` → tabs 中 `documentType===3` 的 `tabId`。

### 4. 工程信息 `eda.dmt_Project.getCurrentProjectInfo`
- 返回 `{name, friendlyName, uuid, teamUuid}`，云工程**无本地路径字段**。
- 不要指望从 API 拿到 `.eprj3` 本地文件位置。

### 5. 原理图网表 API 现状
- `sch_PrimitiveComponent.getAll()` / `getAllPinsByPrimitiveId()`、`sch_PrimitivePin.getAll()`、`sch_PrimitiveWire.getAll()` 可用。
- **无**原理图网表导出 API（`DMT_Schematic` 只有页面/信息/改名方法）。
- 因此"原理图↔PCB 实时网表等价"在缺少原理图源码的工程上无法做真值校验；已有 `.enet` 导出文件走离线比对路径。

### 6. 命名空间大小写
- CLI 文档 `--class-name` 用大写开头（`PCB_Net`、`PCB_PrimitiveComponent`、`DMT_EditorControl`...）；
- JS 调用用小写驼峰（`eda.pcb_Net`、`eda.dmt_EditorControl`、`eda.sch_PrimitiveComponent`）。
- 用错大小写会得到空方法列表或 `DOC_QUERY_FAILED`。

### 7. 无头 bare 会话的工程管理 API 不可用（2026-12-11 复探）
- 新建 `lceda-pro open --headless true` 得到 bare 会话。
- `dmt_Project.createProject('...')` 返回新工程 uuid（声称成功），但后续
  `getCurrentProjectInfo()` / `getAllSchematicPagesInfo()` / `getAllProjectsUuid()` /
  `getReadyState()` **全部返回空对象**，且 `waitForReady(5000)` 返回 false。
- `sch_PrimitiveWire.create` / `sch_PrimitiveComponent.create` 的 JS 函数存在（typeof=function），
  `SCH_PrimitiveWire.create(line, net)` 支持直接指定网络名——理论上可自建带网络的原理图。
  但**无可用工程承载**，故"自建工程做原理图↔PCB网表等价实测"在此环境仍不可行。
- **结论**：不要再重试此路；网表等价走已有的 `.enet` 离线比对路径（`flying_probe_check`）。

### 8. 闭环写回的覆盖边界（2026-12-11 再核）
- **已真实验证**：`pcb_PrimitiveLine` 的 `get(id)` → `setState_LineWidth(v)` → `done()` 链式修改，
  在无头会话上实测通过（证据 `evidence/writeback_report.json`：1 个 line modify op，verified=true）。
  写前核对 `check_precondition`（图元数与 before 快照不符则拒绝）实测能挡住过期快照误写。
- **曾失败的历史中间态**：`outputs/writeback_cli_report.json`（ok=false，回读 line=10≠期望）是
  写前核对护栏加入**之前**的探查产物，故意不入库；它暴露的问题正是后来加护栏的动因。
- **此前未覆盖、本轮补修**：`write_back.js` 的 SETTER 表此前只映射 line 字段，
  过孔写回若发生 modify（移动/改孔径）会命中 `unsupported field: x`。
  据阶段1实测 API 文档（`probe/api-docs/methods/PCB_PrimitiveVia__create.json` 的 typeFields），
  via 实例确有 `setState_X/Y/HoleDiameter/Diameter/Net` + `done()`，已补齐 JS 映射。
  **注意**：via 写回的 Python diff→JS setter 链路已加单元测试守护（`test_writeback.py` /
  `test_upgrade.py`），但真实 EDA 端到端的 via create/delete/modify 因原实测会话失效**未重跑**，
  如实标记为"逻辑已守护、真实端到端未复验"。
- **结论**：写回能力不应被视为"所有图元类型已端到端实测"；评审若要实测 via 写回，
  需在可写无头会话上重跑 `lceda write-back`。

### 9. 设计规则与网络类：只能"引用"，不能"新建"（2026-12-12 Lv.4 实测）

- `pcb_Drc.getCurrentRuleConfiguration()` → 返回 `{config: {Spacing/Physics/Plane/Expansion/Copper Analysis/...}}`，
  每组规则是**命名规则集**（如 `Physics.Track.copperThickness1oz`），带 `editName / unit / isSetDefault / form`。
- `pcb_Drc.getNetRules()` → 13 条 per-net 记录，字段 `type / name / Safe Spacing / Track / Differential Pair /
  Net Length Tolerance / targetNet …`。**字段值是"规则集名称引用"**，不是规则内容。
- `pcb_Drc.overwriteNetRules(list)` → 返回 `true`，但**只有指向已存在规则集名的字段会持久化**
  （实测把 `Track` 置为 `'copperThickness1oz'` 回读成功）；其余字段（`Differential Pair`、`Net Length Tolerance`、
  `targetNet`、`type`）一律回读为 `default` / `null` / `'net'`，**静默丢弃**。
- `pcb_Drc.createNetClass(name, ?, ?)`（`length=3`）→ 六种参数形态全部返回 `undefined`，
  `getAllNetClasses()` 恒为 `[]`；`addNetToNetClass` 同理空实现。
- `pcb_Drc.saveRuleConfiguration(cfg)` / `saveRuleConfiguration()` → 均返回 `false`。
- `overwriteNetRules` 返回 `true` 只代表"调用成功"，**不代表落盘**，必须回读校验。
- **结论**：本桥接无法建立差分对配对关系或自定义网络类；差分对等规则改由 lcv 侧
  `solvers/diffpair.py` 做几何强制复核（`check('diff-pair')`）。

### 10. PCB 侧其它可用/不可用能力（2026-12-12 Lv.4 实测）

- **可用**：`pcb_Document.autoRouting()`（内置自动布线器，13 网络 53 秒完成）、`clearRouting()`、
  `autoLayout()`、`getAutoRoutingUserConfig()`、`getRatlines()`、`startCalculatingRatline()`、
  `pcb_PrimitivePour.rebuildAllCopperRegions()`、`pcb_ManufactureData.getPdfFile(name, SINGLE_PAGE_PDF)`。
- **可用**：`pcb_PrimitiveComponent.getAllPinsByPrimitiveId(compId)` 是取焊盘的唯一入口
  （不存在 `pcb_PrimitivePad.getByParentComponent`）。
- **不可用**：`pcb_PrimitiveLine.get(id)` 的字段是 `startX/startY/endX/endY`（**不是** `x1/y1/x2/y2`），
  用错会拿到 `undefined` 并让下游 `create` 报"坐标必须是有限数值"。
- **不可用**：`pcb_Dfm.checkDfm()` → `SYS_ApiError: DFM 仅在私有化构建可用`（`reason=NOT_PRIVATE`）。
- **不可用**：视图缩放类 API（`zoomToBoard / zoomFit / fitToBoard / setZoom`…）在 `pcb_Document` /
  `dmt_EditorControl` 上均不存在；截图只能靠外部桌面截图 + 滚轮缩放。
- **空规则**：本环境的 `Silkscreen Analysis`（Silkscreen to Pad / to Hole / Line Width）规则表为 `[]`，
  **DRC 不检查丝印压焊盘**；需要自写几何自检（见 `projects/lv4_ch340c_usb_ttl/scripts/17b_silk_check.js`）。

## 未能实测的方向（如实留白）

- **Gerber 制造包导出**：API 在本环境不可用，制造核验仍使用工作区预置的真实 Gerber.zip。
- **原理图↔PCB 实时网表等价**：临时工程原理图为空（仅图纸符号），用户原理图源码不在工作区；未造数据冒充实测。
- **TDR 阻抗 / 热像 / 商业 PI 对标**：需物理设备或商业软件，EDA 客户端不提供。

## 复现入口

- 双通道实测：`bash scripts/reproduce_dual_channel_live.sh [sessionId]`
- 闭环复现：`bash scripts/reproduce_all.sh`
