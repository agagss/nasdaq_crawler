from loguru import logger
import pandas as pd
import requests
import random
import time
from datetime import datetime
from django.db.models import Min
import yfinance as yf
from yfinance.exceptions import YFRateLimitError
import numpy as np
import json 
import re
from ..models import NasdaqKline, NasdaqOption
from .utils import *


"""
def _get_etf_option(option_type):
    '''
    get etf options info by option type (like etf50)
    option type: keys in eastmoney_option_to_fs
    '''

    etf_data = []
    base_url = "https://push2delay.eastmoney.com/api/qt/clist/get"
    pages = 9

    for page in range(1,pages+1):
        params = {
            "dpt": "web.qqdstxbj",
            "fs": EASTMONEY_OPTION_TO_CODE[option_type],
            "invt": 3,
            "fltt": 2,
            "fields": ','.join(EASTMONEY_F_TO_FEATURE.keys()),
            "fid": "f14",
            "pn": f'{page}',
            "pz": 30,
            "po": 0,
            "np": 1
        }

        r = requests.get(
            "http://yunhq.sse.com.cn:32041/v1/sh1/list/self/510050",
            params={"select": "select: code,name,last,change,chg_rate,amp_rate,volume,amount,prev_close"},
            headers={"User-Agent": "Mozilla/5.0"},
        )
        print(r.status_code, r.text[:500])

        response = requests.get(base_url, params=params, headers=Eastmoney_Headers)
        time.sleep(random.uniform(0.5, 1.5)) 

        print(response.status_code)
        print(response.text)
        if response.json()['data']:
            try:
                for raw_data in response.json()['data']['diff']:
                    option_data = dict()
                    for f in raw_data.keys():
                        option_data[EASTMONEY_F_TO_FEATURE[f]] = raw_data[f]

                    #format to yyyy-mm-dd
                    expiration_date = str(option_data['expiration_date'])
                    expiration_date = datetime.strptime(expiration_date, "%Y%m%d").date().strftime("%Y-%m-%d")
                    option_data['expiration_date'] = expiration_date 

                    option_data['call_or_put'] = int('购' in raw_data['f14'])
                    option_data['option_type'] = option_type
                    option_data['updated_at'] = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

                    etf_data.insert(0,option_data)

            except TypeError:
                continue

    return etf_data

def _get_all_etf_options():
    for option_type, _ in EASTMONEY_OPTION_TO_CODE.items():
        etf_data = _get_etf_option(option_type)
        yield etf_data

def _update_etf_option(option_data, model):
    '''
    option_data: list(dict) with format 'column name: value'
    '''
    
    update_sql_table(data=option_data, model=NasdaqOption)



def update_all_etf_options(model):
    #delete all existing data
    model.objects.all().delete()
    for option_data in _get_all_etf_options():
        _update_etf_option(option_data, model)

EASTMONEY_OPTION_TO_CODE = {
    '50etf': 'm:10+c:510050',
    '300etf_sh': 'm:10+c:510300',
    '300etf_sz': 'm:12+c:159919',

}

EASTMONEY_F_TO_FEATURE = {
    'f2': 'last_price',
    'f3': 'price_change_ratio',
    'f4': 'price_change',
    'f5': 'volume',
    'f14': 'option_name',
    'f108': 'openinterest',
    'f161': 'strike',
    'f301': 'expiration_date',
}

EASTMONEY_FEATURE_TO_TYPE = {
    'option_type': str,           
    'call_or_put': bool,          # True for 'Call', False for 'Put'
    'last_price': (float, int), 
    'price_change_ratio': (float, int),
    'price_change': (float, int), 
    'volume': int,                
    'openinterest': int,         
    'strike': (float, int), 
    'expiration_date': datetime.date ,    
    'updated_at': datetime

}

USER_AGENTS = [
    # Chrome -Windows
    'mozilla/5.0 (windows NT 6.3; WOW64; trident/7.0; touch; rv:11.0) like gecko',

    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    
    # Firefox - Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    
    # Edge - Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.2478.67",

    # Safari - macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",

    # Firefox - macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13.5; rv:126.0) Gecko/20100101 Firefox/126.0",

    # Chrome - Android
    "Mozilla/5.0 (Linux; Android 13; Pixel 7 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.207 Mobile Safari/537.36",

    # Safari - iPhone
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",

    # Chrome - Linux
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
]

Eastmoney_Headers = {
    'user-agent': random.choice(USER_AGENTS),
        'host': 'push2.eastmoney.com',
        'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'accept-encoding': 'gzip, deflate, br, zstd',
        'accept-language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
        'referer': 'https://quote.eastmoney.com/center/gridlist.html',
    }
"""

