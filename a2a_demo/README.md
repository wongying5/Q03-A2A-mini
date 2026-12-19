# Q03 A2A-mini：两个 Agent 通过网络交接任务

> **协议标注：A2A-mini / A2A-inspired（简化 HTTP 交接，非官方 A2A SDK，不声称完全符合 A2A 标准）。**
> 重点是**两个独立本地进程通过真实 HTTP 完成一次任务交接**，没有用函数调用代替网络调用。

Planner Agent 先通过 `GET /.well-known/agent.json` 发现 Analyst 的能力，再用 `POST /tasks`
把「18 人、预算上限 1,100 元」的预算核算任务交给独立运行的 Analyst，接收结果并给出明确结论。
成本公式 `800 + 20 × 人数`，18 人成本 1160 元，**超预算 60 元**。

---

## 1. 运行命令（演示入口）

```bash
cd a2a_demo
python start_demo.py
```

一键脚本会依次：清空上一轮日志 → 启动 Analyst 独立进程 → 轮询 `/health` 就绪 →
启动 Planner 独立进程完成真实 HTTP 交接 → 优雅关闭 Analyst → 生成结果文件、终端截图与本地单页。

自定义参数（可重复演示）：

```bash
python start_demo.py --port 8303 --people 18 --budget-limit 1100
```

按 README 分别启动两个进程（等价方式）：

```bash
# 终端 1
python analyst_service.py --port 8302 --log-dir logs
# 终端 2
python planner_agent.py --analyst-url http://127.0.0.1:8302 --people 18 --budget-limit 1100 --log-dir logs
```

打开本地单页演示：浏览器直接打开 `evidence/demo.html`（自包含，无需起服务）。

## 2. 使用的 Agent / 模型 / 工具

| 项 | 内容 |
| --- | --- |
| Agent | `PlannerAgent`（发起方/决策）、`AnalystAgent`（能力提供方/核算） |
| 能力描述 | `agent_card.json`，HTTP 端点 `/.well-known/agent.json`（A2A Agent Card 风格，非官方 SDK） |
| 交接协议 | 简化 HTTP + JSON：`GET /health`、`GET /.well-known/agent.json`、`POST /tasks`、`GET /shutdown` |
| 模型 | **不使用任何外部模型/LLM/API Key**，纯确定性规则计算 `800 + 20 × 人数` |
| 服务实现 | Python 3.10+ 标准库 `http.server`（ThreadingHTTPServer） |
| 客户端 | Python 标准库 `urllib.request` |
| 进程编排 | Python 标准库 `subprocess`、`threading`、`time` |
| 证据渲染 | **Pillow**（唯一额外依赖，仅用于把真实控制台输出渲染成 `evidence/demo_terminal.png`；核心两个服务不依赖它） |
| 网络范围 | 仅绑定 `127.0.0.1` 本地回环；不访问报名、支付、业务网站或任何外部服务 |

## 3. 结果如何验证

1. **看结论**：控制台 / `demo_result.json` 的 `planner_conclusion` 字段 ——
   「不可执行 / 超支：18 人成本 1160 元，超出 1100 元预算 60 元；建议：人数≤15 人 / 预算调至 1160 元 / 压缩成本」。
2. **看真实交接**：`logs/http_trace.jsonl` 逐行记录每次真实 HTTP 请求/响应，
   含 `direction`、`process`、`pid`、`method`、`path`、`status`、完整 `body`；
   Planner 与 Analyst 的 PID 不同，且同一 `request_id` 在两侧成对出现。
3. **看进程日志**：`logs/analyst.log`（含启动、Agent Card 访问、任务计算、关闭）、
   `logs/planner.log`（含 GET 发现能力、POST 交接、HTTP 200、最终结论）。
4. **看演示证据**：`evidence/demo_terminal.png`（真实终端输出截图）、
   `evidence/console_output.txt`（完整真实输出）、`evidence/demo.html`（结论 + trace 表格 + 输出）。
5. **复跑验证**：再次执行 `python start_demo.py`，端口占用时用 `--port` 指定其它端口；
   脚本以 `/health` 轮询解决启动竞态，以 `/shutdown` 优雅退出，可无限次重复演示。

## 4. 文件清单

```
a2a_demo/
├── agent_card.json          # 能力描述文件（Agent Card）
├── analyst_service.py       # Analyst 独立进程：HTTP 服务 + Agent Card + /tasks
├── planner_agent.py         # Planner 独立进程：能力发现 + HTTP 交接 + 结论
├── a2a_common.py            # 公共日志/时间戳/trace 工具
├── start_demo.py            # 演示入口（python start_demo.py）
├── make_evidence.py         # 由真实输出生成截图与单页
├── demo_result.json         # 可查看的结果文件
├── logs/
│   ├── analyst.log          # Analyst 进程日志
│   ├── planner.log          # Planner 进程日志
│   ├── trace.log            # 结构化 trace 明细（不打印到控制台）
│   └── http_trace.jsonl     # 真实请求/响应日志（交接证据）
└── evidence/
    ├── console_output.txt   # 两个服务进程的完整真实输出
    ├── demo_full_console.txt # 一键演示的完整控制台输出（含各阶段横幅）
    ├── demo_terminal.png    # 演示证据：终端截图
    └── demo.html            # 本地单页演示
```

## 5. 遇到的问题与处理

见 [问题说明.md](./问题说明.md)（2–3 句话）。

## 6. 提交方式

- 压缩包提交：将本题成果压缩，命名 `Q03_姓名`，邮件主题同名，发送至 `Andrew-Olia@outlook.com`。
  本目录中未包含任何 API Key、密码或 Cookie。
- GitHub 仓库提交（加分）：将 `a2a_demo` 与 README 推到自建仓库后，把仓库链接发至同一邮箱。
