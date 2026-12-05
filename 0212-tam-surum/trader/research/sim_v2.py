"""sim_v2: cikis_olcum/sim.py'nin DUZELTILMIS kopyasi (orijinal dosyalara dokunulmadi).

sim.py'ye gore eklenenler (sim_dogrulama/rapor.md'deki 3 yapisal eksik + TradFi maliyeti):
 1. KURAL CIKISI (EXIT_RULE): hedef-kipi kollarda (IN1 ailesi) motorun position_manager.evaluate_exit mantigi: hedef kontrolunden
    sonra, zaman stopundan once; kural kapanista dogruysa sonraki mum acilisinda piyasadan cikis (neden `other`). Kural dizisi motorun
    kendi fonksiyonundan: trader_ml.ml1.scan.rule_exit_close_ms (EXIT_RULE fn).
 2. STOP TABANI (27.11): her aday motorun trader_engine.stop_tabani.uygula'sindan (ayni cfg, ayni c_rt, ayni rr_min/max_atr)
    gecer; elenen aday (stop_width | rr_below_min) HIC girilmez ve pozisyon kilitlemez, genisletilen adayin stopu yenilenir.
 3. R BIRIMI: 1R = |planlanan giris - stop| + 0.001 x (planlanan giris + stop)  (= risk.loss_at_stop / qty; ledger planned_risk/qty).
    Planlanan giris = sinyal mumu kapanisi (entry_ref). PnL ayni birimle bolunur. BE/kismi/iz-stop tetikleri motorda oldugu gibi
    dolum-stop mesafesi (|entry_price - initial_stop|) ile kalir.
 4. TradFi cost_overrides: seans etiketine (open/closed/weekend) gore giris/cikis/stop kaymasi (config/engine.paper.json).
Kalan: ML1 kapisi, risk/kume limitleri, 15 dk adimi, funding, mark-fiyat tetigi yok."""
from __future__ import annotations
import sys,math,dataclasses
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent.parent
for _p in (ROOT/"src",ROOT/"research"):
    if str(_p) not in sys.path:sys.path.insert(0,str(_p))
import arm_harness as H
from trader_core import regime as R, signals as S, exit_modes as XM, arm_time as AT
from trader_engine.bars import STARTUP_BARS_ARM, aggregate_4h_to_1d
from trader_engine.config import load_cli_config, build_paper_risk_config
from trader_engine.holdout import check_holdout
from trader_engine.strategies.arms import find_arm, time_stop_of, exit_rule_of
from trader_engine import stop_tabani as ST
from trader_engine import arm_guard as AG

# Ice aktarmada HICBIR global degistirilmez (arm_harness.CUT/GRID_START dahil); kesim/izgara baslangici parametredir.
DEFAULT_CUT=pd.Timestamp("2026-12-30",tz="UTC")           # veri kesimi: bu andan once (hepsi)
DEFAULT_GRID_START=pd.Timestamp("2023-10-01",tz="UTC")
CONFIG_DIR=ROOT/"config"
EPS=1e-9
BE_TR=XM.BE_TRIGGER_R;BE_OFF=XM.BE_OFFSET_BPS/1e4;PT_TR=XM.PT_TRIGGER_R;PT_FR=XM.PT_FRAC
CAP=500                          # hedef-kipi/kapsiz varyantlarda azami tutma (bar)
TAGS=("open","closed","weekend")
PARAMS=S.SignalParams.from_mapping(H.BASE_PARAMS)

