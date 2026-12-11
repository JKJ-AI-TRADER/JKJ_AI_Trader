from modules.nifty_option_v21_2_22_b2_detailed_evidence import (
    _build_record,
)


def main():

    test_cases = [
        (
            "NIFTY",
            "NFO",
            "NSE:NIFTY 50",
            [22500.0, 22495.0, 22488.0, 22480.0],
        ),
        (
            "BANKNIFTY",
            "NFO",
            "NSE:NIFTY BANK",
            [51000.0, 50980.0, 50950.0, 50920.0],
        ),
        (
            "FINNIFTY",
            "NFO",
            "NSE:NIFTY FIN SERVICE",
            [24000.0, 23980.0, 23960.0, 23940.0],
        ),
        (
            "SENSEX",
            "BFO",
            "BSE:SENSEX",
            [82000.0, 81980.0, 81950.0, 81920.0],
        ),
    ]

    results = []

    for underlying, exchange, expected_spot_key, spot_prices in test_cases:

        candidate = {
            "Trading Symbol": f"{underlying}_TEST_22500CE",
            "Selection Rank": 1,
            "Category": "CURRENT_DEVELOPING",
            "Lifecycle State": "STRENGTHENING",
            "Underlying": underlying,
            "Exchange": exchange,
            "Instrument Token": 123456,
            "Expiry": "2026-10-06",
            "Strike": 22500.0,
            "Option Type": "CE",
        }

        instrument = {
            "tradingsymbol": f"{underlying}_TEST_22500CE",
            "instrument_token": 123456,
            "name": underlying,
            "exchange": exchange,
            "expiry": "2026-10-06",
            "strike": 22500.0,
            "instrument_type": "CE",
            "lot_size": 1,  # Synthetic fixture only; not a live lot-size reference.
        }

        prices = [100.00, 101.50, 103.50, 106.00]
        spot = spot_prices
        volume = [1000, 1200, 1500, 1900]
        oi = [50000, 50500, 51200, 52100]

        observations = []

        for i in range(4):

            normalized_quote = {
                "Current Price": prices[i],
                "Previous Close": 99.0,
                "Volume": volume[i],
                "Open Interest": oi[i],
                "Last Trade Time": (
                    f"2026-10-05T09:15:{i * 10:02d}"
                ),
            }

            record, reason = _build_record(
                candidate,
                instrument,
                normalized_quote,
                spot[i],
            )

            assert record is not None, reason
            assert record["Status"] == "RECORDED"
            assert record["Trading Symbol"] == (
                f"{underlying}_TEST_22500CE"
            )
            assert record["Underlying"] == underlying
            assert record["Exchange"] == exchange
            assert record["Expiry"] == "2026-10-06"
            assert record["Strike"] == 22500.0
            assert record["Option Type"] == "CE"
            assert record["Current Price"] == prices[i]
            assert record["Underlying Spot Price"] == spot[i]
            assert record["Spot Key"] == expected_spot_key
            assert record["Volume"] == float(volume[i])
            assert record["Open Interest"] == float(oi[i])
            assert record["Timestamp"]

            if underlying == "NIFTY":
                assert record["NIFTY Spot Price"] == spot[i]
            else:
                assert record["NIFTY Spot Price"] is None

            observations.append(record)

        assert len(observations) == 4
        results.append((underlying, observations))

    print()
    print("=" * 80)
    print("V21.2.22-B.2 SYNTHETIC VALIDATION")
    print("=" * 80)
    print("Status: PASS")
    print("Approved indexes:", len(results))
    print()

    for underlying, observations in results:
        print("Underlying:", underlying)
        print("Exchange:", observations[0]["Exchange"])
        print("Spot Key:", observations[0]["Spot Key"])
        print("Contract:", observations[0]["Trading Symbol"])
        print("Observation Count:", len(observations))
        print(
            "Price sequence:",
            [x["Current Price"] for x in observations],
        )
        print(
            "Spot sequence:",
            [x["Underlying Spot Price"] for x in observations],
        )
        print(
            "Volume sequence:",
            [x["Volume"] for x in observations],
        )
        print(
            "OI sequence:",
            [x["Open Interest"] for x in observations],
        )
        print()
    print()
    print("V12.4-compatible required fields: PASS")
    print(
        "Safety: LIVE_ORDER=False | PAPER_TRADE=False"
    )


if __name__ == "__main__":
    main()
