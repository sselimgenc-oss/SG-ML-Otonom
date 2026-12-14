"""ML1 kagit giris kapisi (25.11 sahip karari; yalniz mode="paper", config `ml1.aktif`).

Kural kollarinin adaylarindan hangisinin islem olacagina ML1 modeli karar verir. SIFIRDAN BASLAR (sahip karari): tohum paket YOK.
OGRENME ASAMASI: ogrenilmis paket yokken kapi uygun HER adayi gecirir (Verdict.code None; `ml1_neden="ogrenme"`, `ml1_skor` yok);
yalniz AYNI_OLAY (bir olay = bir giris) ve motorun mevcut risk/kume/azami-pozisyon kapilari uygulanir. Ogrenici (`ml1_ogren`) gercek kapanan islemlerden ve alinmayan adaylarin sanal sonucundan
ogrenir; ilk DENEME `ogrenme.min_islem` kapanan islemden sonra (paket yalniz orneklem-disi sinamayi gecerse yayinlanir), sonra kapi esik ile suzer. Ozellikler cevrimdisi hatla AYNI islevlerle hesaplanir
(`trader_ml.ml1.features.confluence` ve `bar_features`; yeniden yazim YOK): konfluans, motorun adim adim biriktirdigi aday tamponundan;
mum ozellikleri, kolun o adimda zaten yukledigi mum pencerelerinden (yalniz aday satirlari icin; her mumda degil).

Akis (karar adimi D):
  1) `observe`   : kol degerlendirmesinde (MultiArmSignalSource) sinyali dogru olan HER kural kolu adayi (post_filter ONCESI, cevrimdisi
                   tarama ile ayni anlam) cift tamponuna yazilir; (trig, h4) pencereleri adim sonuna kadar tutulur.
  2) `prepare`   : cift icin giris degerlendirmesi baslarken sinyal adaylari puanlanir, puana gore (yuksek once) siralanir, karar
                   (`Verdict`) hazirlanir. Esik alti -> "ml1_esik_alti"; ayni olay penceresinde onayli giris var -> "ml1_ayni_olay";
                   ogrenme asamasi -> gecer ("ogrenme"); yalniz bir hata olursa "ml1_paket_yok" (fail-closed). Defter skip_reason'u CHECK kisiti nedeniyle mevcut `ml_filter` / `ml_no_model`
                   degerlerine eslenir; ML1 nedeni `veto_reason` ("gate:ml1_...") ve features'ta durur.
  3) `note_entry`: giris yapilan (cift, yon, tf) icin olay penceresi baslatilir (olay = features.events anahtari pair|side|tf, k mum).
Hicbir yontem yukari firlatmaz: hata = bu adimda ML1 adaylari atlanir (fail-closed, "ml1_paket_yok") ve sayac/CRIT log; motor durmaz.
Konfluans tamponu bellektedir; yeniden baslatmada defterdeki son kararlardan kurulur (defter yalniz KAYDEDILEN kararlari tutar:
pozisyon varken yok sayilan adaylar eksiktir) => yeniden baslatmadan sonra en cok k mum (<= 3 gun) konfluans eksik sayilabilir."""
from __future__ import annotations

import hashlib
import logging
import math
import os
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trader_core import arm_time as AT
from trader_ml.ml1 import features as F
from trader_ml.ml1 import groups as G
from trader_ml.ml1 import model as M
from trader_ml.ml1.model import design_matrix as _design_matrix      # test `M` yerine SimpleNamespace koyabilir: ayri takma ad
from trader_ml.ml1.model import feature_names as _feature_names

from .types import FILTERED_SKIPS

log = logging.getLogger("engine.ml1")

ESIK_ALTI, AYNI_OLAY, PAKET_YOK = "ml1_esik_alti", "ml1_ayni_olay", "ml1_paket_yok"
OGRENME = "ogrenme"                                            # ml1_neden degeri: ogrenme asamasi (paket yok; aday puansiz gecer)
LEDGER_NEDENI = {ESIK_ALTI: "ml_filter", AYNI_OLAY: "ml_filter", PAKET_YOK: "ml_no_model"}   # defter skip_reason CHECK kisiti (sema degismez)
K_BARS = F.K_BARS
TAMPON_OMRU = timedelta(days=K_BARS + 1)                      # en uzun konfluans penceresi: k x 1g; +1 gun pay
CRIT_ARALIGI = timedelta(hours=1)
_FILTRELENMIS = FILTERED_SKIPS                                # defterde aday olmayan (sinyal=False) satirlar
_ROOT = Path(__file__).resolve().parents[2]
KOS_PAKET_ALT = Path("ml1") / "ml1_package.json"


