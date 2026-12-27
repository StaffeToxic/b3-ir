# Perguntas para um contador

O [b3-ir](https://github.com/StaffeToxic/b3-ir) é um programa gratuito e de código aberto que calcula o
imposto de renda de investimentos. Cada regra tem a fonte oficial em
[regras-fiscais.md](regras-fiscais.md). Nos pontos abaixo, não foi achado um texto oficial que resolva a
dúvida.

**Como responder:** pode ser só o número e "concordo" ou "discordo, o certo é…". Se houver, mande a norma, a
solução de consulta ou a orientação da Receita. Sem fonte, a resposta ajuda, mas o ponto continua marcado
como `UNVERIFIED`. Responda por uma [issue](https://github.com/StaffeToxic/b3-ir/issues/new) ou direto a
quem enviou esta página. Não mande dados de clientes.

## Bolsa

1. **Limite de R$ 20 mil com day trade no mesmo mês.** As vendas em day trade entram na soma do limite de
   isenção? O b3-ir soma só as vendas comuns (IN RFB 1.585/2015, art. 59, § 2º, I).
2. **Units.** A venda de units tem a isenção de R$ 20 mil? O b3-ir entende que não, por causa da Solução de
   Consulta Cosit 166/2021, item 18, que não cita units diretamente.
3. **Direito de subscrição recebido e vendido na bolsa.** O custo é zero ou o valor de mercado? O b3-ir usa
   zero.
4. **Direito de subscrição comprado e exercido.** O preço pago pelo direito entra no custo da ação? O b3-ir
   soma, por analogia com as opções.
5. **Opção exercida com venda da ação no mesmo dia, por quem já tinha ações.** Compara-se a venda só com o
   preço do exercício ou com o preço médio de toda a posição? O b3-ir usa o preço médio.
6. **Reembolso de proventos de ações alugadas.** Em que campo da declaração ele entra?

## Futuros

7. **Contrato em aberto em 31/12.** Ele vai em Bens e Direitos? O b3-ir não o lista e avisa.
8. **Taxas de dias anteriores ao encerramento.** Elas são descontadas no mês em que foram pagas ou no mês do
   encerramento? O b3-ir usa o mês do encerramento.

## Criptoativos

9. **Custo de compras com preços diferentes.** Pode-se usar a média ponderada? A IN SRF 84/2001 só prevê a
   média para participações societárias e quotas. O b3-ir usa a média, por analogia.
10. **Vendas de abril de 2026.** O DARF que venceu em maio usa o código 4600 ou o 1897? O b3-ir usa 4600, que
    está na agenda da Receita daquele mês.

## Investimentos no exterior

11. **Corretagem e taxas.** Elas entram no custo ou reduzem o ganho? O b3-ir não desconta, porque a Lei
    14.754/2023, art. 2º, § 1º, diz que não há dedução da base.
12. **Limite do imposto pago lá fora.** Quando o mesmo ativo tem dividendo com imposto retido e também lucro
    ou perda na venda, o limite de 15% é sobre o dividendo ou sobre todo o resultado do ativo? O b3-ir usa o
    menor dos dois.
13. **Ativos comprados antes de 2024.** O custo é o valor em reais da declaração de 31/12/2023, mesmo sem a
    atualização de 8% (Abex)? O b3-ir usa esse valor.

## Declaração e DARF

14. **Centavos.** Como a Receita arredonda o imposto, a multa e os juros do DARF? O b3-ir arredonda para cima
    a partir de meio centavo, como nos exemplos da pergunta 639 do "Perguntas e Respostas IRPF 2026".
15. **Imposto mínimo de altas rendas.** O ganho na bolsa entra antes ou depois de compensar prejuízos? E o
    lucro isento de vendas até R$ 20 mil entra? O b3-ir usa o ganho já compensado e inclui o lucro isento
    (Lei 9.250/1995, art. 16-A).
16. **ETF, BDR e REIT.** Em qual tipo de bem cada um entra na declaração de 2026?
17. **Prejuízo do ano anterior.** O campo da declaração leva sinal de menos?
