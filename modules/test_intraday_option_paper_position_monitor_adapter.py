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
from modules.intraday_option_position_observation_bridge import (
    PositionObservationHistory,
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
        "Lot Size": 65,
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
    last_trade_time=None,
):
    if last_trade_time is None:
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
    def __init__(self, instrument, quote, spot_symbol, spot_price=25000.0):
        self.instrument = instrument
        self.quote_data = quote
        self.spot_symbol = spot_symbol
        self.spot_price = spot_price
        self.instrument_segments = []
        self.quote_symbols = []
        self.ltp_symbols = []

    def instruments(self, segment):
        self.instrument_segments.append(segment)
        return [self.instrument]

    def quote(self, symbols):
        self.quote_symbols.append(symbols)
        return self.quote_data

    def ltp(self, symbols):
        self.ltp_symbols.append(symbols)
        return {
            self.spot_symbol: {
                "last_price": self.spot_price,
            }
        }


def run_mocked_hold_path(
    underlying,
    trading_symbol,
    instrument_token,
    exchange,
    strike,
    expiry,
    option_type="PE",
    lot_size=65,
    use_instrument_cache=False,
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

    spot_symbols = {
        "NIFTY": "NSE:NIFTY 50",
        "BANKNIFTY": "NSE:NIFTY BANK",
        "SENSEX": "BSE:SENSEX",
    }

    fake_kite = RecordingFakeKite(
        instrument=instrument,
        quote=quote,
        spot_symbol=spot_symbols[underlying],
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

    test_ist = timezone(timedelta(hours=5, minutes=30))

    observed_first = make_observed(
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        underlying=underlying,
        last_trade_time=datetime(2026, 11, 5, 13, 59, 45, tzinfo=test_ist),
    )

    observed_second = make_observed(
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        underlying=underlying,
        last_trade_time=datetime(2026, 11, 5, 14, 0, 45, tzinfo=test_ist),
    )

    observation_history = PositionObservationHistory()
    instrument_cache = {} if use_instrument_cache else None

    first_observation = {
        "Status": "INSUFFICIENT_HISTORY",
        "Reason": "First observation recorded as baseline.",
    }

    second_observation = {
        "Status": "POSITION_CONTEXT_READY",
        "Momentum Status": "STRONG",
        "Volume Status": "STRONG",
        "Underlying Status": "SUPPORTIVE",
        "Structure Status": "STRONG",
    }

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
        side_effect=[observed_first, observed_second],
    ), patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "evaluate_position_observation",
        side_effect=[first_observation, second_observation],
    ) as mock_observation, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "monitor_option_paper_position",
        return_value=fake_v10,
    ) as mock_v10, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "process_paper_exit",
        return_value=fake_exit,
    ) as mock_exit:

        first_result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 0, 0),
            momentum_status=None,
            volume_status=None,
            underlying_status=None,
            structure_status=None,
            observation_history=observation_history,
            **({"instrument_cache": instrument_cache} if instrument_cache is not None else {}),
        )

        assert first_result["Status"] == "INSUFFICIENT_HISTORY"
        assert first_result["Live Order"] is False
        assert first_result["Paper Trade"] is False
        assert mock_v10.call_count == 0
        assert mock_exit.call_count == 0

        second_result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 1, 0),
            momentum_status=None,
            volume_status=None,
            underlying_status=None,
            structure_status=None,
            observation_history=observation_history,
            **({"instrument_cache": instrument_cache} if instrument_cache is not None else {}),
        )

    if instrument_cache is not None:
        assert fake_kite.instrument_segments == ["NFO"], (
            "Expected one NFO instrument download across two monitoring cycles."
        )
    else:
        assert fake_kite.instrument_segments == [exchange, exchange]
    assert second_result["Status"] == "PAPER_POSITION_MONITORED"
    assert second_result["Market Data Status"] == "VALID"
    assert second_result["Trading Symbol"] == trading_symbol
    assert second_result["Current Price"] == 1652.0
    assert second_result["Underlying Spot Price"] == 25000.0
    assert second_result["Decision"] == "HOLD"
    assert second_result["Existing Paper Position"] is True
    assert second_result["Live Order"] is False

    assert fake_kite.ltp_symbols == [
        [spot_symbols[underlying]],
        [spot_symbols[underlying]],
    ]

    assert mock_observation.call_count == 2
    assert mock_v10.call_count == 1
    assert mock_exit.call_count == 1

    v10_kwargs = mock_v10.call_args.kwargs
    assert v10_kwargs["momentum_status"] == "STRONG"
    assert v10_kwargs["volume_status"] == "STRONG"
    assert v10_kwargs["underlying_status"] == "SUPPORTIVE"
    assert v10_kwargs["structure_status"] == "STRONG"

    return second_result, fake_kite


