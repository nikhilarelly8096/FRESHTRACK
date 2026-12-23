
from routing_engine import choose_warehouse
from inventory_engine import reserve_stock


def create_shipment(
    product_id,
    quantity,
    customer_lat,
    customer_lon
):

    warehouse = choose_warehouse(
        product_id,
        quantity,
        customer_lat,
        customer_lon
    )

    if not warehouse:
        return {
            "success": False,
            "message": "No suitable warehouse available"
        }

    try:
        reserve_stock(
            warehouse["id"],
            product_id,
            quantity
        )

        return {
            "success": True,
            "warehouse": warehouse["name"],
            "warehouse_id": warehouse["id"],
            "distance_km": warehouse["distance_km"],
            "estimated_minutes": warehouse["estimated_minutes"]
        }

    except ValueError as error:
        return {
            "success": False,
            "message": str(error)
        }
