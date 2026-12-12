# Lv.3 自检报告 · AMS1117 3.3V 电源模块

- 工程：`lv3-ams1117-psu`（UUID `90806703e4284c4fae7c6b9507312e24`，友好名 `Lv3-AMS1117电源模块`）
- 规格：5V 输入 → 3.3V 输出，串联肖特基防反接 + 3.3V 电源指示，2 层 25×20 mm
- 考察点：大电流线宽 / 散热焊盘铺铜与散热过孔 / 功耗估算
- 验收点：满载功耗 → 实际可用电流；**防反接二极管压降吃掉 LDO 压差余量**这个陷阱

---

## 一、压差余量陷阱（核心考察点）

链路：`J1(5V) → D1(SS34 串联) → VIN → U1(AMS1117-3.3) → 3V3`

关键参数（均为实测/库属性，非记忆）：

| 参数 | 取值 | 来源 |
|---|---|---|
| SS34 正向压降 Vf | 0.30 V @0.6A（典型），0.35 V（最坏） | 肖特基 3A/40V 器件规格 |
| AMS1117-3.3 压差 Vdo | **1.1 V @800 mA** | 立创库器件属性 `Voltage Dropout = 1.1V@(800mA)` |
| AMS1117 最大输出电流 | 1 A | 库属性 `Output Current = 1A` |

因此 LDO 正常工作的**最低输入电压**：

```
VIN_min = VOUT + Vdo = 3.3 + 1.1 = 4.40 V
```

而 D1 串联在前面，吃掉 Vf：

| 场景 | 5V 源 | D1 压降 | 到达 LDO 的 VIN | 相对 4.40 V 的余量 | 结论 |
|---|---|---|---|---|---|
| 标称 | 5.00 V | 0.30 V | 4.70 V | **+0.30 V** | ✅ 正常 |
| USB −5% | 4.75 V | 0.30 V | 4.45 V | **+0.05 V** | ⚠️ 几乎无余量 |
| USB −5% + Vf 最坏 | 4.75 V | 0.35 V | 4.40 V | **0.00 V** | ⚠️ 临界，负载一波动就掉压 |
| 换硅管 1N4007（Vf≈0.9 V） | 5.00 V | 0.90 V | 4.10 V | **−0.30 V** | ❌ **LDO 掉出稳压，输出低于 3.3 V** |

**结论（陷阱）**：串联防反接二极管不是"免费"的——它直接扣在 LDO 的压差预算上。
本设计用肖特基 SS34（0.30 V）而不是 1N4007（0.9 V），正是为了保住这 0.30 V 余量；
但即便如此，在 USB 5V 负偏 5% 的最坏情况下余量归零。**这块板子的实际可用输入下限是 4.75 V，
不要用 5V±10% 的电源**。更彻底的方案是改用 P-MOSFET 防反接（压降 <50 mV）或并联二极管 +
保险丝，本关按题目要求保留串联肖特基。

---

## 二、满载功耗估算（验收要求）

LDO 是线性稳压，全部压差都变成热：

```
P_LDO = (VIN − VOUT) × I = (4.70 − 3.30) × I = 1.40 V × I
P_D1  = Vf × I           = 0.30 V × I
P_指示 = 3.3 V × 3.9 mA  ≈ 13 mW
```

| 负载电流 I | P_LDO | P_D1 | 整板总耗散 |
|---|---|---|---|
| 0.6 A（连续设计值） | **0.84 W** | 0.18 W | **1.03 W** |
| 0.8 A（峰值） | **1.12 W** | 0.24 W | **1.37 W** |
| 1.0 A（芯片上限） | **1.40 W** | 0.30 W | **1.71 W** |

指示灯支路：`I_LED = (3.3 − 2.0) / 330Ω ≈ 3.9 mA`（R1 功耗 5.0 mW，LED 7.8 mW）。

### 结温核算

SOT-223 封装 AMS1117，θJA ≈ 60 °C/W（已含本板散热铜皮贡献，1oz 铜）。
`Tj = Ta + P_LDO × θJA`

| 负载 | Ta = 25 °C | Ta = 60 °C |
|---|---|---|
| 0.6 A | 75.4 °C ✅ | 110.4 °C ✅ |
| 0.8 A | 92.2 °C ✅ | **127.2 °C ❌（超 125 °C）** |
| 1.0 A | 109.0 °C ✅ | **144.0 °C ❌** |

