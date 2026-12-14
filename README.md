# Option Trader

A Django web application for entering stock option parameters and fetching data from Webull API to display option chains.

## Features

- Enter stock ticker, DTE range, put/call, risk:reward ratio, spread width
- Connect to Webull API to get price, ticker, exp dates, IV
- Cache data in SQLite database
- Calculate and display option chain with expected range and skew

## Setup

1. Install uv venv (Windows)
   ```
   winget install --id astral-sh.uv -e
   ```

2. Create new virtual environment
   ```
   uv venv
   ```

3. Install dependencies [in uv virtual environment]:
   ```
   uv pip install -r requirements.txt
   ```

4. Create migrations:
   ```
   uv run python manage.py makemigrations
   ```

5. Apply migrations:
   ```
   uv run python manage.py migrate
   ```

6. Run the server:
   ```
   uv run python manage.py runserver
   ```

7. Open http://127.0.0.1:8000/ in your browser.

8. Populate Database manually
   ```
   uv run python lib/analysis_manager.py --ticker SPY --debug
   
   OR
   
   .\.venv\Scripts\python.exe lib\analysis_manager.py --ticker SPY --debug   
   ```

## Requirements
- See requirements.txt for complete list

## Helper tools
- SQLLite Browser to view database tables: https://sqlitebrowser.org/

##
Last Update: 14-DEC-2026