# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.13.2] - 2026-12-29

### Adicionado

- **Pacote no PyPI**: `pip install b3-ir`.
- **Guia no site**: como baixar os extratos da B3 para o imposto de renda.

### Alterado

- README mais curto, com o passo a passo no começo. Os detalhes foram para `docs/arquivos-csv.md` e
  `docs/linha-de-comando.md`.

### Corrigido

- A página do pacote no PyPI mostra as imagens e abre os links do README, que eram relativos ao repositório.

## [0.13.1] - 2026-12-27

### Corrigido

- O site passa a abrir a versão nova já na visita seguinte. Antes, só depois de fechar todas as abas.

### Alterado

- O link **Guias** fica no menu do topo do site também no celular e nas páginas dos guias.
- A janela do resultado perdeu as três bolinhas coloridas.
- Imagens e demonstração do README refeitas, com criptoativos e exterior.

## [0.13.0] - 2026-12-27

### Adicionado

- **Cripto e exterior no pacote do contador**: cada conta vai em arquivos próprios, com os avisos.
- **DARFs de cripto nos lembretes**, com o código 4600 ou 1897.
- `b3-ir pacote` e `b3-ir calendario` aceitam os CSVs de cripto e de exterior, sozinhos ou com os outros.
- **Três guias no site**: criptomoedas, mini-índice e mini-dólar, e investimentos no exterior.
- **Perguntas para um contador**: os pontos sem resposta oficial, reunidos em uma página.

### Corrigido

- Um nome começado por `=`, `+`, `-` ou `@` não vira mais fórmula ao abrir os CSVs em uma planilha.

### Alterado

- O arredondamento do DARF passa a citar os exemplos da Receita (pergunta 639 do IRPF 2026). Não há
  regra escrita, e o ponto continua como `UNVERIFIED`.

## [0.12.0] - 2026-12-26

### Adicionado

- **Investimentos no exterior**: `b3-ir exterior` e uma aba na página calculam o imposto anual de 15%
  sobre ações, ETFs, dividendos e juros, com o câmbio oficial de cada data, perdas de anos anteriores e
  o imposto pago lá fora. Entram por um CSV próprio.

## [0.11.0] - 2026-12-26

### Adicionado

- **Contratos futuros de índice e dólar** (WIN, IND, WDO e DOL): os ajustes da nota entram pelo CSV
  manual, somam no mês do encerramento e compensam prejuízos com as outras operações do mesmo grupo.

## [0.10.0] - 2026-12-26

### Adicionado

- **Criptoativos mantidos no Brasil**: `b3-ir cripto` e uma aba na página calculam o imposto de cada
  mês, a isenção de R$ 35 mil, o DARF e o custo para a declaração, a partir de um CSV próprio.
- **Guias curtos no site**: vendas até R$ 20 mil, ações, FII, DARF atrasado, prejuízos e dividendos,
  com as fontes oficiais. Os exemplos são calculados pelo próprio b3-ir nos testes.

## [0.9.0] - 2026-12-26

### Adicionado
- **Aluguel de ações, para quem empresta**: a remuneração e o reembolso de proventos são lidos do
  extrato de Movimentação e aparecem na declaração, no guia e no gráfico de proventos. Eles não
  entram no DARF (issue 28).
- **Saldo do ano**: `b3-ir fechar` e a página geram um CSV com a carteira, os prejuízos e o imposto
  acumulado de 31/12, para começar o ano seguinte sem reenviar as notas antigas.
- **Lembretes de DARF**: `b3-ir calendario` e a página geram um arquivo para a agenda, sem valores.
- **`imposto_acumulado`** no CSV: imposto abaixo de R$ 10 que veio de meses anteriores.

### Corrigido
- **Volta das ações alugadas** com preço no extrato não é mais apontada como compra que falta.

## [0.8.1] - 2026-12-26

### Corrigido
- **Vendas que só aparecem no extrato de Movimentação** faziam o programa dizer "Nenhuma venda no
  período". Agora o resultado sai como incompleto, com os ativos e os meses das vendas que faltam
  calcular, e o comando termina com o código 3. Compras que faltam continuam sendo só um aviso.

## [0.8.0] - 2026-12-26

### Alterado
- **Units (TAEE11, KLBN11 e outras) não usam mais a isenção de R$ 20 mil** nem somam no limite das
  ações. A Receita lê a isenção como exclusiva de ações (Solução de Consulta Cosit 166/2021, item
  18). Nenhum texto oficial cita as units, e o programa avisa. Refaça o cálculo se vendeu units.

### Corrigido
- **Cessão de direitos de subscrição** com saída e entrada no mesmo dia aparecia como uma compra
  sem valor e deixava o resultado incompleto. Agora é um aviso.
- **Leilão de fração**: o programa diz que é uma venda, com o valor e a quantidade a lançar no CSV,
  e para de pedir depois que você lança.
