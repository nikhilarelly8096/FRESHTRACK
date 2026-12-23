

"use strict";

// ========================================
// FRESHTRACK ADMIN DASHBOARD
// ========================================

const API = {
    stats: "/api/admin/stats",
    demand: "/api/admin/demand",
    products: "/api/admin/products",
    customers: "/api/admin/customers",
    warehouses: "/api/admin/warehouses",
    inventory: "/api/admin/inventory",
    orders: "/api/admin/orders",
    shipments: "/api/admin/shipments"
};

let currentSection = "overview";
let cachedProducts = [];
let refreshInProgress = false;

const $ = id => document.getElementById(id);

// ========================================
// HELPERS
// ========================================

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function money(value) {
    const amount = Number(value);

    if (!Number.isFinite(amount)) return "—";

    return amount.toLocaleString("en-IN", {
        style: "currency",
        currency: "INR",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function showMessage(message, type = "success") {
    const box = $("message");
    if (!box) return;

    box.textContent = message;
    box.className = "message " + type;
    box.style.display = "block";

    window.clearTimeout(showMessage.timer);

    showMessage.timer = window.setTimeout(() => {
        box.style.display = "none";
    }, 4500);
}

function getRows(result, preferredKeys = []) {
    if (Array.isArray(result)) return result;

    if (!result || typeof result !== "object") return [];

    for (const key of preferredKeys) {
        if (Array.isArray(result[key])) return result[key];
    }

    const commonKeys = [
        "data",
        "items",
        "products",
        "orders",
        "customers",
        "warehouses",
        "inventory",
        "shipments",
        "demand"
    ];

    for (const key of commonKeys) {
        if (Array.isArray(result[key])) return result[key];
    }

    return [];
}

function showLoading(id, colspan, message = "Loading...") {
    const tbody = $(id);
    if (!tbody) return;

    tbody.innerHTML = `
        <tr>
            <td colspan="${colspan}" class="empty">
                ${escapeHTML(message)}
            </td>
        </tr>
    `;
}

function setTable(id, rows, columns, emptyMessage = "No records found.") {
    const tbody = $(id);
    if (!tbody) return;

    if (!rows.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="${columns.length}" class="empty">
                    ${escapeHTML(emptyMessage)}
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = rows.map(row => `
        <tr>
            ${columns.map(column => `<td>${column(row)}</td>`).join("")}
        </tr>
    `).join("");
}

// ========================================
// API REQUEST HANDLER
// ========================================

async function api(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options,
        headers: {
            ...(options.body ? {
                "Content-Type": "application/json"
            } : {}),
            ...(options.headers || {})
        }
    });

    if (response.redirected) {
        window.location.href = response.url;
        throw new Error("Your session has expired.");
    }

    const contentType = response.headers.get("content-type") || "";

    if (!contentType.includes("application/json")) {
        if (response.status === 401 || response.status === 403) {
            throw new Error("Admin login required.");
        }

        throw new Error(
            "The server did not return JSON. Check the Flask API route."
        );
    }

    const result = await response.json();

    if (response.status === 401 || response.status === 403) {
        throw new Error("Admin login required. Please sign in again.");
    }

    if (!response.ok || result.success === false) {
        throw new Error(
            result.message ||
            result.error ||
            `Request failed (${response.status}).`
        );
    }

    return result;
}

// ========================================
// NAVIGATION
// ========================================

document.querySelectorAll(".nav-item[data-section]").forEach(button => {
    button.addEventListener("click", () => {
        openSection(button.dataset.section);
    });
});

function openSection(section) {
    const target = $(section);
    if (!target) return;

    currentSection = section;

    document.querySelectorAll(".section").forEach(item => {
        item.classList.remove("active");
    });

    document.querySelectorAll(".nav-item[data-section]").forEach(item => {
        item.classList.toggle(
            "active",
            item.dataset.section === section
        );
    });

    target.classList.add("active");

    const titles = {
        overview: "Dashboard Overview",
        products: "Product Management",
        customers: "Customer Management",
        warehouses: "Warehouse Management",
        inventory: "Inventory Management",
        orders: "Order Management",
        shipments: "Shipment Management",
        demand: "Regional Demand Analytics"
    };

    $("pageTitle").textContent = titles[section] || "FreshTrack Admin";

    loadSection(section);
}

async function loadSection(section) {
    try {
        switch (section) {
            case "overview":
                await loadOverview();
                break;

            case "products":
                await loadProducts();
                break;

            case "customers":
                await loadCustomers();
                break;

            case "warehouses":
                await loadWarehouses();
                break;

            case "inventory":
                await loadInventory();
                break;

            case "orders":
                await loadOrders();
                break;

            case "shipments":
                await loadShipments();
                break;

            case "demand":
                await loadDemand();
                break;
        }
    } catch (error) {
        showMessage(error.message, "error");
    }
}

function refreshCurrentSection() {
    loadSection(currentSection);
}

// ========================================
// OVERVIEW
// ========================================

async function loadOverview() {
    const result = await api(API.stats);
    const stats = result.stats || result;

    $("totalProducts").textContent =
        stats.total_products ?? stats.products ?? "—";

    $("totalCustomers").textContent =
        stats.total_customers ?? stats.customers ?? "—";

    $("totalOrders").textContent =
        stats.total_orders ?? stats.orders ?? "—";

    $("totalRevenue").textContent =
        money(stats.total_revenue ?? stats.revenue);

    // Recent orders
    const ordersResult = await api(API.orders);

    const orders = getRows(ordersResult, ["orders"]);

    setTable(
        "recentOrders",
        orders.slice(0, 5),
        [
            row => escapeHTML(row.id ?? row.order_id ?? "—"),
            row => `<span class="status">${escapeHTML(row.status || "Pending")}</span>`,
            row => money(row.total_amount ?? row.total ?? row.amount)
        ],
        "No recent orders."
    );

    // Demand overview
    const demandResult = await api(API.demand);

    const demand = getRows(demandResult, ["demand"]);

    setTable(
        "overviewDemand",
        demand,
        [
            row => escapeHTML(row.region || "Unknown"),
            row => escapeHTML(
                row.total_events ??
                row.demand_count ??
                row.count ??
                0
            )
        ],
        "No regional demand data."
    );
}

// ========================================
// PRODUCTS
// ========================================

async function loadProducts() {
    showLoading("productsTable", 6);

    const result = await api(API.products);

    cachedProducts = getRows(result, ["products"]);

    setTable("productsTable", cachedProducts, [
        row => escapeHTML(row.id),
        row => escapeHTML(row.name),
        row => escapeHTML(row.category || "—"),
        row => money(row.price),
        row => escapeHTML(row.unit || "kg"),
        row => `
            <div class="actions">
                <button class="btn"
                    type="button"
                    onclick="editProduct(${Number(row.id)})">
                    Edit
                </button>

                <button class="btn btn-danger"
                    type="button"
                    onclick="deleteProduct(${Number(row.id)})">
                    Delete
                </button>
            </div>
        `
    ], "No products available.");
}

const productForm = $("productForm");

productForm.addEventListener("submit", async event => {
    event.preventDefault();

    const id = $("productId").value;

    const data = {
        name: $("productName").value.trim(),
        category: $("productCategory").value.trim(),
        price: Number($("productPrice").value),
        unit: $("productUnit").value,
        image: $("productImage").value.trim()
    };

    if (
        !data.name ||
        !Number.isFinite(data.price) ||
        data.price < 0
    ) {
        showMessage("Enter a valid product name and price.", "error");
        return;
    }

    try {
        const url = id
            ? `${API.products}/${encodeURIComponent(id)}`
            : API.products;

        await api(url, {
            method: id ? "PUT" : "POST",
            body: JSON.stringify(data)
        });

        showMessage(id ? "Product updated successfully." : "Product added successfully.");

        resetProductForm();
        await loadProducts();

    } catch (error) {
        showMessage(error.message, "error");
    }
});

async function editProduct(id) {
    const product = cachedProducts.find(
        item => Number(item.id) === Number(id)
    );

    if (!product) {
        showMessage("Product not found. Refresh the product list.", "error");
        return;
    }

    $("productId").value = product.id;
    $("productName").value = product.name || "";
    $("productCategory").value = product.category || "";
    $("productPrice").value = product.price ?? "";
    $("productUnit").value = product.unit || "kg";
    $("productImage").value = product.image || "";

    $("productFormTitle").textContent = "Edit Product";

    window.scrollTo({
        top: 0,
        behavior: "smooth"
    });
}

async function deleteProduct(id) {
    if (!window.confirm("Are you sure you want to delete this product?")) {
        return;
    }

    try {
        await api(
            `${API.products}/${encodeURIComponent(id)}`,
            { method: "DELETE" }
        );

        showMessage("Product deleted successfully.");
        await loadProducts();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

function resetProductForm() {
    productForm.reset();

    $("productId").value = "";
    $("productFormTitle").textContent = "Add New Product";
}

// ========================================
// CUSTOMERS
// ========================================

async function loadCustomers() {
    showLoading("customersTable", 5);

    const result = await api(API.customers);

    const customers = getRows(result, ["customers"]);

    setTable("customersTable", customers, [
        row => escapeHTML(row.id),
        row => escapeHTML(row.name ?? row.full_name ?? "—"),
        row => escapeHTML(row.email || "—"),
        row => escapeHTML(row.phone || "—"),
        row => escapeHTML(row.region ?? row.city ?? "—")
    ], "No customers found.");
}

// ========================================
// WAREHOUSES
// ========================================

async function loadWarehouses() {
    showLoading("warehousesTable", 3);

    const result = await api(API.warehouses);

    const warehouses = getRows(result, ["warehouses"]);

    setTable("warehousesTable", warehouses, [
        row => escapeHTML(row.id),
        row => escapeHTML(row.name),
        row => escapeHTML(row.location)
    ], "No warehouses found.");
}

$("warehouseForm").addEventListener("submit", async event => {
    event.preventDefault();

    const data = {
        name: $("warehouseName").value.trim(),
        location: $("warehouseLocation").value.trim(),
        latitude: $("warehouseLatitude").value,
        longitude: $("warehouseLongitude").value
    };

    if (!data.name || !data.location) {
        showMessage("Enter warehouse name and location.", "error");
        return;
    }

    try {
        await api(API.warehouses, {
            method: "POST",
            body: JSON.stringify(data)
        });

        showMessage("Warehouse added successfully.");

        $("warehouseForm").reset();
        await loadWarehouses();

    } catch (error) {
        showMessage(error.message, "error");
    }
});

// ========================================
// INVENTORY
// ========================================

async function loadInventory() {
    showLoading("inventoryTable", 5);

    const result = await api(API.inventory);

    const inventory = getRows(result, ["inventory"]);

    setTable("inventoryTable", inventory, [
        row => escapeHTML(row.product_name ?? row.product ?? "—"),
        row => escapeHTML(row.warehouse_name ?? row.warehouse ?? "—"),
        row => escapeHTML(
            row.available_quantity ?? row.quantity ?? 0
        ),
        row => escapeHTML(row.reserved_quantity ?? 0),
        row => escapeHTML(row.updated_at ?? "—")
    ], "No inventory records found.");
}

// ========================================
// ORDERS
// ========================================

async function loadOrders() {
    showLoading("ordersTable", 5);

    const result = await api(API.orders);

    const orders = getRows(result, ["orders"]);

    setTable("ordersTable", orders, [
        row => escapeHTML(row.id ?? row.order_id),
        row => escapeHTML(
            row.customer_name ??
            row.name ??
            row.user_id ??
            "—"
        ),
        row => money(row.total_amount ?? row.total ?? row.amount),
        row => `<span class="status">${escapeHTML(row.status || "Pending")}</span>`,
        row => `
            <div class="actions">
                <select id="order-status-${Number(row.id)}">
                    <option value="pending">Pending</option>
                    <option value="confirmed">Confirmed</option>
                    <option value="processing">Processing</option>
                    <option value="shipped">Shipped</option>
                    <option value="delivered">Delivered</option>
                    <option value="cancelled">Cancelled</option>
                </select>

                <button
                    class="btn btn-primary"
                    type="button"
                    onclick="updateOrderStatus(${Number(row.id)})">
                    Update
                </button>
            </div>
        `
    ], "No orders found.");

    orders.forEach(row => {
        const select = $(`order-status-${row.id}`);

        if (select) {
            select.value = row.status || "pending";
        }
    });
}

async function updateOrderStatus(id) {
    const select = $(`order-status-${id}`);

    if (!select) return;

    try {
        await api(`/api/admin/orders/${encodeURIComponent(id)}/status`, {
            method: "POST",
            body: JSON.stringify({
                status: select.value
            })
        });

        showMessage("Order status updated successfully.");

        await loadOrders();

    } catch (error) {
        showMessage(error.message, "error");
    }
}

// ========================================
// SHIPMENTS
// ========================================

async function loadShipments() {
    showLoading("shipmentsTable", 4);

    const result = await api(API.shipments);

    const shipments = getRows(result, ["shipments"]);

    setTable("shipmentsTable", shipments, [
        row => escapeHTML(row.id ?? row.shipment_id),
        row => escapeHTML(row.order_id ?? "—"),
        row => escapeHTML(
            row.warehouse_name ??
            row.warehouse_id ??
            "—"
        ),
        row => `<span class="status">${escapeHTML(row.status || "Pending")}</span>`
    ], "No shipments found.");
}

// ========================================
// REGIONAL DEMAND
// ========================================

async function loadDemand() {
    showLoading("demandTable", 3);

    const result = await api(API.demand);

    const demand = getRows(result, ["demand"]);

    setTable("demandTable", demand, [
        row => escapeHTML(row.region || "Unknown"),
        row => escapeHTML(
            row.product_name ??
            row.product ??
            "All Products"
        ),
        row => escapeHTML(
            row.total_events ??
            row.demand_count ??
            row.count ??
            0
        )
    ], "No demand data found.");
}

// ========================================
// STARTUP AND AUTO REFRESH
// ========================================

document.addEventListener("DOMContentLoaded", () => {
    loadOverview();

    window.setInterval(async () => {
        if (
            document.visibilityState !== "visible" ||
            refreshInProgress
        ) {
            return;
        }

        refreshInProgress = true;

        try {
            await loadSection(currentSection);
        } finally {
            refreshInProgress = false;
        }

    }, 30000);
});
