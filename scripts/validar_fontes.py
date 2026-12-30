#!/usr/bin/env python3
"""Teste vivo das fontes do dashboard. Só biblioteca padrão (Python 3.9+).

Uso: python scripts/validar_fontes.py
Gera: relatorio_validacao.txt (envie esse arquivo de volta).
"""
import base64
import csv
import datetime as dt
import io
import json
import time
import urllib.parse
import urllib.request

HOJE = dt.date.today()
LINHAS = []


def log(msg=""):
    print(msg, flush=True)
    LINHAS.append(msg)


def baixar(url, tentativas=3, timeout=60):
    erro = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (painel-macro; validacao)",
                "Accept": "application/json, text/csv, */*",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # registra e tenta de novo
            erro = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{type(erro).__name__}: {erro}")


def texto(b):
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def js(url, **kw):
    return json.loads(texto(baixar(url, **kw)))


def secao(nome):
    log(f"\n=== {nome} ===")


def seguro(rotulo, fn):
    try:
        fn()
    except Exception as e:
        log(f"ERRO  {rotulo}: {e}")


# ---------------- SGS ----------------
# codigo: (frequencia D/M, o que esperamos que seja)
SGS = {
    432: ("D", "Selic meta"), 11: ("D", "Selic diaria"), 1178: ("D", "Selic anualizada 252"),
    4390: ("M", "Selic acum. mes"), 4189: ("M", "Selic mes anualizada"),
    12: ("D", "CDI diario"), 4391: ("M", "CDI acum. mes"), 4392: ("M", "CDI mes anualizado"),
    226: ("D", "TR"), 1: ("D", "PTAX USD venda"),
    433: ("M", "IPCA mensal"), 13522: ("M", "IPCA 12m"), 13521: ("M", "Meta de inflacao"),
    7478: ("M", "IPCA-15"), 188: ("M", "INPC"), 10844: ("M", "IPCA servicos"),
    11428: ("M", "IPCA livres"), 4449: ("M", "IPCA monitorados"), 189: ("M", "IGP-M"),
    190: ("M", "IGP-DI"), 7447: ("M", "IGP-10"), 225: ("M", "IPA-DI"),
    11427: ("M", "Nucleo EX0"), 27839: ("M", "Nucleo EX3"), 4466: ("M", "Nucleo MS"),
    16122: ("M", "Nucleo DP"), 28750: ("M", "Nucleo P55"), 21379: ("M", "Difusao"),
    24364: ("M", "IBC-Br dessaz"), 22109: ("M", "PIB tri dessaz"),
    22110: ("M", "Consumo familias dessaz"), 22102: ("M", "FBCF SEM ajuste (suspeita)"),
    22113: ("M", "FBCF dessaz"), 4393: ("M", "ICC Fecomercio"), 7341: ("M", "ICEI CNI"),
    24369: ("M", "Desocupacao PNAD"), 28544: ("M", "Massa salarial (confirmar)"),
    24352: ("M", "NUCI (candidato)"), 1344: ("M", "NUCI (candidato)"),
    20539: ("M", "Saldo credito"), 20622: ("M", "Credito % PIB"), 20714: ("M", "Taxa media"),
    20783: ("M", "Spread"), 21082: ("M", "Inad total"), 21083: ("M", "Inad PJ"),
    21084: ("M", "Inad PF"), 21112: ("M", "Inad PF livres"), 21114: ("M", "Inad PF nao consig."),
    21151: ("M", "Inad PF imobiliario (confirmar)"), 29037: ("M", "Endividamento"),
    29034: ("M", "Comprometimento"), 21003: ("M", "Atraso 15-90d total"),
    20631: ("M", "Concessoes total"), 20632: ("M", "Concessoes PJ"), 20633: ("M", "Concessoes PF"),
    13762: ("M", "DBGG % PIB"), 4513: ("M", "DLSP % PIB"), 5793: ("M", "Primario 12m"),
    5760: ("M", "Juros nominais 12m"), 5727: ("M", "Nominal 12m"),
    22707: ("M", "Balanca comercial"), 3546: ("M", "Reservas liquidez"),
    22701: ("M", "Transacoes correntes"), 22885: ("M", "IDP liquido"),
}


