# 网络通路与身份验证要逐层证明，不能只看端点能连通

> 本章不对应原站文章，是知识库的补充章节（独立原创）

> **一句话结论**：请求能到达进程、身份被可信验证、操作获得授权，是三个不同条件；排障要沿 DNS、TLS、流量路由和应用边界查证，不能用放宽权限解决未知故障。

虚构的 `task-api` 在 Pod 内测试成功，从浏览器调用却返回 502；换一个账号又变成 403。你可能会问：到底是网络坏了，还是令牌坏了？先分层，502 并不天然意味着应用崩溃，403 也可能来自入口层而非业务代码。

把请求想成寄送包裹：DNS 是地址册，TLS 是确认收件窗口的身份，路由是配送路径，授权是决定能否取货。类比的边界是，TLS 证明服务器身份，不自动证明客户端拥有业务权限。

## 沿请求路径找第一个缺证据的环节

```d2
direction: down
client: 客户端与 DNS
edge: TLS 与负载均衡
route: Ingress 路由
service: Service 与就绪端点
pod: task-api 实例
policy: 身份与业务授权
client -> edge: 解析与连接
edge -> route: 按主机及路径转发
route -> service: 选择后端
service -> pod: 到可用端点
pod -> policy: 验证请求边界
```

图中的流向是一个通用路径，不承诺所有平台都有 Ingress；网关、服务网格或外部代理可能插入额外层。

先确定环境、区域、主机、路径、协议和时间窗，再核对 DNS 解析、证书主机名与有效期、负载均衡监听、路由规则、Service 端口和 EndpointSlice。某实例健康不代表路由指向它；readiness 撤流量不保证所有长连接立即结束。

入口、应用和依赖各自都要有超时，并让总预算可计算。重试只用于明确可重试的故障，带退避、次数和并发上限；写请求必须先有幂等契约。否则一次短暂网络抖动会被每层重试相乘，变成数据库和队列洪峰。

以下是**只读诊断示例，未对真实集群执行**。上下文和 namespace 为虚构占位值，先核对权限与实际名称；没有对象或权限时记录缺失，不自行开放公网：

```sh
CTX='lab-context'
NS='ops-lab'
kubectl --context "$CTX" -n "$NS" get ingress,service
kubectl --context "$CTX" -n "$NS" get endpointslices \
  -l kubernetes.io/service-name=task-api
kubectl --context "$CTX" -n "$NS" get pods -l app=task-api -o wide
kubectl --context "$CTX" -n "$NS" get networkpolicy
```

有 NetworkPolicy 对象不等于网络插件已经执行它；没有对象也不证明网络完全开放。TLS 检查不能默认加跳过证书验证的选项。读取日志时关联请求 ID 和入口状态，避免把完整 Authorization 或 cookie 打出来。

## API 身份不能混用 ID Token 和 Access Token

OpenID Connect（OIDC）描述登录结果，ID Token 主要供客户端验证认证结果，不是天然的 API 通行证。API 使用 Access Token 时，必须按发行方协议和资源服务器要求验证；有些是 JWT，有些是需要 introspection 的不透明令牌，不能统一假设本地解码即可。

JWT 的负载可解码不等于可信。验证签名、允许算法、发行者 `iss`、目标受众 `aud`、有效时间等；OIDC 登录客户端还要核对相应请求的 nonce，不能拿 API 令牌随便替代登录结果。Discovery 的 issuer、预设发行者和 token 的 `iss` 必须精确匹配；密钥应来自受信任的 HTTPS `jwks_uri`，不按未受信任 token 指定的地址任意取钥匙。

未知 `kid` 可以触发受限的密钥刷新，但需缓存、超时和请求上限，防止每个坏令牌都放大网络请求。轮换时新旧公钥有合理重叠期，不写“固定保留几天”这种没有发行方契约的规则。

网关可注入已验证的身份上下文，但服务只在可信边界内接受它：外部同名 header 必须由入口清除或覆盖，服务还应限制直接访问路径。即使身份可信，订单、项目、租户和对象权限仍由业务授权决定。不要按邮箱或显示名自动绑定高权限身份。

## Webhook 签名保护原始字节，幂等保护重复投递

Webhook 是机器对机器的入口，不是“知道 URL 就可信”。以 HMAC-SHA256 协议为例，签名应对**原始请求体字节**计算，并按提供方约定读取签名 header，用恒定时间比较后再处理。解析后重新序列化 JSON，会改变空格、键顺序或编码，破坏验签依据；也不能把某个平台的 header 名当通用标准。

验签通过仍可能是合法请求的重放。若协议提供签名时间，验证允许窗口；记录投递 ID 和处理结果，以唯一约束保证多实例竞争时不会重复产生效果。时间校验不能替代幂等，单机内存集合也不能在重启或横向扩容后保护重复投递。

接收端尽快校验并持久化，然后按提供方超时契约返回响应，后续任务交给有限并发 worker。业务写入与幂等记录要有一致性安排；失败重试不能先标成功再丢任务。IP 白名单可作为补充控制，但不替代签名、授权和重放防护。

## 网络与权限变更也要保留回退边界

先修最窄的一层：DNS 错误不靠改 token，token 无效不靠放开 NetworkPolicy，后端无就绪端点不靠扩大公网入口。变更要明确目标、审批、有效期、回退路径和成功探针；涉及共享规则时先确认其他服务影响。

回到开头，502 查入口到后端的第一段断点，403 查是谁拒绝、身份与授权是哪一步失败。回到 Agent 主线，工具可达和工具可用不是一回事；可信身份与超时预算共同限定执行边界。

## 常见坑

1. 只测 Pod 内可达，忽略主机、TLS、Ingress 路径和就绪端点的差异。
2. 把解码 JWT 当验签，把 ID Token 当 API Access Token，或信任任意外来身份 header。
3. 用 JSON 重构后的内容验 webhook，验签通过后又没有持久幂等防重复效果。

## 练习

1. 浏览器 502，但应用没有请求日志，下一步应在哪里取证？

<details><summary>提示</summary>

核对时间窗、入口日志和路由后端，再看就绪端点及端口。先证明请求到了哪层，不把“没日志”直接写成应用未启动。

</details>

2. 新 `kid` 出现时全部请求都刷新 JWKS，如何避免密钥服务被放大请求压垮？

<details><summary>提示</summary>

限制并发刷新与频率，设置超时并共享缓存；信任来源固定，验证算法白名单。失败不能变成放行未验证令牌。

</details>

3. 两个 worker 同时接到同一投递 ID，如何只写一次订单结果？

<details><summary>提示</summary>

用持久唯一约束或事务竞争，而不是进程锁；记录重试状态与最终结果，明确业务写入和幂等记录的一致性边界。

</details>

## 延伸阅读

- [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html)
- [OpenID Connect Discovery](https://openid.net/specs/openid-connect-discovery-1_0.html)
- [Webhook 投递签名验证示例](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
