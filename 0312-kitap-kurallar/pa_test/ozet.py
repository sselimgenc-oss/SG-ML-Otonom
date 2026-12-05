import pandas as pd, json, glob, numpy as np, warnings; warnings.filterwarnings('ignore')
d=pd.read_csv('sonuc/detay.csv'); d['uzun_oran']=d.en_uzun_islem_bar/d.bar
spec={}
for f in sorted(glob.glob('spec/*.jsonl')):
    for l in open(f): x=json.loads(l); spec['PA_'+x['kural_no']]=x
d['pf']=d.kar_faktoru.replace(np.inf,np.nan)
o=d.groupby(['kod','tf']).agg(islem=('islem','sum'),karli_coin=('net_getiri_%',lambda x:int((x>0).sum())),
  medyan_net=('net_getiri_%','median'),en_kotu_net=('net_getiri_%','min'),ort_dd=('max_dd_%','mean'),medyan_pf=('pf','median'),
  medyan_kazanma=('kazanma_%','median'),uzun=('uzun_oran','max')).reset_index()
o['kitap']=o.kod.map(lambda k:spec[k]['kitap'].split(' - ')[0][:40]); o['sayfa']=o.kod.map(lambda k:spec[k]['sayfa'])
o['stil']=o.kod.map(lambda k:spec[k]['stil']); o['ozet']=o.kod.map(lambda k:spec[k].get('kitap_ozeti',''))
o['fable_ek_sayisi']=o.kod.map(lambda k:len(spec[k].get('fable_ekleri',[])))
o['not']=np.select([o.islem==0,o.uzun>0.5],['hic islem yok','pozisyon neredeyse kapanmiyor (al-tut gibi)'],'')
o=o.round(2).sort_values(['karli_coin','medyan_pf'],ascending=False)
o.to_csv('sonuc/ozet_strateji_tf.csv',index=False)
t=o[o['not']=='']
print('6/6:',(t.karli_coin==6).sum(),'5/6:',(t.karli_coin==5).sum(),'0/6:',(t.karli_coin==0).sum(),'hic islem yok:',(o['not']=='hic islem yok').sum(),'al-tut:',(o['not']!='').sum()-(o['not']=='hic islem yok').sum())
print(t[t.karli_coin>=5].groupby('tf').size().to_dict())
print(t[t.karli_coin==6][['kod','tf','stil','islem','medyan_pf','medyan_net','en_kotu_net','ort_dd','kitap','sayfa']].to_string(index=False))
