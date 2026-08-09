import unittest
from match_profiles import extract_candidates, stage1_score, apply_stage2


class TestPipelineFixture(unittest.TestCase):
    def test_pipeline_gating_and_stage2(self):
        # Build fake Serper response with one candidate for Mark Smith
        data = {
            "organic": [
                {
                    "link": "https://x.com/MarkSmith",
                    "title": "Mark Smith",
                    "snippet": "Partner at Latham & Watkins",
                }
            ]
        }

        candidates = extract_candidates(data)
        self.assertEqual(len(candidates), 1)
        c = candidates[0]

        s1 = stage1_score(c["handle"], c["display_name"], c["snippet"],
                          "Mark", "Smith", "Latham")

        # Name should gate and provide base points; firm and partner add more
        self.assertGreaterEqual(s1, 80)

        # Now simulate X API profile matching Mark Smith
        profile_map = {
            "marksmith": {
                "username": "marksmith",
                "name": "Mark Smith",
                "description": "Partner at Latham & Watkins",
                "verified": True,
                "public_metrics": {"followers_count": 150, "tweet_count": 30},
                "created_at": "2019-06-01T00:00:00Z",
            }
        }

        intermediate = {
            "first": "Mark",
            "last": "Smith",
            "firm_keyword": "Latham",
            "to_validate": [c["handle"]],
            "_scored": [{"handle": c["handle"], "score": s1}],
        }

        out = apply_stage2(intermediate, profile_map)
        self.assertEqual(out["match_status"], "accepted")


if __name__ == "__main__":
    unittest.main()
