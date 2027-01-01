#!/usr/bin/env python3
"""SIDRA, fluxo por investidor e juros dos EUA -> data/{atividade_ibge,fluxo_b3,juros_eua}.json."""
import csv
import datetime as dt
import io
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "data"
HOJE = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date()
CATS = ["estrangeiro", "institucional", "pf", "inst_fin", "outros"]
# id: (nome, tabela, filtro, variáveis: nível, m/m, m/m-12, ano, 12m)
SIDRA = {
    "pim": ("PIM-PF · indústria geral", 8888, "/c544/129314", (12607, 11601, 11602, 11603, 11604)),
    "pmc": ("PMC · varejo restrito (volume)", 8880, "/c11046/56734", (7170, 11708, 11709, 11710, 11711)),
    "pmca": ("PMC · varejo ampliado (volume)", 8881, "/c11046/56736", (7170, 11708, 11709, 11710, 11711)),
    "pms": ("PMS · serviços (volume)", 8688, "/c11046/56726/c12355/107071", (7168, 11623, 11624, 11625, 11626)),
}


def baixar(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-macro-br)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8-sig", "replace")


def ler(nome):
    p = DADOS / nome
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def gravar(nome, novo):
    velho = ler(nome)
    velho.pop("gerado_em", None)
    if velho == novo:
        return print(nome, "sem dados novos")
    novo = {**novo, "gerado_em": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")}
    DADOS.mkdir(exist_ok=True)
    (DADOS / nome).write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(nome, "gravado")


def erro(e):
    return f"{type(e).__name__}: {e}"[:200]


# ---------- IBGE ----------
def atividade():
    velho = ler("atividade_ibge.json")
    series, saude = dict(velho.get("series", {})), {}
    for chave, (nome, tabela, filtro, vs) in SIDRA.items():
        try:
            url = (f"https://apisidra.ibge.gov.br/values/t/{tabela}/n1/all/v/{','.join(map(str, vs))}"
                   f"/p/last%2036{filtro}")
            por_var = {v: {} for v in vs}
            for x in json.loads(baixar(url, 30))[1:]:
                try:
                    por_var[int(x["D2C"])][f"{x['D3C'][:4]}-{x['D3C'][4:]}"] = float(x["V"])
                except (ValueError, KeyError):
                    pass  # "..." ou "-" = sem valor
            nivel = sorted(por_var[vs[0]].items())
            ref = nivel[-1][0]
            series[chave] = {"nome": nome, "tabela": tabela, "ref": ref, "nivel": nivel,
                             **{k: por_var[v].get(ref) for k, v in zip(["mm", "mm12", "ano", "m12"], vs[1:])}}
            saude[chave] = None
        except Exception as e:
            saude[chave] = erro(e)
            print("FALHA SIDRA", chave, saude[chave])
    gravar("atividade_ibge.json", {"series": series, "saude": saude, "base": "2022=100, dessazonalizado"})


# ---------- Fluxo por tipo de investidor ----------
def valor(s):
    return float(re.sub(r"[^\d,\-]", "", s.replace("−", "-")).replace(",", "."))


def ler_pagina():
    html = baixar("https://www.dadosdemercado.com.br/fluxo")
    dias, resumos, cabecalho = {}, {}, False
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        c = [" ".join(re.sub(r"<[^>]+>", " ", x).split()) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(c) != 6:
            continue
        ordem = ["estrangeiro", "institucional", "física", "financeira", "outros"]
        if all(o in c[i + 1].lower() for i, o in enumerate(ordem)):
            cabecalho = True
            continue
        try:
            v = [valor(x) for x in c[1:]]
        except ValueError:
            continue
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}", c[0]):
            if abs(sum(v)) > 1:
                print("AVISO soma diferente de zero, pregão ignorado:", c[0], round(sum(v), 2))
                continue
            dias[str(dt.datetime.strptime(c[0], "%d/%m/%Y").date())] = v
        else:
            resumos[c[0]] = v  # resumos nunca entram nas somas
    if not cabecalho or not dias:
        raise ValueError("layout mudou: cabeçalho ou linhas diárias não encontrados")
    return dias, resumos


def somar(linhas):
    return {k: round(sum(v[i] for v in linhas), 2) for i, k in enumerate(CATS)}


def fim_periodo(d, tipo):
    if tipo == "semanal":
        return d + dt.timedelta(days=4 - d.weekday())
    f = dt.date(d.year, 12, 31) if tipo == "anual" else (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    while f.weekday() > 4:
        f -= dt.timedelta(days=1)
    return f


def agregar(dias, tipo, antigos):
    grupos = {}
    for iso in sorted(dias):
        d = dt.date.fromisoformat(iso)
        a, s, _ = d.isocalendar()
        chave = f"{a}-S{s:02d}" if tipo == "semanal" else iso[:7] if tipo == "mensal" else iso[:4]
        grupos.setdefault(chave, []).append(iso)
    ultimo = dt.date.fromisoformat(max(dias))
    saida = {x["periodo"]: x for x in antigos}
    for chave, datas in grupos.items():
        d = dt.date.fromisoformat(datas[-1])
        fim = fim_periodo(d, tipo)
        ini = d - dt.timedelta(days=d.weekday()) if tipo == "semanal" else d.replace(day=1) if tipo == "mensal" else d.replace(month=1, day=1)
        item = {"periodo": chave, "inicio": str(ini), "fim": str(fim), "primeira_data": datas[0],
                "ultima_data": datas[-1], "n_pregoes": len(datas),
                "parcial": d == ultimo and ultimo < fim and HOJE <= fim + dt.timedelta(days=5),
                # histórico começa no meio do período: soma não representa o período inteiro
                "inicio_incompleto": datas[0] == min(dias) and (dt.date.fromisoformat(datas[0]) - ini).days > 4,
                **somar([dias[x] for x in datas])}
        if saida.get(chave, {}).get("n_pregoes", 0) <= item["n_pregoes"]:  # preserva períodos já podados
            saida[chave] = item
    return [saida[k] for k in sorted(saida)]


def fluxo():
    velho = ler("fluxo_b3.json")
    try:
        novos, resumos = ler_pagina()
        dias = {x["data"]: [x[k] for k in CATS] for x in velho.get("diario", [])}
        dias.update(novos)
        rec = {t: agregar(dias, t, velho.get(t, [])) for t in ("semanal", "mensal", "anual")}
        recentes = sorted(dias)[-5:]
        print(f"Fluxo: {min(novos)} a {max(novos)}; coletados {len(novos)}; "
              f"pregões 2026: {sum(d.startswith('2026') for d in dias)}")
        dez = next((x for x in rec["mensal"] if x["periodo"] == "2026-12"), None)
        print("Dez/2026 calculado:", dez and [dez[k] for k in CATS])
        print("Resumos da página:", resumos)
        gravar("fluxo_b3.json", {
            "fonte": "Dados de Mercado (a partir da B3)", "unidade": "R$ milhões",
            "diario": [{"data": d, **dict(zip(CATS, dias[d]))} for d in sorted(dias)[-520:]],
            **rec, "ultimos_5_pregoes": {"inicio": recentes[0], "fim": recentes[-1], **somar([dias[d] for d in recentes])},
            "resumos_pagina": resumos, "erro": None})
    except Exception as e:  # mantém o cache
        print("FALHA fluxo", erro(e))
        if velho:
            velho.pop("gerado_em", None)
            gravar("fluxo_b3.json", {**velho, "erro": erro(e)})


def csv_b3():
    try:
        url = ("https://sistemaswebb3-listados.b3.com.br/marketDataProxy/MarketDataCall/"
               "GetDownloadMarketData/RELATORIO_DADOS_DE_MERCADO.csv")
        print("---- CSV B3 (primeiros 2 KB) ----\n" + baixar(url)[:2048] + "\n----")
    except Exception as e:
        print("CSV B3 indisponível:", erro(e))


# ---------- Tesouro dos EUA ----------
def treasury(tipo, coluna):
    for ano in (HOJE.year, HOJE.year - 1):
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
               f"daily-treasury-rates.csv/{ano}/all?type={tipo}&field_tdr_date_value={ano}&page&_format=csv")
        try:
            linhas = list(csv.DictReader(io.StringIO(baixar(url, 30))))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            continue
        pts = {}
        for x in linhas:
            col = next((k for k in x if k and k.upper().replace(" ", "") == coluna), None)
            if x.get("Date") and col and x[col]:
                pts[str(dt.datetime.strptime(x["Date"], "%m/%d/%Y").date())] = float(x[col])
        if pts:
            return pts
    raise ValueError("sem dados no ano corrente nem no anterior")


def juros():
    velho = ler("juros_eua.json")
    series, saude = dict(velho.get("series", {})), {}
    for nome, tipo, coluna in (("US02Y", "daily_treasury_yield_curve", "2YR"),
                               ("TIPS 10Y", "daily_treasury_real_yield_curve", "10YR")):
        try:
            hist = {**dict(series.get(nome, {}).get("hist", [])), **treasury(tipo, coluna)}
            pts = sorted(hist.items())[-400:]
            series[nome] = {"ref": pts[-1][0], "valor": pts[-1][1], "hist": [list(p) for p in pts]}
            saude[nome] = None
            print(nome, pts[-1])
        except Exception as e:
            saude[nome] = erro(e)
            print("FALHA", nome, saude[nome])
    gravar("juros_eua.json", {"fonte": "U.S. Treasury", "unidade": "% a.a.", "series": series, "saude": saude})


if __name__ == "__main__":
    falhas = 0
    for etapa in (atividade, fluxo, juros, csv_b3):
        try:
            etapa()
        except Exception as e:  # uma etapa não derruba as outras
            falhas += 1
            print("FALHA", etapa.__name__, erro(e))
    raise SystemExit(1 if falhas else 0)
