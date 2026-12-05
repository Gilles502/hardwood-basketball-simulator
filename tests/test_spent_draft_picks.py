"""After the draft, until the new season ages the pick table, year 1 is the draft just held: its picks are spent.

They used to stay in the team's Draft Picks folders (the 'next' draft showed last draft's picks, traded ones
included) and in the trade asset lists."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import runtime_state
from main import team_future_picks
from trades.trade_validator import TradeValidator


def league():
    """Team A holds B's first in the draft just held (year 1) and its own picks after that."""
    own = {y: {"R1-A": "A", "R2-A": "A", "R1-B": "B", "R2-B": "B"} for y in range(1, 6)}
    own[1]["R1-B"] = "A"
    return SimpleNamespace(starting_year=2002, season_number=25, pick_ownership=own, pick_protections={})


class SpentDraftPicksTests(unittest.TestCase):
    def tearDown(self):
        runtime_state.register()  # back to "no server"

    def test_before_the_draft_the_next_folder_is_the_coming_draft(self):
        runtime_state.register(league_state=lambda: "PLAYOFFS_END")
        folders = team_future_picks(league(), SimpleNamespace(nome="A"))
        self.assertEqual([f["year"] for f in folders], [2027, 2028, 2029, 2030, 2031])
        self.assertEqual(folders[0]["year_offset"], 1)
        self.assertEqual(len([p for p in folders[0]["owned"] if p["round"] == 1]), 2)

    def test_after_the_draft_the_spent_picks_are_gone(self):
        for phase in runtime_state.POST_DRAFT_PHASES:
            runtime_state.register(league_state=lambda phase=phase: phase)
            folders = team_future_picks(league(), SimpleNamespace(nome="A"))
            self.assertEqual([f["year"] for f in folders], [2028, 2029, 2030, 2031, 2032], phase)
            self.assertEqual([f["year_offset"] for f in folders], [1, 2, 3, 4, 5], phase)
            firsts = [p for p in folders[0]["owned"] if p["round"] == 1]
            self.assertEqual([p["original_owner"] for p in firsts], ["A"], phase)
            # The fifth draft does not exist in the table yet: every team holds its own two picks there.
            self.assertEqual(sorted((p["round"], p["is_own"]) for p in folders[4]["owned"]), [(1, True), (2, True)])

    def test_a_spent_pick_cannot_be_traded(self):
        runtime_state.register(league_state=lambda: "OFFSEASON_UFA_START")
        reason = TradeValidator._check_pick_not_drafted(["1:R1-B", "2:R1-A"])
        self.assertIn("R1-B", reason)
        self.assertIsNone(TradeValidator._check_pick_not_drafted(["2:R1-A"]))

    def test_stepien_rule_skips_the_spent_year(self):
        # A gave away its firsts in the draft just held and the next one; it keeps the three after that.
        torneo = SimpleNamespace(pick_ownership={1: {"R1-A": "B"}, 2: {"R1-A": "B"}, 3: {"R1-A": "A"},
                                                 4: {"R1-A": "A"}, 5: {"R1-A": "A"}})
        runtime_state.register(league_state=lambda: "OFFSEASON_UFA_START")
        ok, reason = TradeValidator.check_stepien_rule(torneo, "A", ["5:R1-A"])
        self.assertTrue(ok, reason)   # the spent year does not pair with year 2


if __name__ == "__main__":
    unittest.main()
