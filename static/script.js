

/* =========================================================
   FRESHTRACK - MAIN FRONTEND JAVASCRIPT
   File: static/script.js
   ========================================================= */

(function () {
    "use strict";

    const API = {
        products: "/api/products",
        marketRates: "/api/market-rates",
        cart: "/api/cart"
    };

    const FALLBACK_IMAGE =
        "https://images.unsplash.com/photo-1542838132-92c53300491e?w=600&auto=format&fit=crop";

    const MARKET_RATE_ENDPOINTS = [
        API.marketRates
    ];

    let currentSearch = "";
    let currentCategory = "";
    let productRequestNumber = 0;

    const $ = (selector) => document.querySelector(selector);

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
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

    function safeNumber(value, fallback = 0) {
        const number = Number(value);
        return Number.isFinite(number) ? number : fallback;
    }

    function getImageUrl(image) {
        if (!image) {
            return FALLBACK_IMAGE;
        }

        const value = String(image).trim();

        if (/^https?:\/\//i.test(value)) {
            return value;
        }

        if (value.startsWith("/")) {
            return value;
        }

        // Uploaded product images are normally stored under uploads/products.
        return "/" + value.replace(/^\.\/+/, "");
    }

    function setMessage(message, type = "info") {
        const element = $("#productMessage");

        if (!element) return;

        element.textContent = message;
        element.className = "product-message " + type;
    }

    function clearMessage() {
        const element = $("#productMessage");

        if (!element) return;

        element.textContent = "";
        element.className = "product-message";
    }

    function showProductLoading() {
        const grid = $("#productGrid");

        if (!grid) return;

        grid.innerHTML = `
            <div class="loading-message">
                Loading fresh products...
            </div>
        `;
    }

    function showProductError(message) {
        const grid = $("#productGrid");

        if (!grid) return;

        grid.innerHTML = `
            <div class="empty-products">
                <div class="empty-icon">⚠️</div>
                <h3>Unable to load products</h3>
                <p>${escapeHtml(message)}</p>
                <button type="button" class="btn btn-outline" id="retryProductsBtn">
                    Try Again
                </button>
            </div>
        `;

        const retryButton = $("#retryProductsBtn");

        if (retryButton) {
            retryButton.addEventListener("click", function () {
                loadProducts(currentSearch, currentCategory);
            });
        }
    }

    function renderRating(product) {
        const rating = safeNumber(product.rating, 0);
        const count = safeNumber(product.rating_count, 0);

        if (rating <= 0 || count <= 0) {
            return `
                <div class="product-rating">
                    <span class="rating-count">No reviews yet</span>
                </div>
            `;
        }

        const rounded = Math.max(0, Math.min(5, rating));
        const stars = "★".repeat(Math.round(rounded)) +
            "☆".repeat(5 - Math.round(rounded));

        return `
            <div class="product-rating">
                <span class="rating-stars" aria-label="${rounded.toFixed(1)} out of 5 stars">
                    ${stars}
                </span>
                <span class="rating-value">${rounded.toFixed(1)}</span>
                <span class="rating-count">(${count})</span>
            </div>
        `;
    }

    function renderStock(product) {
        const stock = safeNumber(
            product.available_stock ?? product.stock,
            0
        );

        if (stock <= 0) {
            return `<span class="stock-status out-of-stock">Out of stock</span>`;
        }

        if (stock <= 5) {
            return `<span class="stock-status low-stock">Only ${stock} left</span>`;
        }

        return `<span class="stock-status in-stock">In stock: ${stock}</span>`;
    }

    function renderProductCard(product) {
        const id = safeNumber(product.id, 0);
        const name = escapeHtml(product.name || "Fresh Product");
        const category = escapeHtml(product.category || "Farm Produce");
        const unit = escapeHtml(product.unit || "kg");
        const description = escapeHtml(
            product.description || "Fresh agricultural produce."
        );
        const farmer = escapeHtml(product.farmer_name || "FreshTrack Farmer");
        const price = safeNumber(product.price, NaN);
        const image = escapeHtml(getImageUrl(product.image));

        const marketRate = safeNumber(product.market_rate, NaN);

        let marketHtml = "";

        if (Number.isFinite(marketRate) && marketRate > 0) {
            marketHtml = `
                <div class="market-comparison">
                    <span>Market modal price</span>
                    <strong>${formatPrice(marketRate)} / quintal</strong>
                </div>
            `;
        }

        const priceHtml = Number.isFinite(price)
            ? `<strong class="product-price">${formatPrice(price)}</strong>
               <span class="product-unit">/ ${unit}</span>`
            : `<strong class="product-price">Price unavailable</strong>`;

        return `
            <article class="product-card" data-product-id="${id}">

                <div class="product-image-container">
                    <img
                        src="${image}"
                        alt="${name}"
                        loading="lazy"
                        onerror="this.onerror=null;this.src='${FALLBACK_IMAGE}'"
                    >
                    <span class="product-category">${category}</span>
                </div>

                <div class="product-info">

                    <div class="product-title-row">
                        <h3>${name}</h3>
                    </div>

                    ${renderRating(product)}

                    <p class="product-description">
                        ${description}
                    </p>

                    <div class="product-farmer">
                        <span>👨‍🌾</span>
                        <span>${farmer}</span>
                    </div>

                    <div class="product-price-row">
                        ${priceHtml}
                    </div>

                    ${marketHtml}

                    <div class="product-stock">
                        ${renderStock(product)}
                    </div>

                    <button
                        type="button"
                        class="btn btn-primary add-cart-btn"
                        data-product-id="${id}"
                        ${safeNumber(product.available_stock ?? product.stock, 0) <= 0 ? "disabled" : ""}
                    >
                        Add to Cart
                    </button>

                </div>

            </article>
        `;
    }

    function renderProducts(products) {
        const grid = $("#productGrid");

        if (!grid) return;

        if (!Array.isArray(products) || products.length === 0) {
            grid.innerHTML = `
                <div class="empty-products">
                    <div class="empty-icon">🥬</div>
                    <h3>No products found</h3>
                    <p>Try another product name or category.</p>
                </div>
            `;
            return;
        }

        grid.innerHTML = products
            .map(renderProductCard)
            .join("");
    }

    async function loadProducts(search = "", category = "") {
        currentSearch = String(search || "").trim();
        currentCategory = String(category || "").trim();

        const requestNumber = ++productRequestNumber;

        showProductLoading();
        clearMessage();

        const params = new URLSearchParams();

        if (currentSearch) {
            params.set("search", currentSearch);
        }

        if (currentCategory && currentCategory.toLowerCase() !== "all") {
            params.set("category", currentCategory);
        }

        const url = API.products + (params.toString()
            ? "?" + params.toString()
            : "");

        try {
            const response = await fetch(url, {
                method: "GET",
                headers: {
                    "Accept": "application/json"
                }
            });

            if (!response.ok) {
                throw new Error("Product API returned HTTP " + response.status);
            }

            const data = await response.json();

            if (requestNumber !== productRequestNumber) {
                return;
            }

            if (data.success === false) {
                throw new Error(data.message || "Product loading failed.");
            }

            const products = Array.isArray(data.products)
                ? data.products
                : [];

            renderProducts(products);

            setMessage(
                products.length + " product(s) available.",
                "success"
            );

        } catch (error) {
            console.error("FreshTrack product loading error:", error);

            if (requestNumber === productRequestNumber) {
                showProductError(
                    "Please check your Flask server and /api/products endpoint."
                );
            }
        }
    }

    // Make this function available to index.html.
    window.loadProducts = loadProducts;

    /* =====================================================
       ADD TO CART
       ===================================================== */

    async function addToCart(productId, button) {
        if (!productId) return;

        const originalText = button.textContent;

        button.disabled = true;
        button.textContent = "Adding...";

        try {
            const response = await fetch(API.cart, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                body: JSON.stringify({
                    product_id: Number(productId),
                    quantity: 1
                })
            });

            const data = await response.json().catch(() => ({}));

            if (response.status === 401) {
                setMessage("Please log in before adding products to your cart.", "error");
                button.textContent = "Login Required";

                setTimeout(() => {
                    window.location.href = "/login";
                }, 1200);

                return;
            }

            if (!response.ok || data.success === false) {
                throw new Error(
                    data.message || data.error || "Could not add product to cart."
                );
            }

            button.textContent = "Added ✓";
            setMessage(data.message || "Product added to your cart.", "success");

            setTimeout(() => {
                button.textContent = originalText;
                button.disabled = false;
            }, 1500);

        } catch (error) {
            console.error("Add to cart error:", error);

            button.textContent = "Try Again";
            button.disabled = false;

            setMessage(error.message || "Unable to add product to cart.", "error");
        }
    }

    document.addEventListener("click", function (event) {
        const button = event.target.closest(".add-cart-btn");

        if (!button) return;

        const productId = button.getAttribute("data-product-id");

        addToCart(productId, button);
    });

    /* =====================================================
       MARKET PRICE TABLE
       ===================================================== */

    function marketPriceValue(value) {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "—";
        }

        return formatPrice(number);
    }

    function renderMarketPrices(prices) {
        const tbody = $("#marketRatesBody");

        if (!tbody) return;

        if (!Array.isArray(prices) || prices.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="5" class="empty-market">
                        No market price records are currently available.
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = prices.map((item) => {
            const product = escapeHtml(
                item.commodity || item.product_name || "Unknown"
            );

            const market = escapeHtml(
                item.market || item.district || item.state || "—"
            );

            return `
                <tr>
                    <td>${product}</td>
                    <td>${market}</td>
                    <td>${marketPriceValue(item.min_price)}</td>
                    <td>${marketPriceValue(item.max_price)}</td>
                    <td><strong>${marketPriceValue(item.modal_price)}</strong></td>
                </tr>
            `;
        }).join("");
    }

    async function loadMarketPrices() {
        const tbody = $("#marketRatesBody");

        if (!tbody) return;

        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="loading-message">
                    Loading market prices...
                </td>
            </tr>
        `;

        let lastError = null;

        for (const endpoint of MARKET_RATE_ENDPOINTS) {
            try {
                const response = await fetch(endpoint, {
                    method: "GET",
                    headers: {
                        "Accept": "application/json"
                    }
                });

                if (!response.ok) {
                    throw new Error("Market API returned HTTP " + response.status);
                }

                const data = await response.json();

                if (data.success === false) {
                    throw new Error(data.message || "Market price request failed.");
                }

                const prices = Array.isArray(data.prices)
                    ? data.prices
                    : [];

                renderMarketPrices(prices);
                return;

            } catch (error) {
                lastError = error;
                console.error("Market price loading error:", endpoint, error);
            }
        }

        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="empty-market">
                    Market prices are temporarily unavailable.
                </td>
            </tr>
        `;

        if (lastError) {
            console.error("All market price endpoints failed:", lastError);
        }
    }

    window.loadMarketPrices = loadMarketPrices;

    /* =====================================================
       CATEGORY FILTERS
       ===================================================== */

    function initializeCategories() {
        const categoryButtons = document.querySelectorAll("[data-category]");

        categoryButtons.forEach((button) => {
            button.addEventListener("click", function () {
                categoryButtons.forEach((item) => {
                    item.classList.remove("active");
                });

                button.classList.add("active");

                const category = button.getAttribute("data-category") || "";

                loadProducts("", category);

                const productsSection = $("#products");

                if (productsSection) {
                    productsSection.scrollIntoView({
                        behavior: "smooth",
                        block: "start"
                    });
                }
            });
        });
    }

    /* =====================================================
       SEARCH
       ===================================================== */

    function initializeSearch() {
        const input = $("#productSearch");
        const button = $("#searchBtn");

        if (!input) return;

        function performSearch() {
            document.querySelectorAll("[data-category]").forEach((item) => {
                item.classList.remove("active");
            });

            loadProducts(input.value, "");
        }

        if (button) {
            button.addEventListener("click", performSearch);
        }

        input.addEventListener("keydown", function (event) {
            if (event.key === "Enter") {
                performSearch();
            }
        });
    }

    /* =====================================================
       VIEW ALL PRODUCTS
       ===================================================== */

    function initializeViewAll() {
        const button = $("#viewProductsBtn");

        if (!button) return;

        button.addEventListener("click", function () {
            const input = $("#productSearch");

            if (input) {
                input.value = "";
            }

            document.querySelectorAll("[data-category]").forEach((item) => {
                item.classList.remove("active");
            });

            loadProducts("", "");
        });
    }

    /* =====================================================
       MOBILE MENU
       ===================================================== */

    function initializeMobileMenu() {
        const menuButton = $("#menuToggle");
        const navLinks = $("#navLinks");

        if (!menuButton || !navLinks) return;

        menuButton.addEventListener("click", function () {
            const isOpen = navLinks.classList.toggle("active");

            menuButton.setAttribute("aria-expanded", String(isOpen));
            menuButton.textContent = isOpen ? "✕" : "☰";
        });

        navLinks.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", function () {
                navLinks.classList.remove("active");
                menuButton.setAttribute("aria-expanded", "false");
                menuButton.textContent = "☰";
            });
        });
    }

    /* =====================================================
       FOOTER YEAR
       ===================================================== */

    function initializeYear() {
        const year = $("#currentYear");

        if (year) {
            year.textContent = new Date().getFullYear();
        }
    }

    /* =====================================================
       INITIALIZE FRESHTRACK
       ===================================================== */

    document.addEventListener("DOMContentLoaded", function () {
        initializeMobileMenu();
        initializeSearch();
        initializeCategories();
        initializeViewAll();
        initializeYear();

        loadProducts();
        loadMarketPrices();
    });

})();
