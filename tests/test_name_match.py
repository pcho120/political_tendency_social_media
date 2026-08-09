import unittest

from match_profiles import name_match


class TestNameMatch(unittest.TestCase):
    def test_exact_full_name(self):
        self.assertEqual(name_match("Mark", "Smith", "Mark Smith"), 100)

    def test_first_last_with_middle(self):
        # display has middle initial/name but first and last align
        self.assertEqual(name_match("Mark", "Smith", "Mark A. Smith"), 90)

    def test_initial_and_last(self):
        # initial forms like "M Smith" or "M. Smith" should map to 75
        self.assertEqual(name_match("Mark", "Smith", "M Smith"), 75)
        self.assertEqual(name_match("Mark", "Smith", "M. Smith"), 75)

    def test_last_name_only(self):
        # last-name-only is weak (40)
        self.assertEqual(name_match("Mark", "Smith", "Smith"), 40)

    def test_no_match(self):
        # completely different name
        self.assertEqual(name_match("Mark", "Smith", "Thomas Giblin"), 0)

    def test_nickname_first_name(self):
        # common nicknames should be accepted as first+last (90)
        self.assertEqual(name_match("Robert", "Smith", "Bob Smith"), 90)
        self.assertEqual(name_match("William", "Jones", "Bill Jones"), 90)
        self.assertEqual(name_match("Thomas", "Brown", "Tom Brown"), 90)


if __name__ == "__main__":
    unittest.main()
