"""예시 데이터로 처음부터 끝까지 돌려 본다. 예시의 채널, 사람, 소개 글은 모두 지어낸 것이다.

  docker compose up -d --wait
  python run_sample.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.pop("KG_DECISIONS", None)   # 예시는 sample/decisions.json만 쓴다

from kg import build_graph, check_graph, extract_guests, find_names, find_path
from kg.db import ROOT, connect


def load_sample():
    read = lambda name: json.loads((ROOT / "sample" / name).read_text(encoding="utf-8"))
    shows, episodes = read("shows.json"), read("episodes.json")
    with connect() as conn:
        conn.execute((ROOT / "sql" / "source.sql").read_text(encoding="utf-8"))
        known = {s["trackid"] for s in shows}
        if any(r[0] not in known for r in conn.execute("select trackid from shows")):
            raise SystemExit("이 DB에는 예시가 아닌 채널이 있습니다. 빈 DB에서 돌려 주세요")
        for table, rows in (("shows", shows), ("episodes", episodes)):
            columns = list(rows[0])
            sql = (f"insert into {table} ({', '.join(columns)}) "
                   f"values ({', '.join(f'%({c})s' for c in columns)}) on conflict do nothing")
            conn.cursor().executemany(sql, rows)
    print(f"0. 예시 넣기: 채널 {len(shows)}개, 회차 {len(episodes)}개")


def main():
    load_sample()
    find_names.main()
    extract_guests.main()
    build_graph.main()
    failed = check_graph.main()
    print("\nFounders Corner에서 Trail and Miles까지 가는 길")
    find_path.main("Founders Corner", "Trail and Miles")
    return failed


if __name__ == "__main__":
    sys.exit(main() > 0)
