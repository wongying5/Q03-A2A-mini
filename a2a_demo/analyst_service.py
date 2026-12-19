"""Analyst Agent —— 独立本地进程，暴露 Agent Card 与 HTTP 任务接口。

启动：python analyst_service.py --port 8302 --log-dir logs
接口：
  GET  /.well-known/agent.json   能力描述（Agent Card）
  GET  /health                  就绪检查
  POST /tasks                   任务接口，执行 budget_check

只依赖 Python 标准库；绑定 127.0.0.1，不访问任何外部网络/业务站点。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from a2a_common import append_trace, log_line, now, safe_headers

HERE = os.path.dirname(os.path.abspath(__file__))
CARD_PATH = os.path.join(HERE, "agent_card.json")


class AnalystHandler(BaseHTTPRequestHandler):
    server_version = "A2A-mini-Analyst/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # 交给结构化日志，不用默认的 stderr 输出
        log_line(self.server.log_dir, "analyst.log",
                 f"[Analyst pid={os.getpid()}] access: " + (fmt % args))

    def _card(self) -> dict:
        with open(CARD_PATH, "r", encoding="utf-8") as f:
            card = json.load(f)
        card["url"] = self.server.card_url
        card["runtime"] = {"pid": os.getpid(), "started_at": self.server.started_at}
        return card

    def _send_json(self, status: int, payload: dict, trace_event: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        append_trace(self.server.log_dir, {
            "direction": "response",
            "process": "Analyst",
            "pid": os.getpid(),
            "peer": self.client_address[0] + ":" + str(self.client_address[1]),
            "status": status,
            "body": payload,
            **(trace_event or {}),
        })

    def do_GET(self) -> None:
        append_trace(self.server.log_dir, {
            "direction": "request",
            "process": "Analyst",
            "pid": os.getpid(),
            "peer": self.client_address[0] + ":" + str(self.client_address[1]),
            "method": "GET",
            "path": self.path,
            "headers": safe_headers(self.headers),
        })
        if self.path == "/.well-known/agent.json":
            self._send_json(200, self._card(), {"event": "agent_card_served"})
        elif self.path == "/health":
            self._send_json(200, {
                "status": "ok",
                "process": "Analyst",
                "pid": os.getpid(),
                "protocol": "A2A-mini / A2A-inspired",
                "time": now(),
            }, {"event": "health_check"})
        elif self.path == "/shutdown":
            # 仅供演示脚本优雅停止服务：必须在新线程调用 shutdown，避免死锁
            self._send_json(200, {"status": "shutting_down", "pid": os.getpid()},
                            {"event": "graceful_shutdown"})
            log_line(self.server.log_dir, "analyst.log",
                     f"[Analyst pid={os.getpid()}] 收到 /shutdown，准备关闭")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self._send_json(404, {"error": "not_found", "path": self.path})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = {"_raw": raw.decode("utf-8", "replace")}
        append_trace(self.server.log_dir, {
            "direction": "request",
            "process": "Analyst",
            "pid": os.getpid(),
            "peer": self.client_address[0] + ":" + str(self.client_address[1]),
            "method": "POST",
            "path": self.path,
            "headers": safe_headers(self.headers),
            "body": payload,
        })
        if self.path != "/tasks":
            self._send_json(404, {"error": "not_found", "path": self.path})
            return
        result = self._handle_task(payload)
        self._send_json(result.pop("_status", 200), result, {"event": "task_executed"})

    def _handle_task(self, payload: dict) -> dict:
        task = payload.get("task")
        if task != "budget_check":
            return {"_status": 400, "error": "unsupported_task",
                    "message": "仅支持 task=budget_check", "supported": ["budget_check"]}
        try:
            people = int(payload["people"])
            budget_limit = float(payload["budget_limit"])
        except (KeyError, TypeError, ValueError):
            return {"_status": 400, "error": "bad_request",
                    "message": "需要 people(整数) 与 budget_limit(数值)"}
        if people < 1 or budget_limit < 0:
            return {"_status": 400, "error": "bad_request", "message": "参数取值不合法"}

        cost = 800 + 20 * people
        within = cost <= budget_limit
        result = {
            "task_id": "task-" + uuid.uuid4().hex[:8],
            "task": "budget_check",
            "analyst": {"name": "AnalystAgent", "pid": os.getpid()},
            "people": people,
            "budget_limit": budget_limit,
            "formula": "800 + 20 × 人数",
            "cost": cost,
            "within_budget": within,
            "over_by": max(0, cost - budget_limit),
            "remaining": budget_limit - cost,
            "computed_at": now(),
        }
        log_line(self.server.log_dir, "analyst.log",
                 f"[Analyst pid={os.getpid()}] 任务 {result['task_id']} 计算完成: "
                 f"人数={people} 成本={cost} 预算={budget_limit} 超预算={not within}")
        return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyst Agent (A2A-mini)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8302)
    ap.add_argument("--log-dir", default=os.path.join(HERE, "logs"))
    args = ap.parse_args()

    os.makedirs(args.log_dir, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), AnalystHandler)
    server.log_dir = args.log_dir
    server.card_url = f"http://{args.host}:{args.port}"
    server.started_at = now()
    log_line(args.log_dir, "analyst.log",
             f"[Analyst pid={os.getpid()}] 独立进程已启动，监听 http://{args.host}:{args.port}")
    log_line(args.log_dir, "analyst.log",
             f"[Analyst pid={os.getpid()}] Agent Card: /.well-known/agent.json | 任务接口: POST /tasks")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        log_line(args.log_dir, "analyst.log", f"[Analyst pid={os.getpid()}] 服务关闭")
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
