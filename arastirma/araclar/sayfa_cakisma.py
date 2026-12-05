"""katalog.csv'ye ikinci tekrar sinyali ekler: ayni kitap + sayfa (±1) + uyumlu yon = olasi_tekrar_grubu.
Kelime benzerligi farkli ifade edilmis ayni kurali kacirir (ornegin opus ve sonnet ayni sayfayi ayri ayri okumus).
katalog_olustur.py'den SONRA calistirin."""
import csv, re, unicodedata, collections
from pathlib import Path
K = Path(__file__).resolve().parents[1] / "kurallar"
rows = list(csv.DictReader(open(K / "katalog.csv", encoding="utf-8")))
def nk(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*|- @eseckal.*|\.pdf", "", s); return re.sub(r"[^a-z0-9]", "", s)[:40]
def pg(s):
    m = re.search(r"\d+", s or ""); return int(m.group()) if m else None
par = list(range(len(rows)))
def f(i):
    while par[i] != i: par[i] = par[par[i]]; i = par[i]
    return i
idx = collections.defaultdict(list)
for i, r in enumerate(rows):
    k, p = nk(r["kitap"]), pg(r["sayfa"])
    if k and p is not None: idx[(k, p)].append(i)
def yon_uyar(a, b):
    a, b = rows[a]["yon"], rows[b]["yon"]
    return not a or not b or a == b or "ikisi" in (a, b)
for (k, p), ids in idx.items():
    for d in (0, 1):
        for i in ids:
            for j in idx.get((k, p + d), []):
                if i != j and rows[i]["kaynak_dosya"] != rows[j]["kaynak_dosya"] and yon_uyar(i, j):
                    par[f(i)] = f(j)
g = collections.defaultdict(list)
for i in range(len(rows)): g[f(i)].append(i)
for gi, (root, ids) in enumerate(sorted(g.items())):
    for i in ids:
        rows[i]["olasi_tekrar_grubu"] = f"O{gi:05d}" if len(ids) > 1 else ""
        rows[i]["olasi_tekrar_kaynaklari"] = ";".join(sorted({rows[j]["kaynak_dosya"].split("/")[-1] for j in ids})) if len(ids) > 1 else ""
with open(K / "katalog.csv", "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
multi = [ids for ids in g.values() if len(ids) > 1]
pair = collections.Counter()
for ids in multi:
    s = sorted({rows[j]["kaynak_dosya"].split("/")[-1] for j in ids})
    for a in range(len(s)):
        for b in range(a + 1, len(s)): pair[(s[a], s[b])] += 1
print(f"olasi tekrar grubu: {len(multi)}, kapsanan kural: {sum(map(len, multi))}")
for (a, b), n in pair.most_common(): print(f"  {a} x {b}: {n}")

# katalog_ozet.md'deki ek bolumu (yeniden) yaz: katalog_olustur.py ozeti bastan yazdigi icin her kosuda eklenir
oz = K / "katalog_ozet.md"
BAS = "## Ek: kitap + sayfa tabanlı olası tekrarlar"
metin = oz.read_text(encoding="utf-8").split("\n" + BAS)[0].rstrip("\n")
satirlar = ", ".join(f"{a.replace('.jsonl','').replace('.csv','')} × {b.replace('.jsonl','').replace('.csv','')} {n}" for (a, b), n in pair.most_common())
metin += (f"\n\n{BAS} (`araclar/sayfa_cakisma.py`)\n"
          "Kelime benzerliği aynı kuralın farklı ifadelerini kaçırıyor. Bu yüzden ikinci bir sinyal eklendi: farklı kaynaklarda aynı kitap, aynı sayfa (±1) ve uyumlu yön.\n"
          f"Sonuç: **{len(multi)} olası tekrar grubu, {sum(map(len, multi))} kural** (`olasi_tekrar_grubu` sütunu). Kaynak çiftlerine göre grup sayısı: {satirlar}.\n"
          "Bu gruplar \"olası\" tekrardır: aynı sayfada birden fazla farklı kural olabilir. Kesin karar için grup içi okuma gerekir.\n")
oz.write_text(metin, encoding="utf-8")
