/* FreshTrack - static/script.js (final updated full code) */

(function () {
    "use strict";

    const FALLBACK_IMAGE = "https://images.unsplash.com/photo-1542838132-92c53300491e?w=600";
    const MARKET_RATE_ENDPOINTS = ["/api/market-rates", "/api/admin/market-prices"];

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function normalizeUnit(unit) {
        const u = String(unit ?? "kg").trim().toLowerCase();
        if (u === "dozens" || u === "dozen" || u === "doz") return "dozen";
        if (u === "bunches" || u === "bunch") return "bunch";
        if (u === "pieces" || u === "piece" || u === "pcs" || u === "pc") return "piece";
        return "kg";
    }

    function normalizeKey(name) {
        return String(name ?? "")
            .toLowerCase()
            .replace(/\b(leaves|leaf|fresh|organic|desi|local|dry)\b/g, "")
            .replace(/[^a-z0-9]/g, "")
            .trim();
    }

    function isPositiveNumber(val) {
        if (val === null || val === undefined || val === "") return false;
        const num = Number(val);
        return Number.isFinite(num) && num > 0;
    }

    function buildRateMap(payload) {
        const byId = new Map();
        const byName = new Map();

        const rows = Array.isArray(payload)
            ? payload
            : (payload?.prices || payload?.rates || payload?.records || payload?.data || []);

        for (const row of rows) {
            if (!row || typeof row !== "object") continue;

            // Store raw quintal/API rate (or convert per-kg back to quintal scale)
            let rateQuintal = null;
            if (isPositiveNumber(row.modal_price)) {
                rateQuintal = Number(row.modal_price);
            } else if (isPositiveNumber(row.market_rate)) {
                rateQuintal = Number(row.market_rate);
            } else if (isPositiveNumber(row.price_per_kg)) {
                rateQuintal = Number(row.price_per_kg) * 100;
            }

            if (rateQuintal === null) continue;

            if (row.product_id !== null && row.product_id !== undefined) {
                byId.set(String(row.product_id), rateQuintal);
            }

            const label = row.commodity || row.product_name || row.name;
            const key = normalizeKey(label);
            if (key && !byName.has(key)) {
                byName.set(key, rateQuintal);
            }
        }

        return { byId, byName };
    }

    async function fetchOptionalMarketRates() {
        for (const url of MARKET_RATE_ENDPOINTS) {
            try {
                const res = await fetch(url, { cache: "no-store" });
                if (!res.ok) continue;
                const data = await res.json();
                const map = buildRateMap(data);
                if (map.byId.size > 0 || map.byName.size > 0) {
                    return map;
                }
            } catch (_) {
                // Ignore unauthenticated or unavailable endpoints
            }
        }
        return null;
    }

    function resolveRawMarketRate(product, rateMap) {
        const directCandidates = [
            product.market_rate,
            product.modal_price,
            product.market_price_quintal,
            isPositiveNumber(product.market_rate_per_kg)
                ? Number(product.market_rate_per_kg) * 100
                : null
        ];

        for (const candidate of directCandidates) {
            if (isPositiveNumber(candidate)) {
                return Number(candidate);
            }
        }

        if (rateMap) {
            if (product.id !== null && product.id !== undefined && rateMap.byId.has(String(product.id))) {
                return rateMap.byId.get(String(product.id));
            }

            const key = normalizeKey(product.name);
            if (key && rateMap.byName.has(key)) {
                return rateMap.byName.get(key);
            }

            for (const [commodityKey, rate] of rateMap.byName.entries()) {
                if (key && (commodityKey.startsWith(key) || key.startsWith(commodityKey))) {
                    return rate;
                }
            }
        }

        return null;
    }

    // Divide API/quintal market rate by 100 for kg, dozen, bunch, and piece
    // so Banana (dozen) and Spinach (bunch) match the requested /100 scaling.
    function getNormalizedMarketRate(rawRate, unit) {
        if (!isPositiveNumber(rawRate)) return null;
        const normalizedUnit = normalizeUnit(unit);
        const rate = Number(rawRate);

        if (normalizedUnit === "kg" || normalizedUnit === "dozen" || normalizedUnit === "bunch" || normalizedUnit === "piece") {
            return rate / 100;
        }
        return rate / 100;
    }

    function formatSelling(price, unit) {
        const cleanUnit = normalizeUnit(unit);
        const num = Number(price);
        if (Number.isFinite(num)) {
            return `₹${num.toFixed(2)} / ${cleanUnit}`;
        }
        const pricing = window.FreshTrackPricing;
        if (pricing && typeof pricing.formatSellingPrice === "function") {
            return pricing.formatSellingPrice(price, cleanUnit);
        }
        return "Price unavailable";
    }

    function formatMarket(normalizedRate, unit) {
        const cleanUnit = normalizeUnit(unit);
        const num = Number(normalizedRate);
        if (!Number.isFinite(num) || num <= 0) return "Not available";
        return `₹${num.toFixed(2)} / ${cleanUnit}`;
    }

    function getStatus(sellingPrice, normalizedMarketRate) {
        const sell = Number(sellingPrice);
        const mkt = Number(normalizedMarketRate);
        if (!Number.isFinite(sell) || !Number.isFinite(mkt) || mkt <= 0) return "Unavailable";
        if (sell < mkt) return "Below Market";
        if (sell > mkt) return "Above Market";
        return "At Market";
    }

    function getStatusClass(status) {
        const pricing = window.FreshTrackPricing;
        if (pricing && typeof pricing.getStatusClass === "function") {
            return pricing.getStatusClass(status);
        }
        if (status === "Below Market") return "price-lower";
        if (status === "Above Market") return "price-higher";
        if (status === "At Market") return "price-same";
        return "";
    }

    function resolveImageSrc(product) {
        const img = product.image || product.image_url;
        if (!img) return FALLBACK_IMAGE;
        if (/^https?:\/\//i.test(img)) return img;
        const clean = String(img).replace(/^\/+/, "");
        return clean.startsWith("static/") ? `/${clean}` : `/static/${clean}`;
    }

    function createProductCard(product, rateMap) {
        const unit = normalizeUnit(product.unit);
        const price = product.price ?? product.selling_price;
        const rawMarketRate = resolveRawMarketRate(product, rateMap);
        const normalizedMarketRate = getNormalizedMarketRate(rawMarketRate, unit);

        const priceText = formatSelling(price, unit);
        const marketText = normalizedMarketRate !== null
            ? `Market Rate: ${formatMarket(normalizedMarketRate, unit)}`
            : "Market Rate: Not available";

        const rawStock = product.available_stock ?? product.stock;
        const stockNum = Number(rawStock);
        const stockText = Number.isFinite(stockNum) && stockNum > 0
            ? `Available stock: ${stockNum} ${unit}`
            : "Stock availability on request";

        const imgSrc = resolveImageSrc(product);
        const orderUrl = product.order_url || "/login";

        return `
            <div class="product-card">
                <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(product.name || "Produce")}" loading="lazy">
                <div class="product-card-content">
                    <div class="product-category">${escapeHtml(product.category || "Produce")}</div>
                    <h3>${escapeHtml(product.name || "Unnamed")}</h3>
                    <div class="product-selling-price">${escapeHtml(priceText)}</div>
                    <div class="product-market-price">${escapeHtml(marketText)}</div>
                    <div class="product-stock">${escapeHtml(stockText)}</div>
                    <a href="${escapeHtml(orderUrl)}" class="product-order-button">Login to Order</a>
                </div>
            </div>
        `;
    }

    function renderMarketTable(products, rateMap) {
        const tbody = document.querySelector("#marketRateTable tbody");
        if (!tbody) return;

        if (!products.length) {
            tbody.innerHTML = `<tr><td colspan="4">No market comparison data available.</td></tr>`;
            return;
        }

        tbody.innerHTML = products.map((product) => {
            const unit = normalizeUnit(product.unit);
            const price = product.price ?? product.selling_price;
            const rawMarketRate = resolveRawMarketRate(product, rateMap);
            const normalizedMarketRate = getNormalizedMarketRate(rawMarketRate, unit);

            const sellingText = formatSelling(price, unit);
            const marketText = normalizedMarketRate !== null
                ? formatMarket(normalizedMarketRate, unit)
                : "Not available";
            const statusText = normalizedMarketRate !== null
                ? getStatus(price, normalizedMarketRate)
                : "Unavailable";
            const statusClass = getStatusClass(statusText);

            return `
                <tr>
                    <td>${escapeHtml(product.name || "")}</td>
                    <td>${escapeHtml(sellingText)}</td>
                    <td>${escapeHtml(marketText)}</td>
                    <td class="${escapeHtml(statusClass)}">${escapeHtml(statusText)}</td>
                </tr>
            `;
        }).join("");
    }

    function renderProductSections(products, query, rateMap) {
        const searchSection = document.getElementById("searchResultsSection");
        const searchGrid = document.getElementById("searchProducts");
        const noSearch = document.getElementById("noSearchResults");

        const fruitGrid = document.getElementById("fruitProducts");
        const vegGrid = document.getElementById("vegetableProducts");
        const leafyGrid = document.getElementById("leafyProducts");

        const trimmed = (query || "").trim().toLowerCase();

        if (trimmed) {
            const matches = products.filter((p) => {
                const name = String(p.name || "").toLowerCase();
                const cat = String(p.category || "").toLowerCase();
                return name.includes(trimmed) || cat.includes(trimmed);
            });

            if (searchSection) searchSection.hidden = false;
            if (searchGrid) {
                searchGrid.innerHTML = matches.map((p) => createProductCard(p, rateMap)).join("");
            }
            if (noSearch) noSearch.hidden = matches.length > 0;
        } else {
            if (searchSection) searchSection.hidden = true;
            if (searchGrid) searchGrid.innerHTML = "";
            if (noSearch) noSearch.hidden = true;
        }

        const fruits = [];
        const leafy = [];
        const vegetables = [];

        for (const p of products) {
            const cat = String(p.category || "").toLowerCase();
            if (cat.includes("leafy")) {
                leafy.push(p);
            } else if (cat.includes("fruit")) {
                fruits.push(p);
            } else {
                vegetables.push(p);
            }
        }

        if (fruitGrid) {
            fruitGrid.innerHTML = fruits.length
                ? fruits.map((p) => createProductCard(p, rateMap)).join("")
                : `<p class="no-products">No fruits found.</p>`;
        }

        if (vegGrid) {
            vegGrid.innerHTML = vegetables.length
                ? vegetables.map((p) => createProductCard(p, rateMap)).join("")
                : `<p class="no-products">No vegetables found.</p>`;
        }

        if (leafyGrid) {
            leafyGrid.innerHTML = leafy.length
                ? leafy.map((p) => createProductCard(p, rateMap)).join("")
                : `<p class="no-products">No leafy vegetables found.</p>`;
        }
    }

    function setLoadingState() {
        const placeholders = [
            ["fruitProducts", "Loading fruits..."],
            ["vegetableProducts", "Loading vegetables..."],
            ["leafyProducts", "Loading leafy vegetables..."]
        ];
        for (const [id, msg] of placeholders) {
            const el = document.getElementById(id);
            if (el) el.innerHTML = `<p class="no-products">${msg}</p>`;
        }

        const tbody = document.querySelector("#marketRateTable tbody");
        if (tbody) {
            tbody.innerHTML = `<tr><td colspan="4">Loading market prices...</td></tr>`;
        }
    }

    function bindSearchEvents() {
        const searchInput = document.getElementById("homeProductSearch");
        if (!searchInput || searchInput.dataset.ftBound === "1") return;
        searchInput.dataset.ftBound = "1";

        let timer = null;
        searchInput.addEventListener("input", () => {
            clearTimeout(timer);
            timer = setTimeout(() => {
                loadProducts();
            }, 180);
        });
    }

    async function loadProducts() {
        const searchInput = document.getElementById("homeProductSearch");
        const query = searchInput ? searchInput.value.trim() : "";
        const url = query
            ? `/api/products?search=${encodeURIComponent(query)}`
            : "/api/products";

        setLoadingState();

        try {
            const [productsRes, rateMap] = await Promise.all([
                fetch(url, { cache: "no-store" }),
                fetchOptionalMarketRates()
            ]);

            if (!productsRes.ok) {
                throw new Error(`HTTP ${productsRes.status}`);
            }

            const data = await productsRes.json();
            const products = Array.isArray(data)
                ? data
                : (Array.isArray(data.products) ? data.products : []);

            renderProductSections(products, query, rateMap);
            renderMarketTable(products, rateMap);
        } catch (err) {
            console.error("Failed to load products:", err);
            const tbody = document.querySelector("#marketRateTable tbody");
            if (tbody) {
                tbody.innerHTML = `<tr><td colspan="4">Unable to load market prices right now.</td></tr>`;
            }
        }
    }

    window.loadProducts = loadProducts;

    function init() {
        bindSearchEvents();
        loadProducts();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();