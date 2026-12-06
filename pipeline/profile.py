import pandas as pd
df= pd.read_csv('sample-data/dirty_cafe_sales.csv')
df = pd.read_csv("sample-data/dirty_cafe_sales.csv")

print(df.shape)
print(df.dtypes)
print(df.isna().sum())
print(df.duplicated().sum(), "duplicate rows")

for col in df.columns:
    print(f"\n{col}: {df[col].nunique()} unique values")
    print(df[col].value_counts(dropna=False).head(8))
