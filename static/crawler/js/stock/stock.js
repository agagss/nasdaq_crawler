// plotly_utils.js
export function clearKline(chartId = "kline-chart") {
    const chart = document.getElementById(chartId);
    if (!chart || !chart.data) return;

    const toDelete = chart.data.map((_, i) => i).filter(i => i !== 0);
    if (toDelete.length) Plotly.deleteTraces(chartId, toDelete);
}