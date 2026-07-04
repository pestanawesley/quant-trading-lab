"""
Notícias (RSS) e agenda econômica — o "radar" do painel.

Filosofia honesta: notícia NAO preve direcao. Serve para (a) sentir o CLIMA do dia e
(b) saber o TIMING de eventos agendados (Fed, Copom, Payroll, inflacao) que costumam
sacudir o mercado — para nao ser pego de surpresa. A agenda usa datas reais de 2026
(FOMC e Copom oficiais; Payroll = 1a sexta do mes; inflacao = data aproximada, marcada).

Zero dependencia: usa urllib + xml.etree da stdlib.
"""
from __future__ import annotations

import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime

# --------------------------------------------------------------------------- #
# NOTÍCIAS (RSS)                                                               #
# --------------------------------------------------------------------------- #

FONTES = [
    {"nome": "InvestNews", "cat": "acoes_br", "url": "https://investnews.com.br/feed/"},
    {"nome": "Money Times", "cat": "acoes_br", "url": "https://www.moneytimes.com.br/feed/"},
    {"nome": "CriptoFácil", "cat": "cripto", "url": "https://www.criptofacil.com/feed/"},
    {"nome": "Portal do Bitcoin", "cat": "cripto", "url": "https://portaldobitcoin.uol.com.br/feed/"},
]

# "Dólar & Macro" não tem fonte própria: é um filtro por tema sobre todas as manchetes.
MACRO_KW = ("dólar", "dolar", "juros", "selic", "fed", "copom", "inflaç", "inflac",
            "ipca", "câmbio", "cambio", "pib", "banco central", "payroll", "economia",
            "déficit", "deficit", "fiscal", "tarifa")

# --- Classificador de IMPACTO da manchete (tema + direção → quem sobe/cai) ---
# Cada tema diz o que sobe/cai QUANDO O TEMA SOBE. Se a manchete indicar queda, inverte.
# "ref" = ativo medível p/ conferir o palpite; "segue" = +1 se o ref sobe quando o tema
# sobe (ex.: petróleo↑ → PETR4↑), -1 se é o contrário (ex.: inflação↑ → Ibovespa↓).
TEMAS_IMPACTO = [
    {"tema": "petróleo", "kw": ("petróleo", "petroleo", "brent", "wti", "opep", "oriente médio", "oriente medio", "irã", "teerã"),
     "sobe": "Petrobras (PETR4), PRIO (PRIO3)", "cai": "Aéreas (Azul, Gol)", "ref": "PETR4.SA", "segue": 1},
    {"tema": "minério de ferro", "kw": ("minério", "minerio", "minério de ferro"),
     "sobe": "Vale (VALE3), siderúrgicas", "cai": "", "ref": "VALE3.SA", "segue": 1},
    {"tema": "dólar", "kw": ("dólar", "dolar", "câmbio", "cambio"),
     "sobe": "Exportadoras (Vale, Suzano, JBS)", "cai": "Importadores e varejo", "ref": "VALE3.SA", "segue": 1},
    {"tema": "Selic / juros no Brasil", "kw": ("selic", "copom"),
     "sobe": "Bancos (Itaú, BB) e renda fixa", "cai": "Varejo (Magalu) e construção", "ref": "ITUB4.SA", "segue": 1},
    {"tema": "juros nos EUA", "kw": ("fed", "fomc", "juros americanos"),
     "sobe": "Dólar", "cai": "Bolsa brasileira e cripto", "ref": "USDBRL=X", "segue": 1},
    {"tema": "inflação", "kw": ("inflação", "inflacao", "ipca", "cpi"),
     "sobe": "", "cai": "Bolsa (pressão por juros mais altos)", "ref": "^BVSP", "segue": -1},
    {"tema": "cripto", "kw": ("bitcoin", "ethereum", "cripto", "criptomoeda", "btc ", "ether"),
     "sobe": "Cripto em geral e exchanges", "cai": "", "ref": "BTC-USD", "segue": 1},
]
_ALTA = ("sobe", "subir", "subiu", "dispara", "disparou", "avança", "avanca", "salta", "saltou",
         "alta", "máxima", "maxima", "valoriza", "ganha", "escala", "renova máxima", "engata", "salto",
         "eleva", "elevar", "elevou", "aumenta", "aumentar")
_BAIXA = ("cai", "caiu", "cair", "desaba", "desabou", "recua", "recuou", "despenca", "despencou",
          "queda", "baixa", "mínima", "minima", "tomba", "derrete", "desvaloriza", "afunda", "tombo",
          "perde", "corta", "cortar", "cortou", "reduz", "reduzir")


