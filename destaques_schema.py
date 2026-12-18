"""Formato dos destaques (cartões). Usado pelo programa, que valida o que descarrega, e pelo robô, que
valida o que publica. Só biblioteca padrão, para correr igual no Windows e no GitHub Actions.

Um ficheiro de destaques é {"destaques": [cartão, ...]} (outros campos de topo são ignorados).
Um cartão só fica com os campos de CAMPOS; o link tem de ser https://www.linkedin.com/...
"""
from __future__ import annotations

import datetime as dt
import unicodedata

MARCAS = ("EURONETE", "LANKHORST ROPES", "LANKHORST OFFSHORE", "LANKHORST YARNS", "WIRECO")
ARTES = ("trança", "rede", "cabo", "torcida", "globo", "elos", "ondas", "vortice", "escudo", "tubos", "folha",
         "cerca", "estrela", "bobina")
MAX = {"titulo": 90, "texto": 260, "categoria": 30, "quando": 16, "url": 600}
CAMPOS = ("marca", "categoria", "titulo", "texto", "arte", "cor", "quando", "mostrar_de", "mostrar_ate", "url")
LINK = "https://www.linkedin.com/"
MIN_CARTOES = 3
MAX_CARTOES = 60
_PROIBIDOS_URL = set('"<>\\^`{|}')


class Invalido(ValueError):
    """O ficheiro ou o cartão não cumpre o formato."""


def _texto(v, campo: str, obrigatorio: bool = True) -> str:
    if v is None and not obrigatorio:
        return ""
    if not isinstance(v, str):
        raise Invalido(f"{campo}: não é texto")
    s = unicodedata.normalize("NFC", v).strip()
    if not s:
        if obrigatorio:
            raise Invalido(f"{campo}: vazio")
        return ""
    if len(s) > MAX[campo]:
        raise Invalido(f"{campo}: {len(s)} caracteres (máximo {MAX[campo]})")
    if any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in s):
        raise Invalido(f"{campo}: caracteres de controlo ou quebras de linha")
    return s


def _url(v) -> str:
    s = _texto(v, "url")
    if not s.startswith(LINK) or len(s) <= len(LINK):
        raise Invalido("url: tem de começar por " + LINK)
    if any(ch.isspace() or ch in _PROIBIDOS_URL or ord(ch) < 33 for ch in s):
        raise Invalido("url: caracteres não permitidos")
    return s


def _data(v, campo: str) -> str:
    if not isinstance(v, str):
        raise Invalido(f"{campo}: não é uma data AAAA-MM-DD")
    try:
        return dt.date.fromisoformat(v.strip()).isoformat()
    except ValueError:
        raise Invalido(f"{campo}: não é uma data AAAA-MM-DD") from None


def _cor(v) -> list[int]:
    if not isinstance(v, (list, tuple)) or len(v) != 3:
        raise Invalido("cor: têm de ser 3 números")
    if any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 255 for x in v):
        raise Invalido("cor: cada número entre 0 e 255")
    return [int(x) for x in v]


def validar_cartao(d) -> dict:
    """Devolve o cartão limpo (só campos conhecidos) ou levanta Invalido."""
    if not isinstance(d, dict):
        raise Invalido("cartão: não é um objecto")
    if d.get("marca") not in MARCAS:
        raise Invalido(f"marca desconhecida: {d.get('marca')!r}")
    if d.get("arte") not in ARTES:
        raise Invalido(f"arte desconhecida: {d.get('arte')!r}")
    limpo = {"marca": d["marca"], "categoria": _texto(d.get("categoria"), "categoria", obrigatorio=False),
             "titulo": _texto(d.get("titulo"), "titulo"), "texto": _texto(d.get("texto"), "texto"),
             "arte": d["arte"], "cor": _cor(d.get("cor")),
             "quando": _texto(d.get("quando"), "quando", obrigatorio=False), "url": _url(d.get("url"))}
    for campo in ("mostrar_de", "mostrar_ate"):
        if d.get(campo) not in (None, ""):
            limpo[campo] = _data(d[campo], campo)
    return {k: limpo[k] for k in CAMPOS if k in limpo and limpo[k] != ""}


def validar(obj, estrito: bool = False) -> list[dict]:
    """Lista de cartões válidos de um ficheiro de destaques.

    estrito=False (programa): deita fora os cartões maus e exige pelo menos MIN_CARTOES bons.
    estrito=True (robô, antes de publicar): um cartão mau invalida o ficheiro todo.
    """
    if not isinstance(obj, dict) or not isinstance(obj.get("destaques"), list):
        raise Invalido("ficheiro: falta a lista «destaques»")
    bons = []
    for i, d in enumerate(obj["destaques"]):
        try:
            bons.append(validar_cartao(d))
        except Invalido as e:
            if estrito:
                raise Invalido(f"cartão {i + 1}: {e}") from None
    if len(bons) < MIN_CARTOES:
        raise Invalido(f"só {len(bons)} cartões válidos (mínimo {MIN_CARTOES})")
    return bons[:MAX_CARTOES]
