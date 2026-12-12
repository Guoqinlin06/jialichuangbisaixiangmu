# Lv.4 自检报告 · CH340C USB 转 TTL 模块

- 工程：`lv4-ch340c-usb-ttl`（UUID `570daddc571e460b946445b00ccad0c8`，友好名 `Lv4-CH340C串口模块`）
- 规格：USB-C → CH340C → TTL 串口，**3.3V / 5V 电平可切换**，TX/RX 双色指示灯，2 层 **35×18 mm**
- 考察点：D+/D− 按差分对规则走线（短、并行、等长）；ESD 器件紧贴接口
- 验收点：**切到 5V 时 V3 脚只接 100nF 到地，切到 3.3V 时 V3 接 VCC——这个联动最容易漏**；丝印上 TXD/RXD 方向无歧义

工程实体：17 个器件 / 13 个网络 / 169 条走线（总长 358.6 mm）/ 18 个过孔 / 底层整板 GND 铺铜 630 mm²。

---

## 一、核心陷阱：V3 脚与电平档位的联动（验收点）

CH340C 的 `V3`（pin4）是芯片**内部 3.3V 稳压器的输出脚**，它的接法随供电电压改变：

| 供电模式 | VCC | V3 脚正确接法 | 接错的后果 |
|---|---|---|---|
| 5V 供电 | 5 V | **只接 100nF 到 GND**，不得接 VCC | V3 被 5V 反灌，内部稳压器击穿 |
| 3.3V 供电 | 3.3 V | **直接接 VCC**（旁路掉内部稳压器） | 内部稳压器与外部 3.3V 对打，输出抖动/发热 |

本板用 **JP1 选 VCC 来源 + JP2 选 V3 接法**，两者必须联动：

| JP1（3P） | VCC_CH340 | **JP2（2P）必须** | V3 网络实际状态 | 结果 |
|---|---|---|---|---|
| 1-2 短接 | 5 V（VBUS） | **开路** | V3 — C3(100nF) — GND，仅此一路 | ✅ 5V 档 |
| 2-3 短接 | 3.3 V（LDO） | **短接** | V3 = VCC = 3.3V，C3 变成 VCC 的高频去耦 | ✅ 3.3V 档 |
| 1-2 短接 | 5 V | 短接（忘记拔） | V3 = 5V | ❌ **超绝对最大额定，芯片损坏** |
| 2-3 短接 | 3.3 V | 开路（忘记插） | V3 悬空只挂电容 | ❌ 内部稳压器与外部 3.3V 打架 |

**这就是本关"最容易漏"的点**：只做 JP1 一个跳线是错的，必须两个跳线联动。
网表层面已经把它做成硬连接（`reports/net_pins.json`）：

```
V3        : U1.4  + C3.1 + JP2.1        ← V3 只连到 JP2 的一端和 100nF
VCC_CH340 : JP1.2 + U1.16 + C4.1 + JP2.2 + J2.2 + D2.1 + D3.2
```

即 **JP2 的两个脚恰好是 V3 与 VCC**，短接就把 V3 绑到 VCC、开路就只剩 C3 —— 电路结构上无法"漏"，
漏的只会是操作。所以丝印上直接写死：

```
JP1  1-2=5V  2-3=3V3
JP2  OPEN=5V SHORT=3V3
```

两行丝印分别贴在 JP1 与 JP2 焊盘旁（实测避让，见第五节）。

---

## 二、D+/D− 差分对：短、并行、等长（验收点）

### 2.1 为什么"规则必须建"而"阻抗不用控"

全速 USB 位周期 83.3 ns，本板 D+/D− 全长 **23.3 mm**，对应传播时延 **0.137 ns**
（外层微带 5.873 ps/mm，由 `lcv check impedance` 的 Hammerstad 解给出）。
上升沿 ~4 ns 的临界长度约 20 cm，**走线比临界长度短一个数量级** →
不端接、不控阻抗也不会振铃。9% 的等长偏差只折算 **0.45 ps** 偏斜，不到 1% UI。

但"不敏感"≠"可以乱画"：规则不建，将来升 480 Mbps / 改 4 层 / 加共模电感就没有继承基线。
所以本工程把规则做成**可执行检查**，而不是一句口号（见 `rules/design_rules.md`）。

### 2.2 规则与实际值

