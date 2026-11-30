# 两套实现怎样守住审批与恢复边界

**框架可以保存 Agent 的执行进度，但业务是否批准、产物能否重复发布，仍由应用决定。** 按「草稿就绪 → 等待审批 → 发布报告」读两版代码，不必先把依赖逐一学完。

| 追问 | 手写版可以看什么 | 工程化版可以看什么 |
| --- | --- | --- |
| 进程退出后，从哪里继续？ | [SQLite 检查点与租约](../src/store.ts)；[跨进程恢复实验](../examples/04-recovery.ts) | [LangGraph Agent](../../interview-platform-node/src/agent.ts)；[检查点测试](../../interview-platform-node/integration/checkpoint.test.ts) |
| 用户取消和批准为什么不是一句 Prompt？ | [审批与取消实验](../examples/05-approval-cancel.ts)；[任务运行时](../src/runtime.ts) | [接口与校验](../../interview-platform-node/src/server.ts)；[业务状态存储](../../interview-platform-node/src/repository.ts) |
| 已上传但没来得及确认，重试会怎样？ | [完整手写项目说明](../README.md)，先确认 SQLite 的本地事务边界 | [outbox worker](../../interview-platform-node/src/worker.ts) 与[产物适配器](../../interview-platform-node/src/artifacts.ts)，分别看重试与对象写入 |

## 先复现恢复，再解释为什么不会重复发布

在手写版目录运行 `npm run example:4` 和 `npm run example:5`。前者看检查点如何让新进程继续，后者看草稿、审批和副作用怎么分开。再打开工程版的[集成测试说明](../../interview-platform-node/README.md)，看它用哪些真实依赖、哪些模型替身覆盖相同边界。

面试时可以先画两条线：一条是模型和工具的**执行进度**，另一条是审批与产物的**业务状态**。追问「用户点批准后进程马上崩溃」时，分别解释两条线各自从哪里恢复，不要用「有检查点」代替幂等的推导。

[返回项目首页](index.md)
