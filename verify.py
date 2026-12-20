"""Offline check of the saved turns. Makes no model calls."""
import json
from pathlib import Path
import re
import sys
from roundtable import validate, SPEAKERS
from consensus import outcome


def usage_totals(turns):
    # agy stream-json returns cumulative counters, reset on every cold start.
    totals = {}
    previous = {}
    for turn in turns:
        usage = turn["usage"]
        for key, value in usage.items():
            if isinstance(value, int):
                delta = value - previous.get(key, 0) if turn.get("warm") else value
                if delta < 0:
                    raise ValueError("会话内累计用量回退，请检查 CLI 统计格式")
                totals[key] = totals.get(key, 0) + delta
        previous = usage
    return totals


def verify(state):
    index = validate(state)
    result = outcome(state, index)
    if not result:
        raise ValueError(f"讨论未完成，收到 {len(index)} 条发言")
    if "result" in state and state["result"] != result:
        raise ValueError("停止原因与发言记录不匹配")
    total = result["completed"]
    print(f"完成 {total}/{state['rounds']} 轮，少调用 {result['saved_calls']} 次。{result['reason']}")
    hits = 0
    for n in range(2, total+1):
        for i, speaker in enumerate(SPEAKERS):
            other = SPEAKERS[1-i]
            previous = index[n-1, other]["text"]
            quotes = re.findall(r"「([^」]+)」", index[n, speaker]["text"])
            matched = [q for q in quotes if len(q) >= 4 and q in previous]
            hits += bool(matched)
            print(f"第 {n} 轮 {speaker} 引用 {other} ｜{matched or '请人工核对'}")
    print(f"共 {len(index)} 条发言，" + (f"逐字引用命中 {hits}/{2*(total-1)}" if total > 1 else "独立分析"))
    if "wall_seconds" in state:
        print(f"累计实际用时 {state['wall_seconds']:.2f} 秒")
    else:
        print(f"旧版串行调用耗时合计 {sum(t['seconds'] for t in index.values()):.2f} 秒")
    for speaker in SPEAKERS:
        turns = [index[n, speaker] for n in range(1, total+1)]
        print(speaker, [t["seconds"] for t in turns], usage_totals(turns))
        if speaker == "GPT" and all("retries" in t for t in turns):
            print("GPT 重试", sum(t["retries"] for t in turns), "次，HTTP 回退",
                  sum(t["fallback_http"] for t in turns), "次")
    return hits


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    verify(json.loads((Path(sys.argv[1]) / "record.json").read_text(encoding="utf-8")))
