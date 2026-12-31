import unittest

from tools.tracker.names import names_match, normalize_name


class NameTests(unittest.TestCase):
    def test_aliases(self):
        self.assertTrue(names_match("UConn", "Connecticut"))
        self.assertTrue(names_match("NC State", "North Carolina State"))
        self.assertTrue(names_match("St Johns", "St. John's"))
        self.assertTrue(names_match("Saint Mary's", "Saint Marys"))
        self.assertTrue(names_match("Miami (FL)", "Miami"))
        self.assertTrue(names_match("Grambling State", "Grambling"))
        self.assertTrue(names_match("Saint Francis", "St. Francis (PA)"))
        self.assertTrue(names_match("Ole Miss", "Mississippi"))
        self.assertTrue(names_match("VCU", "Virginia Commonwealth"))
        self.assertEqual(normalize_name("Hawai'i"), "hawaii")


if __name__ == "__main__":
    unittest.main()
