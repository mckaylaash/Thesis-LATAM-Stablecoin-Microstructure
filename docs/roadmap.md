# Thesis research direction — December 10, 2026

## Current decision
Prioritize Latin American stablecoin markets. Defer tokenized equities to a later extension because of additional data requirements. Retain the original TVP-VAR-BK architecture.

**Working title:** Dynamic Market Connectedness and Limits to Arbitrage: A High-Frequency Network Analysis of Latin American Stablecoin Markets

**Central research question:** Can time-varying, frequency-specific market connectedness explain and predict the persistence of pricing discrepancies across fragmented Latin American stablecoin markets, and can this information improve arbitrage decisions under market frictions?

## Motivation and novelty
The original thesis measured high-frequency cross-regime connectedness. The revised thesis asks whether connectedness has incremental predictive and economic value. Data novelty (intraday LATAM venue-level trades) is complementary to the proposed economic contribution (discrepancy persistence and decision usefulness). Neither a new estimator nor a positive result is necessary. The literature gap remains to be verified.

## Literature positioning
- Gu et al.: fragmented dollar-access markets and dynamic frequency connectedness in Argentina; our proposed extension is intraday, multi-country and venue-level, with predictive tests.
- Wu et al.: exchange-rate dynamics and quantile-dependent relationships; our emphasis is dynamic frequency-specific connectedness and pricing efficiency.
- Shi and Lin: the supplied abstract describes five-minute prices for 16 BTC/ETH spot/perpetual markets across four exchanges, aggregated into hourly log realized volatility, with TVP-VAR time-frequency connectedness at 1–8h, 8–24h and beyond 24h. Borrow the high-frequency sampling and multidimensional network design, not necessarily the exact horizons. Our economic question differs: persistence of discrepancies and limits to arbitrage rather than volatility spillovers alone.
- Makarov and Schoar and latency/arbitrage literature provide economic motivation for market fragmentation and frictions.
These comparisons are provisional: verify full papers, bibliographic details and precise methods before citing or claiming novelty.

## Methodology and implementation roadmap
1. Validate canonical Kaiko trade data, source completeness, duplicate IDs, timestamp integrity and matched observation periods. Resolve remaining Binance USDT/BRL gaps. Do not equate date coverage with exact trade completeness.
2. Start with Binance and Bitso USDT/BRL (or another well-covered matched pair). Construct synchronized five-minute prices, returns, volume, trade counts, liquidity proxies and staleness indicators. Test one- and fifteen-minute robustness. Aggregate hourly realized variance as the sum of squared five-minute returns; realized volatility is its square root. Compare log realized volatility and stationary returns specifications. Avoid artificial returns from stale prices and gaps.
3. Estimate a simple bivariate VAR, then GFEVD, then TVP-VAR, then Barunik–Krehlik (BK) frequency decomposition. Retain filtered point-in-time estimates for prediction. Select lags, horizons and frequency bands using economic motivation and training data. Frequency bands depend on sampling interval. GFEVD edges describe forecast-error variance attribution, not causal effects or executable trades.
4. Expand in controlled dimensions: cross-exchange (same stablecoin and fiat); cross-currency (same exchange and stablecoin); cross-stablecoin (same exchange and fiat). Compare matched samples and comparable model settings. Core USDT markets: ARS, BRL, MXN on Binance and Bitso; Mercado Bitcoin and USDC extensions conditional on coverage.
5. EXPLAIN: define signed cross-venue log spread s_t = log(P_A,t) - log(P_B,t). Characterize discrepancy magnitude, duration and frequency; investigate associations with liquidity, volatility, order flow, fees and settlement constraints. Define threshold episodes and censoring explicitly. For cross-currency premiums obtain reliable synchronized FX and USD stablecoin benchmarks. Currency denomination does not establish investor nationality or causal policy effects.
6. PREDICT: test whether dynamic and frequency-specific connectedness adds incremental chronological out-of-sample value for discrepancy convergence/duration. Compare unconditional, spread/history, liquidity/volatility, raw lagged cross-market returns, dynamic connectedness and BK features. Include error-correction benchmarks where appropriate. Use survival or direct horizon forecasts, prevent lookahead, account for overlapping outcomes and common shocks. Static connectedness may be constant within a fitted bivariate model; do not treat it as a time-varying predictor. Strong connectedness may indicate common stress rather than fast convergence.
7. OPTIMIZE (conditional on feasibility): construct a separate transaction network with asset-venue holdings as nodes and feasible trades/transfers as edges. Start with four nodes (fiat and USDT on each of two venues). Negative log conversion rates give a gross cycle benchmark; add fees, bid-ask spreads, slippage, delays, capacity, inventory and rebalancing. Compare naive, friction-adjusted and connectedness-informed policies on modeled net returns, capital utilization and risk. Trade prints alone do not establish executable arbitrage; use quotes or explicitly labeled cost scenarios.

## Hypotheses
- H1: Pricing discrepancies persist and are associated with observable market frictions.
- H2: Time-varying, frequency-specific connectedness provides incremental predictive information about discrepancy persistence. Direction is empirical, not assumed.
- H3 (applied extension): Connectedness-informed decisions improve modeled economic outcomes relative to comparable friction-aware baselines.

## Deferred tokenized equity extension
Overarching motivation: Does tokenization eliminate financial market fragmentation, or transmit existing frictions into new markets?

A. Generalization: apply the same connectedness, convergence and friction-aware framework to matched tokenized equities and underlying stocks. Compare trading sessions, venues, liquidity, redemption and settlement constraints.

B. Integrated cross-asset network: test whether LATAM stablecoin premiums contain incremental predictive information about tokenized equity pricing deviations. This is a separate economic hypothesis, not merely another dataset. Define local premium pi = log(USDT/LCY price) - log(USD/LCY FX) - log(USDT/USD price). Define token deviation d = log(token USD price) - log(entitlement-adjusted underlying USD price). Control common risk factors, liquidity, existing deviations and trading sessions; use error-correction and out-of-sample benchmarks. Do not infer geographic investor flows or causality from predictive associations.

Possible later title: From Stablecoins to Tokenized Equities: Dynamic Connectedness, Pricing Efficiency, and Limits to Arbitrage Across Fragmented Financial Markets.

Additional data needed: intraday traditional FX, token trades/quotes, underlying equity quotes, corporate actions, token economic rights and redemption terms, and ideally funding/flow or geographic access evidence. Tokenized EM equities/ADRs may not be available or liquid. Existing tokenized-equity tracking and price-discovery literature must be reviewed; the cross-asset literature gap is not established.

## Scope and decision gates
Core deliverable: validated stablecoin network, dynamic frequency connectedness and incremental prediction tests. Optimization is a conditional applied extension; tokenized equities are explicitly deferred. Begin with the simplest network as advised by the professor. Do not commit to a larger architecture before data and baseline diagnostics. The revised scope and hypotheses still require advisor discussion. A null predictive result is informative if the design is sound.