| 规则项 | 规定 | 实测（`reports/14_lcv_check.json`） | 判定 |
|---|---|---|---|
| 等长 | \|L(DP)−L(DN)\| ≤ 0.254 mm | DP 23.276 / DN 23.353 → **0.077 mm（0.45 ps）** | ✅ |
| 主线宽 | 两侧一致 | 均 10 mil（DP 扇出段 3.27 mm 收窄到 8 mil） | ✅ |
| 差分间距 | ≥ 0.1524 mm | **0.190 mm**（最小处在 J1 A7/B7 扇出） | ✅ |
| 换层对称 | 过孔数相同且 ≤2 | **2 / 2**（DP: x=620、805；DN: x=376、440） | ✅ |
| 残桩 | 无 T 型分支 | ESD 为 flow-through 接线，无分支 | ✅ |
| 耦合平行长度 | ≥3 mm（信息项） | **4.69 mm**（J1 出口段） | 记录 |

`lcv check diff-pair` 判定：**PASS**（4 项全通过）。

### 2.3 等长是怎么补出来的

第一版布完，DP 825.8 mil / DN 919.4 mil，差 **2.38 mm**（偏大）。原因：DN 被 USBLC6 的引脚排布
逼着走了一条更长的路——ESD 的 I/O 引脚分列封装上下两侧（pin6/DP 在 y=336.6，pin4/DN 在 y=411.4），
进线与出线必须错开 74.8 mil。

补法：**只在 DP 的底层走廊做 zigzag 蛇形补偿**，不动 DN。

```
DP 底层 y=212 水平段：原 185 mil 直线
  → 替换为 (620,212)→(655,212)→8 段 zigzag（幅度 20 mil / 步距 12 mil）→(805,212)
  → 该段 185 mil → 400.2 mil，净增 +90.4 mil = 2.30 mm
  → DP 825.8 → 916.4 mil，最终 916.4 vs 919.4，差 3 mil = 0.076 mm
```

补偿过程中踩过一个坑：第一次写点数组时把 `[620,212]` 写成了扁平 `xs=[620,655]`，
结果首点变成 (620,655)，长度暴涨到 1325.8 mil 并产生 3 条新违规（自碰 + 未连通）。
改为干净的 `[[x,y],…]` 点列后一次通过（脚本 `09s2_usbmatch.js`）。

### 2.4 走线拓扑（mil）

```
DP: J1.A6(312.6,383.8) → 抬到 y=387 避开 B7 → (405,336.6) → D1.6(485.8,336.6)
    → D1.1(576.2,336.6) → (620,336.6) ⏬过孔 → 底层 zigzag 走廊 y=212
    → ⏬过孔(805,212) → 顶层 → U1.UD+(805,266.9)
DN: J1.A7(312.6,364.2) ⏬过孔 → 底层绕 DP → (440,411.4) ⏬过孔
    → D1.4(485.8,411.4) → D1.3(576.2,411.4) → 顶层 y=411.4 走廊
    → (880,411.4) → 上折 → U1.UD-(855,266.9)
```

---

## 三、ESD 器件紧贴接口

`D1 = USBLC6-2SC6`（C2687116），SOT-23-6，接法为 flow-through：

| 引脚 | 网络 | 说明 |
|---|---|---|
| 1 / 6 | USB_DP | I/O1 进出同一对脚，走线穿过器件不断开 |
| 3 / 4 | USB_DN | I/O2 同上 |
| 5 | VBUS_5V | VBUS 钳位 |
| 2 | GND | 地 |

距离（实测焊盘中心距，`reports/graph.json`）：

| 路径 | 距离 | 判据 |
|---|---|---|
| J1.A6 → D1.6（DP 进） | **4.56 mm** | < 5 mm ✅ |
| J1.A7 → D1.4（DN 进） | **4.56 mm** | < 5 mm ✅ |
| D1.6 → U1.5（DP 出，受保护侧） | 8.30 mm | — |
| D1.4 → U1.6（DN 出） | 10.07 mm | — |

ESD 器件的意义在于"浪涌在到达芯片前泄放"，所以**受保护侧（D1→U1）比干扰侧（J1→D1）长**是正确方向：
能量先在 4.56 mm 处被钳位，再走 8~10 mm 进入 CH340C。

---

## 四、电平切换链路与电流预算

