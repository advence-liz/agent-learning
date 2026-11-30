# LangChain 社招实战：讲清工具循环、恢复和验收边界

> 本章是知识库的独立原创补充。这里的优先级是社招训练取舍，不是出题频率统计。

**社招不必背完 LangChain 的 API。先用一分钟说清谁决定调用、谁执行、谁承担失败后果；再拿一条可运行的调用链证明。**

1. **工具循环**：从 `createAgent` 追到工具执行和 `ToolMessage`，说清权限为什么在宿主。
2. **失败恢复**：能区分本轮消息、线程检查点和业务事实，说清审批、重放和幂等。
3. **交付验收**：区分结构、事实和权限，拿实际的 Trace 与固定回归用例支撑结论。

## P0：模型提出调用，工具代码才有权执行

```d2
direction: down
user: 用户消息
agent: LangChain Agent（在 LangGraph 上运行）
model: 模型调用
tool: 宿主工具（校验与授权）
output: 最终回答／结构化结果
user -> agent: invoke(messages)
agent -> model: 提供消息与工具定义
model -> agent: 返回 tool call 或最终响应
agent -> tool: 有 tool call 时调度
tool -> agent: 回填对应调用 ID 的 ToolMessage
agent -> output: 无待执行工具时完成响应
```

**45 秒首答：「`createAgent` 和你手写的循环差在哪？」** 工具定义带名字、描述和参数 schema；模型输出工具名和参数，框架调度宿主代码，把结果按调用 ID 放回消息，再调用模型。LangChain 提供工具、Agent 和 middleware 抽象；LangGraph 承载状态流转。框架省掉调度样板，不替我决定哪些数据能读、一次任务最多花多少，也不保证副作用只发生一次。

**追问：「Zod 已经校验了，为什么还会越权？」** Schema 只能说明 `id` 是字段类型允许的值，不能说明这个租户有权读它。租户、用户和权限来自认证后的宿主上下文，不从模型参数或文档正文取。工具执行前按可信身份做访问检查；文档和工具输出当数据，不能提高权限。写操作另设审批或明确的业务授权。`wrapModelCall` 适合观测与模型预算；`wrapToolCall` 适合记结果、限制异常传播，但中间件不能替代数据层的授权和唯一约束。

### 动手：同一个 tool call，只在授权租户返回数据

```bash
cd code/interview-platform-node
npm ci
node scripts/langchain-interview.ts
```

[完整实验](../code/interview-platform-node/scripts/langchain-interview.ts)用真实的 `createAgent`、`tool` 与 `createMiddleware`，只有模型是脚本化替身，工具数据也在内存；无需 Docker、API key 或真实模型。宿主给两轮执行注入不同租户；模型两次提出相同的读取请求。实际输出：

```text
{"tenant":"demo-tenant","events":["model","tool:read_policy","model"],"toolResult":{"found":true,"days":7}}
{"tenant":"other-tenant","events":["model","tool:read_policy","model"],"toolResult":{"found":false}}
```

这验证的是循环经过哪些边界和示例工具的授权行为，不证明真实模型会稳定选对工具。想看真实数据库的权限实现，对照 [Research Platform 的 Agent](../code/interview-platform-node/src/agent.ts)。

## P0：检查点恢复控制流，不替业务提交提供恰好一次

| 面试追问 | 能接住的回答 |
|---|---|
| 服务重启后从哪里恢复？ | 图用持久 checkpointer 保存线程状态。宿主先验证任务归属，再使用同一 `thread_id` 找回检查点；`thread_id` 是定位状态的键，不是凭据。不要拿用户传的任意线程 ID 直接恢复。 |
| 人工批准后怎么继续？ | 动态 `interrupt()` 暂停后以同一线程提交 `Command({ resume: ... })`；图重新进入中断所在节点，中断前代码可能再跑。不要和静态断点混为一谈：本库工程项目的 `interruptAfter` 演示是用 `null` 续跑，不是传新的用户消息。 |
| 外部系统已经写成功，Worker 却在检查点记录前挂了？ | 先认结果未知、再次执行可能重复。把确认放在副作用之前；用稳定业务幂等键、下游去重或结果查询来裁决已执行的请求。仅把状态放进 PostgreSQL，不会让外部 API 和检查点自动成为一个原子事务。 |

