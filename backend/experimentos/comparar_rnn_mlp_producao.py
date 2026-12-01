import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.conn_postgres import get_conn

SEMENTE = 42
EPOCHS = 200
N_SPLITS = 5
N_LAGS = 12
MIN_PERIODS_MEDIA = 4
JANELA_SEQUENCIA = 12


def _consultar(sql):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(sql)
        colunas = [desc[0] for desc in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=colunas)
    finally:
        cur.close()
        conn.close()


def carregar_vendas_semanais():
    return _consultar("""
        SELECT date_trunc('week', t.data)::date AS semana_inicio,
               p.cod_produto,
               l.cod_loja,
               SUM(f.quantidade)::float AS quantidade
        FROM dw.fato_venda_item f
        JOIN dw.dim_tempo t ON t.sk_tempo = f.fk_tempo
        JOIN dw.dim_produto p ON p.sk_produto = f.fk_produto
        JOIN dw.dim_loja l ON l.sk_loja = f.fk_loja
        GROUP BY 1, 2, 3
        ORDER BY 1, 2, 3;
    """)


def carregar_calendario():
    return _consultar("""
        SELECT MIN(data) AS min_data,
               MAX(data) AS max_data
        FROM dw.dim_tempo;
    """).iloc[0]


def carregar_primeira_venda_por_loja():
    return _consultar("""
        SELECT l.cod_loja, MIN(t.data) AS primeira_venda
        FROM dw.fato_venda_item f
        JOIN dw.dim_tempo t ON t.sk_tempo = f.fk_tempo
        JOIN dw.dim_loja l ON l.sk_loja = f.fk_loja
        GROUP BY 1;
    """)


def carregar_produtos():
    return _consultar("""
        SELECT cod_produto, nome_produto, categoria_produto
        FROM dw.dim_produto
        ORDER BY cod_produto;
    """)


def carregar_lojas():
    return _consultar("SELECT cod_loja FROM dw.dim_loja ORDER BY cod_loja;")


def carregar_preco_mais_recente():
    return _consultar("""
        SELECT DISTINCT ON (p.cod_produto)
               p.cod_produto,
               f.preco_unitario_praticado::float AS preco
        FROM dw.fato_venda_item f
        JOIN dw.dim_produto p ON p.sk_produto = f.fk_produto
        JOIN dw.dim_tempo t ON t.sk_tempo = f.fk_tempo
        WHERE f.preco_unitario_praticado IS NOT NULL
        ORDER BY p.cod_produto, t.data DESC, f.sk_venda_item DESC;
    """)


def carregar_preco_semanal():
    return _consultar("""
        SELECT date_trunc('week', t.data)::date AS semana_inicio,
               p.cod_produto,
               l.cod_loja,
               AVG(f.preco_unitario_praticado)::float AS preco
        FROM dw.fato_venda_item f
        JOIN dw.dim_tempo t ON t.sk_tempo = f.fk_tempo
        JOIN dw.dim_produto p ON p.sk_produto = f.fk_produto
        JOIN dw.dim_loja l ON l.sk_loja = f.fk_loja
        WHERE f.preco_unitario_praticado IS NOT NULL
        GROUP BY 1, 2, 3;
    """)