class SimCfg:
    """Motor yapilandirmasindan (config/engine.paper.json + engine.base/learner) okunan maliyet ve kural sabitleri.
    fee: cost.taker_fee; costrate: risk.fee_rate+risk.slippage_rate (loss_at_stop); base_slip: cost.slip_*_bps (giris,cikis,stop)."""
    def __init__(self,config_dir=None,env="paper"):
        self.config_dir=Path(config_dir) if config_dir else CONFIG_DIR
        e=load_cli_config(self.config_dir,"learner",env);self.engine=e
        self.risk=build_paper_risk_config(e.target_trade_risk,e.risk,e.mode)
        self.cost=e.cost;self.ov=dict(e.cost_overrides);self.stcfg=dict(e.stop_tabani);self.clusters=dict(e.clusters)
        self.arms=tuple(e.arms);self.pairs=tuple(e.pairs)
        self.fee=float(e.cost.taker_fee)
        self.costrate=float(self.risk.fee_rate)+float(self.risk.slippage_rate)
        self.base_slip=(e.cost.slip_entry_bps/1e4,e.cost.slip_exit_bps/1e4,e.cost.slip_stop_bps/1e4)
        self._cls={};self._crt={}
    def cls_of(self,pair):
        if pair not in self._cls:self._cls[pair]=AG.asset_class(pair,self.clusters)
        return self._cls[pair]
    def c_rt_of(self,pair,tag):
        k=(pair,tag)
        if k not in self._crt:self._crt[k]=ST.rt_maliyet(self.risk,self.cost,self.ov,pair,tag)
        return self._crt[k]
_CFG=None
def get_cfg(cfg=None):
    """cfg verilmediyse varsayilan (repo config/) bir kez yuklenir."""
    global _CFG
    if cfg is not None:return cfg
    if _CFG is None:_CFG=SimCfg()
    return _CFG

# ------------------------------------------------------------------ varlik sinifi / seans / kayma
def tag_codes(t_ns,cls):
    """AT.session_tag'in vektorlu esi (bar ACILIS zamani): 0 open, 1 closed, 2 weekend."""
    n=len(t_ns)
    if cls==AT.CLASS_CRYPTO:return np.zeros(n,np.int8)
    idx=pd.DatetimeIndex(pd.to_datetime(t_ns,unit="ns",utc=True))
    if cls==AT.CLASS_EQUITY:
        ny=idx.tz_convert("America/New_York");wd=np.asarray(ny.day_of_week);m=np.asarray(ny.hour)*60+np.asarray(ny.minute)
        return np.where(wd>=5,2,np.where((m>=570)&(m<960),0,1)).astype(np.int8)
    wd=np.asarray(idx.day_of_week);m=np.asarray(idx.hour)*60+np.asarray(idx.minute)
    wk=(wd==5)|((wd==4)&(m>=21*60))|((wd==6)&(m<23*60))
    return np.where(wk,2,0).astype(np.int8)
def attach_costs(b,pair,cfg=None):
    """b.tag (kod dizisi) ve b.se/b.sx/b.ss (giris/cikis/stop kayma orani dizileri; cost_overrides'li cift icin seansa gore)."""
    cfg=get_cfg(cfg);cls=cfg.cls_of(pair);b.cls=cls;b.tag=tag_codes(b.t_ns,cls);n=len(b.t_ns)
    se=np.full(n,cfg.base_slip[0]);sx=np.full(n,cfg.base_slip[1]);ss=np.full(n,cfg.base_slip[2])
    ov=cfg.ov.get(pair)
    if ov:
        for code,nm in enumerate(TAGS):
            r=ov.get(nm)
            if not r:continue
            m=b.tag==code
            se[m]=float(r.get("slip_entry_bps",cfg.cost.slip_entry_bps))/1e4;sx[m]=float(r.get("slip_exit_bps",cfg.cost.slip_exit_bps))/1e4;ss[m]=float(r.get("slip_stop_bps",cfg.cost.slip_stop_bps))/1e4
    b.se,b.sx,b.ss=se,sx,ss
    return b

# ------------------------------------------------------------------ stop tabani (motor fonksiyonu)
@dataclasses.dataclass(frozen=True)
class Row:
    side:str;planned_entry:float;planned_stop:float;planned_target:float|None;atr_tf:float;rr:float;setup:str
    reasons:str="";stop_dist_atr:float=0.0;signal:bool=True;skip_reason:str|None=None;stop_dogal:float=0.0;stop_genisletildi:bool=False
