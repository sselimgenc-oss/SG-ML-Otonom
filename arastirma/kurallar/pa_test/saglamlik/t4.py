import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik import senaryo

def pooled(sc, kod, tf, sinif):
    t = senaryo.yukle_config(sc, kod, tf, sinif)
    split = split_of(SEMBOLLER[sinif][0], tf)
    return t, t[t.t_giris >= split]

def main():
    C1 = pd.read_csv(f"{OUT}/T1_config.csv"); C2 = pd.read_csv(f"{OUT}/T2_config.csv")
    k = C1[C1.gecti].merge(C2[C2.gecti][["kod", "tf", "sinif"]], on=["kod", "tf", "sinif"])[["kod", "tf", "sinif"]]
    print("T4 input", len(k))
    k.to_csv(f"{OUT}/_T4girdi.csv", index=False)
    for e in senaryo.kos(k, ["S1", "S2", "S2b"]): print("ERR", e)
    rows = []
    for kod, tf, sinif in k.itertuples(index=False):
        r = dict(kod=kod, tf=tf, sinif=sinif)
        T = {sc: pooled(sc, kod, tf, sinif) for sc in ("S0", "S1", "S2", "S2b")}
        n = len(T["S0"][0]); r["n_FULL"] = n
        for sc in ("S0", "S1", "S2"): r[f"PF_{sc}"] = pf(T[sc][0].ret.to_numpy()); r[f"ort_{sc}"] = T[sc][0].ret.mean() if len(T[sc][0]) else 0
        r["PF_S2_OOS"] = pf(T["S2"][1].ret.to_numpy())
        r["fon_top"] = T["S0"][0].ret.sum() - T["S2b"][0].ret.sum()
        r["kirilma_maliyeti"] = 0.0010 + T["S0"][0].ret.sum() / (2 * n) if n else np.nan
        nd = []
        if not r["PF_S1"] >= 1.0: nd.append("C1")
        if not r["PF_S2"] >= 1.05: nd.append("C2")
        if not r["PF_S2_OOS"] >= 1.0: nd.append("C3")
        if not r["ort_S2"] > 0: nd.append("C4")
        r["gecti"] = not nd; r["neden"] = ";".join(nd); rows.append(r)
    pd.DataFrame(rows).round(4).to_csv(f"{OUT}/T4_config.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string())
main() if __name__ == "__main__" else None
