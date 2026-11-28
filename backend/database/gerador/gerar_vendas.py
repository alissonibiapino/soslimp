#!/usr/bin/env python3
"""Gerador de vendas sintéticas do SOSLimp (Projeto Integrador III) - Versão Tunada (6 Anos).

Gera 72 meses (6 anos: 2020 a 2026) de vendas, movimentações e estoque final em CSV,
incluindo comportamentos reais:
  1. Pandemia (2020-2022): explosão de Álcool, Água Sanitária e Desinfetantes.
  2. Inauguração da Loja 2 há 3 anos (Nov/2023) com curva de maturação (ramp-up).
  3. Férias escolares (Jan, Jul, fim de Dez): queda de fluxo por proximidade às escolas.
  4. Feriados nacionais (queda brusca) e antecipação na véspera (+12%).
  5. Clima/Temperatura diária: dias de calor (>26°C) disparam vendas para lava-rápidos (linha automotiva).
  6. Ciclos de pagamento (início do mês forte vs. fim do mês fraco).
  7. Evolução histórica do PIX (de 5% no lançamento em 2020 até 40% em 2026).
  8. Surto de Dengue (Verão/Outono de 2024): pico em Água Sanitária e Desinfetantes.
  9. Choques semanais independentes: semanas variam sem carregar automaticamente
     a força da semana anterior; clima e sazonalidade continuam tendo memória.
"""
import bisect
import csv
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

# =============================================================================
# 1. PARÂMETROS E PREMISSAS DO GERADOR
# =============================================================================
SEED = 67
DATA_INICIO = date(2020, 1, 1)          # Início fixo do histórico
DATA_FIM = date.today() - timedelta(days=1)            # Data final fixa para reprodutibilidadeMESES = 72                              # 6 anos de histórico (Nov/2020 a Nov/2026)

# Inauguração da Loja 2 (aberta há exatos 3 anos antes de DATA_FIM)
DATA_ABERTURA_LOJA_2 = date(2023, 11, 3)
DIAS_MATURACAO_LOJA_2 = 180             # 6 meses para a Loja 2 atingir 100% do seu potencial

# Volume e ticket alvo nos últimos 12 meses (com as duas lojas maduras)
PEDIDOS_MES = 630
TICKET_ALVO = 14.00
PARTICIPACAO_LOJA = {1: 0.55, 2: 0.45}

# Dinâmica macro da demanda
TENDENCIA_ANUAL = 0.05                  # Crescimento orgânico de ~5% ao ano
CHOQUE_SEMANAL_SIGMA = 0.12             # Volatilidade semanal independente (lognormal)
RUIDO_DIARIO_FORMA = 25
INFLACAO_ANUAL = 0.045                  # Reajuste de preços todo dia 1º de janeiro

# Sazonalidade mensal base (já considerando queda nas férias escolares de Jan e Jul)
FATOR_MES = {
    1: 0.82,   # Janeiro: Férias escolares (movimento fraco perto das escolas)
    2: 1.04,   # Fevereiro: Volta às aulas (escolas comprando material de limpeza)
    3: 1.02,
    4: 1.00,
    5: 0.96,
    6: 1.02,
    7: 0.88,   # Julho: Recesso escolar de inverno (queda de fluxo nas lojas)
    8: 1.04,   # Agosto: Retorno do 2º semestre escolar
    9: 0.95,
    10: 1.02,
    11: 1.12,  # Novembro: Black Friday e preparação de fim de ano
    12: 1.13,  # Dezembro: Faxina de fim de ano (1ª quinzena forte, 2ª quinzena férias)
}

FATOR_DIA_SEMANA = {0: .85, 1: .95, 2: .95, 3: 1.00, 4: 1.15, 5: 1.20, 6: .60}
BLACK_FRIDAY = (11, 20, 30, 1.20)
NATAL = (12, 10, 23, 1.18)

# Feriados Nacionais Fixos (mês, dia)
FERIADOS_FIXOS = {
    (1, 1),    # Confraternização Universal
    (4, 21),   # Tiradentes
    (5, 1),    # Dia do Trabalho
    (9, 7),    # Independência do Brasil
    (10, 12),  # Nossa Senhora Aparecida
    (11, 2),   # Finados
    (11, 15),  # Proclamação da República
    (11, 20),  # Consciência Negra
    (12, 25),  # Natal
}

# Clima: Temperatura máxima média mensal de São Paulo (°C - referência histórica INMET)
TEMP_MAX_MEDIA_MES = {
    1: 28.5, 2: 29.0, 3: 28.0, 4: 26.0, 5: 23.0, 6: 21.5,
    7: 21.5, 8: 23.5, 9: 25.0, 10: 26.5, 11: 27.0, 12: 28.0
}

# Pedidos: itens por pedido e quantidade por item
P_ITENS = [(1, .78), (2, .17), (3, .05)]
P_ITENS_PICO = [(1, .70), (2, .22), (3, .08)]
P_QTD2 = 0.07
P_RECOMENDACAO = 0.05

