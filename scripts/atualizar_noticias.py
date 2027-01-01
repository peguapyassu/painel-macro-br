#!/usr/bin/env python3
"""Wire de economia e mercado (RSS/Atom) -> data/noticias.json. Só biblioteca padrão."""
import datetime as dt
import gzip
import json
import re
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

SAIDA = Path(__file__).resolve().parent.parent / "data" / "noticias.json"
BRT = dt.timezone(dt.timedelta(hours=-3))
AGORA = dt.datetime.now(BRT)


def gnews(q, hl, gl, ceid):
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q + " when:3d", "hl": hl, "gl": gl, "ceid": ceid})


CNBC = "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id="
# (nome, url, dias que o item permanece)
FEEDS = [
    ("Investing BR", "https://br.investing.com/rss/news_14.rss", 3),
    ("Investing BR", "https://br.investing.com/rss/news.rss", 3),
    ("Investing", "https://www.investing.com/rss/news_14.rss", 3),
    ("Bloomberg", "https://feeds.bloomberg.com/economics/news.rss", 3),
    ("CNBC", CNBC + "100003114", 3),
    ("CNBC", CNBC + "15839069", 3),
    ("Valor", "https://valor.globo.com/rss/valor", 3),
    ("Agência Brasil", "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml", 3),
    ("BCB", f"https://www.bcb.gov.br/api/feed/sitebcb/sitefeeds/noticias?ano={AGORA.year}", 15),
    ("Google PT", gnews("Ibovespa OR Selic OR Copom OR IPCA OR dolar OR Tesouro OR Petrobras OR Vale",
                        "pt-BR", "BR", "BR:pt-419"), 3),
    ("Google EN", gnews('Fed OR Treasury OR "S&P 500" OR Brent OR gold', "en-US", "US", "US:en"), 3),
]

RUIDO = re.compile(r"previsao do tempo|\bchuvas?\b|sol com|pancadas|nublado|horoscopo|mega[- ]?sena|mega da virada|"
                   r"loteria|^diretor(a)? .*(vende|compra|reporta|negocia)|^(director|insider) .*(sells|buys)")
CONTEXTO = re.compile(r"acoes|minerio|vale3|lucro|dividendo|bolsa|mineradora|producao|barragem|ibovespa|bilh|"
                      r"tesouro (direto|nacional)|titulos?\b|juros|divida|ipca|selic|taxas?\b|arrecadacao|deficit")
COMMOD = re.compile(r"petroleo|brent|\boil\b|\bouro\b|\bgold\b|minerio|iron ore|\bcobre\b|copper|\bsoja\b|\bmilho\b|"
                    r"\bcafe\b|bitcoin|\bbtc\b|ethereum|cripto|crypto|\bopep\b|\bopec\b")
MACRO = re.compile(r"selic|copom|\bipca\b|inflac|inflation|\bjuros\b|interest rate|\bfed\b|fomc|banco central|"
                   r"central bank|\becb\b|\bbce\b|\bpib\b|\bgdp\b|fiscal|\bdivida|\bdebt\b|treasur|tesouro|payroll|"
                   r"jobs (report|data)|desemprego|\bfocus\b|cambio|\byields?\b")
BRASIL = re.compile(r"\bbrasil|\bbrazil|ibovespa|\bb3\b|petrobras|\bitau\b|bradesco")
EXTERIOR = re.compile(r"wall street|nasdaq|s&p|dow jones|europe|asiatic|\basia\b|china|\beua\b|japao|japan|tariff|tarifa")
MERCADO_BR = re.compile(r"dolar|\bvale\b|\bacoes\b|bolsa|dividendo|\bfiis?\b|lucro|balanco|economia|mercado")
MERCADO = re.compile(r"\bstocks?\b|\bmarkets?\b|\beuro\b|\byen\b|dollar|econom|earnings")


