"""Quadrante macro e semáforo. Cada mês usa só dados com referência até ele
(valores já revisados, não a safra original)."""
import datetime as dt
from statistics import mean, median, pstdev


def idx(m):  # "AAAA-MM" -> número do mês
    return int(m[:4]) * 12 + int(m[5:7]) - 1


def mes(i):
    return f"{i // 12}-{i % 12 + 1:02d}"


def mensal(pontos):
    return {idx(d): v for d, v in pontos}


def lim(x, a):
    return max(-a, min(a, x))


def calc(fn, chaves):
    out = {}
    for i in chaves:
        try:
            out[i] = fn(i)
        except (KeyError, ValueError, ZeroDivisionError):
            pass
    return out


def janela(s, i):
    w = [s[k] for k in range(i - 119, i + 1) if k in s]
    if len(w) < 8:
        raise ValueError("histórico curto")
    return w


def z(s, i):
    w = janela(s, i)
    med = median(w)
    return lim((s[i] - med) / (1.4826 * median(abs(v - med) for v in w)), 3)


def ultimo(s, i, maximo=5):
    """Último valor publicado até o mês i (ICEI trimestral), sem interpolar."""
    for k in range(i, i - maximo - 1, -1):
        if k in s:
            return s[k]
    raise KeyError(i)


def composto(s, i, n):
    f = 1.0
    for k in range(i - n + 1, i + 1):
        f *= 1 + s[k] / 100
    return (f ** (12 / n) - 1) * 100


