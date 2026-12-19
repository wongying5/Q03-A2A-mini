"""演示入口：python start_demo.py

一键完成：
  1. 清空上一轮日志/证据（保证本轮证据对应本次真实执行）
  2. 启动 Analyst 独立进程
  3. 轮询 /health 直到就绪
  4. 启动 Planner 独立进程，完成真实 HTTP 任务交接
  5. 关闭 Analyst，生成结果文件、终端截图与本地单页演示

两个服务均为独立 Python 进程，通过 127.0.0.1 上的真实 HTTP 通信。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
EVIDENCE_DIR = os.path.join(HERE, "evidence")
CONSOLE_TXT = os.path.join(EVIDENCE_DIR, "console_output.txt")


def banner(text: str) -> None:
    print("\n" + "=" * 78)
    print(text)
    print("=" * 78, flush=True)


def tee(proc: subprocess.Popen, tag: str) -> None:
    """把子进程 stdout 同时输出到当前控制台和证据文件。"""
    with open(CONSOLE_TXT, "a", encoding="utf-8") as f:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip()
            print(line, flush=True)
            f.write(line + "\n")
            f.flush()


def reset_outputs() -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    for name in ["analyst.log", "planner.log", "trace.log", "http_trace.jsonl"]:
        with open(os.path.join(LOG_DIR, name), "w", encoding="utf-8"):
            pass
    with open(CONSOLE_TXT, "w", encoding="utf-8") as f:
        f.write("Q03 A2A-mini 演示 · 真实控制台输出\n")


def wait_ready(url: str, timeout: float = 12.0) -> dict:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/health", timeout=1.5) as r:
                data = json.loads(r.read().decode("utf-8"))
            if data.get("status") == "ok":
                return data
        except Exception as e:  # 连接尚未建立 / 端口未监听
            last_error = f"{type(e).__name__}: {e}"
            time.sleep(0.2)
    raise RuntimeError(f"Analyst 就绪等待超时，最后一次错误：{last_error}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Q03 A2A-mini 一键演示")
    ap.add_argument("--port", type=int, default=8302)
    ap.add_argument("--people", type=int, default=18)
    ap.add_argument("--budget-limit", type=float, default=1100)
    args = ap.parse_args()

    url = f"http://127.0.0.1:{args.port}"
    reset_outputs()
    banner("Q03  A2A-mini：两个 Agent 通过网络交接任务（真实执行）")
    print(f"Python: {sys.version.split()[0]} | 工作目录: {HERE}")
    print(f"Analyst URL: {url} | 场景: {args.people} 人 / 预算上限 {args.budget_limit:.0f} 元")

    banner("[1/4] 启动 Analyst 独立进程")
    analyst = subprocess.Popen(
        [sys.executable, "-u", "analyst_service.py", "--port", str(args.port),
         "--log-dir", LOG_DIR],
        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    threading.Thread(target=tee, args=(analyst, "Analyst"), daemon=True).start()
    print(f"Analyst 进程 PID = {analyst.pid}")

    try:
        health = wait_ready(url)
        print(f"就绪检查通过：/health -> {json.dumps(health, ensure_ascii=False)}")
        print(f"Analyst 自报 PID = {health['pid']}（与上方启动 PID 一致）")

        banner("[2/4] 启动 Planner 独立进程，发起真实 HTTP 任务交接")
        planner = subprocess.Popen(
            [sys.executable, "-u", "planner_agent.py", "--analyst-url", url,
             "--people", str(args.people), "--budget-limit", str(args.budget_limit),
             "--log-dir", LOG_DIR, "--result-path", os.path.join(HERE, "demo_result.json")],
            cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        threading.Thread(target=tee, args=(planner, "Planner"), daemon=True).start()
        print(f"Planner 进程 PID = {planner.pid}（与 Analyst PID {analyst.pid} 不同）")
        rc = planner.wait(timeout=60)
        if rc != 0:
            print(f"Planner 退出码异常：{rc}")
            return rc

        banner("[3/4] 优雅关闭 Analyst，确认交接证据")
        try:
            with urllib.request.urlopen(url + "/shutdown", timeout=3) as r:
                print("关闭请求响应：" + r.read().decode("utf-8"))
        except Exception as e:
            print(f"/shutdown 调用失败（{e}），回退到 terminate()")
        try:
            analyst.wait(timeout=8)
        except subprocess.TimeoutExpired:
            analyst.terminate()
            analyst.wait(timeout=5)
        print(f"Analyst 进程已停止，returncode={analyst.returncode}")

        with open(os.path.join(HERE, "demo_result.json"), "r", encoding="utf-8") as f:
            result = json.load(f)
        print("\n>>> Planner 最终结论 <<<")
        print(result["planner_conclusion"])
        print("\n交接链路：" + result["handoff"])
    finally:
        if analyst.poll() is None:
            analyst.terminate()
            try:
                analyst.wait(timeout=5)
            except subprocess.TimeoutExpired:
                analyst.kill()

    banner("[4/4] 生成演示证据（终端截图 + 本地单页）")
    ev = subprocess.run([sys.executable, "make_evidence.py", "--log-dir", LOG_DIR,
                         "--evidence-dir", EVIDENCE_DIR,
                         "--result-path", os.path.join(HERE, "demo_result.json")],
                        cwd=HERE, capture_output=True, text=True)
    print(ev.stdout.strip())
    if ev.returncode != 0:
        print("证据生成失败：" + ev.stderr.strip())
        return ev.returncode

    banner("演示完成 · 交付物清单")
    for rel in ["agent_card.json", "analyst_service.py", "planner_agent.py",
                "a2a_common.py", "start_demo.py", "make_evidence.py",
                "demo_result.json", "logs/http_trace.jsonl", "logs/analyst.log",
                "logs/planner.log", "evidence/console_output.txt",
                "evidence/demo_terminal.png", "evidence/demo.html"]:
        p = os.path.join(HERE, rel)
        print(f"  {'OK ' if os.path.exists(p) else 'MISS'} {rel}"
              + (f" ({os.path.getsize(p)} bytes)" if os.path.exists(p) else ""))
    print("\n复跑：python start_demo.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
