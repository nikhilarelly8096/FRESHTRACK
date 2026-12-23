

/* ==========================================
   FRESHTRACK ADMIN DASHBOARD
   API + CHARTS + SOCKET.IO
========================================== */

"use strict";

const API = {
    dashboard: "/api/admin/dashboard",
    products: "/api/admin/products",
    customers: "/api/admin/customers",
    orders: "/api/admin/orders",
    inventory: "/api/admin/inventory",
    warehouses: "/api/admin/warehouses",
    shipments: "/api/admin/shipments",
    demand: "/api/admin/demand"
};

let demandChart = null;

const $ = (id) => document.getElementById(id);

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function showMessage(id, message, success = true) {
    const element = $(id);
    if (!element) return;

    element.textContent = message;
    element.className = success
        ? "form-message success"
        : "form-message error";
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        },
        ...options
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.message || `Request failed (${response.status})`);
    }

    return data;
}

function setTableLoading(id, columns) {
    const element = $(id);
    if (element) {
        element.innerHTML =
            `<tr><td colspan="${columns}">Loading...</td></tr>`;
    }
}

function setTableError(id, columns, message) {
    const element = $(id);
    if (element) {
        element.innerHTML =
            `<tr><td colspan="${columns}">${escapeHTML(message)}</td></tr>`;
    }
}

function statusBadge(status) {
    const safeStatus = escapeHTML(status || "unknown");
    const className = String(status || "unknown")
        .toLowerCase()
        .replace(/[^a-z0-9_-]/g, "");

    return `<span class="status-badge status-${className}">
        ${safeStatus}
    </span>`;
}

/* ==========================================
   SIDEBAR NAVIGATION
========================================== */

function initializeNavigation() {
    document.querySelectorAll(".nav-btn").forEach(button => {
        button.addEventListener("click", () => {
            const sectionId = button.dataset.section;

            document.querySelectorAll(".nav-btn").forEach(item => {
                item.classList.remove("active");
            });

            document.querySelectorAll(".dashboard-section").forEach(section => {
                section.classList.remove("active");
            });

            button.classList.add("active");

            const section = $(sectionId);
            if (section) section.classList.add("active");

            loadSection(sectionId);
        });
    });
}

function loadSection(section) {
    const loaders = {
        overview: loadDashboard,
        products: loadProducts,
        customers: loadCustomers,
        orders: loadOrders,
        inventory: loadInventory,
        warehouses: loadWarehouses,
        shipments: loadShipments,
        demand: loadDemand
    };

    if (loaders[section]) {
        loaders[section]();
    }
}

/* ==========================================
   DASHBOARD STATISTICS
========================================== */

async function loadDashboard() {
    try {
        const data = await apiRequest(API.dashboard);

        $("totalUsers").textContent = data.total_users ?? 0;
        $("totalProducts").textContent = data.total_products ?? 0;
        $("totalOrders").textContent = data.total_orders ?? 0;
        $("totalStock").textContent = data.total_stock ?? 0;
        $("pendingOrders").textContent = data.pending_orders ?? 0;

        await loadRecentOrders();

    } catch (error) {
        console.error("Dashboard:", error);
    }
}