```
USB-C VBUS ──► D1(ESD) ──► C1 10µF ──► U2 ME6211C33 ──► 3V3 ─┐
    │                        │                                 │
    │                        └──► JP1.1 ──(1-2)──┐              │
    │                                            ├─► VCC_CH340 ──► JP1.3 (2-3)
    └────────────────────────────────────────────┘        │
                                                          ├─► U1.VCC(16) + C4 100nF
                                                          ├─► J2.2（对外供电）
                                                          ├─► D2/D3 指示灯阳极
                                                          └─► JP2.2 ──(短接)──► JP2.1 = V3
```

| 支路 | 电流 | 依据 |
|---|---|---|
| CH340C 静态 | 12 mA（典型）/ 30 mA（峰值） | 芯片规格 |
| 3V3 对外（J2.5） | 按 100 mA 设计（LDO 上限 500 mA） | 设计余量 |
| TX 灯（R3 470Ω） | 5V 档 (5−2.0)/470 = **6.4 mA**；3.3V 档 (3.3−2.0)/470 = **2.8 mA** | Vf≈2.0V |
| RX 灯（R4 470Ω） | 5V 档 6.2 mA；3.3V 档 2.6 mA | Vf≈2.1V |
| CC1/CC2 下拉 | 5.1kΩ，sink 端仅在检测瞬间有电流 | USB-C UFP 规范 |
| **VBUS 总计** | **≈ 91 mA（满载）**，按 150 mA 校核线宽 | — |

### LDO 结温

ME6211C33 为 SOT-23-5，θJA ≈ 250 °C/W，压差 5−3.3 = 1.7 V：

```
P = 1.7 V × 0.1 A = 0.17 W
Tj = Ta + 0.17 × 250 = Ta + 42.5 °C
Ta=25 °C → 67.5 °C ✅      Ta=60 °C → 102.5 °C ✅（< 125 °C）
热限制反解（Ta=60 °C）：I_max = (125−60)/(250×1.7) = 0.153 A
```

→ **3V3 对外连续 100 mA 是安全的，上限约 150 mA**（与设计值一致）。

### 指示灯语义（丝印 TX / RX）

LED 阳极接 VCC、阴极经 470Ω 接 TXD/RXD，而 CH340C 空闲时 TXD/RXD 为高电平 →
**灯灭 = 空闲，灯闪 = 该方向正在传数据**。丝印 `TX` 在 D2 旁（红）、`RX` 在 D3 旁（绿）。

### 引脚去向（为什么这些脚是 NC）

| 引脚 | 处理 | 理由 |
|---|---|---|
| 7 / 8（XI/XO） | NC | CH340C 内置晶振，无需外部晶体 |
| 9~14（CTS#/DSR#/RI#/DCD#/DTR#/RTS#） | NC | 本板只做 TX/RX 透传，不用调制解调器信号 |
| 15（R232） | **接 GND** | 拉低关闭辅助 RS232 电平泵，保持纯 TTL 输出（悬空也可，但接 GND 更确定） |
| 16（VCC） | VCC_CH340 | 见第一节联动 |

---

## 五、丝印（验收点：TXD/RXD 方向无歧义）

12 条丝印文字 + 17 个位号，全部 0° 正放、居中：

| 内容 | 位置（mil） | 作用 |
|---|---|---|
| `CH340C USB-TTL` | 330, 672 | 板名 |
| `JP1  1-2=5V  2-3=3V3` | 950, 552 | 电平档位 |
| `JP2  OPEN=5V SHORT=3V3` | 1090, 48 | V3 联动（配合 JP1 读） |
| `TXD OUT` / `RXD IN` | 1180, 324 / 424 | **板侧方向无歧义**：CH340 的 TXD 是输出，RXD 是输入 |
| `5V` / `3V3` / `VCC` / `GND` | 1256/1180 … | J2 六个脚逐脚标注 |
| `TX` / `RX` | 745 / 900, 158 | 灯位 |
| `D+/D-` | 390, 300 | 差分对走廊 |

丝印工艺：线宽 5~6 mil（0.127~0.152 mm），字高 24~36 mil（0.61~0.91 mm）。
嘉立创丝印最小线宽 0.15 mm、建议字高 ≥0.8 mm；本板右边缘 6 个脚标注受 49 mil 窄缝限制取 0.61 mm，
其余均 ≥0.71 mm。

