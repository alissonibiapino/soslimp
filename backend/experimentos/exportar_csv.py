import math
import os
from pathlib import Path
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env", override=True)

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
        SUM(quantidade * preco_unitario) AS ticket,
        SUM(quantidade) AS qtd_itens,
        MAX(CASE WHEN is_recomendacao THEN 1 ELSE 0 END) AS tem_recomendacao
    FROM detalhes_pedido
    GROUP BY cod_venda;
"""

try:
    df = pd.read_sql_query(query, conn)
    base_dir = Path(__file__).resolve().parent

    caminho_csv = base_dir / "dados_vendas.csv"
    df.to_csv(caminho_csv, index=False)
    print(f"CSV gerado com sucesso em: {caminho_csv} ({len(df)} linhas)")

    N = len(df)
    media_pop = df["ticket"].mean()
    dp_pop = df["ticket"].std(ddof=0)
    z = 1.96
    margem_erro = 0.05 * media_pop
    n0 = ((z * dp_pop) / margem_erro) ** 2
    n = math.ceil((N * n0) / (N + n0 - 1))

    amostra = df.sample(n=n, random_state=42)
    caminho_amostra = base_dir / "amostra_vendas.csv"
    amostra.to_csv(caminho_amostra, index=False)
    print(f"Amostra gerada com sucesso em: {caminho_amostra} ({len(amostra)} linhas)")
finally:
    conn.close()
