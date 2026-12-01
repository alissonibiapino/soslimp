import math
from pathlib import Path
import pandas as pd
from scipy import stats

df = pd.read_csv(Path(__file__).resolve().parent / "dados_vendas.csv")

N = len(df)
media_pop = df["ticket"].mean()
dp_pop = df["ticket"].std(ddof=0)

z = 1.96
margem_erro = 0.05 * media_pop
n0 = ((z * dp_pop) / margem_erro) ** 2
n = math.ceil((N * n0) / (N + n0 - 1))

amostra = pd.read_csv(Path(__file__).resolve().parent / "amostra_vendas.csv")
media_amostra = amostra["ticket"].mean()
dp_amostra = amostra["ticket"].std(ddof=1)
erro_padrao = dp_amostra / math.sqrt(n)

ic_inf, ic_sup = stats.t.interval(0.95, df=n - 1, loc=media_amostra, scale=erro_padrao)
t_stat, p_valor = stats.ttest_1samp(amostra["ticket"], popmean=14.00)

print("=== RESULTADOS: AMOSTRAGEM E INFERÊNCIA ===")
print(f"População (N): {N} | Média pop.: R$ {media_pop:.2f} | DP pop.: R$ {dp_pop:.2f}")
print(f"Margem de erro (E): R$ {margem_erro:.2f} | Amostra (n): {n}")
print(f"Média amostra: R$ {media_amostra:.2f} | DP amostra: R$ {dp_amostra:.2f} | Erro-padrão: R$ {erro_padrao:.3f}")
print(f"IC 95%: [R$ {ic_inf:.2f}; R$ {ic_sup:.2f}]")
print(f"Estatística t: {t_stat:.4f} | p-valor: {p_valor:.4f}")
