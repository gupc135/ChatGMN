"""Evidence-linked questions. The scheduler cannot approve a disagreement."""
import re

SCHEMA = """
CREATE TABLE IF NOT EXISTS issues(
    qid INTEGER PRIMARY KEY, room INTEGER NOT NULL, source INTEGER NOT NULL,
    asker TEXT, target TEXT, quote TEXT, status TEXT DEFAULT '待回应',
    exchanges INTEGER DEFAULT 0, response INTEGER, latest INTEGER, decision INTEGER);
"""
RULE = ("无新增观点时可只回复【跳过】，无需凑轮次。若质疑另一成员的具体发言，必须以"
        "“@成员名 【质疑】「对方连续原文至少4字」你的问题”开头。仅邀对方补充时可普通点名。"
        "不要编造反例。")
ACTIONS = {"keep":"保留分歧","close":"用户结束","accept":"用户采纳回应",
           "reject":"用户采纳质疑","reopen":"待回应"}


def all_in(db, rid):
    return [dict(row) for row in db.execute("SELECT * FROM issues WHERE room=? ORDER BY qid DESC",(rid,))]


def open_card(db,rid,mid,source,asker,target,quote=""):
    db.execute("""INSERT INTO issues(qid,room,source,asker,target,quote,latest)
                  VALUES (?,?,?,?,?,?,?)""",(mid,rid,source,asker,target,quote,mid))


def anchor(db,rid,mid,parent,asker,target,text):
    match = re.match(r"^@\w+\s*【质疑】\s*「([^」]{4,500})」",text)
    if not match:
        return False
    quote = match[1]
    row = db.execute("""SELECT id FROM messages WHERE room=? AND author=? AND id<=?
                        AND instr(body,?)>0 ORDER BY id DESC LIMIT 1""",
                     (rid,target,parent,quote)).fetchone()
    if not row:
        return False
    db.execute("UPDATE messages SET reply=? WHERE id=?",(row["id"],mid))
    open_card(db,rid,mid,row["id"],asker,target,quote)
    return True


def skip(text):
    return bool(re.match(r"^(?:@\w+\s*)?【(?:跳过|无新增观点)】",text))


def card(db,qid):
    return db.execute("SELECT * FROM issues WHERE qid=?",(qid,)).fetchone()


def live(db,qid):
    return card(db,qid)["status"] in ("待回应","待确认")


def decide(db,rid,qid,action):
    row = card(db,qid)
    if not row or row["room"]!=rid or action not in ACTIONS:
        raise ValueError("无效的议题操作")
    if action=="accept" and not row["response"]:
        raise ValueError("还没有可采纳的回应")
    db.execute("UPDATE issues SET status=? WHERE qid=?",(ACTIONS[action],qid))


def instruction(db,qid,name):
    row = card(db,qid)
    def original(mid):
        return db.execute("SELECT body FROM messages WHERE id=?",(mid,)).fetchone()[0]
    anchor = row["quote"] or original(row["source"])
    if name==row["target"]:
        return ("\n优先直接回应下面的质疑。以【回应】或【跳过】开头，不另行点名。"
                "\n原文："+anchor+"\n问题："+original(row["latest"]))
    return ("\n你是质疑发起者。先明确判断回应能否解决质疑，开头选【认可】、【保留】、【追问】或【跳过】。"
            "仅在确有疑问时追问，禁止替对方表态。\n质疑："+original(row["latest"])+"\n回应："+original(row["response"]))


def advance(db,qid,name,mid,text,more):
    row = card(db,qid)
    if not live(db,qid):
        return None
    state, peer = "保留分歧", None
    if skip(text):
        pass
    elif name==row["target"] and row["status"]=="待回应":
        db.execute("UPDATE issues SET response=?,exchanges=exchanges+1 WHERE qid=?",(mid,qid))
        if row["asker"]=="我":
            state = "待确认"
        elif more:
            state,peer = "待确认",row["asker"]
    elif name==row["asker"] and row["status"]=="待确认" and row["response"]:
        db.execute("UPDATE issues SET decision=? WHERE qid=?",(mid,qid))
        if text.startswith("【认可】"):
            state = "发起方已认可"
        elif text.startswith("【追问】") and row["exchanges"]<2 and more:
            state,peer = "待回应",row["target"]
            db.execute("UPDATE issues SET latest=? WHERE qid=?",(mid,qid))
    db.execute("UPDATE issues SET status=? WHERE qid=?",(state,qid))
    return peer
