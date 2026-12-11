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

## 未能实测的方向（如实留白）

- **Gerber 制造包导出**：API 在本环境不可用，制造核验仍使用工作区预置的真实 Gerber.zip。
- **原理图↔PCB 实时网表等价**：临时工程原理图为空（仅图纸符号），用户原理图源码不在工作区；未造数据冒充实测。
- **TDR 阻抗 / 热像 / 商业 PI 对标**：需物理设备或商业软件，EDA 客户端不提供。

## 复现入口

- 双通道实测：`bash scripts/reproduce_dual_channel_live.sh [sessionId]`
- 闭环复现：`bash scripts/reproduce_all.sh`