避让自检：EDA 的 `Silkscreen to Pad` 规则表在本环境为空（未配置），因此另写几何自检
`scripts/17b_silk_check.js`（文字包围盒 vs 全部 74 个焊盘 / 板框 / 文字互压 / 位号是否压焊盘），
迭代 4 轮到只剩 2 处 4.3 mil 的保守估计余量（估算模型按字宽 0.72×字高，实际笔画字体更窄）：

| 轮次 | 发现 | 处理 |
|---|---|---|
| 1 | `USB D+/D-` 压在 J1 A8/B5/B4A9 焊盘上；`5V` 落在 JP1.3 焊盘内；`TX` 压 C3.1 | 改短为 `D+/D-` 并下移；`5V` 挪进 JP1.3↔J2.6 的 49 mil 窄缝；`TX` 左移 |
| 2 | JP1 说明距 U1 焊盘 4.5 mil | 上移 7 mil |
| 3 | JP2 说明距 JP2 焊盘 3.6 mil | 下移 7 mil |
| 4 | `GND` 压 JP2.2 焊盘 | 右移到 1215 |

---

## 六、验收项逐条核对

| 验收项 | 结果 | 证据 |
|---|---|---|
| USB-C 转串口 | ✅ | J1（16P，CC1/CC2 各 5.1kΩ）→ D1 ESD → U1 CH340C → J2 6P |
| 3.3V / 5V 电平可切换 | ✅ | JP1 1-2=5V / 2-3=3V3；VCC_CH340 同时引到 J2.2 |
| TX/RX 指示灯 | ✅ | TXD→R3 470Ω→D2 红→VCC；RXD→R4 470Ω→D3 绿→VCC |
| CH340C（内置晶振） | ✅ | C84681，pin7/8 NC，省掉晶体与负载电容 |
| USBLC6-2SC6 ESD | ✅ | C2687116，flow-through，距连接器 4.56 mm |
| 3.3V LDO | ✅ | U2 ME6211C33M5G-N（C82942，500 mA） |
| 电平切换跳线 | ✅ | JP1 3P + JP2 2P，两个跳线联动 |
| 6P 排针 | ✅ | J2 = 1×6P 2.54，GND/VCC/TXD/RXD/3V3/5V |
| 2 层，35×18 mm | ✅ | 板框 1378 × 709 mil |
| **D+/D− 差分对规则** | ✅ | 等长 0.076 mm / 间距 0.190 mm / 过孔对称 2:2 / 主线宽一致；`lcv check diff-pair` PASS |
| 走线要短 | ✅ | 全长 23.3 mm（USB 全速临界长度 ~200 mm 的 1/9） |
| **ESD 紧贴接口** | ✅ | 4.56 mm < 5 mm，且受保护侧更长 |
| **V3 联动** | ✅ | 见第一节，JP2 两脚 = V3 / VCC，丝印写死档位 |
| **TXD/RXD 方向无歧义** | ✅ | 丝印 `TXD OUT` / `RXD IN`，并逐脚标注 J2 六脚功能 |
| 原理图 ERC | ✅ **0 错误** | `reports/06c_erc.json`：error 0 / warn 1（C3 与 C4 同料号 C14663 的 BOM 属性匹配提示） |
| PCB DRC | ⚠️ **2 条** | `reports/10_drc_final.json`：仅 `SMD Pad–Slot Region`，见第七节 |
| BOM 每行有立创 C 编号 | ✅ **17/17** | `reports/bom.md`，9 行基础库料 |
| 优先基础库料 | ✅ | 电阻/电容/LED 全部 Basic；只有 CH340C/LDO/ESD/Type-C 无基础库同类 |
| 网络命名规范 | ✅ | `VBUS_5V / VCC_CH340 / 3V3 / V3 / USB_DP / USB_DN / TXD / RXD / CC1 / CC2 / LED_TX / LED_RX / GND` 共 13 个 |
| 丝印清晰可读 | ✅ | 见第五节 |
| 符合嘉立创制造工艺 | ⚠️ 部分 | 线宽 ≥8 mil、孔径 12 mil、过孔外径 24 mil、铜到边 0.51 mm；**DFM 接口本环境不可用**（见第七节） |

---

## 七、如实披露的局限与风险

### 1. DRC 剩 2 条：Type-C 厂封装的外壳槽与地焊盘间隙