def plano(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


def classificar(titulo):
    t = plano(titulo)
    if RUIDO.search(t):
        return None
    if not CONTEXTO.search(t):  # "vale a pena", município Tesouro etc.
        t = re.sub(r"\b(vale|tesouro)\b", " ", t)
    for cat, ok in (("Commodities/Cripto", COMMOD.search(t)), ("Macro/BC", MACRO.search(t)),
                    ("Brasil", BRASIL.search(t)), ("Global", EXTERIOR.search(t)),
                    ("Brasil", MERCADO_BR.search(t)), ("Global", MERCADO.search(t))):
        if ok:
            return cat
    return None


# fora de pauta: obituário, esporte, varejo de consumo, loteria
BLOQUEIO = re.compile(
    r"obituar|obituary|\bfuneral\b|\bdies at\b|in memoriam|\bbowl\b|college (football|basketball)|\bncaa\b|"
    r"\bnfl\b|\bnba\b|\bmlb\b|\bnhl\b|quarterback|touchdown|playoff|\bmedals?\b|futebol|campeonato|copinha|"
    r"brasileirao|libertadores|\bescalacao\b|black friday|cyber monday|\bdeals?\b.*\b(shop|save|off)\b|% off\b|"
    r"on sale\b|stores? (open|closed)|(open|closed) on new year|o que abre e (o que )?fecha|funcionamento d|"
    r"\brecipe\b|\breceita de\b|\bhoroscope\b|celebrit")
FONTE_BLOQUEADA = re.compile(
    r"legacy\.com|obituar|dignity memorial|\bespn\b|bleacher|247sports|\bon3\b|sports illustrated|athletics|"
    r"\blance\b|^ge$|ge\.globo|marketbeat|defense world|etf daily news")
# veículos financeiros: no Google News só eles entram
PRIORIDADE = re.compile(
    r"reuters|bloomberg|cnbc|wall street journal|\bwsj\b|financial times|marketwatch|barron|yahoo finance|"
    r"\bap news\b|associated press|investing|infomoney|\bvalor\b|exame|estadao|e-investidor|folha|money ?times|"
    r"seu dinheiro|neofeed|broadcast|cnn brasil|^g1$|agencia brasil|seeking alpha|forbes|fortune|the economist|^bcb$")


def aceita(titulo, fonte, feed):
    fonte = plano(fonte)
    if BLOQUEIO.search(plano(titulo)) or FONTE_BLOQUEADA.search(fonte):
        return False
    return not feed.startswith("Google") or bool(PRIORIDADE.search(fonte))


VAZIAS = set("a o as os de da do das dos em no na nos nas para por com que um uma e ou ao aos se sobre apos mais "
             "the of to in on for and or as at by is are was with from after its it amid says diz veja".split())
ALTA = re.compile(r"\bsobe|\balta\b|\baumenta|\bavanca|\brises?\b|\bjumps?\b|\bgains?\b|\bsurges?\b")
BAIXA = re.compile(r"\bcai\b|\bqueda\b|\breduz|\brecua|\bbaixa|\bfalls?\b|\bdrops?\b|\bslides?\b|\bcuts?\b")
# pautas que os veículos redigem de formas muito diferentes
PAUTAS = [("petrobras", "qav"), ("petrobras", "gasolina"), ("petrobras", "diesel"), ("copom", "selic"),
          ("mega", "virada")]


def assinatura(titulo):
    s = plano(titulo).replace("querosene de aviacao", "qav").replace("jet fuel", "qav")
    return s, {p[:6] for p in re.findall(r"[a-z0-9]+", s) if len(p) > 1 and p not in VAZIAS}


def parecidas(a, b):
    (ta, pa), (tb, pb) = a, b
    if (ALTA.search(ta) and BAIXA.search(tb) and not ALTA.search(tb)) or \
            (BAIXA.search(ta) and ALTA.search(tb) and not BAIXA.search(tb)):
        return False
    if any(all(k in ta and k in tb for k in par) for par in PAUTAS):
        return True
    comum, menor = len(pa & pb), min(len(pa), len(pb))
    return menor > 0 and (comum / len(pa | pb) >= 0.5 or (comum >= 4 and comum / menor >= 0.65))


def desduplicar(candidatos):
    """Mantém um item por pauta em janela de 36h; prefere veículo prioritário e, depois, o mais recente."""
    ordem = sorted(candidatos, key=lambda i: i["t"], reverse=True)
    ordem.sort(key=lambda i: 0 if PRIORIDADE.search(plano(i["f"])) else 1)
    mantidos, links = [], set()
    for i in ordem:
        quando, sig = dt.datetime.fromisoformat(i["t"]), assinatura(i["m"])
        if i["u"] in links or any(abs((quando - q).total_seconds()) <= 36 * 3600 and parecidas(sig, s)
                                  for _, q, s in mantidos):
            continue
        links.add(i["u"])
        mantidos.append((i, quando, sig))
    return sorted((m[0] for m in mantidos), key=lambda i: i["t"], reverse=True)


def data(s, investing):
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return None
    if d.tzinfo is None:  # Investing publica em UTC sem indicar o fuso
        d = d.replace(tzinfo=dt.timezone.utc if investing else BRT)
    return d.astimezone(BRT)


def nome(tag):
    return tag.rsplit("}", 1)[-1].lower()


def ler(feed, url, dias):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-macro-ag)", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=12) as r:
        corpo = r.read(3_000_000)
    if corpo[:2] == b"\x1f\x8b":
        corpo = gzip.decompress(corpo)
    itens, futuros, total = [], 0, 0
    for el in ET.fromstring(corpo).iter():
        if nome(el.tag) not in ("item", "entry"):
            continue
        total += 1
        campos, link = {}, ""
        for f in el:
            campos.setdefault(nome(f.tag), (f.text or "").strip())
            if nome(f.tag) == "link" and not link:
                link = (f.get("href") or f.text or "").strip()
        veiculo = campos.get("source") if feed.startswith("Google") else None
        titulo = " ".join(campos.get("title", "").split())
        if veiculo and titulo.endswith(" - " + veiculo):
            titulo = titulo[:-len(veiculo) - 3]
        quando = data(campos.get("pubdate") or campos.get("published") or campos.get("updated")
                      or campos.get("date"), feed.startswith("Investing"))
        if quando and quando > AGORA + dt.timedelta(minutes=10):
            futuros += 1
            continue
        cat = classificar(titulo)
        if quando and cat and aceita(titulo, veiculo or feed, feed) and link.startswith("http") and quando > AGORA - dt.timedelta(days=dias):
            itens.append({"t": quando.isoformat(timespec="minutes"), "f": veiculo or feed, "m": titulo[:220],
                          "u": link, "c": cat, "o": feed, "d": dias})
    if not total:
        raise ValueError("XML sem itens")
    if futuros:
        print(f"AVISO {feed}: {futuros} item(ns) com data futura descartado(s)")
    return sorted(itens, key=lambda i: i["t"], reverse=True)[:40]