def test_nifty_routes_to_nfo():
    result, fake_kite = run_mocked_hold_path(
        underlying="NIFTY",
        trading_symbol="NIFTY2691525000PE",
        instrument_token=12125186,
        exchange="NFO",
        strike=25000.0,
        expiry="2026-11-03",
        use_instrument_cache=True,
    )

    assert fake_kite.instrument_segments == ["NFO"]
    assert fake_kite.quote_symbols == [
        ["NFO:NIFTY2691525000PE"],
        ["NFO:NIFTY2691525000PE"],
    ]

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

    assert fake_kite.instrument_segments == ["NFO", "NFO"]
    assert fake_kite.quote_symbols == [
        ["NFO:BANKNIFTY26111050000PE"],
        ["NFO:BANKNIFTY26111050000PE"],
    ]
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

    assert fake_kite.instrument_segments == ["BFO", "BFO"]
    assert fake_kite.quote_symbols == [
        ["BFO:SENSEX26110810000PE"],
        ["BFO:SENSEX26110810000PE"],
    ]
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


def test_first_observation_blocks_before_v10():
    trade = make_open_trade()

    instrument = make_instrument()
    quote = make_quote()
    fake_kite = RecordingFakeKite(
        instrument=instrument,
        quote=quote,
        spot_symbol="NSE:NIFTY 50",
    )

    observed = make_observed(
        last_trade_time=datetime(
            2026, 11, 5, 13, 59, 45,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
    )

    observation_history = PositionObservationHistory()

    first_observation = {
        "Status": "INSUFFICIENT_HISTORY",
        "Reason": "First observation recorded as baseline.",
    }

    with patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "adapt_zerodha_option_quote",
        return_value={
            "Status": "READY",
            "Trading Symbol": "NIFTY2691525000PE",
            "Instrument Token": 12125186,
            "Underlying": "NIFTY",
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
        "evaluate_position_observation",
        return_value=first_observation,
    ) as mock_observation, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "monitor_option_paper_position",
    ) as mock_v10, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "process_paper_exit",
    ) as mock_exit:

        result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 0, 0),
            momentum_status=None,
            volume_status=None,
            underlying_status=None,
            structure_status=None,
            observation_history=observation_history,
        )

    assert result["Status"] == "INSUFFICIENT_HISTORY"
    assert result["Live Order"] is False
    assert result["Paper Trade"] is False
    assert fake_kite.ltp_symbols == [["NSE:NIFTY 50"]]
    mock_observation.assert_called_once()
    mock_v10.assert_not_called()
    mock_exit.assert_not_called()

    print("PASS: First observation safely blocks before V10.")


