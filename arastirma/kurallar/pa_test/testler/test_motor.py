import numpy as np, pandas as pd
from pa_kitap import motor
from pa_kitap.ortak import bos_sinyal, gunluk, camarilla

def _df(rows):
    idx = pd.date_range("2024-01-01", periods=len(rows), freq="1h", tz="UTC")
    return pd.DataFrame(rows, columns=["o", "h", "l", "c"], index=idx)

def test_kapanis_giris_hedef():
    df = _df([(100, 101, 99, 100), (100, 111, 99, 105), (105, 106, 104, 105)])
    s = bos_sinyal(df); s.loc[df.index[0], ["long"]] = True
    s.loc[df.index[0], ["stop_long", "hedef_long"]] = [90, 110]
    eq, r, y, g, c = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1)
    assert len(r) == 1 and abs(r[0] - 0.10) < 1e-9 and c[0] == 1

def test_ayni_barda_stop_once():
    df = _df([(100, 100, 100, 100), (100, 111, 89, 100)])
    s = bos_sinyal(df); s.loc[df.index[0], "long"] = True
    s.loc[df.index[0], ["stop_long", "hedef_long"]] = [90, 110]
    eq, r, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1)
    assert abs(r[0] + 0.10) < 1e-9

def test_bosluk_acilista_stop():
    df = _df([(100, 100, 100, 100), (80, 85, 79, 82)])
    s = bos_sinyal(df); s.loc[df.index[0], "long"] = True; s.loc[df.index[0], "stop_long"] = 90
    eq, r, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1)
    assert abs(r[0] + 0.20) < 1e-9

def test_bekleyen_stop_emri_ve_sure():
    df = _df([(100, 100, 100, 100), (100, 101, 99, 100), (100, 106, 99, 105), (105, 105, 105, 105)])
    s = bos_sinyal(df); s.loc[df.index[0], ["long", "seviye_long"]] = [True, 105]
    eq, r, y, g, c = motor.kos(df, s, isinma=0, giris_tipi="stop", gecerlilik=1, maliyet=0.0, max_birim=1)
    assert len(r) == 0  # 1 bar gecerli, bar1 dolmadi -> iptal
    eq, r, y, g, c = motor.kos(df, s, isinma=0, giris_tipi="stop", gecerlilik=2, maliyet=0.0, max_birim=1)
    assert len(r) == 1 and g[0] == 2  # bar2'de 105'ten doldu, sonda kapandi
    assert abs(r[0]) < 1e-9

def test_ters_sinyal_kapatir_ve_ekleme_siniri():
    df = _df([(100, 100, 100, 100)] * 5 + [(100, 100, 100, 90)])
    s = bos_sinyal(df); s.loc[df.index[:4], "long"] = True; s.loc[df.index[5], "short"] = True
    eq, r, y, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=3)
    assert (y == 1).sum() == 3 and (y == -1).sum() == 1

def test_maliyet():
    df = _df([(100, 100, 100, 100), (100, 100, 100, 100)])
    s = bos_sinyal(df); s.loc[df.index[0], "long"] = True; s.loc[df.index[1], "cik_long"] = True
    eq, r, *_ = motor.kos(df, s, isinma=0, max_birim=1)
    assert abs(r[0] + 0.002) < 1e-12

def test_gunluk_onceki_utc_gun():
    idx = pd.date_range("2024-01-01", periods=48, freq="1h", tz="UTC")
    df = pd.DataFrame({"o": 1.0, "h": [10.0] * 24 + [20.0] * 24, "l": 1.0, "c": 5.0}, index=idx)
    p = gunluk(df)
    assert np.isnan(p.h.iloc[0]) and p.h.iloc[24] == 10.0 and p.h.iloc[47] == 10.0
    cm = camarilla(df); assert abs(cm.H4.iloc[30] - (5 + 9 * 1.1 / 2)) < 1e-9

