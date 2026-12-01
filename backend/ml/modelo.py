import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.dataset import COLUNAS_CATEGORICAS, COLUNAS_NUMERICAS

PASTA_ARTEFATOS = Path(__file__).resolve().parent / "artefatos"
CAMINHO_MODELO = PASTA_ARTEFATOS / "modelo.joblib"
CAMINHO_METADADOS = PASTA_ARTEFATOS / "metadados.json"
SEMENTE = 42
SEMANAS_HOLDOUT = 8


def _criar_modelo():
    preprocessador = ColumnTransformer([
        ("num", StandardScaler(), COLUNAS_NUMERICAS),
        ("cat", OneHotEncoder(handle_unknown="ignore"), COLUNAS_CATEGORICAS),
    ])
    return make_pipeline(
        preprocessador,
        MLPRegressor(hidden_layer_sizes=(32, 16), max_iter=200, random_state=SEMENTE),
    )


def prever(modelo, X):
    return np.maximum(0.0, modelo.predict(X))


def treinar(X, y, semanas):
    y = np.asarray(y, dtype=float)
    semanas_unicas = np.sort(np.unique(semanas))

    if len(semanas_unicas) <= SEMANAS_HOLDOUT:
        raise ValueError("Histórico insuficiente para separar o holdout de 8 semanas.")

    holdout = np.isin(semanas, semanas_unicas[-SEMANAS_HOLDOUT:])
    treino = ~holdout

    modelo_holdout = _criar_modelo()
    modelo_holdout.fit(X.iloc[treino], y[treino])
    previsto = prever(modelo_holdout, X.iloc[holdout])

    metricas = {
        "mae": float(mean_absolute_error(y[holdout], previsto)),
        "rmse": float(root_mean_squared_error(y[holdout], previsto)),
        "semanas_holdout": SEMANAS_HOLDOUT,
    }

    modelo = _criar_modelo()
    modelo.fit(X, y)
    return modelo, {"metricas_holdout": metricas}


def salvar(modelo, metadados_treino, **metadados):
    PASTA_ARTEFATOS.mkdir(parents=True, exist_ok=True)
    joblib.dump(modelo, CAMINHO_MODELO)
    with open(CAMINHO_METADADOS, "w", encoding="utf-8") as arquivo:
        json.dump({**metadados_treino, **metadados}, arquivo, ensure_ascii=False, indent=2)


def carregar():
    if not CAMINHO_MODELO.exists() or not CAMINHO_METADADOS.exists():
        raise FileNotFoundError(
            "Modelo não treinado: execute POST /previsao/treinar antes de prever."
        )
    modelo = joblib.load(CAMINHO_MODELO)
    with open(CAMINHO_METADADOS, encoding="utf-8") as arquivo:
        metadados = json.load(arquivo)
    return modelo, metadados
