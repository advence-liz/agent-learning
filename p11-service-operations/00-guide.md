# 服务运维体系：从系统基础走到可靠交付与持续运营

> 本章不对应原站文章，是知识库的补充章节（独立原创）。

<div class="ops-learning-hub" markdown="1">

<div class="ops-lead" markdown="1">

**一句话结论：以行业通用知识为骨架，以可运行项目为验证载体。** 学会解释系统、交付变更、衡量可靠性、处理事故和恢复数据，而不是只会操作某个项目的控制台。

**19 篇讲义 · 7 个学习阶段 · 1 个必修实战项目**

面向会写 Web/API、但尚未系统承担服务运维的开发者。需要基本 Git、终端和 HTTP 知识；本地项目使用 Python 3.12，不需要云账户、Docker、模型密钥或付费服务。Linux、Terraform、Kubernetes 和云平台内容分别注明适用条件，不要求先把全部工具安装齐。

[开始学习：系统与网络基础](13-systems-foundations.md){ .ops-action }
[先动手：服务运维实验室](../code/service-ops-lab/docs/index.md){ .ops-action }
[按故障查阅：事故响应](10-incident-response.md){ .ops-action }

</div>

## 行业对标的是能力和阅读方式，不是复制一份工具目录

<div class="ops-coverage" markdown="1">

