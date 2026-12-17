"""DB와 spaCy 없이 도는 시험: 이름 다듬기, 출연 신호, 뉴스 기준, 판정 덧씌우기. 이름은 모두 지어낸 것이다."""
import unittest
from types import SimpleNamespace

from kg import names
from kg.build_graph import apply_decisions, squash
from kg.extract_guests import Extractor
from kg.news_filter import reasons
from kg.review import to_review


def guests(title, body, people, term="startup", host="Priya Nandakumar"):
    text = f"{title} \n {body}"
    episode = {"episode": 1, "show": 1, "title_len": len(title), "text": text,
               "people": [[p, text.find(p), text.find(p) + len(p)] for p in people]}
    shows = {1: {"title": "Founders Corner", "host": host, "term": term}}
    out = Extractor(shows, [episode], SimpleNamespace(weak_rules_off=[])).run()
    return {o["name"]: o["why"] for o in out if not o["host"]}


class Names(unittest.TestCase):
    def test_clean(self):
        for raw, want in [("Dr. Mara Ellison, PhD", "Mara Ellison"), ("Senator Devon Achebe’s", "Devon Achebe"),
                          ("Owen Hartley - Part 2", "Owen Hartley")]:
            self.assertEqual(names.clean(raw), want)

    def test_looks_like_name(self):
        self.assertTrue(names.looks_like_name("Ana de la Cruz"))
        for bad in ("Mara", "Harbor Podcast", "MARA ELLISON", "Mara Ellison 2"):
            self.assertFalse(names.looks_like_name(bad), bad)

    def test_job_title_between_cue_and_name(self):
        self.assertEqual(names.cue_before("Priya is joined by "), 0)
        self.assertEqual(names.cue_before("Priya is joined by Loomstack CEO "), 2)
        self.assertIsNone(names.cue_before("They discuss the resignation of "))


class Guests(unittest.TestCase):
    def test_guest_is_found(self):
        self.assertEqual(guests("Hiring", "Priya sits down with Mara Ellison to talk about hiring.", ["Mara Ellison"]),
                         {"Mara Ellison": "앞 문맥"})
        self.assertEqual(guests("Heat", "Runner Owen Hartley joins the show.", ["Owen Hartley"]),
                         {"Owen Hartley": "뒤 문맥"})

    def test_list_of_guests(self):
        found = guests("Panel", "We are joined by Mara Ellison, Owen Hartley and Devon Achebe.",
                       ["Mara Ellison", "Owen Hartley", "Devon Achebe"])
        self.assertEqual(set(found), {"Mara Ellison", "Owen Hartley", "Devon Achebe"})

    def test_mention_is_not_a_guest(self):
        self.assertEqual(guests("Budget", "They discuss the resignation of Grace Tillman.", ["Grace Tillman"]), {})

    def test_name_in_crime_title_is_not_a_guest(self):
        body = "The story of Grace Tillman, who vanished in 1987."
        self.assertEqual(guests("Grace Tillman", body, ["Grace Tillman"], term="true crime"), {})

    def test_host_is_not_a_guest(self):
        self.assertEqual(guests("Solo", "You are joined by Priya Nandakumar.", ["Priya Nandakumar"]), {})


class News(unittest.TestCase):
    def test_each_rule(self):
        self.assertTrue(reasons("Evening Hour", "BBC News", "Society", 5, 50))
        self.assertTrue(reasons("Startup News Daily", "Someone", "Business", 5, 50))
        self.assertTrue(reasons("Hot Takes", "Someone", "Politics", 200, 100))

    def test_not_news(self):
        self.assertEqual(reasons("Calm Calendar", "Ingrid Solheim", "Education", 200, 100), [])   # 자주 올려도 정치가 아님
        self.assertEqual(reasons("Capital Hallway", "Ruth Abernathy", "Politics", 50, 350), [])   # 정치여도 주 1회
        self.assertEqual(reasons("New Politics", "Someone", "Politics", 10, 5), [])               # 회차가 적어 판단 안 함


class Decisions(unittest.TestCase):
    def setUp(self):
        self.d = SimpleNamespace(alias={"nick barrow": "nicholas barrow"}, not_person=set(), drop_all=set(),
                                 drop_in_show=[("elliot vance", "Trail")], drop_in_episode=set(), reviewed=set())
        self.shows = {1: {"title": "Trail and Miles"}, 2: {"title": "Capital Hallway"}}

    def record(self, name, show=1, evidence=None):
        return {"episode": 1, "show": show, "key": names.key(name), "name": name, "evidence": evidence or f"with {name}."}

    def test_evidence_must_be_in_the_text(self):
        texts = {1: squash("Cole speaks with Nick Barrow.")}
        kept, cut = apply_decisions([self.record("Nick Barrow", evidence="speaks with Nick Barrow."),
                                     self.record("Nick Barrow", evidence="Nick Barrow won a prize.")], self.shows, texts, self.d)
        self.assertEqual([o["person"] for o in kept], ["nicholas barrow"])
        self.assertEqual(cut["근거 문장이 원문에 없음"], 1)

    def test_drop_only_in_that_show(self):
        texts = {1: squash("with Elliot Vance.")}
        kept, _ = apply_decisions([self.record("Elliot Vance", 1), self.record("Elliot Vance", 2)], self.shows, texts, self.d)
        self.assertEqual([o["show"] for o in kept], [2])

    def test_review_lists_unread_names_across_spellings(self):
        found = [self.record("Nick Barrow", 1), self.record("Nicholas Barrow", 2), self.record("Mara Ellison", 1)]
        self.assertEqual(list(to_review(found, self.d)), ["nicholas barrow"])
        self.d.reviewed = {"nicholas barrow"}
        self.assertEqual(list(to_review(found, self.d)), [])


if __name__ == "__main__":
    unittest.main()