def nome_catalogo(codigo):
    url = ("https://dadosabertos.bcb.gov.br/api/3/action/package_search?rows=1&fq="
           + urllib.parse.quote(f"name:{codigo}-*"))
    try:
        res = js(url, tentativas=1, timeout=30)["result"]["results"]
        return res[0]["title"] if res else "(nao catalogado)"
    except Exception:
        return "(catalogo indisponivel)"


def testar_sgs():
    secao("BCB SGS  [codigo | esperado | nome no catalogo | n | primeira..ultima = valor]")
    for cod, (freq, esperado) in SGS.items():
        def um():
            ini = HOJE - dt.timedelta(days=45 if freq == "D" else 900)
            q = urllib.parse.urlencode({
                "formato": "json",
                "dataInicial": ini.strftime("%d/%m/%Y"),
                "dataFinal": HOJE.strftime("%d/%m/%Y"),
            })
            d = js(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{cod}/dados?{q}")
            if not d:
                log(f"VAZIO {cod} | {esperado} | {nome_catalogo(cod)}")
                return
            log(f"OK    {cod} | {esperado} | {nome_catalogo(cod)} | {len(d)} | "
                f"{d[0]['data']}..{d[-1]['data']} = {d[-1]['valor']}")
        seguro(f"SGS {cod} ({esperado})", um)
        time.sleep(0.3)


# ---------------- Olinda / Focus ----------------
FOCUS = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"


def odata(base, entidade, **p):
    q = "&".join(f"${k}={urllib.parse.quote(str(v), safe=',')}" for k, v in p.items())
    return js(f"{base}{entidade}?$format=json&{q}")["value"]


def testar_focus():
    secao("Olinda / Focus")
    for ent in ["ExpectativasMercadoAnuais", "ExpectativaMercadoMensais",
                "ExpectativasMercadoTrimestrais", "ExpectativasMercadoSelic",
                "ExpectativasMercadoTop5Anuais", "ExpectativasMercadoTop5Mensais",
                "ExpectativasMercadoTop5Selic", "ExpectativasMercadoInflacao12Meses"]:
        def um():
            d = odata(FOCUS, ent, top=1, orderby="Data desc")
            log(f"OK    {ent}: {json.dumps(d[0], ensure_ascii=False) if d else 'vazio'}")
        seguro(ent, um)
    for ent in ["ExpectativasMercadoAnuais", "ExpectativaMercadoMensais",
                "ExpectativasMercadoTrimestrais", "ExpectativasMercadoTop5Anuais"]:
        def nomes():
            d = odata(FOCUS, ent, top=1000, orderby="Data desc", select="Indicador")
            log(f"Indicadores em {ent}: {sorted({x['Indicador'] for x in d})}")
        seguro(f"nomes {ent}", nomes)


# ---------------- Cambio ----------------
PTAX = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"


def testar_ptax():
    secao("PTAX Olinda")

    def moedas():
        log("Moedas: " + ", ".join(m["simbolo"] for m in odata(PTAX, "Moedas", top=100)))
    seguro("Moedas", moedas)

    def periodo():
        ini = (HOJE - dt.timedelta(days=10)).strftime("%m-%d-%Y")
        fim = HOJE.strftime("%m-%d-%Y")
        url = (f"{PTAX}CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
               f"dataFinalCotacao=@dataFinalCotacao)?@moeda='EUR'&@dataInicial='{ini}'"
               f"&@dataFinalCotacao='{fim}'&$format=json")
        d = js(url)["value"]
        log(f"OK    EUR: {len(d)} boletins; ultimo: {d[-1] if d else None}")
    seguro("CotacaoMoedaPeriodo", periodo)

    secao("BCB CSV de fechamento (todas as moedas)")

    def fechamento():
        alvo = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD",
                "MXN", "CLP", "COP", "ZAR", "CNY", "ARS"}
        for i in range(1, 12):
            dia = HOJE - dt.timedelta(days=i)
            url = f"https://www4.bcb.gov.br/Download/fechamento/{dia:%Y%m%d}.csv"
            try:
                t = texto(baixar(url, tentativas=1))
            except Exception as e:
                log(f"      {dia}: {e}")
                continue
            achou = [ln for ln in t.splitlines()
                     if len(ln.split(";")) > 5 and ln.split(";")[3] in alvo]
            if achou:
                log(f"OK    {url}")
                for ln in achou:
                    log("      " + ln)
                return
        log("ERRO  nenhum arquivo nos ultimos 11 dias")
    seguro("fechamento", fechamento)