def floor_apply(pair,setup,side,entry,stop,target,atr,rr,tag,cfg=None):
    """Motorun ST.uygula'si (gates.stop_tabani_uygula ile ayni cagri). -> (yeni_stop|None, kod, genisletildi)."""
    row=Row(side,float(entry),float(stop),None if target is None or target!=target else float(target),float(atr),float(rr),setup)
    cfg=get_cfg(cfg);nr,kod=ST.uygula(row,cfg.stcfg,cfg.c_rt_of(pair,tag),ST.rr_min_of(setup,H.BASE_PARAMS),ST.max_atr_of(setup))
    return (None if kod else nr.planned_stop),kod,nr.stop_genisletildi

# ------------------------------------------------------------------ kural cikisi
def rule_array(b,trig,tf,setup,side):
    from trader_ml.ml1 import scan as SCN
    ms=SCN.rule_exit_close_ms(trig,tf,setup,side)
    arr=np.zeros(len(b.t_ns),bool)
    if len(ms):arr=np.isin(b.t_ns+b.step_ns,ms*1_000_000)
    return arr

# ------------------------------------------------------------------ simulator
def sim2(b,t,sgn,stop,target,emode,v,tstop,trail_atr,eref,rule=None,cfg=None):
    """tek giris. Doner (exit_ns, R_motor_birimi, k, fee_R) | None (cozulmemis/bosluk) | 'skip' (gecersiz dolum: stop yanlis tarafta).
    v: dict(be,pt,trail,flip,tstop_on,bracket,pess,sub,rule). rule: bool dizisi (kapanista EXIT_RULE dogru) ya da None."""
    cfg=get_cfg(cfg);FEE=cfg.fee;COSTRATE=cfg.costrate
    n=len(b.c);o,h,l,c,atr,t_ns,gap,reg=b.o,b.h,b.l,b.c,b.atr,b.t_ns,b.gap,b.regime
    se,sx,ss=b.se,b.sx,b.ss
    e=t+1
    if e>=n or gap[t]:return None
    fill=o[e]*(1+sgn*se[e]);risk=sgn*(fill-stop)
    if not(math.isfinite(fill) and math.isfinite(risk) and risk>0):return "skip"
    U=abs(eref-stop)+COSTRATE*(eref+stop)                 # motor R birimi (fiyat basina planned_risk)
    br=v.get("bracket")
    if br:
        tgt=fill+sgn*br*risk;mode="target";horizon=v.get("hz",100);usetr=False;flip=False;rule=None
    elif emode=="target":
        if not math.isfinite(target):return "skip"
        tgt=target;mode="target";horizon=tstop if v["tstop_on"] else CAP;usetr=False;flip=False
        if not v.get("rule",True):rule=None
    else:
        tgt=None;mode="trail";usetr=v["trail"];flip=v["flip"];horizon=None if usetr else CAP;rule=None
    be_on=v["be"] and not br; pt_on=v["pt"] and not br; pess=v.get("pess",False)
    tcur=stop;bes=None;ext=-math.inf if sgn>0 else math.inf
    pdone=False;r1=0.0;f1=0.0;frac=0.0
    k=e
    def fin(xfill):
        r2=(sgn*(xfill-fill)-FEE*(fill+xfill))/U
        f2=FEE*(fill+xfill)/U
        return frac*r1+(1-frac)*r2,frac*f1+(1-frac)*f2
    while k<n:
        if k>e and gap[k-1]:return None
        eff=tcur if bes is None else (max(tcur,bes) if sgn>0 else min(tcur,bes))
        if (l[k]<=eff) if sgn>0 else (h[k]>=eff):
            px=min(eff,o[k]) if sgn>0 else max(eff,o[k])
            r,f=fin(px*(1-sgn*ss[k]));return (int(t_ns[k]),r,k,f)
        if mode=="target":
            if (h[k]>=tgt-EPS) if sgn>0 else (l[k]<=tgt+EPS):
                r,f=fin(tgt*(1-sgn*sx[k]));return (int(t_ns[k]),r,k,f)
            if rule is not None and rule[k]:                      # EXIT_RULE: kapanista dogru -> sonraki mum acilisinda piyasadan
                if k+1<n and not gap[k]:
                    r,f=fin(o[k+1]*(1-sgn*sx[k+1]));return (int(t_ns[k+1]),r,k,f)
                return None
            if k-e+1>=horizon:
                r,f=fin(c[k]*(1-sgn*sx[k]));return (int(t_ns[k]+b.step_ns),r,k,f)
        extp=ext
        ext=max(ext,h[k]) if sgn>0 else min(ext,l[k])
        if mode=="trail":
            if usetr:tcur=H.trail_update(sgn,tcur,ext,fill,risk,atr[k],trail_atr)
            fl=flip and S.regime_flip_exit("long" if sgn>0 else "short",reg[k])
            crossed=usetr and tcur!=stop and ((tcur>=c[k]) if sgn>0 else (tcur<=c[k]))
            if (fl or crossed):
                if k+1<n and not gap[k]:
                    r,f=fin(o[k+1]*(1-sgn*sx[k+1]));return (int(t_ns[k+1]),r,k,f)
                return None
            if horizon is not None and k-e+1>=horizon:
                r,f=fin(c[k]*(1-sgn*sx[k]));return (int(t_ns[k]+b.step_ns),r,k,f)
        if be_on and bes is None and ((ext>=fill+BE_TR*risk-EPS) if sgn>0 else (ext<=fill-BE_TR*risk+EPS)):
            bes=fill*(1+sgn*BE_OFF)
            if pess and ((l[k]<=bes) if sgn>0 else (h[k]>=bes)):
                r,f=fin(bes*(1-sgn*ss[k]));return (int(t_ns[k]),r,k,f)
            if v.get("sub") and getattr(b,"sub",None) is not None:
                tt,hh,ll,oo=b.sub
                a0=int(np.searchsorted(tt,t_ns[k],side="left"));a1=int(np.searchsorted(tt,t_ns[k]+b.step_ns,side="left"))
                if a1>a0:
                    lvl=fill+sgn*BE_TR*risk
                    run=extp
                    for s_ in range(a0,a1):
                        run=max(run,hh[s_]) if sgn>0 else min(run,ll[s_])
                        if (run>=lvl-EPS) if sgn>0 else (run<=lvl+EPS):
                            for q in range(s_+1,a1):
                                if (ll[q]<=bes) if sgn>0 else (hh[q]>=bes):
                                    px=min(bes,oo[q]) if sgn>0 else max(bes,oo[q])
                                    r,f=fin(px*(1-sgn*ss[k]));return (int(tt[q]),r,k,f)
                            break
        if pt_on and not pdone and ((ext>=fill+PT_TR*risk-EPS) if sgn>0 else (ext<=fill-PT_TR*risk+EPS)):
            px=fill+sgn*PT_TR*risk
            xf=px*(1-sgn*sx[k])
            r1=(sgn*(xf-fill)-FEE*(fill+xf))/U;f1=FEE*(fill+xf)/U;frac=PT_FR;pdone=True
        k+=1
    return None
