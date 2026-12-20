"""Local consensus checks and reporting, without a third model."""
import json
import re

SPEAKERS = ("Gemini", "GPT")
FIELDS = ("proposal", "reason", "quote", "shared", "open", "next", "vote")


def parse(reply):
    raw = reply.strip()
    if raw.startswith(chr(96)*3):
        raw = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.I)
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        return None
    if not all(isinstance(v, str) and len(v) <= 1200 for v in data.values()):
        return None
    data = {k: v.strip() for k, v in data.items()}
    if data["vote"] not in ("A", "B", "NO") or not all(data[k] for k in ("proposal","reason","next")):
        return None
    return data


def render(d):
    lines = []
    if d["quote"]:
        lines.append(f"回应「{d['quote']}」")
    lines.extend([d["proposal"], d["reason"]])
    if d["shared"]:
        lines.append("共同点 · " + d["shared"])
    if d["open"]:
        lines.append("未决问题 · " + d["open"])
    lines.append("下一步 · " + d["next"])
    return "\n\n".join(lines)


def assess(index, n):
    """Require reciprocal review and explicit endorsement of the same previous proposal."""
    if n == 1:
        return False, "只完成独立判断，尚未交叉审查。"
    prev = [index[n-1, name] for name in SPEAKERS]
    now = [index[n, name].get("decision") for name in SPEAKERS]
    if not all(now) or not all(t.get("decision") for t in prev):
        return False, "有发言未按约定格式返回，无法确认共识。"
    for i, d in enumerate(now):
        quote = d["quote"]
        source = prev[1-i]["decision"]
        if len(quote) < 4 or not any(quote in source[key] for key in ("proposal","reason","shared","open","next")):
            return False, "未能核实双方对上一轮的交叉引用。"
    if any(d["open"] for d in now):
        return False, "仍有待解决的问题或保留意见。"
    vote = now[0]["vote"]
    if vote not in ("A", "B") or now[1]["vote"] != vote:
        return False, "双方未明确接受同一份提案。"
    accepted = prev["AB".index(vote)]["decision"]["proposal"]
    if not all(d["proposal"] == accepted for d in now):
        return False, "提案措辞或条件有变化，需再核对。"
    author = SPEAKERS["AB".index(vote)]
    return True, f"双方均采纳 {author} 第 {n-1} 轮提案，交叉引用有效，未列出保留意见。"


def outcome(state, index):
    """Infer from saved turns as well, including crashes just before a stop."""
    limit = state["rounds"]
    n = len(index)//2
    if n == 0 or len(index) % 2:
        return None
    agreed, why = assess(index, n)
    if n < limit and not (agreed and state.get("early_stop", False)):
        return None
    return dict(completed=n, agreed=agreed, early=n < limit, reason=why,
                saved_calls=2*(limit-n))


def report(state, index, result):
    n = result["completed"]
    pair = [index[n, speaker] for speaker in SPEAKERS]
    d = [t.get("decision") for t in pair]
    label = "已达成共识" if result["agreed"] else ("独立判断" if n == 1 else "尚未确认完整共识")
    mode = "提前结束" if result["early"] else "达到轮数上限"
    savings = f"，少调用 {result['saved_calls']} 次" if result["early"] else ""
    lines = [f"# 双模型共识报告 · {label}",
             f"完成 {n}/{state['rounds']} 轮，{mode}。{result['reason']}",
             f"收到 {2*n} 条发言{savings}。用时 {state.get('wall_seconds',0):.1f} 秒。",
             "## 结论"]
    if result["agreed"]:
        lines.append(d[0]["proposal"])
    else:
        for name, t, row in zip(SPEAKERS, pair, d):
            lines.append(f"**{name}**　" + (row["proposal"] if row else t["text"]))
        if n > 1:
            lines.append("## 双方各自认可的共同点")
            shared = [f"- **{name}**　{row['shared']}" for name, row in zip(SPEAKERS,d) if row and row["shared"]]
            lines.append("\n".join(shared) or "没有可核实的共同表述。")
    for heading, field in (("判断依据", "reason"), ("分歧与待核实条件", "open"), ("下一步", "next")):
        rows = [f"- **{name}**　{row[field]}" for name, row in zip(SPEAKERS,d) if row and row[field]]
        if rows:
            lines.extend(["## " + heading, "\n".join(rows)])
    if n > 1 and all(d):
        lines.append("## 最后一轮回应了什么")
        for name, row in zip(SPEAKERS, d):
            if row["quote"]:
                lines.append(f"**{name}**　回应对方的「{row['quote']}」。")
    lines += ["## 讨论题目", state["topic"],
              "[查看逐轮发言](discussion.md) · [查看原始记录](record.json)",
              "报告据双方自述整理，未独立验证事实。"]
    return "\n\n".join(lines) + "\n"
