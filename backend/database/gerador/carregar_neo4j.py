#!/usr/bin/env python3
"""Carga inicial do grafo de recomendações no Neo4j a partir do cadastro e CSVs gerados."""
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
BACKEND = BASE.parent.parent
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")
from database.conn_neo4j import get_neo4j_session  # noqa: E402

SQL_02 = BASE.parent / "gerar_banco" / "02_dados_iniciais.sql"
DADOS = BASE.parent / "gerar_banco" / "dados"
LOTE = 1000


def ler_cadastro():
    txt = SQL_02.read_text(encoding="utf-8")

    bloco_prod = txt.split("INSERT INTO produto (", 1)[1].split("INSERT INTO fragrancia", 1)[0]
    linhas_prod = re.findall(r"\((\d+), '([^']*)', '([^']*)', '([^']*)', ([\d.]+), '([^']*)'\)", bloco_prod)
    produtos = [
        {"cod_produto": i + 1, "nome_produto": nome, "marca": marca}
        for i, (_, nome, _, marca, _, _) in enumerate(linhas_prod)
    ]

    bloco_frag = txt.split("INSERT INTO fragrancia (nome_fragrancia) VALUES", 1)[1].split("INSERT INTO produto_fragrancia", 1)[0]
    nomes_frag = re.findall(r"\('([^']*)'\)", bloco_frag)
    fragrancias = [
        {"cod_fragrancia": i + 1, "nome_fragrancia": nome}
        for i, nome in enumerate(nomes_frag)
    ]

    bloco_pf = txt.split("INSERT INTO produto_fragrancia VALUES", 1)[1].split("-- SELECTS", 1)[0]
    prod_frag = [
        {"cod_produto": int(p), "cod_fragrancia": int(f)}
        for p, f in re.findall(r"\((\d+), (\d+)\)", bloco_pf)
    ]
    return produtos, fragrancias, prod_frag


def ler_vendas_multi_item():
    datas = {}
    with open(DADOS / "registro_pedido.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            datas[int(r["cod_venda"])] = r["hora_do_registro"].replace(" ", "T")

    por_venda = defaultdict(list)
    with open(DADOS / "detalhes_pedido.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            por_venda[int(r["cod_venda"])].append({
                "cod_produto": int(r["cod_produto"]),
                "cod_fragrancia": int(r["cod_fragrancia"]),
            })

    itens_grafo = []
    for cod_venda, itens in por_venda.items():
        if len(itens) < 2:
            continue
        data_iso = datas.get(cod_venda, "")
        for it in itens:
            itens_grafo.append({
                "cod_venda": cod_venda,
                "data": data_iso,
                "cod_produto": it["cod_produto"],
                "cod_fragrancia": it["cod_fragrancia"],
            })
    return itens_grafo


def main():
    produtos, fragrancias, prod_frag = ler_cadastro()
    itens_grafo = ler_vendas_multi_item()

    with get_neo4j_session() as session:
        session.run("MATCH (v:Venda) DETACH DELETE v")
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (p:Produto) REQUIRE p.cod_produto IS UNIQUE")
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (f:Fragrancia) REQUIRE f.cod_fragrancia IS UNIQUE")
        session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (v:Venda) REQUIRE v.cod_venda IS UNIQUE")

        session.run("""
            UNWIND $rows AS row
            MERGE (p:Produto {cod_produto: row.cod_produto})
            ON CREATE SET p.nome = row.nome_produto, p.marca = row.marca
        """, rows=produtos)

        session.run("""
            UNWIND $rows AS row
            MERGE (f:Fragrancia {cod_fragrancia: row.cod_fragrancia})
            ON CREATE SET f.nome = row.nome_fragrancia
        """, rows=fragrancias)

        session.run("""
            UNWIND $rows AS row
            MATCH (p:Produto {cod_produto: row.cod_produto})
            MATCH (f:Fragrancia {cod_fragrancia: row.cod_fragrancia})
            MERGE (p)-[:TEM_FRAGRANCIA]->(f)
        """, rows=prod_frag)

        for i in range(0, len(itens_grafo), LOTE):
            lote = itens_grafo[i:i + LOTE]
            session.run("""
                UNWIND $rows AS row
                MERGE (v:Venda {cod_venda: row.cod_venda})
                    ON CREATE SET v.data = datetime(row.data)
                WITH v, row
                MATCH (p:Produto {cod_produto: row.cod_produto})
                MATCH (f:Fragrancia {cod_fragrancia: row.cod_fragrancia})
                MERGE (p)-[:TEM_FRAGRANCIA]->(f)
                MERGE (v)-[r:CONTEM]->(p)
                    ON CREATE SET r.cod_fragrancia = row.cod_fragrancia
            """, rows=lote)

    print(f"Neo4j carregado: {len(produtos)} produtos, {len(fragrancias)} fragrâncias, {len(itens_grafo):,} relações de vendas.")


if __name__ == "__main__":
    main()
