# TEST_PROTOKOL — 10 robustness tests for the 233 book price-action strategies

Status: binding. Every number below is fixed. The implementer must not change, add or drop any threshold.
If something cannot be implemented as written, stop and report; do not improvise. If no strategy survives, report "no survivors"; thresholds are never loosened after seeing results.

`d1` = `/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/d1`
`VERI` = `/tmp/claude-0/-home-user/e7a4ca7f-2079-5069-8ada-ea4ed3c50c7b/scratchpad/veri`

---

## 0. Common definitions

### 0.1 Units
- **combo** = (kod, sembol, tf). 233 × 113 = 26,329 combos.
- **sinif** (asset class) = `kripto` (20 symbols, tf 15m/1h/4h/1d), `hisse` (7, tf 1h/4h/1d), `emtia` (4, tf 1h/4h/1d). Lists from `pa_kitap/veri.py`.
- **config** = (kod, tf, sinif). 233 × (4+3+3) = 2,330 configs. **All gates are decided at config level** (trades pooled over all symbols of the class). A config is never split into "good symbols only".
- A_sinif = number of symbols in the class: kripto 20, hisse 7, emtia 4.

### 0.2 Engine call
Exactly as in `kos_hepsi.py`: `sinyal(df.copy())` on the **full** dataframe from `veri.yukle(sembol, tf)`, then
`motor.kos(df, s, META.giris_tipi, gec(META, df), META.max_birim or 3, ...)`. Isinma = 250 bars. The backtest is always run once over the full period; periods (IS/OOS/regimes) are obtained by **assigning trades by entry-bar timestamp**, never by re-running on sliced data.

### 0.3 Periods
All timestamps UTC. `T_entry` = `df.index[entry_bar]`, `T_exit` = `df.index[exit_bar]`.

| data | combos | SPLIT |
|---|---|---|
| long history (from 2020) | all kripto tfs; hisse/emtia 1d | 2024-01-01 00:00 UTC |
| short history (from 2024) | hisse/emtia 1h and 4h | 2025-07-01 00:00 UTC |

- IS trade: `T_entry < SPLIT` and `T_exit < SPLIT`.
- OOS trade: `T_entry >= SPLIT`.
- Straddling trade (`T_entry < SPLIT <= T_exit`): excluded from both IS and OOS (count reported). Included in "FULL".
- FULL = all trades.
- Equity per period (per combo): `b` = index of last bar with timestamp < SPLIT. `net_IS = eq[b] − 1`; `net_OOS = eq[-1]/eq[b] − 1`; `net_FULL = eq[-1] − 1`. If `eq[b] <= 0`: net_IS = net_OOS = −1.

### 0.4 Pooled metrics (for a set of trades with returns r_i, already net of costs as returned by the engine)
- `n` = count; `ort` = mean(r); `top` = sum(r)
- `PF` = sum(r[r>0]) / |sum(r[r<0])|; if denominator = 0: PF = 99 when numerator > 0, else 0.
- "pooled over a config" = concatenate trades of all symbols of the class for that kod and tf.
- `genislik` (breadth) for a period = (number of symbols whose period net (0.3) > 0) / (number of symbols having ≥ 1 trade in that period).

### 0.5 Randomness
`SEED = 20261203`. Every random generator is
`np.random.default_rng([SEED, test_no, zlib.crc32(key.encode())])`, where `test_no` ∈ {2, 6} and `key` = `f"{kod}|{sembol}|{tf}"` (combo level) or `f"{kod}|{tf}|{sinif}"` (config level).

### 0.6 Outputs
All outputs in `d1/sonuc/test/`. CSV, UTF-8, one header row. Floats rounded to 4 decimals (returns as fractions, not %). Every test table has a boolean column `gecti` (pass) and a text column `neden` (semicolon-separated list of failed rule ids, empty if passed).

### 0.7 Trade storage
Run A (all combos) does **not** store trades; it stores aggregates only (section T1). Trades are stored only for configs that pass T1-IS selection, in `d1/sonuc/test/islem/{senaryo}/{kod}__{sembol}__{tf}.parquet` with columns
`ret` (float64), `yon` (int8), `gbar` (int64), `cbar` (int64), `t_giris` (datetime UTC), `t_cikis` (datetime UTC). Also store `eq` daily: `d1/sonuc/test/eq/{senaryo}/{kod}__{sembol}__{tf}.parquet` = last eq value of each UTC calendar day (index `gun`, column `eq`).
`senaryo` ∈ {`S0`, `S1`, `S2`} (see T4).