def _montar_base_semanal():
    vendas = carregar_vendas_semanais()
    vendas["semana_inicio"] = pd.to_datetime(vendas["semana_inicio"])
    if vendas.empty:
        raise ValueError("DW sem vendas: carregue o banco antes de treinar.")

    calendario = carregar_calendario()
    max_data = pd.Timestamp(calendario["max_data"])
    semana_min = pd.Timestamp(calendario["min_data"]).to_period("W-SUN").start_time

    primeira_venda = pd.to_datetime(
        carregar_primeira_venda_por_loja().set_index("cod_loja")["primeira_venda"]
    )
    produtos = carregar_produtos()
    lojas = carregar_lojas()
    precos = carregar_preco_mais_recente().set_index("cod_produto")["preco"]
    precos_semanais = carregar_preco_semanal()
    precos_semanais["semana_inicio"] = pd.to_datetime(precos_semanais["semana_inicio"])

    semanas = pd.date_range(semana_min, max_data, freq="7D")
    semanas = semanas[semanas + pd.Timedelta(days=6) <= max_data]
    semana_atual = pd.Timestamp(date.today()).to_period("W-SUN").start_time
    semanas = semanas[semanas < semana_atual]
    if len(semanas) <= N_LAGS:
        raise ValueError("Histórico semanal insuficiente para montar os lags.")

    grade = pd.MultiIndex.from_product(
        [semanas, produtos["cod_produto"], lojas["cod_loja"]],
        names=["semana_inicio", "cod_produto", "cod_loja"],
    ).to_frame(index=False)

    df = grade.merge(vendas, on=["semana_inicio", "cod_produto", "cod_loja"], how="left")
    df["quantidade"] = df["quantidade"].fillna(0.0)
    df = df.merge(
        precos_semanais, on=["semana_inicio", "cod_produto", "cod_loja"], how="left"
    )

    df["primeira_semana_loja"] = df["cod_loja"].map(primeira_venda).dt.to_period("W-SUN").dt.start_time
    df = df[df["semana_inicio"] >= df["primeira_semana_loja"]].copy()

    df = df.sort_values(["cod_produto", "cod_loja", "semana_inicio"]).reset_index(drop=True)

    numero_semana = df["semana_inicio"].dt.isocalendar().week.astype(int)
    df["sen_sem"] = np.sin(2 * np.pi * numero_semana / 52)
    df["cos_sem"] = np.cos(2 * np.pi * numero_semana / 52)

    df["categoria_produto"] = df["cod_produto"].map(
        produtos.set_index("cod_produto")["categoria_produto"]
    )
    df["preco"] = df["cod_produto"].map(precos)
    df["preco"] = df["preco"].fillna(0.0)

    return df, produtos, lojas, precos, semana_atual


def _adicionar_lags(df):
    chaves = ["cod_produto", "cod_loja"]
    df["qtd_prev"] = df.groupby(chaves)["quantidade"].shift(1)
    for n in range(1, N_LAGS + 1):
        df[f"lag{n}"] = df.groupby(chaves)["qtd_prev"].shift(n - 1)
    for n in (4, 12):
        df[f"media{n}"] = df.groupby(chaves)["qtd_prev"].transform(
            lambda s: s.rolling(n, min_periods=MIN_PERIODS_MEDIA).mean()
        )
    return df


def _matriz_com_contexto(df, numericas, produtos, lojas):
    categorias = {
        "produto": produtos["cod_produto"].tolist(),
        "loja": lojas["cod_loja"].tolist(),
        "categoria": sorted(produtos["categoria_produto"].dropna().unique().tolist()),
    }

    blocos = [df[numericas].astype(float)]
    nomes = list(numericas)
    for chave, prefixo in (("cod_produto", "prod"), ("cod_loja", "loja"), ("categoria_produto", "cat")):
        dummies = pd.get_dummies(df[chave], prefix=prefixo, dtype=float)
        dummies = dummies.reindex(
            columns=[f"{prefixo}_{valor}" for valor in categorias[
                {"cod_produto": "produto", "cod_loja": "loja", "categoria_produto": "categoria"}[chave]
            ]],
            fill_value=0.0,
        )
        blocos.append(dummies)
        nomes.extend(dummies.columns.tolist())

    X = np.hstack([bloco.to_numpy(dtype=float) for bloco in blocos])
    return X, nomes, categorias


