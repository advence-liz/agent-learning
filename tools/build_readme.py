"""从 curriculum.json 生成知识库首页 README.md。新增/改章节后重跑：python3 tools/build_readme.py"""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cur = json.load(open(os.path.join(ROOT, 'curriculum.json')))

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parts import AGENT_PARTS, INDEPENDENT_PARTS, PARTS as _PARTS, ORDER, chapter_groups, label
from project_docs import PROJECTS
PARTS = {pid: (label(pid), desc, advice) for pid, _, _, desc, advice, _ in _PARTS}

def status(c):
    exists = os.path.exists(os.path.join(ROOT, c['out']))
    kind = '📖 笔记' if c['kind'] == 'note' else '✍️ 原创'
    return kind if exists else kind + '（写作中）'

lines = []
w = lines.append
w('# 开发学习知识库')
w('')
w('> **四条独立学习路线**：Agent 研发练应用交付，数据结构与算法练解题，后端系统练故障追问与系统设计，服务运维体系练安全发布、观测和恢复。按目标选自己的导读。')
w('')
w('- **[Agent 研发 →](p0-core/00-guide.md)**：从上下文与工具调用入门，拆解工业级实现，手写自己的 Agent，再准备研发面试。')
w('- **[数据结构与算法 →](p9-algorithms/00-guide.md)**：用 TypeScript 练搜索、遍历和动态规划，最后实现任务依赖规划器。不需要模型或 API key。')
w('- **[后端系统 →](p10-backend-systems/00-guide.md)**：围绕 SQL、缓存、MQ 和稳定性，拿同一条订单链路练首问、故障追问和限时设计。')
w('- **[服务运维体系 →](p11-service-operations/00-guide.md)**：从系统与网络、IaC、安全和 SLO 到性能、恢复与治理，按七阶段学习并完成必修运维项目。')
for project in PROJECTS:
    w(f'- **[{project.title} →]({project.start})**：{project.summary}')
w('')
w('## Agent 研发：先跑通，再拆解，最后自己做')
w('')
w('第 0–1 部分打地基，第 2 部分亲手写聊天机器人、Coding Agent、RAG、MCP，第 3 部分拆工业级实现及生产工程，第 4 部分逐步实现 mini Claude Code，最后到第 7 部分准备面试。第 5–6 部分的机器学习和训练按需选修，第 8 部分的技术讲义可独立阅读。')
w('')
w('骨架借鉴 [labuladong 的 AI 开发教程](https://labuladong.online/zh/ai-coding/ai-guide/)。下方 📖 是读书笔记，✍️ 是独立原创课文。勾选框可跟踪进度（编辑 `[ ]` → `[x]`）。')
w('')
w('| 部分 | 讲什么 | 建议 |')
w('|---|---|---|')
for p in AGENT_PARTS:
    t, d, s = PARTS[p]
    w(f'| [{t}](#{p}) | {d} | {s} |')
for p in ORDER:
    t, d, s = PARTS[p]
    w('')
    w(f'<a id="{p}"></a>')
    w(f'## {t}' if p in INDEPENDENT_PARTS else f'### {t}')
    w('')
    w(f'{d}。')
    w('')
    if p == 'p0-core':
        w(f'- [ ] [本章导读](p0-core/00-guide.md) · 📖 笔记 · [原文](https://labuladong.online/zh/ai-coding/ai-guide/)')
    for section, chapters in chapter_groups(cur, p):
        if section:
            w('')
            heading = '###' if p in INDEPENDENT_PARTS else '####'
            w(f'{heading} {section}')
            w('')
        for c in chapters:
            src = f" · [原文]({c['src']})" if c['src'] else ''  # 补充章节没有对应原站文章
            w(f"- [ ] [{c['title']}]({c['out']}) · {status(c)}{src}")
w('')
w('## 配套代码')
w('')
w('第 0–4 部分的代码有 Node（TypeScript）和 Python 两版，逻辑一一对应，正文默认展示 Node 版，代码块上方的标签页可以切到 Python。')
w('第 5–6 部分是 PyTorch 训练，只有 Python 版。')
w('')
w('| 目录 | 内容 | 运行 |')
w('|---|---|---|')
w('| `code/agent-node/` | 第 0–3 部分的示例（Node 版）：hook 演示、chatbot、RAG、MCP server、抓包代理 | `cd code/agent-node && npm ci && npm test` |')
w('| `code/mini_cc-node/` | 第 4 部分的 mini Claude Code（Node 版） | `cd code/mini_cc-node && npm ci && node mini_cc/cli.ts` |')
w('| `code/agent/` | 同上，Python 版 | `cd code/agent && uv run pytest -q` |')
w('| `code/mini_cc/` | 同上，Python 版；`CHANGELOG.md` 记录每章增量 | `cd code/mini_cc && uv run python -m mini_cc` |')
w('| `code/ml/` | 第 5–6 部分的手写算法，均与 sklearn / torch 对拍 | `cd code/ml && uv run pytest -q` |')
w('| `code/algorithm-node/` | 算法栏目的 TypeScript 示例、边界测试与任务依赖规划器 | `cd code/algorithm-node && npm test` |')
w('| `code/service-ops-lab/` | 服务运维的必修项目：API、worker、指标、幂等、背压、备份与重启恢复 | `uv sync --project code/service-ops-lab --frozen && uv run --project code/service-ops-lab --frozen pytest -q -c code/service-ops-lab/pyproject.toml code/service-ops-lab/test_service.py` |')
w('')
w('Node 版需要 Node 24 以上，直接运行 `.ts` 文件，没有构建步骤。')
w('')
w('Agent 相关测试使用离线 fake 模型；算法示例和测试不使用模型。要连真实模型，设置 `ANTHROPIC_API_KEY`（可选 `ANTHROPIC_BASE_URL`）。')
w('')
w('<!-- project-maintenance:start -->')
w('## 项目维护')
w('')
w('维护能力属于项目工程层，不作为课程发布：本地命令 `python3 tools/maintain.py --help`；多步流程见随仓库迁移的 [project-maintenance skill](.claude/skills/project-maintenance/SKILL.md)，无 AI 工具时按其操作参考执行。')
w('<!-- project-maintenance:end -->')
open(os.path.join(ROOT, 'README.md'), 'w').write('\n'.join(lines) + '\n')
print('README.md written,', len(cur), 'chapters')