# Afinidade de cesta (kits reais de limpeza para alimentar recomendações no Neo4j)
AFINIDADE_PRODUTO = {
    # Kit Louça e Cozinha
    "Detergente 500ml": {"Esponja Dupla Face": 10.0, "Limpa Alumínio 500ml": 7.0, "Desengordurante 400ml": 6.0, "Pano Multiuso": 5.0},
    "Detergente 500ml alta eficiência": {"Esponja Dupla Face": 10.0, "Desengordurante 400ml": 8.0, "Limpa Alumínio 500ml": 6.0},
    "Detergente 5L": {"Esponja Dupla Face": 8.0, "Desengordurante 5L": 9.0, "Água Sanitária 5L": 6.0},
    "Esponja Dupla Face": {"Detergente 500ml": 9.0, "Detergente 500ml alta eficiência": 8.0, "Limpa Alumínio 500ml": 8.0},
    "Limpa Alumínio 500ml": {"Esponja Dupla Face": 12.0, "Detergente 500ml": 7.0, "Desengordurante 400ml": 6.0},
    "Desengordurante 400ml": {"Esponja Dupla Face": 9.0, "Limpador Multiuso 500ml": 7.0, "Pano Multiuso": 6.0},
    "Desengordurante 1L": {"Limpador Multiuso 1L": 8.0, "Esponja Dupla Face": 7.0, "Pano Multiuso": 6.0},
    "Desengordurante 5L": {"Detergente 5L": 10.0, "Água Sanitária 5L": 8.0, "Desinfetante 5L": 7.0},

    # Kit Lavanderia
    "Sabão em Pó 1kg": {"Amaciante 1L": 12.0, "Amaciante Concentrado 500ml": 8.0, "Água Sanitária 1L": 5.0},
    "Sabão em Pó 2kg": {"Amaciante 2L": 12.0, "Amaciante Concentrado 500ml": 8.0, "Água Sanitária 1L": 5.0},
    "Sabão Líquido 1L": {"Amaciante 1L": 10.0, "Amaciante Concentrado 500ml": 11.0},
    "Sabão Líquido 3L": {"Amaciante 2L": 11.0, "Amaciante Concentrado 500ml": 9.0},
    "Sabão Líquido 5L": {"Amaciante 5L": 12.0, "Água Sanitária 5L": 7.0},
    "Amaciante 1L": {"Sabão em Pó 1kg": 11.0, "Sabão Líquido 1L": 10.0},
    "Amaciante 2L": {"Sabão em Pó 2kg": 11.0, "Sabão Líquido 3L": 9.0, "Sabão em Pó 1kg": 7.0},
    "Amaciante 5L": {"Sabão Líquido 5L": 12.0, "Sabão em Pó 2kg": 8.0},
    "Amaciante Concentrado 500ml": {"Sabão Líquido 1L": 11.0, "Sabão em Pó 1kg": 9.0},

    # Kit Faxina Pesada, Pisos e Banheiro
    "Vassoura": {"Rodo 40cm": 15.0, "Pano Multiuso": 10.0, "Desinfetante 2L": 6.0},
    "Rodo 40cm": {"Vassoura": 15.0, "Pano Multiuso": 12.0, "Desinfetante 2L": 6.0},
    "Pano Multiuso": {"Rodo 40cm": 9.0, "Limpador Multiuso 500ml": 8.0, "Limpa Vidros 500ml": 7.0},
    "Desinfetante 1L": {"Água Sanitária 1L": 8.0, "Odorizador Spray": 7.0, "Pano Multiuso": 6.0},
    "Desinfetante 2L": {"Água Sanitária 1L": 8.0, "Odorizador Gel": 7.0, "Rodo 40cm": 6.0},
    "Desinfetante 3L": {"Água Sanitária 5L": 9.0, "Odorizador Spray": 7.0, "Rodo 40cm": 6.0},
    "Desinfetante 5L": {"Água Sanitária 5L": 10.0, "Detergente 5L": 7.0, "Desengordurante 5L": 6.0},
    "Água Sanitária 1L": {"Desinfetante 1L": 8.0, "Sabão em Pó 1kg": 6.0, "Esponja Dupla Face": 5.0},
    "Água Sanitária 5L": {"Desinfetante 5L": 10.0, "Limpa Pedra 2L": 8.0, "Desengordurante 5L": 6.0},
    "Removedor 1L": {"Limpa Pedra 2L": 12.0, "Água Sanitária 1L": 7.0, "Pano Multiuso": 7.0},
    "Limpa Pedra 2L": {"Removedor 1L": 12.0, "Água Sanitária 5L": 9.0, "Vassoura": 8.0},

    # Kit Superfícies, Vidros e Ambientes
    "Limpador Multiuso 500ml": {"Pano Multiuso": 10.0, "Limpa Vidros 500ml": 9.0, "Desengordurante 400ml": 6.0},
    "Limpador Multiuso 1L": {"Limpa Vidros 1L": 9.0, "Pano Multiuso": 9.0, "Desengordurante 1L": 7.0},
    "Multiuso 2L": {"Limpa Vidros 1L": 9.0, "Desinfetante 2L": 7.0, "Pano Multiuso": 8.0},
    "Multiuso Concentrado 500ml": {"Limpa Vidros 500ml": 9.0, "Pano Multiuso": 9.0},
    "Limpa Vidros 500ml": {"Pano Multiuso": 12.0, "Limpador Multiuso 500ml": 9.0, "Álcool 70% 1L": 5.0},
    "Limpa Vidros 1L": {"Pano Multiuso": 12.0, "Limpador Multiuso 1L": 9.0, "Shampoo Automotivo 1L": 8.0},
    "Odorizador Spray": {"Desinfetante 1L": 9.0, "Odorizador Gel": 8.0, "Limpador Multiuso 500ml": 6.0},
    "Odorizador Gel": {"Odorizador Spray": 10.0, "Desinfetante 2L": 8.0},
    "Odorizador Automático": {"Odorizador Spray": 10.0, "Odorizador Gel": 8.0, "Desinfetante 2L": 6.0},

    # Kit Automotivo
    "Shampoo Automotivo 1L": {"Limpa Vidros 500ml": 12.0, "Limpa Vidros 1L": 10.0, "Pano Multiuso": 10.0},

    # Kit Higiene e Assepsia
    "Álcool 70% 1L": {"Sabonete Antibacteriano": 8.0, "Pano Multiuso": 6.0, "Álcool Gel 500ml": 6.0},
    "Álcool 92% 1L": {"Pano Multiuso": 9.0, "Limpa Vidros 500ml": 7.0, "Removedor 1L": 6.0},
    "Álcool Gel 500ml": {"Sabonete Antibacteriano": 11.0, "Sabonete Líquido 500ml": 9.0, "Álcool 70% 1L": 6.0},
    "Sabonete Antibacteriano": {"Álcool Gel 500ml": 10.0, "Sabonete Líquido 500ml": 9.0, "Álcool 70% 1L": 6.0},
    "Sabonete Líquido 500ml": {"Sabonete Antibacteriano": 10.0, "Álcool Gel 500ml": 8.0, "Odorizador Gel": 6.0},
}

