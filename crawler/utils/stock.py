import pandas as pd
import numpy as np
import json
import requests
import re
import os
from urllib.parse import urlencode
from time import sleep
from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from typing import Type
import threading 
import traceback
from tqdm import tqdm
from django.db.models import Model, Max
import plotly.graph_objects as go
import yfinance as yf
from yfinance.exceptions import YFRateLimitError
from bs4 import BeautifulSoup
from loguru import logger

from .utils import APP_DIR, update_sql_table, clean_nan_to_none, delete_sql_rows_before_today
from .option import get_nasdaq_option
from crawler.models import *

import os



#   ---get stocks info---
NASDAQ_URL = "https://api.nasdaq.com/api/screener/stocks"
NASDAQ_HEADERS = {"User-Agent": "Mozilla/5.0"}
NASDAQ_STATIC_COLS = ['stock_id', 'longName', 'industry', 'sector', 'longBusinessSummary', 'updated_at']

NASDAQ_FIN_ABBR_DICT = {
    "Financial Assets Designatedas Fair Value Through Profitor Loss Total": "Financial Assets Designatedas FVTPL Total",
}

def update_eastmoney_json(json_file):
    url = "https://push2.eastmoney.com/api/qt/clist/get"
    headers = {
        "Referer":    "https://finance.eastmoney.com/",
        "User-Agent": "Mozilla/5.0",
    }
    params = {
        "pn":     1,
        "pz":     1000,
        "po":     1,
        "np":     1,
        "fltt":   2,
        "invt":   2,
        "fid":    "f12",
        "fs":     "m:1+t:2",
        "fields": "f12",          # code only
    }

    codes = []
    while True:
        data = requests.get(url, params=params, headers=headers, timeout=10).json().get("data", {})

        if not data or not data.get("diff"):
            break

        #add '.SS' to fit yahoo format
        codes += [item["f12"] + ".SS" for item in data["diff"]]

        total = data["total"]
        print(f"  {min(params['pn'] * params['pz'], total)}/{total}")

        if params["pn"] * params["pz"] >= total:
            break
        params["pn"] += 1

    with open(json_file, "w") as f:
        json.dump(codes, f, indent=2)
    print(f"Saved → {json_file}")

    return



def get_stock_ids(stock_ids_json_file):
    with open(stock_ids_json_file, "r") as f:
        symbols = json.load(f)
    return symbols



def get_nasdaq_kline(stock_id: str, beg: str, end: str) -> pd.DataFrame:

    if beg >= end:
        return None

    #if date format like 20000101 change to 2000-01-01
    if len(beg) == 8 and beg.isdigit():
        beg = f"{beg[:4]}-{beg[4:6]}-{beg[6:8]}"
    if len(end) == 8 and end.isdigit():
        end = f"{end[:4]}-{end[4:6]}-{end[6:8]}"

    stock = yf.Ticker(stock_id)
    kline = stock.history(start=beg, end=end, interval='1d', auto_adjust=True)

    if kline.empty:
        return None

    #move date to col
    kline = kline.reset_index()
    kline['Date'] = kline['Date'].dt.date

    #price round 2 decimal places
    kline['Open'] = kline['Open'].round(2)
    kline['Close'] = kline['Close'].round(2)
    kline['High'] = kline['High'].round(2)
    kline['Low'] = kline['Low'].round(2)

    #additonal info
    kline['stock_id'] = stock_id
    kline['turnover'] = np.floor(kline['Close'] * kline['Volume'])

    #get shares outstanding to calculate turnover ratio, shares_outstanding only change on some specific days, so use ffill to align shares with kline volume
    shares_outstanding = stock.get_shares_full(start=beg, end=end)

    if shares_outstanding is not None and len(shares_outstanding) > 0:
        #some dates have duplicated shares_outstanding value, keep the first one only
        shares_outstanding = shares_outstanding[~shares_outstanding.index.duplicated(keep="first")]

        shares_outstanding.index = shares_outstanding.index.date
        aligned_shares_outstanding = shares_outstanding.reindex(kline["Date"], method="ffill")
        kline["shares"] = aligned_shares_outstanding.values
        kline["turnover_ratio"] = kline['Volume']*100 / kline['shares']
        kline['turnover_ratio'] = kline['turnover_ratio'].replace([np.inf, -np.inf], None)
    else:
        kline['turnover_ratio'] = None

    kline['price_fluctuation'] = ((kline['High'] - kline['Low'])*100 / kline['Low']).round(2)
    kline['price_change'] = (kline['Close'] - kline['Close'].shift(1)).round(2)
    kline['price_change_rate'] = ((kline['price_change']*100 / kline['Close'].shift(1))).round(2)

    #add updated time
    kline['updated_at'] = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

    #change some col name
    kline.rename(columns={'Date':'date','Open':'open','Close':'close','High':'highest','Low':'lowest','Volume':'volume','Stock Splits':'stock_splits','Dividends':'dividends'}, inplace=True)

    #change all nan to none to avoid “nan” value must be a decimal number.' error when saving to sql
    kline = kline.astype(object)
    kline = kline.where(pd.notna(kline), None)

    return kline



