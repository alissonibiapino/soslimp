df <- read.csv("backend/experimentos/dados_vendas.csv")

# amostragem, ic e testes de hipoteses
N <- nrow(df)
media_pop <- mean(df$ticket)
dp_pop <- sd(df$ticket) * sqrt((N - 1) / N)

z <- 1.96
margem_erro <- 0.05 * media_pop
n0 <- ((z * dp_pop) / margem_erro)^2
n <- ceiling((N * n0) / (N + n0 - 1))

set.seed(42)
amostra <- df[sample(1:N, size = n, replace = FALSE), ]

resultado_teste <- t.test(amostra$ticket, mu = 14.00, conf.level = 0.95)

cat("=== RESULTADOS: AMOSTRAGEM E INFERÊNCIA ===\n")
cat(sprintf("População (N): %d | Média pop.: R$ %.2f | DP pop.: R$ %.2f\n", N, media_pop, dp_pop))
cat(sprintf("Margem de erro (E): R$ %.2f | Amostra (n): %d\n", margem_erro, n))
cat(sprintf("Média amostra: R$ %.2f | DP amostra: R$ %.2f\n", mean(amostra$ticket), sd(amostra$ticket)))
print(resultado_teste)

# regressao linear simples

modelo <- lm(ticket ~ qtd_itens, data = df)

cat("\n=== RESULTADOS: REGRESSÃO LINEAR ===\n")
print(summary(modelo))

cat("\n=== INTERVALOS DE CONFIANÇA DOS ESTIMADORES (95%) ===\n")
print(confint(modelo, level = 0.95))
