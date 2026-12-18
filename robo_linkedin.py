"""Robô dos destaques: lê os posts das páginas LinkedIn do grupo pela API oficial e escreve destaques.json.

Corre no GitHub Actions (ver .github/workflows/destaques.yml), só com a biblioteca padrão do Python.
O programa Calendário Euronete descarrega o destaques.json publicado neste repositório: não precisa de chaves.

Regras (18-12-2026):
- o texto dos cartões é o texto original do post, cortado, nunca traduzido nem reescrito;
- feiras, conferências e dias comemorativos só aparecem enquanto são actuais (mostrar_ate);
- sem custos: API oficial do LinkedIn, sem serviços pagos; regras fixas em código.

Autorização (segredos do repositório, nunca no código):
- LINKEDIN_ACCESS_TOKEN, ou
- LINKEDIN_REFRESH_TOKEN + LINKEDIN_CLIENT_ID + LINKEDIN_CLIENT_SECRET (o robô pede um token de acesso novo
  em cada corrida).
Sem nenhum deles o robô publica só os cartões de curados.json e sai sem erro.

Saída: 0 = feito (com ou sem mudanças); 1 = falhou (o GitHub avisa o dono do repositório por email).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import destaques_schema

AQUI = Path(__file__).resolve().parent
API = "https://api.linkedin.com/rest"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
VERSAO_API = "202611"            # cabeçalho Linkedin-Version (AAAAMM); cada versão dura pelo menos um ano
POSTS_POR_PAGINA = 20
IDADE_MAX_DIAS = 150             # posts mais antigos do que isto não viram cartão
NOVOS_POR_MARCA = 4
NOVOS_TOTAL = 14
TOTAL_MAX = 40
EVENTO_SEM_DATA_DIAS = 14        # feira sem data legível no texto: mostra-se 14 dias desde a publicação
REFRESCAR_DIAS = 30              # sem mudanças, reescreve a data de 30 em 30 dias (mantém o agendamento vivo)
TITULO_MAX, TEXTO_MAX = 58, 150

MESES = {m: i for i, nomes in enumerate([
    ("january", "jan", "janeiro"), ("february", "feb", "fevereiro", "fev"), ("march", "mar", "março"),
    ("april", "apr", "abril", "abr"), ("may", "maio", "mai"), ("june", "jun", "junho"), ("july", "jul", "julho"),
    ("august", "aug", "agosto", "ago"), ("september", "sep", "sept", "setembro", "set"),
    ("october", "oct", "outubro", "out"), ("november", "nov", "novembro"), ("december", "dec", "dezembro", "dez"),
], 1) for m in nomes}
MES_ABREV = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# (categoria, arte, cor, palavras) — a primeira regra que acertar ganha; EVENTS e DIAS vêm primeiro
REGRAS = [
    ("EVENTS", "globo", [246, 188, 62], ("visit us", "meet us", "join us at", "see you at", "see you in", "our stand",
                                         "stand ", "booth", "exhibition", "trade fair", "trade show", "conference",
                                         " expo", "hall ")),
    ("COMMUNITY", "ondas", [64, 206, 136], ("world ", "international day", "awareness day")),
    ("AWARDS", "estrela", [246, 200, 70], ("award", "winner", "prize")),
    ("OFFSHORE WIND", "ondas", [90, 200, 240], ("offshore wind", "monopile", "wind farm")),
    ("SUBSEA", "vortice", [46, 190, 214], ("subsea", "fairing", "viv", "pipeline", "piggyback")),
    ("MOORING", "torcida", [90, 170, 240], ("mooring", "tug", "towing", "lng", "cruise", "vessel", "port ")),
    ("FISHING NETS", "rede", [46, 150, 214], ("fishing net", "netting", "trawl", "aquaculture", "purse seine", "nets")),
    ("WIRE ROPES", "cabo", [150, 168, 186], ("wire rope", "steel rope", "steel wire", "crane", "hoist")),
    ("FIBER ROPES", "trança", [43, 181, 160], ("12-strand", "braided", "fibre rope", "fiber rope", "hmpe", "dyneema",
                                               "rope")),
    ("HORTICULTURE", "folha", [120, 210, 110], ("twine", "horticult", "greenhouse", "crop", "baler", "bio")),
    ("YARNS", "bobina", [170, 186, 200], ("yarn", "tape", "extrusion", "polypropylene")),
    ("CUSTOMERS", "elos", [232, 110, 110], ("customer", "partnership", "partner", "anniversary", "years of")),
]
POR_MARCA = {
    "EURONETE": ("NEWS", "rede", [46, 150, 214]),
    "LANKHORST ROPES": ("NEWS", "torcida", [90, 170, 240]),
    "LANKHORST OFFSHORE": ("NEWS", "tubos", [170, 186, 200]),
    "LANKHORST YARNS": ("NEWS", "bobina", [246, 188, 62]),
    "WIRECO": ("WIRECO GROUP", "torcida", [163, 198, 68]),
}


class ErroApi(Exception):
    def __init__(self, estado: int, corpo: str):
        super().__init__(f"HTTP {estado}: {corpo[:300]}")
        self.estado, self.corpo = estado, corpo


# --------------------------------------------------------------------------- texto do post → texto limpo
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002190-\U000021FF\U00002B00-\U00002BFF"
                    "\U0001F1E6-\U0001F1FF\U0000FE00-\U0000FE0F\U0000200D\U000020E3\U000E0020-\U000E007F"
                    "\U000025A0-\U000025FF\U00002022\U00002023\U000023E9-\U000023FF]")


def limpar(comentario: str) -> list[str]:
    """Parágrafos do post em texto simples: sem o formato da API, sem emojis, sem links nem hashtags soltas."""
    t = comentario or ""
    t = re.sub(r"\{hashtag\|\\?#\|([^}]*)\}", r"#\1", t)                 # {hashtag|\#|Tag} → #Tag
    t = re.sub(r"@\[([^\]]*)\]\(urn:li:[^)]*\)", r"\1", t)               # @[Nome](urn:li:...) → Nome
    t = re.sub(r"\\([|{}@\[\]()<>#\\*_~])", r"\1", t)                    # \( → (
    t = "".join(unicodedata.normalize("NFKC", ch) if 0x1D400 <= ord(ch) <= 0x1D7FF else ch for ch in t)
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"https?://\S+", " ", t)
    paragrafos = []
    for linha in t.splitlines():
        linha = re.sub(r"(\s*#[\w-]+)+\s*$", "", linha)                  # hashtags no fim da linha
        linha = re.sub(r"#([\w-]+)", r"\1", linha)                       # hashtag no meio da frase: fica a palavra
        linha = re.sub(r"\s+", " ", linha).strip(" -–—·|")
        if len(linha) >= 3:
            paragrafos.append(linha)
    return paragrafos


def _frases(paragrafos: list[str]) -> list[str]:
    out = []
    for p in paragrafos:
        out += [f.strip() for f in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9\"“(])", p) if f.strip()]
    return out


def _cortar(s: str, maximo: int) -> str:
    if len(s) <= maximo:
        return s
    corte = s[:maximo - 1]
    if " " in corte[maximo // 2:]:
        corte = corte[:corte.rindex(" ")]
    return corte.rstrip(" ,;:-–—") + "…"


def titulo_e_texto(paragrafos: list[str]) -> tuple[str, str] | None:
    """Título = a primeira frase; texto = as frases seguintes que couberem. Sempre texto literal do post."""
    fr = _frases(paragrafos)
    if len(fr) < 2:
        return None
    titulo = _cortar(fr[0].rstrip(".:!"), TITULO_MAX)
    texto = fr[1]
    for f in fr[2:]:
        if len(texto) + 1 + len(f) > TEXTO_MAX:
            break
        texto = f"{texto} {f}"
    texto = _cortar(texto, TEXTO_MAX)
    if len(titulo) < 4 or len(texto) < 25:
        return None
    return titulo, texto


# --------------------------------------------------------------------------- datas de eventos no texto
_MES = "|".join(sorted(MESES, key=len, reverse=True))
_D = r"(\d{1,2})(?:st|nd|rd|th)?"
_PADROES = [
    re.compile(rf"\b{_D}\s*(?:-|–|—|to|until|a|e|and|&)\s*{_D}\s+(?:of\s+|de\s+)?({_MES})\b\.?,?\s*(\d{{4}})?", re.I),
    re.compile(rf"\b({_MES})\b\.?\s+{_D}\s*(?:-|–|—|to|until|and|&)\s*{_D},?\s*(\d{{4}})?", re.I),
    re.compile(rf"\b{_D}\s+(?:of\s+|de\s+)?({_MES})\b\.?,?\s*(\d{{4}})?", re.I),
    re.compile(rf"\b({_MES})\b\.?\s+{_D}\b,?\s*(\d{{4}})?", re.I),
]


def _data(ano, mes, dia, publicado: dt.date) -> dt.date | None:
    try:
        if ano:
            return dt.date(int(ano), mes, int(dia))
        d = dt.date(publicado.year, mes, int(dia))
        # sem ano no texto: é a próxima vez que esse dia acontece (um post de Dezembro sobre «14 March» é do ano seguinte)
        return d if d >= publicado - dt.timedelta(days=45) else dt.date(publicado.year + 1, mes, int(dia))
    except ValueError:
        return None


def ultimo_dia_do_evento(texto: str, publicado: dt.date) -> dt.date | None:
    """A última data de evento que o texto diz («19–21 May 2027» → 21-05-2027), ou None."""
    achadas = []
    for i, rx in enumerate(_PADROES):
        for m in rx.finditer(texto):
            g = m.groups()
            if i == 0:
                d = _data(g[3], MESES[g[2].lower()], g[1], publicado)
            elif i == 1:
                d = _data(g[3], MESES[g[0].lower()], g[2], publicado)
            elif i == 2:
                d = _data(g[2], MESES[g[1].lower()], g[0], publicado)
            else:
                d = _data(g[2], MESES[g[0].lower()], g[1], publicado)
            if d and abs((d - publicado).days) <= 400:
                achadas.append(d)
        if achadas:
            break                                  # os padrões estão do mais específico para o menos
    return max(achadas) if achadas else None


# --------------------------------------------------------------------------- post → cartão
def classificar(texto: str, marca: str) -> tuple[str, str, list[int]]:
    baixo = f" {texto.lower()} "
    for categoria, arte, cor, palavras in REGRAS:
        if any(p in baixo for p in palavras):
            return categoria, arte, cor
    return POR_MARCA[marca]


def cartao_de_post(post: dict, marca: str, hoje: dt.date) -> dict | None:
    """Um cartão a partir de um post da API, ou None se o post não servir (rascunho, partilha vazia, antigo…)."""
    if post.get("lifecycleState") != "PUBLISHED" or post.get("visibility", "PUBLIC") != "PUBLIC":
        return None
    ms = post.get("publishedAt") or post.get("createdAt")
    urn = str(post.get("id", ""))
    if not ms or not re.fullmatch(r"urn:li:(share|ugcPost):\d+", urn):
        return None
    publicado = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date()
    if (hoje - publicado).days > IDADE_MAX_DIAS:
        return None
    paragrafos = limpar(post.get("commentary", ""))
    tt = titulo_e_texto(paragrafos)
    if tt is None:
        return None
    inteiro = " ".join(paragrafos)
    categoria, arte, cor = classificar(inteiro, marca)
    cartao = {"marca": marca, "categoria": categoria, "titulo": tt[0], "texto": tt[1], "arte": arte, "cor": cor,
              "quando": f"{MES_ABREV[publicado.month - 1]} {publicado.year}",
              "url": f"https://www.linkedin.com/feed/update/{urn}", "_publicado": publicado.isoformat()}
    if categoria in ("EVENTS", "COMMUNITY"):
        fim = ultimo_dia_do_evento(inteiro, publicado)
        if categoria == "COMMUNITY" and fim is None:
            return {**cartao, "categoria": POR_MARCA[marca][0] if POR_MARCA[marca][0] != "NEWS" else "COMMUNITY"}
        cartao["mostrar_ate"] = (fim or publicado + dt.timedelta(days=EVENTO_SEM_DATA_DIAS)).isoformat()
    return cartao


def montar(curados: dict, novos: list[dict], hoje: dt.date) -> list[dict]:
    """Cartões novos (mais recentes primeiro, com tectos por marca) seguidos dos curados; nada fora de prazo."""
    ate = curados.get("posts_ate") or "1900-01-01"
    vistos, por_marca, lista = set(), {}, []

    def serve(c):
        return not c.get("mostrar_ate") or c["mostrar_ate"] >= hoje.isoformat()

    for c in sorted(novos, key=lambda c: c["_publicado"], reverse=True):
        if c["_publicado"] <= ate or not serve(c) or c["url"] in vistos or c["titulo"] in vistos:
            continue
        if por_marca.get(c["marca"], 0) >= NOVOS_POR_MARCA or len(lista) >= NOVOS_TOTAL:
            continue
        por_marca[c["marca"]] = por_marca.get(c["marca"], 0) + 1
        vistos |= {c["url"], c["titulo"]}
        lista.append({k: v for k, v in c.items() if not k.startswith("_")})
    for c in curados.get("destaques", []):
        if serve(c) and c.get("titulo") not in vistos:
            vistos.add(c.get("titulo"))
            lista.append(c)
    return lista[:TOTAL_MAX]


# --------------------------------------------------------------------------- API do LinkedIn
def _http(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ErroApi(e.code, e.read().decode("utf-8", "replace")) from None


def token_de_acesso(env=os.environ, http=_http) -> str | None:
    """O token a usar nesta corrida, ou None se o repositório ainda não tem segredos do LinkedIn."""
    refresh, cid, segredo = (env.get(k, "").strip() for k in
                             ("LINKEDIN_REFRESH_TOKEN", "LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"))
    if refresh and cid and segredo:
        corpo = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh,
                                        "client_id": cid, "client_secret": segredo}).encode()
        req = urllib.request.Request(TOKEN_URL, data=corpo,
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        return http(req)["access_token"]
    return env.get("LINKEDIN_ACCESS_TOKEN", "").strip() or None


def versoes(hoje: dt.date) -> list[str]:
    """A versão configurada e, se o LinkedIn já a tiver retirado, os meses mais recentes."""
    out, ano, mes = [VERSAO_API], hoje.year, hoje.month
    for _ in range(12):
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
        v = f"{ano}{mes:02d}"
        if v not in out:
            out.append(v)
    return out


def pedir(caminho: str, token: str, hoje: dt.date, http=_http, estado: dict | None = None) -> dict:
    """GET à API com os cabeçalhos pedidos pela documentação; troca de versão se a actual já não existir."""
    estado = estado if estado is not None else {}
    candidatas = ([estado["versao_api"]] if estado.get("versao_api") else []) + versoes(hoje)
    ultimo = None
    for v in dict.fromkeys(candidatas):
        req = urllib.request.Request(API + caminho, headers={
            "Authorization": f"Bearer {token}", "Linkedin-Version": v, "X-Restli-Protocol-Version": "2.0.0"})
        try:
            resposta = http(req)
            estado["versao_api"] = v
            return resposta
        except ErroApi as e:
            ultimo = e
            if e.estado == 426 or (e.estado == 400 and "version" in e.corpo.lower()):
                continue
            raise
    raise ultimo


def id_da_pagina(pagina: dict, token: str, hoje: dt.date, estado: dict, http=_http) -> int:
    if pagina.get("org_id"):
        return int(pagina["org_id"])
    ids = estado.setdefault("org_ids", {})
    if pagina["vanity"] not in ids:
        r = pedir("/organizations?q=vanityName&vanityName=" + urllib.parse.quote(pagina["vanity"]), token, hoje,
                  http, estado)
        ids[pagina["vanity"]] = int(r["elements"][0]["id"])
    return int(ids[pagina["vanity"]])


def posts_da_pagina(org_id: int, token: str, hoje: dt.date, estado: dict, http=_http) -> list[dict]:
    autor = urllib.parse.quote(f"urn:li:organization:{org_id}", safe="")
    r = pedir(f"/posts?author={autor}&q=author&count={POSTS_POR_PAGINA}&sortBy=CREATED", token, hoje, http, estado)
    return r.get("elements", [])


# --------------------------------------------------------------------------- corrida
def _ler(p: Path, omissao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return omissao


def correr(pasta: Path = AQUI, env=os.environ, http=_http, agora: dt.datetime | None = None) -> int:
    # corre no GitHub Actions, fora do workspace: não há clock_lib; a hora é sempre UTC com fuso explícito
    agora = agora or dt.datetime.now(dt.timezone.utc)
    hoje = agora.date()
    curados = _ler(pasta / "curados.json", {"destaques": []})
    paginas = _ler(pasta / "paginas.json", {"paginas": []})["paginas"]
    estado = _ler(pasta / "estado.json", {})
    antes = _ler(pasta / "destaques.json", {})
    novos, falhas = [], []
    try:
        token = token_de_acesso(env, http)
    except Exception as e:  # noqa: BLE001
        print(f"::error::Não consegui renovar o acesso ao LinkedIn ({type(e).__name__}). "
              "A autorização pode ter expirado: ver o README, passo «Renovar a autorização».")
        return 1
    if not token:
        print("Sem segredos do LinkedIn: publico só os cartões de curados.json.")
    else:
        for pg in paginas:
            try:
                oid = id_da_pagina(pg, token, hoje, estado, http)
                for post in posts_da_pagina(oid, token, hoje, estado, http):
                    c = cartao_de_post(post, pg["marca"], hoje)
                    if c:
                        novos.append(c)
            except ErroApi as e:
                falhas.append(f"{pg['vanity']}: HTTP {e.estado}")
                if e.estado == 401:
                    print("::error::O LinkedIn recusou a autorização (HTTP 401): o token expirou ou foi retirado. "
                          "Ver o README, passo «Renovar a autorização».")
                    return 1
            except Exception as e:  # noqa: BLE001
                falhas.append(f"{pg['vanity']}: {type(e).__name__}: {e}"[:160])
        if paginas and len(falhas) == len(paginas):
            print("::error::Nenhuma página respondeu: " + " | ".join(falhas))
            return 1
    cartoes = montar(curados, novos, hoje)
    try:
        cartoes = destaques_schema.validar({"destaques": cartoes}, estrito=True)
    except destaques_schema.Invalido as e:
        print(f"::error::O ficheiro montado não cumpre o formato ({e}); fica publicado o anterior.")
        return 1
    try:
        idade = (agora - dt.datetime.fromisoformat(antes.get("gerado_em", "").replace("Z", "+00:00"))).days
    except ValueError:
        idade = 10 ** 6
    if cartoes != antes.get("destaques") or idade >= REFRESCAR_DIAS:
        novo = {"versao": agora.strftime("%Y-%m-%d"), "gerado_em": agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "destaques": cartoes}
        (pasta / "destaques.json").write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"destaques.json escrito: {len(cartoes)} cartões ({sum(1 for c in cartoes if '/feed/update/' in c['url'])} "
              "vindos da API).")
    else:
        print(f"Sem mudanças: {len(cartoes)} cartões.")
    (pasta / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                       encoding="utf-8")
    expira = env.get("LINKEDIN_TOKEN_EXPIRA", "").strip()
    if expira:
        try:
            dias = (dt.date.fromisoformat(expira) - hoje).days
            if dias <= 10:
                print(f"::warning::A autorização do LinkedIn expira em {dias} dias ({expira}). "
                      "Ver o README, passo «Renovar a autorização».")
        except ValueError:
            print("::warning::LINKEDIN_TOKEN_EXPIRA não é uma data AAAA-MM-DD.")
    for f in falhas:
        print("::warning::Página sem resposta nesta corrida: " + f)
    return 0


if __name__ == "__main__":
    sys.exit(correr())
