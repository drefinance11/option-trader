from django.shortcuts import render, redirect
from .forms import OptionForm
from .models import OptionData, Watchlist
import webull
import json
import os
from datetime import datetime
from django.core.cache import cache
import yfinance as yf

WATCHLIST = ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'AMZN']

def home_view(request):
    if request.method == 'POST':
        if 'update' in request.POST:
            print("Update button pressed - clearing cache")
            cache.delete('watchlist_data')
        elif 'add_ticker' in request.POST:
            ticker = request.POST.get('ticker', '').strip().upper()
            if ticker:
                Watchlist.objects.get_or_create(ticker=ticker)
                cache.delete('watchlist_data')
        elif 'remove' in request.POST:
            ticker = request.POST['remove']
            Watchlist.objects.filter(ticker=ticker).delete()
            cache.delete('watchlist_data')

    watchlist_qs = Watchlist.objects.all().order_by('added_at')
    if not watchlist_qs.exists():
        # Initialize with defaults
        for ticker in ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'AMZN']:
            Watchlist.objects.get_or_create(ticker=ticker)
        watchlist_qs = Watchlist.objects.all().order_by('added_at')

    watchlist = [w.ticker for w in watchlist_qs]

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
    return render(request, 'options/settings.html')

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