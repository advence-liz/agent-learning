# 最小运维实验：验证版本、拒绝错误与恢复记录，不冒充生产演练

> 本章不对应原站文章，是知识库的补充章节（独立原创）。

> **一句话结论**：一个有用的运维实验必须有正常路径、失败路径、恢复后的内容核对和资源清理；每项结果都要说明它没有证明什么。

你搭好了监控和备份，怎样知道它们不是“看起来存在”？先做一个不碰云、不调用模型的最小实验：起一个回环 HTTP 服务，读取版本与健康信号，拒绝未知路径，然后备份一条真实 SQLite 记录并在新库中读回。

这个实验不安装第三方依赖，也不启动 Docker。它只验证协议边界与恢复方法，不验证 Kubernetes、真实负载、TLS、账号隔离、PostgreSQL PITR 或跨区域容灾。

本章是标准库机制实验，不替代完整项目。必修的 [服务运维实验室](../code/service-ops-lab/docs/index.md) 把同一个 API 和 worker 贯穿幂等、容量拒绝、指标、备份与重启恢复；请完成 [六关实操](../code/service-ops-lab/docs/01-lab-path.md) 后再提交总验收。

## 请求证据与恢复证据各走自己的路径

```d2
direction: down
http: 本地 HTTP\n版本、就绪、未知路径
sqlite: 本地 SQLite\n写入虚构记录
backup: 备份 API\n新目标
read: 恢复后读回\n内容一致
http -> read: HTTP 正负例完成
sqlite -> backup: 一致性备份
backup -> read: 核对记录
```

HTTP 成功不能替数据库作证；数据库记录一致也不能证明用户访问路径正常。图的两条输入在验收时汇合，不表示它们共用一个事务。

## 用标准库跑一次无外部副作用的实验

需要 Python 3.12。把代码保存为自己的本地实验文件，运行 `python3 experiment.py`；所有数据放在临时新目录，HTTP 只监听 `127.0.0.1` 的随机端口。这里的版本和任务都是虚构样本，不是实际服务凭据或记录。

```python
import json
import sqlite3
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

VERSION = "fixture-v1"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/version":
            code, payload = 200, {"version": VERSION}
        elif self.path == "/ready":
            code, payload = 200, {"ready": True}
        else:
            code, payload = 404, {"error": "not_found"}
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
thread = Thread(target=server.serve_forever, daemon=True)
thread.start()
base = f"http://127.0.0.1:{server.server_port}"
try:
    with urlopen(base + "/version", timeout=2) as response:
        assert json.load(response) == {"version": VERSION}
    with urlopen(base + "/ready", timeout=2) as response:
        assert json.load(response) == {"ready": True}
    try:
        urlopen(base + "/missing", timeout=2)
        raise AssertionError("unknown path must fail")
    except HTTPError as error:
        assert error.code == 404
        error.close()
    print("PASS HTTP: version, readiness, unknown-path refusal")

    with tempfile.TemporaryDirectory(prefix="ops-lab-") as directory:
        source = sqlite3.connect(Path(directory) / "source.db")
        restored = sqlite3.connect(Path(directory) / "restored.db")
        try:
            source.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY, result TEXT)")
            source.execute("INSERT INTO tasks VALUES (?, ?)", (1, "report-ready"))
            source.commit()
            source.backup(restored)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert restored.execute("SELECT id, result FROM tasks").fetchall() == [(1, "report-ready")]
            print("PASS SQLite: backup, integrity, restored business record")
        finally:
            restored.close()
            source.close()
finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)
    assert not thread.is_alive()
print("PASS cleanup: local server stopped and temporary databases removed")
```

这段代码在本地隔离环境实际运行的输出：

```text
PASS HTTP: version, readiness, unknown-path refusal
PASS SQLite: backup, integrity, restored business record
PASS cleanup: local server stopped and temporary databases removed
```

就绪端点故意返回固定值，只用于 HTTP 协议实验；真实服务要根据自己的接流量条件实现，不能把它复制到生产然后宣称健康检查完毕。恢复目标是本次创建的新库，没有覆盖已有数据。

## 再给实验增加一个真正失败的业务条件

把恢复记录的预期值改成错误值，确认内容断言确实失败，再改回。它证明验收能发现错误，不证明所有恢复场景都被覆盖；不能删掉断言或捕获错误后继续打印 PASS。

用测试执行器给整个子进程设置 wall-clock 超时；HTTP 的请求超时不能限制所有数据库动作。测试本身也要清理端口和临时文件，失败路径不能把后台线程留给下一次运行。

## 生产验收用矩阵记录，不把空格填成绿色

| 项目 | 正常例 | 失败 / 边界例 | 本实验等级 |
|---|---|---|---|
| 版本 | 实际请求返回预期版本 | 请求到旧版本应发现不一致 | 本地 HTTP 实测 |
| 就绪 | 返回允许接流量 | 依赖故障、排空期间应撤流量 | 只验证固定端点，真实条件未验 |
| 协议 | 合法路径返回正确 JSON | 未知路径 404 | 本地实测 |
| 数据 | 恢复后读回原记录 | 错误内容必须触发断言 | 本地 SQLite 实测 |
| 灾备 | 独立备份可恢复 | WAL 缺口、对象缺失、权限丢失 | 未验 |
| 发布 | 实际版本与 Git 期望一致 | 错镜像、错配置、控制器回写 | 未验 |
| 权限 | 授权身份可以读写 | 非授权身份必须被拒绝 | 未验 |
| 清理 | 本次进程与目录退出 | 失败后也不留资源 | 本地实测 |

对真实服务，矩阵里再加入正常任务、重复投递、任务取消、外部超时、旧新版本兼容、对象缺失、限流、无流量告警和一次隔离恢复。每项指定环境、版本、时间、负责人、证据位置和未验原因。不要为了填全矩阵去自动调用收费模型或生产写 API。

## 内容正确和环境可用要分开验证

官方文档核对说明机制语义；配置 lint 说明结构合法；本地测试说明特定输入能工作；真实 runner 说明该环境执行了命令；生产探针说明该时间窗走通了用户路径。证据等级不能向上冒用。

运维自动化适合执行只读调查、比较版本、检查配置与整理结果。涉及发布、数据库迁移、清理卷、改权限、重试副作用时，先确认目标与授权；“工具返回成功”只代表那一个动作，不代表整条链路完成。

## 常见坑

- 用相同数据库连接读源记录冒充恢复核对。恢复必须从独立目标读回。
- 把日志里“started”当作 HTTP 可访问。实际请求要有超时、状态码和内容断言。
- 失败后不清理，下一次测试命中旧端口或旧数据。资源归属要明确，不能删除不认识的进程。

## 练习

1. 修改版本预期，确认实验失败后临时数据库与 HTTP 服务仍被清理。

<details><summary>提示</summary>

断言应位于 `try` 内，让 `finally` 仍执行。退出码必须非零，不能只打印错误继续给出 PASS。

</details>

2. 把“备份存在”升级为“恢复可用”，列出真实 PostgreSQL / 对象服务还需验证的内容。

<details><summary>提示</summary>

包括一致恢复点、角色与权限、加密密钥、对象哈希、原业务记录、恢复耗时和新环境写入者；SQLite 成功不能替代它们。

</details>

## 延伸阅读

- [备份与恢复](08-backup-recovery.md)、[事故响应](10-incident-response.md)：把实验扩展到服务验收。
- [服务地图](01-service-map.md)：先确定哪些边界还没验证。
- [PostgreSQL 恢复工具](https://www.postgresql.org/docs/16/app-pgrestore.html)：逻辑恢复与错误处理。
