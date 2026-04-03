import asyncio
import json
import time
from contextlib import asynccontextmanager
from typing import Set

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from market_data import MarketDataEngine, CONTRACTS
from models import PlaceOrderRequest, OrderStatus
from trading_engine import TradingEngine

# ---------------------------------------------------------------------------
# App state
# ---------------------------------------------------------------------------
market = MarketDataEngine()
engine = TradingEngine(market)
connected_clients: Set[WebSocket] = set()
latest_market: dict = {}


async def broadcast(data: dict):
    dead = set()
    msg = json.dumps(data)
    for ws in connected_clients:
        try:
            await ws.send_text(msg)
        except Exception:
            dead.add(ws)
    connected_clients.difference_update(dead)


async def market_loop():
    while True:
        await asyncio.sleep(1)
        tick_data = market.tick()
        latest_market.update(tick_data)
        engine.check_limit_orders()
        engine.update_positions()

        await broadcast({
            "type": "market_update",
            "data": tick_data,
            "account": engine.account_snapshot(),
            "positions": {s: p.model_dump() for s, p in engine.positions.items()},
            "pending_orders": [o.model_dump() for o in engine.pending_limit_orders],
        })


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Do an initial tick so prices are populated
    initial = market.tick()
    latest_market.update(initial)
    task = asyncio.create_task(market_loop())
    yield
    task.cancel()


app = FastAPI(title="Alfred Futures Trader", lifespan=lifespan)


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/api/contracts")
def get_contracts():
    return {"contracts": list(CONTRACTS.keys()), "details": CONTRACTS}


@app.get("/api/market")
def get_market():
    return {"data": latest_market}


@app.get("/api/account")
def get_account():
    engine.update_positions()
    return {
        "account": engine.account_snapshot(),
        "positions": {s: p.model_dump() for s, p in engine.positions.items()},
        "pending_orders": [o.model_dump() for o in engine.pending_limit_orders],
        "order_history": [o.model_dump() for o in engine.orders[-50:]],
    }


@app.post("/api/order")
def place_order(req: PlaceOrderRequest):
    try:
        order = engine.place_order(req)
        engine.update_positions()
        return {
            "order": order.model_dump(),
            "account": engine.account_snapshot(),
            "positions": {s: p.model_dump() for s, p in engine.positions.items()},
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/order/{order_id}")
def cancel_order(order_id: str):
    ok = engine.cancel_order(order_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Order not found or already filled")
    return {"cancelled": order_id}


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    connected_clients.add(ws)
    # Send current state immediately
    await ws.send_text(json.dumps({
        "type": "init",
        "data": latest_market,
        "account": engine.account_snapshot(),
        "positions": {s: p.model_dump() for s, p in engine.positions.items()},
        "pending_orders": [o.model_dump() for o in engine.pending_limit_orders],
        "order_history": [o.model_dump() for o in engine.orders[-50:]],
    }))
    try:
        while True:
            await ws.receive_text()   # keep alive; client can send pings
    except WebSocketDisconnect:
        connected_clients.discard(ws)


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def index():
    with open("static/index.html") as f:
        return f.read()


app.mount("/static", StaticFiles(directory="static"), name="static")