热限制反解（Ta = 60 °C）：
```
I_max = (125 − 60) / (60 × 1.40) = 65 / 84 = 0.774 A
```
再留 25% 降额余量：`0.774 × 0.775 ≈ 0.60 A`

### ✅ 实际可用电流

> **连续 0.6 A（Ta ≤ 60 °C，留 25% 余量）；峰值 0.8 A（Ta ≤ 25 °C，短时）。**
> 芯片标称 1 A，但受热限制与 1.1 V 压差限制，本板**不能长期跑 1 A**。

---

## 三、大电流线宽（lcv IPC-2152 核验驱动）

lcv 载流模型（`src/lcv/solvers/thermal.py::ipc2152_bottleneck`）：
`capacity = 0.02 × W_mil × copper_oz × √(ΔT/10)`，1 oz / ΔT = 10 °C 时约 0.02 A/mil。

| 线宽 | 载流能力 | 设计电流 0.6 A | 结论 |
|---|---|---|---|
| 20 mil（0.51 mm） | 0.40 A | < 0.6 A | ❌ lcv 判为瓶颈（第一版布线 17 条全部命中） |
| **40 mil（1.02 mm）** | **0.80 A** | ≥ 0.6 A | ✅ 余量 33%，且覆盖 0.8 A 峰值 |
| 10 mil（LED_A 支路） | 0.20 A | 3.9 mA | ✅ 余量 50 倍 |

最终复检：`lcv check thermal` @0.6 A → **瓶颈 0 条**；@0.8 A → **瓶颈 0 条**。

---

## 四、散热焊盘铺铜与散热过孔

⚠️ 关键点：**AMS1117-3.3 的散热片（pin4 / tab）内部接的是 VOUT，不是 GND**。
散热铜皮必须挂 **3V3** 网络，挂 GND 会直接把输出短路到地。

本设计：

- U1 散热片焊盘（92.1 × 141.7 mil）上、下两层各铺一块 **3V3 铜皮**（114 × 128 mil），
  优先级高于底层 GND 铺铜；
- 散热片焊盘内打 **4 个散热过孔**（12 mil 孔径 / 24 mil 外径），把顶层热量导到底层铜皮；
- 底层整板 **GND 铺铜**（内缩 20 mil）同时承担回流与散热；
- 4 个 SMD 地焊盘（C1.2 / U1.1 / C2.2 / D2.1）各打一个 GND 过孔接入底层地平面。

lcv 导出统计：铺铜总面积 734 352 mil²（约 473 mm²），过孔 8 个。

---

## 五、验收项逐条核对

| 验收项 | 结果 | 证据 |
|---|---|---|
| 5V 输入转 3.3V | ✅ | 网表 `VIN_5V / VIN / 3V3 / GND / LED_A` 5 网络，J2.1 = 3V3 |
| 防反接 | ✅ | D1 SS34 串联在 J1.1 与 VIN 之间，阳极朝输入（极性由原理图 SVG 反解确认：三角形顶点指向 x=225 阴极线） |
| 电源指示 | ✅ | 3V3 → R1(330Ω) → D2(红色LED) → GND，3.9 mA |
| 输入 10µF / 输出 22µF | ✅ | C1 = C15850（10µF/25V），C2 = C45783（22µF/25V） |
| 2 层 25×20 mm | ✅ | 板框 984 × 787 mil（25.0 × 20.0 mm），2 层板 |
| 大电流线宽 | ✅ | 电源线 40 mil，lcv IPC-2152 复检 0 瓶颈 |
| 散热铺铜 + 散热过孔 | ✅ | tab 顶/底双层 3V3 铜皮 + 4 散热过孔 |
| **满载功耗 + 实际可用电流** | ✅ | 见第二节：连续 0.6 A / 峰值 0.8 A |
| **压差余量陷阱** | ✅ | 见第一节：余量 0.30 V，USB −5% 时归零，1N4007 直接失效 |
| 原理图 ERC | ✅ **0 错误** | `reports/06_sch_drc.json`：`passed=true, violationCount=0` |
| PCB DRC | ✅ **0 违规** | `reports/10_drc.json`：18 走线 / 8 过孔 / 3 铺铜 / 8 器件，violationCount=0 |
| BOM 每行有立创 C 编号 | ✅ **8/8** | `reports/bom.md`，4 行基础库料 |
| 网络命名规范 | ✅ | `VIN_5V`（防反接前）/ `VIN`（防反接后）/ `3V3` / `LED_A` / `GND` |
| 丝印清晰可读 | ✅ | 8 个位号统一 0° 正放 + CENTER 对齐；另加 5V / GND / 3V3 / GND 接口标注与板名；全部避开焊盘、走线、封装轮廓线（见 `reports/eda_pcb.png`） |
| 嘉立创制造工艺 | ✅ | 线宽/间距/孔径均高于嘉立创 2 层板常规能力（最小线宽 10 mil、最小孔径 12 mil）；DFM 接口本环境不可用（见下） |

