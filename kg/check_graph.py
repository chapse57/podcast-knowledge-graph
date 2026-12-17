"""4단계. 그래프가 약속을 지키는지 검사한다. 하나라도 틀리면 종료 코드 1."""
import sys

import psycopg

from kg import decisions
from kg.db import connect
from kg.names import key
from kg.news_filter import news_shows


def count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def wrong_relation_is_blocked(conn):
    """온톨로지에 없는 관계(채널이 채널에 출연)를 일부러 넣어 본다"""
    try:
        with conn.transaction():
            conn.execute("""insert into kg.fact (from_kind, from_id, rel, to_kind, to_id, status, evidence_episode, evidence_text)
                            select 'channel', min(id), 'guest_in', 'channel', max(id), '자동', 1, '시험' from kg.entity
                            where kind = 'channel'""")
    except psycopg.errors.ForeignKeyViolation:
        return True
    return False


def channels_of(conn, k):
    """이 이름으로 이어진 채널들"""
    rows = conn.execute("select p.name, a.channel from kg.appearance a join kg.entity p on p.id = a.person")
    return {channel for name, channel in rows if key(name) == k}


def checks(conn):
    d = decisions.load()
    yield "출연 기록마다 근거 문장과 출처가 있다", count(conn, """
        select count(*) from kg.fact where rel = 'guest_in' and (evidence_text is null or evidence_episode is null)""") == 0
    yield "근거가 나온 회차와 연결된 회차가 같다", count(conn, """
        select count(*) from kg.fact f join kg.entity e on e.id = f.to_id
        where f.rel = 'guest_in' and e.source_id <> f.evidence_episode""") == 0
    yield "회차는 채널 하나에만 속한다", count(conn, """
        select count(*) from (select e.id from kg.entity e left join kg.fact f on f.from_id = e.id and f.rel = 'part_of'
        where e.kind = 'episode' group by e.id having count(f.id) <> 1) x""") == 0
    channels = {r[0] for r in conn.execute("select source_id from kg.entity where kind = 'channel'")}
    yield "뉴스 채널이 없다", not channels & set(news_shows(conn))
    yield "진행자가 자기 채널의 손님으로 들어가 있지 않다", count(conn, """
        select count(*) from kg.fact h
        join kg.fact g on g.from_id = h.from_id and g.rel = 'guest_in'
        join kg.fact p on p.from_id = g.to_id and p.rel = 'part_of' and p.to_id = h.to_id
        where h.rel = 'hosts'""") == 0
    yield "두 채널을 잇는 사람은 모두 근거 문장을 확인했다", count(conn, """
        select count(*) from (select person from kg.appearance group by person
        having count(distinct channel) > 1 and bool_or(status = '자동')) x""") == 0
    names = [key(r[0]) for r in conn.execute("select name from kg.entity where kind = 'person'")]
    merged = [k for k in d.different if names.count(k) == 1 and len(channels_of(conn, k)) > 1]
    yield "이름만 같은 다른 사람이 하나로 합쳐지지 않았다", not merged
    both = [a for a, b in d.alias.items() if a in names and b in names]
    yield "같은 사람의 두 표기가 따로 남아 있지 않다", not both
    yield "온톨로지에 없는 관계는 DB가 막는다", wrong_relation_is_blocked(conn)


def main():
    failed = 0
    with connect() as conn:
        for name, ok in checks(conn):
            print("통과" if ok else "실패", name)
            failed += not ok
        conn.rollback()
    print(f"4. 검사: {'모두 통과' if not failed else f'{failed}개 실패'}")
    return failed


if __name__ == "__main__":
    sys.exit(main() > 0)