def test_yanlis_taraf_stop_gecersiz():
    df = _df([(100, 100, 100, 100), (100, 101, 99, 100)])
    s = bos_sinyal(df); s.loc[df.index[0], ["long", "stop_long"]] = [True, 105]
    eq, r, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1)
    assert len(r) == 0
    s = bos_sinyal(df); s.loc[df.index[0], ["long", "seviye_long", "hedef_long"]] = [True, 100.5, 100.2]
    eq, r, *_ = motor.kos(df, s, isinma=0, giris_tipi="stop", maliyet=0.0, max_birim=1)
    assert len(r) == 0

def test_limit_dolum_barinda_hedef_sayilmaz():
    df = _df([(100, 100, 100, 100), (100, 112, 95, 96), (96, 97, 95, 96)])
    s = bos_sinyal(df); s.loc[df.index[0], ["long", "seviye_long", "stop_long", "hedef_long"]] = [True, 97, 90, 110]
    eq, r, y, g, c = motor.kos(df, s, giris_tipi="limit", isinma=0, maliyet=0.0, max_birim=1)
    assert len(r) == 1 and c[0] == 2  # hedef dolum barinda sayilmadi, sonda kapandi

def test_ters_dolumda_once_stop():
    df = _df([(100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 89, 95)])
    s = bos_sinyal(df); s.loc[df.index[0], ["long", "seviye_long", "stop_long"]] = [True, 100, 90]
    s.loc[df.index[1], ["short", "seviye_short"]] = [True, 95]
    eq, r, y, *_ = motor.kos(df, s, giris_tipi="limit", isinma=0, maliyet=0.0, max_birim=1)
    assert abs(r[0] + 0.10) < 1e-9


# ---- fonlama / stop kaymasi (TEST_PROTOKOL sec.1) ----
def _bar(n, ilk=(100, 100, 100, 100)):
    return _df([ilk] * n)

def test_fonlama_long():
    df = _bar(4); s = bos_sinyal(df); s.loc[df.index[0], "long"] = True
    fon = np.zeros(4); fon[2] = 0.0001
    mal = 0.001
    eq, r, *_ = motor.kos(df, s, isinma=0, maliyet=mal, max_birim=1, fon=fon)
    assert len(r) == 1 and abs(r[0] - (-2 * mal - 0.0001)) < 1e-12

def test_fonlama_short():
    df = _bar(4); s = bos_sinyal(df); s.loc[df.index[0], "short"] = True
    fon = np.zeros(4); fon[2] = 0.0001
    mal = 0.001
    eq, r, *_ = motor.kos(df, s, isinma=0, maliyet=mal, max_birim=1, fon=fon)
    assert len(r) == 1 and abs(r[0] - (-2 * mal + 0.0001)) < 1e-12

def test_stop_kayma_market_ve_stop_girisi():
    df = _df([(100, 100, 100, 100), (100, 100, 89, 95)])
    s = bos_sinyal(df); s.loc[df.index[0], "long"] = True; s.loc[df.index[0], "stop_long"] = 90
    _, r0, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1)
    _, r1, *_ = motor.kos(df, s, isinma=0, maliyet=0.0, max_birim=1, stop_kayma=0.001)
    assert abs((r0[0] - r1[0]) - 0.001) < 1e-12
    # stop emriyle giris + stop cikisi: 2*sk
    df2 = _df([(100, 100, 100, 100), (100, 106, 99, 105), (105, 105, 89, 90)])
    s2 = bos_sinyal(df2); s2.loc[df2.index[0], ["long", "seviye_long", "stop_long"]] = [True, 105, 95]
    _, q0, *_ = motor.kos(df2, s2, isinma=0, giris_tipi="stop", gecerlilik=2, maliyet=0.0, max_birim=1)
    _, q1, *_ = motor.kos(df2, s2, isinma=0, giris_tipi="stop", gecerlilik=2, maliyet=0.0, max_birim=1, stop_kayma=0.001)
    assert len(q0) == 1 and abs((q0[0] - q1[0]) - 0.002) < 1e-12