- **Extrato da B3 em PDF**: a mensagem agora pede a planilha, em vez de falar em nota.
- Mensagens técnicas em inglês não aparecem mais no meio do resultado ao ler PDFs e planilhas.
- Os avisos de "Atualização" do extrato de Movimentação viraram um só.

## [0.7.0] - 2026-12-25

### Adicionado
- **Direito comprado e exercido**: o valor pago pelo direito soma ao custo da ação ou cota. Também
  vale para quem não tinha o ativo antes.

### Corrigido
- Um direito comprado e vencido não empresta mais o custo a outro, de uma emissão posterior com o
  mesmo código.
- Uma subscrição feita depois de vender todas as ações ou cotas não é mais recusada.

## [0.6.0] - 2026-12-25

### Adicionado
- **Venda de direitos de subscrição**, de ações e de FII: 15% sobre o lucro, sem a isenção de
  R$ 20 mil (Solução de Consulta Cosit 166/2021). O direito recebido de graça tem custo zero.

### Corrigido
- **Direitos de FII e de Fiagro eram calculados como cotas**, com 20% em vez de 15%, e o prejuízo
  ia para o saldo de FII. Refaça o cálculo se você negociou algum, como ALZR12.

## [0.5.0] - 2026-12-25

### Adicionado
- **Subscrições**: o direito exercido no extrato de Movimentação entra na carteira pelo preço pago.
  Também pelo CSV, com o tipo `subscricao`.

### Corrigido
- **Linhas do extrato de Movimentação sem efeito no imposto** marcavam o resultado como
  incompleto: renda fixa e Tesouro Direto, aluguel de ações, etapas da subscrição e transferência
  entre corretoras. Agora cada tipo vira um aviso só.
- Ações emprestadas e compras de Tesouro Direto não aparecem mais como negócios que faltam.

## [0.4.0] - 2026-12-25

### Adicionado
- Versão para navegador (`browser/`): o mesmo cálculo em uma página estática, sem instalar nada
  e sem enviar os arquivos, com leitura de PDF e uso sem internet. Em
  <https://staffetoxic.github.io/b3-ir/>.
- **Imposto mínimo de altas rendas (IRPFM)**: `b3-ir imposto-minimo` e a seção "Altas rendas" da
  página estimam o imposto a mais de quem recebe acima de R$ 600 mil no ano, a partir de 2026.
  O redutor pelo imposto da empresa não é calculado.

## [0.3.0] - 2026-12-25

### Corrigido
- **Notas em PDF lidas errado passavam em silêncio**: quantidade, preço ou custo que o leitor
  não entendia virava zero. Agora cada nota é conferida com "Valor líquido das operações" e
  "Líquido para"; se não bater, é recusada com os dois valores. Corretagem, ISS e IRRF de day
  trade, que não eram lidos, entram quando os totais confirmam.
- **CSV com coluna desconhecida ou repetida** (por exemplo `custo` em vez de `custos`) era lido
  sem aquele valor. Agora é recusado, com os nomes aceitos. Aspas sem par também.
- **XLSX com tamanho declarado errado perdia linhas.** Arquivo com dados em mais de uma aba é
  recusado, e valor que não bate com quantidade vezes preço gera aviso.
- **Venda sem a compra parava o cálculo inteiro.** Agora só o ativo com problema fica de fora;
  a venda ainda conta no limite de R$ 20 mil, com aviso no mês.
- DARF com um centavo a menos quando o preço médio era uma dízima (29,065 virava 29,06).
- Número absurdo, como `9e30`, derrubava o cálculo; agora é recusado com a linha.
- Um arquivo com defeito inesperado não derruba mais a leitura dos outros nem a página.
- Interface web: escolher o mesmo arquivo de novo não fazia nada.
- Classe dos fundos: Fiagros eram calculados como ETF (15% em vez de 20%), e ETFs de renda
  fixa fora do catálogo podiam ser tratados como FII. As classes agora vêm das listas
  oficiais da B3. **Quem usou versões anteriores com esses ativos deve refazer o cálculo.**
- Extrato de Negociação: negócios do "Mercado Fracionário" eram recusados.
- Um ativo não suportado não impede mais o cálculo dos outros.
- CSV salvo pelo Excel em Windows-1252 é lido corretamente.
- **Arquivos repetidos ou com períodos sobrepostos eram contados em dobro**: negócios,
  eventos e proventos. Agora cada linha conta uma vez, com aviso.
- **`1.000` era lido como 1**: números ambíguos passam a ser recusados com a explicação.
- Day trade não era reconhecido quando o nome da corretora variava em maiúsculas ou espaços;
  com nomes diferentes ou vazios, o programa avisa.
- Extrato de Movimentação: estorno de provento era somado, e "Rendimento" de ação ou ETF
  entrava como rendimento isento de FII.
- JSON: `incompleto` e `nao_suportados` indicam quando algum arquivo ou ativo ficou de fora.
- Limite de dividendos de R$ 50 mil por mês somado por empresa, e não por ticker.
- Interface web: um erro não deixa mais o resultado anterior na tela, e DARF já vencido aparece
  como pendência.
