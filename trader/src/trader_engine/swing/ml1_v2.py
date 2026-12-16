"""Faz 2/3 — ML1 v2 R-Ağırlıklı & Kuyruk-Riski Duyarlı Eğitim ve Gölge Tanı Katmanı.

Tasarım İlkeleri:
- Saf Python stdlib (numpy/scikit-learn gerektirmez), VM ortamında doğrudan çalışır.
- Üretilen model JSON şeması faz_h_paper_runner.score_features_from_model ile %100 uyumludur.
- observation_only=True bayrağıyla sinyalleri körü körüne veto etmez; canlı paper'da skorlayıp
  gerçek OOS katkısını kanıtlayana kadar gözlem modunda kalır.
- Kuyruk riski koruması: net_r <= -1.5R büyük kayıplara 2.0x örnek ağırlığı verir; gürültülü
  +0.01R başa-baş işlemler yerine anlamlı pozitif R (> +0.25R) hedefler.
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from .features import FEATURE_IDS_R21
from .indicators import is_finite_num

UTC = timezone.utc

NUMERIC_FEATURE_IDS_V2: tuple[str, ...] = tuple(
    fid for fid in FEATURE_IDS_R21 if fid != "F12"
)


def _to_float(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    try:
        f = float(str(v).strip())
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def _sigmoid(z: float) -> float:
    zc = max(-35.0, min(35.0, z))
    return 1.0 / (1.0 + math.exp(-zc))


def _mann_whitney_auc(scores: Sequence[float], labels: Sequence[float]) -> float | None:
    pairs = sorted(zip(scores, labels), key=lambda x: x[0])
    n1 = sum(1 for _, y in pairs if y > 0.5)
    n0 = len(pairs) - n1
    if n1 == 0 or n0 == 0:
        return None
    # Ortalama sıra (tie-safe)
    ranks = [0.0] * len(pairs)
    i = 0
    while i < len(pairs):
        j = i + 1
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            ranks[k] = avg_rank
        i = j
    sum_pos_ranks = sum(r for r, (_, y) in zip(ranks, pairs) if y > 0.5)
    return (sum_pos_ranks - n1 * (n1 + 1) / 2.0) / float(n1 * n0)


def _median(vals: Sequence[float]) -> float:
    s = sorted(vals)
    m = len(s)
    mid = m // 2
    return s[mid] if m % 2 == 1 else 0.5 * (s[mid - 1] + s[mid])


def _fit_l2_logistic_stdlib(
    X: Sequence[Sequence[float]],
    y: Sequence[float],
    w: Sequence[float],
    *,
    l2_lambda: float = 15.0,
    max_iter: int = 250,
    lr: float = 0.25,
) -> tuple[float, list[float]]:
    """Deterministik L2 lojistik regresyon (kesişim cezasız, geri izlemeli adım)."""
    n = len(X)
    d = len(X[0]) if n > 0 else 0
    w_sum = max(sum(w), 1e-12)
    wn = [wi / w_sum for wi in w]

    # Dengeli başlangıç kesişimi
    p_base = max(1e-4, min(1.0 - 1e-4, sum(wi * yi for wi, yi in zip(wn, y))))
    b = math.log(p_base / (1.0 - p_base))
    coef = [0.0] * d
    reg = float(l2_lambda) / max(float(n), 1.0)

    def _loss(bias: float, weights: Sequence[float]) -> float:
        tot = 0.0
        for row, yi, wi in zip(X, y, wn):
            z = bias + sum(wj * xj for wj, xj in zip(weights, row))
            zc = max(-35.0, min(35.0, z))
            # log(1 + exp(z)) - y*z
            if zc >= 0:
                ll = zc + math.log1p(math.exp(-zc)) - yi * zc
            else:
                ll = math.log1p(math.exp(zc)) - yi * zc
            tot += wi * ll
        tot += 0.5 * reg * sum(wj * wj for wj in weights)
        return tot

    cur_loss = _loss(b, coef)
    step = lr
    for _ in range(max_iter):
        gb = 0.0
        gc = [0.0] * d
        for row, yi, wi in zip(X, y, wn):
            z = b + sum(wj * xj for wj, xj in zip(coef, row))
            err = (_sigmoid(z) - yi) * wi
            gb += err
            for j in range(d):
                gc[j] += err * row[j]
        for j in range(d):
            gc[j] += reg * coef[j]

        grad_norm = math.sqrt(gb * gb + sum(g * g for g in gc))
        if grad_norm < 1e-6:
            break

        # Backtracking line search
        improved = False
        s_try = step
        for _bt in range(12):
            b_new = b - s_try * gb
            c_new = [coef[j] - s_try * gc[j] for j in range(d)]
            new_loss = _loss(b_new, c_new)
            if new_loss <= cur_loss - 1e-10:
                b, coef, cur_loss = b_new, c_new, new_loss
                step = min(1.5, s_try * 1.15)
                improved = True
                break
            s_try *= 0.5
        if not improved:
            break

    return b, coef


def train_ml1_v2_model(
    rows: Sequence[Mapping[str, Any]],
    *,
    feature_ids: Sequence[str] = NUMERIC_FEATURE_IDS_V2,
    l2_lambda: float = 15.0,
    min_train_rows: int = 60,
    min_oos_rows: int = 20,
    oos_fraction: float = 0.30,
    positive_r_threshold: float = 0.25,
    tail_loss_r: float = -1.5,
    tail_loss_weight: float = 2.0,
    exclude_strategies: set[str] | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Kapanmış paper işlemlerinden R-ağırlıklı ve kuyruk-riski duyarlı ML1 v2 modeli eğitir."""
    excluded = {s.upper() for s in (exclude_strategies or set())}
    clean: list[dict[str, Any]] = []
    for r in rows:
        sid = str(r.get("short_strategy_id") or "").upper()
        if sid and sid in excluded:
            continue
        net_r = _to_float(r.get("net_r"))
        if net_r is None:
            continue
        feats = r.get("features")
        if isinstance(feats, str):
            try:
                feats = json.loads(feats)
            except ValueError:
                feats = None
        if not isinstance(feats, Mapping):
            continue
        ts_str = str(r.get("decision_ts") or "")
        clean.append({"ts": ts_str, "net_r": net_r, "features": feats, "sid": sid})

    clean.sort(key=lambda x: x["ts"])
    n_total = len(clean)
    n_oos = max(min_oos_rows, int(round(n_total * oos_fraction)))
    n_train = n_total - n_oos
    ts_now = (now_utc or datetime.now(UTC)).astimezone(UTC).isoformat()

    if n_total < (min_train_rows + min_oos_rows) or n_train < min_train_rows:
        return {
            "schema": "ml1_v2/1",
            "trained": False,
            "observation_only": True,
            "reason": f"yetersiz_veri:{n_total}<{min_train_rows + min_oos_rows}",
            "created_at": ts_now,
            "v2_meta": {"n_total": n_total, "publishable": False},
        }

    train_rows = clean[:n_train]
    oos_rows = clean[n_train:]

    y_train = [1.0 if r["net_r"] > positive_r_threshold else 0.0 for r in train_rows]
    y_oos = [1.0 if r["net_r"] > positive_r_threshold else 0.0 for r in oos_rows]
    if len(set(y_train)) < 2:
        return {
            "schema": "ml1_v2/1",
            "trained": False,
            "observation_only": True,
            "reason": "egitim_tek_sinif",
            "created_at": ts_now,
            "v2_meta": {"n_total": n_total, "n_train": n_train, "publishable": False},
        }

    # Eğitim kümesinde yalnızca en az 2 farklı değer taşıyan özellikleri seç (sızıntısız)
    standardizer: dict[str, dict[str, float]] = {}
    feature_columns: list[str] = []
    for fid in feature_ids:
        vals = [_to_float(r["features"].get(fid)) for r in train_rows]
        finite_vals = [v for v in vals if v is not None]
        if len(finite_vals) < max(10, int(0.10 * n_train)):
            continue
        mean_v = sum(finite_vals) / len(finite_vals)
        var_v = sum((v - mean_v) ** 2 for v in finite_vals) / len(finite_vals)
        std_v = math.sqrt(var_v)
        if std_v < 1e-12:
            continue
        med_v = _median(finite_vals)
        standardizer[fid] = {
            "median": round(med_v, 8),
            "mean": round(mean_v, 8),
            "scale": round(std_v, 8),
        }
        feature_columns.append(fid)
        miss_cnt = n_train - len(finite_vals)
        if 0 < miss_cnt < n_train:
            feature_columns.append(f"{fid}__is_missing")

    if not feature_columns:
        return {
            "schema": "ml1_v2/1",
            "trained": False,
            "observation_only": True,
            "reason": "gecerli_ozellik_yok",
            "created_at": ts_now,
            "v2_meta": {"n_total": n_total, "publishable": False},
        }

    def _encode(row_list: Sequence[Mapping[str, Any]]) -> list[list[float]]:
        mat: list[list[float]] = []
        for r in row_list:
            fm = r["features"]
            vec: list[float] = []
            for col in feature_columns:
                if col.endswith("__is_missing"):
                    base = col[: -len("__is_missing")]
                    vec.append(1.0 if _to_float(fm.get(base)) is None else 0.0)
                else:
                    st = standardizer[col]
                    fv = _to_float(fm.get(col))
                    used = st["median"] if fv is None else fv
                    z = (used - st["mean"]) / max(st["scale"], 1e-12)
                    vec.append(max(-5.0, min(5.0, z)))
            mat.append(vec)
        return mat

    X_train = _encode(train_rows)
    X_oos = _encode(oos_rows)

    # R-ağırlıklı + kuyruk-riski cezalı örnek ağırlıkları
    w_train: list[float] = []
    for r in train_rows:
        nr = r["net_r"]
        w_i = 1.0 + min(abs(nr), 4.0)
        if nr <= tail_loss_r:
            w_i *= tail_loss_weight
        w_train.append(w_i)

    intercept, coef = _fit_l2_logistic_stdlib(X_train, y_train, w_train, l2_lambda=l2_lambda)

    # OOS doğrulama
    oos_scores = [_sigmoid(intercept + sum(wj * xj for wj, xj in zip(coef, row))) for row in X_oos]
    oos_auc = _mann_whitney_auc(oos_scores, y_oos)
    hi_r = [r["net_r"] for r, s in zip(oos_rows, oos_scores) if s >= 0.50]
    lo_r = [r["net_r"] for r, s in zip(oos_rows, oos_scores) if s < 0.50]
    hi_mean = (sum(hi_r) / len(hi_r)) if hi_r else None
    lo_mean = (sum(lo_r) / len(lo_r)) if lo_r else None
    hi_tail = (sum(1 for v in hi_r if v <= tail_loss_r) / len(hi_r)) if hi_r else None
    lo_tail = (sum(1 for v in lo_r if v <= tail_loss_r) / len(lo_r)) if lo_r else None

    publishable = bool(
        oos_auc is not None
        and oos_auc >= 0.55
        and hi_mean is not None
        and lo_mean is not None
        and hi_mean > lo_mean
    )

    return {
        "schema": "ml1_v2/1",
        "trained": True,
        "observation_only": True,
        "created_at": ts_now,
        "threshold": 0.50,
        "intercept": round(intercept, 8),
        "feature_columns": feature_columns,
        "weights": [round(w_j, 8) for w_j in coef],
        "standardizer": standardizer,
        "v2_meta": {
            "n_total": n_total,
            "n_train": n_train,
            "n_oos": n_oos,
            "positive_r_threshold": positive_r_threshold,
            "tail_loss_r": tail_loss_r,
            "tail_loss_weight": tail_loss_weight,
            "active_feature_count": len(standardizer),
            "oos_auc": round(oos_auc, 4) if oos_auc is not None else None,
            "oos_high_count": len(hi_r),
            "oos_low_count": len(lo_r),
            "oos_high_mean_r": round(hi_mean, 4) if hi_mean is not None else None,
            "oos_low_mean_r": round(lo_mean, 4) if lo_mean is not None else None,
            "oos_tail_rate_high": round(hi_tail, 4) if hi_tail is not None else None,
            "oos_tail_rate_low": round(lo_tail, 4) if lo_tail is not None else None,
            "publishable": publishable,
        },
    }