def get_nasdaq_static(stock_id: str) -> pd.DataFrame:
    stock = yf.Ticker(stock_id)
    info = stock.info

    stock_id_retrieved = info.get('symbol')
    # sometimes stock static not exist for some id
    if stock_id_retrieved is None or stock_id_retrieved.upper() != stock_id.upper():
        return None

    static_data = {
        'stock_id': stock_id,
        'stock_name': info.get('longName', ''),
        'industry': info.get('industry', ''),
        'sector': info.get('sector', ''),
        'long_business_summary': info.get('longBusinessSummary', ''),
        'currency': info.get('currency', ''),   # ← fixed: was pulling longBusinessSummary again
        'market': info.get('market', ''),        # ← fixed: was pulling longBusinessSummary again
        'updated_at': datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    }

    # wrap in a list first so DataFrame has one row, matching get_nasdaq_fin's row-per-record shape
    fin_data = pd.DataFrame([static_data])

    # change all nan to none to avoid '“nan” value must be a decimal number.' error when saving to sql
    fin_data = fin_data.astype(object)
    fin_data = fin_data.where(pd.notna(fin_data), None)

    return fin_data



# use yfinance to get financial data of US stocks, but yfinance only have the latest financial data
def get_nasdaq_fin(stock_id: str, interval: str = "quarterly") -> pd.DataFrame:
    assert interval in ['quarterly', 'annual'], "Invalid interval. Supported intervals are 'quarterly' and 'annual'."

    stock = yf.Ticker(stock_id)

    if interval == "quarterly":
        finicals = stock.quarterly_financials.T
        balancesheet = stock.quarterly_balancesheet.T
        cashflow = stock.quarterly_cashflow.T
    elif interval == "annual":
        finicals = stock.financials.T
        balancesheet = stock.balancesheet.T
        cashflow = stock.cashflow.T

    fin_data = pd.concat([finicals, balancesheet, cashflow], axis=1)
    if fin_data.empty:
        return None

    # move row index to date column and convert to datetime
    fin_data = fin_data.reset_index()
    fin_data.rename(columns={'index': 'date'}, inplace=True)
    fin_data['date'] = pd.to_datetime(fin_data['date']).dt.date

    # add stock_id and updated_at
    fin_data['stock_id'] = stock_id
    fin_data['updated_at'] = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

    # change all nan to none to avoid '“nan” value must be a decimal number.' error when saving to sql
    fin_data = fin_data.astype(object)
    fin_data = fin_data.where(pd.notna(fin_data), None)

    # change column names
    fin_data.columns = [NASDAQ_FIN_ABBR_DICT.get(col, col) for col in fin_data.columns]
    fin_data.columns = (
        fin_data.columns
        .str.lower()
        .str.replace(' ', '_')
    )

    return fin_data

