# AI Portfolio Workbench — Superseded Scope and Design Draft

日期：2026-12-01
基础：PR #1，`langgraph-risk-desk`，`b969143`
状态：已搁置，待用户画像探索后重做；不得作为实施依据。

## 用户纠正：先做用户画像与需求探索

用户明确指出先前讨论未充分识别目标用户，过早进入架构与页面设计。新的探索方向是先了解用户及其投资偏好、风险态度和关注板块，再由 AI 提出初始组合并展示对应 dashboard。是否采用何种开户/登录流程、适合哪类人群、如何评估偏好，以及初始组合的职责边界仍需讨论。

下文保留为历史提案，不代表用户已接受单用户部署、已有组合优先、模型类型、资产范围或页面划分。后续先通过 brainstorming 确定 persona 与使用场景，再讨论方案和重新编写设计。产品代码修改与旧代码清理暂停。

用户已独立批准安装 `frontend-design-direction` 与 `frontend-patterns` 两个项目 skills；这项批准不代表批准本设计草案。

## 1. 产品目标与已确认要求

面向需要分析投资组合的人，提供一个有完整交互体验的 AI 投资组合分析与预测网站。用户能编辑组合、理解历史表现和风险、查看基于 Yahoo Finance 历史数据的预测图，并获得有依据的 AI 建议。

用户已明确要求：

- 高科技感、金融领域风格、好看的前端 UI。
- 以表格为重要组成部分，结合图表和建议。
- Yahoo Finance 数据参与预测。
- 后端必须体现真实的 A2A 协作与 MCP integration。
- 技术栈可由实现者选择，包括 React 与编排方案。
- 基于 PR #1 修复完善，并清理旧代码。

以下具体首版边界、模型和实现选择是本草案的提议，尚未视为用户已批准。

## 2. 首版边界

首版为可在本机启动、面向单个用户的完整网站，兼顾之后部署的模块边界。默认覆盖 Yahoo 可提供历史数据的美元计价美股与 ETF，长仓、无杠杆，最多 12 个不同代码（含基准）。

首版交付：

1. 组合编辑与保存：股票代码、权重、可选初始模型资金；支持当前组合与一份候选组合，修改有即时校验。
2. 历史分析：组合与基准表现、累计及年化收益、波动、回撤、Sharpe、beta、持仓风险贡献。
3. 预测：独立 Forecast Agent 生成组合价值/指数的模型区间图、条件波动预测及回测摘要。
4. AI insights：解释集中风险、情景变化和相关新闻；建议绑定计算结果与来源。用户可把建议作为待检验的候选情景，主动运行比较。
5. Agent Activity：查看本次分析各 agent 的任务、状态、耗时、结果、MCP 工具调用及错误。
6. 本地持久化：保存组合、输入快照、行情快照、运行记录、产物与事件；刷新页面可恢复已有结果。
7. 可重复的离线演示：现有课程 CSV 保留为显式选择的 demo 数据源，界面清楚标示实际截止日期。

首版暂不包含券商交易、自动下单、跨币种换算、多租户、订阅计费、开放式跨组织 agent discovery、完整投资账本或税务成本核算。公开商用部署与行情再分发权限属于后续部署决策。

“tabular”暂按以持仓表为核心、辅以页签和分析图表的工作台理解。未经用户提供成本和交易记录，不显示伪造的实际账户盈亏；历史组合表现基于模型权重回测。

## 3. 实现路线比较与选择

| 路线 | 优点 | 代价 | 结论 |
| --- | --- | --- | --- |
| React + Python API/A2A services | 表格编辑、跨面板状态、图表和任务进度可独立设计；保留 Python 计算与编排 | 新增前端构建和 API/event contracts | 推荐；用户已委托技术栈选择，因此作为本草案实现者选择 |
| 保留 Streamlit + 同一 A2A 后端 | 最快复用 PR #1 | 金融工作台布局、复杂交互和组件细节更受限 | 适合更短期演示，但较难满足本次 UI 目标 |

推荐 React + TypeScript + Vite 的客户端应用，Python FastAPI 为应用 API，LangGraph 为 Coordinator。具体图表、表格、查询缓存和可访问组件库由实施计划选定并锁定兼容版本。当前需求以交互工作台为中心，不要求服务端页面渲染或营销站 SEO。

## 4. 前端方向与页面结构

参考提炼：

