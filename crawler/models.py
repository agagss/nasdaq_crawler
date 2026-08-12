from django.db import models
import json
import os

'''
# macro financial fields
IS_FIELDS = [
    "revenue", "cost-goods-sold", "gross-profit", "research-development-expenses", \
    "selling-general-administrative-expenses", "operating-expenses", "operating-income", \
    "total-non-operating-income-expense", "pre-tax-income", "total-provision-income-taxes", \
    "income-after-taxes", "income-from-continuous-operations", "net-income", "ebitda", \
    "ebit", "basic-shares-outstanding", "shares-outstanding", "eps-basic-net-earnings-per-share", \
    "eps-earnings-per-share-diluted"
]

BS_FIELDS = [
    "cash-on-hand", "receivables-total", "inventory", "other-current-assets", "total-current-assets", \
    "net-property-plant-equipment", "long-term-investments", "goodwill-intangible-assets-total", \
    "other-long-term-assets", "total-long-term-assets", "total-assets", "total-current-liabilities", \
    "long-term-debt", "other-non-current-liabilities", "total-long-term-liabilities", "total-liabilities", \
    "common-stock-net", "retained-earnings-accumulated-deficit", "comprehensive-income", \
    "total-share-holder-equity", "total-liabilities-share-holders-equity"
]

CF_FIELDS = [
    "net-income-loss", "total-depreciation-amortization-cash-flow", "other-non-cash-items", \
    "total-non-cash-items", "change-in-accounts-receivable", "change-in-inventories", \
    "change-in-accounts-payable", "change-in-assets-liabilities", "cash-flow-from-operating-activities", \
    "net-change-in-property-plant-equipment", "net-change-in-intangible-assets", "net-acquisitions-divestitures", \
    "net-change-in-short-term-investments", "net-change-in-long-term-investments", \
    "net-change-in-investments-total", "investing-activities-other", "cash-flow-from-investing-activities", \
    "net-long-term-debt", "net-current-debt", "debt-issuance-retirement-net-total", \
    "net-common-equity-issued-repurchased", "net-total-equity-issued-repurchased", \
    "total-common-preferred-stock-dividends-paid", "financial-activities-other", \
    "cash-flow-from-financial-activities", "net-cash-flow", "stock-based-compensation", \
    "common-stock-dividends-paid"
]

FR_FIELDS = [
    "current-ratio", "long-term-debt-capital", "debt-equity-ratio", "gross-margin", "operating-margin", \
    "ebit-margin", "ebitda-margin", "pre-tax-profit-margin", "net-profit-margin", "asset-turnover", \
    "inventory-turnover", "receiveable-turnover", "days-sales-in-receivables", "roe", \
    "return-on-tangible-equity", "roa", "roi", "book-value-per-share", "operating-cash-flow-per-share", \
    "free-cash-flow-per-share"
]

FIELDS_TO_STATEMENTS = {}
for field in IS_FIELDS:
    FIELDS_TO_STATEMENTS[field] = "income-statement"
for field in BS_FIELDS:
    FIELDS_TO_STATEMENTS[field] = "balance-sheet"
for field in CF_FIELDS:
    FIELDS_TO_STATEMENTS[field] = "cash-flow-statement"
for field in FR_FIELDS:
    FIELDS_TO_STATEMENTS[field] = "financial-ratios"
'''


APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#nasdaq financial fields
NASDAQ_FIN_FIELDS_JSON = f'{APP_DIR}/crawler/static/crawler/json/nasdaq_possible_fin_fields.json'

NASDAQ_OPTION_FEATURES = ["expiration", "option_type", "contract_symbol", "strike",
            "last_TradeDate", "last_Price", "bid", "ask", "change",
            "percent_Change", "volume", "openInterest", "implied_Volatility",
            "in_the_Money", "contract_size", "currency"]

with open(NASDAQ_FIN_FIELDS_JSON) as f:
    json_data = json.load(f)
    NASDAQ_FIN_FIELDS = json_data['fin_cols'].keys()
    NASDAQ_BALANCE_SHEET_FIELDS = json_data['balancesheet_cols'].keys()
    NASDAQ_CASHFLOW_FIELDS = json_data['cashflow_cols'].keys()

CALL = "call"
PUT = "put"
OPTION_TYPE_CHOICES = [
    (CALL, "Call"),
    (PUT, "Put"),
]

class Option(models.Model):
    option_name = models.CharField(max_length=20, primary_key=True)
    option_type = models.CharField(max_length=10)
    call_or_put = models.BooleanField()#1 for call, 0 for put
    newest_price = models.FloatField(null=True)
    price_change_ratio = models.FloatField(null=True)
    price_change = models.FloatField(null=True)
    volume = models.IntegerField(null=True)
    open_interest = models.IntegerField(null=True)
    strike_price = models.FloatField()
    expiration_date = models.DateField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.option_type
    