# ---------------- Tesouro ----------------
TESOURO = ("https://www.tesourotransparente.gov.br/ckan/dataset/"
           "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
           "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv")


def testar_tesouro():
    secao("Tesouro Transparente")

    def um():
        b = baixar(TESOURO, timeout=180)
        linhas = list(csv.reader(io.StringIO(texto(b)), delimiter=";"))
        cab = linhas[0]
        i = cab.index("Data Base")

        def data(s):
            return dt.datetime.strptime(s, "%d/%m/%Y").date()

        ult = max(data(x[i]) for x in linhas[1:] if x)
        hoje = [x for x in linhas[1:] if x and data(x[i]) == ult]
        log(f"OK    {len(b) / 1e6:.1f} MB; colunas: {cab}; ultima data: {ult}")
        for x in hoje:
            log("      " + ";".join(x))
    seguro("CSV Tesouro", um)


# ---------------- Ipeadata / IBGE / B3 / ANBIMA ----------------
def testar_ipea():
    secao("Ipeadata")
    for cod in ["IGP12_INCCG12", "CAGED12_SALDON12"]:
        def um():
            d = js("http://www.ipeadata.gov.br/api/odata4/"
                   f"ValoresSerie(SERCODIGO='{cod}')", timeout=90)["value"]
            d.sort(key=lambda x: x["VALDATA"])
            log(f"OK    {cod}: " + "; ".join(
                f"{x['VALDATA'][:10]}={x['VALVALOR']}" for x in d[-3:]))
        seguro(cod, um)


def testar_ibge():
    secao("IBGE (tabelas SIDRA)")
    for t in [1737, 7060, 3065, 1736, 5932, 1621, 6381, 6441, 6807, 8888, 8880, 8693]:
        def um():
            m = js(f"https://servicodados.ibge.gov.br/api/v3/agregados/{t}/metadados")
            log(f"OK    {t}: {m['nome']} | ate {m['periodicidade']['fim']}")
        seguro(f"tabela {t}", um)


def testar_mercado():
    secao("B3 (endpoint nao documentado) e ANBIMA")

    def b3():
        for idx in ["IBOV", "IFIX"]:
            p = json.dumps({"index": idx, "language": "pt-br", "year": str(HOJE.year)},
                           separators=(",", ":"))
            url = ("https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/"
                   "IndexCall/GetPortfolioDay/" + base64.b64encode(p.encode()).decode())
            log(f"      {idx}: {texto(baixar(url))[:250]}")
    seguro("B3", b3)

    def anbima():
        b = baixar("https://www.anbima.com.br/informacoes/est-termo/CZ.asp")
        log(f"OK    ANBIMA ETTJ: pagina acessivel ({len(b)} bytes)")
    seguro("ANBIMA", anbima)


if __name__ == "__main__":
    log(f"Validacao de fontes - {dt.datetime.now():%d/%m/%Y %H:%M}")
    for teste in [testar_sgs, testar_focus, testar_ptax, testar_tesouro,
                  testar_ipea, testar_ibge, testar_mercado]:
        seguro(teste.__name__, teste)
    with open("relatorio_validacao.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINHAS))
    log("\nSalvo em relatorio_validacao.txt")
