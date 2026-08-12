import * as utils from '../utils.js';

export async function updateStock(clickedButton, formData) {  // ← add formData param
    const path = window.location.pathname;
    const stock_page = path.split("/")[1];
    const url = `/ajax/${stock_page}`;

    // ← append to existing formData instead of creating new one
    formData.append('button-id', clickedButton.getAttribute('button-id'));
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData  // includes form fields + button-id
    });

    return await response.json();
}

/*plot kline*/
export async function addKline(clickedButton, formData) {
    const TRACE_COLORS = ['#9467bd', '#1f77b4', '#ff7f0e', '#17becf', '#bcbd22'];
    const chartId = "kline-chart";
    const chart = document.getElementById(chartId);

    const traceCount = chart.data ? chart.data.length : 1;
    const color = TRACE_COLORS[(traceCount - 1) % TRACE_COLORS.length];

    formData.append('button-id', clickedButton.getAttribute('button-id'));

    const form = clickedButton.closest("form");
    const stock_id = form.querySelector('[name="stock_id"]').value;
    // ← no longer appended to formData

    const urlParams = new URLSearchParams(window.location.search);
    const start_date = urlParams.get("start_date");
    const end_date   = urlParams.get("end_date");
    const scale      = urlParams.get("scale") || "daily";

    const path = window.location.pathname;
    const stock_page = path.split("/").slice(1).join("/");
    const url = `/ajax/${stock_page}?stock_id=${encodeURIComponent(stock_id)}&start_date=${start_date}&end_date=${end_date}&scale=${scale}`;

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    const data = await response.json();
    if (data.status === 'error') {
        throw new Error(data.message || 'Unknown error');
    }

    const isArray = Array.isArray(data.x);
    const x     = isArray ? data.x     : [data.x];
    const open  = isArray ? data.open  : [data.open];
    const high  = isArray ? data.high  : [data.high];
    const low   = isArray ? data.low   : [data.low];
    const close = isArray ? data.close : [data.close];

    Plotly.addTraces(chartId, {
        type: 'candlestick',
        name: stock_id,
        showlegend: true,
        xaxis: 'x',
        yaxis: 'y',
        x, open, high, low, close,
        increasing: { line: { color: color }, fillcolor: color },
        decreasing: { line: { color: color }, fillcolor: `${color}88` },
    });

    if (data.turnover) {
        const turnoverX = Array.isArray(data.turnover_x) ? data.turnover_x : [data.turnover_x];
        const turnoverY = Array.isArray(data.turnover)   ? data.turnover   : [data.turnover];

        const barColors = close.map((c, i) => {
            const isUp = Number(c) >= Number(open[i]);
            return isUp ? color : `${color}88`;
        });

        Plotly.addTraces(chartId, {
            type: 'bar',
            name: `${stock_id} Turnover`,
            xaxis: 'x2',
            yaxis: 'y2',
            x: turnoverX,
            y: turnoverY,
            marker: { color: barColors },
        });
    }

    if (chart && chart.layout && start_date && end_date) {
        Plotly.relayout(chartId, {
            "xaxis.autorange": false,
            "xaxis.range": [start_date, end_date],
            "xaxis2.autorange": false,
            "xaxis2.range": [start_date, end_date],
            "yaxis.autorange": true,
            "yaxis2.autorange": true,
        });
    }

    window.dispatchEvent(new Event('resize'));
    Plotly.Plots.resize(chartId);
}

export async function clearKline(clickedButton) {
    const chartId = "kline-chart";
    const chart = document.getElementById(chartId);

    if (!chart || !chart.data) return;

    const traceIndicesToDelete = chart.data
        .map((_, i) => i)
        .filter(i => i > 1);   // ← keep index 0 (candlestick) and index 1 (turnover)

    if (traceIndicesToDelete.length === 0) return;

    Plotly.deleteTraces(chartId, traceIndicesToDelete);
}

