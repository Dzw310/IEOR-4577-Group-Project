# 目标架构与旧代码迁移

> 实施状态更新（2026-12-02）：本文保留清理前的审阅记录。旧运行代码现已按[清理记录](../migration/2026-12-02-cleanup.md)退役；新 React／FastAPI／LangGraph／A2A／MCP 工作台已在本地 Docker 启动。当前实现以[接口契约](../implementation-contract.md)、[根 README](../../README.md)和[验证记录](../../reports/rebuild-validation.md)为准。GKE 配置已交付，尚未部署云端。

日期：2026-12-02。这是架构讨论稿和迁移审阅结果，不是已部署架构或完整实施计划。依据当前 `langgraph-risk-desk` 分支 `b969143643218a3c6374f8a9947c249eab29777c`、仓库源代码和已确认产品需求。旧文件尚未删除；本轮已提取迁移参考片段并运行隔离诊断。

**后续需求更新：用户已选择 Docker → GCP Artifact Registry → GKE，云端实际运行 Kubernetes；演示账号预置虚构持仓，但仍执行真实 OpenAI／A2A／MCP 查询。当前运行架构提案以 [容器化演示、Agent 执行与缓存设计](containerized-demo-agent-architecture.md) 为准。Cloud Run 是同一 GCP 平台下的历史候选；本文的 Firebase／Firestore／Cloud Tasks 组合保留为历史方案，认证和存储选择仍是独立建议，不由 Docker 自动决定。新提案推荐 PostgreSQL checkpointer。现有代码审阅、14 项参考提取、数据版本边界和最终 cleanup 顺序继续有效。**

建议使用一个仓库、共享 Python 业务核心、持久任务队列和三个独立 A2A 专家服务。前端使用 React／TypeScript／shadcn；后端重组为应用 API、执行 worker、专家、数据工具与纯计算包。旧 Langflow 和两个 Streamlit 页面退出新产品运行路径；原始资料和有价值的计算依据保留。

## 当前实际运行结构

仓库有两条不同的运行链，而非一套已完成的新架构：

```text
Legacy
Streamlit frontend/app.py
  ├─ 本地 CSV → pandas 计算 → Altair 图表
  ├─ 共享 workspace/a4/portfolio.json
  └─ Langflow Coordinator → A2A Risk / News flows → Langflow tools

PR1
Streamlit langgraph_demo/app.py
  └─ LangGraph Risk → News → Interpretation
       ├─ HTTP A2A Risk service → MCP stdio subprocess → Yahoo / course CSV
       ├─ HTTP A2A News service → Tavily HTTP API
       └─ 模型解释已计算的指标与新闻证据
```

两条链均缺少新产品所需的注册／profile／真实账户模型、自动组合生成、持久任务恢复、生产 streaming、OKX 集成。PR1 的 A2A 是手写 0.3 同步子集，明确 `streaming: false`，不是完整任务／产物实现。旧 PriceAnalytics 有 GARCH 单资产波动率实验；它不等于已经实现了组合价格或收益预测。

`docs/discovery/previews/` 中的新界面是局部交互原型，尚未接到上述运行链。持仓表、实际／目标／候选切换、完整流式对话和数据状态仍待实现。

## 两条可行路线与推荐

| 路线 | 适用性与代价 |
| --- | --- |
| API 请求内完成编排，调用独立 A2A 专家 | 组件较少，但分析受请求时限约束；浏览器断连、重试和恢复仍需单独设计。适合短而同步的演示。 |
| 持久任务队列驱动 worker，调用独立 A2A 专家 | 增加队列和执行入口，但分析可以独立于浏览器连接运行，能支持单卡就绪、重连、取消和按阶段恢复。推荐此路线。 |

推荐不是把所有函数都拆成网络服务。A2A 专家保持独立边界；数学计算、数据校验和业务类型作为共享包运行。模块化代码放在同一仓库，可共享 Python 镜像，通过不同入口启动不同部署角色。

## 历史提案的职责和部署边界

