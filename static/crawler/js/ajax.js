import * as utils from './utils.js';

document.querySelectorAll(".ajax-btn").forEach(button => {
    button.addEventListener("click", async function (event) {

        const clickedButton = event.currentTarget;
        if (!clickedButton) return;

        event.preventDefault();

        const responseDiv = document.getElementById(clickedButton.dataset.response || "response");
        if (responseDiv) {
            responseDiv.innerText = "";
            responseDiv.removeAttribute("style");
        }

        setButtonLoading(clickedButton, true);

        try {
            const func = clickedButton.dataset.func;

            if (func && typeof window[func] === "function") {
                const response_msg = await window[func](clickedButton);  // ← await the return
                if (response_msg) {
                    utils.showResponse(responseDiv, response_msg);
                }
            }
        } catch (err) {
            utils.showResponse(responseDiv, {
                status: "error",
                message: err.message
            });

        } finally {
            setButtonLoading(clickedButton, false);
        }
    });
});

document.querySelectorAll(".ajax-btn-with-form").forEach(button => {
    button.addEventListener("click", async function (event) {

        const clickedButton = event.currentTarget;
        if (!clickedButton) return;

        event.preventDefault();

        const responseDiv = document.getElementById(clickedButton.dataset.response || "response");
        if (responseDiv) {
            responseDiv.innerText = "";
            responseDiv.removeAttribute("style");
        }

        const formName = clickedButton.dataset.formName;
        const form = formName
            ? document.querySelector(`form[name="${formName}"]`) || document.getElementById(formName)
            : clickedButton.closest('form');

        // ← only check validity if this button explicitly requires it
        if (clickedButton.dataset.requireValid === "true" && form && !form.checkValidity()) {
            form.reportValidity();  // shows native browser validation bubbles
            return;
        }

        const formData = form ? new FormData(form) : null;

        setButtonLoading(clickedButton, true);

        try {
            const funcNames = (clickedButton.dataset.func || '').split(',').map(f => f.trim()).filter(Boolean);
            const messages = [];

            for (const func of funcNames) {
                if (func && typeof window[func] === "function") {
                    const response_msg = await window[func](clickedButton, formData);
                    if (response_msg && response_msg.message) {
                        messages.push(response_msg.message);
                    }
                }
            }

            if (messages.length) {
                utils.showResponse(responseDiv, { status: "success", message: messages.join("\n") });
            }
        } catch (err) {
            utils.showResponse(responseDiv, {
                status: "error",
                message: err.message
            });
        } finally {
            setButtonLoading(clickedButton, false);
        }
    });
});


function setButtonLoading(button, isLoading) {
    if (isLoading) {
        button.disabled = true;
        button.dataset.originalText = button.innerText;
        button.innerText = "Loading...";
        button.classList.add("loading");
    } else {
        button.disabled = false;
        button.innerText = button.dataset.originalText || "Submit";
        button.classList.remove("loading");
    }
}