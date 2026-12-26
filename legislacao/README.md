# Legislação

Textos oficiais das normas que fundamentam as regras do b3-ir, em Markdown
versionado. O formato segue o do projeto
[normas-cvm](https://github.com/StaffeToxic/normas-cvm): um arquivo por norma em
`<órgão>/<família>/<ano>/<id>.md`, com metadados em YAML.

| Norma | Arquivo | Usada para |
|---|---|---|
| Lei 7.713/1988 | [federal/leis/1988/lei-7713-1988.md](federal/leis/1988/lei-7713-1988.md) | Custo médio de títulos e valores mobiliários (art. 16, § 2º) |
| Lei 8.668/1993 | [federal/leis/1993/lei-8668-1993.md](federal/leis/1993/lei-8668-1993.md) | Alíquota de FII |
| Lei 8.981/1995 | [federal/leis/1995/lei-8981-1995.md](federal/leis/1995/lei-8981-1995.md) | Custo médio, compensação de perdas |
| Lei 9.249/1995 | [federal/leis/1995/lei-9249-1995.md](federal/leis/1995/lei-9249-1995.md) | Dividendos isentos (art. 10); IRRF sobre JCP (art. 9º, § 2º) |
| Lei 9.250/1995 | [federal/leis/1995/lei-9250-1995.md](federal/leis/1995/lei-9250-1995.md) | Retenção sobre dividendos acima de R$ 50 mil/mês a partir de 2026 (art. 6º-A) |
| Lei 9.430/1996 | [federal/leis/1996/lei-9430-1996.md](federal/leis/1996/lei-9430-1996.md) | DARF mínimo de R$ 10 |
| Lei 9.779/1999 | [federal/leis/1999/lei-9779-1999.md](federal/leis/1999/lei-9779-1999.md) | Redação atual do art. 18 da Lei 8.668 (FII) |
| Lei 9.959/2000 | [federal/leis/2000/lei-9959-2000.md](federal/leis/2000/lei-9959-2000.md) | Day trade: definição e IRRF de 1% |
| Lei 11.033/2004 | [federal/leis/2004/lei-11033-2004.md](federal/leis/2004/lei-11033-2004.md) | Alíquotas, IRRF de 0,005%, isenção de R$ 20 mil |
| Lei 11.051/2004 | [federal/leis/2004/lei-11051-2004.md](federal/leis/2004/lei-11051-2004.md) | Contratos futuros: o resultado conta no encerramento da posição (art. 32, § 2º, II) |
| Lei 15.270/2025 | [federal/leis/2025/lei-15270-2025.md](federal/leis/2025/lei-15270-2025.md) | Retenção sobre dividendos a partir de 2026 |
| LC 224/2025 | [federal/leis-complementares/2025/lcp-224-2025.md](federal/leis-complementares/2025/lcp-224-2025.md) | IRRF sobre JCP de 17,5% a partir de 2026 (arts. 8º e 14, III) |
| IN RFB 1.585/2015 | [rfb/instrucoes-normativas/2015/in-rfb-1585-2015.md](rfb/instrucoes-normativas/2015/in-rfb-1585-2015.md) | Regulamentação da renda variável |
| IN SRF 84/2001 | [rfb/instrucoes-normativas/2001/in-srf-84-2001.md](rfb/instrucoes-normativas/2001/in-srf-84-2001.md) | Ganho de capital de criptoativos: custo, taxas e prejuízo |
| IN SRF 599/2005 | [rfb/instrucoes-normativas/2005/in-srf-599-2005.md](rfb/instrucoes-normativas/2005/in-srf-599-2005.md) | Isenção de R$ 35 mil no mês |
| IN RFB 2.291/2025 | [rfb/instrucoes-normativas/2025/in-rfb-2291-2025.md](rfb/instrucoes-normativas/2025/in-rfb-2291-2025.md) | Informação mensal de criptoativos (DeCripto) |
| Lei 14.754/2023 | [federal/leis/2023/lei-14754-2023.md](federal/leis/2023/lei-14754-2023.md) | Aplicações financeiras no exterior (arts. 2º a 4º, 9º e 15) |
| IN RFB 2.180/2024 | [rfb/instrucoes-normativas/2024/in-rfb-2180-2024.md](rfb/instrucoes-normativas/2024/in-rfb-2180-2024.md) | Aplicações financeiras no exterior (arts. 8º a 12 e 57) |

## Metadados

| Campo | Significado |
|---|---|
| `id` | Identificador estável (`lei-11033-2004`) |
| `tipo`, `numero`, `data`, `orgao`, `titulo` | Identificação da norma |
| `ementa` | Ementa como publicada no texto oficial |
| `versao_texto` | Texto compilado da fonte na data do download. Trechos tachados são omitidos, mas o Planalto nem sempre tacha redações antigas: quando um dispositivo aparece mais de uma vez, vale o de anotação mais recente |
| `fonte` | URL oficial baixada |
| `sha256_fonte` | SHA-256 dos bytes baixados, para conferir a origem |
| `formato_fonte` | `planalto-html` ou `rfb-api` |
| `baixado_em` | Data do download |

## Atualizar

```bash
python scripts/atualizar_legislacao.py
```

O script baixa as fontes, regenera os arquivos e atualiza o SHA-256. Revise o
`git diff`: uma mudança no texto de uma norma pode exigir atualizar
[`src/b3_ir/rules.py`](../src/b3_ir/rules.py) e
[`docs/regras-fiscais.md`](../docs/regras-fiscais.md).

## Aviso

Esta é uma cópia para consulta e rastreabilidade. Os textos de lei e atos
oficiais não são protegidos por direito autoral (Lei 9.610/1998, art. 8º, IV).
**Somente os textos publicados no Diário Oficial da União têm valor legal.**
