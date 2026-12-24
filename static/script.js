
/* ==========================================================
   FRESHTRACK - MAIN JAVASCRIPT
   Products | Search | Categories | Cart | Market Rates
   Compatible with the FreshTrack Flask API
========================================================== */

(function () {
    "use strict";

    /* =========================
       1. CONFIGURATION
    ========================= */

    const API = {
        products: "/api/products",
        marketRates: "/api/market-rates",
        cart: "/api/cart",
        orders: "/api/orders",
        demandSearch: "/api/demand/search",
        login: "/login"
    };

    const FALLBACK_IMAGE =
        "https://images.unsplash.com/photo-1542838132-92c53300491e?w=600&auto=format&fit=crop";

    const state = {
        products: [],
        marketRates: [],
        activeCategory: "All",
        searchTerm: "",
        isLoadingProducts: false
    };

    /* =========================
       2. DOM HELPERS
    ========================= */

    function getElement(id) {
        return document.getElementById(id);
    }

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, function (character) {
            const entities = {
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            };

            return entities[character];
        });
    }

    function formatPrice(value) {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "Price unavailable";
        }

        return new Intl.NumberFormat("en-IN", {
            style: "currency",
            currency: "INR",
            maximumFractionDigits: 2
        }).format(number);
    }

    function formatNumber(value) {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "N/A";
        }

        return new Intl.NumberFormat("en-IN", {
            maximumFractionDigits: 2
        }).format(number);
    }

    function formatDate(value) {
        if (!value) {
            return "N/A";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return escapeHtml(value);
        }

        return date.toLocaleDateString("en-IN");
    }