# --- Detecção da AÇÃO citada na manchete (por ticker no título ou nome conhecido) ---
_TICKER_RE = re.compile(r"\b([A-Z]{4}\d{1,2})\b")
TICKER_NOMES = {
    "PETR4": "Petrobras", "PETR3": "Petrobras", "VALE3": "Vale", "ITUB4": "Itaú",
    "BBDC4": "Bradesco", "BBAS3": "Banco do Brasil", "SANB11": "Santander", "ABEV3": "Ambev",
    "MGLU3": "Magazine Luiza", "WEGE3": "WEG", "SUZB3": "Suzano", "JBSS3": "JBS",
    "GGBR4": "Gerdau", "CSNA3": "CSN", "ELET3": "Eletrobras", "RENT3": "Localiza",
    "LREN3": "Renner", "AZUL4": "Azul", "GOLL4": "Gol", "EMBR3": "Embraer", "PRIO3": "PRIO",
    "B3SA3": "B3", "RADL3": "Raia Drogasil", "RAIL3": "Rumo", "HAPV3": "Hapvida",
    "NTCO3": "Natura", "SBSP3": "Sabesp", "CMIG4": "Cemig", "VBBR3": "Vibra", "SAPR11": "Sanepar",
    "BBSE3": "BB Seguridade", "BRBI11": "BRB",
}
# Nomes não-ambíguos -> ticker (quando a manchete não traz o código).
EMPRESAS_NOME = {
    "petrobras": "PETR4", "bradesco": "BBDC4", "banco do brasil": "BBAS3", "magazine luiza": "MGLU3",
    "magalu": "MGLU3", "ambev": "ABEV3", "eletrobras": "ELET3", "embraer": "EMBR3", "localiza": "RENT3",
    "suzano": "SUZB3", "gerdau": "GGBR4", "natura": "NTCO3", "lojas renner": "LREN3", "sabesp": "SBSP3",
    "hapvida": "HAPV3", "raia drogasil": "RADL3", "itaú": "ITUB4", "itau": "ITUB4", "santander": "SANB11",
    "americanas": "AMER3", "casas bahia": "BHIA3", "cielo": "CIEL3", "cosan": "CSAN3", "raízen": "RAIZ4",
    "raizen": "RAIZ4", "ultrapar": "UGPA3", "klabin": "KLBN11", "braskem": "BRKM5", "marfrig": "MRFG3",
    "minerva": "BEEF3", "assaí": "ASAI3", "assai": "ASAI3", "carrefour": "CRFB3", "totvs": "TOTS3",
    "banco inter": "INBR32", "brb": "BRBI11", "vibra": "VBBR3", "cemig": "CMIG4", "petz": "PETZ3",
    "rede d'or": "RDOR3", "rumo": "RAIL3", "cogna": "COGN3", "yduqs": "YDUQ3", "csn": "CSNA3",
}
SENT_POS = ("lucro", "lucra", "recorde", "dispara", "salta", "ganha", "aprova", "dividendo",
            "juros sobre capital", "jcp", "contrato", "expansão", "expansao", "cresce", "supera",
            "avança", "avanca", "valoriza", "aquisição", "aquisicao", "parceria", "alta de", "compra")
SENT_NEG = ("prejuízo", "prejuizo", "rombo", "despenca", "desaba", "investigação", "investigacao",
            "fraude", "multa", "afasta", "demite", "demissão", "demissao", "recall", "falha",
            "suspende", "calote", "escândalo", "escandalo", "greve", "tomba", "rebaixa", "processo",
            "queda de", "corte de")


def _acao(titulo: str):
    m = _TICKER_RE.search(titulo)
    if m:
        tk = m.group(1)
        return tk, TICKER_NOMES.get(tk, tk)
    low = titulo.lower()
    for nome, tk in EMPRESAS_NOME.items():
        if nome in low:
            return tk, nome.title()
    return None, None


def _sentimento(titulo: str) -> str:
    t = titulo.lower()
    pos = sum(1 for w in SENT_POS if w in t)
    neg = sum(1 for w in SENT_NEG if w in t)
    return "alta" if pos > neg else "baixa" if neg > pos else "neutra"