class NasdaqOption(models.Model):
    id = models.AutoField(primary_key=True)
    stock_id = models.CharField(max_length=10, null=False)
    updated_at = models.DateTimeField(auto_now=True)

    expiration = models.DateField()
    option_type = models.CharField(max_length=4, choices=OPTION_TYPE_CHOICES)
    contract_symbol = models.CharField(max_length=64, unique=True, db_index=True)
    strike = models.DecimalField(max_digits=12, decimal_places=4)

    last_trade_date = models.DateField(null=True, blank=True)
    last_price = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    bid = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    ask = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    change = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    percent_change = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    volume = models.BigIntegerField(null=True, blank=True)
    open_interest = models.BigIntegerField(null=True, blank=True)
    implied_volatility = models.DecimalField(max_digits=8, decimal_places=6, null=True, blank=True)

    in_the_money = models.BooleanField(default=False)
    contract_size = models.CharField(max_length=32, default="REGULAR")
    currency = models.CharField(max_length=8, default="USD")
        
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['stock_id', 'expiration','option_type', 'strike'],
                name='%(class)s_unique_stock_id_expiration_option_type_strike'
            )
        ]
        db_table = 'nasdaq_option'


#base kline
class StockKline(models.Model):
    id = models.AutoField(primary_key=True)
    stock_id = models.CharField(max_length=10, null=False)
    date = models.DateField(null=False)
    open = models.DecimalField(max_digits=10, decimal_places=2)
    close = models.DecimalField(max_digits=10, decimal_places=2)
    highest = models.DecimalField(max_digits=10, decimal_places=2)
    lowest = models.DecimalField(max_digits=10, decimal_places=2)
    volume = models.BigIntegerField()
    shares = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    turnover = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    price_fluctuation = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    price_change_rate = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    price_change = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    turnover_ratio = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    dividends = models.DecimalField(max_digits=8, decimal_places=4, null=True)
    stock_splits = models.DecimalField(max_digits=8, decimal_places=4, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True # This tells Django: don’t create a table for this model
        constraints = [
            models.UniqueConstraint(
                fields=['stock_id', 'date'],
                name='%(class)s_unique_stock_id_date'
            )
        ]

    def __str__(self):
        return f"{self.stock_id} - {self.date}"


#base static
class StockStatic(models.Model):
    stock_id = models.CharField(max_length=10, null=False, primary_key=True)
    stock_name = models.CharField(max_length=127)
    industry = models.CharField(max_length=63)
    sector = models.CharField(max_length=63)
    long_business_summary = models.TextField()
    currency = models.CharField(max_length=10)
    market = models.CharField(max_length=20)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

#base fin
class StockFin(models.Model):
    id = models.AutoField(primary_key=True)
    stock_id = models.CharField(max_length=10, null=False)
    date = models.DateField(null=False)
    updated_at = models.DateTimeField(auto_now=True)
    
    for field in NASDAQ_FIN_FIELDS:
        vars()[field.lower().replace(' ', '_')] = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    for field in NASDAQ_CASHFLOW_FIELDS:
        vars()[field.lower().replace(' ', '_')] = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    for field in NASDAQ_BALANCE_SHEET_FIELDS:
        vars()[field.lower().replace(' ', '_')] = models.DecimalField(max_digits=20, decimal_places=2, null=True)

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(
                fields=['stock_id', 'date'],
                name='%(class)s_fin_unique_stock_id_date'
            )
        ]


# ---cn option---
class CnOption(Option):
    class Meta:
        db_table = 'cn_option'

# ---SSE---
class SSEStockKline(StockKline):
    class Meta:
        db_table = 'sse_stock_kline'

class SSEStockStatic(StockStatic):
    class Meta:
        db_table = 'sse_stock_static' 

class SSEStockFin(StockFin):
    class Meta:
        db_table = 'sse_stock_fin' 

class SSEYearlyFin(StockFin):
    class Meta:
        db_table = 'sse_yearly_fin'



# ---SZSE---
class SZSEStockKline(StockKline):
    class Meta:
        db_table = 'szse_stock_kline'

class SZSEStockStatic(StockStatic):
    class Meta:
        db_table = 'szse_stock_static'

class SZSEStockFin(StockFin):
    class Meta:
        db_table = 'szse_stock_fin' 

class SZSEYearlyFin(StockFin):
    class Meta:
        db_table = 'szse_yearly_fin'


# ---NASDAQ---
class NasdaqKline(StockKline):
    class Meta:
        db_table = 'nasdaq_kline'

class NasdaqStatic(StockStatic):
    class Meta:
        db_table = 'nasdaq_static'

class NasdaqFin(StockFin):
    class Meta:
        db_table = 'nasdaq_fin'

class NasdaqYearlyFin(StockFin):
    class Meta:
        db_table = 'nasdaq_yearly_fin'
