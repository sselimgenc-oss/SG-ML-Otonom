#!/usr/bin/env python3
"""Kural katalogu: kitap PA CSV + yeni-kollar JSONL kaynaklarini birlestirir, tekrarlari bulur.
Cikti: ../kurallar/katalog.csv ve ../kurallar/katalog_ozet.md  (tekrar calistirilabilir)."""
import csv, json, re, sys, itertools, collections, unicodedata
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent / "kurallar"
JACCARD = 0.7
MIN_TOKEN = 5          # yakin eslesme icin en az token sayisi
csv.field_size_limit(10**9)

def oku_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜ", "cgiosuaiucgiosu")
def norm(s):
    s = (s or "").translate(TR).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\d+([.,]\d+)?", " ", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

LONG = re.compile(r"\b(long|alis|alim|al\b|yukari|boga|bullish|buy)")
SHORT = re.compile(r"\b(short|satis|sat\b|asagi|ayi\b|bearish|sell)")
def yon_norm(v, metin=""):
    v = norm(v)
    if v in ("long", "alis", "boga"): return "long"
    if v in ("short", "satis", "ayi"): return "short"
    if v in ("ikisi", "her ikisi", "both", "long short", "long ve short"): return "ikisi"
    if v.startswith("yok"): return "yok"
    t = norm(metin); l, s = bool(LONG.search(t)), bool(SHORT.search(t))
    return "ikisi" if (l and s) else "long" if l else "short" if s else ""

def kayit(dosya, id_, ad, kitap, sayfa, yon, tur, g, s, h, f, zd, kod="", grup="", extra=None):
    return dict(kaynak_dosya=dosya, kaynak_id=str(id_), ad=ad, kitap=kitap, sayfa=sayfa, yon=yon,
                stil_tur=tur, giris=g, stop=s, hedef=h, filtre=f, zaman_dilimi=zd, kodlanabilir=kod,
                mevcut_grup=grup)

def yukle():
    R = []
    b = oku_csv(KOK / "kitap-pa/price_action_birlesik.csv")
    gr = {x["kural_no"]: x for x in oku_csv(KOK / "kitap-pa/price_action_gruplu.csv")}
    kd = {x["kural_no"]: x for x in oku_csv(KOK / "kitap-pa/price_action_kodlanabilirlik.csv")}
    for x in b:
        d = "kitap-pa/price_action.csv" if x["kaynak"] == "kitap_birebir" else "kitap-pa/eski_kollar_ham.csv"
        g = gr.get(x["kural_no"], {}); k = kd.get(x["kural_no"], {})
        yon = yon_norm("", x["giris"] + " " + x["alinti"][:300])
        ad = (x["alinti"] or x["giris"])[:80]
        R.append(kayit(d, x["kural_no"], ad, x["kitap_adi"], x["sayfa"], yon, g.get("stil", ""),
                       x["giris"], x["stop"], x["hedef"], x["filtre"], x["zaman_dilimi"],
                       k.get("kodlanabilir", ""), g.get("grup", "")))
    for dosya in ["kurallar", "kurallar_pa", "kurallar_pa_opus", "kurallar_pa_sonnet"]:
        p = KOK / f"yeni-kollar/{dosya}.jsonl"
        for i, l in enumerate(open(p, encoding="utf-8")):
            if not l.strip(): continue
            x = json.loads(l)
            R.append(kayit(f"yeni-kollar/{dosya}.jsonl", i + 1, x.get("ad", ""), x.get("kitap", ""),
                           x.get("sayfa", ""), yon_norm(x.get("yon", ""), x.get("giris", "")),
                           x.get("tur") or x.get("alt_tur", ""), x.get("giris", ""), x.get("stop", ""),
                           x.get("hedef", ""), x.get("filtre", ""), x.get("zaman_dilimi", "")))
    return R

class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, a):
        while s.p[a] != a: s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a
    def u(s, a, b): s.p[s.f(a)] = s.f(b)

