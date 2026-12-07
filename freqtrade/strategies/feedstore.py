"""Read-only access to the shared PAPER market-data store written by feed.py (no network calls)."""
import os, json, sqlite3, time
import pandas as pd
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
def _con(ex):
    c = sqlite3.connect(f"file:{os.path.join(DATA, ex + '_1h.sqlite')}?mode=ro", uri=True, timeout=30); return c
def status(ex):
    return json.load(open(os.path.join(DATA, f"{ex}_feed_status.json")))
def universe(ex):
    with _con(ex) as c: r = c.execute("SELECT v FROM meta WHERE k='universe'").fetchone()
    return json.loads(r[0]) if r else []
def last_final_bar(ex, ref=None):
    """Last bar for which the feed finished finalizing the WHOLE universe (bots must wait for this, not just BTC)."""
    with _con(ex) as c: r = c.execute("SELECT v FROM meta WHERE k='last_complete_bar'").fetchone()
    return pd.Timestamp(int(json.loads(r[0])), unit="s", tz="UTC") if r else None
def last_final_bar_ref(ex, ref=None):
    ref = ref or ("BTC-USD" if ex == "coinbase" else "BTC/USD")
    with _con(ex) as c: r = c.execute("SELECT MAX(t) FROM candles WHERE pair=? AND final=1", (ref,)).fetchone()
    return pd.Timestamp(r[0], unit="s", tz="UTC") if r and r[0] else None
def hourly(ex, pairs=None, bars=1100, final_only=True, upto=None):
    """dict pair -> DataFrame[open,high,low,close,volume] indexed by bar-start UTC (only bars that exist; caller reindexes)."""
    upto = int(upto.timestamp()) if upto is not None else int(time.time())
    since = upto - bars * 3600
    q = "SELECT pair,t,o,h,l,c,v FROM candles WHERE t>=? AND t<=?" + (" AND final=1" if final_only else "")
    with _con(ex) as c: df = pd.read_sql_query(q, c, params=(since, upto))
    if pairs is not None: df = df[df.pair.isin(set(pairs))]
    df["time"] = pd.to_datetime(df.t, unit="s", utc=True)
    df = df.rename(columns=dict(o="open", h="high", l="low", c="close", v="volume"))
    return {p: g.set_index("time").sort_index()[["open", "high", "low", "close", "volume"]] for p, g in df.groupby("pair")}
def daily(ex, pairs=None):
    with _con(ex) as c: df = pd.read_sql_query("SELECT pair,t,o,h,l,c,v FROM candles_1d", c)
    if pairs is not None: df = df[df.pair.isin(set(pairs))]
    df["time"] = pd.to_datetime(df.t, unit="s", utc=True); df = df.rename(columns=dict(o="open", h="high", l="low", c="close", v="volume"))
    return {p: g.set_index("time").sort_index()[["open", "high", "low", "close", "volume"]] for p, g in df.groupby("pair")}
def binance_aux(pairs=None, bars=1100):
    since = int(time.time()) - bars * 3600
    with _con("coinbase") as c: df = pd.read_sql_query("SELECT * FROM aux_bn WHERE t>=?", c, params=(since,))
    if pairs is not None: df = df[df.pair.isin(set(pairs))]
    df.index = pd.to_datetime(df.t, unit="s", utc=True)
    return {p: g.drop(columns=["pair", "t"]).rename(columns=dict(o="o", h="h", l="l", c="c")).sort_index() for p, g in df.groupby("pair")}
