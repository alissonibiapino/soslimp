import math
import os
from pathlib import Path
import pandas as pd
import psycopg2
from dotenv import load_dotenv
from scipy import stats

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env", override=True)


def buscar_tickets():
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )
    query = """
        SELECT
            cod_venda,
            SUM(quantidade * preco_unitario) AS ticket
        FROM detalhes_pedido
        GROUP BY cod_venda;
    """
    try:
        df = pd.read_sql_query(query, conn)
    finally:
        conn.close()
    return df


def main():
    df = buscar_tickets()

    # 1. Parâmetros da população (variável contínua: ticket da venda)
    N = len(df)
    media_pop = df["ticket"].mean()
    dp_pop = df["ticket"].std(ddof=0)

    # 2. Tamanho da amostra (nível de confiança 95%, margem de erro = 5% da média)
    z = 1.96
    margem_erro = 0.05 * media_pop
    n0 = ((z * dp_pop) / margem_erro) ** 2
    n = math.ceil((N * n0) / (N + n0 - 1))

    # 3. Amostra aleatória simples (semente fixa para reprodutibilidade)
    amostra = df.sample(n=n, random_state=42)
    media_amostra = amostra["ticket"].mean()
    dp_amostra = amostra["ticket"].std(ddof=1)
    erro_padrao = dp_amostra / math.sqrt(n)

    # 4. Intervalo de confiança (95%) para a média
    ic_inf, ic_sup = stats.t.interval(0.95, df=n - 1, loc=media_amostra, scale=erro_padrao)

    # 5. Teste de hipóteses bilateral (H0: média = R$ 14,00)
    valor_referencia = 14.00
    t_stat, p_valor = stats.ttest_1samp(amostra["ticket"], popmean=valor_referencia)

    print(f"População (N): {N} | Média pop.: R$ {media_pop:.2f} | DP pop.: R$ {dp_pop:.2f}")
    print(f"Margem de erro (E): R$ {margem_erro:.2f} | Amostra (n): {n}")
    print(f"Média amostra: R$ {media_amostra:.2f} | DP amostra: R$ {dp_amostra:.2f} | Erro-padrão: R$ {erro_padrao:.3f}")
    print(f"IC 95%: [R$ {ic_inf:.2f}; R$ {ic_sup:.2f}]")
    print(f"Estatística t: {t_stat:.3f} | p-valor: {p_valor:.4f}")


if __name__ == "__main__":
    main()