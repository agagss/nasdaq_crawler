import * as utils from '../utils.js';

export async function findArbitrage(clickedButton, formData) {
    const option_page = window.location.pathname.replace(/^\//, '');
    const url = `/ajax/${option_page}`;

    formData.append('button-id', clickedButton.getAttribute('button-id'));

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    return await response.json();
}


export async function findArbitrageFull(clickedButton, formData) {
    formData.append('button-id', clickedButton.getAttribute('button-id'));

    const option_page = window.location.pathname.replace(/^\//, '');
    const url = `/ajax/${option_page}`;

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    return await response.json();
}