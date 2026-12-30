# Painel Macro BR

Site estático de conjuntura e mercados do Brasil, com dados gratuitos versionados em JSON e coleta por GitHub Actions. Não é tempo real nem recomendação de investimento.

## Estrutura
- `index.html`, `assets/js/extras.js`: telas, gráficos, CSV e metadados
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

## Watchlist (em validação)
*Actions → Validar ativos* (`validar-ativos.yml`, manual) testa B3, Yahoo, FRED, CoinGecko e CVM com a lista de `config/ativos.json` e publica `relatorio_ativos.txt` como artefato. Yahoo e o endpoint da B3 não são APIs oficiais documentadas: avalie os termos antes de publicar cotações.
