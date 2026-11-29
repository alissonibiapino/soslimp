import os
from pathlib import Path
import pandas as pd
import psycopg2
import statsmodels.api as sm
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env", override=True)


def buscar_dados_regressao():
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
    finally:
        conn.close()
    return df


def main():
    df = buscar_dados_regressao()

    # Variáveis preditoras (X) e variável resposta (y)
    X = sm.add_constant(df[["qtd_itens", "tem_recomendacao"]])
    y = df["ticket"]

    # Ajuste do modelo OLS e exibição das tabelas de resultados e precisão
    modelo = sm.OLS(y, X).fit()
    print(modelo.summary())


if __name__ == "__main__":
    main()