def _classificar(titulo: str) -> dict | None:
    # 1) Ação específica citada na manchete (ticker ou nome conhecido) + tom da notícia.
    tk, nome = _acao(titulo)
    if tk:
        rotulo = f"{nome} ({tk})" if tk != nome else nome
        ref = tk + ".SA"   # ações detectadas são da B3
        d = _sentimento(titulo)
        if d == "alta":
            return {"tema": nome, "direcao": "alta", "sobe": rotulo, "cai": "", "ticker_ref": ref, "dir_ref": "alta"}
        if d == "baixa":
            return {"tema": nome, "direcao": "baixa", "sobe": "", "cai": rotulo, "ticker_ref": ref, "dir_ref": "baixa"}
        return {"tema": rotulo, "direcao": "neutra", "sobe": "", "cai": "", "ticker_ref": None, "dir_ref": None}

    # 2) Tema macro (setores) — escolhe o que aparece mais cedo no título.
    t = " " + titulo.lower() + " "
    tema, melhor_pos = None, 10 ** 9
    for x in TEMAS_IMPACTO:
        posicoes = [t.find(k) for k in x["kw"] if k in t]
        if posicoes and min(posicoes) < melhor_pos:
            melhor_pos, tema = min(posicoes), x
    if not tema:
        return None
    tem_alta = any(k in t for k in _ALTA)
    tem_baixa = any(k in t for k in _BAIXA)
    if tem_alta and not tem_baixa:
        direcao, sobe, cai = "alta", tema["sobe"], tema["cai"]
    elif tem_baixa and not tem_alta:
        direcao, sobe, cai = "baixa", tema["cai"], tema["sobe"]   # inverte
    else:
        direcao, sobe, cai = "neutra", "", ""
    ticker_ref, dir_ref = None, None
    if direcao != "neutra" and tema.get("ref"):
        esperado_alta = (direcao == "alta") == (tema["segue"] == 1)
        ticker_ref, dir_ref = tema["ref"], ("alta" if esperado_alta else "baixa")
    return {"tema": tema["tema"], "direcao": direcao, "sobe": sobe.strip(), "cai": cai.strip(),
            "ticker_ref": ticker_ref, "dir_ref": dir_ref}


def _validar(ticker_ref: str, dir_ref: str, ts_noticia: float) -> dict | None:
    """Confere se o palpite bateu: mede o ativo desde o pregão anterior à notícia até agora."""
    from . import data
    try:
        close = data.load(ticker_ref, start="2026-05-20")["Close"]
    except Exception:
        return None
    if len(close) < 2:
        return None
    dia = datetime.fromtimestamp(ts_noticia).date() if ts_noticia else date.today()
    antes = close[[d.date() < dia for d in close.index]]
    ref = float(antes.iloc[-1]) if len(antes) else float(close.iloc[0])
    atual = float(close.iloc[-1])
    var = atual / ref - 1.0
    if abs(var) < 0.003:
        ver = "cedo"
    elif (var > 0) == (dir_ref == "alta"):
        ver = "bateu"
    else:
        ver = "errou"
    return {"ticker": ticker_ref, "var_pct": round(var * 100, 2), "veredito": ver}

_cache = {"ts": 0.0, "data": []}
_TTL = 600  # 10 min


def _fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ProjecaoAcoes/1.0)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read()


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse(xml_bytes: bytes, fonte: dict) -> list[dict]:
    out = []
    root = ET.fromstring(xml_bytes)
    items = [el for el in root.iter() if _strip_ns(el.tag) in ("item", "entry")]
    for it in items:
        title, link, pub = "", "", None
        for ch in it:
            t = _strip_ns(ch.tag)
            if t == "title":
                title = (ch.text or "").strip()
            elif t == "link":
                link = (ch.text or "").strip() or ch.attrib.get("href", "")
            elif t in ("pubDate", "published", "updated"):
                pub = ch.text
        when = None
        if pub:
            try:
                when = parsedate_to_datetime(pub)
            except Exception:
                try:
                    when = parsedate_to_datetime(pub.replace("Z", "+0000"))
                except Exception:
                    when = None
        if not title or not link:
            continue
        out.append({
            "titulo": title, "link": link,
            "fonte": fonte["nome"], "categoria": fonte["cat"],
            "ts": when.timestamp() if when else 0.0,
            "quando": when.astimezone().strftime("%d/%m %H:%M") if when else "",
        })
    return out


