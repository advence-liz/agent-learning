# 六关实验路径：每一步都有正常例、拒绝例与停止条件

> **一句话结论**：用同一数据库与稳定任务键贯穿六关，分别验证 HTTP、任务、容量、指标、备份和恢复；不要把一项成功替其他边界作证。

以下命令在知识库仓库根执行，示例端口为 8080。Python 3.12 和 uv 已安装；不调用云、模型或真实业务 API。`LAB_DIR` 只属于本次实验，后续命令需要同一个实际路径。

## 关卡一：先证版本与就绪，再接受任务

```sh
uv sync --project code/service-ops-lab --frozen
uv run --project code/service-ops-lab --frozen pytest -q \
  -c code/service-ops-lab/pyproject.toml code/service-ops-lab/test_service.py
LAB_DIR=$(mktemp -d)
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  serve --db "$LAB_DIR/tasks.db" --port 8080 --capacity 2
```

保持此终端运行，在另一个终端执行：

```sh
curl --fail http://127.0.0.1:8080/version
curl --fail http://127.0.0.1:8080/health/ready
curl --fail http://127.0.0.1:8080/health/live
curl -i http://127.0.0.1:8080/missing
```

正常分别得到 `lab-v1`、`ready:true`、`live:true`；未知路径得到 404。这里没有 Kubernetes，固定的存活信号只证明 HTTP 进程能回应，就绪还检查 worker 和接收状态。端口被占用改用 `--port 0`，从进程打印的 LISTEN 地址读取随机端口，并替换后续 URL。

## 关卡二：用稳定键证明幂等与冲突拒绝

```sh
curl --fail -H 'Content-Type: application/json' \
  -d '{"key":"demo-1","payload":{"text":"hello"}}' http://127.0.0.1:8080/tasks
curl --fail http://127.0.0.1:8080/tasks/1
```

新任务为 202，保存 `id`，轮询该 ID 后状态为 `completed`，结果为 `HELLO`。实际 ID 来自响应，不固定假定永远为 1。重复第一条命令得到同一个 ID；用 `curl -i` 把同键文本换成 `other`，得到 409 且 `accepted:false`。

再尝试非法 JSON、缺少 key、未知字段或不合法 delay。错误应返回 400；错误 Content-Type 返回 415。真实 HTTP 请求过大返回 413。测试没有真实通知或支付，幂等只覆盖本地任务记录和可重复文本计算。

## 关卡三：承载有界，拒绝不能冒充接受

向全新实验数据库迅速连续提交三个不同 key，前两个 payload 使用 `"delay_ms":1000`，容量仍为 2。超过“执行中加等待中”上限的请求应返回 503、`error:queue_full`、`accepted:false`，没有创建第三个任务。处理完成后用相同稳定 key 重试可接受。

手工时序受调度影响，若第三个请求到达时已有任务完成，正常接受不是失败；自动测试用同步屏障固定容量满状态。不要无限循环发送请求来碰结果，也不要对公网或共享服务做负载实验。

HTTP 线程最多八个，单连接读写超时两秒；线程额度满会在进入 Handler 前返回 503，这种拒绝不进入应用指标。任务容量和 HTTP 线程容量是不同防线。

## 关卡四：指标要有口径，SLO 要有有效事件

```sh
curl --fail http://127.0.0.1:8080/metrics
uv run --project code/service-ops-lab --frozen python -c \
  'import sys; sys.path.insert(0,"code/service-ops-lab"); from service import slo; print(slo(990,1000,0.99)); print(slo(0,0,0.99))'
```

指标有三类 HTTP 结果 counter，以及 0.1、0.5、1、`+Inf` 秒的累计 bucket、count 与 sum；不含任务键或文本。指标包含健康检查和版本请求，且没有线程拒绝与任务完成 SLI，因此不能直接宣布用户 SLO 达标。

`990/1000`、目标 99% 的纯函数结果为 SLI 0.99、burn rate 约 1、剩余预算约 0；无有效事件时 SLI 与 burn rate 为 `None`。这不是一段时间窗的真实用户数据，目标只为算术实验。

## 关卡五：备份要写新目标，再读回记录

先将第一个终端显示的临时目录设为当前终端的 `LAB_DIR`，不能重新生成一个空目录冒充原数据。执行：

```sh
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  backup "$LAB_DIR/tasks.db" "$LAB_DIR/restored.db"
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  inspect "$LAB_DIR/restored.db"
```

备份成功打印 `PASS backup: integrity checked; new target only`。inspect 从独立备份库读到原任务 ID、`completed` 与 `HELLO`。再运行同一备份目标必须失败，目标内容不被覆盖；源不存在也应失败，不能创建一个空源库。

备份源只读，目标独占创建，十秒上限与完整性检查限制实验动作。它不是原子发布：目标写入时可见，要等命令成功再使用；不是加密存储或远端灾备，不能拿来替代 PostgreSQL 备份设计。

## 关卡六：恢复接管与清理是两个验收

在原服务终端 Ctrl+C，看到 `STOPPED: pending tasks remain recoverable`，确认它已退出。再运行：

```sh
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  serve --db "$LAB_DIR/restored.db" --port 8080 --capacity 2
```

从恢复服务读取原任务，并重复相同 key，得到原 ID 和结果。若用原库启动第二实例，文件锁应拒绝，不删除 `.lock` 文件绕过。停止期间正在有限等待的任务会保持 pending；自动测试还构造了遗留 running/pending，证明重启后逐步恢复，即使记录数大于新容量也不丢弃。

结束后停止恢复服务，核对两个进程均已退出。只删除自己创建的实验目录；失败数据先保留检查，不删除未知数据库或进程。磁盘上 `.lock` 文件可以存在，是否持锁取决于进程，不取决于文件名。

## 自动回归把正常与错误证据一起保存

已在本地执行的命令：

```sh
uv run --project code/service-ops-lab --frozen python -m unittest discover \
  -s code/service-ops-lab -p test_service.py
```

本地真实输出为 `Ran 13 tests ... OK`；限定项目的 pytest 输出为 `13 passed`（耗时随环境变化）。自动测试还覆盖慢速请求退出和小容量恢复大积压。自动测试断言 HTTP/备份内容，而不是只检查进程退出码。每次实验记录版本、目录、端口、目标数据、通过项与未验项，不保存敏感输入。

## 练习

1. 把客户端读取的版本预期改错，怎样确认失败没有留下旧监听端口？

<details><summary>提示</summary>

让断言失败，再执行测试清理；启动新实例应能使用自己的端口。不能杀所有 Python 进程处理占用。

</details>

2. 相同 key 返回 409 时，重试能否随机换一个 key？

<details><summary>提示</summary>

先核对它是不是同一业务动作；随机新 key 会丢失去重依据。内容变化应作为另一个明确操作，而不是隐藏冲突。

</details>

3. 将本实验迁移到真实 API/worker，先补哪三条防线？

<details><summary>提示</summary>

先确定身份和权限、共享状态与跨进程所有权、外部副作用的幂等和恢复；再设计真实 SLI、备份一致性和发布验证，不能把本地文件锁扩写成分布式锁。

</details>

## 延伸阅读

- [实验项目首页](index.md)
- [项目源码与运行说明](../README.md)
- [服务运维体系](../../../p11-service-operations/00-guide.md)