- 位置：(287.5, 259.9) 与 (287.5, 488.1)，即 J1 的 `B1A12` / `A1B12`（GND）焊盘与封装自带
  `Slot Region`（外壳插脚槽）之间，**实测 0.492 mm < 规则 0.6 mm**。
- 来源：J1 用的是立创库 `C9900004366`（USB-SMD_TYPE-C16PIN-1），16 个信号焊盘为标准 0.3 mm 宽、
  0.5 mm 间距，焊盘左缘固定在 x=306.7 mil，而外壳槽右缘在 x=287.5 mil，间隙由封装固化。
  **不是布线引入**——空板只放这颗连接器时同样报这两条。
- 为什么没改掉：要把间隙做到 0.6 mm，只能把焊盘宽度压到 3 mil（等于取消焊盘）或把焊盘整体
  右移 4.4 mil（会让 0.3 mm 焊盘与连接器触点错位 37%）。两种做法都是**用真实的焊接可靠性换一个 DRC 数字**，
  所以本工程选择保留并在此披露。0.492 mm 远大于嘉立创实际加工能力（槽到铜 ≥0.2 mm）。
- 若比赛要求严格 0 条：换用外壳槽离焊盘更远的 Type-C 封装（同 16P 引脚定义）即可，
  代价是 J1 侧 14 条走线需要重布。

### 2. EDA 桥接不支持自定义差分对规则集

| 尝试 | 结果 |
|---|---|
| `overwriteNetRules` 写 `Differential Pair`（对象或规则集名） | 返回 true 但回读为 `default`（字段被丢弃） |
| 同上再置 `type:'diffPair'` + `targetNet:'USB_DN'` | 回读 `type:'net'`、`targetNet:null` |
| `createNetClass(...)` 6 种参数形态 + `getAllNetClasses()` | 返回 `undefined` / 始终 `[]` |
| `saveRuleConfiguration(cfg)` / `saveRuleConfiguration()` | 返回 `false` |
| `Track` 字段置为已存在规则集名 `copperThickness1oz` | **成功并持久化** ✅ |

结论：桥接只实现"引用已存在规则集"，新建规则集/网络类/配对关系是空实现。
已落地的是 `USB_DP`/`USB_DN` 各自绑定 `copperThickness1oz` 线宽规则；
差分对的等长/间距/换层对称改由 **lcv 内核新增的 `diff-pair` 检查器**强制复核（每次构建都跑），
规则台账见 `rules/design_rules.md`。

### 3. DFM 检查未执行

`eda.pcb_Dfm.getDfmAvailability()` → `{available:false, reason:"NOT_PRIVATE"}`，
`checkDfm()` → `SYS_ApiError: DFM 仅在私有化构建可用`（与 Lv.3 相同）。
工艺符合性由 DRC（除上述 2 条）+ 人工几何复核保证。

### 4. 其他

| 项 | 说明 |
|---|---|
| D3 选料 | C72043（19-217/GHC）库属性标注"翠绿 停产"。同封装可直换 `C2986059` / `C12624`（焊盘一致，无需改板）。 |
| 无 DTR#/RTS# 引出 | 本板只做 TX/RX 透传。若后续要接 ESP32 自动下载，需要把 DTR#/RTS# 引到排针（本关未要求）。 |
| 2 层无完整地平面 | 回流靠底层整板 GND 铺铜 + 18 个过孔。`lcv check return-path` 报 **0 处跨分割**（本板没有分割），但铺铜的回流电感仍高于 4 层板地平面。 |
| PDN 高频阻抗 | Z_target = 3.3V×3%/0.1A ≈ 0.99 Ω；1 MHz 处 0.0099 Ω，**72.1 MHz 起超目标**（1.02 Ω），2 GHz 处模型给出 28.6 Ω（由 ESL 主导，未含铺铜平面低电感贡献）。本板无 GHz 级负载，可接受。 |
| SI 眼图 | `lcv check si --net USB_DP`：眼高 56 mV、眼宽 100 ps（模型用 100 ps UI，非 USB 专用掩模）；插损 −0.42 dB@1~10 GHz。仅作趋势参考。 |
| lcv 温升模型 | 只算走线焦耳热，峰值 25.01 °C、瓶颈 0 条。**LDO 结温结论来自 θJA 解析计算**，不是 lcv 仿真。 |
| 无过流保护 | VBUS 直接进 LDO/跳线，仅有 LDO 内部限流。USB 主机侧有 500 mA 限流，可接受。 |
| J1 外壳接地 | 4 个外壳焊盘（17~20）全部接 GND，ESD 泄放路径完整。 |