'''
# use MacroTrends to scrape financial history data of US stocks
def get_macrotrend_fin(stock_id: str, fields: list, freq: str = 'Q') -> pd.DataFrame:

    if not all(field in ALL_FIELDS for field in fields):
        raise ValueError(f"Invalid field(s). Check the global variable ALL_FIELDS for a list of the available fields.")

    result = pd.DataFrame()
    for field in fields:
        sleep(5)
        statement = FIELDS_TO_STATEMENTS.get(field)
        url = f"https://www.macrotrends.net/assets/php/fundamental_iframe.php?t={stock_id}&type={field}&statement={statement}&freq={freq}"

        response = requests.get(url=url, headers=NASDAQ_HEADERS)

        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            if not soup.find(string=re.compile("var chartData =")):
                logger.warning(f"No seasonal data found for {stock_id} - {field}")
                continue

            raw_fin_data = str(soup).split("var chartData = [", 1)[1].split(']', 1)[0]
            raw_fin_data = "[" + raw_fin_data.replace("'", '"') + "]"
            fin_data = json.loads(raw_fin_data)

            #merge only if fin data exist, o.w. df.iloc error
            if len(fin_data) > 0:
                #only keep v2 (v1:trailing 12 month, v2:current quarter, v3:yoy quarter growth)
                df = pd.DataFrame([{'date': d['date'], field.replace('-', '_'): d['v2']} for d in fin_data])
                
                df.replace({'NULL': None}, inplace=True)
                df.replace({np.nan: None}, inplace=True)
                df.iloc[:, 1:] = df.iloc[:, 1:].astype(float)
                df.iloc[:, 1:] = df.iloc[:, 1:].round(4)
                result = pd.merge(result, df, on='date', how='outer') if not result.empty else df

        if response.status_code == 429:
            logger.warning(f"Rate limit exceeded when fetching {field} data for {stock_id}.")
            break
    #if no data retrieved, return None
    if result.empty:
        return None
    
    result['stock_id'] = stock_id
    #change all nan to none to avoid “nan” value must be a decimal number.' error when saving to sql
    result = result.replace('nan', float('nan')).where(result.notna(), None)

    return result
'''


#   ---update---
MARKET_TO_MODELS = {
    'sse':[SSEStockKline, SSEStockStatic, SSEStockFin,SSEYearlyFin],
    'szse':[SZSEStockKline,SZSEStockStatic,SZSEStockFin,SZSEYearlyFin],
    'nasdaq':[NasdaqKline,NasdaqStatic, NasdaqFin,NasdaqYearlyFin, NasdaqOption]
}


