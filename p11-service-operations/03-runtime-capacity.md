# 服务能承载流量，要同时证明就绪、容量与退出安全

> 本章不对应原站文章，是知识库的补充章节（独立原创）

> **一句话结论**：Pod 正在运行不等于能接请求；可靠承载要把启动、就绪、存活、资源预算和退出交接分开验证，扩容不能替代幂等与背压。

你发布了虚构的 `task-api`，控制台显示所有 Pod 都是 Running，客户端却间歇收到 503。再把副本数翻倍，数据库连接反而耗尽了。这两个现象可能有关：新实例太早接流量，扩容又把每实例的连接池同步放大。

把 Pod 想成餐馆：进门开灯是“运行”，厨师和食材准备好是“就绪”，厨房彻底卡住才考虑“重启”。类比的边界是，探针只是程序给出的信号，不能代替真实用户路径验收。

## 三种探针分别回答三个问题

```d2
direction: down
start: 启动探针
ready: 就绪探针
traffic: 正常 Service 流量
live: 存活探针
restart: 容器终止与重启策略
start -> ready: 启动成功后开始
ready -> traffic: 就绪时纳入端点
start -> live: 启动成功后开始
live -> restart: 达到失败阈值
```

图里是两条独立判断路径，不是“就绪失败后必然重启”。

| 探针 | 回答的问题 | 失败的主要后果 |
|---|---|---|
| startup | 初始化是否还在合理时间内完成？ | 达阈值终止容器；有 startup 时，成功前暂停另外两种探针 |
| readiness | 现在能否接新的正常服务流量？ | 标为未就绪，从正常 Service 流量端点撤出，不因此重启 |
| liveness | 进程是否陷入只能靠重启解决的失效？ | 达阈值终止容器，后续是否重启取决于重启策略 |

数据库临时不可用不是进程死锁。把它直接绑定到 liveness，所有实例可能一起重启，造成连接风暴。readiness 是否检查数据库也要结合降级能力：能服务缓存读取的 API，不一定要因为所有写依赖失效而全面撤流量。

以下是**配置示例，未对真实集群执行**；路径必须由应用实现，时间参数只是实验起点，不是生产推荐值：

```yaml
startupProbe:
  httpGet: {path: /health/startup, port: 8080}
  periodSeconds: 2
  failureThreshold: 30
readinessProbe:
  httpGet: {path: /health/ready, port: 8080}
  periodSeconds: 5
livenessProbe:
  httpGet: {path: /health/live, port: 8080}
  periodSeconds: 10
```

检查应快速、低成本、有超时。探针成功但业务请求仍失败时，继续查协议、权限、数据和依赖，不要靠加大探针频率修业务。

## 滚动更新和退出交接共同决定是否丢请求

Deployment 的 `maxUnavailable` 限制发布过程中允许不可用的数量，`maxSurge` 限制额外副本；readiness 和 `minReadySeconds` 决定新实例何时算可用。设了 surge 却没有空闲资源，发布仍可能停滞。`progressDeadlineSeconds` 超时会报告进度失败，不能假定控制器自动回滚。

Pod 收到终止通知后，应用要停止接新工作，给已有 HTTP 请求收尾；SSE 长连接不能无限占住退出时间，应允许客户端按事件游标恢复。摘除流量与进程退出不是跨所有代理的原子操作，要为传播延迟保留预算。

worker 则先停止领取任务，再完成当前任务或把可重试状态写回持久存储。任务必须有幂等键、租约与过期恢复；发生重复领取时，靠数据库约束或带 fencing 的更新保护结果，而不是相信“这个 Pod 还活着”。停止钩子也消耗终止宽限时间，不能把无限等待塞进 `preStop`。

## 资源上限限制单实例，背压限制系统总量

CPU request 参与调度；HPA 的 CPU 利用率以对应 request 为基准，不是 limit。缺失 request 或指标时，扩缩容判断可能无法完成。CPU limit 可能造成节流：延迟变长不一定是 CPU 指标满格。内存超限、节点压力和应用自身错误要通过退出原因与事件区分，不能把所有重启都叫内存泄漏。

每实例连接池为 20、最大副本为 10，潜在数据库连接需求就到 200，还没算 worker 和迁移进程。副本上限、连接池、队列并发、重试次数要一起预算；资源 request 也是成本和调度承诺，不能只按瞬时平均值压低。

PodDisruptionBudget（PDB）保护的是通过 Eviction API 等发起的自愿驱逐。它**不直接约束 Deployment 滚动更新、直接删除 Pod 或控制器缩容**；故障带来的不可用会影响剩余预算。发布可用性仍需 Deployment 参数和应用交接保证。

## 先只读找证据，再决定是否扩容

以下为**只读诊断示例，未对真实集群执行**。`lab-context`、`ops-lab` 和标签都是虚构占位值；执行前核对目标、权限及当前真实名称：

```sh
CTX='lab-context'
NS='ops-lab'
kubectl --context "$CTX" -n "$NS" get pods -l app=task-api -o wide
kubectl --context "$CTX" -n "$NS" describe deployment task-api
kubectl --context "$CTX" -n "$NS" get hpa,pdb
kubectl --context "$CTX" -n "$NS" top pods -l app=task-api
```

最后一条依赖可用的指标服务。没有数据是“证据缺失”，不是利用率为零。把就绪数量、重启原因、Pending 事件、节流与连接池等待关联到同一版本和时间窗；读取日志前还要控制敏感信息暴露。

回到开头：503 要先查新实例接流量的时机，连接耗尽要查总量放大。回到 Agent 主线，长任务和流式响应的可靠交接，保护的是上下文和执行结果不会因实例更替丢失。

## 常见坑

1. 依赖一抖就触发 liveness，重启放大故障；应区分进程失效与依赖降级。
2. 给 HPA 加副本上限，却不给连接池和任务并发设总预算；扩容后端把数据库压垮。
3. 以为有 PDB 就能任意删除或发布；它没有覆盖这些路径。

## 练习

1. PostgreSQL 暂时不可用，但缓存查询还能服务，三个探针分别应如何变化？

<details><summary>提示</summary>

不要让 liveness 因依赖故障失败。按 API 的实际降级契约决定 readiness，写出仍可接收和必须拒绝的请求类型。

</details>

2. 两个副本发布，允许额外一个副本，旧实例有 60 秒 SSE 连接；如何验证退出不丢事件？

<details><summary>提示</summary>

在隔离环境观察新实例就绪与旧实例撤流量，检查连接结束和游标恢复；终止宽限与客户端重连要有明确上限，不把强制终止当正常验收。

</details>

3. 扩容后延迟上升，设计一个区分 CPU 节流、数据库等待和队列积压的证据表。

<details><summary>提示</summary>

记录同一时间窗的版本、副本数、request/limit、节流、连接池等待与队列年龄。每种假设都要有能够推翻它的信号。

</details>

## 延伸阅读

- [Kubernetes 探针](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Deployment 发布参数与失败状态](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Pod 终止与退出顺序](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [配置 PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
