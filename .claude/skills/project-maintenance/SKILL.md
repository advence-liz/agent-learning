---
name: project-maintenance
description: 维护 agent-learning 仓库的项目级流程。用户要求换电脑恢复环境、开发验证、站点构建与发布、排查 Actions、备份恢复、上下文加载验收或合并门禁核对时使用；不要把维护能力新增为公开课程、导航或站点页面。
---

# 用项目脚本执行维护，不向课程发布维护内容

本 skill 与 `tools/`、`.github/workflows/` 一起随 Git 迁移；不需要个人全局 skill。所有命令在当前任务 checkout 的仓库根运行。先读 `git status --short`、远端与任务范围，保护已有工作；代码变更使用独立 worktree，环境提供内置 worktree 工具时优先使用。

按任务只读 [操作参考](references/operations.md) 的相关章节：§1 环境恢复、§2 开发来源、§3 发布验收、§4 状态备份与故障。没有 AI 工具时也可直接按该参考运行脚本。

## 环境恢复先完成最小离线闭环

1. 按参考 §1 安装并核对 Git、Python、uv、Node、D2；读版本文件和锁文件，不搬旧虚拟环境或生成软链接。
2. 重新验证 Git 提交身份、Git 传输权限与 gh API 身份。私有规则只从可信渠道通过 `KB_PRIVATE_TERMS` 注入当前进程，不打印、不提交；缺失就报告发布被阻断，不伪造空规则。
3. 顺序执行：
   ```sh
   python3 tools/maintain.py doctor
   python3 tools/maintain.py setup
   python3 tools/maintain.py check
   python3 tools/maintain.py build
   python3 tools/maintain.py serve
   ```
4. 浏览器验首页、含 D2 的课程与一个实战页，确认没有项目维护入口。只安装需要的教学工程：`setup --project <name>` 后 `test --project <name>`；不默认选择包含重型 ML 的 `all`。

## 开发验证沿唯一来源修改

1. 按参考 §2 定位源：课程清单、栏目、项目讲义登记、站点生成器、hook、模板或教学工程；不要手改生成文件。
2. 先写失败回归再实现，必要时 `python3 tools/build_readme.py` 重建 README。
3. 运行受影响工程的 `python3 tools/maintain.py test --project <name>`；站点和工具改动跑 `check`、`build`。工作流改动另跑 `actionlint`。
4. UI 改动启动本地预览，验桌面与手机、入口与深链接、搜索和课程导航；仅单测通过不能宣称页面可用。
5. 维护参考留在本 skill 的 `references/`，README 只留最小维护入口。README 的维护标记块在站点渲染前移除；`build` 中的 `verify-site` 检查产物和搜索索引，不允许跳过后冒充可发布。

## 上下文验收分开记录结构、加载与模型行为

1. 运行 `python3 tools/maintain.py test` 验证规则的 YAML、引用和路径契约；适用场景写正文，不使用 CLI 会忽略的元数据。结构通过不能证明实际加载。
2. 需要加载证据时运行 `python3 tools/maintain.py test-context`，按 `tools/context-cli-version` 使用固定 CLI；脚本用隔离 HOME、回环协议桩、真实加载事件与请求上下文验证正负例，不使用真实凭据或外部模型。该工具集合的限制不代表用户其他会话的权限或操作系统沙箱。
3. 按参考 §2.1 分别记录证据。预设 Read/Skill 只能证明运行时机制；模型主动选择流程和执行质量需要另行授权的自然语言小样本，不默认调用付费模型或把未验写成通过。

## 发布要核对同一完整 SHA 的 CI 和线上结果

仅在用户授权提交或发布的范围内执行远端写入；没有授权则止于本地验证。

1. 审查实际 diff，逐项核实第二意见；只暂存本次文件，核对无私有规则、凭据、运行数据或缓存。
2. 按参考 §3 核对个人账户、远端、Pages 配置、secret 名与最新 main；用 `python3 tools/maintain.py audit-gates` 只读回读该分支 SHA 的 required checks、绕过与工作流触发器，缺失或读取失败要单独报告，不以 CI 绿灯替代门禁。默认 PR；只有维护者授权且保护规则允许，才普通快进 main；冲突就整合并重验，不强推、不跳 hooks、不擅自修改远端权限。
3. 按完整提交 SHA 匹配 Tests 并确认成功；变更命中 Pages 触发路径或用户要求重新部署时，再匹配同 SHA 的 Pages 运行，不拿旧绿灯当本次结果。仅维护 skill 或教学源码变更未触发 Pages 时，报告“本次未部署站点”，不要为凑记录额外部署。若推送到已有 PR，先查是否已合并；已合并的旧分支不会再交付新提交。
4. 本次涉及站点发布时，从 Pages API 读实际网址，浏览器确认首页、改动正文、图和提交源码链接。涉及维护边界时再验旧 `/MAINTAINING.html` 不提供手册、首页和搜索不含维护入口。
5. 报告提交 SHA、Actions 链接与实际线上验收结果。失败说明具体步骤和阻断，不把 push 成功写成发布成功。

## 备份恢复先辨明状态，再操作全新目标

1. 按参考 §4 分开清点 Git、未提交 worktree、私有规则、mini_cc 会话、SQLite、PostgreSQL/S3；不把 clone 当作数据备份。
2. SQLite 用 `python3 tools/backup_sqlite.py <source> <new-target>`；源和目标必须明确，目标及日志不存在。不覆盖旧库，不删除 sidecar。目录持久化未确认时保留已生成文件并核验。
3. 干净源码恢复用 `python3 tools/rehearse_checkout.py`：要求 HEAD 已提交、工作区干净、进程中有私有规则；空 HOME/cache 验证不等于已物理换机。
4. 用户授权 Docker 演练后才运行 `python3 tools/rehearse_platform.py`，仅随机独立项目；真实历史按参考停写、备份、空环境恢复并读回记录。不得清理默认 volumes；可选 Langfuse 不在自动灾备承诺内。
5. 默认不运行真实模型；客服本地启动显式 `SUPPORT_OPENAI_MODEL= npm run dev --prefix code/ai-support-lab -- --hostname 127.0.0.1`，防止本机 dotenv 重开模型。

项目维护层“不进课程站点”不是保密承诺：本仓库源码可公开访问，skill 和参考里同样不能放凭据或私有规则。
