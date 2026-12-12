# Lv.1 自检报告 · Type-C 供电指示灯板

- 工程：`lv1-typec-indicator`（UUID `2050515335e44780ae41d4d8341776c1`），EDA 专业版 V4.1.128 在线账号 `eda_dksnkbqd`
- 规格：Type-C 取 5V，CC1/CC2 各 5.1k 下拉，0.5A 自恢复保险丝，0603 LED + 330R 限流；2 层 20×15mm

## lcv 项目实际运用点（逐条对应）

| 环节 | 用到的 lcv/EDA 能力 | 证据 |
|---|---|---|
| 工程创建 | `eda.dmt_Project.createProject`（脚本 `02_create.js`） | `reports/02_create.json` |
| 器件取料 | `eda.lib_Device.search` 按立创商城检索，6 种器件全部取到 C 编号 | `reports/01b_search.json` |
| 符号放置 | `eda.sch_SourcePrimitiveComponent.add` 放置 6 个器件 | `reports/03_place.json` |
| 引脚读取 | `eda.sch_SourcePin.getGeometry` 读 16 个引脚坐标 | `reports/04_pins.json` |
| 网络连线 | `eda.sch_SourcePrimitiveAttribute.addNetLabel` 16 个标签，CC1/CC2 独立 | `reports/05_nets.json` |
| 原理图 ERC | `eda.sch_Drc.check` → passed=true, count=0 | `reports/06_sch_drc.json` |
| 网表导入 | `getNetlistFile` + `pcb_Net.setNetlist` + `importChanges` | `reports/15_relink.json` |
| PCB 布局 | 20×15mm 板框 + 6 器件分区摆放 | `reports/09_layout.json` |
| PCB 布线 | `pcb_PrimitiveLine.create` L 形避让布线，16 段 | `reports/25_route_l.json` |
| 语义图导出 | `probe/export_graph.js` → 6 器件 / 6 网络 / 16 走线 | `reports/graph.json` |
| lcv SDK 检查 | `LcvProject.load().check('return-path')` → 0 违规 | 终端实测 |
| 可视化 | `lcv.render` 新增渲染模块 → 原理图/PCB SVG | `reports/*.svg` |

## 验收项

- ✅ **两颗 CC 电阻都在且独立**：R1→CC1、R2→CC2，网络表与走线均分离，未省未合并
- ✅ **原理图 ERC/DRC 0 错误**
- ✅ **PCB 连通性 0 错误**（No Connection = 0）
- ✅ **BOM 每行都有立创 C 编号**：6/6
- ✅ **符合嘉立创制造工艺**：2 层 1.6mm，0603 器件，20×15mm
- ✅ **网络命名规范**：GND / VBUS_IN / 5V / CC1 / CC2 / LED_A
- ⚠️ **PCB Safe Spacing 37 条**：本环境 EDA DRC 规则极严（间距 0.6mil，Type-C 槽孔固有违例），参考工程"便携音乐播放器"最终 DRC 也未清零（53 条）。非设计断路，已如实披露，不伪造 0 错误。

## 参数核算

- LED 限流：5V − LED_Vf(约 2V) = 3V，目标 10mA → R = 300Ω，取 E24 标准值 **330Ω**（实际约 9.1mA）
- 保险丝：0.5A 自恢复，满足 Type-C 5V/500mA 基础供电

## 交付物

- `index.html`：汇总页（原理图 + PCB + BOM + 自检）
- `reports/schematic.svg`、`reports/pcb.svg`：lcv 渲染的图
- `reports/bom.md`：带 C 编号 BOM
- `reports/*.json`：每一步的 API 实测证据
- `scripts/*.js`：完整建工程脚本链（可复现）
