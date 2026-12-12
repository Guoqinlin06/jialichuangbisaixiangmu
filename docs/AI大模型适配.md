# lcv 大模型适配说明（可选能力）

> 2026-12-11 新增。lcv 的默认形态仍是**纯本地、零推理成本、不上传工程数据**。
> 本文描述的是**显式开启**后的两层可选 AI 能力，核心检查/修复不依赖它们。

## 两层能力

| 方向 | 命令 | 说明 | 是否上传数据 |
|---|---|---|---|
| **工具被调用**（模型调 lcv） | `lcv mcp serve` / `lcv mcp manifest` | 把 lcv 七工具暴露给大模型的 Agent（function calling / MCP），模型负责推理与决策，lcv 只做确定性检查与修复 | 否——lcv 自身不发任何网络请求 |
| **工具主动调模型**（lcv 调模型） | `lcv ai explain\|suggest\|ask` | 把结构化报告/问题交给大模型，做中文解读、修复建议、问答 | 云端 provider **会上传所选报告文本**；本地 Ollama 不上传 |

两条路径都基于 **OpenAI 兼容协议**，因此一套代码覆盖所有提供兼容端点的模型——包括国内各家（DeepSeek/通义/Kimi/智谱/豆包/文心/混元/MiniMax/硅基流动）以及 **OpenAI 官方 ChatGPT/GPT 全系列**。

### 如何做到"适配所有模型"？（核心机制）

模型名更新极快（仅 GPT 系列就有 gpt-4o / 4.1 / 5.x / o3 等几十种，且持续增减），**任何硬编码清单都会过时**。lcv 用两个机制保证真正覆盖所有模型：

1. **动态发现（权威）**：`lcv ai models --live --provider <厂商>` 调用该平台的 `GET /models`，实时列出**你账号下可用的全部模型 ID**（国内各家与 OpenAI 官方均支持此端点）。选其中任意 ID 用 `--model` 传入即可。
2. **任意模型直通**：`--model` 接受**任意字符串**，不做白名单校验——包括从 `/models` 拉到的最新 ID、未来新模型、聚合平台的模型全名（如 `Qwen/Qwen2.5-7B-Instruct`）。模型是否有效由服务端判断，lcv 不拦截。

预置表里的 `default_model` 只是**开箱即用的默认值**，不是可用范围限制。

### 推理模型（o 系列 / GPT-5 / GPT-6）自动兼容

OpenAI 推理模型（`o1/o3/o4-mini`、`gpt-5`/`gpt-6` 全系列）**拒绝 `temperature`、`top_p` 等采样参数**，传了就返回 HTTP 400。lcv 自动处理，用户无需关心：

- 按模型 ID 前缀识别推理模型，**自动剔除采样参数**（`gpt-4o`/`4.1` 等普通模型不受影响，仍传 temperature）；
- 需要控制推理强度时加 `--reasoning-effort low|medium|high`；
- 兜底：若某模型名字不遵守前缀规则但服务端 400 报"temperature 不支持"，会自动剔除该参数重试一次。

```bash
lcv ai ask --provider openai --model gpt-5 --reasoning-effort low --question "..."
lcv ai explain --provider openai --model o3 --report outputs/check_ddr-skew.json
```

### 瞬时错误自动重试

网络抖动、429 限流、5xx 服务端临时错误会自动**指数退避重试**（默认最多 2 次，0.5s/1s）；参数/鉴权错误（400/401/403）不重试。`--max-retries 0` 可关闭。

## 一、工具主动调模型：`lcv ai`

### 1. 查看接入商与模型

```bash
lcv ai providers          # 列出接入商、环境变量、默认模型
lcv ai models             # 列出预置默认模型（离线）
lcv ai models --live --provider openai       # 实时拉取 ChatGPT 全系列模型（需 key）
lcv ai models --live --provider deepseek     # 实时拉取 DeepSeek 账号可用模型
```

`--live` 的权威来源是各家 `GET /models`，永远是当前最新的完整清单。

预置 11 家（端点已按公开文档核对，含 OpenAI/ChatGPT）：

