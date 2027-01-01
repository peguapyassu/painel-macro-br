# Painel Macro AG Capital

Site estático de conjuntura e mercados do Brasil, com dados gratuitos versionados em JSON e coleta por GitHub Actions. Não é tempo real nem recomendação de investimento.

## Estrutura
- `index.html`, `assets/js/extras.js`, `assets/js/ativos.js`: telas, gráficos, CSV e metadados
- `config/series.json`: catálogo de séries, defasagem tolerada e `juro_neutro` (5% real)
- `scripts/atualizar.py` (SGS, Ipeadata, Focus), `analises.py` (quadrante, semáforo), `mercados.py` (Tesouro, moedas)
- `data/`: gerado pela automação (`dados.json`, `mercados.json`)

Rodar localmente: `python scripts/atualizar.py && python -m http.server` (Python 3.9+, sem dependências).

## Fontes e códigos
**BCB SGS**
- Juros: 432, 11, 1178, 4390, 4189, 12, 4391, 4392, 226; câmbio: 1
- Inflação: 433, 13522, 13521 (meta), 7478, 188, 10844, 11428, 4449, 189, 190, 7447, 225, 21379; núcleos 11427, 27839, 4466, 16122, 28750
- Atividade e trabalho: 24364, 22109, 22110, 22113, 24352, 28544, 24369, 4393 (FecomercioSP, não FGV), 7341 (ICEI)
- Crédito: 20539, 20622, 20714, 20783, 21082, 21083, 21084, 21112, 21114, 21151, 21003, 20631–20633, 29037, 29034
- Fiscal: 13762, 4513, 5793, 5760, 5727
- Externo: 22701, 22707, 22885, 3546

**Ipeadata:** `IGP12_INCCG12` (INCC-DI), `CAGED12_SALDON12` (Novo Caged).
**Focus (Olinda):** anuais, mensais, trimestrais, Selic por reunião, 12 meses suavizado e Top 5; `baseCalculo=0` onde existe.
**Tesouro Transparente:** Selic, Prefixado e IPCA+, taxa e PU de Compra Manhã.
**Moedas:** PTAX Olinda (principais) e CSV de fechamento do BCB (emergentes e ARS), taxa de venda em R$.

## Regras de sinal e cálculo
- Verde = alívio/melhora; vermelho = pressão/piora; azul = neutro.
- 5793 e 5727 seguem a convenção NFSP (positivo = déficit) e são invertidos: no painel, + = superávit. 5760 (juros) não é invertido.
- Meta: centro pela série 13521; banda fixada no código (±2 p.p. até 2016, ±1,5 desde 2017).
- Núcleos 12m: cada núcleo composto em 12 meses; depois, média dos cinco.
- Juro real: ex-post (Selic meta × IPCA 12m); ex-ante (média das 8 próximas reuniões × IPCA 12m do Focus).
- Concessões reais: deflacionadas pelo IPCA, a preços do último mês, sem ajuste sazonal.
- Semáforo: nota de −1 a +1; **Alívio** (≤ −0,33), **Atenção**, **Pressão** (≥ +0,33).
- Quadrante: zero = mediana histórica (crescimento) e meta sem aceleração (inflação); troca de regime exige 2 meses.

## Periodicidade e defasagem tolerada
Workflow em dias úteis às 20h30 (Brasília), no push em `main` e manual. Commit só com dado novo.

| Grupo | Tolerância desde a data de referência |
|---|---|
| Juros e câmbio diários, mercados | 7 dias |
| Focus | 10 dias |
| Inflação | 75 dias |
| Crédito e externo | 95 dias |
| Atividade e fiscal mensais | 100–110 dias |
| Trimestrais (rotuladas 3T26) | 200 dias |

Se uma fonte falhar, o último dado válido é mantido e a aba Saúde avisa.

