"""由「真实运行输出」生成演示证据：终端截图 PNG + 本地单页 demo.html。

依赖：Pillow（仅用于把真实控制台输出渲染成截图；核心服务不需要任何第三方依赖）。
输入：evidence/console_output.txt、logs/http_trace.jsonl、demo_result.json
输出：evidence/demo_terminal.png、evidence/demo.html
"""
from __future__ import annotations

import argparse
import html
import json
import os
import unicodedata
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
CONSOLA = r"C:\Windows\Fonts\consola.ttf"
YAHEI = r"C:\Windows\Fonts\msyh.ttc"


def font(size: int, bold: bool = False):
    return ImageFont.truetype(CONSOLAB if bold else CONSOLA, size)


CONSOLAB = r"C:\Windows\Fonts\consolab.ttf"


def char_width(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def wrap(text: str, width: int = 108):
    out, cur, w = [], "", 0
    for ch in text:
        cw = char_width(ch)
        if w + cw > width:
            out.append(cur)
            cur, w = "", 0
        cur += ch
        w += cw
    out.append(cur)
    return out


def make_png(console_path: str, out_path: str) -> int:
    with open(console_path, "r", encoding="utf-8") as f:
        raw_lines = [l.rstrip() for l in f if l.strip()]
    lines = []
    for l in raw_lines:
        lines.extend(wrap(l))
    max_lines = 62
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["... （完整真实输出见 evidence/console_output.txt）"]

    f_reg, f_bold, f_cjk = font(16), font(16, True), ImageFont.truetype(YAHEI, 16)
    pad_x, top, line_h = 26, 74, 23
    width = 1420
    height = top + line_h * len(lines) + 34
    img = Image.new("RGB", (width, height), "#0d1117")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 46], fill="#161b22")
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        d.ellipse([18 + i * 22, 16, 30 + i * 22, 28], fill=c)
    d.text((96, 13), "Q03 A2A-mini · 真实运行终端输出（演示证据）", font=f_cjk, fill="#e6edf3")

    def draw_mixed(x, y, text, fill):
        # 英文用 Consolas，中文用微软雅黑，逐字推进
        cx = x
        for ch in text:
            ff = f_reg if ord(ch) < 128 else f_cjk
            d.text((cx, y), ch, font=ff, fill=fill)
            cx += 9.6 if ord(ch) < 128 else 16

    for i, l in enumerate(lines):
        y = top + i * line_h
        color = "#7ee787" if ("结论" in l or "Planner" in l and "<-" in l) else "#c9d1d9"
        if l.startswith("=") or l.startswith("["):
            color = "#79c0ff"
        if "Analyst" in l and "->" in l:
            color = "#d2a8ff"
        draw_mixed(pad_x, y, l, color)
    d.text((pad_x, height - 26),
           "由 python start_demo.py 的真实控制台输出渲染 · 两个独立进程经 HTTP 完成交接",
           font=f_cjk, fill="#8b949e")
    img.save(out_path)
    return len(lines)


def make_html(result_path: str, trace_path: str, console_path: str, out_path: str) -> None:
    with open(result_path, "r", encoding="utf-8") as f:
        result = json.load(f)
    with open(trace_path, "r", encoding="utf-8") as f:
        trace = [json.loads(l) for l in f if l.strip()]
    with open(console_path, "r", encoding="utf-8") as f:
        console = f.read()

    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td><code>{}</code></td></tr>".format(
            html.escape(t.get("ts", "")), html.escape(t.get("process", "")),
            html.escape(str(t.get("pid", ""))), html.escape(t.get("direction", "")),
            html.escape(str(t.get("status", t.get("method", "")))),
            html.escape(json.dumps(t.get("body", t.get("path", "")), ensure_ascii=False)))
        for t in trace)

    page = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Q03 A2A-mini 演示</title>
<style>
body{{margin:0;background:#0d1117;color:#c9d1d9;font-family:"Microsoft YaHei",sans-serif;padding:36px}}
.wrap{{max-width:1180px;margin:auto}}
h1{{font-size:24px;color:#e6edf3}} h2{{font-size:17px;color:#79c0ff;margin-top:32px}}
.tag{{display:inline-block;background:#1f2b3d;color:#79c0ff;padding:4px 10px;border-radius:12px;font-size:12px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:18px;margin:14px 0}}
.hl{{color:#7ee787;font-size:16px;line-height:1.8}}
table{{border-collapse:collapse;width:100%;font-size:12px}}
th,td{{border:1px solid #30363d;padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#1f2630;color:#e6edf3}} code{{color:#d2a8ff;word-break:break-all}}
pre{{background:#010409;border:1px solid #30363d;border-radius:8px;padding:14px;overflow:auto;
font-size:12px;line-height:1.5;color:#8b949e;max-height:340px}}
.kv{{color:#8b949e}} .kv b{{color:#e6edf3}}
</style></head><body><div class="wrap">
<h1>Q03 A2A-mini：两个 Agent 通过网络交接任务</h1>
<span class="tag">A2A-mini / A2A-inspired（简化 HTTP，非官方 A2A SDK）</span>
<span class="tag">真实执行 · 无外部模型/网络</span>
<div class="card"><p class="kv"><b>Planner 进程 PID</b> {ppid} &nbsp;|&nbsp; <b>Analyst 进程 PID</b> {apid}
&nbsp;|&nbsp; <b>交接链路</b> {handoff}</p></div>
<h2>Planner 最终结论（18 人 / 预算上限 1,100 元）</h2>
<div class="card hl">{conclusion}</div>
<h2>Analyst 返回的核算结果</h2>
<div class="card"><pre>{result}</pre></div>
<h2>真实 HTTP 请求 / 响应轨迹（logs/http_trace.jsonl）</h2>
<div class="card"><table><tr><th>时间</th><th>进程</th><th>PID</th><th>方向</th><th>状态/方法</th><th>Body / Path</th></tr>{rows}</table></div>
<h2>真实控制台输出（evidence/console_output.txt）</h2>
<div class="card"><pre>{console}</pre></div>
<h2>复跑演示</h2>
<div class="card"><pre>cd a2a_demo
python start_demo.py
# 或分别启动两个进程：
python analyst_service.py --port 8302
python planner_agent.py --analyst-url http://127.0.0.1:8302 --people 18 --budget-limit 1100</pre></div>
<p class="kv">演示证据：evidence/demo_terminal.png（真实终端输出截图）；结果文件：demo_result.json</p>
</div></body></html>
""".format(
        ppid=result["request"]["planner_pid"],
        apid=result["analyst_card"]["pid"],
        handoff=html.escape(result["handoff"]),
        conclusion=html.escape(result["planner_conclusion"]),
        result=html.escape(json.dumps(result["analyst_result"], ensure_ascii=False, indent=2)),
        rows=rows, console=html.escape(console))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log-dir", default=os.path.join(HERE, "logs"))
    ap.add_argument("--evidence-dir", default=os.path.join(HERE, "evidence"))
    ap.add_argument("--result-path", default=os.path.join(HERE, "demo_result.json"))
    args = ap.parse_args()
    os.makedirs(args.evidence_dir, exist_ok=True)
    console_path = os.path.join(args.evidence_dir, "console_output.txt")
    n = make_png(console_path, os.path.join(args.evidence_dir, "demo_terminal.png"))
    make_html(args.result_path, os.path.join(args.log_dir, "http_trace.jsonl"),
              console_path, os.path.join(args.evidence_dir, "demo.html"))
    print(f"已生成 evidence/demo_terminal.png（真实输出 {n} 行）与 evidence/demo.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
