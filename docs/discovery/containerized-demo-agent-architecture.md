# 容器化演示、Agent 执行与缓存设计

> 实施状态更新（2026-12-02）：下文为设计依据。第一版现已使用直接 OpenAI SDK + LangGraph StateGraph、官方 A2A／MCP SDK、Keycloak、PostgreSQL 和 Redis 实现并通过本地 Docker 联调；没有引入独立 LangChain 依赖。结构化图表存 PostgreSQL，上传文件存受保护共享卷。当前命令和验证边界见[README](../../README.md)及[验证记录](../../reports/rebuild-validation.md)。GKE 仅完成配置交付与渲染检查；不代表已部署。

日期：2026-12-02。状态：设计提案；用户已明确选择 Docker 镜像部署到 GCP 的 GKE，在云端实际运行并交付 Kubernetes 配置。学校提供 OpenAI API key，演示账户允许虚构持仓，但提问、模型调用和 MCP 查询必须真实执行。框架、数据库、认证及具体 GKE 配置仍是实现建议，尚未安装或部署。

最终平台始终是 GCP；Docker 是镜像交付方式，GKE 是本次选定的 GCP Kubernetes 运行服务。Cloud Run 也是 GCP 的容器服务，保留为此前比较方案，并非另一云平台。认证和数据库选择不由 Docker 自动决定。[旧代码审阅、参考提取与最终 cleanup 顺序](architecture-and-migration.md)仍有效；cleanup 继续安排在首次新产品实现之前。

## 已确认要求与解释

- 最终部署 GCP，课程演示需要完整可复现环境；应用及运行依赖通过 Docker 镜像交付，并提供 Kubernetes 部署。
- 数据库预置完整的虚构用户、偏好与持仓，演示可以从已有组合直接开始。真实注册用户继续填写自己的问卷，Settings 可修改偏好。
- 演示用户拥有可从正常登录页使用的邮箱格式账号和密码；真实账户导入不可用时可切换登录此账号。模型统一调用学校提供额度的 OpenAI API；不引入 Gemini／Vertex AI 模型依赖。
- 演示提问必须触发真实模型及所需的 A2A／MCP 调用，并展示实际数据查询过程。虚构持仓不能触发预录模型回复，也不意味着行情应默认为合成数据。
- 保存并复用记忆与内容，控制重复输入和 Agent 调用成本。
- 三个独立 A2A 专家为 Portfolio Planner、Research Analyst、Quant & Forecast。用户要求考虑每个 Agent 的“React framework”；结合语境暂按 **ReAct 推理与工具调用模式**理解，区别于前端 React，尚未获得单独确认。
- English-only UI、统一顾问、可展开的真实 Agent 活动摘要、实际／目标／候选组合分离、图表数据可追溯等既有要求继续有效。

## 框架选择

| 方案 | 对本项目的适用性 |
| --- | --- |
| LangGraph + LangChain | 推荐。共享运行机制、持久 checkpoint、工具调用及预算控制；已有 PR1 提供参考，但旧串行流程不能直接当成完整实现。 |
| Google ADK（此前比较方案） | 框架选择与模型供应商是两件事；部署 GKE 不要求 ADK。当前建议沿用 LangGraph／LangChain，并统一接入 OpenAI，无需为 GCP 部署迁移框架。 |

推荐只使用一套 Agent 框架。**ReAct 是执行模式，LangGraph／LangChain 是实现框架，A2A 是 Agent 间任务协议，MCP 是数据与工具协议。** 不把三种协议／模式混为三个框架，也不要求每个专家使用同样的循环。

| Agent | 内部执行方式 | 主要产物 |
| --- | --- | --- |
| Portfolio Planner | 有界 ReAct 配合明确阶段。读取确认后的 profile 和持仓，形成候选要求，通过协调器请求 Research／Quant，依据验证结果有限修订；信息不足时询问用户。 | `PortfolioProposal`、约束来源、待澄清项、修订理由 |
| Research Analyst | 有界检索 ReAct。确定证据需求，通过 MCP 检索、去重、核对日期／来源，有限补查；资料不足可以返回缺失状态。 | `ResearchEvidence`，区分事实、推断、缺失项 |
| Quant & Forecast | 确定性计算图为主。校验输入、读取封存快照、生成或评估权重、校验约束、计算风险／回测／预测、验证数值产物。LLM 只选择已支持方法和解释结果。 | `ConstraintReport`、`RiskReport`、`ChartArtifact` |

