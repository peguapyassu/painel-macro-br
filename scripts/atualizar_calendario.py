#!/usr/bin/env python3
"""Calendário econômico -> data/calendario.json (IBGE, Copom e feed semanal ForexFactory)."""
import datetime as dt
import json
import re
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "calendario.json"
BRT = dt.timezone(dt.timedelta(hours=-3))
AGORA = dt.datetime.now(BRT)
HOJE = AGORA.date()
PAISES = {"USD": "US", "EUR": "EU", "GBP": "GB", "JPY": "JP", "CNY": "CN"}
IMPACTO = {"High": "alto", "Medium": "médio"}
# 2º dia de cada reunião. Conferir no site do BCB; atualizar uma vez por ano.
COPOM = ["2027-01-27", "2027-03-17", "2027-04-28", "2027-06-16", "2027-08-04", "2027-09-22",
         "2027-10-27", "2027-12-08"]


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-macro-ag)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8-sig"))


def evento(quando, pais, nome, impacto, fonte, anterior=None, projecao=None):
    return {"data": quando.isoformat(timespec="minutes"), "pais": pais, "evento": nome, "impacto": impacto,
            "anterior": anterior or None, "projecao": projecao or None, "atual": None, "fonte": fonte}


def internacional():
    saida = []
    for x in baixar("https://nfs.faireconomy.media/ff_calendar_thisweek.json"):  # uma chamada por execução
        pais, impacto = PAISES.get(x.get("country")), IMPACTO.get(x.get("impact"))
        if pais and impacto:
            quando = dt.datetime.fromisoformat(x["date"]).astimezone(BRT)
            saida.append(evento(quando, pais, x["title"], impacto, "ForexFactory",
                                x.get("previous"), x.get("forecast")))
    if not saida:
        raise ValueError("feed sem eventos relevantes")
    return saida


def ibge():
    ini, fim = HOJE - dt.timedelta(days=7), HOJE + dt.timedelta(days=60)
    base = "https://servicodados.ibge.gov.br/api/v3/calendario/?qtd=300"
    erro = None
    for url in (f"{base}&de={ini:%m-%d-%Y}&ate={fim:%m-%d-%Y}", base):
        try:
            itens = baixar(url)["items"]
        except Exception as e:
            erro = e
            continue
        saida = []
        for x in itens:
            quando = dt.datetime.strptime(x["data_divulgacao"], "%d/%m/%Y %H:%M:%S")
            if quando.hour == 12:  # a API aparenta usar UTC (12h = 9h de Brasília)
                quando = quando.replace(hour=9)
            titulo = x.get("titulo") or x.get("nome_produto") or ""
            alto = re.search(r"Preços ao Consumidor Amplo|Contas Nacionais Trimestrais|Contínua Mensal", titulo)
            medio = re.search(r"Mensal d[eo]|Produção Física|Preços ao Consumidor|Preços ao Produtor", titulo)
            if ini <= quando.date() <= fim and (alto or medio):
                e = evento(quando.replace(tzinfo=BRT), "BR", titulo, "alto" if alto else "médio", "IBGE")
                e["ref"] = [x.get("mes_referencia_inicio"), x.get("ano_referencia_inicio")]
                saida.append(e)
        if saida:
            return saida
    raise erro or ValueError("nenhuma divulgação na janela")


def copom():
    return [evento(dt.datetime.fromisoformat(d + "T18:30").replace(tzinfo=BRT), "BR", "Copom: decisão da Selic",
                   "alto", "Copom (datas fixas)") for d in COPOM
            if -7 <= (dt.date.fromisoformat(d) - HOJE).days <= 120]


def enriquecer(eventos):
    """IPCA: anterior (série) e projeção (Focus mensal), só lendo data/dados.json."""
    try:
        dados = json.loads((RAIZ / "data" / "dados.json").read_text(encoding="utf-8"))
        focus = {x["ref"]: x["mediana"] for x in dados["focus"]["mensal"]}
        ipca = {d[:7]: v for d, v in dados["series"]["ipca"]["pontos"]}
    except (OSError, KeyError, ValueError):
        return
    for e in eventos:
        nome, (mes, ano) = e["evento"], e.get("ref") or (None, None)
        if e["fonte"] != "IBGE" or "Amplo" not in nome or "15" in nome or "Especial" in nome or not mes:
            continue
        ant = dt.date(int(ano), int(mes), 1) - dt.timedelta(days=1)
        ref = f"{int(mes):02d}/{ano}"
        if f"{ant:%Y-%m}" in ipca:
            e["anterior"] = f"{ipca[f'{ant:%Y-%m}']:.2f}%".replace(".", ",")
        if ref in focus:
            e["projecao"] = f"{focus[ref]:.2f}%".replace(".", ",") + " (Focus)"


def main():
    velho = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    eventos, saude, ok = [], {}, 0
    for nome, fonte, fn in (("IBGE", "IBGE", ibge), ("Copom", "Copom (datas fixas)", copom),
                            ("Internacional", "ForexFactory", internacional)):
        cache = [e for e in velho.get("eventos", []) if e["fonte"] == fonte]
        try:
            novos = fn()
            ok += 1
            saude[nome] = None
            if fonte == "ForexFactory":  # o feed só tem a semana: preserva os últimos dias já salvos
                primeiro = min(e["data"] for e in novos)
                novos += [e for e in cache if str(HOJE - dt.timedelta(days=7)) <= e["data"] < primeiro]
            eventos += novos
            print(f"OK    {nome}: {len(novos)}")
        except Exception as e:  # mantém o cache desta fonte
            saude[nome] = f"{type(e).__name__}: {e}"[:160]
            eventos += cache
            print(f"FALHA {nome}: {saude[nome]}")
    if not ok:
        raise SystemExit("Todas as fontes falharam; cache mantido.")
    enriquecer(eventos)
    novo = {"eventos": sorted(eventos, key=lambda e: (e["data"], e["pais"], e["evento"])), "saude": saude}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem mudanças.")
        return
    novo["gerado_em"] = AGORA.isoformat(timespec="minutes")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
