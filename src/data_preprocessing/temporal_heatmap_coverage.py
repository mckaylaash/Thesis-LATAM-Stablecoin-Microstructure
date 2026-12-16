from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt


# Configuration

ROOT = Path('/scratch/network/ma3930/thesis/data/processed')

FREQ = [1, 5, 10, 15, 30, 60, 120, 240, 1440]

MARKETS = [
    ('binc', 'usdtars'),
    ('btso', 'usdtars'),
    ('binc', 'usdtbrl'),
    ('btso', 'usdtbrl'),
    ('merc', 'usdtbrl'),
    ('binc', 'usdcbrl'),
    ('merc', 'usdcbrl'),
    ('binc', 'usdtmxn'),
    ('btso', 'usdtmxn'),
    ('binc', 'usdcmxn')
]

NAMES = {
    'binc': 'Binance',
    'btso': 'Bitso',
    'merc': 'Mercado Bitcoin'
}


# Network definitions

def name(m):
    return (
        NAMES[m[0]] + ' '
        + m[1][:4].upper() + '/'
        + m[1][4:].upper()
    )


# Individual markets

NETWORKS = {name(m): [m] for m in MARKETS}


# Pairwise cross-venue networks

for pair, a, b in [
    ('usdtars', 'binc', 'btso'),
    ('usdtbrl', 'binc', 'btso'),
    ('usdtbrl', 'binc', 'merc'),
    ('usdtbrl', 'btso', 'merc'),
    ('usdcbrl', 'binc', 'merc'),
    ('usdtmxn', 'binc', 'btso')
]:
    NETWORKS[f'{pair.upper()} {NAMES[a]}–{NAMES[b]}'] = [
        (a, pair),
        (b, pair)
    ]


# Expanded networks

NETWORKS['BRL USDT three venues'] = [
    m for m in MARKETS
    if m[1] == 'usdtbrl'
]

NETWORKS['USDT Binance–Bitso six markets'] = [
    m for m in MARKETS
    if m[0] != 'merc' and m[1].startswith('usdt')
]

NETWORKS['All seven USDT markets'] = [
    m for m in MARKETS
    if m[1].startswith('usdt')
]

NETWORKS['Nine cross-venue markets'] = [
    m for m in MARKETS
    if m[1] != 'usdcmxn'
]


# Construct one-minute transaction occupancy mask

def occupied(path, start, end):

    n = int((end - start).total_seconds() / 60)

    mask = np.zeros(n, dtype=bool)

    df = pd.read_parquet(path, columns=['id'])

    idx = pd.to_datetime(df.index, utc=True)

    # Restrict observations to the corresponding calendar month
    df = df.loc[(idx >= start) & (idx < end)]

    # Exclude unresolved repeated transaction IDs
    ambiguous = (
        df.id.notna()
        & df.id.duplicated(keep=False)
    )

    idx = pd.to_datetime(
        df.index[~ambiguous],
        utc=True
    )

    positions = np.asarray(
        (idx - start) // pd.Timedelta(minutes=1),
        dtype=int
    )

    mask[positions] = True

    return mask, int(ambiguous.sum())


# Generate coverage heatmaps from summary statistics

def plot_coverage(result, out):

    for scope, g in result.groupby('scope'):

        for kind, h in [
            ('individual', g[g.n_markets == 1]),
            ('joint', g[g.n_markets > 1])
        ]:

            if h.empty:
                continue

            matrix = h.pivot(
                index='network',
                columns='minutes',
                values='coverage_pct'
            ).reindex(columns=FREQ)

            fig, ax = plt.subplots(
                figsize=(
                    11,
                    max(3, 0.48 * len(matrix) + 1.8)
                )
            )

            # Red = low coverage
            # Yellow = moderate coverage
            # Green = high coverage

            im = ax.imshow(
                matrix.to_numpy(),
                vmin=0,
                vmax=100,
                cmap='RdYlGn',
                aspect='auto'
            )

            ax.set_xticks(
                range(len(FREQ)),
                [str(f) for f in FREQ]
            )

            ax.set_yticks(
                range(len(matrix)),
                matrix.index
            )

            ax.set_xlabel('Sampling interval (minutes)')

            ax.set_title(
                f'{kind.title()} temporal coverage — '
                f'{scope.replace("_", " ")}'
            )

            # Annotate each cell with coverage percentage

            for i, row in enumerate(matrix.to_numpy()):

                for j, v in enumerate(row):

                    if np.isfinite(v):

                        ax.text(
                            j,
                            i,
                            f'{v:.1f}',
                            ha='center',
                            va='center',
                            fontsize=8,
                            color=(
                                'white'
                                if v < 15 or v > 85
                                else 'black'
                            )
                        )

            fig.colorbar(
                im,
                ax=ax,
                label='Coverage (%)'
            )

            fig.subplots_adjust(
                left=0.30,
                right=0.88,
                bottom=0.15,
                top=0.90
            )

            # Save high-resolution PNG only

            fig.savefig(
                out / f'{kind}_{scope}.png',
                dpi=300,
                facecolor='white'
            )
            plt.close(fig)


# Main analysis