# Perfil distinto por loja x categoria (interação não-linear para a MLP)
# Categorias: 2=Amaciante, 3=Automotivo, 8=Limpeza Pesada, 9=Limpeza Leve, 13=Sabão em Pó, 14=Sabão Líquido
PERFIL_LOJA_CAT = {
    1: {3: 1.25, 8: 1.20, 7: 1.15},
    2: {2: 1.25, 9: 1.20, 13: 1.25, 14: 1.20, 8: 0.80},
}

# Popularidade base calibrada pelo giro típico de limpeza no varejo brasileiro (ABRAS/Scanntech/Kantar)
POPULARIDADE = {
    "Detergente 500ml": 9.5, "Água Sanitária 1L": 8.5, "Desinfetante 1L": 8.0,
    "Limpador Multiuso 500ml": 7.5, "Sabão em Pó 1kg": 7.0, "Amaciante 1L": 6.5,
    "Esponja Dupla Face": 6.5, "Álcool 70% 1L": 5.5, "Pano Multiuso": 5.5,
    "Sabão Líquido 1L": 5.5, "Detergente 500ml alta eficiência": 5.0,
    "Desinfetante 2L": 5.0, "Limpa Vidros 500ml": 4.5, "Amaciante 2L": 4.5,
    "Sabão em Pó 2kg": 4.0, "Limpador Multiuso 1L": 4.0,
    "Amaciante Concentrado 500ml": 3.5, "Água Sanitária 5L": 3.5,
    "Desinfetante 5L": 3.5, "Detergente 5L": 3.5, "Desinfetante 3L": 3.0,
    "Sabonete Antibacteriano": 3.0, "Sabonete Líquido 500ml": 3.0,
    "Odorizador Spray": 3.0, "Desengordurante 400ml": 2.8, "Desengordurante 1L": 2.5,
    "Álcool Gel 500ml": 2.5, "Vassoura": 2.5, "Rodo 40cm": 2.5,
    "Sabão Líquido 3L": 2.5, "Shampoo Automotivo 1L": 2.2,
}

SAZONALIDADE_PRODUTO = [
    ("Álcool", 0.28, 7), ("Amaciante", 0.22, 6), ("Sabão", 0.16, 6),
    ("Odorizador", 0.25, 12), ("Desinfetante", 0.22, 1), ("Água Sanitária", 0.22, 1),
    ("Removedor", 0.25, 12), ("Limpa Pedra", 0.28, 11), ("Shampoo Automotivo", 0.30, 1),
]

# Parâmetros de Estoque
REVISAO_DIA_SEMANA = 0
PRAZO_ENTREGA = (2, 5)
COBERTURA_MINIMO_DIAS = 10
COBERTURA_REPOSICAO_DIAS = 14
MINIMO_PISO = 6

# Cenário final de teste para o frontend
N_ZERADOS = (2, 3)
PCT_CRITICO = 0.10
PCT_BAIXO = 0.15

# Cadastro de colaboradores
COLAB_LOJA = {1: [1, 2], 2: [3]}
ADMISSAO = {1: date(2000, 1, 1), 2: date(2022, 7, 4), 3: date(2024, 2, 10)}
COLAB_DONO = 1
FRAGRANCIA_PADRAO = 18

BASE = Path(__file__).resolve().parent
SQL_02 = BASE.parent / "gerar_banco" / "02_dados_iniciais.sql"
SAIDA = BASE.parent / "gerar_banco" / "dados"


# =============================================================================
# 2. LEITURA DO CADASTRO (02_dados_iniciais.sql)
# =============================================================================
def ler_cadastro():
    txt = SQL_02.read_text(encoding="utf-8")
    bloco = txt.split("INSERT INTO produto (", 1)[1].split("INSERT INTO fragrancia", 1)[0]
    linhas = re.findall(r"\((\d+), '([^']*)', '([^']*)', '([^']*)', ([\d.]+), '([^']*)'\)", bloco)
    produtos = []
    for i, (c, n, d_prod, _m, p, _u) in enumerate(linhas):
        nome_lower = (n + " " + d_prod).lower()
        # Identifica produtos automotivos / lava-rápido por categoria ou palavras-chave
        eh_auto = any(termo in nome_lower for termo in [
            "auto", "carro", "veic", "pneu", "silicone", "cera", "shampoo", "limpa vidros", "pano microfibra"
        ])
        produtos.append({
            "cod": i + 1, "cat": int(c), "nome": n, "preco": float(p), "automotivo": eh_auto
        })
    assert len(produtos) == 43, f"esperava 43 produtos, li {len(produtos)}"

    bloco = txt.split("INSERT INTO produto_fragrancia VALUES", 1)[1].split("-- SELECTS", 1)[0]
    frag = defaultdict(list)
    for p, f in re.findall(r"\((\d+), (\d+)\)", bloco):
        frag[int(p)].append(int(f))
    return produtos, frag


