# 基础设施即代码：计划、状态和运行态必须共同接受审查

> 本章不对应原站文章，是知识库的补充章节（独立原创）。

> **一句话结论**：IaC 把基础设施变更变成可版本化的决策，但配置合法、计划合理和现场生效是三层证据；状态、锁、权限与漂移管理决定它能否安全重复执行。

有人在控制台修好一个资源，下一次发布又把它改回去了。另一位同事运行同样的脚本，却计划删除一批旧资源。为什么“写在代码里”仍会发生这种事？因为代码、工具记录的状态和真实资源可能各不相同，而且执行时的身份与输入也会改变结果。

IaC（Infrastructure as Code）像一本可审查的施工图。它减少口头操作，但施工图不会自己证明现场安全；同一张图配上错的地块、旧的清单和不同权限，仍会改错对象。

## 期望状态、记录状态与现场资源是三个对象

```d2
direction: down
config: 配置与版本\n期望资源
state: 状态记录\n对象映射与属性
remote: 真实资源\n当前运行状态
plan: 计划与风险审查
apply: 经授权的单执行者
verify: 业务回读与漂移检查
config -> plan: 期望变化
state -> plan: 对象映射
remote -> plan: 刷新现场信息
plan -> apply: 审批与执行边界
apply -> verify: 状态保存与实际效果
```

箭头没有从“计划生成”直接跳到“安全完成”。计划可能包含替换、删除和权限变化，执行以后还要保存状态、核对现场与业务效果。

Terraform 配置定义资源，state 保存工具与实际对象的映射，provider 负责与外部 API 交互。手工创建、修改或删除可能产生漂移（drift）；不能仅凭 Git 没变化判断现场也没变化。计划中的新增不总是业务新增，也可能来自错误 workspace、丢失映射或错误变量。

## 三层验证各回答一个问题

| 验证 | 能证明 | 不能证明 |
|---|---|---|
| 格式与 `validate` | 语法、内部类型和配置引用等一致性 | 真实 API 权限、现场容量、业务可用 |
| `plan` | 在指定输入、状态和现场信息下的预期变化 | 执行时仍无漂移或变更绝对安全 |
| 执行后回读 | 资源属性、控制器结果与业务路径 | 长期无故障或所有区域均通过 |

`terraform validate` 需要已安装模块与 provider；`terraform init -backend=false` 可以不接触配置的 backend，但仍可能下载依赖并写本地初始化文件，因此不是纯只读离线检查。provider 锁文件帮助固定依赖版本与校验信息，不能替代权限或供应链审查。

普通 `plan` 通常会读取真实 API、刷新现场信息并获取相关状态或锁；它不执行计划中的资源修改，但不能笼统称为“无任何副作用的离线命令”。refresh-only 等模式还涉及状态更新，使用前须核对具体命令和版本。已有计划也可能过时，合并后不应不看输入与现场就直接执行旧文件。

## 状态是敏感资产，锁不是万能保险

state 和保存的 plan 可能包含密码、令牌或其他敏感值。`sensitive = true` 主要隐藏终端或界面显示，不把值从 state 删除，也不加密文件；某些输出方式仍会返回原值。不要把 state、plan、backend 凭据、变量文件或它们的 JSON 导出上传公开仓库。

远端 backend 应有明确权限、加密、版本保留、审计和恢复渠道。不是所有 backend 都支持锁；支持时，对可能写状态的操作通常自动加锁。获取失败应停止调查，不用 `-lock=false` 或 `force-unlock` 把未知锁移除。释放别人的锁可能让并发写入破坏状态。

锁保护的是工具状态的协调，不替代所有资源 API 的事务，也不保证手工操作或另一套工具不会并发修改。执行流水线仍应限定目标 workspace、并发与 wall-clock 超时，记录计划版本和执行身份；状态保存失败后要保留证据，不重新创建“看起来丢了”的真实资源。

