"""근거 문장을 읽고 정한 것(JSON)을 읽는다. 자동으로 뽑은 결과에 이 파일을 덧씌운다.

무엇을 읽어야 하는지는 python -m kg.review 가 알려 준다. 형식은 sample/decisions.json 참고.

  reviewed       두 채널 이상에 나와서 근거 문장을 읽어 본 이름. 여기에 없으면 그래프에 '자동'으로 들어간다
  alias          표기만 다른 같은 사람. {"nick barrow": "nicholas barrow"}
  display_name   화면에 쓸 이름. {"nicholas barrow": "Nicholas Barrow"}
  different      이름만 같은 다른 사람. 값은 나누는 기준: "term"(검색어마다), "show"(채널마다)
  hosts          진행자. {"채널 제목 앞부분": ["이름", ...]}
  not_person     사람이 아닌데 이름으로 뽑힌 것
  drop_all       어디에서도 출연이 아닌 사람 (화제로만 언급)
  drop_in_show   이 채널에서만 출연이 아닌 것. [["이름", "채널 제목 앞부분"], ...]
  drop_in_episode 이 회차에서만 출연이 아닌 것. [["이름", "회차 번호 끝 6자리"], ...]
  weak_rules_off 약한 규칙을 끄는 채널. ["채널 제목 앞부분", ...]
"""
import json
import os
from types import SimpleNamespace

from kg.db import ROOT

DICTS = ("alias", "display_name", "different", "hosts")
LISTS = ("reviewed", "not_person", "drop_all", "weak_rules_off")
PAIRS = ("drop_in_show", "drop_in_episode")


def load():
    path = os.environ.get("KG_DECISIONS", ROOT / "sample" / "decisions.json")
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    out = {k: raw.get(k, {}) for k in DICTS}
    out |= {k: raw.get(k, []) for k in LISTS}
    out |= {k: [tuple(x) for x in raw.get(k, [])] for k in PAIRS}
    out["not_person"] = {x.lower() for x in out["not_person"]}
    out["drop_all"] = set(out["drop_all"])
    out["reviewed"] = set(out["reviewed"])
    out["drop_in_episode"] = set(out["drop_in_episode"])
    return SimpleNamespace(**out)
