# Thesis-LATAM-Stablecoin-Microstructure
Activate the venv
- source ~/kaiko_env/bin/activate
- cd ~/Thesis-LATAM-Stablecoin-Microstructure
### audit_raw_data.py
- 50% interval coverage: flags potentially sparse months for investigation.
- 50% month-over-month activity decline: flags unusual drops.
- April 2024–December 2026: common availability comparison window.
- UTC calendar months: standardizes temporal comparisons across markets.
- Full-month denominators: partial starting and ending months will naturally have lower coverage.

## Temporal Coverage Analysis
![Temporal Coverage Heatmap](docs/figures/temporal_coverage_heatmap.png)

# Folder : Prelimary Data Analysis
## Temporal coverage and sampling frequency selection 
At what temporal resolutions can we reliably observe and compare these markets?
- Calculate joint and individual temporal coverage across different aggregation intervals

To what extent do markets trading economically equivalent assets exhibit different prcies? 
- construct synchronized price series using two initial price measures , calculate mean and median signed spread

Are observed pricing discrepancies genuine differences in recorded transaction prices or artifacts of asynchronous observations?
- age of price observations, freshness restrictions based on time

How long do pricing discrepancies persist, and how do they resolve?
- examine spread autocorrelation , duration of consecutive pricing discrepancies, time to convergence, mean-reversion properties, spread convergence to equilibrium
- this will inform chocies of frequency horizons for BK frequency decomposition

How have market integration and trading dynamics evolved over time?
- examine monthly and rolling measures 

Which characteristics are country-specific, and which are common across Latin American stablecoin markets?
- conduct same analysis across markets in our dataset 