"""예시 데이터로 처음부터 끝까지 돌린 결과를 확인한다. DB가 필요하다 (docker compose up -d --wait)."""
import unittest

import psycopg

import run_sample
from kg.check_graph import checks
from kg.db import connect
from kg.find_path import find_channel, find_path

try:
    connect().close()
    DB = True
except psycopg.OperationalError:
    DB = False


@unittest.skipUnless(DB, "DB에 접속할 수 없어 건너뜀")
class Sample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.failed = run_sample.main()
        cls.conn = connect()

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def people(self):
        return [r[0] for r in self.conn.execute("select name from kg.entity where kind = 'person' order by name")]

    def path(self, a, b):
        steps = find_path(self.conn, find_channel(self.conn, a), find_channel(self.conn, b))
        return [person for _, person, *_ in steps]

    def test_checks_pass(self):
        self.assertEqual(self.failed, 0)

    def test_same_name_different_people(self):
        self.assertEqual(self.people().count("Owen Hartley"), 2)
        self.assertNotIn("Owen Hartley", self.path("Founders Corner", "Trail and Miles"))

    def test_two_spellings_one_person(self):
        self.assertIn("Nicholas Barrow", self.people())
        self.assertNotIn("Nick Barrow", self.people())

    def test_mentions_are_left_out(self):
        self.assertFalse({"Grace Tillman", "Elliot Vance"} & set(self.people()))

    def test_path_uses_the_fewest_people(self):
        self.assertEqual(self.path("Founders Corner", "Capital Hallway"), ["Mara Ellison", "Devon Achebe"])

    def test_no_path(self):
        self.assertEqual(self.path("Founders Corner", "Quiet Kitchen"), [])

    def test_check_fails_when_a_bridge_was_not_read(self):
        with self.conn.transaction(force_rollback=True):
            self.conn.execute("update kg.fact set status = '자동' where rel = 'guest_in'")
            result = dict(checks(self.conn))
        self.assertFalse(result["두 채널을 잇는 사람은 모두 근거 문장을 확인했다"])


if __name__ == "__main__":
    unittest.main()
