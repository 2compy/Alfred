import uuid
import time
from typing import Dict, List, Optional
from models import Order, OrderSide, OrderType, OrderStatus, Position, PlaceOrderRequest
from market_data import MarketDataEngine, CONTRACTS


INITIAL_BALANCE = 100_000.0


class TradingEngine:
    def __init__(self, market: MarketDataEngine):
        self.market = market
        self.cash: float = INITIAL_BALANCE
        self.positions: Dict[str, Position] = {}
        self.orders: List[Order] = []
        self.pending_limit_orders: List[Order] = []
        self.total_realized_pnl: float = 0.0

    # ------------------------------------------------------------------
    # Order placement
    # ------------------------------------------------------------------

    def place_order(self, req: PlaceOrderRequest) -> Order:
        symbol = req.symbol.upper()
        if symbol not in CONTRACTS:
            raise ValueError(f"Unknown symbol: {symbol}")
        if req.quantity <= 0:
            raise ValueError("Quantity must be positive")
        if req.order_type == OrderType.LIMIT and req.limit_price is None:
            raise ValueError("Limit price required for LIMIT orders")

        order = Order(
            id=str(uuid.uuid4())[:8],
            symbol=symbol,
            side=req.side,
            order_type=req.order_type,
            quantity=req.quantity,
            limit_price=req.limit_price,
            fill_price=None,
            status=OrderStatus.PENDING,
            timestamp=time.time(),
        )

        if req.order_type == OrderType.MARKET:
            self._fill_order(order)
        else:
            self.pending_limit_orders.append(order)
            self.orders.append(order)

        return order

    def _fill_order(self, order: Order):
        symbol = order.symbol
        if order.side == OrderSide.BUY:
            fill_price = self.market.get_ask(symbol)
        else:
            fill_price = self.market.get_bid(symbol)

        info = CONTRACTS[symbol]
        contract_size = info["contract_size"]
        notional = fill_price * contract_size * order.quantity
        margin_needed = notional * info["margin_rate"]

        # Check buying power (simplified: require margin)
        if order.side == OrderSide.BUY:
            if margin_needed > self.available_margin():
                order.status = OrderStatus.REJECTED
                self.orders.append(order)
                return

        order.fill_price = round(fill_price, 6)
        order.status = OrderStatus.FILLED
        order.timestamp = time.time()

        self._apply_fill(order)
        if order not in self.orders:
            self.orders.append(order)

    def _apply_fill(self, order: Order):
        symbol = order.symbol
        side_sign = 1 if order.side == OrderSide.BUY else -1
        qty_delta = order.quantity * side_sign
        fill_price = order.fill_price
        info = CONTRACTS[symbol]
        contract_size = info["contract_size"]
        margin_rate = info["margin_rate"]

        pos = self.positions.get(symbol)
        if pos is None:
            # Open new position
            self.positions[symbol] = Position(
                symbol=symbol,
                quantity=qty_delta,
                avg_entry_price=fill_price,
                current_price=fill_price,
                unrealized_pnl=0.0,
                realized_pnl=0.0,
                contract_size=contract_size,
                margin_used=abs(qty_delta) * fill_price * contract_size * margin_rate,
            )
        else:
            existing_qty = pos.quantity
            new_qty = existing_qty + qty_delta

            if new_qty == 0:
                # Close position entirely
                pnl = (fill_price - pos.avg_entry_price) * existing_qty * contract_size
                self.total_realized_pnl += pnl
                self.cash += pnl
                order.pnl = round(pnl, 2)
                del self.positions[symbol]
            elif (existing_qty > 0 and qty_delta < 0) or (existing_qty < 0 and qty_delta > 0):
                # Partial close or flip
                closed_qty = min(abs(existing_qty), abs(qty_delta))
                pnl = (fill_price - pos.avg_entry_price) * closed_qty * (1 if existing_qty > 0 else -1) * contract_size
                self.total_realized_pnl += pnl
                self.cash += pnl
                order.pnl = round(pnl, 2)

                if abs(new_qty) < 1e-9:
                    del self.positions[symbol]
                else:
                    # Flip: remaining is a new position at fill price
                    pos.quantity = new_qty
                    pos.avg_entry_price = fill_price
                    pos.realized_pnl += pnl
                    pos.margin_used = abs(new_qty) * fill_price * contract_size * margin_rate
            else:
                # Adding to position — recalculate avg entry
                total_cost = pos.avg_entry_price * abs(existing_qty) + fill_price * abs(qty_delta)
                pos.quantity = new_qty
                pos.avg_entry_price = total_cost / abs(new_qty)
                pos.margin_used = abs(new_qty) * fill_price * contract_size * margin_rate

    # ------------------------------------------------------------------
    # Check pending limit orders
    # ------------------------------------------------------------------

    def check_limit_orders(self):
        still_pending = []
        for order in self.pending_limit_orders:
            price = self.market.get_price(order.symbol)
            triggered = False
            if order.side == OrderSide.BUY and price <= order.limit_price:
                triggered = True
            elif order.side == OrderSide.SELL and price >= order.limit_price:
                triggered = True

            if triggered:
                order.fill_price = order.limit_price
                order.status = OrderStatus.FILLED
                order.timestamp = time.time()
                self._apply_fill(order)
            else:
                still_pending.append(order)
        self.pending_limit_orders = still_pending

    def cancel_order(self, order_id: str) -> bool:
        for order in self.pending_limit_orders:
            if order.id == order_id:
                order.status = OrderStatus.CANCELLED
                self.pending_limit_orders.remove(order)
                return True
        return False

    # ------------------------------------------------------------------
    # Mark-to-market
    # ------------------------------------------------------------------

    def update_positions(self):
        for symbol, pos in self.positions.items():
            price = self.market.get_price(symbol)
            pos.current_price = price
            pos.unrealized_pnl = round(
                (price - pos.avg_entry_price) * pos.quantity * pos.contract_size, 2
            )

    # ------------------------------------------------------------------
    # Account metrics
    # ------------------------------------------------------------------

    def total_unrealized_pnl(self) -> float:
        return round(sum(p.unrealized_pnl for p in self.positions.values()), 2)

    def equity(self) -> float:
        return round(self.cash + self.total_unrealized_pnl(), 2)

    def margin_used(self) -> float:
        return round(sum(p.margin_used for p in self.positions.values()), 2)

    def available_margin(self) -> float:
        return round(self.equity() - self.margin_used(), 2)

    def account_snapshot(self) -> dict:
        return {
            "cash": round(self.cash, 2),
            "equity": self.equity(),
            "unrealized_pnl": self.total_unrealized_pnl(),
            "realized_pnl": round(self.total_realized_pnl, 2),
            "margin_used": self.margin_used(),
            "available_margin": self.available_margin(),
            "initial_balance": INITIAL_BALANCE,
        }
