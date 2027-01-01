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
        if quando and cat and link.startswith("http") and quando > AGORA - dt.timedelta(days=dias):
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
    vistos, itens = set(), []
    for i in sorted(novos + velho.get("itens", []), key=lambda i: i["t"], reverse=True):
        titulo = re.sub(r"[^a-z0-9]", "", plano(i["m"]))
        cat = classificar(i["m"])
        if not cat or i["u"] in vistos or titulo in vistos:
            continue
        if dt.datetime.fromisoformat(i["t"]) < AGORA - dt.timedelta(days=i.get("d", 3)):
            continue
        vistos |= {i["u"], titulo}
        itens.append({**i, "c": cat})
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
