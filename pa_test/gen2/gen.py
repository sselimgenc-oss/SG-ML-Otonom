import json, sys
sys.path.insert(0, ".")
from b3 import B, EX
from pathlib import Path
base = Path("/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1")
yard = (Path(__file__).parent / "yardim.py").read_text()
specs = [json.loads(l) for l in open(base / "spec/parti2.jsonl")]
miss = []
for d in specs:
    k = d["kural_no"]
    if not d.get("kodlanabilir"): print("SKIP", k); continue
    if k not in B: miss.append(k); continue
    fe = "\n".join(f"{x['kriter']}: {x['deger']}" for x in d.get("fable_ekleri", []))
    gec = d.get("emir_gecerlilik_bar") or 1
    meta = {"kod": f"PA_{k}", "kural_no": k, "yon": d["yon"], "giris_tipi": d["giris_tipi"], "gecerlilik": gec, "stil": d["stil"]}
    meta.update(EX.get(k, {}))
    doc = f'"""{d["kitap"]} s.{d["sayfa"]} — {d["kitap_ozeti"]}\nFable ekleri: {fe}"""\n'.replace("\\", "/")
    src = doc + "from ..ortak import *\n" + yard + "META = " + repr(meta) + "\n" + B[k].lstrip("\n")
    (base / f"pa_kitap/stratejiler/pa_{k}.py").write_text(src)
print("missing", miss)
