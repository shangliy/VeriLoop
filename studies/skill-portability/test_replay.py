import unittest
from pathlib import Path

from task.environment.replay import read_registry, replay


class ReplayTest(unittest.TestCase):
    def test_unpinned_input(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            read_registry(Path(__file__))

    def test_routing(self):
        def pair(model, harness, family, change):
            key = (model, harness, family)
            return {(key, "No Skills"): 1, (key, "With Skills"): 1 + change}

        def group(native, target):
            return {
                **pair("GPT-5.5", "Codex", "openai", native),
                **pair("GPT-5.5", "OpenHands", "openai", target),
                **pair("sibling", "OpenHands", "openai", 2),
                **pair("other", "OpenHands", "google", -1),
            }

        counts, rows = replay({"tie": group(0, -1), "flip": group(-1, 2)}, "gpt")
        self.assertEqual(counts["peers"], 1)
        self.assertEqual(counts["opposite"], 1)
        self.assertEqual(counts["nonzero"], 1)
        self.assertEqual(counts["A_loss"], 2)
        self.assertEqual(counts["B_gain"], 1)
        self.assertEqual([r["A"] for r in rows], [1, 0])
        self.assertEqual([r["B"] for r in rows], [1, 1])


if __name__ == "__main__":
    unittest.main()
