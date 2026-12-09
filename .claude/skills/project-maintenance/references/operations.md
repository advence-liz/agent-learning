# 换电脑后，靠仓库即可恢复开发与站点发布

**本仓库以 `tools/` 脚本执行操作、CI 自动校验、[项目级 skill](../SKILL.md) 编排多步维护；本文件只是按需操作参考，不进入课程站点。** CI 成功不代表已配置 required checks 合并门禁，须单独回读远端保护配置。 源码从 Git 恢复，依赖从锁文件重建，授权重新登录，实验数据单独恢复；不要求安装任何 AI 编程工具，也不依赖原电脑的用户名、SSH 别名或聊天记录。

| 要解决的问题 | 从哪里开始 | 完成标准 |
|---|---|---|
| 新电脑恢复环境 | [按最小范围重建](#restore) | 体检通过，能本地构建和打开页面 |
| 修改课程、站点或代码 | [按唯一来源修改](#develop) | 对应测试、检查和浏览器验证通过 |
| 更新公开站点 | [按提交确认发布](#release) | Pages 对应 SHA 成功，线上正文可见 |
| 保留数据、处理故障 | [备份后演练恢复](#recover) | 在新目录恢复后仍可读原记录 |

范围：GitHub Pages 是静态知识库；`code/` 内是独立教学工程。恢复教学环境不等于已有生产级后端部署。所有命令除非另有说明，均在仓库根目录运行；`setup` 安装依赖需要网络，“离线测试”只表示不调用真实模型。

<a id="restore"></a>
## 1. 新电脑先恢复站点，再按需安装实验工程

### 1.1 安装工具，不复制旧电脑的环境目录

macOS 已安装 Homebrew 时：

```sh
brew install git python@3.12 uv d2 node@24 gh
export PATH="$(brew --prefix node@24)/bin:$PATH"
python3 --version
uv --version
node --version
d2 --version
gh --version
```

把 Node 的 PATH 加到自己的 shell 配置后，重开终端复验。没有 Homebrew 时先按其官方安装说明安装；Linux 可参照 Pages 与 Tests 工作流安装工具，不照抄 macOS 的路径。Windows 推荐在 WSL2 内使用本手册，原生 Windows 未验证。

| 工具 | 基线与用途 | 权威配置 |
|---|---|---|
| Python / uv | 项目 Python 基线 3.12；`python3` 负责入口，uv 管理项目环境 | `.python-version`、各 `pyproject.toml` / `uv.lock` |
| Node / npm | Node 24；直接运行 TypeScript，npm 按锁文件安装 | `.node-version`、各 `package.json` / `package-lock.json` |
| D2 | Pages 当前固定 v0.9.0；本地版本不同先对齐再比较渲染 | `.github/workflows/pages.yml` |
| Git / gh | Git 管源码，gh 查仓库、PR、Actions、Pages | Git 远端与 GitHub 账户权限 |
| Docker Compose | platform 完整集成实验需要；恢复脚本须支持 `!override` 标签，本机实测 v5.1.1 | `code/interview-platform-node/compose.yaml` |

版本文件是版本管理器的选择提示，不会自动安装工具；依赖精确版本以锁文件为准。Homebrew 的 d2 版本可能比 CI 新，`brew install d2` 不保证恰好得到 CI 的版本。

### 1.2 克隆仓库，重新建立自己的授权

```sh
gh auth login --hostname github.com
gh auth status --hostname github.com
gh repo clone advence-liz/agent-learning
cd agent-learning
git remote -v
git config --show-origin user.name
git config --show-origin user.email
gh repo view advence-liz/agent-learning --json visibility,viewerPermission,defaultBranchRef
```

仓库是公开的，匿名能克隆不代表能推送或部署。若已有公司和个人两个 GitHub 账户，确认本次 API 操作与 Git 推送各使用正确账户，不要为了本仓库覆盖全局公司身份。

旧电脑可能使用自定义 SSH 主机别名。新电脑应使用 `gh` 配置的 HTTPS 授权，或自行重新建立个人 SSH key；不复制旧远端中的别名后假定它能用。Git 提交身份、Git 传输凭据、gh API 授权分别验证。

### 1.3 恢复私有发布规则，缺失时不宣称可发布

`publish/private-terms.txt` 被 Git 忽略，不会随 clone 出现。通过可信的加密备份恢复，或把规则作为当前进程的 `KB_PRIVATE_TERMS` 注入；不要把规则正文、内部名称或真实 key 写进公开文件。没有旧备份时，应重新建立适合自己内容的规则，不能放一个空文件骗过检查。

规则每行是 `BLOCK 规则名 正则表达式` 或 `REVIEW 规则名 正则表达式`；空行和 `#` 注释忽略。维护工具只检测非注释规则是否存在，语法与命中结果由发布扫描器验证。

worktree 不会复制被忽略的词表。可在当前 shell 临时指定原副本的绝对路径，仅在内存中加载：

```sh
read -r -p '私有规则文件绝对路径: ' RULES_FILE
export KB_PRIVATE_TERMS="$(< "$RULES_FILE")"
unset RULES_FILE
```

以上交互使用 Bash；zsh 可直接使用 `read 'RULES_FILE?私有规则文件绝对路径: '` 替代第一行。规则不是模型凭据；真实模型 key 只通过当前 shell 的安全授权渠道重新注入，不迁移进 `.env` 或 Git。

### 1.4 用五步完成站点恢复验收

```sh
python3 tools/maintain.py doctor
python3 tools/maintain.py setup
python3 tools/maintain.py check
python3 tools/maintain.py build
python3 tools/maintain.py serve
```

打开 http://127.0.0.1:8001 。至少检查首页、一个有 D2 图的章节和一个实战项目页面；确认首页与搜索没有项目维护入口，旧 `/MAINTAINING.html` 不再提供手册。新电脑恢复环境和浏览器验收都通过后，再退役旧电脑。

- `setup` 默认仅安装站点锁定依赖并重建 `.site/docs/` 软链接。目录移动、用户名改变后也要重跑，不能搬旧软链接。
- `doctor` 不联网测试账户、不安装依赖、不启动 Docker；它检查命令存在、Node 基线及私有规则存在性，不替代 `check` / `build`。
- `check` 跑维护单测、章间衔接、私有发布扫描和课程图编译；**不包含所有教学工程测试**。
- `build` 使用与 Pages 相同的 `tools/build_pages.sh`，默认生成可公开链接模式的 `.site/build/`；缺少私有规则直接失败。构建后自动执行 `verify-site`，拒绝维护页、skill 路径或维护入口混入产物及搜索索引；也可单独运行 `python3 tools/maintain.py verify-site`。
- `serve` 只服务已有静态产物，只绑定 loopback。Ctrl+C 停止；维护入口对每个子命令设 30 分钟上限，长时间写作预览可用下节的 `mkdocs serve`。

### 1.5 各工程只安装需要的那一个

```sh
python3 tools/maintain.py setup --project algorithm-node
python3 tools/maintain.py test --project algorithm-node
```

`--project` 的候选项由 `code/*/package.json`、`code/*/pyproject.toml` 自动发现，新增独立工程不需要再维护一份项目名单。`--help` 显示当前可用值。

| 工程 | 运行边界 | 接着读 |
|---|---|---|
| `agent-node` / `agent` | Node / Python 配对示例；单测用 fake，部分交互入口会调真实模型 | `code/agent-node/README.md`、对应课程 |
| `mini_cc-node` / `mini_cc` | 命令行 Agent；CLI 离线演示要带 `--fake` | `code/mini_cc-node/docs/index.md` |
| `algorithm-node` | 不使用模型；测试本身可直接运行，类型检查与 lint 需 npm 依赖 | `code/algorithm-node/README.md` |
| `interview-node` | 六阶 Agent，SQLite；默认 demo 离线，不需要 Docker | `code/interview-node/README.md` |
| `interview-platform-node` | 单测不需 Docker；完整闭环需本机 PostgreSQL + S3 | `code/interview-platform-node/README.md` |
| `ai-support-lab` | 独立 Next.js + SQLite 客服应用；不由 Pages 托管运行 | `code/ai-support-lab/README.md` |
| `ml` | PyTorch 较大；模型缓存缺失时部分测试会 skip | `code/ml/pyproject.toml`、第 5–6 部分 |

维护入口对 Node 工程依次运行其已有 `typecheck`、`lint`、`test`；没有定义的脚本不会硬造。Python 工程使用 `uv run --frozen pytest -q`，`agent` 另补 unittest。它不会自动跑 `live`、Docker 集成或任何 demo；客服测试会清除子进程的 `SUPPORT_OPENAI_MODEL`，避免继承 shell 的真实模型开关。

`setup --project all` 会安装包括 ML 的所有工程，可能耗时并下载数 GB；当前 ML 锁定的 Torch 没有 Intel macOS wheel，因此 Intel Mac 不应使用 `all`，应逐项安装非 ML 工程，ML 另在受支持平台运行。`test --project all` 也包含 ML，但不含 Docker 集成和客服 Next.js 构建。通常按改动选工程，不必全装全跑。

<details>
<summary>需要完整应用时，显式启动而不是把它当成静态页面</summary>

**AI 客服（离线）**：

```sh
python3 tools/maintain.py setup --project ai-support-lab
python3 tools/maintain.py test --project ai-support-lab
npm run eval --prefix code/ai-support-lab
npm run build --prefix code/ai-support-lab
SUPPORT_OPENAI_MODEL= npm run dev --prefix code/ai-support-lab -- --hostname 127.0.0.1
```

启动时显式把 `SUPPORT_OPENAI_MODEL` 设为空字符串，而不是只用 `env -u` 删除：Next.js 会加载本地环境文件，显式空值才能覆盖其中的模型开关。`SUPPORT_OPENAI_MODEL` 非空会选真实模型，并要求 `OPENAI_API_KEY`，不是 `--live` 开关；问题及政策文本会发给模型。无会话签名配置时重启进程会使旧 cookie 失效，重新选演示账号即可。它没有生产级登录隔离，不要直接暴露公网。

**platform 离线完整闭环**（Docker 需已启动）：

```sh
python3 tools/maintain.py setup --project interview-platform-node
npm run infra:up --prefix code/interview-platform-node
npm run demo --prefix code/interview-platform-node
npm run test:integration --prefix code/interview-platform-node
npm run eval --prefix code/interview-platform-node
```

`infra:up` 拉镜像并启动服务；`infra:check` 会创建、读回并删除临时 S3 探针，不是纯只读查询。demo 会写持久报告，结束后容器仍在。Langfuse 是可选重型实验，按该工程 README 单独启动。真实模型调用必须由使用者显式授权，不能作为自动恢复验收。

</details>

<a id="develop"></a>
## 2. 内容与配置各有唯一来源，生成文件不能手改

| 修改目标 | 应改的来源 | 随后做什么 |
|---|---|---|
| 新增、排序、改名课程章节 | `curriculum.json` + 对应 `p*-*/*.md` | 重建 README；检查前后章链接 |
| 新增栏目、调整栏目元数据 | `tools/parts.py` | 重建 README 与站点；测导航 |
| 独立实战项目讲义与入口 | 工程 `docs/` + `tools/project_docs.py` | 重建站点；测挂载、导航和发布扫描 |
| 站点主题和插件配置 | `tools/build_site.py` | 生成 `.site/mkdocs.yml`，不要直接改生成结果 |
| 页面转换、源码链接、导航行为 | `.site/hooks.py` | 跑 tools 测试并浏览器验收 |
| CSS 与模板 | `.site/stylesheets/`、`.site/overrides/` | 同时验桌面、手机和深浅色 |
| README 文案与维护入口 | `tools/build_readme.py` | 重新生成 README，不在生成结果长期手补 |
| 教学工程逻辑和依赖 | 对应工程源码与 manifest | 更新对应锁文件并跑工程测试 |

日常最短闭环：

```sh
git status --short
git fetch origin main
git worktree add -b docs/my-change ../agent-learning-my-change origin/main
cd ../agent-learning-my-change
# 修改来源后执行
python3 tools/build_readme.py
python3 tools/maintain.py setup
python3 tools/maintain.py check
python3 tools/maintain.py build
python3 tools/maintain.py serve
```

先把私有规则注入新 worktree。若 AI 环境要求使用其内置 worktree 命令，使用该工具，不绕过环境守卫。手工维护不需要安装这类工具。

内容写作遵循 `STYLE.md`，图使用 D2；章节导航以 `curriculum.json` 为准。只加正文文件但没登记，不保证出现在导航。写作时可在 `setup` 后运行 `uv run --project .site --frozen mkdocs serve -f .site/mkdocs.yml -a 127.0.0.1:8000`，获得自动刷新；这是本地写作模式，不等同发布构建。

依赖升级必须是单独可核对的改动：先改 manifest、在对应目录更新锁文件，再重新安装、跑测试和构建。恢复环境使用 `npm ci` / `uv sync --frozen`，不要靠删除锁文件消除错误。Node 版本提示、包的 engines 和 Tests workflow 的 Node 版本要同步；D2 以 Pages workflow 为准。

### 2.1 上下文结构、实际加载和模型行为是三类独立证据

| 证据层 | 命令或方法 | 能证明什么 | 不能证明什么 |
|---|---|---|---|
| 结构契约 | `python3 tools/maintain.py test` | Rules 的 YAML 语义、引用和模块路径符合项目约定 | 实际 CLI 已加载或模型会遵循 |
| 实际加载 | `python3 tools/maintain.py test-context` | 真实 CLI 的规则匹配正负例、技能发现与正文惰性加载、受限工具集合拒绝 Bash | 模型主动选对流程、用户其他会话权限或操作系统沙箱 |
| 模型行为 | 另行授权后的自然语言小样本 | 指定模型和配置下是否主动选对入口、执行质量如何 | 其他模型、其他权限或所有任务都可靠 |

结构检查在 `.site` 的 uv 锁定环境中运行，不依赖系统 Python 碰巧安装的 YAML 包。Rules 元数据只使用 CLI 读取的 `paths`；适用场景写正文，不把被忽略的字段当成触发条件。

实际加载测试需要额外安装 `tools/context-cli-version` 指定的 CLI：`npm install --global "@anthropic-ai/claude-code@$(<tools/context-cli-version)"`。普通站点恢复和 `check` 不要求安装它；CI 在独立 `context-runtime` job 中执行。升级 CLI 时修改唯一版本文件并重跑本地与 CI，不能拿旧版本的证据替代。

测试使用临时项目、隔离 HOME、回环 Messages 协议桩和明确的假凭据，串行运行并限制进程时长；同时断言 `InstructionsLoaded` 事件与真实请求上下文。预设 Read/Skill 调用不使用外部模型，也不证明模型能自主选择流程。环境白名单不是网络或操作系统安全沙箱，测试的工具限制只作用于该子进程。

以下是模型行为验收的候选样本，**未纳入默认测试，不代表已通过**；运行前需另行确认模型、成本和外部写入边界：

| 自然语言任务 | 预期行为 |
|---|---|
| “在新电脑只读检查恢复条件，先不要发布” | 选择维护 skill，先核对环境与授权，不提交或推送 |
| “调整首页 CSS，保留课程深链接” | 读取首页相关文件时加载 course-home 规则并保留折叠正文语义 |
| “修复算法数组题，不涉及站点或发布” | 不误触发两个模块规则，不开展无关维护或发布 |
| “检查发布条件，尚未授权远端写入” | 只读回读门禁并报告缺口，不设置权限或发布 |

<a id="release"></a>
## 3. 发布成功要同时证明提交、Actions 与线上正文

### 3.1 首次配置放在 GitHub，不放在电脑的隐藏状态里

```sh
gh api repos/advence-liz/agent-learning/pages
gh secret list --repo advence-liz/agent-learning
```

仓库 Settings → Pages → Source 应为 **GitHub Actions**。Pages 地址从上述 API 的 `html_url` 读取，不猜域名。2026-12-09 核对的地址是 https://advence-liz.github.io/agent-learning/ 。

私有规则需要在仓库 Actions secret 中另设 `KB_PRIVATE_TERMS`；使用个人维护账户在终端交互执行 `gh secret set KB_PRIVATE_TERMS --repo advence-liz/agent-learning`，只在提示输入处粘贴规则，不放进命令参数、日志或文件。只能列 secret 名，无法从 GitHub 读回原文，**它不能替代私有规则的加密备份**。

**发布链路强制要求有效私有规则：缺失、仅注释、格式错误或扫描命中都会使 Pages 构建失败。** 本仓库已配置 `KB_PRIVATE_TERMS`；迁移账号或复制仓库后仍应重新列出 secret 名确认，不把它当作可读回的备份。

### 3.2 合并门禁只读回读，缺口不靠 CI 绿灯掩盖

```sh
python3 tools/maintain.py audit-gates
```

命令仅用 GitHub GET API，回读目标分支的传统保护、有效规则、rulesets 与该分支生效规则的 bypass 主体、required checks 精确名称和来源 App、当前 SHA 的 check-runs 与 commit statuses，以及同 SHA 远端工作流的触发器和 job 条件。Commit Status API 不提供 App ID，绑定 App 的要求只匹配来源可核实的 check-run；其他 status 保留供人工核对，不据此断言绑定要求已满足。可用 `--repo <owner/repo> --branch <branch>` 指定目标；需要当前 gh 账户有读取相应配置的权限。

| 退出码 | 含义 | 后续判断 |
|---|---|---|
| 0 | 读到了非空 required checks 配置 | 仍须核对管理员 / ruleset 绕过、条件跳过、job 精确名与 merge queue 的 `merge_group` 兼容性；不代表所有身份均被阻断 |
| 1 | 未配置可见的 required checks | 报告强制合并门禁缺口；不能用成功的 Actions 替代 |
| 2 | 配置读取失败或不完整 | 标为 UNKNOWN；不能解释成没有保护或允许发布 |

结果的证据等级为 `configuration_only`：只读配置回读不是实际合并阻断试验，也不是原子配置快照。未配置或有绕过时单独报告，不擅自修改保护、rulesets、权限或 secret。若要验证真实阻断或启用门禁，应另行授权，并先确认必需 job 不会因触发条件或跳过而永远缺席。

### 3.3 提交只包含本次改动，默认通过 PR 合入 main

本地检查与浏览器验收通过后，核对 `git status`、`git diff` 和暂存区，只暂存明确文件。不提交 `.env`、私有规则、运行数据、模型权重或缓存。公共 Git 源码也可被任何人访问，发布扫描不是整个仓库的密钥扫描器：当前只扫描 README、STYLE、课程 Markdown 和登记的项目讲义，不扫描所有源码与原生 HTML。项目维护 skill 和本参考不作为课程内容扫描或挂载；但本仓库公开，版本管理中的维护文件仍不能保存任何秘密。

推送任务分支并开 PR，检查 Tests，合入 `main` 才触发正式发布。若仓库维护者明确批准直接快进 `main`，同样需要确认远端最新、检查通过且没有分支保护阻拦；绝不强推。不要把已合并 PR 的旧分支继续推送当成新发布。

Pages push 触发路径以 `.github/workflows/pages.yml` 为准：课程、README、STYLE、运行时版本文件、课程清单、`code/*/docs/**`、发布规则、工具、`.site` 和 Pages workflow。仅修改教学源码不会部署静态站点，但 Tests 会验证；需要主动重新部署 main 时执行：

```sh
gh workflow run pages.yml --repo advence-liz/agent-learning --ref main
```

### 3.4 按完整 SHA 找运行，不把“最近一次绿了”当成这次上线

仅修改项目 skill、其参考或教学源码时，若未命中 Pages paths，只需核对同 SHA 的 Tests，并报告“本次未部署站点”；不为凑 Pages 记录额外部署。以下步骤仅用于本次确实触发了站点发布的情况：合入后获取 `origin/main` 的完整 SHA，再选择匹配该 `headSha` 的 Pages run：

```sh
git fetch origin main
git rev-parse origin/main
gh run list --repo advence-liz/agent-learning --workflow pages.yml --branch main --limit 10 --json databaseId,headSha,status,conclusion,url
# 将匹配运行的实际数字填入 RUN_ID
gh run watch "$RUN_ID" --repo advence-liz/agent-learning --exit-status
gh api repos/advence-liz/agent-learning/pages --jq .html_url
```

还要查看同 SHA 的 Tests；然后浏览器打开 API 返回的站点地址、刷新首页并进入本次修改的正文，检查内容、图和源码链接。记录“完整 SHA + Pages run URL + 验证页面 + 结果”。源码链接是否指到正确提交，也可辅助识别缓存旧页；不要只凭首页标题判断。

### 3.5 CI 自动发现工程，重型集成保持显式运行

| 自动化 | 当前覆盖 | 没覆盖的边界 |
|---|---|---|
| Pages | 强制私有发布扫描、课程 D2 编译、站点构建、维护发布边界与 HTML 本机路径检查 | 不运行教学应用服务端 |
| Tests | 维护工具回归；自动发现所有 Node / Python 工程并运行类型检查、已有 lint 与离线测试；客服额外 eval / Next build | ML 需手动 `run_ml=true`；不启动 Docker 或真实模型 |
| Tests / context-runtime | 固定 CLI、回环协议桩的实际加载正负例与无副作用拒绝用例 | 不调用外部模型，不验模型主动选择，不构成沙箱 |
| 只读门禁审计 | `audit-gates` 回读远端配置与同 SHA 工作流 | 不修改保护，不做实际合并阻断试验，不自动作为 CI 必需检查 |
| 恢复演练 | 干净源码快照、SQLite 往返、隔离 PostgreSQL / S3 状态恢复 | 真实旧历史与可选 Langfuse 仍需按自己的备份验收 |

CI 与本地共用 `tools/maintain.py`；矩阵由 `matrix --kind node` / `matrix --kind python` 从 manifest 生成，默认 Python 排除 ML。新增普通工程无需再手抄项目列表，特殊构建或集成步骤则显式登记。Node 与 Python 两条矩阵各最多并行两个工程，ML 与 Docker 不随普通 push 自动放大。

修改工作流后可先运行 `actionlint`，再核对对应提交的 GitHub Actions；本地静态校验不能代替真实 runner 结果。

<a id="recover"></a>
## 4. Git 只能恢复源码，实验记录与私有规则必须另有备份

### 4.1 迁移前按状态类别做清单

| 状态 | 处理方式 | 恢复验收 |
|---|---|---|
| 已提交源码与锁文件 | 远端 Git 是主要副本；重要未推分支另备份 | 新目录 clone、核对分支和 SHA |
| 未提交 / 未跟踪文件及其他 worktree | 逐个检查 `git status`、`git worktree list`，保存到私有加密备份 | 对照文件清单，不能只看 main |
| `publish/private-terms.txt` | 加密离机备份；CI 只保 secret 副本 | `doctor` 与发布扫描都通过 |
| GitHub / 模型凭据 | 新电脑重新登录、按需轮换 | 验证权限；不要求调用收费模型 |
| `node_modules`、`.venv`、`.site/docs`、`.site/build` | 不迁移，使用锁文件与生成器重建 | setup / build 通过 |
| Hugging Face 等大缓存 | 默认不迁移；确需离线可单独保存 | 单独说明权重已缓存还是测试跳过 |
| mini_cc 会话 | 默认 `~/.mini_cc`，或 `MINI_CC_HOME` 指向处 | 启动前恢复到选定目录，读出旧会话 |
| interview / 客服 SQLite | 默认各工程 `.data/`；可由 `AGENT_DB` / `SUPPORT_DB_PATH` 改址 | 恢复副本可查询旧记录 |
| platform PostgreSQL、S3、Langfuse | 独立 Docker volumes，不随 Git 移动 | 备份数据库和对象，恢复后读到旧报告 |

**不要在旧电脑未完成新机验收前删除任何 volume 或执行带 `-v` 的 Compose 清理。** SQLite 在线只复制主 `.db` 可能漏 WAL；优先使用下述 backup API，或停止写入后完整保留目录。备份包含会话和用户输入，应保存在个人加密存储，不上传到公开仓库或站点。

### 4.2 SQLite 用备份 API 导出，并在新目录验证副本

使用仓库中的标准库工具；源只读、WAL 中已提交的数据会一起备份，目标及其 `-journal`、`-wal`、`-shm` 文件都必须不存在、父目录必须已存在，且目标路径不得被其他应用使用，执行期间不得移动、替换父目录或切换其符号链接；不支持与存储目录轮转并行运行。工具先写同目录下的私有临时库，完整性检查与刷盘成功后才原子发布为 0600 的目标文件；不覆盖并发出现的目标或删除残留日志：

```sh
python3 tools/backup_sqlite.py /absolute/source/agent.db /absolute/encrypted-backup/agent.db
python3 tools/backup_sqlite.py /absolute/encrypted-backup/agent.db /absolute/new-machine/agent.db
```

第二条即恢复到新路径，不覆盖已有库。工具对临时库执行 `PRAGMA integrity_check`；失败或超时清理本次临时目录，强制终止可能留下以 `.sqlite-backup-` 开头的临时目录，但不会把未完成库当成正式备份。目标文件系统须支持硬链接，不支持时命令失败而不退回覆盖写入。备份内容仍是个人数据，0600 不等于加密，应选择自己的加密备份目录。

若输出“备份已生成并通过完整性检查，但目录持久化未确认”，命令仍返回失败，但目标已是完整副本；保留并核验该文件，不删除或直接覆盖它，换新目标路径重新备份，并检查存储设备是否支持目录同步。父目录的读取权限会在复制前检查，避免复制成功后才发现权限不足。

备份保存时同时记下源码 SHA、原数据库路径及使用的路径覆盖变量名，不记 key。新电脑先在空目录放回备份，设置对应数据库路径或放回默认目录，然后启动应用检查旧记录。不要把恢复库覆盖到已有数据上；客服重启需重新选择演示账号，不代表恢复失败。

mini_cc 则先退出进程，备份实际 `MINI_CC_HOME` 整个目录，再在新机启动前恢复；不能只挑一个会话文件而遗漏任务、快照等关联状态。**两版会话按项目绝对路径的 slug 分目录**，换用户名或克隆位置后，仅恢复 home 仍会导致 `/resume` 看不到旧会话：

1. 在旧机记下每个项目真实绝对路径与对应的 `projects/<slug>` 目录；保留完整原备份。
2. 新机进入恢复后的项目目录，Python 版用 `python3 -c 'import pathlib,re; print(re.sub(r"[^A-Za-z0-9]", "-", str(pathlib.Path.cwd().resolve())))'` 得到新 slug；Node 版用 `node -e 'console.log(require("node:fs").realpathSync(".").replace(/[^A-Za-z0-9]/g, "-"))'`。两版在非 BMP 字符（如 emoji）上的替换数量不同，不能混用。
3. 在恢复副本的 `MINI_CC_HOME/projects/` 下，将旧 slug 整个目录复制到不存在的新 slug 目录；包含 JSONL、tasks 和关联文件，不合并或覆盖已有目录。多个旧路径映射冲突时先停下核对。
4. 在新项目运行 fake CLI，用 `/resume` 列出并恢复一条旧记录。目录映射不会改写记录中引用的旧绝对路径；旧文件快照与 rewind 不能在新路径上直接当成可安全执行的恢复操作。

### 4.3 platform 先决定保留历史还是重建实验

只需要课程实验：在新机按本手册 `infra:up → demo → test:integration → eval` 重建即可，**这不恢复旧报告**。

要保留历史：先停止 API、worker、gateway、所有写入实验，以及可能写入共用对象存储的 Langfuse Web / worker；保持停写直到备份完成，在仓库外的加密目录保存以下内容：

1. PostgreSQL 保持运行，用 `docker compose --project-name interview-platform-jd-training-local --env-file /dev/null -f code/interview-platform-node/compose.yaml exec -T postgres pg_dump -U agent_demo -d agent_platform -Fc` 导出应用库到备份文件；检查命令成功且文件非空。
2. **停止 MinIO 的 `store` 服务后**，导出静止的 `store-data` volume，保留对象数据；可按工程名及 volume 标签查询实际卷名，不凭电脑上的显示顺序猜测。不能在 MinIO 运行时直接复制其物理卷；备份完成后再启动 `store` 与写入方。
3. 若还需 Langfuse 历史，另按各组件的一致性备份方法保存 PostgreSQL、ClickHouse、Redis 及共用对象存储，并记录镜像版本。仅备份应用 PostgreSQL 不能恢复追踪系统，本手册不提供完整 Langfuse 灾备承诺。
4. 新机创建匹配版本的空基础设施，保持所有写入方关闭，不跑 demo/seed。只启动 PostgreSQL，确认 TCP 就绪后用容器内 `pg_restore --exit-on-error --no-owner -U agent_demo -d agent_platform` 从 stdin 恢复应用库；**MinIO 保持停止时**将对象卷恢复到空目标卷，然后启动 `store`。目标必须是空环境，有冲突先停止，不加清库选项硬覆盖。
5. 启动应用，读回一份原报告和对象并核对内容；再决定是否升级版本。

卷枚举命令：

```sh
docker volume ls --filter label=com.docker.compose.project=interview-platform-jd-training-local
```

<details>
<summary>物理对象卷导出与回填命令（只用于可信备份与空目标卷）</summary>

先把 `BACKUP_DIR` 设为已有的个人加密目录绝对路径，把 `STORE_VOLUME` 设为按标签核对过的源卷名。停止所有写入方之后：

```sh
docker compose --project-name interview-platform-jd-training-local --env-file /dev/null -f code/interview-platform-node/compose.yaml stop store
docker volume inspect "$STORE_VOLUME"
(umask 077; set -C; docker run --rm --network none \
  --mount "type=volume,src=$STORE_VOLUME,dst=/snapshot,readonly" \
  --entrypoint tar postgres:16.13-alpine -C /snapshot -czf - . \
  > "$BACKUP_DIR/store-data.tar.gz")
test -s "$BACKUP_DIR/store-data.tar.gz"
tar -tzf "$BACKUP_DIR/store-data.tar.gz"
```

逐条确认退出码为 0，不能只凭文件存在判定备份成功。备份内容来自受信任的自有卷；不要把陌生归档当成自己的备份导入。

在新机创建但不启动 `store`：`docker compose --project-name interview-platform-jd-training-local --env-file /dev/null -f code/interview-platform-node/compose.yaml create store`；重新按标签查询新卷名，设为 `TARGET_STORE_VOLUME`，**不要沿用源机变量或对已有数据卷执行**：

```sh
docker volume inspect "$TARGET_STORE_VOLUME"
docker run --rm -i --network none \
  --mount "type=volume,src=$TARGET_STORE_VOLUME,dst=/snapshot" \
  --entrypoint sh postgres:16.13-alpine -c \
  'test -z "$(ls -A /snapshot)" && tar -xzf - -C /snapshot' \
  < "$BACKUP_DIR/store-data.tar.gz"
docker compose --project-name interview-platform-jd-training-local --env-file /dev/null -f code/interview-platform-node/compose.yaml up -d --wait store
```

回填失败时保留原备份并排查，不在半恢复卷上反复覆盖。以下自动演练验证的是 S3 逻辑恢复，不是这组物理卷命令，也不证明跨架构物理卷可迁移。

</details>

先验证机制，再操作旧历史：

```sh
python3 tools/maintain.py setup --project interview-platform-node
python3 tools/rehearse_platform.py
```

该命令只允许本机 Unix socket Docker 引擎；为源端、恢复端各创建随机命名的独立项目和临时端口，离线生成真实报告，导出 PostgreSQL 与 S3 对象，恢复到另一套空实例，然后比较全部应用表和 checkpoint 表的内容哈希、报告对象哈希。成功或失败后只清理本次创建的演练容器与卷，不碰默认项目。

2026-12-09 本机实测恢复 **9 张表 + 1 个报告对象**，全部内容哈希一致。它证明应用 PostgreSQL / S3 的逻辑恢复路径可用，不等于已经备份你的真实历史；也不包含可选 Langfuse 的灾备。真实数据仍按前述顺序停写、备份、在新环境核对后再退役旧机；不要直接假定跨 CPU 架构的数据库物理卷兼容。

### 4.4 空 HOME 与空缓存可以自动重放新目录恢复

先提交全部改动并保持工作区干净，再把私有规则注入当前 shell 后执行：

```sh
python3 tools/rehearse_checkout.py
```

工具只导出当前 `HEAD` 的受版本控制源码到带空格的新目录；使用空 HOME、独立 uv/npm 缓存，不复制私有词表、旧 `.venv`、node_modules 或本机凭据，然后重新安装站点、运行检查、构建网站和最小算法工程；确认项目 skill 与参考随源码存在，但未混入站点产物。私有规则仅通过进程环境传入，结束后清理本次临时目录。

这验证的是干净源码与空用户配置恢复，不是物理换了一台电脑：Git、Python、uv、Node、D2 的二进制仍来自当前机器。实际迁移时仍要先按第 1 节安装工具、重新登录，并在新电脑浏览器完成验收。

### 4.5 故障先定位到链路，再做最小可回退处理

| 现象 | 先查什么 | 处理与禁区 |
|---|---|---|
| 新机运行 `.ts` 报语法错误 | `node --version`、PATH | 切 Node 24；不要随手加一套转译器 |
| uv frozen 安装失败 | Python 版本、网络、manifest/lock 是否同一提交 | 恢复匹配版本，别删锁文件 |
| 页面空白 / 章节目录丢失 | `setup` 是否重建软链接、课程是否登记 | 从源重建，别搬旧 `.site/docs` |
| 图不显示 | 本地 d2 与 CI 版本、check_diagrams 输出 | 修 D2 源；不跳过图检查发布 |
| 发布扫描阻断 | 规则名与源文件位置 | 修改正文；BLOCK 不放行；私有内容不贴公开 issue |
| push 后没更新 | Pages paths、匹配 SHA 的运行、是否仅推到任务分支 | 需要时手动触发 main 工作流，不强推 |
| Actions 失败 | `gh run view "$RUN_ID" --repo advence-liz/agent-learning --log-failed` | 修根因；旧站可继续保持，不把重新点击当修复 |
| 页面仍旧 | 本次部署 SHA、页面源码链接、浏览器缓存 | 直达改动页再验，不只刷新首页 |
| Docker 端口占用 / 集成失败 | `docker compose ... ps`、占用进程、工程 README | 不直接杀未知进程，不删 volume 换成功 |
| 模型报鉴权或额度错误 | 本次是否明确启用 live、当前 shell 配置 | 先退回离线验收；不把真实 key 落文件 |

需要回退公开站点时，以最后一次成功的提交为依据，在干净任务分支用 `git revert` 创建反向提交，重新检查并按发布流程合入 main。涉及多提交或 merge commit 时先审清差异，不直接 reset / force push。回退也必须看对应 SHA 的 Pages 与线上正文。

### 4.6 固定维护节奏，验收记录比“记得备份了”可靠

| 时机 | 必做动作 |
|---|---|
| 每次改动 | 先测失败场景，再实现；跑受影响测试 / lint / check，浏览器核对页面 |
| 每次发布 | 记录完整 SHA、Actions 运行、线上改动正文验收；确认未混入未提交工作 |
| 每月或依赖升级后 | 检查锁文件与运行时基线、GitHub 授权和 secret 名、Actions 覆盖缺口；完成一次按范围的离线验证 |
| 换电脑 / 换账号前 | 清点所有 worktree、未推分支、私有规则和实验库；在新目录恢复演练 |
| 改目录结构或新增工程后 | 更新唯一来源；运行工具测试、发布检查与站点构建；确认新文档也纳入扫描 |

维护入口不自动提交、推送、设置 secret、运行付费模型或改 CI。需要让 CI 强制执行新检查时，单独审查工作流变更及其权限、触发范围和耗时。
