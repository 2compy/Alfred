from pydantic import BaseModel
from typing import Optional
from enum import Enum
import time


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class PlaceOrderRequest(BaseModel):
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    limit_price: Optional[float] = None


class Order(BaseModel):
    id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    limit_price: Optional[float]
    fill_price: Optional[float]
    status: OrderStatus
    timestamp: float
    pnl: float = 0.0


class Position(BaseModel):
    symbol: str
    quantity: float          # positive = long, negative = short
    avg_entry_price: float
    current_price: float
    unrealized_pnl: float
    realized_pnl: float
    contract_size: float
    margin_used: float


class FuturesContract(BaseModel):
    symbol: str
    name: str
    current_price: float
    price_change: float
    price_change_pct: float
    bid: float
    ask: float
    volume: int
    open_interest: int
    contract_size: float     # value per point/tick
    margin_rate: float       # fraction of notional value
    tick_size: float
