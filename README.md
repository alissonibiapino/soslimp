<p align="center">
  <img src="frontend/assets/img/logo_soslimp.png" alt="SOSLimp" width="240" />
</p>

# SOSLimp PDV

Sistema de PDV com controle de estoque e previsão de demanda para a empresa fictícia **SOSLimp** (produtos de limpeza).
Projeto Integrador III — Big Data para Negócios, Fatec Ipiranga, 3º semestre de 2026.

## O que o sistema faz

- **PDV:** catálogo, carrinho, pagamento (Pix, dinheiro, débito, crédito) e baixa automática de estoque.
- **Recomendações:** produtos comprados juntos, via grafo (Neo4j).
- **Estoque e caixa:** saldo por loja, estoque mínimo, alertas de reposição, abertura e fechamento de caixa.
- **Previsão de demanda:** rede neural (MLP) estima os dias restantes de estoque e o risco de ruptura (`CRITICO`, `ATENCAO`, `OK`).
- **Data Warehouse:** ETL do banco transacional para um esquema estrela, usado em dashboards no Power BI.

## Arquitetura

```mermaid
flowchart LR
    UI[Frontend] -->|REST| API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> NEO[(Neo4j)]
    PG -->|ETL| DW[(Data Warehouse)]
    DW --> ML[MLP scikit-learn]
    ML --> API
    DW --> BI[Power BI]
```

**Stack:** Python 3.12 · FastAPI · PostgreSQL · Neo4j · scikit-learn · HTML/CSS/JS · Docker Compose

## Como rodar

```bash
# 1. Ambiente (na pasta backend/)
python -m venv venv
venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt

# 2. Crie backend/.env (veja backend/.env.example ou a lista abaixo)
#    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, NEO4J_USER, NEO4J_PASSWORD, PG_EMAIL, PG_PASSWORD

# 3. Gere os dados sintéticos e suba os bancos
python database/gerador/gerar_vendas.py
docker compose up -d

# 4. Inicie a API
uvicorn main:app --reload      # http://127.0.0.1:8000/docs
```

Abra `frontend/index.html` com o Live Server na porta **5500** (exigência do CORS).
Para treinar a previsão, clique em **Retreinar previsão** na tela de estoque ou chame `POST /previsao/treinar`.

**Login de demonstração:** `well` / `1234` (administrador) · `carol` / `1234` (vendedora)

## Estrutura

| Pasta | Conteúdo |
| --- | --- |
| `backend/` | API, scripts SQL do banco, gerador de dados, modelo de ML e experimentos |
| `frontend/` | Interface web do PDV |
| `docs/` | Imagens e documentação |
| `legacy/` | Versão anterior (Projeto Integrador II) |

## Telas

![PDV](docs/img/pdv.png)
![Estoque com previsão](docs/img/estoque-previsao.png)

## Limitações

Projeto acadêmico: senhas em texto puro, autenticação simplificada, dados sintéticos, sem testes automatizados e sem os dashboards do Power BI versionados.

## Equipe

Alisson Ibiapino da Silva · Luiz Ângelo Pinto Ferreira · Vinícius Fernandes

**Orientadora:** Profa. Roberta Kelly Bondade de Caldas Cavalcanti — Fatec Ipiranga, Projeto Integrador III
