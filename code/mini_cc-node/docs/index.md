# Mini Coding Agent 实战

**从一个能聊天、能调工具的 CLI 开始，沿 21 章看清权限、上下文与协作是怎样加进 Agent 运行时的。** 首次用 Node 版跑离线剧本；想对照实现时再看 Python 版，课程正文同时提供两种代码。

## 第一遍只运行预设剧本

在 `code/mini_cc-node/`（或单独拿到的 Node 项目根目录）使用 Node.js 24+：

```bash
npm ci
printf '/help\n列一下 examples 目录\n/status\n/exit\n' | node mini_cc/cli.ts --fake examples/ch01.json
npm test
```

离线剧本不调用外部模型，但工具由本机执行。例子只请求列出教学目录；遇到权限提示可拒绝。用临时教学目录，不要在含真实凭据的工作区执行自制剧本。直接读 [CLI 入口](../mini_cc/cli.ts)、[离线剧本](../examples/ch01.json) 和[工具循环](../mini_cc/loop.ts)，就能把命令、模型响应和工具调用对起来。

## 不是所有章节都要按顺序复习

| 想解释什么 | 从哪一章进入 |
| --- | --- |
| 一次交互如何变成消息与工具调用 | [命令入口](../../../p4-mini-cc/01-cli.md)、[流式输出](../../../p4-mini-cc/02-realtime-output.md) |
| 谁能执行操作、失败如何恢复 | [会话恢复](../../../p4-mini-cc/04-resume.md)、[权限审批](../../../p4-mini-cc/05-permission.md)、[回退](../../../p4-mini-cc/13-rewind.md) |
| 如何把有限上下文用在任务上 | [上下文注入](../../../p4-mini-cc/09-context-injection.md)、[记忆](../../../p4-mini-cc/12-memory.md)、[压缩](../../../p4-mini-cc/14-compact.md) |
| 工具、子 Agent 和计划怎样组合 | [MCP](../../../p4-mini-cc/15-mcp.md)、[子 Agent](../../../p4-mini-cc/17-subagent.md)、[Plan 模式](../../../p4-mini-cc/21-plan.md) |

完整课程从[第一章](../../../p4-mini-cc/01-cli.md)开始，原来的课程 URL 不变；[Python 版增量记录](../../mini_cc/CHANGELOG.md)可和讲义对照。Pages 托管讲解，不在浏览器里执行 CLI。
