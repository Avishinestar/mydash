import streamlit as st
import yfinance as yf
import pandas as pd
import ta
import feedparser
import io
import warnings
from contextlib import nullcontext as _spinner

# Safe fallback for st.fragment in environments with Streamlit < 1.37.0
st_fragment = getattr(st, "fragment", lambda *a, **k: (lambda f: f))

try:
    st.set_page_config(
        page_title="Advanced Investor Dashboard",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="collapsed"
    )
except Exception:
    pass

try:
    from nsepython import nse_eq_symbols, nse_marketStatus
    _NSE_AVAILABLE = True
except Exception:
    _NSE_AVAILABLE = False

warnings.filterwarnings('ignore')

@st.cache_data(ttl=86400, show_spinner=False)  # refresh once a day
def get_nifty500_tickers():
    """Fetch live Nifty 500 constituent list from NSE and convert to yfinance format."""
    try:
        if _NSE_AVAILABLE:
            symbols = nse_eq_symbols()
            if symbols and len(symbols) > 100:
                return [s.strip() + ".NS" for s in symbols]
    except Exception:
        pass
    # Fallback to hardcoded list if NSE fetch fails
    return NIFTY_500

@st.cache_data(ttl=86400, show_spinner=False)  # refresh once a day
def get_top2000_tickers():
    """Fetch all NSE active equities, approximating Top 2000 stocks."""
    try:
        import os
        import json
        if os.path.exists("top_2000_tickers.json"):
            with open("top_2000_tickers.json", "r") as f:
                return json.load(f)
    except Exception:
        pass
    try:
        if _NSE_AVAILABLE:
            symbols = nse_eq_symbols()
            if symbols and len(symbols) > 100:
                return [s.strip() + ".NS" for s in symbols]
    except Exception:
        pass
    return NIFTY_500

@st.cache_data(ttl=86400, show_spinner=False)  # refresh once a day
def get_usa_tickers_data():
    """Fetch Russell 1000 and Nasdaq 100 constituents with index mapping."""
    import os
    import json
    if os.path.exists("usa_tickers.json"):
        try:
            with open("usa_tickers.json", "r") as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback to scraping Wikipedia
    try:
        import requests
        import io
        import pandas as pd
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        resp_rui = requests.get("https://en.wikipedia.org/wiki/List_of_Russell_1000_companies", headers=headers, timeout=10)
        tables_rui = pd.read_html(io.StringIO(resp_rui.text))
        rui_symbols = tables_rui[0]['Symbol'].dropna().astype(str).str.strip().tolist()
        rui_clean = [s.replace('.', '-') for s in rui_symbols if s and s != 'nan']

        resp_ndx = requests.get("https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies", headers=headers, timeout=10)
        tables_ndx = pd.read_html(io.StringIO(resp_ndx.text))
        ndx_symbols = tables_ndx[0]['Ticker'].dropna().astype(str).str.strip().tolist()
        ndx_clean = [s.replace('.', '-') for s in ndx_symbols if s and s != 'nan']

        combined = list(dict.fromkeys(rui_clean + ndx_clean))
        index_map = {}
        for s in rui_clean:
            index_map[s] = ["Russell 1000"]
        for s in ndx_clean:
            if s in index_map:
                index_map[s].append("Nasdaq 100")
            else:
                index_map[s] = ["Nasdaq 100"]

        result = {
            "tickers": combined,
            "russell_1000": rui_clean,
            "nasdaq_100": ndx_clean,
            "index_map": index_map
        }
        with open("usa_tickers.json", "w") as f:
            json.dump(result, f, indent=2)
        return result
    except Exception:
        ndx_core = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "COST", "NFLX", "AMD", "ADBE", "QCOM", "TXN", "INTC", "AMAT", "HON", "BKNG", "ISRG", "SBUX"]
        return {
            "tickers": ndx_core,
            "russell_1000": ndx_core,
            "nasdaq_100": ndx_core,
            "index_map": {t: ["Nasdaq 100", "Russell 1000"] for t in ndx_core}
        }

NIFTY_50 = [
    # Top 10 by weight
    "RELIANCE.NS", "HDFCBANK.NS", "BHARTIARTL.NS", "SBIN.NS", "ICICIBANK.NS",
    "TCS.NS", "BAJFINANCE.NS", "INFY.NS", "LT.NS", "HINDUNILVR.NS",
    # 11–20
    "SUNPHARMA.NS", "MARUTI.NS", "M&M.NS", "AXISBANK.NS", "HCLTECH.NS",
    "ITC.NS", "NTPC.NS", "KOTAKBANK.NS", "ONGC.NS", "TITAN.NS",
    # 21–30
    "ULTRACEMCO.NS", "ADANIPORTS.NS", "BEL.NS", "JSWSTEEL.NS", "POWERGRID.NS",
    "COALINDIA.NS", "BAJAJFINSV.NS", "BAJAJ-AUTO.NS", "TATASTEEL.NS", "ADANIENT.NS",
    # 31–40
    "NESTLEIND.NS", "ETERNAL.NS", "ASIANPAINT.NS", "WIPRO.NS", "HINDALCO.NS",
    "EICHERMOT.NS", "SBILIFE.NS", "GRASIM.NS", "SHRIRAMFIN.NS", "INDIGO.NS",
    # 41–50
    "JIOFIN.NS", "TECHM.NS", "HDFCLIFE.NS", "TRENT.NS", "TMPV.NS",
    "APOLLOHOSP.NS", "DRREDDY.NS", "TATACONSUM.NS", "CIPLA.NS", "MAXHEALTH.NS",
]

SECTORS = {
    "NIFTY 50": "^NSEI",
    "BANK": "^NSEBANK",
    "IT": "^CNXIT",
    "AUTO": "^CNXAUTO",
    "FMCG": "^CNXFMCG",
    "PHARMA": "^CNXPHARMA",
    "METAL": "^CNXMETAL",
    "ENERGY": "^CNXENERGY",
    "FINANCIAL SERVICES": "NIFTY_FIN_SERVICE.NS",
    "REALTY": "^CNXREALTY",
    "MEDIA": "^CNXMEDIA",
    "PSU BANK": "^CNXPSUBANK",
    "INFRASTRUCTURE": "^CNXINFRA",
    "COMMODITIES": "^CNXCMDT",
    "CONSUMPTION": "^CNXCONSUM",
    "MNC": "^CNXMNC",
    "PSE": "^CNXPSE"
}

ET_RSS_FEEDS = {
    "Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/2146842.cms",
    "Macro Economy": "https://economictimes.indiatimes.com/news/economy/macro-economy/rssfeeds/1373380680.cms",
    "Earnings": "https://economictimes.indiatimes.com/markets/stocks/earnings/rssfeeds/514120.cms",
    "Companies": "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms",
    "Reuters India": "https://news.google.com/rss/search?q=site:reuters.com+India&hl=en-IN&gl=IN&ceid=IN:en"
}

BLOOMBERG_RSS_FEEDS = {
    "Markets": "https://feeds.bloomberg.com/markets/news.rss",
    "Politics": "https://feeds.bloomberg.com/politics/news.rss",
    "Technology": "https://feeds.bloomberg.com/technology/news.rss",
    "Economics": "https://feeds.bloomberg.com/economics/news.rss",
    "Industries": "https://feeds.bloomberg.com/industries/news.rss",
    "Businessweek": "https://feeds.bloomberg.com/businessweek/news.rss",
    "Opinion": "https://feeds.bloomberg.com/bview/news.rss",
    "Crypto": "https://feeds.bloomberg.com/crypto/news.rss",
    "India (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+India&format=rss",
    "India Markets (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+India+markets&format=rss",
    "India Economy (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+India+economy&format=rss",
    "India Stocks (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+India+stocks&format=rss",
    "India RBI/Rupee (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+RBI+rupee&format=rss",
    "US (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+US&format=rss",
    "US Fed (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+US+Fed&format=rss",
    "US Wall Street (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+Wall+Street&format=rss",
    "US Stocks (Bing)": "https://www.bing.com/news/search?q=site%3Abloomberg.com+US+stocks&format=rss",
}

CNBC_RSS_FEEDS = {
    "top": [
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
    ],
    "trending": [
        "https://news.google.com/rss/search?q=site:cnbc.com+(markets+OR+stocks+OR+trending+OR+breaking)+when:1d&hl=en-US&gl=US&ceid=US:en",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362",
    ],
    "latest": [
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15837362",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910",
    ],
    "technology": [
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910",
    ],
}

GLOBAL_MARKETS = {
    "^GSPC": {"Country": "USA", "Name": "S&P 500", "MarketCap": 45.0},
    "^DJI": {"Country": "USA", "Name": "Dow Jones", "MarketCap": 11.0},
    "^IXIC": {"Country": "USA", "Name": "Nasdaq", "MarketCap": 25.0},
    "^FTSE": {"Country": "UK", "Name": "FTSE 100", "MarketCap": 3.2},
    "^GDAXI": {"Country": "Germany", "Name": "DAX", "MarketCap": 2.2},
    "^FCHI": {"Country": "France", "Name": "CAC 40", "MarketCap": 3.0},
    "^N225": {"Country": "Japan", "Name": "Nikkei 225", "MarketCap": 6.0},
    "000001.SS": {"Country": "China", "Name": "Shanghai Composite", "MarketCap": 6.5},
    "^HSI": {"Country": "Hong Kong", "Name": "Hang Seng", "MarketCap": 4.0},
    "^KS11": {"Country": "South Korea", "Name": "KOSPI", "MarketCap": 1.8},
    "^TWII": {"Country": "Taiwan", "Name": "Taiwan Weighted", "MarketCap": 2.1},
    "^AXJO": {"Country": "Australia", "Name": "ASX 200", "MarketCap": 1.7},
    "^GSPTSE": {"Country": "Canada", "Name": "TSX Composite", "MarketCap": 3.0},
    "^BVSP": {"Country": "Brazil", "Name": "Bovespa", "MarketCap": 1.0},
    "^MXX": {"Country": "Mexico", "Name": "IPC", "MarketCap": 0.5},
    "^SSMI": {"Country": "Switzerland", "Name": "SMI", "MarketCap": 1.5},
    "^STOXX50E": {"Country": "Eurozone", "Name": "Euro Stoxx 50", "MarketCap": 4.0},
    "^STI": {"Country": "Singapore", "Name": "STI Index", "MarketCap": 0.4},
    "^NSEI": {"Country": "India", "Name": "Nifty 50", "MarketCap": 4.5},
    "^BSESN": {"Country": "India", "Name": "BSE Sensex", "MarketCap": 4.5}
}

NIFTY_500 = [
    # Large Cap (current Nifty 50)
    "RELIANCE.NS","HDFCBANK.NS","BHARTIARTL.NS","SBIN.NS","ICICIBANK.NS",
    "TCS.NS","BAJFINANCE.NS","INFY.NS","LT.NS","HINDUNILVR.NS",
    "SUNPHARMA.NS","MARUTI.NS","M&M.NS","AXISBANK.NS","HCLTECH.NS",
    "ITC.NS","NTPC.NS","KOTAKBANK.NS","ONGC.NS","TITAN.NS",
    "ULTRACEMCO.NS","ADANIPORTS.NS","BEL.NS","JSWSTEEL.NS","POWERGRID.NS",
    "COALINDIA.NS","BAJAJFINSV.NS","BAJAJ-AUTO.NS","TATASTEEL.NS","ADANIENT.NS",
    "NESTLEIND.NS","ETERNAL.NS","ASIANPAINT.NS","WIPRO.NS","HINDALCO.NS",
    "EICHERMOT.NS","SBILIFE.NS","GRASIM.NS","SHRIRAMFIN.NS","INDIGO.NS",
    "JIOFIN.NS","TECHM.NS","HDFCLIFE.NS","TRENT.NS","TATAMOTORS.NS",
    "APOLLOHOSP.NS","DRREDDY.NS","TATACONSUM.NS","CIPLA.NS","MAXHEALTH.NS",
    # Other Large Cap outside Nifty 50
    "LICI.NS",
    # Banking & Finance
    "INDUSINDBK.NS","BANKBARODA.NS","PNB.NS","FEDERALBNK.NS","IDFCFIRSTB.NS","CANBK.NS",
    "UNIONBANK.NS","INDIANB.NS","BANKINDIA.NS","CENTRALBK.NS","MAHABANK.NS","UCOBANK.NS",
    "CHOLAFIN.NS","MUTHOOTFIN.NS","RECLTD.NS","PFC.NS","HDFCAMC.NS","SBICARD.NS",
    "ABCAPITAL.NS","SHRIRAMFIN.NS","MANAPPURAM.NS","LICHSGFIN.NS","IIFL.NS","SUNDARMFIN.NS",
    "CANFINHOME.NS","REPCO.NS","PNBHOUSING.NS","UGROCAP.NS","CREDITACC.NS",
    # IT & Tech
    "LTIM.NS","COFORGE.NS","PERSISTENT.NS","MPHASIS.NS","KPITTECH.NS","LTTS.NS",
    "OFSS.NS","HEXT.NS","ZENSAR.NS","TATAELXSI.NS","CYIENT.NS",
    "MASTEK.NS","BIRLASOFT.NS","SONATSOFTW.NS","TANLA.NS","ROUTE.NS",
    # Auto & Auto Ancillaries
    "HEROMOTOCO.NS","EICHERMOT.NS","TVSMOTOR.NS","ASHOKLEY.NS","MOTHERSON.NS","BOSCHLTD.NS",
    "ESCORTS.NS","APOLLOTYRE.NS","MRF.NS","CEAT.NS","BALKRISIND.NS","EXIDEIND.NS",
    "AMARARAJA.NS","SUNDRMFAST.NS","BHARATFORG.NS","ENDURANCE.NS","SUPRAJIT.NS","GABRIEL.NS",
    # Pharma & Healthcare
    "CIPLA.NS","DRREDDY.NS","DIVISLAB.NS","LUPIN.NS","AUROPHARMA.NS","TORNTPHARM.NS",
    "ZYDUSLIFE.NS","ALKEM.NS","BIOCON.NS","IPCA.NS","GLENMARK.NS","PFIZER.NS",
    "ABBOTINDIA.NS","SANOFI.NS","LAURUSLABS.NS","GRANULES.NS","SUVEN.NS","NATCOPHARM.NS",
    "AJANTPHARM.NS","JBCHEPHARM.NS","ERIS.NS","VINATIORGA.NS",
    # FMCG & Consumer
    "BRITANNIA.NS","TATACONSUM.NS","GODREJCP.NS","DABUR.NS","MARICO.NS","VBL.NS",
    "COLPAL.NS","EMAMILTD.NS","RADICO.NS","VSTIND.NS","UNITDSPR.NS","PGHH.NS",
    # Metals & Mining
    "TATASTEEL.NS","JSWSTEEL.NS","HINDALCO.NS","VEDL.NS","COALINDIA.NS","NMDC.NS",
    "SAIL.NS","JINDALSTEL.NS","NATIONALUM.NS","RATNAMANI.NS","WELCORP.NS","APL.NS",
    "JSPL.NS","HINDZINC.NS","MOIL.NS","GMDC.NS",
    # Energy & Power
    "IOC.NS","BPCL.NS","GAIL.NS","HINDPETRO.NS","TATAPOWER.NS","PETRONET.NS",
    "ADANIGREEN.NS","ADANIPOWER.NS","TORNTPOWER.NS","CESC.NS","NHPC.NS","SJVN.NS",
    "IREDA.NS","RPOWER.NS","JPPOWER.NS",
    # Infrastructure & Cement
    "AMBUJACEM.NS","SHREECEM.NS","ACC.NS","GMRAIRPORT.NS",
    "IRB.NS","HCC.NS","NBCC.NS","KEC.NS","KALPATPOWER.NS","THERMAX.NS","CUMMINSIND.NS",
    "ABB.NS","SIEMENS.NS","VOLTAS.NS","HAVELLS.NS","POLYCAB.NS","KEI.NS","FINOLEX.NS",
    # Realty
    "DLF.NS","LODHA.NS","GODREJPROP.NS","OBEROIRLTY.NS","PRESTIGE.NS",
    "PHOENIXLTD.NS","BRIGADE.NS","SOBHA.NS","MAHLIFE.NS","SUNTECK.NS","KOLTEPATIL.NS",
    # Chemicals & Specialty
    "PIDILITIND.NS","SRF.NS","AARTIIND.NS","DEEPAKNTR.NS","NAVINFLUOR.NS","FINEORG.NS",
    "TATACHEM.NS","UPL.NS","PIIND.NS","COROMANDEL.NS","RALLIS.NS","BASF.NS",
    "GALAXYSURF.NS","CLEAN.NS","ROSSARI.NS","SUDARSCHEM.NS",
    # Consumption & Retail
    "TRENT.NS","PAGEIND.NS","BATAINDIA.NS","CROMPTON.NS","DIXON.NS","RELAXO.NS",
    "RAYMOND.NS","VEDANT.NS","DMART.NS","NYKAA.NS","ETERNAL.NS","JUBLFOOD.NS",
    "DEVYANI.NS","WESTLIFE.NS","SAPPHIRE.NS",
    # Hotels & Tourism
    "INDHOTEL.NS","LEMONTREE.NS","CHALET.NS","EIHOTEL.NS","MHRIL.NS",
    # Logistics & Transport
    "BLUEDART.NS","DELHIVERY.NS","CONCOR.NS","MAHLOG.NS","TCI.NS","VRL.NS",
    # Telecom & Media
    "IDEA.NS","TATACOMM.NS","HFCL.NS","SUNTV.NS","PVRINOX.NS","SAREGAMA.NS","NAZARA.NS",
    # Defence & Aerospace
    "HAL.NS","BEL.NS","BHEL.NS","BEML.NS","PARAS.NS","MAZDOCK.NS","COCHINSHIP.NS",
    # Insurance & New-Age Financial
    "SBILIFE.NS","HDFCLIFE.NS","ICICIGI.NS","LICI.NS","MAXHEALTH.NS",
    "JIOFIN.NS","POLICYBZR.NS","PAYTM.NS","NAUKRI.NS","CARTRADE.NS",
    # Others / Diversified
    "ADANITRANS.NS","ATUL.NS",
    "BERGEPAINT.NS","CASTROLIND.NS","GSPL.NS","HONAUT.NS","IGL.NS","MGL.NS",
    "MCDOWELL-N.NS",
]

SECTOR_CONSTITUENTS = {
    "BANK": ["HDFCBANK.NS", "SBIN.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS", "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS", "FEDERALBNK.NS", "AUBANK.NS"],
    "IT": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS", "LTTS.NS", "PERSISTENT.NS", "OFSS.NS", "MPHASIS.NS", "COFORGE.NS"],
    "AUTO": ["MARUTI.NS", "TMPV.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS", "EICHERMOT.NS", "TVSMOTOR.NS", "ASHOKLEY.NS", "MOTHERSON.NS", "BOSCHLTD.NS"],
    "FMCG": ["ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS", "TATACONSUM.NS", "GODREJCP.NS", "DABUR.NS", "MARICO.NS", "VBL.NS", "COLPAL.NS"],
    "PHARMA": ["SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "LUPIN.NS", "AUROPHARMA.NS", "TORNTPHARM.NS", "ZYDUSLIFE.NS", "ALKEM.NS", "BIOCON.NS"],
    "METAL": ["TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS", "COALINDIA.NS", "NMDC.NS", "SAIL.NS", "JINDALSTEL.NS", "NATIONALUM.NS", "RATNAMANI.NS"],
    "ENERGY": ["RELIANCE.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS", "IOC.NS", "BPCL.NS", "GAIL.NS", "HINDPETRO.NS", "TATAPOWER.NS", "PETRONET.NS"],
    "FINANCIAL SERVICES": ["BAJFINANCE.NS", "BAJAJFINSV.NS", "CHOLAFIN.NS", "MUTHOOTFIN.NS", "RECLTD.NS", "PFC.NS", "HDFCAMC.NS", "SBICARD.NS", "ABCAPITAL.NS", "SHRIRAMFIN.NS"],
    "REALTY": ["DLF.NS", "LODHA.NS", "GODREJPROP.NS", "OBEROIRLTY.NS", "PRESTIGE.NS", "PHOENIXLTD.NS", "BRIGADE.NS", "SOBHA.NS", "MAHLIFE.NS", "SUNTECK.NS"],
    "MEDIA": ["PVRINOX.NS", "SUNTV.NS", "ZEEL.NS", "NETWORK18.NS", "NAVNETEDUL.NS", "NDTV.NS", "HATHWAY.NS", "DISHTV.NS", "NAZARA.NS", "SAREGAMA.NS"],
    "PSU BANK": ["SBIN.NS", "BANKBARODA.NS", "PNB.NS", "CANBK.NS", "UNIONBANK.NS", "INDIANB.NS", "BANKINDIA.NS", "CENTRALBK.NS", "MAHABANK.NS", "UCOBANK.NS"],
    "INFRASTRUCTURE": ["LT.NS", "GRASIM.NS", "ULTRACEMCO.NS", "ADANIPORTS.NS", "AMBUJACEM.NS", "SHREECEM.NS", "ACC.NS", "GMRAIRPORT.NS", "IRB.NS", "HCC.NS"],
    "COMMODITIES": ["TATACHEM.NS", "UPL.NS", "PIIND.NS", "COROMANDEL.NS", "SRF.NS", "AARTIIND.NS", "DEEPAKNTR.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "VEDL.NS"],
    "CONSUMPTION": ["ASIANPAINT.NS", "TITAN.NS", "TRENT.NS", "PAGEIND.NS", "ETERNAL.NS", "JUBLFOOD.NS", "BATAINDIA.NS", "VOLTAS.NS", "CROMPTON.NS", "DIXON.NS"],
    "MNC": ["MARUTI.NS", "NESTLEIND.NS", "BRITANNIA.NS", "CUMMINSIND.NS", "ABB.NS", "BOSCHLTD.NS", "SIEMENS.NS", "COLPAL.NS", "BATAINDIA.NS", "CASTROLIND.NS"],
    "PSE": ["NTPC.NS", "ONGC.NS", "POWERGRID.NS", "COALINDIA.NS", "IOC.NS", "BPCL.NS", "GAIL.NS", "NMDC.NS", "BHEL.NS", "HAL.NS", "BEL.NS"]
}

@st.cache_data(ttl=300, show_spinner=False)
def get_volume_split_stocks():
    """
    Scans Nifty 500 (NSE) for stocks with consistently high buying/selling volume
    on BOTH daily (preceding day) AND weekly (last 5 trading days) basis.
    Buying Volume  = Volume × (Close − Low)  / (High − Low)
    Selling Volume = Volume × (High − Close) / (High − Low)
    Only stocks that rank high on BOTH timeframes appear in each table.
    """
    try:
        live_tickers = get_nifty500_tickers()
        df = yf.download(live_tickers, period="30d", interval="1d", progress=False, threads=2)
        all_results = []

        for t in live_tickers:
            try:
                if isinstance(df.columns, pd.MultiIndex):
                    if t not in df.columns.levels[1]:
                        continue
                    df_t = df.xs(t, axis=1, level=1).dropna()
                else:
                    df_t = df.dropna()

                if len(df_t) < 8:
                    continue

                # --- Daily: latest trading day ---
                row      = df_t.iloc[-1]
                prev_row = df_t.iloc[-2]

                o = float(row['Open'])
                h = float(row['High'])
                l = float(row['Low'])
                c = float(row['Close'])
                vol_day = float(row['Volume'])
                prev_close = float(prev_row['Close'])

                if h == l or vol_day == 0 or prev_close <= 0:
                    continue

                day_buy_vol  = vol_day * (c - l) / (h - l)
                day_sell_vol = vol_day * (h - c) / (h - l)
                day_buy_pct  = round((day_buy_vol  / vol_day) * 100, 1)
                day_sell_pct = round((day_sell_vol / vol_day) * 100, 1)
                day_change   = round(((c / prev_close) - 1) * 100, 2)
                candle = "Green ▲" if c >= o else "Red ▼"

                # --- Weekly: sum of last 5 trading days ---
                week_rows = df_t.iloc[-5:]  # 5 days, including today
                week_buy_vol  = 0.0
                week_sell_vol = 0.0
                week_total_vol = 0.0
                for _, wr in week_rows.iterrows():
                    wh = float(wr['High']); wl = float(wr['Low'])
                    wc = float(wr['Close']); wv = float(wr['Volume'])
                    if wh == wl or wv == 0:
                        continue
                    week_buy_vol  += wv * (wc - wl) / (wh - wl)
                    week_sell_vol += wv * (wh - wc) / (wh - wl)
                    week_total_vol += wv

                if week_total_vol == 0:
                    continue

                week_buy_pct  = round((week_buy_vol  / week_total_vol) * 100, 1)
                week_sell_pct = round((week_sell_vol / week_total_vol) * 100, 1)

                all_results.append({
                    "stock": t.replace(".NS", ""),
                    "prev day close (NSE)": round(c, 2),
                    "day change %": day_change,
                    "candle": candle,
                    "daily buying vol": int(day_buy_vol),
                    "daily buying %": day_buy_pct,
                    "weekly buying vol": int(week_buy_vol),
                    "weekly buying %": week_buy_pct,
                    "daily selling vol": int(day_sell_vol),
                    "daily selling %": day_sell_pct,
                    "weekly selling vol": int(week_sell_vol),
                    "weekly selling %": week_sell_pct,
                    "_day_bvol":  day_buy_vol,
                    "_week_bvol": week_buy_vol,
                    "_day_svol":  day_sell_vol,
                    "_week_svol": week_sell_vol,
                })
            except Exception:
                pass

        if not all_results:
            return {"buying": [], "selling": []}

        # Split into two exclusive pools based on which side dominates on BOTH timeframes
        buying_pool  = []  # buying vol > selling vol on daily AND weekly
        selling_pool = []  # selling vol > buying vol on daily AND weekly

        for r in all_results:
            day_buy_dominant  = r["_day_bvol"]  > r["_day_svol"]
            week_buy_dominant = r["_week_bvol"] > r["_week_svol"]
            if day_buy_dominant and week_buy_dominant:
                buying_pool.append(r)
            elif not day_buy_dominant and not week_buy_dominant:
                selling_pool.append(r)
            # Mixed signals (one timeframe each) → excluded from both tables

        # Within each pool, rank by total buying/selling volume (daily + weekly combined)
        top_buying  = sorted(buying_pool,  key=lambda x: x["_day_bvol"] + x["_week_bvol"], reverse=True)[:10]
        top_selling = sorted(selling_pool, key=lambda x: x["_day_svol"] + x["_week_svol"], reverse=True)[:10]

        for i, r in enumerate(top_buying):
            r["sr. no."] = i + 1
        for i, r in enumerate(top_selling):
            r["sr. no."] = i + 1

        return {"buying": top_buying, "selling": top_selling}
    except Exception:
        return {"buying": [], "selling": []}

@st.cache_data(ttl=180, show_spinner=False)
def _fetch_nse_all_indices_snapshot():
    """Fetch NSE allIndices payload once and parse its latest session date."""
    from datetime import datetime
    snapshot = {"indices": {}, "session_date": None, "timestamp": "", "one_week_ago_date": None}
    try:
        import requests
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "*/*",
            "Referer": "https://www.nseindia.com/"
        })
        session.get("https://www.nseindia.com", timeout=6)
        r = session.get("https://www.nseindia.com/api/allIndices", timeout=6)
        if r.status_code == 200:
            payload = r.json()
            snapshot["indices"] = {d.get("index"): d for d in payload.get("data", []) if d.get("index")}
            ts_str = (payload.get("timestamp") or "").strip()
            snapshot["timestamp"] = ts_str
            dates_obj = payload.get("dates") or {}
            date_token = ts_str[:11] if len(ts_str) >= 11 else (dates_obj.get("previousDay") or "").strip()
            if date_token:
                try:
                    snapshot["session_date"] = datetime.strptime(date_token, "%d-%b-%Y").date()
                except Exception:
                    pass
            wk_token = (dates_obj.get("oneWeekAgo") or "").strip()
            if wk_token:
                try:
                    snapshot["one_week_ago_date"] = datetime.strptime(wk_token, "%d-%b-%Y").date()
                except Exception:
                    pass
    except Exception:
        pass
    return snapshot

def _weekly_return_pct(close_s, one_week_ago_date=None):
    """Compute weekly % return aligned to NSE's oneWeekAgo date when available, else 5 trading days."""
    if close_s is None or close_s.empty or len(close_s) < 2:
        return None
    current = float(close_s.iloc[-1])
    if one_week_ago_date is not None:
        idx_dates = pd.Index([pd.Timestamp(d).date() for d in close_s.index])
        eligible = [i for i, d in enumerate(idx_dates) if d <= one_week_ago_date]
        if eligible:
            base = float(close_s.iloc[eligible[-1]])
            if base > 0:
                return ((current / base) - 1) * 100
    if len(close_s) >= 6:
        base = float(close_s.iloc[-6])
        if base > 0:
            return ((current / base) - 1) * 100
    if len(close_s) >= 5:
        base = float(close_s.iloc[-5])
        if base > 0:
            return ((current / base) - 1) * 100
    return None

