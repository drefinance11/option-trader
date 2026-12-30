import os
import json
import math
import numpy as np
import pandas_market_calendars as mcal
from datetime import datetime, date
from django.utils import timezone
from django.shortcuts import render, redirect
from django.core.serializers.json import DjangoJSONEncoder
from django.core.cache import cache
from django.utils.dateformat import DateFormat
from django.contrib import messages
from .forms import ApiConfigurationForm, OptionForm
from .models import OptionData, Watchlist, ExpirySummary
import webull
import yfinance as yf
from chartjs.views.lines import BaseLineChartView
from lib.analysis_manager import (
    calculate_historical_volatility,
    get_api_configuration,
    get_options_data_for_db,
    save_api_configuration,
)
from django.contrib import messages
from .forms import ApiConfigurationForm, OptionForm


def home_view(request):
    watchlist_qs = Watchlist.objects.all().order_by('added_at')
    if not watchlist_qs.exists():
        for ticker in ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'AMZN']:
            Watchlist.objects.get_or_create(ticker=ticker)
        watchlist_qs = Watchlist.objects.all().order_by('added_at')

    watchlist = [w.ticker for w in watchlist_qs]

    if request.method == 'POST':
        if 'update' in request.POST:
            print("Update button pressed - clearing cache")
            cache.delete('watchlist_data')
            successful = 0
            failed = []
            for ticker in watchlist:
                try:
                    get_options_data_for_db(ticker, debug=False)
                    successful += 1
                except Exception as exc:
                    failed.append(ticker)
                    print(f"Error updating {ticker}: {exc}")

            if successful:
                messages.success(
                    request,
                    f"Updated options data for {successful} watchlist ticker{'s' if successful != 1 else ''}.",
                )
            if failed:
                messages.warning(request, f"Could not update: {', '.join(failed)}")
        elif 'add_ticker' in request.POST:
            ticker = request.POST.get('ticker', '').strip().upper()
            if ticker:
                Watchlist.objects.get_or_create(ticker=ticker)
                cache.delete('watchlist_data')
                watchlist = [w.ticker for w in Watchlist.objects.all().order_by('added_at')]
        elif 'remove' in request.POST:
            ticker = request.POST['remove']
            Watchlist.objects.filter(ticker=ticker).delete()
            cache.delete('watchlist_data')
            watchlist = [item for item in watchlist if item != ticker]

    print("Watchlist:", watchlist)

    data = cache.get('watchlist_data')
    if not data or set(data.keys()) != set(watchlist + ['last_updated']):
        print("Fetching new data")
        try:
            data = {}
            for ticker in watchlist:
                print("Fetching", ticker)
                try:
                    stock = yf.Ticker(ticker)
                    hist = stock.history(period='1d')
                    if not hist.empty:
                        price = hist['Close'].iloc[-1]
                        name = stock.info.get('longName', ticker)
                        price = f"{price:.2f}" if isinstance(price, (int, float)) else price
                    else:
                        price = 'N/A'
                        name = ticker
                    data[ticker] = {'price': price, 'name': name}
                except Exception as e:
                    print(f"Error fetching {ticker}: {e}")
                    data[ticker] = {'price': 'N/A', 'name': ticker}
            data['last_updated'] = datetime.now()
            print("Data fetched:", {k: v['price'] for k, v in data.items() if k != 'last_updated'})
            cache.set('watchlist_data', data, 3600)  # Cache for 1 hour
        except Exception as e:
            print("Error fetching:", str(e))
            data = cache.get('watchlist_data') or {'error': str(e)}

    stocks = []
    for ticker in watchlist:
        info = data.get(ticker, {})
        stocks.append({'ticker': ticker, 'name': info.get('name', ticker), 'price': info.get('price', 'N/A')})

    last_updated = data.get('last_updated')
    error = data.get('error')

    return render(request, 'options/home.html', {'stocks': stocks, 'last_updated': last_updated, 'error': error})

def contact_view(request):
    return render(request, 'options/contact.html')

def settings_view(request):
    api_status = get_api_configuration()

    if request.method == 'POST':
        form = ApiConfigurationForm(request.POST)
        if form.is_valid():
            save_api_configuration(
                username=form.cleaned_data['webull_username'],
                password=form.cleaned_data['webull_password'],
            )
            messages.success(request, 'API settings saved.')
            return redirect('settings')
    else:
        form = ApiConfigurationForm(initial={
            'webull_username': api_status['webull_username'],
        })

    return render(request, 'options/settings.html', {
        'form': form,
        'api_status': api_status,
    })

def docs_view(request):
    return render(request, 'options/docs.html')

