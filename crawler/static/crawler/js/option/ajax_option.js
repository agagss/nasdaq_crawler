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
    formData.append('button-id', 'find-arbitrage-full');

    const path = window.location.pathname;
    const stock_page = path.split("/")[1];
    const url = `/ajax/${stock_page}`;

    await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    // whether this call started a NEW scan, or just returned the
    // already-running one's state, the polling loop below behaves
    // identically either way — it just picks up wherever the state is
    while (true) {
        const res = await fetch(`/ajax/${stock_page}/arbitrage_status`, {
            method: "GET",
            headers: { "X-Requested-With": "XMLHttpRequest" }
        });
        const data = await res.json();
        console.log('arbitrage status:', data);

        updateProgressBar(data);

        if (data.status === 'success' || data.status === 'error') {
            hideProgressBar();
            return data;
        }
        await new Promise(r => setTimeout(r, 1000));
    }
}

function updateProgressBar(data) {
    const bar = document.getElementById('arbitrage-progress-bar');
    console.log('bar element:', bar); 
    const fill = document.getElementById('arbitrage-progress-fill');
    const label = document.getElementById('arbitrage-progress-label');
    if (!bar || !fill || !label) return;

    bar.classList.add('progress-bar--visible');

    const done = data.done || 0;
    const total = data.total || 1;
    const pct = Math.min(100, Math.round((done / total) * 100));

    fill.style.width = `${pct}%`;
    label.textContent = data.current
        ? `${done}/${total} — checking ${data.current}`
        : `${done}/${total}`;
}

function hideProgressBar() {
    const bar = document.getElementById('arbitrage-progress-bar');
    if (bar) bar.classList.remove('progress-bar--visible');
}