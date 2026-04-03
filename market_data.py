import random
import math
import time
from typing import Dict


# Seed prices and contract specs for popular futures
CONTRACTS: Dict[str, dict] = {
    "ES": {
        "name": "E-mini S&P 500",
        "base_price": 5280.25,
        "contract_size": 50.0,    # $50 per point
        "margin_rate": 0.05,
        "tick_size": 0.25,
        "volatility": 0.0008,
        "drift": 0.00002,
    },
    "NQ": {
        "name": "E-mini Nasdaq-100",
        "base_price": 18420.50,
        "contract_size": 20.0,    # $20 per point
        "margin_rate": 0.05,
        "tick_size": 0.25,
        "volatility": 0.001,
        "drift": 0.00003,
    },
    "CL": {
        "name": "Crude Oil WTI",
        "base_price": 82.45,
        "contract_size": 1000.0,  # 1000 barrels
        "margin_rate": 0.08,
        "tick_size": 0.01,
        "volatility": 0.0012,
        "drift": 0.0,
    },
    "GC": {
        "name": "Gold",
        "base_price": 2340.80,
        "contract_size": 100.0,   # 100 troy oz
        "margin_rate": 0.05,
        "tick_size": 0.10,
        "volatility": 0.0006,
        "drift": 0.00001,
    },
    "SI": {
        "name": "Silver",
        "base_price": 27.35,
        "contract_size": 5000.0,  # 5000 troy oz
        "margin_rate": 0.07,
        "tick_size": 0.005,
        "volatility": 0.0015,
        "drift": 0.0,
    },
    "BTC": {
        "name": "Bitcoin Futures",
        "base_price": 68500.00,
        "contract_size": 5.0,     # 5 BTC
        "margin_rate": 0.10,
        "tick_size": 5.0,
        "volatility": 0.002,
        "drift": 0.00005,
    },
    "ETH": {
        "name": "Ether Futures",
        "base_price": 3280.00,
        "contract_size": 50.0,    # 50 ETH
        "margin_rate": 0.10,
        "tick_size": 0.05,
        "volatility": 0.0025,
        "drift": 0.00005,
    },
    "ZB": {
        "name": "US 30-Year T-Bond",
        "base_price": 118.50,
        "contract_size": 1000.0,  # $1000 per point
        "margin_rate": 0.03,
        "tick_size": 0.03125,
        "volatility": 0.0003,
        "drift": -0.00001,
    },
    "6E": {
        "name": "Euro FX",
        "base_price": 1.0825,
        "contract_size": 125000.0,
        "margin_rate": 0.02,
        "tick_size": 0.00005,
        "volatility": 0.0004,
        "drift": 0.0,
    },
    "ZC": {
        "name": "Corn",
        "base_price": 445.25,
        "contract_size": 50.0,    # $50 per bushel (5000 bushels)
        "margin_rate": 0.06,
        "tick_size": 0.25,
        "volatility": 0.0009,
        "drift": 0.0,
    },
}


class MarketDataEngine:
    def __init__(self):
        self.prices: Dict[str, float] = {
            sym: info["base_price"] for sym, info in CONTRACTS.items()
        }
        self.open_prices: Dict[str, float] = dict(self.prices)
        self.volumes: Dict[str, int] = {sym: random.randint(10000, 200000) for sym in CONTRACTS}
        self.open_interests: Dict[str, int] = {sym: random.randint(50000, 500000) for sym in CONTRACTS}
        self._step = 0

    def tick(self) -> Dict[str, dict]:
        """Advance simulation by one tick using geometric Brownian motion."""
        self._step += 1
        updates = {}
        for sym, info in CONTRACTS.items():
            price = self.prices[sym]
            drift = info["drift"]
            vol = info["volatility"]

            # GBM step
            shock = random.gauss(0, 1)
            pct_change = drift + vol * shock
            new_price = price * (1 + pct_change)

            # Round to tick size
            tick = info["tick_size"]
            new_price = round(round(new_price / tick) * tick, 10)
            new_price = max(new_price, tick)

            spread = tick * random.randint(1, 3)
            bid = new_price - spread / 2
            ask = new_price + spread / 2

            self.prices[sym] = new_price
            self.volumes[sym] += random.randint(50, 500)

            change = new_price - self.open_prices[sym]
            change_pct = (change / self.open_prices[sym]) * 100

            updates[sym] = {
                "symbol": sym,
                "name": info["name"],
                "current_price": round(new_price, 6),
                "bid": round(bid, 6),
                "ask": round(ask, 6),
                "price_change": round(change, 6),
                "price_change_pct": round(change_pct, 4),
                "volume": self.volumes[sym],
                "open_interest": self.open_interests[sym],
                "contract_size": info["contract_size"],
                "margin_rate": info["margin_rate"],
                "tick_size": info["tick_size"],
            }
        return updates

    def get_price(self, symbol: str) -> float:
        return self.prices.get(symbol, 0.0)

    def get_ask(self, symbol: str) -> float:
        info = CONTRACTS.get(symbol, {})
        tick = info.get("tick_size", 0.01)
        return self.prices.get(symbol, 0.0) + tick

    def get_bid(self, symbol: str) -> float:
        info = CONTRACTS.get(symbol, {})
        tick = info.get("tick_size", 0.01)
        return self.prices.get(symbol, 0.0) - tick

    def get_contract_info(self, symbol: str) -> dict:
        return CONTRACTS.get(symbol, {})
