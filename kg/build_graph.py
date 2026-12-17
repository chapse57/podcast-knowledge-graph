"""3단계. 뽑은 출연자에 판정(decisions)을 덧씌워 PostgreSQL 그래프에 넣는다.

- 이름이 같다고 잇지 않는다. 다른 사람으로 판정한 이름은 채널이나 검색어마다 따로 둔다
- 근거 문장이 원문에 없으면 넣지 않는다
- 근거 문장을 읽고 판정한 이름(decisions의 reviewed)은 '확인', 규칙이 뽑은 그대로인 이름은 '자동'으로 넣는다
"""
import collections
import json
import re

from kg import decisions
from kg.db import ROOT, WORK, connect
from kg.names import key
from kg.news_filter import news_shows

JOB_BEFORE = re.compile(r"^(?:Olympian|Paralympian|Dietitian|Producer)\s+(?=\S+\s+\S)")
LEFTOVER = re.compile(r"(?<=[a-zé])Executive.*$|\s+(?:Resources|Support)$")


def squash(text):
    """띄어쓰기와 기호를 뺀 글. 근거 문장이 원문에 있는지 볼 때 쓴다"""
    text = re.sub("[\u2060\u200b\u200d\ufeff]", "", re.sub(r"https?://\S+", "", text or ""))
    return re.sub(r"\W+", "", text)


class Graph:
    def __init__(self, conn):
        self.conn = conn
        conn.execute((ROOT / "sql" / "graph.sql").read_text(encoding="utf-8"))

    def entity(self, kind, name, source_id=None, **attrs):
        return self.conn.execute(
            "insert into kg.entity (kind, name, source_id, attrs) values (%s, %s, %s, %s) returning id",
            (kind, name, source_id, json.dumps(attrs, ensure_ascii=False))).fetchone()[0]

    def fact(self, from_kind, from_id, rel, to_kind, to_id, status, episode=None, text=None):
        self.conn.execute(
            "insert into kg.fact (from_kind, from_id, rel, to_kind, to_id, status, evidence_episode, evidence_text) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
            (from_kind, from_id, rel, to_kind, to_id, status, episode, text))


def apply_decisions(found, shows, texts, d):
    """판정에 따라 출연이 아닌 것을 뺀다. (남은 기록, 뺀 이유별 개수)"""
    kept, cut = [], collections.Counter()
    for o in found:
        name = LEFTOVER.sub("", JOB_BEFORE.sub("", o["name"]))
        raw = key(name) if name != o["name"] else o["key"]
        person, title = d.alias.get(raw, raw), shows[o["show"]]["title"]
        if name.lower() in d.not_person or raw in d.drop_all or person in d.drop_all:
            cut["사람이 아니거나 화제 인물"] += 1
        elif any(p == person and title.startswith(t) for p, t in d.drop_in_show):
            cut["그 채널에서는 언급만"] += 1
        elif (person, str(o["episode"])[-6:]) in d.drop_in_episode:
            cut["그 회차에서는 언급만"] += 1
        elif squash(o["evidence"])[:200] not in texts[o["episode"]]:
            cut["근거 문장이 원문에 없음"] += 1
        else:
            kept.append({**o, "name": name, "raw": raw, "person": person})
    return kept, cut


def find_hosts(shows, d):
    """{이름: (표시할 이름, [(채널, 근거)])}. 채널 제목이나 제작자 칸에 이름이 있는 것만"""
    hosts = {}
    for show, s in shows.items():
        for prefix, names in d.hosts.items():
            if s["title"].startswith(prefix):
                where = f"{s['title']} | {s['host'] or ''}"
                for name in names:
                    if not all(w.lower() in where.lower() for w in name.split()):
                        raise ValueError(f"채널 정보에 진행자 이름이 없음: {name} / {where}")
                    hosts.setdefault(key(name), (name, []))[1].append((show, where))
    return hosts


def main():
    d = decisions.load()
    with connect() as conn:
        news = set(news_shows(conn))
        shows = {r[0]: {"title": r[1], "term": r[2], "genre": r[3], "host": r[4]} for r in conn.execute(
            "select trackid, title, searchterm, genre, host from shows") if r[0] not in news}
        titles = dict(conn.execute("select episode_id, title from episodes"))
        with open(WORK / "names.jsonl", encoding="utf-8") as f:
            texts = {e["episode"]: squash(e["text"]) for e in map(json.loads, f)}
        with open(WORK / "guests.json", encoding="utf-8") as f:
            found = [o for o in json.load(f) if not o["host"]]

        guests, cut = apply_decisions(found, shows, texts, d)
        hosts = find_hosts(shows, d)
        own_show = {(k, show) for k, (_, places) in hosts.items() for show, _ in places}
        before = len(guests)
        guests = [o for o in guests if (o["person"], o["show"]) not in own_show]   # 진행자는 자기 채널의 손님이 아니다
        cut["자기 채널의 진행자"] += before - len(guests)

        def person_id(o):
            """같은 사람을 묶는 기준. 다른 사람으로 판정한 이름은 검색어나 채널까지 붙여 나눈다"""
            split = d.different.get(o["person"])
            return o["person"], (shows[o["show"]]["term"] if split == "term" else o["show"] if split == "show" else None)

        g = Graph(conn)
        channel = {s: g.entity("channel", v["title"], s, term=v["term"], genre=v["genre"]) for s, v in shows.items()}
        names = collections.defaultdict(collections.Counter)
        for o in guests:
            names[o["person"]][o["name"]] += 1
        episode, person = {}, {}
        for o in guests:
            e, p = o["episode"], person_id(o)
            if e not in episode:
                episode[e] = g.entity("episode", titles[e], e)
                g.fact("episode", episode[e], "part_of", "channel", channel[o["show"]], "확인")
            if p not in person:
                person[p] = g.entity("person", d.display_name.get(o["person"]) or names[o["person"]].most_common(1)[0][0])
            g.fact("person", person[p], "guest_in", "episode", episode[e],
                   "확인" if o["person"] in d.reviewed else "자동", e, o["evidence"].strip())
        for k, (name, where) in hosts.items():
            if (k, None) not in person:
                person[k, None] = g.entity("person", name)
            for show, text in where:
                g.fact("person", person[k, None], "hosts", "channel", channel[show], "확인", text=text)
        for k in d.different:
            same_name = sorted(v for p, v in person.items() if p[0] == k)
            for other in same_name[1:]:
                conn.execute("insert into kg.maybe_same values (%s, %s, %s, 'different')",
                             (same_name[0], other, "이름은 같지만 소개가 다름"))
        appearances = conn.execute("select count(*) from kg.fact where rel = 'guest_in'").fetchone()[0]
    removed = ", ".join(f"{k} {v}" for k, v in cut.items() if v) or "없음"
    print(f"3. 그래프 만들기: 채널 {len(channel)}, 에피소드 {len(episode)}, 사람 {len(person)}, 출연 {appearances}건 "
          f"(뺀 것: {removed})")


if __name__ == "__main__":
    main()