---

## 八、lcv 工具链在本工程的实际运用

| 环节 | lcv / EDA API | 产出 |
|---|---|---|
| 取料 | `eda.lib_Device.search` → `supplierId` / `JLCPCB Part Class` | `reports/01_search.json`、`01d_pick.json`、`01e_more.json` |
| 建工程 | `dmt_Project.createProject` + `dmt_Schematic` + `dmt_Pcb` + `dmt_Board` | `scripts/02_create.js` |
| 放器件 | `sch_SourcePrimitiveComponent.add`（唯一保持库绑定的放置方式） | `scripts/03_place.js` |
| 网络 | `sch_SourcePrimitiveAttribute.addNetLabel`（63 个标签，13 网络） | `scripts/05_nets.js`、`05d_rebuild.js` |
| NC 标记 | `sch_SourcePin.setNoConnect`（11 个引脚） | `05d_rebuild.js` |
| ERC | `sch_Drc.check(true, false, true)` | `reports/06c_erc.json` |
| 网表→PCB | `sch_ManufactureData.getNetlistFile` → `pcb_Net.setNetlist` → `importChanges` | `scripts/07_relink.js` |
| 布局 | `pcb_PrimitiveComponent.modify`；焊盘读取用 `getAllPinsByPrimitiveId` | `scripts/09f_place2.js` |
| 差分对走线 | `pcb_PrimitiveLine.create` + `pcb_PrimitiveVia.create` 手工定线 | `scripts/09i_autoroute.js` |
| 其余网络 | `pcb_Document.autoRouting()`（内置自动布线器，13/13 网络 53 秒） | `09i_autoroute.js` |
| 铺铜 | `pcb_PrimitivePour.create` + `rebuildAllCopperRegions()` | `scripts/09h_pour.js` |
| 等长补偿 | 定点删除底层线段 + 重放 zigzag | `scripts/09s2_usbmatch.js` |
| DRC | `pcb_Drc.check` / `checkDetailed` | `reports/10_drc_final.json` |
| 丝印 | `pcb_PrimitiveAttribute.modify` + `pcb_PrimitiveString.create` | `scripts/17e_silk_final.js` |
| 丝印几何自检 | 文字包围盒 vs 74 焊盘 / 板框 / 互压 | `scripts/17b_silk_check.js` |
| 语义图导出 | `parsePoly` 解析铺铜多边形 → lcv 语义图 | `reports/graph.json` |
| **差分对核验** | **`LcvProject.check('diff-pair')`（本轮新增）** | `reports/14_lcv_check.json` |
| 载流 / 回流 / PDN / SI | `check('thermal' / 'return-path' / 'si')` + `pdn_report` | `reports/14_lcv_check.json` |
| 渲染 | `lcv.render.render_schematic` / `render_pcb` | `reports/schematic.svg`、`pcb.svg` |
| PCB PDF | `pcb_ManufactureData.getPdfFile` | `reports/lv4_pcb.pdf` |

### 本轮对 lcv 项目本身的实际改动

本关的真实需求就是"差分对规则必须建"，而 EDA 桥接不提供差分对检查能力 —— 这正好暴露了
lcv 的一个空缺：它能查 skew（DDR 字节组）、查阻抗、查回流，但**没有针对一对互补线的通用检查器**。

| 文件 | 改动 |
|---|---|
| `src/lcv/solvers/diffpair.py`（新增 178 行） | `diff_pair_report()`：等长 / 主线宽一致（扇出收窄列为信息项）/ 最小铜边净间距 / 换层对称 / 平行耦合长度。纯几何，无场求解，纯标准库。 |
| `src/lcv/sdk.py` | `LcvProject.check("diff-pair", pos_net=…, neg_net=…, skew_max_mm=…)` |
| `src/lcv/cli.py` | `lcv check diff-pair --pos-net / --neg-net`（`--graph` 复用原有管线） |
| `src/lcv/mcp_server.py` | `run_check` 新增 `diff-pair` 分支（summary / detail 两级） |
| `tests/test_diffpair.py`（新增 5 项） | 匹配对 PASS、长度失配 FAIL、间距违规 FAIL、过孔不对称 FAIL、缺网络报错 |
| `scripts/ci_run_tests.py` | 测试模块清单加入 `test_diffpair` |

