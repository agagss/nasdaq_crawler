from django.urls import path
from . import views

urlpatterns = [
    path('', views.main_page, name='mainpage'),
    path('nasdaq_option', views.NasdaqOptionView.as_view(), name='nasdaq_option'),
    path('ajax/nasdaq_option', views.NasdaqOptionAjaxView.as_view(), name='nasdaq_option_ajax'),
    path('ajax/nasdaq_option/arbitrage_status', views.NasdaqArbitrageStatusView.as_view(), name='nasdaq_option_arbitrage_status_ajax'),

    path('nasdaq_stock', views.NasdaqStockPageView.as_view(), name='nasdaq_stock'),
    path('ajax/nasdaq_stock', views.NasdaqStockPageView.as_view(), name='nasdaq_stock_ajax'),

    path('nasdaq_stock/plot_kline', views.NasdaqKlineView.as_view(), name='plot_nasdaq_kline'),
    path('ajax/nasdaq_stock/plot_kline', views.NasdaqKlineAjaxView.as_view(), name='plot_nasdaq_kline_ajax'),

    path('nasdaq_industry', views.NasdaqIndustryView.as_view(), name='nasdaq_industry'),
]