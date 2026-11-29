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

# Usa a mesma consulta dos seus experimentos em Python para manter 100% de consistência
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
    caminho_csv = Path(__file__).resolve().parent / "dados_vendas.csv"
    df.to_csv(caminho_csv, index=False)
    print(f"CSV gerado com sucesso em: {caminho_csv} ({len(df)} linhas)")
finally:
    conn.close()
