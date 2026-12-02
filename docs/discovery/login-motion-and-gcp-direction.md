# 登录动效与 GCP 演示部署

日期：2026-12-01；视觉参考更新：2026-12-02。状态：新增需求及方向讨论；不是完成部署、完整产品设计审批或生产实现。

**2026-12-02 用户确认部署选择：** 用户已选择“需要 Kubernetes：Docker 镜像部署到 GCP 的 GKE”，交付路径为 **Docker 镜像 → GCP Artifact Registry → GKE**，GCP 始终是固定部署目标。Cloud Run 是同属 GCP 的另一种容器运行服务，下方原方案保留为历史研究；这不是更换云平台。本文视觉研究继续保留，当前架构以 [容器化演示与 Agent 架构提案](containerized-demo-agent-architecture.md) 为准。本地 Compose／Kubernetes 验证以及具体 Agent 框架、数据库和认证方案仍是实现者建议；Docker／GKE 本身不强制选用 Keycloak＋PostgreSQL，用户也尚未确认这项选择。Kubernetes 常驻服务的成本不能沿用 Cloud Run 缩容至零的假设。

## 用户明确要求

- 保留已选定的深色金融工作台，在登录／品牌区域使用 text scramble 和更硬朗的字体。
- 加入鼠标 spotlight、背景流动数字／货币符号和更多 border beam。
- 用户进一步明确，背景更准确的视觉参考是 **Gradient ASCII**；此前的 Dot Grid 描述不足以表达目标。字符内容使用 `$`、股票代码式片段与数字，而非无语义的随机 ASCII 乱码。保留缓慢浮动、鼠标互动／排斥及弹性回位，以及此前的标题 scramble、spotlight、border beam 和硬朗字体。具体渐变图案、字符密度与排布尚未批准。
- 最终在 Google Cloud 运行。
- 首版定位课程／作品演示：完整展示核心流程，优先控制闲置成本，OKX 同步可在演示时触发。
- 2026-12-02 确认：完整环境与部署使用 Docker 和 Kubernetes；Docker 镜像通过 GCP Artifact Registry 发布，并部署到 GCP 的 GKE。

## 动效提案

| 元素 | 具体表现 | 触发与可读性 |
| --- | --- | --- |
| 品牌标题 | 字母与数字随机字符逐步还原文字 | 初次约 850 ms，悬停／重播可触发；输入框和资产数值不做随机替换 |
| 字体 | 标题候选 Oxanium；代码、价格与数字候选 JetBrains Mono；正文采用清晰的系统字体／中文回退 | 标题更有棱角；表格保留可读字号和数字对齐，字体尚非用户指定的精确款式 |
| Spotlight | 跟随鼠标的青色径向光晕，微亮背景网格 | 装饰层不截获点击；触屏及减少动态模式保持静态照明 |
| 金融字符渐变背景 | 以 Gradient ASCII 为视觉方向，使用 `$`、股票代码式片段和数字形成流动的渐变字符场；保留鼠标互动与回位要求，具体图案和渲染方式待设计 | 纯装饰，不展示真实财务数据，不截获点击，不穿过表单／正文阅读层；触屏不依赖鼠标排斥，减少动态模式保持静态。现有 Canvas 粒子原型只验证了上一轮排斥／回弹概念 |
| Border beam | 登录框和主按钮的边缘光束，之后扩展至 AI 面板、选中区域和分析中状态 | 周期约 8 秒可调；品牌装饰与实际分析进度语义区分；静态状态不伪装成正在运行任务 |

登录页使用较强的沉浸感；工作台保持表格／图表主体，在需要引导注意的位置保留光效。这个强度分配是实现者提案，可按用户反馈调整，并非削减用户要求的效果。

动态视觉示意 `previews/login-motion-study.html` 包括标题重播、暂停、跟随光晕、背景字符和边缘光束。它是上一轮将 DOM 漂浮字符改为 Canvas 字符粒子的排斥／回弹原型，并非直接安装 React Bits 组件；尚未按最新 Gradient ASCII 方向重做。它使用只读示例输入，没有认证、网络业务请求、OKX 连接或账户存储；不属于产品实现，也不替代后续 React 页面。

