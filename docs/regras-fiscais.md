# Regras fiscais

Espelho legível do registro em [`src/b3_ir/rules.py`](../src/b3_ir/rules.py). Cada
regra tem identificador, valor, fonte legal e status. Um teste garante que esta
tabela e o código estão sincronizados.

Os textos citados estão versionados em Markdown na pasta
[`legislacao/`](../legislacao/), baixados das fontes oficiais (Planalto e Receita
Federal) com o SHA-256 do arquivo de origem.

> [!IMPORTANT]
> **VERIFIED** significa que o valor foi conferido no texto oficial vigente na data
> indicada em `legislacao/`. **UNVERIFIED** significa que ainda não foi, e os
> resultados que dependem dele saem marcados no relatório. Mesmo verificadas, as
> regras podem mudar: veja o [Termo de Isenção de Responsabilidade](../DISCLAIMER.md).

| ID | Valor | Fonte | Status |
|---|---|---|---|
| `stock_swing_rate` | 15% | Lei 11.033/2004, art. 2º, II; IN RFB 1.585/2015, art. 57 | VERIFIED |
| `day_trade_rate` | 20% | Lei 11.033/2004, art. 2º, I; IN RFB 1.585/2015, art. 65, § 11, I | VERIFIED |
| `fii_rate` | 20% | Lei 8.668/1993, art. 18 (redação da Lei 9.779/1999); IN RFB 1.585/2015, art. 37 | VERIFIED |
| `fiagro_rate` | 20% | Lei 8.668/1993, art. 20-D | VERIFIED |
| `stock_sale_exemption_limit` | R$ 20.000,00 de vendas de ações no mês | Lei 11.033/2004, art. 3º, I; IN RFB 1.585/2015, art. 59, I e § 2º | VERIFIED |
| `irrf_swing_rate` | 0,005% sobre o valor de venda | Lei 11.033/2004, art. 2º, § 1º, IV; IN RFB 1.585/2015, art. 63 | VERIFIED |
| `irrf_day_trade_rate` | 1% sobre o resultado positivo | Lei 9.959/2000, art. 8º; IN RFB 1.585/2015, art. 65 | VERIFIED |
| `minimum_darf` | R$ 10,00 | Lei 9.430/1996, art. 68 | VERIFIED |
| `darf_code_variable_income` | 6015 | Receita Federal, Agenda Tributária (IRPF - Ganhos líquidos em operações em bolsa) | VERIFIED |
| `darf_due_rule` | último dia útil do mês seguinte | IN RFB 1.585/2015, art. 56, § 5º | VERIFIED |
| `jcp_withholding_rate` | 15% até 31/12/2025 | Lei 9.249/1995, art. 9º, § 2º (redação anterior à LC 224/2025) | VERIFIED |
| `jcp_withholding_rate` | 17,5% a partir de 1º/1/2026 | Lei 9.249/1995, art. 9º, § 2º (redação da LC 224/2025, art. 8º; efeitos art. 14, III) | VERIFIED |
| `dividend_monthly_threshold` | R$ 50.000,00 por empresa no mês, a partir de 2026 | Lei 9.250/1995, art. 6º-A (incluído pela Lei 15.270/2025) | VERIFIED |
| `dividend_withholding_rate` | 10% sobre o total do mês acima do limite | Lei 9.250/1995, art. 6º-A (incluído pela Lei 15.270/2025) | VERIFIED |
| `minimum_tax_threshold` | R$ 600.000,00 de renda no ano, a partir de 2026 | Lei 9.250/1995, art. 16-A (incluído pela Lei 15.270/2025) | VERIFIED |
| `minimum_tax_full_rate_income` | alíquota máxima a partir de R$ 1.200.000,00 no ano | Lei 9.250/1995, art. 16-A, § 2º, I (incluído pela Lei 15.270/2025) | VERIFIED |
| `minimum_tax_max_rate` | 10%; entre os dois limites, cresce em linha reta | Lei 9.250/1995, art. 16-A, § 2º (incluído pela Lei 15.270/2025) | VERIFIED |
| `money_rounding` | arredondamento para cima a partir de meio centavo | Perguntas e Respostas IRPF 2026, pergunta 639 (exemplos; não há regra escrita) | UNVERIFIED |
| `late_fine_daily_rate` | 0,33% por dia de atraso | Lei 9.430/1996, art. 61, caput e § 1º | VERIFIED |
| `late_fine_cap` | multa de mora limitada a 20% | Lei 9.430/1996, art. 61, § 2º | VERIFIED |
| `late_interest_payment_month_rate` | 1% no mês do pagamento | Lei 9.430/1996, art. 61, § 3º, e art. 5º, § 3º | VERIFIED |
| `average_cost` | média ponderada das compras, com os custos da operação | Lei 8.981/1995, art. 72, § 2º, a; IN RFB 1.585/2015, arts. 56, § 3º, e 58 | VERIFIED |
| `option_premium` | prêmio é resultado no encerramento ou no vencimento; no exercício, entra no custo ou na venda do ativo | IN RFB 1.585/2015, art. 60 | VERIFIED |
| `subscription_right_sale` | 15%, sem a isenção de R$ 20 mil | Solução de Consulta Cosit 166/2021; IN RFB 1.585/2015, arts. 57 e 58 | VERIFIED |
| `day_trade_matching` | mesmo dia, mesmo ativo, mesma instituição | Lei 9.959/2000, art. 8º, § 1º; IN RFB 1.585/2015, art. 65, §§ 1º a 3º | VERIFIED |
| `loss_offset_common` | só compensa ganhos de operações comuns | IN RFB 1.585/2015, art. 64 e parágrafo único | VERIFIED |
| `loss_offset_day_trade` | só compensa ganhos de day trade | IN RFB 1.585/2015, art. 65, §§ 10 e 11 | VERIFIED |
| `loss_offset_fii` | prejuízo com FII ou Fiagro só compensa ganhos com FII ou Fiagro | IN RFB 1.585/2015, art. 37, § 2º; [Manual do ReVar](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/pagamento/renda-variavel/manual/manual-de-utilizacao-do-revar-renda-variavel), grupo FII/Fiagro | VERIFIED |
| `irrf_offset` | deduz do imposto do mês e, se sobrar, dos meses seguintes do ano | Lei 11.033/2004, art. 2º, § 7º; IN RFB 1.585/2015, art. 65, §§ 8º e 9º | VERIFIED |
| `futures_result` | soma dos ajustes diários, no mês em que a posição é encerrada | Lei 11.051/2004, art. 32, §§ 1º e 2º, II; IN RFB 1.585/2015, arts. 57 e 61 | VERIFIED |

