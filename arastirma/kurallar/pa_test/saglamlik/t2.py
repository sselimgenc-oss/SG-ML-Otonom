"""T2: rastgele giris benchmark + BH"""
import sys, os
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik.senaryo import yol
R = 1000

def combo_sim(kod, sembol, tf):
    """Donus: (n, gercek_toplam, rastgele toplam dizisi uzunluk R)"""
    df = veri.yukle(sembol, tf); split = split_of(sembol, tf); b = b_index(df, split)
    t = pd.read_parquet(yol("islem", "S0", kod, sembol, tf))
    oos = t[t.t_giris >= split]
    n = len(oos)
    if n == 0: return 0, 0.0, np.zeros(R)
    c = df.c.to_numpy(float); N = len(c)
    yon = oos.yon.to_numpy(int); gb = oos.gbar.to_numpy(np.int64); cb = oos.cbar.to_numpy(np.int64)
    h = np.maximum(1, cb - gb)
    yil = oos.t_giris.dt.year.to_numpy()
    yrs = df.index.year.to_numpy()
    first = {y: int(np.searchsorted(yrs, y, "left")) for y in np.unique(yil)}
    last = {y: int(np.searchsorted(yrs, y, "right")) - 1 for y in np.unique(yil)}
    lo = np.array([max(b + 1, first[y]) for y in yil]); hi = np.minimum(np.array([last[y] for y in yil]), N - 1 - h)
    fixed = hi < lo
    lo = np.where(fixed, gb, lo); hi = np.where(fixed, gb, hi)
    rng = rng_of(2, f"{kod}|{sembol}|{tf}")
    tot = np.zeros(R)
    ch = max(1, int(5e6 // n))
    for a in range(0, R, ch):
        k = min(ch, R - a)
        e = rng.integers(lo, hi + 1, size=(k, n))
        e2 = np.minimum(e + h, N - 1)
        r = yon * (c[e2] / c[e] - 1) - 2 * MAL
        tot[a:a + k] = r.sum(axis=1)
    return n, float(oos.ret.sum()), tot

def _cfg(args):
    kod, tf, sinif = args
    N = 0; G = 0.0; T = np.zeros(R)
    for s in SEMBOLLER[sinif]:
        n, g, t = combo_sim(kod, s, tf); N += n; G += g; T += t
    if N == 0: return kod, tf, sinif, 0, 0.0, np.nan, np.nan, np.nan, 1.0
    og = G / N; os_ = T / N
    p = (1 + (os_ >= og).sum()) / (1 + R)
    z = (og - os_.mean()) / os_.std() if os_.std() > 0 else np.nan
    return kod, tf, sinif, N, og, float(os_.mean()), float(np.percentile(os_, 95)), z, p

def main():
    C = pd.read_csv(f"{OUT}/T1_config.csv"); F = C[C.T1_IS][["kod", "tf", "sinif", "T1_OOS"]]
    with Pool(4) as p: res = p.map(_cfg, [tuple(x) for x in F[["kod", "tf", "sinif"]].itertuples(index=False)], chunksize=1)
    T = pd.DataFrame(res, columns=["kod", "tf", "sinif", "n_OOS", "ort_gercek", "ort_rastgele_ortalama", "ort_rastgele_p95", "z", "p"])
    m = len(T); order = np.argsort(T.p.values); ps = T.p.values[order]
    adj = np.minimum.accumulate((ps * m / (np.arange(m) + 1))[::-1])[::-1]
    q = np.empty(m); q[order] = np.minimum(adj, 1.0); T["q"] = q; T["aile_m"] = m
    T["gecti"] = T.q <= 0.10; T["neden"] = np.where(T.gecti, "", "q>0.10")
    T.round(4).to_csv(f"{OUT}/T2_config.csv", index=False)
    print("family", m, "pass", int(T.gecti.sum()))

if __name__ == "__main__":
    main()
