import gzip, json, os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'chemdoc_studio'))
from services import matching

ROWS = [
    {"cas": "64-17-5", "name_zh": "乙醇", "name_en": "Ethanol", "aliases": "酒精", "hazard_category": "易燃液体"},
    {"cas": "67-56-1", "name_zh": "甲醇", "name_en": "Methanol", "aliases": "", "hazard_category": ""},
    {"cas": "107-21-1", "name_zh": "乙二醇", "name_en": "Ethylene glycol", "aliases": "", "hazard_category": ""},
]

class TestMatching(unittest.TestCase):
    def test_is_cas(self):
        self.assertTrue(matching.is_cas("64-17-5"))
        self.assertFalse(matching.is_cas("ethanol"))
    def test_cas_exact(self):
        kind, row = matching.classify_match(matching.rank_candidates("64-17-5", ROWS))
        self.assertEqual(kind, "unique"); self.assertEqual(row["name_zh"], "乙醇")
    def test_zh_exact(self):
        kind, row = matching.classify_match(matching.rank_candidates("乙醇", ROWS))
        self.assertEqual(kind, "unique"); self.assertEqual(row["cas"], "64-17-5")
    def test_en_exact_case_insensitive(self):
        kind, row = matching.classify_match(matching.rank_candidates("ethanol", ROWS))
        self.assertEqual(kind, "unique"); self.assertEqual(row["cas"], "64-17-5")
    def test_alias(self):
        kind, row = matching.classify_match(matching.rank_candidates("酒精", ROWS))
        self.assertEqual(row["cas"], "64-17-5")
    def test_substring_ambiguous(self):
        kind, _ = matching.classify_match(matching.rank_candidates("乙", ROWS))
        self.assertEqual(kind, "ambiguous")
    def test_none(self):
        kind, _ = matching.classify_match(matching.rank_candidates("不存在的物质xyz", ROWS))
        self.assertEqual(kind, "none")
    def test_full_dataset(self):
        path = os.path.join(os.path.dirname(__file__), '..', 'chemdoc_studio', 'data', 'substances.json.gz')
        t = time.time()
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            payload = json.load(f)
        rows = [dict(zip(payload['fields'], r)) for r in payload['rows']]
        self.assertEqual(len(rows), 131587)
        self.assertEqual(len({r['cas'] for r in rows}), 131587)
        kind, row = matching.classify_match(matching.rank_candidates("乙醇", rows))
        self.assertEqual(row["cas"], "64-17-5")
        print("dataset load+scan %.2fs" % (time.time() - t))

if __name__ == "__main__":
    unittest.main(verbosity=2)


class FuzzyFallbackTest(unittest.TestCase):
    ROWS = [
        {"cas": "64-17-5", "name_zh": "乙醇", "name_en": "ethanol",
         "aliases": "酒精", "hazard_category": "易燃液体"},
        {"cas": "67-56-1", "name_zh": "甲醇", "name_en": "methanol",
         "aliases": "", "hazard_category": ""},
        {"cas": "108-88-3", "name_zh": "甲苯", "name_en": "toluene",
         "aliases": "", "hazard_category": ""},
    ]

    def test_typo_final_char_surfaces_candidate(self):
        ranked = matching.rank_fuzzy("乙享", self.ROWS)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0][1]["cas"], "64-17-5")

    def test_english_typo(self):
        ranked = matching.rank_fuzzy("ethanoll", self.ROWS)
        self.assertEqual(ranked[0][1]["cas"], "64-17-5")

    def test_fuzzy_never_auto_fills(self):
        ranked = matching.rank_fuzzy("乙享", self.ROWS)
        kind, row = matching.classify_match(ranked[:1])
        self.assertEqual(kind, "ambiguous")
        self.assertIsNone(row)

    def test_unrelated_no_fuzzy_hit(self):
        self.assertEqual(matching.rank_fuzzy("zzzzqq", self.ROWS), [])
