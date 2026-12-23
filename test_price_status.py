
def check_price_status(market_rate, selling_price):
    if market_rate is None or selling_price is None:
        return "Unavailable"

    if abs(selling_price - market_rate) < 0.01:
        return "At Market"

    if selling_price > market_rate:
        return "Above Market"

    return "Below Market"


tests = [
    (26, 35, "Above Market"),
    (30, 30, "At Market"),
    (22, 20, "Below Market"),
    (None, 30, "Unavailable"),
    (26, None, "Unavailable"),
]

for market, selling, expected in tests:
    actual = check_price_status(market, selling)
    result = "PASS" if actual == expected else "FAIL"

    print(
        f"{result}: Market={market}, "
        f"Selling={selling}, Status={actual}"
    )