NASDAQ_OPTION_FEATURES = ["id", "stock_id", "expiration", "option_type", "contract_symbol", "strike",
            "last_trade_date", "last_price", "bid", "ask", "change",
            "percent_change", "volume", "open_interest", "implied_volatility",
            "in_the_money", "contract_size", "currency", "updated_at"]

ETF_OPTION_CONFIG = {
    "50": {
        "code": "510050",
        "list_url": "http://yunhq.sse.com.cn:32041/v1/sh1/list/self/510050",
        "king_url": "http://yunhq.sse.com.cn:32041/v1/sho/list/tstyle/510050_{}",
    },
    "300": {
        "code": "510300",
        "list_url": "http://yunhq.sse.com.cn:32041/v1/sh1/list/self/510300",
        "king_url": "http://yunhq.sse.com.cn:32041/v1/sho/list/tstyle/510300_{}",
    },
    "500": {
        "code": "510500",
        "list_url": "http://yunhq.sse.com.cn:32041/v1/sh1/list/self/510500",
        "king_url": "http://yunhq.sse.com.cn:32041/v1/sho/list/tstyle/510500_{}",
    },
    "kc50": {
        "code": "588000",
        "list_url": "http://yunhq.sse.com.cn:32041/v1/sh1/list/self/588000",
        "king_url": "http://yunhq.sse.com.cn:32041/v1/sho/list/tstyle/588000_{}",
    },
}

SH_OPTION_PAYLOAD = {
    "select": "select: code,name,last,change,chg_rate,amp_rate,volume,amount,prev_close"
}
SH_OPTION_PAYLOAD_OTHER = {"select": "contractid,last,chg_rate,presetpx,exepx"}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Referer": "http://option.eastmoney.com/",
}



def get_nasdaq_option(stock_id: str) -> pd.DataFrame:

    def snake_case(name):
        return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()

    try:
        t = yf.Ticker(stock_id)

        if not t.options:
            logger.info(f"No options found for stock_id: {stock_id}")
            return pd.DataFrame(columns=NASDAQ_OPTION_FEATURES)

        all_options = []
        for expiry in t.options:
            opt = t.option_chain(expiry)
            
            calls = opt.calls.copy()
            calls["option_type"] = "call"
            calls["expiration"] = expiry
            
            puts = opt.puts.copy()
            puts["option_type"] = "put"
            puts["expiration"] = expiry

            all_options.append(calls)
            all_options.append(puts)
        
        df = pd.concat(all_options, ignore_index=True)

        df['stock_id'] = stock_id
        df['updated_at'] = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

        df.rename(columns=snake_case, inplace=True)

        df = df[[c for c in NASDAQ_OPTION_FEATURES if c in df.columns]]

        return df
    
    except YFRateLimitError as e:
        logger.warning(f"YFRateLimitError: Rate limit exceeded for stock {stock_id}. Please try again later.")
        return pd.DataFrame(columns=NASDAQ_OPTION_FEATURES)
    except Exception as error:
        logger.error(f"Unexpected error occurred while fetching options for stock {stock_id}: {error}\n{traceback.format_exc()}")
        raise


#analysis---
from datetime import date
import pandas as pd

