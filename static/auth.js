
/* ==========================================
   FRESHTRACK AUTHENTICATION JAVASCRIPT
   Registration Form Validation
========================================== */

"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const registerForm =
        document.getElementById("registerForm");

    const registerMessage =
        document.getElementById("registerMessage");

    const registerButton =
        document.getElementById("registerButton");


    // ==========================================
    // DISPLAY MESSAGE
    // ==========================================

    function showMessage(message, type = "error") {

        if (!registerMessage) return;

        registerMessage.textContent = message;

        registerMessage.style.color =
            type === "success" ? "#16834b" : "#c0392b";

        registerMessage.style.marginTop = "15px";
    }


    // ==========================================
    // REGISTRATION FORM
    // ==========================================

    if (registerForm) {

        registerForm.addEventListener("submit", function (event) {

            const name =
                document.getElementById("registerName")?.value.trim();

            const email =
                document.getElementById("registerEmail")?.value.trim();

            const phone =
                document.getElementById("registerPhone")?.value.trim();

            const password =
                document.getElementById("registerPassword")?.value;

            const region =
                document.getElementById("registerRegion")?.value.trim();

            // Required field validation
            if (!name || !email || !phone || !password) {

                event.preventDefault();

                showMessage(
                    "Please complete all required fields."
                );

                return;
            }

            // Region validation when region input exists
            if (
                document.getElementById("registerRegion") &&
                !region
            ) {

                event.preventDefault();

                showMessage("Please enter your city or region.");

                return;
            }

            // Name validation
            if (name.length < 2) {

                event.preventDefault();

                showMessage("Please enter a valid full name.");

                return;
            }

            // Email validation
            const emailPattern =
                /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

            if (!emailPattern.test(email)) {

                event.preventDefault();

                showMessage("Please enter a valid email address.");

                return;
            }

            // Phone validation
            const phonePattern =
                /^[6-9][0-9]{9}$/;

            if (!phonePattern.test(phone)) {

                event.preventDefault();

                showMessage(
                    "Enter a valid 10-digit mobile number."
                );

                return;
            }

            // Password validation
            if (password.length < 8) {

                event.preventDefault();

                showMessage(
                    "Password must contain at least 8 characters."
                );

                return;
            }

            /*
              Allow normal HTML form submission to Flask.
              Do not send an additional fetch request here.
            */

            if (registerButton) {

                registerButton.disabled = true;

                registerButton.textContent =
                    "Creating Account...";
            }

        });

    }


    // ==========================================
    // PASSWORD VISIBILITY (REGISTER PAGE)
    // ==========================================

    const registerPassword =
        document.getElementById("registerPassword");

    if (registerPassword) {

        const passwordToggle =
            document.createElement("button");

        passwordToggle.type = "button";

        passwordToggle.textContent = "Show";

        passwordToggle.style.marginBottom = "15px";

        passwordToggle.style.background = "none";

        passwordToggle.style.border = "none";

        passwordToggle.style.color = "#16834b";

        passwordToggle.style.cursor = "pointer";

        passwordToggle.addEventListener("click", function () {

            const hidden =
                registerPassword.type === "password";

            registerPassword.type =
                hidden ? "text" : "password";

            passwordToggle.textContent =
                hidden ? "Hide" : "Show";

        });

        registerPassword.insertAdjacentElement(
            "afterend",
            passwordToggle
        );
    }


    console.log(
        "FreshTrack authentication JavaScript loaded."
    );

});
