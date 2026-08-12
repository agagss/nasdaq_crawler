import yfinance as yf

stock = yf.Ticker('600007.SS')
print(stock.info)