import pandas as pd, numpy as np
pd.set_option("display.width",250); pd.set_option("display.max_columns",20); pd.set_option("display.max_colwidth",90)
r = pd.read_csv("backtest/grid_results2.csv")
tr = r[r.part=="train"]; te = r[r.part=="test"]
print("=== Market context: buy&hold over test period is separate; ===")
# 1) one param set per strat/tf chosen on TRAIN aggregated across all pairs (min 3 trades per pair avg)
agg = tr.groupby(["strat","g","pid","params"]).agg(total=("total","sum"),trades=("trades","sum")).reset_index()
agg = agg[agg.trades>=30]
best = agg.sort_values("total",ascending=False).groupby(["strat","g"]).head(1)
for _,b in best.iterrows():
    t = te[(te.strat==b.strat)&(te.g==b.g)&(te.pid==b.pid)]
    trn = tr[(tr.strat==b.strat)&(tr.g==b.g)&(tr.pid==b.pid)]
    print(f"\n## {b.strat} g={b.g} params={b.params}\n  TRAIN all-pairs total ${b.total:.2f} over {b.trades} trades | TEST all-pairs total ${t.total.sum():.2f} over {t.trades.sum()} trades")
    print(t[["pair","trades","win","avg","total","mdd","lstreak","tp_rate"]].to_string(index=False))
# 2) per-pair best on train -> test (overfit check)
print("\n=== per pair/strat/tf best TRAIN params (>=10 trades) -> TEST ===")
tr2 = tr[tr.trades>=10]
bb = tr2.sort_values("total",ascending=False).groupby(["pair","g","strat"]).head(1)
m = bb.merge(te,on=["pair","g","strat","pid","params"],suffixes=("_tr","_te"))
m = m.sort_values("total_tr",ascending=False)
print(m[["pair","g","strat","trades_tr","total_tr","trades_te","win_te","avg_te","total_te","mdd_te","lstreak_te","params"]].head(40).to_string(index=False))
print("\nfraction of per-pair train winners that stayed positive in test:", (m[m.total_tr>0].total_te>0).mean(), "n=",(m.total_tr>0).sum())
