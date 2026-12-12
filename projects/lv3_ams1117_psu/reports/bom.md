| 位号 | 器件 | 立创C编号 | 封装 | 数量 | 库类型 | 说明 |
|---|---|---|---|---|---|---|
| U1 | AMS1117-3.3 LDO（3.3V/1A，Vdo=1.1V@800mA） | C6186 | SOT-223 | 1 | Basic Part | 5V→3.3V 线性稳压，散热片=3V3 |
| D1 | SS34-SMA 肖特基（3A/40V，Vf≈0.30V@0.6A） | C9900004127 | SMA_L4.3-W2.6-LS5.2 | 1 | Extended Part | 串联防反接 |
| C1 | CL21A106KAYNNNE 10µF ±10% 25V X5R | C15850 | C0805 | 1 | Basic Part | LDO 输入去耦（数据手册要求） |
| C2 | CL21A226MAQNNNE 22µF ±20% 25V X5R | C45783 | C0805 | 1 | Basic Part | LDO 输出电容（数据手册稳定性要求） |
| R1 | 0603WAF3300T5E 330Ω ±1% 100mW | C23138 | R0603 | 1 | Basic Part | 指示灯限流 |
| D2 | 红色 LED 0603 | C9900005314 | LED0603-RD_RED | 1 | Extended Part | 3.3V 电源指示 |
| J1 | 2P 2.54mm 单排针 | C9900015265 | HDR-TH_2P-P2.54-V-M | 1 | Extended Part | 5V 输入（1=VIN_5V，2=GND） |
| J2 | 2P 2.54mm 单排针 | C9900015265 | HDR-TH_2P-P2.54-V-M | 1 | Extended Part | 3.3V 输出（1=3V3，2=GND） |

合计 8 行，**8/8 行均有立创 C 编号**；其中 4 行（U1/C1/C2/R1）为立创**基础库料（Basic Part）**，
D1/D2/J1/J2 在基础库中无同类可选，保留 Extended Part。

> 取料方式：`eda.lib_Device.search()` 按名称检索，从结果 `supplierId` 读 C 编号；
> `JLCPCB Part Class` 字段由库属性直接给出，非人工判断。
