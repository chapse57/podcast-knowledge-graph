"""2단계. 이름 후보 중에서 실제로 출연한 사람을 규칙으로 고른다. 결과: work/guests.json

이름이 나왔다고 출연자는 아니다(화제의 인물, 책, 링크). 이름 앞뒤 문맥에 출연했다는 신호가 있어야 뽑고,
어느 규칙으로 뽑았는지(why)와 근거 문장(evidence)을 같이 남긴다.
"""
import collections
import json
import re

from kg import decisions
from kg.db import WORK, connect
from kg.names import (AFTER, AFTER_WEAK, NAME_BY_CONTEXT, PROMO, TITLE_NUMBER, TITLE_WITH, clean, cue_before,
                      key, looks_like_name, names_only_title, positions)
from kg.news_filter import news_shows

# 이 규칙으로 뽑힌 것만 화제의 인물에게도 인정한다 (나머지 규칙은 언급과 헷갈리기 쉽다)
STRONG = ("제목 with", "앞 문맥", "앞 문맥(직함)", "제목 번호 뒤", "뒤 문맥", "나열", "제목 단독")
MENTION = re.compile(r"\b(?:about|discuss|talk|join|joins|whose|said|challenge|defeat|against|becom"
                     r"|to (?:talk|answer|share|explain|break))\b")


