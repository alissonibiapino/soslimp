from database.conn_postgres import get_conn
from psycopg2.extras import RealDictCursor
from .recomendacoes_services import recomendar_produtos_carrinho

def listar_produtos():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cur.execute("""
            SELECT 
                p.cod_produto,
                p.nome_produto,
                p.descricao,
                p.marca,
                p.preco_unitario,
                p.url_imagem,
                p.ativo,
                c.cod_categoria,
                c.categoria_produto,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'cod_fragrancia', f.cod_fragrancia,
                            'nome_fragrancia', f.nome_fragrancia
                        )
                    ) FILTER (WHERE f.cod_fragrancia IS NOT NULL), '[]'
                ) AS fragrancias
            FROM produto p
            INNER JOIN categoria c USING (cod_categoria)
            LEFT JOIN produto_fragrancia pf ON p.cod_produto = pf.cod_produto
            LEFT JOIN fragrancia f ON pf.cod_fragrancia = f.cod_fragrancia
            GROUP BY p.cod_produto, c.cod_categoria
        """)
        produtos = cur.fetchall()
        return produtos

    except Exception as e:
        conn.rollback()
        return print(f"Erro no banco: {e}")
    
    finally:
        cur.close()
        conn.close()

def buscar_produto(produto_id: int):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cur.execute("""
            SELECT 
                p.cod_produto,
                p.nome_produto,
                p.marca,
                p.preco_unitario,
                p.url_imagem,
                p.ativo,
                p.descricao,
                p.cod_categoria,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'cod_fragrancia', f.cod_fragrancia,
                            'nome_fragrancia', f.nome_fragrancia
                        )
                    ) FILTER (WHERE f.cod_fragrancia IS NOT NULL), '[]'
                ) AS fragrancias
            FROM produto p
            LEFT JOIN produto_fragrancia pf ON p.cod_produto = pf.cod_produto
            LEFT JOIN fragrancia f ON pf.cod_fragrancia = f.cod_fragrancia
            WHERE p.cod_produto = %s
            GROUP BY p.cod_produto
        """, (produto_id,))
        produto = cur.fetchone()
        return produto
    
    except Exception as e:
        conn.rollback()
        return print(f"Erro no banco: {e}")
    
    finally:
        cur.close()
        conn.close()

def listar_categorias():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:            
        cur.execute("""
            SELECT	
	            c.cod_categoria,
	            c.categoria_produto,
	            COUNT (p.cod_produto) AS total_produtos
            FROM categoria c
            INNER JOIN produto p USING (cod_categoria)
            GROUP BY c.cod_categoria, c.categoria_produto
            ORDER BY total_produtos DESC;
            """)
        categorias = cur.fetchall()
        return categorias

    except Exception as e:
        conn.rollback()
        return print(f"Erro no banco: {e}")
    
    finally:
        cur.close()
        conn.close()

def listar_fragrancias():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT cod_fragrancia, nome_fragrancia FROM fragrancia ORDER BY nome_fragrancia;")
        fragrancias = cur.fetchall()
        return fragrancias
    except Exception as e:
        conn.rollback()
        print(f"Erro no banco: {e}")
        return []
    finally:
        cur.close()
        conn.close()

def listar_historico_precos(cod_produto: int):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cur.execute("""
            SELECT cod_log, preco_anterior, preco_novo, variacao_percentual, alterado_em
            FROM log_alteracao_preco
            WHERE cod_produto = %s
            ORDER BY alterado_em DESC
            LIMIT 10
        """, (cod_produto,))
        return cur.fetchall()

    except Exception as e:
        conn.rollback()
        return print(f"Erro no banco: {e}")

    finally:
        cur.close()
        conn.close()

def listar_produtos_por_categoria(categoria_id: int):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:            
        cur.execute("""
            SELECT 
                p.cod_produto,
                p.nome_produto,
                p.descricao,
                p.marca,
                p.preco_unitario,
                p.url_imagem,
                p.ativo,
                c.categoria_produto,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'cod_fragrancia', f.cod_fragrancia,
                            'nome_fragrancia', f.nome_fragrancia
                        )
                    ) FILTER (WHERE f.cod_fragrancia IS NOT NULL), '[]'
                ) AS fragrancias
            FROM produto p
            JOIN categoria c ON p.cod_categoria = c.cod_categoria
            LEFT JOIN produto_fragrancia pf ON p.cod_produto = pf.cod_produto
            LEFT JOIN fragrancia f ON pf.cod_fragrancia = f.cod_fragrancia
            WHERE c.cod_categoria = %s
            GROUP BY p.cod_produto, c.cod_categoria
            """, (categoria_id,))
        produtos = cur.fetchall()
        return produtos

    except Exception as e:
        conn.rollback()
        return print(f"Erro no banco: {e}")
    
    finally:
        cur.close()
        conn.close()