```mermaid
flowchart TB
    Web[React workbench] --> Auth[Firebase Authentication]
    Web --> API[Application API]
    API --> State[(Firestore)]
    API --> Queue[Cloud Tasks]
    Scheduler[Cloud Scheduler reconciliation] --> Worker
    Queue --> Worker[Coordinator worker]
    Worker <-->|A2A| Planner[Portfolio Planner]
    Worker <-->|A2A| Quant[Quant and Forecast]
    Worker <-->|A2A| Research[Research Analyst]
    Planner --> Tools[MCP gateway]
    Quant --> Tools
    Research --> Tools
    Worker --> Tools
    Quant --> Math[Python quant package]
    Tools --> Sources[Yahoo / OKX / research providers]
    Tools --> Secrets[Secret Manager]
    Tools --> Objects[(Cloud Storage snapshots)]
    Worker --> State
    Worker --> Objects
    API --> Objects
```

| 单元 | 职责 | 初版部署建议 |
| --- | --- | --- |
| Web | 登录、问卷、Settings、表格／图表、统一顾问、语音草稿、布局偏好；使用固定图表组件 | 静态前端托管；Firebase Hosting 候选 |
| Application API | 验证用户身份和数据归属；保存版本；创建／取消 run；提供消息、事件和产物；处理目标方案接受动作 | 对浏览器开放的 Cloud Run 服务；业务接口验证用户 token |
| Coordinator worker | 编排阶段、调用 A2A、限制修订次数与成本、记录结果、汇总统一顾问输出 | 私有 Cloud Run，由 Cloud Tasks 认证调用；LangGraph 组织流程 |
| Portfolio Planner | 将已确认偏好转成候选方案要求，与 Research／Quant 的产物协作修订 | 独立私有 A2A 服务 |
| Quant and Forecast | 调用纯计算包生成／评估权重，计算估值、风险、回测及选定的预测方法；输出校验后的数值 | 独立私有 A2A 服务 |
| Research Analyst | 为个股提供有来源、有日期的筛选和比较依据，区分事实、缺失信息和判断 | 独立私有 A2A 服务 |
| MCP gateway | Market、Portfolio、Research 三组只读工具；适配外部服务，统一缓存、来源和质量信息 | 一个私有工具服务；不为每个 API 单独部署 |
| Shared packages | 数据契约、量化函数、供应商适配、持久化适配和校验 | 普通 Python 包，不是额外服务 |

建议共六个 Cloud Run 部署角色：API、worker、三个专家、一个 MCP gateway。部署数量不等于仓库或镜像数量。演示环境采用按需启动和受限最大实例数；具体区域、配额与预算在部署阶段设置。静态前端、身份服务和用于补偿投递的 Cloud Scheduler 触发器独立于这六个角色；定时补偿会产生调用／读取成本，不能把最小实例数为零描述成零费用。Firebase 仍是推荐的认证方案，不是已开通服务。

## 历史提案的任务执行与恢复

1. API 验证用户 token，将用户明确的请求绑定到 profile、持仓／目标版本及相关内容引用。
2. 在一次数据库事务中保存 run 和待投递 dispatch 记录，再尝试入队。现有 worker 提供独立的 reconciliation 入口，由认证的 Cloud Scheduler 定时触发：按索引扫描到期的 pending dispatch 与失效租约，补偿 API 在保存后、入队前退出的情况。它使用有界批次、退避和受限尝试次数；超过上限的任务显式失败。补偿投递只修复任务可靠性，不激活用户的月度／季度复盘或通知。
3. Worker 获取有期限的执行租约。每个阶段使用稳定的 `run_id + step_id + input_version`，已有完成产物就复用，失败阶段按策略重试。
4. 专家通过真实 A2A 任务交换进度和结构化产物。选定官方 SDK 后固定协议版本，适配为应用自己的事件类型，不延续手写同步子集。
5. 完整数值产物通过校验、写入对象存储并提交索引后，发布 `artifact_ready`。浏览器据此结束对应卡片 skeleton；解释文本允许逐段流式输出。
6. API 的事件通道按游标恢复。浏览器断线不取消任务；重新连接读取已保存状态。短时文本增量可合并持久化，最终消息及结构化阶段结果必须保存。
7. 取消写入持久状态，并传播到可取消的 A2A 子任务。阶段及工具调用前后检查取消；租约／版本校验阻止旧 worker 的晚到结果覆盖已取消或更新的结果。
8. 遇到需要用户补充偏好的阶段，保存待答状态并结束本次 worker 请求；用户回答后安排续行，不保持线程等待。