组件分工建议为 React 页面、shadcn/ui 表单／表格等控件，加上定制的 React Bits GradientASCII 背景。2026-12-02 核实的 [React Bits Gradient ASCII](https://reactbits.dev/backgrounds/gradient-ascii) 支持通过 shadcn CLI 安装：`npx shadcn@latest add @react-bits/GradientASCII-TS-TW`；这表示兼容其组件分发方式，不表示它是 shadcn/ui 的内置背景。其 `characters` 参数是按亮度映射的单字符字符串：加入 `$`、数字与字母可以调整字符集合，但不能仅靠这个参数保证显示完整 `AAPL`／`NVDA` 等多字母代码，完整 token 需要自定义渲染。组件提供鼠标附近字符 scramble 和点击波纹；此前要求的粒子位置排斥／弹性回位属于额外行为，需要单独实现。以上为技术研究与实现建议，本轮没有执行安装或修改预览。

前一版验证记录：检查了 HTML 标识与表单标签、文件大小及 JavaScript 语法；通过本地预览在 1060×850、352×1100 浏览器视口检查桌面与窄屏布局并查看截图。标题在重播后恢复为 Risk Desk；鼠标移动更新光晕位置。原先使用 form submit 在沙箱中被阻止，已改为显式预览按钮并重新核实；按钮仅更新本地状态文案。

上一轮 Canvas 字符粒子验证：浏览器内连续事件测试中，鼠标推开后有 24 个粒子偏移超过 3 px；移开约 0.5 秒后降至 14 个，约 1 秒后归零，平均偏移显示为 0.00。暂停后像素保持不变；`prefers-reduced-motion` 测试进入 `rd-off` 静态状态，偏移归零。320 px 布局无横向溢出。截图保存在 `previews/.validation/`。这些结果仅验证该粒子原型，不代表最新 Gradient ASCII 方向已经实现，也不证明真实认证、OKX 或云端功能已经集成。

动画在页面不可见时暂停，并尊重减少动态效果设置；读屏读取稳定品牌文字，字符随机变化不作为持续播报。生产实现应按字体许可携带授权文件，优先自托管所选字体。

参考：[React Bits Gradient ASCII](https://reactbits.dev/backgrounds/gradient-ascii)（最新视觉方向）、[React Bits Dot Grid](https://reactbits.dev/backgrounds/dot-grid)（此前交互参考）、[Magic UI Hyper Text](https://magicui.design/docs/components/hyper-text)、[Border Beam](https://magicui.design/docs/components/border-beam)、[Aceternity Card Spotlight](https://ui.aceternity.com/components/card-spotlight)、[Oxanium](https://fonts.google.com/specimen/Oxanium)、[JetBrains Mono](https://fonts.google.com/specimen/JetBrains+Mono)。本轮仅研究组件能力，没有安装组件库、付费模板或开发用 MCP。

## 历史 GCP 部署提案（已被取代）

此前比较了 GKE、自管 VM 和托管按需服务，并为了降低课程演示的闲置成本与运维负担推荐按需托管。以下记录当时的实现者建议，已不再作为实施依据；用户随后明确的 Docker／Kubernetes 要求取代了这项取舍。GCP 平台与演示场景继续是用户确认项。

```text
浏览器 → Firebase Hosting（React 静态前端）
       → Firebase Authentication（账号身份）
       → Cloud Run 应用 API／协调器
            → 独立且受 IAM 保护的 A2A specialist 服务
            → MCP 数据工具／连接服务 → Yahoo、OKX、研究来源
            → Firestore：profile、组合、任务、版本与事件
            → Cloud Storage：较大的快照与产物
            → Secret Manager：服务和账户连接凭据
```

- Cloud Run 最小实例数建议为 0，按需运行；设置最大实例数和资源上限。首次调用可能冷启动，展示真实启动／运行状态，不能承诺零延迟或零费用。
- 服务端验证 Firebase ID token，并将用户隔离落实到每次数据与任务访问；agent 间采用服务身份认证，用户身份与服务身份分别验证。
- 演示版提供「同步 OKX」「开始复盘」，保留月度／季度偏好。未启用的自动巡检／外部提醒应明确标示，不能声称后台持续检测所有偏离。
- 分析任务先持久化 run ID；需要可靠异步执行时以 Cloud Tasks 调度，并通过持久化状态让前端查询或重连。不能返回响应后依赖容器内的临时后台线程完成任务。
- Cloud Run 本地磁盘不作为持久数据库；不用内存或本地 SQLite 保存正式用户、持仓和任务状态。
- Cloud Tasks HTTP 目标有最长 30 分钟的处理期限；后续超过该范围的批量回测再评估 Cloud Run Jobs。
- 暂不默认引入 Cloud SQL、Scheduler 或固定出口网络。若 OKX API key 绑定 IP 白名单，则须配置受支持的固定出口方案（VPC egress＋Cloud NAT＋保留地址），不能忽略或移除现有白名单要求。
- GCP project、region、预算额度、登录提供方和域名在部署准备阶段确定；本轮未创建资源、开启计费或索取凭据。

历史技术依据及官方链接见 [GCP 研究记录](../../research_notes/deployment/gcp_findings.md)。页面视觉动效在浏览器执行；云端设计重点是身份、持久数据、任务执行及集成。

## 历史认证与资料存储提案（已被取代）

用户曾提出 Keycloak 与 Google 托管服务的选择问题；认证供应商尚未确认。此前建议首版采用 Firebase Authentication 的邮箱／密码和 Google 登录，保留完全自定义的 React 登录页及上述视觉动效。下表保留旧方案；新的容器化提案建议 Keycloak 与独立的 PostgreSQL 身份数据库，应用资料使用自己的数据库。仅因为部署到 GCP，本身不需要升级 Identity Platform。

| 信息 | 建议服务与边界 |
| --- | --- |
| 账号身份、登录方式、密码认证、验证与重置 | Firebase Authentication；应用资料文档不保存密码 |
| 问卷、投资偏好、持仓、目标组合、分析记录 | Firestore，绑定服务端验证后的 `uid`；偏好可在 Settings 修改并保存版本，每次读取／修改都落实用户访问隔离 |
| OKX API key、secret、passphrase | Secret Manager；应用数据库只保存连接与 secret 引用，授权后端按需读取 |
| AI／A2A 输入 | 当前已确认偏好及相关组合数据的必要子集；不传入密码、登录 token 或 OKX 密钥 |

Keycloak 是身份与访问管理服务，背后使用数据库，而不是把所有账号、偏好和投资记录存放在一起的通用数据库方案。若选择自建 Keycloak，还要运维身份服务、数据库、备份与升级。此前以减少维护为由推荐托管认证；新增的完整容器化要求改变了这一取舍，但并不等于用户已经选定 Keycloak。

以上是历史架构研究，没有创建 Firebase／GCP 资源，也没有接通真实认证、账户存储或 OKX。详细比较与官方依据见 [认证研究记录](../../research_notes/deployment/authentication-options.md)：[Firebase Authentication](https://firebase.google.com/docs/auth)、[Keycloak 数据库配置](https://www.keycloak.org/server/db)、[Keycloak 生产配置](https://www.keycloak.org/server/configuration-production)。
