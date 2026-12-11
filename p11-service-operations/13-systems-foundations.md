# 系统基础：先找到资源与协议边界，再决定用哪种运行平台

> 本章不对应原站文章，是知识库的补充章节（独立原创）。

> **一句话结论**：运维的底层单位是进程、文件描述符、资源和协议连接；VM、容器与托管平台改变的是责任边界，不会消除这些限制。

一个接口突然变慢，CPU 只有三成，你会直接扩容吗？它可能没有计算能力的问题，而是文件描述符耗尽、磁盘没有可用 inode，或者连接卡在 TLS 与下游等待。只看一个资源百分比，会把不同故障都解释成“机器不够大”。

系统像一个营业场所：进程是工作人员，描述符是当前拿着的门票，资源预算是场地容量。类比不能推导实际上限，操作系统和运行平台才决定谁能打开多少连接、占用多少内存。

## 进程状态、连接和业务结果需要分别取证

```d2
direction: down
request: 用户请求
protocol: DNS、TCP、TLS与代理
process: 应用进程与文件描述符
resources: CPU、内存、磁盘与inode
result: 业务结果与持久状态
request -> protocol: 建立通路
protocol -> process: 分配连接与处理
process -> resources: 消耗受限资源
process -> result: 执行业务
```

图中的资源路径和结果路径并列：资源未超限不证明业务正确，进程存活也不证明请求被处理。

进程有 PID、父子关系和退出状态。启动器、服务管理器或容器运行时负责生命周期，应用负责自己的停止协议。SIGTERM 允许程序处理，SIGKILL 无法被捕获、阻塞或忽略；强制终止不撤销已写数据和远端副作用。API 应排空请求，worker 应停止领取并保存可重入状态，不能把终止信号当作事务回滚。

文件描述符（FD）是进程引用打开文件、管道、socket 等对象的编号。连接池、日志文件和子进程都可能消耗它；达到限制时，新连接或文件打开可能失败，而已有连接仍在运行。观察数量增长时还要结合流量、关闭行为和错误原因，不把短时高数量直接诊断成泄漏。

## 资源使用要看分母、时间窗和所属边界

| 信号 | 实际要核对 | 不能直接推出 |
|---|---|---|
| CPU | 请求量、节流、运行队列与统计时间窗 | CPU 不高所以没有排队 |
| 内存 | 常驻内存、堆、缓存、容器限额与节点压力 | OOM 一定是应用泄漏 |
| 磁盘空间 | 数据所在文件系统、日志和临时文件 | 目录看起来小就不会满 |
| inode | 文件数量与文件系统剩余额度 | 剩余字节多就能创建文件 |
| FD / socket | 进程限制、连接状态、池等待与关闭 | socket 已连接所以业务可用 |

Linux cgroup 约束一组进程的资源，子组不能放宽祖先限制。`cpu.max` 的配额限制单位时间内可用 CPU，节流可能让尾延迟上升；`memory.max` 到达后回收失败可触发组内 OOM。宿主机剩余资源不能证明容器还有额度，容器自己的限制也不能证明节点能容纳所有副本。

以下是 **Linux 只读诊断示例，未对生产主机执行**；先核对自己的 PID 和数据路径，不把全机进程或连接信息直接公开：

```sh
ps -p "$PID" -o pid,ppid,stat,%cpu,%mem
ss -lnt
ss -s
df -h "$DATA_PATH"
df -i "$DATA_PATH"
```

`ps` 是快照，其 `%cpu` 通常是累计 CPU 时间与进程运行时间的比例，不是瞬时采样。`df` 描述路径所在文件系统，不是该目录自身占用了多少。GNU/Linux 的 `ss`、`/proc` 和选项不能原样假设在 macOS 或 Windows 可用；换平台先查本机帮助和相应诊断工具。

## 一条请求要穿过地址、连接、身份与路由

DNS 回答地址，不保证地址上的端口可达；TCP 建立连接，不证明 TLS 证书与主机名正确；TLS 成功，不证明反向代理选中了正确后端。到了应用后，还要验证身份、授权、超时和业务内容。