| 注册名 | 厂商 | 环境变量 | 默认模型 | 端点备注 |
|---|---|---|---|---|
| `openai` | OpenAI（ChatGPT / GPT） | `OPENAI_API_KEY` | `gpt-4o-mini` | `api.openai.com/v1`；需 platform.openai.com 的 API Key，网页版 ChatGPT 登录态不是 key |
| `deepseek` | DeepSeek 深度求索 | `DEEPSEEK_API_KEY` | `deepseek-chat` | `api.deepseek.com/v1` |
| `qwen` | 通义千问（阿里百炼） | `DASHSCOPE_API_KEY` | `qwen-plus` | 必须带 `/compatible-mode/v1` |
| `kimi` | Kimi（月之暗面） | `MOONSHOT_API_KEY` | `moonshot-v1-8k` | `api.moonshot.cn/v1` |
| `glm` | 智谱 GLM | `ZHIPU_API_KEY` | `glm-4-plus` | 路径是 `/api/paas/v4`，不是 v1 |
| `doubao` | 豆包（火山方舟） | `ARK_API_KEY` | 需覆盖 | 模型名填控制台的 `ep-` 接入点 ID |
| `wenxin` | 文心一言（百度千帆） | `QIANFAN_API_KEY` | `ernie-4.0-8k-latest` | 千帆 OpenAI 兼容端点 |
| `hunyuan` | 腾讯混元 | `HUNYUAN_API_KEY` | `hunyuan-turbo` | 官方直连 |
| `minimax` | MiniMax | `MINIMAX_API_KEY` | `MiniMax-Text-01` | — |
| `siliconflow` | 硅基流动（聚合） | `SILICONFLOW_API_KEY` | `Qwen/Qwen2.5-7B-Instruct` | 一个 key 覆盖多家模型 |
| `ollama` | Ollama（本地） | 无需 | `qwen2.5` | 完全离线，不上传数据 |

### 2. 配置（推荐环境变量，避免 key 进历史）

```bash
export DEEPSEEK_API_KEY=sk-xxxx        # 国内模型示例
# export OPENAI_API_KEY=sk-xxxx        # 用 ChatGPT/GPT 则设这个
lcv ai explain --report outputs/check_ddr-skew.json       # 解读报告
lcv ai suggest --report outputs/advanced_report.json      # 修复建议
lcv ai ask --question "跨分割回流怎么检查？"              # 问答
# 显式指定 ChatGPT（推荐：即便同时配了国内 key 也能强制用 GPT）
lcv ai ask --provider openai --question "帮我解读阻抗报告"
```

`auto` 模式会按注册表顺序自动探测"哪个 key 有值就用哪家"（OpenAI 排在最后，同时配多家时优先国内模型；要强制用 ChatGPT 就加 `--provider openai`）。

### 3. 未预置的模型 / 自定义端点

任何 OpenAI 兼容模型都能接：

```bash
lcv ai ask --question "..." \
  --base-url https://your-endpoint/v1 \
  --model your-model --api-key sk-xxxx
```

同时给出 `--base-url` + `--api-key` + `--model` 全套参数时，无需写 `--provider`（自动识别为 custom）；只给部分参数则需补 `--provider`。

### 4. 本地 Ollama（零上传）

```bash
ollama pull qwen2.5
lcv ai explain --provider ollama --report outputs/check_ddr-skew.json
```

### 5. 数据披露与降级

- `explain/suggest` 调用云端 provider 前，CLI 会在 stderr 打印提示：**报告内容会发送到你配置的第三方端点**；不静默上传；
- 报告仅取所选文件，最大 12000 字符；超长时优先保留结论字段（violations/summary/interception 等）再截断，并附**尾部结论摘要**——递归提取每个嵌套案例的关键结论（如 `cases.D.drc_pass`），避免整个案例被截掉后模型不知其存在；明确告知模型明细已省略；
- 未配置 API Key 时命令以 exit 3 退出并提示 `lcv ai providers`，不影响任何核心功能；
- 网络/HTTP/解析失败分别以明确错误码返回，不伪装成功；
- **密钥安全**：错误输出会脱敏（`sk-...`/Bearer/authorization 等自动屏蔽），即使服务端错误体回显 key 也不会打到终端；key 推荐用环境变量而非 `--api-key`（避免进 shell history）；
- **披露判据**：数据披露按**实际请求端点**是否本机（localhost/127.0.0.1/::1）判断，而非 provider 名字——即使 `--provider ollama`，只要 `--base-url` 指向云端也会披露；未知端点按保守披露处理。

## 二、Python SDK 的可选 AI 能力

三形态一致：CLI 之外，SDK 也能调用大模型。`LcvProject` 在 `check()` 后缓存报告，`explain_ai/suggest_ai` 直接复用，**无需落盘**：

```python
from lcv.sdk import LcvProject
from lcv.llm import LLMConfig

p = LcvProject.load('outputs/case_a_before.json')
p.check('ddr-skew')
cfg = LLMConfig(provider='deepseek')          # 或省略走 auto 环境变量
print(p.explain_ai('ddr-skew', cfg).content)   # 解读
print(p.suggest_ai('ddr-skew', cfg).content)   # 修复建议
print(p.explain_ai(cfg=cfg).content)           # kind=None = 全部已 check 报告
# 多轮问答（history=[(问,答),...]）
print(p.ask_ai('那 ERC 呢？', cfg, history=[('lcv 能查什么?', '阻抗/回流/ERC/DRC...')]).content)
```

