"""Run python3 -m unittest to verify offline. No request goes to ZenHodl."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import competitor as bot
import mlb

GAME = {"id":"123","fixture":"BOS-NYK-9999","deadline":9000,"home":"BOS","away":"NYK"}


class Examples(unittest.TestCase):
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