async function loadRecentOrders() {
    const tbody = $("recentOrders");
    if (!tbody) return;

    try {
        const orders = await apiRequest(API.orders);

        if (!orders.length) {
            tbody.innerHTML =
                '<tr><td colspan="5">No orders found.</td></tr>';
            return;
        }

        tbody.innerHTML = orders.slice(0, 8).map(order => `
            <tr>
                <td>#${escapeHTML(order.id)}</td>
                <td>${escapeHTML(order.customer_name)}</td>
                <td>${escapeHTML(order.product_name || order.product_id)}</td>
                <td>${escapeHTML(order.quantity)}</td>
                <td>${statusBadge(order.status)}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("recentOrders", 5, error.message);
    }
}

/* ==========================================
   PRODUCTS
========================================== */

async function loadProducts() {
    setTableLoading("productsTable", 5);

    try {
        const products = await apiRequest(API.products);
        const tbody = $("productsTable");

        if (!products.length) {
            tbody.innerHTML =
                '<tr><td colspan="5">No products available.</td></tr>';
            return;
        }

        tbody.innerHTML = products.map(product => `
            <tr>
                <td>${escapeHTML(product.id)}</td>
                <td>${escapeHTML(product.name)}</td>
                <td>${escapeHTML(product.category)}</td>
                <td>${escapeHTML(product.unit)}</td>
                <td>₹${Number(product.price || 0).toFixed(2)}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("productsTable", 5, error.message);
    }
}

function initializeProductForm() {
    const form = $("productForm");
    if (!form) return;

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const product = {
            name: $("productName").value.trim(),
            category: $("productCategory").value.trim(),
            unit: $("productUnit").value.trim(),
            price: Number($("productPrice").value)
        };

        try {
            await apiRequest(API.products, {
                method: "POST",
                body: JSON.stringify(product)
            });

            showMessage("productMessage", "Product added successfully!");
            form.reset();
            $("productUnit").value = "kg";

            await loadProducts();
            await loadDashboard();

        } catch (error) {
            showMessage("productMessage", error.message, false);
        }
    });
}

/* ==========================================
   CUSTOMERS
========================================== */

async function loadCustomers() {
    setTableLoading("customersTable", 5);

    try {
        const customers = await apiRequest(API.customers);
        const tbody = $("customersTable");

        if (!customers.length) {
            tbody.innerHTML =
                '<tr><td colspan="5">No customers registered.</td></tr>';
            return;
        }

        tbody.innerHTML = customers.map(customer => `
            <tr>
                <td>${escapeHTML(customer.id)}</td>
                <td>${escapeHTML(customer.full_name)}</td>
                <td>${escapeHTML(customer.email)}</td>
                <td>${escapeHTML(customer.phone)}</td>
                <td>${escapeHTML(customer.created_at)}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("customersTable", 5, error.message);
    }
}

/* ==========================================
   ORDERS
========================================== */

async function loadOrders() {
    setTableLoading("ordersTable", 8);

    try {
        const orders = await apiRequest(API.orders);
        const tbody = $("ordersTable");

        if (!orders.length) {
            tbody.innerHTML =
                '<tr><td colspan="8">No orders found.</td></tr>';
            return;
        }

        const statuses = [
            "pending",
            "confirmed",
            "processing",
            "shipped",
            "delivered",
            "cancelled"
        ];

        tbody.innerHTML = orders.map(order => {
            const options = statuses.map(status => `
                <option value="${status}"
                    ${order.status === status ? "selected" : ""}>
                    ${status}
                </option>
            `).join("");

            return `
                <tr>
                    <td>#${escapeHTML(order.id)}</td>
                    <td>${escapeHTML(order.customer_name)}</td>
                    <td>${escapeHTML(order.customer_email)}</td>
                    <td>${escapeHTML(order.product_name || order.product_id)}</td>
                    <td>${escapeHTML(order.quantity)}</td>
                    <td>${escapeHTML(order.region)}</td>
                    <td>${statusBadge(order.status)}</td>
                    <td>
                        <select class="order-status"
                            data-order-id="${escapeHTML(order.id)}"
                            ${["delivered", "cancelled"].includes(order.status)
                                ? "disabled" : ""}>
                            ${options}
                        </select>
                        <button class="update-order-btn"
                            data-order-id="${escapeHTML(order.id)}"
                            ${["delivered", "cancelled"].includes(order.status)
                                ? "disabled" : ""}>
                            Update
                        </button>
                    </td>
                </tr>
            `;
        }).join("");

    } catch (error) {
        setTableError("ordersTable", 8, error.message);
    }
}

function initializeOrderUpdates() {
    const tbody = $("ordersTable");
    if (!tbody) return;

    tbody.addEventListener("click", async event => {
        const button = event.target.closest(".update-order-btn");
        if (!button || button.disabled) return;

        const orderId = button.dataset.orderId;
        const select = tbody.querySelector(
            `.order-status[data-order-id="${orderId}"]`
        );

        if (!select) return;

        button.disabled = true;

        try {
            await apiRequest(`/api/admin/orders/${orderId}/status`, {
                method: "POST",
                body: JSON.stringify({
                    status: select.value
                })
            });

            alert("Order status updated successfully.");

            await loadOrders();
            await loadDashboard();
            await loadShipments();

        } catch (error) {
            alert(error.message);
            button.disabled = false;
        }
    });
}

/* ==========================================
   INVENTORY
========================================== */

async function loadInventory() {
    setTableLoading("inventoryTable", 7);

    try {
        const inventory = await apiRequest(API.inventory);
        const tbody = $("inventoryTable");

        if (!inventory.length) {
            tbody.innerHTML =
                '<tr><td colspan="7">No inventory records.</td></tr>';
            return;
        }

        tbody.innerHTML = inventory.map(item => `
            <tr>
                <td>${escapeHTML(item.id)}</td>
                <td>${escapeHTML(item.product_name || item.product_id)}</td>
                <td>${escapeHTML(item.warehouse_name || item.warehouse_id)}</td>
                <td>${escapeHTML(item.quantity)}</td>
                <td>${escapeHTML(item.reserved)}</td>
                <td>${escapeHTML(item.available)}</td>
                <td>${escapeHTML(item.expiry_date || "No expiry")}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("inventoryTable", 7, error.message);
    }
}

function initializeInventoryForm() {
    const form = $("inventoryForm");
    if (!form) return;

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const inventory = {
            product_id: Number($("inventoryProduct").value),
            warehouse_id: Number($("inventoryWarehouse").value),
            quantity: Number($("inventoryQuantity").value),
            expiry_date: $("inventoryExpiry").value || null
        };

        try {
            await apiRequest(API.inventory, {
                method: "POST",
                body: JSON.stringify(inventory)
            });

            showMessage("inventoryMessage", "Stock added successfully!");
            form.reset();

            await loadInventory();
            await loadDashboard();

        } catch (error) {
            showMessage("inventoryMessage", error.message, false);
        }
    });
}

