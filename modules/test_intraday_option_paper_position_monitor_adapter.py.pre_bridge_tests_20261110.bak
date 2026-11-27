"""
JKJ AI Trader
Real-Market Paper-Position Monitor Adapter — Offline Tests

These tests do NOT connect to Zerodha and do NOT modify the paper journal.
They mock the external market-data and exit-mutation boundaries.

Multi-index routing:
    NIFTY     -> NFO
    BANKNIFTY -> NFO
    SENSEX    -> BFO
"""

from datetime import datetime, timezone, timedelta
from unittest.mock import patch

from modules.intraday_option_paper_position_monitor_adapter import (
    monitor_existing_paper_position,
)


def make_open_trade(
    underlying="NIFTY",
    trading_symbol="NIFTY2691525000PE",
    instrument_token=12125186,
    expiry="2026-11-03",
    strike=25000.0,
    option_type="PE",
):
    return {
        "Status": "OPEN",
        "Symbol": trading_symbol,
        "Instrument Token": instrument_token,
        "Underlying": underlying,
        "Expiry": expiry,
        "Strike": strike,
        "Option Type": option_type,
        "Entry Time": "2026-11-05T09:20:00+05:30",
        "Entry Price": 1600.0,
        "Current Price": 1600.0,
        "Peak Price": 1600.0,
        "Stop Loss": 1550.0,
        "Target": 1700.0,
        "Original Quantity": 65,
        "Current Quantity": 65,
    }


def make_instrument(
    underlying="NIFTY",
    trading_symbol="NIFTY2691525000PE",
    instrument_token=12125186,
    expiry="2026-11-03",
    strike=25000.0,
    option_type="PE",
    lot_size=65,
):
    return {
        "tradingsymbol": trading_symbol,
        "instrument_token": instrument_token,
        "name": underlying,
        "expiry": expiry,
        "strike": strike,
        "instrument_type": option_type,
        "lot_size": lot_size,
    }


def make_quote(
    exchange="NFO",
    trading_symbol="NIFTY2691525000PE",
    instrument_token=12125186,
):
    last_trade_time = datetime.now(
        timezone(timedelta(hours=5, minutes=30))
    )

    return {
        f"{exchange}:{trading_symbol}": {
            "instrument_token": instrument_token,
            "last_price": 1652.0,
            "volume": 100000,
            "last_trade_time": last_trade_time,
        }
    }


def make_observed(
    trading_symbol="NIFTY2691525000PE",
    instrument_token=12125186,
    underlying="NIFTY",
):
    last_trade_time = datetime.now(
        timezone(timedelta(hours=5, minutes=30))
    )

    return {
        "Status": "READY",
        "Data Status": "VALID",
        "Trading Symbol": trading_symbol,
        "Instrument Token": instrument_token,
        "Underlying": underlying,
        "Current Price": 1652.0,
        "Last Trade Time": last_trade_time.isoformat(),
    }


class RecordingFakeKite:
    def __init__(self, instrument, quote):
        self.instrument = instrument
        self.quote_data = quote
        self.instrument_segments = []
        self.quote_symbols = []

    def instruments(self, segment):
        self.instrument_segments.append(segment)
        return [self.instrument]

    def quote(self, symbols):
        self.quote_symbols.append(symbols)
        return self.quote_data


def run_mocked_hold_path(
    underlying,
    trading_symbol,
    instrument_token,
    exchange,
    strike,
    expiry,
    option_type="PE",
    lot_size=65,
):
    trade = make_open_trade(
        underlying=underlying,
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        expiry=expiry,
        strike=strike,
        option_type=option_type,
    )

    instrument = make_instrument(
        underlying=underlying,
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        expiry=expiry,
        strike=strike,
        option_type=option_type,
        lot_size=lot_size,
    )

    quote = make_quote(
        exchange=exchange,
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
    )

    fake_kite = RecordingFakeKite(
        instrument=instrument,
        quote=quote,
    )

    fake_v10 = {
        "Status": "READY",
        "Decision": "HOLD",
        "Current Price": 1652.0,
    }

    fake_exit = {
        "Status": "HOLD",
        "Position Status": "HOLD",
    }

    observed = make_observed(
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        underlying=underlying,
    )

    with patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "adapt_zerodha_option_quote",
        return_value={
            "Status": "READY",
            "Trading Symbol": trading_symbol,
            "Instrument Token": instrument_token,
            "Underlying": underlying,
            "Current Price": 1652.0,
            "Volume": 100000,
            "Last Trade Time": "2026-11-05T13:55:00+05:30",
        },
    ), patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "observe_option_market",
        return_value=observed,
    ), patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "monitor_option_paper_position",
        return_value=fake_v10,
    ) as mock_v10, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "process_paper_exit",
        return_value=fake_exit,
    ) as mock_exit:

        result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 0, 0),
            momentum_status="STRONG",
            volume_status="STRONG",
            underlying_status="SUPPORTIVE",
            structure_status="STRONG",
        )

    assert result["Status"] == "PAPER_POSITION_MONITORED"
    assert result["Market Data Status"] == "VALID"
    assert result["Trading Symbol"] == trading_symbol
    assert result["Current Price"] == 1652.0
    assert result["Decision"] == "HOLD"
    assert result["Existing Paper Position"] is True
    assert result["Live Order"] is False

    mock_v10.assert_called_once()
    mock_exit.assert_called_once()

    return result, fake_kite