def update_one_stock(stock_id: str, market: str, model_type: list, force_update = False):
    '''
    get stock data from external -> save to sql
    '''
    assert market in ['sse','szse', 'nasdaq'], f"Invalid source: {market}. Supported sources are 'sse', 'szse and 'nasdaq'."
    assert set(model_type) <= {'kline', 'static', 'fin', 'yearly_fin', 'option'}, f"Invalid models for market {market}."

    try:         
        print(f'updating {market} stock {stock_id}...')
        models = MARKET_TO_MODELS[market]
        kline_model, static_model, fin_model, yearly_fin_model = models[0], models[1], models[2], models[3]
        if market == 'nasdaq':
            option_model = models[4]

        if 'kline' in model_type:
            #if not force update, find the latest date with record as start
            latest_kline_date = kline_model.objects.filter(stock_id=stock_id).aggregate(Max('date'))['date__max']
            if latest_kline_date is not None and force_update == False:
                beg = latest_kline_date.strftime('%Y%m%d')
            else:
                beg = datetime(1990, 1, 1).strftime('%Y%m%d')
            end = datetime.today().strftime('%Y%m%d')
            if beg < end:
                kline_data = get_nasdaq_kline(stock_id=stock_id,beg=beg,end=end)
                update_sql_table(model=kline_model, data=kline_data, force_update=force_update)
            else:
                print(f'No new kline data for stock {stock_id} since {beg}. Skipping update.')
        
        
        if 'static' in model_type:
            if not (static_model.objects.filter(stock_id=stock_id).exists() and force_update == False):
                static_data = get_nasdaq_static(stock_id=stock_id)

                update_sql_table(model=static_model, data=static_data, force_update=force_update)

        if 'fin' in model_type:
            # if not force update, check if last updated time is within 30 days, if yes, skip update
            if not (fin_model.objects.filter(stock_id=stock_id).exists() and force_update == False) \
            or (fin_model.objects.filter(stock_id=stock_id).exists() and fin_model.objects.filter(stock_id=stock_id).aggregate(Max('updated_at'))['updated_at__max'] < datetime.now(tz=timezone.utc) - relativedelta(days=30)):
                fin_data = get_nasdaq_fin(stock_id=stock_id,)

                update_sql_table(model=fin_model, data=fin_data, force_update=force_update)
        
        if 'yearly_fin' in model_type:
            # if not force update, check if last updated time is within 30 days, if yes, skip update
            if not (yearly_fin_model.objects.filter(stock_id=stock_id).exists() and force_update == False) \
            or (yearly_fin_model.objects.filter(stock_id=stock_id).exists() and yearly_fin_model.objects.filter(stock_id=stock_id).aggregate(Max('updated_at'))['updated_at__max'] < datetime.now(tz=timezone.utc) - relativedelta(days=365)):
                yearly_fin_data = get_nasdaq_fin(stock_id=stock_id, interval='annual')

                update_sql_table(model=yearly_fin_model, data=yearly_fin_data, force_update=force_update)

        if 'option' in model_type:
            # only nasdaq stock have option per stock
            if market == 'nasdaq':
                option_data = get_nasdaq_option(stock_id)
                option_data = clean_nan_to_none(option_data)
                update_sql_table(model=option_model, data=option_data, force_update=force_update)

    except YFRateLimitError as e:
        logger.warning(f"YFRateLimitError: Rate limit exceeded for stock {stock_id}. Please try again later.")
    except Exception as error:
        logger.error(f"Unexpected error occurred while updating stock {stock_id}: {error}\n{traceback.format_exc()}")
        raise


def update_stock_tables(model_type: list, market: str, num_thread = 8, force_update = False):
    '''
    fetch data from external sources and update history stock table (or create one if not exist)
    market: the market section(lowercase), e.g. sse(shanghai), nasdaq
    num_thread: number of threads to use for updating stocks, default 4
    '''
    assert market in ['sse','szse', 'nasdaq'], f"Invalid source: {market}. Supported sources are 'sse', 'szse and 'nasdaq'."
    assert set(model_type) <= {'kline', 'static', 'fin', 'option'}, f"Invalid models for market {market}."

    worker_stop_event = threading.Event()

    def worker(stock_ids: list, market, stop_event):
        try:
            if stop_event.is_set():
                return
            
            for stock_id in tqdm(stock_ids,desc="fetch and save stock to sql"):
                update_one_stock(stock_id , market, model_type, force_update)
                sleep(10)

        except Exception as error:
            stop_event.set()
            raise

    stock_id_file =  os.path.join(APP_DIR, 'crawler', 'static', 'crawler', 'json', f'{market}_stock_ids.json')
    with open(stock_id_file) as File:
        stock_ids = list(json.load(File))
    #if cn stocks add .SS or .SZ
    if market == 'sse': stock_ids = [stock_id+'.SS' for stock_id in stock_ids]
    if market == 'szse': stock_ids = [stock_id+'.SZ' for stock_id in stock_ids]
    
    chunks = [stock_ids[i::num_thread] for i in range(num_thread)]
    threads = []
    for chunk in chunks:
        t = threading.Thread(target=worker, args=(chunk, market, worker_stop_event))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()



#  ---plot---
def plot_time_series(
    x,
    y,
    title="Time Series",
    x_label="Time",
    y_label="Value",
    show_rangeslider=True,
    lock_y=True,
):
    """
    Create an interactive Plotly time-series chart.

    Parameters
    ----------
    x : array-like
        Time values (datetime, date, or numeric)
    y : array-like
        Y values
    title : str
    x_label : str
    y_label : str
    show_rangeslider : bool
        Show bottom time slider
    lock_y : bool
        Disable Y-axis zoom

    Returns
    -------
    plot_html : str
        HTML snippet for Django template
    """

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=x,
        y=y,
        mode="lines",
        name=y_label
    ))

    fig.update_layout(
        title=title,
        xaxis=dict(
            title=x_label,
            type="date",
            rangeslider=dict(visible=show_rangeslider),
        ),
        yaxis=dict(
            title=y_label,
            fixedrange=lock_y
        ),
        margin=dict(l=40, r=20, t=40, b=40),
    )

    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn"
    )