/* ==========================================
   WAREHOUSES
========================================== */

async function loadWarehouses() {
    setTableLoading("warehousesTable", 5);

    try {
        const warehouses = await apiRequest(API.warehouses);
        const tbody = $("warehousesTable");

        if (!warehouses.length) {
            tbody.innerHTML =
                '<tr><td colspan="5">No warehouses found.</td></tr>';
            return;
        }

        tbody.innerHTML = warehouses.map(item => `
            <tr>
                <td>${escapeHTML(item.id)}</td>
                <td>${escapeHTML(item.name)}</td>
                <td>${escapeHTML(item.region)}</td>
                <td>${escapeHTML(item.latitude)}</td>
                <td>${escapeHTML(item.longitude)}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("warehousesTable", 5, error.message);
    }
}

/* ==========================================
   SHIPMENTS
========================================== */

async function loadShipments() {
    setTableLoading("shipmentsTable", 7);

    try {
        const shipments = await apiRequest(API.shipments);
        const tbody = $("shipmentsTable");

        if (!shipments.length) {
            tbody.innerHTML =
                '<tr><td colspan="7">No shipments found.</td></tr>';
            return;
        }

        tbody.innerHTML = shipments.map(item => `
            <tr>
                <td>#${escapeHTML(item.id)}</td>
                <td>#${escapeHTML(item.order_id)}</td>
                <td>${escapeHTML(item.customer_name)}</td>
                <td>${escapeHTML(item.warehouse_name || item.warehouse_id)}</td>
                <td>${escapeHTML(item.region)}</td>
                <td>${statusBadge(item.status)}</td>
                <td>${escapeHTML(item.created_at)}</td>
            </tr>
        `).join("");

    } catch (error) {
        setTableError("shipmentsTable", 7, error.message);
    }
}

/* ==========================================
   REGIONAL DEMAND
========================================== */

async function loadDemand() {
    setTableLoading("demandTable", 6);

    const hours = $("demandHours")?.value || 24;

    try {
        const response = await apiRequest(
            `${API.demand}?hours=${encodeURIComponent(hours)}`
        );

        const data = response.data || [];
        const tbody = $("demandTable");

        if (!data.length) {
            tbody.innerHTML =
                '<tr><td colspan="6">No demand data available yet.</td></tr>';
            updateDemandChart([]);
            return;
        }

        tbody.innerHTML = data.map(item => `
            <tr>
                <td>${escapeHTML(item.region)}</td>
                <td>${escapeHTML(item.product_name || item.product_id || "-")}</td>
                <td>${escapeHTML(item.searches ?? 0)}</td>
                <td>${escapeHTML(item.cart_additions ?? 0)}</td>
                <td>${escapeHTML(item.orders ?? item.order_events ?? 0)}</td>
                <td>${escapeHTML(item.demand_score ?? 0)}</td>
            </tr>
        `).join("");

        updateDemandChart(data);

    } catch (error) {
        setTableError("demandTable", 6, error.message);
        updateDemandChart([]);
    }
}

function updateDemandChart(data) {
    const canvas = $("demandChart");
    if (!canvas || typeof Chart === "undefined") return;

    const regions = [...new Set(
        data.map(item => item.region || "Unknown")
    )];

    const values = regions.map(region => {
        return data
            .filter(item => (item.region || "Unknown") === region)
            .reduce((sum, item) => {
                return sum + Number(item.demand_score || 0);
            }, 0);
    });

    if (demandChart) {
        demandChart.destroy();
    }

    demandChart = new Chart(canvas, {
        type: "bar",
        data: {
            labels: regions,
            datasets: [{
                label: "Regional Demand Score",
                data: values,
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    display: true
                }
            },
            scales: {
                y: {
                    beginAtZero: true
                }
            }
        }
    });
}

/* ==========================================
   SOCKET.IO LIVE UPDATES
========================================== */

function initializeSocket() {
    if (typeof io === "undefined") {
        console.warn("Socket.IO library unavailable.");
        return;
    }

    const socket = io({
        transports: ["websocket", "polling"]
    });

    socket.on("connect", () => {
        console.log("FreshTrack live connection established.");
    });

    socket.on("disconnect", () => {
        console.log("FreshTrack live connection disconnected.");
    });

    socket.on("new_order", () => {
        loadDashboard();
        loadOrders();
    });

    socket.on("order_status_updated", () => {
        loadOrders();
        loadDashboard();
        loadShipments();
    });

    socket.on("inventory_updated", () => {
        loadInventory();
        loadDashboard();
    });

    socket.on("products_updated", () => {
        loadProducts();
        loadDashboard();
    });

    socket.on("demand_updated", () => {
        const section = $("demand");
        if (section?.classList.contains("active")) {
            loadDemand();
        }
    });

    socket.on("shipment_updated", () => {
        loadShipments();
    });

    return socket;
}

/* ==========================================
   INITIALIZE
========================================== */

document.addEventListener("DOMContentLoaded", () => {
    initializeNavigation();
    initializeProductForm();
    initializeInventoryForm();
    initializeOrderUpdates();

    initializeSocket();

    loadDashboard();
    loadProducts();
    loadCustomers();
    loadOrders();
    loadInventory();
    loadWarehouses();
    loadShipments();

    const demandHours = $("demandHours");

    if (demandHours) {
        demandHours.addEventListener("change", loadDemand);
    }

    console.log("FreshTrack Admin Dashboard initialized.");
});