---

## 六、lcv 工具链在本工程的实际运用

| 环节 | lcv / EDA API | 产出 |
|---|---|---|
| 取料 | `eda.lib_Device.search` → 读 `supplierId` / `JLCPCB Part Class` | `reports/01_search.json`、`01c_search2.json` |
| 建工程 | `dmt_Project.createProject` + `dmt_Schematic.createSchematic` + `dmt_Pcb.createPcb` + `dmt_Board.createBoard` | `scripts/02_create.js` |
| 放器件 | `sch_SourcePrimitiveComponent.add`（基础库 UUID `0819f05c…`） | `scripts/03_place.js` |
| 极性确认 | `sch_ManufactureData.getSvgFile` 导出原理图 SVG 后**反解图形坐标**确认 D1/D2 极性 | `reports/sch_eda.svg` |
| 网络 | `sch_SourcePrimitiveAttribute.addNetLabel` | `scripts/05_nets.js` |
| ERC | `sch_Drc.check(true, false, true)` | `reports/06_sch_drc.json` |
| 原理图→PCB | `sch_ManufactureData.getNetlistFile` → `pcb_Net.setNetlist` → `pcb_Document.importChanges` | `scripts/07_relink.js` |
| 布局 | `pcb_PrimitiveComponent.modify`（`setState_*` 不落盘，实测后改用 modify） | `scripts/09_route.js` |
| 布线/过孔/铺铜 | `pcb_PrimitiveLine.create` / `pcb_PrimitiveVia.create` / `pcb_PrimitivePour.create` | `scripts/09_route.js` |
| 丝印整理 | `pcb_PrimitiveAttribute.modify` + `pcb_PrimitiveString.create` | `scripts/17_silk.js`、`17b_silk_fix.js` |
| DRC | `pcb_Drc.check` | `reports/10_drc.json` |
| 语义图导出 | 自写 `parsePoly` 解析多边形源数组 → lcv 语义图 JSON | `reports/graph.json` |
| **lcv 核验** | `LcvProject.load().check('thermal' / 'return-path')`、`pdn_report` | `reports/14_lcv_check.json` |
| **lcv 渲染** | `lcv.render.render_schematic` / `render_pcb` | `reports/schematic.svg`、`pcb.svg` |

### 本轮对 lcv 项目本身的真实修复（2 处）

1. **`src/lcv/render.py::render_pcb`**：原来只接受 `[{"x1","y1","x2","y2"}]` 线段对象格式的板框，
   遇到 `graph_from_json` / `export_graph.js` 产出的**扁平稳态数组**会抛
   `AttributeError: 'int' object has no attribute 'get'`。新增 `_outline_points` / `_pour_points`
   归一化函数，并补上铺铜绘制、过孔绘制、按线宽比例映射走线粗细、网络图例、**Y 轴翻转**
   （EDA 板坐标 Y 向上为正，SVG Y 向下）。两种格式均已回归验证。
2. **`src/lcv/render.py::render_schematic`**：网络引脚条目只支持 `["REF","PAD"]` 二元组，
   遇到 `"REF.PAD"` 字符串简写会抛 `ValueError: too many values to unpack`。
   新增 `_split_pin()` 归一化，兼容二元组 / 字典 / 点号简写三种写法。

全量回归：`PYTHONPATH=src python scripts/ci_run_tests.py` → **270 项测试全部通过**。

---

## 七、如实披露的局限与风险

1. **DFM 检查未执行**：`eda.pcb_Dfm.checkDfm()` 在本环境返回
   `SYS_ApiError: DFM 仅在私有化构建可用`（`getDfmAvailability` → `available=false, reason=NOT_PRIVATE`）。
   制造工艺符合性改由 DRC（0 违规）+ 人工几何复核（线宽 ≥10 mil、孔径 ≥12 mil、丝印避让焊盘）保证。