协调器拥有全局运行预算和子任务关系；Planner 不绕过协调器递归启动一组不可追踪的专家。每个角色有固定工具允许列表、结构化输出、超时、模型／工具调用及修订上限。预算在配置中设定并通过演示测量，不预先承诺任意次数足够。

当前 LangChain 文档推荐 `langchain.agents.create_agent`；旧 `langgraph.prebuilt.create_react_agent` 示例已弃用。内置 middleware 可限制模型和工具调用；这些机制需要与应用的跨任务成本记录结合。[迁移说明](https://docs.langchain.com/oss/python/migrate/langchain-v1)、[调用限制](https://docs.langchain.com/oss/python/langchain/middleware/built-in)、[ADK 文档](https://google.github.io/adk-docs/)

用户看到的是实际阶段、工具活动、证据和简短分析摘要。模型私有思维链不作为产品接口。解释已有图表只取其已保存产物；无需每次唤醒全部三个专家。图表数据由计算代码生成，前端用固定组件绘制和导出；LLM 不生成权威价格点位或任意可执行绘图代码。

## Docker 与 Kubernetes 部署

确认的发布路径为 **Docker build → GCP Artifact Registry → GKE**。同一仓库构建固定版本镜像，开发使用 Compose，本地 Kubernetes（建议 kind）用于发布前验证，云端在 GKE 实际运行 Kubernetes。Compose 是开发入口，不能替代要求交付的 Kubernetes 配置。Python 业务依赖、Node 构建依赖、数据库初始化和迁移都进入容器流程；宿主 `.venv` 不再是启动产品的必需条件。[GKE 容器部署流程](https://docs.cloud.google.com/kubernetes-engine/docs/deploy-app-cluster)

```mermaid
flowchart TB
    Browser[Browser] --> Web[Web container]
    Browser --> Auth[Keycloak]
    Browser --> API[Application API]
    API --> DB[(PostgreSQL)]
    DB --> Worker[Coordinator worker]
    Worker <-->|A2A| Planner[Portfolio Planner]
    Worker <-->|A2A| Research[Research Analyst]
    Worker <-->|A2A| Quant[Quant and Forecast]
    Planner --> MCP[MCP gateway]
    Research --> MCP
    Quant --> MCP
    Worker --> MCP
    MCP --> Cache[(Redis cache)]
    MCP --> Providers[Yahoo / OKX / research or fixtures]
    Quant --> Math[Shared quant package]
    Worker --> Objects[(Object storage with PVC)]
    MCP --> Objects
    API --> Objects
    Auth --> IdentityDB[(Separate identity database)]
```

| 部署单元 | 建议职责 |
| --- | --- |
| Web、API、worker、3 个专家、MCP gateway | 7 个应用运行角色。Web 独立镜像，Python 角色可共享镜像并使用不同入口；不需要 7 个仓库。 |
| PostgreSQL | 业务资料、账本、版本、任务、事件、产物索引与 checkpoint；持久卷和备份。身份及各框架表使用分开的数据库／账号或经验证的 schema 权限。 |
| Redis | 可淘汰、可重建的缓存。清空后影响性能，不丢失用户资料、分析任务或已接受方案。 |
| 对象存储容器 + PVC | 不可变行情／研究快照、上传文件、图表产物。采用 S3-compatible 接口；具体受维护实现、许可和镜像版本在实施计划中核验后固定。 |
| Keycloak | 推荐的容器化身份服务，使用独立 PostgreSQL database／账号；不存放投资偏好和业务持仓。 |
| Migration／seed／reset Jobs | 先迁移，再幂等播种演示 workspace；不在每个 API Pod 启动时自动重置数据。 |

Keycloak 可通过 OIDC 登录流程和自定义主题延续登录页设计；不为方便自定义 UI 而让应用自行保存密码。终端用户 token 与服务间凭据分别验证；Kubernetes ServiceAccount 和 NetworkPolicy 本身不会认证 A2A HTTP 请求。内部服务需校验调用者、audience 与授权范围，用户归属从受信任请求上下文取得。[Keycloak 容器](https://www.keycloak.org/server/containers)、[主题](https://www.keycloak.org/ui-customization/themes)

本地 secret 在运行时注入，不进入镜像、Git 或 fixture。Kubernetes Secret 不等于自动加密的凭据保险箱；部署需配置访问权限与适当的静态加密。真实 OKX 连接凭据由连接层保管，应用记录只关联受保护的 secret reference／加密记录，模型、checkpoint 和日志不保存密钥。GCP Secret Manager 可作为云环境适配，但本地演示不能依赖它才能启动。

交付包括 Compose、Dockerfiles、锁定依赖、Kubernetes base 与 local／GKE overlays、资源 requests／limits、startup／readiness probes、持久卷、初始化 Job 和备份恢复说明。使用相同发布镜像 digest；不同 CPU 架构需验证多架构构建。Docker 构建的 OCI 镜像可以由 Kubernetes 的 containerd 等运行时执行，无需在 Pod 内运行 Docker daemon。[Kubernetes 容器运行时](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)

GKE 已由用户选定；Autopilot 是具体模式的初选建议，Standard 留作资源控制或实测成本更合适时的替代。常驻数据库、认证、缓存、存储和网络有持续费用，不能沿用 Cloud Run 的缩至零思路。课前启动／预热和课后停用的运行手册需要保护持久数据；单副本演示环境不宣称高可用。[GKE 计费](https://cloud.google.com/kubernetes-engine/pricing)

## OpenAI 模型接入

模型由学校提供的 OpenAI API key 接入，GCP 负责托管服务，两者独立。后端使用官方 SDK／兼容的 LangChain OpenAI 适配，key 通过运行时 secret 注入；模型名配置化，选学校实际允许调用的模型。如果学校另有代理地址，再配置 `OPENAI_BASE_URL`，不预先假定必须经过代理。需要验证 streaming、工具调用、结构化输出和缓存参数在所选模型／端点可用。[官方 Python SDK](https://github.com/openai/openai-python)

ChatGPT 使用额度与 API 账单分别管理。学校 key 的可用模型、API credit 和限额以学校项目为准，不能仅凭 ChatGPT 有免费额度就认为网站调用免费；符合条件的促销 API credit 也属于关联的 API 组织。[OpenAI 额度说明](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)

旧 `langgraph_demo/workflow.py` 的 `summarize` 会在 `source == "course"` 时跳过 OpenAI；此耦合不能沿用。持仓来源、市场数据来源与模型执行应分别配置。演示账号和真实账号均走实时 OpenAI 调用；学校 key 不可用时显示真实服务错误，不能返回脚本答案冒充完成。

## 持久任务、checkpoint 与用户记忆

API 在一次 PostgreSQL 事务中创建 run 和 job。worker 从持久 job table 领取任务，使用租约、心跳、受限重试、取消标记和幂等提交；过期租约由有界轮询恢复。任务不由 Redis 缓存承载，也无需 Cloud Tasks／Cloud Scheduler。多消费者领取可使用 `FOR UPDATE SKIP LOCKED`，领取事务应短暂，不能持有行锁等待模型响应。[PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html)

每个专家仍拥有其持久任务记录，以项目的 `operation_id` 对应 A2A task ID、输入 revision、租约和产物。重试先找回既有任务，过期执行者不得提交。首版在有界 A2A 请求内完成阶段；若提前返回 accepted，则必须先持久入队，由可恢复执行器接手，不能依赖临时后台线程。重复外部调用可能发生，幂等结果不等于模型供应商恰好只收费一次。

推荐官方 `AsyncPostgresSaver` 保存线程执行状态；跨会话 `AsyncPostgresStore` 按需要加入，不为首版结构化 profile 读取预先引入向量检索。它们与应用任务控制分工：[LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)、[PostgreSQL memory](https://docs.langchain.com/oss/python/langgraph/add-memory)。

- **Checkpoint**：图执行到哪里、节点状态、恢复所需消息。线程由服务端绑定用户／角色／run，不能只靠猜不到的 thread ID 做授权。
- **用户记忆**：应用表中版本化的已确认偏好、已接受决策、对话及其摘要；跨线程检索只提供与当前问题相关的内容。框架 Store 是可选适配，不是另一份可随意修改的 profile 真值。
- **Job／lease／outbox**：谁有执行权、重试与取消、事件投递及最终提交。Checkpoint 不自动实现这些业务保障。

各角色不得共享无权限区分的 checkpoint 表。框架 setup／migration 由单次初始化过程执行，并验证所选 SDK 的数据库或 schema 配置；不假定表名、schema 参数或原子事务能力。恢复在节点／阶段边界进行，不承诺恢复到任意 token 位置。外部工具副作用及产物提交继续使用业务幂等键。

所有结果仍绑定 profile、holdings、market、portfolio 版本及封存 run manifest。协调器封存 revision；发现新资产或刷新数据需创建新 revision 并重算相关结果。旧聊天引用保持指向旧快照。SSE 按持久事件游标重连；图表产物校验并提交后才结束对应 skeleton。

## 完整演示用户与数据集

建议主样例为 **Alex Morgan — Demo**：虚构回访用户，USD，初始入金 $100,000，长期积累、5–10 年后用钱、季度复盘；风险原答为平衡波动与增长、下跌后维持并复核；行业兴趣为 Information Technology／Health Care；允许 BTC／ETH，虚构确认的加密上限 5%。这些仅属于演示样例，不是产品默认配置、已验证风险分数或真实用户画像。

建议登录标识为 `demo@portfolio.example`，它是应用内的虚构邮箱格式账号，不创建外部邮箱收件箱。Seed 在身份服务中创建正常可认证的演示用户，关联业务数据库的完整资料；密码由演示环境配置并作为真实登录凭据校验，不能在前端写判断绕过认证。预置身份无需现场收验证邮件，普通用户注册流程不因此跳过验证。此处仅定义账号方案，尚未创建可用账号或密码。

| 数据组 | 完整性要求 |
| --- | --- |
| Identity | 独立 demo workspace、认证 subject 映射、`is_demo`、稳定数据集版本；登录秘密运行时创建，不硬编码可复用密码。 |
| Profile | 问卷全部适用答案、明确不适用项、确认约束、版本／时间及 `source: demo_fixture`；Settings 仍正常编辑。 |
| Ledger | 入金、交易、费用、现金流和内部转账；稳定事件 ID，明确数量／金额精度。 |
| Holdings | 由虚构账本重建数量和现金；初始页面可读取保存的估值，新查询使用当前 run 封存的行情版本。当前净值不直接写成初始入金。 |
| Market／research | 通过 MCP 读取真实来源数据，保存截止时间、资产映射、价格／公司行动、币种、覆盖及 hash；另保留有来源的历史快照作为数据服务故障时的候选回退。合成测试数据不得称为 Yahoo 实测。 |
| Portfolio | 实际持仓、已接受 target v1、待接受 proposal v2，保留不同对象和版本。 |
| Results | 已校验的图表／风险产物、证据和 manifest，可首次登录立即展示。 |
| Experience | 简短历史对话、可追溯摘要、布局偏好、一个待复盘事件。 |

样例可设置一个可验证的目标偏离，展示“看持仓 → 询问 AI → 看 MCP 查询及 A2A 进度 → 看证据／预测 → 调整候选 → 接受新目标”。接受目标不改写真实持仓。演示账号直接读取 seed 持仓，无需真实 OKX 连接；如演示连接适配器，则显示 `Demo`，不能显示成已经连接用户真实账户。

另准备两个小型变体：完整 profile 但没有持仓的新用户；明确排除加密资产并有行业限制的用户。由同一版本化 seed 机制派生，用于证明生成结果受不同偏好约束。

Seed 使用稳定 ID、事务／锁和版本校验实现幂等，不重复记账。Reset 只重建指定 demo workspace，先取消／隔离旧任务，改变 demo generation 并使旧执行者失去提交权限，再恢复基线并刷新其缓存。不能影响真实账户、真实 OKX 或其他用户。

## 真实查询与演示账号回退

用户最新要求取代之前的“冻结数据为主演示、Offline Replay 作备用”提案。交付以真实 OpenAI 与真实 MCP 调用为准；预录模型回复不在当前演示方案内。

| 情况 | 运行行为 |
| --- | --- |
| 正常账户 | 已导入真实持仓；OpenAI 接受提问，相关 Agent 通过 MCP 获取数据并进行实际计算。 |
| 演示账户（确认要求） | 使用预置虚构持仓，仍实际调用 OpenAI、A2A、MCP 和行情 provider；不依赖 OKX 登录或账户同步。 |
| 行情 provider 暂时不可用（回退建议） | MCP 实际执行查询，按明确策略读取此前保存的真实历史快照，显示 `Cached`／`Snapshot` 和原始数据时间；模型仍实时执行。没有满足请求范围的数据就返回缺失／失败，不能冒充最新数据。 |

切换演示账户解决真实持仓／OKX 集成失败，不解决 OpenAI 不可用。预置图表可正常展示，但新问题的模型错误必须如实显示。需要联网查询的演示验收不宣称完全离线可用。

市场查询路径为 `Agent → MCP tool → Python yfinance adapter → Yahoo Finance → validated snapshot`。PR1 的 `langgraph_demo/market.py` 已有 `FastMCP` 工具和 `yf.download`，保留其分层思路并重做质量校验。Python package 封装外部数据访问，并不意味着不联网，也不替代 MCP 协议边界。yfinance 是社区维护的非官方 Yahoo 工具；课程研究用途符合其定位，但仍需处理网络失败与数据覆盖。[项目说明](https://github.com/ranaroussi/yfinance)、[下载接口](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html)

前端采用已讨论的 Agent 活动区域，展示真实调用产生的应用事件 `tool_started / tool_completed / tool_failed`，关联 A2A task／MCP request／产物 revision。展开后显示工具名、允许公开的标的与日期参数、来源、数据时间、耗时及 `Live / Cached / Snapshot / Failed` 状态。状态由服务实际执行产生，不用计时动画模拟数据抓取；无凭据和其他用户的私有信息。

缓存放在 MCP 数据服务内部：即使命中缓存，Agent 到 MCP 的查询仍可真实发生，但不能显示为本次重新请求 Yahoo。主演示选一条需要新分析的业务提问，并准备一次有范围的行情 refresh 来验证实际 provider 请求。解释既有图表时可直接读其产物，不为每条闲聊制造无意义的外部查询。

MCP 调用、Python provider 函数调用和新的 Yahoo 网络请求分开记录；yfinance 的历史查询也可能命中包内缓存，不能只绕过 Redis 就宣称发生网络请求。adapter 需提供脱敏的实际 upstream telemetry；锁定版本后验证 refresh 的包内缓存策略。结果携带 `snapshot_id / fetched_at / data_as_of / delivery_source / upstream_attempted / upstream_succeeded / coverage`，为 UI 状态提供依据。[yfinance 历史查询](https://github.com/ranaroussi/yfinance/blob/main/yfinance/scrapers/history.py)、[内部缓存实现](https://github.com/ranaroussi/yfinance/blob/main/yfinance/data.py)

验收至少覆盖空环境启动、正常登录演示账号、重复 seed、账本对账、Pod 重启、Redis 清空、worker 中断重试、真实断线重连、demo reset 隔离，以及“真实 OpenAI → A2A → MCP → Yahoo → 校验图表”的可观察流程。另验证 Yahoo 不可用时明确的快照回退／缺失状态，以及 OKX 不可用时演示账号仍可工作。

实际交易价格来自账本。历史估值价格必须与当时数量采用一致的拆股／公司行动口径，不能把复权历史序列直接乘未经匹配的持仓数量；也不能只凭 `auto_adjust=False` 就假定数据等于原始成交价格。分红、拆股和现金流水不得重复计算。课程 CSV 只沿用已记录的离线 fixture 身份。

## 记忆与缓存成本

目标是减少重复读取、重复计算和无必要模型调用；“全部 cache”不等于把所有历史全文反复发给模型。

| 层 | 保存内容与复用规则 |
| --- | --- |
| PostgreSQL 持久记忆 | 完整事件／对话、确认后的 profile 与决策、带覆盖范围的摘要；Redis 清空不丢记忆。模型只读取当前任务所需部分。 |
| 数据／工具缓存 | 公共行情按 provider、资产、日期、币种、复权口径和版本复用；私有持仓／记忆必须包含 workspace／用户／版本。读取始终验证权限与来源时间。 |
| 计算产物缓存 | 规范化输入 manifest hash + 方法／代码版本 + 参数／随机种子复用。行情或 profile 更新则生成新 key，不覆盖旧快照。 |
| 模型 prompt cache | 稳定角色规则、工具 schema 放在可缓存前缀，相关 profile／摘要与证据保持稳定序列化，当前问题放后面；按模型实际能力配置。 |

相关缓存命名空间包含持仓来源、行情来源／快照版本、模型／方法版本、`dataset_version / demo_generation`，再结合内容版本；合成测试 fixture 不得误命中真实来源结果，Reset 后不得复用上一代演示的私有结果。私有计算产物、摘要和模型结果继承 workspace／用户的授权范围；只有明确不含私人数据的公共内容才可以跨用户共享。供应商 prompt cache 的 key 不是访问控制，实际请求内容仍需先授权。

用户自由文本和外部研究内容始终作为数据处理，不能因为“记忆模板”就提升为可信 system／developer 指令。固定规则与经过确认的结构化 profile 分开组织。数据／模型／工具／策略版本改变必须刷新相应上下文；不能为了命中率沿用已失效偏好。相似语义问题不直接复用个性化投资结论；先核对完整输入版本。

OpenAI prompt cache 依赖可复用前缀；保留时间、写入费用和接口因模型不同。它降低重复输入处理成本，不是用户数据库，也不自动减少输出 token。具体模型确定后再选参数：不能将当前文档的新缓存字段直接塞进旧 PR1 默认模型调用。当前文档还区分新旧模型的 instructions 排列和缓存范围，需要按实际序列化验证。[Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

不为凑命中率添加无用 prompt。只预热确实会重复使用的内容，并把写入／预热费用计入实际成本。每次 run 记录模型调用数、输入／输出 token、cached input、适用的 cache-write token、工具缓存命中、耗时与费用；模型输入命中率按总 cached input / 总 input 计算，和 Redis 命中率分开报告。[缓存诊断](https://developers.openai.com/api/docs/guides/prompt-caching/diagnostics)

成本基准覆盖冷启动、同一用户连续追问、重复解释已有图表、重新生成组合、修改偏好和 demo reset。分别比较调用数、费用、命中率与正确性，先测量再制定命中目标；高命中不能掩盖过期结果或不必要的模型调用。

上下文用确认的 profile、可追溯摘要、近期必要消息及当前内容引用组装；价格表和全部 Agent 对话不在每轮全量传送。摘要按需要增量更新，避免每次对话再调用模型总结全部历史。改变 Settings 立即使新的请求读取新版本；旧 run 和旧图表仍能追溯原输入。

## 下一步设计边界

新增需求已纳入提案；未创建数据库、seed、镜像、集群或新产品代码。完整图表／投资算法仍需要明确支持资产池、约束映射、预测目标／期限、混合日历和账户绩效规则。此后形成实施计划，在新代码开始前完成已约定的旧运行链 cleanup；保留参考提取、设计资料和本地用户状态。
