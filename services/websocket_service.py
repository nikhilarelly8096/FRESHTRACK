

from datetime import datetime, timezone
from flask import session
from flask_socketio import emit, join_room, leave_room


ADMIN_ROOM = "admin_dashboard"


def current_timestamp():
    return datetime.now(timezone.utc).isoformat()


def register_socket_events(socketio):
    """Register WebSocket connection handlers."""

    @socketio.on("connect")
    def handle_connect(auth=None):
        role = session.get("role")

        if role == "admin":
            join_room(ADMIN_ROOM)

        emit("connection_status", {
            "status": "connected",
            "message": "FreshTrack live connection established",
            "timestamp": current_timestamp()
        })

        print("FreshTrack WebSocket client connected")

    @socketio.on("disconnect")
    def handle_disconnect(reason=None):
        leave_room(ADMIN_ROOM)
        print("FreshTrack WebSocket client disconnected")


def broadcast_event(socketio, event_name, data):
    """Send a safe update to connected admin dashboards."""

    payload = {
        "timestamp": current_timestamp(),
        "data": data
    }

    socketio.emit(
        event_name,
        payload,
        to=ADMIN_ROOM
    )


def broadcast_demand_update(socketio, demand_data):
    broadcast_event(
        socketio,
        "demand_update",
        demand_data
    )


def broadcast_inventory_update(socketio, inventory_data):
    broadcast_event(
        socketio,
        "inventory_update",
        inventory_data
    )


def broadcast_new_order(socketio, order_data):
    # Only send non-sensitive order information.
    safe_data = {
        "order_id": order_data.get("order_id"),
        "product_id": order_data.get("product_id"),
        "quantity": order_data.get("quantity"),
        "region": order_data.get("region"),
        "status": order_data.get("status")
    }

    broadcast_event(
        socketio,
        "new_order",
        safe_data
    )


def broadcast_order_status(socketio, order_id, status):
    broadcast_event(
        socketio,
        "order_status_update",
        {
            "order_id": order_id,
            "status": status
        }
    )


def broadcast_shipment_update(socketio, shipment_data):
    safe_data = {
        "shipment_id": shipment_data.get("shipment_id"),
        "order_id": shipment_data.get("order_id"),
        "warehouse_id": shipment_data.get("warehouse_id"),
        "status": shipment_data.get("status")
    }

    broadcast_event(
        socketio,
        "shipment_update",
        safe_data
    )


def broadcast_search_activity(socketio, search_data):
    safe_data = {
        "product_id": search_data.get("product_id"),
        "term": search_data.get("term"),
        "region": search_data.get("region")
    }

    broadcast_event(
        socketio,
        "search_activity",
        safe_data
    )


def broadcast_cart_activity(socketio, cart_data):
    safe_data = {
        "product_id": cart_data.get("product_id"),
        "quantity": cart_data.get("quantity"),
        "region": cart_data.get("region")
    }

    broadcast_event(
        socketio,
        "cart_activity",
        safe_data
    )