- 未 `check()` 就调 `explain_ai(kind)` 抛 `ValueError` 提示先检查；
- 无 key 抛 `LLMError(kind=config)`；云端 provider 会上传所选报告，本地 Ollama 不上传；
- 底层 `ai.explain_report/suggest_report` 接受 dict，CLI 的文件版与 SDK 共享同一套 prompt/截断逻辑。

## 三、Function Calling Agent：`lcv ai agent`

这是比"文本问答"更进一步的能力：**模型在对话中主动调用 lcv 工具**，形成"模型决策 → lcv 执行 → 结果回喂 → 模型继续"的闭环。

```bash
lcv ai agent --question "帮我检查 DDR skew 并给出结论" \
  --graph outputs/case_a_before.json --max-rounds 6
```

- lcv 把 MCP 七工具转成 OpenAI function calling 定义发给模型（含参数 schema）；
- 模型返回 `tool_calls` 时，lcv 用与 MCP 相同的 `TOOL_IMPL` 真实执行，把结果作为 `role:tool` 消息回喂；
- 循环直到模型给出文本答复，或达到 `--max-rounds`（默认 6）上限；
- 全程有轨迹：`AgentResult.to_dict()` 含 `tool_calls` 与每步 `traces`；CLI 打印调用摘要；
- **修复类工具仍守护栏**：system 提示要求先 `plan_fix`（dry-run）再 `commit_fix`，不跳过；
- 数据披露：工具参数/返回值含工程图数据，云端 provider 会上传，本地 Ollama 不上传；
- 需要模型支持 function calling；不支持的工具模型会退化为文本回答（不报错）。

编程式：`from lcv.agent import run_agent; r = run_agent("...", cfg, graph_path="...")`。

## 四、工具被大模型调用：`lcv mcp manifest`

```bash
lcv mcp manifest                         # 打印 JSON 工具清单
lcv mcp manifest --output lcv_tools.json # 落盘
```

导出的清单包含：
- 与 MCP `tools/list` **同构**的七个工具定义（name/description/inputSchema）；
- `function_calling_example`：供各家模型按自身格式包装；
- `safety`：先 dry-run 后 commit、锁定关键图元、工具不主动调模型；
- `domestic_llm_providers` / `other_llm_providers`：可用模型清单（国内各家 + OpenAI）。

Agent 侧启动 `lcv mcp serve`（stdio 传输）后，按各平台要求接入这个 MCP Server 或把清单转成 function calling 定义即可。DeepSeek/通义/Kimi/智谱/豆包/文心/混元等支持工具调用的模型均可使用。

## 五、实现与测试

- 纯标准库 `urllib` 实现，零第三方依赖（符合项目约束，见 `pyproject.toml`）；
- 代码：`src/lcv/llm/`（适配层）、`src/lcv/ai.py`（AI 能力，支持多轮）、`src/lcv/agent.py`（Function Calling 闭环）、`src/lcv/sdk.py`（SDK AI 方法）、`mcp_server.py::build_agent_manifest`（被调用清单）；
- 测试：`tests/test_llm.py`（注册表完整性、无 key 降级、请求构造、Ollama 空 key、畸形响应、AI prompt、manifest 一致性、动态发现、任意模型直通、推理模型 temperature 兼容、400 兜底重试、瞬时错误重试、密钥脱敏、数据披露判据、content=null、usage 类型、嵌套案例结论、端到端 12 份报告链路）+ `tests/test_sdk_ai.py`（SDK AI 方法/无 check 报错/多轮问答/无 key 降级）+ `tests/test_agent.py`（工具定义/function calling 解析/工具执行/闭环/边界），全部 mock 或本地假端点，无真实网络；
- 全量回归 275 项通过。

## 六、边界与诚实披露

- 模型输出是**建议**，不是确定性检查结论；所有数值仍以 lcv 本地计算为准，模型不产生工程数据；
- "适配所有大模型（含 ChatGPT）"指所有提供 **OpenAI 兼容 `/chat/completions`** 端点的模型；非兼容协议（如仅私有 SDK 的模型）需通过 `siliconflow` 等聚合平台或自定义网关接入；
- ChatGPT 指 OpenAI 的 **API**（`api.openai.com/v1`），需 platform.openai.com 生成的 API Key 并按用量计费；网页版 ChatGPT 的登录态不能当 API Key 用。报告会发往 OpenAI 端点，注意数据合规；
- 端点/模型名随厂商更新可能变化，注册表是默认值，用户可用 `--base-url/--model` 覆盖；
- 原立项"全部本地运行、不依赖大模型"仍描述**默认核心路径**，AI 层是后续显式扩展，未篡改立项原文。
