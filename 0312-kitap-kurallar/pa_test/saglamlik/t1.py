"""T1: IS secimi + OOS onayi (T1_kombo.csv, T1_config.csv)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *

EI = dict(n=dict(kripto=200, hisse=70, emtia=40), sem=dict(kripto=10, hisse=4, emtia=3))
EO = dict(n=dict(kripto=100, hisse=35, emtia=20))

def pfa(poz, neg):
    if neg == 0: return 99.0 if poz > 0 else 0.0
    return poz / -neg

def main():
    A = pd.read_parquet(f"{OUT}/runA_raw.parquet")
    err = pd.read_csv(f"{OUT}/runA_hata.csv") if os.path.getsize(f"{OUT}/runA_hata.csv") > 5 else pd.DataFrame(columns=["kod","sembol","tf","hata"])
    cols = ["kod", "sembol", "tf", "sinif", "split", "bar", "max_birim", "n_sarkan", "en_uzun_bar"]
    per = [f"{k}_{s}" for s in ("IS", "OOS", "FULL") for k in ("n", "top", "top_poz", "top_neg", "net", "n_long", "n_short", "tutma_bar_top")]
    A[cols + per].round(4).to_csv(f"{OUT}/T1_kombo.csv", index=False)
    rows = []
    kodlar = sorted(set(A.kod) | set(err.kod.str.replace("pa_", "PA_")))
    ekeys = set(zip(err.kod.str.replace("pa_", "PA_"), err.tf, err.sembol.map(sinif_of)))
    g = A.groupby(["kod", "tf", "sinif"])
    for (kod, tf, sinif), d in g:
        rec = dict(kod=kod, tf=tf, sinif=sinif)
        rec["G0"] = bool(((kod, tf, sinif) not in ekeys) and d.n_FULL.sum() >= 1)
        for P in ("IS", "OOS"):
            n = d[f"n_{P}"].sum(); top = d[f"top_{P}"].sum()
            rec[f"n_{P}"] = int(n); rec[f"PF_{P}"] = pfa(d[f"top_poz_{P}"].sum(), d[f"top_neg_{P}"].sum())
            rec[f"ort_{P}"] = top / n if n else 0.0
            h = d[d[f"n_{P}"] >= 1]
            rec[f"genislik_{P}"] = float((h[f"net_{P}"] > 0).mean()) if len(h) else 0.0
            rec[f"medyan_net_{P}"] = float(h[f"net_{P}"].median()) if len(h) else 0.0
            rec[f"sembol_{P}"] = len(h)
        rec["T1_IS"] = bool(rec["G0"] and rec["n_IS"] >= EI["n"][sinif] and rec["sembol_IS"] >= EI["sem"][sinif] and rec["PF_IS"] >= 1.15
                            and rec["ort_IS"] > 0 and rec["genislik_IS"] >= 0.60 and rec["medyan_net_IS"] > 0)
        rec["T1_OOS"] = bool(rec["T1_IS"] and rec["n_OOS"] >= EO["n"][sinif] and rec["PF_OOS"] >= 1.05 and rec["ort_OOS"] > 0
                             and rec["genislik_OOS"] >= 0.50 and rec["medyan_net_OOS"] > 0)
        rec["verim"] = rec["ort_OOS"] / rec["ort_IS"] if rec["ort_IS"] else 0.0
        rec["gecti"] = rec["T1_IS"] and rec["T1_OOS"]
        nd = []
        if not rec["G0"]: nd.append("G0")
        if rec["G0"]:
            if rec["n_IS"] < EI["n"][sinif]: nd.append("I1")
            if rec["sembol_IS"] < EI["sem"][sinif]: nd.append("I2")
            if rec["PF_IS"] < 1.15: nd.append("I3")
            if not rec["ort_IS"] > 0: nd.append("I4")
            if rec["genislik_IS"] < 0.60: nd.append("I5")
            if not rec["medyan_net_IS"] > 0: nd.append("I6")
            if rec["T1_IS"]:
                if rec["n_OOS"] < EO["n"][sinif]: nd.append("O1")
                if rec["PF_OOS"] < 1.05: nd.append("O2")
                if not rec["ort_OOS"] > 0: nd.append("O3")
                if rec["genislik_OOS"] < 0.50: nd.append("O4")
                if not rec["medyan_net_OOS"] > 0: nd.append("O5")
        rec["neden"] = ";".join(nd)
        rows.append(rec)
    C = pd.DataFrame(rows)
    C.round(4).to_csv(f"{OUT}/T1_config.csv", index=False)
    print(len(C), "configs; G0", C.G0.sum(), "IS", C.T1_IS.sum(), "OOS-pass", C.gecti.sum())

if __name__ == "__main__":
    main()