def kos_paket_yolu() -> Path:
    """Calisma zamani paketi: var/learner/models/ml1/ml1_package.json (m1 ile ayni kok: TRADER_ML_RUNTIME_DIR ya da depo/var)."""
    return Path(os.environ.get("TRADER_ML_RUNTIME_DIR") or (_ROOT / "var" / "learner" / "models")) / KOS_PAKET_ALT


def cekilis(tohum: int, anahtar: str) -> float:
    """Belirlenimli [0, 1) cekilis (D: yalniz sha256; `random`/saat YOK): `int(sha256(f"{tohum}|{anahtar}")[:16], 16) / 2**64`."""
    return int(hashlib.sha256(f"{int(tohum)}|{anahtar}".encode("utf-8")).hexdigest()[:16], 16) / 2 ** 64


def aday_anahtari(pair: str, arm_id: str, side: str, D) -> str:
    """Kararin kimligi `pair|arm_id|side|decision_ts` (defter `decision_id`'si kapi aninda henuz yoktur; bu anahtar onunla bire birdir)."""
    return f"{pair}|{arm_id}|{side}|{pd.Timestamp(D).isoformat()}"


@dataclass(frozen=True)
class Verdict:
    code: str | None                 # None = esigi gecti (ya da ogrenme asamasi: puansiz gecis); aksi halde ml1_esik_alti | ml1_ayni_olay | ml1_paket_yok
    score: float | None
    features: Mapping[str, Any]      # deftere yazilacak ml1_* alanlari (yalniz sonlu sayi/metin)

    @property
    def ledger_reason(self) -> str | None:
        return LEDGER_NEDENI.get(self.code) if self.code else None


