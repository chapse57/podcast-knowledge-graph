"""1단계. 제목과 소개 글에서 사람 이름 후보를 찾는다 (spaCy). 결과: work/names.jsonl"""
import json
import re

import spacy

from kg.db import WORK, connect

MODEL = "en_core_web_md"
ADDRESS = re.compile(r"(https?://|www\.)\S+|\S+@\S+")   # 주소와 메일은 이름 찾기 전에 지운다
MAX_CHARS = 2500

SQL = """
select episode_id, show_trackid, title, coalesce(description_text, '')
from episodes order by episode_id
"""


def main(processes=1):
    with connect() as conn:
        rows = conn.execute(SQL).fetchall()
    nlp = spacy.load(MODEL, disable=["lemmatizer", "attribute_ruler"])

    def docs():
        for episode, show, title, text in rows:
            title = title.strip()
            yield f"{title} \n {ADDRESS.sub(' ', text)[:MAX_CHARS]}", (episode, show, len(title))

    WORK.mkdir(exist_ok=True)
    with open(WORK / "names.jsonl", "w", encoding="utf-8") as f:
        for doc, (episode, show, title_len) in nlp.pipe(docs(), as_tuples=True, batch_size=64, n_process=processes):
            people = [[x.text, x.start_char, x.end_char] for x in doc.ents if x.label_ == "PERSON"]
            row = {"episode": episode, "show": show, "title_len": title_len, "text": doc.text, "people": people}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"1. 이름 후보 찾기: 회차 {len(rows)}개")


if __name__ == "__main__":
    main()
