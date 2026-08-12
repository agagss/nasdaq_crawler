import requests
import json
import yfinance as yf
import urllib
from django.core.management.base import BaseCommand
from crawler.models import NasdaqKline, NasdaqStatic, NasdaqFin, NasdaqYearlyFin
import os
import csv

NASDAQ_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/symdir/nasdaqlisted.txt"
OTHER_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/symdir/otherlisted.txt"
NASDAQ_HEADERS = {"User-Agent": "Mozilla/5.0"}
APP_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def is_valid_nasdaq_stock(stock_name: str) -> bool:
        """Returns True only if ticker is a common stock."""
        is_valid = "Common Stock" in stock_name or "Ordinary Shares" in stock_name
        return is_valid



def update_nasdaq_symbol_json(json_file):

    params = {
        "tableonly": "true",
        "limit": 10,
        "offset": 0,
        "exchange": "nasdaq",
        "download": "true"
    }

    stock_ids = []

    with urllib.request.urlopen(NASDAQ_LISTED_URL) as f:
        rows = f.read().decode().splitlines()
    reader = csv.DictReader(rows, delimiter="|")

    # Extract stock_ids only
    for row in reader:
        symbol = row.get("Symbol", "")
        name = row.get("Security Name", "")
        if is_valid_nasdaq_stock(name):
            stock_ids.append(symbol)

    with urllib.request.urlopen(OTHER_LISTED_URL) as f:
        rows = f.read().decode().splitlines()
    reader = csv.DictReader(rows, delimiter="|")

    for row in reader:
        symbol = row.get("ACT Symbol", "")
        name = row.get("Security Name", "")
        if is_valid_nasdaq_stock(name):
            stock_ids.append(symbol)


    stock_ids = list(sorted(set(stock_ids)))
    if not(stock_ids):
        raise 

    with open(json_file, "w") as f:
        json.dump(stock_ids, f, indent=2)

    print(f'updated stock_ids json at {json_file}')
    return stock_ids



class Command(BaseCommand):
    help = 'Update stock data for all stocks in the database.'

    def handle(self, *args, **options):
        stock_ids = update_nasdaq_symbol_json(f'{APP_DIR}/static/crawler/json/nasdaq_stock_ids.json')