def calcular(series, nucleos12, hoje):
    S = {k: mensal(v["pontos"]) for k, v in series.items() if not v.get("diaria")}
    nuc = mensal(nucleos12)
    metas = {int(d[:4]): v for d, v in series["meta"]["pontos"]}

    def meta(i):
        ano = max(a for a in metas if a <= i // 12)
        return metas[ano], (1.5 if i // 12 >= 2017 else 2.0)

    def dist(s, i):
        centro, tol = meta(i)
        return (s[i] - centro) / tol

    ibc, des, ipca12 = S["ibcbr"], S["desoc"], S["ipca12"]
    meses = sorted(ibc)
    g1 = calc(lambda i: ((sum(ibc[i - k] for k in range(3)) / sum(ibc[i - k] for k in range(3, 6))) ** 4 - 1) * 100, meses)
    g2 = calc(lambda i: (sum(ibc[i - k] for k in range(12)) / sum(ibc[i - k] for k in range(12, 24)) - 1) * 100, meses)
    g3 = calc(lambda i: -(des[i] - des[i - 12]), sorted(des))
    d3 = calc(lambda i: ipca12[i] - ipca12[i - 3], sorted(ipca12))
    dif = calc(lambda i: mean(S["difusao"][i - k] for k in range(3)), sorted(S["difusao"]))

    def eixos(i):
        g = .40 * z(g1, i) + .20 * z(g2, i) + .25 * z(g3, i) + .15 * z(icei, i)
        inf = (.35 * lim(dist(ipca12, i), 3) + .25 * lim(dist(nuc, i), 3)
               + .25 * lim(d3[i] / pstdev(janela(d3, i)), 3) + .15 * z(dif, i))
        return round(g, 2), round(inf, 2)

    icei = calc(lambda i: ultimo(S["icei"], i) - 50, range(min(S["icei"] or [0]), idx(f"{hoje:%Y-%m}") + 1))

    pontos = calc(eixos, meses[-48:])
    trilha, confirmado, anterior = [], None, None
    for i, (g, inf) in sorted(pontos.items()):
        if g >= 0:
            bruto = "Expansão"
        elif inf > 0:
            bruto = "Estagflação"
        elif g1[i] < 0 and (-g3[i] >= .5 or g2[i] < 0):
            bruto = "Recessão"
        else:
            bruto = "Desaceleração/Desinflação"
        if confirmado is None or bruto == anterior:
            confirmado = bruto
        anterior = bruto
        trilha.append({"mes": mes(i), "g": g, "i": inf, "regime": confirmado, "bruto": bruto})

    # ---------- semáforo ----------
    ipca_m, core_m = S["ipca"], {}
    for i in ipca_m:
        try:
            core_m[i] = mean(S[k][i] for k in ["ex0", "ex3", "ms", "dp", "p55"])
        except KeyError:
            pass

    def soma12(s):
        return calc(lambda i: sum(s[i - k] for k in range(12)), sorted(s))

    def delta(s, n):
        return calc(lambda i: s[i] - s[i - n], sorted(s))

    def ind(nome, chave, pos, var, pior_alta=True, com_meta=False):
        s = series[chave]
        ref, _ = s["pontos"][-1]
        if (hoje - dt.date.fromisoformat(ref)).days > s["atraso"]:
            raise ValueError("atrasado")
        i = max(pos)
        w = janela(pos, i)
        sinal = 1 if pior_alta else -1
        p = sinal * (2 * sum(v <= pos[i] for v in w) / len(w) - 1)
        desvio = pstdev(janela(var, i))
        t = sinal * lim(var[i] / desvio, 2) / 2
        nota = .4 * t + .35 * p + .25 * lim(dist(pos, i), 1) if com_meta else .5 * t + .5 * p
        return {"nome": nome, "nota": round(nota, 2), "ref": ref}

    pilares = {
        "Inflação": [
            lambda: ind("IPCA 12m", "ipca12", ipca12, calc(lambda i: composto(ipca_m, i, 3) - ipca12[i], sorted(ipca_m)), com_meta=True),
            lambda: ind("Núcleos 12m", "ex0", nuc, calc(lambda i: composto(core_m, i, 3) - nuc[i], sorted(core_m)), com_meta=True),
            lambda: ind("Difusão do IPCA", "difusao", dif, delta(dif, 3))],
        "Atividade e emprego": [
            lambda: ind("IBC-Br", "ibcbr", g2, {i: g1[i] - g2[i] for i in g1 if i in g2}, False),
            lambda: ind("Desocupação", "desoc", des, delta(des, 12)),
            lambda: ind("ICEI", "icei", S["icei"], delta(icei, 3), False),
            lambda: ind("ICC Fecomercio", "icc", S["icc"], delta(S["icc"], 3), False)],
        "Crédito e famílias": [
            (lambda n=n, k=k: ind(n, k, S[k], delta(S[k], 3))) for n, k in
            [("Inadimplência total", "inad"), ("Inadimplência PF", "inadpf"),
             ("Endividamento", "endiv"), ("Comprometimento", "compr")]],
        "Fiscal": [
            lambda: ind("Dívida bruta", "dbgg", S["dbgg"], delta(S["dbgg"], 3)),
            lambda: ind("Primário 12m", "primario", S["primario"], delta(S["primario"], 3), False),
            lambda: ind("Juros nominais 12m", "juros", S["juros"], delta(S["juros"], 3))],
        "Externo": [
            (lambda n=n, k=k, s=s: ind(n, k, s, delta(s, 3), False)) for n, k, s in
            [("Transações correntes 12m", "tc", soma12(S["tc"])),
             ("Balança 12m", "balanca", soma12(S["balanca"])),
             ("Reservas", "reservas", S["reservas"])]],
    }
    semaforo = []
    for nome, fns in pilares.items():
        itens = []
        for fn in fns:
            try:
                itens.append(fn())
            except (KeyError, IndexError, ValueError, ZeroDivisionError) as e:
                print("Semáforo sem dado:", nome, e)
        nota = round(mean(x["nota"] for x in itens), 2) if len(itens) * 3 >= len(fns) * 2 else None
        semaforo.append({"pilar": nome, "nota": nota, "itens": itens})
    return {"quadrante": trilha[-12:], "semaforo": semaforo}