def plot_price_heatmap(df, industry, start_date='2024-01-01', end_date='2025-12-31',
                        x_interval=5, cmap='YlGnBu', norm_method='max',
                        contrast_percentile=5, use_diff='no'):
    """
    Plotly heatmaps instead of matplotlib and
    returns {industry: fig_json} for all requested industries, instead of
    calling plt.show() per industry.
    """

    def norm(s):
        if norm_method == 'minmax':
            s_min, s_max = s.min(), s.max()
            rng = s_max - s_min
            if rng == 0 or np.isnan(rng):
                return s * 0.0
            return (s - s_min) / rng
        elif norm_method == 'max':
            s_max = s.max()
            if s_max == 0 or np.isnan(s_max):
                return s * 0.0
            return s / s_max
        elif norm_method == 'zscore':
            s_mean, s_std = s.mean(), s.std()
            if s_std == 0 or np.isnan(s_std):
                return s * 0.0
            return (s - s_mean) / s_std
        elif norm_method == 'first':
            first_val = s.iloc[0]
            if first_val == 0 or np.isnan(first_val):
                return s * 0.0
            return s / first_val
        else:
            raise ValueError(f"Unknown norm_method: {norm_method}")

    if use_diff not in ('no', 'diff', 'diff_rate'):
        raise ValueError(f"Unknown use_diff: {use_diff!r}. Must be 'no', 'diff', or 'diff_rate'.")

    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)

    df = df.copy()
    df['date'] = pd.to_datetime(df['date'])

    value_labels = {'no': 'Close Price', 'diff': 'Close Diff', 'diff_rate': 'Close Diff Rate'}
    value_label = value_labels[use_diff]

    fig_jsons = {}


    df_industry = df[
        (df['date'] >= start) &
        (df['date'] <= end) &
        (df['industry'] == industry)
    ].copy()

    if df_industry.empty:
        print(f"No data for industry: {industry}")
        
    df_industry = df_industry.sort_values(['stock_id', 'date'])

    if use_diff == 'no':
        df_industry['raw_value'] = df_industry['close']
    elif use_diff == 'diff':
        df_industry['raw_value'] = df_industry.groupby('stock_id')['close'].diff()
    else:
        prev_close = df_industry.groupby('stock_id')['close'].shift(1)
        df_industry['raw_value'] = (df_industry['close'] - prev_close) / prev_close

    if use_diff != 'no':
        df_industry = df_industry.dropna(subset=['raw_value'])
        if df_industry.empty:
            print(f"No data for industry (after {use_diff}): {industry}")

        df_industry['window_normed_close'] = df_industry.groupby('stock_id')['raw_value'].transform(norm)

        heatmap_data = df_industry.pivot(index='stock_id', columns='date', values='window_normed_close')
        values = heatmap_data.values

        if contrast_percentile and contrast_percentile > 0:
            finite_vals = values[~np.isnan(values)]
            vmin = np.percentile(finite_vals, contrast_percentile)
            vmax = np.percentile(finite_vals, 100 - contrast_percentile)
            if vmin == vmax:
                vmin, vmax = np.nanmin(values), np.nanmax(values)
        else:
            vmin, vmax = np.nanmin(values), np.nanmax(values)

        date_labels = [d.strftime('%Y-%m-%d') for d in heatmap_data.columns]
        stock_ids = list(heatmap_data.index)

        fig = go.Figure(data=go.Heatmap(
            z=values,
            x=date_labels,
            y=stock_ids,
            colorscale=cmap,
            zmin=vmin,
            zmax=vmax,
            colorbar=dict(title=f'Normalized {value_label} ({norm_method})'),
            hovertemplate='Stock: %{y}<br>Date: %{x}<br>Value: %{z:.4f}<extra></extra>',
        ))

        # thin out x-axis ticks to roughly match x_interval spacing
        tick_idx = list(range(0, len(date_labels), x_interval))
        fig.update_xaxes(
            tickmode='array',
            tickvals=[date_labels[i] for i in tick_idx],
            ticktext=[date_labels[i] for i in tick_idx],
            tickangle=-45,
            title_text='Date',
        )
        fig.update_yaxes(title_text='Stock ID', type='category')

        fig.update_layout(
            title=f'{value_label} Heatmap for Industry: {industry} ({norm_method} norm)',
            autosize=True,
        )

        fig_jsons[industry] = fig.to_json()

    return fig_jsons



