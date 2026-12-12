# lcv — 嘉立创 EDA 版图验证与修复工具链

[![lcv regression CI](https://github.com/Guoqinlin06/jialichuangbisaixiangmu/actions/workflows/ci.yml/badge.svg)](https://github.com/Guoqinlin06/jialichuangbisaixiangmu/actions/workflows/ci.yml)

> 面向 `.eprj3` 工程的签核前快速检查与闭环修复工具：一份几何/网表内核，挂接多个物理场求解器，"检测 → 修复 → 复验"闭环写回工程。

**话题：#嘉立创EDA AI 生态热身赛**

---

## 0. 当前状态（如实标注）

> **v1.0——15 项验收完成 + 8.2 部分完成（演示视频待定案），阶段5十轮深度优化完成（275 项测试通过）。** 核心/进阶/加分项 15 项全部达成；8.2 的开源仓库、中文 README、话题、4 测试案例均已就绪，唯演示视频按作者要求暂缓。GitHub Actions CI 在 Python 3.10/3.11/3.12 三版本全绿（见徽章）。五阶段执行见 [阶段5十轮优化计划](docs/阶段5十轮深度优化计划.md)，升级明细见 [深度升级执行报告](docs/深度升级执行报告.md)。
> **演示视频暂缓**：作者要求项目完全定案、明确确认后再最终制作；现有 `docs/demo.html` 等仅为预生成草稿，不作为最终交付依据。详见 [目标验收表](docs/目标验收表.md) 8.2 状态。
> 每个验收项的实时状态见 [目标验收表](docs/目标验收表.md)。

| 项目 | 状态 |
|---|---|
| 仓库骨架 / 验收表 | ✅ 已建立 |
| CLI 能力探针（阶段 1） | ✅ 完成，走线/过孔/铜皮增删改实测全通过 |
| 语义图底座 / 叠层阻抗 / 高速通道（核心，阶段 2） | ✅ 已实现，案例 A 端到端闭环通过 |
| 事务护栏（快照/网表等价/DRC复验/回滚/3轮上限） | ✅ 已实现 + 11 项回归测试通过 |
| SI-PI / 电热 EMI / BGA-ECO（进阶，阶段 3） | ✅ 已实现，案例 B/D 进阶报告通过 |
| 制造包反向核验（加分，阶段 4） | ✅ 已实现，真实 Gerber 五类错误拦截率 100% |
| 三形态（CLI / Python SDK / MCP） | ✅ 三形态均跑通案例 A，结果一致 |
| 深度升级（v0.6） | ✅ 真实DRC护栏 / 闭环写回EDA / 真实网表基准 / 双通道门禁 |
| 追加升级（v0.7） | ✅ 制造包离线通道 / 语义重建42网络 / 五类错误真实注入 |
| 补字面缺口（v0.8） | ✅ EMI辐射点 / ERC护栏 / 3轮上限+原子回滚 |
| 补验收落差（v0.9） | ✅ DDR飞行时间 / SI眼图噪声串扰 / ECO一键写回 |
| v1.0-rc1 补最后遗漏 | ✅ 钢网GTP/GBP解析 / 阻抗规划反解，16项验收字面全覆盖，81项测试通过 |
| 阶段5 · 十轮深度优化 | ✅ 修复6个真bug，测试 85→117 项，每轮独立提交推送 |
| 分级测试集 Lv.1→Lv.4 | ✅ 四块真实板全流程（Type-C 指示 / NE555 / AMS1117 / CH340C），每关暴露能力缺口并回补内核 |
| v1.1 · 差分对检查器 | ✅ `check('diff-pair')`：等长/主线宽/净间距/换层对称/耦合长度，CLI+SDK+MCP 三形态，测试 270→275 |
| 补齐阶段1-4降级项 | ✅ 4.2 离散电阻网格IR-Drop + 7.1 .eprj3解析(全主要图元,官方format validate 0 error)，测试逐轮扩充 |
| CI 修复 | ✅ 原42次运行全因YAML语法错误失败(测试从未执行)，抽离脚本后 run#43 三版本全绿 |

## 1. 定位与边界

- **定位**：签核前的**快速检查**工具，不是商业场求解器的替代品。
- **精度策略**：每个求解器对标商业/权威工具后**披露偏差**，让用户知道可信区间；只做"提前发现问题 + 给出可复验的修复建议"。
- **模型接入（可选）**：默认**不调用大模型、零推理成本、不上传工程数据**；检查/修复核心全程本地。另提供两层可选 AI 能力，需显式开启：
  - **工具被调用**：`lcv mcp serve` + `lcv mcp manifest` 导出工具清单，供 DeepSeek/通义/Kimi/智谱/豆包/文心/混元等国内大模型的 Agent 通过 function calling 调用（工具自身仍不调模型）；
  - **工具调模型**：`lcv ai explain|suggest|ask|agent` 通过统一 OpenAI 兼容适配层调用 11 家接入商（DeepSeek/通义/Kimi/智谱/豆包/文心/混元/MiniMax/硅基流动/**OpenAI ChatGPT 全系列**/Ollama，或自定义 base_url）。**适配所有模型**靠两点：`lcv ai models --live --provider <厂商>` 经 GET /models 实时拉取该账号全部模型；`--model` 接受任意模型 ID 直通（含未来新模型），不硬编码白名单。**会把所选报告发给第三方模型端点**，本地 Ollama 不上传数据；未配置 API Key 时自动禁用。其中 `lcv ai agent` 是 **Function Calling 闭环**：模型决定调用 lcv 七工具中的哪一个，lcv 执行后把结果回喂模型，直到给出最终答复（`--max-rounds` 限轮次；修复类仍遵循先 dry-run 后 commit 的护栏）。

详见 [AI 能力说明](docs/AI大模型适配.md)。

## 2. 统一内核与七个方向

七个方向共用同一份 `.eprj3` 几何与网表内核，不各自重复建模：

| 档位 | 编号 | 方向 |
|---|---|---|
| 核心 | 1 | 版图语义图底座（空间索引 + 按需切片 + 事务快照） |
| 核心 | 2 | 叠层与阻抗规划（含跨分割回流排查） |
| 核心 | 3 | 高速通道核查（DDR 拓扑 / 飞行时间 / Skew 修复） |
| 进阶 | 4 | SI/PI 联合分析（S 参数 / 眼图 / IR-Drop / 目标阻抗） |
| 进阶 | 5 | 电—热—EMI 物理场快速求解与版图优化 |
| 进阶 | 6 | 高密度 BGA 扇出与约束驱动 ECO 局部重布线 |
| 加分 | 7 | 制造几何反向提取与生产包全等价核验 |

**降级条款**：进阶/加分项若进度吃紧，可降级为"只检测并出报告"，不影响核心验收。

## 3. 闭环与五道护栏

闭环五步：锁定快照 → 检测 → 生成修复方案 → Dry-Run 预览 → 提交并复验。

五道安全保障（让 Agent 敢动真实工程）。其中前 3 项是每次 `dry_run`/`commit`
实际产出的 `guards` 列表项（见 `outputs/fix_commit.json` 的 3 条 passed），
后 2 项是事务级机制、不以 guard 条目形式出现——这是"五道"与"三道"两种口径的来由：

1. 锁定对象哈希不变（guard: `locked_hash`）
2. 网表等价核验（guard: `netlist_equiv`）
3. DRC/ERC 复验（guard: `drc_recheck`；ERC 为可选第四道，仅在提供 .enet 时接入）
4. 失败原子回滚（事务机制，非 guard 条目）
5. 最多 3 轮迭代上限（事务机制，非 guard 条目）

## 4. EDA 接入

- **主通道**：嘉立创 EDA 专业版官方 CLI（`lceda-pro`），通过 `doc api` 实测签名、每次检查顶层 `ok` 与 `invoke` 业务结果。
- **降级/交叉校验**：`.eprj3` 离线解析。
- **双通道一致性**：构图后比对器件数 / 网络数 / 走线总长 / 铜皮面积 / 过孔数，超阈值拒绝写回。

## 5. 命令（CLI 已实现）

> **前置**：下列 `lcv ...` 简写需先 `pip install -e .` 且Scripts 目录在 PATH；
> 未安装或 PATH 不含时，把所有 `lcv ` 替换为 `python -m lcv.cli ` 即可（功能完全相同，已逐条实测）。

```
lcv graph build <case.json>              # 构图 + 落快照
lcv check ddr-skew|impedance|return-path --graph <case.json> --report <out.json>
lcv fix ddr-skew|return-path --graph <case.json> --dry-run   # 护栏预演，不写盘
lcv fix ddr-skew --graph <case.json> --commit --output <fixed.json>
lcv diff <before.json> <after.json>       # 前后量化对照
lcv rollback --to <hash>                  # 验证回滚点(快照存哈希/指标; 真正回滚在事务层自动完成)
bash scripts/reproduce_dual_channel_live.sh  # 真实EDA会话双通道实测（两条独立API路径+门禁）
lcv dual-check --channel-a a.json --channel-b b.json  # 对两份导出做双通道门禁比对
lcv plan 50 --height 0.2 --er 4.5           # 阻抗规划：目标50Ω反推线宽/线距
lcv check ddr-skew --graph outputs/case_a_before.json  # 报告含 fly-by 飞行时间核查
lcv check emi --graph outputs/case_a_before.json   # EMI 辐射点（跨分割环路 + 开关节点）
lcv eco --graph before.json --net NET0 --path "x1,y1;x2,y2" --alt-graph offline.json --session <id>  # ECO一键写回
lcv check erc --graph outputs/case_a_before.json   # 语义图简化 ERC
lcv fix ddr-skew --graph outputs/case_a_before.json --iterative --round 3 --commit  # 多轮修复+3轮上限+原子回滚；--commit 才写修复图，省略则只出报告
lcv advanced                              # 进阶项一键报告（案例B电热/EMI/PD/SI + 案例D BGA/ECO）
lcv offline                               # 离线通道构图（制造包→5项指标，不依赖EDA客户端）
lcv verify --schematic <网表.enet>        # 制造核验（语义重建42网络 + 五类错误真实注入）
lcv write-back --session <id> --before a.json --after b.json --alt-graph offline.json  # 闭环写回（双通道门禁）
lcv mcp serve                             # 启动 MCP Server（阶段 4）
```

Python SDK 可直接 import：`from lcv.graph import SemanticGraph, build_from_file`、`from lcv.tx import Transaction`、`from lcv.solvers import ...`。

## 6. 验证案例

| 案例 | 档位 | 内容 | 状态 |
|---|---|---|---|
| A | 核心 | 6 层 DDR3 高速板，注入 skew/叠层/跨分割三类故障，端到端闭环 | ✅ 通过 |
| B | 进阶 | 功率板（电源/电热/SI/PDN） | ✅ 通过（阶段3） |
| C | 加分 | 制造包反向核验（故意注入错误，测拦截率） | ✅ 通过（阶段4） |
| D | 核心保障 | 异常与原子回滚 + BGA/ECO | ✅ 通过（阶段3） |

## 7. 分阶段执行计划

详见 [docs/阶段执行计划.md](docs/阶段执行计划.md)：5 个阶段、每阶段末一个验收门，严格对齐 16 项验收与 4 个案例。

## 8. 安装与运行

环境：Python ≥ 3.10。核心功能纯标准库即可运行（已实测：屏蔽 numpy/scipy/shapely/rtree 后全功能可用）。

```bash
# 安装：dependencies 为空，离线环境也能装；第三方加速库为可选 extra
pip install -e .                    # 纯标准库，无外部依赖
pip install -e '.[accel]'           # 可选：numpy/scipy/shapely/rtree 加速与精度校验

# 两种方式等价：装好后可用 `lcv ...`；未安装时可在仓库内用 `python -m lcv.cli ...`

# 一键复现全部 4 个案例 + 275 项测试（仓库自带真实制造样本，无需外部路径）
bash scripts/reproduce_all.sh

# 16 项验收逐项自检（每项跑对应测试 + 检查证据报告，评审直接看结果）
PYTHONPATH=src python scripts/selfcheck_acceptance.py

# 生成总验收报告 docs/验收报告.md（数字全部从真实报告读取，非人工填写）
PYTHONPATH=src python scripts/generate_acceptance_report.py

# 1) 生成案例 A（含三类故障注入）
PYTHONPATH=src python src/lcv/cases/case_a.py

# 2) 端到端闭环
python -m lcv.cli graph build outputs/case_a_before.json
python -m lcv.cli check ddr-skew --graph outputs/case_a_before.json --report outputs/before.json
python -m lcv.cli fix ddr-skew --graph outputs/case_a_before.json --dry-run
python -m lcv.cli fix ddr-skew --graph outputs/case_a_before.json --commit --output outputs/case_a_fixed.json
python -m lcv.cli check ddr-skew --graph outputs/case_a_fixed.json --report outputs/after.json
python -m lcv.cli diff outputs/before.json outputs/after.json

# 3) 一键复现全部案例（A/B/C/D + 27 项回归）
bash scripts/reproduce_all.sh        # Windows: Git Bash 运行

# 4) 进阶与制造包核验
python src/lcv/cases/case_b.py
python -m lcv.cli advanced --output outputs/advanced_report.json
python -m lcv.cli verify --output outputs/verify_report.json

# 5) 接真实 EDA 工程（需先 lceda-pro open 取得 session）
lceda-pro open --headless true
lceda-pro invoke --session <id> --code-file probe/export_graph.js    # 导出语义图 JSON
```

**三形态用法（同一输入、同一结果）**：

```bash
# CLI
python -m lcv.cli check ddr-skew --graph outputs/case_a_before.json

# Python SDK
python -c "from lcv.sdk import LcvProject; p=LcvProject.load('outputs/case_a_before.json'); print(p.summary()); print(p.check('ddr-skew')['summary'])"

# MCP Server（七工具，stdio JSON-RPC）
python -m lcv.cli mcp serve
# 另开终端：echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python -m lcv.cli mcp serve
```

预期结果：案例 A 修复前后 skew 违规 1 → 0，裕量 -82.1 → +40.6 ps；三道护栏（锁定哈希/网表等价/DRC）全通过。案例 C 五类错误拦截率 100%、误报 0。

**可选 AI 能力在三形态一致可用**（需配置 API Key，详见 [AI 大模型适配](docs/AI大模型适配.md)）：

```bash
# CLI
lcv ai explain --report outputs/check_ddr-skew.json
# Python SDK（直接复用 check() 缓存的报告，无需落盘）
python -c "from lcv.sdk import LcvProject; p=LcvProject.load('outputs/case_a_before.json'); p.check('ddr-skew'); print(p.explain_ai('ddr-skew').content)"
# MCP Server（供外部大模型 Agent 调用，工具自身不调模型）
lcv mcp manifest
```

SDK 另提供 `suggest_ai(kind)`（修复建议）、`ask_ai(question, history=[...])`（多轮问答）。云端 provider 会上传所选报告，本地 Ollama 不上传；无 key 抛 `LLMError(kind=config)`。

## 8.1 文档导航

- 立项对齐：[立项方案摘要](docs/立项方案摘要.md) · [五阶段执行计划](docs/阶段执行计划.md) · [16 项目标验收表](docs/目标验收表.md)
- 阶段报告：[阶段1探针](probe/结论报告.md) · [阶段2核心](docs/阶段2执行报告.md) · [阶段3进阶](docs/阶段3执行报告.md) · [阶段4三形态](docs/阶段4执行报告.md)
- 交付材料：**[复现指南（邀请复现）](docs/复现指南.md)** · [偏差与失败样本公示](docs/偏差与失败样本.md) · [演示视频脚本](docs/演示视频脚本.md)（**草稿，待项目定案并确认后最终制作**）
- 演示草稿（非最终交付）：`docs/demo.html` · [分镜与录制清单](docs/演示视频分镜与录制清单.md) · 生成脚本 `scripts/generate_demo_video.py`
- 证据：`evidence/`（运行时探针）· `outputs/*.json`（案例报告，可复现）

## 9. 已知局限

- 依赖本机安装嘉立创 EDA 专业版客户端 + 终端执行权限；纯云端或无终端环境不可用。
- 在线模式下文件系统白名单为空，制造文件需通过 API 读回内容后本地落盘。
- 坐标单位为 mil（实测结论）。
- 阻抗的二维有限差分校验（fd2d）已改为**纯标准库实现**（Jacobi 解截面 Laplace + 电荷积分解析解守护），可通过 `lcv check impedance --fd2d` 启用；旧版依赖 numpy/scipy 且 CLI 从未接线，等于死代码——现已修复并产出真实证据 `outputs/check_fd2d.json`（fd2d_available=True）。解析公式（Hammerstad/IPC-2141）亦为纯 Python。
- 本环境 Python 3.13 的 PyPI 镜像无匹配的 numpy/scipy wheel，核心功能以纯标准库实现，依赖库缺席不影响主流程。
- 精度定位：签核前快速检查，非商业场求解器替代。每项求解器均披露对标偏差，详见 [偏差与失败样本公示](docs/偏差与失败样本.md)。
- 制造包反向核验以"干净重建网表"为基准自比对（样本未附原理图网表机器映射）；完整多层连通需全部铜层 + 层间过孔映射。
- 默认不调用大模型、不上传工程数据；AI 能力为可选层（`lcv ai` / `lcv mcp manifest`），开启后才生效，且会披露数据发送行为，详见 [AI 能力说明](docs/AI大模型适配.md)。

## 10. 参考

- 官方 CLI 文档：https://prodocs.lceda.cn/docs/cli-for-ai.md
- 立项方案与比赛规则见 `docs/`。