## Regras de cálculo

| Regra | Como o b3-ir aplica | Fonte |
|---|---|---|
| Custo médio | Média ponderada dos custos unitários | Lei 8.981/1995, art. 72, § 2º, a; IN 1.585, art. 58 |
| Custos da nota | Dedutíveis; rateados entre as operações do dia proporcionalmente ao valor financeiro | IN 1.585, art. 56, §§ 3º e 4º |
| Desdobramento | Ações acrescidas entram com custo zero: custo total preservado | IN 1.585, art. 58, § 7º, II |
| Bonificação | Custo = lucro ou reserva capitalizado por ação (valor informado pela empresa) | IN 1.585, art. 58, § 1º |
| Subscrição | Direito exercido entra pelo preço pago, na data do exercício | IN 1.585, art. 58 |
| Venda de direito de subscrição | Em bolsa, 15% sobre o lucro, sem a isenção de R$ 20 mil, para direitos de ações e de FII. O prejuízo se soma ao das operações comuns, não ao de FII | [Solução de Consulta Cosit 166/2021](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/120739); IN 1.585, arts. 56 a 59 e 64 |
| Custo do direito recebido | Zero, com aviso; direito comprado usa o custo médio | IN 1.585, art. 58, § 7º, III |
| Direito comprado e exercido | O preço pago, com as taxas, soma ao custo do ativo, com aviso | IN 1.585, art. 58; por analogia, art. 60, § 1º |
| Aluguel de ações (quem empresta) | A posição não muda. A remuneração é tributada na fonte, como renda fixa: não entra no DARF e vai para "Rendimentos de aplicações financeiras", pelo valor líquido | IN 1.585, art. 73; [manual da declaração](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/manual-mir/rendimentos/rendimentos-do-capital) |
| Reembolso de proventos (ações alugadas) | Somado à parte, isento do imposto na fonte, com aviso sobre o campo | IN 1.585, art. 74 |
| Troca de ticker | O custo total passa para o novo ticker, com a quantidade recebida | IN 1.585, art. 58, § 6º |
| Restituição de capital | O valor recebido reduz o custo das ações; se passar do custo, ou se o ativo não for ação, o b3-ir recusa | IN 1.585, art. 58, § 8º |
| Day trade | Mesmo dia, mesmo ativo, **mesma instituição intermediadora**; casamento pela ordem dos negócios; estoque anterior não conta | Lei 9.959/2000, art. 8º, § 1º; IN 1.585, art. 65, §§ 1º a 3º |
| Isenção de R$ 20 mil | Só ações no mercado à vista; não vale para day trade nem para ETFs (fundos de índice) | IN 1.585, art. 59, § 2º, I e II; art. 65, § 15 |
| Units | 15%, sem a isenção de R$ 20 mil e fora da soma do limite, com aviso | Por interpretação: CTN, art. 111, II; Solução de Consulta Cosit 166/2021, item 18 |
| Direito cedido fora da bolsa | Não calculado: é ganho de capital, isento se o total do mês ficar em até R$ 35 mil | Lei 9.250/1995, art. 22, II; Solução de Consulta Cosit 166/2021, itens 11 e 12 |
| Prejuízo comum (ações e ETFs) | Compensa ganhos de operações comuns no mês e nos meses e anos seguintes; não compensa day trade | IN 1.585, art. 64 e parágrafo único |
| Prejuízo de day trade | Só compensa ganhos de day trade, no mês e nos meses seguintes | IN 1.585, art. 65, §§ 10 e 11 |
| Prejuízo de FII | Só compensa ganhos com cotas de FII | IN 1.585, art. 37, § 2º |
| Fiagro | Alíquota de 20%, sem a isenção de R$ 20 mil | Lei 8.668/1993, art. 20-D, II |
| BDR | Operações em bolsa como ações, 15%, sem a isenção de R$ 20 mil (que só alcança ações) | IN 1.585, art. 56, § 1º, I, a; arts. 57 e 59, I |
| ETF de renda fixa | Recusado: o imposto é retido na fonte e não entra no DARF mensal | IN 1.585, art. 28 |
| IRRF 0,005% | Deduzido no mês, compensado nos meses seguintes; saldo no fim do ano vai para a declaração de ajuste | Lei 11.033/2004, art. 2º, § 7º |
| IRRF de day trade | Deduzido no mês, compensado nos meses seguintes; saldo no fim do ano só por pedido de restituição | IN 1.585, art. 65, §§ 8º e 9º |
| Futuros (WIN, IND, WDO, DOL) | Soma dos ajustes diários, menos os custos, no mês do encerramento. 15% em operações comuns e 20% em day trade, sem a isenção de R$ 20 mil. Compensa prejuízo com ações do mesmo grupo | Lei 11.051/2004, art. 32; IN 1.585, arts. 57, 59, 61, 64 e 65; Perguntas e Respostas IRPF 2026, pergunta 728 |
| IRRF de futuros | 0,005% sobre a soma positiva dos ajustes, só no encerramento, por contrato e vencimento; 1% sobre o lucro do day trade | IN 1.585, arts. 63, I e § 1º, I, e 65 |
| DARF abaixo de R$ 10 | Não é emitido; o valor soma ao período seguinte até atingir R$ 10 | Lei 9.430/1996, art. 68 |
| Dividendos | Isentos | Lei 9.249/1995, art. 10 |
| Dividendos acima de R$ 50 mil/mês por empresa (a partir de 2026) | Retenção de 10% na fonte; o relatório anual avisa | Lei 9.250/1995, art. 6º-A (Lei 15.270/2025) |
| Imposto mínimo de altas rendas (a partir de 2026) | Entram ganhos líquidos, lucro isento com ações, dividendos e JCP, mais os rendimentos que você informar; rendimentos de FII e Fiagro ficam fora. Desconta o imposto já pago e a retenção sobre dividendos. O redutor do art. 16-B não é calculado | Lei 9.250/1995, art. 16-A, §§ 1º a 6º (Lei 15.270/2025) |
| Rendimentos de FII | Isentos para pessoa física se o fundo tem ≥ 100 cotistas e o investidor < 10% das cotas; o relatório avisa | Lei 11.033/2004, art. 3º, III e § 1º |
| JCP | Tributação exclusiva na fonte: 15% até 2025, 17,5% a partir de 2026 | Lei 9.249/1995, art. 9º, § 2º; LC 224/2025, arts. 8º e 14, III |
| Juros de mora do DARF | Soma simples (não composta) da Selic mensal, do mês seguinte ao vencimento até o mês anterior ao pagamento, mais 1% no mês do pagamento, sobre o valor sem a multa. Pagamento ainda no mês do vencimento: só multa, sem juros | Lei 9.430/1996, art. 61, § 3º; tabela de Selic acumulada do [Sicalc](https://sicalc.receita.fazenda.gov.br/sicalc/selic/consulta) |

## Criptoativos

As regras ficam em `src/b3_ir/domain/crypto_rules.py`. Valem para o que está no Brasil: em instituição
brasileira ou na carteira própria de quem mora aqui. No exterior, a regra é a da Lei 14.754/2023, e o
b3-ir recusa essas linhas: a conta de investimentos no exterior também não inclui criptoativos.

| ID | Valor | Fonte | Status |
|---|---|---|---|
| `crypto_gain_rate` | 15% sobre o ganho | Lei 8.981/1995, art. 21, I; Perguntas e Respostas IRPF 2026, pergunta 653 | VERIFIED |
| `crypto_first_band_limit` | R$ 5.000.000,00 de ganho; acima disso o b3-ir não calcula | Lei 8.981/1995, art. 21, I e § 3º | VERIFIED |
| `crypto_sale_exemption_limit` | R$ 35.000,00 de vendas no mês, somando todos os criptoativos | Lei 9.250/1995, art. 22, II; IN SRF 599/2005, art. 1º; [Solução de Consulta Cosit 214/2021](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/122341) | VERIFIED |
| `crypto_loss_offset` | prejuízo não compensa ganho, nem no mesmo mês | IN SRF 84/2001, art. 2º, parágrafo único | VERIFIED |
| `crypto_darf_code` | 4600 nas vendas até março de 2026 | Perguntas e Respostas IRPF 2026, pergunta 653 | VERIFIED |
| `crypto_darf_code` | 4600 nas vendas de abril de 2026 | [Agenda Tributária de 29/05/2026](https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria/2026/maio/dia-29-05-2026) | UNVERIFIED |
| `crypto_darf_code` | 1897 nas vendas a partir de maio de 2026 | ADE Codar 16/2026; [Agenda Tributária de 30/06/2026](https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria/2026/junho/dia-30-06-2026) | VERIFIED |
| `crypto_average_cost` | média ponderada das compras | por analogia, IN SRF 84/2001, arts. 13 e 16 | UNVERIFIED |
| `crypto_report_limit` | R$ 30.000,00 no mês até junho de 2026 | IN RFB 1.888/2019; Perguntas e Respostas IRPF 2026, pergunta 473 | VERIFIED |
| `crypto_report_limit` | R$ 35.000,00 no mês a partir de julho de 2026 (DeCripto) | IN RFB 2.291/2025, arts. 5º, II e § 3º, 12, I, e 19, II | VERIFIED |
| `crypto_return_minimum` | R$ 5.000,00 de custo por tipo de criptoativo | Perguntas e Respostas IRPF 2026, pergunta 473 | VERIFIED |

Trocar um criptoativo por outro é uma venda pelo valor de mercado (Solução de Consulta Cosit 214/2021).
O imposto vence no último dia útil do mês seguinte (Lei 8.981/1995, art. 21, § 1º). O texto do ADE Codar
16/2026 foi lido só em uma republicação; a agenda da Receita confirma o código 1897.

## Investimentos no exterior

As regras ficam em `src/b3_ir/foreign_rules.py` e valem desde 2024. Os pontos sem resposta oficial estão
em [`specs/011-foreign-investments/spec.md`](../specs/011-foreign-investments/spec.md).

| ID | Valor | Fonte | Status |
|---|---|---|---|
| `foreign_rate` | 15% sobre o resultado do ano, na declaração anual | Lei 14.754/2023, art. 2º, § 1º; IN RFB 2.180/2024, arts. 2º, § 2º, e 10 | VERIFIED |
| `foreign_no_exemption` | sem isenção por valor de venda e sem DARF mensal | Lei 14.754/2023, arts. 2º e 3º; Perguntas e Respostas IRPF 2026, perguntas 639 a 641 | VERIFIED |
| `foreign_cash_basis` | conta no ano em que o dinheiro é recebido | Lei 14.754/2023, art. 3º, § 2º; IN RFB 2.180/2024, art. 10, parágrafo único | VERIFIED |
| `foreign_exchange_rate` | cotação PTAX de fechamento, para venda, na data do fato | Lei 14.754/2023, art. 15; IN RFB 2.180/2024, art. 57 | VERIFIED |
| `foreign_tax_exchange_rate` | imposto pago fora: PTAX de fechamento, para compra, no dia do pagamento | Lei 14.754/2023, art. 4º, § 2º; IN RFB 2.180/2024, art. 12, § 3º | VERIFIED |
| `foreign_exchange_gain` | a variação do câmbio faz parte do ganho | Lei 14.754/2023, art. 3º, § 1º, II, e § 2º; IN RFB 2.180/2024, art. 9º, II | VERIFIED |
| `foreign_average_cost` | média ponderada das compras, cada uma em reais na sua data | Lei 7.713/1988, art. 16, § 2º; Perguntas e Respostas IRPF 2026, perguntas 474 e 601 | VERIFIED |
| `foreign_loss_offset` | perda compensa rendimentos do ano e dos anos seguintes, sem correção | Lei 14.754/2023, art. 9º; IN RFB 2.180/2024, art. 11 | VERIFIED |
| `foreign_tax_credit` | imposto pago fora abate até o imposto daqui sobre o mesmo rendimento | Lei 14.754/2023, art. 4º; IN RFB 2.180/2024, art. 12; Perguntas e Respostas IRPF 2026, perguntas 136 e 142 | VERIFIED |
| `foreign_opening_cost` | ativo de antes de 2024: custo em reais da declaração de 31/12/2023 | Lei 14.754/2023, art. 14, § 4º, II; IN RFB 2.180/2024, art. 50, § 2º, II | UNVERIFIED |
| `foreign_operation_costs` | corretagem e taxas não reduzem o ganho | Lei 14.754/2023, art. 2º, § 1º; IN RFB 2.180/2024, art. 10 | UNVERIFIED |
| `foreign_credit_limit` | com perdas ou outros ganhos no mesmo ativo, vale a conta mais prudente | Lei 14.754/2023, art. 4º, § 1º; IN RFB 2.180/2024, art. 12, §§ 1º e 2º | UNVERIFIED |

O câmbio vem dos dados abertos do Banco Central, gravados no programa. Em dia sem cotação, a lei não diz
qual usar: o b3-ir pede a cotação em vez de escolher uma.

### Interpretações adotadas (sem regra expressa)

- **Soma das vendas para a isenção**: o b3-ir soma só as vendas de ações em
  operações comuns, já que a isenção não se aplica ao day trade (IN 1.585, art. 59,
  § 2º, I). Há quem some também as vendas de day trade; confira com um contador
  se você opera os dois no mesmo mês. O programa avisa quando isso muda o resultado. O
  "Perguntas e Respostas IRPF 2026" (pergunta 707) repete a norma e não resolve a dúvida.
- **Ganhos da bolsa no imposto mínimo**: a lei inclui as operações "sujeitas à tributação com
  base no ganho líquido", sem dizer se é antes ou depois de compensar prejuízos, nem citar o
  lucro isento até R$ 20 mil. O b3-ir usa o ganho já compensado, que é o tributado no mês, e
  inclui o lucro isento, porque o art. 16-A, § 1º, XI, só deixa de fora rendimentos isentos que
  não sejam de ações. O resultado sai sempre como UNVERIFIED.
- **Units na isenção**: a lei fala em "ações", e a unit é um certificado de depósito de
  ações. Desde a versão 0.8.0, o b3-ir calcula as units sem a isenção de R$ 20 mil e não soma a
  venda delas ao limite. A Solução de Consulta Cosit 166/2021 (item 18) diz que a isenção se
  destina só às ações, lida literalmente, e não alcança "títulos análogos". O manual do ReVar
  também lista as units separadas das ações. Nenhum dos dois textos diz com todas as letras que
  units não são isentas, e há quem discorde. O programa avisa quando isso muda o resultado.
- **Futuros**: os custos dos dias anteriores são descontados no encerramento, porque nenhum texto diz
  o mês. Não foi achado texto oficial que diga se o contrato em aberto em 31/12 vai em Bens e Direitos;
  o programa avisa. A nota BM&F em PDF não é lida: lance os ajustes no CSV.
- **Aluguel de ações no extrato**: o leitor não viu um arquivo real. Projetos abertos independentes
  descrevem as mesmas linhas: "Empréstimo" sem valor é o registro do contrato, e com valor é a
  remuneração; "Reembolso" é o provento pago por quem tomou as ações; e as ações podem voltar como
  "Transferência - Liquidação" com preço, o que parece uma compra. Não foi confirmado se a
  remuneração vem líquida de imposto. "Empréstimo" com preço unitário não é somado, porque o valor
  pode ser o das ações.
- **Reembolso de proventos de ações alugadas**: a IN 1.585, art. 74, trata do imposto na fonte. Não
  foi achado texto oficial que diga em qual campo da declaração ele entra.
- **Arredondamento do DARF**: não foi achada norma que diga como arredondar o imposto, a multa e os
  juros. No "Perguntas e Respostas IRPF 2026" (pergunta 639), os cinco exemplos de imposto que terminam em
  meio centavo são arredondados para cima, como o b3-ir faz; cortar os centavos daria outro valor. Para
  multa e juros não há exemplo, e uma tabela antiga da Receita para o INSS corta os juros. Por isso a
  regra continua `UNVERIFIED`; a diferença é de até um centavo em cada valor.
- **IRRF de até R$ 1,00 no mês**: a retenção é dispensada (IN 1.585, art. 63, §§ 4º e 5º), mas
  algumas notas mostram o valor mesmo assim. O b3-ir deduz o que a nota informa e avisa.
- **Subscrição**: as ações ou cotas entram na data do exercício, embora só possam ser vendidas
  depois que o recibo é convertido. Uma venda entre as duas datas usaria um preço médio um pouco
  diferente; o programa avisa para conferir. O valor pago por um direito
  comprado na bolsa entra no custo do ativo quando ele é exercido; não foi achado texto da Receita
  sobre isso, e o programa avisa. Direito comprado há mais de 90 dias é tratado como vencido, porque
  o mesmo código volta em outra emissão.
- **Direitos de subscrição**: a Solução de Consulta Cosit 166/2021 foi lida por inteiro e não
  fala do custo do direito recebido de graça. O b3-ir usa zero, que nunca reduz o imposto a menos
  que o devido; não foi confirmado se o valor de mercado (IN 1.585, art. 58, § 3º, IV) poderia ser
  usado. Ela também não cita Fiagro: o direito dele segue a mesma regra, com aviso. Venda
  fora da bolsa não é calculada.
- **Data dos eventos corporativos**: o extrato de Movimentação traz a data do crédito, e não a
  data ex. Se houver negócios nos dias anteriores ao crédito, o programa avisa; informe o
  evento no CSV com a data ex, que substitui a do extrato.
- **Venda no dia do exercício de uma opção**: a IN 1.585, art. 60, II, compara o exercício
  com a venda do ativo no mesmo dia. O b3-ir usa o preço médio de toda a posição; o
  resultado só é idêntico se não havia ações antes. Essa venda também entra na conta da
  isenção de R$ 20 mil como venda comum. O "Perguntas e Respostas IRPF 2026" repete a norma,
  sem tratar de quem já tinha ações. Não confirmado: o programa avisa quando
  há negócio à vista no dia do exercício; confira com um contador.
- **Códigos das fichas da declaração**: grupo/código de Bens e Direitos e número do
  tipo de rendimento mudam com o programa de cada ano e não constam das normas nem do
  "Perguntas e Respostas IRPF 2026". O relatório anual usa os nomes dos campos.
- **Nomes dos campos da declaração**: vêm do manual do Meu Imposto de Renda de 2026 e ficam
  em `src/b3_ir/data/dirpf/2026.toml`, com a página e a data da consulta. O manual não diz em
  qual tipo entram ETF de ações e BDR: o programa sugere um caminho e pede para conferir.
  Também não diz se o "Prejuízo do Ano Anterior" leva sinal de menos.
- **Valor mínimo para declarar um bem**: participações societárias e ativos de bolsa a partir
  de R$ 1.000,00 de custo; fundos, acima de R$ 140,00
  ([manual, Bens Financeiros](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/manual-mir/patrimonio/bens-financeiros)).
  O b3-ir soma os tickers da mesma empresa e usa o maior valor entre os dois anos.
- **Imposto pago**: o guia usa só o imposto, sem multa e juros. O manual não detalha o campo;
  confira com o comprovante do DARF.
- **Dia útil do vencimento**: o b3-ir recua o vencimento quando o fim do mês cai em
  Carnaval, Sexta-feira Santa ou Corpus Christi (Resolução CMN 4.880/2020, art. 6º; ADE
  Corat 4/2024). Em dezembro, usa o penúltimo dia útil, porque não há atendimento
  bancário no último dia útil do ano (mesma resolução, art. 3º). As datas do código 6015
  em 03/2024, 12/2025 e 12/2026 foram conferidas na
  [Agenda Tributária](https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria).
  Feriados estaduais e municipais não são considerados.

## Mudanças recentes verificadas

- **MP 1.303/2025**: o texto compilado do Planalto marca as alterações dela nas
  Leis 11.033, 9.959, 8.668 e 8.981 como "Vigência encerrada". As regras acima
  continuam valendo.
- **Lei 15.270/2025**: a partir de janeiro de 2026, lucros e dividendos pagos por
  uma mesma empresa a uma mesma pessoa física acima de R$ 50.000,00 no mês têm
  retenção de 10% (art. 6º-A da Lei 9.250/1995, incluído pela Lei 15.270). Afeta o
  relatório anual (proventos), não a apuração mensal de ganhos.