def cadastrar_novo_produto(dados_do_produto):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        query = """
            INSERT INTO produto (cod_categoria, nome_produto, descricao, marca, preco_unitario, url_imagem, ativo)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING cod_produto;
        """
        
        valores = (
            dados_do_produto.get('cod_categoria'),
            dados_do_produto.get('nome_produto'),
            dados_do_produto.get('descricao'),
            dados_do_produto.get('marca'),
            dados_do_produto.get('preco_unitario'),
            dados_do_produto.get('url_imagem'),
            dados_do_produto.get('ativo', True)
        )

        cur.execute(query, valores)

        resultado = cur.fetchone()
        novo_id = resultado['cod_produto']

        fragrancias = dados_do_produto.get('fragrancias', [])
        for f_id in fragrancias:
            cur.execute(
                "INSERT INTO produto_fragrancia (cod_produto, cod_fragrancia) VALUES (%s, %s)",
                (novo_id, f_id)
            )

        cur.execute(
            "INSERT INTO estoque (cod_produto, cod_loja, quantidade_atual) SELECT %s, cod_loja, 0 FROM loja",
            (novo_id,)
        )

        conn.commit()
        return novo_id

    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cur.close()
        conn.close()

def editar_produto(cod_produto, dados_novos):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        query = """
            UPDATE produto 
            SET cod_categoria = %s, nome_produto = %s, descricao = %s, marca = %s, preco_unitario = %s, url_imagem = %s, ativo = %s
            WHERE cod_produto = %s
            RETURNING cod_produto;
        """
        valores = (
            dados_novos.get('cod_categoria'),
            dados_novos.get('nome_produto'),
            dados_novos.get('descricao'),
            dados_novos.get('marca'),
            dados_novos.get('preco_unitario'),
            dados_novos.get('url_imagem'),
            dados_novos.get('ativo'),
            cod_produto
        )

        cur.execute(query, valores)
        resultado = cur.fetchone()

        if not resultado:
            return None
        
        fragrancias = dados_novos.get('fragrancias', [])
        cur.execute("DELETE FROM produto_fragrancia WHERE cod_produto = %s", (cod_produto,))
        for f_id in fragrancias:
            cur.execute(
                "INSERT INTO produto_fragrancia (cod_produto, cod_fragrancia) VALUES (%s, %s)",
                (cod_produto, f_id)
            )

        conn.commit()
        return resultado['cod_produto']
    
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cur.close()
        conn.close()


def listar_produtos_recomendados(produtos_carrinho: list):
    sugestoes_neo4j = recomendar_produtos_carrinho(produtos_carrinho)
    ids_recomendados = [item['id'] for item in sugestoes_neo4j]

    if not ids_recomendados:
        return []

    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)


    try:
        query = """
            SELECT 
                p.*, 
                c.categoria_produto,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'cod_fragrancia', f.cod_fragrancia,
                            'nome_fragrancia', f.nome_fragrancia
                        )
                    ) FILTER (WHERE f.cod_fragrancia IS NOT NULL), '[]'
                ) AS fragrancias
            FROM produto p
            JOIN categoria c ON p.cod_categoria = c.cod_categoria
            LEFT JOIN produto_fragrancia pf ON p.cod_produto = pf.cod_produto
            LEFT JOIN fragrancia f ON pf.cod_fragrancia = f.cod_fragrancia
            WHERE p.cod_produto = ANY(%s) AND p.ativo = TRUE
            GROUP BY p.cod_produto, c.cod_categoria
        """
        cur.execute(query, (ids_recomendados,))
        produtos_completos = cur.fetchall()
        return produtos_completos
    except Exception as e:
        raise e
    finally:
        cur.close()
        conn.close()
