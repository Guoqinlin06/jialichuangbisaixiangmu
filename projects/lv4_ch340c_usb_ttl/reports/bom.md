# Lv.4 CH340C USB 转 TTL 模块 · BOM

板框 1378 × 709 mil（**35.0 × 18.0 mm**），2 层，1 oz 铜，无铅喷锡。

| 位号 | 器件 | 立创C编号 | 封装 | 数量 | 库类型 | 说明 |
|---|---|---|---|---|---|---|
| U1 | CH340C USB 转串口（内置晶振，免外部晶体） | C84681 | SOP-16 | 1 | Extended | USB→UART 桥，V3 脚需按供电模式联动 |
| U2 | ME6211C33M5G-N 3.3V/500mA LDO | C82942 | SOT-23-5 | 1 | Extended | 5V→3.3V，供 3.3V 电平档与排针 |
| D1 | USBLC6-2SC6 ESD 阵列（VBUS + 2 路 I/O） | C2687116 | SOT-23-6 | 1 | Extended | D+/D- 与 VBUS 的 ESD/浪涌防护，flow-through 接线 |
| J1 | Type-C 16P 母座（USB-SMD_TYPE-C16PIN） | C9900004366 | USB-SMD_TYPE-C16PIN-1 | 1 | Extended | 5V 供电 + D+/D-，CC1/CC2 各 5.1kΩ 下拉 |
| J2 | 1×6P 2.54mm 排针 | C492405 | HDR-TH_6P-P2.54 | 1 | Extended | 对外：GND/VCC/TXD/RXD/3V3/5V |
| JP1 | 1×3P 2.54mm 排针（电平选择） | C2937625 | HDR-TH_3P-P2.54 | 1 | Extended | 1-2=5V 档，2-3=3.3V 档 |
| JP2 | 1×2P 2.54mm 排针（V3 联动） | C492401 | HDR-TH_2P-P2.54 | 1 | Extended | 短接=V3 接 VCC（3.3V 档必须短接） |
| R1 | 0603WAF5101T5E 5.1kΩ ±1% | C23186 | R0603 | 1 | **Basic** | CC1 下拉（UFP sink 声明） |
| R2 | 0603WAF5101T5E 5.1kΩ ±1% | C23186 | R0603 | 1 | **Basic** | CC2 下拉 |
| R3 | 0603WAF4700T5E 470Ω ±1% | C23179 | R0603 | 1 | **Basic** | TX 指示灯限流，2.8 mA |
| R4 | 0603WAF4700T5E 470Ω ±1% | C23179 | R0603 | 1 | **Basic** | RX 指示灯限流，2.6 mA |
| C1 | CL21A106KAYNNNE 10µF ±10% 25V X5R | C15850 | C0805 | 1 | **Basic** | VBUS 输入储能 |
| C2 | CL21A106KAYNNNE 10µF ±10% 25V X5R | C15850 | C0805 | 1 | **Basic** | LDO 输出电容 |
| C3 | CC0603KRX7R9BB104 100nF ±10% 50V X7R | C14663 | C0603 | 1 | **Basic** | **V3 脚 100nF 到地（5V 档必需）** |
| C4 | CC0603KRX7R9BB104 100nF ±10% 50V X7R | C14663 | C0603 | 1 | **Basic** | VCC_CH340 高频去耦 |
| D2 | KT-0603R 红色 LED | C2286 | LED-SMD_L1.6-W0.8 | 1 | **Basic** | TX 指示（TXD 低电平点亮） |
| D3 | 19-217/GHC-YR1S2/3T 翠绿 LED | C72043 | LED0603-RD | 1 | Extended | RX 指示（RXD 低电平点亮） |

合计 17 行，**17/17 行均有立创 C 编号**；其中 **8 行（R1/R2/R3/R4/C1/C2/C3/C4）为基础库料**，
D2 也是基础库料（合计 **9 行 Basic**）。

## 选料说明

- **CH340C 而非 CH340G/CH340B**：C 版内部集成晶振与电容，省掉 12 MHz 晶体 + 2×22pF + 1MΩ 反馈电阻，
  是 35×18 mm 小板能塞下的关键；同时省掉晶振也避免了对 D+/D- 的时钟串扰。
- **基础库优先**：电阻/电容/LED 全部落在立创基础库（贴片不额外收上料费）；
  只有 4 颗功能器件（CH340C / LDO / ESD / Type-C）在基础库无同类可选，保留 Extended。
- **D3 风险**：库属性标注 `翠绿 停产`（C72043）。若贴片时缺货，同封装可直换
  `C2986059`（19-217/GHC-YR1S2/6T，同系列同封装）或 `C12624`（KT-0603G，LED0603-RD）；
  三者焊盘完全一致，无需改板（见 SELFCHECK 第七节）。

> 取料方式：`eda.lib_Device.search()` 按名称检索，从结果 `supplierId` 读 C 编号，
> `JLCPCB Part Class` 由库属性直接给出，非人工判断。原始检索记录见
> `reports/01_search.json`、`01d_pick.json`、`01e_more.json`。