def option_view(request):
    initial = {}
    if request.GET.get('ticker'):
        initial['ticker'] = request.GET['ticker']
    if request.method == 'POST':
        form = OptionForm(request.POST)
        if form.is_valid():
            ticker = form.cleaned_data['ticker']
            dte_min = form.cleaned_data['dte_min']
            dte_max = form.cleaned_data['dte_max']
            put_call = form.cleaned_data['put_call']
            risk_reward = form.cleaned_data['risk_reward']
            spread_width = form.cleaned_data['spread_width']

            # Initialize Webull
            wb = webull.webull()
            username = os.getenv('WEBULL_USERNAME')
            password = os.getenv('WEBULL_PASSWORD')
            if username and password:
                wb.login(username, password)
            # Note: May need MFA or other auth

            try:
                tId = wb.get_ticker(ticker)
                exp_dates = wb.get_options_expiration_dates(ticker)
                current_date = datetime.now().date()
                filtered_exp = [d for d in exp_dates if dte_min <= (d['date'] - current_date).days <= dte_max]

                options = []
                for exp in filtered_exp:
                    opts = wb.get_options(ticker, expireDate=exp['date'], direction=put_call if put_call != 'both' else 'all')
                    for opt in opts:
                        # Save to DB
                        OptionData.objects.update_or_create(
                            ticker=ticker,
                            expiration_date=exp['date'],
                            strike=opt['strikePrice'],
                            defaults={
                                'call_bid': opt.get('call', {}).get('bidPrice'),
                                'call_ask': opt.get('call', {}).get('askPrice'),
                                'put_bid': opt.get('put', {}).get('bidPrice'),
                                'put_ask': opt.get('put', {}).get('askPrice'),
                                'iv': opt.get('call', {}).get('impliedVolatility') or opt.get('put', {}).get('impliedVolatility'),
                                'underlying_price': wb.get_quotes(tId).get('close', 0),
                            }
                        )
                        options.append(opt)

                # Save to cache
                cache_file = os.path.join('cache', f'{ticker}.json')
                with open(cache_file, 'w') as f:
                    json.dump(options, f)

                # Get underlying price
                price = wb.get_quotes(tId).get('close', 0)

                # Calculate expected range (simplified)
                iv = options[0].get('call', {}).get('impliedVolatility', 0.2) if options else 0.2
                days = (filtered_exp[0]['date'] - current_date).days if filtered_exp else 30
                expected_move = price * iv * (days / 365) ** 0.5

                context = {
                    'form': form,
                    'options': options,
                    'expected_range': expected_move,
                    'price': price,
                }
                return render(request, 'options/display.html', context)
            except Exception as e:
                context = {'form': form, 'error': str(e)}
                return render(request, 'options/form.html', context)
    else:
        form = OptionForm(initial=initial)
    return render(request, 'options/form.html', {'form': form})


def update_analysis_data(request, ticker):
    if request.method == "POST" and "update_metrics" in request.POST:
        # 1. Call your lib function to get fresh data
        results = get_options_data_for_db(ticker)
        
        # 2. Loop through and Upsert into Database
        for data in results:
            ExpirySummary.objects.update_or_create(
                ticker=ticker,
                expiration_date=data['expiration_date'],
                defaults={
                    'iv': data['iv'],
                    'skew': data['skew'],
                    'underlying_price': data['underlying_price'],
                    'updated_at': timezone.now() # This refreshes your sync time
                }
            )
            
        return redirect('options_analysis', ticker=ticker)


class VolatilitySkewChartJSONView(BaseLineChartView):
    def get_labels(self):
        """X-axis labels: expiration dates"""
        ticker = self.kwargs.get('ticker')
        today = timezone.now().date() # Get today's date
        
        # Add expiration_date__gte=today
        expiries = ExpirySummary.objects.filter(
            ticker=ticker, 
            expiration_date__gte=today
        ).order_by('expiration_date')
        
        return [DateFormat(e.expiration_date).format('Y-m-d') for e in expiries]
    
    def get_providers(self):
        """Dataset names"""
        return ["Volatility Skew"]

    def get_data(self):
        """Return skew values as dataset"""
        ticker = self.kwargs.get('ticker')
        today = timezone.now().date() # Get today's date
        
        # Add expiration_date__gte=today
        expiries = ExpirySummary.objects.filter(
            ticker=ticker, 
            expiration_date__gte=today
        ).order_by('expiration_date')
        
        return [[float(e.skew or 0.0) for e in expiries]]
    

def option_analysis(request, ticker):
    ticker = ticker.upper()
    if request.method == "POST" and "update_metrics" in request.POST:
        try:
            get_options_data_for_db(ticker, debug=False)
            cache.delete(f"historical_volatility_1y_{ticker}")
            messages.success(request, f"Refreshed ATM IV and skew data for {ticker}.")
        except Exception as exc:
            messages.warning(request, f"Could not refresh {ticker}: {exc}")
        return redirect('options_analysis', ticker=ticker)

    hv_cache_key = f"historical_volatility_1y_{ticker}"
    hv = cache.get(hv_cache_key)
    if hv is None:
        hv = calculate_historical_volatility(ticker)
        cache.set(hv_cache_key, hv, 3600)
    hv_value = round(hv, 2) if np.isfinite(hv) else None
    # 1. Fetch raw data from DB
    today = date.today()
    db_summaries = ExpirySummary.objects.filter(
        ticker=ticker,
        expiration_date__gte=today,
    ).order_by('expiration_date')
    
    if not db_summaries.exists():
        return render(request, "options/options_analysis.html", {
            "ticker": ticker,
            "all_summaries": [],
            "historical_volatility": hv_value,
        })

    enriched = []

    for e in db_summaries:
        price = float(e.underlying_price or 0)
        # Handle IV conversion: if DB has 45.0 (for 45%), we need 0.45
        iv_raw = float(e.iv or 0)
        iv_decimal = iv_raw / 100.0 if iv_raw > 2.0 else iv_raw
        
        dte = (e.expiration_date - today).days

        # Math check
        expected_move = price * iv_decimal * math.sqrt(dte / 365) if dte > 0 else 0
        
        # Attach calculated values directly to a dictionary or the object
        enriched.append({
            "expiration_date": e.expiration_date,
            "underlying_price": price,
            "iv": iv_raw,
            "skew": e.skew,
            "dte": dte,
            "expected_move": round(expected_move, 2),
            "lower_range": round(price - expected_move, 2),
            "upper_range": round(price + expected_move, 2),
            "updated_at": e.updated_at,
        })

    context = {
        "ticker": ticker,
        "summary": enriched[0], # The first expiry for the top cards
        "all_summaries": enriched, # The list we just built
        "historical_volatility": hv_value,
    }
    return render(request, "options/options_analysis.html", context)