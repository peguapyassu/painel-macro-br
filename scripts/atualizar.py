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


def baixar(url, tentativas=3, timeout=60, cabecalhos=None):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=cabecalhos or {"User-Agent": "painel-macro-br"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except Exception:
            if i == tentativas - 1:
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


def ipea(cfg):
    # mesmos cabeçalhos do validar_fontes.py; limite curto para não travar o workflow
    d = baixar(f"http://www.ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='{cfg['ipea']}')",
               tentativas=2, timeout=25,
               cabecalhos={"User-Agent": "Mozilla/5.0 (painel-macro; validacao)",
                           "Accept": "application/json, text/csv, */*"})["value"]
    pontos = sorted([x["VALDATA"][:10], x["VALVALOR"]] for x in d
                    if x["VALVALOR"] is not None and x["VALDATA"][:4] >= str(HOJE.year - 11))
    if not pontos:
        raise ValueError("resposta vazia")
    return pontos


def derivar(series):
    """Spread IGP-M − IPCA e concessões a preços do último IPCA."""
    ipca, igpm = dict(series["ipca"]["pontos"]), dict(series["igpm"]["pontos"])
    datas = sorted(set(ipca) & set(igpm))

    def acum(s, i):
        f = 1.0
        for d in datas[i - 11:i + 1]:
            f *= 1 + s[d] / 100
        return (f - 1) * 100

    def nova(nome, un, aba, pontos):
        return {"nome": nome, "un": un, "bom": "n", "atraso": 95, "aba": aba, "oculto": True, "pontos": pontos}

    series["sp_m"] = nova("IGP-M − IPCA (mês)", "p.p.", "inflacao",
                          [[d, round(igpm[d] - ipca[d], 2)] for d in datas])
    series["sp_12"] = nova("IGP-M − IPCA (12m)", "p.p.", "inflacao",
                           [[datas[i], round(acum(igpm, i) - acum(ipca, i), 2)] for i in range(11, len(datas))])
    nivel, f = {}, 1.0
    for d, v in series["ipca"]["pontos"]:
        f *= 1 + v / 100
        nivel[d] = f
    for k in ["conc", "concpj", "concpf"]:
        pts = [(d, v) for d, v in series[k]["pontos"] if d in nivel]
        if pts:
            base = nivel[pts[-1][0]]
            series[k + "_real"] = nova(series[k]["nome"] + " reais (IPCA, sem ajuste sazonal)", "R$ mi", "credito",
                                       [[d, round(v * base / nivel[d])] for d, v in pts])


def focus(entidade, indicador="IPCA", campo="DataReferencia", extra="baseCalculo eq 0", tipos=()):
    """Mediana atual e de 28 dias antes."""
    nome = "indicador" if campo == "reuniao" and "Top5Selic" in entidade else "Indicador"
    filtro = " and ".join(p for p in [f"{nome} eq '{indicador}'", extra,
                                     f"Data ge '{HOJE - dt.timedelta(days=60)}'"] if p)
    q = urllib.parse.quote(f"$format=json&$top=5000&$orderby=Data desc&$filter={filtro}",
                           safe="$=&'")
    url = f"{OLINDA}{entidade}?{q}"
    linhas = baixar(url)["value"]
    recebidos = len(linhas)
    tipo = None
    if tipos and linhas:  # Top 5: usa o primeiro tipo disponível na data mais recente
        recente = max((x["Data"] for x in linhas), default="")
        existentes = {x.get("tipoCalculo") for x in linhas if x["Data"] == recente}
        tipo = next((t for t in tipos if t in existentes), None)
        linhas = [x for x in linhas if x.get("tipoCalculo") == tipo]
    if not linhas:
        print("Focus sem registros | recebidos:", recebidos, "| URL:", url)
        raise ValueError(f"sem registros (recebidos: {recebidos})")
    grupos = {}
    for x in linhas:
        grupos.setdefault(x[campo] if campo else "12m", []).append((x["Data"], x.get("Mediana", x.get("mediana"))))
    saida = []
    for ref, obs in grupos.items():
        obs.sort(reverse=True)
        data, atual = obs[0]
        corte = str(dt.date.fromisoformat(data) - dt.timedelta(days=28))
        antes = next((v for d, v in obs if d <= corte), None)
        saida.append({"ref": ref, "data": data, "mediana": atual, "h4s": antes, "tipo": tipo})

    def chave(x):  # "AAAA" ou "MM/AAAA"
        return x["ref"].split("/")[::-1]
    saida.sort(key=chave)
    atual = max((x["data"] for x in saida), default="")
    return [x for x in saida if x["data"] == atual]


def surpresa(series):
    """Última mediana Focus coletada para o mês já divulgado."""
    out = {}
    for chave, nome in [("ipca", "IPCA"), ("igpm", "IGP-M")]:
        ref = series[chave]["pontos"][-1][0][:7]
        filtro = (f"Indicador eq '{nome}' and baseCalculo eq 0 and "
                  f"DataReferencia eq '{ref[5:]}/{ref[:4]}'")
        q = urllib.parse.quote(f"$format=json&$top=1&$orderby=Data desc&$filter={filtro}", safe="$=&'")
        d = baixar(f"{OLINDA}ExpectativaMercadoMensais?{q}", tentativas=2, timeout=30)["value"]
        if d:
            out[chave] = {"ref": ref, "mediana": d[0]["Mediana"], "data": d[0]["Data"]}
    return out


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
        series[c["id"]] = {**c, "pontos": coletar(c["id"], lambda: ipea(c) if "ipea" in c else sgs(c), ant)}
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
        **{"anual_" + k: ("ExpectativasMercadoAnuais", n) for k, n in [
            ("serv", "IPCA Serviços"), ("livres", "IPCA Livres"), ("adm", "IPCA Administrados"),
            ("igpm", "IGP-M"), ("desoc", "Taxa de desocupação"), ("dbgg", "Dívida bruta do governo geral"),
            ("dlsp", "Dívida líquida do setor público"), ("primario", "Resultado primário"),
            ("nominal", "Resultado nominal"), ("cc", "Conta corrente"), ("idp", "Investimento direto no país")]},
        "anual_balanca": ("ExpectativasMercadoAnuais", "Balança comercial", "DataReferencia",
                          "baseCalculo eq 0 and IndicadorDetalhe eq 'Saldo'"),
        **{"tri_" + k: ("ExpectativasMercadoTrimestrais", n) for k, n in [
            ("pib", "PIB Total"), ("ipca", "IPCA"), ("cambio", "Câmbio"), ("desoc", "Taxa de desocupação")]},
        **{"top5_" + k: ("ExpectativasMercadoTop5Anuais", n, "DataReferencia", "", ("M", "C", "L")) for k, n in [
            ("pib", "PIB Total"), ("selic", "Selic"), ("cambio", "Câmbio")]},
        "top5_reuniao": ("ExpectativasMercadoTop5Selic", "Selic", "reuniao", "", ("M", "C", "L")),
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

    try:
        derivar(series)
    except (KeyError, IndexError) as e:
        print("Spread/concessões indisponíveis:", repr(e))

    try:
        derivados["surpresa"] = surpresa(series)
    except Exception as e:  # informação complementar
        print("Comparação com Focus indisponível:", repr(e))
        derivados["surpresa"] = velho.get("derivados", {}).get("surpresa", {})

    novo = {"series": series, "focus": foco, "derivados": derivados, "saude": saude, "refs": refs}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem dados novos.")
        return
    novo["gerado_em"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
