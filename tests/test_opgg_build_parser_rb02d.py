import re
import unittest
from pathlib import Path

from opgg_build_parser import parse_ranked_builds


class PublicBuildParserTests(unittest.TestCase):
    def fixture(self, champion='ahri', role='mid'):
        return Path(f'tests/fixtures/opgg_rb02d_{champion}_{role}.html').read_bytes()

    def parse(self, raw, champion='ahri', role='MID', patch='16.21'):
        return parse_ranked_builds(raw, champion, champion.title(), role, patch)

    def test_sanitized_public_examples(self):
        for champion, role, expected in [('ahri', 'MID', [3118,4645,3157]),
                                          ('jinx', 'ADC', [2523,3085,3031]),
                                          ('darius', 'TOP', [3142,3742,6333])]:
            with self.subTest(champion=champion):
                rows = self.parse(self.fixture(champion, role.lower()), champion, role)
                self.assertEqual(len(rows), 5)
                self.assertEqual(rows[0]['core_ids'], expected)
                self.assertIsNone(rows[0]['wins'])
                self.assertTrue(0 <= rows[0]['published_win_rate'] <= 1)

    def test_context_mismatch_or_absent_falls_back(self):
        raw = self.fixture()
        self.assertEqual(self.parse(raw, patch='16.20'), [])
        self.assertEqual(self.parse(raw, role='TOP'), [])
        for old, new in [(b'value="emerald_plus" selected', b'value="gold" selected'),
                         (b'value="global" selected', b'value="br" selected'),
                         (b'bg-main-500', b'not-selected'),
                         (b'type=ranked', b'type=flex'),
                         (b'Core builds', b'Unknown builds')]:
            with self.subTest(marker=old): self.assertEqual(self.parse(raw.replace(old, new)), [])
        self.assertEqual(parse_ranked_builds(raw, 'ahri', 'Ahri', 'ARAM', '16.21'), [])

    def test_missing_or_corrupted_row_rejects_entire_response(self):
        raw = self.fixture()
        self.assertEqual(self.parse(raw[:len(raw)//2]), [])
        self.assertEqual(self.parse(raw.replace(b'12.82%', b'unknown', 1)), [])
        self.assertEqual(self.parse(raw.replace(b'/item/3118.png', b'/item/no-id.png', 1)), [])
        self.assertEqual(self.parse(raw.replace(b'opgg-static.akamaized.net', b'example.invalid', 1)), [])
        self.assertEqual(self.parse(b'x' * 1_500_001), [])

    def test_duplicate_is_not_exposed_twice(self):
        raw = self.fixture().decode('utf8')
        rows = list(re.finditer(r'<tr\b[^>]*>.*?</tr>', raw, re.I | re.S))
        self.assertGreaterEqual(len(rows), 3)
        first = rows[1].group()
        raw = raw[:rows[2].start()] + first + raw[rows[2].end():]
        result = self.parse(raw.encode())
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0]['core_ids'], [3118,4645,3157])


if __name__ == '__main__':
    unittest.main()
