import pandas as pd

df = pd.read_parquet(
    "/Users/mckaylaashley/thesis/Thesis-LATAM-Stablecoin-Microstructure/data/raw/kaiko/binc/usdtbrl/2021-01.parquet"
)

df.head(1000).to_csv("sample_usdtbrl.csv")
print(df.info())