def get_avg_dividend_yield_ratio(stock_id: str) -> float:
    """
    Computes the average per-payment dividend yield ratio for a stock:
    mean of (dividend_amount / close_price_on_that_date) across all
    historical dividend payments.
 
    Returns 0.0 if the stock has no dividend history (never excluded).
    """

    kline_data = NasdaqKline.objects.filter(
        stock_id=stock_id,
        dividends__gt=0
    ).values('dividends', 'close')
    kline_data = pd.DataFrame(list(kline_data))

    if kline_data.empty:
        return 0.0

    kline_data['dividends'] = kline_data['dividends'].astype(float)
    kline_data['close'] = kline_data['close'].astype(float)

    ratios = kline_data['dividends'] / kline_data['close']
    return ratios.mean()



def get_recurring_dividend_date(stock_id: str):
    """
    Checks historical dividend dates in NasdaqKline. If the dividend always
    falls on the same month/day across every year it occurred, returns the
    next upcoming occurrence of that date (this year if still ahead, else
    next year). Otherwise (dates vary year to year), returns None.
    """
    kline_data = NasdaqKline.objects.filter(
        stock_id=stock_id,
        dividends__gt=0
    ).values_list('date', flat=True)

    dividend_dates = sorted(kline_data)

    if len(dividend_dates) < 2:
        return None  # not enough history to confirm a recurring pattern

    month_days = {(d.month, d.day) for d in dividend_dates}

    if len(month_days) != 1:
        return None  # dates vary across years - no consistent pattern

    month, day = month_days.pop()
    today = date.today()

    try:
        next_date = date(today.year, month, day)
    except ValueError:
        # handles Feb 29 on a non-leap year
        next_date = date(today.year, month, day - 1)

    if next_date < today:
        try:
            next_date = date(today.year + 1, month, day)
        except ValueError:
            next_date = date(today.year + 1, month, day - 1)

    return next_date