- [Koyfin Portfolio Tools](https://www.koyfin.com/help/portfolio-tools-functionality)：可编辑组合列、持仓表和组合汇总。官网公开截图提供高密度表格与图表组织参考。
- [Koyfin Independent Investors](https://www.koyfin.com/for-investors/independent-investors)：工作台、watchlist 与图表组合。
- [TradingView Advanced Charts](https://www.tradingview.com/advanced-charts/)：图表时间控制、信息分层、交互细节。作为体验参考，不预先指定或采购它的图表产品。
- [Portfolio Visualizer](https://www.portfoliovisualizer.com/analysis)：历史分析、组合比较、模拟结果与假设的分离。

提议视觉语言：深石墨/蓝黑底色、清晰细边框、克制的青色交互强调、正负变化使用绿/红并配符号，重要数字对齐。高科技感来自可读的图表、数据密度与真实任务反馈。正文与关键标签需可读，不能照搬终端过小字号。

页面分成四个主视图：

- **Overview**：组合选择和数据截止时间；关键风险/表现指标；历史表现图；持仓表；简短 insights。
- **Forecast & Compare**：预测区间图、30/90 交易日切换、当前与候选组合比较、模型假设和回测详情。
- **Research & Insights**：证据关联的 AI 解读，新闻标题、日期、来源、相关持仓，候选调整情景。
- **Agent Activity**：实际 A2A 任务与 MCP 调用的时间线；状态、产物、错误、取消及重试入口。

持仓表最少包含代码、当前/候选权重、数据截止日价格和风险贡献。价格列明确是最新可用日收盘价，不能标为实时行情。若使用复权价，明确标示其性质；实际市场报价与复权回测序列不能混为同一列。

初始空状态提供示例组合与主要操作；运行时提供真实阶段状态；输入修改后旧结果标记为上一轮输入的结果；部分 agent 失败时保留成功结果，并提供对应重试。没有 key、行情不足、拟合失败和超时是可理解的产品状态。

桌面主目标 1440×900，验证 1024×768 与 390×844。窄屏将侧栏折叠，表格在独立区域横向滚动，主要操作和错误信息可达。浏览器验收覆盖键盘、可见焦点、对比度、长文本和空/加载/失败/部分成功状态。

是否先做两版可点击布局草图已向用户提出；尚未接受时不视为已批准视觉原型。视觉草图只能使用明确标注的示意数据，不能充当功能验收。

## 5. 预测的含义与首个模型

首版预测组合的条件风险和未来价值分布，使用统计模型生成数值。LLM 解释这些数值与新闻证据，不生成或修改预测曲线。

推荐首个模型：组合日对数收益的 GARCH(1,1) 条件波动模型，结合拟合后的标准化残差 bootstrap 生成路径。默认零均值收益基线，避免把近期高收益机械外推；这是风险/区间预测，不宣称已学会市场方向或能超越基准。

备选方案为联合 stationary-block bootstrap：对多资产收益使用相同采样行和区块，保持横截面关联；适合历史情景模拟。首版不同时实现两个模型，也不在 GARCH 失败时偷偷替换模型。

建议的数值约定：

- 预测 horizon 为 30 或 90 个交易日，明确区别于自然日。
- 风险与预测使用同一不可变行情快照、相同组合权重和复权口径。
- 默认日频固定权重再平衡，与 PR #1 的计算定义一致；界面注明这是模型组合假设。
- 预测默认请求五年历史，要求至少两年共同交易日数据（实施时验证具体阈值并写入配置）。回测有独立的最低样本要求，不够时明确显示未完成评估。
- 默认 5,000 条路径，记录随机种子、模型参数、拟合状态、代码/模型版本、训练窗口和数据快照 ID。
- 展示中位数、中央 80% 与 95% 逐时点模型区间，不能把它们称为整条路径都落在区间内的概率。
- 历史实线与预测虚线用最后一个真实观测日分隔；预测轴使用未来交易步数，若显示日期则使用明确的交易日历，不能仅排除周末。
- 没有输入模型资金时，将图指数化为 100；输入金额只决定模型金额尺度，不把它说成真实账户余额。
- 风险分数、上升概率或拟合信心不能由 LLM 编造。若增加相应指标，必须定义计算方式和样本依据。

验证采用 rolling-origin 回测，预测起点后数据不进入当次训练。按 horizon 报告中位数误差、区间覆盖、宽度和 interval score，并与明确的简单基线比较；点预测使用 no-change 基线，区间使用训练窗估计的简单常波动随机游走基线。列出样本数、日期和重叠窗口的性质。不能因回测指标不佳而删掉结果或宣称模型已验证优于基线。

方法依据：[ARCH Forecasting](https://arch.readthedocs.io/en/latest/univariate/forecasting.html)、[ARCH Time-series Bootstraps](https://arch.readthedocs.io/en/latest/bootstrap/timeseries-bootstraps.html)、[Forecasting: Principles and Practice](https://otexts.com/fpp3/toolbox.html)。

## 6. A2A 与 MCP 架构

调用关系：React 工作台 → FastAPI 应用 API → LangGraph Coordinator → 独立 Risk / Forecast / Research A2A agents → MCP 工具服务。

职责边界：

| 组件 | 职责 | 主要产物 |
| --- | --- | --- |
| Coordinator | 解释分析请求、根据能力委派、处理依赖与部分失败、汇总 AI 建议 | Run summary、证据关联的 insights |
| Risk Agent | 校验分析输入，计算历史表现、风险、集中度、当前/候选差异 | Risk artifact |
| Forecast Agent | 模型拟合、路径模拟、回测与诊断 | Forecast artifact、evaluation artifact |
| Research Agent | 根据风险贡献、拟新增持仓和问题选择检索对象，整理来源 | News/evidence artifact |
| Market MCP | Yahoo/离线数据访问、数据覆盖检查、创建和读取不可变快照 | 带来源和时间的行情快照 |
| Research MCP | 新闻检索与结构化来源 | 标题、链接、发布时间、摘录和抓取时间 |

每个 specialist 必须是独立 HTTP 服务，通过官方 A2A SDK 客户端通信。LangGraph 节点调用真实 A2A endpoints，不能用本地函数替代后仍声称是 A2A。各 agent 可使用确定性计算或 LLM；不为了 agent 数量而额外增加转述服务。

一次运行先通过 MCP 建立行情快照，再让 Risk 和 Forecast 使用同一 snapshot 并行工作；Research 利用风险输出、当前及候选持仓确定研究目标。Coordinator 汇总现有产物。用户请求比较候选组合时，可再次委派 Risk/Forecast，使用同一快照与可比较的模拟设置。

首版 A2A 完整度按以下能力验收：

1. Agent Card 发现、能力声明、独立服务和官方客户端互操作。
2. 带 task/context 标识的真实 Task；submitted、working、completed、failed、canceled 由执行状态驱动。
3. 结构化产物通过 artifacts 返回；可查询任务、取消任务，并在页面重连后重新取得结果。
4. SSE 或 SDK 等价流式机制传递真实状态/artifact 事件，能力声明与实现一致。
5. 终态任务不原地重启，重试建立关联的新 task；输入错误、超时、取消和部分失败有清晰语义。
6. Activity 展示来自实际 A2A/MCP 调用的记录，保留 task ID、snapshot ID、关联 run ID 和耗时，不展示虚构进度条或模型隐藏思考。

应用 API 提供 REST 与面向 UI 的 SSE；事件带单调序号并持久化，断线补发，不靠事件流承担唯一存储。SQLite 保存组合、输入快照、运行/产物/事件索引；行情和大数组可放本地文件，以不可变 ID 引用。agent task store 也需持久化终态与产物引用。服务启动后将中断的在途任务明确标为 interrupted/failed；不承诺任意模型计算能从中途恢复。用户可发起关联重试。

AI 解读和新闻依赖各自配置的服务 key。无 key 时保留统计风险和预测，并显示对应功能未启用；离线演示不偷偷发起新闻或模型请求。新闻失败不抹除风险和预测，Forecast 失败不抹除历史分析。风险步骤失败时 Research 可按有效持仓权重选择对象，并明确这是降级策略。

SDK 版本在实施阶段选择经过验证的正式发布版本并锁定。当前 A2A/MCP 主分支文档与 PR #1 的旧约束存在代际差异，不直接混用示例或预先虚构精确版本。

官方依据：[A2A 与 MCP](https://a2a-protocol.org/latest/topics/a2a-and-mcp/)、[Task lifecycle](https://a2a-protocol.org/latest/topics/life-of-a-task/)、[Streaming](https://a2a-protocol.org/latest/topics/streaming-and-async/)、[A2A Python SDK](https://github.com/a2aproject/a2a-python)、[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)、[LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)。

## 7. AI 建议的产品约定

建议围绕已有证据：集中度、风险贡献、回撤、预测区间、候选组合差异和新闻事件。每条建议展示依据、相关日期与来源，并区分观察、模型推断与可进一步比较的行动。

首版不自动改变持仓。AI 生成的候选权重只有通过有限数值、非负、总和 100% 和支持代码校验后，才可成为待比较情景；用户主动运行比较后，显示新计算结果。没有验证过的风险降低幅度或收益提升不得写进建议。无法生成结构化建议时，保留可读的已验证观察。

用户问题可引导分析重点；首版保持围绕当前组合的任务，不承诺执行任意开放式交易或数据操作。模型发送数据限定为问题、组合汇总、计算产物与检索摘录；API key 保留后端，日志和前端均不泄露 key。

## 8. 清理与迁移

保留 PR #1 commit 作为可恢复基线。新主线迁移建议为 `web/`、`backend/`、`data/fixtures/`、`tests/`、`docs/`；具体 Python 包分层由实施计划定义。

- 从 `langgraph_demo/` 提取可验证的计算逻辑、数据访问与编排意图，修复并迁移；不原样保留手写简化协议作为最终 A2A。
- `workspace/a4/a4_prices.csv` 迁入明确的 demo fixture 路径，保留来源和日期说明。
- 移除旧 `frontend/`、`custom_components/`、`flows/`、Langflow Docker 配置、旧启动器与 `OPEN_DEMO.html` 的活动入口。
- 旧 walkthrough、eval 和截图保留为明确标记的 legacy evidence，不能宣称验证了新版本。
- 根 README、AGENTS、环境示例、启动说明统一指向新主线。
- 清理代码不删除本地 `.env`、`.venv`、项目 skills 或未追踪用户数据；旧 key 不自动迁移到不同用途。
- 旧 GARCH 的数学方法可参考，Langflow 组件实现不保留为运行依赖。组合保存恢复为新功能；单资产跟踪误差等非首版功能不为兼容旧界面而强行迁入。
- 在新主线的相应测试通过后完成旧入口移除，避免中间状态误称交付完成。

## 9. 项目 skills 提案

归档根路径：`~/.codex/skills-archive/`。仅复制选中的完整 skill 文件夹到项目 `.agents/skills/`，不启用全局插件或更改全局加载策略。

| Skill | 状态 | 归档来源 | 用途 |
| --- | --- | --- | --- |
| brainstorming | 已安装 | `superpowers/brainstorming/` | 范围与设计 |
| writing-plans | 已安装 | `superpowers/writing-plans/` | 分阶段实施与验证计划 |
| python-patterns | 已安装 | `ecc/skills/python-patterns/` | 后端结构 |
| python-testing | 已安装 | `ecc/skills/python-testing/` | 数学与服务测试 |
| webapp-testing | 已安装 | `anthropic/webapp-testing/` | 浏览器验收 |
| make-interfaces-feel-better | 已安装 | `ecc/skills/make-interfaces-feel-better/` | 排版、间距、交互细节 |
| frontend-design-direction | 待确认新增 | `ecc/skills/frontend-design-direction/` | 设计方向、状态、响应式与渲染证据；含 `scripts/check-evidence.js` |
| frontend-patterns | 待确认新增 | `ecc/skills/frontend-patterns/` | React 组件、表单与状态组织 |

现有 `docker-patterns` 可保留备用，因此安装后目录实际有 9 个 skills，本轮主要使用上表 8 个。`planning-with-files` 已评估，当前使用设计与实施计划文件即可，暂不增加它的生命周期机制。

这是项目 skill 选择，不新增 Codex 自定义 agents、不启用额外 Codex MCP servers 或 hooks。产品本身的 A2A agent/MCP 服务属于上述应用架构，和 Codex 插件配置是两件事。

用户确认后再安装两个新增 skill 的完整目录。团队共享 skill 需调整目前忽略整个 `.agents` 的规则，仅追踪选择的工作流文件，继续忽略本地运行状态。

## 10. 交付验收

- 新环境按 README 可启动完整前后端和 agent 服务，依赖有锁定且入口一致。
- 无 key 的显式 demo 模式可完成表格编辑、历史风险、预测区间和真实 A2A/MCP 调用。
- Yahoo 模式展示实际数据截止日期；数据缺失、历史不足、限流与网络失败不伪装成成功。
- 各 agent 可独立发现、调用、查询任务与产物；测试取消、超时、失败、重连和关联重试。
- 风险/预测/候选比较复用同一行情快照，计算有单元及集成验证；预测带模型与回测证据。
- AI 建议能追溯到 artifacts 和来源；缺失服务时可用部分保留。
- 前端用真实后端完成核心流程，并在指定视口、键盘和内容状态下实际检查；静态截图或假数据原型不算全栈验收。
- 清理后没有误导用户启动 Langflow 的旧入口，旧资料明确归档，用户本地文件保留。

## 11. 后续部署边界与待确认项

Yahoo/yfinance 用于当前原型的数据接入。[官方 yfinance 文档](https://ranaroussi.github.io/yfinance/) 明确提示数据使用受 Yahoo 条款约束并定位个人使用；公开商用网站不能假定已有行情再分发权限。保留 Market MCP 的 provider 边界，公开部署时再选择满足授权的数据源。

等待用户确认：本草案的首版范围、组合风险/价值区间预测定义、React 路线和两个新增 skills。两版视觉草图的选择可独立进行，不影响只读研究。默认界面英文；若用户更偏好中文，可在 UI 实施前调整。

不确定且交给实施者的事项：兼容的正式 SDK 版本、具体图表与表格库、模块文件名、合理缓存容量、模型运行资源限制与测试 fixture。实现者需记录选择与验证结果；不得把未验证的模型精度或协议兼容性描述为已完成。