def test_real_bridge_movement_context_reaches_v10():
    """
    True adapter-boundary integration test.

    External boundaries remain mocked:
        - Zerodha quote adaptation
        - Zerodha market observation
        - V10 decision
        - paper-exit mutation

    The following production layers execute for real:
        PositionObservationHistory
        -> Movement Adapter
        -> Position Context
        -> Adapter V10 handoff
    """
    trade = make_open_trade()
    trade["Trade ID"] = "PAPER-INTEGRATION-001"

    instrument = make_instrument()
    quote = make_quote()

    fake_kite = RecordingFakeKite(
        instrument=instrument,
        quote=quote,
        spot_symbol="NSE:NIFTY 50",
        spot_price=25000.0,
    )

    observation_history = PositionObservationHistory()

    first_observed = make_observed(
        last_trade_time=datetime(
            2026, 11, 5, 14, 0, 0,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
    )
    first_observed.update(
        {
            "Expiry": trade["Expiry"],
            "Strike": trade["Strike"],
            "Option Type": trade["Option Type"],
            "Current Price": 1652.0,
            "Volume": 100000,
            "Open Interest": 50000,
            "Timestamp": "2026-11-05T14:00:00+05:30",
            "Underlying Spot Price": 25000.0,
            "Status": "READY",
        }
    )

    second_observed = dict(first_observed)
    second_observed.update(
        {
            "Current Price": 1680.0,
            "Volume": 120000,
            "Open Interest": 52000,
            "Timestamp": "2026-11-05T14:01:00+05:30",
            "Last Trade Time": "2026-11-05T14:00:45+05:30",
            "Underlying Spot Price": 24980.0,
        }
    )

    fake_v10 = {
        "Status": "READY",
        "Decision": "HOLD",
        "Current Price": 1680.0,
    }

    fake_exit = {
        "Status": "HOLD",
        "Position Status": "HOLD",
    }

    with patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "adapt_zerodha_option_quote",
        return_value={
            "Status": "READY",
            "Trading Symbol": trade["Symbol"],
            "Instrument Token": trade["Instrument Token"],
            "Underlying": trade["Underlying"],
            "Current Price": 1652.0,
            "Volume": 100000,
            "Open Interest": 50000,
            "Last Trade Time": "2026-11-05T14:00:00+05:30",
        },
    ), patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "observe_option_market",
        side_effect=[first_observed, second_observed],
    ), patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "monitor_option_paper_position",
        return_value=fake_v10,
    ) as mock_v10, patch(
        "modules.intraday_option_paper_position_monitor_adapter."
        "process_paper_exit",
        return_value=fake_exit,
    ) as mock_exit:

        first_result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 0, 0),
            observation_history=observation_history,
        )

        assert first_result["Status"] == "INSUFFICIENT_HISTORY"
        assert mock_v10.call_count == 0
        assert mock_exit.call_count == 0

        # The bridge obtains the underlying spot from the real adapter path.
        # Move the fake spot before the second observation so the real
        # movement adapter sees NIFTY 25000 -> 24980.
        fake_kite.spot_price = 24980.0

        second_result = monitor_existing_paper_position(
            kite=fake_kite,
            paper_trade=trade,
            current_time=datetime(2026, 11, 5, 14, 1, 0),
            observation_history=observation_history,
        )

    assert second_result["Status"] == "PAPER_POSITION_MONITORED"
    assert second_result["Decision"] == "HOLD"
    assert second_result["Live Order"] is False
    assert second_result["Existing Paper Position"] is True

    # These values must come from the REAL movement/context chain,
    # not from a mocked evaluate_position_observation().
    v10_kwargs = mock_v10.call_args.kwargs

    assert v10_kwargs["momentum_status"] == "STRONG"
    assert v10_kwargs["volume_status"] == "SUPPORTIVE"
    assert v10_kwargs["underlying_status"] == "SUPPORTIVE"
    assert v10_kwargs["structure_status"] == "INSUFFICIENT_EVIDENCE"

    # The same real context must reach the exit boundary.
    exit_kwargs = mock_exit.call_args.kwargs

    assert exit_kwargs["exit_signal"] == "HOLD"
    assert exit_kwargs["momentum_status"] == "STRONG"
    assert exit_kwargs["volume_status"] == "SUPPORTIVE"
    assert exit_kwargs["underlying_status"] == "SUPPORTIVE"
    assert exit_kwargs["structure_status"] == "INSUFFICIENT_EVIDENCE"

    # Confirm the real observation bridge produced analyzed movement
    # and evaluated context before V10 was allowed to run.
    observation_context = second_result["Observation Context"]

    assert observation_context["Status"] == "POSITION_CONTEXT_READY"

    movement = observation_context["Movement Result"]
    context = observation_context["Context Result"]

    assert movement["Status"] == "ANALYZED"
    assert movement["Option Direction"] == "UP"
    assert movement["Underlying Direction"] == "DOWN"
    assert movement["Movement Relationship"] == "DIVERGING"
    assert movement["Volume Behaviour"] == "INCREASING"
    assert movement["Open Interest Behaviour"] == "INCREASING"

    assert context["Status"] == "CONTEXT_EVALUATED"
    assert context["Momentum Status"] == "STRONG"
    assert context["Volume Status"] == "SUPPORTIVE"
    assert context["Underlying Status"] == "SUPPORTIVE"
    assert context["Structure Status"] == "INSUFFICIENT_EVIDENCE"

    assert mock_v10.call_count == 1
    assert mock_exit.call_count == 1

    print(
        "PASS: Real observation bridge -> movement -> context -> V10 "
        "handoff completed safely."
    )


