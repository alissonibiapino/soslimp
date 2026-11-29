"""Compara Regressão Linear, MLP e RNN (GRU) na previsão de demanda semanal.

Todos os modelos recebem a mesma informação do dataset de produção:
as 12 semanas anteriores de vendas mais o contexto estático da semana-alvo
(médias, sazonalidade, preço, one-hot).
Avaliação em 5 rodadas temporais crescentes (expanding window), exibindo
métricas por rodada, média das 5 rodadas e média das rodadas 3 a 5.

Como usar:
    python backend/experimentos/comparar_rnn_mlp_producao.py
"""
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ml.dataset import montar_sequencias

SEMENTE = 42
EPOCHS = 200
N_SPLITS = 5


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
    """Equivalente ao TimeSeriesSplit: janelas crescentes no tempo."""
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
