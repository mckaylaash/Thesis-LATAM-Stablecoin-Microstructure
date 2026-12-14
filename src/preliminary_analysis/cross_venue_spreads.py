from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path('/scratch/network/ma3930/thesis/data/processed')
CLEAN = ROOT / 'cleaned'
OUT = ROOT / 'preliminary_analysis' / 'usdtmxn'
PAIR = 'usdtmxn'
FREQUENCIES = [1, 5, 10, 15, 30, 60]
THRESHOLDS = [5, 10, 25, 50, 100]
START, END = '2024-05', '2026-11'


def load_month(exchange, month, start, end):
    path = CLEAN / exchange / PAIR / f'{month}.parquet'
    df = pd.read_parquet(path, columns=['price', 'amount'])
    df.index = pd.to_datetime(df.index, utc=True)
    df = df.loc[(df.index >= start) & (df.index < end)].sort_index(kind='stable')
    # Aggregate simultaneous executions without assuming their ordering.
    df['notional'] = df.price * df.amount
    return df.groupby(level=0)[['notional', 'amount']].sum()


def sample(df, grid, minutes):
    rule = f'{minutes}min'
    price = df.notional / df.amount
    last = price.resample(rule, closed='left', label='right').last().reindex(grid)
    ts = pd.Series(df.index, index=df.index)
    last_ts = ts.resample(rule, closed='left', label='right').last().reindex(grid)
    age = (grid.to_series() - last_ts).dt.total_seconds()
    vwap = (df.notional.resample(rule, closed='left', label='right').sum() /
            df.amount.resample(rule, closed='left', label='right').sum()).reindex(grid)
    return last, age, vwap


def summarize(frame, minutes, month, method, max_age=None):
    s = frame['vwap_spread' if method == 'vwap' else 'spread'].copy()
    if max_age is not None:
        s = s.where(frame.age_binance.le(max_age) & frame.age_bitso.le(max_age))
    a = s.abs()
    row = dict(month=month, minutes=minutes, method=method, max_age_seconds=max_age,
               expected=len(s), joint_valid=int(s.count()), coverage_pct=100*s.count()/len(s),
               mean_signed_bps=s.mean(), median_signed_bps=s.median(),
               median_abs_bps=a.median(), p90_abs_bps=a.quantile(.9),
               p95_abs_bps=a.quantile(.95), p99_abs_bps=a.quantile(.99),
               lag1_corr=s.corr(s.shift(1)))
    for threshold in THRESHOLDS:
        row[f'pct_above_{threshold}bps'] = 100*(a.dropna()>threshold).mean()
    return row


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for period in pd.period_range(START, END, freq='M'):
        month = str(period)
        start = period.start_time.tz_localize('UTC')
        end = (period+1).start_time.tz_localize('UTC')
        if not all((CLEAN/e/PAIR/f'{month}.parquet').exists() for e in ['binc','btso']):
            raise FileNotFoundError(f'Missing cleaned input for {month}')
        b, t = [load_month(e, month, start, end) for e in ['binc','btso']]
        for m in FREQUENCIES:
            grid = pd.date_range(start + pd.Timedelta(minutes=m), end, freq=f'{m}min')
            bp, ba, bv = sample(b, grid, m)
            tp, ta, tv = sample(t, grid, m)
            frame = pd.DataFrame(dict(binance=bp, bitso=tp, age_binance=ba, age_bitso=ta,
                                      spread=1e4*np.log(bp/tp), vwap_spread=1e4*np.log(bv/tv)))
            folder = OUT / f'{m}min'
            folder.mkdir(exist_ok=True)
            frame.to_parquet(folder/f'{month}.parquet')
            rows.append(summarize(frame,m,month,'last'))
            rows.append(summarize(frame,m,month,'vwap'))
            for age in [10,30,60]:
                rows.append(summarize(frame,m,month,'fresh_last',age))
        print(month, 'complete', flush=True)
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT/'monthly_summary.csv', index=False)
    # Pool observations rather than average monthly quantiles.
    pooled=[]
    for m in FREQUENCIES:
        frame=pd.concat([pd.read_parquet(p) for p in sorted((OUT/f'{m}min').glob('*.parquet')) if START <= p.stem <= END])
        for method, age in [('last',None),('vwap',None),('fresh_last',10),('fresh_last',30),('fresh_last',60)]:
            pooled.append(summarize(frame,m,'all',method,age))
    result=pd.DataFrame(pooled)
    result.to_csv(OUT/'pooled_summary.csv',index=False)
    print(result[['minutes','method','max_age_seconds','coverage_pct','median_abs_bps','p95_abs_bps','pct_above_25bps','pct_above_50bps']].round(2).to_string(index=False))

if __name__ == '__main__':
    main()
