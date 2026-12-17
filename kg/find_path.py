"""두 채널 사이를 어떤 사람을 거쳐 갈 수 있는지 찾는다. 가장 적게 거치는 길 하나와 근거 문장을 보여 준다.

  python -m kg.find_path "채널 이름 일부" "다른 채널 이름 일부"
"""
import sys

from kg.db import connect

# 이웃: 같은 사람이 나온 두 채널
LINK = """
link as (
  select distinct on (a.channel, b.channel) a.channel as here, b.channel as there, a.person
  from kg.appearance a join kg.appearance b on b.person = a.person and b.channel <> a.channel
  order by a.channel, b.channel, a.person
)"""

# 시작 채널에서 갈 수 있는 채널 모두. union이 겹치는 채널을 지워서 금방 끝난다
REACHABLE = f"""
with recursive {LINK}, seen as (
  select %(start)s::bigint as channel
  union
  select l.there from seen s join link l on l.here = s.channel
)
select exists (select from seen where channel = %(goal)s)
"""

# 한 칸씩 넓혀 가며 지나온 채널과 사람을 적는다. 이미 지난 채널로는 돌아가지 않는다
PATH = f"""
with recursive {LINK}, walk as (
  select there, array[here, there] as channels, array[person] as people from link where here = %(start)s
  union all
  select l.there, w.channels || l.there, w.people || l.person
  from walk w join link l on l.here = w.there
  where l.there <> all (w.channels) and cardinality(w.people) < %(people)s and w.there <> %(goal)s
)
select channels, people from walk where there = %(goal)s order by cardinality(people) limit 1
"""


def find_channel(conn, text):
    rows = conn.execute("select id, name from kg.entity where kind = 'channel' and name ilike %s order by name",
                        (f"%{text}%",)).fetchall()
    if len(rows) != 1:
        raise SystemExit(f"'{text}'에 맞는 채널이 {len(rows)}개입니다: {', '.join(n for _, n in rows[:5])}")
    return rows[0][0]


def find_path(conn, start, goal):
    """[(채널, 사람, 다음 채널, 이 채널의 근거, 다음 채널의 근거)]. 길이 없으면 빈 목록"""
    ends = {"start": start, "goal": goal}
    if start == goal or not conn.execute(REACHABLE, ends).fetchone()[0]:
        return []
    people, row = 0, None
    while row is None:   # 한 명부터 늘려 가며 찾으면 가장 짧은 길이 먼저 나온다
        people += 1
        row = conn.execute(PATH, {**ends, "people": people}).fetchone()
    name = lambda i: conn.execute("select name from kg.entity where id = %s", (i,)).fetchone()[0]
    why = lambda p, c: conn.execute(
        "select evidence_text from kg.appearance where person = %s and channel = %s order by evidence_text limit 1",
        (p, c)).fetchone()[0]
    channels, people = row
    return [(name(a), name(p), name(b), why(p, a), why(p, b)) for a, p, b in zip(channels, people, channels[1:])]


def main(start, goal):
    with connect() as conn:
        path = find_path(conn, find_channel(conn, start), find_channel(conn, goal))
    if not path:
        print("이어지는 길이 없습니다")
    for here, person, there, why_here, why_there in path:
        print(f"{here}  →  [{person}]  →  {there}\n    근거 1: {why_here}\n    근거 2: {why_there}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