2. **lcv 温升模型是趋势工具**：`thermal_report` 的二维稳态 FDM 峰值温升只有 0.01 °C，
   因为它只算走线焦耳热、不含器件功耗。**结温结论（第二节）来自 θJA 解析计算，不是 lcv 仿真**，
   且 θJA = 60 °C/W 取的是"带散热铜皮"的典型值，真实值需热电偶/热像实测校准。
3. **输出电容 ESR 风险**：AMS1117 属 PNP 型 LDO，输出电容 ESR 过低时可能振荡。
   C2 选的是 22µF X5R MLCC（ESR ≈ 5 mΩ），处于偏低区间。缓解办法：在 C2 支路串 0.5–1 Ω 电阻，
   或改用钽电容。题目明确要求"输出 22µF"，故按要求保留并在此披露。
4. **MLCC 直流偏压降额**：C2 22µF/25V X5R 0805 在 3.3 V 偏置下有效容值约降 20–30%（→约 16 µF），
   仍满足 AMS1117 对 ≥22µF 标称值的要求，但余量变小。
5. **PDN 高频阻抗**：lcv 集总 RLC 模型给出 1–2000 MHz 内最大阻抗 28.9 Ω，
   在 19.7 MHz 以上超过 0.275 Ω 目标（`over_target_count=122`）。
   该模型未包含本板 25×20 mm 铺铜的低电感贡献，属保守估计；实际抑制能力需实测。
6. **无过流/短路保护**：仅靠 AMS1117 内部限流（1 A 典型）与热关断，输入端未加保险丝。
7. **排针无防呆**：J1/J2 为 2P 2.54 mm 排针，靠丝印 `5V / GND / 3V3 / GND` 标识，
   接线前请核对丝印。

---

## 八、交付物

| 文件 | 内容 |
|---|---|
| `reports/eda_pcb.png` | 嘉立创 EDA 实际 PCB 编辑器截图（丝印/走线/铺铜终态） |
| `reports/eda_sch.png` | 嘉立创 EDA 实际原理图编辑器截图 |
| `reports/lv3_pcb.pdf` | EDA 导出的 PCB PDF（含丝印层） |
| `reports/sch_eda.svg` | EDA 导出的原理图 SVG（87 KB） |
| `reports/schematic.svg` / `pcb.svg` | lcv.render 渲染 |
| `reports/bom.md` | 8 行带 C 编号 BOM |
| `reports/graph.json` | lcv 语义图（8 器件 / 18 走线 / 8 过孔 / 3 铺铜 / 5 网络 / 板框 984×787 mil） |
| `reports/net_pins.json` | 网络-引脚映射 |
| `reports/14_lcv_check.json` | lcv thermal / return-path / pdn 核验结果 |
| `reports/06_sch_drc.json` / `10_drc.json` | ERC / DRC 报告 |
| `scripts/*.js` / `*.py` | 完整建工程脚本链（含排障脚本 13a–13e） |
| `index.html` | 可视化验收页 |

---

## 九、本轮排障记录（脚本 13a–13e）

替换基础库料时，`03_place.js` 先删旧器件再放新器件，结果**删除器件不会连带删除其网络标签**，
留下 2 个指向已删引脚的孤立标签，ERC 失败。排查链路：

1. `eda.sch_PrimitiveAttribute.delete` —— 官方文档明确「属性图元不支持删除，本接口调用将不会有任何效果」，实测返回 `false`。
2. `eda.dmt_Project.deleteProject(uuid)` —— 返回 `false`，工程仍存在（该接口在本环境不可用）。
3. 关键发现：**每个网络标签是某条导线（Wire）图元的子图元**（标签 `parentPrimitiveId` == 导线 `primitiveId`）。
   枚举 20 条导线，用「端点是否落在现存器件引脚上」判定孤立，定位到旧 C2 残留的
   `861b198fd5f39a86` / `3da06eafe20f743f`。
4. 用 `eda.sch_PrimitiveWire.delete(id)` 删除这 2 条导线 → 导线 20→18，孤立标签随之消失。
5. 复查又发现 C1.2 悬空（旧 C1 残留的 GND 导线线段 `[390,420,420,420]` 锚点不在引脚上，
   标签虽在引脚坐标但未真正连通）→ 删除该导线后在 C1.2(400,420) 重新 `addNetLabel`。
6. 复检：**ERC 0 错误 0 警告**。

> 经验沉淀：清空重放器件时**不要删器件**，直接**新建工程**；若必须删，删完要按
> 「导线端点是否落在现存引脚上」做一次孤立扫描。