---

## 1. Engine change (required for T4; do this first)

File `d1/pa_kitap/motor.py`.

New parameters: `kos(..., stop_kayma=0.0, fon=None)`; `_kos(..., mal, sk, fon)` where `sk` is float and `fon` is a float64 array of length n (`np.zeros(n)` when `fon is None`).

Inside `_kos`:
1. New per-unit array `ek = np.zeros(maxb)` = accumulated extra cost of the unit, as a fraction of its entry notional.
2. **Whenever a unit k is opened** (all 3 places that set `aktif[k] = True`): `ek[k] = sk if tip == 1 else 0.0` (stop-entry orders get slippage `sk` on entry; market and limit entries get none).
3. **At the very top of the loop body for bar t** (before step 1):
   `for k in range(maxb): if aktif[k]: ek[k] += yon[k] * fon[t] * o[t] / gir[k]`
   (long pays positive funding, short receives; funding is charged on notional at the bar's open price, relative to entry notional).
4. **Every place a trade return `r` is computed** (5 places + end-of-data close): subtract `ek[k]`, i.e. `r = (...)/gir[k] − 2*mal − ek[k]`.
5. **Stop exits get an additional `− sk`**: (a) step 2 when the exit came from the `stp[k]` branch (not the `hdf[k]` branch); (b) step 1, closing an opposite unit, when `cpx` was set from `stp[k]` (the inner `if` fired). Target exits, signal exits, reversals at `fp`/`c[t]` and end-of-data closes get no `sk`.
6. Step 5 mark-to-market: `... / gir[k] − mal − ek[k]`.

**Funding array `fon`** (kripto only; hisse/emtia always zeros):
- Read `VERI/{SYM}_fonlama.parquet` (index `t` UTC, column `oran`).
- For each funding event τ: `j = np.searchsorted(df.index, τ, side="right") − 1`; if `j >= 0`: `fon[j] += oran`. (Event belongs to the bar with open time ≤ τ; events during data gaps go to the last bar before the gap. A unit open at the top of bar j pays it; a unit entered at the close of bar j−1 with τ exactly at that instant pays it — conservative.)
- Events before `df.index[0]` are dropped. If the file is missing or covers < 95 % of the 8-hour slots between the symbol's first bar and 2026-12-01: abort T4 for that symbol and report (do not substitute a constant).

**Regression gate before any test is run:** with `stop_kayma=0, fon=None` the full run must reproduce `d1/sonuc/detay_hepsi.csv` exactly (all 26,329 rows, columns islem, net_getiri_%, max_dd_%, long, short), and `d1/testler/test_motor.py` must pass. Add 3 unit tests: (i) one long held over exactly one funding event of +0.0001 with flat price → r = −2·mal − 0.0001; (ii) same for short → r = −2·mal + 0.0001; (iii) long stopped out with sk=0.001 → r reduced by exactly 0.001 vs sk=0 (0.002 if entry was a stop order).

---

## 2. Funnel (order and gates)

```
G0  eligibility                     2,330 configs  (from Run A)
T1  IS selection -> OOS confirm     HARD   Run A (aggregates), Run B (trades, IS-selected only)
T2  random-entry + BH               HARD   family = all T1-IS-selected configs
T4  cost stress + funding           HARD   survivors of T1 and T2; produces S1, S2 trades
T3  buy&hold + long/short           HARD part (T3-H) + SOFT part (T3-S)   on S2 trades
T8  concentration                   HARD   on S2 trades
T7  regimes                         SOFT   on S2 trades
T5  parameter sensitivity           HARD   on S2 scenario, only configs alive so far
T6  Monte Carlo drawdown            HARD   on S2 trades
T9  portfolio of survivors          go/no-go for paper
T10 paper-forward                   plan
```
A config failing a HARD gate is dropped and does not enter later tests. SOFT tests never drop a config; they set flags.

**Final shortlist** (`KISA_LISTE.csv`):
- **A list** = passes all HARD gates (T1, T2, T4, T3-H, T8, T5, T6) and both SOFT tests (T3-S, T7).
- **B list** = passes all HARD gates and fails exactly one SOFT test.
- Everything else: rejected.
- Ranking inside each list: OOS pooled PF under scenario S2, descending.
- Only the A list enters T9/T10. (Whether the B list may also be paper-traded is an owner decision; default: no.)

`HUNI.csv` (funnel table): columns `adim, giren, gecen, elenen` for each step, plus `HUNI_detay.csv` with one row per config: `kod, tf, sinif, G0, T1_IS, T1_OOS, T2, T4, T3H, T3S, T8, T7, T5, T6, liste, elendigi_adim`.

**Compute plan (4 CPUs):** Run A ≈ 10 min (one full run). Run B, T4 runs: only selected configs (≈ minutes). T2: vectorised numpy, chunked so that `R_chunk × n_trades ≤ 5e6`. T5: only configs alive after T7. Everything uses `Pool(4)` over (sembol, tf) like `kos_hepsi.py`.

---

## G0 — eligibility

Input: all 2,330 configs. A config is eligible iff: no symbol of the config raised an error in Run A, and pooled FULL n ≥ 1. Output in `T1_config.csv` (column `G0`).

---

## T1 — IS/OOS split, selection on IS only (HARD)

**Run A**: all 26,329 combos, scenario S0 (maliyet 0.0010, stop_kayma 0, fon None). Per combo and per period P ∈ {IS, OOS, FULL} store: `n, top, top_poz, top_neg, net, n_long, n_short, tutma_bar_top` (sum of `cbar − gbar`), plus `n_sarkan` (straddlers), `en_uzun_bar`, `bar` (len df), `max_birim`.
Output `T1_kombo.csv`: `kod, sembol, tf, sinif, split, bar, max_birim, n_sarkan, en_uzun_bar` + the 8 fields × 3 periods (suffix `_IS`, `_OOS`, `_FULL`).

**IS selection (uses IS numbers only; OOS columns must not be looked at)** — config is `T1_IS = True` iff all:
- I1: pooled n_IS ≥ 200 (kripto) / 70 (hisse) / 40 (emtia)
- I2: symbols with ≥ 1 IS trade ≥ 10 (kripto) / 4 (hisse) / 3 (emtia)
- I3: pooled PF_IS ≥ 1.15
- I4: pooled ort_IS > 0
- I5: genislik_IS ≥ 0.60
- I6: median over symbols (with ≥ 1 IS trade) of net_IS > 0

**OOS confirmation** — for `T1_IS = True` configs, `T1_OOS = True` iff all:
- O1: pooled n_OOS ≥ 100 (kripto) / 35 (hisse) / 20 (emtia)
- O2: pooled PF_OOS ≥ 1.05
- O3: pooled ort_OOS > 0
- O4: genislik_OOS ≥ 0.50
- O5: median over symbols of net_OOS > 0

T1 passed = `T1_IS and T1_OOS`.

**Run B**: re-run all combos of `T1_IS = True` configs under S0 and store trades + daily eq (0.7).

Output `T1_config.csv`: `kod, tf, sinif, G0, n_IS, PF_IS, ort_IS, genislik_IS, medyan_net_IS, sembol_IS, T1_IS, n_OOS, PF_OOS, ort_OOS, genislik_OOS, medyan_net_OOS, verim (= ort_OOS/ort_IS, informational), T1_OOS, gecti, neden`.

---

## T2 — random-entry benchmark + multiple-testing correction (HARD)

Input: **all configs with `T1_IS = True`** (not only OOS-confirmed; this is the test family). Data: OOS trades of scenario S0.

Procedure per combo (symbol s), with close array `c`, OOS bar index range `[b+1, n−1]`:
- For each real OOS trade i: `yon_i`, `h_i = max(1, cbar_i − gbar_i)`, `yil_i` = UTC calendar year of T_entry.
- Candidate entry bars for trade i: bars e with `e ≥ b+1`, year(df.index[e]) = yil_i, `e + h_i ≤ n−1`. If the candidate set is empty: use e = gbar_i (fixed).
- One random run: for every trade draw e_i uniformly from its candidate set (independent draws, with replacement across trades); `r*_i = yon_i · (c[e_i + h_i]/c[e_i] − 1) − 2·0.0010`.
- `R = 1000` runs per combo; rng per 0.5 with test_no = 2, combo key. (Candidate sets are contiguous index ranges → use `rng.integers(lo, hi+1)`.)

Config statistic: `ort_gercek` = pooled mean of real OOS returns. For run j (j = 1..1000): `ort*_j` = pooled mean of random returns of run j over all symbols (run j of each symbol combined).
`p = (1 + #{j : ort*_j ≥ ort_gercek}) / (1 + 1000)` (one-sided). Also `z = (ort_gercek − mean(ort*)) / std(ort*)`.

Multiple testing: **Benjamini–Hochberg** over the p-values of the whole family (m = number of `T1_IS = True` configs with pooled n_OOS ≥ 1; configs with n_OOS = 0 get p = 1 and are in the family). `q` = BH-adjusted p-value.

Pass: `q ≤ 0.10`.

Output `T2_config.csv`: `kod, tf, sinif, n_OOS, ort_gercek, ort_rastgele_ortalama, ort_rastgele_p95, z, p, q, aile_m, gecti, neden`.

---

## T4 — cost stress + funding (HARD)

Input: configs that passed T1 and T2.

Scenarios (full re-run of every combo of the input configs; store trades + daily eq):

| id | maliyet (per side) | stop_kayma | fon |
|---|---|---|---|
| S0 | 0.0010 | 0 | none (already done) |
| S1 "stres" | 0.0020 | 0 | none |
| S2 "gercekci" | 0.0010 | 0.0010 | funding array for kripto; zeros for hisse/emtia |

Pass iff all:
- C1: S1 pooled PF_FULL ≥ 1.00
- C2: S2 pooled PF_FULL ≥ 1.05
- C3: S2 pooled PF_OOS ≥ 1.00
- C4: S2 pooled ort_FULL > 0

Informational: `fon_top` = pooled sum of funding paid (sum of the funding part of `ek`, needs a separate S2b run with stop_kayma = 0, fon on; `fon_top = top(S0) − top(S2b)`), `kirilma_maliyeti` = per-side cost at which pooled FULL `top` = 0, computed as `0.0010 + top_S0 / (2·n_FULL)`.

**From here on, all tests use scenario S2 trades and S2 daily eq.**

Output `T4_config.csv`: `kod, tf, sinif, n_FULL, PF_S0, PF_S1, PF_S2, PF_S2_OOS, ort_S0, ort_S1, ort_S2, fon_top, kirilma_maliyeti, gecti, neden`.

---

## T3 — buy & hold comparison + long/short split (HARD part + SOFT part)

Input: configs that passed T4. Per combo, FULL period, bars `[250, n−1]`:
- Strategy: `eq_s = eq[250:]/eq[250]`; `CAGR_s`, `DD_s` = max drawdown (positive fraction), `MAR_s = CAGR_s / DD_s` (if DD_s = 0: MAR_s = 99 when CAGR_s > 0, else 0). Years = (index[-1] − index[250]).days / 365.25.
- Buy & hold: `eq_b = c[250:]/c[250]`, final value multiplied by `(1 − 2·0.0010)`; same CAGR/DD/MAR.
- `maruz` (exposure) = Σ_trades (cbar − gbar) / (max_birim · (n − 250)).
- `uzun_oran` = max(cbar − gbar) / n.

**T3-H (hard): not buy-and-hold-like.** Pass iff: median over symbols of `maruz` ≤ 0.90 AND median over symbols of `uzun_oran` ≤ 0.50.

**T3-S (soft): beats holding on risk-adjusted basis.** Pass iff (number of symbols with `MAR_s ≥ MAR_b`) / (symbols with ≥ 1 trade) ≥ 0.50.

Long/short split (informational, pooled FULL): `n_long, PF_long, ort_long, n_short, PF_short, ort_short`; flag `tek_yon = True` if a side holding ≥ 20 % of the trades has PF < 0.90.

Output `T3_kombo.csv`: `kod, sembol, tf, CAGR_s, DD_s, MAR_s, CAGR_b, DD_b, MAR_b, net_s, net_b, maruz, uzun_oran`.
Output `T3_config.csv`: `kod, tf, sinif, medyan_maruz, medyan_uzun_oran, T3H, oran_MAR_ustun, medyan_net_s, medyan_net_b, T3S, n_long, PF_long, ort_long, n_short, PF_short, ort_short, tek_yon, neden`.

---

## T8 — concentration (HARD)

Input: configs that passed T3-H. Pooled FULL S2 trades.

- K1 (top trades): remove the `k = ceil(0.01 · n)` trades with the highest `ret`. Pass K1 iff the remaining `top` > 0. (Also report `top` after removing top 5 % and the share of the 5 best trades in `top` — informational.)
- K2 (best symbol): `top_s` = sum of ret per symbol. Remove the symbol with the highest `top_s`. Pass K2 iff remaining pooled `top` > 0 AND remaining pooled PF ≥ 1.00.
- K3 (symbol share): `max(top_s) / Σ_s max(top_s, 0)` ≤ 0.50 (kripto, hisse) / 0.60 (emtia).
- K4 (calendar year): per-year `top_y` by T_entry year; `max(top_y) / Σ_y max(top_y, 0)` ≤ 0.60 (long-history combos) / 0.75 (short-history combos, i.e. hisse/emtia 1h, 4h).

Pass iff K1 and K2 and K3 and K4.

Output `T8_config.csv`: `kod, tf, sinif, n, top, top_eksi_%1, top_eksi_%5, pay_en_iyi_5, en_iyi_sembol, pay_en_iyi_sembol, top_eksi_en_iyi_sembol, PF_eksi_en_iyi_sembol, en_iyi_yil, pay_en_iyi_yil, gecti, neden`.

---

## T7 — regime split (SOFT)

Input: configs that passed T8. Pooled FULL S2 trades.

Regime per symbol per UTC day D, computed on **daily** bars of that symbol (kripto: 15m resampled to 1D via `veri.yukle(s, "1d")`; hisse/emtia: the 1d file), using only days ≤ D−1:
- `SMA50`, `SMA200` of daily close; `ATRP` = ATR14 (Wilder) / close; `MED` = rolling 250-day median of ATRP.
- Trend: `BOGA` if close > SMA200 and SMA50 > SMA200; `AYI` if close < SMA200 and SMA50 < SMA200; else `YATAY`.
- Volatility: `YUKSEK` if ATRP > MED; else `DUSUK`.
- All values taken from day D−1 (last completed daily bar before D; for hisse/emtia intraday bars: last daily bar with date < D). Days where SMA200 or MED is NaN: `TANIMSIZ` (trades excluded from T7, count reported).
- A trade gets the regime of the UTC date of T_entry.

Per regime (3 trend + 2 vol): pooled `n, PF, ort`. A regime is "qualified" if n ≥ 30.

Pass iff all:
- R1: no qualified trend regime has PF < 0.80
- R2: number of qualified trend regimes with ort > 0 ≥ 2 (if only one trend regime is qualified: R2 fails)
- R3: no qualified volatility regime has PF < 0.90

Output `T7_config.csv`: `kod, tf, sinif, n_tanimsiz`, then for each of BOGA, AYI, YATAY, YUKSEK, DUSUK: `n_x, PF_x, ort_x`, then `gecti, neden`.

---

## T5 — parameter sensitivity, no optimisation (HARD)

Input: configs that passed all HARD gates so far (T1, T2, T4, T3-H, T8). Distinct `kod` values among them are parameterised.

**How to parameterise (strategies hardcode numbers):**
1. For each such kod, copy `pa_kitap/stratejiler/pa_<x>.py` to `pa_kitap/stratejiler_p/pa_<x>.py` (originals are never edited).
2. Parameter list = (a) every key of the spec's `parametreler` whose value is a number (int/float; not bool, not string), plus (b) every `fable_ekleri` entry whose `deger` contains at least one number (use the first number; name it `fe<index>`).
3. For each parameter, locate the literal(s) inside `sinyal()` (and helper calls made from it) that implement it and replace them by `PARAM["<name>"]`; add a module-level `PARAM = {name: base_value, ...}`. If one parameter appears as several literals (e.g. `5` and `2*5`), all of them are tied to the same PARAM entry.
4. If a parameter cannot be located unambiguously (no literal, or the number is structural such as an array index, a bar offset `shift(1)` for "previous bar", the count of bars of a candlestick pattern, or the UTC-day definition): do **not** guess; write it to `T5_eslenmeyen.csv` (`kod, parametre, deger, sebep`) and exclude it.
5. **Verification gate:** the parameterised copy with base values must reproduce the original's trade list bit-identically (same `ret, yon, gbar, cbar`) on BTCUSDT 1h and 1d (kripto) or AAPL 1d / ALTIN 1d (hisse / emtia). If not, fix the copy; a kod that cannot be verified is reported and fails T5.

**Grid (one parameter at a time, all others at base):** multipliers 0.8, 0.9, 1.1, 1.2.
- float parameter: `v = base × m`.
- integer parameter: `v = round(base × m)`; if `v == base`, use `base − 1` (m = 0.9), `base + 1` (m = 1.1), `base − 2` (m = 0.8), `base + 2` (m = 1.2); floor at 1 (at 2 for any moving-average/ATR/RSI/lookback period). Drop duplicates and values equal to base.
- parameters that are probabilities/fractions must stay in (0, 1): clip to [0.01, 0.99].
- No joint variations, no search, and the base value is **never** replaced by a better variant.

Each variant: run all symbols of the config under scenario S2; compute pooled PF_FULL (`PF_v`). `PF_0` = base pooled PF_FULL (S2).

Pass iff all:
- P1: share of variants with `PF_v ≥ 1.00` ≥ 0.70
- P2: median(`PF_v`) ≥ 0.85 × `PF_0`
- P3: every variant with multiplier 0.9 or 1.1 has `PF_v ≥ 0.90`
- P4: at least one parameter was mapped. If the kod has no numeric parameter at all (list in step 2 empty): T5 = pass with flag `param_yok = True`. If the list was non-empty but nothing could be mapped: T5 = fail.

Output `T5_varyant.csv`: `kod, tf, sinif, parametre, taban, carpan, deger, n, PF_v, ort_v`.
Output `T5_config.csv`: `kod, tf, sinif, n_parametre, n_eslenmeyen, n_varyant, PF_0, pay_PF_ge_1, medyan_PF_v, min_PF_v_10, param_yok, gecti, neden`.

---

## T6 — Monte Carlo trade reshuffle / bootstrap for drawdown (HARD)

Input: configs that passed T5. S2 FULL trades.

Config trade stream: all symbols' trades sorted by `t_cikis` (ties: by sembol, then gbar). Contribution `x_i = ret_i / (max_birim × A_sinif)`. If the stream has more than 20,000 trades: aggregate into UTC exit-day buckets `x_d = Σ x_i` and use the day series instead (N = number of buckets). Equity path `E_k = Π_{i≤k} (1 + x_i)`; max drawdown `DD` = max over k of `1 − E_k / max_{j≤k} E_j`.

Two resampling schemes, `M = 5000` paths each, rng per 0.5 with test_no = 6, config key (scheme (a) drawn first, then (b), from the same generator):
- (a) permutation: random order without replacement.
- (b) circular block bootstrap with replacement: block length `L = ceil(N^(1/3))`, draw `ceil(N/L)` start positions uniformly from 0..N−1, concatenate blocks (wrapping around), truncate to N.

Metrics: `DD_gercek`; `DD95_a`, `DD95_b` = 95th percentile of path max drawdown; `DD95 = max(DD95_a, DD95_b)`; `DD50_b`; `P_zarar` = share of scheme-(b) paths with final equity < 1; `son_p05_b`, `son_p50_b` = 5th/50th percentile of final equity (b).

Pass iff: `DD95 ≤ 0.35` AND `P_zarar ≤ 0.10`.

Output `T6_config.csv`: `kod, tf, sinif, N, gunluk_kova (bool), L, DD_gercek, DD95_a, DD95_b, DD95, DD50_b, P_zarar, son_p05_b, son_p50_b, gecti, neden`.

---

## T9 — portfolio combination of survivors

Input: A list (section 2). If the A list has fewer than 2 configs: write the table for what exists and state "no portfolio"; a single A config can still go to T10 alone.

1. Daily return of a config: for each symbol, daily eq (S2) → `g_s,d = eq_d/eq_{d−1} − 1` (0 on days without a bar, e.g. weekends for hisse/emtia; NaN before the symbol's first day). Config daily return `G_d` = mean over symbols with non-NaN value. Calendar = every UTC day from 2020-01-01 to 2026-12-01.
2. De-duplication: sort configs by S2 pooled PF_OOS descending. Go down the list; accept a config iff its Pearson correlation of `G` (over common non-NaN days, FULL period) with every already accepted config is ≤ 0.70. Stop after 10 accepted configs.
3. Portfolio daily return `Π_d` = equal-weight mean of accepted configs' `G_d` available on day d (daily rebalanced, no leverage, weights 1/K).
4. Report for FULL and for OOS (days ≥ 2024-01-01): CAGR, annualised volatility (std × √365), Sharpe (mean/std × √365, zero risk-free), max DD, MAR, per-calendar-year return, worst month, mean pairwise correlation, K, and each config's own CAGR/DD/Sharpe.

Portfolio go/no-go for paper (all must hold, OOS period):
- F1: Sharpe_OOS ≥ 1.00
- F2: maxDD_OOS ≤ 0.25
- F3: every OOS calendar year (2024, 2025, 2026) return ≥ −0.05
- F4: mean pairwise correlation ≤ 0.50 (only if K ≥ 2)

Output `T9_portfoy.csv` (one row per period: `donem, K, CAGR, vol, sharpe, maxDD, MAR, en_kotu_ay, ort_korelasyon, y2020..y2026, gecti, neden`), `T9_uyeler.csv` (`kod, tf, sinif, PF_OOS_S2, kabul (bool), ret_sebebi, max_korelasyon, CAGR, maxDD, sharpe`), `T9_korelasyon.csv` (matrix), `T9_gunluk.parquet` (daily returns of members and portfolio).

---

## T10 — paper-forward plan (plan only; nothing to code in this phase except the logging schema)

**Who goes:** the configs accepted in T9 step 2 (max 10), only if T9 go/no-go passed. Each config is traded on **all** symbols of its class (kripto configs on the 20 Binance USDT-M perpetuals; hisse/emtia configs only if the paper bot has a live feed for them — otherwise they are listed as "beklemede" and not replaced by anything else). Strategy code and parameters are frozen at the commit used for T1–T9; any change restarts the clock.

**Sizing in paper:** each config gets 1/K of paper capital; inside a config each symbol gets 1/A_sinif; each unit = 1/max_birim of that slice (same as the engine). No leverage beyond 1×.

**What to log (one row per event, append-only):**
- signal: `ts_bar_kapanis, kod, sembol, tf, yon, giris_tipi, seviye, stop, hedef, sinyal_fiyati (close)`
- fill: `ts_dolum, dolum_fiyati, birim_no, nominal, komisyon`
- exit: `ts_cikis, cikis_fiyati, cikis_sebebi (stop|hedef|sinyal|ters), komisyon, fonlama_toplam, net_getiri`
- daily: `gun, config, ozkaynak, acik_pozisyon_sayisi`, portfolio equity
- shadow backtest (run once per day on fresh data with scenario S2 settings over the paper period): for each paper trade the matching backtest trade (`same kod, sembol, tf, yon, entry bar`), `bt_giris, bt_cikis, bt_getiri`, and `kayma_giris = yon·(dolum − bt_giris)/bt_giris`, `kayma_cikis` likewise.
- missed/extra trades: paper trades with no backtest match and backtest trades with no paper match.

**Duration:** minimum 90 calendar days AND ≥ 100 closed trades portfolio-wide. Hard maximum 180 days: at day 180 judge with what exists. A config is judged individually only once it has ≥ 30 closed trades.

**Success criteria at the end (all must hold):**
- L1 execution fidelity: matched trades / max(paper trades, backtest trades) ≥ 0.90
- L2 costs: mean total realised cost per side (commission + |adverse slippage vs backtest price|) ≤ 0.0015
- L3 result: portfolio paper net return ≥ 0 AND paper pooled PF ≥ 1.00
- L4 consistency: portfolio paper final equity ≥ 5th percentile of a T6-(b)-style bootstrap of the S2 OOS trades of the member configs, sized to the same number of trades as the paper period (M = 5000, same seed rule, test_no = 6, key = "PORTFOY")
- L5 drawdown: portfolio paper max DD ≤ 0.15

**Kill switches during the run (immediate stop, no waiting for the end):**
- portfolio paper drawdown > 0.20 → stop everything
- a config with ≥ 30 closed trades whose cumulative paper return is below the 1st percentile of its own bootstrap for that trade count → stop that config only (its capital stays idle; no re-weighting)
- L1 matched ratio < 0.70 after the first 50 trades → stop and fix the bot (clock restarts)

**After the paper period:** L1–L5 all pass → candidate for real money (separate owner decision; not part of this protocol). Any fail → no real money; results reported as-is.

---

## Final report

`RAPOR.md` in `d1/sonuc/test/`: the funnel table (HUNI.csv), the A and B lists with all test columns, the list of configs dropped at each step with the failed rule ids, `T5_eslenmeyen.csv` summary, funding coverage per symbol, and the T9 portfolio table. No narrative conclusions beyond the pass/fail rules above.