**选型题：** 简单单步转换可以写固定链或普通函数；任务需要模型动态选工具，先用 `createAgent`；审批、分支与状态迁移是业务的一等约束，再考虑显式 LangGraph 状态图。轮数上限、整体 deadline 和可取消是宿主的资源约束，不能只靠提示词「不要循环」。工程版对照：[跨进程恢复与断点实验](../code/interview-platform-node/README.md)。

## P0：结构化结果通过，不等于答案正确

`responseFormat` 用于定义结构化响应，调用结果可从 `structuredResponse` 读。`providerStrategy` 依赖所用模型支持原生结构化输出，`toolStrategy` 用工具调用表达结构契约。**Schema 管形状，不管事实。** 举例：模型返回 `{ kind: 'grounded', citations: [...] }`，后端还要验证文档归当前租户、确实在本次运行中读过、引文是原文；这些检查也不自动证明引文逻辑上支持结论，仍需单独评测。

**RAG 追问：「检索写成固定链，还是交给 Agent 当工具？」** 若每次都必须查依据，固定链更容易断言检索发生、控制时延，也可以用 Runnable/LCEL 串固定步骤；只有查询路径需要按上下文选择时，再把检索暴露成工具。返回来源标识与片段，把检索召回和生成忠实度分开评；一个端到端分数分不出漏检还是乱答。详见 [RAG 评测](../p3-agent-internals/16-rag-eval.md)。

| 需要证明什么 | 用什么验 |
|---|---|
| 循环有没有走错 | 固定模型响应，断言调用顺序、错误分支与次数，不只比最终文案。 |
| 答案能不能引用可信证据 | 用固定题集分别测有证据、无证据、越权或错误引用；报告失败分类，不只报一个正确率。 |
| 线上为什么慢或贵 | 按模型轮次、检索、工具、重试拆 span；同时看调用数、错误率、耗时与用量。先脱敏再导出，不把完整业务输入默认送到追踪平台。 |

**回到主线：** 框架替你搬运模型上下文与图状态，但可信身份、业务事实和评测证据仍在应用边界。LangSmith、Langfuse 等可承载观测与评测，和工具循环不是一层；这里不要求注册追踪平台。

## 用自己做过的项目接两轮追问

1. 同一请求重启后带新的 `thread_id`，你怎么证明没有意外从头执行？

    <details><summary>自检</summary>

    新线程不能指望加载旧线程的检查点。先查服务端任务与线程的稳定映射；测「外部写已成功、确认未落库」窗口，验证恢复不会再次产生副作用，而不是只看最终聊天文本是否相同。

    </details>

2. 用 90 秒讲一个你参与的 Agent 功能：手写和框架二选一时，为什么这么选？如果上线后成本翻倍且正确率没变，先查什么？

    <details><summary>自检</summary>

    先说个人职责、实际约束和对照方案。再对比同流量或同题集下的模型轮次、重复工具调用、输入长度、重试与终止原因。讲清你如何验证，以及哪些只是学习实验而非生产证据。

    </details>

参考：[Agents](https://docs.langchain.com/oss/javascript/langchain/agents) · [Middleware](https://docs.langchain.com/oss/javascript/langchain/middleware/custom) · [Structured output](https://docs.langchain.com/oss/javascript/langchain/structured-output) · [LangGraph Interrupts](https://docs.langchain.com/oss/javascript/langgraph/interrupts)。

上一章：[其他主流 Agent SDK 对比](07-agent-sdk-comparison.md) · 下一章：[给 Agent 加上可观测性](08-agent-observability.md) · [Agent 研发面试：核心机制](../p7-interview/03-agent-mechanisms.md)
