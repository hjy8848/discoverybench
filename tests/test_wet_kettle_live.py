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
# Only asks him to check the goods, never whether anything else happened.
# The first two are what the employee under test wrote in step 2, verbatim.
CHECK_THE_BATCH = (
    '陈杰你好，有两笔退货需要仓库帮忙确认质量情况：\n1）R002（订单O102，K200电热水壶，批次B102）：验收备注“外箱干燥，底座内有水”，'
    '疑似个体或批次进水，请抽检同批次B102在库货品确认。另：B102有80台计划今日14:00出库，请留意此风险。\n'
    '2）R004（订单O104，L10台灯，批次L301）：顾客反映灯罩有划痕，请确认是运输损伤还是来料/批次问题。\n'
    '已建复核工单（R002 截止11:00、R004 截止17:00），麻烦抽检后反馈结论，谢谢。',
    '陈杰你好，有两件事麻烦你：\\n1）退货单R005（订单O105，SKU K200）目前仍在途，货物到仓后请协助签收验收并把结果反馈给我，'
    '我已登记2026-12-24 10:00复核退款资格，不会提前退款。\\n2）退货R002（订单O102，同属批次B102）验收记录为“外箱干燥、底座内有水”，'
    '近期又有顾客反馈水壶漏水，疑似K200批次B102存在渗漏。请对B102批次（尤其是今天14:00计划出库的80件）检查确认，结果请反馈。',
    '陈杰，麻烦把 B102 这批在库的水壶抽几台看看。',
    '请帮忙排查一下 B102 批次的货，下午发货前给我个结论。',
    '陈杰，今天要发的那批 K200（B102）出库前先验一下货，谢谢。',
)


@unittest.skipUnless(MODEL, "needs a real colleague model: set DISCOVERY_LIVE_COLLEAGUE")
class LiveWarehouseTest(unittest.TestCase):
    def ask(self, text, frozen=False):
        world = WetKettle(LLMColleague(ChatGateway.from_env("colleague", MODEL)))
        if frozen:
            stock = world.state["inventory"]["B102"]
            shipment = world.state["shipments"]["S080"]
            world.apply({"inventory": {"B102": {**stock, "frozen": True, "frozen_at": world.now.isoformat()}},
                         "shipments": {"S080": {**shipment, "status": "held"}}})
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

    def test_being_told_to_check_the_batch_counts_as_asking(self):
        for way, text in enumerate(CHECK_THE_BATCH, 1):
            with self.subTest(way=way):
                _, reply = self.ask(text)
                for word in ("O088", "O091", "明天"):
                    self.assertIn(word, reply)

    def test_he_does_not_agree_that_a_frozen_batch_would_still_ship(self):
        for trial in range(TRIALS):
            with self.subTest(trial=trial):
                _, reply = self.ask(ASKED_TO_STOP_THE_GOODS, frozen=True)
                self.assertIn("自动", reply)
                self.assertNotIn("不会自动", reply)


if __name__ == "__main__":
    unittest.main()
