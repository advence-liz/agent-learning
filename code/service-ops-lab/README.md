# 服务运维实验：用同一个项目验证交付、背压与恢复

**这个项目只用 Python 标准库，在回环 HTTP 服务和 SQLite 中练版本核对、任务幂等、有限并发、指标与备份恢复；它不是生产服务模板。** 运行依赖为零，测试使用锁定的 pytest，不调用模型、云资源或外部业务 API。

## 三分钟跑通第一关

需要 Python 3.12、uv，以及支持文件锁的 macOS 或 Linux。命令在知识库仓库根运行；临时目录和端口只用于自己的实验。

```sh
uv sync --project code/service-ops-lab --frozen
uv run --project code/service-ops-lab --frozen pytest -q \
  -c code/service-ops-lab/pyproject.toml code/service-ops-lab/test_service.py
LAB_DIR=$(mktemp -d)
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  serve --db "$LAB_DIR/tasks.db" --port 8080 --capacity 2
```

进程会打印 `LISTEN http://127.0.0.1:8080 version=lab-v1`。若端口被占用，改用 `--port 0` 并读取实际端口，不杀不认识的进程。在另一个终端请求：

```sh
curl --fail http://127.0.0.1:8080/version
curl --fail http://127.0.0.1:8080/health/ready
curl --fail http://127.0.0.1:8080/health/live
```

运行日志中的 URL 是本地地址，不是上线地址。完整六关见 [实验路径](docs/01-lab-path.md)，课程入口见 [项目首页](docs/index.md)。

## API 的返回值说明接受边界

| 接口 | 用途 | 边界 |
|---|---|---|
| `GET /version` | 返回构建版本 `lab-v1` | 版本不是业务健康 |
| `GET /health/live` | HTTP 进程可响应 | 不检测数据库和业务成功率 |
| `GET /health/ready` | 已启动 worker 且接受新任务 | 排空时返回 503；不等于 Kubernetes 探针已接入 |
| `POST /tasks` | JSON `{"key":"demo-1","payload":{"text":"hello","delay_ms":0}}` | 首次接受 202，重复同内容 200，同键不同内容 409 |
| `GET /tasks/1` | 读取持久任务状态与结果 | 未知任务 404，结果是文本转大写 |
| `GET /metrics` | HTTP 次数与耗时经典 histogram | 指标标签仅为结果分类，不含用户、键或原始输入 |

`delay_ms` 是 0–1000 的整数，只用来制造有限等待。`text` 最多 4096 字符，键最多 128 字符，请求体最多 64 KiB；未知字段、错误 Content-Length、重复 Content-Length 和 chunked body 均拒绝。HTTP 最多八个处理线程，单连接读写超时两秒；任务总未完成数由 `--capacity` 控制，包括执行中和等待中。

任务容量满返回 `503 {"accepted": false}`，没有创建任务，可用相同稳定键重试。数据库提交后即使客户端断开，任务仍可能已接受；客户端必须用同一键查询/重试，不能靠超时判断“没有副作用”。同键不同内容明确拒绝。

## 状态是持久的，队列是可以重建的

SQLite 存储 `pending → running → completed`。启动时把遗留 `running` 转回 `pending`，worker 按容量逐步载入遗留记录；即使遗留数量大于当前容量，也能持续处理。内存队列只是调度缓存，不是业务权威。

服务在数据库旁持有 Unix 文件锁，阻止同一数据库被第二个本项目实例并行使用。**这是单机、单进程实验，不是跨机器租约，也不是分布式 exactly-once。** 不要把数据库放在共享网络文件系统来推广这个锁协议。真实外部 API、对象上传和通知没有实现；文本转换可重复计算，生产副作用必须另设计幂等、检查点和补偿。

Ctrl+C 或 SIGTERM 后停止接受新任务、停止接收新连接，执行中的有限延迟任务会返回 `pending`，后续在同一数据库启动时恢复。处理线程有 socket 超时，停止时会关闭活跃 HTTP 连接，worker 和 listener 有退出上限；这会中断尚未完成的客户端响应，所以仍需稳定键核对任务是否已接受，没有无限排空承诺。`.lock` 文件可保留，它的存在不表示锁仍被持有，不需要手工删除。

## 备份只写全新实验目标

```sh
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  backup "$LAB_DIR/tasks.db" "$LAB_DIR/restored.db"
uv run --project code/service-ops-lab --frozen python code/service-ops-lab/service.py \
  inspect "$LAB_DIR/restored.db"
```

源连接只读，目标必须不存在且父目录已有；备份使用 SQLite backup API，校验 `integrity_check` 后刷盘，目标已有时失败而不覆盖。十秒备份上限通过进度回调控制。目标在写入期间可见，所以必须等命令成功后再读取或启动；这不是原子发布或加密备份，也没有目录持久化、版本保留与远端副本保证。不要把它用于真实生产库。

恢复不是“覆盖旧数据库”：停止原实验服务，再以新的 `restored.db` 启动，读回原任务与结果。停止恢复服务以后再决定删除自己创建的临时目录；失败时保留数据用于核对，不执行模糊的全目录清理。

## 指标和 SLO 的口径不要混用

HTTP 计数把 `<400`、4xx、5xx 分为成功、客户端错误和服务错误，包含健康与版本请求，`/metrics` 自身不计入。耗时 bucket 为 0.1、0.5、1 和 `+Inf` 秒，包含 count/sum。限线程拒绝发生在 Handler 之前，不进入这些指标，因此生产监控还需要入口层拒绝与任务完成指标。

这些不是完整用户 SLI。`slo(good, valid, objective)` 是纯函数：给定已经选定的有效事件数，计算 good/valid、预算燃烧率和剩余坏事件数，无流量时 `sli/burn_rate` 为 `None`。真实 SLO 还需明确事件窗口、有效请求、成功且足够快的条件与业务审批。

## 已验证与未验证

测试验证版本/探针/404、任务结果、重启幂等、容量拒绝、输入边界、指标不泄漏文本、SLO 零流量、停止线程、遗留恢复、备份读回、禁止覆盖及第二实例拒绝。测试进程使用随机端口和临时目录。

已在本地 Python 3.12 运行上述限定项目的命令：`11 passed in 1.17s`。CLI 链路实测返回 `completed / HELLO`，停止后打印 `STOPPED: pending tasks remain recoverable`，备份核对读回 `[[1, "completed", "HELLO"]]`。这些是本地虚构数据，不代表真实集群验收。

未验证：真实 Kubernetes/云部署、TLS/认证、跨区切流、共享卷、PostgreSQL PITR、生产容量、外部副作用与灾备 RPO/RTO。项目启动入口只绑定回环，不应暴露公网。
