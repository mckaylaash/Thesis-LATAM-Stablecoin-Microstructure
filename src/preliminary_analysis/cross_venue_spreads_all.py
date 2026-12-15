from pathlib import Path
import argparse
import numpy as np
import pandas as pd

ROOT = Path('/scratch/network/ma3930/thesis/data/processed')
CLEAN = ROOT / 'cleaned'
OUT = ROOT / 'preliminary_analysis' / 'all_cross_venue'
COMPARISONS = [('usdtars','binc','btso'), ('usdtbrl','binc','btso'),
               ('usdtbrl','binc','merc'), ('usdtbrl','btso','merc'),
               ('usdcbrl','binc','merc'), ('usdtmxn','binc','btso')]
FREQUENCIES = [1,5,10,15,30,60]
METHODS = [('last',None),('vwap',None),('fresh_last',10),('fresh_last',30),('fresh_last',60)]
THRESHOLDS = [5,10,25,50,100]

def months_for(exchange,pair):
    files = sorted(p.stem for p in (CLEAN/exchange/pair).glob('????-??.parquet'))
    if not files: raise FileNotFoundError(f'{exchange}/{pair}')
    # Conservative exclusion of first observed month and unfinished months.
    return {m for m in files[1:] if m <= '2026-11'}

def load(exchange,pair,month,start,end):
    df = pd.read_parquet(CLEAN/exchange/pair/f'{month}.parquet',columns=['id','price','amount'])
    df.index = pd.to_datetime(df.index,utc=True)
    df = df.loc[(df.index>=start)&(df.index<end)].copy()
    ambiguous = df.id.notna() & df.id.duplicated(keep=False)
    removed = int(ambiguous.sum())
    df = df.loc[~ambiguous].sort_index(kind='stable').copy()
    df['notional'] = df.price * df.amount
    return df.groupby(level=0)[['notional','amount']].sum(), removed

def sample(df,grid,m):
    rule=f'{m}min'
    def bins(s): return s.resample(rule,closed='left',label='right')
    last=bins(df.notional/df.amount).last().reindex(grid)
    ts=bins(pd.Series(df.index,index=df.index)).last().reindex(grid)
    age=(grid.to_series()-ts).dt.total_seconds()
    vwap=(bins(df.notional).sum()/bins(df.amount).sum()).reindex(grid)
    return last,age,vwap

def summarize(frame,m,method,age):
    s=frame['vwap_spread' if method=='vwap' else 'spread']
    if age is not None: s=s.where(frame.age_a.le(age)&frame.age_b.le(age))
    a=s.abs(); valid=s.dropna(); lag=s.shift(1).where(s.index.to_series().diff().eq(pd.Timedelta(minutes=m)))
    row=dict(minutes=m,method=method,max_age_seconds=age,expected=len(s),joint_valid=len(valid),coverage_pct=100*len(valid)/len(s),mean_signed_bps=s.mean(),median_signed_bps=s.median(),median_abs_bps=a.median(),p90_abs_bps=a.quantile(.9),p95_abs_bps=a.quantile(.95),p99_abs_bps=a.quantile(.99),lag1_corr=s.corr(lag),lag1_pairs=int((s.notna()&lag.notna()).sum()),pct_positive=100*(valid>0).mean(),pct_negative=100*(valid<0).mean())
    for t in THRESHOLDS: row[f'pct_above_{t}bps']=100*(valid.abs()>t).mean()
    return row

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--pilot-month'); args=parser.parse_args()
    available={c: months_for(c[1],c[0]) & months_for(c[2],c[0]) for c in COMPARISONS}
    common=set.intersection(*available.values())
    if not common: raise RuntimeError('No common complete months')
    out=OUT if not args.pilot_month else OUT/'pilot'/args.pilot_month
    out.mkdir(parents=True,exist_ok=True)
    pooled=[]; monthly=[]; audit=[]
    for pair,a,b in COMPARISONS:
        c=(pair,a,b); months=sorted(available[c] if not args.pilot_month else available[c]&{args.pilot_month})
        if not months: raise RuntimeError(f'No selected months for {c}')
        meta=dict(pair=pair,exchange_a=a,exchange_b=b)
        folder=out/f'{pair}_{a}_{b}'
        for month in months:
            start=pd.Timestamp(month+'-01',tz='UTC'); end=start+pd.offsets.MonthBegin(1)
            da,ra=load(a,pair,month,start,end); db,rb=load(b,pair,month,start,end)
            audit.append(dict(**meta,month=month,excluded_rows_a=ra,excluded_rows_b=rb))
            for m in FREQUENCIES:
                grid=pd.date_range(start+pd.Timedelta(minutes=m),end,freq=f'{m}min')
                pa,aa,va=sample(da,grid,m); pb,ab,vb=sample(db,grid,m)
                frame=pd.DataFrame(dict(price_a=pa,price_b=pb,age_a=aa,age_b=ab,spread=1e4*np.log(pa/pb),vwap_spread=1e4*np.log(va/vb)))
                dest=folder/f'{m}min'; dest.mkdir(parents=True,exist_ok=True); frame.to_parquet(dest/f'{month}.parquet')
                for method,age in METHODS: monthly.append(dict(**meta,month=month,**summarize(frame,m,method,age)))
            print(pair,a,b,month,'complete',flush=True)
        for m in FREQUENCIES:
            frame=pd.concat([pd.read_parquet(folder/f'{m}min'/f'{month}.parquet') for month in months])
            # Grid labels are interval ends; midnight belongs to previous month.
            labels=(frame.index-pd.Timedelta(nanoseconds=1)).strftime('%Y-%m')
            for scope,selected in [('available',months),('common',sorted(set(months)&common))]:
                if not selected: continue
                subset=frame.loc[labels.isin(selected)]
                for method,age in METHODS: pooled.append(dict(**meta,scope=scope,first_month=selected[0],last_month=selected[-1],n_months=len(selected),**summarize(subset,m,method,age)))
    pd.DataFrame(monthly).to_csv(out/'monthly_summary.csv',index=False)
    pd.DataFrame(audit).to_csv(out/'excluded_id_rows.csv',index=False)
    result=pd.DataFrame(pooled); result.to_csv(out/'pooled_summary.csv',index=False)
    result.loc[(result.minutes==5)&(result.scope=='common')].to_csv(out/'comparison_5min_common.csv',index=False)
    print('Common months:', ', '.join(sorted(common)), '\nSaved:',out)

if __name__=='__main__': main()
