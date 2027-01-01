#!/usr/bin/env python3
"""Testa fontes do Passo 4 (só biblioteca padrão). Gera relatorio_passo4.txt."""
import base64
import csv
import datetime as dt
import io
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request

LOG, PLACAR, RESUMO = [], {"OK": 0, "ERRO": 0}, []
HOJE = dt.date.today()


def log(m=""):
    print(m, flush=True)
    LOG.append(m)


def baixar(url, dados=None, timeout=20):
    cab = {"User-Agent": "Mozilla/5.0 (painel-macro-br)", "Accept": "*/*"}
    if dados is not None:
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8-sig", "replace")


def teste(nome, fn):
    try:
        msg = fn()
        status = "OK"
    except Exception as e:  # um erro não interrompe os demais
        msg, status = f"{type(e).__name__}: {e}"[:300], "ERRO"
    PLACAR[status] += 1
    RESUMO.append(f"{status:4} {nome}")
    log(f"{status:4} {nome}: {msg}")
    time.sleep(0.5)


def limpo(html, n=600):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())[:n]


# ---------- 1. Fluxo por tipo de investidor ----------
def pagina_b3():
    t = baixar("https://b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/"
               "consultas/mercado-a-vista/dados-de-mercado/")
    links = sorted(set(re.findall(r'href="([^"]+\.(?:xlsx?|csv|zip|pdf))"', t, re.I)))
    return f"{len(t)} bytes; arquivos na página: {links[:8]}"


def descobrir_bdi():
    """Procura nos scripts do Boletim Diário os nomes de tabela ligados a investidores."""
    base = "https://arquivos.b3.com.br/bdi/"
    html = baixar(base)
    scripts = re.findall(r'<script[^>]+src="([^"]+\.js)"', html)
    achados = set()
    for s in scripts[:8]:
        js = baixar(urllib.parse.urljoin(base, s), timeout=30)
        achados |= set(re.findall(r'["\'`]([\w/.-]{0,40}(?:nvestor|articip|nvestidor)[\w/.-]{0,40})["\'`]', js))
        achados |= set(re.findall(r'["\'`]([\w/.-]{0,30}bdi/[\w/.-]{2,50})["\'`]', js))
    if not achados:
        raise ValueError(f"nada encontrado em {len(scripts)} scripts; HTML: {limpo(html, 200)}")
    return sorted(achados)[:40]


def tabela_bdi(nome):
    erros = []
    for atras in range(2, 7):  # defasagem D+2
        d = HOJE - dt.timedelta(days=atras)
        if d.weekday() > 4:
            continue
        try:
            t = baixar(f"https://arquivos.b3.com.br/bdi/table/{nome}/{d}/{d}/1/100", dados=b"{}")
            if '"values"' in t and '"values":[]' not in t.replace(" ", ""):
                return f"data {d}: {t[:900]}"
            erros.append(f"{d}: vazio {t[:80]}")
        except Exception as e:
            erros.append(f"{d}: {e}")
    raise ValueError("; ".join(erros)[:250])


def terceiro():
    t = baixar("https://www.dadosdemercado.com.br/fluxo")
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)
    if len(linhas) < 2:
        raise ValueError("sem tabela no HTML")
    return f"{len(linhas) - 1} linhas; amostra: " + " || ".join(limpo(x, 150) for x in linhas[:4])


# ---------- 2. Histórico de índices ----------
def indice(cod, ano):
    p = json.dumps({"index": cod, "language": "pt-br", "year": str(ano)}, separators=(",", ":"))
    t = baixar("https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/"
               + base64.b64encode(p.encode()).decode())
    r = json.loads(t).get("results")
    if not r:
        raise ValueError("sem resultados")
    pts = [(int(k[9:]), x["day"], v) for x in r for k, v in x.items() if k.startswith("rateValue") and v]
    if not pts:
        raise ValueError("resultados vazios")
    pts.sort()
    return (f"{len(pts)} pregões, meses {pts[0][0]}-{pts[-1][0]}; "
            f"primeiro {pts[0][1:]} último {pts[-1][1:]}")


# ---------- 3. SIDRA ----------
def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


