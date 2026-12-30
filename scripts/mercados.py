"""Tesouro Direto e moedas (BRL por unidade, taxa de venda). Grava data/mercados.json."""
import csv
import datetime as dt
import io
import json
import urllib.error
import urllib.request

PTAX = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
TESOURO = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
           "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv")
TIPOS = {"Tesouro Selic", "Tesouro Prefixado", "Tesouro Prefixado com Juros Semestrais",
         "Tesouro IPCA+", "Tesouro IPCA+ com Juros Semestrais"}
G10 = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD"]
OUTRAS = ["MXN", "CLP", "COP", "ZAR", "CNY", "ARS"]


def texto(url, timeout=60):
    for tentativa in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "painel-macro-br"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            try:
                return b.decode("utf-8-sig")
            except UnicodeDecodeError:
                return b.decode("latin-1")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if tentativa == 2:
                raise
        except Exception:
            if tentativa == 2:
                raise


def num(s):
    return float(s.replace(".", "").replace(",", ".")) if s else None


def data_br(s):
    return dt.datetime.strptime(s, "%d/%m/%Y").date()


def tesouro():
    linhas = list(csv.DictReader(io.StringIO(texto(TESOURO, 180)), delimiter=";"))
    ultima = max(data_br(x["Data Base"]) for x in linhas)
    titulos = [{"tipo": x["Tipo Titulo"], "venc": data_br(x["Data Vencimento"]).isoformat(),
                "taxa": num(x["Taxa Compra Manha"]), "pu": num(x["PU Compra Manha"])}
               for x in linhas
               if x["Tipo Titulo"] in TIPOS and data_br(x["Data Base"]) == ultima
               and data_br(x["Data Vencimento"]) > ultima]
    if not titulos:
        raise ValueError("nenhum título na última data")
    return {"data": ultima.isoformat(), "titulos": sorted(titulos, key=lambda t: (t["tipo"], t["venc"]))}


def ptax(hoje, hist):
    ini = hoje - dt.timedelta(days=1100)
    for m in G10:
        url = (f"{PTAX}CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao="
               f"@dataFinalCotacao)?@moeda='{m}'&@dataInicial='{ini:%m-%d-%Y}'&@dataFinalCotacao="
               f"'{hoje:%m-%d-%Y}'&$format=json&$select=cotacaoVenda,dataHoraCotacao,tipoBoletim")
        obs = {x["dataHoraCotacao"][:10]: x["cotacaoVenda"] for x in json.loads(texto(url))["value"]
               if x["tipoBoletim"].startswith("Fechamento") and "Interb" not in x["tipoBoletim"]}
        if not obs:
            raise ValueError(f"PTAX vazia para {m}")
        hist[m] = obs


def fechamento(hoje, hist):
    """Só baixa o que falta: últimos 45 dias e as datas-base de mês, ano e 12 meses."""
    tem = set(hist.get("MXN", {}))
    baixados = 0

    def dia(d):
        nonlocal baixados
        if d.isoformat() in tem:
            return True
        if d.weekday() > 4 or baixados >= 60:
            return False
        baixados += 1
        t = texto(f"https://www4.bcb.gov.br/Download/fechamento/{d:%Y%m%d}.csv")
        achou = False
        for c in csv.reader(io.StringIO(t or ""), delimiter=";"):
            if len(c) > 5 and c[3] in OUTRAS:
                hist.setdefault(c[3], {})[d.isoformat()] = num(c[5])  # c[5] = taxa de venda em BRL
                achou = True
        if achou:
            tem.add(d.isoformat())
        return achou

    for n in range(45, -1, -1):
        dia(hoje - dt.timedelta(days=n))
    ref = dt.date.fromisoformat(max(tem))  # ValueError se nada foi obtido
    for alvo in (ref.replace(day=1) - dt.timedelta(days=1), dt.date(ref.year - 1, 12, 31),
                 ref - dt.timedelta(days=365)):
        any(dia(alvo - dt.timedelta(days=n)) for n in range(8))


def resumo(hist, moedas):
    saida = []
    for m in moedas:
        obs = sorted(hist.get(m, {}).items())
        if not obs:
            continue
        ref, valor = dt.date.fromisoformat(obs[-1][0]), obs[-1][1]

        def var(alvo):
            base = [(d, v) for d, v in obs if d <= alvo.isoformat()]
            if not base or (alvo - dt.date.fromisoformat(base[-1][0])).days > 10:
                return None
            return round((valor / base[-1][1] - 1) * 100, 2)

        saida.append({"moeda": m, "valor": valor, "ref": ref.isoformat(),
                      "dia": var(ref - dt.timedelta(days=1)),
                      "mes": var(ref.replace(day=1) - dt.timedelta(days=1)),
                      "ano": var(dt.date(ref.year - 1, 12, 31)),
                      "m12": var(ref - dt.timedelta(days=365))})
    return saida


def coletar(hoje, raiz):
    arq = raiz / "data" / "mercados.json"
    velho = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    novo = json.loads(json.dumps(velho))
    hist = novo.setdefault("hist", {})
    saude, refs = {}, {}

    def tentar(nome, fn):
        copia = json.loads(json.dumps(hist))
        try:
            fn()
            saude[nome] = None
        except Exception as e:  # mantém o último dado válido
            saude[nome] = f"{type(e).__name__}: {e}"[:200]
            print("FALHA", nome, saude[nome])
            hist.clear()
            hist.update(copia)

    tentar("Tesouro Direto", lambda: novo.update(tesouro=tesouro()))
    tentar("Moedas PTAX", lambda: ptax(hoje, hist))
    tentar("Moedas CSV BCB", lambda: fechamento(hoje, hist))
    novo["g10"], novo["outras"] = resumo(hist, G10), resumo(hist, OUTRAS)
    refs["Tesouro Direto"] = novo.get("tesouro", {}).get("data")
    refs["Moedas PTAX"] = max((x["ref"] for x in novo["g10"]), default=None)
    refs["Moedas CSV BCB"] = max((x["ref"] for x in novo["outras"]), default=None)
    if novo != velho:
        arq.parent.mkdir(exist_ok=True)
        arq.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return saude, refs