每个专家服务拥有自己的持久任务记录：以应用层 `operation_id`（run／stage／revision 的稳定组合）关联 A2A task ID、输入 manifest、状态、租约和产物引用。协调器保存子任务引用；响应丢失后，重复提交同一 operation 必须先找到既有任务，返回或恢复该任务，不能另建一次不相关的计算。`operation_id` 是本项目契约，不冒称 A2A 标准字段。专家端的租约与版本提交检查独立存在，不能只依赖 coordinator 的租约。

首版专家在有界的 A2A 请求内执行并保存结果，可在该请求期间发送流式状态；不提前返回成功／accepted 后继续本地后台线程。中断阶段可被恢复或重试，但过期执行者不能提交最终产物。若模型或回测超出单请求预算，先拆分工作单元；未来采用异步 accepted 模式时，专家也必须通过持久队列执行。幂等提交防止重复产物，不保证供应商调用或计算永远只发生一次。

Cloud Tasks 可能重复投递；HTTP 超时不代表正在运行的代码一定已经停止，所以任务需要幂等提交与租约保护。一个投递只执行有界的工作单元，不能返回成功后继续依赖容器内的临时后台线程。[Cloud Tasks 语义](https://docs.cloud.google.com/tasks/docs/dual-overview)、[HTTP task deadline](https://docs.cloud.google.com/tasks/docs/reference/rpc/google.cloud.tasks.v2)

**Firestore 的 run／event 记录不自动构成 LangGraph checkpointer。** 初版建议明确实现应用阶段恢复：保存阶段输入／产物，重建流程时跳过已完成阶段，最多重做中断的阶段。LangGraph 只负责编排，不宣称能恢复任意调用栈或 token 位置。若以后需要 LangGraph 原生暂停／恢复，再选择并验证持久 checkpointer；容器本地 SQLite 或内存不能当作云端持久化。[LangGraph 恢复与重试](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)

解释已有图表只读取其快照；重新生成组合才启动对应专家工作。保存布局和听写不会隐式重新生成组合。初版演示可手动触发同步／复盘；月度／季度偏好会被保存，不把尚未启用的后台提醒表现为已运行。

## 历史存储方案与仍有效的结果边界

| 数据 | 建议所有者／存储 | 必须保持的边界 |
| --- | --- | --- |
| 登录凭据和身份 | Firebase Authentication | 应用不自建密码表；API 根据验证后的身份决定用户范围 |
| Profile、实际持仓、目标、候选、布局 | Firestore，显式版本化 | 布局与投资偏好分开；接受目标不等于实际买入 |
| Runs、任务、事件、产物索引 | Firestore | 用户归属、租约、幂等键、版本和状态在服务端校验 |
| 行情快照、较大表格／图表产物、上传文件 | 私有 Cloud Storage | 不可变快照；通过授权 API 或有限期授权读取，不能接受模型任意指定存储路径 |
| OKX／供应商凭据 | Secret Manager，由连接层读取 | 只把必要数据交给 Agent；模型不持有密钥、passphrase 或认证 token |

API 的终端用户身份和内部 Cloud Run 服务身份分开验证。私有 worker／专家／工具由服务 IAM 保护；业务数据归属仍由应用验证，不能信任模型传入的 `uid` 或未经验证的连接引用。[Firebase token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens)、[Cloud Run service identity](https://cloud.google.com/run/docs/authenticating/service-to-service)

所有分析绑定同一组 `profile_version / holdings_snapshot_id / market_snapshot_id / portfolio_version / run_id`。**协调器拥有 run manifest 的创建和封存权**：先通过数据工具收集并校验需要的资产数据，保存来源、证据集合、资产池版本、时间口径和快照引用，再封存当前 revision。专家计算及最终发布只能引用这份 manifest；工具读请求由服务端验证其范围，不能偷偷改为重新获取 latest。

发现阶段允许检索新资产或新证据，但先作为 staging 资料。新增标的、刷新行情或改变计算输入时，由协调器创建新 revision，补齐数据并重新计算受影响产物，再发布一致的新结果集；禁止沿用旧 snapshot 名称装入新数据。旧图表及聊天引用继续绑定原 revision。用户修改偏好同样产生新版本，不悄悄改写已展示的旧分析。价格数据需要资产映射、币种、估值时点、复权规则、日历和覆盖状态；原始数据、修正记录与计算输入应能追溯。

后端的 `PortfolioProposal`、`RiskReport`、`ChartArtifact` 和 `ResearchEvidence` 是应用契约名称，具体 schema 仍待正式设计。前端绘图、表格、导出图片和 AI 引用共享经过校验的产物；LLM 不提供权威价格点位，也不让前端执行临时生成的绘图代码。MCP schema 校验不替代金融语义与来源校验。

## 代码组织建议

```text
apps/web/                 React workbench
services/api/             用户业务 API、chat、事件查询
services/worker/          调度、阶段恢复、A2A client
services/agents/          planner / quant / research 独立入口
services/tools/           MCP gateway
packages/contracts/      唯一数据契约源，生成前端类型
packages/quant/          纯计算、约束、估值、回测、预测
packages/data/           Yahoo / OKX / research 适配与标准化
packages/storage/        任务、事件、快照和版本存储
tests/fixtures/          标注来源的离线样例
infra/gcp/               部署配置
docs/                   当前设计、来源和迁移记录
archive/legacy-evidence/ 历史课程证据
```

这是职责和迁移目的地草图，本轮没有创建这些空运行目录。纯量化包不得导入 Streamlit、Langflow、HTTP server 或云 SDK；测试数值正确性不需要模型、网络或真实账户。SDK 与依赖版本在实施计划中锁定，不混用旧项目的固定依赖和 PR1 的宽范围依赖。

## 可提取内容

已经生成 [迁移参考包](reuse/reference-pack.json)：14 个原始片段，每个保留源文件、qualified name、行号、Git commit、文件及片段 SHA256、复用等级、建议目的地和修正要求。这是原始参考材料，未作为新生产模块导入；没有任何旧运行模块被判定为可以整文件直接搬用。

| 来源 | 保留价值 | 迁移处理 |
| --- | --- | --- |
| PR1 `market.adjusted_prices` | Yahoo／CSV 适配、含尾日期转换、输入边界思路 | 拆出 provider，替换整体 dropna 和薄弱质量检查 |
| PR1 `risk.calculate` 与旧财务函数 | 收益、回撤、波动、beta、方差贡献、基准比较 | 统一名称和口径；年化、再平衡、费用等显式化；增加边界测试 |
| PR1 `news` 与旧 RSS 工具 | 有日期和来源的证据结构、去重／解析思路 | 去掉框架依赖和写死的窗口／数量；纳入 MCP 工具层 |
| PR1 `delegate` | 关联 ID、端点检查、真实调用耗时与失败追踪 | 用正式 A2A SDK 重写通信与任务生命周期 |
| PR1 `summarize` | 只解释计算证据、不把新闻当指令、不编因果 | 改为角色匹配的提示规则；英文输出；不照搬旧禁止推荐的角色定义 |
| 旧 GARCH 实验 | 可比较的单资产波动率研究思路 | 历史实验参考，不选为新产品默认预测模型 |
| 课程 CSV | 无网络回归样例 | 保留来源与 hash；不能作为实际行情真值或预测准确性证明 |
| 新 discovery、问卷模板、交互预览、项目 skills | 当前产品意图和已确认设计 | 保留；HTML 原型按 React 组件重做，不能直接当生产页面 |

隔离诊断结果见 [diagnostics.json](reuse/diagnostics.json)：混合百分号解析失真、传给 Agent 的权重舍入、同名 return 指标不同语义均已复现；旧解析器还接受负权重，不能用它隐式决定新产品的约束。示例中同一条 126 个收益期间、累计上涨 10% 的路径，旧 `return` 是年化 21%，PR1 `return` 是累计 10%。这不是舍入误差。

当前 CSV 实测 2,735 行、6 个资产、2016-01-04 至 2026-11-17，无空单元格；仅验证结构和完整性，没有核验外部行情真实性。此前 README 的 AppTest 和 eval 记录都是历史证据；仓库没有当前自动化测试或 CI。

## 正式执行前的最终 cleanup

按用户要求，cleanup 放在设计与迁移边界明确之后、首次新产品实现之前。它是一个独立可回退的准备步骤：

1. **固定基线**：记录旧提交和当前改动；显式核对待保存文件。当前 `.agents/`、`docs/`、`reports/`、`research_notes/` 尚有未跟踪内容，不能只依赖旧 Git commit 来恢复本次设计。不得 blanket clean、重置或全目录删除。
2. **验证提取与保留**：检查参考包源 hash；确保课程 CSV、历史证据、LICENSE、项目 skills 和已确认设计有可恢复副本。源文件变动时重新提取受影响片段。
3. **退出旧运行链**：从活跃树移除旧 `frontend/`、`custom_components/`、`flows/`、旧 Compose／Dockerfile／启动脚本，以及 `langgraph_demo/` 原型运行入口；旧源代码通过基线 Git 历史恢复。原型目录退役前完成其必要提取，不留下仍指向旧目录的启动器。
4. **整理证据与样例**：课程价格移动到带来源的 fixture 位置；`OPEN_DEMO.html`、历史截图、eval 和 walkthrough 保存在历史证据目录。HTML 引用的截图与 README 相对链接一并处理，历史说明明确指向可复现的旧提交，不能继续冒充当前启动指南。
5. **替换入口说明**：同步重写根 `AGENTS.md`、README、依赖与部署入口，使它们指向目标结构。保留旧 Langflow 目录期间，不能单独删除其组件发现所需的空 `__init__.py`。
6. **保护本地状态**：`.env`、本地数据库、`a4_langflow_data/`、`knowledge/`、用户保存的 `portfolio.json` 和 `.venv` 不属于代码清理的自动删除范围。预览验证截图／浏览器日志可按明确名单清理或忽略，不能一并删掉设计资产。
7. **验证边界**：检查活跃入口和配置中不再引用旧运行链；检查 fixture hash、证据链接、导入路径及文档一致性。将 cleanup 的差异与后续业务实现分开，便于回退和审阅。

最终 cleanup 尚未执行。本轮仅新增架构／迁移资料和提取包，旧代码、部署配置及本地状态保持原样。

独立审阅已核对提取内容及源 hash，并复核了当时方案中的投递补偿、专家任务所有权和快照封存三项修订；未发现这些修订中的剩余实质矛盾。此结果是此前方案的设计／来源审阅，不是新 Kubernetes 提案的验收，也不是 A2A、GCP 或生产功能已经运行通过的声明。

## 实施前仍需明确

- 个股支持池、筛选依据、profile 转约束规则和可行性处理；已确认个股为核心，ETF 与主流币补充，不能改回 ETF 主导。
- 预测目标、模型、期限和样本外评估要求；保留情景与预测的语义区别。
- 真实账户估值、资金流、混合日历和数据覆盖的规则。
- 身份服务最终选择、具体契约、SDK 版本与 GCP 参数。

这些事项影响正式实现计划；不影响现在确定复用来源和清理边界。原型的数值、示例比例、GARCH 期限与旧单用户假设均不能填补这些尚未确定的设计。
