from datetime import date

import numpy as np
import pandas as pd

from database.conn_postgres import get_conn

N_LAGS = 12
COLUNAS_NUMERICAS = [
    "lag1", "lag2", "lag3", "lag4", "lag5", "lag6",
    "lag7", "lag8", "lag9", "lag10", "lag11", "lag12",
    "media4", "media12", "sen_sem", "cos_sem", "preco",
]
COLUNAS_CATEGORICAS = ["cod_produto", "cod_loja", "categoria_produto"]
FEATURES = COLUNAS_NUMERICAS + COLUNAS_CATEGORICAS


def carregar_vendas():
    sql = """
        SELECT t.data AS data_venda,
               p.cod_produto,
               COALESCE(p.categoria_produto, 'SEM_CATEGORIA') AS categoria_produto,
               l.cod_loja,
               f.quantidade::float AS quantidade,
               f.preco_unitario_praticado::float AS preco
        FROM dw.fato_venda_item f
        JOIN dw.dim_tempo t ON t.sk_tempo = f.fk_tempo
        JOIN dw.dim_produto p ON p.sk_produto = f.fk_produto
        JOIN dw.dim_loja l ON l.sk_loja = f.fk_loja;
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(sql)
        return pd.DataFrame(cur.fetchall())
    finally:
        cur.close()
        conn.close()


def montar_dataset():
    vendas = carregar_vendas()
    vendas["semana_inicio"] = pd.to_datetime(vendas["data_venda"]).dt.to_period("W-SUN").dt.start_time

    # semana atual ainda está incompleta: fica fora do treino
    semana_atual = pd.Timestamp(date.today()).to_period("W-SUN").start_time
    vendas = vendas[vendas["semana_inicio"] < semana_atual]

    # soma as vendas por semana/produto/loja
    vendas = vendas.groupby(
        ["semana_inicio", "cod_produto", "categoria_produto", "cod_loja"],
        as_index=False,
    ).agg(quantidade=("quantidade", "sum"), preco=("preco", "mean"))

    # grade completa: toda semana para cada produto/loja, mesmo sem venda
    semanas = pd.date_range(vendas["semana_inicio"].min(), vendas["semana_inicio"].max(), freq="7D")
    chaves = vendas[["cod_produto", "cod_loja", "categoria_produto"]].drop_duplicates()
    grade = chaves.merge(pd.DataFrame({"semana_inicio": semanas}), how="cross")

    # loja só existe a partir da primeira venda dela
    primeira_loja = vendas.groupby("cod_loja")["semana_inicio"].min()
    grade = grade[grade["semana_inicio"] >= grade["cod_loja"].map(primeira_loja)]

    df = grade.merge(
        vendas[["semana_inicio", "cod_produto", "cod_loja", "quantidade", "preco"]],
        on=["semana_inicio", "cod_produto", "cod_loja"],
        how="left",
    )
    df["quantidade"] = df["quantidade"].fillna(0.0)
    df = df.sort_values(["cod_produto", "cod_loja", "semana_inicio"]).reset_index(drop=True)
    df["preco"] = df.groupby("cod_produto")["preco"].ffill().bfill().fillna(0.0)

    semana = df["semana_inicio"].dt.isocalendar().week.astype(int)
    df["sen_sem"] = np.sin(2 * np.pi * semana / 52)
    df["cos_sem"] = np.cos(2 * np.pi * semana / 52)

    por_par = df.groupby(["cod_produto", "cod_loja"])
    for n in range(1, N_LAGS + 1):
        df[f"lag{n}"] = por_par["quantidade"].shift(n)
    df["media4"] = por_par["quantidade"].transform(lambda s: s.shift(1).rolling(4, min_periods=4).mean())
    df["media12"] = por_par["quantidade"].transform(lambda s: s.shift(1).rolling(12, min_periods=4).mean())

    return df.dropna(subset=["lag12", "media4", "media12"]).reset_index(drop=True)
