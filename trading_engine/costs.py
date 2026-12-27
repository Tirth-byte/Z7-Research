"""NSE equity delivery transaction cost and slippage model."""

from dataclasses import dataclass

from trading_engine.config import CostConfig


@dataclass(frozen=True)
class FillBreakdown:
    """Itemized execution price and cost breakdown for a single order."""

    side: str  # "BUY" or "SELL"
    raw_price: float
    fill_price: float
    shares: int
    gross_value: float
    slippage_cost: float
    brokerage: float
    stt: float
    exchange_txn: float
    sebi_fee: float
    stamp_duty: float
    gst: float
    dp_charge: float
    total_fees: float
    net_cash_delta: float  # negative for BUY outflow, positive for SELL inflow


def compute_fill_price(raw_price: float, side: str, config: CostConfig) -> float:
    """Apply unfavorable market-impact slippage to an execution price."""
    if raw_price <= 0:
        raise ValueError(f"Execution price must be positive, got {raw_price}")
    side_u = side.upper()
    if side_u == "BUY":
        return raw_price * (1.0 + config.slippage_pct)
    if side_u == "SELL":
        return raw_price * (1.0 - config.slippage_pct)
    raise ValueError(f"Invalid side '{side}'; expected 'BUY' or 'SELL'")


def compute_fees(gross_value: float, side: str, config: CostConfig) -> dict:
    """Compute itemized NSE delivery fees for a given gross trade value."""
    if gross_value < 0:
        raise ValueError(f"Gross value cannot be negative, got {gross_value}")
    side_u = side.upper()
    if side_u not in ("BUY", "SELL"):
        raise ValueError(f"Invalid side '{side}'; expected 'BUY' or 'SELL'")

    brokerage = gross_value * config.brokerage_pct
    exchange_txn = gross_value * config.exchange_txn_pct
    sebi_fee = gross_value * config.sebi_fee_pct
    gst = config.gst_rate * (brokerage + exchange_txn + sebi_fee)

    if side_u == "BUY":
        stt = gross_value * config.stt_buy_pct
        stamp_duty = gross_value * config.stamp_duty_buy_pct
        dp_charge = 0.0
    else:
        stt = gross_value * config.stt_sell_pct
        stamp_duty = 0.0
        dp_charge = config.dp_charge_sell if gross_value > 0 else 0.0

    total_fees = brokerage + stt + exchange_txn + sebi_fee + stamp_duty + gst + dp_charge
    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange_txn": exchange_txn,
        "sebi_fee": sebi_fee,
        "stamp_duty": stamp_duty,
        "gst": gst,
        "dp_charge": dp_charge,
        "total_fees": total_fees,
    }


def estimate_buy_unit_cost(raw_price: float, config: CostConfig) -> float:
    """Approximate total cash required per share on a BUY (including slippage & fees)."""
    fill_price = compute_fill_price(raw_price, "BUY", config)
    fee_rate = (
        config.brokerage_pct
        + config.stt_buy_pct
        + config.exchange_txn_pct
        + config.sebi_fee_pct
        + config.stamp_duty_buy_pct
        + config.gst_rate * (config.brokerage_pct + config.exchange_txn_pct + config.sebi_fee_pct)
    )
    return fill_price * (1.0 + fee_rate)


def calculate_fill(raw_price: float, shares: int, side: str, config: CostConfig) -> FillBreakdown:
    """Calculate full execution fill and cash impact for an integer-share order."""
    if shares <= 0:
        raise ValueError(f"Shares must be positive integer, got {shares}")
    side_u = side.upper()
    fill_price = compute_fill_price(raw_price, side_u, config)
    gross_value = fill_price * shares
    slippage_cost = abs(fill_price - raw_price) * shares
    fees = compute_fees(gross_value, side_u, config)

    if side_u == "BUY":
        net_cash_delta = -(gross_value + fees["total_fees"])
    else:
        net_cash_delta = gross_value - fees["total_fees"]

    return FillBreakdown(
        side=side_u,
        raw_price=raw_price,
        fill_price=fill_price,
        shares=shares,
        gross_value=gross_value,
        slippage_cost=slippage_cost,
        brokerage=fees["brokerage"],
        stt=fees["stt"],
        exchange_txn=fees["exchange_txn"],
        sebi_fee=fees["sebi_fee"],
        stamp_duty=fees["stamp_duty"],
        gst=fees["gst"],
        dp_charge=fees["dp_charge"],
        total_fees=fees["total_fees"],
        net_cash_delta=net_cash_delta,
    )