NOM=dict(be=True,pt=True,trail=True,flip=True,tstop_on=True,rule=True)
def V(**kw):
    d=dict(NOM);d.update(kw);return d
VARS={"A":V(),"A_pess":V(pess=True),"A_15m":V(sub=True),"A_noBE":V(be=False),"A_noPT":V(pt=False),"A_noBEPT":V(be=False,pt=False),
      "A_noTrail":V(trail=False),"A_noFlip":V(flip=False),"A_noTstop":V(tstop_on=False),"A_noRule":V(rule=False),
      "B1.5":V(bracket=1.5),"B2":V(bracket=2.0),"B3":V(bracket=3.0)}
# ------------------------------------------------------------------ gecmis veri (kesim/izgara parametreli; arm_harness global'lerine dokunmaz)
def load_history(history_dir,pair,tf,cut=None,grid_start=None):
    """arm_harness.load_pre_holdout'un parametreli esi: [grid_start, cut) satirlari; dosya yoksa None."""
    import pyarrow as pa
    import pyarrow.dataset as ds
    cut=pd.Timestamp(cut if cut is not None else DEFAULT_CUT);g0=pd.Timestamp(grid_start if grid_start is not None else DEFAULT_GRID_START)
    path=Path(history_dir)/f"{H.history_stem(pair)}-{tf}-futures.feather"
    if not path.exists():return None
    ms=lambda x:pa.scalar(x,type=pa.timestamp("ms",tz="UTC"))
    t=ds.dataset(str(path),format="feather").to_table(columns=["date",*H.OHLC,"volume"],filter=(ds.field("date")<ms(cut))&(ds.field("date")>=ms(g0)))
    df=t.to_pandas();df["date"]=pd.to_datetime(df["date"],utc=True);df=df.set_index("date").sort_index()
    if len(df):check_holdout(df.index[0].to_pydatetime(),min(df.index[-1]+pd.Timedelta(days=1),cut).to_pydatetime())
    return df
