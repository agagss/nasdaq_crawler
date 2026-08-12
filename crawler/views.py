from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib import messages
from django.http import JsonResponse
from django.views import View
from django.http import (
    JsonResponse,
    HttpResponseBadRequest,
    HttpResponse,
)
from django.core.cache import cache

from .utils.option import *
from .utils.stock import *
from .utils.utils import *
from .models import *
from .forms import *

from datetime import date, datetime
import os
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from functools import partial

BASE_DATE = date(1990, 1, 1)
#parent directory name as app name
APP_NAME = 'crawler'

#------
#main page
#------
def main_page(request):
    return render(request, f"{APP_NAME}/mainpage.html")

class MainPage(View):
    def get(self, request):
        return render(request)
#------
#option page
class NasdaqOptionView(View):

    template_name = f"{APP_NAME}/option.html"

    def get(self, request):
        arbitrage_form = ArbitrageForm()
        context = {
            "arbitrage_form": arbitrage_form
        }
        return render(request, self.template_name, context)

    def post(self, request):
        pass

class NasdaqOptionAjaxView(View):

    def get(self, request):

        stock_id = request.GET.get('stock_id')
        if not stock_id:
            return JsonResponse([], safe=False)

        dates = (
            NasdaqOption.objects
            .filter(stock_id=stock_id)
            .values_list('expiration', flat=True)
            .distinct()
            .order_by('expiration')
        )

        results = [{"id": str(date), "text": str(date)} for date in dates]
        return JsonResponse(results, safe=False)

    def post(self, request):
        try:
            btn_id = request.POST.get('button-id')
        except Exception:
            return JsonResponse({
                "status": "error",
                "message": "unknown button clicked"
            }, status=500)

        if btn_id == 'find-arbitrage':
            arbitrage_form = ArbitrageForm(request.POST)
            if arbitrage_form.is_valid():
                stock_id = arbitrage_form.cleaned_data['stock_id']
                expiration_date = arbitrage_form.cleaned_data['expiration']
                total_position = arbitrage_form.cleaned_data['total_position']

                update_one_stock(stock_id=stock_id, market='nasdaq', model_type=['option'], force_update=True)
                arbitrage = find_call_butterfly_arbitrage(stock_id, expiration_date, total_position)
                message = format_arbitrage_result(arbitrage)

                return JsonResponse({'status': 'success', 'message': message})
            else:
                return JsonResponse({
                    'status': 'error',
                    'message': 'Form data is invalid',
                    'errors': arbitrage_form.errors
                })

        elif btn_id == 'find-arbitrage-full':
            # if a search is already in progress, return the current status, dont start a new one
            existing = cache.get("arbitrage_full_status")
            if existing and existing.get("status") == "processing":
                started_at = existing.get("started_at", 0)
                if time.time() - started_at < 300:  # treat as stale after 5 min of no progress
                    return JsonResponse(existing)
            
            try:
                total_position = int(request.POST.get('total_position', 100))
            except (TypeError, ValueError):
                return JsonResponse({"status": "error", "message": "need to input total position"}, status=400)

            stock_ids = list(NasdaqOption.objects.values_list('stock_id', flat=True).distinct())
            total = len(stock_ids)

            cache.set("arbitrage_full_status", {
                "status": "processing",
                "current": None,
                "done": 0,
                "total": total,
            }, timeout=600)

            threading.Thread(
                target=self._run_full_arbitrage_search,
                args=(stock_ids, total_position),
                daemon=True
            ).start()

            return JsonResponse({"status": "processing", "total": total})

    def _run_full_arbitrage_search(self, stock_ids, total_position):
        done_lock = threading.Lock()
        done_count = 0

        def worker(stock_id, stop_event):
            nonlocal done_count

            # mark this stock_id as "currently processing"
            current_status = cache.get("arbitrage_full_status", {})
            current_status.update({"current": stock_id})
            cache.set("arbitrage_full_status", current_status, timeout=600)

            update_one_stock(stock_id=stock_id, market='nasdaq', model_type=['option'], force_update=True)

            expirations = list(
                NasdaqOption.objects
                .filter(stock_id=stock_id)
                .values_list('expiration', flat=True)
                .distinct()
                .order_by('expiration')
            )

            result = None
            for expiration_date in expirations:
                if stop_event.is_set():
                    result = None
                    break

                cur_arbitrage = find_call_butterfly_arbitrage(stock_id, expiration_date, total_position)
                if not all(v is None for v in cur_arbitrage.values()):
                    message = format_arbitrage_result(cur_arbitrage)
                    result = StopSignal(message)
                    break

            # increment progress regardless of outcome for this stock
            with done_lock:
                done_count += 1
                progress_status = cache.get("arbitrage_full_status", {})
                progress_status.update({"done": done_count})
                cache.set("arbitrage_full_status", progress_status, timeout=600)

            return result

        try:
            wrapper = MultiThreadWrapper(f=worker, input_list=stock_ids, max_threads=8, one_stop_all=True)
            result = wrapper.run()

            final = {"status": "success", "done": done_count, "total": len(stock_ids)}
            final["message"] = result if result is not None else "no arbitrage found at all"
            cache.set("arbitrage_full_status", final, timeout=600)

        except Exception:
            cache.set("arbitrage_full_status", {
                "status": "error",
                "message": "internal error occurred while searching for arbitrage"
            }, timeout=600)

            wrapper = MultiThreadWrapper(f=worker, input_list=stock_ids, max_threads=8, one_stop_all=True)
            result = wrapper.run()

            if result is not None:
                cache.set("arbitrage_full_status", {"status": "success", "message": result}, timeout=600)
            else:
                cache.set("arbitrage_full_status", {"status": "success", "message": "no arbitrage found at all"}, timeout=600)

        except Exception:
            cache.set("arbitrage_full_status", {
                "status": "error",
                "message": "internal error occurred while searching for arbitrage"
            }, timeout=600)



