# Avisos de terceiros

## Dados

- **`src/b3_ir/data/ativos.csv`**: derivado das Séries Históricas de cotações
  (COTAHIST) publicadas pela B3 S.A. – Brasil, Bolsa, Balcão em
  <https://www.b3.com.br/>. Contém apenas ticker, classe, nome de pregão,
  especificação e a data da última cotação vista. O b3-ir não tem vínculo com a B3.
- **`src/b3_ir/data/selic.csv`**: taxa Selic mensal, série 4390 do Sistema Gerenciador de
  Séries Temporais do Banco Central do Brasil (<https://www.bcb.gov.br/>).
- **`src/b3_ir/data/ptax.csv`**: cotações de fechamento PTAX (USD, EUR e GBP), dos dados
  abertos do Banco Central do Brasil (<https://dadosabertos.bcb.gov.br/>), sob a
  [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/). O arquivo
  segue essa mesma licença, não a MIT do restante do projeto.
- **`legislacao/`**: textos de leis e atos oficiais (Planalto e Receita Federal),
  não protegidos por direito autoral (Lei 9.610/1998, art. 8º, IV).

## Versão para navegador

O site montado por `browser/build.py` inclui Pyodide (MPL-2.0), Python (PSF-2.0), PyMuPDF
(**AGPL-3.0**), correpy (Apache-2.0), openpyxl e et_xmlfile (MIT). Como obra combinada, é
distribuído sob os termos da AGPL-3.0; as licenças e o link do código-fonte exato vão no
próprio site, em `licencas.txt`.

## Dependências opcionais

- **correpy** (Apache-2.0), usado só com o extra `pdf` para ler notas SINACOR.
  Depende do **PyMuPDF**, licenciado como **AGPL-3.0** (ou licença comercial da
  Artifex). Quem instala `b3-ir[pdf]` deve observar os termos da AGPL-3.0.