class Ml1Gate:
    def __init__(self, cfg: Mapping[str, Any] | None = None) -> None:
        cfg = cfg or {}
        self._paths: tuple[Path, ...] = (Path(cfg["paket_yolu"]) if cfg.get("paket_yolu") else kos_paket_yolu(),)   # tek yol: tohum paket YOK
        self.counters: Counter = Counter()
        self._pkg: dict | None = None
        self._sig: tuple | None = None            # son bakilan dosyalarin (yol, mtime_ns, boyut) imzasi
        self._chk_d: datetime | None = None       # paket denetimi adim basina bir kez
        self._crit_at: datetime | None = None
        self._buf: dict[str, dict[tuple, dict]] = {}          # cift -> {(arm_id, decision_ts, side): aday}
        self._bars: dict[tuple[str, str], tuple] = {}         # (cift, tf) -> (trig, h4); yalniz adim boyunca
        self._bars_d: datetime | None = None
        self._verd: dict[tuple[str, str], Verdict] = {}
        self._verd_d: datetime | None = None
        self._son_giris: dict[tuple[str, str, str], datetime] = {}   # (cift, yon, tf) -> onayli son giris karar zamani
        self.gecersiz_paket: str | None = None                # dosya VAR ama gecersiz ise nedeni; yoksa/gecerliyse None (D2 / P3-11)
        self.kume_fn = None                                   # cift -> kume/varlik sinifi (motor baglar; yoksa baglam kaydinda kume None)
        self.exit_policy_fn = None                            # A04: setup -> ExitPolicy | None (motor ornegine ozel cikis politikasi)
        self._baglam_onb: dict[tuple, dict] = {}              # (cift, tf, D) -> ust dilim yonleri; yalniz adim boyunca
        self.risk_bant_izni: bool = False                     # olcum `kalibrasyon` karnesi tuttu mu (motor yazar); False = risk bantlari kapali, duz %1
        self.ogren = None                                     # Ml1Ogrenici (yalniz kagit + ogrenme.aktif); YALNIZ alinan adayin ozellik vektorunu saklar
        self.kesif_oran = 0.0                                 # D1 (28.11): yayin sonrasi esik alti adaylardan bu pay KESIF islemi olur (motor yalniz mode=paper'da kurar; kod varsayilani 0)
        self.kesif_maks_acik = 2
        self.kesif_tohum = 20261128
        self.tohum_yolu: Path | None = None                   # A6: tarihsel tohum golge model (motor kurar; `_paths`'e EKLENMEZ; yalniz puan kaydi, karari etkilemez)
        self._tohum_onb: tuple | None = None                  # (yol, mtime_ns, boyut) -> paket | None
        self._x: dict[tuple[str, str, str], tuple[Any, dict]] = {}   # (cift, arm_id, yon) -> (ozellik vektoru x, aday ozeti); yalniz adim boyunca

    # ------------------------------------------------------------------ paket
    def _paket(self, D: datetime) -> dict | None:
        """Adim basina bir kez: runtime paketi. mtime/boyut degisince yeniden yuklenir; gecerli paket yoksa None (= ogrenme asamasi)."""
        if self._chk_d == D:
            return self._pkg
        self._chk_d = D
        sig = []
        for p in self._paths:
            try:
                st = os.stat(p)
                sig.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((str(p), None, None))
        sig_t = tuple(sig)
        if sig_t == self._sig:
            return self._pkg
        self._sig = sig_t
        pkg = None
        bozuk: str | None = None
        for p, (_, mt, _sz) in zip(self._paths, sig_t):
            if mt is None:
                continue
            got, why = M.load_package(p)
            thr = None if got is None else got.get("threshold")
            if got is not None and (isinstance(thr, bool) or not isinstance(thr, (int, float)) or not math.isfinite(thr)):
                got, why = None, f"esik gecersiz: {thr!r}"
            if got is not None and list(got.get("feature_names") or []) != M.feature_names():
                got, why = None, "ozellik_adlari_uyumsuz"
            if got is not None:
                pkg = got
                log.info("ML1 paketi yuklendi: %s sha=%s esik=%s", p, str(got["sha256"])[:12], got["threshold"])
                break
            bozuk = bozuk or str(why)
            log.error("ML1 paketi gecersiz (%s): %s (ogrenici geri donus denetimi duzeltir)", p, why)
        self.gecersiz_paket = None if pkg is not None else bozuk
        if pkg is None:
            log.info("ML1: ogrenilmis paket yok (%s): ogrenme asamasi (adaylar suzulmeden gecer)", ", ".join(str(p) for p in self._paths))
        self._pkg = pkg
        return pkg

    def paket_kontrol(self, D: datetime) -> str | None:
        """Paket dosyasi VAR ama gecersizse nedeni, aksi halde None (motor: ogrenici yokken `ml1_paket_bozuk` engeli)."""
        self._paket(D)
        return self.gecersiz_paket

    # ------------------------------------------------------------------ kol degerlendirmesi: aday tamponu
    def observe(self, pair: str, D: datetime, tf: str, r, trig: pd.DataFrame, h4: pd.DataFrame) -> None:
        """Sinyali dogru kural kolu adayi (post_filter oncesi satir `r`). Asla firlatmaz."""
        try:
            setup, side = r["setup"], r["side"]
            grp = G.GRUPLAR.get(setup) if isinstance(setup, str) else None
            if grp is None or side not in ("long", "short"):
                return                                   # kural kolu degil (M1 vb.)
            if self._bars_d != D:
                self._bars.clear()
                self._bars_d = D
            self._bars[(pair, tf)] = (trig, h4)
            ts = pd.Timestamp(D)
            tgt = r["planned_target"]
            self._buf.setdefault(pair, {})[(f"{setup}@{tf}", ts, side)] = {
                "bar_ts": ts - AT.arm_tf_delta(tf), "decision_ts": ts, "pair": pair, "tf": tf, "arm_id": f"{setup}@{tf}", "setup": setup,
                "group": grp, "side": side, "entry_ref": float(r["planned_entry"]), "stop": float(r["planned_stop"]),
                "target": float("nan") if tgt is None else float(tgt), "stop_dist_atr": float(r["stop_dist_atr"])}
            self.counters["ml1_aday_tampon"] += 1
            self._prune(pair, D)                         # pozisyon acikken puanlama olmaz: tampon yine de sinirli kalsin
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            log.error("ML1 aday tamponu hatasi %s: %r", pair, e)

    def has_buffered(self, pair: str, D: datetime, row) -> bool:
        """Aday satiri bu adim icin ML1 tamponunda mevcut mu."""
        b = self._buf.get(pair)
        if not b or row is None:
            return False
        return (row.arm_id, pd.Timestamp(D), row.side) in b

    def observe_row(self, pair: str, D: datetime, tf: str, row, trig: pd.DataFrame, h4: pd.DataFrame) -> None:
        """SignalSource.observe yolundan gecmeden gelen uygun SignalRow adayini ML1 tamponuna ekler. Asla firlatmaz."""
        try:
            setup, side = row.setup, row.side
            grp = G.GRUPLAR.get(setup) if isinstance(setup, str) else None
            if grp is None or side not in ("long", "short"):
                return
            if self._bars_d != D:
                self._bars.clear()
                self._bars_d = D
            self._bars[(pair, tf)] = (trig, h4)
            ts = pd.Timestamp(D)
            aid = row.arm_id or f"{setup}@{tf}"
            tgt = row.planned_target
            sd = row.stop_dist_atr
            self._buf.setdefault(pair, {})[(aid, ts, side)] = {
                "bar_ts": ts - AT.arm_tf_delta(tf), "decision_ts": ts, "pair": pair, "tf": tf, "arm_id": aid, "setup": setup,
                "group": grp, "side": side, "entry_ref": float(row.planned_entry), "stop": float(row.planned_stop),
                "target": float("nan") if tgt is None else float(tgt),
                "stop_dist_atr": float("nan") if sd is None else float(sd),
            }
            self.counters["ml1_aday_tampon"] += 1
            self._prune(pair, D)
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            log.error("ML1 aday satir tamponu hatasi %s: %r", pair, e)

    def stop_guncelle(self, pair: str, D: datetime, arm_id: str, side: str, stop: float, stop_dist_atr: float | None) -> None:
        """27.11 stop tabani: tamponlanan adayin stopu/`stop_dist_atr`i SON (genisletilmis) degerle degistirilir ki ML1 nihai stopla puanlasin
        (ozellikler stop mesafesinden turetilir). Tamponda yoksa sessizce gecer (kural kolu degil / kapali). Asla firlatmaz."""
        try:
            b = self._buf.get(pair)
            k = (arm_id, pd.Timestamp(D), side)
            if not b or k not in b:
                return
            b[k]["stop"] = float(stop)
            if stop_dist_atr is not None and math.isfinite(stop_dist_atr):
                b[k]["stop_dist_atr"] = float(stop_dist_atr)
            self.counters["ml1_stop_guncel"] += 1
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            log.error("ML1 stop guncelleme hatasi %s: %r", pair, e)

    def end_step(self) -> None:
        """Karar adimi sonu: mum pencere referanslari ve adim kararlari birakilir; eski adaylar tampondan atilir."""
        self._bars.clear()
        self._bars_d = None
        self._verd.clear()
        self._verd_d = None
        self._x.clear()
        self._baglam_onb.clear()

    def _prune(self, pair: str, D: datetime) -> None:
        b = self._buf.get(pair)
        if not b:
            return
        lim = pd.Timestamp(D) - TAMPON_OMRU
        for k in [k for k in b if k[1] < lim]:
            del b[k]

    # ------------------------------------------------------------------ yeniden baslatma: defterden tampon
    def warm(self, ledger, now: datetime) -> int:
        """Defterdeki son kararlardan tampon ve olay penceresi kurar (yalniz KAYDEDILEN kararlar). Doner: eklenen aday sayisi. Firlatmaz."""
        n = 0
        try:
            recs = ledger.list_decisions(since_ts=now - TAMPON_OMRU, until_ts=now)
            for r in recs:
                grp = G.GRUPLAR.get(r.setup)
                if grp is None or r.skip_reason in _FILTRELENMIS:
                    continue
                ts = pd.Timestamp(r.bar_close_ts)
                aid = r.arm_id or f"{r.setup}@{r.trigger_tf}"
                self._buf.setdefault(r.pair, {})[(aid, ts, r.side)] = {
                    "bar_ts": ts - AT.arm_tf_delta(r.trigger_tf), "decision_ts": ts, "pair": r.pair, "tf": r.trigger_tf, "arm_id": aid,
                    "setup": r.setup, "group": grp, "side": r.side, "entry_ref": float("nan"), "stop": float("nan"),
                    "target": float("nan"), "stop_dist_atr": float("nan")}
                n += 1
                if r.final_action == "entered" and ("ml1_skor" in (r.features or {}) or "ml1_neden" in (r.features or {})):
                    k = (r.pair, r.side, r.trigger_tf)
                    if k not in self._son_giris or self._son_giris[k] < ts.to_pydatetime():
                        self._son_giris[k] = ts.to_pydatetime()
            log.info("ML1 tamponu defterden kuruldu: %d aday (%s oncesi eksik olabilir)", n, now.isoformat())
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            log.error("ML1 tamponu defterden kurulamadi (bos baslanir): %r", e)
        return n

    def seed(self, cands: pd.DataFrame) -> None:
        """Sicak tampon (test/arac): cevrimdisi aday tablosu satirlari (CAND_COLUMNS). Firlatmaz."""
        try:
            for r in cands.to_dict("records"):
                ts = pd.Timestamp(r["decision_ts"])
                self._buf.setdefault(r["pair"], {})[(r["arm_id"], ts, r["side"])] = {
                    k: r[k] for k in ("bar_ts", "pair", "tf", "arm_id", "setup", "group", "side", "entry_ref", "stop", "target", "stop_dist_atr")
                } | {"decision_ts": ts}
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            log.error("ML1 tampon tohumlama hatasi: %r", e)

    # ------------------------------------------------------------------ giris: puanlama / siralama
    @staticmethod
    def _uygun(c) -> bool:
        r = None if c is None else c.last
        return r is not None and bool(r.signal) and r.setup in G.GRUPLAR and r.side in ("long", "short") and bool(r.arm_id)

    def verdict(self, row) -> Verdict | None:
        """Bu adimda puanlanmis adayin karari (yoksa None: kural kolu degil / puanlanmadi)."""
        if self._verd_d is None or self._verd_d != row.bar_close_ts or not row.signal:
            return None
        return self._verd.get((row.pair, row.arm_id))

    def note_entry(self, pair: str, side: str, tf: str, D: datetime, arm_id: str | None = None) -> None:
        """Olay penceresi: giris yapilan (cift, yon, tf). Ogrenme kaydi BURADA DEGIL (`note_taken`): islem kimligi girisden sonra bilinir."""
        try:
            self._son_giris[(pair, side, tf)] = D
        except Exception:  # noqa: BLE001
            pass

    def _exit_mode_and_ts(self, setup: str | None) -> tuple[str | None, int | None]:
        if setup and self.exit_policy_fn is not None:
            pol = self.exit_policy_fn(setup)
            if pol is not None:
                mod = getattr(pol, "mode", None)
                return mod, (getattr(pol, "time_stop_bars", None) if mod == "target" else None)
        from . import position_manager as PM
        mod = PM.exit_mode_of(setup)
        return mod, (PM.time_stop_of(setup) if mod == "target" else None)

    def note_taken(self, pair: str, arm_id: str, side: str, D: datetime, decision_id: int, trade_id: int, trail_atr: float | None = None) -> None:
        """Gercekten acilan islem (motor `_enter`, pozisyon kaydi yazildiktan sonra): adayin ozellik vektoru ogreniciye, GERCEK islem
        kimligiyle (trade_id + decision_id) baglanarak verilir. Alinmayan aday ASLA saklanmaz. Hata karari etkilemez."""
        if self.ogren is None:
            return
        try:
            got = self._x.get((pair, arm_id, side))
            if got is None:
                self.counters["ml1_ogren_x_yok"] += 1
                return
            x, ozet = got
            v = self._verd.get((pair, arm_id))
            ek: dict = {"skor": None if v is None else v.score, "mod": None, "time_stop": None, "trail_atr": trail_atr}     # olcum kaydi (karar/x degismez)
            if v is not None and v.features.get("ml1_kesif"):
                ek["kesif"] = True                                                                                    # D1: keşif islemi (egitimde gercek satir; karnelerde ayri)
            try:
                ek["mod"], ek["time_stop"] = self._exit_mode_and_ts(ozet.get("setup"))
            except Exception:  # noqa: BLE001 - ek alanlar eksik kalirsa olcum _tamamla ile turetir
                pass
            self.ogren.islem_alindi({**ozet, **ek, "decision_ts": pd.Timestamp(D).isoformat(), "decision_id": int(decision_id),
                                     "trade_id": int(trade_id), "x": x})
        except Exception:  # noqa: BLE001 - ogrenme kaydi karari etkilemez
            self.counters["ml1_ogren_log_hata"] += 1

    def note_sanal(self, pair: str, D: datetime, cands: tuple, entered, trail_atr: float) -> None:
        """Golge ogrenme (27.11): bu adimda KAPIYA ULASIP (stop tabani gecmis, sinyal dogru, puanlanmis/ozellik vektoru hazir) ALINMAYAN adaylar
        ogreniciye verilir (olay basina bir sanal aday: ogrenici dedup eder); alinan aday varsa o olayin sanal adaylari iptal edilir. Asla firlatmaz."""
        if self.ogren is None or getattr(self.ogren, "sanal", None) is None:
            return
        try:
            from . import position_manager as PM
            if entered is not None:
                self.ogren.sanal_giris(pair, entered.side, entered.tf, D)
            out = []
            for c in cands:
                r = None if c is None else c.last
                if r is None or r is entered or not self._uygun(c):
                    continue
                got = self._x.get((r.pair, r.arm_id, r.side))
                if got is None:
                    continue
                x, oz = got
                v = self._verd.get((r.pair, r.arm_id))
                mod, ts_lim = self._exit_mode_and_ts(r.setup)
                if mod not in ("trail", "target") or not (oz["stop"] > 0) or not (oz["entry_ref"] > 0) or abs(oz["entry_ref"] - oz["stop"]) <= 0:
                    continue
                if mod == "trail" and not (isinstance(trail_atr, (int, float)) and math.isfinite(trail_atr) and trail_atr > 0):
                    continue
                out.append({**oz, "x": x, "skor": None if v is None else v.score, "mod": mod,
                            "time_stop": ts_lim if mod == "target" else None, "trail_atr": float(trail_atr)})
            self.ogren.sanal_adaylar(D, out)
        except Exception as e:  # noqa: BLE001 - golge ogrenme karari etkilemez
            self.counters["ml1_ogren_log_hata"] += 1
            log.error("ML1 sanal aday kaydi hatasi %s: %r", pair, e)

    def paket_durumu(self) -> tuple[bool, str | None]:
        """(kapinin yukledigi dosya imzasi etkin dosyayla guncel mi, kapinin etkin paket sha'si ya da None). Ogrenici geri donus denetimi icin."""
        p = self._paths[0]
        try:
            st = os.stat(p)
            cur = (str(p), st.st_mtime_ns, st.st_size)
        except OSError:
            cur = (str(p), None, None)
        guncel = self._sig is not None and self._sig[0] == cur
        return guncel, (None if self._pkg is None else str(self._pkg["sha256"]))

    def _crit(self, D: datetime, msg: str) -> None:
        if self._crit_at is None or D - self._crit_at >= CRIT_ARALIGI or D < self._crit_at:
            self._crit_at = D
            log.critical("%s", msg)

    def prepare(self, pair: str, D: datetime, cands: tuple) -> tuple:
        """Cift adaylarini puanlar ve ML1 puanina gore (yuksek once; yalniz kural kolu adaylarinin kendi yuvalari arasinda) siralar.
        Asla firlatmaz: hata olursa uygun adaylar fail-closed `ml1_paket_yok` alir ve sira degismez."""
        try:
            uygun = [i for i, c in enumerate(cands) if self._uygun(c)]
        except Exception:  # noqa: BLE001
            return cands
        if not uygun:
            return cands
        if self._verd_d != D:
            self._verd.clear()
            self._verd_d = D
        try:
            return self._prepare(pair, D, cands, uygun)
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_hata"] += 1
            self._crit(D, f"ML1 puanlama hatasi {pair}: {type(e).__name__}: {e}")
            log.error("ML1 puanlama hatasi %s", pair, exc_info=True)
            for i in uygun:
                self._koy(cands[i].last, Verdict(PAKET_YOK, None, {"ml1_neden": "hata"}))
            return cands

    def _koy(self, row, v: Verdict) -> None:
        self._verd[(row.pair, row.arm_id)] = v
        if v.features.get("ml1_kesif"):
            self.counters[ESIK_ALTI] += 1                       # kesif: puani esigin altinda (gecme orani izlemesinde esik alti sayilir)
            self.counters["ml1_kesif"] += 1
        else:
            self.counters[v.code or "ml1_gecti"] += 1

    def _tohum(self, D: datetime) -> dict | None:
        """A6: tarihsel tohum golge model (mtime/boyut onbellekli). `online.kaynak != "tarihsel_tohum"` ya da ozellik adlari kodla ayni degilse None. Firlatmaz."""
        yol = self.tohum_yolu
        if yol is None:
            return None
        try:
            st = os.stat(yol)
            imza = (str(yol), st.st_mtime_ns, st.st_size)
        except OSError:
            self._tohum_onb = None
            return None
        if self._tohum_onb is not None and self._tohum_onb[0] == imza:
            return self._tohum_onb[1]
        pkg, _ = M.load_package(yol)
        if pkg is not None and ((pkg.get("online") or {}).get("kaynak") != "tarihsel_tohum" or list(pkg.get("feature_names") or []) != _feature_names()):
            pkg = None
        self._tohum_onb = (imza, pkg)
        return pkg

    def _kesif_mi(self, pair: str, arm_id: str, side: str, D: datetime) -> bool:
        """D1: yayin sonrasi esik alti aday keşif mi (belirlenimli cekilis + acik kesif sayisi sinirli). Cagiran AYNI_OLAY adayini ve paket-yok durumunu eler."""
        if not (self.kesif_oran > 0) or self.ogren is None:
            return False
        acik = sum(1 for r in getattr(self.ogren, "bekleyen", {}).values() if r.get("kesif"))
        if acik >= self.kesif_maks_acik:
            return False
        return cekilis(self.kesif_tohum, "kesif|" + aday_anahtari(pair, arm_id, side, D)) < self.kesif_oran

    def _prepare(self, pair: str, D: datetime, cands: tuple, uygun: list[int]) -> tuple:
        pkg = self._paket(D)                                  # None = ogrenme asamasi (hata degil)
        self._prune(pair, D)
        b = self._buf.get(pair, {})
        buf = pd.DataFrame(list(b.values())).reset_index(drop=True)
        keys = {k: j for j, k in enumerate(b)}
        rows, sel = [], []
        for i in uygun:
            r = cands[i].last
            j = keys.get((r.arm_id, pd.Timestamp(D), r.side))
            if j is None:
                raise RuntimeError(f"aday tamponda yok: {r.arm_id}")
            rows.append(i)
            sel.append(j)
        conf = F.confluence(buf)
        cur = buf.iloc[sel]
        bf = F.bar_features(cur, self._lookup)
        full = pd.concat([cur, conf.loc[cur.index], bf], axis=1)
        if pkg is not None:
            pr = M.score(pkg, full)
            if not np.all(np.isfinite(pr)):
                raise ValueError("ML1 puani sonlu degil")
            thr = float(pkg["threshold"])
            sha = str(pkg["sha256"])[:12]
        else:
            pr, thr, sha = None, None, None
        pt = None
        if self.ogren is not None and self.tohum_yolu is not None:        # A6: yalniz puan kaydi; karar/Verdict/defter/siralama bu degeri OKUMAZ
            try:
                tp = self._tohum(D)
                if tp is not None:
                    pt = M.score(tp, full)
            except Exception:  # noqa: BLE001
                pt = None
                self.counters["ml1_tohum_hata"] += 1
        if self.ogren is not None:
            self._x_hazirla(full, cur, rows, cands, tohum=pt)  # ogrenme: yalniz ALINAN adayin x'i ogreniciye gider (note_taken)
        out = []
        for n, i in enumerate(rows):
            r = cands[i].last
            tf = r.tf or str(cur.iloc[n]["tf"])
            p = None if pr is None else float(pr[n])
            code = None
            kesif = False
            e = self._son_giris.get((pair, r.side, tf))
            ayni = e is not None and timedelta(0) <= D - e <= K_BARS * AT.arm_tf_delta(tf)
            if p is not None and p < thr:
                code = ESIK_ALTI
                if not ayni and self._kesif_mi(pair, r.arm_id, r.side, D):            # D1: yayin sonrasi kucuk bir esik alti pay GERCEK kagit islem olur
                    code, kesif = None, True
            elif ayni:
                code = AYNI_OLAY
            cr = conf.loc[cur.index[n]]
            feats = {"ml1_grup": str(cur.iloc[n]["group"]),
                     "ml1_conf_same_tf": int(cr["conf_same_tf"]), "ml1_conf_all_tf": int(cr["conf_all_tf"]),
                     "ml1_conf_groups": int(cr["conf_groups"]), "ml1_conf_opp": int(cr["conf_opp"])}
            if p is None:
                feats["ml1_neden"] = OGRENME                  # puan yok (ml1_skor anahtari YOK); panel/Telegram bu kayitlari ML1 ogrenme islemi sayar
                self.counters["ml1_ogrenme"] += 1
            else:
                feats.update({"ml1_skor": p, "ml1_esik": thr, "ml1_sha": sha})
                if kesif:
                    feats.update({"ml1_neden": "kesif", "ml1_kesif": True})
            self._koy(r, Verdict(code, p, feats))
            out.append((-(p if p is not None else 0.0), n, i))
        # puana gore (yuksek once; esitlikte mevcut sira) yalniz uygun adaylarin yuvalarinda yeniden diz; ogrenme asamasinda sira DEGISMEZ
        yeni = list(cands)
        for (_, _, src), slot in zip(sorted(out), rows):
            yeni[slot] = cands[src]
        return tuple(yeni)

    def _x_hazirla(self, full: pd.DataFrame, cur: pd.DataFrame, rows: list[int], cands: tuple, tohum=None) -> None:
        """Bu adimin uygun adaylarinin ham ozellik vektoru (bellekte, adim boyunca). Dosyaya YAZILMAZ; hata = sayac."""
        try:
            X = _design_matrix(full, _feature_names())
            for n, i in enumerate(rows):
                c = cur.iloc[n]
                r = cands[i].last
                tgt = c["target"]
                self._x[(r.pair, r.arm_id, r.side)] = (
                    [None if not np.isfinite(v) else float(v) for v in X[n]],
                    {"pair": c["pair"], "tf": c["tf"], "setup": c["setup"], "arm_id": c["arm_id"], "group": c["group"], "side": c["side"],
                     "entry_ref": float(c["entry_ref"]), "stop": float(c["stop"]),
                     "target": None if not np.isfinite(tgt) else float(tgt), "stop_dist_atr": float(c["stop_dist_atr"]),
                     "oz": int(F.OZELLIK_SURUM),                  # ozellik tanimi surumu (alan yoksa 1 sayilir)
                     "baglam": self._baglam(c["pair"], c["tf"], c["side"], c["decision_ts"]),   # YALNIZ kayit: x'e ve model girdilerine girmez
                     **({} if tohum is None or not np.isfinite(tohum[n]) else {"skor_tohum": float(tohum[n])})})
        except Exception as e:  # noqa: BLE001
            self.counters["ml1_ogren_log_hata"] += 1
            log.error("ML1 ogrenme ozellik vektoru hatasi: %r", e)

    # ------------------------------------------------------------------ ust dilim / kume baglami (YALNIZ kayit; karar ve model girdisi degil)
    # Her aday kendi diliminden BUYUK dilimlerin yonunu kaydeder: 1s -> 4s + 1g, 4s -> 1g, 1g -> 1w (hafta; gunlukten). Yon = sign(kapanis - EMA).
    UST_DILIMLER = {"1h": ("ust_4s_yon", "ust_1g_yon"), "4h": ("ust_1g_yon",), "1d": ("ust_1w_yon",)}

    @staticmethod
    def _yon(close: pd.Series, uzunluk: int) -> int | None:
        from trader_core import indicators as IND
        if len(close) < uzunluk:
            return None
        fark = float(close.iloc[-1]) - float(IND.ema(close, uzunluk).iloc[-1])
        return None if not math.isfinite(fark) else (1 if fark > 0 else (-1 if fark < 0 else 0))

    def _ust_yonler(self, pair: str, tf: str, D) -> dict:
        key = (pair, tf, pd.Timestamp(D))
        got = self._baglam_onb.get(key)
        if got is not None:
            return got
        from . import bars as B
        out: dict = {"ust_4s_yon": None, "ust_1g_yon": None, "ust_1w_yon": None}
        trig, h4 = self._bars.get((pair, tf), (None, None))
        t = pd.Timestamp(D)
        h4c = None if h4 is None else h4[h4.index + pd.Timedelta(hours=4) <= t]          # yalniz D'den once KAPANMIS mumlar
        if tf == "1h" and h4c is not None:
            out["ust_4s_yon"] = self._yon(h4c["close"], 50)
        d1 = None
        if tf == "1d" and trig is not None:
            d1 = trig[trig.index + pd.Timedelta(days=1) <= t]
        elif h4c is not None:
            d1 = B.aggregate_4h_to_1d(h4c)
            d1 = d1[d1.index + pd.Timedelta(days=1) <= t]
        if d1 is not None and tf in ("1h", "4h"):
            out["ust_1g_yon"] = self._yon(d1["close"], 20)
        if tf == "1d" and d1 is not None and len(d1):
            hafta = d1["close"].groupby(d1.index.tz_localize(None).to_period("W")).last()
            tam = [p for p in hafta.index if p.end_time <= t.tz_localize(None)]            # yalniz tamamlanmis haftalar
            out["ust_1w_yon"] = self._yon(hafta.loc[tam].reset_index(drop=True), 10)
        self._baglam_onb[key] = out
        return out

    def _baglam(self, pair: str, tf: str, side: str, D) -> dict | None:
        """{"kume", "ust_4s_yon", "ust_1g_yon", "ust_1w_yon", "yon_uyum_1g", "ust_uyum"} ya da hata olursa None (karar etkilenmez)."""
        try:
            kume = None
            if self.kume_fn is not None:
                kume = self.kume_fn(pair)
            y = self._ust_yonler(pair, tf, D)
            ss = 1 if side == "long" else -1
            gerekli = [y[k] for k in self.UST_DILIMLER.get(tf, ())]
            return {"kume": kume if kume is None else str(kume), **y,
                    "yon_uyum_1g": None if y["ust_1g_yon"] is None else bool(y["ust_1g_yon"] == ss),
                    "ust_uyum": None if (not gerekli or any(v is None for v in gerekli)) else bool(all(v == ss for v in gerekli))}
        except Exception:  # noqa: BLE001
            self.counters["ml1_ogren_log_hata"] += 1
            return None

    def _lookup(self, pair: str, tf: str):
        return self._bars.get((pair, tf))