class NasdaqArbitrageStatusView(View):
    def get(self, request):
        status = cache.get("arbitrage_full_status", {"status": "unknown"})

        # clear the cache if the search is done or errored
        if status.get("status") in ("success", "error"):
            cache.delete("arbitrage_full_status")
        return JsonResponse(status)



#------
# stock page
#------
class BaseStockPageView(View):
    kline_form_class           = None
    static_model              = None
    template_name        = None
    url_name             = None
    update_fn            = None

    # ── Request type helpers ──────────────────────────────────────

    def _is_ajax(self, request):
        return (
            request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        )

    # ── GET ──────────────────────────────────────────────────────

    def get(self, request):
        return render(request, self.template_name, {
            'kline_form': self._make_form(),
        })

    # ── POST — routes to AJAX or normal handler ───────────────────

    def post(self, request):
        btn_id = request.POST.get('button-id')

        # AJAX actions
        ajax_handlers = {
            'update-stock': self._ajax_update,
        }

        # Normal form actions
        form_handlers = {
            'plot-kline': self._handle_plot,
        }
        #print(self._is_ajax(request))
        if self._is_ajax(request):
            if btn_id == 'update-stock':
                return self._ajax_update(request)

            else:
                return JsonResponse({
                    'status': 'error',
                    'message': f'Unknown AJAX action: {btn_id}',
                }, status=400)

        else:
            handler = form_handlers.get(btn_id)
            if handler is None:
                messages.error(request, f'Unknown action: {btn_id}')
                return redirect(self.url_name)
            return handler(request)

    # ── Normal handlers ───────────────────────────────────────────

    def _handle_plot(self, request):
        form = self._make_form(data=request.POST)

        if not form.is_valid():
            messages.error(request, 'Please correct the errors below.')
            return render(request, self.template_name, {'kline_form': form})

        stock_id = form.cleaned_data['stock_id']
        start_date = form.cleaned_data['start_date']
        end_date   = form.cleaned_data['end_date']

        url = (
            reverse(self.url_name)
            + "/plot_kline"
            + f"?stock_id={stock_id}&start_date={start_date}&end_date={end_date}"
        )
        return redirect(url)

    # ── AJAX handlers ─────────────────────────────────────────────
     
    def _ajax_update(self, request):
        if self.update_fn is None:
            return JsonResponse({
                'status':  'error',
                'message': 'No update function configured.',
            }, status=501)

        try:
            form = self._make_form(data=request.POST)
            stock_id = form.data.get('stock_id')

            self.update_fn(stock_id=stock_id)
            return JsonResponse({
                'status':  'success',
                'message': f'stock {stock_id} updated successfully.',
            })

        except Exception as e:
            return JsonResponse({
                'status':  'error',
                'message': f'failed to update stock {stock_id}' if stock_id 
                            else 'you forget to select which stock to update',
            }, status=500)

    # ── Helpers ───────────────────────────────────────────────────

    def _make_form(self, data=None):
        return self.kline_form_class(
            data=data,
            model=self.static_model,
        )
    


class CnStockPageView(BaseStockPageView):
    kline_form_class    = EastmoneyKlineForm
    static_model       = SSEStockStatic
    template_name = f'{APP_NAME}/cn_stock.html'
    url_name      = 'cn_stock'
    update_fn     = partial(update_one_stock, market='sse', force_update = False, model_type=['kline'])
    #update_fn     = partial(update_stock_table, market='sse', force_update = False)



class NasdaqStockPageView(BaseStockPageView):
    kline_form_class    = NasdaqKlineForm
    static_model       = NasdaqStatic
    template_name = f'{APP_NAME}/nasdaq_stock.html'
    url_name      = 'nasdaq_stock'
    update_fn     = partial(update_one_stock, market='nasdaq', model_type=['kline'], force_update =True)
    #update_fn     = partial(update_stock_table, market='nasdaq', force_update = False)