| 参考体系 | 借鉴的能力与页面组织 | 本栏目如何落实 |
|---|---|---|
| [Google SRE Workbook](https://sre.google/workbook/table-of-contents/) | 基础→实践→组织；SLO、错误预算、toil、事故与复盘 | 单设可靠性目标和运营治理，操作章节与政策章节分开 |
| [DevOps Roadmap](https://roadmap.sh/devops) | 按能力规划学习，并用项目积累经验 | 系统/网络基础→IaC→交付→运行→观测→恢复；不是工具必须全选 |
| [AWS Well-Architected](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html) | 以问题评估运营、安全、可靠性、性能、成本和可持续性 | 每阶段有判断问题、失败边界和可验收出口，不冒充认证或正式审计 |

</div>

对标核对日期：2026-12-11。这些是公开的专业参考，不是一个统一的“市场认证标准”。这里只原创提炼能力与信息架构，不复刻课程正文、品牌界面或商业产品。开源工具语义仍以各章官方来源为准。

现有发布、配置、迁移和恢复讲义保留原链接；新增系统基础、IaC、SLO、安全供应链、性能韧性与治理。栏目从项目经验集合升级为通用学习体系，项目仍不可缺少，但不决定全部知识范围。

## 七个阶段都有进入条件、学习内容和完成出口

<div class="ops-paths" markdown="1">

### 01 · 看懂系统与状态归属

从[系统与网络基础](13-systems-foundations.md)到[服务地图](01-service-map.md)。能解释进程、文件描述符、DNS/TLS、运行平台与数据归属，先确定问题在哪层。

**完成出口**：画出自己的请求流和控制流；用只读证据区分系统、网络与业务问题，不把“可连通”当“可授权”。

### 02 · 让基础设施与发布变得可审查

学习 [IaC 与漂移](14-infrastructure-code.md)、[构建与 GitOps](02-delivery-release.md)、[配置与密钥](04-config-secrets.md)。把代码、镜像、状态、配置和权限版本串起来。

**完成出口**：说明 plan、CI、部署审批和业务验收各证明什么；能解释为什么关闭保护或强制解锁不是正常修复。

### 03 · 控制运行容量与安全边界

学习[运行承载](03-runtime-capacity.md)、[网络身份](05-network-auth.md)、[安全与供应链](16-security-supply-chain.md)。理解探针、退出交接、连接池、身份与不可信输入。

**完成出口**：定义新请求拒绝与已有任务交接；区分认证、授权、签名、漏洞扫描，不让一个绿色扫描替代所有安全控制。

### 04 · 用目标和信号判断可靠性

先读 [SLI/SLO 与错误预算](15-slo-error-budget.md)，再读[可观测性](06-observability.md)和[性能与韧性](17-performance-resilience.md)。目标来自用户旅程，不是从监控面板反向挑漂亮数字。

**完成出口**：定义有效/好事件、观察窗口、无流量行为和预算政策；建立限定负载的实验，不把平均 p95 或零数据当健康。

### 05 · 保护数据并验证恢复

学习[数据迁移](07-data-migrations.md)、[备份恢复](08-backup-recovery.md)、[存储任务](09-storage-jobs.md)。关注新旧代码共存、状态机、幂等、租约与一致恢复点。

**完成出口**：在独立目标读回业务记录；区分持久化、复制、备份和恢复，明白代码回退为什么不等于数据回退。

### 06 · 在故障中协调止损与接管

学习[事故响应](10-incident-response.md)与[多区域和成本](11-regions-cost.md)。确认影响、保留现场、控制放大，再讨论跨区写入隔离和恢复。

**完成出口**：用时间线记录观察、假设、动作、结果；写出停止条件、回切边界和未恢复范围，不靠重启次数证明根因。

### 07 · 把知识变成持续运营能力

学习[运维治理](18-operations-governance.md)，完成[最小证据实验](12-operations-lab.md)和贯穿项目验收。安排责任、值班、上线准备、toil 改造与复盘跟踪。

**完成出口**：提交一份带目标、证据、风险、负责人和清理记录的验收，不把一次实验写成生产高可用证明。

</div>

## 必修项目把同一个服务走过六个验收关卡

<div class="ops-project" markdown="1">

### 服务运维实验室

[进入项目首页与安装说明](../code/service-ops-lab/docs/index.md) · [按六个关卡实操](../code/service-ops-lab/docs/01-lab-path.md)

用一个真实运行的本地 API、后台 worker 和 SQLite 状态完成：**版本/健康 → 幂等任务 → 有界拒绝 → 指标/SLO → 备份读回 → 重启恢复与清理**。每关有正常例、错误例、预期证据和不覆盖项。

它不是另一个只讲概念的项目：代码、测试和恢复记录都在仓库中，维护入口自动发现其 Python 工程。实验只支持受控单进程，不证明分布式选主、云权限、Kubernetes 滚动发布、PostgreSQL PITR 或区域容灾；这些由相应讲义给出升级条件与验收要求。

</div>

## 按目标选路线，项目不能被跳过

| 你的目标 | 阅读路径 | 最少交付 |
|---|---|---|
| 首次部署服务 | 阶段 1→2→3→4，补数据与上线准备 | 版本、流量、权限、SLO 和项目关卡记录 |
| 接手值班 | SLO→观测→事故→恢复→治理，再回补基础 | 事故时间线、runbook、恢复演练及项目失败例 |
| 理解平台与架构 | 基础→IaC→安全→性能→跨区→治理 | 状态/信任边界图、容量和恢复目标，项目用于检验边界 |
| 先体验再学习 | 项目六关→按失败点查讲义→补七阶段 | 不止跑通启动；还要有拒绝、恢复和清理证据 |

## 完整目录保留稳定链接，概念与操作分别查

<details><summary>查看全部 19 篇讲义</summary>

- [本章导读](00-guide.md)
- [系统与网络基础](13-systems-foundations.md)
- [服务地图与环境边界](01-service-map.md)
- [基础设施即代码](14-infrastructure-code.md)
- [构建与发布](02-delivery-release.md)
- [运行承载与容量](03-runtime-capacity.md)
- [配置与密钥](04-config-secrets.md)
- [网络与身份](05-network-auth.md)
- [安全与供应链](16-security-supply-chain.md)
- [SLI/SLO 与错误预算](15-slo-error-budget.md)
- [日志、指标、链路与告警](06-observability.md)
- [性能与韧性](17-performance-resilience.md)
- [数据迁移](07-data-migrations.md)
- [备份与恢复](08-backup-recovery.md)
- [存储、任务与清理](09-storage-jobs.md)
- [事故响应](10-incident-response.md)
- [多区域、配额与成本](11-regions-cost.md)
- [运维治理与上线准备](18-operations-governance.md)
- [最小实验与验收矩阵](12-operations-lab.md)

</details>

## 证据只说明实际验证到哪一层

| 等级 | 能证明 | 不能代替 |
|---|---|---|
| 官方机制核对 | 文档中指定工具与版本的语义 | 当前集群配置或生产行为 |
| 配置/查询示例 | 阅读和操作路径，执行前需核对权限与目标 | 已运行和已成功 |
| 本地项目实测 | 指定输入下服务、拒绝、恢复的真实结果 | 多实例、真实负载、云安全与完整灾备 |
| 真实环境验收 | 指定版本、环境、时间窗的业务证据 | 所有区域与未来永远可靠 |

本栏目使用虚构服务和公开来源，历史工程经验只用来提出问题，不复制内部地址、账号、资源或专属命令。不要把公司名称换掉就直接执行旧操作，也不要把扫描零命中称为绝对没有敏感信息。

## 常见坑

- 把市场页面对标理解为换皮：学习前置、内容分层、阶段出口和必修实战更重要。
- 只补项目里用过的工具：没有 Kubernetes 的服务同样需要系统、SLO、安全与治理知识。
- 把部署、可观测性或备份的单点成功当作完整交付，遗漏用户旅程与恢复目标。

## 练习

1. 选一个服务，用七阶段标出你缺少的能力和证据。

<details><summary>提示</summary>

写“缺 SLO 的有效事件定义”，不要只写“缺 Prometheus”。工具存在与能力形成是两件事。

</details>

2. 完成项目后，列出上生产仍需补的五项验收。

<details><summary>提示</summary>

至少包括访问授权、分布式所有权、真实数据恢复、负载与外部依赖、发布回退；不能将本地 SQLite 结果外推到多区域。

</details>

## 延伸阅读

- [Google SRE Workbook](https://sre.google/workbook/table-of-contents/)：基础、实践、组织三层。
- [DevOps Roadmap](https://roadmap.sh/devops)：行业能力路线与项目入口。
- [AWS Well-Architected](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html)：质量维度与持续改进。
- [后端系统](../p10-backend-systems/00-guide.md)：深入数据库、缓存和队列机制。

</div>
