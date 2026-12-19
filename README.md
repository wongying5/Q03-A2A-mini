# Q03 — A2A-mini：两个 Agent 通过网络交接任务

> **A2A-mini / A2A-inspired**：简化 HTTP 交接，非官方 A2A SDK，不声称完全符合 A2A 标准。

Planner Agent 与 Analyst Agent 是两个独立的本地 Python 进程，通过真实 HTTP 完成一次任务交接：
Planner 先读取 Analyst 的 Agent Card，再发起「18 人 / 预算上限 1,100 元」的预算核算任务，
Analyst 按 `800 + 20 × 人数` 计算并返回成本与是否超预算，Planner 给出最终结论。

**结论：成本 1,160 元，超出预算 60 元，不可执行**（建议人数≤15 人 / 预算调至 1,160 元 / 压缩成本）。

## 一键演示

```bash
cd a2a_demo
python start_demo.py
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `a2a_demo/README.md` | 运行命令、Agent/模型/工具、结果验证方式、依赖与提交说明 |
| `a2a_demo/analyst_service.py` | Analyst 独立进程：Agent Card + HTTP 任务接口 |
| `a2a_demo/planner_agent.py` | Planner 独立进程：能力发现 + HTTP 交接 + 结论 |
| `a2a_demo/agent_card.json` | 能力描述文件 |
| `a2a_demo/demo_result.json` | 可查看的结果文件 |
| `a2a_demo/logs/http_trace.jsonl` | 真实请求/响应日志（双进程交接证据） |
| `a2a_demo/evidence/demo_terminal.png` | 演示证据（终端截图） |
| `a2a_demo/evidence/demo.html` | 本地单页演示 |
| `a2a_demo/问题说明.md` | 遇到并处理的问题 |

仅使用 Python 3.10+ 标准库（Pillow 仅用于把真实输出渲染成截图），无外部模型、无 API Key、不访问任何业务网站。
