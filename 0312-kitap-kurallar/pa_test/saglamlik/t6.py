import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saglamlik.ortak import *
from saglamlik import senaryo
M = 5000

def maxdd(P):  # P: (m, N) contributions
    E = np.cumprod(1 + P, axis=1); pk = np.maximum.accumulate(E, axis=1)
    return (1 - E / pk).max(axis=1), E[:, -1]

def stream(kod, tf, sinif):
    T = senaryo.yukle_config("S2", kod, tf, sinif)
    K1 = pd.read_csv(f"{OUT}/T1_kombo.csv"); K1 = K1[(K1.kod == kod) & (K1.tf == tf)].set_index("sembol").max_birim
    T = T.sort_values(["t_cikis", "sembol", "gbar"], kind="stable")
    x = T.ret.to_numpy() / (T.sembol.map(K1).to_numpy() * len(SEMBOLLER[sinif]))
    gunluk = len(x) > 20000
    if gunluk: x = pd.Series(x, index=T.t_cikis.dt.floor("D").to_numpy()).groupby(level=0).sum().to_numpy()
    return x, gunluk

def mc(x, key, M=M):
    N = len(x); rng = rng_of(6, key)
    L = math.ceil(N ** (1 / 3)); nb = math.ceil(N / L)
    ddA, ddB, fin = [], [], []
    ch = max(1, int(2e7 // N))
    perms = [rng.permutation(N) for _ in range(M)]  # (a) once M paths drawn first
    for a in range(0, M, ch):
        P = x[np.array(perms[a:a + ch])]; ddA.append(maxdd(P)[0])
    st = rng.integers(0, N, size=(M, nb))
    for a in range(0, M, ch):
        idx = (st[a:a + ch, :, None] + np.arange(L)[None, None, :]) % N
        P = x[idx.reshape(len(idx), -1)[:, :N]]; d, f = maxdd(P); ddB.append(d); fin.append(f)
    return L, np.concatenate(ddA), np.concatenate(ddB), np.concatenate(fin)

def main():
    k = pd.read_csv(f"{OUT}/T5_config.csv"); k = k[k.gecti][["kod", "tf", "sinif"]]
    rows = []
    for kod, tf, sinif in k.itertuples(index=False):
        x, gk = stream(kod, tf, sinif)
        L, dA, dB, fin = mc(x, f"{kod}|{tf}|{sinif}")
        E = np.cumprod(1 + x); ddg = float((1 - E / np.maximum.accumulate(E)).max())
        r = dict(kod=kod, tf=tf, sinif=sinif, N=len(x), gunluk_kova=gk, L=L, DD_gercek=ddg, DD95_a=np.percentile(dA, 95), DD95_b=np.percentile(dB, 95))
        r["DD95"] = max(r["DD95_a"], r["DD95_b"]); r["DD50_b"] = np.percentile(dB, 50); r["P_zarar"] = float((fin < 1).mean())
        r["son_p05_b"] = np.percentile(fin, 5); r["son_p50_b"] = np.percentile(fin, 50)
        nd = []
        if not r["DD95"] <= 0.35: nd.append("DD95")
        if not r["P_zarar"] <= 0.10: nd.append("P_zarar")
        r["gecti"] = not nd; r["neden"] = ";".join(nd); rows.append(r)
    C = pd.DataFrame(rows); C.round(4).to_csv(f"{OUT}/T6_config.csv", index=False); print(C.round(3).to_string())
if __name__ == "__main__": main()