- Interface web: com a sessão expirada, a página podia mostrar um erro de rede no lugar da
  explicação.
- Anos sem negócios, mas com ativos em carteira, não apareciam na interface web.

### Adicionado
- BDRs e Fiagros. FI-Infra, FIP, FIDC e ETF de renda fixa são recusados com o motivo.
- Opções de compra e de venda, para titular e lançador: prêmio, vencimento e exercício.
- CSV: `saldo_inicial`, `prejuizo_anterior`, `troca_ticker` e `restituicao_capital`.
- `b3-ir explicar`: o cálculo de um mês passo a passo, com a fonte legal; também na
  interface web.
- `b3-ir simular`: imposto estimado de uma venda antes de fazê-la.
- `b3-ir darf`: multa e juros de um DARF pago em atraso.
- `b3-ir posicoes --formato csv`.
- `b3-ir declaracao` e aba **Declaração**: cada valor com o campo onde informar, descrição
  pronta, botão de copiar e marca de "Já preenchi".
- Gráficos do ano: resultado, limite de isenção, prejuízo a compensar e proventos por mês.
- CSV `darf_pago` e aba **DARFs**: pago, a vencer ou vencido, com multa e juros.
- `b3-ir conferir` e aba **Conferência**: o que falta ou parece errado antes de declarar.
- `b3-ir pacote`: zip com planilhas, cálculo de cada mês e relatório para imprimir.
- Aba **Simulação**, com dois cenários lado a lado.
- Avisos para casos que mudam o imposto: negócios perto da data de um desdobramento, compras
  que só aparecem na Movimentação, código de opção reutilizado e pontos em que a norma não é
  clara (units, day trade no limite de R$ 20 mil, venda no dia do exercício).

## [0.2.0] - 2026-12-23

### Corrigido
- Vencimento do DARF: em dezembro, passa a ser o penúltimo dia útil (30/12/2026, e não
  31/12), porque não há atendimento bancário no último dia útil do ano. Carnaval,
  Sexta-feira santa e Corpus Christi no fim do mês também antecipam o vencimento.

### Adicionado
- Tema escuro na interface web, conforme a preferência do sistema.
- Executáveis para Linux (x64) e macOS (arm64) na release.
- Testes de propriedade com Hypothesis para rateio, day trade e preço médio.

## [0.1.1] - 2026-11-12

### Segurança
- Executáveis e pacotes da release com atestado de origem (`gh attestation verify`).
- Análise de segurança com CodeQL, OpenSSF Scorecard e Dependabot; Actions fixadas por
  SHA e com permissões mínimas.
- `SECURITY.md` com relato privado de vulnerabilidades.
- Release pronta para publicar no PyPI (Trusted Publishing), a ser ativada.

## [0.1.0] - 2026-11-12

Primeira versão pública.

### Adicionado
- Especificação, plano e contratos do MVP (`specs/001-ir-mvp/`).
- Termo de isenção de responsabilidade.
- Estrutura do pacote, CI, modelos de domínio e registro de regras fiscais.
- Núcleo de cálculo: preço médio, day trade, apuração mensal, DARF.
- CLI `mensal` e `posicoes` com entrada em CSV.
- Textos oficiais das leis e da IN RFB 1.585/2015 em `legislacao/`, com regras
  verificadas e rastreáveis.

- Leitura de notas SINACOR em PDF via correpy (extra opcional `pdf`).
- Catálogo de ativos do COTAHIST da B3: resolve o nome de pregão da nota para o
  ticker e classifica FII, ETF e ação.

- Extratos da Área do Investidor da B3 (Negociação e Movimentação) e deduplicação
  entre notas e extrato.

- Relatório anual (`b3-ir anual`): bens e direitos em 31/12, renda variável mês a
  mês, rendimentos isentos e JCP, em texto, JSON e CSV para Excel.
- Regras com vigência: IRRF sobre JCP de 15% até 2025 e 17,5% a partir de 2026 (LC
  224/2025); retenção sobre dividendos acima de R$ 50 mil/mês a partir de 2026.
- Leis 9.249/1995 e 9.250/1995 e LC 224/2025 em `legislacao/`.

- Interface no navegador (`b3-ir web`): arrastar arquivos ou pastas e ver resumo,
  apuração mensal, carteira, declaração anual e avisos; servidor só local, com token
  persistente entre reinícios e aceite obrigatório do termo de isenção a cada uso.
- Executável para Windows (`b3-ir-windows-x64.exe`) e wheel publicados pela release.

### Corrigido
- Day trade agora exige a mesma corretora (Lei 9.959/2000, art. 8º).
- Saldo de IRRF não passa de um ano para o outro.

[0.7.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.7.0
[0.6.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.6.0
[0.5.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.5.0
[0.4.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.4.0
[0.3.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.3.0
[0.2.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.2.0
[0.1.1]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.1.1
[0.1.0]: https://github.com/StaffeToxic/b3-ir/releases/tag/v0.1.0
