#!/usr/bin/env python3
"""Coleta SGS + Focus e grava data/dados.json. Só biblioteca padrão."""
import datetime as dt
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from analises import calcular
from mercados import coletar as coletar_mercados

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "dados.json"
HOJE = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date()
OLINDA = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"


def baixar(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "painel-macro-br"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            if i == 2:
                raise
            time.sleep(5 * (i + 1))


def sgs(cfg):
    # diárias: a API recusa janelas acima de 10 anos
    ini = HOJE - dt.timedelta(days=3650) if cfg.get("diaria") else dt.date(HOJE.year - 11, 1, 1)
    q = urllib.parse.urlencode({"formato": "json", "dataInicial": f"{ini:%d/%m/%Y}",
                                "dataFinal": f"{HOJE:%d/%m/%Y}"})
    bruto = baixar(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{cfg['sgs']}/dados?{q}")
    sinal = -1 if cfg.get("inverter") else 1  # NFSP: positivo = déficit
    pontos = [[dt.datetime.strptime(x["data"], "%d/%m/%Y").date().isoformat(),
               sinal * float(x["valor"])] for x in bruto if x["valor"] != ""]
    if not pontos:
        raise ValueError("resposta vazia")
    return pontos


def focus(entidade, indicador="IPCA", campo="DataReferencia", extra="baseCalculo eq 0"):
    """Mediana atual e de 28 dias antes."""
    filtro = f"Indicador eq '{indicador}' and {extra} and Data ge '{HOJE - dt.timedelta(days=60)}'"
    q = urllib.parse.quote(f"$format=json&$top=5000&$orderby=Data desc&$filter={filtro}",
                           safe="$=&'")
    linhas = baixar(f"{OLINDA}{entidade}?{q}")["value"]
    grupos = {}
    for x in linhas:
        grupos.setdefault(x[campo] if campo else "12m", []).append((x["Data"], x["Mediana"]))
    saida = []
    for ref, obs in grupos.items():
        obs.sort(reverse=True)
        data, atual = obs[0]
        corte = str(dt.date.fromisoformat(data) - dt.timedelta(days=28))
        antes = next((v for d, v in obs if d <= corte), None)
        saida.append({"ref": ref, "data": data, "mediana": atual, "h4s": antes})

    def chave(x):  # "AAAA" ou "MM/AAAA"
        return x["ref"].split("/")[::-1]
    saida.sort(key=chave)
    atual = max(x["data"] for x in saida)
    return [x for x in saida if x["data"] == atual]


def nucleos(series):
    """Média dos 5 núcleos, cada um composto em 12 meses."""
    acum = []
    for k in ["ex0", "ex3", "ms", "dp", "p55"]:
        p = series[k]["pontos"]
        a = {}
        for i in range(11, len(p)):
            f = 1.0
            for _, v in p[i - 11:i + 1]:
                f *= 1 + v / 100
            a[p[i][0]] = (f - 1) * 100
        acum.append(a)
    datas = sorted(set.intersection(*(set(a) for a in acum)))
    return [[d, round(sum(a[d] for a in acum) / 5, 2)] for d in datas]


def main():
    cfg = json.loads((RAIZ / "config" / "series.json").read_text(encoding="utf-8"))["series"]
    velho = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    series, saude = {}, {}
    ok = 0

    def coletar(chave, fn, anterior):
        nonlocal ok
        try:
            valor = fn()
            saude[chave] = None
            ok += 1
            return valor
        except Exception as e:  # mantém o último dado válido
            saude[chave] = f"{type(e).__name__}: {e}"[:200]
            print("FALHA", chave, saude[chave])
            return anterior

    for c in cfg:
        ant = velho.get("series", {}).get(c["id"], {}).get("pontos", [])
        series[c["id"]] = {**c, "pontos": coletar(c["id"], lambda: sgs(c), ant)}
    foco = {}
    for chave, ent in [("anual", "ExpectativasMercadoAnuais"),
                       ("mensal", "ExpectativaMercadoMensais")]:
        foco[chave] = coletar("focus_" + chave, lambda: focus(ent),
                              velho.get("focus", {}).get(chave, []))
    for chave, args in {
        "anual_selic": ("ExpectativasMercadoAnuais", "Selic"),
        "anual_pib": ("ExpectativasMercadoAnuais", "PIB Total"),
        "anual_cambio": ("ExpectativasMercadoAnuais", "Câmbio"),
        "selic": ("ExpectativasMercadoSelic", "Selic", "Reuniao"),
        "top5": ("ExpectativasMercadoTop5Anuais", "IPCA", "DataReferencia", "tipoCalculo eq 'M'"),
        "ipca12m": ("ExpectativasMercadoInflacao12Meses", "IPCA", None,
                    "Suavizada eq 'S' and baseCalculo eq 0"),
    }.items():
        foco[chave] = coletar("focus_" + chave, lambda: focus(*args),
                              velho.get("focus", {}).get(chave, []))
    if not ok:
        raise SystemExit("Todas as fontes falharam; nada foi gravado.")

    try:
        saude_m, refs = coletar_mercados(HOJE, RAIZ)
    except Exception as e:  # mercados nunca derruba o restante
        saude_m, refs = {"Mercados": f"{type(e).__name__}: {e}"[:200]}, {}
    saude.update(saude_m)

    neutro = json.loads((RAIZ / "config" / "series.json").read_text(encoding="utf-8"))["juro_neutro"]
    derivados = {"neutro": neutro}
    reunioes, inf = foco["selic"][:8], foco["ipca12m"]
    if len(reunioes) == 8 and inf:
        s, i = sum(x["mediana"] for x in reunioes) / 8, inf[0]["mediana"]
        derivados["juro_ex_ante"] = {"valor": round(((1 + s / 100) / (1 + i / 100) - 1) * 100, 2),
                                     "selic": round(s, 2), "ipca": i, "data": inf[0]["data"]}
    try:
        derivados["nucleos12"] = nucleos(series)
        s, i = series["selic"]["pontos"][-1], series["ipca12"]["pontos"][-1]
        derivados["juro_real"] = {"valor": round(((1 + s[1] / 100) / (1 + i[1] / 100) - 1) * 100, 2),
                                  "selic_ref": s[0], "ipca_ref": i[0]}
    except (KeyError, IndexError, ValueError, TypeError) as e:
        print("Derivados incompletos:", e)

    try:
        derivados.update(calcular(series, derivados["nucleos12"], HOJE))
    except Exception as e:  # análise nunca derruba a coleta
        print("Análises indisponíveis:", repr(e))

    novo = {"series": series, "focus": foco, "derivados": derivados, "saude": saude, "refs": refs}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem dados novos.")
        return
    novo["gerado_em"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
