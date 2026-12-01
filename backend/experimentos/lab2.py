import math
from pathlib import Path
import pandas as pd
import statsmodels.api as sm

df = pd.read_csv(Path(__file__).resolve().parent / "dados_vendas.csv")

X = sm.add_constant(df["qtd_itens"])
y = df["ticket"]

modelo = sm.OLS(y, X).fit()
erro_residual = math.sqrt(modelo.mse_resid)

print("=== RESULTADOS: REGRESSÃO LINEAR SIMPLES ===")
print(modelo.summary())
print(f"\nErro-padrão residual: R$ {erro_residual:.2f}")
