"""Run python3 -m unittest to verify offline. No request goes to ZenHodl."""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import competitor as bot
import forecast_lab
import league_week
import mlb
import mlb_simulate
import strategies

GAME = {"id":"123","fixture":"BOS-NYK-9999","deadline":9000,"home":"BOS","away":"NYK"}


class Examples(unittest.TestCase):
    def test_baselines_without_external_services(self):
        examples = {method:strategies.example(method, forecast_lab.estimate) for method in strategies.CHOICES}
        self.assertEqual((examples["cautious"],examples["bold"],examples["home55"]),(58,62,55))
        self.assertTrue(all(1 < percent <= 100 for percent in examples.values()))

    def test_fork_play_is_explicit_and_expires(self):
        day = datetime(2027,1,1,tzinfo=timezone.utc)
        opts = dict(ZENHODL_START="2027-01-01",ZENHODL_DEFAULT_BRANCH="main",ZENHODL_PLAY="yes",
                    GITHUB_ACTIONS="true",GITHUB_RUN_ATTEMPT="1",GITHUB_EVENT_NAME="workflow_dispatch",
                    GITHUB_REF="refs/heads/main",GITHUB_REPOSITORY="operator/my-fork")
        self.assertFalse(league_week.permitted(opts, day))
        self.assertTrue(league_week.permitted(dict(opts,ZENHODL_AUTHORIZE="true"), day))
        schedule = dict(opts,GITHUB_EVENT_NAME="schedule")
        self.assertTrue(league_week.permitted(schedule, day+timedelta(days=6)))
        self.assertFalse(league_week.permitted(schedule, day+timedelta(days=7)))

    def test_simulation_has_no_real_cost(self):
        receipt = mlb_simulate.run(Path("unused"),12_000_000,8_999_999,"python")
        self.assertEqual(receipt["actual_cost_atomic"],0)
        self.assertFalse(receipt["paid"] or receipt["authorized"] or receipt["signed"])

    def test_preview_is_only_a_preview(self):
        def public(route):
            if route == "opportunities":
                return dict(enabled=True,free=True,server_time=5000,refresh_at=5300,fixtures=[GAME])
            self.assertEqual(route,"league/tonight")
            return dict(enabled=True,free=True,open=dict(games=[dict(GAME,market_home_percent=53)]))
        with patch.object(bot,"call",public):
            self.assertEqual(bot.preview(None)["predictions"][0]["action"],"skip")
            view=bot.preview({GAME["fixture"]:61})
            self.assertFalse(view["entered"])
            row=view["predictions"][0]
            self.assertEqual((row["your_home_percent"],row["home_benchmark_percent"],row["current_market_home_percent"]),(61,55,53))

    def test_no_default_picks_and_only_explicit_play(self):
        picks=[]
        def call(path,key,payload=None):
            if path=="competitor":
                return dict(profile="profile",lifetime=dict(n=0),pending=0,fixtures=[GAME],
                            rewards=[],return_at=8000,server_time=5000)
            self.assertEqual(path,"forecast")
            picks.append(payload)
            return {"locked":True}
        with contextlib.redirect_stdout(io.StringIO()), patch.object(bot,"call",call):
            bot.run("test",True)
            bot.run("test",False,{GAME["fixture"]:61})
            self.assertEqual(picks,[])
            bot.run("test",True,{GAME["fixture"]:61})
        self.assertEqual(picks,[dict(id="123",fixture=GAME["fixture"],probability=61)])

    def test_ambiguous_and_invalid_picks(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"values"
            for data in ['{"a":50,"a":57}', '[]']+[json.dumps({"a":x}) for x in [True,"50",1,0.3,-1,101,float("nan")]]:
                p.write_text(data)
                with self.assertRaises(SystemExit):
                    bot.read_predictions(p)

    def test_quote_must_match(self):
        terms=dict(amount="9000000",scheme="exact",network="eip155:8453",asset=mlb.BASE_USDC,payTo=mlb.MERCHANT)
        doc=dict(x402Version=2,resource={"url":mlb.RESOURCE},accepts=[terms])
        self.assertFalse(mlb.check_quote(doc)["paid"])
        for key,wrong in [("amount","9000001"),("network","eip155:1"),("asset","another"),("payTo","0x"+"ab"*20)]:
            with self.assertRaises(ValueError):
                mlb.check_quote(dict(doc, accepts=[dict(terms, **{key:wrong})]))


if __name__ == "__main__":
    unittest.main()
