# Option Trader

A Django web application for entering stock option parameters and fetching data from Webull API to display option chains.

## Features

- Enter stock ticker, DTE range, put/call, risk:reward ratio, spread width
- Connect to Webull API to get price, ticker, exp dates, IV
- Cache data in SQLite database
- Calculate and display option chain with expected range

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

2. Run migrations:
   ```
   python manage.py makemigrations
   python manage.py migrate
   ```

3. Run the server:
   ```
   python manage.py runserver
   ```

4. Open http://127.0.0.1:8000/ in your browser.

## Requirements

- Django
- webull
- pandas
- pytz