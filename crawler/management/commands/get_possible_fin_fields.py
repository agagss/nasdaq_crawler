import yfinance as yf
from django.core.management.base import BaseCommand
import traceback
import json
import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class Command(BaseCommand):
    help = 'Update stock data for all stocks in the database.'

    abbr_dict = {
    "Financial Assets Designatedas FVTPL Total": "Financial Assets Designatedas Fair Value Through Profitor Loss Total",
    }

    def handle(self, *args, **options):
        try:
            market = 'nasdaq'
            stock_id_file =  os.path.join(APP_DIR, 'static', 'crawler', 'json', f'{market}_stock_ids.json')

            fin_cols = set()
            balancesheet_cols = set()
            cashflow_cols = set()

            with open(stock_id_file) as File:
                stock_ids = list(json.load(File))
            for stock_id in stock_ids:
                stock = yf.Ticker(stock_id)

                fin = stock.quarterly_financials
                fin = fin.transpose()
                cur_fin_cols = set(fin.columns)
                fin_cols = fin_cols.union(cur_fin_cols)
                print(f'current stock: {stock_id},total fin cols: {len(fin_cols)}')

                balancesheet = stock.quarterly_balancesheet
                balancesheet = balancesheet.transpose()
                cur_balancesheet_cols = set(balancesheet.columns)
                balancesheet_cols = balancesheet_cols.union(cur_balancesheet_cols)
                print(f'current stock: {stock_id},total balancesheet cols: {len(balancesheet_cols)}')

                cashflow = stock.quarterly_cashflow
                cashflow = cashflow.transpose()
                cur_cashflow_cols = set(cashflow.columns)
                cashflow_cols = cashflow_cols.union(cur_cashflow_cols)
                print(f'current stock: {stock_id},total cashflow cols: {len(cashflow_cols)}')

            #save to json

            fin_cols_dict = {}
            balancesheet_cols_dict = {}
            cashflow_cols_dict = {}
            for col in fin_cols:
                if col in self.abbr_dict:
                    fin_cols_dict[col] = self.abbr_dict[col]
                else:
                    fin_cols_dict[col] = col
            for col in balancesheet_cols:
                if col in self.abbr_dict:
                    balancesheet_cols_dict[col] = self.abbr_dict[col]
                else:
                    balancesheet_cols_dict[col] = col
            for col in cashflow_cols:
                if col in self.abbr_dict:
                    cashflow_cols_dict[col] = self.abbr_dict[col]
                else:
                    cashflow_cols_dict[col] = col
            output = {
                'fin_cols': fin_cols_dict,
                'balancesheet_cols': balancesheet_cols_dict,
                'cashflow_cols': cashflow_cols_dict
            }
            output_file = os.path.join(APP_DIR, 'static', 'crawler', 'json', f'{market}_possible_fin_fields.json')
            with open(output_file, 'w') as File:
                json.dump(output, File, indent=4)


            return 
        except Exception as e:
            print(f"Error during stock update: {e}, traceback: {traceback.format_exc()}")

    