def trigger_bars(history_dir,pair,tf,cut=None,grid_start=None):
    """arm_harness.trigger_bars'in parametreli esi -> (trig,h4) | None."""
    h4=load_history(history_dir,pair,"4h",cut,grid_start)
    if h4 is None or len(h4)==0:return None
    if tf=="4h":return h4,h4
    if tf=="1d":return aggregate_4h_to_1d(h4),h4
    trig=load_history(history_dir,pair,tf,cut,grid_start)
    return (None,h4) if trig is None else (trig,h4)
# ------------------------------------------------------------------ bar / aday hazirligi
def load_bars(ver,p,tf,with_sub=True,end=None,cut=None,grid_start=None,cfg=None):
    """ver: veri dizini; p: 'BTC/USDT'. -> (Bars,trig,h4,sub15) ; None."""
    got=trigger_bars(Path(ver),p,tf,cut,grid_start)
    if got is None or got[0] is None or len(got[0])<STARTUP_BARS_ARM[tf]+100:return None
    trig,h4=got
    reg4=R.classify_series(h4[H.OHLC],PARAMS.regime_params())
    core=H.core_table(trig,reg4,PARAMS);b=H.Bars(trig,core["regime"].to_numpy(dtype=object),tf)
    attach_costs(b,p,cfg);b.trig=trig
    if with_sub:
        f15=Path(ver)/f"{p.split('/')[0]}_USDT_USDT-15m-futures.feather"
        if f15.exists():
            q=pd.read_feather(f15);q["date"]=pd.to_datetime(q["date"],utc=True);q=q.set_index("date").sort_index()
            if end is not None:q=q[q.index<end]
            b.sub=(q.index.as_unit("ns").asi8,q["high"].to_numpy(float),q["low"].to_numpy(float),q["open"].to_numpy(float))
    return b,trig,h4

def prep_rows(b,p,cand,stats=None,floor_from=None,cfg=None):
    """tarama adaylari -> {setup:[(t,sgn,stop,target,eref,side)...]} (stop tabani uygulanmis, elenenler atilmis). stats: sayac dict."""
    pos=b.idx.get_indexer(pd.DatetimeIndex(cand["bar_ts"]).tz_convert("UTC"))
    cand=cand.assign(t=pos);cand=cand[cand.t>=0]
    out={}
    for setup,g in cand.groupby("setup"):
        g=g.sort_values("t");rows=[]
        for r in g.itertuples():
            t=int(r.t);e=min(t+1,len(b.tag)-1)
            tag=TAGS[b.tag[e]] if b.cls!=AT.CLASS_CRYPTO else None
            if floor_from is not None and b.idx[t]+pd.Timedelta(nanoseconds=b.step_ns)<floor_from:ns,kod,gen=float(r.stop),None,False
            else:ns,kod,gen=floor_apply(p,setup,r.side,r.entry_ref,r.stop,r.target,r.atr,r.rr,tag,cfg)
            if stats is not None:
                stats["cand"]=stats.get("cand",0)+1
                if kod:stats[kod]=stats.get(kod,0)+1
                elif gen:stats["genisletildi"]=stats.get("genisletildi",0)+1
            if kod:continue
            rows.append((t,1.0 if r.side=="long" else -1.0,float(ns),float(r.target),float(r.entry_ref),r.side))
        if rows:out[setup]=rows
    return out

