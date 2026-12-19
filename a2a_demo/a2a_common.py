"""A2A-mini 公共工具：时间戳、日志落盘、HTTP 调用记录。

仅使用 Python 标准库。两个独立进程（Planner / Analyst）都引用本模块，
但各自写入自己的 .log 文件，并共同追加到 http_trace.jsonl（每行一条完整 JSON）。
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone

TRACE_LOCK = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def log_line(log_dir: str, filename: str, text: str) -> None:
    """追加一行到日志文件，同时打印到 stdout（真实运行输出）。"""
    os.makedirs(log_dir, exist_ok=True)
    line = f"[{now()}] {text}"
    with open(os.path.join(log_dir, filename), "a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
    print(line, flush=True)


def append_trace(log_dir: str, record: dict) -> None:
    """结构化记录一次真实的 HTTP 请求或响应（单行 JSON，追加写）。"""
    os.makedirs(log_dir, exist_ok=True)
    record = {"ts": now(), **record}
    line = json.dumps(record, ensure_ascii=False)
    with TRACE_LOCK:
        with open(os.path.join(log_dir, "http_trace.jsonl"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
        # 结构化明细只落盘（trace.log / http_trace.jsonl），不打印到演示控制台
        with open(os.path.join(log_dir, "trace.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()


def safe_headers(headers) -> dict:
    """把 http.client / http.server 的 headers 转成可序列化字典（去掉无关项）。"""
    try:
        items = headers.items()
    except AttributeError:
        items = headers
    keep = {"Content-Type", "Content-Length", "Host", "User-Agent", "Accept", "Server", "Date"}
    return {k: v for k, v in items if k in keep}
