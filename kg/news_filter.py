"""뉴스 채널을 맨 앞에서 거른다. 왜 만들었는지는 docs/001-news-shows.md.

뉴스 쇼는 나온 사람을 소개 글에 다 적지 않아서, 소개 글만 읽는 방법으로는 출연자를 놓친다.
셋 중 하나라도 맞으면 뉴스로 본다.
  1) 방송사 뉴스 부서가 낸 것
  2) 분류나 제목에 News가 있는 것
  3) 정치 분류인데 하루 한 번 넘게 올리는 것 (뉴스 반응 영상)
"""
import re

from kg.db import connect

BROADCASTER = re.compile(r"\b(?:(?:NBC|ABC|CBS|FOX|BBC|Sky) News|MS NOW|MSNBC|CNN|NPR|PBS)\b", re.I)
NEWS_WORD = re.compile(r"\bNews\b")
MIN_EPISODES = 30   # 회차가 적으면 하루 몇 번 올리는지 말할 수 없다

SQL = """
select s.trackid, s.title, coalesce(s.host, ''), coalesce(s.genre, ''), count(*),
       greatest(1, extract(epoch from max(e.release_at) - min(e.release_at)) / 86400)
from shows s join episodes e on e.show_trackid = s.trackid
group by 1, 2, 3, 4
"""


def reasons(title, host, genre, episodes, days):
    """뉴스로 보는 이유 목록. 비어 있으면 뉴스가 아니다."""
    why = []
    if BROADCASTER.search(host):
        why.append("방송사 뉴스 부서")
    if NEWS_WORD.search(genre) or NEWS_WORD.search(title):
        why.append("분류나 제목이 News")
    if genre == "Politics" and episodes >= MIN_EPISODES and episodes / float(days) > 1:
        why.append("정치이면서 하루 한 번 넘게")
    return why


def news_shows(conn):
    """{채널 번호: 제목과 이유}"""
    found = {}
    for trackid, title, host, genre, episodes, days in conn.execute(SQL):
        why = reasons(title, host, genre, episodes, days)
        if why:
            found[trackid] = {"title": title, "why": why, "episodes": episodes}
    return found


if __name__ == "__main__":
    with connect() as conn:
        shows = news_shows(conn)
    for s in shows.values():
        print(f"{s['title']} | {', '.join(s['why'])} | {s['episodes']}회")
    print(f"뉴스로 보고 뺀 채널 {len(shows)}개, 회차 {sum(s['episodes'] for s in shows.values())}개")