def test_nifty_routes_to_nfo():
    result, fake_kite = run_mocked_hold_path(
        underlying="NIFTY",
        trading_symbol="NIFTY2691525000PE",
        instrument_token=12125186,
        exchange="NFO",
        strike=25000.0,
        expiry="2026-11-03",
    )

    assert fake_kite.instrument_segments == ["NFO"]
    assert fake_kite.quote_symbols == [["NFO:NIFTY2691525000PE"]]

    print("PASS: NIFTY NFO HOLD monitoring pipeline completed safely.")


def test_banknifty_routes_to_nfo():
    result, fake_kite = run_mocked_hold_path(
        underlying="BANKNIFTY",
        trading_symbol="BANKNIFTY26111050000PE",
        instrument_token=22125186,
        exchange="NFO",
        strike=50000.0,
        expiry="2026-11-03",
    )

    assert fake_kite.instrument_segments == ["NFO"]
    assert fake_kite.quote_symbols == [["NFO:BANKNIFTY26111050000PE"]]
    assert result["Trading Symbol"] == "BANKNIFTY26111050000PE"

    print("PASS: BANKNIFTY correctly routed through NFO.")


def test_sensex_routes_to_bfo():
    result, fake_kite = run_mocked_hold_path(
        underlying="SENSEX",
        trading_symbol="SENSEX26110810000PE",
        instrument_token=32125186,
        exchange="BFO",
        strike=81000.0,
        expiry="2026-11-12",
    )

    assert fake_kite.instrument_segments == ["BFO"]
    assert fake_kite.quote_symbols == [["BFO:SENSEX26110810000PE"]]
    assert result["Trading Symbol"] == "SENSEX26110810000PE"

    print("PASS: SENSEX correctly routed through BFO.")


def test_unsupported_underlying_blocks_before_market_access():
    trade = make_open_trade(
        underlying="FINNIFTY",
        trading_symbol="FINNIFTY26110520000PE",
        instrument_token=42125186,
        expiry="2026-11-03",
        strike=20000.0,
    )

    result = monitor_existing_paper_position(
        kite=None,
        paper_trade=trade,
        momentum_status="STRONG",
        volume_status="STRONG",
        underlying_status="SUPPORTIVE",
        structure_status="STRONG",
    )

    assert result["Status"] == "MONITOR_BLOCKED_TRADE_IDENTITY_INVALID"
    assert result["Live Order"] is False

    print("PASS: Unsupported underlying blocked before market access.")


def test_missing_context_blocks_before_market_access():
    trade = make_open_trade()

    result = monitor_existing_paper_position(
        kite=None,
        paper_trade=trade,
        momentum_status=None,
        volume_status=None,
        underlying_status=None,
        structure_status=None,
    )

    assert result["Status"] == "MONITOR_BLOCKED_DECISION_CONTEXT_UNAVAILABLE"
    assert result["Live Order"] is False
    assert result["Paper Trade"] is False

    print("PASS: Missing decision context blocks before market access.")


if __name__ == "__main__":
    test_nifty_routes_to_nfo()
    test_banknifty_routes_to_nfo()
    test_sensex_routes_to_bfo()
    test_unsupported_underlying_blocks_before_market_access()
    test_missing_context_blocks_before_market_access()
    print("ALL ADAPTER OFFLINE TESTS: PASS")
