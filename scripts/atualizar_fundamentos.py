#!/usr/bin/env python3
"""P/VP (ações e fundos), DY 12m e P/Proventos com CVM + cotacoes.json -> data/fundamentos.json."""
import csv
import datetime as dt
import io
import json
import tempfile
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CFG = json.loads((RAIZ / "config" / "ativos.json").read_text(encoding="utf-8"))
SAIDA = RAIZ / "data" / "fundamentos.json"
CVM = "https://dados.cvm.gov.br/dados/"
HOJE = dt.date.today()


def abrir(url):
    tmp = tempfile.TemporaryFile()
    req = urllib.request.Request(url, headers={"User-Agent": "painel-macro-br"})
    with urllib.request.urlopen(req, timeout=120) as r:
        while bloco := r.read(1 << 20):
            tmp.write(bloco)
    return zipfile.ZipFile(tmp)


def linhas(z, nome):
    return csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="latin-1"), delimiter=";",
                          quoting=csv.QUOTE_NONE)


def arquivo(z, trecho):
    return next(n for n in z.namelist() if trecho in n)


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.upper()) if not unicodedata.combining(c))


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def coluna(d, *trechos):
    return next((v for k, v in d.items() if all(t.upper() in k.upper() for t in trechos)), None)


def mapear_cnpj():
    achou = {}
    for ano in (HOJE.year, HOJE.year - 1):
        try:
            z = abrir(f"{CVM}CIA_ABERTA/DOC/FCA/DADOS/fca_cia_aberta_{ano}.zip")
        except Exception as e:
            print("FCA", ano, e)
            continue
        for x in linhas(z, arquivo(z, "valor_mobiliario")):
            tk = (x.get("Codigo_Negociacao") or "").strip().upper()
            if tk in CFG["acoes"]:
                achou.setdefault(tk, x["CNPJ_Companhia"])
    for tk, o in CFG["cnpj"].items():
        if o.get("cnpj"):
            achou[tk] = o["cnpj"]
    return achou


def balancos(cnpjs):
    """Por CNPJ: PL dos controladores e ações ex-tesouraria do documento mais recente."""
    dados = {}
    pendentes = {tk: norm(o["nome"]) for tk, o in CFG["cnpj"].items() if tk not in cnpjs}
    a = HOJE.year
    for doc, ano in (("ITR", a), ("DFP", a - 1), ("ITR", a - 1)):
        try:
            z = abrir(f"{CVM}CIA_ABERTA/DOC/{doc}/DADOS/{doc.lower()}_cia_aberta_{ano}.zip")
            if pendentes:  # tickers sem CNPJ no FCA: procura pela razão social
                nomes = {(x["CNPJ_CIA"], norm(x["DENOM_CIA"])) for x in linhas(z, arquivo(z, "BPP_con"))}
                for tk, alvo in list(pendentes.items()):
                    c = {cnpj for cnpj, n in nomes if n.startswith(alvo)}
                    if len(c) == 1:
                        cnpjs[tk] = c.pop()
                        print(tk, "CNPJ localizado pela razão social:", cnpjs[tk])
                        del pendentes[tk]
            alvo = set(cnpjs.values())
            caps = {(x["CNPJ_CIA"], x["DT_REFER"]): x for x in linhas(z, arquivo(z, "composicao_capital"))
                    if x["CNPJ_CIA"] in alvo}
            for base in ("con", "ind"):  # individual só quando não há consolidado (ex.: BRAP4)
                docs = {}
                for x in linhas(z, arquivo(z, f"BPP_{base}")):
                    if x["CNPJ_CIA"] in alvo and x["ORDEM_EXERC"].startswith(("Ú", "U")):
                        docs.setdefault((x["CNPJ_CIA"], x["DT_REFER"], int(x["VERSAO"])), []).append(x)
                for (cnpj, ref, _), rows in sorted(docs.items()):
                    ant = dados.get(cnpj)
                    if ant and (ant["ref"] > ref or (ant["ref"] == ref and ant["base"] == "con" and base == "ind")):
                        continue
                    pl = next((r for r in rows if r["CD_CONTA"].count(".") == 1
                               and norm(r["DS_CONTA"]).startswith("PATRIMONIO LIQUIDO")), None)
                    cap = caps.get((cnpj, ref))
                    if not pl or not cap:
                        continue
                    minor = sum(num(r["VL_CONTA"]) or 0 for r in rows
                                if r["CD_CONTA"].startswith(pl["CD_CONTA"] + ".")
                                and "NAO CONTROLADORES" in norm(r["DS_CONTA"])) if base == "con" else 0
                    escala = 1000 if pl["ESCALA_MOEDA"].upper().startswith("MIL") else 1
                    total = num(coluna(cap, "TOTAL", "CAP_INTEGR")) or 0
                    tesouraria = num(coluna(cap, "TOTAL", "TESOURO")) or 0
                    dados[cnpj] = {"pl": (num(pl["VL_CONTA"]) - minor) * escala,
                                   "acoes": total - tesouraria, "ref": ref, "base": base, "doc": doc, "escala_moeda": pl["ESCALA_MOEDA"], "minoritarios": minor * escala,
                                   "tesouraria": tesouraria}
        except Exception as e:
            print("FALHA", doc, ano, type(e).__name__, e)
    return dados


