"""Generates terminal/data/catalog.json (and copies it to the frontend).

Prices are *reference levels used only for SIMULATED data*. They are approximate
and intentionally never shown as live values.
Run:  python scripts/build_catalog.py
"""
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "terminal" / "data" / "catalog.json"
FRONT = ROOT.parent / "calendar-frontend" / "src" / "data" / "catalog.json"

# symbol|name|region|base|vol%
INDICES = """^GSPC|S&P 500|US|6600|0.9
^DJI|Dow Jones Industrial Average|US|46000|0.8
^IXIC|NASDAQ Composite|US|22400|1.2
^RUT|Russell 2000|US|2400|1.3
^VIX|CBOE Volatility Index|US|16|6
^FTSE|FTSE 100|UK|9300|0.8
^GDAXI|DAX 40|DE|24000|1.0
^FCHI|CAC 40|FR|7900|0.9
^STOXX50E|Euro Stoxx 50|DE|5400|0.9
^N225|Nikkei 225|JP|44000|1.2
^HSI|Hang Seng|HK|26000|1.4
000001.SS|Shanghai Composite|CN|3800|0.9
^BSESN|BSE Sensex|IN|82000|0.8
^NSEI|Nifty 50|IN|25000|0.8
^AXJO|S&P/ASX 200|AU|8800|0.8
^KS11|KOSPI|KR|3400|1.1
^BVSP|Bovespa|BR|142000|1.1
^GSPTSE|S&P/TSX Composite|CA|29000|0.8"""

# symbol|name|base|vol%
FOREX = """EURUSD=X|EUR/USD|1.17|0.45
GBPUSD=X|GBP/USD|1.34|0.5
USDJPY=X|USD/JPY|148|0.6
USDCHF=X|USD/CHF|0.80|0.5
AUDUSD=X|AUD/USD|0.66|0.6
USDCAD=X|USD/CAD|1.38|0.4
NZDUSD=X|NZD/USD|0.59|0.65
EURGBP=X|EUR/GBP|0.87|0.4
EURJPY=X|EUR/JPY|173|0.7
GBPJPY=X|GBP/JPY|199|0.75
USDCNY=X|USD/CNY|7.12|0.15
USDINR=X|USD/INR|88|0.2
USDAED=X|USD/AED|3.6725|0.005"""

# symbol|name|coingecko id|base|vol%
CRYPTO = """BTC-USD|Bitcoin|bitcoin|115000|2.4
ETH-USD|Ethereum|ethereum|4400|3.2
BNB-USD|BNB|binancecoin|950|2.6
SOL-USD|Solana|solana|215|4.0
XRP-USD|XRP|ripple|3.0|3.5
ADA-USD|Cardano|cardano|0.85|4.0
DOGE-USD|Dogecoin|dogecoin|0.24|4.5
AVAX-USD|Avalanche|avalanche-2|30|4.2
TRX-USD|TRON|tron|0.34|2.5
DOT-USD|Polkadot|polkadot|4.2|4.2
LINK-USD|Chainlink|chainlink|22|4.0
LTC-USD|Litecoin|litecoin|115|3.2"""

# symbol|name|base|vol%|unit
COMMODITIES = """GC=F|Gold Futures|3650|0.9|USD/oz
SI=F|Silver Futures|42|1.8|USD/oz
PL=F|Platinum Futures|1350|1.6|USD/oz
HG=F|Copper Futures|4.5|1.4|USD/lb
CL=F|Crude Oil WTI|63|2.0|USD/bbl
BZ=F|Brent Crude|67|1.9|USD/bbl
NG=F|Natural Gas|3.0|3.2|USD/MMBtu
ZW=F|Wheat Futures|5.3|1.8|USc/bu
ZC=F|Corn Futures|4.1|1.4|USc/bu
ZS=F|Soybean Futures|10.2|1.2|USc/bu"""

# symbol|name|sector|base|mcap $B|pe|div yield %|finnhub symbol (optional)
STOCKS = """AAPL|Apple Inc.|Technology|230|3400|35|0.45
MSFT|Microsoft Corp.|Technology|510|3800|37|0.7
NVDA|NVIDIA Corp.|Technology|180|4400|50|0.03
GOOGL|Alphabet Inc.|Communication|235|2850|24|0.4
AMZN|Amazon.com Inc.|Consumer Cyclical|225|2400|34|0
META|Meta Platforms|Communication|740|1850|28|0.3
TSLA|Tesla Inc.|Consumer Cyclical|330|1050|180|0
AVGO|Broadcom Inc.|Technology|340|1600|90|0.6
BRK-B|Berkshire Hathaway B|Financial|480|1050|16|0|BRK.B
JPM|JPMorgan Chase|Financial|300|830|15|1.9
V|Visa Inc.|Financial|345|650|33|0.7
UNH|UnitedHealth Group|Healthcare|330|300|14|2.8
XOM|Exxon Mobil|Energy|110|470|15|3.5
LLY|Eli Lilly|Healthcare|750|700|55|0.7
WMT|Walmart Inc.|Consumer Defensive|100|800|38|0.9
MA|Mastercard Inc.|Financial|580|530|38|0.5
JNJ|Johnson & Johnson|Healthcare|175|420|19|3.0
PG|Procter & Gamble|Consumer Defensive|155|365|25|2.5
HD|Home Depot|Consumer Cyclical|370|370|26|2.4
COST|Costco Wholesale|Consumer Defensive|940|415|50|0.5
ORCL|Oracle Corp.|Technology|270|760|50|0.6
NFLX|Netflix Inc.|Communication|1200|510|50|0
BAC|Bank of America|Financial|50|370|14|2.3
KO|Coca-Cola Co.|Consumer Defensive|68|295|24|3.0
AMD|Advanced Micro Devices|Technology|160|260|90|0
CRM|Salesforce Inc.|Technology|250|240|38|0.6
ADBE|Adobe Inc.|Technology|350|150|25|0
PEP|PepsiCo Inc.|Consumer Defensive|145|200|20|3.8
CSCO|Cisco Systems|Technology|68|270|26|2.4
DIS|Walt Disney Co.|Communication|115|205|22|0.8
INTC|Intel Corp.|Technology|25|110|0|0
PFE|Pfizer Inc.|Healthcare|25|140|17|6.8
CVX|Chevron Corp.|Energy|155|270|20|4.4
MRK|Merck & Co.|Healthcare|85|215|14|3.8
ABBV|AbbVie Inc.|Healthcare|190|335|30|3.4
NKE|Nike Inc.|Consumer Cyclical|75|110|35|2.0"""