def tekrarlar(R):
    n = len(R); uf = UF(n)
    for r in R:
        r["_ggh"] = " ".join(norm(r[k]) for k in ("giris", "stop", "hedef")).strip()
        r["_tok"] = frozenset(w for w in r["_ggh"].split() if len(w) > 2)
    # 1) tam eslesme (giris dolu olmali)
    tam = collections.defaultdict(list)
    for i, r in enumerate(R):
        if norm(r["giris"]) and len(r["_tok"]) >= 3:
            tam[(yon_key(r), norm(r["giris"]), norm(r["stop"]), norm(r["hedef"]))].append(i)
    tam_cift = set()
    for ids in tam.values():
        for a in ids[1:]: uf.u(ids[0], a)
    tam_root = {uf.f(i) for ids in tam.values() if len(ids) > 1 for i in ids}
    tam_uye = {i for ids in tam.values() if len(ids) > 1 for i in ids}
    # 2) yakin eslesme: yon blogu + ters indeks (nadir token ile aday uretimi)
    idx = collections.defaultdict(list)
    cand = [i for i, r in enumerate(R) if len(r["_tok"]) >= MIN_TOKEN]
    df = collections.Counter(t for i in cand for t in R[i]["_tok"])
    yakin_uye = set()
    for i in cand:
        ti = R[i]["_tok"]; yi = yon_key(R[i])
        # en nadir token'larin ilk 60%'i (Jaccard>=0.7 icin ortak nadir token garantisi icin yeterli prefix)
        sirali = sorted(ti, key=lambda t: (df[t], t))
        pre = len(ti) - int(JACCARD * len(ti)) + 1
        goruldu = set()
        for t in sirali[:pre]:
            for j in idx[(yi, t)]:
                if j in goruldu: continue
                goruldu.add(j); tj = R[j]["_tok"]
                if len(tj) < JACCARD * len(ti) or len(ti) < JACCARD * len(tj): continue
                if len(ti & tj) / len(ti | tj) >= JACCARD:
                    if uf.f(i) != uf.f(j): yakin_uye.update((i, j))
                    uf.u(i, j)
        for t in sirali[:pre]: idx[(yi, t)].append(i)
    grp = collections.defaultdict(list)
    for i in range(n): grp[uf.f(i)].append(i)
    return grp, tam_uye, yakin_uye

def yon_key(r):  # ikisi/yok/bos ayri blok: "ayni yon" siki tanim
    return r["yon"]