## Limitações conhecidas
- Histórico revisado, não a safra original de cada divulgação.
- Top 5 Selic usa médio prazo (M) e, na falta, C ou L; a tela indica "tipo C".
- Implícita do Tesouro é aproximação (vencimentos e durações diferentes); não é DI nem ETTJ ANBIMA. O Focus comparado é a média simples das medianas anuais disponíveis até o vencimento, com os anos indicados.
- NUCI (24352) e Massa (28544): origem/conceito ainda não confirmados nos metadados do SGS.
- ICEI é trimestral e repete o último valor no quadrante.
- Cards de juro real não têm histórico.
- Ipeadata pode dar timeout (25 s, 2 tentativas).

## Deploy
**GitHub Pages:** *Settings → Pages → Source: GitHub Actions*; depois *Actions → Atualizar dados → Run workflow*.
**Vercel:** importe o repositório, preset "Other", sem comando de build, diretório raiz. Cada commit de dados gera um novo deploy.

## Aba Ativos (`assets/js/ativos.js`)
Cinco sub-abas: **Índices e global** (inclui juros dos EUA e razões `SMLL`, `IFNC`, `IMAT` sobre `IBOV`), **Commodities e cripto**, **Ações** (40, P/VP), **Fundos** (14 FIIs e 2 Fiagros: VP/cota, P/VP, DY 12m, P/Proventos) e **Fluxo B3** (diário, semanal, mensal e anual).
`config/ativos.json` define a lista. O IBGE aparece em *Atividade* e a base 100 das moedas em *Mercados*, ambos via `extras.js`.

## Workflow `atualizar-cotacoes.yml`
Dias úteis às 19h (Brasília): cotações e extras. Sábado: também fundamentos. Manual: caixas `fundamentos` e `extras`. Usa a mesma fila de deploy do `atualizar-dados.yml`.

| Script | Saída |
|---|---|
| `atualizar_cotacoes.py` | `cotacoes.json` (Yahoo, CoinGecko) |
| `atualizar_fundamentos.py` | `fundamentos.json` (CVM) |
| `atualizar_extras_macro.py` | `atividade_ibge.json`, `fluxo_b3.json`, `juros_eua.json` |

- **Anti-regressão:** um `ref` mais antigo não sobrescreve o salvo; `moeda` nula preserva a anterior (Euro Stoxx 50 assume EUR). Pontos 5× fora da mediana vizinha são descartados.
- **Histórico:** 252 pregões por ativo, 365 dias em cripto, até 800 nos índices `.SA` que só acumulam.
- **Fundamentos †:** quantidade de ações ×1.000 quando a CVM informa em milhares (inferido; a causa fica registrada no JSON). `*` indica balanço individual.
- **IBGE SIDRA:** tabelas 8888, 8880, 8881 e 8688, índice dessazonalizado (2022=100) e variações oficiais.
- **Juros EUA:** US02Y e TIPS 10Y dos CSVs do U.S. Treasury, com fallback para o ano anterior; variações em p.p. (US10Y do Yahoo é variação relativa em %).
- **Fluxo B3:** Dados de Mercado (a partir da B3), R$ milhões, D+2. Períodos parciais são marcados. **Atenção aos termos:** os dados são vendidos por API pelo terceiro; atribuir a fonte pode não autorizar a republicação. Confira antes de manter público. O CSV oficial da B3 retornou 403 no runner.

Yahoo e os endpoints da B3 não são APIs oficiais documentadas.

## Pendências
`IEE`, `IAGRO` e `IGMI-C` seguem sem fonte automática.

## Visual e uso
Monitor de mercado de uso pessoal: IBM Plex Sans/Mono (Google Fonts, com fontes do sistema como reserva), relógios BRT, UTC e NY, faixa de cotações montada com `cotacoes.json`, `mercados.json` e `juros_eua.json` (dados de fechamento, não tempo real) e **Modo Monitor** (preferência no navegador, com tela cheia). Ao publicar JS novo, troque o `?v=` das tags `<script>` no `index.html`.
