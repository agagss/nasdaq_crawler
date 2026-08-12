# NASDAQ Stock Dashboard

An interactive stock dashboard that plots candlestick (kline) charts with volume/turnover bars, lets users add extra klines for comparison, adjust the chart timeframe, and run stock analysis — all without full page reloads.


## File Overview

- **`ajax.js`** — Generic click-handler wiring. Listens on two button classes:
  - `.ajax-btn` — no form data needed, just calls `window[data-func](button)`
  - `.ajax-btn-with-form` — collects the closest (or named) form into `FormData`, optionally validates it, then calls `window[data-func](button, formData)`

  Both wrap the call in try/catch, show a loading state on the button, and render the result via `utils.showResponse`.

- **`ajax_stock.js`** — The stock-specific actions, exposed on `window` so `ajax.js` can dispatch to them by name:
  - `updateStock(button, formData)` — generic POST helper, returns JSON
  - `addKline(button, formData)` — POSTs form + button id, adds a new candlestick + turnover trace to the existing chart with a rotating color
  - `clearKline(button)` — removes all traces except the base candlestick/turnover pair
  - `analyzeKline(button, formData)` — POSTs stock/date range for analysis, returns JSON
  - `initTimeframeSelect()` — on `<select>` change, GETs a re-scaled figure and swaps it in with `Plotly.react`
  - `recolorTurnoverBars(fig)` — colors turnover bars green/red based on the paired candlestick's up/down days
  - `lockDoubleClickRange(chartId)` — on double-click, resets the chart's x-range to the form's `start_date`/`end_date`

- **`utils.js`** — Shared helpers: `getCookie(name)` (CSRF token) and `showResponse(div, msg)` (writes status/message into a response `<div>`, color-coded by status).

- **`stock.js`** — A smaller/older standalone `clearKline` helper (keeps trace 0, drops the rest); appears to be an earlier version of the logic now living in `ajax_stock.js`.

- **`nasdaq_stock_plot_kline.html`** — The page template: renders the initial Plotly figure server-side, imports the JS modules, exposes the needed functions on `window`, and lays out the forms/buttons (plot kline, add kline, clear klines, analyze stock).

## How It Works

1. **User clicks a button** (e.g. "Add another Kline").
2. **`ajax.js`** intercepts the click, prevents the default form submit, optionally gathers the form into `FormData`, and shows a loading state.
3. It looks up the function named in the button's `data-func` attribute on `window` and calls it (e.g. `addKline`).
4. That function in **`ajax_stock.js`** builds the request URL (based on the current page path + query params like `start_date`/`end_date`/`scale`), attaches the CSRF token, and `fetch()`s a `POST` to `/ajax/<stock_page>`.
5. The **Django backend** processes the form/stock id, computes the requested data, and returns JSON (either raw OHLC arrays or a `fig_json` blob).
6. Back in the browser, the response is used to either:
   - **Update the chart** — add/remove Plotly traces, recolor turnover bars, or swap in a whole new figure (`Plotly.react`) for a timeframe change, or
   - **Show a message** — `utils.showResponse` writes a success/error message into the page.
7. A `resize` event is dispatched and `Plotly.Plots.resize()` is called so the chart re-fits its container.

## Workflow Diagram

![Workflow diagram](workflow.svg)

## Notes / Housekeeping

- `stock.js` looks like a leftover/earlier version of `clearKline` — consider removing it if `ajax_stock.js`'s version is the one actually in use, to avoid confusion.
- jQuery is loaded in the template but the current JS doesn't appear to use it; safe to drop if nothing else depends on it.