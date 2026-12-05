import pandas as pd, json, glob, numpy as np, warnings, sys; warnings.filterwarnings('ignore')
sys.path.insert(0,'.'); from pa_kitap import veri
d=pd.read_csv('sonuc/detay_hepsi.csv'); d['uzun_oran']=d.en_uzun_islem_bar/d.bar
sinif={**{s:'kripto' for s in veri.KRIPTO},**{s:'hisse' for s in veri.HISSE},**{s:'emtia' for s in veri.EMTIA}}
d['sinif']=d.sembol.map(sinif); d['pf']=d.kar_faktoru.replace(np.inf,np.nan)
spec={}
for f in sorted(glob.glob('spec/*.jsonl')):
    for l in open(f): x=json.loads(l); spec['PA_'+x['kural_no']]=x
o=d.groupby(['sinif','kod','tf']).agg(varlik=('sembol','count'),islem=('islem','sum'),karli=('net_getiri_%',lambda x:int((x>0).sum())),
  medyan_net=('net_getiri_%','median'),en_kotu_net=('net_getiri_%','min'),ort_dd=('max_dd_%','mean'),medyan_pf=('pf','median'),uzun=('uzun_oran','max')).reset_index()
o['karli_oran']=(o.karli/o.varlik).round(2)
o['kitap']=o.kod.map(lambda k:spec[k]['kitap'].split(' - ')[0][:40]); o['sayfa']=o.kod.map(lambda k:spec[k]['sayfa']); o['stil']=o.kod.map(lambda k:spec[k]['stil'])
o['not']=np.select([o.islem==0,o.uzun>0.5],['hic islem yok','pozisyon neredeyse kapanmiyor (al-tut gibi)'],'')
o=o.round(2).sort_values(['sinif','karli_oran','medyan_pf'],ascending=[True,False,False]); o.to_csv('sonuc/ozet_hepsi.csv',index=False)
# al-tut
bh=[]
for s in veri.KRIPTO+veri.HISSE+veri.EMTIA:
    for tf in veri.tfler(s):
        df=veri.yukle(s,tf); 
        if len(df)>260: bh.append({'sembol':s,'tf':tf,'baslangic':str(df.index[250].date()),'altut_%':round(100*(df.c.iloc[-1]/df.c.iloc[250]-1),1)})
pd.DataFrame(bh).to_csv('sonuc/altut.csv',index=False)
t=o[o['not']=='']
for s in ['kripto','hisse','emtia']:
    x=t[t.sinif==s]; n=x.varlik.max()
    print(f"\n== {s} ({n} varlik): tumunde karli {(x.karli==x.varlik).sum()}, >=%80 karli {(x.karli_oran>=0.8).sum()}, hicbirinde karli degil {(x.karli==0).sum()} / {len(x)}")
    print(x[x.karli_oran>=0.8].head(12)[['kod','tf','stil','karli','varlik','medyan_pf','medyan_net','ort_dd','kitap','sayfa']].to_string(index=False))
# uc sinifta da iyi olanlar
p=t.pivot_table(index=['kod','tf'],columns='sinif',values='karli_oran')
print("\n== uc sinifta da >=%70 karli:"); print(p[(p>=0.7).all(axis=1)].to_string())
