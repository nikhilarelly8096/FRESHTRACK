
def calculate_price_status(market_rate, selling_price):
    if market_rate is None or selling_price is None:
        return "Unavailable"

    difference = selling_price - market_rate

    if abs(difference) < 0.01:
        status = "At Market"
    elif difference > 0:
        status = "Above Market"
    else:
        status = "Below Market"

    percentage = (
        difference / market_rate * 100
        if market_rate > 0 else None
    )

    return status, difference, percentage


test_cases = [
    ("Tomato", 26, 35),
    ("Onion", 30, 30),
    ("Potato", 22, 20),
    ("Carrot", None, 35),
    ("Cabbage", 25, None)
]

print("\nFRESHTRACK MARKET PRICE TEST")
print("-" * 65)

for product, market, selling in test_cases:
    result = calculate_price_status(market, selling)

    if result == "Unavailable":
        print(f"{product}: Market Rate={market}, Selling={selling}, Status=Unavailable")
    else:
        status, difference, percentage = result
        print(
            f"{product}: Market Rate=₹{market}, "
            f"Selling=₹{selling}, Difference=₹{difference}, "
            f"Percentage={percentage:.2f}% , Status={status}"
        )

print("-" * 65)
print("TEST COMPLETED")