class BaseKlineView(View):
    """
    Inherit this and set class attributes — no logic needed in subclasses.
    """
    fin_model           = None         # required: your Django model with finical data
    static_model         = None        # required: your Django model with stock_id, stock_name
    kline_model         = None        # required: your Django model with stock_id, date, open, high, low, close fields
    template_name = None        # required: e.g. 'myapp/kline.html'
    kline_form_class    = None        # required: your form class
    url_name      = None        # required: name of this view in urls.py


    # ── Helpers ──────────────────────────────────────────────────
    def _is_ajax(self, request):
        return (
            request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        )
    
    def _make_form(self, data=None, initial=None):
        return self.kline_form_class(
            data=data,
            initial=initial,
            model=self.static_model,
        )

    def _parse_dates(self, start, end ,stock_id):

        if start:
            start = datetime.strptime(start, "%Y-%m-%d").date()
        else:
            first_record = self.kline_model.objects.filter(**{
                'stock_id': stock_id
            }).order_by('date').first()
            start = getattr(first_record, ['date']) if first_record else BASE_DATE

        end = datetime.strptime(end, "%Y-%m-%d").date() if end else date.today()

        return start, end

    import pandas as pd

    def _build_kline_trace(self, stock_id, start_date, end_date, scale='daily'):

        qs = self.kline_model.objects.filter(**{
            'stock_id':         stock_id,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values(
            'date', 'open', 'highest', 'lowest', 'close'
        )

        rows = list(qs)
        if not rows:
            return None

        df = pd.DataFrame(rows)
        '''
        df = df.rename(columns={
            f['date']:  'date',
            f['open']:  'open',
            f['high']:  'high',
            f['low']:   'low',
            f['close']: 'close',
        })
        '''
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')

        freq_map = {
            'daily':   None,   # no resampling needed
            'weekly':  'W',
            'monthly': 'ME',
            'yearly':  'YE',
        }
        freq = freq_map.get(scale)

        if freq:
            df = df.resample(freq).mean().dropna()

        return {
            'x':     df.index.strftime('%Y-%m-%d').tolist(),
            'open':  df['open'].tolist(),
            'high':  df['highest'].tolist(),
            'low':   df['lowest'].tolist(),
            'close': df['close'].tolist(),
            'type':  'candlestick',
        }


    def _build_turnover_trace(self, stock_id, start_date, end_date, scale='daily'):

        qs = self.kline_model.objects.filter(**{
            'stock_id':         stock_id,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values('date', 'turnover')

        rows = list(qs)
        if not rows:
            return None

        df = pd.DataFrame(rows)
        #df = df.rename(columns={f['date']: 'date', f['turnover']: 'turnover'})
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')

        freq_map = {'daily': None, 'weekly': 'W', 'monthly': 'ME', 'yearly': 'YE'}
        freq = freq_map.get(scale)

        if freq:
            df = df.resample(freq).mean().dropna()

        return {
            'x':        df.index.strftime('%Y-%m-%d').tolist(),
            'turnover': df['turnover'].tolist(),
        }



    def _build_kline_fig_json(self, stock_id, start_date, end_date, scale):
        fig = make_subplots(
            rows=2, cols=1,
            row_heights=[0.75, 0.25],
            shared_xaxes=True,
            vertical_spacing=0.05,
            subplot_titles=("Price", "Turnover"),
        )

        trace = self._build_kline_trace(stock_id, start_date, end_date, scale=scale)

        if trace:
            trace_data = {k: v for k, v in trace.items() if k != 'type'}
            fig.add_trace(
                go.Candlestick(**trace_data, hoverinfo='x+y', name=stock_id),
                row=1, col=1
            )

            turnover_data = self._build_turnover_trace(stock_id, start_date, end_date, scale=scale)
            if turnover_data:
                fig.add_trace(
                    go.Bar(x=turnover_data['x'], y=turnover_data['turnover'], name='Turnover'),
                    row=2, col=1
                )

        fig.update_layout(
            showlegend=True,
            hovermode='x',
        )

        fig.update_yaxes(title_text="Price", autorange=True, row=1, col=1)
        fig.update_xaxes(rangeslider=dict(visible=False), row=1, col=1)
        fig.update_yaxes(title_text="Turnover", autorange=True, row=2, col=1)
        fig.update_xaxes(title_text="Date", rangeslider=dict(visible=False), row=2, col=1)

        return fig.to_json()


    def _build_tsn_component_json(self, series, period):
        if period is None:
            return None, None, None

        trend_s, seasonal_s, noise_s = decompose_tsn(series, period)

        def make_component_fig(series, name):
            x = [d.strftime('%Y-%m-%d') for d in series.index]
            y = series.values.tolist()

            fig = go.Figure()
            fig.add_trace(go.Scatter(x=x, y=y, mode='lines', name=name))
            fig = apply_plotly_background(fig, cell_opacity=0.85)
            fig.update_layout(
                title=f'{name} (period={period})',
                xaxis=dict(tickformat='%Y-%m-%d'),
                xaxis_title='Date',
                yaxis_title=name,
                margin=dict(l=40, r=20, t=50, b=40),
            )
            return fig.to_json()

        trend_fig_json = make_component_fig(trend_s, 'Trend')
        seasonal_fig_json = make_component_fig(seasonal_s, 'Seasonal')
        noise_fig_json = make_component_fig(noise_s, 'Noise')

        return trend_fig_json, seasonal_fig_json, noise_fig_json

    def _build_industry_heatmap_json(self, df, industry, start_date, end_date):
        if df is None or df.empty:
            return None

        df = df[['stock_id', 'close', 'date']].copy()
        df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
        df = df.sort_values(['stock_id', 'date'])

        df['norm_return'] = df.groupby('stock_id')['close'].transform(
            lambda s: (s - s.iloc[0]) / s.iloc[0]
        )

        pivot = df.pivot(index='stock_id', columns='date', values='norm_return')

        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=pivot.columns,
            y=pivot.index,
            colorscale='RdYlGn',
            zmid=0,
            colorbar=dict(title='Return'),
        ))

        fig.update_layout(
            title=f'Price Change Heatmap in Industry:<br>{industry}',
            xaxis=dict(tickformat='%Y-%m-%d'),
            xaxis_title='Date',
            yaxis_title='Stock ID',
        )

        return fig.to_json()

    def _build_fin_json(self, df, start_date, end_date, field='total_revenue'):

        if df is None or df.empty:
            return None

        df = df[['stock_id', 'date', field]].copy()
        df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
        df = df.sort_values(['stock_id', 'date'])

        fig = go.Figure()

        for sid, sub in df.groupby('stock_id'):
            fig.add_trace(go.Scatter(
                x=sub['date'],
                y=sub[field],
                mode='lines+markers',
                name=str(sid),
                marker=dict(size=20)
            ))

        fig.update_layout(
            title=f'{field} by Stock',
            xaxis=dict(tickformat='%Y-%m-%d'),
            xaxis_title='Date',
            yaxis_title=field,
        )

        return fig.to_json()



    # ── GET ──────────────────────────────────────────────────────

    def get(self, request):
        stock_id   = request.GET.get('stock_id')
        start_date = request.GET.get('start_date')
        end_date   = request.GET.get('end_date')
        scale      = request.GET.get('scale', 'daily')

        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)

        # AJAX request (scale dropdown change) → return JSON only
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            fig_json = self._build_kline_fig_json(stock_id, start_date, end_date, scale=scale)
            return JsonResponse({'fig_json': fig_json})

        # normal page load → render full template
        initial_form_input = {
            'stock_id':   stock_id,
            'start_date': start_date,
            'end_date':   end_date,
        }

        return render(request, self.template_name, {
            'kline_form': self._make_form(initial=initial_form_input),
            'fig_json':   self._build_kline_fig_json(stock_id, start_date, end_date, scale=scale),
        })

    # ── POST ─────────────────────────────────────────────────────

    def post(self, request):
        btn_id = request.POST.get('button-id')

        if self._is_ajax(request):
            ajax_handlers = {
                'add-kline':            self._handle_add,
                'analyze-kline':        self._handle_analyze,
                'get-fin-fields':       self._handle_plot_fin

            }
            handler = ajax_handlers.get(btn_id)
            if handler is None:
                return JsonResponse({'status': 'error', 'message': f'Unknown AJAX action: {btn_id}'}, status=400)
            return handler(request)

        else:
            form_handlers = {
                'plot-kline': self._handle_plot,
            }
            handler = form_handlers.get(btn_id)
            if handler is None:
                return HttpResponseBadRequest(f'Unknown action: {btn_id}')
            return handler(request)

    # ── ajax handlers ─────────────────────────────────────────────
    def _handle_plot(self, request):
        stock_id = request.POST.get('stock_id')
        start_date = request.POST.get('start_date')
        end_date   = request.POST.get('end_date')
        if not stock_id:
            return HttpResponseBadRequest('Missing stock ID')
        url = reverse(self.url_name) + f"?stock_id={stock_id}&start_date={start_date}&end_date={end_date}"
        return redirect(url)



    def _handle_add(self, request):
        stock_id             = request.GET.get('stock_id')
        start_date, end_date = request.GET.get('start_date'), request.GET.get('end_date')
        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)
        trace                = self._build_kline_trace(stock_id, start_date, end_date)
        if trace is None:
            return None
        return JsonResponse(trace)

    

    def _handle_plot_fin(self, request):
        stock_id = request.POST.get('stock_id')
        field = request.POST.get('field')

        qs = self.fin_model.objects.filter(stock_id=stock_id, **{f'{field}__isnull': False}).order_by('date')
        dates = list(qs.values_list('date', flat=True))
        values = list(qs.values_list(field, flat=True))

        fig_json = plot_time_series(dates, values, title=field, x_label='Date', y_label=field)
        return JsonResponse({'status': 'success', 'fig_json': fig_json})


    def _handle_analyze(self, request):
        stock_id             = request.POST.get('stock_id')
        start_date, end_date = request.POST.get('start_date'), request.POST.get('end_date')
        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)

        industry = (
            self.static_model.objects
            .filter(stock_id=stock_id)
            .values_list('industry', flat=True)
            .first()
        )
        
        stocks_in_industry = list(
            self.static_model.objects
            .filter(industry=industry)
            .values_list('stock_id', flat=True)
        )
  

        industry_kline_qs = self.kline_model.objects.filter(**{
                                    'stock_id' + '__in': stocks_in_industry,
                                    'date' + '__range': [start_date, end_date],
                                }).order_by('date').values()
        
        industry_fin_qs = self.fin_model.objects.filter(**{
                                            'stock_id' + '__in': stocks_in_industry,
                                            'date' + '__range': [start_date, end_date],
                                        }).values()
        
        industry_kline_df = pd.DataFrame.from_records(industry_kline_qs)
        kline_df          = industry_kline_df[industry_kline_df['stock_id'] == stock_id]

        industry_fin_df = pd.DataFrame.from_records(industry_fin_qs)
        if not industry_fin_df.empty:
            fin_df          = industry_fin_df[industry_fin_df['stock_id'] == stock_id]
        else:
            industry_fin_df = pd.DataFrame(columns=[f.name for f in self.fin_model._meta.get_fields() if f.concrete])
            fin_df = pd.DataFrame(columns=[f.name for f in self.fin_model._meta.get_fields() if f.concrete])

        kline_df.set_index(['date'], inplace=True)
        close_prices = kline_df['close']
        close_prices = pd.Series(close_prices, dtype=float)


        if kline_df.empty:
            return JsonResponse({'status': 'error', 'message': 'No data found for analysis.'}, status=404)

        is_stationary, stationarity_text = stationary_test(close_prices)
        season_period, snr, season_fig_json = detect_season_fft(close_prices)

        if season_period is None:
            # snr holds the failure-reason message in this case, not a number
            season_text = f"No significant seasonality detected. Reason: SNR: {snr}"
        else:
            season_text = f"Best period: {season_period}, SNR: {snr:.2f}"

        analysis_result = {
            'stock_id': stock_id,
            'date': f'{start_date} --- {end_date}',
            'is_stationary': is_stationary,
            'stationarity info': stationarity_text,
            'seasonality info': season_text,
        }
        analysis_result_text = "\n".join(f"{k}:: {v}" for k, v in analysis_result.items())

        trend_fig_json, seasonal_fig_json, noise_fig_json = self._build_tsn_component_json(close_prices, season_period)

        industry_heatmap_fig_json = self._build_industry_heatmap_json(industry_kline_df, industry, start_date, end_date)

        excluded_fin_fields = {'id', 'stock_id', 'date', 'updated_at'}
        candidate_fields = {
            f.name for f in self.fin_model._meta.get_fields()
            if f.concrete and f.name not in excluded_fin_fields
        } 

        fin_figs_json = {}
        for field_name in candidate_fields:
            if fin_df[field_name].notna().any():
                fin_figs_json[field_name] = self._build_fin_json(
                    fin_df, start_date, end_date, field_name
                )

        return JsonResponse({
            'status': 'success',
            'message': analysis_result_text,
            'found': season_period is not None,
            'period': season_period,
            'close_prices': close_prices.tolist(),
            'decompose_figs': {
                            'trend': trend_fig_json,
                            'seasonal': seasonal_fig_json,
                            'noise': noise_fig_json,
                        },
            'industry_heatmap_fig': industry_heatmap_fig_json,
            'fin_figs': fin_figs_json
        })