# =============================================================================
# 3. REGRAS DE CALENDÁRIO, CLIMA, PANDEMIA E LOJAS
# =============================================================================
def normalizar(d):
    media = sum(d.values()) / len(d)
    return {k: v / media for k, v in d.items()}


MES = normalizar(FATOR_MES)
DIA = normalizar(FATOR_DIA_SEMANA)


def gerar_serie_temperaturas(dias, rng):
    """Simula a temperatura máxima diária (°C) com memória climática de 3 dias (ondas de calor/frio)."""
    temperaturas = {}
    desvio_ontem = 0.0
    for d in dias:
        media_mes = TEMP_MAX_MEDIA_MES[d.month]
        # Onda climática: 65% do desvio do dia anterior se mantém hoje
        desvio_hoje = 0.65 * desvio_ontem + rng.normal(0, 2.2)
        temperaturas[d] = round(media_mes + desvio_hoje, 1)
        desvio_ontem = desvio_hoje
    return temperaturas


def participacao_loja_no_dia(cod_loja, d):
    """Retorna a fatia de demanda da loja no dia (considerando abertura da Loja 2 há 3 anos)."""
    if cod_loja == 1:
        return PARTICIPACAO_LOJA[1]
    
    # Loja 2: Fechada antes da inauguração
    if d < DATA_ABERTURA_LOJA_2:
        return 0.0
    
    # Curva de ramp-up nos primeiros 6 meses de vida da Loja 2 (começa em 40% e vai até 100%)
    dias_aberta = (d - DATA_ABERTURA_LOJA_2).days
    if dias_aberta < DIAS_MATURACAO_LOJA_2:
        fator_maturacao = 0.40 + 0.60 * (dias_aberta / DIAS_MATURACAO_LOJA_2)
        return PARTICIPACAO_LOJA[2] * fator_maturacao
        
    return PARTICIPACAO_LOJA[2]


def fator_dia(d):
    """Calcula o multiplicador de movimento do dia (Tendência, Férias, Salário, Feriados e Datas)."""
    anos = (d - DATA_FIM).days / 365.25
    f = (1 + TENDENCIA_ANUAL) ** anos * MES[d.month] * DIA[d.weekday()]

    # 1. Efeito Salário / 5º dia útil (início do mês forte, fim de mês fraco)
    if 1 <= d.day <= 10:
        f *= 1.12
    elif d.day >= 24 and d.month not in (11, 12):
        f *= 0.90

    # 2. Férias escolares de fim de ano (após 15 de dezembro as escolas ao redor fecham)
    if d.month == 12 and d.day >= 16:
        f *= 0.92

    # 3. Datas comerciais (Black Friday e Natal)
    for m, ini, fim, k in (BLACK_FRIDAY, NATAL):
        if d.month == m and ini <= d.day <= fim:
            f *= k

    # 4. Feriados Nacionais e Vésperas
    amanha = d + timedelta(days=1)
    if (d.month, d.day) in FERIADOS_FIXOS:
        f *= 0.15  # Feriado: queda drástica de movimento
    elif (amanha.month, amanha.day) in FERIADOS_FIXOS:
        f *= 1.12  # Véspera de feriado: clientes antecipam compras

    return f


def probabilidades_pagamento_no_dia(d):
    """Evolução histórica do PIX (lançado em Nov/2020) frente ao dinheiro e cartões."""
    # Códigos: 1 = DÉBITO, 2 = CRÉDITO, 3 = PIX, 4 = DINHEIRO
    progresso_anos = max(0.0, min(1.0, (d - date(2020, 11, 1)).days / (6 * 365.25)))
    
    p_pix = 0.05 + 0.35 * progresso_anos        # Sobe de 5% em 2020 para 40% em 2026
    p_dinheiro = 0.38 - 0.23 * progresso_anos   # Cai de 38% em 2020 para 15% em 2026
    p_debito = 0.32 - 0.07 * progresso_anos     # Ajusta de 32% para 25%
    p_credito = 1.0 - (p_pix + p_dinheiro + p_debito)
    return [1, 2, 3, 4], [p_debito, p_credito, p_pix, p_dinheiro]


def fator_preco(d):
    return (1 + INFLACAO_ANUAL) ** -(DATA_FIM.year - d.year)


def gerar_historico_precos(produtos, dias, rng):
    """Gera série histórica de preços por produto com reajustes graduais de poucos centavos."""
    datas_por_prod = {}
    precos_por_prod = {}
    eventos = []  # (data_alteracao, cod_produto, preco_novo)
    precos_iniciais = {}

    meses = sorted({(d.year, d.month) for d in dias})
    for p in produtos:
        cod = p["cod"]
        preco_final = p["preco"]
        preco_ini = max(0.50, round(preco_final * fator_preco(DATA_INICIO) * 20) / 20)
        precos_iniciais[cod] = preco_ini

        datas = [DATA_INICIO]
        precos = [preco_ini]
        atual = preco_ini

        for ano, mes in meses:
            if (ano, mes) == (DATA_INICIO.year, DATA_INICIO.month):
                continue
            dia_mes = int(rng.integers(2, 26))
            d_evento = min(DATA_FIM, date(ano, mes, dia_mes))
            if d_evento <= datas[-1]:
                continue

            novo = atual
            if mes == 1:
                # Reajuste anual de inflação + pequeno ruído em centavos
                delta_ruido = float(rng.choice([-0.10, -0.05, 0.0, 0.05, 0.10, 0.15]))
                novo = round((atual * (1 + INFLACAO_ANUAL) + delta_ruido) * 20) / 20
            elif rng.random() < 0.22:
                # Pequenos ajustes ocasionais de poucos centavos ao longo do ano
                delta = float(rng.choice([-0.15, -0.10, -0.05, 0.05, 0.10, 0.15, 0.20],
                                         p=[0.08, 0.12, 0.15, 0.20, 0.20, 0.15, 0.10]))
                novo = round((atual + delta) * 20) / 20

            novo = max(0.50, novo)
            if novo != atual:
                datas.append(d_evento)
                precos.append(novo)
                eventos.append((d_evento, cod, novo))
                atual = novo

        # Garante que o preço termine exatamente igual ao cadastro atual (02_dados_iniciais.sql)
        if atual != preco_final:
            d_ajuste = DATA_FIM - timedelta(days=int(rng.integers(5, 25)))
            if d_ajuste <= datas[-1]:
                d_ajuste = DATA_FIM
            datas.append(d_ajuste)
            precos.append(preco_final)
            eventos.append((d_ajuste, cod, preco_final))

        datas_por_prod[cod] = datas
        precos_por_prod[cod] = precos

    eventos.sort(key=lambda e: (e[0], e[1]))
    return datas_por_prod, precos_por_prod, precos_iniciais, eventos