def get_available_fin_fields(stock_id):
    """Returns field names on the Fin model that have at least one
    non-null value for this stock (excludes 'stock_id' and 'date')."""
    exclude = {'id', 'stock_id', 'date'}
    field_names = [f.name for f in NasdaqFin._meta.get_fields() if f.name not in exclude]

    available = []
    for field in field_names:
        if NasdaqFin.objects.filter(stock_id=stock_id, **{f'{field}__isnull': False}).exists():
            available.append(field)

    return available

#   ---analysis---
from statsmodels.tsa.stattools import adfuller, kpss
from statsmodels.stats.diagnostic import het_arch
from scipy.signal import find_peaks
from scipy.fft import fft, fftfreq
from statsmodels.tsa.stattools import acf
import warnings

def weighted_corr(x, y, w):
    x = np.asarray(x)
    y = np.asarray(y)
    w = np.asarray(w)

    # weighted means
    mx = np.average(x, weights=w)
    my = np.average(y, weights=w)

    # weighted covariance
    cov = np.sum(w * (x - mx) * (y - my))

    # weighted variances
    vx = np.sum(w * (x - mx)**2)
    vy = np.sum(w * (y - my)**2)

    return cov / np.sqrt(vx * vy)



def find_most_correlated_or_uncorrelated_pairs(stock_id, model, start, end, offset_days=20, threshold=0.9, most_correlated=True):
    '''
    find the most correlated or uncorrelated stock pairs using weighted correlation
    stock_id: the stock code of the target stock
    '''
    df = model.objects.filter(date__range=(start, end)).values('stock_id', 'date', 'close')
    df = pd.DataFrame(df)
    close_normed = df.groupby("stock_id")["close"].transform(lambda x: x / x.max())
    df['close_normed'] = close_normed

    stock = df.loc[df['stock_id'] == stock_id].set_index('date')['close_normed']
    stock_ids = df['stock_id'].unique()
    best_corr, best_stock = float('-inf') if most_correlated else float('inf'), None

    for i in range(len(stock_ids)):
        stock_i = df.loc[df['stock_id'] == stock_ids[i]].set_index('date')['close_normed']
        corr = weighted_corr(stock_i, stock, w=np.arange(len(stock_i)-offset_days, len(stock_i)))

        if most_correlated:
            if corr >= threshold & corr > best_corr:
                best_corr, best_stock = corr, stock_ids[i]
        else:
            if corr <= -threshold & corr < best_corr:
                best_corr, best_stock = corr, stock_ids[i]

    return best_stock, best_corr


def stationary_test(series, adf_threshold=0.05, kpss_threshold=0.05):

    if len(series) < 20:
        return False, 'Not enough data points for reliable stationarity test (need at least 20).'

    # --- ADF Test ---
    # Null (H0): Unit Root exists (Non-stationary)
    # Alternative (Ha): Stationary
    adf_result = adfuller(series)
    adf_is_stationary = adf_result[1] < adf_threshold 

    # --- KPSS Test ---
    # ADF has probelms like neaar unit root
    # Null (H0): Stationary
    # Alternative (Ha): Unit Root exists (Non-stationary)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="The test statistic is outside of the range of p-values")
        kpss_result = kpss(series, regression='c', nlags="auto")
    
    kpss_is_stationary = kpss_result[1] > kpss_threshold

    #convert np.bool to py bool
    is_strong_stationary = bool(adf_is_stationary and kpss_is_stationary)
    text = f"ADF p-value: {adf_result[1]:.4f} ({'Stationary' if adf_is_stationary else 'Non-stationary'}), \
        KPSS p-value: {kpss_result[1]:.4f} ({'Stationary' if kpss_is_stationary else 'Non-stationary'})"
    
    return is_strong_stationary, text