class BaseKlineView(View):
    fin_model        = None   # required
    static_model     = None   # required
    kline_model      = None   # required
    template_name    = None   # required: e.g. 'myapp/kline.html'
    kline_form_class = None   # required
    url_name         = None   # required: name of THIS view in urls.py

    # ── helpers ──────────────────────────────────────────────
    def _make_form(self, data=None, initial=None):
        return self.kline_form_class(
            data=data,
            initial=initial,
            model=self.static_model,
        )

    def _parse_dates(self, start, end, stock_id):
        if start:
            start = datetime.strptime(start, "%Y-%m-%d").date()
        else:
            first_record = self.kline_model.objects.filter(**{
                'stock_id': stock_id
            }).order_by('date').first()
            start = getattr(first_record, ['date']) if first_record else BASE_DATE

        end = datetime.strptime(end, "%Y-%m-%d").date() if end else date.today()

        return start, end

    def _build_kline_trace(self, stock_id, start_date, end_date, scale='daily'):
        qs = self.kline_model.objects.filter(**{
            'stock_id':         stock_id,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values(
            'date', 'open', 'highest', 'lowest', 'close'
        )

        rows = list(qs)
        if not rows:
            return None

        df = pd.DataFrame(rows)
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')

        freq_map = {'daily': None, 'weekly': 'W', 'monthly': 'ME', 'yearly': 'YE'}
        freq = freq_map.get(scale)
        if freq:
            df = df.resample(freq).mean().dropna()

        return {
            'x':     df.index.strftime('%Y-%m-%d').tolist(),
            'open':  df['open'].tolist(),
            'high':  df['highest'].tolist(),
            'low':   df['lowest'].tolist(),
            'close': df['close'].tolist(),
            'type':  'candlestick',
        }

    def _build_turnover_trace(self, stock_id, start_date, end_date, scale='daily'):
        qs = self.kline_model.objects.filter(**{
            'stock_id':         stock_id,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values('date', 'turnover')

        rows = list(qs)
        if not rows:
            return None

        df = pd.DataFrame(rows)
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')

        freq_map = {'daily': None, 'weekly': 'W', 'monthly': 'ME', 'yearly': 'YE'}
        freq = freq_map.get(scale)
        if freq:
            df = df.resample(freq).mean().dropna()

        return {
            'x':        df.index.strftime('%Y-%m-%d').tolist(),
            'turnover': df['turnover'].tolist(),
        }

    def _build_kline_fig_json(self, stock_id, start_date, end_date, scale):
        fig = make_subplots(
            rows=2, cols=1,
            row_heights=[0.75, 0.25],
            shared_xaxes=True,
            vertical_spacing=0.05,
            subplot_titles=("Price", "Turnover"),
        )

        trace = self._build_kline_trace(stock_id, start_date, end_date, scale=scale)

        if trace:
            trace_data = {k: v for k, v in trace.items() if k != 'type'}
            fig.add_trace(
                go.Candlestick(**trace_data, hoverinfo='x+y', name=stock_id),
                row=1, col=1
            )

            turnover_data = self._build_turnover_trace(stock_id, start_date, end_date, scale=scale)
            if turnover_data:
                fig.add_trace(
                    go.Bar(x=turnover_data['x'], y=turnover_data['turnover'], name='Turnover'),
                    row=2, col=1
                )

        fig.update_layout(showlegend=True, hovermode='x')
        fig.update_yaxes(title_text="Price", autorange=True, row=1, col=1)
        fig.update_xaxes(rangeslider=dict(visible=False), row=1, col=1)
        fig.update_yaxes(title_text="Turnover", autorange=True, row=2, col=1)
        fig.update_xaxes(title_text="Date", rangeslider=dict(visible=False), row=2, col=1)

        return fig.to_json()

    # ── GET ──────────────────────────────────────────────────
    def get(self, request):
        stock_id   = request.GET.get('stock_id')
        start_date = request.GET.get('start_date')
        end_date   = request.GET.get('end_date')
        scale      = request.GET.get('scale', 'daily')

        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)

        # AJAX request (scale dropdown change) → return JSON only
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            fig_json = self._build_kline_fig_json(stock_id, start_date, end_date, scale=scale)
            return JsonResponse({'fig_json': fig_json})

        # normal page load → render full template
        initial_form_input = {
            'stock_id':   stock_id,
            'start_date': start_date,
            'end_date':   end_date,
        }

        return render(request, self.template_name, {
            'kline_form': self._make_form(initial=initial_form_input),
            'fig_json':   self._build_kline_fig_json(stock_id, start_date, end_date, scale=scale),
        })

    # ── POST ─────────────────────────────────────────────────
    def post(self, request):
        btn_id = request.POST.get('button-id')

        form_handlers = {
            'plot-kline': self._handle_plot,
        }
        handler = form_handlers.get(btn_id)
        if handler is None:
            return HttpResponseBadRequest(f'Unknown action: {btn_id}')
        return handler(request)

    def _handle_plot(self, request):
        stock_id   = request.POST.get('stock_id')
        start_date = request.POST.get('start_date')
        end_date   = request.POST.get('end_date')
        if not stock_id:
            return HttpResponseBadRequest('Missing stock ID')
        url = reverse(self.url_name) + f"?stock_id={stock_id}&start_date={start_date}&end_date={end_date}"
        return redirect(url)




class BaseKlineAjaxView(View):
    fin_model    = None   # required
    static_model = None   # required
    kline_model  = None   # required

    # ── helpers ──────────────────────────────────────────────
    def _parse_dates(self, start, end, stock_id):
        if start:
            start = datetime.strptime(start, "%Y-%m-%d").date()
        else:
            first_record = self.kline_model.objects.filter(**{
                'stock_id': stock_id
            }).order_by('date').first()
            start = getattr(first_record, ['date']) if first_record else BASE_DATE

        end = datetime.strptime(end, "%Y-%m-%d").date() if end else date.today()

        return start, end

    def _build_kline_trace(self, stock_id, start_date, end_date, scale='daily'):
        qs = self.kline_model.objects.filter(**{
            'stock_id':         stock_id,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values(
            'date', 'open', 'highest', 'lowest', 'close'
        )

        rows = list(qs)
        if not rows:
            return None

        df = pd.DataFrame(rows)
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')

        freq_map = {'daily': None, 'weekly': 'W', 'monthly': 'ME', 'yearly': 'YE'}
        freq = freq_map.get(scale)
        if freq:
            df = df.resample(freq).mean().dropna()

        return {
            'x':     df.index.strftime('%Y-%m-%d').tolist(),
            'open':  df['open'].tolist(),
            'high':  df['highest'].tolist(),
            'low':   df['lowest'].tolist(),
            'close': df['close'].tolist(),
            'type':  'candlestick',
        }

    def _build_tsn_component_json(self, series, period):
        if period is None:
            return None, None, None

        trend_s, seasonal_s, noise_s = decompose_tsn(series, period)

        def make_component_fig(series, name):
            x = [d.strftime('%Y-%m-%d') for d in series.index]
            y = series.values.tolist()

            fig = go.Figure()
            fig.add_trace(go.Scatter(x=x, y=y, mode='lines', name=name))
            fig = apply_plotly_background(fig, cell_opacity=0.85)
            fig.update_layout(
                title=f'{name} (period={period})',
                xaxis=dict(tickformat='%Y-%m-%d'),
                xaxis_title='Date',
                yaxis_title=name,
                margin=dict(l=40, r=20, t=50, b=40),
            )
            return fig.to_json()

        return (
            make_component_fig(trend_s, 'Trend'),
            make_component_fig(seasonal_s, 'Seasonal'),
            make_component_fig(noise_s, 'Noise'),
        )

    def _build_industry_heatmap_json(self, df, industry, start_date, end_date):
        if df is None or df.empty:
            return None

        df = df[['stock_id', 'close', 'date']].copy()
        df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
        df = df.sort_values(['stock_id', 'date'])

        df['norm_return'] = df.groupby('stock_id')['close'].transform(
            lambda s: (s - s.iloc[0]) / s.iloc[0]
        )

        pivot = df.pivot(index='stock_id', columns='date', values='norm_return')

        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=pivot.columns,
            y=pivot.index,
            colorscale='RdYlGn',
            zmid=0,
            colorbar=dict(title='Return'),
        ))

        fig.update_layout(
            title=f'Price Change Heatmap in Industry:<br>{industry}',
            xaxis=dict(tickformat='%Y-%m-%d'),
            xaxis_title='Date',
            yaxis_title='Stock ID',
        )

        return fig.to_json()

    def _build_fin_json(self, df, start_date, end_date, field='total_revenue'):
        if df is None or df.empty:
            return None

        df = df[['stock_id', 'date', field]].copy()
        df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
        df = df.sort_values(['stock_id', 'date'])

        fig = go.Figure()
        for sid, sub in df.groupby('stock_id'):
            fig.add_trace(go.Scatter(
                x=sub['date'],
                y=sub[field],
                mode='lines+markers',
                name=str(sid),
                marker=dict(size=20)
            ))

        fig.update_layout(
            title=f'{field} by Stock',
            xaxis=dict(tickformat='%Y-%m-%d'),
            xaxis_title='Date',
            yaxis_title=field,
        )

        return fig.to_json()

    # ── POST dispatch ──────────────────────────────────────────
    def post(self, request):
        btn_id = request.POST.get('button-id')

        ajax_handlers = {
            'add-kline':      self._handle_add,
            'analyze-kline':  self._handle_analyze,
            'get-fin-fields': self._handle_plot_fin,
        }
        handler = ajax_handlers.get(btn_id)
        if handler is None:
            return JsonResponse({'status': 'error', 'message': f'Unknown AJAX action: {btn_id}'}, status=400)
        return handler(request)

    def _handle_add(self, request):
        stock_id             = request.GET.get('stock_id')
        start_date, end_date = request.GET.get('start_date'), request.GET.get('end_date')
        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)
        trace                = self._build_kline_trace(stock_id, start_date, end_date)
        if trace is None:
            return JsonResponse({'status': 'error', 'message': 'No data found.'}, status=404)
        return JsonResponse(trace)

    def _handle_plot_fin(self, request):
        stock_id = request.POST.get('stock_id')
        field    = request.POST.get('field')

        qs = self.fin_model.objects.filter(stock_id=stock_id, **{f'{field}__isnull': False}).order_by('date')
        dates  = list(qs.values_list('date', flat=True))
        values = list(qs.values_list(field, flat=True))

        fig_json = plot_time_series(dates, values, title=field, x_label='Date', y_label=field)
        return JsonResponse({'status': 'success', 'fig_json': fig_json})

    def _handle_analyze(self, request):
        stock_id             = request.POST.get('stock_id')
        start_date, end_date = request.POST.get('start_date'), request.POST.get('end_date')
        start_date, end_date = self._parse_dates(start_date, end_date, stock_id)

        industry = (
            self.static_model.objects
            .filter(stock_id=stock_id)
            .values_list('industry', flat=True)
            .first()
        )

        stocks_in_industry = list(
            self.static_model.objects
            .filter(industry=industry)
            .values_list('stock_id', flat=True)
        )

        industry_kline_qs = self.kline_model.objects.filter(**{
            'stock_id' + '__in': stocks_in_industry,
            'date' + '__range': [start_date, end_date],
        }).order_by('date').values()

        industry_fin_qs = self.fin_model.objects.filter(**{
            'stock_id' + '__in': stocks_in_industry,
            'date' + '__range': [start_date, end_date],
        }).values()

        industry_kline_df = pd.DataFrame.from_records(industry_kline_qs)
        kline_df          = industry_kline_df[industry_kline_df['stock_id'] == stock_id]

        industry_fin_df = pd.DataFrame.from_records(industry_fin_qs)
        if not industry_fin_df.empty:
            fin_df = industry_fin_df[industry_fin_df['stock_id'] == stock_id]
        else:
            industry_fin_df = pd.DataFrame(columns=[f.name for f in self.fin_model._meta.get_fields() if f.concrete])
            fin_df = pd.DataFrame(columns=[f.name for f in self.fin_model._meta.get_fields() if f.concrete])

        kline_df.set_index(['date'], inplace=True)
        close_prices = kline_df['close']
        close_prices = pd.Series(close_prices, dtype=float)

        if kline_df.empty:
            return JsonResponse({'status': 'error', 'message': 'No data found for analysis.'}, status=404)

        is_stationary, stationarity_text = stationary_test(close_prices)
        season_period, snr, season_fig_json = detect_season_fft(close_prices)

        if season_period is None:
            season_text = f"No significant seasonality detected. Reason: SNR: {snr}"
        else:
            season_text = f"Best period: {season_period}, SNR: {snr:.2f}"

        analysis_result = {
            'stock_id': stock_id,
            'date': f'{start_date} --- {end_date}',
            'is_stationary': is_stationary,
            'stationarity info': stationarity_text,
            'seasonality info': season_text,
        }
        analysis_result_text = "\n".join(f"{k}:: {v}" for k, v in analysis_result.items())

        trend_fig_json, seasonal_fig_json, noise_fig_json = self._build_tsn_component_json(close_prices, season_period)

        industry_heatmap_fig_json = self._build_industry_heatmap_json(industry_kline_df, industry, start_date, end_date)

        excluded_fin_fields = {'id', 'stock_id', 'date', 'updated_at'}
        candidate_fields = {
            f.name for f in self.fin_model._meta.get_fields()
            if f.concrete and f.name not in excluded_fin_fields
        }

        fin_figs_json = {}
        for field_name in candidate_fields:
            if fin_df[field_name].notna().any():
                fin_figs_json[field_name] = self._build_fin_json(
                    fin_df, start_date, end_date, field_name
                )

        return JsonResponse({
            'status': 'success',
            'message': analysis_result_text,
            'found': season_period is not None,
            'period': season_period,
            'close_prices': close_prices.tolist(),
            'decompose_figs': {
                'trend': trend_fig_json,
                'seasonal': seasonal_fig_json,
                'noise': noise_fig_json,
            },
            'industry_heatmap_fig': industry_heatmap_fig_json,
            'fin_figs': fin_figs_json,
        })

    

class CnKlineView(BaseKlineView):
    fin_model           = SSEStockFin
    static_model         = SSEStockStatic
    kline_model         = SSEStockKline
    template_name = f'{APP_NAME}/cn_stock_plot_kline.html'
    kline_form_class    = EastmoneyKlineForm
    url_name      = 'plot_cn_kline'

class NasdaqKlineView(BaseKlineView):
    fin_model     = NasdaqFin
    static_model  = NasdaqStatic
    kline_model   = NasdaqKline
    template_name = f'{APP_NAME}/nasdaq_stock_plot_kline.html'
    kline_form_class    = NasdaqKlineForm
    url_name      = 'plot_nasdaq_kline'



class CnKlineAjaxView(BaseKlineAjaxView):
    pass

class NasdaqKlineAjaxView(BaseKlineAjaxView):
    fin_model     = NasdaqFin
    static_model  = NasdaqStatic
    kline_model   = NasdaqKline



#------
# analysis industry page
#------

class NasdaqIndustryView(View):
    pass
    
