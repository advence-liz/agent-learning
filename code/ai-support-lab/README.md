# AI 客服实战

这是一个可单独复制运行的电商售后实验：**LangChain.js 组织检索与模型调用；Vercel AI SDK 管理流式界面；服务端和数据库决定权限与写入。**

```bash
npm ci
npm run dev
```

需要 Node.js 24+。打开 <http://localhost:3000>，选择小林。首次安装依赖需要网络；默认推理、数据和评测不访问外部服务。不要输入真实订单、客户资料或密钥。

- [课前：跑三个客服场景](docs/00-prework.md)
- [课上：跟着请求读源码](docs/01-code-walkthrough.md)
- [实验：看系统怎样失败和恢复](docs/02-failure-lab.md)
- [面试：从业务指标讲到容量与灰度](docs/03-system-design.md)

```bash
npm test
npm run eval
npm run lint
npm run typecheck
npm run build
npm start
```

默认 SQLite 路径是 `.data/support.db`，可以通过 `SUPPORT_DB_PATH` 指定另一个文件。演示账号可自由切换，不是真实登录。可选真实模型：在当前 shell 设置 `SUPPORT_OPENAI_MODEL`（你有访问权限的模型名称）和 `OPENAI_API_KEY`，再启动；问题和政策材料会发送给模型服务。不要把 API Key 写进项目。此项目的 GitHub Pages 入口只发布讲义，不运行 Next.js API 或 SQLite。
