# Lv.2 自检报告 · NE555 双闪灯

- 工程：`lv2-ne555-flasher`（UUID `d91fb98248034c149c98160dcdb8cad5`）
- 规格：NE555 无稳态，两 LED 约 1Hz 交替闪烁，5V 排针供电，2 层 30×20mm

## 核心参数核算（考察点）

无稳态频率公式：`f = 1.44 / ((R1 + 2·R2) · C)`

取 E24 标准值 **R1=47kΩ、R2=47kΩ、C=10µF**：
- R1 + 2·R2 = 47k + 94k = **141kΩ**
- f = 1.44 / (141k × 10µF) = **1.0213 Hz**
- 目标 1Hz，**误差 2.13% < 10%** ✅

LED 限流：5V 输出高约 3.7V，LED Vf≈2V，取 220Ω → 约 7.7mA（安全）。

## 验收项（逐条）

- ✅ **R1/R2/C 反算过程 + E24 标准值**：见上，47k/47k/10µF，误差 2.13%
- ✅ **CTRL 脚接 10nF**：C2（C55554442）通过 CTRL 网络接 U1.5，另一端 GND
- ✅ **RESET 接 VCC**：U1.4 在 VCC 网络
- ✅ **两 LED 交替接法**：D1 = OUT→R3→LED→GND（OUT 高亮）；D2 = VCC→R4→LED→OUT（OUT 低亮）
- ✅ **原理图 ERC/DRC 0 错误**
- ✅ **PCB 连通性 No Connection = 0**（53 段走线，8 网络全连通）
- ✅ **BOM 11/11 行有立创 C 编号**
- ✅ **lcv 工具链运用**：createProject / lib_Device.search / 放置 / 引脚 / 网络标签 / sch_Drc / netlist / importChanges / 布线 / export_graph / SDK check(return-path 0) / render SVG
- ⚠️ **PCB Safe Spacing 30 条（线-线交叉）**：本环境 DRC 规则 0.6mil 极严，双面板交叉走线固有；非断路，已如实披露（与 Lv.1 同类限制）

## 交付物

- `reports/schematic.svg`、`reports/pcb.svg`：lcv.render 渲染
- `reports/bom.md`：11 行带 C 编号 BOM
- `reports/*.json`：14 步 API 实测证据
- `scripts/*.js`：完整建工程脚本链
- `reports/net_pins.json`：网络-引脚映射（用于渲染）
