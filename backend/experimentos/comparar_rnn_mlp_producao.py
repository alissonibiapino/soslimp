"""Compara MLP e GRU na previsão de demanda semanal usando o dataset de produção.

Os dois modelos recebem a mesma informação: as 12 semanas anteriores de vendas
mais o contexto estático da semana-alvo (médias, sazonalidade, preço, one-hot).
Avaliação no mesmo holdout temporal das 8 semanas mais recentes.

Como usar:
    python backend/experimentos/comparar_rnn_mlp_producao.py
"""
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ml.dataset import JANELA_SEQUENCIA, montar_sequencias
from ml.modelo import SEMANAS_HOLDOUT

SEMENTE = 42
EPOCHS = 200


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
    holdout = np.isin(semanas, unicas[-SEMANAS_HOLDOUT:])
    treino = ~holdout
    if not treino.any() or not holdout.any():
        raise ValueError("Divisão treino/holdout vazia.")

    # Normaliza usando apenas o treino (sequência e contexto têm escalas diferentes).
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

    X_mlp = np.hstack([X_seq_n.reshape(len(X_seq_n), -1), X_ctx_n])

    seq_treino, ctx_treino = _tensor(X_seq_n[treino]), _tensor(X_ctx_n[treino])
    seq_teste, ctx_teste = _tensor(X_seq_n[holdout]), _tensor(X_ctx_n[holdout])
    mlp_treino, mlp_teste = _tensor(X_mlp[treino]), _tensor(X_mlp[holdout])
    y_treino = _tensor(y_n[treino])

    resultados = {}

    print(f"Dataset pronto ({len(y)} exemplos). Treinando MLP...", flush=True)
    modelo_mlp = _treinar(MLP(X_mlp.shape[1]), (mlp_treino,), y_treino)
    prev_mlp = _prever(modelo_mlp, (mlp_teste,)) * desvio_y + media_y
    resultados["MLP"] = _metricas(y[holdout], prev_mlp)

    print("Treinando GRU...", flush=True)
    modelo_gru = _treinar(GRU(X_ctx.shape[1]), (seq_treino, ctx_treino), y_treino)
    prev_gru = _prever(modelo_gru, (seq_teste, ctx_teste)) * desvio_y + media_y
    resultados["GRU"] = _metricas(y[holdout], prev_gru)

    # Baseline de referência: repetir a média das 4 semanas anteriores.
    prev_baseline = X_ctx[holdout, 0]
    resultados["Baseline (media4)"] = _metricas(y[holdout], prev_baseline)

    print(f"Dataset: {len(y)} exemplos | janela={janela} semanas | holdout={SEMANAS_HOLDOUT} semanas")
    print(f"Treino: {int(treino.sum())} | Holdout: {int(holdout.sum())}\n")
    print(f"{'modelo':<20} {'MAE':>8} {'RAE':>8} {'RMSE':>8} {'R2':>8}")
    for nome, (mae, rae, rmse, r2) in resultados.items():
        print(f"{nome:<20} {mae:8.3f} {rae:8.3f} {rmse:8.3f} {r2:8.3f}")

    vencedor = min(("MLP", "GRU"), key=lambda nome: resultados[nome][0])
    print(f"\nMelhor MAE entre MLP e GRU: {vencedor}")


if __name__ == "__main__":
    main()