def find_call_butterfly_arbitrage(stock_id: str, expiration_date, total_position: int = 100, base_interest: float = 0.001, dividend_threshold: float = 0.01) -> dict:
    """
    Scans call options for a given stock/expiration and finds guaranteed-profit
    arbitrage strategies (vertical spread, long butterfly, short butterfly).
 
    European-style assumption throughout: settlement only happens at
    expiration (no early-assignment risk modeled directly). Instead of
    modeling assignment risk per-trade, this function screens out stocks
    whose average historical dividend yield ratio exceeds
    `dividend_threshold` up front - since a high dividend yield is the main
    driver of early-exercise-related mispricing that the pure European math
    doesn't account for. If a stock's average dividend/close ratio is below
    the threshold, dividend-driven early exercise is unlikely to matter, and
    the normal European calculation proceeds.
 
    Interest handling:
        Any net cash received today (a credit) is assumed invested at
        `base_interest` (a DAILY rate, compounded) until expiration. Future
        liabilities are discounted back to present value using the same
        rate, so profit numbers stay comparable across different stocks
        and expirations regardless of days_to_expiration.
 
    Returns:
        dict with up to 3 keys: 'vertical', 'convex', 'concave'.
        Each value is itself a dict with leg sizes, contract symbols, and
        the guaranteed profit. If nothing is found for a strategy type, its
        key is simply absent from the result. If no options are found at
        all, or the stock's dividend yield exceeds `dividend_threshold`,
        returns {'error': '...'}.
    """
    result = {'vertical':None, 'convex': None, 'concave':None}

    avg_dividend_ratio = get_avg_dividend_yield_ratio(stock_id)
    next_dividend_date = get_recurring_dividend_date(stock_id)

    call_option_data = NasdaqOption.objects.filter(
        stock_id=stock_id,
        expiration=expiration_date,
        option_type='call',
        bid__gt=0,
        ask__gt=0
    )
    call_option_data = pd.DataFrame(list(call_option_data.values()))
    if len(call_option_data) == 0:
        return result
    #remove records with zero volume/open interest, which are likely stale
    call_option_data = call_option_data[(call_option_data['volume'] != 0) & (call_option_data['open_interest'] != 0)]
    #keep only records with recent trade
    cutoff = pd.Timestamp.today(tz="UTC").normalize().tz_localize(None) - pd.Timedelta(days=10)
    call_option_data = call_option_data[pd.to_datetime(call_option_data['last_trade_date']) > cutoff]

    call_option_data = call_option_data.sort_values('strike').reset_index(drop=True)
    for col in ['strike', 'bid', 'ask']:
        call_option_data[col] = call_option_data[col].astype(float)

    # --- interest growth factor from today until expiration ---
    today = date.today()
    exp_date = expiration_date if isinstance(expiration_date, date) else pd.to_datetime(expiration_date).date()
    days_to_expiration = max((exp_date - today).days, 0)
    growth_factor = (1 + base_interest) ** days_to_expiration
 
    ##################################################
    # Vertical spread (sell lower strike, buy higher) - pick the BEST one
    #
    # Worst-case liability at expiration = spread_width (a NOMINAL, future
    # amount). To compare fairly against strategies from OTHER stocks/
    # expirations (which have different days_to_expiration), we discount
    # that future liability back to present value rather than growing the
    # credit forward - this way every profit number is in "today's dollars"
    # and directly comparable regardless of how far out expiration is.
    ##################################################
    vertical_credit = call_option_data['bid'] - call_option_data['ask'].shift(-1)
    spread_width = call_option_data['strike'].shift(-1) - call_option_data['strike']
    pv_spread_width = spread_width / growth_factor
    vertical_indicator = pv_spread_width - vertical_credit
 
    if (vertical_indicator < 0).any():
        idx = vertical_indicator.idxmin()  # most negative indicator = highest raw profit

        # check if thers enough open interest
        a1 = a2 = total_position // 2
        available1 = call_option_data.loc[idx, 'open_interest'] > a1
        available2 = call_option_data.loc[idx+1, 'open_interest']

        if available1 and available2:
            name1 = call_option_data.loc[idx, 'contract_symbol']
            name2 = call_option_data.loc[idx + 1, 'contract_symbol']
    
            profit = round(-vertical_indicator.loc[idx] * a1, 2)
    
            result['vertical'] = {
                'a1': a1, 'name1': name1,
                'a2': a2, 'name2': name2,
                'profit': profit,
            }

    # for butterfly, if the dividend ratio is high and next dividend date is before expiration, skip
    # because dividend will disturb the butterfly arbitrage logic (short might be executed early)
    if next_dividend_date and next_dividend_date < expiration_date and avg_dividend_ratio > dividend_threshold:
        return result
 
    ##################################################
    # Butterfly - track the BEST convex and BEST concave across all i
    ##################################################
    n = len(call_option_data)
    best_convex = None
    best_concave = None
 
    for i in range(1, n - 1):
 
        k1 = call_option_data.loc[i - 1, 'strike']
        k2 = call_option_data.loc[i, 'strike']
        k3 = call_option_data.loc[i + 1, 'strike']
 
        w1 = (k3 - k2) / (k3 - k1)
        w3 = (k2 - k1) / (k3 - k1)
 
        ##################################################
        # Long butterfly (convex): buy wings @ ask, sell body @ bid
        #
        # Worst-case terminal payoff is provably 0 for the correctly-
        # weighted long butterfly (it's a convex combination, so payoff
        # >= 0 everywhere). That means any net credit received today
        # (-cost) is ALREADY fully realized, guaranteed profit as of
        # today - there is no future liability to discount against, so
        # no interest adjustment applies here at all.
        ##################################################
        cost = (
            w1 * call_option_data.loc[i - 1, 'ask']
            - call_option_data.loc[i, 'bid']
            + w3 * call_option_data.loc[i + 1, 'ask']
        )
 
        if cost < 0:
            a2_ = total_position // 3
            a1_ = int(round(w1 * a2_))
            a3_ = int(round(w3 * a2_))

            available1 = call_option_data.loc[i-1, 'open_interest'] > a1_
            available2 = call_option_data.loc[i, 'open_interest'] > a2_
            available3 = call_option_data.loc[i+1, 'open_interest'] > a3_
            all_available = all(item for item in [available1, available2, available3])
 
            guaranteed_profit = round(-cost * a2_, 2)
 
            if (best_convex is None or guaranteed_profit > best_convex['profit']) and all_available:
                best_convex = {
                    'a1': a1_, 'name1': call_option_data.loc[i - 1, 'contract_symbol'],
                    'a2': a2_, 'name2': call_option_data.loc[i, 'contract_symbol'],
                    'a3': a3_, 'name3': call_option_data.loc[i + 1, 'contract_symbol'],
                    'profit': guaranteed_profit,
                }
 
        ##################################################
        # Short butterfly (concave): sell wings @ bid, buy body @ ask
        #
        # This is the mirror image of the long butterfly: its terminal
        # payoff is always <= 0, with a real, bounded worst-case liability
        # of w1*(k2-k1) (equivalently w3*(k3-k2)) due at expiration.
        # credit > 0 alone is NOT an arbitrage signal - it's the expected,
        # normal state of a correctly-priced (convex) options market.
        # The real condition mirrors the vertical spread: credit must
        # exceed the PRESENT VALUE of that worst-case liability.
        ##################################################
        max_spike = w1 * (k2 - k1)  # worst-case liability, nominal (at expiration)
        pv_max_spike = max_spike / growth_factor
 
        credit = (
            w1 * call_option_data.loc[i - 1, 'bid']
            - call_option_data.loc[i, 'ask']
            + w3 * call_option_data.loc[i + 1, 'bid']
        )
 
        if credit > pv_max_spike:
            a2_ = total_position // 3
            a1_ = int(round(w1 * a2_))
            a3_ = int(round(w3 * a2_))

            available1 = call_option_data.loc[i-1, 'open_interest'] > a1_
            available2 = call_option_data.loc[i, 'open_interest'] > a2_
            available3 = call_option_data.loc[i+1, 'open_interest'] > a3_
            all_available = all(item for item in [available1, available2, available3])
 
            guaranteed_profit = round((credit - pv_max_spike) * a2_, 2)
 
            if (best_concave is None or guaranteed_profit > best_concave['profit']) and all_available:
                best_concave = {
                    'a1': a1_, 'name1': call_option_data.loc[i - 1, 'contract_symbol'],
                    'a2': a2_, 'name2': call_option_data.loc[i, 'contract_symbol'],
                    'a3': a3_, 'name3': call_option_data.loc[i + 1, 'contract_symbol'],
                    'profit': guaranteed_profit,
                }
 
    result['convex'] = best_convex
    result['concave'] = best_concave

    return result
 


