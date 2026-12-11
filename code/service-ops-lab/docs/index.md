# 服务运维实战：六关贯穿同一个可恢复服务

> **一句话结论**：行业运维知识不能只停在工具清单；用一个虚构服务逐步提交版本、拒绝过载、观察指标、恢复记录与退出证据，才知道哪些防线真的执行了。

本项目使用 Python 标准库的回环 HTTP、单线程 worker 和 SQLite，既不调用模型，也不依赖云账户。它是 [服务运维体系](../../../p11-service-operations/00-guide.md) 的必修实战载体，而不是整套行业知识的边界。

## 先沿六关拿到证据，再回到行业机制

| 关卡 | 要交付的证据 | 对应机制 |
|---|---|---|
| 1 版本与健康 | 实际 HTTP 返回版本，就绪与存活有各自语义 | [发布](../../../p11-service-operations/02-delivery-release.md)、[运行](../../../p11-service-operations/03-runtime-capacity.md) |
| 2 幂等与拒绝 | 同键返回同任务，错内容 409 | [网络与身份](../../../p11-service-operations/05-network-auth.md)、[任务](../../../p11-service-operations/09-storage-jobs.md) |
| 3 有界承载 | 容量满明确拒绝且未接受任务 | [容量](../../../p11-service-operations/03-runtime-capacity.md) |
| 4 指标与 SLO | 能解释指标口径与无流量未知 | [观测](../../../p11-service-operations/06-observability.md) |
| 5 备份与读回 | 新目标校验并读回同一业务记录 | [恢复](../../../p11-service-operations/08-backup-recovery.md) |
| 6 重启与收尾 | 遗留任务恢复，进程退出、不覆盖原库 | [事故响应](../../../p11-service-operations/10-incident-response.md) |

完整命令、预期观察与失败出口见 [六关实验路径](01-lab-path.md)，源码与启动要求见 [项目 README](../README.md)，核心实现见 [service.py](../service.py)，自动回归见 [test_service.py](../test_service.py)。

## 准入与停止条件先写清楚

需要 Python 3.12、uv、macOS 或 Linux。数据只放自己新建的本地临时目录，端口只监听 `127.0.0.1`；不启动 Docker，不执行生产写操作，所有输入都用虚构文本。

遇到端口占用就换自己的端口，不杀未知进程；遇到数据库已被本项目实例锁定，先确认原进程并正常停止，不删除锁文件绕过。失败时保留恢复副本，不能覆盖原库制造成功。

## 实验通过不等于已经交付生产系统

本项目只有一个进程和一个 worker；文件锁不跨机器，SQLite 本地事务不能保护远端副作用。指标不包含入口层线程拒绝，也不等于完整业务 SLI。备份新文件在写入期间可见，只有成功结束后才能读取；文件权限不等于加密。

没有验证 Kubernetes、真实 TLS/认证、多区域、PostgreSQL PITR、外部通知或 RPO/RTO。完成实验后，将同样的验收方法迁移到自己的平台：先定义语义、再做正负例、最后清理，而不是把实验配置复制到生产。