def informes(urls, tickers):
    """Junta, por CNPJ, o informe mensal mais recente de fundos (ISIN -> ticker)."""
    cnpj_tk, meses = {}, {}
    for url in urls:
        try:
            z = abrir(url)
        except Exception as e:
            print("FALHA", url, e)
            continue
        for nome in z.namelist():
            for x in linhas(z, nome):
                cnpj = coluna(x, "CNPJ_FUNDO") or coluna(x, "CNPJ")
                raiz = (coluna(x, "ISIN") or "")[2:6]
                for tk in tickers:
                    if raiz == tk[:4]:
                        cnpj_tk[cnpj] = tk
                ref = coluna(x, "DATA_REFER") or ""
                chave = (cnpj, ref[:7])
                meses.setdefault(chave, {}).update({k: v for k, v in x.items() if v})
    saida = {}
    for (cnpj, mes), x in sorted(meses.items(), key=lambda i: i[0][1]):
        tk = cnpj_tk.get(cnpj)
        vp = num(x.get("Valor_Patrimonial_Cotas"))
        if not vp:
            pl, q = num(x.get("Patrimonio_Liquido")), num(coluna(x, "COTAS_EMITIDAS"))
            vp = pl / q if pl and q else None
        if tk and vp:
            cot = coluna(x, "TOTAL", "COTISTAS") or coluna(x, "NUMERO_COTISTAS")
            saida[tk] = {"vpc": vp, "cotistas": num(cot), "informe": mes}
    return saida


def main():
    cot = json.loads((RAIZ / "data" / "cotacoes.json").read_text(encoding="utf-8"))["ativos"]
    velho = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    acoes, fundos, saude = dict(velho.get("acoes", {})), dict(velho.get("fundos", {})), {}

    cnpjs = mapear_cnpj()
    bal = balancos(cnpjs)
    for tk in CFG["acoes"]:
        b, c, n = bal.get(cnpjs.get(tk)), cot.get(tk), CFG["units"].get(tk, 1)
        if not (b and c and b["acoes"] > 0 and b["pl"]):
            saude[tk] = "sem balanço ou cotação (cache mantido)"
            continue
        qtd = b["acoes"]
        pvp = c["valor"] / (b["pl"] / qtd * n)
        # ESCALA_MOEDA vale só para o PL; composicao_capital não tem escala e algumas
        # companhias informam ações em milhares. Exige os dois sinais para ajustar.
        ajuste = qtd < 5e7 and pvp < 0.05 and 0.05 <= pvp * 1000 <= 50
        if ajuste:
            qtd, pvp = qtd * 1000, pvp * 1000
            print(f"AJUSTE x1000 {tk}: ESCALA_MOEDA={b['escala_moeda']} PL={b['pl']:.0f} "
                  f"acoes_ex_tesouraria={qtd:.0f} P/VP={pvp:.2f}")
        vpa = b["pl"] / qtd * n
        if tk in ("BBDC4", "AXIA3"):
            print(f"DIAG {tk}: {b['doc']} {b['ref']} base={b['base']} PL_controladores={b['pl']:.0f} "
                  f"minoritarios_excluidos={b['minoritarios']:.0f} acoes_ex_tesouraria={qtd:.0f} "
                  f"tesouraria_informada={b['tesouraria']:.0f} VPA={vpa:.4f} P/VP={pvp:.4f} preco={c['valor']} ({c['ref']})")
        # fora da faixa costuma indicar quantidade de ações informada em milhares
        suspeito = not 0.05 <= pvp <= 50
        acoes[tk] = {"pvp": None if suspeito else round(pvp, 2), "vpa": None if suspeito else round(vpa, 4), "balanco": b["ref"], "doc": b["doc"],
                     "base": b["base"], "acoes_por_unit": n, "preco_ref": c["ref"], "ajuste_acoes_x1000": ajuste,
                     "motivo_ajuste": "quantidade de ações informada em milhares na CVM (inferido)" if ajuste else None}
        saude[tk] = f"P/VP fora da faixa ({pvp:.3f}): conferir quantidade de ações (ESCALA_MOEDA={b['escala_moeda']}, PL={b['pl']:.0f}, ações={qtd:.0f})" if suspeito else None

    a, m = HOJE.year, HOJE.replace(day=1)
    meses = []
    for _ in range(6):
        m = (m - dt.timedelta(days=1)).replace(day=1)
        meses.append(f"{CVM}FIAGRO/DOC/INF_MENSAL/DADOS/inf_mensal_fiagro_{m:%Y%m}.zip")
    info = informes([f"{CVM}FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{y}.zip" for y in (a - 1, a)], CFG["fiis"])
    info.update(informes(meses, CFG["fiagros"]))
    for tk in CFG["fiis"] + CFG["fiagros"]:
        i, c = info.get(tk), cot.get(tk)
        if not (i and c):
            saude[tk] = "sem informe ou cotação (cache mantido)"
            continue
        dy = c.get("proventos_12m", 0) / c["valor"]
        fundos[tk] = {"pvp": round(c["valor"] / i["vpc"], 2), "vp_cota": round(i["vpc"], 4), "dy12m": round(dy * 100, 2) if dy else None,
                      "p_proventos": round(1 / dy, 2) if dy else None, "cotistas": i["cotistas"],
                      "informe": i["informe"], "preco_ref": c["ref"]}
        saude[tk] = None

    if not acoes and not fundos:
        raise SystemExit("Nenhum fundamento calculado.")
    novo = {"acoes": acoes, "fundos": fundos, "saude": saude,
            "notas": {"dy12m": "proventos 12m do Yahoo (events=div) / último fechamento; pode incluir amortizações",
                      "pvp": "fechamento / valor patrimonial (CVM); ações: PL dos controladores ex-tesouraria"}}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem dados novos.")
        return
    novo["gerado_em"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Ações: {len(acoes)} | Fundos: {len(fundos)}")


if __name__ == "__main__":
    main()
