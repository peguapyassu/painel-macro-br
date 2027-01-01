#!/usr/bin/env python3
"""Cotações da Watchlist (Yahoo, CoinGecko) -> data/cotacoes.json."""
import datetime as dt
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CFG = json.loads((RAIZ / "config" / "ativos.json").read_text(encoding="utf-8"))
SAIDA = RAIZ / "data" / "cotacoes.json"


def baixar_json(url):
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-macro-br)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except Exception:
            if i:
                raise
            time.sleep(3)


def yahoo(sym):
    """Devolve ({data: fechamento}, moeda, proventos dos últimos 12 meses)."""
    r = baixar_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
                    "?range=2y&interval=1d&events=div")["chart"]["result"][0]
    meta = r["meta"]
    desloc = meta.get("gmtoffset", 0)
    div = 100 if meta.get("currency") == "USX" else 1  # centavos de dólar -> dólar

    def data(t):
        return dt.datetime.fromtimestamp(t + desloc, dt.timezone.utc).date().isoformat()

    hist = {data(t): round(c / div, 6) for t, c in
            zip(r.get("timestamp", []), r["indicators"]["quote"][0].get("close", [])) if c is not None}
    if not hist:
        raise ValueError("sem fechamentos")
    corte = str(dt.date.today() - dt.timedelta(days=365))
    prov = sum(x["amount"] for x in r.get("events", {}).get("dividends", {}).values()
               if data(x["date"]) > corte)
    return hist, "USD" if div == 100 else meta.get("currency"), round(prov, 6)


def resumo(hist):
    obs = sorted(hist.items())
    ref, valor = dt.date.fromisoformat(obs[-1][0]), obs[-1][1]

    def var(alvo):
        base = [(d, v) for d, v in obs[:-1] if d <= str(alvo)]
        if not base or not base[-1][1] or (alvo - dt.date.fromisoformat(base[-1][0])).days > 10:
            return None
        return round((valor / base[-1][1] - 1) * 100, 2)

    return {"valor": valor, "ref": str(ref), "dia": var(ref - dt.timedelta(days=1)),
            "mes": var(ref.replace(day=1) - dt.timedelta(days=1)),
            "ano": var(dt.date(ref.year - 1, 12, 31)), "m12": var(ref - dt.timedelta(days=365))}


def limpar(hist):
    """Remove pontos 5x fora da mediana vizinha (erro de escala da fonte)."""
    obs, bons = sorted(hist.items()), {}
    for i, (d, v) in enumerate(obs):
        viz = sorted(x for _, x in obs[max(0, i - 10):i + 11])
        med = viz[len(viz) // 2]
        if med <= 0 or med / 5 <= v <= med * 5:
            bons[d] = v
        else:
            print("PONTO DESCARTADO", d, v, "mediana vizinha", med)
    return bons


def main():
    velho = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    ativos, saude = dict(velho.get("ativos", {})), {}
    acumular = set(CFG["indices_sa"])  # Yahoo só devolve 1 ponto: guardamos o histórico
    lista = [(k, k + ".SA", "indice_br") for k in CFG["indices_sa"]]
    for grupo, itens in CFG["yahoo"].items():
        lista += [(k, s, grupo) for k, s in itens.items()]
    for grupo in ("acoes", "fiis", "fiagros"):
        lista += [(k, k + ".SA", grupo) for k in CFG[grupo]]
    ok = 0
    for chave, sym, grupo in lista:
        try:
            hist, moeda, prov = yahoo(sym)
            ant = ativos.get(chave, {})
            hist = limpar({**ant.get("hist", {}), **hist})
            item = {"grupo": grupo, "simbolo": sym, "moeda": moeda or ant.get("moeda") or ("EUR" if chave == "Euro Stoxx 50" else None), **resumo(hist)}
            # histórico compacto: 252 pregões (800 nos índices que só acumulam)
            limite = 800 if chave in acumular else 365 if grupo == "cripto" else 252
            item["hist"] = {d: round(v, 4) for d, v in sorted(hist.items())[-limite:]}
            if grupo in ("fiis", "fiagros"):
                item["proventos_12m"] = prov
            if ant.get("ref", "") > item["ref"]:  # anti-regressão: mantém o dado mais novo
                saude[chave] = f"fonte devolveu {item['ref']}; mantido {ant['ref']}"
                print("MANTIDO", chave, saude[chave])
            else:
                ativos[chave], saude[chave] = item, None
            ok += 1
        except Exception as e:  # mantém o último dado válido
            saude[chave] = f"{type(e).__name__}: {e}"[:160]
            print("FALHA", chave, saude[chave])
        time.sleep(0.4)
    for chave, item in ativos.items():  # vale também para itens mantidos do cache
        if item.get("hist"):
            item["hist"] = limpar(item["hist"])
        if chave == "Euro Stoxx 50" and not item.get("moeda"):
            item["moeda"] = "EUR"
        if item.get("grupo") == "commodities":
            obs = sorted(item.get("hist", {}).items())[-6:]
            for (_, a), (d, b) in zip(obs, obs[1:]):
                if a and abs(b / a - 1) > 0.08:
                    print(f"SALTO {chave} {d}: {a} -> {b} ({(b / a - 1) * 100:+.2f}%): conferir rolagem/liquidez")
    cripto = velho.get("cripto", {})
    try:
        precos = baixar_json("https://api.coingecko.com/api/v3/simple/price?"
                             "ids=bitcoin,ethereum,ripple,solana&vs_currencies=usd,brl")
        dom = baixar_json("https://api.coingecko.com/api/v3/global")["data"]["market_cap_percentage"]["btc"]
        cripto = {"precos": precos, "dominancia_btc": round(dom, 2), "ref": str(dt.date.today())}
        saude["CoinGecko"] = None
    except Exception as e:
        saude["CoinGecko"] = f"{type(e).__name__}: {e}"[:160]
    if not ok:
        raise SystemExit("Nenhuma cotação obtida; nada gravado.")
    novo = {"ativos": ativos, "cripto": cripto, "saude": saude, "pendentes": CFG["pendentes"]}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem dados novos.")
        return
    novo["gerado_em"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{ok}/{len(lista)} ativos atualizados.")


if __name__ == "__main__":
    main()
