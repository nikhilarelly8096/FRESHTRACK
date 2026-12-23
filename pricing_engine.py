
"""
FreshTrack Dynamic Pricing Engine

Calculates a suggested selling price using:
- Market price per kg
- Profit margin
- Delivery cost
- Stock age
- Maximum age discount
- Minimum selling-price protection
"""

def calculate_dynamic_price(
    market_price_per_kg,
    profit_margin_percent=20,
    delivery_cost_per_kg=5,
    age_days=0,
    shelf_life_days=5,
    max_age_discount_percent=15,
    minimum_profit_percent=0
):
    values = [
        market_price_per_kg,
        profit_margin_percent,
        delivery_cost_per_kg,
        age_days,
        shelf_life_days,
        max_age_discount_percent,
        minimum_profit_percent
    ]

    try:
        values = [float(value) for value in values]
    except (TypeError, ValueError):
        raise ValueError("All pricing values must be numbers.")

    (
        market_price_per_kg,
        profit_margin_percent,
        delivery_cost_per_kg,
        age_days,
        shelf_life_days,
        max_age_discount_percent,
        minimum_profit_percent
    ) = values

    if market_price_per_kg < 0 or delivery_cost_per_kg < 0:
        raise ValueError("Prices and delivery costs cannot be negative.")

    if not 0 <= profit_margin_percent <= 200:
        raise ValueError("Profit margin must be between 0 and 200.")

    if not 0 <= minimum_profit_percent <= 200:
        raise ValueError("Minimum profit margin is invalid.")

    if shelf_life_days <= 0:
        raise ValueError("Shelf life must be greater than zero.")

    if age_days < 0:
        raise ValueError("Stock age cannot be negative.")

    if not 0 <= max_age_discount_percent <= 50:
        raise ValueError("Maximum age discount must be between 0 and 50.")

    # Base selling price
    base_price = (
        market_price_per_kg
        * (1 + profit_margin_percent / 100)
        + delivery_cost_per_kg
    )

    # Discount increases gradually as stock gets older.
    age_ratio = min(age_days / shelf_life_days, 1)

    age_discount_percent = (
        age_ratio * max_age_discount_percent
    )

    discounted_price = (
        base_price * (1 - age_discount_percent / 100)
    )

    # Never price below the configured minimum margin.
    minimum_price = (
        market_price_per_kg
        * (1 + minimum_profit_percent / 100)
        + delivery_cost_per_kg
    )

    final_price = max(discounted_price, minimum_price)

    return {
        "market_price": round(market_price_per_kg, 2),
        "base_price": round(base_price, 2),
        "age_days": age_days,
        "shelf_life_days": shelf_life_days,
        "age_discount_percent": round(age_discount_percent, 2),
        "minimum_price": round(minimum_price, 2),
        "final_price": round(final_price, 2)
    }