def _fetch_latest_yf_quotes(tickers, raw_info_out=None):
    """Fetch latest regularMarketPrice and IST trade date via yfinance Ticker.info in parallel."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from datetime import datetime, timezone, timedelta

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    quotes = {}
    if not tickers:
        return quotes

    def _one(t):
        try:
            info = yf.Ticker(t).info
            rm_price = info.get("regularMarketPrice")
            rm_time = info.get("regularMarketTime")
            if rm_price is not None and float(rm_price) > 0 and rm_time:
                q_date = datetime.fromtimestamp(rm_time, ist_tz).date()
                return t, (q_date, float(rm_price)), info
        except Exception:
            pass
        return t, None, None

    with ThreadPoolExecutor(max_workers=min(16, len(tickers))) as ex:
        futs = [ex.submit(_one, t) for t in tickers]
        for fut in as_completed(futs):
            t, res, info = fut.result()
            if res is not None:
                quotes[t] = res
            if raw_info_out is not None and info is not None:
                raw_info_out[t] = info
    return quotes

def _extract_and_sync_close_map(df, tickers, raw_info_out=None):
    """Extract per-ticker 1d close Series and sync lagging tickers with latest regularMarketPrice."""
    from datetime import datetime, timezone, timedelta

    close_map = {}
    for t in tickers:
        try:
            close_s = None
            if isinstance(df.columns, pd.MultiIndex):
                if "Close" in df.columns.levels[0] and t in df["Close"].columns:
                    close_s = df["Close"][t].dropna()
                elif t in df.columns.levels[1]:
                    df_t = df.xs(t, axis=1, level=1)
                    if "Close" in df_t.columns:
                        close_s = df_t["Close"].dropna()
            elif "Close" in df.columns:
                close_s = df["Close"].dropna()
            elif t in df.columns:
                close_s = df[t].dropna()
            if close_s is not None and len(close_s) >= 5:
                close_map[t] = close_s
        except Exception:
            pass

    nse_snap = _fetch_nse_all_indices_snapshot()
    nse_session_date = nse_snap.get("session_date")
    target_date = nse_session_date or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    lagging_tickers = [
        t for t, s in close_map.items()
        if pd.Timestamp(s.index[-1]).date() < target_date
    ]
    quotes_map = _fetch_latest_yf_quotes(lagging_tickers, raw_info_out=raw_info_out) if lagging_tickers else {}

    synced_map = {}
    latest_dates = []
    for t, close_s in close_map.items():
        synced_s = _sync_series_with_latest_quote(close_s, t, quotes_map, nse_session_date)
        synced_map[t] = synced_s
        latest_dates.append(pd.Timestamp(synced_s.index[-1]).date())

    as_of_str = max(latest_dates).strftime("%d-%b-%Y") if latest_dates else None
    return synced_map, as_of_str

def _sync_series_with_latest_quote(close_s, ticker, quotes_map, nse_session_date=None):
    """Append latest regularMarketPrice onto a 1d close series when history lags NSE's latest session."""
    if close_s is None or close_s.empty:
        return close_s
    q = quotes_map.get(ticker)
    if not q:
        return close_s
    quote_date, quote_price = q
    last_bar_date = pd.Timestamp(close_s.index[-1]).date()
    if quote_date <= last_bar_date:
        return close_s
    if nse_session_date is not None and quote_date > nse_session_date:
        return close_s
    new_ts = pd.Timestamp(quote_date)
    if close_s.index.tz is not None:
        new_ts = new_ts.tz_localize(close_s.index.tz)
    updated = pd.concat([close_s, pd.Series([quote_price], index=[new_ts])])
    return updated[~updated.index.duplicated(keep="last")].sort_index()

@st.cache_data(ttl=180, show_spinner=False)
def get_sector_data():
    sector_mapping = {
        "NIFTY 50": "NIFTY 50",
        "BANK": "NIFTY BANK",
        "IT": "NIFTY IT",
        "AUTO": "NIFTY AUTO",
        "FMCG": "NIFTY FMCG",
        "PHARMA": "NIFTY PHARMA",
        "METAL": "NIFTY METAL",
        "ENERGY": "NIFTY ENERGY",
        "FINANCIAL SERVICES": "NIFTY FINANCIAL SERVICES",
        "REALTY": "NIFTY REALTY",
        "MEDIA": "NIFTY MEDIA",
        "PSU BANK": "NIFTY PSU BANK",
        "INFRASTRUCTURE": "NIFTY INFRASTRUCTURE",
        "COMMODITIES": "NIFTY COMMODITIES",
        "CONSUMPTION": "NIFTY INDIA CONSUMPTION",
        "MNC": "NIFTY MNC",
        "PSE": "NIFTY PSE"
    }

    data = {}

    # Method 1: Fetch official exchange sector returns directly from NSE allIndices
    nse_snap = _fetch_nse_all_indices_snapshot()
    nse_indices = nse_snap.get("indices", {})
    nse_session_date = nse_snap.get("session_date")
    def _safe_float(val, default=None):
        if val is None:
            return default
        s = str(val).replace(",", "").strip()
        if not s or s in ("-", "NA", "N/A"):
            return default
        try:
            return float(s)
        except ValueError:
            return default

    def _round_or_none(val):
        return round(val, 2) if val is not None else None

    try:
        for short_name, nse_name in sector_mapping.items():
            d = nse_indices.get(nse_name)
            if d:
                last = _safe_float(d.get("last"), 0.0)
                pct_d = _safe_float(d.get("percentChange"), None)
                w_val = _safe_float(d.get("oneWeekAgoVal"), 0.0)
                pct_w = ((last / w_val) - 1) * 100 if w_val and w_val > 0 and last and last > 0 else None
                pct_m = _safe_float(d.get("perChange30d"), None)
                pct_y = _safe_float(d.get("perChange365d"), None)

                data[short_name] = {
                    "Daily": _round_or_none(pct_d),
                    "Weekly": _round_or_none(pct_w),
                    "Monthly": _round_or_none(pct_m),
                    "Quarterly": None,
                    "Yearly": _round_or_none(pct_y)
                }
    except Exception:
        pass

    # Populate real 63-trading-day Quarterly returns from Yahoo Finance for all supported indices.
    # (MEDIA and COMMODITIES lack historical series on Yahoo Finance and remain None rather than fabricated.)
    if data and "NIFTY 50" in data:
        try:
            yf_pairs = [
                (s_name, yf_t) for s_name, yf_t in SECTORS.items()
                if s_name in data and yf_t not in ("^CNXMEDIA", "^CNXCMDT")
            ]
            yf_indices = [t for _, t in yf_pairs]
            df_q = yf.download(yf_indices, period="6mo", interval="1d", progress=False, threads=4)
            if not df_q.empty:
                c_df = df_q["Close"] if "Close" in df_q else df_q
                if isinstance(c_df, pd.Series):
                    c_df = c_df.to_frame(name=yf_indices[0])
                # Seed quotes from NSE allIndices (or yfinance regularMarketPrice) if 1d history lags
                idx_quotes = {}
                if nse_session_date is not None:
                    for s_name, yf_t in yf_pairs:
                        d_nse = nse_indices.get(sector_mapping[s_name])
                        last_nse = _safe_float(d_nse.get("last"), 0.0) if d_nse else 0.0
                        if last_nse and last_nse > 0:
                            idx_quotes[yf_t] = (nse_session_date, last_nse)
                missing_idx = [
                    yf_t for _, yf_t in yf_pairs
                    if yf_t in c_df.columns and not c_df[yf_t].dropna().empty
                    and (nse_session_date is None or pd.Timestamp(c_df[yf_t].dropna().index[-1]).date() < nse_session_date)
                    and yf_t not in idx_quotes
                ]
                if missing_idx:
                    idx_quotes.update(_fetch_latest_yf_quotes(missing_idx))
                for s_name, yf_t in yf_pairs:
                    if yf_t in c_df.columns:
                        s_series = _sync_series_with_latest_quote(
                            c_df[yf_t].dropna(), yf_t, idx_quotes, nse_session_date
                        )
                        if len(s_series) >= 64:
                            q_ret = round(float((s_series.iloc[-1] / s_series.iloc[-64]) - 1) * 100, 2)
                            data[s_name]["Quarterly"] = q_ret
        except Exception:
            pass
        if len(data) == len(sector_mapping):
            return data

    # Method 2: Fallback to Yahoo Finance batch download
    tickers = list(SECTORS.values())
    download_tickers = set(tickers)
    for s_name, syms in SECTOR_CONSTITUENTS.items():
        download_tickers.update(syms)

    batch_df = pd.DataFrame()
    for attempt in range(2):
        try:
            batch_df = yf.download(list(download_tickers), period="1y", interval="1d", progress=False, threads=4)
            if not batch_df.empty:
                break
        except Exception:
            pass

    close_df = pd.DataFrame()
    if not batch_df.empty:
        if isinstance(batch_df.columns, pd.MultiIndex):
            try:
                close_df = batch_df["Close"]
            except Exception:
                pass
        else:
            close_df = batch_df

    # Sync 1d index/stock series if yfinance 1d history lags NSE's latest session date
    from datetime import datetime, timezone, timedelta
    target_date = nse_session_date or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    if not close_df.empty:
        # Sync all lagging tickers in download_tickers (indices + constituents) so
        # constituent-fallback sectors don't get flagged as stale vs ^NSEI on cloud IPs.
        fb_candidates = [
            t for t in download_tickers
            if t in close_df.columns and not close_df[t].dropna().empty
            and pd.Timestamp(close_df[t].dropna().index[-1]).date() < target_date
        ]
        fb_quotes = _fetch_latest_yf_quotes(fb_candidates) if fb_candidates else {}
        if fb_quotes:
            close_df = close_df.copy()
            for t in fb_candidates:
                if t in fb_quotes:
                    synced = _sync_series_with_latest_quote(close_df[t].dropna(), t, fb_quotes, nse_session_date)
                    new_ts = synced.index[-1]
                    if new_ts not in close_df.index:
                        close_df = close_df.reindex(close_df.index.union([new_ts]))
                    close_df.loc[new_ts, t] = synced.iloc[-1]

    valid_dates = None
    if "^NSEI" in close_df.columns:
        valid_dates = close_df["^NSEI"].dropna().index
    elif not close_df.empty:
        valid_dates = close_df.dropna(how="all").index

    def _calc_metrics(s_series):
        if valid_dates is not None:
            s_series = s_series.reindex(valid_dates)
        s_series = s_series.dropna()
        if len(s_series) < 5:
            return None
        is_stale = False
        if valid_dates is not None and len(valid_dates) > 0:
            if s_series.index[-1] != valid_dates[-1]:
                is_stale = True
        return {
            "Daily":     float((s_series.iloc[-1] / s_series.iloc[-2])  - 1) * 100 if not is_stale and len(s_series) >= 2 else None,
            "Weekly":    _weekly_return_pct(s_series, nse_snap.get("one_week_ago_date")) if not is_stale else None,
            "Monthly":   float((s_series.iloc[-1] / s_series.iloc[-22]) - 1) * 100 if not is_stale and len(s_series) >= 22 else None,
            "Quarterly": float((s_series.iloc[-1] / s_series.iloc[-64]) - 1) * 100 if not is_stale and len(s_series) >= 64 else None,
            "Yearly":    float((s_series.iloc[-1] / s_series.iloc[0])   - 1) * 100 if not is_stale and len(s_series) >= 200 else None,
        }

    for name, ticker in SECTORS.items():
        if name in data:
            continue
        if ticker in close_df.columns:
            m = _calc_metrics(close_df[ticker])
            if m is not None and m["Weekly"] is not None:
                data[name] = {k: (round(v, 2) if v is not None else None) for k, v in m.items()}
                continue

        constituents = SECTOR_CONSTITUENTS.get(name, [])
        m_list = []
        for c_t in constituents:
            if c_t in close_df.columns:
                c_m = _calc_metrics(close_df[c_t])
                if c_m is not None:
                    m_list.append(c_m)

        if m_list:
            def _avg_key(key):
                vals = [x[key] for x in m_list if x[key] is not None]
                return round(sum(vals) / len(vals), 2) if vals else None
            data[name] = {
                "Daily":     _avg_key("Daily"),
                "Weekly":    _avg_key("Weekly"),
                "Monthly":   _avg_key("Monthly"),
                "Quarterly": _avg_key("Quarterly"),
                "Yearly":    _avg_key("Yearly"),
            }

    return data
@st.cache_data(ttl=300, show_spinner=False)
def fetch_rss_news(feed_url):
    feed = feedparser.parse(feed_url)
    entries = []
    for entry in feed.entries[:10]:
        entries.append({
            "Title": entry.title,
            "Link": entry.link,
            "Published": entry.published if hasattr(entry, 'published') else "Recent"
        })
    return entries

_BB_CNBC_RETENTION_SECONDS = 24 * 3600
_BB_CNBC_MAX_INGEST_AGE_SECONDS = 30 * 3600
_BB_CNBC_MAX_ITEMS_PER_BUCKET = 1000

def _bb_cnbc_cache_mtime():
    import os
    p = _bb_cnbc_cache_path()
    return os.path.getmtime(p) if os.path.exists(p) else 0

def _canonical_article_url(link):
    from urllib.parse import urlparse
    url = _extract_direct_article_url(link)
    if not url or "news.google.com" in url or "bing.com" in url:
        return ""
    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = (parsed.path or "").rstrip("/")
        if not host or not path:
            return ""
        return f"{host}{path}".lower()
    except Exception:
        return ""

@st.cache_data(ttl=300, show_spinner=False)
def fetch_et_rss_feeds_parallel():
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = {k: [] for k in ET_RSS_FEEDS}
    with ThreadPoolExecutor(max_workers=len(ET_RSS_FEEDS)) as ex:
        fut_map = {ex.submit(fetch_rss_news, url): name for name, url in ET_RSS_FEEDS.items()}
        for fut in as_completed(fut_map):
            name = fut_map[fut]
            try:
                results[name] = fut.result() or []
            except Exception:
                results[name] = []
    return results

def _bb_cnbc_cache_path():
    import os
    here = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
    return os.path.join(here, "bloomberg_cnbc_news_cache.json")

def _is_bloomberg_news_article(title):
    import re
    t = (title or "").strip()
    if not t:
        return False
    if re.search(
        r"(profile and biography|stock price quote|company profile|executive profile)",
        t,
        flags=re.IGNORECASE,
    ):
        return False
    if re.search(r"\b(ltd|inc|corp|plc|llc)\.?$", t, flags=re.IGNORECASE) and len(t.split()) <= 5:
        return False
    return True

def _escape_md_link_text(title):
    return (title or "").replace("[", "\\[").replace("]", "\\]")

def _extract_direct_article_url(link):
    from urllib.parse import urlparse, parse_qs
    url = (link or "").strip()
    if "bing.com/news/apiclick" in url:
        try:
            qs = parse_qs(urlparse(url).query)
            if qs.get("url"):
                return qs["url"][0].strip()
        except Exception:
            pass
    return url

def _clean_bloomberg_summary(raw_summary, title=""):
    import html, re
    if not raw_summary:
        return ""
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(raw_summary)))
    s = re.sub(r"\s+", " ", s).strip()
    # Reject known non-article boilerplate
    if re.search(
        r"(market data as of|data is subject to provider delays|cookie policy|subscribe to bloomberg|sign up for .* newsletter)",
        s,
        flags=re.IGNORECASE,
    ):
        return ""
    # Reject summaries that just repeat the headline
    norm_s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    norm_t = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    if not norm_s or len(s) < 80:
        return ""
    if norm_t and norm_s.startswith(norm_t) and (len(norm_s) - len(norm_t)) < 40:
        return ""
    return s

def _clean_news_title(title):
    import re
    t = (title or "").strip()
    t = re.sub(r"\s*[-|–]\s*(Bloomberg(?:\.com)?|CNBC(?:\.com)?)\s*$", "", t, flags=re.IGNORECASE)
    return t.strip()

def _news_dedupe_key(title, link):
    import re
    canon_url = _canonical_article_url(link)
    if canon_url:
        return f"url:{canon_url}"
    cleaned = _clean_news_title(title).lower()
    norm = re.sub(r"[^a-z0-9]+", " ", cleaned).strip()
    return f"title:{norm}" if norm else (link or "").strip().lower()

def _merge_news_entries(existing, incoming):
    merged = dict(existing)
    if incoming.get("regions") or existing.get("regions"):
        merged["regions"] = sorted(set(existing.get("regions", [])) | set(incoming.get("regions", [])))
    # Keep longest, richest summary
    inc_sum = incoming.get("summary", "") or ""
    ex_sum = existing.get("summary", "") or ""
    if len(inc_sum) > len(ex_sum):
        merged["summary"] = inc_sum
    # Prefer direct publisher link over redirect links
    ex_link = existing.get("link", "") or ""
    inc_link = incoming.get("link", "") or ""
    if ("news.google.com" in ex_link or "bing.com" in ex_link) and inc_link and "news.google.com" not in inc_link and "bing.com" not in inc_link:
        merged["link"] = inc_link
    elif not ex_link and inc_link:
        merged["link"] = inc_link
    # Track earliest first_seen_ts so 24h retention stays anchored to first display
    ex_seen = float(existing.get("first_seen_ts", existing.get("published_ts", 0)) or 0)
    inc_seen = float(incoming.get("first_seen_ts", incoming.get("published_ts", 0)) or 0)
    if ex_seen and inc_seen:
        merged["first_seen_ts"] = min(ex_seen, inc_seen)
    else:
        merged["first_seen_ts"] = ex_seen or inc_seen
    # Prefer newer published_ts and updated headline when the same article URL is revised
    ex_pub = float(existing.get("published_ts", 0) or 0)
    inc_pub = float(incoming.get("published_ts", 0) or 0)
    if inc_pub > ex_pub:
        merged["published_ts"] = inc_pub
        if incoming.get("title"):
            merged["title"] = incoming["title"]
    return merged

def _parse_rss_timestamp(entry, fallback_ts):
    import calendar
    from datetime import timezone
    from email.utils import parsedate_to_datetime
    for field in ("published", "updated"):
        raw = getattr(entry, field, None)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).timestamp()
            except Exception:
                pass
    for field in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, field, None)
        if parsed:
            try:
                return float(calendar.timegm(parsed))
            except Exception:
                pass
    return float(fallback_ts)

def _format_ist_datetime(ts):
    from datetime import datetime, timezone, timedelta
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    return datetime.fromtimestamp(float(ts), tz=ist_tz).strftime("%d %b %Y, %I:%M %p IST")

def _classify_bloomberg_regions(title, summary="", source_name=""):
    import re
    text = f"{title or ''} {summary or ''}"
    india_pattern = (
        r"\b(india|indian|indians|rbi|reserve bank of india|nifty|sensex|nse|bse|sebi|"
        r"rupee|inr|modi|narendra modi|mumbai|new delhi|delhi|bengaluru|bangalore|"
        r"chennai|hyderabad|kolkata|tata|reliance|ambani|adani|infosys|tcs|wipro|"
        r"hdfc|icici|sbi|kotak|bharti|airtel|bajaj|mahindra|larsen|itc|zomato|"
        r"swiggy|flipkart|paytm|jio|hindustan|bharat)\b"
    )
    us_ci_pattern = (
        r"\b(united states|america|american|americans|federal reserve|powell|fomc|"
        r"wall street|treasury|treasuries|s&p\s*500|s&p|nasdaq|dow jones|dow|"
        r"white house|trump|donald trump|biden|congress|senate|house of representatives|"
        r"capitol hill|pentagon|nyse|dollar|usd|california|new york|washington|texas|"
        r"tariff|tariffs|silicon valley|jd vance|vance|rubio|bessent|lutnick)\b"
    )
    us_cs_pattern = r"\b(?:US|U\.S\.|USA|U\.S\.A\.|Fed|SEC)\b(?!\$)"

    regions = []
    if re.search(india_pattern, text, flags=re.IGNORECASE):
        regions.append("India")
    if re.search(us_ci_pattern, text, flags=re.IGNORECASE) or re.search(us_cs_pattern, text):
        regions.append("US")
    return regions

def _fetch_raw_rss_entries(url, timeout=10):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return feedparser.parse(raw).entries or []

def _load_bb_cnbc_store():
    import json, os
    empty = {
        "bloomberg": {},
        "cnbc": {"top": {}, "trending": {}, "latest": {}, "technology": {}},
    }
    path = _bb_cnbc_cache_path()
    if not os.path.exists(path):
        return empty
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return empty
        data.setdefault("bloomberg", {})
        cnbc = data.setdefault("cnbc", {})
        for k in ("top", "trending", "latest", "technology"):
            cnbc.setdefault(k, {})
        return data
    except Exception:
        return empty

def _save_bb_cnbc_store(store):
    import json, os
    path = _bb_cnbc_cache_path()
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass

def _prune_and_sort_bucket(bucket, now_ts):
    kept = {}
    for item in bucket.values():
        if not isinstance(item, dict):
            continue
        pub_ts = float(item.get("published_ts", 0) or 0)
        seen_ts = float(item.get("first_seen_ts", pub_ts) or pub_ts)
        # Retain if published within last 24h OR displayed on the tab for less than 24h
        if (now_ts - pub_ts) >= _BB_CNBC_RETENTION_SECONDS and (now_ts - seen_ts) >= _BB_CNBC_RETENTION_SECONDS:
            continue
        canon_key = _news_dedupe_key(item.get("title", ""), item.get("link", ""))
        if canon_key in kept:
            kept[canon_key] = _merge_news_entries(kept[canon_key], item)
        else:
            kept[canon_key] = dict(item)
    sorted_items = sorted(kept.items(), key=lambda kv: float(kv[1].get("published_ts", 0) or 0), reverse=True)
    # Only apply safety cap if bucket exceeds ceiling; never drop items unnecessarily
    if len(sorted_items) > _BB_CNBC_MAX_ITEMS_PER_BUCKET:
        sorted_items = sorted_items[:_BB_CNBC_MAX_ITEMS_PER_BUCKET]
    return dict(sorted_items)

def _format_bucket_list(bucket):
    items = []
    for item in bucket.values():
        pub_ts = float(item.get("published_ts", 0))
        items.append({
            "Title": item.get("title", ""),
            "Link": item.get("link", ""),
            "Summary": item.get("summary", ""),
            "PublishedTS": pub_ts,
            "PublishedIST": _format_ist_datetime(pub_ts) if pub_ts else "Time unavailable",
            "Regions": item.get("regions", []),
            "Source": item.get("source", ""),
        })
    items.sort(key=lambda x: x["PublishedTS"], reverse=True)
    return items

@st.cache_data(show_spinner=False)
def load_cached_bloomberg_cnbc_news(_cache_mtime):
    """Instant disk-cache loader (no network requests) so initial browser render stays fast."""
    import time
    now_ts = time.time()
    store = _load_bb_cnbc_store()
    bb_pruned = {
        k: v for k, v in _prune_and_sort_bucket(store["bloomberg"], now_ts).items()
        if _is_bloomberg_news_article(v.get("title", "")) and _clean_bloomberg_summary(v.get("summary", ""), v.get("title", ""))
    }
    cnbc_pruned = {
        b: _prune_and_sort_bucket(store["cnbc"][b], now_ts)
        for b in ("top", "trending", "latest", "technology")
    }
    meta = store.get("meta", {}) if isinstance(store.get("meta"), dict) else {}
    updated_ts = float(meta.get("updated_ts", 0) or _cache_mtime or 0)
    return {
        "bloomberg": _format_bucket_list(bb_pruned),
        "cnbc": {b: _format_bucket_list(cnbc_pruned[b]) for b in ("top", "trending", "latest", "technology")},
        "updated_ist": _format_ist_datetime(updated_ts) if updated_ts else "Not fetched yet",
        "failed_feeds": meta.get("failed_feeds", []),
        "has_cache": bool(bb_pruned or any(cnbc_pruned.values())),
    }

@st.cache_data(ttl=300, show_spinner=False)
def get_bloomberg_cnbc_news():
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    now_ts = time.time()
    store = _load_bb_cnbc_store()

    # Build fetch jobs: (kind, bucket_name, label, url)
    jobs = []
    for label, url in BLOOMBERG_RSS_FEEDS.items():
        jobs.append(("bloomberg", "bloomberg", label, url))

    # Deduplicate CNBC URL fetches across buckets
    cnbc_url_to_buckets = {}
    for bucket_name, urls in CNBC_RSS_FEEDS.items():
        for url in urls:
            cnbc_url_to_buckets.setdefault(url, []).append(bucket_name)
    for url, buckets in cnbc_url_to_buckets.items():
        jobs.append(("cnbc", tuple(buckets), url, url))

    fetched = []
    failed_feeds = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        future_map = {ex.submit(_fetch_raw_rss_entries, url, 6): job for job in jobs for url in (job[3],)}
        for fut in as_completed(future_map):
            job = future_map[fut]
            try:
                entries = fut.result()
            except Exception:
                entries = []
                failed_feeds.append(job[2] if job[0] == "bloomberg" else f"CNBC ({','.join(job[1])})")
            fetched.append((job, entries))

    # Ingest Bloomberg items (US, India, and related to India) — require substantive summary
    bb_bucket = store["bloomberg"]
    for job, entries in fetched:
        if job[0] != "bloomberg":
            continue
        source_label = job[2]
        for entry in entries:
            raw_title = getattr(entry, "title", "") or ""
            title = _clean_news_title(raw_title)
            link = _extract_direct_article_url(getattr(entry, "link", "") or "")
            raw_summary = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
            summary = _clean_bloomberg_summary(raw_summary, title)
            if not title or not link or not _is_bloomberg_news_article(title) or not summary:
                continue
            regions = _classify_bloomberg_regions(title, summary, source_label)
            if not regions:
                continue
            pub_ts = _parse_rss_timestamp(entry, now_ts)
            key = _news_dedupe_key(title, link)
            if key not in bb_bucket and (now_ts - pub_ts) > _BB_CNBC_MAX_INGEST_AGE_SECONDS:
                continue
            incoming = {
                "title": title,
                "link": link,
                "summary": summary,
                "published_ts": pub_ts,
                "first_seen_ts": now_ts,
                "regions": sorted(regions),
                "source": source_label,
            }
            bb_bucket[key] = _merge_news_entries(bb_bucket[key], incoming) if key in bb_bucket else incoming

    # Ingest CNBC items into top, trending, latest, technology
    cnbc_results_by_url = {job[3]: entries for job, entries in fetched if job[0] == "cnbc"}
    for bucket_name, urls in CNBC_RSS_FEEDS.items():
        bucket = store["cnbc"][bucket_name]
        # For trending, use Google News trending feed if available; otherwise fallback feeds
        effective_urls = urls
        if bucket_name == "trending":
            primary_entries = cnbc_results_by_url.get(urls[0], [])
            effective_urls = [urls[0]] if primary_entries else urls[1:]
        for url in effective_urls:
            entries = cnbc_results_by_url.get(url, [])
            for entry in entries:
                raw_title = getattr(entry, "title", "") or ""
                title = _clean_news_title(raw_title)
                link = (getattr(entry, "link", "") or "").strip()
                if not title or not link:
                    continue
                pub_ts = _parse_rss_timestamp(entry, now_ts)
                key = _news_dedupe_key(title, link)
                if key not in bucket and (now_ts - pub_ts) > _BB_CNBC_MAX_INGEST_AGE_SECONDS:
                    continue
                incoming = {
                    "title": title,
                    "link": link,
                    "published_ts": pub_ts,
                    "first_seen_ts": now_ts,
                    "regions": [],
                    "source": "CNBC",
                }
                bucket[key] = _merge_news_entries(bucket[key], incoming) if key in bucket else incoming

    # Enforce >= 24h retention, canonical URL dedupe, and persist
    store["bloomberg"] = {
        k: v for k, v in _prune_and_sort_bucket(store["bloomberg"], now_ts).items()
        if _is_bloomberg_news_article(v.get("title", "")) and _clean_bloomberg_summary(v.get("summary", ""), v.get("title", ""))
    }
    for bucket_name in ("top", "trending", "latest", "technology"):
        store["cnbc"][bucket_name] = _prune_and_sort_bucket(store["cnbc"][bucket_name], now_ts)
    store["meta"] = {
        "updated_ts": now_ts,
        "failed_feeds": sorted(set(failed_feeds)),
    }
    _save_bb_cnbc_store(store)

    return {
        "bloomberg": _format_bucket_list(store["bloomberg"]),
        "cnbc": {
            "top": _format_bucket_list(store["cnbc"]["top"]),
            "trending": _format_bucket_list(store["cnbc"]["trending"]),
            "latest": _format_bucket_list(store["cnbc"]["latest"]),
            "technology": _format_bucket_list(store["cnbc"]["technology"]),
        },
        "updated_ist": _format_ist_datetime(now_ts),
        "failed_feeds": store["meta"]["failed_feeds"],
        "has_cache": True,
    }

