---
paths: "code/agent-node/**/*.ts,code/agent/**/*.py,code/mini_cc-node/**/*.ts,code/mini_cc/**/*.py"
when: "修改 Node 与 Python 配对教学实现及其测试时"
---
# 配对教学对齐语义，不逐行统一实现

- 配对范围、文件和测试命名遵循 [Node 版配对约定](../../code/agent-node/README.md#约定)；核对同一任务及断言的含义，而非机械复制另一语言的实现。
- 保留 SDK 协议差异：例如 [Vercel AI SDK](../../code/agent-node/sdk_compare/ai_sdk_agent.ts) 直接输出结构化 JSON，[Pydantic AI](../../code/agent/sdk_compare/pydantic_ai_agent.py) 用输出工具交卷；不能为追求相同消息序列而改错模型剧本。
