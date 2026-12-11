from modules.nifty_option_developing_momentum_classifier import (
    classify_developing_momentum,
)


TEST_CASES = [
    (["UP", "UP", "UP"], 5.0, "CONFIRMED_UP"),
    (["DOWN", "UP", "UP"], 13.91, "DEVELOPING_REVERSAL_UP"),
    (["DOWN", "DOWN", "UP", "UP"], 8.0, "DEVELOPING_REVERSAL_UP"),
    (["DOWN", "UP", "DOWN"], -3.81, "FAILED_REVERSAL"),
    (["UP", "DOWN", "UP"], 2.0, "UNSTABLE"),
    (["UP", "UP", "DOWN"], -1.0, "FAILED_REVERSAL"),
    (["DOWN", "DOWN", "DOWN"], -4.75, "DECLINING"),
    (["UP", "DOWN", "UP", "UP"], 3.0, "UNSTABLE"),
    (["FLAT", "UP", "UP"], 2.0, "UNSTABLE"),
]


def main() -> None:
    print()
    print("=" * 72)
    print("JKJ DEVELOPING MOMENTUM CLASSIFIER TESTS")
    print("=" * 72)

    passed = 0

    for directions, net_change, expected in TEST_CASES:
        actual = classify_developing_momentum(
            directions,
            net_change,
        )

        status = "PASS" if actual == expected else "FAIL"

        print(
            f"{status}: "
            f"{' → '.join(directions):<28} "
            f"Net={net_change:+.2f}% "
            f"Expected={expected:<24} "
            f"Actual={actual}"
        )

        if actual != expected:
            raise AssertionError(
                f"Expected {expected}, got {actual} "
                f"for {directions}"
            )

        passed += 1

    print()
    print(f"RESULT: {passed}/{len(TEST_CASES)} tests passed")
    print("READ-ONLY: no entry or trading logic changed")
    print("=" * 72)


if __name__ == "__main__":
    main()
