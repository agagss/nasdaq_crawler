export function showResponse(responseDiv, response_msg) {
    if (!responseDiv) return;

    responseDiv.innerText = response_msg.message || "No message";

    if (response_msg.status === "error") {
        responseDiv.style.color = "black";
    } else if (response_msg.status === "success") {
        responseDiv.style.color = "white";
    } else {
        responseDiv.style.color = "black";
    }
    
    window.dispatchEvent(new Event('resize'));
}

export function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let cookie of cookies) {
            cookie = cookie.trim();
            if (cookie.startsWith(name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

