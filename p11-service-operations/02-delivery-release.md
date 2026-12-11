# 构建与发布：同一版本的证据要穿过 CI、GitOps 和业务请求

> 本章不对应原站文章，是知识库的补充章节（独立原创）。

> **一句话结论**：成功的 CI、合并的部署 PR、同步的应用和可用的业务是四层证据；发布要核对同一目标版本，回退还要兼容配置与数据。

你改了前端解析逻辑，后端也升级了。流水线绿了，用户却还是看到旧卡片。常见原因不是“缓存玄学”，而是你只证明了后端版本，没有证明前端镜像、静态资源和浏览器拿到的版本。

先按 [IaC 与漂移](14-infrastructure-code.md) 确认基础设施来源与状态，再用 [安全供应链](16-security-supply-chain.md) 判断构建身份和产物；本章聚焦交付证据，不把流水线成功当成全部运维能力。

## 一次发布保留两份提交和一个不可变镜像标识

```d2
direction: down
code: 业务源码提交
ci: CI\n测试、构建、镜像
config: 部署配置提交\n目标镜像与参数
runtime: 工作负载\n实际 imageID
probe: 真实业务探针
code -> ci: 构建来源
ci -> config: 镜像引用
config -> runtime: 控制器同步
runtime -> probe: 版本与行为验收
```

业务仓库的提交说明“代码是谁”，部署仓库的提交说明“哪个环境想运行它”。镜像 tag 可以被覆盖；优先保留 registry 返回的 digest，并核对 Pod 的 `imageID`，不要自己编一个 digest 当示例事实。

| 阶段 | 成功标准 | 仍不能证明 |
|---|---|---|
| CI | 同 SHA 的测试、类型检查、扫描与构建成功 | 目标环境已切版本 |
| 部署 PR | 目标环境的镜像和配置变更被审查、合并 | 控制器已应用 |
| 同步与健康 | 实际资源对应 Git，工作负载健康 | 业务协议、外部依赖和持久状态正确 |
| 业务验收 | 正常与错误路径、版本、关键记录均核对 | 所有用户与所有区域都验证过 |

发布记录至少包括源码 SHA、部署 SHA、镜像 digest、目标环境/区域、配置版本、数据迁移、探针结果和停止条件。前后端单独填，不能把一个字段复用到两个服务。

## 强制门禁要在 PR 上有稳定检查名

必需检查必须对所有目标 PR 都能出现。把仅在 main push 后运行的部署 job 设为 PR 必需检查，会造成“永远等不到”；把有 `paths` 过滤或可选矩阵的 job 直接设为必需，也可能把无关变更卡死。

优先使用稳定的验证 job 或汇总 gate。汇总 job 用 `if: always()`，显式检查依赖的结论，只接受你定义为有效的成功状态；不能把失败、取消或未知结果映射成绿色。若某个检查按需跳过，也要解释其语义，不把跳过当作已经执行。

绑定检查来源 App，防同名 status 冒充。必需审批与 CI 是不同门禁：个人仓库无法批准自己的 PR，审批数要符合协作方式，但不能为了方便随意开放管理员 bypass。保护配置回读仅证明配置，真实负例还要验证检查不通过时合并被拒绝；正例再证明通过后可合并，避免设置成永久锁死。

## CI 的身份与不可信输入要分层

默认 `GITHUB_TOKEN` 只读，构建不需要部署权限。云授权优先使用有限期工作负载身份，限制仓库、分支或 environment 的信任条件，而不是长期共享密钥。

Action 固定完整提交 SHA，并确认属于预期上游；这降低标签漂移风险，不等于依赖已经过安全审计。Docker BuildKit 的 secret mount 只在构建步骤内提供凭据，不要用 `ARG`、普通 `ENV` 或复制凭据进入镜像；步骤自己把密钥写入输出仍可能泄漏。

尤其小心 `pull_request_target`、`workflow_run`、外部 artifact 与自托管 runner。不可信 PR 代码不能在有生产 secret 的上下文中检出并执行。日志脱敏也不是绝对保证；发现泄漏要清理日志、轮换凭据和检查影响范围。

## GitOps 回退首先问谁会重新写回期望状态

Argo CD 自动同步开启的应用不能直接执行历史 rollback。通常应在 Git 中提交回退版本，待控制器收敛；如果要临时调整运行态，必须先协调自动同步与 self-heal，避免控制器立刻把它改回去。手工回退不是永久修复，Git 期望状态仍须一致。

`prune` 与 `selfHeal` 是独立开关，不应假定默认开启。父 Application 的自动同步也不代表所有业务子 Application 都自动发布。看真实配置，不从 UI 上的绿色图标推断控制策略。

以下为**只读诊断示例，未在真实环境执行**：

```sh
kubectl get deployment "$DEPLOYMENT" -n "$NAMESPACE" -o wide
kubectl get pods -n "$NAMESPACE" -l "$SELECTOR" \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.containerStatuses[*].imageID}{"\n"}{end}'
kubectl rollout status deployment/"$DEPLOYMENT" -n "$NAMESPACE" --timeout=120s
```

变量必须从当前部署配置核对。rollout 成功只是控制器层结果，还要查业务版本接口、浏览器实际包和关键任务路径。Deployment 超过 progress deadline 会报告失败，不自动替你完成回滚。

## 回退代码不能自动回退数据

新代码可能已写入新格式、增加列或产生外部副作用。回退前先核对旧代码是否读得懂新数据、旧配置是否还能访问依赖、数据库迁移是否可逆。删除列、批量改数据或外部支付操作不适合用“退一个镜像”解决。

发布前定义触发停止的用户影响信号、观察窗和负责人；窗口与阈值来自业务目标，不写一个所有服务通用的“等三分钟”。分区域推进时每一区完成业务核验再扩散，单区内并发也设上限。

## 常见坑

- 用“最新一次成功”匹配发布，而不是完整 SHA、目标区域与实际镜像。
- 只修改 tag 字段的相似路径，工具成功但控制器根本不读取它。修改后回读 schema 与渲染结果。
- 关闭保护或跳过扫描来“紧急上线”。这不是验证，通过止损渠道也要保留审批、差异和恢复证据。

## 练习

1. 设计一个不会因文档 PR 而永久缺席的 CI gate。

<details><summary>提示</summary>

区分工作流是否触发与 job 是否跳过；汇总依赖要显式处理失败、取消和本来就不适用的检查。

</details>

2. 自动同步开启、数据库已新增非兼容字段时，给出安全回退路径。

<details><summary>提示</summary>

先止损与判断数据兼容；Git 中的期望版本、同步控制器和旧代码读取能力都要协调，不能只点击 rollback。

</details>

## 延伸阅读

- [Argo CD 自动同步](https://argo-cd.readthedocs.io/en/release-3.0/user-guide/auto_sync/)：回滚、prune 与 self-heal 的边界。
- [GitHub Actions 安全加固](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)。
- [BuildKit 构建密钥](https://docs.docker.com/build/building/secrets/)。
- [数据迁移](07-data-migrations.md)：部署前先保证新旧代码兼容。
