from crawler.utils.stock import *
from django.core.management.base import BaseCommand
import os
from loguru import logger


file_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logger.add(os.path.join(file_dir, 'logs', 'update_all_stocks.log'), rotation="10 MB", retention="10 days", level="INFO")

All = ['kline','static','fin', 'option']

class Command(BaseCommand):
    help = 'Update stock data for all stocks in the database.'
    def __init__(self):
        self.update_fn = update_stock_tables
        self.markets = ['nasdaq']

    def handle(self, *args, **options):

        for market in self.markets:
            self.update_fn(model_type=All, market=market, force_update=False)