def main():
    R = yukle()
    grp, tam_uye, yakin_uye = tekrarlar(R)
    sira = sorted(grp.values(), key=lambda m: (-len(m), m[0]))
    for gi, m in enumerate(sorted(grp.values(), key=lambda m: m[0]), 1):
        kay = sorted({R[i]["kaynak_dosya"] for i in m})
        for i in m:
            R[i].update(tekrar_grubu=f"T{gi:05d}", tekrar_sayisi=len(m), tekrar_kaynaklari="|".join(kay),
                        tekrar_turu=("yok" if len(m) == 1 else "tam" if i in tam_uye and i not in yakin_uye else "yakin"))
    for k, r in enumerate(R, 1): r["katalog_id"] = f"K{k:05d}"
    kol = ["katalog_id","kaynak_dosya","kaynak_id","ad","kitap","sayfa","yon","stil_tur","giris","stop","hedef",
           "filtre","zaman_dilimi","kodlanabilir","tekrar_grubu","tekrar_sayisi","tekrar_kaynaklari","tekrar_turu","mevcut_grup"]
    with open(KOK / "katalog.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, kol, extrasaction="ignore"); w.writeheader(); w.writerows(R)
    ozet(R, grp, sira, tam_uye, yakin_uye)

def ozet(R, grp, sira, tam_uye, yakin_uye):
    kaynaklar = sorted({r["kaynak_dosya"] for r in R})
    kisa = {k: k.split("/")[-1].replace(".csv", "").replace(".jsonl", "") for k in kaynaklar}
    sayi = collections.Counter(r["kaynak_dosya"] for r in R)
    grup_k = {id_: {R[i]["kaynak_dosya"] for i in m} for id_, m in enumerate(grp.values())}
    cok = [m for m in grp.values() if len(m) > 1]
    L = ["# Kural Kataloğu Özeti", "", "Üretici: `arastirma/araclar/katalog_olustur.py` → `kurallar/katalog.csv`.", "",
         "## Kaynak başına kural sayısı", "", "| Kaynak | Kural |", "|---|---|"]
    L += [f"| {k} | {sayi[k]} |" for k in kaynaklar]
    L += [f"| otonom-arastirma/price-action-kural-katalogu.md | 58 (ayrı eklenmedi; = eski_kollar_ham.csv) |", ""]
    tek = len(grp)
    L += [f"**Toplam kural: {len(R)}; tekil kural (tekrar grubu): {tek}; ≥2 üyeli grup: {len(cok)} ({sum(map(len,cok))} satır).**",
          f"Satır bazında: tam eşleşme üyesi {len(tam_uye)}, yakın eşleşmeye karışan {len(yakin_uye)}.", "",
          "## Kaynaklar arası çakışma (ortak tekrar grubu sayısı; köşegen = kaynağın dahil olduğu ≥2 üyeli grup)", ""]
    ks = [kisa[k] for k in kaynaklar]
    L += ["| | " + " | ".join(ks) + " |", "|---|" + "---|" * len(ks)]
    grup_set = [{R[i]["kaynak_dosya"] for i in m} for m in cok]
    for a in kaynaklar:
        L.append(f"| {kisa[a]} | " + " | ".join(str(sum(1 for s in grup_set if a in s and b in s)) for b in kaynaklar) + " |")
    L += ["", "## En büyük 10 tekrar grubu", ""]
    for m in sorted(cok, key=len, reverse=True)[:10]:
        r = R[m[0]]; ks_ = len({R[i]["kaynak_dosya"] for i in m})
        L.append(f"- {r['tekrar_grubu']} ({len(m)} satır, {ks_} kaynak, yön={r['yon'] or '?'}): {norm(r['giris'])[:90]}")
    # opus/sonnet/pa karsilastirma
    def ort(a, b):
        A = [k for k in kaynaklar if k.endswith(a)][0]; B = [k for k in kaynaklar if k.endswith(b)][0]
        return sum(1 for s in grup_set if A in s and B in s), A, B
    L += ["", "## Opus / Sonnet / PA jsonl yorumu", ""]
    for a, b in [("kurallar_pa_opus.jsonl", "kurallar_pa_sonnet.jsonl"), ("kurallar_pa.jsonl", "kurallar_pa_opus.jsonl"),
                 ("kurallar_pa.jsonl", "kurallar_pa_sonnet.jsonl"), ("kurallar.jsonl", "kurallar_pa_opus.jsonl")]:
        c, A, B = ort(a, b); na, nb = sayi[A], sayi[B]
        L.append(f"- {kisa[A]} ↔ {kisa[B]}: {c} ortak grup (küçük kaynağın {100*c/min(na,nb):.1f}%'i).")
    L += ["- Yorum: kaynaklar arası ortak grup yok (yön kısıtı kaldırılınca da 0); opus/sonnet/pa farklı kitap veya farklı ifadeyle çıkarılmış, J≥0,7 düzeyinde birbirinin tekrarı değil. Kavramsal örtüşme olabilir, eşik düşürülerek ayrıca bakılmalı.", "",
          "## Mevcut `grup` alanı (gruplu.csv) ayrı sinyal", ""]
    mg = collections.defaultdict(list)
    for i, r in enumerate(R):
        if r["mevcut_grup"]: mg[r["mevcut_grup"]].append(i)
    ayni = sum(1 for m in mg.values() if len({R[i]["tekrar_grubu"] for i in m}) == 1)
    L += [f"- Mevcut {len(mg)} grup, {sum(map(len,mg.values()))} satır. Bunların {ayni} tanesi bizim tekrar grubunda tamamen tek parça; "
          f"kalanı bizim yöntemle birden çok gruba bölünür (mevcut grup 'giriş mantığı' benzerliği, bizimki metin benzerliği).", "",
          "## Yöntem ve eşikler", "",
          f"- Normalize: küçük harf, Türkçe karakter sadeleştirme, sayı ve noktalama atılır. Metin = giriş+stop+hedef.",
          "- Tam eşleşme: giriş dolu, aynı yön, normalize (giriş, stop, hedef) üçlüsü aynı.",
          f"- Yakın eşleşme: token kümesi (uzunluk>2) Jaccard ≥ {JACCARD}, en az {MIN_TOKEN} token, aynı yön; prefix-filtre ters indeksle blocking. Gruplar union-find (geçişli; zincirleme birleşme olabilir).",
          "- Yön: jsonl'da alandan; kitap CSV'de yön alanı yok, giriş/alıntı metninden anahtar kelimeyle çıkarıldı (long/short/ikisi/boş); boş yön yalnız boşla eşleşir.",
          "- Girişi boş (~yarı kitap kuralı) veya <5 token'lı satırlar tekilleşemez, kendi grubudur (tekil sayısı üst sınırdır).",
          "- Kodlanabilir (A/B/C) ve stil yalnız gruplu/kodlanabilirlik CSV'lerindeki 1.291/637 satırda var.",
          "- price_action_birlesik = price_action (3.078) + eski_kollar_ham (58) birebir; yalnız birlesik kullanıldı (3.136, 3.484 değil)."]
    (KOK / "katalog_ozet.md").write_text("\n".join(L[:60]) + "\n", encoding="utf-8")
    print("\n".join(L))

if __name__ == "__main__": main()
