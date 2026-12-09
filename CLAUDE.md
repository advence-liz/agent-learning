# 项目工作入口

本仓库包含公开课程站点与独立教学工程；项目维护能力属于工程层，不是面向读者的课程。

## 按任务读取仓库内入口

| 任务 | 入口 |
|---|---|
| 把已有 Demo 抽成独立实战项目、整理项目讲义入口 | [extract-hands-on-project](.claude/skills/extract-hands-on-project/SKILL.md) |
| 恢复环境、开发验证、站点发布、备份恢复与故障排查 | [project-maintenance](.claude/skills/project-maintenance/SKILL.md) |
| 编写或修改课程正文 | [写作规范](STYLE.md) |

优先调用对应项目 skill；当前工具未注册时直接读取其 `SKILL.md`，不依赖个人全局配置。

## 各层只保留自己的职责

- 多步操作沿上述 skill 执行，不在本文件另写一份流程。
- 模块参考由 `.claude/rules/` 的 `paths` 按需加载；`when` 只说明使用情境，不决定加载范围。
- 可执行的校验交给项目脚本和 CI；维护命令与验收范围以 project-maintenance 为入口。