def compute_shadow_diagnostics(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Kapanan gölge işlemlerden ML1 dilim ayrımı, BIST-USD reel R, %1 trim ve F23 rejim özetini hesaplar."""
    closed = [r for r in rows if str(r.get("status") or "") == "closed"]

    # 1. ML1 yüksek (>=0.50) vs düşük (<0.50) skor ayrımı ve kuyruk kaybı
    scored_closed = [
        (float(r["ml1_skor"]), float(r.get("net_r") or 0.0))
        for r in closed
        if is_finite_num(r.get("ml1_skor"))
    ]
    hi_ml = [nr for sc, nr in scored_closed if sc >= 0.50]
    lo_ml = [nr for sc, nr in scored_closed if sc < 0.50]
    tail_cnt = sum(1 for _, nr in scored_closed if nr <= -1.5)
    ml1_diag = {
        "scored_closed": len(scored_closed),
        "high_n": len(hi_ml),
        "low_n": len(lo_ml),
        "high_mean_r": round(sum(hi_ml) / len(hi_ml), 4) if hi_ml else None,
        "low_mean_r": round(sum(lo_ml) / len(lo_ml), 4) if lo_ml else None,
        "tail_loss_rate": round(tail_cnt / len(scored_closed), 4) if scored_closed else None,
    }

    # 2. BIST-USD reel performans
    bist_closed = [r for r in closed if str(r.get("market") or "").lower() == "bist"]
    bist_usd_r = [float(r["net_r_usd"]) for r in bist_closed if is_finite_num(r.get("net_r_usd"))]
    bist_try_r = [float(r["net_r_try"]) for r in bist_closed if is_finite_num(r.get("net_r_try"))]
    bist_pnl_usd = [float(r["pnl_usd"]) for r in bist_closed if is_finite_num(r.get("pnl_usd"))]
    bist_diag = {
        "closed_n": len(bist_closed),
        "usd_n": len(bist_usd_r),
        "total_net_r_usd": round(sum(bist_usd_r), 4) if bist_usd_r else None,
        "mean_net_r_usd": round(sum(bist_usd_r) / len(bist_usd_r), 4) if bist_usd_r else None,
        "total_pnl_usd": round(sum(bist_pnl_usd), 2) if bist_pnl_usd else None,
        "total_net_r_try": round(sum(bist_try_r), 4) if bist_try_r else None,
    }

    # 3. %1 Trim sağlamlığı (en şanslı %1 çıkarılınca kalan net R)
    all_r = sorted(float(r.get("net_r") or 0.0) for r in closed)
    trim_r: float | None = None
    if len(all_r) >= 10:
        drop_k = max(1, int(math.ceil(0.01 * len(all_r))))
        trimmed = all_r[:-drop_k]
        trim_r = round(sum(trimmed), 4)

    # 4. F23 Rejim uyumu (aligned > 0 vs counter <= 0)
    aligned_r: list[float] = []
    counter_r: list[float] = []
    for r in closed:
        fj = r.get("features_json")
        if isinstance(fj, str):
            try:
                fj = json.loads(fj)
            except ValueError:
                fj = None
        if not isinstance(fj, Mapping):
            continue
        f23 = _to_float(fj.get("F23"))
        if f23 is None:
            continue
        nr = float(r.get("net_r") or 0.0)
        if f23 > 0.0:
            aligned_r.append(nr)
        else:
            counter_r.append(nr)

    regime_diag = {
        "closed_n": len(closed),
        "trim_1pct_total_r": trim_r,
        "aligned_n": len(aligned_r),
        "aligned_mean_r": round(sum(aligned_r) / len(aligned_r), 4) if aligned_r else None,
        "counter_n": len(counter_r),
        "counter_mean_r": round(sum(counter_r) / len(counter_r), 4) if counter_r else None,
    }

    return {"ml1": ml1_diag, "bist_usd": bist_diag, "tail_and_regime": regime_diag}