def run_variants(b,trig,tf,setup,rows,variants,params=PARAMS,cfg=None):
    """rows (stop tabanli) -> A ile serilestir, her varyanti ayni girislerde oynat. Doner satir listesi (dict)."""
    mod=find_arm(setup);ts=time_stop_of(setup);emode=mod.EXIT_MODE
    sides=sorted({r[5] for r in rows});ra={}
    if emode=="target" and exit_rule_of(setup) is not None:
        for sd in sides:ra[sd]=rule_array(b,trig,tf,setup,sd)
    # satir basina kural dizisi yone gore: serialize tek yon varsayar -> yone gore ayir degil, sim2'ye yone gore gec
    ent=_serialize_sides(b,rows,emode,ts,params.trail_atr,ra,cfg)
    res=[]
    for (t,sgn,stop,tg,eref,side,rA) in ent:
        rule=ra.get(side)
        rr={"A":rA};ok=True
        for name in variants:
            if name=="A":continue
            x=sim2(b,t,sgn,stop,tg,emode,VARS[name],ts,params.trail_atr,eref,rule,cfg)
            if x is None or x=="skip":ok=False;break
            rr[name]=x
        if not ok:continue
        row=dict(setup=setup,tf=tf,emode=emode,entry_ns=int(b.t_ns[t+1]),side=sgn,t=t,stop=stop,eref=eref)
        for name in variants:
            x=rr[name];row["r_"+name]=x[1];row["x_"+name]=x[0];row["f_"+name]=x[3]
        res.append(row)
    return res
def _serialize_sides(b,rows,emode,tstop,tatr,ra,cfg=None):
    out=[];free=-1
    for (t,sgn,stop,tg,eref,side) in rows:
        if t<=free:continue
        r=sim2(b,t,sgn,stop,tg,emode,VARS["A"],tstop,tatr,eref,ra.get(side),cfg)
        if r is None:
            if t+1<len(b.c) and not b.gap[t]:free=len(b.c)
            continue
        if r=="skip":continue
        out.append((t,sgn,stop,tg,eref,side,r));free=r[2]
    return out

# ------------------------------------------------------------------ ust zaman dilimi (HTF) yonu  (htf_test/kos.py ile ayni tanim)
from trader_core import indicators as I
def _dirs(df,n,length,D):
    c=df["close"];e=I.ema(c,n).to_numpy();v=np.sign(c.to_numpy()-e);v[:n-1]=np.nan
    cl=(df.index+length).as_unit("ns").asi8
    pos=np.searchsorted(cl,D,side="right")-1
    return np.where(pos>=0,v[np.clip(pos,0,None)],np.nan)
def _weekly(d1,D):
    g=d1["close"].groupby(d1.index.tz_localize(None).to_period("W")).last()
    cl=(pd.PeriodIndex(g.index).start_time+pd.Timedelta(days=7)).to_numpy().astype("datetime64[ns]").astype("int64")
    e=I.ema(pd.Series(g.to_numpy()),10).to_numpy();v=np.sign(g.to_numpy()-e);v[:9]=np.nan
    pos=np.searchsorted(cl,D,side="right")-1
    return np.where(pos>=0,v[np.clip(pos,0,None)],np.nan)
def htf_dirs(ver,p,tf,trig,h4,end=DEFAULT_CUT):
    D=(trig.index+AT.arm_tf_delta(tf)).as_unit("ns").asi8
    h1d=pd.Timedelta(hours=1);h4d=pd.Timedelta(hours=4);dd=pd.Timedelta(days=1)
    d1=aggregate_4h_to_1d(h4)
    if tf=="15m":
        f=Path(ver)/f"{p.split('/')[0]}_USDT_USDT-1h-futures.feather"
        h1=pd.read_feather(f);h1["date"]=pd.to_datetime(h1["date"],utc=True);h1=h1.set_index("date").sort_index();h1=h1[h1.index<end]
        return [_dirs(h1,50,h1d,D),_dirs(h4,50,h4d,D)]
    if tf=="1h":return [_dirs(h4,50,h4d,D),_dirs(d1,20,dd,D)]
    if tf=="4h":return [_dirs(d1,20,dd,D)]
    return [_weekly(trig,D)]