def main():
    velho = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    novos, saude, ok = [], {}, 0
    for feed, url, dias in FEEDS:
        try:
            itens = ler(feed, url, dias)
            novos += itens
            ok += 1
            saude.setdefault(feed, None)
            print(f"OK    {feed}: {len(itens)}")
        except Exception as e:
            saude[feed] = f"{type(e).__name__}: {e}"[:160]
            print(f"FALHA {feed}: {saude[feed]}")
    if not ok:
        raise SystemExit("Todos os feeds falharam; cache mantido.")
    candidatos = []
    for i in novos + velho.get("itens", []):  # o cache também passa pelo filtro novo
        cat = classificar(i["m"])
        velho_demais = dt.datetime.fromisoformat(i["t"]) < AGORA - dt.timedelta(days=i.get("d", 3))
        if cat and not velho_demais and aceita(i["m"], i["f"], i.get("o", "")):
            candidatos.append({**i, "c": cat})
    itens = desduplicar(candidatos)
    print(f"Filtro e agrupamento: {len(candidatos)} candidatas -> {len(itens)} manchetes")
    novo = {"itens": itens[:350], "saude": saude}
    if {k: velho.get(k) for k in novo} == novo:
        print("Sem notícias novas.")
        return
    novo["gerado_em"] = AGORA.isoformat(timespec="minutes")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Gravadas {len(novo['itens'])} manchetes.")


if __name__ == "__main__":
    main()