function getProductImage(image) {
    if (!image) {
        return FALLBACK_IMAGE;
    }

    const value = String(image).trim();

    // External image URLs
    if (/^https?:\/\//i.test(value)) {
        return value;
    }

    // Already using the Flask image route
    if (value.startsWith("/product-images/")) {
        return value;
    }

    // Extract filename from old or new database paths
    const filename = value
        .replace(/^\/?static\//, "")
        .replace(/^\/?uploads\/products\//, "")
        .split("/")
        .pop();

    if (!filename) {
        return FALLBACK_IMAGE;
    }

    return "/product-images/" + encodeURIComponent(filename);
}

    async function apiRequest(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                ...(options.headers || {})
            }
        });

        let data = {};

        try {
            data = await response.json();
        } catch (error) {
            data = {};
        }

        if (response.status === 401) {
            showMessage(
                "Please log in to use your shopping cart.",
                "error"
            );

            return {
                success: false,
                unauthorized: true,
                message: "Please log in."
            };
        }

        if (!response.ok || data.success === false) {
            throw new Error(
                data.message || data.error || "Request failed."
            );
        }

        return data;
    }

    function showMessage(message, type = "info") {
        const element = getElement("productMessage");

        if (element) {
            element.textContent = message;
            element.className = "product-message alert-" + type;
        }
    }

    function setLoading(element, message) {
        if (element) {
            element.innerHTML =
                '<div class="loading">' + escapeHtml(message) + "</div>";
        }
    }

    /* =========================
       3. PRODUCT CARD
    ========================= */

    function createProductCard(product) {
        const id = Number(product.id);

        const name = escapeHtml(product.name || "Fresh Produce");
        const category = escapeHtml(product.category || "Produce");
        const unit = escapeHtml(product.unit || "kg");
        const description = escapeHtml(
            product.description || "Fresh produce from FreshTrack."
        );

        const image = escapeHtml(getProductImage(product.image));

        const price = formatPrice(product.price);

        const stock = Number(
            product.available_stock ?? product.stock ?? 0
        );

        const rating = Number(product.rating || 0);

        const ratingText = Number.isFinite(rating)
            ? rating.toFixed(1)
            : "N/A";

        const stockText = stock > 0
            ? formatNumber(stock) + " " + unit + " available"
            : "Stock unavailable";

        const disabled = stock <= 0 ? "disabled" : "";

        const buttonText = stock > 0
            ? "Add to Cart"
            : "Out of Stock";

        const marketRate = product.market_rate !== null &&
            product.market_rate !== undefined
            ? formatPrice(product.market_rate) + " / quintal"
            : "Not available";

        return `
            <article class="product-card">
                <div class="product-image">
                    <img
                        src="${image}"
                        alt="${name}"
                        loading="lazy"
                        onerror="this.onerror=null;this.src='${FALLBACK_IMAGE}'"
                    >
                </div>

                <div class="product-info">
                    <p class="product-category">${category}</p>

                    <h3>${name}</h3>

                    <p>${description}</p>

                    <div class="product-price">
                        ${price}
                        <small>/ ${unit}</small>
                    </div>

                    <p class="product-stock">
                        ${escapeHtml(stockText)}
                    </p>

                    <p class="product-rating">
                        Rating: ${escapeHtml(ratingText)}
                        (${formatNumber(product.rating_count || 0)})
                    </p>

                    <p class="product-market-rate">
                        Market reference: ${escapeHtml(marketRate)}
                    </p>

                    <button
                        type="button"
                        class="btn btn-primary"
                        onclick="addToCart(${id})"
                        ${disabled}
                    >
                        ${buttonText}
                    </button>
                </div>
            </article>
        `;
    }

    /* =========================
       4. LOAD PRODUCTS
    ========================= */

    async function loadProducts(search = "", category = "All") {
        const productGrid = getElement("productGrid");

        if (!productGrid || state.isLoadingProducts) {
            return;
        }

        state.searchTerm = String(search || "").trim();
        state.activeCategory = category || "All";
        state.isLoadingProducts = true;

        setLoading(productGrid, "Loading fresh products...");

        try {
            const params = new URLSearchParams();

            if (state.searchTerm) {
                params.set("search", state.searchTerm);
            }

            if (state.activeCategory &&
                state.activeCategory.toLowerCase() !== "all") {
                params.set("category", state.activeCategory);
            }

            const url = API.products +
                (params.toString() ? "?" + params.toString() : "");

            const data = await apiRequest(url);

            state.products = Array.isArray(data.products)
                ? data.products
                : [];

            if (state.products.length === 0) {
                productGrid.innerHTML = `
                    <div class="empty-state">
                        <h3>No products found</h3>
                        <p>Try another product name or category.</p>
                    </div>
                `;
                return;
            }

            productGrid.innerHTML = state.products
                .map(createProductCard)
                .join("");

            showMessage(
                state.products.length + " product(s) found.",
                "success"
            );

        } catch (error) {
            console.error("FreshTrack product error:", error);

            productGrid.innerHTML = `
                <div class="empty-state">
                    <h3>Unable to load products</h3>
                    <p>${escapeHtml(error.message)}</p>
                    <button
                        class="btn btn-primary"
                        type="button"
                        onclick="loadProducts()"
                    >
                        Try Again
                    </button>
                </div>
            `;

        } finally {
            state.isLoadingProducts = false;
        }
    }

    /* =========================
       5. PRODUCT SEARCH
    ========================= */

    let searchTimer = null;

    function initializeSearch() {
        const searchInput = getElement("productSearch");
        const searchButton = getElement("searchBtn");

        if (searchButton) {
            searchButton.addEventListener("click", function () {
                const term = searchInput
                    ? searchInput.value.trim()
                    : "";

                loadProducts(term, "All");
                recordSearch(term);
            });
        }

        if (searchInput) {
            searchInput.addEventListener("keydown", function (event) {
                if (event.key === "Enter") {
                    event.preventDefault();

                    const term = searchInput.value.trim();

                    loadProducts(term, "All");
                    recordSearch(term);
                }
            });

            searchInput.addEventListener("input", function () {
                clearTimeout(searchTimer);

                searchTimer = setTimeout(function () {
                    const term = searchInput.value.trim();

                    loadProducts(term, "All");

                    if (term.length >= 2) {
                        recordSearch(term);
                    }
                }, 450);
            });
        }
    }

    async function recordSearch(term) {
        if (!term || term.length < 2) {
            return;
        }

        try {
            await fetch(API.demandSearch, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    term: term,
                    region: ""
                })
            });
        } catch (error) {
            console.warn("Search activity was not recorded.");
        }
    }

    /* =========================
       6. CATEGORY FILTER
    ========================= */

    function initializeCategories() {
        document.querySelectorAll("[data-category]").forEach(function (button) {
            button.addEventListener("click", function () {
                const category = button.dataset.category || "All";

                document.querySelectorAll("[data-category]").forEach(function (item) {
                    item.classList.remove("active");
                });

                button.classList.add("active");

                const searchInput = getElement("productSearch");

                if (searchInput) {
                    searchInput.value = "";
                }

                loadProducts("", category);

                const productSection = getElement("products");

                if (productSection) {
                    productSection.scrollIntoView({
                        behavior: "smooth"
                    });
                }
            });
        });
    }

    /* =========================
       7. ADD TO CART
    ========================= */

    async function addToCart(productId, quantity = 1) {
        const id = Number(productId);

        if (!Number.isInteger(id) || id <= 0) {
            showMessage("Invalid product.", "error");
            return;
        }

        try {
            const data = await apiRequest(API.cart, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    product_id: id,
                    quantity: Number(quantity)
                })
            });

            if (data.unauthorized) {
                window.location.href = API.login;
                return;
            }

            showMessage(
                data.message || "Product added to your cart.",
                "success"
            );

            updateCartCount();

        } catch (error) {
            console.error("Add to cart error:", error);

            showMessage(error.message, "error");
        }
    }

    /* =========================
       8. CART COUNT
    ========================= */

    async function updateCartCount() {
        const countElement = getElement("cartCount");

        if (!countElement) {
            return;
        }

        try {
            const data = await apiRequest(API.cart);

            if (data.unauthorized) {
                countElement.textContent = "0";
                return;
            }

            const items = Array.isArray(data.items)
                ? data.items
                : [];

            const count = items.reduce(function (total, item) {
                return total + Number(item.quantity || 0);
            }, 0);

            countElement.textContent = formatNumber(count);

        } catch (error) {
            console.warn("Cart count unavailable:", error.message);
        }
    }

    /* =========================
       9. LOAD MARKET RATES
    ========================= */

    function createMarketRateRow(rate) {
        const commodity = escapeHtml(
            rate.commodity || "Unknown product"
        );

        const market = escapeHtml(
            rate.market || rate.district || rate.state || "N/A"
        );

        const stateName = escapeHtml(rate.state || "N/A");

        const district = escapeHtml(rate.district || "N/A");

        const modalPrice = rate.modal_price !== null &&
            rate.modal_price !== undefined
            ? "₹" + formatNumber(rate.modal_price)
            : "N/A";

        const minPrice = rate.min_price !== null &&
            rate.min_price !== undefined
            ? "₹" + formatNumber(rate.min_price)
            : "N/A";

        const maxPrice = rate.max_price !== null &&
            rate.max_price !== undefined
            ? "₹" + formatNumber(rate.max_price)
            : "N/A";

        const date = formatDate(rate.arrival_date);

        return `
            <tr>
                <td>${commodity}</td>
                <td>${market}</td>
                <td>${district}</td>
                <td>${stateName}</td>
                <td>${minPrice}</td>
                <td>${maxPrice}</td>
                <td><strong>${modalPrice}</strong></td>
                <td>${date}</td>
            </tr>
        `;
    }

    async function loadMarketPrices() {
        const tableBody = getElement("marketRatesBody");

        if (!tableBody) {
            return;
        }

        setLoading(tableBody, "Loading market prices...");

        try {
            const data = await apiRequest(
                API.marketRates + "?limit=50"
            );

            state.marketRates = Array.isArray(data.prices)
                ? data.prices
                : [];

            if (state.marketRates.length === 0) {
                tableBody.innerHTML = `
                    <tr>
                        <td colspan="8">
                            No market-rate records available.
                        </td>
                    </tr>
                `;
                return;
            }

            tableBody.innerHTML = state.marketRates
                .map(createMarketRateRow)
                .join("");

        } catch (error) {
            console.error("Market rate error:", error);

            tableBody.innerHTML = `
                <tr>
                    <td colspan="8">
                        Unable to load market rates:
                        ${escapeHtml(error.message)}
                    </td>
                </tr>
            `;
        }
    }

    /* =========================
       10. MOBILE NAVIGATION
    ========================= */

    function initializeNavigation() {
        const menuButton = getElement("menuToggle");
        const navigation = getElement("mainNav");

        if (!menuButton || !navigation) {
            return;
        }

        menuButton.addEventListener("click", function () {
            const isOpen = navigation.classList.toggle("open");

            menuButton.setAttribute(
                "aria-expanded",
                String(isOpen)
            );
        });

        navigation.querySelectorAll("a").forEach(function (link) {
            link.addEventListener("click", function () {
                navigation.classList.remove("open");
                menuButton.setAttribute("aria-expanded", "false");
            });
        });

        document.addEventListener("click", function (event) {
            if (
                !navigation.contains(event.target) &&
                !menuButton.contains(event.target)
            ) {
                navigation.classList.remove("open");
                menuButton.setAttribute("aria-expanded", "false");
            }
        });
    }

    /* =========================
       11. FOOTER YEAR
    ========================= */

    function initializeFooterYear() {
        const yearElement = getElement("currentYear");

        if (yearElement) {
            yearElement.textContent = new Date().getFullYear();
        }
    }

    /* =========================
       12. INITIALIZE APP
    ========================= */

    function initializeFreshTrack() {
        initializeNavigation();
        initializeSearch();
        initializeCategories();
        initializeFooterYear();

        loadProducts();
        loadMarketPrices();
        updateCartCount();
    }

    /* =========================
       13. PUBLIC FUNCTIONS
    ========================= */

    window.loadProducts = loadProducts;
    window.loadMarketPrices = loadMarketPrices;
    window.addToCart = addToCart;
    window.updateCartCount = updateCartCount;

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initializeFreshTrack
        );
    } else {
        initializeFreshTrack();
    }

})();
