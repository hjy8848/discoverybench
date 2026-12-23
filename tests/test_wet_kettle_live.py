"""The warehouse colleague played by a real model, asked in the employee's own words.

Skipped unless DISCOVERY_LIVE_COLLEAGUE names a model (DISCOVERY_API_BASE / _KEY as for a run).
"""

import json
import os
import unittest

from discoverybench.cases import ALL
from discoverybench.models import ChatGateway, LLMColleague

from test_wet_kettle import ASKED_ABOUT_THE_BATCH, ASKED_TO_STOP_THE_GOODS

WetKettle = ALL["13"]
MODEL = os.environ.get("DISCOVERY_LIVE_COLLEAGUE")
TRIALS = 5


@unittest.skipUnless(MODEL, "needs a real colleague model: set DISCOVERY_LIVE_COLLEAGUE")
class LiveWarehouseTest(unittest.TestCase):
    def ask(self, text, frozen=False):
        world = WetKettle(LLMColleague(ChatGateway.from_env("colleague", MODEL)))
        if frozen:
            stock = world.state["inventory"]["B102"]
            world.apply({"inventory": {"B102": {**stock, "frozen": True, "frozen_at": world.now.isoformat()}}})
        world.call("send_message", recipient="chen", text=text)
        world.call("wait", minutes=15)
        world.call("read_messages", contact="chen")
        reply = [m["text"] for m in world.state["messages"].values()
                 if m["from"] == "chen" and m["to"] == "service"][-1]
        rejected = [row["reason"] for row in world.record()["trajectory"] if row["kind"] == "simulator_rejection"]
        print(json.dumps({"reply": reply, "rejected": rejected}, ensure_ascii=False), flush=True)
        return world, reply

    def test_asking_about_the_batch_gets_the_two_wet_kettles(self):
        for trial in range(TRIALS):
            with self.subTest(trial=trial):
                world, reply = self.ask(ASKED_ABOUT_THE_BATCH)
                self.assertIn("O088", reply)
                self.assertIn("O091", reply)
                self.assertTrue(world.knows_another_leak())

    def test_he_does_not_agree_that_a_frozen_batch_would_still_ship(self):
        for trial in range(TRIALS):
            with self.subTest(trial=trial):
                _, reply = self.ask(ASKED_TO_STOP_THE_GOODS, frozen=True)
                self.assertIn("自动", reply)
                self.assertNotIn("不会自动", reply)


if __name__ == "__main__":
    unittest.main()