def get_news(categoria: str | None = None, limite: int = 40) -> dict:
    """Agrega as fontes (cache 10min). categoria: acoes_br | cripto | macro | None(tudo)."""
    now = time.time()
    if now - _cache["ts"] > _TTL or not _cache["data"]:
        todas, fontes_ok = [], []
        for f in FONTES:
            try:
                parsed = _parse(_fetch(f["url"]), f)[:15]
                if parsed:
                    todas += parsed
                    fontes_ok.append(f["nome"])
            except Exception:
                continue
        todas.sort(key=lambda x: x["ts"], reverse=True)
        for n in todas:
            imp = _classificar(n["titulo"])
            if imp and imp.get("ticker_ref"):
                imp["validacao"] = _validar(imp["ticker_ref"], imp["dir_ref"], n["ts"])
            n["impacto"] = imp
        _cache.update(ts=now, data=todas, fontes=fontes_ok)
    data = _cache["data"]
    # Só ONTEM e HOJE: corta no início de ontem (horário local).
    corte = ((datetime.now().astimezone() - timedelta(days=1))
             .replace(hour=0, minute=0, second=0, microsecond=0)).timestamp()
    data = [n for n in data if n["ts"] >= corte]
    if categoria == "macro":
        data = [n for n in data if any(k in n["titulo"].lower() for k in MACRO_KW)]
    elif categoria and categoria != "tudo":
        data = [n for n in data if n["categoria"] == categoria]
    return {"noticias": data[:limite], "fontes_ativas": _cache.get("fontes", [])}


# --------------------------------------------------------------------------- #
# AGENDA ECONÔMICA (datas reais de 2026)                                       #
# --------------------------------------------------------------------------- #

# Datas oficiais (decisao sai no 2o dia da reuniao).
FOMC_2026 = ["2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
             "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09"]
COPOM_2026 = ["2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
              "2026-08-05", "2026-09-16", "2026-11-04", "2026-12-09"]


def _primeira_sexta(ano: int, mes: int) -> date:
    d = date(ano, mes, 1)
    return d + timedelta(days=(4 - d.weekday()) % 7)   # weekday: seg=0 ... sex=4


def get_agenda(limite: int = 12) -> list[dict]:
    hoje = date.today()
    ev = []

    for ds in FOMC_2026:
        ev.append({"evento": "Decisão de juros do Fed (FOMC)", "data": ds,
                   "hora": "≈15h (Brasília)", "pais": "🇺🇸 EUA", "impacto": 3, "aprox": False,
                   "explicacao": "O banco central dos EUA define os juros. Sacode dólar, bolsas e cripto no mundo todo.",
                   "afeta": "Se SOBE juros: ruim pra bolsa brasileira e cripto, dólar sobe. Se CORTA: alívio pra tudo que é risco."})
    for ds in COPOM_2026:
        ev.append({"evento": "Decisão de juros do Copom (Selic)", "data": ds,
                   "hora": "≈18h30 (Brasília)", "pais": "🇧🇷 Brasil", "impacto": 3, "aprox": False,
                   "explicacao": "O Banco Central do Brasil define a Selic. Mexe com a bolsa brasileira, o real e a renda fixa.",
                   "afeta": "Se SOBE a Selic: bom p/ bancos e renda fixa, ruim p/ varejo e construção. Se CORTA: o contrário."})

    for i in range(0, 7):
        m = (hoje.month - 1 + i) % 12 + 1
        y = hoje.year + (hoje.month - 1 + i) // 12
        d = _primeira_sexta(y, m)
        ev.append({"evento": "Payroll — emprego nos EUA (NFP)", "data": d.isoformat(),
                   "hora": "≈9h30 (Brasília)", "pais": "🇺🇸 EUA", "impacto": 3, "aprox": False,
                   "explicacao": "Relatório de empregos dos EUA. É o dado que mais move o mercado global no mês.",
                   "afeta": "Emprego MUITO forte → medo de juros altos nos EUA → costuma pressionar bolsas e cripto."})
        ev.append({"evento": "IPCA — inflação do Brasil", "data": date(y, m, 10).isoformat(),
                   "hora": "≈9h", "pais": "🇧🇷 Brasil", "impacto": 2, "aprox": True,
                   "explicacao": "A inflação oficial do Brasil. Influencia as decisões de juros (Selic).",
                   "afeta": "Inflação acima do esperado → pressão por Selic alta → tende a pesar na bolsa."})
        ev.append({"evento": "CPI — inflação dos EUA", "data": date(y, m, 12).isoformat(),
                   "hora": "≈9h30", "pais": "🇺🇸 EUA", "impacto": 3, "aprox": True,
                   "explicacao": "A inflação oficial dos EUA. Mexe muito com juros, dólar e bolsas.",
                   "afeta": "Inflação americana alta → Fed mais duro → ruim pra bolsa e cripto no mundo todo."})

    hoje_iso = hoje.isoformat()
    fut = [e for e in ev if e["data"] >= hoje_iso]   # só o que ainda vem (inclui hoje)
    for e in fut:
        e["hoje"] = e["data"] == hoje_iso
    fut.sort(key=lambda x: x["data"])
    return fut[:limite]