def sidra(tabela):
    m = json.loads(baixar(f"https://servicodados.ibge.gov.br/api/v3/agregados/{tabela}/metadados", timeout=30))
    log(f"      tabela {tabela}: {m['nome']}")
    log(f"      variáveis: {[(v['id'], v['nome']) for v in m['variaveis']]}")
    var = next((v for v in m["variaveis"] if "com ajuste sazonal" in sem_acento(v["nome"])
                and "indice" in sem_acento(v["nome"])), None)
    if not var:
        raise ValueError("sem número-índice com ajuste sazonal")
    filtro, escolhas = "", []
    for c in m.get("classificacoes", []):
        cats = c["categorias"]
        cat = next((x for p in ("industria geral", "volume", "total") for x in cats
                    if p in sem_acento(x["nome"])), cats[0])
        filtro += f"/c{c['id']}/{cat['id']}"
        escolhas.append(f"{c['id']}={cat['id']} ({cat['nome']})")
    url = f"https://apisidra.ibge.gov.br/values/t/{tabela}/n1/all/v/{var['id']}/p/last%203{filtro}"
    d = json.loads(baixar(url, timeout=30))[1:]
    if not d:
        raise ValueError("consulta vazia: " + url)
    return f"v{var['id']} {escolhas}: " + ", ".join(f"{x['D3N']}={x['V']}" for x in d)


# ---------- 4. Tesouro dos EUA ----------
def treasury(tipo, coluna):
    for ano in (HOJE.year, HOJE.year - 1):  # no início de janeiro o ano novo pode estar vazio
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
               f"daily-treasury-rates.csv/{ano}/all?type={tipo}&field_tdr_date_value={ano}&page&_format=csv")
        d = list(csv.DictReader(io.StringIO(baixar(url, timeout=30))))
        d = [x for x in d if x.get("Date")]
        if d:
            d.sort(key=lambda x: dt.datetime.strptime(x["Date"], "%m/%d/%Y"))
            col = next(k for k in d[-1] if k.upper().replace(" ", "") == coluna)
            return f"{len(d)} datas; " + ", ".join(f"{x['Date']}={x[col]}%" for x in d[-3:])
    raise ValueError("CSV sem linhas")


def main():
    log(f"Validação Passo 4 - {dt.datetime.now():%d/%m/%Y %H:%M} UTC")
    log("\n== 1. Fluxo por tipo de investidor ==")
    teste("B3 página Dados de Mercado", pagina_b3)
    teste("B3 BDI descoberta de tabelas", descobrir_bdi)
    for nome in ("InvestorParticipation", "ParticipationOfInvestors"):  # candidatos NÃO confirmados
        teste(f"B3 BDI tabela {nome} (candidato)", lambda: tabela_bdi(nome))
    teste("Terceiro dadosdemercado.com.br/fluxo", terceiro)
    log("\n== 2. Histórico de índices B3 ==")
    for cod in ("IBOV", "SMLL", "IFNC", "IMAT"):
        for ano in (HOJE.year - 2, HOJE.year - 1, HOJE.year):
            teste(f"B3 {cod} {ano}", lambda: indice(cod, ano))
    for cod in ("IEEX", "IEE", "IAGRO", "IAGRO-FFS", "IAGFS"):
        teste(f"B3 {cod} {HOJE.year - 1}", lambda: indice(cod, HOJE.year - 1))
    log("\n== 3. IBGE SIDRA ==")
    for nome, t in (("PIM-PF", 8888), ("PMC restrito", 8880), ("PMC ampliado", 8881),
                    ("PMS 8688", 8688), ("PMS 8693", 8693)):
        teste(f"SIDRA {nome} ({t})", lambda: sidra(t))
    log("\n== 4. Tesouro dos EUA ==")
    teste("US02Y nominal", lambda: treasury("daily_treasury_yield_curve", "2YR"))
    teste("TIPS 10Y real", lambda: treasury("daily_treasury_real_yield_curve", "10YR"))
    log("\n== RESUMO ==")
    for linha in RESUMO:
        log(linha)
    log(f"OK: {PLACAR['OK']} | ERRO: {PLACAR['ERRO']}")
    with open("relatorio_passo4.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LOG))


if __name__ == "__main__":
    main()