export function initTimeframeSelect() {
    const select = document.getElementById('timeframe-select');
    if (!select) return;

    select.addEventListener('change', async function() {
        const scale = this.value;
        const chartId = "kline-chart";

        const form = this.closest('form');
        const stock_id = form?.querySelector('[name="stock_id"]')?.value;

        const urlParams = new URLSearchParams(window.location.search);
        const start_date = urlParams.get("start_date");
        const end_date = urlParams.get("end_date");

        const path = window.location.pathname;
        const stock_page = path.split("/").slice(1).join("/");
        const url = `/ajax/${stock_page}?stock_id=${stock_id}&start_date=${start_date}&end_date=${end_date}`;

        const response = await fetch(url, {
            method: "GET",
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const contentType = response.headers.get('content-type');
        console.log('Response content-type:', contentType);
        console.log('Response status:', response.status);

        if (!contentType || !contentType.includes('application/json')) {
            const text = await response.text();
            console.error('Expected JSON but got:', text.slice(0, 200));
            return;
        }

        const data = await response.json();
        if (data.status === 'error') {
            throw new Error(data.message || 'Unknown error');
        }
        const newFig = JSON.parse(data.fig_json);

        // recolor turnover bars based on candlestick open/close from the SAME fig
        recolorTurnoverBars(newFig);

        Plotly.react(chartId, newFig.data, newFig.layout);
        window.dispatchEvent(new Event('resize'));
    });
}

export async function initFinFieldDropdown(stockId) {
    const select = document.getElementById('fin-field-select');
    if (!select) return;

    const formData = new FormData();
    formData.append('stock_id', stockId);
    formData.append('button-id', 'get-fin-fields');

    const path = window.location.pathname;
    const stock_page = path.split("/").slice(1).join("/");
    const url = `/ajax/${stock_page}`;

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    const data = await response.json();
    if (data.status !== 'success') return;

    // only add fields not already present (avoids a duplicate "revenue" option)
    data.fields.forEach(field => {
        if (field === 'revenue') return;
        const option = document.createElement('option');
        option.value = field;
        option.textContent = field;
        select.appendChild(option);
    });

    async function plotSelectedField() {
        const field = select.value;
        const container = document.getElementById('fin-field-chart');
        if (!field) {
            container.innerHTML = '';
            return;
        }

        const plotFormData = new FormData();
        plotFormData.append('stock_id', stockId);
        plotFormData.append('field', field);
        plotFormData.append('button-id', 'plot-fin-field');

        const plotResponse = await fetch(url, {
            method: "POST",
            headers: {
                "X-CSRFToken": utils.getCookie("csrftoken"),
                "X-Requested-With": "XMLHttpRequest"
            },
            body: plotFormData
        });

        const plotData = await plotResponse.json();
        if (plotData.status !== 'success') return;

        container.innerHTML = plotData.fig_html;

        container.querySelectorAll('script').forEach(oldScript => {
            const newScript = document.createElement('script');
            if (oldScript.src) newScript.src = oldScript.src;
            else newScript.textContent = oldScript.textContent;
            oldScript.replaceWith(newScript);
        });
    }

    select.addEventListener('change', plotSelectedField);

    // auto-plot the default selection (revenue) right after the dropdown loads
    plotSelectedField();
}

export function recolorTurnoverBars(fig) {
    const candlestick = fig.data.find(trace => trace.type === 'candlestick');
    const bar = fig.data.find(trace => trace.type === 'bar');

    if (!candlestick || !bar) return;

    const barColors = candlestick.close.map((c, i) => {
        const isUp = Number(c) >= Number(candlestick.open[i]);
        return isUp ? 'rgba(38,166,154,0.9)' : 'rgba(239,83,80,0.9)';
    });

    bar.marker = { color: barColors };
}

export function lockDoubleClickRange(chartId) {
    console.log('lockDoubleClickRange CALLED with:', chartId);
    const chartDiv = document.getElementById(chartId);
    console.log('chartDiv found:', !!chartDiv);
    if (!chartDiv) return;

    chartDiv.on('plotly_doubleclick', function() {
        console.log('DOUBLECLICK FIRED');
        const urlParams = new URLSearchParams(window.location.search);
        const start_date = urlParams.get("start_date");
        const end_date   = urlParams.get("end_date");
        console.log(start_date, end_date);

        if (!start_date || !end_date) return;

        setTimeout(() => {
            Plotly.relayout(chartId, {
                "xaxis.autorange": false,
                "xaxis.range": [start_date, end_date],
                "xaxis2.autorange": false,
                "xaxis2.range": [start_date, end_date],
                });
            }, 20); 
    });
}

/*stock analysis*/
export async function analyzeKline(clickedButton, formData) {
    formData.append('button-id', clickedButton.getAttribute('button-id'));

    const stock_page = window.location.pathname.replace(/^\//, '');
    const url = `/ajax/${stock_page}`;

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFToken": utils.getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    });

    const data = await response.json();

    const panel = document.querySelector('.glass-panel');
    const grid = document.getElementById('analysis-grid');
    if (panel) panel.style.display = 'block';
    if (grid) grid.style.display = 'grid';   // ← reveal only after response arrives

    const tsnSelect = document.getElementById('tsn-select');
    const tsnContainer = document.getElementById('tsn-chart');

    if (tsnSelect && tsnContainer) {
        if (!data.found) {
            tsnSelect.style.display = 'none';
            tsnContainer.innerHTML = '';
        } else {
            tsnSelect.style.display = 'inline-block';
            tsnSelect.dataset.figs = JSON.stringify(data.decompose_figs);

            function applySelection() {
                const figs = JSON.parse(tsnSelect.dataset.figs);
                const fig = JSON.parse(figs[tsnSelect.value]);
                fig.layout.autosize = true;

                Plotly.purge('tsn-chart');
                Plotly.newPlot('tsn-chart', fig.data, fig.layout, { responsive: true });
            }

            tsnSelect.onchange = applySelection;
            applySelection();
        }
    }

    const finContainer = document.getElementById('fin-chart');
    const finSelect = document.getElementById('fin-select');

    if (finSelect && finContainer) {
        const finFigs = data.fin_figs;
        const fieldNames = finFigs ? Object.keys(finFigs) : [];

        if (fieldNames.length === 0) {
            finSelect.style.display = 'none';
            finContainer.innerHTML = '';
        } else {
            finSelect.innerHTML = fieldNames
                .map(name => `<option value="${name}">${name.replace(/_/g, ' ')}</option>`)
                .join('');
            finSelect.style.display = 'inline-block';
            finSelect.dataset.figs = JSON.stringify(finFigs);

            function applyFinSelection() {
                const figs = JSON.parse(finSelect.dataset.figs);
                const fig = JSON.parse(figs[finSelect.value]);
                fig.layout.autosize = true;

                Plotly.purge('fin-chart');
                Plotly.newPlot('fin-chart', fig.data, fig.layout, { responsive: true });
            }

            finSelect.onchange = applyFinSelection;
            applyFinSelection();
        }
    }

    const heatmapContainer = document.getElementById('heatmap-chart');
    if (heatmapContainer) {
        if (data.industry_heatmap_fig) {
            const heatmapFig = JSON.parse(data.industry_heatmap_fig);
            heatmapFig.layout.autosize = true;
            Plotly.purge('heatmap-chart');
            Plotly.newPlot('heatmap-chart', heatmapFig.data, heatmapFig.layout, { responsive: true });
        } else {
            heatmapContainer.innerHTML = '';
        }
    }

    return data;
}