@st.cache_data(ttl=300, show_spinner=False)
def get_stock_data_daily():
    df = yf.download(NIFTY_50, period="1y", interval="1d", progress=False, threads=2)
    return df

@st.cache_data(ttl=3600, show_spinner=False)
def get_stock_data_weekly():
    df = yf.download(NIFTY_50, period="2y", interval="1wk", progress=False, threads=2)
    return df

@st.cache_data(ttl=1790, show_spinner=False)
def get_dhamala_stocks(tickers):
    import requests
    from datetime import datetime
    from concurrent.futures import ThreadPoolExecutor, as_completed
    data = yf.download(tickers, period="5d", progress=False, threads=2)
    if data.empty:
        return []
    
    closes = data['Close']
    candidates = []
    
    for ticker in tickers:
        try:
            if isinstance(closes, pd.DataFrame):
                if ticker not in closes.columns:
                    continue
                col_data = closes[ticker].dropna()
            elif isinstance(closes, pd.Series):
                col_data = closes.dropna()
            else:
                continue
            if len(col_data) >= 2:
                curr_close = float(col_data.iloc[-1])
                prev_close = float(col_data.iloc[-2])
                if prev_close <= 0:
                    continue
                pct_change = (curr_close / prev_close) - 1
                
                if pct_change >= 0.03:
                    candidates.append({"symbol": ticker, "change_pct": pct_change * 100})
        except Exception:
            continue

    def fetch_data(cand):
        ticker = cand["symbol"]
        symbol_no_ns = ticker.replace(".NS", "")
        
        try:
            info = yf.Ticker(ticker).fast_info
            mcap = info.get('marketCap', 0)
            if mcap:
                mcap_cr = mcap / 10000000
                if mcap_cr >= 80000: cap_category = 'Large Cap'
                elif mcap_cr >= 25000: cap_category = 'Mid Cap'
                elif mcap_cr >= 5000: cap_category = 'Small Cap'
                else: cap_category = 'Micro Cap'
            else:
                cap_category = 'Micro Cap'
        except:
            cap_category = 'Micro Cap'
            
        if cap_category == 'Micro Cap':
            return None

        cand["category"] = cap_category
        
        try:
            hist = yf.Ticker(ticker).history(period="1y")
            if not hist.empty and len(hist) >= 14:
                import ta
                import pandas as pd
                close_series = hist['Close'].iloc[:, 0] if isinstance(hist['Close'], pd.DataFrame) else hist['Close']
                close_series = close_series.dropna()
                rsi_d = ta.momentum.RSIIndicator(close_series, window=14).rsi().iloc[-1]
                curr_price = close_series.iloc[-1]
                
                dma_200 = close_series.rolling(window=200).mean().iloc[-1] if len(close_series) >= 200 else None
                
                hist_w = close_series.resample('W').last().dropna()
                rsi_w = ta.momentum.RSIIndicator(hist_w, window=14).rsi().iloc[-1] if len(hist_w) >= 14 else None
                
                flags = []
                if pd.notna(rsi_d) and rsi_d < 40: flags.append("Daily RSI < 40")
                if pd.notna(rsi_w) and rsi_w < 40: flags.append("Weekly RSI < 40")
                if pd.notna(dma_200) and pd.notna(curr_price) and curr_price < dma_200: flags.append("Price < 200 DMA")
                
                cand["tech_flag_str"] = " | ".join(flags) if flags else ""
            else:
                cand["tech_flag_str"] = ""
        except Exception:
            cand["tech_flag_str"] = ""
        
        news_url = f"https://news-headlines.tradingview.com/headlines/?category=stock&symbol=NSE:{symbol_no_ns}"
        try:
            resp = requests.get(news_url, timeout=5)
            news_data = resp.json()
            news_list = []
            for item in news_data[:3]:
                pub = item.get("published", "")
                if isinstance(pub, (int, float)):
                    pub_str = datetime.fromtimestamp(pub).strftime('%Y-%m-%d %H:%M')
                else:
                    pub_str = str(pub)
                item_link = item.get("link")
                if not item_link:
                    story = item.get("storyPath", "")
                    if story:
                        item_link = f"https://www.tradingview.com{story}"
                    else:
                        item_link = f"https://in.tradingview.com/symbols/NSE-{symbol_no_ns}/news/"
                news_list.append({
                    "title": item.get("title", ""),
                    "link": item_link,
                    "published": pub_str
                })
            cand["news"] = news_list
        except Exception:
            cand["news"] = []
            
        return cand

    fetched = []
    with ThreadPoolExecutor(max_workers=20) as executor:
        futs = [executor.submit(fetch_data, c) for c in candidates]
        for f in as_completed(futs):
            res = f.result()
            if res is not None:
                fetched.append(res)
            
    fetched.sort(key=lambda x: x["change_pct"], reverse=True)
    
    results = fetched

    return results

@st.cache_data(ttl=300, show_spinner=False)
def get_usa_indices_data():
    """Fetch live data and technicals for Russell 1000 and Nasdaq 100."""
    indices = {
        "Nasdaq 100": {"symbol": "^NDX", "fallback": "QQQ", "name": "Nasdaq 100"},
        "Russell 1000": {"symbol": "^RUI", "fallback": "IWB", "name": "Russell 1000"}
    }
    result = {}
    for key, cfg in indices.items():
        try:
            df = yf.download(cfg["symbol"], period="1y", progress=False)
            if df.empty or len(df) < 5:
                df = yf.download(cfg["fallback"], period="1y", progress=False)
            if not df.empty and len(df) >= 2:
                close = df['Close'].iloc[:, 0] if isinstance(df['Close'], pd.DataFrame) else df['Close']
                curr = float(close.iloc[-1])
                prev = float(close.iloc[-2])
                chg = curr - prev
                pct = (chg / prev) * 100
                rsi = float(ta.momentum.RSIIndicator(close, window=14).rsi().iloc[-1]) if len(close) >= 14 else None
                dma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else None
                dma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else None
                ath = float(close.max())
                ath_dist = ((curr - ath) / ath) * 100
                low52 = float(close.min())
                high52 = ath
                result[key] = {
                    "price": curr,
                    "change": chg,
                    "change_pct": pct,
                    "rsi": round(rsi, 1) if rsi is not None else "—",
                    "dma50": round(dma50, 2) if dma50 is not None else "—",
                    "dma200": round(dma200, 2) if dma200 is not None else "—",
                    "ath_dist": round(ath_dist, 2) if ath_dist is not None else "—",
                    "low52": round(low52, 2),
                    "high52": round(high52, 2)
                }
        except Exception:
            pass
    return result


