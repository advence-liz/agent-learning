# Research Agent 实战

**先用手写版看清一次研究任务如何暂停、恢复和审批，再用工程化版理解这些边界在多进程系统里怎么落地。** 两版都从虚构资料生成带引用的报告，必须审批才发布；它们不共享运行时代码。

## 第一次运行只需要 Node.js

进入 `code/interview-node/`（如果只拿到独立项目包，进入包根目录），用 Node.js 24+ 运行：

```bash
npm ci
npm run demo
npm test
```

默认用离线模型、真实工具与 SQLite；不需要模型密钥或 Docker。观察草稿进入 `waiting_approval`、演示脚本明确批准后变成 `completed`，最终只有一份报告。这个脚本模拟一次明确批准，并不意味着普通任务会自动批准。

## 按你想解释的问题选择版本

| 版本 | 适合练什么 | 入口 |
| --- | --- | --- |
| **Research Desk：手写版** | 工具循环、引用校验、SQLite 检查点、SSE 与取消 | [六阶实验和运行说明](../README.md) |
| **Research Platform：工程化版** | LangGraph 恢复、PostgreSQL、独立 worker、outbox 与对象存储 | [工程版代码和 Docker 启动说明](../../interview-platform-node/README.md) |

跑过一个版本后，读[恢复与审批的源码对照](01-compare.md)。主站只托管讲义；两个运行版本都在本地启动。工程化版虽有真实存储和集成测试，仍是教学项目，不是生产服务。