def format_arbitrage_result(result: dict) -> str:
    """
    Parses the dict from find_call_butterfly_arbitrage into the original
    3-line human-readable string format (empty line for any strategy not found).
    """
 
    lines = []
 
    if result['vertical'] is not None:
        v = result['vertical']
        lines.append(
            f"vertical: sell {v['a1']} of {v['name1']} @ bid, "
            f"buy {v['a2']} of {v['name2']} @ ask, "
            f"guaranteed profit={v['profit']}"
        )
    else:
        lines.append('')
 
    if result['convex'] is not None:
        c = result['convex']
        lines.append(
            f"convex: buy {c['a1']} of {c['name1']} @ ask, "
            f"sell {c['a2']} of {c['name2']} @ bid, "
            f"buy {c['a3']} of {c['name3']} @ ask, "
            f"guaranteed profit={c['profit']}"
        )
    else:
        lines.append('')
 
    if result['concave'] is not None:
        cc = result['concave']
        lines.append(
            f"concave: sell {cc['a1']} of {cc['name1']} @ bid, "
            f"buy {cc['a2']} of {cc['name2']} @ ask, "
            f"sell {cc['a3']} of {cc['name3']} @ bid, "
            f"guaranteed profit={cc['profit']}"
        )
    else:
        lines.append('')
 
    return '\n\n'.join(lines)
 