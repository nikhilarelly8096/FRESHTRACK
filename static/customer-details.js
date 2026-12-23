
document.addEventListener("DOMContentLoaded", () => {
    const deliveryForm = document.getElementById("deliveryForm");
    const message = document.getElementById("orderMessage");

    if (!deliveryForm) return;

    const fields = [
        "customerName",
        "customerEmail",
        "customerPhone",
        "deliveryAddress",
        "state",
        "district",
        "city",
        "mandal",
        "pincode",
        "customerLatitude",
        "customerLongitude"
    ];

    // Display message
    function showMessage(text, type = "success") {
        if (!message) return;

        message.textContent = text;
        message.className = "message " + type;
    }

    // Load saved delivery details
    function loadDeliveryDetails() {
        try {
            const saved = localStorage.getItem("freshtrack_delivery");

            if (!saved) return;

            const details = JSON.parse(saved);

            fields.forEach((id) => {
                const element = document.getElementById(id);

                if (
                    element &&
                    details[id] !== undefined &&
                    String(details[id]).trim() !== ""
                ) {
                    element.value = details[id];
                }
            });

        } catch (error) {
            console.error("Unable to load delivery details:", error);
        }
    }

    // Collect delivery details
    function collectDetails() {
        const details = {};

        fields.forEach((id) => {
            const element = document.getElementById(id);

            if (element) {
                details[id] = element.value.trim();
            }
        });

        return details;
    }

    // Validate delivery details
    function validateDetails(details) {

        if (!details.customerName) {
            return "Enter your full name.";
        }

        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(details.customerEmail)) {
            return "Enter a valid email address.";
        }

        if (!/^[6-9][0-9]{9}$/.test(details.customerPhone)) {
            return "Enter a valid 10-digit Indian mobile number.";
        }

        if (!details.deliveryAddress) {
            return "Enter your delivery address.";
        }

        if (!details.state || !details.district || !details.city) {
            return "Enter your state, district and city.";
        }

        if (!/^[1-9][0-9]{5}$/.test(details.pincode)) {
            return "Enter a valid 6-digit PIN code.";
        }

        const lat = details.customerLatitude;
        const lon = details.customerLongitude;

        if (!lat || !lon) {
            return "Enter both delivery latitude and longitude.";
        }

        const latitude = Number(lat);
        const longitude = Number(lon);

        // Numeric validation only. No coordinate range restrictions.
        if (
            !Number.isFinite(latitude) ||
            !Number.isFinite(longitude)
        ) {
            return "Enter valid numeric coordinates.";
        }

        return null;
    }

    // Save delivery information
    function saveDeliveryDetails() {
        const details = collectDetails();

        const error = validateDetails(details);

        if (error) {
            showMessage(error, "error");
            return false;
        }

        try {
            localStorage.setItem(
                "freshtrack_delivery",
                JSON.stringify(details)
            );

            return true;

        } catch (error) {
            console.error("Unable to save delivery details:", error);

            showMessage(
                "Unable to save details in this browser.",
                "error"
            );

            return false;
        }
    }

    // Handle form submission
    deliveryForm.addEventListener("submit", (event) => {
        event.preventDefault();

        if (!deliveryForm.reportValidity()) return;

        if (saveDeliveryDetails()) {
            showMessage(
                "Delivery details saved successfully!",
                "success"
            );
        }
    });

    // Load details when page opens
    loadDeliveryDetails();

    // Make functions available to other JavaScript files
    window.FreshTrackDelivery = {
        getDetails: collectDetails,
        validate: validateDetails,
        save: saveDeliveryDetails,
        showMessage: showMessage
    };
});
