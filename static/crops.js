
"use strict";

(() => {
    /* =========================================
       TRACEROOT - CROP MARKET RATES
       Complete updated frontend JavaScript
    ========================================= */

    const API_URL = "/api/market-rates";
    const REQUEST_TIMEOUT = 18000;
    const MAX_RECORDS = 1000;

    /* =========================================
       CROP ALIASES
    ========================================= */

    const CROP_ALIASES = {
        cotton: [
            "cotton",
            "kapas",
            "raw cotton"
        ],

        paddy: [
            "paddy",
            "rice",
            "dhan",
            "common paddy",
            "basmati paddy",
            "non basmati rice"
        ],

        maize: [
            "maize",
            "corn"
        ],

        wheat: [
            "wheat"
        ],

        chilli: [
            "chilli",
            "chili",
            "green chilli",
            "green chili",
            "dry chilli",
            "dry chili",
            "red chilli",
            "red chili",
            "dry red chilli",
            "dry red chili",
            "mirchi"
        ],

        turmeric: [
            "turmeric",
            "haldi",
            "pasupu",
            "turmeric finger",
            "turmeric bulb"
        ]
    };

    /* =========================================
       TELANGANA DISTRICTS
    ========================================= */

    const DISTRICT_ALIASES = {
        "adilabad": ["adilabad"],

        "bhadradri kothagudem": [
            "bhadradri kothagudem",
            "kothagudem",
            "bhadradri"
        ],

        "hanumakonda": [
            "hanumakonda",
            "hanamkonda"
        ],

        "hyderabad": ["hyderabad"],

        "jagtial": ["jagtial"],

        "jangaon": ["jangaon"],

        "jayashankar bhupalpally": [
            "jayashankar bhupalpally",
            "bhupalpally",
            "jayashankar"
        ],

        "jogulamba gadwal": [
            "jogulamba gadwal",
            "gadwal"
        ],

        "kamareddy": ["kamareddy"],

        "karimnagar": ["karimnagar"],

        "khammam": ["khammam"],

        "kumuram bheem": [
            "kumuram bheem",
            "kumuram bheem asifabad",
            "komaram bheem",
            "komaram bheem asifabad",
            "asifabad"
        ],

        "mahabubabad": ["mahabubabad"],

        "mahabubnagar": [
            "mahabubnagar",
            "mahbubnagar"
        ],

        "mancherial": ["mancherial"],

        "medak": ["medak"],

        "medchal malkajgiri": [
            "medchal malkajgiri",
            "medchal",
            "malkajgiri"
        ],

        "mulugu": ["mulugu"],

        "nagarkurnool": [
            "nagarkurnool",
            "nagar kurnool"
        ],

        "nalgonda": ["nalgonda"],

        "narayanpet": ["narayanpet"],

        "nirmal": ["nirmal"],

        "nizamabad": ["nizamabad"],

        "peddapalli": ["peddapalli"],

        "rajanna sircilla": [
            "rajanna sircilla",
            "sircilla"
        ],

        "rangareddy": [
            "rangareddy",
            "ranga reddy",
            "ranga reddy district"
        ],

        "sangareddy": ["sangareddy"],

        "siddipet": ["siddipet"],

        "suryapet": ["suryapet"],

        "vikarabad": ["vikarabad"],

        "wanaparthy": ["wanaparthy"],

        "warangal": ["warangal"],

        "yadadri bhuvanagiri": [
            "yadadri bhuvanagiri",
            "yadadri",
            "bhuvanagiri",
            "bhongir"
        ]
    };

    /* =========================================
       APPLICATION STATE
    ========================================= */

    let elements = {};
    let marketRecords = [];

    let isLoading = false;
    let activeController = null;
    let lastSuccessfulLoad = null;
    let requestNumber = 0;

    /* =========================================
       INITIALIZATION
    ========================================= */

    document.addEventListener("DOMContentLoaded", init);

    function init() {
        elements = {
            cropFilter: document.getElementById("cropFilter"),
            districtFilter: document.getElementById("districtFilter"),

            refreshButton: document.getElementById("refreshRates"),

            marketStatus: document.getElementById("marketStatus"),
            marketStatusText: document.getElementById("marketStatusText"),

            marketLoading: document.getElementById("marketLoading"),
            marketEmpty: document.getElementById("marketEmpty"),
            marketError: document.getElementById("marketError"),

            marketTableWrapper: document.getElementById("marketTableWrapper"),
            marketRatesBody: document.getElementById("marketRatesBody")
        };

        const missingElements = Object.entries(elements)
            .filter(([, element]) => !element)
            .map(([name]) => name);

        if (missingElements.length > 0) {
            console.error(
                "[TraceRoot] Missing required HTML elements:",
                missingElements
            );
            return;
        }

        /* Event listeners */

        elements.refreshButton.addEventListener("click", () => {
            loadMarketRates(true);
        });

        elements.cropFilter.addEventListener("change", renderMarketRates);

        elements.districtFilter.addEventListener("change", renderMarketRates);

        /* Initial UI */

        setStatus("Loading market rates...", "loading");

        showLoading(true);
        showError(false);
        showEmpty(false);

        elements.marketTableWrapper.hidden = true;

        /* Initial API request */

        loadMarketRates();
    }

    /* =========================================
       TEXT NORMALIZATION
    ========================================= */

    function normalizeText(value) {
        if (value === null || value === undefined) {
            return "";
        }

        return String(value)
            .trim()
            .toLowerCase()
            .replace(/&/g, "and")
            .replace(/[_-]+/g, " ")
            .replace(/[^\p{L}\p{N}\s]/gu, " ")
            .replace(/\s+/g, " ")
            .trim();
    }

    /* =========================================
       NORMALIZE CROP
    ========================================= */

    function normalizeCrop(value) {
        const crop = normalizeText(value);

        if (!crop) {
            return "";
        }

        for (const [standard, aliases] of Object.entries(CROP_ALIASES)) {
            if (
                crop === standard ||
                aliases.some(alias => normalizeText(alias) === crop)
            ) {
                return standard;
            }
        }

        if (crop.includes("cotton") || crop.includes("kapas")) {
            return "cotton";
        }

        if (
            crop.includes("paddy") ||
            crop.includes("rice") ||
            crop.includes("dhan")
        ) {
            return "paddy";
        }

        if (crop.includes("maize") || crop.includes("corn")) {
            return "maize";
        }

        if (crop.includes("wheat")) {
            return "wheat";
        }

        if (
            crop.includes("chilli") ||
            crop.includes("chili") ||
            crop.includes("mirchi")
        ) {
            return "chilli";
        }

        if (
            crop.includes("turmeric") ||
            crop.includes("haldi") ||
            crop.includes("pasupu")
        ) {
            return "turmeric";
        }

        return crop;
    }

    /* =========================================
       NORMALIZE DISTRICT
    ========================================= */

    function normalizeDistrict(value) {
        const district = normalizeText(value);

        if (!district) {
            return "";
        }

        for (const [standard, aliases] of Object.entries(DISTRICT_ALIASES)) {
            const normalizedStandard = normalizeText(standard);

            if (
                district === normalizedStandard ||
                aliases.some(alias => normalizeText(alias) === district)
            ) {
                return normalizedStandard;
            }
        }

        return district;
    }

    /* =========================================
       READ API FIELD
    ========================================= */

    function getField(object, names) {
        if (!object || typeof object !== "object") {
            return "";
        }

        const keys = Object.keys(object);

        for (const name of names) {
            const expected = normalizeText(name);

            const matchingKey = keys.find(key => {
                return normalizeText(key) === expected;
            });

            if (matchingKey !== undefined) {
                const value = object[matchingKey];

                if (
                    value !== null &&
                    value !== undefined &&
                    typeof value !== "object"
                ) {
                    return value;
                }
            }
        }

        return "";
    }

    /* =========================================
       EXTRACT API RECORDS
    ========================================= */

    function extractRecords(payload, depth = 0) {
        if (depth > 6 || !payload) {
            return [];
        }

        if (Array.isArray(payload)) {
            return payload;
        }

        if (typeof payload !== "object") {
            return [];
        }

        const possibleKeys = [
            "records",
            "data",
            "prices",
            "rates",
            "items",
            "results",
            "market_rates",
            "marketRates",
            "market_data",
            "marketData",
            "commodities",
            "list"
        ];

        for (const key of possibleKeys) {
            const value = payload[key];

            if (Array.isArray(value)) {
                return value;
            }

            if (value && typeof value === "object") {
                const nested = extractRecords(value, depth + 1);

                if (nested.length > 0) {
                    return nested;
                }
            }
        }

        return [];
    }

    /* =========================================
       NORMALIZE PRICE
    ========================================= */

    function normalizePrice(value) {
        if (
            value === null ||
            value === undefined ||
            value === ""
        ) {
            return null;
        }

        if (typeof value === "number") {
            return Number.isFinite(value) ? value : null;
        }

        const cleaned = String(value)
            .replace(/,/g, "")
            .replace(/[₹]/g, "")
            .replace(/\bINR\b/gi, "")
            .replace(/[^\d.-]/g, "")
            .trim();

        if (!cleaned) {
            return null;
        }

        const number = Number(cleaned);

        return Number.isFinite(number) ? number : null;
    }

    /* =========================================
       NORMALIZE DATE
    ========================================= */

    function normalizeDate(value) {
        if (!value) {
            return "";
        }

        const raw = String(value).trim();

        const isoMatch = raw.match(
            /^(\d{4})-(\d{2})-(\d{2})$/
        );

        if (isoMatch) {
            return `${isoMatch[3]}-${isoMatch[2]}-${isoMatch[1]}`;
        }

        const date = new Date(raw);

        if (Number.isNaN(date.getTime())) {
            return raw;
        }

        return new Intl.DateTimeFormat("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric"
        }).format(date);
    }

    /* =========================================
       NORMALIZE API RECORD
    ========================================= */

    function normalizeRecord(record) {
        if (!record || typeof record !== "object") {
            return null;
        }

        const rawCrop = getField(record, [
            "crop",
            "commodity",
            "crop_name",
            "cropName",
            "commodity_name",
            "commodityName",
            "product",
            "name"
        ]);

        const crop = normalizeCrop(rawCrop);

        if (!crop) {
            return null;
        }

        const rawDistrict = getField(record, [
            "district",
            "district_name",
            "districtName",
            "district_name_en"
        ]);

        const rawMarket = getField(record, [
            "market",
            "market_name",
            "marketName",
            "mandi",
            "market_center",
            "marketCenter"
        ]);

        const minPrice = normalizePrice(
            getField(record, [
                "min_price",
                "minPrice",
                "minimum_price",
                "min"
            ])
        );

        const maxPrice = normalizePrice(
            getField(record, [
                "max_price",
                "maxPrice",
                "maximum_price",
                "max"
            ])
        );

        const modalPrice = normalizePrice(
            getField(record, [
                "modal_price",
                "modalPrice",
                "modal",
                "price_per_kg"
            ])
        );

        return {
            crop,

            originalCrop: String(rawCrop || "").trim(),

            district: normalizeDistrict(rawDistrict),

            originalDistrict: String(rawDistrict || "").trim(),

            market: String(rawMarket || "").trim(),

            minPrice,
            maxPrice,
            modalPrice,

            date: normalizeDate(
                getField(record, [
                    "date",
                    "arrival_date",
                    "arrivalDate",
                    "price_date"
                ])
            ),

            source: String(
                getField(record, [
                    "source",
                    "data_source",
                    "provider"
                ]) || ""
            ).trim()
        };
    }

    /* =========================================
       FORMAT PRICE
    ========================================= */

    function formatPrice(value) {
        if (value === null || value === undefined) {
            return "—";
        }

        return "₹" + new Intl.NumberFormat("en-IN", {
            minimumFractionDigits: 0,
            maximumFractionDigits: 2
        }).format(value);
    }

    /* =========================================
       CREATE TABLE CELL
    ========================================= */

    function createCell(value, className = "") {
        const cell = document.createElement("td");

        cell.textContent = value || "—";

        if (className) {
            cell.className = className;
        }

        return cell;
    }

    /* =========================================
       CREATE MARKET TABLE ROW
    ========================================= */

    function createMarketRow(record) {
        const row = document.createElement("tr");

        row.appendChild(
            createCell(record.originalCrop || record.crop)
        );

        row.appendChild(
            createCell(record.originalDistrict || record.district)
        );

        row.appendChild(
            createCell(record.market)
        );

        row.appendChild(
            createCell(formatPrice(record.minPrice), "price-value")
        );

        row.appendChild(
            createCell(formatPrice(record.maxPrice), "price-value")
        );

        row.appendChild(
            createCell(formatPrice(record.modalPrice), "price-value")
        );

        row.appendChild(
            createCell(record.date)
        );

        row.appendChild(
            createCell(record.source)
        );

        return row;
    }

    /* =========================================
       FILTER MARKET RECORDS
    ========================================= */

    function getFilteredRecords() {
        const selectedCrop = normalizeText(
            elements.cropFilter.value
        );

        const selectedDistrict = normalizeDistrict(
            elements.districtFilter.value
        );

        return marketRecords.filter(record => {
            const cropOk =
                selectedCrop === "all" ||
                record.crop === normalizeCrop(selectedCrop);

            const districtOk =
                selectedDistrict === "all" ||
                record.district === selectedDistrict;

            return cropOk && districtOk;
        });
    }

    /* =========================================
       RENDER MARKET RATES
    ========================================= */

    function renderMarketRates() {
        const filteredRecords = getFilteredRecords();

        elements.marketRatesBody.replaceChildren();

        if (filteredRecords.length === 0) {
            showLoading(false);
            showError(false);
            showEmpty(true);

            elements.marketTableWrapper.hidden = true;

            setStatus(
                "No market records found for the selected filters.",
                "empty"
            );

            return;
        }

        const fragment = document.createDocumentFragment();

        filteredRecords.forEach(record => {
            fragment.appendChild(createMarketRow(record));
        });

        elements.marketRatesBody.appendChild(fragment);

        showLoading(false);
        showError(false);
        showEmpty(false);

        elements.marketTableWrapper.hidden = false;

        setStatus(
            `${filteredRecords.length} market record(s) available.`,
            "success"
        );
    }

    /* =========================================
       LOADING MESSAGE
    ========================================= */

    function showLoading(show) {
        if (elements.marketLoading) {
            elements.marketLoading.hidden = !show;
        }

        if (show) {
            if (elements.marketTableWrapper) {
                elements.marketTableWrapper.hidden = true;
            }

            showEmpty(false);
        }
    }

    /* =========================================
       ERROR MESSAGE
    ========================================= */

    function showError(show, message = "") {
        if (!elements.marketError) {
            return;
        }

        elements.marketError.hidden = !show;

        if (show && message) {
            elements.marketError.textContent = message;
        }
    }

    /* =========================================
       EMPTY MESSAGE
    ========================================= */

    function showEmpty(show) {
        if (elements.marketEmpty) {
            elements.marketEmpty.hidden = !show;
        }
    }

    /* =========================================
       STATUS INDICATOR
    ========================================= */

    function setStatus(message, state = "loading") {
        if (!elements.marketStatusText) {
            return;
        }

        elements.marketStatusText.textContent = message;

        const dot = elements.marketStatus
            ? elements.marketStatus.querySelector(".status-dot")
            : null;

        if (!dot) {
            return;
        }

        const colors = {
            loading: "#d49a30",
            success: "#219653",
            error: "#c0392b",
            empty: "#8a9690"
        };

        dot.style.backgroundColor =
            colors[state] || colors.loading;
    }

    /* =========================================
       REMOVE DUPLICATES
    ========================================= */

    function removeDuplicates(records) {
        const seen = new Set();

        return records.filter(record => {
            const key = [
                record.crop,
                record.district,
                record.market,
                record.minPrice,
                record.maxPrice,
                record.modalPrice,
                record.date
            ].join("|");

            if (seen.has(key)) {
                return false;
            }

            seen.add(key);

            return true;
        });
    }

    /* =========================================
       LOAD MARKET RATES
    ========================================= */

    async function loadMarketRates(forceRefresh = false) {
        /*
         * Ignore duplicate normal requests.
         * A forced refresh cancels the previous request.
         */

        if (isLoading && !forceRefresh) {
            return;
        }

        if (activeController) {
            activeController.abort();
        }

        const controller = new AbortController();

        activeController = controller;

        const currentRequest = ++requestNumber;

        const timeoutId = setTimeout(() => {
            controller.abort();
        }, REQUEST_TIMEOUT);

        isLoading = true;

        elements.refreshButton.disabled = true;
        elements.refreshButton.textContent = "Loading...";

        showLoading(true);
        showError(false);
        showEmpty(false);

        setStatus(
            "Fetching latest available market rates...",
            "loading"
        );

        try {
            const separator = API_URL.includes("?") ? "&" : "?";

            const requestURL =
                `${API_URL}${separator}_=${Date.now()}`;

            const response = await fetch(requestURL, {
                method: "GET",

                headers: {
                    Accept: "application/json"
                },

                cache: "no-store",

                credentials: "same-origin",

                signal: controller.signal
            });

            if (!response.ok) {
                throw new Error(
                    `Market API returned HTTP ${response.status}`
                );
            }

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.toLowerCase().includes("application/json")) {
                throw new Error(
                    "The market API did not return JSON. Check your Flask API route."
                );
            }

            const payload = await response.json();

            if (currentRequest !== requestNumber) {
                return;
            }

            const rawRecords = extractRecords(payload);

            if (!rawRecords.length) {
                marketRecords = [];

                showLoading(false);
                showError(true,
                    "The API returned JSON, but no supported market records were found. Check the API response structure."
                );

                showEmpty(false);

                elements.marketTableWrapper.hidden = true;

                setStatus(
                    "No supported market records received from API.",
                    "error"
                );

                console.warn(
                    "[TraceRoot] Unexpected or empty API response:",
                    payload
                );

                return;
            }

            const normalizedRecords = rawRecords
                .slice(0, MAX_RECORDS)
                .map(normalizeRecord)
                .filter(Boolean);

            marketRecords = removeDuplicates(normalizedRecords);

            lastSuccessfulLoad = new Date();

            console.info(
                `[TraceRoot] Loaded ${marketRecords.length} market records.`
            );

            if (marketRecords.length === 0) {
                showLoading(false);
                showError(true,
                    "Market data was received, but no records contained a recognized crop name."
                );

                showEmpty(false);

                elements.marketTableWrapper.hidden = true;

                setStatus(
                    "Unable to recognize crop names in API data.",
                    "error"
                );

                return;
            }

            renderMarketRates();

        } catch (error) {
            if (currentRequest !== requestNumber) {
                return;
            }

            if (error.name === "AbortError") {
                showLoading(false);
                showError(true,
                    "The market rates request timed out or was cancelled. Please try again."
                );

                showEmpty(false);

                setStatus(
                    "Market rates request timed out.",
                    "error"
                );

                console.warn(
                    "[TraceRoot] Market rates request aborted."
                );

            } else {
                console.error(
                    "[TraceRoot] Market rates error:",
                    error
                );

                showLoading(false);
                showEmpty(false);

                showError(
                    true,
                    error.message || "Unable to load market rates."
                );

                setStatus(
                    "Unable to load market rates.",
                    "error"
                );
            }

        } finally {
            clearTimeout(timeoutId);

            if (currentRequest === requestNumber) {
                activeController = null;
                isLoading = false;

                elements.refreshButton.disabled = false;
                elements.refreshButton.textContent = "Refresh Rates";
            }
        }
    }

    /* =========================================
       PUBLIC DEBUG FUNCTIONS
    ========================================= */

    window.TraceRootMarketRates = {
        refresh: () => loadMarketRates(true),

        getRecords: () => [...marketRecords],

        getDebugInfo: () => ({
            apiURL: API_URL,

            totalRecords: marketRecords.length,

            lastSuccessfulLoad: lastSuccessfulLoad
                ? lastSuccessfulLoad.toISOString()
                : null,

            isLoading
        })
    };

})();