ETFS = """SPY|SPDR S&P 500 ETF|660|0.9
QQQ|Invesco QQQ Trust|590|1.2
DIA|SPDR Dow Jones ETF|460|0.8
IWM|iShares Russell 2000|240|1.3
GLD|SPDR Gold Shares|335|0.9
TLT|iShares 20+Y Treasury|88|0.9"""

HOURS = {
    "US": ["America/New_York", "09:30", "16:00"],
    "CA": ["America/Toronto", "09:30", "16:00"],
    "BR": ["America/Sao_Paulo", "10:00", "17:00"],
    "UK": ["Europe/London", "08:00", "16:30"],
    "DE": ["Europe/Berlin", "09:00", "17:30"],
    "FR": ["Europe/Paris", "09:00", "17:30"],
    "JP": ["Asia/Tokyo", "09:00", "15:30"],
    "HK": ["Asia/Hong_Kong", "09:30", "16:00"],
    "CN": ["Asia/Shanghai", "09:30", "15:00"],
    "IN": ["Asia/Kolkata", "09:15", "15:30"],
    "KR": ["Asia/Seoul", "09:00", "15:30"],
    "AU": ["Australia/Sydney", "10:00", "16:00"],
}
REGION_NAMES = {"US": "New York", "CA": "Toronto", "BR": "São Paulo", "UK": "London", "DE": "Frankfurt",
                "FR": "Paris", "JP": "Tokyo", "HK": "Hong Kong", "CN": "Shanghai", "IN": "Mumbai",
                "KR": "Seoul", "AU": "Sydney"}

items = []
for line in INDICES.splitlines():
    s, n, r, b, v = line.split("|")
    items.append(dict(symbol=s, name=n, cls="index", region=r, base=float(b), vol=float(v), currency="", exchange=r))
for line in FOREX.splitlines():
    s, n, b, v = line.split("|")
    items.append(dict(symbol=s, name=n, cls="forex", region="FX", base=float(b), vol=float(v), currency=""))
for line in CRYPTO.splitlines():
    s, n, cg, b, v = line.split("|")
    items.append(dict(symbol=s, name=n, cls="crypto", region="CRYPTO", base=float(b), vol=float(v), currency="USD", cg=cg))
for line in COMMODITIES.splitlines():
    s, n, b, v, u = line.split("|")
    items.append(dict(symbol=s, name=n, cls="commodity", region="FUT", base=float(b), vol=float(v), currency="USD", unit=u))
for line in STOCKS.splitlines():
    p = line.split("|")
    d = dict(symbol=p[0], name=p[1], cls="equity", region="US", sector=p[2], base=float(p[3]), mcap_b=float(p[4]),
             pe=float(p[5]), dy=float(p[6]), vol=1.6, currency="USD", exchange="NASDAQ/NYSE")
    if len(p) > 7:
        d["fh"] = p[7]
    items.append(d)
for line in ETFS.splitlines():
    s, n, b, v = line.split("|")
    items.append(dict(symbol=s, name=n, cls="etf", region="US", base=float(b), vol=float(v), currency="USD", exchange="NYSE Arca"))

groups = {
    "indices": [i["symbol"] for i in items if i["cls"] == "index"],
    "forex": [i["symbol"] for i in items if i["cls"] == "forex"],
    "crypto": [i["symbol"] for i in items if i["cls"] == "crypto"],
    "commodities": [i["symbol"] for i in items if i["cls"] == "commodity"],
    "stocks": [i["symbol"] for i in items if i["cls"] == "equity"],
    "etfs": [i["symbol"] for i in items if i["cls"] == "etf"],
    "ticker": ["^GSPC", "^DJI", "^IXIC", "^FTSE", "^GDAXI", "^N225", "^HSI", "EURUSD=X", "GBPUSD=X", "USDJPY=X",
               "BTC-USD", "ETH-USD", "GC=F", "CL=F", "^VIX"],
    "default_watchlist": ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "BTC-USD", "EURUSD=X", "GC=F"],
    "movers": [i["symbol"] for i in items if i["cls"] == "equity"][:24],
}
cat = {"version": 1, "hours": HOURS, "region_names": REGION_NAMES, "groups": groups, "items": items}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(cat, indent=1, ensure_ascii=False), encoding="utf-8")
FRONT.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(OUT, FRONT)
print("catalog:", len(items), "instruments ->", OUT, "and", FRONT)