def arch_test(series,threshold=0.05):
    '''
    test if the time series is volatile by ARCH LM test, Null (H0): i.e. test if variance is constant (No ARCH effects), or change over time 
    No ARCH effects (Not volatile), Alternative (Ha): ARCH effects exist (Volatile)
    '''
    if len(series) < 20:
        return False, 'Not enough data points for reliable ARCH test (need at least 20).'

    test = het_arch(series)
    is_time_volatile = test[1] > threshold

    text = f'ARCH LM test statistic:{test[0]}, p-value:{test[1]}'

    is_time_volatile = test[1] > threshold
    return is_time_volatile, text



def detect_season_fft(series, top_n=3):
    """Detect seasonal period using FFT. Also returns a Plotly fig_json
    showing the FFT magnitude spectrum with detected peaks marked."""
    if len(series) < 60:
        return None, 'Not enough data points for reliable seasonal detection (need at least 60).', None

    y = series
    n = len(y)

    y = y - np.polyval(np.polyfit(np.arange(n), y, 1), np.arange(n))

    yf = np.abs(fft(y))[:n//2]
    xf = fftfreq(n)[:n//2]

    yf_no_dc = yf[1:]

    peak_idxs = np.argsort(yf_no_dc)[::-1][:top_n] + 1
    best_peak_idx = peak_idxs[0]
    best_period   = int(np.round(1 / xf[best_peak_idx]))

    # periods for plotting (avoid div-by-zero at xf[0]=0)
    with np.errstate(divide='ignore'):
        periods = np.where(xf > 0, 1 / xf, np.inf)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=periods[1:], y=yf[1:],
        mode='lines', name='FFT magnitude',
    ))
    fig.add_trace(go.Scatter(
        x=periods[peak_idxs], y=yf[peak_idxs],
        mode='markers', name=f'Top {top_n} peaks',
        marker=dict(size=10, color='red', symbol='x'),
    ))
    fig.add_trace(go.Scatter(
        x=[periods[best_peak_idx]], y=[yf[best_peak_idx]],
        mode='markers', name='Best period',
        marker=dict(size=14, color='gold', symbol='star', line=dict(width=1, color='black')),
    ))
    fig.update_layout(
        title='FFT Seasonality Detection',
        xaxis=dict(title='Period (samples)', type='log'),
        yaxis=dict(title='Magnitude'),
        margin=dict(l=40, r=20, t=40, b=40),
    )
    fig_json = fig.to_json()

    if best_period < 2 or best_period >= n // 4:
        return None, f'best period = {best_period} too long(or short), need 2 < period < window_length/4', fig_json

    mask = np.ones_like(yf, dtype=bool)
    mask[0] = False
    for idx in peak_idxs:
        mask[max(0, idx-2) : idx+3] = False

    signal_power      = yf[best_peak_idx]**2
    total_noise_power = np.sum(yf[mask]**2)

    snr = signal_power / total_noise_power

    return best_period, snr, fig_json



def decompose_tsn(series, period):
    """
    y_series: pd.Series with date index
    returns: (filtered Series, seasonal Series, noise Series,
              trend_fig_json, seasonal_fig_json, noise_fig_json)
    """

    y = series.values
    n = len(y)
    seasonal = np.zeros(n)

    trend = np.polyval(np.polyfit(np.arange(n), y, 1), np.arange(n))

    phase_means = np.array([
        np.mean(y[i::period]) for i in range(period)
    ])

    for i in range(n):
        seasonal[i] = phase_means[i % period]

    seasonal -= np.mean(seasonal)
    noise = y - seasonal

    index = series.index

    trend_s = pd.Series(trend, index=index)
    seasonal_s = pd.Series(seasonal, index=index)
    noise_s = pd.Series(noise, index=index)

    return trend_s, seasonal_s, noise_s