def montar_sequencias(janela=JANELA_SEQUENCIA):
    df, produtos, lojas, precos, semana_atual = _montar_base_semanal()
    df = _adicionar_lags(df)

    chaves = ["cod_produto", "cod_loja"]
    grupos = df.groupby(chaves, sort=False).indices
    qtd = df["quantidade"].to_numpy(dtype=float)
    media4 = df["media4"].to_numpy(dtype=float)
    media12 = df["media12"].to_numpy(dtype=float)

    sequencias = []
    alvos = []
    for posicoes in grupos.values():
        posicoes = np.asarray(posicoes)
        for i in range(janela, len(posicoes)):
            t = posicoes[i]
            if np.isnan(media4[t]) or np.isnan(media12[t]):
                continue
            sequencias.append(qtd[posicoes[i - janela:i]])
            alvos.append(t)

    if not sequencias:
        raise ValueError(f"Histórico insuficiente para janelas de {janela} semanas.")

    X_seq = np.stack(sequencias)[:, :, None]
    df_alvo = df.iloc[alvos].reset_index(drop=True)
    y = df_alvo["quantidade"].to_numpy(dtype=float)

    numericas_ctx = ["media4", "media12", "sen_sem", "cos_sem", "preco"]
    X_ctx, feature_names, categorias = _matriz_com_contexto(df_alvo, numericas_ctx, produtos, lojas)

    return {
        "df": df_alvo,
        "X_seq": X_seq,
        "X_ctx": X_ctx,
        "y": y,
        "feature_names": feature_names,
        "produtos": categorias["produto"],
        "lojas": categorias["loja"],
        "categorias": produtos.set_index("cod_produto")["categoria_produto"].to_dict(),
        "precos": precos.to_dict(),
        "semana_atual": semana_atual,
        "janela": janela,
    }