def preco_vigente(datas_por_prod, precos_por_prod, cod, d):
    idx = bisect.bisect_right(datas_por_prod[cod], d) - 1
    return precos_por_prod[cod][max(0, idx)]


def pesos_produtos_base(produtos, gama):
    """Calcula os pesos mensais base de cada produto com sazonalidade não-linear."""
    pop = np.array([POPULARIDADE.get(p["nome"], 1.0) for p in produtos])
    preco = np.array([p["preco"] for p in produtos])
    base = pop * preco ** (-gama)
    por_mes = {}
    for m in range(1, 13):
        sz = np.ones(len(produtos))
        for i, p in enumerate(produtos):
            for chave, amp, pico in SAZONALIDADE_PRODUTO:
                if chave in p["nome"]:
                    angulo = 2 * math.pi * (m - pico) / 12
                    sz[i] = 1 + amp * math.cos(angulo) + 0.35 * amp * math.cos(2 * angulo)
                    break
        w = base * sz
        por_mes[m] = w / w.sum()
    media = base / base.sum()
    return por_mes, media


def ajustar_pesos_no_dia(pesos_mes_atual, produtos, d, temp_max, datas_p, precos_p):
    """Ajusta probabilidades dos produtos conforme Pandemia, Calor, Dengue e preço vigente."""
    w = pesos_mes_atual.copy()

    for i, p in enumerate(produtos):
        nome = p["nome"]

        # 1. EFEITO PANDEMIA (2020 a meados de 2022)
        if d.year <= 2022:
            intensidade_pandemia = max(0.0, (date(2022, 8, 1) - d).days / 600.0)
            if "Álcool" in nome or "Antibacteriano" in nome:
                w[i] *= (1.0 + 1.60 * intensidade_pandemia)  # Até 2.6x mais venda no auge
            elif "Água Sanitária" in nome or "Desinfetante" in nome:
                w[i] *= (1.0 + 0.70 * intensidade_pandemia)  # Até 1.7x mais venda no auge

        # 2. EFEITO CALOR / LAVA-RÁPIDOS PRÓXIMOS (produtos automotivos e lavagem externa)
        if p["automotivo"]:
            if temp_max >= 28.0:
                w[i] *= 1.65  # Dias muito quentes de sol: lava-rápidos lotados
            elif temp_max >= 25.0:
                w[i] *= 1.25
            elif temp_max < 20.0:
                w[i] *= 0.65  # Dias frios/chuvosos: queda na lavagem automotiva

        # 3. SURTO DE DENGUE (Fev a Maio de 2024): corrida por Água Sanitária e Desinfetantes
        if d.year == 2024 and 2 <= d.month <= 5:
            if "Água Sanitária" in nome or "Desinfetante" in nome or "Odorizador" in nome:
                w[i] *= 1.35

        # 4. ELASTICIDADE SUAVE AO PREÇO VIGENTE
        p_atual = preco_vigente(datas_p, precos_p, p["cod"], d)
        w[i] *= (p_atual / p["preco"]) ** -0.8

    return w / w.sum()


def calibrar_gama(produtos):
    itens = sum(n * p for n, p in P_ITENS)
    qtd = 1 + P_QTD2
    escala = (1 + INFLACAO_ANUAL) ** -0.5
    preco = np.array([p["preco"] for p in produtos]) * escala
    pop = np.array([POPULARIDADE.get(p["nome"], 1.0) for p in produtos])

    def ticket(g):
        w = pop * preco ** (-g)
        return itens * qtd * float((w * preco).sum() / w.sum())

    lo, hi = -1.0, 4.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ticket(mid) > TICKET_ALVO else (lo, mid)
    return (lo + hi) / 2


def hora_aleatoria(rng, d):
    u = rng.random()
    if u < .25:
        h = 8 + rng.random() * 3
    elif u < .55:
        h = 11 + rng.random() * 2
    elif u < .85:
        h = 14 + rng.random() * 3
    else:
        h = 18 + rng.random() * 2
    return datetime(d.year, d.month, d.day) + timedelta(hours=h)