def test_lot_size_guards_block_v10_and_exit():
    scenarios = [
        (
            "Zerodha lot-size mismatch",
            {"Lot Size": 25},
            65,
            "MONITOR_BLOCKED_LOT_SIZE_MISMATCH",
        ),
        (
            "Missing stored lot size",
            {"Lot Size": None},
            65,
            "MONITOR_BLOCKED_LOT_SIZE",
        ),
        (
            "Boolean stored lot size",
            {"Lot Size": True},
            65,
            "MONITOR_BLOCKED_LOT_SIZE",
        ),
        (
            "Zero stored lot size",
            {"Lot Size": 0},
            65,
            "MONITOR_BLOCKED_LOT_SIZE",
        ),
        (
            "Invalid original quantity",
            {"Original Quantity": 64},
            65,
            "MONITOR_BLOCKED_LOT_QUANTITY",
        ),
        (
            "Invalid current quantity",
            {"Current Quantity": 64},
            65,
            "MONITOR_BLOCKED_LOT_QUANTITY",
        ),
    ]

    for label, overrides, instrument_lot_size, expected_status in scenarios:
        trade = make_open_trade()
        trade.update(overrides)

        instrument = make_instrument(lot_size=instrument_lot_size)
        fake_kite = RecordingFakeKite(
            instrument=instrument,
            quote=make_quote(),
            spot_symbol="NSE:NIFTY 50",
        )

        with patch(
            "modules.intraday_option_paper_position_monitor_adapter."
            "monitor_option_paper_position"
        ) as mock_v10, patch(
            "modules.intraday_option_paper_position_monitor_adapter."
            "process_paper_exit"
        ) as mock_exit:
            result = monitor_existing_paper_position(
                kite=fake_kite,
                paper_trade=trade,
                current_time=datetime(2026, 11, 5, 14, 0, 0),
            )

        assert result["Status"] == expected_status, (
            f"{label}: expected {expected_status}, got {result!r}"
        )
        assert result["Live Order"] is False
        assert result["Paper Trade"] is False
        mock_v10.assert_not_called()
        mock_exit.assert_not_called()

        print(f"PASS: {label} blocked before V10 and exit processing.")




if __name__ == "__main__":
    test_nifty_routes_to_nfo()
    test_banknifty_routes_to_nfo()
    test_sensex_routes_to_bfo()
    test_unsupported_underlying_blocks_before_market_access()
    test_first_observation_blocks_before_v10()
    test_real_bridge_movement_context_reaches_v10()
    test_lot_size_guards_block_v10_and_exit()
    print("ALL ADAPTER OFFLINE TESTS: PASS")