浏览器看到 502 时，应找产生该状态的入口层，再关联后端就绪端点、端口和时间窗。不要默认关闭证书校验，也不要把多个网络层的独立重试叠加成无限请求。详细协议与身份边界见 [网络与身份](05-network-auth.md)。

## 平台选择是责任分配，不是先进程度排名

| 平台 | 适合的约束 | 仍由使用者承担 |
|---|---|---|
| VM + systemd | 长期运行、明确主机边界与稳定依赖 | 系统更新、资源、服务退出与恢复 |
| 容器 | 可重复运行环境、镜像交付 | 宿主机与容器限制、卷和秘密生命周期 |
| Kubernetes | 多工作负载调度、声明式协调与扩缩容 | 控制器参数、容量、业务幂等和数据恢复 |
| Serverless / 托管计算 | 接受平台执行时限与事件模型的任务 | 并发、冷启动、连接、重复事件与外部状态 |

不要因为产品有两个服务就默认引入集群，也不要因为使用托管计算就省略容量规划。选择前核对运行时间、连接模型、状态归属、更新频率和团队运维能力；流式响应与长任务尤其需要核对平台限制。

使用 systemd 的 Linux 主机可只读查询：`systemctl show "$UNIT" --property=MainPID,ActiveState,SubState`。管理器的 active 状态仍不替代业务探针；这个命令不是跨平台 API。

## 用自身描述符验证最小生命周期

以下 Python 标准库实验只创建本进程的管道，没有连接网络或读取其他进程信息；在本地实际运行，不证明生产 FD 上限合理：

```python
import errno
import os
import stat

reader, writer = os.pipe()
try:
    assert stat.S_ISFIFO(os.fstat(reader).st_mode)
    assert stat.S_ISFIFO(os.fstat(writer).st_mode)
    print("PASS own descriptors: two pipe ends are open")
finally:
    os.close(reader)
    os.close(writer)
for descriptor in (reader, writer):
    try:
        os.fstat(descriptor)
        raise AssertionError("descriptor must be closed")
    except OSError as error:
        assert error.errno == errno.EBADF
print("PASS cleanup: both descriptors are closed")
```

实际输出：

```text
PASS own descriptors: two pipe ends are open
PASS cleanup: both descriptors are closed
```

Linux 的 `/proc/self/fd` 还能观察当前进程的 FD，但枚举本身可能短暂打开描述符，数量随程序行为变化；不能把固定数量写成跨平台预期。测试泄漏要比较重复操作后的稳定趋势，并始终关闭自己创建的对象。

## 常见坑

- 用宿主机总内存证明容器不会 OOM，或用进程平均 CPU 排除瞬时节流。
- 只看磁盘字节，忽略 inode、日志增长和文件系统归属。
- 把服务 active、TCP 已连通或容器 Running 当作用户路径通过。

## 练习

1. CPU 平均使用低，但请求尾延迟增加，列出三种能被证据推翻的假设。

<details><summary>提示</summary>

比较 CPU 节流、连接池等待与下游延迟。使用同一时间窗、版本和流量，不靠单个快照裁决。

</details>

2. 文件数量稳定增长、请求量已恢复，怎样区分 FD 泄漏与磁盘 inode 消耗？

<details><summary>提示</summary>

FD 是进程打开对象的引用，inode 是文件系统对象额度。分别观察进程描述符与路径所在文件系统，不把两者数量混用。

</details>

3. 为一个需处理长任务的服务选择 VM、容器编排或托管计算。

<details><summary>提示</summary>

列出时限、取消、状态恢复、扩缩容和团队能力，说明哪个假设变化会让你改选。回到运维主线，平台必须保护执行状态，而不只是能启动程序。

</details>

## 延伸阅读

- [Linux signal](https://www.man7.org/linux/man-pages/man7/signal.7.html)、[ps](https://www.man7.org/linux/man-pages/man1/procps.1.html)、[ss](https://www.man7.org/linux/man-pages/man8/ss.8.html)。
- [GNU df](https://www.gnu.org/software/coreutils/manual/html_node/df-invocation.html)、[Linux cgroup v2](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)。
- [Python os](https://docs.python.org/3/library/os.html)、[systemctl](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html)。
- [运行承载与容量](03-runtime-capacity.md)：从进程资源走到多副本交接。