def main():

    p = argparse.ArgumentParser()

    p.add_argument(
        '--root',
        type=Path,
        default=ROOT
    )

    p.add_argument('--pilot-month')

    p.add_argument(
        '--plot-only',
        action='store_true'
    )

    args = p.parse_args()

    out = args.root / 'coverage_cleaned'

    if args.pilot_month:
        out = out / 'pilot' / args.pilot_month

    out.mkdir(parents=True, exist_ok=True)


    # Plot-only mode
    # Regenerate figures without reading transaction data

    if args.plot_only:

        summary_path = out / 'coverage_summary.csv'

        if not summary_path.exists():
            raise FileNotFoundError(
                f'Coverage summary not found: {summary_path}'
            )

        result = pd.read_csv(summary_path)

        plot_coverage(result, out)

        print('Figures regenerated:', out)

        return


    # Identify available cleaned monthly partitions

    files = {
        m: {
            f.stem: f
            for f in (
                args.root / 'cleaned' / m[0] / m[1]
            ).glob('????-??.parquet')
        }
        for m in MARKETS
    }

    if any(not f for f in files.values()):
        raise RuntimeError('Missing market files')


    # Exclude first recorded month and December 2026

    eligible = {
        m: set(sorted(f)[1:])
        & set(
            pd.period_range(
                '2020-01',
                '2026-11',
                freq='M'
            ).astype(str)
        )
        for m, f in files.items()
    }

    rows = []
    audit = []

    months = pd.period_range(
        min(min(f) for f in files.values()),
        '2026-11',
        freq='M'
    ).astype(str)


    # Calculate monthly individual and joint coverage

    for month in months:

        if args.pilot_month and month != args.pilot_month:
            continue

        start = pd.Timestamp(
            month + '-01',
            tz='UTC'
        )

        end = start + pd.offsets.MonthBegin(1)

        masks = {}


        # Construct transaction occupancy for each market

        for m in MARKETS:

            if month not in eligible[m]:
                continue

            masks[m], removed = occupied(
                files[m][month],
                start,
                end
            )

            audit.append(
                dict(
                    exchange=m[0],
                    pair=m[1],
                    month=month,
                    excluded_id_rows=removed
                )
            )


        # Calculate coverage for each network

        for label, members in NETWORKS.items():

            # Exclude months outside the eligible market history.
            # Missing interior partitions are explicitly recorded.

            if any(
                month <= min(files[m])
                or month > max(files[m])
                for m in members
            ):
                continue

            available = all(
                m in masks for m in members
            )

            for f in FREQ:

                expected = (
                    int((end - start).total_seconds() / 60)
                    // f
                )

                if available:

                    # Aggregate one-minute occupancy masks
                    # into intervals of length f.
                    # An interval is jointly occupied only
                    # if every constituent market trades.

                    active = int(
                        np.logical_and.reduce([
                            masks[m]
                            .reshape(-1, f)
                            .any(axis=1)
                            for m in members
                        ]).sum()
                    )

                else:

                    active = 0

                rows.append(
                    dict(
                        network=label,
                        n_markets=len(members),
                        month=month,
                        minutes=f,
                        expected=expected,
                        active=active,
                        files_available=available
                    )
                )

        print(month, 'complete', flush=True)


    # Save monthly coverage and exclusion audit

    df = pd.DataFrame(rows)

    if df.empty:
        raise RuntimeError('No eligible observations')

    df['coverage_pct'] = (
        100 * df.active / df.expected
    )

    df.to_csv(
        out / 'monthly_coverage.csv',
        index=False
    )

    pd.DataFrame(audit).to_csv(
        out / 'excluded_id_rows.csv',
        index=False
    )


    # Aggregate coverage across alternative sample periods

    results = []

    scopes = [
        ('market_history', None, None),
        ('common_usdt', '2024-05', '2026-11'),
        ('common_cross_venue', '2025-09', '2026-11')
    ]

    for scope, lo, hi in scopes:

        if lo is None:
            sub = df
        else:
            sub = df[df.month.between(lo, hi)]


        # Restrict primary common sample to USDT markets

        if scope == 'common_usdt':

            sub = sub[
                sub.network.map(
                    lambda n: all(
                        m[1].startswith('usdt')
                        for m in NETWORKS[n]
                    )
                )
            ]


        # Exclude USDC/MXN from common cross-venue sample

        if scope == 'common_cross_venue':

            sub = sub[
                sub.network.map(
                    lambda n: all(
                        m[1] != 'usdcmxn'
                        for m in NETWORKS[n]
                    )
                )
            ]


        # Calculate pooled coverage statistics

        for (label, n, f), g in sub.groupby([
            'network',
            'n_markets',
            'minutes'
        ]):

            good = g[g.files_available]

            results.append(
                dict(
                    scope=scope,
                    network=label,
                    n_markets=n,
                    minutes=f,
                    n_months=len(g),
                    missing_months=len(g) - len(good),
                    expected=g.expected.sum(),
                    active=g.active.sum(),

                    coverage_pct=(
                        100 * g.active.sum()
                        / g.expected.sum()
                    ),

                    available_month_coverage_pct=(
                        100 * good.active.sum()
                        / good.expected.sum()
                        if len(good)
                        else np.nan
                    )
                )
            )


    # Save pooled coverage results

    result = pd.DataFrame(results)

    result.to_csv(
        out / 'coverage_summary.csv',
        index=False
    )


    # Generate heatmaps

    plot_coverage(result, out)

    print('Saved:', out)


if __name__ == '__main__':
    main()