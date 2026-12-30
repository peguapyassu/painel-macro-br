#!/usr/bin/env python3
"""Testa fontes gratuitas da Watchlist. Só biblioteca padrão. Gera relatorio_ativos.txt."""
import base64
import csv
import datetime as dt
import io
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CFG = json.loads((RAIZ / "config" / "ativos.json").read_text(encoding="utf-8"))
ANO = dt.date.today().year
LOG = []


def log(m):
    print(m, flush=True)
    LOG.append(m)


def baixar(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-macro-br)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def teste(rotulo, fn):
    try:
        log(f"OK    {rotulo}: {fn()}")
    except Exception as e:
        log(f"ERRO  {rotulo}: {type(e).__name__}: {e}")
    time.sleep(0.4)


def yahoo(sym):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
           "?range=1mo&interval=1d")
    r = json.loads(baixar(url))["chart"]["result"][0]
    pts = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is not None]
    t, c = pts[-1]
    m = r["meta"]
    return (f"{sym} {dt.date.fromtimestamp(t)} = {c:.4f} {m.get('currency')} "
            f"({len(pts)} pts) {m.get('shortName', '')}")


def b3(indice):
    p = json.dumps({"index": indice, "language": "pt-br", "year": str(ANO)}, separators=(",", ":"))
    url = ("https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/"
           + base64.b64encode(p.encode()).decode())
    t = baixar(url).decode("utf-8", "replace")
    d = json.loads(t)
    if not d or not d.get("results"):
        raise ValueError("sem resultados: " + t[:120])
    return t[:200]


def fred(cod):
    linhas = baixar(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={cod}").decode().split()
    return [x for x in linhas[-10:] if not x.endswith((",", ",."))][-1]


def zip_cvm(url):
    z = zipfile.ZipFile(io.BytesIO(baixar(url, 90)))
    log(f"      arquivos em {url.rsplit('/', 1)[-1]}: {', '.join(z.namelist())}")
    return z


def linhas(z, trecho):
    nome = next(n for n in z.namelist() if trecho in n)
    return csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="latin-1"), delimiter=";")


def cvm_acoes():
    base = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/"
    fca = zip_cvm(f"{base}FCA/DADOS/fca_cia_aberta_{ANO}.zip")
    achou = {}
    for x in linhas(fca, "valor_mobiliario"):
        tk = (x.get("Codigo_Negociacao") or "").strip().upper()
        if tk in CFG["acoes"]:
            achou[tk] = x.get("CNPJ_Companhia")
    for tk in CFG["acoes"]:
        log(f"      {tk}: CNPJ {achou.get(tk, 'NÃO ENCONTRADO no FCA')}")
    for doc, ano in (("ITR", ANO), ("DFP", ANO - 1)):
        def um(doc=doc, ano=ano):
            z = zip_cvm(f"{base}{doc}/DADOS/{doc.lower()}_cia_aberta_{ano}.zip")
            com_bpp = {x["CNPJ_CIA"] for x in linhas(z, "BPP_con")}
            sem = [t for t, c in achou.items() if c not in com_bpp]
            cap = linhas(z, "composicao_capital").fieldnames
            return f"balanço consolidado para {len(achou) - len(sem)}/{len(achou)}; sem: {sem}; capital: {cap}"
        teste(f"CVM {doc} {ano}", um)
    return f"{len(achou)}/{len(CFG['acoes'])} tickers com CNPJ"


def cvm_fundos(tipo, tickers):
    pasta = f"https://dados.cvm.gov.br/dados/{tipo}/DOC/INF_MENSAL/DADOS/"
    nomes = sorted(set(re.findall(r'href="([^"]+\.zip)"', baixar(pasta, 60).decode("latin-1"))))
    log(f"      {pasta} -> {nomes[-4:]}")
    z = zip_cvm(pasta + nomes[-1])
    achou = {}
    for n in z.namelist():
        leitor = csv.DictReader(io.TextIOWrapper(z.open(n), encoding="latin-1"), delimiter=";")
        campos = leitor.fieldnames or []
        isin = next((c for c in campos if "ISIN" in c.upper()), None)
        if not isin:
            continue
        cnpj = next(c for c in campos if "CNPJ" in c.upper())
        log(f"      {n}: colunas {campos}")
        for x in leitor:
            raiz = (x[isin] or "")[2:6]  # BR + 4 letras do ticker
            for tk in tickers:
                if tk[:4] == raiz:
                    achou[tk] = x[cnpj]
    for tk in tickers:
        log(f"      {tk}: CNPJ {achou.get(tk, 'não localizado por ISIN')}")
    return f"{len(achou)}/{len(tickers)} localizados"


def cripto(caminho):
    return baixar("https://api.coingecko.com/api/v3/" + caminho).decode()[:400]


def main():
    log(f"Validação de ativos - {dt.datetime.now():%d/%m/%Y %H:%M} UTC")
    log("\n== B3 (endpoint não documentado) ==")
    for i in CFG["indices_b3"]:
        teste(f"B3 {i}", lambda: b3(i))
    log("\n== Yahoo (não oficial) ==")
    for grupo, itens in CFG["yahoo"].items():
        for nome, sym in itens.items():
            teste(f"{grupo} {nome}", lambda: yahoo(sym))
    for i in CFG["indices_b3"]:
        teste(f"Yahoo índice {i}", lambda: yahoo(i + ".SA"))
    for tk in CFG["acoes"] + CFG["fiis"] + CFG["fiagros"]:
        teste(f"Yahoo {tk}", lambda: yahoo(tk + ".SA"))
    log("\n== FRED ==")
    for nome, cod in CFG["fred"].items():
        teste(f"FRED {nome} ({cod})", lambda: fred(cod))
    log("\n== CoinGecko ==")
    teste("preços", lambda: cripto("simple/price?ids=bitcoin,ethereum,ripple,solana&vs_currencies=usd,brl"))
    teste("dominância BTC", lambda: round(json.loads(baixar(
        "https://api.coingecko.com/api/v3/global"))["data"]["market_cap_percentage"]["btc"], 2))
    log("\n== CVM ==")
    teste("CVM ações", cvm_acoes)
    teste("CVM FIIs", lambda: cvm_fundos("FII", CFG["fiis"]))
    teste("CVM Fiagros", lambda: cvm_fundos("FIAGRO", CFG["fiagros"]))
    for nome, motivo in CFG["fora_do_coletor"].items():
        log(f"INFO  {nome}: {motivo}")
    erros = sum(x.startswith("ERRO") for x in LOG)
    log(f"\nTotal de erros: {erros}")
    (RAIZ / "relatorio_ativos.txt").write_text("\n".join(LOG), encoding="utf-8")


if __name__ == "__main__":
    main()
