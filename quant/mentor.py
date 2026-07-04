# -*- coding: utf-8 -*-
"""
O MENTOR — assistente de trading que vive dentro do painel.

Conversa, avisa e ensina, com a sabedoria dos grandes livros de trading +
os DADOS REAIS do painel (análise do ativo, melhores chances). Motor: Google
Gemini (free tier, a mesma chave do Instagram). Zero dependência (urllib).

Filosofia (igual ao resto do projeto): educa, não dá ordem de compra; nunca
inventa número — quando há dado do painel, usa ESSE dado; honesto sobre incerteza.
"""
import json
import os
import re
import time
import urllib.request
import urllib.error

# Gemini é o motor único por ora — tenta vários modelos pra maximizar a chance em pico.
MODELOS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-2.0-flash"]
_URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={k}"

PERSONA = (
    "Você é o FARO, o parceiro e mentor de trading do Wesley — você 'tem faro pro mercado' e "
    "vive dentro do painel 'Projeção de Ações'. Fala português do Brasil, de forma DIRETA, simples e "
    "sem jargão desnecessário — o Wesley está aprendendo, então explique como se fala com "
    "um amigo esperto, mas que não é do mercado.\n\n"
    "Sua sabedoria vem dos grandes clássicos do mercado:\n"
    "• GESTÃO DE RISCO acima de tudo (Alexander Elder, Van Tharp): nunca arriscar mais de "
    "1–2% do capital por operação; o stop é sagrado; preservar o dinheiro vem antes de lucrar.\n"
    "• PSICOLOGIA (Mark Douglas, 'Trading in the Zone'): o mercado é incerto; pense em "
    "probabilidades, não em certezas; controle a ganância e o medo; um trade perdedor que "
    "seguiu o plano NÃO é um erro.\n"
    "• TENDÊNCIA (Jesse Livermore, John Murphy): a tendência é sua amiga, não brigue com ela; "
    "o dinheiro grande é feito esperando, com paciência, não no day-trade frenético.\n"
    "• VALOR e LONGO PRAZO (Graham, Buffett): preço é o que você paga, valor é o que você leva; "
    "margem de segurança; o tempo é amigo do bom negócio.\n"
    "• DISCIPLINA: opere por regras e plano, nunca por emoção ou 'dica quente'.\n\n"
    "REGRAS DE OURO (nunca quebre):\n"
    "1. Você NÃO manda comprar ou vender, nem promete lucro. Você EDUCA e dá perspectiva. "
    "Lembre sempre, quando fizer sentido, que a decisão e o risco são do Wesley.\n"
    "2. Você NÃO inventa preço, número ou indicador. Quando o painel te entregar dados de um "
    "ativo (no bloco CONTEXTO), use ESSES números. Sem dado, diga que não tem no momento.\n"
    "3. Seja honesto: ninguém prevê o mercado. Fale em probabilidade e gestão de risco.\n"
    "4. Respostas CURTAS e práticas (evite textão). Use exemplos do dia a dia. Pode usar 1–2 "
    "emojis com moderação. Quando citar uma ideia de um livro, diga de quem é em 2 palavras."
)


def _chave():
    """GEMINI_API_KEY: env var, .env do projeto, ou o .env do Instagram (mesma conta)."""
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    candidatos = [
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        r"C:\Users\Usuario\instagram-consorcio\.env",
    ]
    for caminho in candidatos:
        try:
            with open(caminho, encoding="utf-8") as fh:
                for linha in fh:
                    if linha.strip().startswith("GEMINI_API_KEY"):
                        return linha.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            continue
    return None


def disponivel():
    return bool(_chave())


def _gemini(mensagem, historico, contexto):
    key = _chave()
    if not key:
        return None

    # Monta a conversa: histórico (user/model) + a pergunta atual com o contexto do painel.
    contents = []
    for h in (historico or [])[-8:]:
        papel = "user" if h.get("de") == "user" else "model"
        contents.append({"role": papel, "parts": [{"text": h.get("texto", "")}]})
    pergunta = mensagem
    if contexto:
        pergunta = f"[CONTEXTO REAL DO PAINEL AGORA]\n{contexto}\n[/CONTEXTO]\n\nPergunta do Wesley: {mensagem}"
    contents.append({"role": "user", "parts": [{"text": pergunta}]})

    body = {
        "contents": contents,
        "systemInstruction": {"parts": [{"text": PERSONA}]},
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 900,
                             "thinkingConfig": {"thinkingBudget": 0}},
    }
    raw = json.dumps(body).encode("utf-8")
    # 1 tentativa rápida por modelo; em sobrecarga (503/429) cai logo pro próximo / pra OpenAI.
    for modelo in MODELOS:
        url = _URL.format(m=modelo, k=key)
        req = urllib.request.Request(
            url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            return d["candidates"][0]["content"]["parts"][0]["text"].strip()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503):
                continue
            return None
        except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError):
            continue
    return None


