# 持久存储与后台任务要承受重复执行和节点漂移

> 本章不对应原站文章，是知识库的补充章节（独立原创）

> **一句话结论**：卷解决数据放在哪里，任务协议解决谁可以处理、失败后如何重入；它们都不天然提供共享状态、备份或恰好一次的业务效果。

`task-api` 的 worker 把临时报告写到 PVC，两个副本都正常运行，为什么 API 有时读不到文件？因为卷可能是每个 worker 独立的一份，也可能只能在特定节点挂载。多副本不会自动把本地目录变成共享数据库。

再看另一个故障：任务执行超时，队列重试后创建了两份报告。容器有持久卷，为什么还重复？因为“文件没丢”和“这项业务只完成一次”是两个不同问题。

## 数据位置和任务所有权必须分别设计

```d2
direction: down
queue: 持久任务\n稳定业务键
claim: 有期限的处理租约\n限制并发
work: 读写数据库与对象\n步骤可重入
commit: 保存结果与检查点\n确认任务
cleanup: 保留期与引用校验\n受控清理
queue -> claim: 认领
claim -> work: 所有权有效
work -> commit: 核对副作用
commit -> cleanup: 不再被引用
```

每一阶段都可能失败；任务确认之前的成功步骤，重试时仍可能再次遇到。

任务元数据、租约和检查点应放在可靠外部存储。worker 本地盘适合缓存与临时产物，最终报告可写不可变对象键，再由数据库记录对象版本和完成状态。数据库事务不能直接包住对象上传，应设计暂存、提交、孤儿对象回收和重试协议。

## PVC 的访问模式不是分布式一致性协议

PersistentVolume（PV）有独立于 Pod 的生命周期，PersistentVolumeClaim（PVC）声明所需存储。StatefulSet 的 `volumeClaimTemplates` 会为各 Pod 创建各自的 claim，稳定序号帮助替换 Pod 找回它的卷，不意味着不同序号共享同一目录。

`ReadWriteOnce`（RWO）限制读写挂载到单个节点，不是单个 Pod：同节点多个 Pod 仍可能访问它。`ReadWriteOncePod` 是更严格的单 Pod 模式，但受 CSI 驱动等条件限制。即使选择允许多节点访问的模式，也只是存储挂载能力，不保证应用的文件写入互斥或事务一致性。

`emptyDir` 在同一 Pod 内容器重启后保留，Pod 离开节点或被移除后数据消失；内存型 `emptyDir` 还会消耗内存资源。把它当跨 Pod 检查点，会在扩缩容或调度时丢状态。

删除 PVC 的后果要同时看 StatefulSet 的 claim 保留策略和 PV 的回收策略。动态供给的存储可能使用 `Delete`，删除 claim 会进一步删除底层数据。缩容不应成为业务数据清理机制，删除前必须核对引用、保留要求与备份。

下面是**只读配置核对示例，未对真实集群执行**。变量必须是授权集群中的实际 context、namespace 和 workload 名；不读取 Secret 内容：

```sh
kubectl --context "$KUBE_CONTEXT" -n "$NAMESPACE" get statefulset "$WORKLOAD" -o yaml
kubectl --context "$KUBE_CONTEXT" -n "$NAMESPACE" get pvc
kubectl --context "$KUBE_CONTEXT" get storageclass
```

查看 claim 模板、容量和保留策略，再核对相关 PV 回收策略。输出可能包含内部资源信息，应在受控环境保存和脱敏，不直接贴公开文档。

## 定时器可以防一类重叠，不能防全部重复

Kubernetes CronJob 的 `concurrencyPolicy: Forbid` 限制同一个 CronJob 创建的 Job 重叠，不约束另一个 CronJob、手工 Job 或应用内定时器。`Replace` 会替换当前 Job，不保证已产生的外部副作用被撤销。`suspend: true` 不会停止已经启动的 Job。

调度不是精确时钟，可能重复或错过执行，因此任务要幂等。`startingDeadlineSeconds` 是允许延迟启动的窗口，不是运行时上限；Job 运行上限另由 `activeDeadlineSeconds` 等配置控制，重试次数也要有界。

为清理任务设置执行上限、批量大小、最大并发与退避，避免恢复后瞬间补跑压垮数据库。跨进程共享清理目标时仍需锁或租约；任务超过租约时必须停止写入，或通过 fencing token 让存储拒绝旧持有者。

## 至少一次投递要用业务幂等收口

消息确认丢失时，同一任务可能重新投递。应用可以用稳定业务键、唯一约束和状态转换识别已完成结果，再返回已有结果，而不是重复创建。仅在内存中记一个“正在执行”标志，无法跨重启或跨副本防重复。

事务发件箱（outbox）把数据库变更与待投递事件放在同一事务，再由投递器发送。它能解决数据库提交与消息发送的部分失败，但投递器仍可能重复发送，消费者仍需要去重。不要因此宣称端到端 exactly-once。

外部 API 的幂等键必须复用同一个业务操作标识，不能每次重试随机生成。超时只表示本方没看到响应，不证明对方未执行；应先查询回执或按对方幂等协议重试。取消也不是时间倒流，已创建对象、已发送通知需要记录结果并决定补偿。

## 清理先做候选清单，再处理已无引用的数据

保留期不是“文件够老就删除”。需要同时核对业务引用、活跃租约、合法保留期、恢复窗口和备份状态。先生成 dry-run 清单，记录对象版本与候选数量，再按小批次删除；失败保存检查点，下一轮重新核对引用，不能把旧清单永远当真。

清理数据库状态与对象文件也存在并发窗口。可先标记待清理、阻止新增引用或使用受控删除协议，经过观察期再删对象；有恢复需求时保留可撤销阶段。生产环境不提供通用 `rm -rf` 或删 PVC 的快捷键。

## 常见坑

- 认为 RWO 等于单 Pod，或每副本 PVC 等于共享文件系统。
- 只设 CronJob `Forbid`，忽略手工重跑、多个调度器和租约失效。
- 将任务超时直接解释成“没有副作用”，或用新幂等键重试付款、通知等操作。

## 练习

1. 两个 worker 要读取同一份报告，应该依赖每副本 PVC 吗？

<details><summary>提示</summary>

区分临时工作目录、最终对象与元数据；说明节点漂移、访问模式及并发写入时的行为，不只比较挂载成功与否。

</details>

2. 同一个清理任务从 CronJob 和手工命令同时启动，如何防冲突？

<details><summary>提示</summary>

使用共同的外部租约和稳定任务键，限定批量与时间；设计旧租约持有者失去权限后的停止或 fencing 机制。

</details>

3. 对象上传成功但数据库提交失败，如何避免泄漏和误删除？

<details><summary>提示</summary>

用暂存键或不可变版本、提交清单、幂等重试和有观察窗口的孤儿回收；验证回收不会删掉正在提交的对象。

</details>

回到开头的问题：数据能保留，不代表别人能正确读取；任务能重试，不代表结果不会重复。维护稳定状态、所有权和业务键，才能让服务经得起失败。

## 延伸阅读

- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Kubernetes Volumes](https://kubernetes.io/docs/concepts/storage/volumes/)
- [Kubernetes CronJob](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [备份恢复不能由持久卷替代](08-backup-recovery.md)