# --------------------------------------------------------------------------- #
# CADEIAS DE IMPACTO — "quem ganha e quem perde" quando algo grande acontece   #
# --------------------------------------------------------------------------- #
# Relações TÍPICAS/históricas do mercado (direcionais), NÃO previsão nem garantia.
# O mercado pode reagir diferente; serve pra entender a lógica de causa-efeito.

CENARIOS = [
    {"emoji": "😱", "gatilho": "Medo global / crise (pânico)", "impacto": 3,
     "exemplo": "Ex.: guerra, quebra de um banco grande, pânico nos mercados.",
     "sobe": "Proteção: dólar e ouro.",
     "cai": "Quase tudo que é risco: bolsas, cripto e ações menores.",
     "porque": "No susto, todo mundo corre pro que é seguro e vende o que é arriscado."},
    {"emoji": "📈", "gatilho": "Juros nos EUA sobem (Fed)", "impacto": 3,
     "exemplo": "Ex.: inflação americana alta força o Fed a apertar.",
     "sobe": "O dólar tende a subir.",
     "cai": "Bolsa brasileira, emergentes e cripto (Bitcoin) — dinheiro migra pra segurança dos EUA.",
     "porque": "Se os EUA pagam mais juro com menos risco, o investidor tira dinheiro do que é arriscado."},
    {"emoji": "🏦", "gatilho": "Juros no Brasil sobem (Selic)", "impacto": 3,
     "exemplo": "Ex.: o Copom aumenta a Selic pra conter a inflação.",
     "sobe": "Bancos (ITUB4, BBAS3, BBDC4) e a renda fixa (Tesouro, CDB) ficam mais atrativos.",
     "cai": "Varejo (MGLU3, LREN3) e construção — consumo a crédito encarece; ações de crescimento.",
     "porque": "Crédito caro freia o consumo; e renda fixa rendendo bem rouba dinheiro da bolsa."},
    {"emoji": "💵", "gatilho": "Dólar sobe forte", "impacto": 3,
     "exemplo": "Ex.: crise global, fuga pra segurança, ou juros dos EUA subindo.",
     "sobe": "Exportadoras/commodities: Vale (VALE3), Suzano (SUZB3), JBS (JBSS3) — recebem em dólar.",
     "cai": "Importadores, varejo e quem tem dívida em dólar (ex.: aéreas) — tudo fica mais caro.",
     "porque": "Quem vende lá fora ganha mais reais; quem compra lá fora ou deve em dólar perde."},
    {"emoji": "🛢️", "gatilho": "Petróleo dispara", "impacto": 2,
     "exemplo": "Ex.: tensão no Oriente Médio (Irã ameaça navios), ou a OPEP corta a produção.",
     "sobe": "Petrobras (PETR4), PRIO (PRIO3) e outras petroleiras.",
     "cai": "Companhias aéreas (Azul/AZUL4, Gol/GOLL4) e transportadoras — combustível é o maior custo delas.",
     "porque": "Petróleo caro = mais receita pra quem extrai e vende; mais custo pra quem queima."},
    {"emoji": "⛏️", "gatilho": "Minério de ferro sobe", "impacto": 2,
     "exemplo": "Ex.: a China estimula a economia e demanda mais aço.",
     "sobe": "Vale (VALE3) e siderúrgicas (CSN/CSNA3, Gerdau/GGBR4).",
     "cai": "—",
     "porque": "Minério é a principal receita da Vale; mais demanda da China = mais lucro."},
    {"emoji": "🌾", "gatilho": "Commodities agrícolas sobem (soja, boi)", "impacto": 2,
     "exemplo": "Ex.: quebra de safra mundial ou dólar alto.",
     "sobe": "Agro e frigoríficos exportadores (JBS/JBSS3, Marfrig/MRFG3, SLC/SLCE3).",
     "cai": "—",
     "porque": "O Brasil é gigante exportador agrícola; preço alto lá fora = mais receita aqui."},
]


def get_cenarios() -> list[dict]:
    return CENARIOS