class MLP(nn.Module):
    def __init__(self, n_entradas):
        super().__init__()
        self.rede = nn.Sequential(
            nn.Linear(n_entradas, 32),
            nn.ReLU(),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(self, x):
        return self.rede(x).squeeze(-1)


class GRU(nn.Module):
    def __init__(self, n_contexto, hidden=32):
        super().__init__()
        self.gru = nn.GRU(input_size=1, hidden_size=hidden, batch_first=True)
        self.saida = nn.Sequential(
            nn.Linear(hidden + n_contexto, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(self, seq, ctx):
        _, estado = self.gru(seq)
        return self.saida(torch.cat([estado[-1], ctx], dim=1)).squeeze(-1)


def _tensor(array):
    return torch.tensor(np.asarray(array, dtype=np.float32))


def _treinar(modelo, entradas, alvo):
    np.random.seed(SEMENTE)
    torch.manual_seed(SEMENTE)
    otimizador = torch.optim.Adam(modelo.parameters(), lr=1e-3)
    perda = nn.MSELoss()

    modelo.train()
    for _ in range(EPOCHS):
        otimizador.zero_grad()
        erro = perda(modelo(*entradas), alvo)
        erro.backward()
        otimizador.step()

    modelo.eval()
    return modelo


def _prever(modelo, entradas):
    with torch.no_grad():
        return modelo(*entradas).numpy()


def _metricas(y_real, previsto):
    erro = y_real - previsto
    mae = float(np.mean(np.abs(erro)))
    denom_rae = np.sum(np.abs(y_real - y_real.mean()))
    rae = float(np.sum(np.abs(erro)) / denom_rae) if denom_rae != 0 else float("nan")
    rmse = float(np.sqrt(np.mean(erro ** 2)))
    denom_r2 = np.sum((y_real - y_real.mean()) ** 2)
    r2 = float(1 - np.sum(erro ** 2) / denom_r2) if denom_r2 != 0 else float("nan")
    return mae, rae, rmse, r2


def _prever_regressao_linear(X_treino, y_treino, X_teste):
    X_tr = np.column_stack([np.ones(len(X_treino)), X_treino])
    X_te = np.column_stack([np.ones(len(X_teste)), X_teste])
    coefs, _, _, _ = np.linalg.lstsq(X_tr, y_treino, rcond=None)
    return X_te @ coefs


def _dividir_rodadas_temporais(semanas_unicas, n_splits=N_SPLITS):
    n = len(semanas_unicas)
    tam_bloco = n // (n_splits + 1)
    sobra = n % (n_splits + 1)
    if tam_bloco == 0:
        raise ValueError("Semanas insuficientes para dividir em 5 rodadas.")

    for i in range(1, n_splits + 1):
        corte = sobra + i * tam_bloco
        yield i, semanas_unicas[:corte], semanas_unicas[corte : corte + tam_bloco]


def _imprimir_resumo(titulo, registros):
    modelos = ["Regressao Linear", "MLP", "RNN (GRU)", "Baseline (media4)"]
    print(f"\n--- {titulo} ---")
    print(f"{'modelo':<20} {'MAE':>8} {'RAE':>8} {'RMSE':>8} {'R2':>8}")
    for nome in modelos:
        linhas = [r for r in registros if r["modelo"] == nome]
        mae = np.mean([r["mae"] for r in linhas])
        rae = np.mean([r["rae"] for r in linhas])
        rmse = np.mean([r["rmse"] for r in linhas])
        r2 = np.mean([r["r2"] for r in linhas])
        print(f"{nome:<20} {mae:8.3f} {rae:8.3f} {rmse:8.3f} {r2:8.3f}")


def main():
    print("Carregando dataset do banco...", flush=True)
    dados = montar_sequencias()
    df = dados["df"]
    y = dados["y"]
    janela = dados["janela"]
    X_seq = dados["X_seq"]
    X_ctx = dados["X_ctx"]

    semanas = df["semana_inicio"].to_numpy()
    unicas = np.sort(np.unique(semanas))
    print(f"Dataset pronto: {len(y)} exemplos | {len(unicas)} semanas | janela={janela}", flush=True)

    registros = []

    for rodada, sem_treino, sem_teste in _dividir_rodadas_temporais(unicas):
        treino = np.isin(semanas, sem_treino)
        teste = np.isin(semanas, sem_teste)
        print(f"\nRodada {rodada}/{N_SPLITS} (treino={int(treino.sum())}, teste={int(teste.sum())})...", flush=True)

        seq_media = X_seq[treino].mean(axis=(0, 1), keepdims=True)
        seq_desvio = X_seq[treino].std(axis=(0, 1), keepdims=True)
        seq_desvio[seq_desvio == 0] = 1.0
        X_seq_n = (X_seq - seq_media) / seq_desvio

        ctx_media = X_ctx[treino].mean(axis=0)
        ctx_desvio = X_ctx[treino].std(axis=0)
        ctx_desvio[ctx_desvio == 0] = 1.0
        X_ctx_n = (X_ctx - ctx_media) / ctx_desvio

        media_y = y[treino].mean()
        desvio_y = y[treino].std() or 1.0
        y_n = (y - media_y) / desvio_y

        X_2d = np.hstack([X_seq_n.reshape(len(X_seq_n), -1), X_ctx_n])

        seq_treino, ctx_treino = _tensor(X_seq_n[treino]), _tensor(X_ctx_n[treino])
        seq_teste, ctx_teste = _tensor(X_seq_n[teste]), _tensor(X_ctx_n[teste])
        x2d_treino, x2d_teste = _tensor(X_2d[treino]), _tensor(X_2d[teste])
        y_treino = _tensor(y_n[treino])

        prev_lin = _prever_regressao_linear(X_2d[treino], y_n[treino], X_2d[teste]) * desvio_y + media_y
        prev_mlp = _prever(_treinar(MLP(X_2d.shape[1]), (x2d_treino,), y_treino), (x2d_teste,)) * desvio_y + media_y
        prev_rnn = _prever(_treinar(GRU(X_ctx.shape[1]), (seq_treino, ctx_treino), y_treino), (seq_teste, ctx_teste)) * desvio_y + media_y
        prev_base = X_ctx[teste, 0]

        for nome, prev in (
            ("Regressao Linear", prev_lin),
            ("MLP", prev_mlp),
            ("RNN (GRU)", prev_rnn),
            ("Baseline (media4)", prev_base),
        ):
            mae, rae, rmse, r2 = _metricas(y[teste], prev)
            registros.append({"rodada": rodada, "modelo": nome, "mae": mae, "rae": rae, "rmse": rmse, "r2": r2})

    print("\n--- Métricas por rodada ---")
    print(f"{'rodada':>6} {'modelo':<20} {'MAE':>8} {'RAE':>8} {'RMSE':>8} {'R2':>8}")
    for r in registros:
        print(f"{r['rodada']:>6} {r['modelo']:<20} {r['mae']:8.3f} {r['rae']:8.3f} {r['rmse']:8.3f} {r['r2']:8.3f}")

    _imprimir_resumo("Média das 5 rodadas", registros)
    _imprimir_resumo("Média das rodadas 3 a 5 (histórico consolidado)", [r for r in registros if r["rodada"] >= 3])


if __name__ == "__main__":
    main()
