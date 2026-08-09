import unittest

from match_profiles import stage1_score, apply_stage2


class TestScoringPipeline(unittest.TestCase):
    def test_stage1_gating_no_name(self):
        # If display name doesn't match the lawyer, stage1 should return 0
        s = stage1_score(
            handle="jdoe",
            display_name="John Doe",
            snippet="Partner at Latham & Watkins",
            first="Mark",
            last="Smith",
            firm_keyword="Latham",
        )
        self.assertEqual(s, 0)

    def test_stage2_auto_accept(self):
        # Simulate a scored candidate and a matching X profile that should be accepted
        intermediate = {
            "first": "Mark",
            "last": "Smith",
            "firm_keyword": "Latham",
            "to_validate": ["jdoe"],
            "_scored": [{"handle": "jdoe", "score": 60}],
        }

        profile_map = {
            "jdoe": {
                "username": "jdoe",
                "name": "Mark Smith",
                "description": "Partner at Latham & Watkins",
                "verified": True,
                "public_metrics": {"followers_count": 200, "tweet_count": 20},
                "created_at": "2020-01-01T00:00:00Z",
            }
        }

        out = apply_stage2(intermediate, profile_map)
        # Should be either accepted or review for a strong matching profile
        self.assertIn(out["match_status"], {"accepted", "review"})


if __name__ == "__main__":
    unittest.main()