新建、导入和销毁都需要目标授权。import 建立映射，不是把现场所有设置自动变成正确代码；destroy 是真实删除，不是撤销一个本地计划。恢复状态也必须与真实资源核对，不能用旧文件覆盖未知新变更。

## 把策略、身份与网络控制放到执行边界

计划审查不仅看资源数量，还看替换原因、数据保留、公开入口、权限扩大和费用。策略检查可拦截不允许的属性，但它的覆盖范围与例外必须公开给审查者，不能拿“policy passed”代替人工理解关键风险。

CI 的验证身份与生产执行身份分开。适用时使用短期 OIDC 身份，约束发行者、仓库、分支或 environment 与目标角色；信任条件写错会把一个可信令牌变成过大的权限。网络连通也要最小化，不为 provider 访问失败直接开放所有端口。

一个完整变更过程是：审查配置与锁文件→生成计划→确认目标和风险→审批→单执行者应用→保存状态→回读资源与业务→监测漂移。紧急手工修复之后应修正权威配置和映射，或明确由哪一条控制器接管；否则自动化可能再次恢复错误状态。

## 先用无云实验理解计划的最低安全约束

以下 Python 是本地构造计划的只读检查，输入只含虚构资源，不调用 Terraform、provider 或云 API。它仅验证“删除受保护对象必须被拒绝”的规则，不证明真实 IaC 策略完整：

```python
protected = {"database", "report-store"}
plan = [
    {"name": "api", "actions": ["update"]},
    {"name": "database", "actions": ["delete", "create"]},
]
blocked = [item["name"] for item in plan
           if item["name"] in protected and "delete" in item["actions"]]
assert blocked == ["database"]
print("PASS policy: protected replacement is blocked")
plan = [{"name": "api", "actions": ["update"]}]
assert not [item for item in plan
            if item["name"] in protected and "delete" in item["actions"]]
print("PASS policy: unrelated update is allowed")
```

本地实际输出：

```text
PASS policy: protected replacement is blocked
PASS policy: unrelated update is allowed
```

真实计划可能有未知值、多个模块、替换与删除语义以及业务例外，必须使用具体工具的 schema 和策略引擎。不要拿这个列表检查器过滤真实计划后自动 apply；生产变更仍须按前述身份、审批与状态流程执行。

## 常见坑

- state 放在私有仓库就认为安全，忽略下载、日志、计划产物和跨身份权限。
- 将 `validate` 或格式检查当成真实基础设施测试，或把 `plan` 一律当纯离线查询。
- 遇锁冲突立即强制解锁，遇漂移直接 apply，未确认谁仍在执行和哪个来源是权威。

## 练习

1. 控制台改了资源，代码没变，应该直接执行计划恢复它吗？

<details><summary>提示</summary>

先判断手工变更是不是事故止损、是否仍需保留，以及控制器和 state 是否一致；记录决策后选择修代码、导入、恢复或其他经授权动作。

</details>

2. 计划只显示“替换数据库”，怎样建立可放行的审查证据？

<details><summary>提示</summary>

核对替换原因、数据和备份、停机影响、连接配置、费用与恢复路径。删除再创建不自动恢复业务数据。

</details>

3. 两个流水线同时执行同一 workspace，其中一个报告远端状态保存失败，怎样避免二次破坏？

<details><summary>提示</summary>

停止并发写入、保留失败产物和执行日志，确认锁与资源现场；不要删除未知锁、覆盖 state 或再次创建同名资源。回到运维主线，自动化的价值是可审查与可恢复，不是更快执行未知变更。

</details>

## 延伸阅读

- [Terraform validate](https://developer.hashicorp.com/terraform/cli/commands/validate)、[plan](https://developer.hashicorp.com/terraform/cli/commands/plan)。
- [Terraform 状态锁](https://developer.hashicorp.com/terraform/language/state/locking)、[敏感数据处理](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)。
- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html)：以可验证机制约束架构变更。
- [构建与发布](02-delivery-release.md)、[配置与密钥](04-config-secrets.md)：把 IaC 与服务交付连接起来。