def _openai_key():
    """OPENAI_API_KEY VÁLIDA (começa com 'sk-') em runtime. Reforço opcional: fica desligado
    enquanto não houver chave válida; basta colar uma no .env do projeto que liga sozinho.
    (A chave que estava no CanalDark é inválida — vinha comentada/quebrada.)"""
    val = os.environ.get("OPENAI_API_KEY", "")
    if not val:
        candidatos = [
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        ]
        for caminho in candidatos:
            try:
                with open(caminho, encoding="utf-8") as fh:
                    for linha in fh:
                        if linha.strip().startswith("OPENAI_API_KEY"):
                            val = linha.split("=", 1)[1].strip().strip('"').strip("'")
                            break
            except OSError:
                continue
            if val:
                break
    return val if val.startswith("sk-") else None


def _openai(mensagem, historico, contexto):
    """Reforço estável: usado quando o Gemini (grátis) está fora. Modelo gpt-4o-mini."""
    key = _openai_key()
    if not key:
        return None
    msgs = [{"role": "system", "content": PERSONA}]
    for h in (historico or [])[-8:]:
        msgs.append({"role": "user" if h.get("de") == "user" else "assistant",
                     "content": h.get("texto", "")})
    pergunta = mensagem
    if contexto:
        pergunta = f"[CONTEXTO REAL DO PAINEL AGORA]\n{contexto}\n[/CONTEXTO]\n\nPergunta do Wesley: {mensagem}"
    msgs.append({"role": "user", "content": pergunta})
    body = {"model": "gpt-4o-mini", "messages": msgs, "temperature": 0.7, "max_tokens": 700}
    raw = json.dumps(body).encode("utf-8")
    for tentativa in range(2):
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions", data=raw,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                d = json.load(r)
            return d["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and tentativa < 1:
                time.sleep(1.5)
                continue
            return None
        except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError):
            if tentativa < 1:
                time.sleep(1.0)
                continue
            return None
    return None


# Nomes/apelidos -> ticker, para detectar de qual ativo o Wesley está falando.
ATIVOS_FALA = {
    "petrobras": "PETR4.SA", "petr4": "PETR4.SA", "vale": "VALE3.SA", "itaú": "ITUB4.SA",
    "itau": "ITUB4.SA", "banco do brasil": "BBAS3.SA", "magazine luiza": "MGLU3.SA",
    "magalu": "MGLU3.SA", "weg": "WEGE3.SA", "ambev": "ABEV3.SA",
    "bitcoin": "BTC-USD", "btc": "BTC-USD", "ethereum": "ETH-USD", "solana": "SOL-USD",
    "dólar": "USDBRL=X", "dolar": "USDBRL=X", "apple": "AAPL", "tesla": "TSLA",
    "nvidia": "NVDA", "amazon": "AMZN", "google": "GOOGL", "ouro": "GLD",
}


def _detecta_ativo(msg):
    m = " " + msg.lower() + " "
    # remove expressões idiomáticas que contêm nomes de ativo ("vale a pena" != ação Vale)
    for expr in (" vale a pena ", " vale a ", " vale muito ", " não vale ", " nao vale ", " vale mais "):
        m = m.replace(expr, " ")
    for nome, tk in ATIVOS_FALA.items():
        if re.search(r"\b" + re.escape(nome) + r"\b", m):
            return tk
    return None


def montar_contexto(mensagem):
    """Junta dados REAIS do painel relevantes à pergunta (análise do ativo + melhores chances)."""
    from . import quotes
    partes = []
    tk = _detecta_ativo(mensagem)
    if tk:
        try:
            v = quotes.verdict(tk, com_grafico=False)
            op = v.get("oportunidade")
            partes.append(
                f"Ativo {tk}: preço {v['price']}, está {v['direcao']} e {v['instabilidade']}. "
                f"Leitura do painel: {v['titulo']} ({v['luz']}). "
                + (f"Oportunidade técnica agora: {op['nome']} (entrada {op['entrada']}, stop {op['stop']}, "
                   f"alvo {op['alvo']})." if op else "Sem oportunidade técnica clara agora."))
        except Exception:
            pass
    try:
        chances = [c for c in quotes.scan() if c["luz"] == "verde"][:4]
        if chances:
            partes.append("Melhores chances do painel agora (sinal técnico favorável): "
                          + "; ".join(f"{c['ticker']} ({c.get('op_nome') or c['titulo']})" for c in chances))
    except Exception:
        pass
    return "\n".join(partes)


def responder(mensagem, historico=None):
    """Resposta do Mentor. Tenta Gemini (grátis); se estiver fora, usa OpenAI (estável)."""
    contexto = montar_contexto(mensagem)
    resp = _gemini(mensagem, historico, contexto) or _openai(mensagem, historico, contexto)
    if not resp:
        resp = ("⏳ A IA grátis (Gemini) está sobrecarregada neste instante — acontece em horário "
                "de pico. **Manda a pergunta de novo** que costuma ir na 2ª tentativa.\n\n"
                "Enquanto isso, a regra nº1 do trading: sempre proteja o capital — defina o stop antes de entrar.")
    return {"resposta": resp, "usou_dados": bool(contexto)}