class Extractor:
    def __init__(self, shows, episodes, decided):
        self.shows, self.episodes, self.decided = shows, episodes, decided
        self.first_names = self._first_names()
        self.names = {e["episode"]: self._names_in(e) for e in episodes}
        self.per_show = collections.defaultdict(collections.Counter)   # 채널마다 이름이 나온 회차 수
        self.show_size = collections.Counter()
        self.total = collections.Counter()
        for e in episodes:
            self.show_size[e["show"]] += 1
            for k in self.names[e["episode"]]:
                self.per_show[e["show"]][k] += 1
                self.total[k] += 1

    # ---- 이름 모으기 ----

    def _first_names(self):
        """서로 다른 성 3개 이상과 같이 나온 낱말만 '이름(first name)'으로 본다"""
        last = collections.defaultdict(set)
        for e in self.episodes:
            for name, _, _ in e["people"]:
                name = clean(name)
                if looks_like_name(name):
                    last[name.split()[0]].add(name.split()[-1])
        return {first for first, v in last.items() if len(v) >= 3}

    def _names_in(self, e):
        """{비교용 이름: 이름}. 이름 인식이 놓친 것은 문맥으로 찾아 더한다"""
        found, lower = {}, e["text"].lower()
        title, body = e["text"][:e["title_len"]], e["text"][e["title_len"]:].strip()
        for m in [*NAME_BY_CONTEXT.finditer(body), *NAME_BY_CONTEXT.finditer(title)]:
            name = clean(m.group(1))
            if looks_like_name(name) and name.split()[0] in self.first_names and lower.count(name.lower()) >= 2:
                found.setdefault(key(name), name)
        for name, _, _ in e["people"]:
            name = clean(name)
            if looks_like_name(name):
                found.setdefault(key(name), name)
        return dict(sorted(found.items(), key=lambda kv: -len(kv[0])))

    def is_host(self, show, k):
        """채널 제목이나 제작자에 이름이 있거나, 회차 열에 하나 넘게 나오면 진행자나 고정 출연자로 본다"""
        s, n = self.shows[show], self.per_show[show][k]
        return k in key(f"{s['host']} {s['title']}") or (n >= 8 and n / self.show_size[show] >= .12)

    # ---- 회차 하나 ----

    def _rule_in_title(self, e, start, end, k, listed):
        text, n = e["text"], e["title_len"]
        before, after = text[:start], text[end:n]
        in_body = key(self.names[e["episode"]][k]).split()[-1] in key(text[n:])
        if TITLE_WITH.search(before) or cue_before(before) is not None:
            return "제목 with"
        if TITLE_NUMBER.match(before):
            return "제목 번호 뒤"
        if k in listed and in_body:
            return "제목 나열"
        alone = ((not before.strip() or re.search(r"[|:–—-]\s*$", before))
                 and (not after.strip() or re.match(r"^\s*(?:[|:–—(/]|-\s|&|and\b|,| on\b)", after)))
        if in_body and alone and self.shows[e["show"]]["term"] != "true crime":   # 범죄 방송 제목의 이름은 사건 속 인물
            return "제목 단독"
        return None

    def _rule_in_body(self, e, start, end, k, name, prev, got, in_title, topic, strong_only):
        text, n, show = e["text"], e["title_len"], self.shows[e["show"]]
        before, after = text[max(n, start - 190):start], text[end:end + 190]
        steps = cue_before(before)
        if steps is not None:
            return "앞 문맥" if steps == 0 else "앞 문맥(직함)"
        if AFTER.search(after):
            return "뒤 문맥"
        if prev and prev[0] in got and got[prev[0]][1] not in ("뒤 문맥", "뒤 동작"):
            gap = text[prev[1]:start]   # 앞에서 뽑은 사람과 나란히 적혔나: "A, B and C"
            if (not MENTION.search(gap) and re.match(r"^[^.;!?]{0,170}$", re.sub(r"\b[A-Z]\.", "", gap))
                    and re.search(r"(?:,|\band|&)\s*(?:[\w\-’'./]+\s+){0,7}$", gap)):
                return "나열"
        # 여기부터는 약한 신호. 사건과 정치 방송은 화제의 인물 이름이 많아 쓰지 않는다
        if strong_only or k in topic or show["term"] == "true crime":
            return None
        calm = show["term"] != "politics"
        known = name.split()[0] in self.first_names
        if (calm and start - n < 450 and known and re.search(r"\bwith\s*$", before)
                and re.match(r"^\s*(?:[.,;(–—-]|about\b|on\b|to\b|from\b|of\b)", after)):
            return "본문 with"
        if AFTER_WEAK.search(after) and (k in in_title or re.search(
                r"(?:^|[.!?]\s+)(?:then|plus|also|later|and|finally)[^.]{0,60}$", before, re.I)):
            return "뒤 동작"
        if (calm and not show["title"].startswith(tuple(self.decided.weak_rules_off)) and k in in_title
                and start - n < 300 and known and not re.match(r"^(?:[’']s?\b|\s+[’'])", after)):
            return "제목과 본문"
        return None

    def _episode(self, e, strong_only, topic):
        text, n = e["text"], e["title_len"]
        title = text[:n]
        if PROMO.match(title):
            return {}
        names, got, prev = self.names[e["episode"]], {}, None
        listed = names_only_title(title)
        spots = sorted((a, b, k, name) for k, name in names.items() for a, b in positions(text, name))
        in_title = {k for a, _, k, _ in spots if a < n}
        for a, b, k, name in spots:
            if a < n:
                why = self._rule_in_title(e, a, b, k, listed)
            else:
                why = self._rule_in_body(e, a, b, k, name, prev, got, in_title, topic, strong_only)
            if why and strong_only and why in ("제목 단독", "제목 번호 뒤"):
                why = None
            if why and k in topic and why not in STRONG:
                why = None
            if why and k not in got:
                got[k] = (name, why, title if a < n else self._sentence(text, a, b))
            if k in got:
                prev = (k, b)
            elif prev and a - prev[1] > 170:
                prev = None
        self._pairs(text, [s for s in spots if s[0] >= n], got)
        for k in list(got):   # 더 긴 이름에 들어 있는 짧은 이름은 버린다
            if any(k != q and f" {k} " in f" {q} " for q in got):
                del got[k]
        return got

    @staticmethod
    def _sentence(text, a, b):
        start = max(text.rfind(". ", 0, a) + 2, text.rfind("\n", 0, a) + 1, 0)
        end = text.find(". ", b)
        end = len(text) if end < 0 else end + 1
        return text[start:min(end, start + 400)].strip()

    def _pairs(self, text, spots, got):
        """"A and B join us"에서 B만 뽑혔으면 A도 넣는다"""
        for j in range(len(spots) - 1, 0, -1):
            a, _, k, _ = spots[j]
            _, b0, k0, name0 = spots[j - 1]
            if (k in got and k0 not in got and got[k][1] == "뒤 문맥" and name0.split()[0] in self.first_names
                    and re.match(r"^\s*(?:\([^)]{0,60}\))?\s*(?:,|and|&|, and)\s*$", text[b0:a])):
                got[k0] = (name0, "뒤 문맥", got[k][2])

    # ---- 전체 ----

    def run(self, strong_only=False, topic=frozenset()):
        out = []
        for e in self.episodes:
            for k, (name, why, evidence) in self._episode(e, strong_only, topic).items():
                out.append({"episode": e["episode"], "show": e["show"], "key": k, "name": name, "why": why,
                            "evidence": evidence, "host": self.is_host(e["show"], k)})
        return out

    def topics(self):
        """자주 나오지만 출연 신호는 드문 이름은 화제의 인물로 본다 (12회 이상, 강한 신호 20% 미만)"""
        strong = collections.Counter(o["key"] for o in self.run(strong_only=True))
        return frozenset(k for k, n in self.total.items() if n >= 12 and strong[k] / n < .2)


def main():
    with connect() as conn:
        shows = {r[0]: {"title": r[1], "host": r[2] or "", "term": r[3]}
                 for r in conn.execute("select trackid, title, host, searchterm from shows")}
        news = set(news_shows(conn))
    with open(WORK / "names.jsonl", encoding="utf-8") as f:
        episodes = [e for e in map(json.loads, f) if e["show"] not in news]
    x = Extractor(shows, episodes, decisions.load())
    out = x.run(topic=x.topics())
    # 같은 채널에서 같은 문장이 3번 이상 되풀이되면 소개 문구로 보고 버린다
    repeated = collections.Counter((o["show"], o["key"], o["evidence"][:80]) for o in out)
    out = [o for o in out if o["host"] or repeated[o["show"], o["key"], o["evidence"][:80]] < 3]
    with open(WORK / "guests.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    guests = [o for o in out if not o["host"]]
    print(f"2. 출연자 뽑기: 뉴스 채널 {len(news)}개 제외, 출연 후보 {len(guests)}건, 이름 {len({o['key'] for o in guests})}개")


if __name__ == "__main__":
    main()
