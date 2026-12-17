"""두 채널 이상에 나온 이름 중 아직 읽지 않은 것을 근거 문장과 함께 보여 준다.

같은 이름이 같은 사람인지, 실제로 출연한 것인지 읽고 decisions.json에 적는다.
그래프에서 채널을 잇는 것은 이 이름들뿐이라, 여기서 틀리면 없는 길이 생긴다.
"""
import collections
import json

from kg import decisions
from kg.db import WORK, connect


def to_review(found, d):
    """{이름: 출연 기록}. 다른 표기는 합쳐서 센다"""
    people = collections.defaultdict(list)
    for o in found:
        people[d.alias.get(o["key"], o["key"])].append(o)
    return {k: v for k, v in sorted(people.items())
            if len({o["show"] for o in v}) > 1 and k not in d.reviewed and k not in d.drop_all}


def main():
    with connect() as conn:
        titles = dict(conn.execute("select trackid, title from shows"))
    with open(WORK / "guests.json", encoding="utf-8") as f:
        waiting = to_review([o for o in json.load(f) if not o["host"]], decisions.load())
    for k, rows in waiting.items():
        print(k)
        for o in rows:
            print(f"  [{titles[o['show']]}] {o['evidence']}")
    print(f"읽을 이름 {len(waiting)}개")


if __name__ == "__main__":
    main()
