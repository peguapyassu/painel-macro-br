#!/usr/bin/env python3
"""Testa feeds RSS/Atom de economia e mercado. Gera relatorio_noticias.txt."""
import datetime as dt
import gzip
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

BRT = dt.timezone(dt.timedelta(hours=-3))
AGORA = dt.datetime.now(BRT)
ANO = AGORA.year


def gnews(q, hl, gl, ceid):
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q + " when:3d", "hl": hl, "gl": gl, "ceid": ceid})


CNBC = "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id="
BCB = "https://www.bcb.gov.br/api/feed/"
FEEDS = [
    ("InfoMoney", "https://www.infomoney.com.br/feed/"),
    ("InfoMoney Mercados", "https://www.infomoney.com.br/mercados/feed/"),
    ("InfoMoney Economia", "https://www.infomoney.com.br/economia/feed/"),
    ("Google News PT", gnews("Ibovespa OR Selic OR Copom OR IPCA OR dolar OR Tesouro OR Petrobras OR Vale",
                             "pt-BR", "BR", "BR:pt-419")),
    ("Google News EN", gnews('Fed OR Treasury OR "S&P 500" OR Brent OR gold', "en-US", "US", "US:en")),
    ("Agência Brasil Economia", "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"),
    ("Agência Brasil Últimas", "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml"),
    *[(f"BCB {nome} {a}", f"{BCB}{caminho}?ano={a}") for a in (ANO, ANO - 1) for nome, caminho in (
        ("notícias", "sitebcb/sitefeeds/noticias"), ("notas à imprensa", "sitebcb/sitefeeds/notasImprensa"),
        ("atos e comunicados", "app/demaisnormativos/atosecomunicados"))],
    ("Investing (global)", "https://www.investing.com/rss/news_14.rss"),
    ("Investing BR geral (variante a confirmar)", "https://br.investing.com/rss/news.rss"),
    ("Investing BR economia (variante a confirmar)", "https://br.investing.com/rss/news_14.rss"),
    ("Valor (pox)", "https://pox.globo.com/rss/valor"),
    ("Valor", "https://valor.globo.com/rss/valor"),
    ("Bloomberg Línea", "https://www.bloomberglinea.com.br/arc/outboundfeeds/rss.xml"),
    ("Bloomberg Economics", "https://feeds.bloomberg.com/economics/news.rss"),
    ("CNBC Top", CNBC + "100003114"),
    ("CNBC Investing", CNBC + "15839069"),
]

# ordem importa: a primeira categoria que casar vence
CATEGORIAS = [
    ("Commodities/Cripto", r"petroleo|brent|\boil\b|\bouro\b|\bgold\b|minerio|iron ore|cobre|copper|soja|milho|cafe\b|bitcoin|\bbtc\b|ethereum|cripto|crypto|opep|opec"),
    ("Macro/BC", r"selic|copom|ipca|inflac|inflation|juros|interest rate|\bfed\b|fomc|banco central|central bank|\bpib\b|\bgdp\b|fiscal|divida|\bdebt\b|treasur|tesouro|payroll|jobs report|desemprego|focus\b|cambio"),
    ("Brasil", r"ibovespa|\bb3\b|dolar|petrobras|\bvale\b|\bacoes\b|bolsa|dividendo|\bfii|lucro|balanco|economia|mercado"),
    ("Global", r"s&p|nasdaq|dow jones|stocks?\b|markets?\b|wall street|tariff|tarifa|china|\beuro\b|\byen\b|dollar|econom|earnings"),
]
PUBLICA = [(n, re.compile(p)) for n, p in CATEGORIAS]


def plano(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


def nome(tag):
    return tag.rsplit("}", 1)[-1].lower()


def data(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return (d if d.tzinfo else d.replace(tzinfo=BRT)).astimezone(BRT)


def testar(rotulo, url):
    t0, cod, corpo = time.time(), "-", b""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (painel-macro-ag)",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, */*"})
        try:
            with urllib.request.urlopen(req, timeout=11) as r:
                cod, corpo = r.status, r.read(3_000_000)
        except urllib.error.HTTPError as e:
            cod, corpo = e.code, e.read(300)
            raise
        if corpo[:2] == b"\x1f\x8b":
            corpo = gzip.decompress(corpo)
        itens = []
        for el in ET.fromstring(corpo).iter():
            if nome(el.tag) not in ("item", "entry"):
                continue
            campos = {}
            for f in el:
                campos.setdefault(nome(f.tag), (f.text or "").strip())
            fonte = campos.get("source", "")
            titulo = " ".join(campos.get("title", "").split())
            if fonte and titulo.endswith(" - " + fonte):
                titulo = titulo[:-len(fonte) - 3]
            quando = data(campos.get("pubdate") or campos.get("published") or campos.get("updated") or campos.get("date"))
            itens.append((quando, fonte, titulo))
        if not itens:
            raise ValueError("XML válido, mas sem itens")
    except Exception as e:
        amostra = " ".join(corpo[:80].decode("utf-8", "replace").split())
        print(f"\nERRO {rotulo} | HTTP {cod} | {time.time() - t0:.1f}s | {type(e).__name__}: {e} | {amostra!r}")
        return {"nome": rotulo, "ok": False}
    com_data = sorted((i for i in itens if i[0]), key=lambda i: i[0], reverse=True)
    relevantes, contagem, vistos = [], {}, set()
    for quando, fonte, titulo in com_data + [i for i in itens if not i[0]]:
        texto = plano(titulo)
        cat = next((n for n, p in PUBLICA if p.search(texto)), None)
        if cat and texto not in vistos:
            vistos.add(texto)
            contagem[cat] = contagem.get(cat, 0) + 1
            relevantes.append((quando, fonte or rotulo, titulo, cat))
    idade = (AGORA - com_data[0][0]).total_seconds() / 3600 if com_data else None
    print(f"\nOK   {rotulo} | HTTP {cod} | {time.time() - t0:.1f}s | itens {len(itens)} | com data {len(com_data)} | "
          f"com fonte {sum(bool(i[1]) for i in itens)} | mais recente há {'?' if idade is None else f'{idade:.0f}h'}")
    print(f"     relevantes {len(relevantes)} {contagem} | ruído descartado {len(itens) - len(relevantes)}")
    for quando, fonte, titulo, cat in relevantes[:5]:
        print(f"     {quando.strftime('%d/%m %H:%M') if quando else 'sem data'} · {fonte} · {titulo[:130]}  [{cat}]")
    return {"nome": rotulo, "ok": True, "idade": idade, "relevantes": len(relevantes), "total": len(itens)}


def main():
    print(f"Validação de notícias - {AGORA:%d/%m/%Y %H:%M} BRT")
    res = [testar(n, u) for n, u in FEEDS]
    ok = [r for r in res if r["ok"]]
    bons = [r for r in ok if r["idade"] is not None and r["idade"] <= 72 and r["relevantes"] >= 3]
    print("\n== RESUMO ==")
    print(f"OK: {len(ok)} | ERRO: {len(res) - len(ok)}")
    print("Com erro:", ", ".join(r["nome"] for r in res if not r["ok"]) or "nenhum")
    print("\nRecomendados para o 5C (respondem, item em até 72h, 3+ relevantes):")
    for r in sorted(bons, key=lambda r: r["relevantes"] / r["total"], reverse=True):
        print(f"  {r['nome']}: {r['relevantes']}/{r['total']} relevantes, mais recente há {r['idade']:.0f}h")


if __name__ == "__main__":
    main()
