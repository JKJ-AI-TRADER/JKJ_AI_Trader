from modules.nifty_option_v21_2_22_b3_candidate_discovery_diagnostic import (
    build_b1_selection_audit,
)


def main():
    source = {
        "Status":
            "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE",
        "Candidates": [
            {
                "Trading Symbol": "TEST_CURRENT_1",
                "Category": "CURRENT_DEVELOPING",
                "Observations Since Evidence": 0,
                "Ranking Score": 10.0,
                "Recent Movement %": 10.0,
                "Velocity %/sec": 0.10,
                "Acceleration %/sec2": 0.01,
                "Current Movement %": 12.0,
                "Current Velocity %/sec": 0.20,
                "Current Acceleration %/sec2": 0.02,
            },
            {
                "Trading Symbol": "TEST_CURRENT_2",
                "Category": "CURRENT_DEVELOPING",
                "Observations Since Evidence": 0,
                "Ranking Score": 9.0,
                "Recent Movement %": 9.0,
                "Velocity %/sec": 0.10,
                "Acceleration %/sec2": 0.01,
                "Current Movement %": 11.0,
                "Current Velocity %/sec": 0.20,
                "Current Acceleration %/sec2": 0.02,
            },
            {
                "Trading Symbol": "TEST_CURRENT_3",
                "Category": "CURRENT_DEVELOPING",
                "Observations Since Evidence": 0,
                "Ranking Score": 8.0,
                "Recent Movement %": 8.0,
                "Velocity %/sec": 0.10,
                "Acceleration %/sec2": 0.01,
                "Current Movement %": 10.0,
                "Current Velocity %/sec": 0.20,
                "Current Acceleration %/sec2": 0.02,
            },
            {
                "Trading Symbol": "TEST_CURRENT_4",
                "Category": "CURRENT_DEVELOPING",
                "Observations Since Evidence": 0,
                "Ranking Score": 7.0,
                "Recent Movement %": 7.0,
                "Velocity %/sec": 0.10,
                "Acceleration %/sec2": 0.01,
                "Current Movement %": 35.0,
                "Current Velocity %/sec": 0.30,
                "Current Acceleration %/sec2": 0.03,
            },
        ],
    }

    selection = {
        "Status": "CANDIDATE_SELECTION_COMPLETE",
        "Selected Candidates": source["Candidates"][:3],
        "Maximum Selected Candidates": 3,
    }

    result = build_b1_selection_audit(
        source,
        selection,
    )

    assert (
        result["Status"]
        == "B3_B1_SELECTION_AUDIT_COMPLETE"
    )
    assert result["Eligible Candidate Count"] == 4
    assert result["Selected Candidate Count"] == 3
    assert result["Strong Unselected Count"] == 1
    assert (
        result["Unselected Stronger Than Strongest Selected"]
        == 1
    )
    assert result["Potential Shortlist Bottleneck"] is True

    unselected = [
        item
        for item in result["Candidates"]
        if item["Trading Symbol"]
        == "TEST_CURRENT_4"
    ][0]

    assert unselected["B1 Selected"] is False
    assert (
        unselected["Exclusion Reason"]
        == "SHORTLIST_LIMIT"
    )
    assert unselected["Strong Unselected"] is True

    print(
        "B.3 B.1 Selection Audit test: PASS"
    )
    print(
        "Strong unselected:",
        result["Strong Unselected Count"],
    )
    print(
        "Potential shortlist bottleneck:",
        result["Potential Shortlist Bottleneck"],
    )
    print(
        "LIVE_ORDER: False"
    )
    print(
        "PAPER_TRADE: False"
    )


if __name__ == "__main__":
    main()
