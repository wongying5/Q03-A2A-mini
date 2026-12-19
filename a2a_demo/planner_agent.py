"""Planner Agent —— 独立本地进程，通过真实 HTTP 把任务交接给 Analyst。

启动：python planner_agent.py --analyst-url http://127.0.0.1:8302 --people 18 --budget-limit 1100
流程：
  1. GET /.well-known/agent.json 发现 Analyst 能力（Agent Card）
  2. POST /tasks 发起预算核算请求
  3. 接收结果并输出明确结论，写入 demo_result.json

只依赖 Python 标准库，不调用任何外部模型或网络服务。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

from a2a_common import append_trace, log_line, now

HERE = os.path.dirname(os.path.abspath(__file__))
PLANNER_NAME = "PlannerAgent"


def http_json(method: str, url: str, payload: dict | None, log_dir: str, timeout: float = 8.0):
    """发起一次真实 HTTP 调用，并把请求与响应完整记入日志。"""
    body = None
    headers = {"Accept": "application/json", "User-Agent": "A2A-mini-Planner/1.0"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    append_trace(log_dir, {
        "direction": "request",
        "process": "Planner",
        "pid": os.getpid(),
        "peer": url,
        "method": method,
        "path": urllib.parse.urlparse(url).path,
        "headers": headers,
        "body": payload,
    })
    log_line(log_dir, "planner.log",
             f"[Planner pid={os.getpid()}] -> {method} {url}"
             + (f" body={json.dumps(payload, ensure_ascii=False)}" if payload else ""))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
            resp_headers = {"Content-Type": resp.headers.get("Content-Type"),
                            "Content-Length": resp.headers.get("Content-Length"),
                            "Server": resp.headers.get("Server")}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        status = e.code
        resp_headers = {"Content-Type": e.headers.get("Content-Type")}
    data = json.loads(raw)
    append_trace(log_dir, {
        "direction": "response",
        "process": "Planner",
        "pid": os.getpid(),
        "peer": url,
        "status": status,
        "headers": resp_headers,
        "body": data,
    })
    compact = json.dumps(data, ensure_ascii=False)
    if len(compact) > 240:
        compact = compact[:240] + " ...(完整响应见 logs/http_trace.jsonl)"
    log_line(log_dir, "planner.log",
             f"[Planner pid={os.getpid()}] <- HTTP {status} {compact}")
    return status, data


def conclude(result: dict) -> str:
    """Planner 依据 Analyst 结果给出明确结论。"""
    cost = result["cost"]
    limit = result["budget_limit"]
    people = result["people"]
    if result["within_budget"]:
        return (f"【结论：可执行】{people} 人活动成本 {cost:.0f} 元，"
                f"未超过预算上限 {limit:.0f} 元，结余 {result['remaining']:.0f} 元；"
                f"按 {result['formula']} 核算通过，可照原计划执行。")
    over = result["over_by"]
    max_people = int((limit - 800) // 20)
    return (f"【结论：不可执行 / 超支】{people} 人活动成本 {cost:.0f} 元，"
            f"超出 {limit:.0f} 元预算上限 {over:.0f} 元。建议三选一："
            f"① 人数控制在 {max_people} 人以内（成本 {800 + 20 * max_people:.0f} 元）；"
            f"② 预算上调至 {cost:.0f} 元；"
            f"③ 压缩固定成本或人均成本后重新核算。")


def main() -> int:
    ap = argparse.ArgumentParser(description="Planner Agent (A2A-mini)")
    ap.add_argument("--analyst-url", default="http://127.0.0.1:8302")
    ap.add_argument("--people", type=int, default=18)
    ap.add_argument("--budget-limit", type=float, default=1100)
    ap.add_argument("--log-dir", default=os.path.join(HERE, "logs"))
    ap.add_argument("--result-path", default=os.path.join(HERE, "demo_result.json"))
    args = ap.parse_args()

    os.makedirs(args.log_dir, exist_ok=True)
    log_line(args.log_dir, "planner.log",
             f"[Planner pid={os.getpid()}] 独立进程已启动，准备向 {args.analyst_url} 交接任务")

    # Step 1: 能力发现
    status, card = http_json("GET", args.analyst_url + "/.well-known/agent.json",
                             None, args.log_dir)
    if status != 200:
        log_line(args.log_dir, "planner.log", "[Planner] Agent Card 获取失败，终止")
        return 2
    skills = [s["id"] for s in card.get("skills", [])]
    log_line(args.log_dir, "planner.log",
             f"[Planner pid={os.getpid()}] 发现 Agent={card['name']} "
             f"protocol={card['protocol']} skills={skills} analyst_pid={card['runtime']['pid']}")
    if "budget_check" not in skills:
        log_line(args.log_dir, "planner.log", "[Planner] Analyst 不具备 budget_check 能力，终止")
        return 2

    # Step 2: 真实 HTTP 任务交接
    request_id = "req-" + uuid.uuid4().hex[:8]
    payload = {
        "task": "budget_check",
        "people": args.people,
        "budget_limit": args.budget_limit,
        "requester": PLANNER_NAME,
        "request_id": request_id,
    }
    status, result = http_json("POST", args.analyst_url + "/tasks", payload, args.log_dir)
    if status != 200 or "cost" not in result:
        log_line(args.log_dir, "planner.log", "[Planner] 任务执行失败，终止")
        return 3

    # Step 3: 结论
    conclusion = conclude(result)
    log_line(args.log_dir, "planner.log",
             f"[Planner pid={os.getpid()}] 收到 Analyst(pid={result['analyst']['pid']}) "
             f"结果，task_id={result['task_id']}")
    log_line(args.log_dir, "planner.log", f"[Planner pid={os.getpid()}] {conclusion}")

    out = {
        "protocol": "A2A-mini / A2A-inspired (simplified HTTP, not A2A SDK)",
        "generated_at": now(),
        "request": {"planner": PLANNER_NAME, "planner_pid": os.getpid(),
                    "request_id": request_id, "people": args.people,
                    "budget_limit": args.budget_limit},
        "analyst_card": {"name": card["name"], "url": card["url"],
                         "pid": card["runtime"]["pid"], "skills": skills},
        "analyst_result": result,
        "planner_conclusion": conclusion,
        "handoff": "Planner -> HTTP POST /tasks -> Analyst -> HTTP response -> Planner",
    }
    with open(args.result_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(conclusion, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