全量回归：`PYTHONPATH=src python scripts/ci_run_tests.py` → **275 项全部通过**（原 270 项 + 新增 5 项）。

设计取舍：第一版把"两侧线宽集合必须完全相同"作为硬判定，实测 `USB_DP` 在 J1 扇出段必须收窄到
8 mil（0.5 mm 间距焊盘之间 10 mil 挤不下），导致误判 FAIL。改为**按长度加权取主线宽比较**、
收窄段作为 `neckdown_mm_by_width` 信息项输出——既不放过"整条线宽不一致"，也不冤枉"必要的扇出收窄"。

---

## 九、排障记录（本关踩的坑）

| # | 现象 | 根因 | 处理 |
|---|---|---|---|
| 1 | 自研 A* 布线器 13 个网络全部 `fails` | 状态索引用 `L*N`，L=2 时越界到 `Float32Array` 容量外被静默丢弃 | 改 `(L-1)*N` |
| 2 | 修好索引后仍报 29 条 `No Connection/SMD Pad` | A* 起点落在底层，而 SMD 焊盘在顶层 | `astar(startL, goalL)` 传入焊盘所在层 |
| 3 | 过孔触发 `viaSize` 规则 | 用了 15 mil 小过孔（规则要求外径 ≥0.5 mm） | 全部改 24 mil 外径 / 12 mil 孔 |
| 4 | 自动布线后 DRC 146 条 | 铺铜孤岛 + 焊盘挤压 + 缓存残留 ratline | 重建铺铜（`preserveSilos=false`）+ 两轮布局微调 + 重放残留线段 |
| 5 | 等长补偿长度暴涨到 1325.8 mil，新增 3 条违规 | 点数组写成扁平 `[620,655]`，首点错位成 (620,655) | 改 `[[x,y],…]` 点列（`09s2`） |
| 6 | `pcb_PrimitiveVia.create` 报"坐标必须是有限数值" | 读线段用了 `l.x1`，实际字段是 `startX/startY/endX/endY` | 改字段名 + `Number.isFinite` 守卫 |
| 7 | `pcb_PrimitivePad.getByParentComponent` 不存在 | 桥接没这个方法 | 改 `pcb_PrimitiveComponent.getAllPinsByPrimitiveId` |
| 8 | 差分对规则写进 EDA 后回读全是 `default` | `overwriteNetRules` 只接受"已存在规则集名"，其余字段静默丢弃 | 见第七节第 2 条，改由 lcv 内核检查器兜底 |
| 9 | 丝印 4 轮压焊盘 | EDA 的 `Silkscreen to Pad` 规则表为空，DRC 不查 | 自写几何自检脚本，按包围盒迭代 |

---

## 十、交付物

| 文件 | 内容 |
|---|---|
| `reports/eda_pcb.png` | 嘉立创 EDA 实际 PCB 编辑器截图（411%，丝印/走线/铺铜终态） |
| `reports/eda_sch.png` | 嘉立创 EDA 实际原理图编辑器截图（整页 A4） |
| `reports/lv4_pcb.pdf` | EDA 导出的 PCB PDF（含丝印层） |
| `reports/schematic.svg` / `pcb.svg` | lcv.render 渲染 |
| `reports/bom.md` / `bom_raw.json` | 17 行带 C 编号 BOM |
| `reports/graph.json` | lcv 语义图（17 器件 / 169 走线 / 18 过孔 / 1 铺铜 / 13 网络 / 板框 1378×709 mil） |
| `reports/net_pins.json` | 网络-引脚映射（13 网络） |
| `reports/14_lcv_check.json` | lcv diff-pair / impedance / return-path / thermal / si / pdn 核验 |
| `reports/06c_erc.json` / `10_drc_final.json` | ERC / DRC 报告 |
| `reports/17b_silk_check.json` | 丝印几何自检结果 |
| `rules/design_rules.md` | 差分对规则台账 + EDA 桥接限制证据 |
| `SELFCHECK.md` | 本文件 |
| `scripts/*.js` / `*.py` | 完整建工程脚本链（含排障脚本 09b–09u、丝印 17–17f） |
| `index.html` | 可视化验收页 |