# =============================================================================
# 4. SIMULAÇÃO PRINCIPAL
# =============================================================================
def simular():
    rng = np.random.default_rng(SEED)
    produtos, frag = ler_cadastro()
    n_prod = len(produtos)
    lojas = list(PARTICIPACAO_LOJA)

    data_inicio = DATA_INICIO
    dias = [data_inicio + timedelta(i) for i in range((DATA_FIM - data_inicio).days + 1)]

    temperaturas = gerar_serie_temperaturas(dias, rng)
    datas_p, precos_p, precos_ini, eventos_preco = gerar_historico_precos(produtos, dias, rng)
    gama = calibrar_gama(produtos)
    pesos_mes, pesos_medio = pesos_produtos_base(produtos, gama)
    idx_por_nome = {p["nome"]: i for i, p in enumerate(produtos)}

    # Calibra nível base de pedidos/dia para que os últimos 12 meses batam PEDIDOS_MES * 12
    ultimos = [d for d in dias if d > DATA_FIM - timedelta(days=365)]
    base_dia = PEDIDOS_MES * 12 / sum(fator_dia(d) for d in ultimos)

    # Choques semanais independentes por loja.
    # Cada semana recebe um sorteio próprio: uma semana forte não torna a próxima
    # automaticamente forte. A distribuição lognormal mantém os multiplicadores
    # positivos e aproximadamente centrados em 1.
    #
    # IMPORTANTE: as semanas começam na segunda-feira, igual ao agrupamento
    # usado no script de previsão. Isso evita misturar dois choques numa mesma
    # semana de análise.
    inicio_semana = data_inicio - timedelta(days=data_inicio.weekday())
    n_sem = ((dias[-1] - inicio_semana).days // 7) + 1
    choque = {}
    for l in lojas:
        choque[l] = rng.lognormal(
            mean=-(CHOQUE_SEMANAL_SIGMA ** 2) / 2,
            sigma=CHOQUE_SEMANAL_SIGMA,
            size=n_sem
        )

    # Configuração de estoque mínimo e alvo
    itens_medio = sum(n * p for n, p in P_ITENS) * (1 + P_QTD2)
    estoque, minimo, alvo, pendente = {}, {}, {}, defaultdict(int)
    for l in lojas:
        for i, p in enumerate(produtos):
            taxa = base_dia * PARTICIPACAO_LOJA[l] * itens_medio * pesos_medio[i]
            k = (p["cod"], l)
            minimo[k] = max(MINIMO_PISO, math.ceil(taxa * COBERTURA_MINIMO_DIAS))
            alvo[k] = minimo[k] + max(12, math.ceil(taxa * COBERTURA_REPOSICAO_DIAS))
            # Loja 1 já começa com estoque; Loja 2 começa zerada e recebe na inauguração
            estoque[k] = alvo[k] if l == 1 else 0

    pedidos, itens, movs, perdidas = [], [], [], []
    caixas, movs_caixa = [], []
    ultimo_mov = {}
    n_venda = n_det = n_caixa = 0

    def mov(ts, k, tipo, qtd, cod_venda, motivo):
        movs.append((len(movs) + 1, k[0], k[1], tipo, qtd, cod_venda, motivo, ts))
        ultimo_mov[k] = ts

    # Estoque inicial da Loja 1 (Matriz) no dia 1 da simulação
    ini_loja1 = datetime(data_inicio.year, data_inicio.month, data_inicio.day, 7, 0)
    for k in estoque:
        if k[1] == 1:
            mov(ini_loja1, k, "ENTRADA", estoque[k], None, "Estoque inicial")

    chegadas = defaultdict(list)
    for d in dias:
        # 0) Inauguração da Loja 2: abastece o estoque inicial no dia de abertura
        if d == DATA_ABERTURA_LOJA_2:
            ts_abertura = datetime(d.year, d.month, d.day, 7, 0)
            for p in produtos:
                k = (p["cod"], 2)
                estoque[k] = alvo[k]
                mov(ts_abertura, k, "ENTRADA", estoque[k], None, "Estoque inicial (inauguração Loja 2)")

        # 1) Chegada de mercadoria dos fornecedores
        for (k, q) in chegadas.pop(d, []):
            estoque[k] += q
            pendente[k] -= q
            mov(datetime(d.year, d.month, d.day, 7), k, "ENTRADA", q, None, "Reposição (fornecedor)")

        # 2) Revisão semanal de estoque (toda segunda-feira para lojas já abertas)
        if d.weekday() == REVISAO_DIA_SEMANA and d != data_inicio:
            for k in estoque:
                cod_prod, cod_loja = k
                if cod_loja == 2 and d < DATA_ABERTURA_LOJA_2:
                    continue
                posicao = estoque[k] + pendente[k]
                if posicao <= minimo[k]:
                    q = alvo[k] - posicao
                    prazo = int(rng.integers(PRAZO_ENTREGA[0], PRAZO_ENTREGA[1] + 1))
                    chegadas[d + timedelta(days=prazo)].append((k, q))
                    pendente[k] += q

        # 3) Sorteio de pedidos do dia nas lojas ativas
        semana = (d - inicio_semana).days // 7
        temp_hoje = temperaturas[d]
        pesos_hoje = ajustar_pesos_no_dia(pesos_mes[d.month], produtos, d, temp_hoje, datas_p, precos_p)
        pesos_por_loja = {}
        for l in lojas:
            perfil = PERFIL_LOJA_CAT.get(l, {})
            w_l = np.array([pesos_hoje[i] * perfil.get(p["cat"], 1.0) for i, p in enumerate(produtos)])
            pesos_por_loja[l] = w_l / w_l.sum()

        eh_pico_cesta = (1 <= d.day <= 10) or (d.month == 11 and 20 <= d.day <= 30) or (d.month == 12 and 10 <= d.day <= 23)
        dist_itens = P_ITENS_PICO if eh_pico_cesta else P_ITENS
        formas_pag, probs_pag = probabilidades_pagamento_no_dia(d)

        # Em dias de muito calor (>27°C), o movimento geral também ganha um leve impulso (+5%)
        impulso_clima = 1.05 if temp_hoje >= 27.0 else (0.95 if temp_hoje < 19.0 else 1.0)

        candidatos = []
        caixa_dia = {}
        for l in lojas:
            part_loja = participacao_loja_no_dia(l, d)
            if part_loja <= 0:
                continue
            n_caixa += 1
            v_ini = float(rng.choice([100.0, 150.0, 200.0]))
            abertura = datetime(d.year, d.month, d.day, 7, 50) + timedelta(minutes=int(rng.integers(0, 16)))
            caixa_dia[l] = {
                "cod_caixa": n_caixa,
                "data_abertura": abertura,
                "valor_inicial": v_ini,
                "valor_atual": v_ini,
                "cod_loja": l,
            }
            media = base_dia * part_loja * fator_dia(d) * impulso_clima * choque[l][semana]
            media *= rng.gamma(RUIDO_DIARIO_FORMA, 1 / RUIDO_DIARIO_FORMA)
            for _ in range(int(rng.poisson(media))):
                candidatos.append((hora_aleatoria(rng, d), l))
        candidatos.sort(key=lambda c: c[0])

        for ts, l in candidatos:
            n_itens = int(rng.choice([n for n, _ in dist_itens], p=[p for _, p in dist_itens]))
            w_cesta = pesos_por_loja[l].copy()
            escolhidos = []
            for _ in range(n_itens):
                p_norm = w_cesta / w_cesta.sum()
                idx_esc = int(rng.choice(n_prod, p=p_norm))
                escolhidos.append(idx_esc)
                w_cesta[idx_esc] = 0.0
                afinidades = AFINIDADE_PRODUTO.get(produtos[idx_esc]["nome"], {})
                for nome_af, mult in afinidades.items():
                    j = idx_por_nome.get(nome_af)
                    if j is not None and w_cesta[j] > 0:
                        w_cesta[j] *= mult
            linhas = []
            for i in escolhidos:
                p = produtos[int(i)]
                qtd = 2 if rng.random() < P_QTD2 else 1
                k = (p["cod"], l)
                if estoque[k] < qtd:
                    perdidas.append((ts, l, p["cod"], qtd, estoque[k]))
                    continue
                linhas.append((p, qtd, k))
            if not linhas:
                continue

            n_venda += 1
            elegiveis = [c for c in COLAB_LOJA[l] if ADMISSAO[c] <= d] or [COLAB_DONO]
            colab = int(rng.choice(elegiveis))
            forma = int(rng.choice(formas_pag, p=probs_pag))
            total = 0.0
            for idx_item, (p, qtd, k) in enumerate(linhas):
                preco = preco_vigente(datas_p, precos_p, p["cod"], d)
                total += preco * qtd
                estoque[k] -= qtd
                n_det += 1
                f = frag.get(p["cod"])
                cod_frag = int(rng.choice(f)) if f else FRAGRANCIA_PADRAO
                # Recomendação só ocorre quando o cliente leva mais de 1 item no carrinho
                foi_recomendado = bool(idx_item > 0 and rng.random() < (P_RECOMENDACAO * 3))
                itens.append((n_det, p["cod"], qtd, preco, n_venda, cod_frag, foi_recomendado))
                mov(ts, k, "SAIDA", qtd, n_venda, None)
            total = round(total, 2)
            recebido = math.ceil(total / 10) * 10 if forma == 4 else total
            pedidos.append((n_venda, l, colab, forma, total, recebido, round(recebido - total, 2), ts))
            if forma == 4:
                cx = caixa_dia[l]
                cx["valor_atual"] = round(cx["valor_atual"] + total, 2)
                movs_caixa.append((len(movs_caixa) + 1, cx["cod_caixa"], total, ts, n_venda))

        for l in sorted(caixa_dia):
            cx = caixa_dia[l]
            quebra = float(rng.choice([-2.0, -1.0, -0.5, 0.5, 1.0, 2.0])) if rng.random() < 0.12 else 0.0
            valor_final = max(0.0, round(cx["valor_atual"] + quebra, 2))
            diferenca = round(valor_final - cx["valor_atual"], 2)
            caixas.append((
                cx["cod_caixa"], cx["data_abertura"], cx["valor_inicial"], cx["valor_atual"],
                valor_final, diferenca, "FECHADO", cx["cod_loja"],
            ))

    # 4) Cenário final de teste para o frontend (reduz alguns estoques para alerta)
    fim = datetime(DATA_FIM.year, DATA_FIM.month, DATA_FIM.day, 23, 59)
    chaves = list(estoque)
    ordem = rng.permutation(len(chaves))
    n_zer = int(rng.integers(N_ZERADOS[0], N_ZERADOS[1] + 1))
    n_crit = math.ceil(len(chaves) * PCT_CRITICO)
    n_baixo = math.ceil(len(chaves) * PCT_BAIXO)
    for pos, idx in enumerate(ordem):
        k = chaves[int(idx)]
        if pos < n_zer:
            novo = 0
        elif pos < n_zer + n_crit:
            novo = int(rng.integers(1, 6))
        elif pos < n_zer + n_crit + n_baixo:
            novo = int(rng.integers(6, 16))
        else:
            continue
        if novo < estoque[k]:
            mov(fim, k, "SAIDA", estoque[k] - novo, None, "Ajuste de inventário")
            estoque[k] = novo

    # Validação de integridade contábil do estoque
    saldo = defaultdict(int)
    for _, p, l, tipo, q, _, _, _ in movs:
        saldo[(p, l)] += q if tipo == "ENTRADA" else -q
    assert all(saldo[k] == estoque[k] for k in estoque), "movimentações não fecham com o estoque"
    assert all(v >= 0 for v in estoque.values()), "estoque negativo"

    estoque_final = [
        (k[0], k[1], estoque[k], minimo[k], ultimo_mov[k])
        for k in sorted(estoque, key=lambda x: (x[1], x[0]))
    ]
    meta = {
        "seed": SEED,
        "data_inicio": data_inicio.isoformat(),
        "data_fim": DATA_FIM.isoformat(),
        "data_abertura_loja_2": DATA_ABERTURA_LOJA_2.isoformat(),
        "gama_preco_calibrado": round(gama, 4),
        "base_pedidos_dia": round(base_dia, 3),
        "choque_semanal_sigma": CHOQUE_SEMANAL_SIGMA,
        "modelo_choque_semanal": "lognormal_independente_por_loja_semana",
        "inicio_semana": "segunda-feira",
        "pedidos": len(pedidos),
        "itens": len(itens),
        "vendas_perdidas": len(perdidas),
        "alteracoes_preco": len(eventos_preco),
        "caixas": len(caixas),
        "movimentacoes_caixa": len(movs_caixa),
    }
    return pedidos, itens, movs, perdidas, estoque_final, meta, produtos, precos_ini, eventos_preco, caixas, movs_caixa


# =============================================================================
# 5. GRAVAÇÃO DOS ARQUIVOS CSV
# =============================================================================
def fmt(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.2f}"
    return "" if v is None else v


def gravar(nome, cab, linhas):
    with open(SAIDA / nome, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cab)
        for r in linhas:
            w.writerow([fmt(v) for v in r])


def gravar_historico_precos_sql(precos_ini, eventos_preco):
    sql_10 = BASE.parent / "gerar_banco" / "10_historico_precos.sql"
    linhas = [
        "-- Histórico de alterações de preço gerado por gerar_vendas.py",
        "-- Executa UPDATEs em produto para disparar trg_log_alteracao_preco.",
        "BEGIN;",
        "",
        "ALTER TABLE produto DISABLE TRIGGER trg_log_alteracao_preco;",
    ]
    for cod, p_ini in sorted(precos_ini.items()):
        linhas.append(f"UPDATE produto SET preco_unitario = {p_ini:.2f} WHERE cod_produto = {cod};")
    linhas.append("ALTER TABLE produto ENABLE TRIGGER trg_log_alteracao_preco;")
    linhas.append("")
    for d_ev, cod, p_novo in eventos_preco:
        ts_str = f"{d_ev.isoformat()} 08:00:00"
        linhas.append(f"UPDATE produto SET preco_unitario = {p_novo:.2f} WHERE cod_produto = {cod};")
        linhas.append(
            f"UPDATE log_alteracao_preco SET alterado_em = '{ts_str}' "
            f"WHERE cod_log = currval(pg_get_serial_sequence('log_alteracao_preco', 'cod_log'));"
        )
    linhas.append("")
    linhas.append("COMMIT;")
    sql_10.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    pedidos, itens, movs, perdidas, est, meta, produtos, precos_ini, eventos_preco, caixas, movs_caixa = simular()

    gravar("registro_pedido.csv", ["cod_venda", "cod_loja", "cod_colaborador", "cod_forma_pag",
                                   "valor_total", "valor_recebido", "troco", "hora_do_registro"], pedidos)
    gravar("detalhes_pedido.csv", ["cod_detalhes", "cod_produto", "quantidade", "preco_unitario",
                                   "cod_venda", "cod_fragrancia", "is_recomendacao"], itens)
    gravar("movimentacao_estoque.csv", ["cod_movimentacao", "cod_produto", "cod_loja", "tipo_movimentacao",
                                        "quantidade", "cod_venda", "motivo", "data_movimentacao"], movs)
    gravar("estoque_final.csv", ["cod_produto", "cod_loja", "quantidade_atual", "estoque_minimo",
                                 "atualizado_em"], est)
    gravar("vendas_perdidas.csv", ["hora", "cod_loja", "cod_produto", "quantidade_pedida",
                                   "quantidade_em_estoque"], perdidas)
    gravar("caixa.csv", ["cod_caixa", "data_abertura", "valor_inicial", "valor_atual",
                         "valor_final", "diferenca", "status_caixa", "cod_loja"], caixas)
    gravar("movimentacao_caixa.csv", ["cod_movimentacao", "cod_caixa", "valor",
                                      "data_movimentacao", "cod_venda"], movs_caixa)
    (SAIDA / "parametros_usados.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    gravar_historico_precos_sql(precos_ini, eventos_preco)

    ult = datetime(DATA_FIM.year, DATA_FIM.month, DATA_FIM.day) - timedelta(days=365)
    p12 = [p for p in pedidos if p[7] > ult]
    print(f"Período: {meta['data_inicio']} a {meta['data_fim']} (6 anos | semente {SEED})")
    print(f"Inauguração Loja 2: {meta['data_abertura_loja_2']}")
    print(f"Pedidos totais: {len(pedidos):,} | Itens: {len(itens):,} | Caixas: {len(caixas):,} | Movs caixa: {len(movs_caixa):,} | Alterações de preço: {len(eventos_preco):,}")
    if p12:
        print(f"Últimos 12 meses: {len(p12) / 12:.0f} pedidos/mês | Ticket médio: R$ {sum(p[4] for p in p12) / len(p12):.2f}")
    else:
        print("Últimos 12 meses: nenhum pedido gerado.")
    print(f"Arquivos gravados com sucesso em: {SAIDA}")


if __name__ == "__main__":
    main()