-- =========================================================
-- 4. Conferência da carga
-- =========================================================
SELECT 'raw.loja' AS tabela, COUNT(*) AS registros FROM raw.loja
UNION ALL SELECT 'raw.colaborador', COUNT(*) FROM raw.colaborador
UNION ALL SELECT 'raw.produto', COUNT(*) FROM raw.produto
UNION ALL SELECT 'raw.registro_pedido', COUNT(*) FROM raw.registro_pedido
UNION ALL SELECT 'raw.detalhes_pedido', COUNT(*) FROM raw.detalhes_pedido
UNION ALL SELECT 'staging.stg_loja', COUNT(*) FROM staging.stg_loja
UNION ALL SELECT 'staging.stg_colaborador', COUNT(*) FROM staging.stg_colaborador
UNION ALL SELECT 'staging.stg_produto', COUNT(*) FROM staging.stg_produto
UNION ALL SELECT 'staging.stg_tempo', COUNT(*) FROM staging.stg_tempo
UNION ALL SELECT 'staging.stg_venda_item', COUNT(*) FROM staging.stg_venda_item
UNION ALL SELECT 'dw.dim_tempo', COUNT(*) FROM dw.dim_tempo
UNION ALL SELECT 'dw.dim_produto', COUNT(*) FROM dw.dim_produto
UNION ALL SELECT 'dw.dim_loja', COUNT(*) FROM dw.dim_loja
UNION ALL SELECT 'dw.dim_colaborador', COUNT(*) FROM dw.dim_colaborador
UNION ALL SELECT 'dw.dim_forma_pagamento', COUNT(*) FROM dw.dim_forma_pagamento
UNION ALL SELECT 'dw.fato_venda_item', COUNT(*) FROM dw.fato_venda_item
ORDER BY tabela;