@st.cache_data(ttl=300, show_spinner=False)
def get_us_market_levels():
    """Fetch live data and technicals for S&P 500, Nasdaq, Dow Jones, US VIX, S&P RSI, % from ATH, and 10Y Treasury."""
    res = {
        "S&P 500": "N/A",
        "NASDAQ": "N/A",
        "DOW JONES": "N/A",
        "US VIX": "N/A",
        "S&P RSI": "N/A",
        "S&P % to ATH": "N/A",
        "10Y YIELD": "N/A"
    }
    try:
        tickers = ['^GSPC', '^IXIC', '^DJI', '^TNX']
        df = yf.download(tickers, period='1y', interval='1d', progress=False)
        if not df.empty and 'Close' in df:
            # 1. S&P 500
            if '^GSPC' in df['Close']:
                close = df['Close']['^GSPC'].dropna()
                if len(close) >= 2:
                    curr = float(close.iloc[-1])
                    prev = float(close.iloc[-2])
                    if prev > 0:
                        diff = curr - prev
                        pct = (diff / prev) * 100.0
                        sign = "+" if diff >= 0 else ""
                        color = "#00e676" if diff >= 0 else "#ff5252"
                        res["S&P 500"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"
                    
                    # True intraday ATH (fallback to 1Y High if max history unavailable)
                    ath = None
                    try:
                        sp_max = yf.Ticker('^GSPC').history(period='max')
                        if not sp_max.empty and 'High' in sp_max:
                            ath = float(sp_max['High'].dropna().max())
                    except Exception:
                        pass
                    if not ath or ath <= 0:
                        ath = float(df['High']['^GSPC'].dropna().max()) if ('High' in df and '^GSPC' in df['High']) else float(close.max())
                    if ath > 0:
                        dist = ((curr - ath) / ath) * 100.0
                        d_color = "#00e676" if dist >= -2.0 else ("#fbbf24" if dist >= -6.0 else "#ff5252")
                        res["S&P % to ATH"] = f"{dist:.2f}%<div style='font-size:11px;font-weight:600;color:{d_color};margin-top:2px;'>ATH: {ath:,.0f}</div>"
                    
                    # RSI
                    if len(close) >= 14:
                        rsi_series = ta.momentum.RSIIndicator(close=close, window=14).rsi().dropna()
                        if not rsi_series.empty:
                            rsi = float(rsi_series.iloc[-1])
                            r_status = "Overbought" if rsi >= 70 else ("Oversold" if rsi <= 30 else "Neutral")
                            r_color = "#ff5252" if rsi >= 70 else ("#00e676" if rsi <= 30 else "#93c5fd")
                            res["S&P RSI"] = f"{rsi:.1f}<div style='font-size:11px;font-weight:600;color:{r_color};margin-top:2px;'>{r_status}</div>"

            # 2. NASDAQ
            if '^IXIC' in df['Close']:
                close = df['Close']['^IXIC'].dropna()
                if len(close) >= 2:
                    curr = float(close.iloc[-1])
                    prev = float(close.iloc[-2])
                    if prev > 0:
                        diff = curr - prev
                        pct = (diff / prev) * 100.0
                        sign = "+" if diff >= 0 else ""
                        color = "#00e676" if diff >= 0 else "#ff5252"
                        res["NASDAQ"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"

            # 3. DOW JONES
            if '^DJI' in df['Close']:
                close = df['Close']['^DJI'].dropna()
                if len(close) >= 2:
                    curr = float(close.iloc[-1])
                    prev = float(close.iloc[-2])
                    if prev > 0:
                        diff = curr - prev
                        pct = (diff / prev) * 100.0
                        sign = "+" if diff >= 0 else ""
                        color = "#00e676" if diff >= 0 else "#ff5252"
                        res["DOW JONES"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"

            # 4. US VIX
            if '^VIX' in df['Close']:
                close = df['Close']['^VIX'].dropna()
                if len(close) >= 2:
                    curr = float(close.iloc[-1])
                    prev = float(close.iloc[-2])
                    if prev > 0:
                        diff = curr - prev
                        pct = (diff / prev) * 100.0
                        sign = "+" if diff >= 0 else ""
                        color = "#00e676" if diff <= 0 else "#ff5252"
                        res["US VIX"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"

            # 5. 10Y YIELD
            if '^TNX' in df['Close']:
                close = df['Close']['^TNX'].dropna()
                if len(close) >= 2:
                    curr = float(close.iloc[-1])
                    prev = float(close.iloc[-2])
                    diff = curr - prev
                    color = "#fbbf24" if diff >= 0 else "#38bdf8"
                    res["10Y YIELD"] = f"{curr:.3f}%<div style='font-size:11px;font-weight:600;color:{color};margin-top:2px;'>{diff*100:+.1f} bps</div>"
    except Exception:
        pass
    return res


@st.cache_data(ttl=300, show_spinner=False)
def get_us_futures_data():
    """Fetch live data for Dow Futures (YM=F) and Nasdaq Futures (NQ=F)."""
    res = {"DOW": None, "NASDAQ": None}
    try:
        df = yf.download(['YM=F', 'NQ=F'], period='5d', interval='1d', progress=False)
        if not df.empty and 'Close' in df:
            for sym, key in [('YM=F', 'DOW'), ('NQ=F', 'NASDAQ')]:
                try:
                    if sym in df['Close']:
                        close = df['Close'][sym].dropna()
                        if len(close) >= 2:
                            curr = float(close.iloc[-1])
                            prev = float(close.iloc[-2])
                            diff = curr - prev
                            pct = (diff / prev) * 100.0
                            res[key] = {
                                "price": curr,
                                "change": diff,
                                "pct": pct
                            }
                except Exception:
                    pass
    except Exception:
        pass
    return res


@st.cache_data(ttl=600, show_spinner=False)
def get_cme_fedwatch_data():
    """Calculate CME FedWatch probabilities for the next upcoming FOMC meeting using Fed Funds futures."""
    import calendar
    import math
    from datetime import date, datetime, timezone
    import requests

    fomc_dates = [
        date(2026, 12, 9),
        date(2027, 1, 27),
        date(2027, 3, 17),
        date(2027, 4, 28),
        date(2027, 6, 9),
        date(2027, 7, 28),
        date(2027, 9, 15),
        date(2027, 10, 27),
        date(2027, 12, 8),
    ]
    month_codes = {1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M", 7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z"}

    today = datetime.now(timezone.utc).date()
    next_meeting = next((d for d in fomc_dates if d >= today), None)
    if next_meeting is None:
        return None

    effr = None
    target_low = None
    target_high = None
    try:
        def _fetch_fred_latest(series_id):
            r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}", timeout=6)
            if r.status_code == 200:
                df_fred = pd.read_csv(io.StringIO(r.text))
                if not df_fred.empty and series_id in df_fred.columns:
                    s_vals = pd.to_numeric(df_fred[series_id], errors="coerce").dropna()
                    if not s_vals.empty:
                        return float(s_vals.iloc[-1])
            return None

        v_effr = _fetch_fred_latest("DFF")
        if v_effr is not None and 0.0 < v_effr < 20.0:
            effr = v_effr
        v_high = _fetch_fred_latest("DFEDTARU")
        if v_high is not None and 0.0 <= v_high < 20.0:
            target_high = v_high
        v_low = _fetch_fred_latest("DFEDTARL")
        if v_low is not None and 0.0 <= v_low < 20.0:
            target_low = v_low
    except Exception:
        pass

    if effr is None or target_low is None or target_high is None:
        return None

    days_in_month = calendar.monthrange(next_meeting.year, next_meeting.month)[1]
    remaining_days = max(days_in_month - next_meeting.day, 1)

    # For late-month meetings (<10 days remaining), use the full following month contract
    # to avoid amplifying a few bps of futures noise by days_in_month / remaining_days.
    use_next_month = remaining_days < 10
    if use_next_month:
        nm_month = 1 if next_meeting.month == 12 else next_meeting.month + 1
        nm_year = next_meeting.year + 1 if next_meeting.month == 12 else next_meeting.year
        fut_ticker = f"ZQ{month_codes[nm_month]}{str(nm_year)[-2:]}.CBT"
    else:
        fut_ticker = f"ZQ{month_codes[next_meeting.month]}{str(next_meeting.year)[-2:]}.CBT"

    fut_price = None
    for tk_sym in (fut_ticker, "ZQ=F"):
        try:
            tk = yf.Ticker(tk_sym)
            p = tk.info.get("regularMarketPrice")
            if not p or p < 80:
                h = tk.history(period="5d")
                if not h.empty:
                    p = float(h["Close"].dropna().iloc[-1])
            if p and p > 80:
                fut_price = float(p)
                break
        except Exception:
            pass

    if fut_price is None:
        return None

    r_implied = 100.0 - fut_price
    if use_next_month:
        r_end = r_implied
    else:
        r_end = (days_in_month * r_implied - next_meeting.day * effr) / remaining_days
    delta = r_end - effr

    sigma = 0.11
    w_ease = math.exp(-0.5 * ((delta - (-0.25)) / sigma) ** 2)
    w_hold = math.exp(-0.5 * ((delta - 0.0) / sigma) ** 2)
    w_hike = math.exp(-0.5 * ((delta - 0.25) / sigma) ** 2)
    total = w_ease + w_hold + w_hike

    ease_pct = round((w_ease / total) * 100.0, 1)
    no_change_pct = round((w_hold / total) * 100.0, 1)
    hike_pct = round(100.0 - ease_pct - no_change_pct, 1)
    if hike_pct < 0:
        hike_pct = 0.0

    outcomes = [
        {"name": "Ease", "val": ease_pct, "label": "Rate Cut (-25 bps)"},
        {"name": "No Change", "val": no_change_pct, "label": f"Hold ({target_low:.2f}% - {target_high:.2f}%)"},
        {"name": "Hike", "val": hike_pct, "label": "Rate Hike (+25 bps)"}
    ]
    biggest = max(outcomes, key=lambda x: x["val"])

    return {
        "ease_pct": ease_pct,
        "no_change_pct": no_change_pct,
        "hike_pct": hike_pct,
        "biggest": biggest["name"],
        "biggest_val": biggest["val"],
        "biggest_label": biggest["label"],
        "target_range": f"{target_low:.2f}% - {target_high:.2f}%",
        "effr": f"{effr:.2f}%",
        "implied_rate": f"{r_implied:.2f}%",
        "meeting": next_meeting.strftime("%b %d, %Y")
    }

@st.cache_data(ttl=1790, show_spinner=False)
def get_usa_dhamala_stocks(tickers, index_map=None):
    """Screen Russell 1000 & Nasdaq 100 stocks up 3%+ today with RSI, DMA & TradingView news."""
    import requests
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from datetime import datetime
    
    if index_map is None:
        index_map = {}
        
    data = yf.download(tickers, period="5d", progress=False, threads=4)
    if data.empty:
        return []
        
    closes = data['Close']
    candidates = []
    
    for ticker in tickers:
        try:
            if isinstance(closes, pd.DataFrame):
                if ticker not in closes.columns:
                    continue
                col_data = closes[ticker].dropna()
            elif isinstance(closes, pd.Series):
                col_data = closes.dropna()
            else:
                continue

            if len(col_data) >= 2:
                curr_close = float(col_data.iloc[-1])
                prev_close = float(col_data.iloc[-2])
                if prev_close <= 0:
                    continue
                pct_change = (curr_close / prev_close) - 1
                if pct_change >= 0.03:
                    candidates.append({
                        "symbol": ticker,
                        "change_pct": pct_change * 100,
                        "curr_price": curr_close,
                        "indices": index_map.get(ticker, ["Russell 1000"])
                    })
        except Exception:
            continue

    def fetch_usa_data(cand):
        ticker = cand["symbol"]
        try:
            info = yf.Ticker(ticker).fast_info
            mcap = info.get('marketCap', 0)
            ex = info.get('exchange', '')
        except Exception:
            mcap = 0
            ex = ''
            
        # Market Cap categorization for US stocks:
        # Large Cap >= $10B, Mid Cap >= $2B, Small Cap >= $300M, Micro Cap < $300M
        if mcap and mcap > 0:
            if mcap >= 10_000_000_000:
                cap_category = 'Large Cap'
            elif mcap >= 2_000_000_000:
                cap_category = 'Mid Cap'
            elif mcap >= 300_000_000:
                cap_category = 'Small Cap'
            else:
                cap_category = 'Micro Cap'
        else:
            # Fallback for established index constituents
            if "Nasdaq 100" in cand.get("indices", []):
                cap_category = 'Large Cap'
            else:
                cap_category = 'Mid Cap'
            
        if cap_category == 'Micro Cap':
            return None
            
        cand["category"] = cap_category
        cand["market_cap"] = mcap
        
        # Determine exchange prefix for TradingView
        ex_str = str(ex).upper()
        if any(x in ex_str for x in ['NMS', 'NGM', 'NCM', 'NAS']):
            tv_ex = 'NASDAQ'
        elif any(x in ex_str for x in ['NYQ', 'NYSE']):
            tv_ex = 'NYSE'
        elif any(x in ex_str for x in ['ASE', 'AMX']):
            tv_ex = 'AMEX'
        else:
            tv_ex = 'NASDAQ'
        cand["exchange"] = tv_ex
        
        # Technicals: RSI & DMA
        try:
            hist = yf.Ticker(ticker).history(period="1y")
            if not hist.empty and len(hist) >= 14:
                import ta
                close_series = hist['Close'].iloc[:, 0] if isinstance(hist['Close'], pd.DataFrame) else hist['Close']
                close_series = close_series.dropna()
                rsi_d = ta.momentum.RSIIndicator(close_series, window=14).rsi().iloc[-1]
                curr_price = close_series.iloc[-1]
                
                dma_200 = close_series.rolling(window=200).mean().iloc[-1] if len(close_series) >= 200 else None
                dma_50 = close_series.rolling(window=50).mean().iloc[-1] if len(close_series) >= 50 else None
                
                hist_w = close_series.resample('W').last().dropna()
                rsi_w = ta.momentum.RSIIndicator(hist_w, window=14).rsi().iloc[-1] if len(hist_w) >= 14 else None
                
                flags = []
                if pd.notna(rsi_d) and rsi_d < 40: flags.append("Daily RSI < 40")
                if pd.notna(rsi_w) and rsi_w < 40: flags.append("Weekly RSI < 40")
                if pd.notna(dma_200) and pd.notna(curr_price) and curr_price < dma_200: flags.append("Price < 200 DMA")
                
                cand["rsi_d"] = round(rsi_d, 1) if pd.notna(rsi_d) else None
                cand["rsi_w"] = round(rsi_w, 1) if pd.notna(rsi_w) else None
                cand["dma_50"] = round(dma_50, 2) if pd.notna(dma_50) else None
                cand["dma_200"] = round(dma_200, 2) if pd.notna(dma_200) else None
                cand["curr_price"] = round(curr_price, 2) if pd.notna(curr_price) else cand.get("curr_price", 0)
                cand["tech_flag_str"] = " | ".join(flags) if flags else ""
            else:
                cand["tech_flag_str"] = ""
        except Exception:
            cand["tech_flag_str"] = ""
            
        # Latest 3 news from Tradingview portal
        news_list = []
        for ex_try in [tv_ex, 'NASDAQ', 'NYSE']:
            url = f"https://news-headlines.tradingview.com/headlines/?category=stock&symbol={ex_try}:{ticker.replace('-', '.')}"
            try:
                resp = requests.get(url, timeout=4)
                if resp.status_code == 200:
                    data = resp.json()
                    if data:
                        for item in data[:3]:
                            pub = item.get("published", "")
                            if isinstance(pub, (int, float)):
                                pub_str = datetime.fromtimestamp(pub).strftime('%Y-%m-%d %H:%M')
                            else:
                                pub_str = str(pub)
                            
                            # Construct direct link: external link -> storyPath -> symbols news page
                            item_link = item.get("link")
                            if not item_link:
                                story = item.get("storyPath", "")
                                if story:
                                    item_link = f"https://www.tradingview.com{story}"
                                else:
                                    item_link = f"https://www.tradingview.com/symbols/{ex_try}-{ticker}/news/"
                                    
                            news_list.append({
                                "title": item.get("title", ""),
                                "link": item_link,
                                "published": pub_str
                            })
                        cand["exchange"] = ex_try
                        break
            except Exception:
                pass
        cand["news"] = news_list
        return cand

    fetched = []
    with ThreadPoolExecutor(max_workers=20) as executor:
        futs = [executor.submit(fetch_usa_data, c) for c in candidates]
        for f in as_completed(futs):
            res = f.result()
            if res is not None:
                fetched.append(res)
                
    fetched.sort(key=lambda x: x["change_pct"], reverse=True)
    return fetched

@st.cache_data(ttl=3600, show_spinner=False)
def get_nifty500_weekly_rsi_scan():
    """Scan Nifty 500 universe for stocks with weekly RSI < 40 and price above 200-DMA.
    Single 2Y daily download — resampled to weekly for RSI, used directly for 200-DMA."""
    tickers = get_nifty500_tickers()
    # One download instead of two: 2Y daily covers both weekly RSI and 200-DMA needs
    daily_df = yf.download(tickers, period="2y", interval="1d", progress=False, threads=2)
    candidates = []
    for t in tickers:
        try:
            if isinstance(daily_df.columns, pd.MultiIndex):
                if t not in daily_df.columns.get_level_values(1): continue
                d_df = daily_df.xs(t, axis=1, level=1).dropna()
            else:
                d_df = daily_df.dropna()
            if len(d_df) < 200: continue
            # Resample daily → weekly (last close of each week)
            w_close = d_df['Close'].resample('W').last().dropna()
            if len(w_close) < 15: continue
            w_rsi = float(ta.momentum.RSIIndicator(w_close, window=14).rsi().iloc[-1])
            d_200dma = float(d_df['Close'].tail(200).mean())
            current_price = float(d_df['Close'].iloc[-1])
            if w_rsi < 40 and current_price < d_200dma:
                candidates.append({
                    "Ticker": t.replace(".NS", ""),
                    "Weekly RSI": round(w_rsi, 1),
                    "Price": round(current_price, 2),
                    "200-DMA": round(d_200dma, 2),
                    "% Below 200-DMA": round((1 - current_price / d_200dma) * 100, 1),
                })
        except Exception:
            pass
    candidates.sort(key=lambda x: x["Weekly RSI"])
    top_candidates = candidates[:20]
    
    # Calculate Graham Intrinsic Value and Market Cap for the top candidates
    for c in top_candidates:
        try:
            info = yf.Ticker(f"{c['Ticker']}.NS").info
            eps = info.get("trailingEps")
            bv = info.get("bookValue")
            mcap = info.get("marketCap")
            
            if eps and bv and eps > 0 and bv > 0:
                iv = (22.5 * eps * bv) ** 0.5
                c["Intrinsic Value (Graham)"] = round(iv, 2)
            else:
                c["Intrinsic Value (Graham)"] = "N/A"
                
            if mcap:
                c["Market Cap (Cr)"] = round(mcap / 1e7, 2)
            else:
                c["Market Cap (Cr)"] = "N/A"
        except Exception:
            c["Intrinsic Value (Graham)"] = "N/A"
            c["Market Cap (Cr)"] = "N/A"
            
    return top_candidates

# ─────────────────────────────────────────────────────────────────────────────
# DCF Intrinsic Value Scanner — Top 2000 Market Cap Companies
# ─────────────────────────────────────────────────────────────────────────────

def _dcf(fcf, growth, terminal, discount, years=10):
    """Present value of projected FCF stream plus terminal value."""
    if fcf is None or fcf <= 0 or discount <= terminal:
        return None
    pv = sum(
        fcf * ((1 + growth) ** t) / ((1 + discount) ** t)
        for t in range(1, years + 1)
    )
    tv = fcf * ((1 + growth) ** years) * (1 + terminal) / (discount - terminal)
    pv += tv / ((1 + discount) ** years)
    return pv


def _dcf_remarks(symbol, price, base_iv, pct_off, pe, peg, ev_ebitda, pfcf, eps_1y, g_base):
    """Generate expert investor insight string for a stock's DCF valuation."""
    parts = []

    if pct_off <= -20:
        parts.append(f"Trades {abs(pct_off):.0f}% below DCF intrinsic value — rare margin of safety; strong accumulation zone for patient, long-term capital.")
    elif pct_off <= -10:
        parts.append(f"Meaningful {abs(pct_off):.0f}% discount to intrinsic value — market yet to recognise full earnings power; accumulate in tranches.")
    elif pct_off <= -3:
        parts.append(f"Modestly undervalued ({abs(pct_off):.0f}% below DCF base case) — compelling entry as earnings visibility improves.")
    elif pct_off <= 5:
        parts.append(f"Fairly valued — DCF and market price are in tight alignment; ideal for SIP-style accumulation without timing risk.")
    else:
        parts.append(f"Trading {pct_off:.0f}% above base DCF — market pricing-in future growth; execution risk elevated at this premium.")

    if isinstance(pe, (int, float)):
        if pe < 10:
            parts.append(f"Single-digit PE ({pe}x) warrants earnings-quality check — verify whether it reflects a cyclical trough or structural impairment.")
        elif pe < 18:
            parts.append(f"Reasonable {pe}x PE leaves room for re-rating as cash flows compound.")
        elif pe < 30:
            parts.append(f"Mid-range PE of {pe}x reflects quality franchise; watch for operating-leverage unlock to justify valuation.")
        else:
            parts.append(f"Rich {pe}x PE demands consistent double-digit growth to avoid de-rating — monitor quarterly guidance closely.")

    if isinstance(peg, (int, float)):
        if peg < 0.8:
            parts.append(f"PEG of {peg}x is sub-1 — growth is gifted at a discount; classic GARP opportunity.")
        elif peg < 1.5:
            parts.append(f"PEG of {peg}x sits in fair-value range — growth is reasonably priced for the quality on offer.")
        elif peg > 2.0:
            parts.append(f"Elevated PEG of {peg}x — hold only if competitive moat is durable and widening.")

    if isinstance(ev_ebitda, (int, float)) and ev_ebitda > 0:
        if ev_ebitda < 8:
            parts.append(f"EV/EBITDA of {ev_ebitda:.1f}x is deeply cheap vs peers — strong enterprise-value case for patient capital.")
        elif ev_ebitda < 15:
            parts.append(f"EV/EBITDA of {ev_ebitda:.1f}x is in fair-value territory — reasonable entry for quality-conscious investors.")
        elif ev_ebitda < 25:
            parts.append(f"EV/EBITDA of {ev_ebitda:.1f}x carries a premium — justified only by durable competitive advantage or high growth visibility.")
        else:
            parts.append(f"Rich EV/EBITDA of {ev_ebitda:.1f}x — market embedding aggressive future earnings; execution must match expectations.")

    if isinstance(pfcf, (int, float)) and pfcf > 0:
        if pfcf < 10:
            parts.append(f"P/FCF of {pfcf:.1f}x is exceptionally cheap on a cash-flow basis — strong buyback or dividend capacity.")
        elif pfcf < 20:
            parts.append(f"P/FCF of {pfcf:.1f}x is fair — cash generation aligns well with market price.")
        elif pfcf < 35:
            parts.append(f"P/FCF of {pfcf:.1f}x reflects a growth premium — monitor FCF conversion trend closely.")
        else:
            parts.append(f"Elevated P/FCF of {pfcf:.1f}x — high reinvestment phase or thin FCF; validate capex returns ROI.")

    if isinstance(eps_1y, (int, float)):
        if eps_1y > 25:
            parts.append(f"Accelerating {eps_1y:.0f}% EPS growth is the primary re-rating catalyst — momentum will follow earnings.")
        elif eps_1y > 0:
            parts.append(f"Steady {eps_1y:.0f}% EPS growth provides confidence in the DCF growth trajectory.")
        elif eps_1y < -10:
            parts.append(f"Earnings under pressure ({eps_1y:.0f}% YoY) — DCF assumes recovery; verify if cyclical or structural headwind.")

    return " ".join(parts) if parts else f"Monitor {symbol} for FCF consistency and earnings-visibility improvement before committing capital."


@st.cache_data(ttl=3600, show_spinner=False)
def get_dcf_valuation_stocks(universe="NIFTY 50"):
    """
    Scans selected universe for stocks near their DCF intrinsic value (AlphaSpread methodology).
    Growth driver: 5Y FCF CAGR → 3Y FCF CAGR → 1Y EPS → Revenue → 7% default.
    Three scenarios: Base (10% WACC, 3% terminal), Best (9% WACC, 3.5% terminal, 1.5× growth),
    Worst (11% WACC, 2.5% terminal, 0.5× growth).
    Filters: -35% to +15% of base-case intrinsic value.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Reverse-map: ticker → sector
    stock_sector = {}
    for sec, constituents in SECTOR_CONSTITUENTS.items():
        for t in constituents:
            stock_sector[t] = sec

    u_str = str(universe).lower()
    if "2000" in u_str:
        tickers = get_top2000_tickers()
    elif "sector" in u_str:
        all_constituents = [t for sec in SECTOR_CONSTITUENTS.values() for t in sec]
        tickers = list(dict.fromkeys(all_constituents))
    else:
        tickers = NIFTY_50

    def fetch_one(ticker):
        try:
            yft  = yf.Ticker(ticker)
            info = yft.info

            price   = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
            shares  = info.get("sharesOutstanding")
            mkt_cap = info.get("marketCap")
            fcf     = info.get("freeCashflow")
            op_cf   = info.get("operatingCashflow")

            if not price or price <= 0 or not shares or shares <= 0:
                return None

            # Fallback: estimate FCF from operating cash flow (conservative 72% conversion)
            if (fcf is None or fcf <= 0) and op_cf and op_cf > 0:
                fcf = op_cf * 0.72
            if not fcf or fcf <= 0:
                return None

            pe         = info.get("trailingPE")
            book_value = info.get("bookValue")
            peg        = info.get("pegRatio")
            eps_1y_raw = info.get("earningsGrowth")   # decimal
            rev_growth = info.get("revenueGrowth") or 0.0

            # ── FCF CAGR from annual cash flow statement (AlphaSpread primary driver) ──
            fcf_5y_cagr, fcf_3y_cagr = None, None
            eps_3y, eps_5y = None, None
            try:
                cf = yft.cashflow
                if cf is not None and not cf.empty:
                    opcf_row, capex_row = None, None
                    for rn in ["Operating Cash Flow", "Total Cash From Operating Activities"]:
                        if rn in cf.index:
                            opcf_row = cf.loc[rn].dropna()
                            break
                    for rn in ["Capital Expenditure", "Capital Expenditures"]:
                        if rn in cf.index:
                            capex_row = cf.loc[rn].dropna()
                            break
                    if opcf_row is not None:
                        fcf_hist = (opcf_row + capex_row) if capex_row is not None else opcf_row
                        fcf_hist = fcf_hist[fcf_hist > 0]
                        if len(fcf_hist) >= 4:
                            f0, f3 = float(fcf_hist.iloc[0]), float(fcf_hist.iloc[3])
                            if f0 > 0 and f3 > 0:
                                fcf_3y_cagr = (f0 / f3) ** (1 / 3) - 1
                        if len(fcf_hist) >= 6:
                            f5 = float(fcf_hist.iloc[5])
                            if f0 > 0 and f5 > 0:
                                fcf_5y_cagr = (f0 / f5) ** (1 / 5) - 1
            except Exception:
                pass

            # 3Y / 5Y EPS CAGR from income statement (for display)
            try:
                inc = yft.income_stmt
                if inc is not None and not inc.empty:
                    ni_row = None
                    for rn in ["Net Income", "Net Income Common Stockholders", "NetIncome"]:
                        if rn in inc.index:
                            ni_row = inc.loc[rn].dropna()
                            break
                    if ni_row is not None and len(ni_row) >= 2:
                        ni_latest = float(ni_row.iloc[0])
                        if len(ni_row) >= 4:
                            ni_3ya = float(ni_row.iloc[3])
                            if ni_latest > 0 and ni_3ya > 0:
                                eps_3y = (ni_latest / ni_3ya) ** (1 / 3) - 1
                        if len(ni_row) >= 6:
                            ni_5ya = float(ni_row.iloc[5])
                            if ni_latest > 0 and ni_5ya > 0:
                                eps_5y = (ni_latest / ni_5ya) ** (1 / 5) - 1
            except Exception:
                pass

            # ── Base growth rate (AlphaSpread priority: 5Y FCF CAGR first) ──────────
            if fcf_5y_cagr and fcf_5y_cagr > 0:
                g_base = min(fcf_5y_cagr, 0.30)
            elif fcf_3y_cagr and fcf_3y_cagr > 0:
                g_base = min(fcf_3y_cagr, 0.25)
            elif eps_1y_raw and eps_1y_raw > 0:
                g_base = min(eps_1y_raw, 0.25)
            elif rev_growth > 0:
                g_base = min(rev_growth, 0.20)
            else:
                g_base = 0.07
            g_base = max(g_base, 0.03)

            # ── Three DCF scenarios (AlphaSpread methodology) ─────────────────────────
            # Base:  g_base,        10% WACC, 3.0% terminal
            # Best:  g_base × 1.5,  9% WACC, 3.5% terminal
            # Worst: g_base × 0.5, 11% WACC, 2.5% terminal
            base_total  = _dcf(fcf, g_base,                        0.030, 0.100)
            best_total  = _dcf(fcf, min(g_base * 1.5, 0.35),       0.035, 0.090)
            worst_total = _dcf(fcf, max(g_base * 0.5,  0.01),      0.025, 0.110)

            if base_total is None or base_total <= 0:
                return None

            base_iv  = base_total  / shares
            best_iv  = best_total  / shares if best_total  else None
            worst_iv = worst_total / shares if worst_total else None

            # Filter: within -35% to +15% of base IV
            pct_off = (price / base_iv - 1) * 100
            if pct_off > 15 or pct_off < -35:
                return None

            # ── EV/EBITDA (replaces FCF yield) ────────────────────────────────────────
            ev_ebitda = info.get("enterpriseToEbitda")
            if ev_ebitda is None:
                try:
                    ebitda = info.get("ebitda")
                    ev     = info.get("enterpriseValue")
                    if ebitda and ev and ebitda > 0:
                        ev_ebitda = round(ev / ebitda, 1)
                except Exception:
                    pass

            # ── P/FCF ratio (replaces FCF margin) ─────────────────────────────────────
            pfcf = round(mkt_cap / fcf, 1) if mkt_cap and mkt_cap > 0 else None

            eps_1y = eps_1y_raw
            sector = stock_sector.get(ticker, info.get("sector", "—"))
            name   = info.get("longName") or info.get("shortName") or ticker.replace(".NS", "")

            return {
                "_ticker":  ticker,
                "_sector":  sector,
                "_g_base":  g_base,
                "_pct_off": pct_off,
                "_pe":      pe,
                "_peg":     peg,
                "_ev_ebitda": ev_ebitda,
                "_pfcf":    pfcf,
                "_eps1y":   (eps_1y * 100) if eps_1y is not None else None,
                "name":                    name,
                "price (₹)":               round(price, 2),
                "base case DCF IV (₹)":    round(base_iv, 2),
                "best case DCF IV (₹)":    round(best_iv,  2) if best_iv  else None,
                "worst case DCF IV (₹)":   round(worst_iv, 2) if worst_iv else None,
                "% to intrinsic value":    round(pct_off, 1),
                "current PE":              round(pe, 1) if pe else None,
                "current PEG":             round(peg, 2) if peg else None,
                "1Y EPS growth %":         round(eps_1y * 100, 1) if eps_1y is not None else None,
                "3Y EPS CAGR %":           round(eps_3y * 100, 1) if eps_3y is not None else None,
                "5Y EPS CAGR %":           round(eps_5y * 100, 1) if eps_5y is not None else None,
                "book value (₹)":          round(book_value, 2)   if book_value else None,
                "EV/EBITDA":               round(ev_ebitda, 1)    if isinstance(ev_ebitda, (int, float)) else None,
                "P/FCF ratio":             pfcf if pfcf is not None else None,
            }
        except Exception:
            return None

    # Parallel fetch with 18 workers
    raw = []
    with ThreadPoolExecutor(max_workers=18) as ex:
        futs = {ex.submit(fetch_one, t): t for t in tickers}
        for f in as_completed(futs):
            r = f.result()
            if r:
                raw.append(r)

    if not raw:
        return []

    # Compute industry median PE per sector from the results set
    sector_pes = {}
    for r in raw:
        pe_v = r["_pe"]
        if isinstance(pe_v, (int, float)) and 0 < pe_v < 200:
            sector_pes.setdefault(r["_sector"], []).append(pe_v)
    sector_median_pe = {
        s: round(sorted(v)[len(v) // 2], 1)
        for s, v in sector_pes.items() if v
    }

    # Build final display rows
    results = []
    for r in raw:
        symbol = r["_ticker"].replace(".NS", "")
        remarks = _dcf_remarks(
            symbol,
            r["price (₹)"],
            r["base case DCF IV (₹)"],
            r["_pct_off"],
            r["_pe"],
            r["_peg"],
            r["_ev_ebitda"],
            r["_pfcf"],
            r["_eps1y"],
            r["_g_base"],
        )
        results.append({
            "name":                   r["name"],
            "price (₹)":              r["price (₹)"],
            "base case DCF IV (₹)":   r["base case DCF IV (₹)"],
            "best case DCF IV (₹)":   r["best case DCF IV (₹)"],
            "worst case DCF IV (₹)":  r["worst case DCF IV (₹)"],
            "% to intrinsic value":   r["% to intrinsic value"],
            "industry PE":            sector_median_pe.get(r["_sector"], None),
            "current PE":             r["current PE"],
            "current PEG":            r["current PEG"],
            "EV/EBITDA":              r["EV/EBITDA"],
            "P/FCF ratio":            r["P/FCF ratio"],
            "1Y EPS growth %":        r["1Y EPS growth %"],
            "3Y EPS CAGR %":          r["3Y EPS CAGR %"],
            "5Y EPS CAGR %":          r["5Y EPS CAGR %"],
            "book value (₹)":         r["book value (₹)"],
            "remarks":                remarks,
        })

    # Sort: most undervalued first
    results.sort(key=lambda x: x["% to intrinsic value"] if isinstance(x["% to intrinsic value"], (int, float)) else 0)
    for i, r in enumerate(results):
            r["Sr.No."] = i + 1
            r["sr. no."] = i + 1

    return results


@st.cache_data(ttl=3600, show_spinner=False)
def get_stock_info():
    info_dict = {}
    for t in NIFTY_50:
        try:
            ticker = yf.Ticker(t)
            info = ticker.info
            info_dict[t] = info
        except:
            pass
    return info_dict

@st.cache_data(ttl=300, show_spinner=False)
def get_global_markets_data():
    results = []
    tickers = list(GLOBAL_MARKETS.keys())
    try:
        df = yf.download(tickers, period="5y", interval="1d", progress=False, threads=2)
        for t in tickers:
            try:
                if isinstance(df.columns, pd.MultiIndex):
                    df_t = df.xs(t, axis=1, level=1).dropna()
                else:
                    df_t = df.dropna()
                
                if df_t.empty or len(df_t) < 2: continue
                
                current = float(df_t['Close'].iloc[-1])
                prev = float(df_t['Close'].iloc[-2])
                ath = float(df_t['High'].max())
                if prev <= 0 or ath <= 0:
                    continue
                
                pct_day = ((current / prev) - 1) * 100
                pct_month = ((current / float(df_t['Close'].iloc[-22])) - 1) * 100 if len(df_t) >= 22 else 0
                pct_quarter = ((current / float(df_t['Close'].iloc[-64])) - 1) * 100 if len(df_t) >= 64 else 0
                pct_year = ((current / float(df_t['Close'].iloc[-252])) - 1) * 100 if len(df_t) >= 252 else 0
                pct_3year = ((current / float(df_t['Close'].iloc[-756])) - 1) * 100 if len(df_t) >= 756 else 0
                
                pct_ath = ((current / ath) - 1) * 100
                
                if pct_ath >= -2:
                    remark = "Trading near All-Time High; exceptionally strong momentum."
                elif pct_ath >= -5:
                    remark = "Slight consolidation just below ATH."
                elif pct_ath >= -10:
                    remark = "Healthy correction within a broader uptrend."
                elif pct_ath >= -20:
                    remark = "In a correction phase; watch for base formation."
                else:
                    remark = "In a bear market drawdown (>= 20% off ATH)."
                    
                results.append({
                    "name of country": GLOBAL_MARKETS[t]["Country"],
                    "name of index": GLOBAL_MARKETS[t]["Name"],
                    "indices current value": round(current, 2),
                    "% of current value from preceding day": round(pct_day, 2),
                    "monthly %": round(pct_month, 2),
                    "quarterly %": round(pct_quarter, 2),
                    "yearly %": round(pct_year, 2),
                    "3-year %": round(pct_3year, 2),
                    "its ATH": round(ath, 2),
                    "% from ATH": round(pct_ath, 2),
                    "remarks for insights from investor": remark,
                    "Ticker": t
                })
            except Exception:
                pass
                
        results = sorted(results, key=lambda x: GLOBAL_MARKETS[x["Ticker"]]["MarketCap"], reverse=True)
        for i, r in enumerate(results):
            r["sr no"] = i + 1
            
        return results
    except Exception:
        return []
@st.cache_data(ttl=300, show_spinner=False)
def get_sector_performers(sector_name):
    if sector_name not in SECTOR_CONSTITUENTS:
        return {"best": [], "worst": [], "as_of": None}
    
    tickers = SECTOR_CONSTITUENTS[sector_name]
    try:
        df = yf.download(tickers, period="1y", interval="1d", progress=False, threads=2)
        synced_map, as_of_str = _extract_and_sync_close_map(df, tickers)
        one_week_ago_date = _fetch_nse_all_indices_snapshot().get("one_week_ago_date")

        results = []
        for t, close_s in synced_map.items():
            try:
                
                current = float(close_s.iloc[-1])
                daily = ((current / float(close_s.iloc[-2])) - 1) * 100 if len(close_s) >= 2 else None
                weekly = _weekly_return_pct(close_s, one_week_ago_date)
                monthly = ((current / float(close_s.iloc[-22])) - 1) * 100 if len(close_s) >= 22 else None
                quarterly = ((current / float(close_s.iloc[-64])) - 1) * 100 if len(close_s) >= 64 else None
                yearly = ((current / float(close_s.iloc[0])) - 1) * 100 if len(close_s) >= 200 else None
                w_cmp = weekly if weekly is not None else 0.0
                
                if w_cmp >= 5:
                    remark = "Stellar breakout momentum driving the sector."
                elif w_cmp >= 2:
                    remark = "Solid outperformance."
                elif w_cmp >= 0:
                    remark = "Positive but soft momentum."
                elif w_cmp >= -3:
                    remark = "Lagging the sector's general rally."
                else:
                    remark = "Heavy underperformance; structural weakness."

                # Include recent FII/FPI stake change in insights
                try:
                    fii_map = get_fii_lookup_dict()
                    sym_clean = t.replace(".NS", "").upper().strip()
                    if sym_clean in fii_map:
                        f_info = fii_map[sym_clean]
                        f_chg = f_info.get("change_val", 0.0)
                        if f_chg >= 3.0:
                            remark += f" | 🚀 Major Institutional Accumulation (+{f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg > 0:
                            remark += f" | 🟢 Recent FII Stake Increased (+{f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg <= -3.0:
                            remark += f" | ⚠️ Heavy Institutional Trimming ({f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg < 0:
                            remark += f" | 🔴 Recent FII Stake Decreased ({f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                except Exception:
                    pass
                    
                results.append({
                    "stock": t.replace(".NS", ""),
                    "daily": round(daily, 2) if daily is not None else None,
                    "weekly": round(weekly, 2) if weekly is not None else None,
                    "monthly": round(monthly, 2) if monthly is not None else None,
                    "quarterly": round(quarterly, 2) if quarterly is not None else None,
                    "yearly": round(yearly, 2) if yearly is not None else None,
                    "insight": remark,
                    "stocks from sector": t.replace(".NS", ""),
                    "daily %": round(daily, 2) if daily is not None else None,
                    "weekly %": round(weekly, 2) if weekly is not None else None,
                    "monthly %": round(monthly, 2) if monthly is not None else None,
                    "quarterly %": round(quarterly, 2) if quarterly is not None else None,
                    "yearly %": round(yearly, 2) if yearly is not None else None,
                    "remark for insights": remark
                })
            except Exception:
                pass
        
        # Deep copy to ensure serial numbers don't cross-contaminate between best and worst
        valid_wk = [r for r in results if r["weekly %"] is not None]
        best = [r.copy() for r in sorted(valid_wk, key=lambda x: x["weekly %"], reverse=True)[:10]]
        worst = [r.copy() for r in sorted(valid_wk, key=lambda x: x["weekly %"])[:10]]
        
        for i, r in enumerate(best):
            r["Sr.No."] = i + 1
            r["sr. no."] = i + 1
        for i, r in enumerate(worst):
            r["Sr.No."] = i + 1
            r["sr. no."] = i + 1
            
        return {"best": best, "worst": worst, "as_of": as_of_str}
    except Exception:
        return {"best": [], "worst": [], "as_of": None}
@st.cache_data(ttl=300, show_spinner=False)
def get_range_breakout_stocks():
    # Use sector constituents + Nifty 50 only (~200 stocks) — much faster than full Nifty500
    all_tickers = list(set([t for constituents in SECTOR_CONSTITUENTS.values() for t in constituents] + NIFTY_50))
    ticker_to_sector = {t: s for s, tickers in SECTOR_CONSTITUENTS.items() for t in tickers}

    try:
        df = yf.download(all_tickers, period="1y", interval="1d", progress=False, threads=2)
        results = []

        for t in all_tickers:
            try:
                if isinstance(df.columns, pd.MultiIndex):
                    if t not in df.columns.levels[1]:
                        continue
                    df_t = df.xs(t, axis=1, level=1).dropna()
                else:
                    df_t = df.dropna()

                if len(df_t) < 50:
                    continue

                close = df_t['Close']
                current_price = float(close.iloc[-1])

                # --- Range highs ---
                high_20d = float(df_t['High'].tail(20).max())
                high_50d = float(df_t['High'].tail(50).max())
                high_52w = float(df_t['High'].tail(252).max())

                pct_from_20d = ((current_price / high_20d) - 1) * 100
                pct_from_50d = ((current_price / high_50d) - 1) * 100
                pct_from_52w = ((current_price / high_52w) - 1) * 100

                # --- Volume spike ---
                avg_vol_20d = float(df_t['Volume'].tail(20).mean())
                current_vol = float(df_t['Volume'].iloc[-1])
                vol_ratio = round(current_vol / avg_vol_20d, 2) if avg_vol_20d > 0 else 1.0
                vol_confirmed = vol_ratio >= 1.5
                vol_label = f"{vol_ratio}x ✅" if vol_confirmed else f"{vol_ratio}x ❌"

                # --- MACD bullish crossover ---
                macd_ind = ta.trend.MACD(close, window_slow=26, window_fast=12, window_sign=9)
                macd_line = macd_ind.macd()
                signal_line = macd_ind.macd_signal()
                if len(macd_line.dropna()) >= 2:
                    macd_now = float(macd_line.iloc[-1])
                    macd_prev = float(macd_line.iloc[-2])
                    sig_now = float(signal_line.iloc[-1])
                    sig_prev = float(signal_line.iloc[-2])
                    # Crossover: MACD crossed above signal in last 2 bars, or is above signal
                    macd_crossover = (macd_now > sig_now)
                    fresh_cross = (macd_prev <= sig_prev) and (macd_now > sig_now)
                    if fresh_cross:
                        macd_label = "Fresh Crossover ✅"
                    elif macd_crossover:
                        macd_label = "Bullish ✅"
                    else:
                        macd_label = "Bearish ❌"
                    macd_confirmed = macd_crossover
                else:
                    macd_label = "N/A"
                    macd_confirmed = False

                # --- Moving Average fanning (5 > 10 > 20 DMA, all rising) ---
                ma5  = close.rolling(5).mean()
                ma10 = close.rolling(10).mean()
                ma20 = close.rolling(20).mean()
                if ma20.dropna().shape[0] >= 2:
                    m5_now  = float(ma5.iloc[-1]);  m5_prev  = float(ma5.iloc[-2])
                    m10_now = float(ma10.iloc[-1]); m10_prev = float(ma10.iloc[-2])
                    m20_now = float(ma20.iloc[-1]); m20_prev = float(ma20.iloc[-2])
                    aligned  = m5_now > m10_now > m20_now
                    all_rising = (m5_now > m5_prev) and (m10_now > m10_prev) and (m20_now > m20_prev)
                    ma_confirmed = aligned and all_rising
                    ma_label = "Fanning Up ✅" if ma_confirmed else ("Aligned, Not Rising ⚠️" if aligned else "Flat/Mixed ❌")
                else:
                    ma_label = "N/A"
                    ma_confirmed = False

                # --- Daily RSI ---
                rsi_series = ta.momentum.RSIIndicator(close, window=14).rsi()
                if rsi_series.dropna().shape[0] >= 1:
                    rsi_val = round(float(rsi_series.iloc[-1]), 1)
                    if rsi_val >= 70:
                        rsi_label = f"{rsi_val} (Overbought)"
                    elif rsi_val >= 55:
                        rsi_label = f"{rsi_val} (Bullish) ✅"
                    elif rsi_val >= 45:
                        rsi_label = f"{rsi_val} (Neutral)"
                    else:
                        rsi_label = f"{rsi_val} (Weak) ❌"
                    rsi_confirmed = 55 <= rsi_val < 70
                else:
                    rsi_label = "N/A"
                    rsi_confirmed = False

                # --- Score & filter ---
                score = 0
                signals = []
                if pct_from_20d >= -3:
                    score += 2; signals.append("20D")
                if pct_from_50d >= -3:
                    score += 2; signals.append("50D")
                if pct_from_52w >= -3:
                    score += 4; signals.append("52W")
                if vol_confirmed:
                    score += 3
                if macd_confirmed:
                    score += 2
                if ma_confirmed:
                    score += 2
                if rsi_confirmed:
                    score += 2

                if score == 0 or not signals:
                    continue

                confirmations = sum([vol_confirmed, macd_confirmed, ma_confirmed, rsi_confirmed])
                if confirmations == 4:
                    overall = "Strong Breakout ✅✅✅✅"
                elif confirmations == 3:
                    overall = "Strong Breakout ✅✅✅"
                elif confirmations == 2:
                    overall = "Likely Breakout ✅✅"
                elif confirmations == 1:
                    overall = "Watch Closely ✅"
                else:
                    overall = "Unconfirmed ⚠️"

                results.append({
                    "_score": score,
                    "sr. no.": 0,
                    "stock": t.replace(".NS", ""),
                    "sector": ticker_to_sector.get(t, "LARGE CAP"),
                    "current price": round(current_price, 2),
                    "% to 52W high": round(pct_from_52w, 2),
                    "volume (vs 20D avg)": vol_label,
                    "MACD": macd_label,
                    "MA alignment": ma_label,
                    "RSI (14)": rsi_label,
                    "overall confirmation": overall,
                })
            except Exception:
                pass

        results = sorted(results, key=lambda x: (x["_score"], x["% to 52W high"]), reverse=True)[:10]
        for i, r in enumerate(results):
            r["Sr.No."] = i + 1
            r["sr. no."] = i + 1
            del r["_score"]
        return results
    except Exception:
        return []

@st.cache_data(ttl=300, show_spinner=False)
def get_top_10_overall_stocks():
    all_tickers = list(set([ticker for constituents in SECTOR_CONSTITUENTS.values() for ticker in constituents]))
    try:
        df = yf.download(all_tickers, period="1y", interval="1d", progress=False, threads=2)
        raw_info_cache = {}
        synced_map, as_of_str = _extract_and_sync_close_map(df, all_tickers, raw_info_out=raw_info_cache)
        one_week_ago_date = _fetch_nse_all_indices_snapshot().get("one_week_ago_date")

        results = []
        for t, close_s in synced_map.items():
            try:
                current = float(close_s.iloc[-1])

                daily = ((current / float(close_s.iloc[-2])) - 1) * 100 if len(close_s) >= 2 else None
                weekly = _weekly_return_pct(close_s, one_week_ago_date)
                monthly = ((current / float(close_s.iloc[-22])) - 1) * 100 if len(close_s) >= 22 else None
                quarterly = ((current / float(close_s.iloc[-64])) - 1) * 100 if len(close_s) >= 64 else None
                yearly = ((current / float(close_s.iloc[0])) - 1) * 100 if len(close_s) >= 200 else None
                w_cmp = weekly if weekly is not None else 0.0

                if w_cmp >= 5: remark = "Stellar breakout momentum driving entire market."
                elif w_cmp >= 2: remark = "Solid macro outperformance."
                elif w_cmp >= 0: remark = "Positive but soft momentum."
                elif w_cmp >= -3: remark = "Lagging the general rally."
                else: remark = "Heavy underperformance; structural weakness."

                # Include recent FII/FPI stake change in insights
                try:
                    fii_map = get_fii_lookup_dict()
                    sym_clean = t.replace(".NS", "").upper().strip()
                    if sym_clean in fii_map:
                        f_info = fii_map[sym_clean]
                        f_chg = f_info.get("change_val", 0.0)
                        if f_chg >= 3.0:
                            remark += f" | 🚀 Major Institutional Accumulation (+{f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg > 0:
                            remark += f" | 🟢 Recent FII Stake Increased (+{f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg <= -3.0:
                            remark += f" | ⚠️ Heavy Institutional Trimming ({f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                        elif f_chg < 0:
                            remark += f" | 🔴 Recent FII Stake Decreased ({f_chg:.2f}pp to {f_info.get('current FII %')}%)"
                except Exception:
                    pass

                results.append({
                    "ticker": t,
                    "stock": t.replace(".NS", ""),
                    "daily": round(daily, 2) if daily is not None else None,
                    "weekly": round(weekly, 2) if weekly is not None else None,
                    "monthly": round(monthly, 2) if monthly is not None else None,
                    "quarterly": round(quarterly, 2) if quarterly is not None else None,
                    "yearly": round(yearly, 2) if yearly is not None else None,
                    "insight": remark,
                    "stock symbol": t.replace(".NS", ""),
                    "daily %": round(daily, 2) if daily is not None else None,
                    "weekly %": round(weekly, 2) if weekly is not None else None,
                    "monthly %": round(monthly, 2) if monthly is not None else None,
                    "quarterly %": round(quarterly, 2) if quarterly is not None else None,
                    "yearly %": round(yearly, 2) if yearly is not None else None,
                    "remark for insights": remark,
                    "as_of": as_of_str,
                })
            except Exception:
                pass

        results = sorted([r for r in results if r["weekly %"] is not None], key=lambda x: x["weekly %"], reverse=True)[:10]
        from concurrent.futures import ThreadPoolExecutor
        missing_eps_tickers = [r["ticker"] for r in results if r["ticker"] not in raw_info_cache]
        if missing_eps_tickers:
            def _get_info(tk):
                try:
                    return tk, yf.Ticker(tk).info
                except Exception:
                    return tk, {}
            with ThreadPoolExecutor(max_workers=min(8, len(missing_eps_tickers))) as ex:
                for tk, inf in ex.map(_get_info, missing_eps_tickers):
                    raw_info_cache[tk] = inf

        for i, r in enumerate(results):
            r["Sr.No."] = i + 1
            r["sr. no."] = i + 1
            info = raw_info_cache.get(r["ticker"], {})
            qoq = info.get("earningsQuarterlyGrowth")
            yoy = info.get("earningsGrowth")
            r["Qtr EPS YoY %"] = f"{round(qoq * 100, 1)}%" if qoq is not None else "N/A"
            r["EPS YoY %"] = f"{round(yoy * 100, 1)}%" if yoy is not None else "N/A"
        return results
    except Exception:
        return []

@st.cache_data(ttl=180, show_spinner=False)
def get_nifty_sensex_levels():
    import time as _time
    import ta
    import requests

    res = {
        "NIFTY 50": "N/A",
        "SENSEX": "N/A",
        "INDIA VIX": "N/A",
        "NIFTY RSI": "N/A",
        "NIFTY % to ATH": "N/A",
        "NIFTY 50 RAW": None,
        "NIFTY 50 DIFF": None,
        "NIFTY 50 PCT": None,
        "NIFTY 50 ATH": None,
        "SENSEX RAW": None,
        "INDIA VIX RAW": None
    }

    # Step 1: Official real-time indices from NSE API (NIFTY 50, INDIA VIX)
    nse_data = {}
    try:
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "*/*",
            "Referer": "https://www.nseindia.com/"
        })
        session.get("https://www.nseindia.com", timeout=6)
        r = session.get("https://www.nseindia.com/api/allIndices", timeout=6)
        if r.status_code == 200:
            for d in r.json().get("data", []):
                idx_name = d.get("index")
                if idx_name:
                    nse_data[idx_name] = d
    except Exception:
        pass

    # Process NIFTY 50 from official NSE data
    if "NIFTY 50" in nse_data:
        d = nse_data["NIFTY 50"]
        try:
            curr = float(d.get("last", 0))
            diff = float(d.get("variation", 0)) if d.get("variation") is not None else 0.0
            pct = float(d.get("percentChange", 0)) if d.get("percentChange") is not None else 0.0
            sign = "+" if diff >= 0 else ""
            color = "#00e676" if diff >= 0 else "#ff5252"
            res["NIFTY 50"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"
            res["NIFTY 50 RAW"] = curr
            res["NIFTY 50 DIFF"] = diff
            res["NIFTY 50 PCT"] = pct
            
            ath_val = float(d.get("yearHigh", 0))
            if ath_val > 0:
                res["NIFTY 50 ATH"] = ath_val
                pct_ath = ((curr / ath_val) - 1) * 100
                res["NIFTY % to ATH"] = f"{pct_ath:.2f}%<div style='font-size:11px;font-weight:500;color:#a78bfa;margin-top:2px;'>ATH: {ath_val:,.1f}</div>"
        except Exception:
            pass

    # Process INDIA VIX from official NSE data
    if "INDIA VIX" in nse_data:
        d = nse_data["INDIA VIX"]
        try:
            curr = float(d.get("last", 0))
            diff = float(d.get("variation", 0)) if d.get("variation") is not None else 0.0
            pct = float(d.get("percentChange", 0)) if d.get("percentChange") is not None else 0.0
            sign = "+" if diff >= 0 else ""
            color = "#00e676" if diff <= 0 else "#ff5252"
            res["INDIA VIX"] = f"{curr:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff:,.2f} ({sign}{pct:.2f}%)</div>"
            res["INDIA VIX RAW"] = curr
        except Exception:
            pass

    # Step 2: SENSEX & NIFTY RSI via yfinance (and fallback for NIFTY 50 / INDIA VIX)
    tickers_to_fetch = ["^BSESN", "^NSEI"]
    if res["INDIA VIX"] == "N/A":
        tickers_to_fetch.append("^INDIAVIX")

    for ticker in tickers_to_fetch:
        for attempt in range(2):
            try:
                df_t = yf.Ticker(ticker).history(period="1y")
                if df_t.empty:
                    continue
                df_t = df_t.dropna(subset=["Close"])
                current = float(df_t["Close"].iloc[-1])
                diff_val = 0.0
                pct_val = 0.0
                if len(df_t) >= 2:
                    prev = float(df_t["Close"].iloc[-2])
                    diff_val = current - prev
                    pct_val = (diff_val / prev) * 100 if prev else 0.0

                sign = "+" if diff_val >= 0 else ""

                if ticker == "^BSESN":
                    color = "#00e676" if diff_val >= 0 else "#ff5252"
                    res["SENSEX"] = f"{current:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff_val:,.2f} ({sign}{pct_val:.2f}%)</div>"
                    res["SENSEX RAW"] = current

                elif ticker == "^INDIAVIX" and res["INDIA VIX"] == "N/A":
                    color = "#00e676" if diff_val <= 0 else "#ff5252"
                    res["INDIA VIX"] = f"{current:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff_val:,.2f} ({sign}{pct_val:.2f}%)</div>"
                    res["INDIA VIX RAW"] = current

                elif ticker == "^NSEI":
                    if res["NIFTY 50"] == "N/A":
                        color = "#00e676" if diff_val >= 0 else "#ff5252"
                        res["NIFTY 50"] = f"{current:,.2f}<div style='font-size:12px;font-weight:600;color:{color};margin-top:2px;'>{sign}{diff_val:,.2f} ({sign}{pct_val:.2f}%)</div>"
                        res["NIFTY 50 RAW"] = current
                        res["NIFTY 50 DIFF"] = diff_val
                        res["NIFTY 50 PCT"] = pct_val
                        ath = float(df_t["High"].max())
                        res["NIFTY 50 ATH"] = ath
                        pct_ath = ((current / ath) - 1) * 100
                        res["NIFTY % to ATH"] = f"{pct_ath:.2f}%<div style='font-size:11px;font-weight:500;color:#a78bfa;margin-top:2px;'>ATH: {ath:,.1f}</div>"

                    # Calculate 14-period daily RSI
                    rsi_s = ta.momentum.RSIIndicator(df_t["Close"], window=14).rsi().dropna()
                    if not rsi_s.empty:
                        rsi_val = float(rsi_s.iloc[-1])
                        if rsi_val >= 70:
                            rsi_label = "<div style='font-size:12px;font-weight:600;color:#f87171;margin-top:2px;'>Overbought (>70)</div>"
                        elif rsi_val <= 30:
                            rsi_label = "<div style='font-size:12px;font-weight:600;color:#4ade80;margin-top:2px;'>Oversold (<30)</div>"
                        else:
                            rsi_label = "<div style='font-size:12px;font-weight:600;color:#94a3b8;margin-top:2px;'>Neutral (30–70)</div>"
                        res["NIFTY RSI"] = f"{rsi_val:.1f}{rsi_label}"
                break
            except Exception:
                pass

    return res

@st.cache_data(ttl=120, show_spinner=False)
def get_gift_nifty_data():
    """Fetch GIFT Nifty level, day change, and percentage change."""
    # Method 1: nsepython marketStatus
    if _NSE_AVAILABLE:
        try:
            status = nse_marketStatus()
            gift = status.get("giftnifty", {}) if isinstance(status, dict) else {}
            last_price = gift.get("LASTPRICE")
            day_change = gift.get("DAYCHANGE")
            pct_change = gift.get("PERCHANGE")
            if last_price is not None and day_change is not None:
                lp = float(str(last_price).replace(",", ""))
                dc = float(str(day_change).replace(",", ""))
                pc = float(str(pct_change).replace(",", "")) if pct_change is not None else 0.0
                return lp, dc, pc
        except Exception:
            pass

    # Method 2: Direct NSE marketStatus API with browser headers
    try:
        import requests
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "*/*",
            "Referer": "https://www.nseindia.com/"
        })
        session.get("https://www.nseindia.com", timeout=6)
        r = session.get("https://www.nseindia.com/api/marketStatus", timeout=6)
        if r.status_code == 200:
            gift = r.json().get("giftnifty", {})
            last_price = gift.get("LASTPRICE")
            day_change = gift.get("DAYCHANGE")
            pct_change = gift.get("PERCHANGE")
            if last_price is not None and day_change is not None:
                lp = float(str(last_price).replace(",", ""))
                dc = float(str(day_change).replace(",", ""))
                pc = float(str(pct_change).replace(",", "")) if pct_change is not None else 0.0
                return lp, dc, pc
    except Exception:
        pass

    return None, None, None

@st.cache_data(ttl=1800, show_spinner=False)
def get_nifty50_pe():
    """
    Fetch Nifty 50 trailing P/E ratio.
    Method 1: NSE allIndices API (authoritative).
    Method 2: Constituent calculation / fallback.
    """
    import requests

    # ── Method 1: NSE allIndices API ─────────────────────────────────────────
    try:
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "application/json",
            "Referer": "https://www.nseindia.com/"
        })
        session.get("https://www.nseindia.com", timeout=6)
        resp = session.get("https://www.nseindia.com/api/allIndices", timeout=6)
        if resp.status_code == 200:
            for item in resp.json().get("data", []):
                if item.get("index") == "NIFTY 50":
                    pe = item.get("pe")
                    if pe and str(pe).strip() not in ("", "0", "None"):
                        return round(float(pe), 2)
    except Exception:
        pass

    # ── Method 2: Market-cap weighted P/E from top constituents ──────────────
    try:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        def _fetch(ticker):
            try:
                info = yf.Ticker(ticker).info
                mc = info.get("marketCap") or 0
                pe = info.get("trailingPE") or 0
                if mc > 0 and pe > 0:
                    return mc, mc / pe
            except Exception:
                pass
            return None

        total_mc = 0.0
        total_earn = 0.0
        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(_fetch, t): t for t in NIFTY_50[:15]}
            for f in as_completed(futures):
                res = f.result()
                if res:
                    total_mc += res[0]
                    total_earn += res[1]

        if total_earn > 0:
            return round(total_mc / total_earn, 2)
    except Exception:
        pass

    return None

@st.cache_data(ttl=3600, show_spinner=False)
def get_fiidii():
    # First try nsepython (works locally with Indian IP)
    try:
        from nsepython import nse_fiidii
        df = nse_fiidii()
        dii_net = float(str(df[df["category"] == "DII"]["netValue"].iloc[0]).replace(",", ""))
        fii_net = float(str(df[df["category"] == "FII/FPI"]["netValue"].iloc[0]).replace(",", ""))
        return {"FII": fii_net, "DII": dii_net}
    except Exception:
        pass

    # Fallback: direct NSE API call with browser headers (for cloud deployments)
    try:
        import requests
        session = requests.Session()
        session.get("https://www.nseindia.com", timeout=10, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        })
        resp = session.get(
            "https://www.nseindia.com/api/fiidiiTradeReact",
            timeout=10,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                "Referer": "https://www.nseindia.com/",
                "Accept": "application/json",
            }
        )
        data = resp.json()
        fii_net, dii_net = None, None
        for item in data:
            cat = item.get("category", "")
            if "FII" in cat or "FPI" in cat:
                fii_net = float(str(item.get("netValue", 0)).replace(",", ""))
            elif cat == "DII":
                dii_net = float(str(item.get("netValue", 0)).replace(",", ""))
        if fii_net is not None and dii_net is not None:
            return {"FII": fii_net, "DII": dii_net}
    except Exception:
        pass

    return {"FII": None, "DII": None}

def _fii_json_path():
    import os
    here = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
    return os.path.join(here, "fii_stake_data.json")

def _fii_json_mtime():
    import os
    p = _fii_json_path()
    return os.path.getmtime(p) if os.path.exists(p) else 0

@st.cache_data(ttl=86400, show_spinner=False)  # quarterly data — refresh once a day
def get_fii_stake_increases(_mtime=None):
    """
    Returns top 10 NIFTY 50 stocks where FII/FPI increased stake last quarter.
    Primary source: fii_stake_data.json committed daily by GitHub Actions.
    Fallback: live NSE API call (works on Indian IPs only).
    """
    import json, os, requests

    # --- Primary: read from pre-fetched JSON (committed by GitHub Actions) ---
    json_path = _fii_json_path()
    if os.path.exists(json_path):
        try:
            with open(json_path, encoding="utf-8") as f:
                stored = json.load(f)
            data = stored.get("data", [])
            if data:
                return data
        except Exception:
            pass

    # --- Fallback: live NSE call (Indian IP only) ---
    results = []
    session = requests.Session()
    try:
        session.get("https://www.nseindia.com", timeout=10, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        })
    except Exception:
        pass

    api_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
        "Referer": "https://www.nseindia.com/",
        "Accept": "application/json",
    }

    for symbol in [t.replace(".NS", "") for t in NIFTY_50]:
        try:
            resp = session.get(
                f"https://www.nseindia.com/api/corporate-shareholding-patterns?index=equities&symbol={symbol}",
                timeout=10, headers=api_headers
            )
            records = resp.json()
            if isinstance(records, dict):
                records = records.get("data", [])
            if len(records) < 2:
                continue

            def extract_fii(rec):
                for key in ["fiiFpiHolding", "totalForeignPortfolioInvestors", "fii", "FII", "fiiHolding"]:
                    if key in rec:
                        try:
                            return float(str(rec[key]).replace("%", "").strip())
                        except Exception:
                            pass
                return None

            latest_fii = extract_fii(records[0])
            prev_fii   = extract_fii(records[1])
            if latest_fii is None or prev_fii is None:
                continue
            change = round(latest_fii - prev_fii, 2)
            if change > 0:
                results.append({
                    "sr. no.": 0,
                    "company": symbol,
                    "current FII %": round(latest_fii, 2),
                    "prev quarter %": round(prev_fii, 2),
                    "change (pp)": change,
                })
        except Exception:
            pass

    results = sorted(results, key=lambda x: float(str(x["change (pp)"]).replace("+", "")), reverse=True)[:10]
    for i, r in enumerate(results):
        r["sr. no."] = i + 1
    return results

COMMODITIES = {
    "CL=F":  {"name": "WTI Crude Oil",  "unit": "USD/bbl"},
    "BZ=F":  {"name": "Brent Crude",    "unit": "USD/bbl"},
    "NG=F":  {"name": "Natural Gas",    "unit": "USD/MMBtu"},
    "GC=F":  {"name": "Gold",           "unit": "USD/troy oz"},
    "SI=F":  {"name": "Silver",         "unit": "USD/troy oz"},
}

@st.cache_data(ttl=300, show_spinner=False)

def get_fii_lookup_dict():
    """Returns a fast {symbol: record} dict of recent FII stake changes for top 2000 companies."""
    data = get_fii_stake_increases(_mtime=_fii_json_mtime())
    lookup = {}
    for r in data:
        sym = r.get("company", "").upper().replace(".NS", "").strip()
        if sym:
            lookup[sym] = r
    return lookup

def get_commodity_data():
    import time as _time
    # Live USD/INR for Gold & Silver INR conversion
    usdinr = None
    try:
        _fx = yf.Ticker("USDINR=X").history(period="5d")
        if not _fx.empty:
            usdinr = float(_fx["Close"].dropna().iloc[-1])
    except Exception:
        pass

    results = []
    for t, meta in COMMODITIES.items():
        try:
            df_t = yf.Ticker(t).history(period="5y")
            if df_t.empty or len(df_t) < 2:
                continue
            df_t = df_t.dropna(subset=["Close"])
            current = float(df_t["Close"].iloc[-1])
            prev    = float(df_t["Close"].iloc[-2])
            ath     = float(df_t["High"].max())
            name    = meta["name"]

            inr_price = None
            if usdinr:
                if name == "Gold":
                    inr_price = f"₹{round(current * usdinr / 31.1035 * 10):,} /10g"
                elif name == "Silver":
                    inr_price = f"₹{round(current * usdinr / 31.1035 * 1000):,} /kg"

            results.append({
                "commodity":     name,
                "unit":          meta["unit"],
                "current price": round(current, 2),
                "INR spot equiv.": inr_price if inr_price else "—",
                "day change %":  round((current / prev - 1) * 100, 2),
                "% from 5Y high": round((current / ath - 1) * 100, 2),
            })
        except Exception:
            pass
    return results

MF_SCHEMES = {
    # Large Cap - Direct Growth (verified against api.mfapi.in)
    120465: ("Axis Large Cap Fund (Bluechip)",      "Large Cap"),
    119018: ("HDFC Large Cap Fund (Top 100)",       "Large Cap"),
    120586: ("ICICI Pru Large Cap Fund (Bluechip)", "Large Cap"),
    119598: ("SBI Large Cap Fund (Bluechip)",       "Large Cap"),
    118825: ("Mirae Asset Large Cap Fund",          "Large Cap"),
    118632: ("Nippon India Large Cap Fund",         "Large Cap"),
    # Flexi Cap - Direct Growth
    122639: ("Parag Parikh Flexi Cap Fund",         "Flexi Cap"),
    118955: ("HDFC Flexi Cap Fund",                 "Flexi Cap"),
    120468: ("Axis Focused Fund",                   "Flexi Cap"),
    129046: ("Motilal Oswal Flexi Cap Fund",        "Flexi Cap"),
    # Mid Cap - Direct Growth
    118989: ("HDFC Mid Cap Fund",                   "Mid Cap"),
    120381: ("ICICI Pru Mid Cap Fund",              "Mid Cap"),
    120505: ("Axis Midcap Fund",                    "Mid Cap"),
    119775: ("Kotak Mid Cap Fund",                  "Mid Cap"),
    # Small Cap - Direct Growth
    125354: ("Axis Small Cap Fund",                 "Small Cap"),
    118778: ("Nippon India Small Cap Fund",         "Small Cap"),
    130503: ("HDFC Small Cap Fund",                 "Small Cap"),
    120828: ("Quant Small Cap Fund",                "Small Cap"),
    # Index - Direct Growth
    120716: ("UTI Nifty 50 Index Fund",             "Index"),
    147794: ("Motilal Oswal Nifty 50 Index Fund",   "Index"),
    # Hybrid - Direct Growth
    118968: ("HDFC Balanced Advantage Fund",        "Hybrid"),
    120377: ("ICICI Pru Balanced Advantage Fund",   "Hybrid"),
}

@st.cache_data(ttl=3600, show_spinner=False)
def get_top_mutual_funds():
    import requests
    from datetime import datetime, timezone, timedelta
    from concurrent.futures import ThreadPoolExecutor, as_completed

    max_stale_days = 14
    today_ist = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()

    def fetch_fund(scheme_code, name, category):
        try:
            resp = requests.get(
                f"https://api.mfapi.in/mf/{scheme_code}",
                timeout=15
            )
            if resp.status_code != 200:
                return None
            data = resp.json().get("data", [])
            if len(data) < 22:
                return None

            # Reject stale/discontinued funds
            latest_dt = datetime.strptime(data[0]["date"], "%d-%m-%Y").date()
            if (today_ist - latest_dt).days > max_stale_days:
                return None

            def nav(i):
                return float(data[i]["nav"])

            current = nav(0)
            daily   = round((current / nav(1)   - 1) * 100, 2) if len(data) > 1   and nav(1) > 0   else None
            weekly  = round((current / nav(5)   - 1) * 100, 2) if len(data) > 5   and nav(5) > 0   else None
            monthly = round((current / nav(21)  - 1) * 100, 2) if len(data) > 21  and nav(21) > 0  else None
            yearly  = round((current / nav(252) - 1) * 100, 2) if len(data) > 252 and nav(252) > 0 else None

            return {
                "fund name":    name,
                "category":     category,
                "NAV (₹)":      round(current, 2),
                "daily %":      daily,
                "weekly %":     weekly,
                "monthly %":    monthly,
                "yearly %":     yearly,
            }
        except Exception:
            return None

    results = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(fetch_fund, code, name, cat): code
            for code, (name, cat) in MF_SCHEMES.items()
        }
        for future in as_completed(futures):
            res = future.result()
            if res:
                results.append(res)

    results.sort(key=lambda x: (x.get("weekly %") is not None, x.get("weekly %") or 0), reverse=True)
    for i, r in enumerate(results):
        r["sr. no."] = i + 1
    return results

# ── Extended commodity list for the dedicated tab ─────────────────────────────
FULL_COMMODITIES = {
    "CL=F":  {"name": "WTI Crude Oil",   "unit": "USD/bbl"},
    "BZ=F":  {"name": "Brent Crude",     "unit": "USD/bbl"},
    "NG=F":  {"name": "Natural Gas",     "unit": "USD/MMBtu"},
    "GC=F":  {"name": "Gold",            "unit": "USD/troy oz"},
    "SI=F":  {"name": "Silver",          "unit": "USD/troy oz"},
    "HG=F":  {"name": "Copper",          "unit": "USD/lb"},
    "ZW=F":  {"name": "Wheat",           "unit": "USD/bushel"},
    "ZC=F":  {"name": "Corn",            "unit": "USD/bushel"},
    "PA=F":  {"name": "Palladium",       "unit": "USD/troy oz"},
    "ALI=F": {"name": "Aluminium",       "unit": "USD/lb"},
}

CURRENCY_PAIRS = {
    "USDINR=X": "USD / INR",
    "EURINR=X": "EUR / INR",
    "GBPINR=X": "GBP / INR",
    "JPYINR=X": "JPY / INR",
    "CNYINR=X": "CNY / INR",
    "DX-Y.NYB": "US Dollar Index (DXY)",
}

@st.cache_data(ttl=300, show_spinner=False)
def get_extended_commodity_data():
    import time as _time

    # Fetch live USD/INR rate for Gold & Silver INR conversion
    usdinr = None
    try:
        _fx = yf.Ticker("USDINR=X").history(period="5d")
        if not _fx.empty:
            usdinr = float(_fx["Close"].dropna().iloc[-1])
    except Exception:
        pass

    results = []
    for t, meta in FULL_COMMODITIES.items():
        try:
            df_t = yf.Ticker(t).history(period="5y")
            if df_t.empty or len(df_t) < 2:
                continue
            df_t = df_t.dropna(subset=["Close"])
            if len(df_t) < 2:
                continue
            c   = float(df_t["Close"].iloc[-1])
            ath = float(df_t["High"].max())

            def _p(n, _c=c, _df=df_t):
                return round((_c / float(_df["Close"].iloc[-(n + 1)]) - 1) * 100, 2) if len(_df) > n else None

            pct_ath = round((c / ath - 1) * 100, 2)
            wk      = _p(5) or 0
            name    = meta["name"]

            if "Crude" in name or "Oil" in name:
                if wk > 3:    insight = "Rising crude pressures India's CAD and fuel inflation — watch for RBI response."
                elif wk > 0:  insight = "Steady crude; manageable import bill for India in near term."
                elif wk > -3: insight = "Softening crude benefits India's trade deficit and eases inflation."
                else:         insight = "Sharp crude fall signals global demand weakness; positive for India inflation."
            elif "Gas" in name:
                if wk > 5:    insight = "Surging gas costs raise input costs for fertiliser and power sectors."
                elif wk > 0:  insight = "Gas prices firm; watch GAIL, IGL, Petronet margins."
                else:         insight = "Cooling gas prices ease energy costs for industry."
            elif "Gold" in name:
                if pct_ath >= -3: insight = "Gold near 5Y high — strong safe-haven bid; signals macro uncertainty."
                elif wk > 1:      insight = "Gold rising; defensive positioning increasing globally."
                elif wk < -2:     insight = "Gold retreating; risk appetite returning to equities."
                else:             insight = "Gold consolidating; watch DXY direction for next move."
            elif "Silver" in name:
                if wk > 3:    insight = "Silver outpacing gold (ratio compressing) — industrial demand strong."
                elif wk < -3: insight = "Silver underperforming; industrial demand concerns or gold weakness."
                else:         insight = "Silver tracking gold with higher volatility; watch industrial PMI data."
            elif "Copper" in name:
                if wk > 2:    insight = "Copper surge signals strong global industrial/construction activity."
                elif wk < -2: insight = "Copper weakness flags slowing global growth; monitor China PMI."
                else:         insight = "Copper range-bound; mixed signals on global manufacturing cycle."
            elif "Wheat" in name or "Corn" in name:
                if wk > 3:    insight = "Agri commodity spike raises food inflation risks; watch CPI prints."
                elif wk < -3: insight = "Agri prices easing; food inflation relief ahead."
                else:         insight = "Agri prices stable; benign food inflation environment."
            elif "Palladium" in name:
                if wk > 3:    insight = "Palladium rising; EV transition may be slower than expected (petrol catalysts)."
                elif wk < -3: insight = "Palladium weak; EV adoption accelerating, reducing autocatalyst demand."
                else:         insight = "Palladium range-bound; watch auto sector and EV penetration data."
            elif "Aluminium" in name:
                if wk > 2:    insight = "Aluminium rising; strong demand from EVs, infra, and packaging sectors."
                elif wk < -2: insight = "Aluminium under pressure; watch China industrial output and LME inventory."
                else:         insight = "Aluminium stable; balanced supply-demand globally."
            else:
                if pct_ath >= -5: insight = "Near 5Y high; exceptional momentum."
                elif wk > 0:      insight = "Positive trend; monitor for continuation."
                else:             insight = "Under pressure; watch key support levels."

            # INR price for Gold (₹/10g) and Silver (₹/kg) — Latur/MCX reference rate
            # 1 troy oz = 31.1035 g
            inr_price = None
            inr_unit  = None
            if usdinr:
                if name == "Gold":
                    inr_price = f"₹{round(c * usdinr / 31.1035 * 10):,} /10g"
                    inr_unit  = "₹/10g"
                elif name == "Silver":
                    inr_price = f"₹{round(c * usdinr / 31.1035 * 1000):,} /kg"
                    inr_unit  = "₹/kg"

            results.append({
                "commodity":  name,
                "unit":       meta["unit"],
                "price":      round(c, 2),
                "INR spot equiv.": inr_price if inr_price else "—",
                "day %":      _p(1),
                "week %":     _p(5),
                "month %":    _p(21),
                "quarter %":  _p(63),
                "yearly %":   _p(252),
                "% from 5Y high": pct_ath,
                "insight":    insight,
            })
        except Exception:
            pass
    return results

@st.cache_data(ttl=300, show_spinner=False)
def get_currency_data():
    import time as _time
    results = []
    for t, pair in CURRENCY_PAIRS.items():
        try:
            df_t = yf.Ticker(t).history(period="5y")
            if df_t.empty or len(df_t) < 2:
                continue
            df_t = df_t.dropna(subset=["Close"])
            if len(df_t) < 2:
                continue
            c   = float(df_t["Close"].iloc[-1])
            ath = float(df_t["High"].max())

            def _p(n, _c=c, _df=df_t):
                return round((_c / float(_df["Close"].iloc[-(n + 1)]) - 1) * 100, 2) if len(_df) > n else None

            pct_ath = round((c / ath - 1) * 100, 2)
            wk      = _p(5) or 0

            if "USD / INR" in pair:
                if wk > 0.5:    insight = "Rupee depreciating vs USD — FII equity outflows likely; import costs rise."
                elif wk < -0.5: insight = "Rupee strengthening vs USD — positive for FII inflows and lower import inflation."
                else:           insight = "USD/INR stable; RBI likely managing range via interventions."
            elif "EUR / INR" in pair:
                if wk > 0.5:    insight = "EUR/INR rising; Euro-zone resilience or rupee weakness driving move."
                elif wk < -0.5: insight = "EUR/INR falling; watch ECB policy divergence vs RBI."
                else:           insight = "EUR/INR range-bound; eurozone and India macro in equilibrium."
            elif "GBP / INR" in pair:
                if wk > 0.5:    insight = "GBP gaining on INR; UK data beating or BoE hawkishness."
                elif wk < -0.5: insight = "GBP softening vs INR; UK growth concerns or dovish BoE signals."
                else:           insight = "GBP/INR stable; limited directional catalyst in near term."
            elif "JPY / INR" in pair:
                if wk > 0.5:    insight = "Yen strengthening; risk-off globally or BoJ hike — watch carry trade unwind."
                elif wk < -0.5: insight = "Yen weakening; carry trade intact; Japan keeping rates low."
                else:           insight = "JPY/INR flat; BoJ-RBI policy divergence on hold."
            elif "CNY / INR" in pair:
                if wk > 0.3:    insight = "Yuan gaining on INR; China stimulus or trade surplus driving strength."
                elif wk < -0.3: insight = "Yuan softening; China growth concerns or PBoC easing."
                else:           insight = "CNY/INR stable; China-India trade dynamics balanced."
            elif "DXY" in pair:
                if wk > 0.5:    insight = "Strong DXY pressures EM currencies and commodities — headwind for Indian equities."
                elif wk < -0.5: insight = "Weakening DXY boosts EM/commodities; supportive for Indian market inflows."
                else:           insight = "DXY neutral; global macro in wait-and-watch mode."
            else:
                insight = "Monitor trend for directional cues."

            results.append({
                "pair":           pair,
                "rate":           round(c, 4),
                "day %":          _p(1),
                "week %":         _p(5),
                "month %":        _p(21),
                "yearly %":       _p(252),
                "% from 5Y high": pct_ath,
                "insight":        insight,
            })
        except Exception:
            pass
    return results

@st.cache_data(ttl=1800, show_spinner=False)
def get_market_breadth():
    tickers = get_nifty500_tickers()
    res = {
        "total": 0, "advances": 0, "declines": 0, "unchanged": 0,
        "above_200dma": 0, "above_50dma": 0,
        "new_52w_highs": 0, "new_52w_lows": 0,
        "high_stocks": [], "low_stocks": [],
    }
    try:
        df = yf.download(tickers, period="1y", interval="1d", progress=False, threads=2)
        for t in tickers:
            try:
                if isinstance(df.columns, pd.MultiIndex):
                    if t not in df.columns.get_level_values(1):
                        continue
                    df_t = df.xs(t, axis=1, level=1).dropna()
                else:
                    df_t = df.dropna()
                if len(df_t) < 52:
                    continue

                close   = df_t["Close"]
                current = float(close.iloc[-1])
                prev    = float(close.iloc[-2])
                res["total"] += 1

                if current > prev:      res["advances"]  += 1
                elif current < prev:    res["declines"]  += 1
                else:                   res["unchanged"] += 1

                if len(df_t) >= 200 and current > float(close.iloc[-200:].mean()):
                    res["above_200dma"] += 1
                if len(df_t) >= 50 and current > float(close.iloc[-50:].mean()):
                    res["above_50dma"] += 1

                n = min(len(df_t), 252)
                high52 = float(df_t["High"].iloc[-n:].max())
                low52  = float(df_t["Low"].iloc[-n:].min())

                if high52 > 0 and (current / high52 - 1) * 100 >= -1.5:
                    res["new_52w_highs"] += 1
                    res["high_stocks"].append(t.replace(".NS", ""))
                if low52 > 0 and (current / low52 - 1) * 100 <= 1.5:
                    res["new_52w_lows"] += 1
                    res["low_stocks"].append(t.replace(".NS", ""))
            except Exception:
                pass
    except Exception:
        pass
    return res

@st.cache_data(ttl=600, show_spinner=False)
def get_corporate_announcements():
    import urllib.request
    import json
    import ssl
    import re
    from datetime import datetime
    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor

    ssl_ctx = ssl._create_unverified_context()
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
    }

    raw_deals = []
    val_pattern = r"(?:Rs\.?|₹|INR)?\s*([\d,]+(?:\.\d+)?)\s*(Cr|Crore|Lakh|Lakhs|Million|Billion|Mn|Bn)"
    pos_words = ["win", "order", "contract", "award", "deal", "bid", "bagged"]
    neg_words = ["penalty", "default", "show cause", "fine"]

    # 1. Fetch NSE Data
    try:
        url = "https://www.nseindia.com/api/corporate-announcements?index=equities"
        req_main = urllib.request.Request("https://www.nseindia.com", headers=headers)
        with urllib.request.urlopen(req_main, timeout=10, context=ssl_ctx) as response:
            cookie = response.headers.get('Set-Cookie')
            
        nse_headers = headers.copy()
        if cookie:
            nse_headers['Cookie'] = cookie
            
        req = urllib.request.Request(url, headers=nse_headers)
        with urllib.request.urlopen(req, timeout=10, context=ssl_ctx) as response:
            data = json.loads(response.read().decode('utf-8'))
            
        announcements = data.get("data", data) if isinstance(data, dict) else data
        
        for item in announcements:
            raw_text = str(item.get("attchmntText", "")) + " " + str(item.get("desc", ""))
            text_lower = raw_text.lower()
            
            is_pos = any(w in text_lower for w in pos_words)
            is_neg = any(w in text_lower for w in neg_words)
            is_reg30 = "regulation 30" in text_lower
            
            if not is_pos and not is_neg and not is_reg30:
                continue 
                
            sentiment = "pos" if is_pos else ("neg" if is_neg else "reg30")
            
            deal_value = "N/A"
            match = re.search(val_pattern, raw_text, re.IGNORECASE)
            if match:
                deal_value = match.group(0).strip()
                
            clean_text = raw_text.replace("\n", " ").replace("\r", " ").strip()
            if len(clean_text) > 140:
                clean_text = clean_text[:137] + "..."
                
            obj = {
                "symbol": item.get("symbol", "N/A"),
                "company": item.get("sm_name", "N/A"),
                "text": clean_text,
                "date": item.get("an_dt", "").split(" ")[0] if item.get("an_dt") else "",
                "link": item.get("attchmntFile") or "#",
                "sentiment": sentiment,
                "deal_value": deal_value,
                "market_cap": "N/A",
                "source": "NSE"
            }
            raw_deals.append(obj)
    except Exception as e:
        print("NSE API ERROR:", e)

    # 2. Fetch BSE Data
    try:
        today_str = datetime.now().strftime("%Y%m%d")
        bse_url = f"https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w?pageno=1&strCat=-1&strPrevDate={today_str}&strScrip=&strSearch=P&strToDate={today_str}&strType=C"
        bse_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
            'Accept': 'application/json, text/plain, */*',
            'Origin': 'https://www.bseindia.com',
            'Referer': 'https://www.bseindia.com/',
        }
        req_bse = urllib.request.Request(bse_url, headers=bse_headers)
        with urllib.request.urlopen(req_bse, timeout=10, context=ssl_ctx) as response:
            bse_data = json.loads(response.read().decode('utf-8'))
            if "Table" in bse_data:
                for item in bse_data["Table"]:
                    raw_text = str(item.get("HEADLINE", "")) + " " + str(item.get("NEWSSUB", ""))
                    text_lower = raw_text.lower()
                    
                    is_pos = any(w in text_lower for w in pos_words)
                    is_neg = any(w in text_lower for w in neg_words)
                    is_reg30 = "regulation 30" in text_lower
                    
                    if not is_pos and not is_neg and not is_reg30:
                        continue
                        
                    sentiment = "pos" if is_pos else ("neg" if is_neg else "reg30")
                    
                    deal_value = "N/A"
                    match = re.search(val_pattern, raw_text, re.IGNORECASE)
                    if match:
                        deal_value = match.group(0).strip()
                        
                    clean_text = raw_text.replace("\n", " ").replace("\r", " ").strip()
                    if len(clean_text) > 140:
                        clean_text = clean_text[:137] + "..."
                        
                    scrip = str(item.get("SCRIP_CD", "N/A"))
                    
                    company_name = "BSE Co."
                    if item.get("NEWSSUB"):
                        parts = item["NEWSSUB"].split("-")
                        if len(parts) > 0:
                            company_name = parts[0].strip()
                            
                    att_name = (item.get("ATTACHMENTNAME") or "").strip()
                    obj = {
                        "symbol": f"{scrip}.BO" if scrip != "N/A" else "N/A",
                        "company": company_name,
                        "text": clean_text,
                        "date": item.get("NEWS_DT", "").split("T")[0] if item.get("NEWS_DT") else "",
                        "link": f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att_name}" if att_name else "#",
                        "sentiment": sentiment,
                        "deal_value": deal_value,
                        "market_cap": "N/A",
                        "source": "BSE"
                    }
                    raw_deals.append(obj)
    except Exception as e:
        print("BSE API ERROR:", e)

    # 3. Fetch Market Caps concurrently
    try:
        symbols_to_fetch = list(set([d["symbol"] for d in raw_deals if d["symbol"] != "N/A"]))
        mcap_cache = {}
        
        def fetch_mcap(sym):
            try:
                fetch_sym = sym if sym.endswith(".BO") else f"{sym}.NS"
                info = yf.Ticker(fetch_sym).info
                mcap = info.get("marketCap")
                if mcap:
                    if mcap >= 1e7:
                        return f"₹{mcap/1e7:,.2f} Cr"
                    return f"₹{mcap:,}"
            except Exception:
                pass
            return "N/A"
            
        with ThreadPoolExecutor(max_workers=10) as executor:
            results = executor.map(fetch_mcap, symbols_to_fetch)
            for sym, mcap in zip(symbols_to_fetch, results):
                mcap_cache[sym] = mcap
                
        for d in raw_deals:
            if d["symbol"] in mcap_cache:
                d["market_cap"] = mcap_cache[d["symbol"]]
    except Exception as e:
        print("MCAP ERROR:", e)
        
    return {"deals": raw_deals}

@st.cache_data(ttl=300, show_spinner=False)
def get_options_snapshot(symbol="NIFTY"):
    import requests
    session = requests.Session()
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        session.get("https://www.nseindia.com", timeout=10, headers=hdrs)
        session.get("https://www.nseindia.com/option-chain", timeout=10, headers=hdrs)
    except Exception as e:
        return {"error": f"Cannot reach NSE — this feature requires an Indian IP address. ({type(e).__name__})"}
    try:
        resp = session.get(
            f"https://www.nseindia.com/api/option-chain-indices?symbol={symbol}",
            timeout=15,
            headers={**hdrs, "Referer": "https://www.nseindia.com/option-chain", "Accept": "application/json"},
        )
        if resp.status_code != 200:
            return {"error": f"NSE returned HTTP {resp.status_code} — this feature requires an Indian IP address."}
        data = resp.json()
    except Exception as e:
        return {"error": f"Option chain fetch failed — this feature requires an Indian IP address. ({type(e).__name__})"}
    try:
        records       = data["records"]["data"]
        expiry_dates  = data["records"]["expiryDates"]
        spot          = float(data["records"]["underlyingValue"])
        nearest_exp   = expiry_dates[0]
        chain         = [r for r in records if r.get("expiryDate") == nearest_exp]

        total_call_oi = sum(r.get("CE", {}).get("openInterest", 0) for r in records if "CE" in r)
        total_put_oi  = sum(r.get("PE", {}).get("openInterest", 0) for r in records if "PE" in r)
        pcr           = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else None

        rows = []
        for r in chain:
            strike = r.get("strikePrice", 0)
            rows.append({
                "call OI":   int(r.get("CE", {}).get("openInterest", 0)),
                "call Δ OI": int(r.get("CE", {}).get("changeinOpenInterest", 0)),
                "call LTP":  r.get("CE", {}).get("lastPrice", "-"),
                "strike":    int(strike),
                "put LTP":   r.get("PE", {}).get("lastPrice", "-"),
                "put OI":    int(r.get("PE", {}).get("openInterest", 0)),
                "put Δ OI":  int(r.get("PE", {}).get("changeinOpenInterest", 0)),
            })
        rows.sort(key=lambda x: x["strike"])

        # Max pain
        strikes    = [r["strike"] for r in rows]
        call_oi_m  = {r["strike"]: r["call OI"] for r in rows}
        put_oi_m   = {r["strike"]: r["put OI"]  for r in rows}
        min_pain, max_pain = None, None
        for cand in strikes:
            pain = sum(
                max(0, s - cand) * call_oi_m.get(s, 0) +
                max(0, cand - s) * put_oi_m.get(s, 0)
                for s in strikes
            )
            if min_pain is None or pain < min_pain:
                min_pain, max_pain = pain, cand

        atm_rows = [r for r in rows if spot > 0 and abs(r["strike"] - spot) / spot <= 0.10]
        return {
            "error": None, "symbol": symbol, "spot": spot, "expiry": nearest_exp,
            "pcr": pcr, "max_pain": max_pain,
            "total_call_oi": total_call_oi, "total_put_oi": total_put_oi,
            "atm_rows": atm_rows,
        }
    except Exception as e:
        return {"error": f"Error parsing NSE data: {e}"}

@st.cache_data(ttl=3600, show_spinner=False)
def get_earnings_calendar():
    import requests
    from datetime import datetime, timezone

    # Method 1: NSE Event Calendar (Indian IP required)
    try:
        session = requests.Session()
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Referer": "https://www.nseindia.com/",
        }
        session.get("https://www.nseindia.com", timeout=10, headers={**hdrs, "Accept": "text/html"})
        resp = session.get("https://www.nseindia.com/api/event-calendar", timeout=15, headers=hdrs)
        if resp.status_code == 200:
            today = datetime.now(timezone.utc).date()
            results = []
            for e in resp.json():
                purpose = e.get("purpose", "")
                if any(k in purpose.lower() for k in ("result", "quarterly", "financial", "dividend")):
                    try:
                        ev_date = datetime.strptime(e.get("date", ""), "%d-%b-%Y").date()
                        if ev_date >= today:
                            results.append({
                                "company": e.get("symbol", ""),
                                "date":    e.get("date", ""),
                                "event":   purpose,
                            })
                    except Exception:
                        pass
            results.sort(key=lambda x: datetime.strptime(x["date"], "%d-%b-%Y"))
            if results:
                return {"data": results[:60], "source": "NSE Event Calendar", "error": None}
    except Exception:
        pass

    # Method 2: Yahoo Finance fallback (any IP)
    results = []
    for t in NIFTY_50:
        try:
            cal = yf.Ticker(t).calendar
            if cal is None:
                continue
            dates = cal.get("Earnings Date", []) if isinstance(cal, dict) else []
            if not isinstance(dates, list):
                dates = [dates]
            for d in dates:
                if d:
                    results.append({
                        "company": t.replace(".NS", ""),
                        "date":    str(d)[:10],
                        "event":   "Quarterly Results (est.)",
                    })
        except Exception:
            pass
    results.sort(key=lambda x: x.get("date", ""))
    if results:
        return {"data": results[:60], "source": "Yahoo Finance (estimates)", "error": None}

    return {"data": [], "source": None,
            "error": "Earnings data unavailable. NSE Event Calendar requires an Indian IP address."}

def _section(title, icon="", subtitle=""):
    """Render a styled section header with left accent bar."""
    sub_html = f'<div style="font-size:12px;color:#64748b;margin-top:3px;">{subtitle}</div>' if subtitle else ""
    st.markdown(f"""
    <div style="background:linear-gradient(90deg,rgba(59,130,246,.12) 0%,transparent 100%);
                border-left:3px solid #3b82f6;border-radius:0 8px 8px 0;
                padding:10px 16px;margin:18px 0 8px 0;">
        <div style="font-size:15px;font-weight:700;color:#e2e8f0;">{icon}&nbsp;{title}</div>
        {sub_html}
    </div>""", unsafe_allow_html=True)


def _color_pct(df):
    pct_cols = [c for c in df.columns if any(
        k in str(c).lower() for k in ['%', 'alpha', 'change', 'return', 'daily', 'weekly', 'monthly', 'quarterly', 'yearly'])]

    def _c(v):
        try:
            num = float(str(v).replace('%','').replace('₹','').replace(',','').replace('+','').strip())
            if num > 0:  return 'color:#00e676;font-weight:600'
            if num < 0:  return 'color:#ff5252;font-weight:600'
        except Exception: pass
        return ''

    def _candle_c(v):
        v = str(v)
        if 'Green' in v or '▲' in v: return 'color:#00e676;font-weight:700'
        if 'Red' in v or '▼' in v:   return 'color:#ff5252;font-weight:700'
        return ''

    def _signal_c(v):
        v = str(v)
        if any(k in v for k in ('✅✅✅✅', 'Strong', 'Fanning Up', 'Fresh Cross', 'Bullish ✅', 'Inflow')):
            return 'color:#00e676;font-weight:600'
        if any(k in v for k in ('❌', 'Bearish', 'Flat/Mixed', 'Weak', 'Unconfirmed', 'Outflow')):
            return 'color:#ff5252'
        if any(k in v for k in ('⚠️', 'Watch', 'Likely', 'Neutral', 'Overbought', 'Aligned, Not')):
            return 'color:#fbbf24'
        return ''

    try:
        s = df.style
        # Format all float columns to 2 decimal places
        float_cols = df.select_dtypes(include=['float64', 'float32', 'float16']).columns.tolist()
        if float_cols:
            s = s.format({col: "{:.2f}" for col in float_cols}, na_rep="-")
        for col in pct_cols:
            if col in df.columns:
                s = s.map(_c, subset=[col])
        if 'candle' in df.columns:
            s = s.map(_candle_c, subset=['candle'])
        if 'action' in df.columns:
            s = s.map(_candle_c, subset=['action'])
        for col in ('MACD', 'MA alignment', 'overall confirmation', 'RSI (14)', 'volume (vs 20D avg)'):
            if col in df.columns:
                s = s.map(_signal_c, subset=[col])
        return s
    except Exception:
        return df.style


def run_dashboard():
    # ── Global CSS ──────────────────────────────────────────────────────────
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

    html, body, [class*="css"], .stApp {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    }
    .stApp {
        background: linear-gradient(145deg,#060b18 0%,#0c1628 55%,#080f1e 100%) !important;
    }
    .block-container { padding-top: 1.2rem !important; max-width: 100% !important; }

    /* ── Tabs ── */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
        background: rgba(255,255,255,.04);
        border-radius: 14px;
        padding: 5px;
        border: 1px solid rgba(255,255,255,.07);
    }
    .stTabs [data-baseweb="tab"] {
        background: transparent !important;
        border-radius: 9px;
        color: #64748b !important;
        font-size: 13px;
        font-weight: 500;
        padding: 7px 15px;
        border: none !important;
        white-space: nowrap;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg,#1d4ed8,#3b82f6) !important;
        color: #fff !important;
        box-shadow: 0 4px 18px rgba(59,130,246,.45) !important;
        font-weight: 700 !important;
    }
    .stTabs [data-baseweb="tab-highlight"] { display: none !important; }
    .stTabs [data-baseweb="tab"]:hover:not([aria-selected="true"]) {
        background: rgba(59,130,246,.12) !important;
        color: #93c5fd !important;
    }
    .stTabs [data-baseweb="tab-panel"] {
        padding-top: 18px !important;
    }

    /* ── Buttons ── */
    .stButton > button {
        background: linear-gradient(135deg,#1d4ed8,#3b82f6) !important;
        color: #fff !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        font-size: 13px !important;
        padding: 9px 22px !important;
        box-shadow: 0 4px 18px rgba(59,130,246,.35) !important;
        transition: all .2s !important;
    }
    .stButton > button:hover {
        background: linear-gradient(135deg,#2563eb,#60a5fa) !important;
        box-shadow: 0 6px 24px rgba(59,130,246,.55) !important;
        transform: translateY(-2px) !important;
    }

    /* ── Metrics ── */
    [data-testid="metric-container"] {
        background: rgba(255,255,255,.04);
        border: 1px solid rgba(255,255,255,.08);
        border-radius: 14px;
        padding: 14px 18px;
    }
    [data-testid="stMetricValue"] { font-size:1.55rem !important; font-weight:800 !important; color:#e2e8f0 !important; }
    [data-testid="stMetricLabel"] { font-size:.75rem !important; color:#64748b !important; font-weight:600 !important; letter-spacing:.6px; text-transform:uppercase; }
    [data-testid="stMetricDelta"] { font-size:.82rem !important; font-weight:600 !important; }

    /* ── Dataframes ── */
    .stDataFrame { border-radius: 12px !important; overflow: hidden; border: 1px solid rgba(255,255,255,.07) !important; }
    .stDataFrame table { background: rgba(10,14,26,.9) !important; color: #cbd5e1 !important; }
    .stDataFrame th {
        background: rgba(30,64,175,.35) !important;
        color: #93c5fd !important;
        font-size: 12px !important;
        font-weight: 700 !important;
        letter-spacing: .5px !important;
        text-transform: uppercase;
        border-bottom: 1px solid rgba(59,130,246,.3) !important;
        padding: 10px 14px !important;
    }
    .stDataFrame td { font-size: 13px !important; padding: 8px 14px !important; border-bottom: 1px solid rgba(255,255,255,.04) !important; }
    .stDataFrame tr:hover td { background: rgba(59,130,246,.06) !important; }

    /* ── Alerts ── */
    .stInfo > div { background:rgba(59,130,246,.1) !important; border:1px solid rgba(59,130,246,.25) !important; border-radius:10px !important; color:#93c5fd !important; }
    .stWarning > div { background:rgba(245,158,11,.1) !important; border:1px solid rgba(245,158,11,.25) !important; border-radius:10px !important; }
    .stError > div { background:rgba(239,68,68,.1) !important; border:1px solid rgba(239,68,68,.25) !important; border-radius:10px !important; }
    .stSuccess > div { background:rgba(0,230,118,.1) !important; border:1px solid rgba(0,230,118,.25) !important; border-radius:10px !important; }

    /* ── Text ── */
    h1,h2,h3,h4 { color:#e2e8f0 !important; font-weight:700 !important; }
    p, li { color:#cbd5e1 !important; }
    .stCaption { color:#475569 !important; font-size:12px !important; }
    a { color:#60a5fa !important; }
    a:hover { color:#93c5fd !important; }

    /* ── Divider ── */
    hr { border:none !important; border-top:1px solid rgba(255,255,255,.06) !important; margin:20px 0 !important; }

    /* ── Spinner ── */
    .stSpinner > div { border-color:#3b82f6 transparent transparent transparent !important; }

    /* ── Radio ── */
    .stRadio > label { color:#94a3b8 !important; }
    .stRadio [data-baseweb="radio"] { gap: 16px; }

    /* ── Scrollbar ── */
    ::-webkit-scrollbar { width:5px; height:5px; }
    ::-webkit-scrollbar-track { background:rgba(255,255,255,.02); }
    ::-webkit-scrollbar-thumb { background:rgba(59,130,246,.4); border-radius:3px; }
    ::-webkit-scrollbar-thumb:hover { background:rgba(59,130,246,.7); }

    /* ── News links ── */
    .news-item {
        background:rgba(255,255,255,.03);
        border:1px solid rgba(255,255,255,.07);
        border-radius:10px;
        padding:10px 14px;
        margin:6px 0;
        transition:background .2s;
    }
    .news-item:hover { background:rgba(59,130,246,.08); border-color:rgba(59,130,246,.25); }
    </style>
    """, unsafe_allow_html=True)

    # ── Branded header ───────────────────────────────────────────────────────
    import datetime as _dt
    _now = _dt.datetime.now().strftime("%d %b %Y, %I:%M %p")
    st.markdown(f"""
    <div style="background:linear-gradient(135deg,rgba(29,78,216,.55) 0%,rgba(59,130,246,.25) 50%,rgba(124,58,237,.25) 100%);
                border:1px solid rgba(59,130,246,.3);border-radius:18px;padding:20px 28px;
                margin-bottom:18px;backdrop-filter:blur(12px);
                display:flex;align-items:center;justify-content:space-between;">
        <div>
            <div style="font-size:24px;font-weight:800;color:#fff;letter-spacing:-.5px;">
                📈 &nbsp;Advanced Investor Dashboard
            </div>
            <div style="font-size:13px;color:#93c5fd;margin-top:5px;font-weight:400;">
                Real-time Indian &amp; Global Market Intelligence &nbsp;·&nbsp; NSE &nbsp;·&nbsp; BSE &nbsp;·&nbsp; MCX &nbsp;·&nbsp; {_now}
            </div>
        </div>
        <div style="display:flex;gap:10px;align-items:center;">
            <div style="background:rgba(0,230,118,.12);border:1px solid rgba(0,230,118,.35);border-radius:20px;
                        padding:5px 14px;font-size:12px;color:#00e676;font-weight:700;letter-spacing:.6px;">
                ● &nbsp;LIVE
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    col_a, col_b = st.columns([9, 1])
    with col_b:
        if st.button("🔄 Refresh"):
            st.cache_data.clear()
            st.rerun()

    tab1, tab_custom, tab10, tab_usa, tab4, tab5, tab6, tab3, tab7, tab8, tab9, tab2, tab_bb_cnbc = st.tabs([
        "🏭  Sectors",
        "📐  Custom Indices",
        "🚀 Dhamala",
        "🇺🇸 USA",
        "📰  News & Macro",
        "🌐  Global Markets",
        "📡  Market Breadth",
        "💎  Fundamentals",
        "🛢  Commodities",
        "🤝 Bids and Deals",
        "📅  Earnings",
        "📊  Scanners",
        "📺  Bloomberg & CNBC"
    ])

    # --- TAB 1: Sector Performance ---
    with tab1:

        st.session_state['sectors_loaded'] = True

        # Defaults shown before data loads
        nifty_lvl  = "—"; sensex_lvl = "—"; vix_lvl = "—"
        nifty_rsi  = "—"; nifty_ath  = "—"; nifty_pe = "—"; gift_nifty_lvl = "—"
        fii_val    = None; dii_val    = None
        us_sp_lvl  = "—"; us_nasdaq_lvl = "—"; us_dow_lvl = "—"; us_vix_lvl = "—"
        us_rsi_lvl = "—"; us_ath_lvl = "—"; us_tnx_lvl = "—"
        fw_biggest_val = 0.0
        fw_val_html = "—"
        fw_card_bg = "rgba(244,63,94,.08)"
        fw_card_border = "rgba(244,63,94,.25)"
        fw_card_tc = "#fb7185"
        fw_card_tag = "—"
        fw_card_tag_color = "#94a3b8"

        if st.session_state.get('sectors_loaded'):
            levels     = get_nifty_sensex_levels()
            nifty_lvl  = levels.get("NIFTY 50", "N/A")
            sensex_lvl = levels.get("SENSEX", "N/A")
            vix_lvl    = levels.get("INDIA VIX", "N/A")
            nifty_rsi  = levels.get("NIFTY RSI", "N/A")
            nifty_ath  = levels.get("NIFTY % to ATH", "N/A")
            _pe        = get_nifty50_pe()
            if _pe:
                if _pe < 19:
                    _pe_lbl, _pe_col = "Cheap (5Y Avg ~21)", "#00e676"
                elif _pe <= 23:
                    _pe_lbl, _pe_col = "Fair (5Y Avg ~21)", "#fbbf24"
                else:
                    _pe_lbl, _pe_col = "Expensive (5Y Avg ~21)", "#ff5252"
                nifty_pe = f"{_pe:.2f}<div style='font-size:11px;font-weight:500;color:{_pe_col};margin-top:2px;'>{_pe_lbl}</div>"
            else:
                nifty_pe = "N/A"
            
            gift_price, gift_change, gift_pct = get_gift_nifty_data()
            if gift_price is not None:
                g_sign = "+" if gift_change >= 0 else ""
                g_color = "#00e676" if gift_change >= 0 else "#ff5252"
                n50_raw = levels.get("NIFTY 50 RAW")
                gap_html = ""
                if n50_raw and n50_raw > 0:
                    gap = gift_price - n50_raw
                    gap_pct = (gap / n50_raw) * 100
                    gap_sign = "+" if gap >= 0 else ""
                    gap_color = "#00e676" if gap >= 0 else "#ff5252"
                    gap_html = f"<div style='font-size:11px;font-weight:600;color:{gap_color};margin-top:1px;'>Gap: {gap_sign}{gap:,.0f} pts ({gap_sign}{gap_pct:.2f}%)</div>"
                gift_nifty_lvl = f"{gift_price:,.2f}<div style='font-size:12px;font-weight:600;color:{g_color};margin-top:2px;'>{g_sign}{gift_change:,.1f} ({g_sign}{gift_pct:.2f}%)</div>{gap_html}"
            else:
                gift_nifty_lvl = "N/A"
                
            fiidii     = get_fiidii()
            fii_val    = fiidii.get("FII")
            dii_val    = fiidii.get("DII")

            us_levels     = get_us_market_levels()
            us_sp_lvl     = us_levels.get("S&P 500", "N/A")
            us_nasdaq_lvl = us_levels.get("NASDAQ", "N/A")
            us_dow_lvl    = us_levels.get("DOW JONES", "N/A")
            us_vix_lvl    = us_levels.get("US VIX", "N/A")
            us_rsi_lvl    = us_levels.get("S&P RSI", "N/A")
            us_ath_lvl    = us_levels.get("S&P % to ATH", "N/A")
            us_tnx_lvl    = us_levels.get("10Y YIELD", "N/A")

            fedwatch_sec     = get_cme_fedwatch_data()
            if fedwatch_sec:
                fw_biggest       = fedwatch_sec.get("biggest", "No Change")
                fw_biggest_val   = fedwatch_sec.get("biggest_val", 0.0)
                fw_target        = fedwatch_sec.get("target_range", "—")
                fw_meeting       = fedwatch_sec.get("meeting", "")
                fw_val_html      = f"{fw_biggest_val:.1f}%"

                if fw_biggest == "Hike":
                    fw_card_bg = "rgba(244,63,94,.10)"
                    fw_card_border = "rgba(244,63,94,.35)"
                    fw_card_tc = "#fb7185"
                    fw_card_tag = f"👑 Rate Hike ({fw_meeting})" if fw_meeting else "👑 Rate Hike (+25 bps)"
                    fw_card_tag_color = "#f87171"
                elif fw_biggest == "Ease":
                    fw_card_bg = "rgba(16,185,129,.10)"
                    fw_card_border = "rgba(16,185,129,.35)"
                    fw_card_tc = "#34d399"
                    fw_card_tag = f"👑 Rate Cut ({fw_meeting})" if fw_meeting else "👑 Rate Cut (-25 bps)"
                    fw_card_tag_color = "#34d399"
                else:
                    fw_card_bg = "rgba(245,158,11,.10)"
                    fw_card_border = "rgba(245,158,11,.35)"
                    fw_card_tc = "#fbbf24"
                    fw_card_tag = f"👑 Hold {fw_target} ({fw_meeting})" if fw_meeting else f"👑 Pause ({fw_target})"
                    fw_card_tag_color = "#fbbf24"
            else:
                fw_val_html = "N/A"
                fw_card_bg = "rgba(148,163,184,.08)"
                fw_card_border = "rgba(148,163,184,.25)"
                fw_card_tc = "#94a3b8"
                fw_card_tag = "Live data unavailable"
                fw_card_tag_color = "#94a3b8"

        fii_pos    = fii_val is not None and fii_val >= 0
        dii_pos    = dii_val is not None and dii_val >= 0
        fii_arrow  = "▲ Inflow"  if fii_pos else "▼ Outflow"
        dii_arrow  = "▲ Inflow"  if dii_pos else "▼ Outflow"
        fii_amount = f"₹{abs(fii_val):,.2f} Cr" if fii_val is not None else "N/A"
        dii_amount = f"₹{abs(dii_val):,.2f} Cr" if dii_val is not None else "N/A"
        fii_bg     = "rgba(0,230,118,.10)" if fii_pos else "rgba(255,82,82,.10)"
        dii_bg     = "rgba(0,230,118,.10)" if dii_pos else "rgba(255,82,82,.10)"
        fii_border = "rgba(0,230,118,.35)" if fii_pos else "rgba(255,82,82,.35)"
        dii_border = "rgba(0,230,118,.35)" if dii_pos else "rgba(255,82,82,.35)"
        fii_line   = "#00e676" if fii_pos else "#ff5252"
        dii_line   = "#00e676" if dii_pos else "#ff5252"
        fii_tc     = "#00e676" if fii_pos else "#ff5252"
        dii_tc     = "#00e676" if dii_pos else "#ff5252"

        st.markdown(f"""
        <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:10px;margin-bottom:12px;">
            <div style="background:rgba(255,215,0,.08);border:1px solid rgba(255,215,0,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#ffd700;font-weight:700;letter-spacing:1px;margin-bottom:5px;">NIFTY 50</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{nifty_lvl}</div>
            </div>
            <div style="background:rgba(255,215,0,.05);border:1px solid rgba(255,215,0,.15);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#fbbf24;font-weight:700;letter-spacing:1px;margin-bottom:5px;">SENSEX</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{sensex_lvl}</div>
            </div>
            <div style="background:rgba(0,212,255,.08);border:1px solid rgba(0,212,255,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#00d4ff;font-weight:700;letter-spacing:1px;margin-bottom:5px;">INDIA VIX</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{vix_lvl}</div>
            </div>
            <div style="background:rgba(147,197,253,.07);border:1px solid rgba(147,197,253,.2);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#93c5fd;font-weight:700;letter-spacing:1px;margin-bottom:5px;">NIFTY RSI</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{nifty_rsi}</div>
            </div>
            <div style="background:rgba(167,139,250,.07);border:1px solid rgba(167,139,250,.2);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#a78bfa;font-weight:700;letter-spacing:1px;margin-bottom:5px;">% FROM ATH</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{nifty_ath}</div>
            </div>
            <div style="background:rgba(251,191,36,.07);border:1px solid rgba(251,191,36,.2);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#fbbf24;font-weight:700;letter-spacing:1px;margin-bottom:5px;">NIFTY P/E</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{nifty_pe}</div>
            </div>
            <div style="background:rgba(236,72,153,.07);border:1px solid rgba(236,72,153,.2);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#ec4899;font-weight:700;letter-spacing:1px;margin-bottom:5px;">GIFT NIFTY</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{gift_nifty_lvl}</div>
            </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:10px;margin-bottom:14px;">
            <div style="background:rgba(16,185,129,.08);border:1px solid rgba(16,185,129,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#10b981;font-weight:700;letter-spacing:1px;margin-bottom:5px;">S&P 500</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_sp_lvl}</div>
            </div>
            <div style="background:rgba(14,165,233,.08);border:1px solid rgba(14,165,233,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#38bdf8;font-weight:700;letter-spacing:1px;margin-bottom:5px;">NASDAQ</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_nasdaq_lvl}</div>
            </div>
            <div style="background:rgba(168,85,247,.08);border:1px solid rgba(168,85,247,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#c084fc;font-weight:700;letter-spacing:1px;margin-bottom:5px;">DOW JONES</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_dow_lvl}</div>
            </div>
            <div style="background:{fw_card_bg};border:1px solid {fw_card_border};
                        border-radius:14px;padding:14px 10px;text-align:center;position:relative;">
                <div style="font-size:11px;color:{fw_card_tc};font-weight:700;letter-spacing:1px;margin-bottom:5px;">CME FEDWATCH</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{fw_val_html}</div>
                <div style="font-size:11px;font-weight:700;color:{fw_card_tag_color};margin-top:2px;">{fw_card_tag}</div>
            </div>
            <div style="background:rgba(99,102,241,.08);border:1px solid rgba(99,102,241,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#a5b4fc;font-weight:700;letter-spacing:1px;margin-bottom:5px;">S&P RSI</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_rsi_lvl}</div>
            </div>
            <div style="background:rgba(217,70,239,.08);border:1px solid rgba(217,70,239,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#e879f9;font-weight:700;letter-spacing:1px;margin-bottom:5px;">% FROM ATH (US)</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_ath_lvl}</div>
            </div>
            <div style="background:rgba(245,158,11,.08);border:1px solid rgba(245,158,11,.25);
                        border-radius:14px;padding:14px 10px;text-align:center;">
                <div style="font-size:11px;color:#fbbf24;font-weight:700;letter-spacing:1px;margin-bottom:5px;">10Y TREASURY</div>
                <div style="font-size:22px;font-weight:800;color:#fff;">{us_tnx_lvl}</div>
            </div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:22px;">
            <div style="background:{fii_bg};border:1px solid {fii_border};border-radius:14px;
                        padding:16px 18px;text-align:center;position:relative;overflow:hidden;">
                <div style="position:absolute;top:0;left:0;right:0;height:3px;background:{fii_line};"></div>
                <div style="font-size:11px;color:{fii_tc};font-weight:700;letter-spacing:1.2px;margin-bottom:7px;">
                    FII &nbsp;/&nbsp; FPI &nbsp;&nbsp; {fii_arrow}
                </div>
                <div style="font-size:28px;font-weight:800;color:#fff;">{fii_amount}</div>
            </div>
            <div style="background:{dii_bg};border:1px solid {dii_border};border-radius:14px;
                        padding:16px 18px;text-align:center;position:relative;overflow:hidden;">
                <div style="position:absolute;top:0;left:0;right:0;height:3px;background:{dii_line};"></div>
                <div style="font-size:11px;color:{dii_tc};font-weight:700;letter-spacing:1.2px;margin-bottom:7px;">
                    DII &nbsp;&nbsp; {dii_arrow}
                </div>
                <div style="font-size:28px;font-weight:800;color:#fff;">{dii_amount}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if True:
            s_data = get_sector_data()
            if "NIFTY 50" in s_data:
                nifty = s_data["NIFTY 50"]
                def _alpha(a, b):
                    return round(a - b, 2) if (a is not None and b is not None) else None

                results = []
                for s, v in s_data.items():
                    if s == "NIFTY 50": continue
                    d_a = _alpha(v.get("Daily"), nifty.get("Daily"))
                    w_a = _alpha(v.get("Weekly"), nifty.get("Weekly"))
                    m_a = _alpha(v.get("Monthly"), nifty.get("Monthly"))
                    q_a = _alpha(v.get("Quarterly"), nifty.get("Quarterly"))
                    y_a = _alpha(v.get("Yearly"), nifty.get("Yearly"))
                    if w_a is None:
                        ins = "Weekly return unavailable."
                    elif w_a >= 5:
                        ins = "Dominating weekly alpha; stellar outperformance."
                    elif w_a >= 2:
                        ins = "Strong positive momentum vs benchmark."
                    elif w_a > 0:
                        ins = "Moderate outperformance vs Nifty 50."
                    elif w_a >= -2:
                        ins = "Mild underperformance; lagging benchmark."
                    else:
                        ins = "Heavy underperformance; severe sector drag."

                    results.append({
                        "stock": s,
                        "Sector": s,
                        "daily": d_a,
                        "weekly": w_a,
                        "monthly": m_a,
                        "quarterly": q_a,
                        "yearly": y_a,
                        "insight": ins,
                        "Daily Alpha": d_a,
                        "Weekly Alpha": w_a,
                        "Monthly Alpha": m_a,
                        "Quarterly Alpha": q_a,
                        "Yearly Alpha": y_a
                    })
                df_sectors = pd.DataFrame(results)

                cols_sector = ["Sr.No.", "stock", "daily", "weekly", "monthly", "quarterly", "yearly", "insight"]
                valid_w = df_sectors[df_sectors["weekly"].notna()]
                out_week = valid_w[valid_w["weekly"] > 0].sort_values("weekly", ascending=False).copy()
                under_week = valid_w[valid_w["weekly"] <= 0].sort_values("weekly").copy()

                out_week.insert(0, "Sr.No.", range(1, len(out_week) + 1))
                under_week.insert(0, "Sr.No.", range(1, len(under_week) + 1))

                nse_ts = _fetch_nse_all_indices_snapshot().get("timestamp")
                nse_as_of = f" • As of {nse_ts}" if nse_ts else ""

                col1, col2 = st.columns(2)
                with col1:
                    _section("Sector Outperformance", "🟢", f"Weekly Alpha > 0 vs Nifty 50{nse_as_of}")
                    if out_week.empty:
                        st.info("No sector outperformed Nifty 50 this week — market led by index heavyweights.")
                        st.caption("Least underperforming sectors this week:")
                        df_top5 = df_sectors.sort_values("weekly", ascending=False).head(5).copy()
                        df_top5.insert(0, "Sr.No.", range(1, len(df_top5) + 1))
                        st.dataframe(_color_pct(df_top5[cols_sector]),
                                     width="stretch", hide_index=True)
                    else:
                        st.dataframe(_color_pct(out_week[cols_sector]), width="stretch", hide_index=True)

                with col2:
                    _section("Sector Underperformance", "🔴", f"Weekly Alpha <= 0 vs Nifty 50{nse_as_of}")
                    if under_week.empty:
                        st.info("All sectors outperforming Nifty 50 this week — broad-based rally.")
                    else:
                        st.dataframe(_color_pct(under_week[cols_sector]), width="stretch", hide_index=True)
                    
                if not out_week.empty or not under_week.empty:
                    st.divider()
                    col_best, col_worst = st.columns(2)
                    cols = ["Sr.No.", "stock", "daily", "weekly", "monthly", "quarterly", "yearly", "insight"]
                    
                    with col_best:
                        if not out_week.empty:
                            best_sector = out_week.iloc[0]["Sector"]
                            with _spinner(f"Fetching {best_sector}..."):
                                perf_best = get_sector_performers(best_sector)
                            best_as_of = f" • As of {perf_best['as_of']}" if perf_best.get("as_of") else ""
                            _section(f"Best Sector: {best_sector}", "🏆", f"Top 10 by weekly return{best_as_of}")
                            if perf_best["best"]:
                                df_best = pd.DataFrame(perf_best["best"])
                                if "Sr.No." not in df_best.columns and "sr. no." in df_best.columns:
                                    df_best["Sr.No."] = df_best["sr. no."]
                                elif "Sr.No." not in df_best.columns:
                                    df_best.insert(0, "Sr.No.", range(1, len(df_best) + 1))
                                st.dataframe(_color_pct(df_best[cols]), width="stretch", hide_index=True)
                            else:
                                st.info(f"Data unavailable for {best_sector}.")
                        else:
                            st.info("No outperforming sectors this week.")

                    with col_worst:
                        if not under_week.empty:
                            worst_sector = under_week.iloc[0]["Sector"]
                            with _spinner(f"Fetching {worst_sector}..."):
                                perf_worst = get_sector_performers(worst_sector)
                            worst_as_of = f" • As of {perf_worst['as_of']}" if perf_worst.get("as_of") else ""
                            _section(f"Worst Sector: {worst_sector}", "⚠️", f"Bottom 10 by weekly return{worst_as_of}")
                            if perf_worst["worst"]:
                                df_worst = pd.DataFrame(perf_worst["worst"])
                                if "Sr.No." not in df_worst.columns and "sr. no." in df_worst.columns:
                                    df_worst["Sr.No."] = df_worst["sr. no."]
                                elif "Sr.No." not in df_worst.columns:
                                    df_worst.insert(0, "Sr.No.", range(1, len(df_worst) + 1))
                                st.dataframe(_color_pct(df_worst[cols]), width="stretch", hide_index=True)
                            else:
                                st.info(f"Data unavailable for {worst_sector}.")
                        else:
                            st.info("No underperforming sectors this week.")
                            
                    st.divider()
                    col_indices, col_fii_stake = st.columns(2)

                    with col_indices:
                        _section("All Indian Indices", "📊", f"Sorted by weekly return{nse_as_of} · '-' = unavailable on source")
                        all_indices_list = []
                        for name, v in s_data.items():
                            weekly_val = v.get("Weekly")
                            if weekly_val is None: idx_remark = "Weekly return unavailable."
                            elif weekly_val >= 3: idx_remark = "Strong bullish trend leading the market."
                            elif weekly_val >= 0.5: idx_remark = "Steady positive momentum."
                            elif weekly_val >= -1.0: idx_remark = "Flat/consolidating."
                            elif weekly_val >= -3.0: idx_remark = "Healthy correction."
                            else: idx_remark = "Heavy drawdown; structural damage."

                            all_indices_list.append({
                                "index name": name,
                                "daily returns %": round(v["Daily"], 2) if v.get("Daily") is not None else None,
                                "weekly returns %": round(weekly_val, 2) if weekly_val is not None else None,
                                "monthly returns %": round(v["Monthly"], 2) if v.get("Monthly") is not None else None,
                                "quarterly returns %": round(v["Quarterly"], 2) if v.get("Quarterly") is not None else None,
                                "yearly returns %": round(v["Yearly"], 2) if v.get("Yearly") is not None else None,
                                "remark for insights": idx_remark
                            })

                        all_indices_list = sorted(all_indices_list, key=lambda x: (x["weekly returns %"] is not None, x["weekly returns %"] or 0), reverse=True)
                        for i, r in enumerate(all_indices_list): r["sr. no."] = i + 1
                        df_all_indices = pd.DataFrame(all_indices_list)
                        cols_all = ["sr. no.", "index name", "daily returns %", "weekly returns %",
                                    "monthly returns %", "quarterly returns %", "yearly returns %", "remark for insights"]
                        st.dataframe(_color_pct(df_all_indices[cols_all]), width="stretch", hide_index=True)

                    with col_fii_stake:
                        _section("FII / FPI Stake Changes", "🏦", "Top 2000 Market Cap Universe")
                        with _spinner("Fetching FII shareholding data..."):
                            fii_stake_data = get_fii_stake_increases(_mtime=_fii_json_mtime())

                        # Show last-updated timestamp and universe from JSON if available
                        import json, os
                        json_path = _fii_json_path()
                        universe_str = "Top 2000 Market Cap Companies"
                        fetched_at_str = ""
                        if os.path.exists(json_path):
                            try:
                                with open(json_path, encoding="utf-8") as f:
                                    meta = json.load(f)
                                universe_str = meta.get("universe", universe_str)
                                fetched_at_str = meta.get("fetched_at", "")
                            except Exception:
                                pass

                        if fii_stake_data:
                            df_fii_stake = pd.DataFrame(fii_stake_data)

                            col_f1, col_f2 = st.columns([1.5, 1.5])
                            with col_f1:
                                f_type = st.radio(
                                    "FII Filter",
                                    ["All", "Major Accumulation 🚀", "Increased ▲", "Heavy Trimming ⚠️", "Decreased ▼"],
                                    horizontal=True,
                                    key="fii_stake_filter",
                                    label_visibility="collapsed"
                                )
                            with col_f2:
                                search_txt = st.text_input(
                                    "Search",
                                    placeholder="🔍 Search company or symbol...",
                                    key="fii_stake_search",
                                    label_visibility="collapsed"
                                )

                            filtered_df = df_fii_stake.copy()

                            # Apply direction / heavy tier filter
                            if f_type == "Major Accumulation 🚀":
                                if "change_val" in filtered_df.columns:
                                    filtered_df = filtered_df[filtered_df["change_val"] >= 3.0]
                                else:
                                    filtered_df = filtered_df[filtered_df["action"].astype(str).str.contains("Major", na=False)]
                            elif f_type == "Increased ▲":
                                if "change_val" in filtered_df.columns:
                                    filtered_df = filtered_df[filtered_df["change_val"] > 0]
                                else:
                                    filtered_df = filtered_df[filtered_df["change (pp)"].astype(str).str.contains(r"^\+", na=False)]
                            elif f_type == "Heavy Trimming ⚠️":
                                if "change_val" in filtered_df.columns:
                                    filtered_df = filtered_df[filtered_df["change_val"] <= -3.0]
                                else:
                                    filtered_df = filtered_df[filtered_df["action"].astype(str).str.contains("Heavy", na=False)]
                            elif f_type == "Decreased ▼":
                                if "change_val" in filtered_df.columns:
                                    filtered_df = filtered_df[filtered_df["change_val"] < 0]
                                else:
                                    filtered_df = filtered_df[filtered_df["change (pp)"].astype(str).str.contains(r"^\-", na=False)]

                            # Apply search filter
                            if search_txt:
                                s_q = search_txt.strip().upper()
                                mask = (
                                    filtered_df["company"].astype(str).str.upper().str.contains(s_q, regex=False, na=False) |
                                    filtered_df.get("name", pd.Series("", index=filtered_df.index)).astype(str).str.upper().str.contains(s_q, regex=False, na=False)
                                )
                                filtered_df = filtered_df[mask]

                            filtered_df = filtered_df.reset_index(drop=True)
                            filtered_df["Sr.No."] = range(1, len(filtered_df) + 1)
                            filtered_df["sr. no."] = filtered_df["Sr.No."]

                            cap_txt = f"Showing {len(filtered_df)} of {len(df_fii_stake)} companies"
                            if fetched_at_str:
                                cap_txt += f" · Updated: {fetched_at_str}"
                            st.caption(cap_txt)

                            cols_fii = ["Sr.No.", "company", "current FII %", "prev quarter %", "change (pp)"]
                            if "action" in filtered_df.columns:
                                cols_fii.append("action")
                            if "insight" in filtered_df.columns:
                                cols_fii.append("insight")

                            st.dataframe(
                                _color_pct(filtered_df[cols_fii]),
                                width="stretch",
                                hide_index=True,
                                height=480
                            )
                        else:
                            st.info("FII shareholding data unavailable. Run scripts/fetch_fii_shareholding.py to populate.")

                    st.divider()
                    with _spinner("Scanning all tracked Indian sector constituents..."):
                        top_overall = get_top_10_overall_stocks()
                    overall_as_of = f" • As of {top_overall[0]['as_of']}" if top_overall and top_overall[0].get("as_of") else ""
                    _section("Top 10 Weekly Performers — Indian Market", "🚀", f"Across all tracked sector constituents{overall_as_of}")
                    if top_overall:
                        df_overall = pd.DataFrame(top_overall)
                        if "Sr.No." not in df_overall.columns and "sr. no." in df_overall.columns:
                            df_overall["Sr.No."] = df_overall["sr. no."]
                        elif "Sr.No." not in df_overall.columns:
                            df_overall.insert(0, "Sr.No.", range(1, len(df_overall) + 1))
                        cols_overall = ["Sr.No.", "stock", "daily", "weekly", "monthly", "quarterly", "yearly", "Qtr EPS YoY %", "EPS YoY %", "insight"]
                        st.dataframe(_color_pct(df_overall[cols_overall]), width="stretch", hide_index=True)
                    else:
                        st.info("Overall constituent tracking unavailable.")

                    st.divider()
                    _section("Top Mutual Funds — Direct Growth", "💰", "NAV returns sorted by weekly · Source: AMFI via mfapi.in")
                    with _spinner("Fetching mutual fund NAV data..."):
                        mf_data = get_top_mutual_funds()
                    if mf_data:
                        df_mf = pd.DataFrame(mf_data)
                        st.dataframe(
                            _color_pct(df_mf[["sr. no.", "fund name", "category", "NAV (₹)", "daily %", "weekly %", "monthly %", "yearly %"]]),
                            width="stretch", hide_index=True
                        )
                    else:
                        st.info("Mutual fund data unavailable. Check internet connectivity to api.mfapi.in.")

                    st.divider()
                    _section("Commodities", "🛢", "Global Benchmarks · INR spot equiv. excludes import duty/GST")
                    with _spinner("Fetching commodity prices..."):
                        commodity_data = get_commodity_data()
                    if commodity_data:
                        df_comm = pd.DataFrame(commodity_data)
                        st.dataframe(
                            df_comm[["commodity", "unit", "current price", "INR spot equiv.", "day change %", "% from 5Y high"]],
                            width="stretch", hide_index=True
                        )
                    else:
                        st.info("Commodity data unavailable.")

            else:
                st.warning("Could not fetch NIFTY 50 sector data — try refreshing.")

    # --- TAB 2: Technical Scanners ---
    with tab2:
        col_scan_btn, _ = st.columns([2, 8])
        with col_scan_btn:
            if st.button("▶ Run Technical Scans", key="run_scanners", type="primary"):
                st.session_state['scanners_loaded'] = True

        if not st.session_state.get('scanners_loaded'):
            st.info("Click **▶ Run Technical Scans** above to load breakout candidates, RSI oversold, and volume pressure data.")
        else:
            _section("Range Breakout Scanner", "🔍", "Scans sector constituents + Nifty 50 · Ranked by proximity score + volume surge")
            breakout_data = get_range_breakout_stocks()
            if breakout_data:
                df_breakout = pd.DataFrame(breakout_data)
                cols_b = ["sr. no.", "stock", "sector", "current price", "% to 52W high",
                          "volume (vs 20D avg)", "MACD", "MA alignment", "RSI (14)", "overall confirmation"]
                st.dataframe(_color_pct(df_breakout[cols_b]), width="stretch", hide_index=True)
            else:
                st.info("No breakout candidates found right now.")

            st.divider()
            _section("Weekly RSI Oversold — Nifty 500", "📉", "Weekly RSI < 40 while price is below 200-DMA · Top 20 sorted by lowest RSI")
            rsi_candidates = get_nifty500_weekly_rsi_scan()
            if rsi_candidates:
                st.dataframe(_color_pct(pd.DataFrame(rsi_candidates)), width="stretch", hide_index=True)
            else:
                st.info("No RSI < 40 candidates found below 200-DMA in Nifty 500 universe.")

            st.divider()
            _section("Volume Analysis — Nifty 500", "📦", "Buy Vol = Volume × (Close−Low)/(High−Low)  ·  Sell Vol = Volume × (High−Close)/(High−Low)")
            vol_data = get_volume_split_stocks()
            col_buy, col_sell = st.columns(2)
            with col_buy:
                st.markdown("**🟢 Top 10 — Highest Buying Volume (Daily + Weekly)**")
                if vol_data["buying"]:
                    df_buy = pd.DataFrame(vol_data["buying"])
                    cols_buy = ["sr. no.", "stock", "prev day close (NSE)", "day change %", "candle",
                                "daily buying vol", "daily buying %",
                                "weekly buying vol", "weekly buying %"]
                    st.dataframe(_color_pct(df_buy[cols_buy]), width="stretch", hide_index=True)
                else:
                    st.info("No data available.")
            with col_sell:
                st.markdown("**🔴 Top 10 — Highest Selling Volume (Daily + Weekly)**")
                if vol_data["selling"]:
                    df_sell = pd.DataFrame(vol_data["selling"])
                    cols_sell = ["sr. no.", "stock", "prev day close (NSE)", "day change %", "candle",
                                 "daily selling vol", "daily selling %",
                                 "weekly selling vol", "weekly selling %"]
                    st.dataframe(_color_pct(df_sell[cols_sell]), width="stretch", hide_index=True)
                else:
                    st.info("No data available.")

    # --- TAB 3: Fundamental Scanners ---
    with tab3:
        st.header("DCF Intrinsic Value Scanner")
        st.caption(
            "Screens stocks whose current market price is within "
            "**–35% to +15%** of their Base-Case DCF intrinsic value (AlphaSpread methodology). "
            "Growth driver: 5Y FCF CAGR → 3Y FCF CAGR → 1Y EPS growth → Revenue growth → 7% default. "
            "Three scenarios per stock: "
            "**Base** (10% WACC · 3% terminal · base growth), "
            "**Best Case** (9% WACC · 3.5% terminal · 1.5× base growth), "
            "**Worst Case** (11% WACC · 2.5% terminal · 0.5× base growth). "
            "**EV/EBITDA** measures enterprise value vs operating earnings. "
            "**P/FCF** = Market Cap ÷ Free Cash Flow (lower = cheaper on cash basis). "
            "Results sorted by largest discount to intrinsic value first. "
            "*1-hour cache.*"
        )

        col_uni, col_run = st.columns([4, 2])
        with col_uni:
            dcf_universe = st.selectbox(
                "Select Universe:",
                ["NIFTY 50 (Fast · ~15s)", "Sector Constituents (~160 stocks · ~45s)", "Top 2000 Universe (Deep scan · several minutes)"],
                index=0,
                key="dcf_universe_choice"
            )
        with col_run:
            st.write("")
            st.write("")
            if st.button("▶ Run DCF Scanner", key="run_dcf", type="primary"):
                st.session_state['dcf_loaded'] = True
                st.session_state['dcf_selected_universe'] = dcf_universe

        if not st.session_state.get('dcf_loaded'):
            st.info("Select a universe and click **▶ Run DCF Scanner** above to calculate intrinsic valuations.")
        else:
            selected_univ = st.session_state.get('dcf_selected_universe', dcf_universe)
            with _spinner(f"Calculating DCF intrinsic valuations across {selected_univ}..."):
                dcf_data = get_dcf_valuation_stocks(selected_univ)
            if dcf_data:
                df_dcf = pd.DataFrame(dcf_data)
                cols_order = [
                    "sr. no.", "name", "price (₹)",
                    "base case DCF IV (₹)", "best case DCF IV (₹)", "worst case DCF IV (₹)",
                    "% to intrinsic value",
                    "industry PE", "current PE", "current PEG",
                    "EV/EBITDA", "P/FCF ratio",
                    "1Y EPS growth %", "3Y EPS CAGR %", "5Y EPS CAGR %",
                    "book value (₹)", "remarks",
                ]
                cols_order = [c for c in cols_order if c in df_dcf.columns]
                st.success(f"Found **{len(df_dcf)}** stocks near DCF intrinsic value ({selected_univ}).")
                st.dataframe(
                    _color_pct(df_dcf[cols_order]),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.warning("No stocks matched the DCF filter — try refreshing or selecting a different universe.")

    # --- TAB 4: News & Macro ---
    with tab4:
        st.header("Live News Aggregator")
        col_nm_btn, _ = st.columns([2, 8])
        with col_nm_btn:
            if st.button("▶ Load News & Macro", key="run_news_macro", type="primary"):
                st.session_state['news_macro_loaded'] = True

        if not st.session_state.get('news_macro_loaded'):
            st.info("Click **▶ Load News & Macro** above to fetch live Economic Times and Reuters India headlines.")
        else:
            with _spinner("Fetching live news feeds in parallel..."):
                et_feeds = fetch_et_rss_feeds_parallel()
            col1, col2 = st.columns(2)
            with col1:
                st.subheader("4. Stocks in News (Upside Potential)")
                for n in et_feeds.get("Markets", []):
                    st.markdown(f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** ({n['Published']})")

                st.subheader("9. Recent Contracts / Bid Winners")
                for n in et_feeds.get("Companies", []):
                    st.markdown(f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** ({n['Published']})")

            with col2:
                st.subheader("5. Macroeconomic News")
                for n in et_feeds.get("Macro Economy", []):
                    st.markdown(f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** ({n['Published']})")

                st.subheader("8. Best & Worst Q2 Results (Earnings News)")
                for n in et_feeds.get("Earnings", []):
                    st.markdown(f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** ({n['Published']})")

                st.subheader("Reuters India News")
                for n in et_feeds.get("Reuters India", []):
                    st.markdown(f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** ({n['Published']})")

    # --- TAB 5: Global Markets ---
    with tab5:
        st.header("Top 20 Global Markets Performance")
        col_gm_btn, _ = st.columns([2, 8])
        with col_gm_btn:
            if st.button("▶ Load Global Markets", key="run_global_markets", type="primary"):
                st.session_state['global_markets_loaded'] = True

        if not st.session_state.get('global_markets_loaded'):
            st.info("Click **▶ Load Global Markets** above to fetch history and ATH levels for 20 major world indices.")
        else:
            with _spinner("Fetching maximum history for global indices to determine ATH..."):
                global_data = get_global_markets_data()
                if global_data:
                    df_global = pd.DataFrame(global_data)
                    cols = ["sr no", "name of country", "name of index", "indices current value",
                            "% of current value from preceding day", "monthly %", "quarterly %",
                            "yearly %", "3-year %", "its ATH", "% from ATH",
                            "remarks for insights from investor"]
                    st.dataframe(_color_pct(df_global[cols]), width="stretch", hide_index=True)
                else:
                    st.error("Could not fetch global markets data.")

    # --- TAB 6: Market Breadth ---
    with tab6:
        st.header("Market Breadth — Nifty 500 Universe")
        st.caption("Scans ~500 NSE stocks. 30-min cache. 52W high/low = within 1.5% of the 52-week extreme.")

        col_b_btn, _ = st.columns([2, 8])
        with col_b_btn:
            if st.button("▶ Load Market Breadth", key="run_breadth", type="primary"):
                st.session_state['breadth_loaded'] = True

        if not st.session_state.get('breadth_loaded'):
            st.info("Click **▶ Load Market Breadth** above to scan ~500 NSE stocks for breadth indicators.")
        else:
            with _spinner("Scanning ~500 NSE stocks for breadth indicators..."):
                breadth = get_market_breadth()

            total = breadth.get("total", 0)
            if total > 0:
                adv  = breadth["advances"]
                dec  = breadth["declines"]
                unch = breadth["unchanged"]
                ad_ratio = round(adv / dec, 2) if dec > 0 else None

                c1, c2, c3, c4, c5, c6 = st.columns(6)
                c1.metric("Stocks Scanned",    total)
                c2.metric("Advances",          adv,  f"{adv/total*100:.1f}%")
                c3.metric("Declines",          dec,  f"-{dec/total*100:.1f}%")
                c4.metric("A/D Ratio",         str(ad_ratio) if ad_ratio is not None else "N/A")
                c5.metric("% Above 200-DMA",   f"{breadth['above_200dma']/total*100:.1f}%")
                c6.metric("% Above 50-DMA",    f"{breadth['above_50dma']/total*100:.1f}%")

                st.divider()
                col_h, col_l = st.columns(2)
                with col_h:
                    st.subheader(f"Near 52-Week Highs  ({breadth['new_52w_highs']} stocks)")
                    if breadth["high_stocks"]:
                        st.dataframe(pd.DataFrame({"stock": breadth["high_stocks"]}),
                                     width="stretch", hide_index=True)
                    else:
                        st.info("No stocks within 1.5% of 52W high.")
                with col_l:
                    st.subheader(f"Near 52-Week Lows  ({breadth['new_52w_lows']} stocks)")
                    if breadth["low_stocks"]:
                        st.dataframe(pd.DataFrame({"stock": breadth["low_stocks"]}),
                                     width="stretch", hide_index=True)
                    else:
                        st.info("No stocks within 1.5% of 52W low.")
            else:
                st.error("Market breadth data unavailable.")

    # --- TAB 7: Commodities & Currencies ---
    with tab7:
        st.header("Commodities & Currency Monitor")
        col_cc_btn, _ = st.columns([3, 7])
        with col_cc_btn:
            if st.button("▶ Load Commodities & Currencies", key="run_comm_curr", type="primary"):
                st.session_state['comm_curr_loaded'] = True

        if not st.session_state.get('comm_curr_loaded'):
            st.info("Click **▶ Load Commodities & Currencies** above to fetch live MCX/spot commodity prices and currency rates vs INR.")
        else:
            col_comm, col_curr = st.columns(2)

            with col_comm:
                st.subheader("Commodities")
                with _spinner("Fetching commodity prices..."):
                    ext_comm = get_extended_commodity_data()
                if ext_comm:
                    st.caption("Gold & Silver: INR spot equiv. = global spot × USD/INR (excludes import duty, GST & local premiums). "
                               "1 troy oz = 31.1035g · USD/INR fetched live.")
                    st.dataframe(
                        _color_pct(pd.DataFrame(ext_comm)[["commodity", "unit", "price",
                                                "INR spot equiv.", "day %",
                                                "week %", "month %", "quarter %", "yearly %",
                                                "% from 5Y high", "insight"]]),
                        width="stretch", hide_index=True,
                    )
                else:
                    st.info("Commodity data unavailable.")

            with col_curr:
                st.subheader("Currencies vs Indian Rupee")
                with _spinner("Fetching currency rates..."):
                    curr_data = get_currency_data()
                if curr_data:
                    st.dataframe(
                        _color_pct(pd.DataFrame(curr_data)[["pair", "rate", "day %",
                                                 "week %", "month %", "yearly %",
                                                 "% from 5Y high", "insight"]]),
                        width="stretch", hide_index=True,
                    )
                else:
                    st.info("Currency data unavailable.")

    # --- TAB 8: Bids and Deals ---
    with tab8:
        st.header("Bids, Contracts and Deals Dashboard")
        st.caption("Animated, glassmorphism-styled dashboard tracking live Order Wins, Block deals, Bids, and Contracts of companies.")
        
        # Glassmorphism CSS with Grid Layout
        st.markdown("""
        <style>
        .deals-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
            gap: 1.5rem;
            margin-top: 1rem;
        }
        .glass-card {
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 12px;
            padding: 1.5rem;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
            animation: fadeIn 0.5s ease-out;
            color: #e0e0e0;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            aspect-ratio: 1 / 1;
            position: relative;
        }
        .top-right-badges {
            position: absolute;
            top: 1rem;
            right: 1rem;
            display: flex;
            flex-direction: column;
            align-items: flex-end;
            gap: 5px;
        }
        .top-right-badges .pill-badge {
            margin: 0;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .pill-badge {
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 0.8rem;
            font-weight: bold;
            display: inline-block;
            margin-right: 5px;
            margin-top: 5px;
        }
        .pill-pos { background: rgba(39, 174, 96, 0.2); border: 1px solid #27ae60; color: #2ecc71; }
        .pill-neg { background: rgba(231, 76, 60, 0.2); border: 1px solid #e74c3c; color: #e74c3c; }
        .pill-reg30 { background: rgba(52, 152, 219, 0.2); border: 1px solid #3498db; color: #3498db; }
        .pill-val { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border: 1px solid #764ba2; }
        .deal-link {
            text-decoration: none;
            color: #3498db;
            font-size: 0.9rem;
            font-weight: bold;
            display: inline-block;
            margin-top: 10px;
        }
        .deal-link:hover { text-decoration: underline; }
        .deal-title { font-size: 1.2rem; font-weight: bold; margin-bottom: 5px; color: #fff; padding-right: 100px; }
        .deal-date { font-size: 0.85rem; color: #aaa; margin-bottom: 10px; }
        .deal-text { flex-grow: 1; overflow: hidden; margin-bottom: 10px; }
        </style>
        """, unsafe_allow_html=True)
        
        col_bd_btn, _ = st.columns([2, 8])
        with col_bd_btn:
            if st.button("▶ Load Bids & Deals", key="run_bids_deals", type="primary"):
                st.session_state['bids_deals_loaded'] = True

        if not st.session_state.get('bids_deals_loaded'):
            st.info("Click **▶ Load Bids & Deals** above to fetch live corporate filings, order wins, and penalties.")
        else:
            deals_data = get_corporate_announcements()

            if deals_data.get("error"):
                st.warning(f"⚠️ Could not fetch deals data: {deals_data['error']}")
            else:
                if not deals_data["deals"]:
                    st.info("No significant wins or penalties found.")
                else:
                    import html as _html
                    html_cards = '<div class="deals-grid">'
                    for deal in deals_data["deals"]:
                        if deal["sentiment"] == "pos":
                            sent_class = "pill-pos"
                            sent_icon = "👍 Win / Order"
                        elif deal["sentiment"] == "neg":
                            sent_class = "pill-neg"
                            sent_icon = "👎 Penalty / Default"
                        else:
                            sent_class = "pill-reg30"
                            sent_icon = "📜 Regulation 30"
                        esc_val = _html.escape(str(deal.get("deal_value", "")))
                        esc_mcap = _html.escape(str(deal.get("market_cap", "")))
                        esc_company = _html.escape(str(deal.get("company", "")))
                        esc_symbol = _html.escape(str(deal.get("symbol", "")))
                        esc_date = _html.escape(str(deal.get("date", "")))
                        esc_text = _html.escape(str(deal.get("text", "")))
                        esc_link = _html.escape(str(deal.get("link") or "#"), quote=True)
                        val_badge = f'<span class="pill-badge pill-val">💰 Deal Value: {esc_val}</span>' if deal["deal_value"] != "N/A" else ""
                        mcap_badge = f'<span class="pill-badge" style="background: rgba(255,255,255,0.1); border: 1px solid #aaa;">🏢 MCap: {esc_mcap}</span>' if deal["market_cap"] != "N/A" else ""

                        html_cards += f'<div class="glass-card"><div class="top-right-badges"><span class="pill-badge {sent_class}">{sent_icon}</span>{val_badge}</div><div class="deal-title">{esc_company} ({esc_symbol})</div><div class="deal-date">{esc_date}</div><div class="deal-text">{esc_text}</div><div>{mcap_badge}<span class="pill-badge pill-val" style="opacity: 0.6;">Total Order Book: N/A</span></div><a class="deal-link" href="{esc_link}" target="_blank">📄 View Official Filing (PDF)</a></div>'

                    html_cards += '</div>'
                    st.markdown(html_cards, unsafe_allow_html=True)

    # --- TAB 9: Earnings Calendar ---
    with tab9:
        st.header("Earnings Calendar")
        st.caption("Upcoming quarterly results & board meetings. NSE calendar is authoritative but requires an Indian IP; "
                   "falls back to Yahoo Finance estimates automatically.")

        col_e_btn, _ = st.columns([2, 8])
        with col_e_btn:
            if st.button("▶ Load Earnings Calendar", key="run_earnings", type="primary"):
                st.session_state['earnings_loaded'] = True

        if not st.session_state.get('earnings_loaded'):
            st.info("Click **▶ Load Earnings Calendar** above to fetch upcoming quarterly results and board meetings.")
        else:
            with _spinner("Fetching earnings calendar..."):
                earnings = get_earnings_calendar()
            if earnings.get("source"):
                st.caption(f"Source: **{earnings['source']}**")
            if earnings.get("data"):
                df_earn = pd.DataFrame(earnings["data"])
                st.dataframe(df_earn[["company", "date", "event"]],
                             width="stretch", hide_index=True)
            else:
                st.warning(f"⚠️  {earnings.get('error', 'No data available.')}")
                st.info("NSE Event Calendar requires an Indian IP address. "
                        "Connect via an India-based VPN to see the full calendar.")


    # --- TAB 10: Dhamala ---
    with tab10:
        st.header("🚀 Dhamala: 3%+ Top 2000 Movers & Latest News")
        st.write("Fetching Top 2000 stocks up 3% or more today, grouped by market cap...")
        
        @st_fragment(run_every="30m")
        def render_dhamala_fragment():
            with _spinner("Analyzing Top 2000 stocks and fetching news from TradingView..."):
                tickers = get_top2000_tickers()
                dhamala_results = get_dhamala_stocks(tickers)
                
                if not dhamala_results:
                    st.info("No Top 2000 stocks were up 3% or more today, or data is unavailable.")
                else:
                    dhamala_large = [r for r in dhamala_results if r['category'] == 'Large Cap']
                    dhamala_mid = [r for r in dhamala_results if r['category'] == 'Mid Cap']
                    dhamala_small = [r for r in dhamala_results if r['category'] == 'Small Cap']
                    
                    st.write(f"**Found {len(dhamala_results)} stocks up 3% or more today.**")
                    tab_large, tab_mid, tab_small = st.tabs([f"Large Cap ({len(dhamala_large)})", f"Mid Cap ({len(dhamala_mid)})", f"Small Cap ({len(dhamala_small)})"])
                    
                    with tab_large:
                        if not dhamala_large:
                            st.write("No Large Cap stocks up 3% or more today.")
                        for res in dhamala_large:
                            st.subheader(f"📈 {res['symbol']} — Up {res['change_pct']:.2f}%")
                            symbol_no_ns = res['symbol'].replace('.NS', '')
                            tv_link = f"https://in.tradingview.com/chart/?symbol=NSE:{symbol_no_ns}"
                            screener_link = f"https://www.screener.in/company/{symbol_no_ns}/consolidated/"
                            st.markdown(f"[View on TradingView]({tv_link}) | [View on Screener.in]({screener_link})")
                            if res.get('tech_flag_str'):
                                st.markdown(f"<span style='background-color:red;color:white;padding:2px 6px;border-radius:4px;font-size:0.85em;font-weight:bold;'>⚠️ {res['tech_flag_str']}</span>", unsafe_allow_html=True)
                            if res['news']:
                                for n in res['news']:
                                    st.markdown(f"- [{n['title']}]({n['link']}) ({n['published']})")
                            else:
                                st.write("- *No recent TradingView news found.*")
                            st.divider()
                            
                    with tab_mid:
                        if not dhamala_mid:
                            st.write("No Mid Cap stocks up 3% or more today.")
                        for res in dhamala_mid:
                            st.subheader(f"📈 {res['symbol']} — Up {res['change_pct']:.2f}%")
                            symbol_no_ns = res['symbol'].replace('.NS', '')
                            tv_link = f"https://in.tradingview.com/chart/?symbol=NSE:{symbol_no_ns}"
                            screener_link = f"https://www.screener.in/company/{symbol_no_ns}/consolidated/"
                            st.markdown(f"[View on TradingView]({tv_link}) | [View on Screener.in]({screener_link})")
                            if res.get('tech_flag_str'):
                                st.markdown(f"<span style='background-color:red;color:white;padding:2px 6px;border-radius:4px;font-size:0.85em;font-weight:bold;'>⚠️ {res['tech_flag_str']}</span>", unsafe_allow_html=True)
                            if res['news']:
                                for n in res['news']:
                                    st.markdown(f"- [{n['title']}]({n['link']}) ({n['published']})")
                            else:
                                st.write("- *No recent TradingView news found.*")
                            st.divider()
                            
                    with tab_small:
                        if not dhamala_small:
                            st.write("No Small Cap stocks up 3% or more today.")
                        for res in dhamala_small:
                            st.subheader(f"📈 {res['symbol']} — Up {res['change_pct']:.2f}%")
                            symbol_no_ns = res['symbol'].replace('.NS', '')
                            tv_link = f"https://in.tradingview.com/chart/?symbol=NSE:{symbol_no_ns}"
                            screener_link = f"https://www.screener.in/company/{symbol_no_ns}/consolidated/"
                            st.markdown(f"[View on TradingView]({tv_link}) | [View on Screener.in]({screener_link})")
                            if res.get('tech_flag_str'):
                                st.markdown(f"<span style='background-color:red;color:white;padding:2px 6px;border-radius:4px;font-size:0.85em;font-weight:bold;'>⚠️ {res['tech_flag_str']}</span>", unsafe_allow_html=True)
                            if res['news']:
                                for n in res['news']:
                                    st.markdown(f"- [{n['title']}]({n['link']}) ({n['published']})")
                            else:
                                st.write("- *No recent TradingView news found.*")
                            st.divider()

        col_dh_btn, _ = st.columns([2, 8])
        with col_dh_btn:
            if st.button("▶ Scan Dhamala Movers", key="run_dhamala", type="primary"):
                st.session_state['dhamala_loaded'] = True

        if not st.session_state.get('dhamala_loaded'):
            st.info("Click **▶ Scan Dhamala Movers** above to scan Top 2000 stocks for 3%+ gainers today.")
        else:
            render_dhamala_fragment()


    # --- TAB USA: Russell 1000 & Nasdaq 100 Movers ---
    with tab_usa:
        st.header("🇺🇸 USA: Russell 1000 & Nasdaq 100 (3%+ Movers)")
        st.write("Tracking Russell 1000 and Nasdaq 100 indices and screening stocks up 3% or more today with TradingView news, RSI & DMA levels.")
        
        @st_fragment(run_every="30m")
        def render_usa_fragment():
            # 1. Index Tracking Header Cards
            indices_data = get_usa_indices_data()
            if indices_data:
                col_ndx, col_rui = st.columns(2)
                with col_ndx:
                    ndx = indices_data.get("Nasdaq 100")
                    if ndx:
                        sign = "+" if ndx["change"] >= 0 else ""
                        chg_color = "#4ade80" if ndx["change"] >= 0 else "#f87171"
                        st.markdown(f"""
                        <div style="background: linear-gradient(135deg, rgba(30,41,59,0.9), rgba(15,23,42,0.95)); border-radius: 8px; padding: 14px 18px; border: 1px solid #334155; margin-bottom: 12px;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 1.1em; font-weight: 700; color: #38bdf8;">🌐 Nasdaq 100 (^NDX)</span>
                                <span style="font-size: 1.2em; font-weight: 800; color: {chg_color};">
                                    {ndx['price']:,.2f} ({sign}{ndx['change_pct']:.2f}%)
                                </span>
                            </div>
                            <div style="margin-top: 8px; font-size: 0.85em; color: #94a3b8; display: flex; gap: 16px; flex-wrap: wrap;">
                                <span><b>Daily RSI:</b> {ndx['rsi']}</span>
                                <span><b>50-DMA:</b> {ndx['dma50']}</span>
                                <span><b>200-DMA:</b> {ndx['dma200']}</span>
                                <span><b>From ATH:</b> {ndx['ath_dist']}%</span>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                with col_rui:
                    rui = indices_data.get("Russell 1000")
                    if rui:
                        sign = "+" if rui["change"] >= 0 else ""
                        chg_color = "#4ade80" if rui["change"] >= 0 else "#f87171"
                        st.markdown(f"""
                        <div style="background: linear-gradient(135deg, rgba(30,41,59,0.9), rgba(15,23,42,0.95)); border-radius: 8px; padding: 14px 18px; border: 1px solid #334155; margin-bottom: 12px;">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 1.1em; font-weight: 700; color: #a78bfa;">🇺🇸 Russell 1000 (^RUI)</span>
                                <span style="font-size: 1.2em; font-weight: 800; color: {chg_color};">
                                    {rui['price']:,.2f} ({sign}{rui['change_pct']:.2f}%)
                                </span>
                            </div>
                            <div style="margin-top: 8px; font-size: 0.85em; color: #94a3b8; display: flex; gap: 16px; flex-wrap: wrap;">
                                <span><b>Daily RSI:</b> {rui['rsi']}</span>
                                <span><b>50-DMA:</b> {rui['dma50']}</span>
                                <span><b>200-DMA:</b> {rui['dma200']}</span>
                                <span><b>From ATH:</b> {rui['ath_dist']}%</span>
                            </div>
                        </div>
                        """, unsafe_allow_html=True)

            # 2. Index Filter Selector
            usa_raw = get_usa_tickers_data()
            all_tickers = usa_raw.get("tickers", [])
            index_map = usa_raw.get("index_map", {})
            rui_list = usa_raw.get("russell_1000", [])
            ndx_list = usa_raw.get("nasdaq_100", [])

            col_sel, _ = st.columns([6, 4])
            with col_sel:
                filter_choice = st.radio(
                    "Track Index Constituents:",
                    [f"All US Stocks ({len(all_tickers)})", f"Nasdaq 100 ({len(ndx_list)})", f"Russell 1000 ({len(rui_list)})"],
                    horizontal=True
                )

            if "Nasdaq 100" in filter_choice:
                selected_tickers = ndx_list
            elif "Russell 1000" in filter_choice:
                selected_tickers = rui_list
            else:
                selected_tickers = all_tickers

            col_usa_btn, _ = st.columns([2, 8])
            with col_usa_btn:
                if st.button("▶ Scan US 3%+ Movers", key="run_usa_scan", type="primary"):
                    st.session_state['usa_loaded'] = True

            if not st.session_state.get('usa_loaded'):
                st.info(f"Click **▶ Scan US 3%+ Movers** above to screen {len(selected_tickers)} stocks.")
            else:
                with _spinner("Analyzing US stocks (Russell 1000 & Nasdaq 100) and fetching news from TradingView..."):
                    usa_results = get_usa_dhamala_stocks(selected_tickers, index_map)
                    
                    if not usa_results:
                        st.info("No stocks were up 3% or more today in the selected US universe, or market data is unavailable.")
                    else:
                        usa_large = [r for r in usa_results if r['category'] == 'Large Cap']
                        usa_mid   = [r for r in usa_results if r['category'] == 'Mid Cap']
                        usa_small = [r for r in usa_results if r['category'] == 'Small Cap']
                        
                        st.write(f"**Found {len(usa_results)} stocks up 3% or more today.** (Universe: {len(selected_tickers)} stocks)")
                        tab_u_large, tab_u_mid, tab_u_small = st.tabs([
                            f"Large Cap ({len(usa_large)})",
                            f"Mid Cap ({len(usa_mid)})",
                            f"Small Cap ({len(usa_small)})"
                        ])
                        
                        def render_usa_cards(stock_list, cap_label):
                            if not stock_list:
                                st.write(f"No {cap_label} stocks up 3% or more today.")
                                return
                            for res in stock_list:
                                sym = res['symbol']
                                ex = res.get('exchange', 'NASDAQ')
                                st.subheader(f"📈 {sym} — Up {res['change_pct']:.2f}% (${res.get('curr_price', 0):.2f})")
                                
                                tv_link = f"https://www.tradingview.com/chart/?symbol={ex}:{sym}"
                                finviz_link = f"https://finviz.com/quote.ashx?t={sym}"
                                yahoo_link = f"https://finance.yahoo.com/quote/{sym}"
                                indices_badges = " &bull; ".join(res.get("indices", []))
                                
                                st.markdown(f"**Tracked In:** `{indices_badges}` &nbsp;|&nbsp; [View on TradingView]({tv_link}) | [View on Finviz]({finviz_link}) | [View on Yahoo Finance]({yahoo_link})")
                                
                                # Technical Indicators & Levels Display
                                tech_info_parts = []
                                if res.get('rsi_d') is not None:
                                    tech_info_parts.append(f"**Daily RSI (14):** `{res['rsi_d']}`")
                                if res.get('rsi_w') is not None:
                                    tech_info_parts.append(f"**Weekly RSI (14):** `{res['rsi_w']}`")
                                if res.get('dma_50') is not None:
                                    tech_info_parts.append(f"**50-DMA:** `${res['dma_50']}`")
                                if res.get('dma_200') is not None:
                                    tech_info_parts.append(f"**200-DMA:** `${res['dma_200']}`")
                                    
                                if tech_info_parts:
                                    st.markdown(" &nbsp;&bull;&nbsp; ".join(tech_info_parts))
                                    
                                if res.get('tech_flag_str'):
                                    st.markdown(f"<span style='background-color:red;color:white;padding:2px 6px;border-radius:4px;font-size:0.85em;font-weight:bold;'>⚠️ {res['tech_flag_str']}</span>", unsafe_allow_html=True)
                                    
                                if res.get('news'):
                                    st.markdown("**Latest TradingView News:**")
                                    for n in res['news']:
                                        st.markdown(f"- [{n['title']}]({n['link']}) ({n['published']})")
                                else:
                                    st.write("- *No recent TradingView news found.*")
                                st.divider()

                        with tab_u_large:
                            render_usa_cards(usa_large, "Large Cap")
                        with tab_u_mid:
                            render_usa_cards(usa_mid, "Mid Cap")
                        with tab_u_small:
                            render_usa_cards(usa_small, "Small Cap")

        render_usa_fragment()

    # --- TAB: Bloomberg & CNBC ---
    with tab_bb_cnbc:
        st.header("Bloomberg & CNBC")

        col_bb_btn, col_bb_info = st.columns([3, 7])
        with col_bb_btn:
            fetch_latest = st.button("🔄 Fetch Latest News", key="refresh_bb_cnbc", type="primary")

        if fetch_latest:
            get_bloomberg_cnbc_news.clear()
            with _spinner("Fetching latest Bloomberg & CNBC news (retaining articles for at least 24 hours)..."):
                news_data = get_bloomberg_cnbc_news()
        else:
            # Instant load from local 24h cache so browser startup stays fast
            news_data = load_cached_bloomberg_cnbc_news(_bb_cnbc_cache_mtime())

        with col_bb_info:
            st.caption(
                f"All news remains on this tab for at least 24 hours · "
                f"Timestamps shown in IST · Last updated: **{news_data['updated_ist']}**"
            )
            if news_data.get("failed_feeds"):
                st.caption(f"⚠️ {len(news_data['failed_feeds'])} feed(s) timed out on last refresh: {', '.join(news_data['failed_feeds'][:5])}")

        if not news_data.get("has_cache"):
            st.info("Click **🔄 Fetch Latest News** above to pull Bloomberg & CNBC updates.")

        col_bb, col_cnbc = st.columns(2)

        with col_bb:
            st.subheader("Bloomberg — US & India")
            region_filter = st.radio(
                "Filter Bloomberg updates",
                ["All", "US", "India"],
                horizontal=True,
                label_visibility="collapsed",
                key="bb_region_filter",
            )
            bb_items = news_data["bloomberg"]
            if region_filter == "US":
                bb_items = [n for n in bb_items if "US" in n.get("Regions", [])]
            elif region_filter == "India":
                bb_items = [n for n in bb_items if "India" in n.get("Regions", [])]

            st.caption(f"Showing **{len(bb_items)}** Bloomberg article(s) (US, India & India-related)")
            if bb_items:
                with st.container(height=760):
                    lines = []
                    for n in bb_items:
                        tags = []
                        if "US" in n.get("Regions", []):
                            tags.append("`US`")
                        if "India" in n.get("Regions", []):
                            tags.append("`India`")
                        tag_str = (" " + " ".join(tags)) if tags else ""
                        lines.append(
                            f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})**{tag_str} — *{n['PublishedIST']}*  \n"
                            f"  {n['Summary']}"
                        )
                    st.markdown("\n\n".join(lines))
            else:
                st.info("No Bloomberg US / India articles found for this filter yet.")

        with col_cnbc:
            st.subheader("CNBC")
            cnbc_sections = [
                ("Top News", "top"),
                ("Trending News", "trending"),
                ("Latest News", "latest"),
                ("Technology News", "technology"),
            ]
            for sec_title, sec_key in cnbc_sections:
                sec_items = news_data["cnbc"].get(sec_key, [])
                with st.expander(f"{sec_title} ({len(sec_items)})", expanded=True):
                    if sec_items:
                        with st.container(height=280):
                            lines = [
                                f"- **[{_escape_md_link_text(n['Title'])}]({n['Link']})** — *{n['PublishedIST']}*"
                                for n in sec_items
                            ]
                            st.markdown("\n".join(lines))
                    else:
                        st.info(f"No CNBC {sec_title.lower()} items available right now.")

    # --- TAB: Custom Indices (300 NSE Model A Production v2.0) ---
    with tab_custom:
        @st.fragment
        def _render_custom_indices_fragment():
            from custom_indices_ui import render_custom_indices_tab
            render_custom_indices_tab()

        _render_custom_indices_fragment()

if __name__ == "__main__":
    run_dashboard()
