-- 1 stored procedure de alerta de estoque baixo por loja
CREATE TABLE IF NOT EXISTS alerta_estoque_baixo (
    cod_alerta       SERIAL PRIMARY KEY,
    cod_loja         INTEGER NOT NULL REFERENCES loja (cod_loja),
    cod_produto      INTEGER NOT NULL REFERENCES produto (cod_produto),
    nome_produto     VARCHAR(100) NOT NULL,
    quantidade_atual INTEGER NOT NULL,
    estoque_minimo   INTEGER NOT NULL,
    verificado_em    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE PROCEDURE sp_verificar_estoque_baixo(
    p_cod_loja INTEGER DEFAULT NULL,
    p_limite   INTEGER DEFAULT 10
)
LANGUAGE plpgsql
AS $$
DECLARE
    cur   refcursor;
    v_sql TEXT;
    v_reg RECORD;
BEGIN
    IF p_cod_loja IS NOT NULL THEN
        DELETE FROM alerta_estoque_baixo WHERE cod_loja = p_cod_loja;
    ELSE
        TRUNCATE alerta_estoque_baixo;
    END IF;

    v_sql := 'SELECT e.cod_loja, e.cod_produto, p.nome_produto, e.quantidade_atual,
                     CASE WHEN e.estoque_minimo > 0 THEN e.estoque_minimo ELSE $1 END AS limite
              FROM estoque e
              JOIN produto p ON p.cod_produto = e.cod_produto
              WHERE e.quantidade_atual <= CASE WHEN e.estoque_minimo > 0 THEN e.estoque_minimo ELSE $1 END';

    IF p_cod_loja IS NOT NULL THEN
        v_sql := v_sql || format(' AND e.cod_loja = %L', p_cod_loja);
    END IF;

    v_sql := v_sql || ' ORDER BY e.cod_loja, e.quantidade_atual ASC';

    OPEN cur FOR EXECUTE v_sql USING p_limite;

    LOOP
        FETCH cur INTO v_reg;
        EXIT WHEN NOT FOUND;

        INSERT INTO alerta_estoque_baixo
            (cod_loja, cod_produto, nome_produto, quantidade_atual, estoque_minimo)
        VALUES
            (v_reg.cod_loja, v_reg.cod_produto, v_reg.nome_produto, v_reg.quantidade_atual, v_reg.limite);
    END LOOP;

    CLOSE cur;
END;
$$;


CALL sp_verificar_estoque_baixo(1);
SELECT * FROM alerta_estoque_baixo ORDER BY quantidade_atual ASC;


-- 2 trigger de auditoria de alteração de preço em produtos
-- ele roda depois do AFTER UPDATE quando o preço é alterado, daí ele grava o preço anterior e o novo em pct


CREATE TABLE IF NOT EXISTS log_alteracao_preco (
    cod_log             SERIAL PRIMARY KEY,
    cod_produto         INTEGER NOT NULL REFERENCES produto (cod_produto),
    preco_anterior      DECIMAL(10,2) NOT NULL,
    preco_novo          DECIMAL(10,2) NOT NULL,
    variacao_percentual NUMERIC(8,2),
    alterado_em         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario_banco       TEXT NOT NULL DEFAULT current_user
);

CREATE OR REPLACE FUNCTION fn_log_alteracao_preco()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO log_alteracao_preco
        (cod_produto, preco_anterior, preco_novo, variacao_percentual)
    VALUES (
        NEW.cod_produto,
        OLD.preco_unitario,
        NEW.preco_unitario,
        ROUND(100.0 * (NEW.preco_unitario - OLD.preco_unitario)
              / NULLIF(OLD.preco_unitario, 0), 2)
    );
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_log_alteracao_preco ON produto;

CREATE TRIGGER trg_log_alteracao_preco
AFTER UPDATE OF preco_unitario ON produto
FOR EACH ROW
WHEN (OLD.preco_unitario IS DISTINCT FROM NEW.preco_unitario)
EXECUTE FUNCTION fn_log_alteracao_preco();
