"""
Correspondência de produtos entre lojas
=======================================

Decide se um produto de uma loja concorrente é o mesmo item da Odonto Master.

Cada nome vira uma ``ProductSignature`` com:
  - words     : palavras significativas e códigos (z350, mcx5, 17s…)
  - numbers   : números, medidas e quantidades em forma canônica
                (5, 1.2, 20ml, 1000ml para "1L", q100 para "c/ 100" e "Cx 100")
  - brand     : marca canônica (API da loja ou sufixo " - Marca")
  - modifiers : "com X" / "sem X" / "não X" (ex.: com pó × sem pó); sem
                modificador, a palavra presente no nome conta como "com"
  - sizes     : tamanho canônico (PP, P, M, G, GG; "Grande" → G)
  - is_kit    : kit, combo, "+", grátis, brinde, "10 caixas"…
  - kind      : tipo de produto (resina, lima, luva…), pelo léxico odontológico
  - facets    : atributos excludentes (látex × nitrilo, lima K × H, FG × CA)
  - variants  : versões de uma linha (Flow, Bulk Fill)

O conhecimento odontológico (sinônimos, tipos, atributos, linhas → marca)
fica em ``odontologia.py``.

``score()`` combina essas partes em uma nota de 0 a 1. A marca não entra na
nota: ela só indica se o item é comparável (``brand_match``) ou um similar
de outra marca.

Só usa a biblioteca padrão.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import Optional

import odontologia as odonto

# ---------------------------------------------------------------------------
# Parâmetros
# ---------------------------------------------------------------------------

EXACT_THRESHOLD = 0.85     # "exato"
PROBABLE_THRESHOLD = 0.65  # "provável"

# Peso do recall (palavras da Odonto Master encontradas) sobre a precisão
# (palavras extras no concorrente). beta > 1 favorece o recall.
_BETA_SQ = 1.5 ** 2

_STOPWORDS = frozenset(
    {
        "de", "da", "do", "das", "dos", "para", "pra", "e", "em", "a", "o",
        "as", "os", "um", "uma", "por", "ao", "aos", "na", "no", "nas", "nos",
        "se", "und", "un", "unid", "x", "tam", "tamanho", "cx", "cxs", "pct",
    }
)

# Tamanhos (luvas, aventais, toucas…) → forma canônica.
# Letras soltas só valem como tamanho; "extra/ex pequeno" e "extra grande"
# são tratados em parse_name.
_SIZES = {
    "pp": "pp", "ep": "pp", "xp": "pp", "xs": "pp",
    "p": "p", "pequeno": "p", "pequena": "p",
    "m": "m", "medio": "m", "media": "m",
    "g": "g", "grande": "g",
    "gg": "gg", "xg": "gg", "eg": "gg", "xl": "gg",
}
_SIZE_PREFIXES = {"extra", "ex"}

# Indicam venda de mais de uma unidade/item. "kit"/"combo" saem das palavras do
# nome; "duopack"/"tripack" continuam nelas (DuoPack ≠ Kit Intro).
_KIT_WORDS = frozenset({"kit", "kits", "combo", "duopack", "tripack", "multipack"})
_KIT_WORDS_KEPT = frozenset({"duopack", "tripack", "multipack"})

# Indicam pacote com produtos diferentes ("Resina + Discos", "… grátis")
_COMBO_WORDS = frozenset({"+", "gratis", "brinde", "acompanha"})

# Palavras que não identificam uma marca sozinhas ("Dental Cremer", "Odonto Brasil")
_GENERIC_BRAND_WORDS = frozenset(
    {"dental", "odonto", "brasil", "produtos", "industria", "medical", "lab"}
)

# Marca canônica → nomes alternativos (já normalizados: minúsculas, sem acento,
# pontos e hífens viram espaço). Amplie aqui quando surgirem novas grafias.
BRAND_ALIASES: dict[str, set[str]] = {
    "solventum": {"3m", "3m espe", "3m oral care", "3m do brasil"},
    "dentsply sirona": {"dentsply", "sirona", "dentsply maillefer", "maillefer"},
    "golgran": {"millennium", "millenium", "golgran millennium"},
    "hu friedy": {"hufriedy"},
    "kg sorensen": {"kg"},
    "ivoclar": {"ivoclar vivadent"},
    "supermax": {"super max"},
    "ss white": {"sswhite", "s s white"},
    "coltene": {"vigodent", "coltene vigodent", "vigodent coltene", "coltene whaledent"},
    "kulzer": {"heraeus kulzer", "heraeus"},
    "dfl": {"nova dfl"},
    "kerr": {"kavo kerr", "kerr dental"},
    "gc": {"gc america", "gc corporation"},
    "prevest denpro": {"prevest"},
    "ultradent": {"ultradent products"},
    "fgm": {"dentscare", "fgm produtos odontologicos"},
    "dabi atlante": {"dabi"},
}

# Sinônimos aplicados em normalize() (depois de remover acentos)
_SYNONYMS = (
    (re.compile(r"\bpowder\s+free\b"), "sem po"),
    (re.compile(r"\btalco\b"), "po"),
    (re.compile(r"\bnitril(?:ica|ico|icas|icos|a|o)\b"), "nitrilo"),
    (re.compile(r"\bs\s*/\s*(?=[a-z])"), " sem "),
    (re.compile(r"\bc\s*/\s*(?=[a-z])"), " com "),
)

# Sinônimos só do nome do produto (parse_name), depois de normalize(): marcas
# ("SS White") e termos de busca ficam como estão
_NAME_SYNONYMS = (
    (re.compile(r"\b(?:cordless|wireless)\b"), "sem fio"),
    # Cores: inglês → português, sem gênero/plural ("Black" = "Preto" = "Preta")
    (re.compile(r"\b(?:black|pret[ao]s?)\b"), "preto"),
    (re.compile(r"\b(?:white|branc[ao]s?)\b"), "branco"),
    (re.compile(r"\b(?:blue|azuis)\b"), "azul"),
    (re.compile(r"\b(?:pink|rosas)\b"), "rosa"),
    (re.compile(r"\b(?:red|vermelh[ao]s?)\b"), "vermelho"),
    (re.compile(r"\b(?:green|verdes)\b"), "verde"),
    (re.compile(r"\b(?:yellow|amarel[ao]s?)\b"), "amarelo"),
    (re.compile(r"\b(?:purple|rox[ao]s?)\b"), "roxo"),
    (re.compile(r"\b(?:gr[ae]y|cinzas)\b"), "cinza"),
    (re.compile(r"\b(?:orange|laranjas)\b"), "laranja"),
)

# Palavras que negam a seguinte: "sem pó", "não estéril"
_NEGATIONS = frozenset({"sem", "nao"})

_ALIAS_TO_CANON: dict[str, str] = {}
for _canon, _aliases in BRAND_ALIASES.items():
    _ALIAS_TO_CANON[_canon] = _canon
    for _alias in _aliases:
        _ALIAS_TO_CANON[_alias] = _canon

_DASHES = str.maketrans({"–": "-", "—": "-", "‐": "-", "‑": "-"})

_DOUBLED_RE = re.compile(r"(.)\1+")
# Separador de milhar: "1:100.000", "1.000 unidades"
_THOUSANDS_RE = re.compile(r"(?<![\d.,])([1-9]\d{0,2})((?:\.\d{3})+)(?!\d|[.,]\d)")
# Quantidade de itens no nome: "100un", "50 tubetes", "c/ 20 cápsulas"
_NAME_QTY_RE = re.compile(
    r"\b(\d+)\s*(?:un|und|unid|unidades?|pcs|pecas|tubetes?|carpules?|ampolas?"
    r"|envelopes?|capsulas?|rolos?|saches?)\b"
)
_NUMBER_RE = re.compile(r"^(\d+(?:\.\d+)?)(ml|mg|g|kg|l|mm|cm|m)?$")
_QTY_RE = re.compile(r"^q(\d+)$")
# "10 caixas" é kit; "3% Cx 50" não (o número seguinte é a quantidade da caixa)
_BOX_RE = re.compile(r"\b\d+\s*(?:caixas|caixa|cx|cxs|pacotes|frascos)\b(?!\s+q?\d)")
# "Cx 100", "Caixa com 100", "Pacote c/ 50" → quantidade (q100), exceto medidas
_PACK_QTY_RE = re.compile(
    r"\b(cx|cxs|caixa|pct|pacote|embalagem|frasco)\s+(?:com\s+)?(\d+)\b"
    r"(?!\.\d|\s*(?:ml|mg|g|kg|l|mm|cm|m)\b)"
)


# ---------------------------------------------------------------------------
# Normalização
# ---------------------------------------------------------------------------


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def normalize(text: str) -> str:
    """
    Normaliza um nome de produto para comparação.

    - minúsculas, sem acentos, sem ™ ® ©
    - "Nº 5", "N°5", "n.5" → "5"
    - "1,2" → "1.2";  "20 ml" → "20ml"
    - "1.000" → "1000" (milhar); "0,3x21mm" → "0.3 x 21mm"
    - "c/ 100", "100un", "1 UN", "Cx 100", "50 tubetes" → "q100" / "q1" / "q50"
    - "c/ pó" → "com po", "s/ pó" e "powder free" → "sem po", "talco" → "po",
      "nitrílica" → "nitrilo"
    - "V-File" / "V FILE" → "vfile"; "V+File" → "vplusfile"; "C+" → "cplus"
    - "+" vira token próprio; demais símbolos viram espaço
    """
    t = (text or "").translate(_DASHES).lower()
    t = re.sub(r"[™®©]", " ", t)
    # Antes de remover acentos: em NFKD o "º" vira "o".
    t = re.sub(r"\bn\s*[º°o]?\s*\.?\s*(?=\d)", " ", t)
    t = re.sub(r"[º°ª]", " ", t)
    t = _strip_accents(t)
    for pattern, repl in _SYNONYMS:
        t = pattern.sub(repl, t)
    t = _THOUSANDS_RE.sub(lambda m: m.group(1) + m.group(2).replace(".", ""), t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"(\d)\s*x\s*(?=\d)", r"\1 x ", t)
    t = _NAME_QTY_RE.sub(r" q\1 ", t)
    t = re.sub(r"\bc\s*/\s*(\d+)", r" q\1 ", t)
    t = _PACK_QTY_RE.sub(r"\1 q\2", t)
    t = re.sub(r"(\d(?:\.\d+)?)\s+(ml|mg|g|kg|l|mm|cm|m)\b", r"\1\2", t)
    # "+" colado a uma letra solta é parte do nome, não combo: "V+File",
    # "W+ File" → "vplus…", "C+" → "cplus"
    t = re.sub(r"\b([a-z])\+(?=\s*files?\b|\s|$)", r"\1plus", t)
    t = t.replace("+", " + ")
    t = re.sub(r"[^a-z0-9.+]+", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    # Linha com letra solta + "File": "V-File" = "V FILE" = "vfile" (a letra
    # sozinha seria descartada e V-File, W-File e K-File ficariam iguais)
    t = re.sub(r"\b([a-z](?:plus)?) ?(files?)\b", r"\1file", t)
    return re.sub(r"\s+", " ", t).strip()


def canonical_brand(raw: str) -> str:
    """Normaliza a marca e resolve aliases (ex.: '3M ESPE' → 'solventum')."""
    n = normalize(raw)
    if not n:
        return ""
    return _ALIAS_TO_CANON.get(n, n)


def _brand_words(brand_key: str) -> set[str]:
    """Todas as palavras que identificam a marca (canônica + aliases)."""
    if not brand_key:
        return set()
    words = set(brand_key.split())
    for alias in BRAND_ALIASES.get(brand_key, ()):
        words.update(alias.split())
    return words


def _brand_keys(raw: str) -> set[str]:
    """
    Chaves de comparação de uma marca: a forma canônica completa, aliases
    reconhecidos em qualquer trecho de 1–2 palavras e a primeira palavra
    (ex.: '3M Solventum' → {'3m solventum', 'solventum', '3m'}).
    """
    n = normalize(raw)
    if not n:
        return set()
    tokens = n.split()
    keys = {_ALIAS_TO_CANON.get(n, n)}
    for size in (1, 2):
        for i in range(len(tokens) - size + 1):
            window = " ".join(tokens[i:i + size])
            if window in _ALIAS_TO_CANON:
                keys.add(_ALIAS_TO_CANON[window])
    first = tokens[0]
    if len(first) >= 3 and first not in _GENERIC_BRAND_WORDS:
        keys.add(_ALIAS_TO_CANON.get(first, first))
    return keys


def split_brand_suffix(name: str) -> tuple[str, str]:
    """
    Separa o padrão 'Produto - Marca' usado por quase todas as lojas.
    Retorna (nome_sem_marca, marca). A marca fica vazia se o sufixo não
    parecer uma marca (mais de 3 palavras, ou números — salvo marcas
    conhecidas como "3M").
    """
    name = (name or "").translate(_DASHES).strip()
    # Hífen com espaço em pelo menos um lado ("A - B", "A- B"); "Sof-Lex" não conta
    seps = list(re.finditer(r"\s+-\s*|\s*-\s+", name))
    if seps:
        sep = seps[-1]
        head, tail = name[: sep.start()], name[sep.end():].strip()
        if (
            tail
            and len(tail.split()) <= 3
            and (not re.search(r"\d", tail) or normalize(tail) in _ALIAS_TO_CANON)
        ):
            return head.strip(), tail
    return name, ""


def append_variation(name: str, labels: list[str]) -> str:
    """
    Acrescenta a variação (tamanho, numeração, cor…) ao nome, antes do
    sufixo " - Marca": ('Luva Látex - Medix', ['P']) → 'Luva Látex P - Medix'.
    Partes do rótulo ("Nº 47 - Azul" → "Nº 47", "Azul") cujas palavras já
    estão no nome são ignoradas.
    """
    base, brand = split_brand_suffix(name)
    present = set(normalize(base).split())
    extra: list[str] = []
    for label in labels:
        for part in re.split(r"\s+-\s+", (label or "").translate(_DASHES)):
            part = part.strip()
            tokens = set(normalize(part).split())
            if tokens and not tokens <= present:
                extra.append(part)
                present |= tokens
    if not extra:
        return name
    base = f"{base.strip()} {' '.join(extra)}"
    return f"{base} - {brand}" if brand else base


def normalize_gtin(code: Optional[str]) -> str:
    """
    EAN/GTIN normalizado (só dígitos, sem zeros à esquerda) ou "" se o código
    for inválido — as lojas usam "0", "SEM GTIN" ou códigos internos.
    """
    digits = re.sub(r"\D", "", str(code or ""))
    if len(digits) not in (8, 12, 13, 14):
        return ""
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    if (10 - total % 10) % 10 != check:
        return ""
    return digits.lstrip("0")


def _fmt_number(value: float) -> str:
    return ("%.4f" % value).rstrip("0").rstrip(".")


def _canonical_measure(tok: str) -> str:
    """
    Número ou medida em forma canônica, ou "" se o token não for medida:
    "05" → "5", "1l" → "1000ml", "1kg" → "1000g", "1.0ml" → "1ml".

    "l" e "m" colados também são letras de código: só valem como litro até
    5 L ("18L" é o fórceps esquerdo) e como metro a partir de 5 m ("3M").
    """
    m = _NUMBER_RE.match(tok)
    if not m:
        return ""
    value, unit = float(m.group(1)), m.group(2) or ""
    if unit == "l":
        if value > 5 and value.is_integer():
            return ""
        return f"{_fmt_number(value * 1000)}ml"
    if unit == "m" and value < 5:
        return ""
    if unit == "kg":
        return f"{_fmt_number(value * 1000)}g"
    return f"{_fmt_number(value)}{unit}"


# ---------------------------------------------------------------------------
# Assinatura do produto
# ---------------------------------------------------------------------------


@dataclass
class ProductSignature:
    words: list[str]
    numbers: set[str]
    brand: str
    brand_keys: set[str] = field(default_factory=set)
    modifiers: dict[str, bool] = field(default_factory=dict)
    sizes: set[str] = field(default_factory=set)
    is_kit: bool = False
    is_combo: bool = False
    # Acessório de outro produto: 1ª palavra depois de "para" ("Baterias para
    # Fotopolimerizador Valo" → "fotopolimerizador") e o tipo dela
    accessory_of: str = ""
    accessory_kind: str = ""
    # Tipo de produto ("resina", "lima"…; "" = não identificado)
    kind: str = ""
    # Atributos excludentes: faceta → valores ({"material da luva": {"latex"}})
    facets: dict[str, set[str]] = field(default_factory=dict)
    # Versões da linha presentes no nome ({"flow"})
    variants: set[str] = field(default_factory=set)
    # Palavras de atributo citadas na descrição, por faceta ({"liga":
    # {"niti"}} para "Com núcleo em NiTi"): só confirmam palavras que faltam
    # no nome, nunca criam conflito
    described: dict[str, set[str]] = field(default_factory=dict)


def parse_name(name: str, brand: Optional[str] = None) -> ProductSignature:
    """
    Gera a assinatura de comparação de um nome de produto.

    ``brand`` é a marca informada pela API da loja. Ela e o sufixo
    " - Marca" do nome contam para a comparação de marca, porque algumas
    APIs trazem a linha do produto no campo de marca (ex.: Dental Shop
    com brand="Z350 XT"). As palavras de marca só são removidas do nome
    quando a fonte é confiável: o sufixo, ou a API quando não há sufixo
    ou quando ela concorda com o sufixo.
    """
    base, suffix_brand = split_brand_suffix(name)
    suffix_key = canonical_brand(suffix_brand)
    api_key = canonical_brand(brand or "")

    brand_keys = _brand_keys(suffix_brand) | _brand_keys(brand or "")
    brand_key = suffix_key or api_key

    brand_words = _brand_words(suffix_key)
    if api_key and (not suffix_key or _brand_keys(brand or "") & _brand_keys(suffix_brand)):
        brand_words |= _brand_words(api_key)

    normalized = normalize(base)
    for pattern, repl in _NAME_SYNONYMS:
        normalized = pattern.sub(repl, normalized)
    # Vocabulário odontológico: nomes alternativos → forma canônica e regras
    # que dependem do tipo de produto (calibre de agulha, série de limas…)
    normalized = odonto.aplicar_termos(normalized)
    kind = odonto.detectar_tipo(normalized.split())
    normalized = odonto.aplicar_contexto(kind, normalized)
    tokens = normalized.split()

    # Linha comercial → marca ("Filtek Z350" → Solventum) e atributos
    # implícitos ("Septanest" → articaína)
    line_brands, line_facets = odonto.detectar_linhas(normalized)
    brand_keys |= line_brands
    if not kind and "sal anestesico" in line_facets:
        kind = "anestesico"

    is_kit = any(t in _KIT_WORDS for t in tokens) or bool(_BOX_RE.search(normalized))
    is_combo = any(t in _COMBO_WORDS for t in tokens)

    modifiers: dict[str, bool] = {}
    for i, tok in enumerate(tokens):
        if tok == "com" or tok in _NEGATIONS:
            nxt = next(
                (t for t in tokens[i + 1:] if t not in _STOPWORDS), None
            )
            if nxt and nxt != "com" and nxt not in _NEGATIONS and nxt != "+":
                modifiers[nxt] = tok == "com"

    facets = odonto.detectar_facetas(tokens, (k for k, v in modifiers.items() if not v))
    for facet, value in line_facets.items():
        facets.setdefault(facet, set()).add(value)
    # Epinefrina, felipressina… = anestésico com vasoconstritor
    if "vasoconstritor" in facets:
        modifiers.setdefault("vasoconstritor", True)
    variants = {t for t in tokens if t in odonto.VARIANTES}

    accessory_of = accessory_kind = ""
    if "para" in tokens[1:]:
        after = tokens[tokens.index("para", 1) + 1:]
        accessory_of = next((t for t in after if t not in _STOPWORDS), "")
        accessory_kind = odonto.detectar_tipo(after)

    words: list[str] = []
    numbers: set[str] = set()
    sizes: set[str] = set()
    skip_next = False
    for i, tok in enumerate(tokens):
        if skip_next:
            skip_next = False
            continue
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if tok in _SIZE_PREFIXES and _SIZES.get(nxt) in ("p", "g"):
            sizes.add(_SIZES[nxt] * 2)  # extra pequeno → pp, extra grande → gg
            skip_next = True
            continue
        if tok in _SIZES:
            sizes.add(_SIZES[tok])
            continue
        if tok in _STOPWORDS or tok == "com" or tok in _NEGATIONS or tok in _COMBO_WORDS:
            continue
        if tok in _KIT_WORDS and tok not in _KIT_WORDS_KEPT:
            continue
        if tok in brand_words:
            continue
        qty = _QTY_RE.match(tok)
        if qty:
            if qty.group(1) != "1":
                numbers.add(tok)
            continue
        # Especificações do tipo: calibre de agulha ("30G" não é 30 gramas;
        # 0,3 mm = 30G), numeração de lima, proporção do vasoconstritor
        spec = odonto.especificacao_do_tipo(kind, tok)
        if spec:
            numbers.add(spec)
            continue
        measure = _canonical_measure(tok)
        if measure:
            numbers.add(measure)
            continue
        # "18L", "3M" etc. caem aqui e viram código (palavra com dígito)
        if len(tok) < 2:
            continue
        if tok not in words:
            words.append(tok)

    return ProductSignature(
        words=words,
        numbers=numbers,
        brand=brand_key,
        brand_keys=brand_keys,
        modifiers=modifiers,
        sizes=sizes,
        is_kit=is_kit,
        is_combo=is_combo,
        accessory_of=accessory_of,
        accessory_kind=accessory_kind,
        kind=kind,
        facets=facets,
        variants=variants,
    )


# ---------------------------------------------------------------------------
# Pontuação
# ---------------------------------------------------------------------------


@dataclass
class MatchScore:
    value: float
    brand_match: Optional[bool]
    reasons: list[str] = field(default_factory=list)
    # Diferença que indica outro produto (com × sem, tamanho, modelo, medidas)
    conflict: bool = False
    # Fração das palavras da Odonto Master encontradas no concorrente
    coverage: float = 0.0

    @property
    def level(self) -> str:
        return match_level(self.value)


def match_level(value: float) -> str:
    if value >= EXACT_THRESHOLD:
        return "exato"
    if value >= PROBABLE_THRESHOLD:
        return "provavel"
    return "similar"


def _word_eq(a: str, b: str) -> bool:
    if a == b:
        return True
    # Códigos com dígitos (z350, mcx5) só casam exatamente
    if any(ch.isdigit() for ch in a + b):
        return False
    if a.rstrip("s") == b.rstrip("s"):
        return True
    # Letra dobrada por engano: "Radii-Call" × "Radii Cal"
    if min(len(a), len(b)) >= 3 and _DOUBLED_RE.sub(r"\1", a) == _DOUBLED_RE.sub(r"\1", b):
        return True
    return min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.88


def with_description(sig: ProductSignature, text: str) -> ProductSignature:
    """
    Assinatura com os atributos citados na descrição ("A Lima V-File… Com
    núcleo em NiTi" → liga: niti). Servem para confirmar um atributo do outro
    produto que o nome não traz.
    """
    if not text:
        return sig
    described = odonto.palavras_de_atributo(normalize(text))
    return replace(sig, described=described) if described else sig


def _described(sig: ProductSignature, word: str) -> bool:
    """
    A descrição de ``sig`` cita esta palavra de atributo e nenhuma outra do
    mesmo atributo ("NiTi" sem "aço"; "Flexofile" não confirma "K-File").
    """
    return any(
        sig.described.get(facet) == {word} for facet, _ in odonto.facetas_da_palavra(word)
    )


def with_category(sig: ProductSignature, category: str) -> ProductSignature:
    """
    Assinatura com o tipo de produto tirado da categoria da loja ("Resinas
    Compostas" → resina) quando o nome não o indica ("Filtek Z350 XT A2").
    Acessórios ("… para …") ficam como estão: a categoria costuma ser a do
    produto principal.
    """
    if sig.kind or sig.accessory_of or not category:
        return sig
    kind = odonto.detectar_tipo(odonto.aplicar_termos(normalize(category)).split())
    return replace(sig, kind=kind) if kind else sig


def same_kind(ref: ProductSignature, cand: ProductSignature) -> bool:
    """
    Mesmo tipo de produto: o tipo do léxico odontológico ("Boticão" =
    "Fórceps") ou, sem ele, a primeira palavra do nome
    ("Fotopolimerizador Radii Cal" × "Fotopolimerizador Radii Xpert"), o que
    descarta acessórios ("Protetor de Luz para Fotopolimerizador Radii").
    """
    if ref.kind and cand.kind:
        return ref.kind == cand.kind
    return bool(ref.words and cand.words) and _word_eq(ref.words[0], cand.words[0])


def _accessory_for(acc: ProductSignature, prod: ProductSignature) -> bool:
    """``acc`` é um acessório para o tipo de produto de ``prod``."""
    if not (acc.accessory_of and acc.words and prod.words) or same_kind(acc, prod):
        return False
    if acc.accessory_kind and prod.kind:
        return acc.accessory_kind == prod.kind
    return _word_eq(acc.accessory_of, prod.words[0])


def score(ref: ProductSignature, cand: ProductSignature) -> MatchScore:
    """
    Nota de 0 a 1 indicando o quanto ``cand`` é o mesmo produto que ``ref``.
    """
    reasons: list[str] = []
    conflict = False

    brand_match: Optional[bool] = None
    if ref.brand_keys and cand.brand_keys:
        # A marca citada no nome também vale: distribuidoras vendem o produto
        # do fabricante com a própria marca ("Limas V-File TDK - Eurodonto")
        brand_match = bool(
            ref.brand_keys & cand.brand_keys
            or ref.brand_keys & set(cand.words)
            or cand.brand_keys & set(ref.words)
        )
        if not brand_match:
            reasons.append("marca diferente")

    if not ref.words or not cand.words:
        return MatchScore(0.0, brand_match, reasons)

    # A marca da Odonto Master no nome do concorrente não é palavra a mais
    brand_in_name = ref.brand_keys | cand.brand_keys

    # ── Palavras: F-score com peso maior no recall ──────────────────────
    used = [False] * len(cand.words)
    found = [False] * len(ref.words)
    for i, rw in enumerate(ref.words):
        for j, cw in enumerate(cand.words):
            if not used[j] and _word_eq(rw, cw):
                used[j] = found[i] = True
                break
    matched = sum(found)

    if matched == 0:
        return MatchScore(0.0, brand_match, reasons)

    # Palavras sem par: descritivos ("Led", "Odontológico") não contam e
    # atributos ("Látex", "Curta") contam meio ponto (odontologia.peso_palavra)
    ref_missing = [
        w for w, ok in zip(ref.words, found)
        if not ok and odonto.peso_palavra(w) and w not in brand_in_name
    ]
    cand_extra = [
        w for w, ok in zip(cand.words, used)
        if not ok and odonto.peso_palavra(w) and w not in brand_in_name
    ]
    # Atributo que falta no nome, mas a descrição do outro lado confirma
    # ("Lima V-File Niti" × "Lima V-File (C/6)", descrição "núcleo em NiTi")
    confirmed = [w for w in ref_missing if _described(cand, w)]
    confirmed += [w for w in cand_extra if _described(ref, w)]
    ref_missing = [w for w in ref_missing if w not in confirmed]
    cand_extra = [w for w in cand_extra if w not in confirmed]
    hits = matched + len(confirmed)
    ref_total = hits + sum(odonto.peso_palavra(w) for w in ref_missing)
    cand_total = hits + sum(odonto.peso_palavra(w) for w in cand_extra)
    recall = hits / ref_total
    precision = hits / cand_total
    value = (1 + _BETA_SQ) * precision * recall / (_BETA_SQ * precision + recall)
    if cand_extra:
        reasons.append(f"{len(cand_extra)} palavra(s) a mais")
    if ref_missing:
        reasons.append(f"{len(ref_missing)} palavra(s) ausente(s)")
    if confirmed:
        reasons.append(f"{', '.join(sorted(set(confirmed)))} confirmado(s) pela descrição")

    # ── Tipo de produto (disco × tira, resina × adesivo) ────────────────
    if ref.kind and cand.kind and ref.kind != cand.kind:
        value *= 0.3
        conflict = True
        reasons.append(f"tipo diferente ({ref.kind} × {cand.kind})")

    # ── Códigos de modelo (z350 × z250, mcx5 × mcxl) ────────────────────
    ref_codes = {w for w in ref.words if any(ch.isdigit() for ch in w)}
    cand_codes = {w for w in cand.words if any(ch.isdigit() for ch in w)}
    if ref_codes - cand_codes and cand_codes - ref_codes:
        value *= 0.4
        conflict = True
        reasons.append("código/modelo diferente")

    # ── Números e medidas ───────────────────────────────────────────────
    # Quantidades (c/ 6, Cx 100) ficam à parte: "C/6 Unidades" não é uma
    # medida diferente de "Nº25 25mm"
    ref_numbers, cand_numbers = _align_quantities(ref.numbers, cand.numbers)
    ref_qty = {n for n in ref_numbers if _QTY_RE.match(n)}
    cand_qty = {n for n in cand_numbers if _QTY_RE.match(n)}
    ref_numbers -= ref_qty
    cand_numbers -= cand_qty
    if ref_numbers and cand_numbers:
        if ref_numbers != cand_numbers:
            if ref_numbers < cand_numbers:
                # Todos os números da Odonto Master e mais algum ("1ª Série")
                value *= 0.9
                reasons.append("medida/número extra")
            elif cand_numbers < ref_numbers:
                # Sem parte dos números: pode ser outra versão ("Lidostesim AD
                # 2%" é a 1:100.000, não a 1:50.000)
                value *= 0.7
                reasons.append("sem parte da medida/número do produto")
            elif ref_numbers & cand_numbers:
                # Divergência dos dois lados: outro produto ("1:50.000" ×
                # "1:100.000", Nº25 × Nº15)
                value *= 0.7
                conflict = True
                reasons.append("medidas/números parcialmente diferentes")
            else:
                value *= 0.4
                conflict = True
                reasons.append("medidas/números diferentes")
    elif ref_numbers:
        value *= 0.85
        reasons.append("sem a medida/número do produto")
    elif cand_numbers:
        value *= 0.9
        reasons.append("medida/número extra")

    # ── Quantidade (c/ 6 × c/ 3) ────────────────────────────────────────
    if ref_qty and cand_qty:
        if not ref_qty & cand_qty:
            value *= 0.4
            conflict = True
            reasons.append(f"quantidade {_fmt_qty(cand_qty)} × {_fmt_qty(ref_qty)}")
    elif ref_qty or cand_qty:
        value *= 0.9
        side = "na Odonto Master" if ref_qty else "no concorrente"
        reasons.append(f"quantidade só {side}")

    # ── Especificações odontológicas (lima Nº25 × série 15-40, agulha 30G ×
    # 27G, vasoconstritor 1:50.000 × 1:100.000): diferentes = outro produto
    for label in odonto.ESPECIFICACOES.values():
        r_spec = {n for n in ref.numbers if odonto.especificacao(n) == label}
        c_spec = {n for n in cand.numbers if odonto.especificacao(n) == label}
        if r_spec and c_spec and not r_spec & c_spec:
            value *= 0.4
            conflict = True
            reasons.append(f"{label} {_fmt_specs(r_spec)} × {_fmt_specs(c_spec)}")

    # ── "com X" × "sem X" ───────────────────────────────────────────────
    # Sem modificador, a palavra presente no nome conta como "com":
    # "Luva Látex Pó" × "Luva Látex Sem Pó", "Estéril" × "Não Estéril".
    def _has(sig: ProductSignature, key: str) -> Optional[bool]:
        if key in sig.modifiers:
            return sig.modifiers[key]
        return True if key in sig.words else None

    for key in set(ref.modifiers) | set(cand.modifiers):
        r_has, c_has = _has(ref, key), _has(cand, key)
        if r_has is not None and c_has is not None and r_has != c_has:
            value *= 0.3
            conflict = True
            reasons.append(f"{'com' if r_has else 'sem'} × {'com' if c_has else 'sem'} {key}")

    # ── Atributos excludentes (látex × nitrilo, lima K × H, FG × CA…) ───
    for facet in sorted(set(ref.facets) & set(cand.facets)):
        if not ref.facets[facet] & cand.facets[facet]:
            value *= 0.3
            conflict = True
            reasons.append(
                f"{'/'.join(sorted(ref.facets[facet]))} × {'/'.join(sorted(cand.facets[facet]))}"
            )

    # ── Versão da linha (Flow, Bulk Fill) de um lado só ─────────────────
    for variant in sorted(ref.variants ^ cand.variants):
        value *= 0.5
        conflict = True
        side = "no concorrente" if variant in cand.variants else "na Odonto Master"
        reasons.append(f"versão {variant} só {side}")

    # ── Tamanho (P × M) ─────────────────────────────────────────────────
    if ref.sizes and cand.sizes and not ref.sizes & cand.sizes:
        value *= 0.3
        conflict = True
        reasons.append(
            f"tamanho {'/'.join(sorted(ref.sizes)).upper()} × {'/'.join(sorted(cand.sizes)).upper()}"
        )

    # ── Kit × unidade ───────────────────────────────────────────────────
    # Um combo ("Resina + Grátis Discos") já é um pacote: não conta como
    # unidade diante de um kit ("Kit Resina + 30 Discos").
    unkitted = cand if ref.is_kit else ref
    if ref.is_kit != cand.is_kit and not unkitted.is_combo:
        value *= 0.55
        reasons.append("kit × unidade" if cand.is_kit else "unidade × kit")

    # ── Combo com outros produtos (Resina + Discos, … grátis) ───────────
    if ref.is_combo != cand.is_combo:
        value *= 0.55
        reasons.append("combo com outros itens" if cand.is_combo else "sem os itens do combo")

    # ── Acessório para o produto ("Baterias para Fotopolimerizador Valo") ──
    if _accessory_for(cand, ref) or _accessory_for(ref, cand):
        value *= 0.3
        conflict = True
        reasons.append("acessório para o produto" if _accessory_for(cand, ref) else "produto × acessório")

    # ── Variação não confirmada ─────────────────────────────────────────
    # A Odonto Master informa cor/modelo (A1B), tamanho (PP), numeração
    # (lima Nº25) ou medida (cone 35.05) e o nome do concorrente não traz nenhum (MedSul e Surya
    # listam configuráveis sem a variação): pode ser o mesmo produto, mas
    # não dá para dizer "exato".
    missing_code = bool(ref_codes - cand_codes) and cand_codes <= ref_codes
    cand_spec_labels = {odonto.especificacao(n) for n in cand.numbers}
    missing_spec = any(
        (label := odonto.especificacao(n)) and label not in cand_spec_labels for n in ref.numbers
    )
    # Medida/numeração da Odonto Master ausente no nome do concorrente
    missing_measure = bool(ref_numbers) and not cand_numbers
    if (
        missing_code or missing_spec or missing_measure or (ref.sizes and not cand.sizes)
    ) and value >= EXACT_THRESHOLD:
        value = EXACT_THRESHOLD - 0.01
        reasons.append("variação (cor/tamanho/modelo) não informada")

    return MatchScore(round(min(value, 1.0), 3), brand_match, reasons, conflict, recall)


def _fmt_qty(qty: set[str]) -> str:
    """{"q6"} → "6 un." (motivos de quantidade)."""
    return "/".join(sorted(n[1:] for n in qty)) + " un."


def _fmt_specs(specs: set[str]) -> str:
    """{"iso15a40"} → "15-40" (motivos de conflito de especificação)."""
    return "/".join(sorted(odonto.valor_especificacao(n) for n in specs))


def _align_quantities(a: set[str], b: set[str]) -> tuple[set[str], set[str]]:
    """
    "100" de um lado e "q100" do outro são a mesma quantidade ("Cx 100" ×
    "c/ 100 un"): o número solto vira quantidade.
    """
    a_q = {n for n in a if n.startswith("q")}
    b_q = {n for n in b if n.startswith("q")}
    a = {f"q{n}" if f"q{n}" in b_q else n for n in a}
    b = {f"q{n}" if f"q{n}" in a_q else n for n in b}
    return a, b


# ---------------------------------------------------------------------------
# Embalagem pela descrição
# ---------------------------------------------------------------------------
#
# O título nem sempre diferencia kit de unidade: na Dental Cremer o kit com
# 2 seringas + primer e a seringa avulsa do Transbond XT têm o mesmo nome.
# A descrição curta das lojas ("Embalagem com 1 seringa de 4g.", "Kit com 2
# Seringas … + 1 Primer de 6ml.") e o "Valor Referente" da Odonto Master dizem
# o que vem na embalagem.

# Recipientes: mais de um no pacote é kit ("2 seringas")
_CONTAINER_UNITS = frozenset(
    {"seringa", "frasco", "tubo", "bisnaga", "pote", "refil", "caixa", "pacote", "galao"}
)
# Itens contados dentro da embalagem ("100 unidades", "20 cápsulas")
_ITEM_UNITS = frozenset(
    {"unidade", "envelope", "capsula", "ponta", "ampola", "rolo", "folha",
     "cartela", "sache", "lamina", "blister", "tira", "par", "tubete"}
)
_PACKAGE_UNITS = _CONTAINER_UNITS | _ITEM_UNITS
_UNIT_ALIASES = {
    "un": "unidade", "und": "unidade", "unid": "unidade", "unds": "unidade",
    "pc": "unidade", "pcs": "unidade", "peca": "unidade", "pecas": "unidade",
    "refis": "refil", "pares": "par", "carpule": "tubete",
}
_UNIT_PLURALS = {"refil": "refis", "par": "pares"}

# Início do texto comercial nas descrições longas (Dental Shop)
_MARKETING_RE = re.compile(
    r"\b(?:apresenta[çc][ãa]o|caracter[íi]sticas?|indica[çc](?:[ãa]o|[õo]es)"
    r"|benef[íi]cios|descri[çc][ãa]o|composi[çc][ãa]o|modo de uso|vantagens"
    r"|especifica[çc][õo]es)\b",
    re.IGNORECASE,
)
_PKG_MEASURE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(ml|mg|kg|gramas|grs|gr|g|litros|litro|l)\b"
)
# Quantidade no início ou depois de "com", "c/", ":", "*", "+"…: "Kit com 2
# Seringas", "1 Seringa com 4g". Números soltos no meio do texto costumam ser
# código de modelo ("Microcut 3032 Refil").
_PKG_COUNT_RE = re.compile(r"(?:^|\bcom\b|\bc/|[:*+;,.(])\s*(\d+)\s*(?:x\s+)?([a-z]+)")
_PKG_UNITS_RE = re.compile(r"\b(\d+)\s*(?:un|und|unds|unid|unidades?)\b")
_PKG_MEASURE_UNITS = {"gramas": "g", "grs": "g", "gr": "g", "litros": "l", "litro": "l"}
# Componentes listados: "1 pó 12g + 1 líquido 10ml", "* 2 Transbond XT; * 1 Primer",
# "1 fotopolimerizador, 4 baterias, 1 fonte", "1 unidade. Acompanha 4 baterias"
_PKG_COMPONENT_RE = re.compile(r"(?:[*;+,]|\bacompanha)\s*\d+\s+([a-z]+)")
# Acessórios que acompanham o item sem torná-lo kit ("+ 1 ponteira")
_ACCESSORIES = frozenset(
    {"ponteira", "ponta", "aplicador", "acessorio", "pincel", "mandril", "cabo",
     "tip", "bico", "espatula", "misturador", "bloco", "bula", "manual", "escala"}
)


def package_excerpt(text: str, max_len: int = 240) -> str:
    """
    Trecho de embalagem de uma descrição: o início do texto, até o primeiro
    título comercial ("APRESENTAÇÃO:", "CARACTERÍSTICAS"…), com até ``max_len``
    caracteres.
    """
    text = re.sub(r"\s+", " ", text or "").strip()
    m = _MARKETING_RE.search(text)
    if m:
        text = text[: m.start()].rstrip(" :-–")
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0] + "…"
    return text


@dataclass
class PackageInfo:
    """O que vem na embalagem, segundo a descrição."""

    is_kit: bool
    count: Optional[int] = None  # quantidade do 1º item ("2 seringas" → 2)
    unit: str = ""               # "seringa", "frasco", "unidade"…
    contents: set[str] = field(default_factory=set)  # medidas: {"4g", "6ml"}

    def describe(self) -> str:
        if self.count is None or not self.unit:
            return "kit" if self.is_kit else "unidade"
        unit = self.unit
        if self.count != 1:
            unit = _UNIT_PLURALS.get(unit, unit + "s")
        return f"{self.count} {unit}"


def _singular_forms(word: str) -> list[str]:
    """A palavra e seus singulares possíveis, com sinônimos ("pcs" → "unidade")."""
    forms = [word]
    if word.endswith("s"):
        forms.append(word[:-1])
    if word.endswith("es"):
        forms.append(word[:-2])
    return [_UNIT_ALIASES.get(f, f) for f in forms]


def _package_unit(word: str) -> str:
    """Unidade de embalagem canônica ("Seringas" → "seringa") ou ""."""
    return next((f for f in _singular_forms(word) if f in _PACKAGE_UNITS), "")


def parse_package(text: str) -> Optional[PackageInfo]:
    """
    Interpreta o trecho de embalagem de uma descrição. ``None`` quando o
    texto não fala da embalagem (vazio ou só texto comercial).

    É kit: "kit", "grátis", "brinde", 2+ componentes ("1 pó 12g + 1 líquido
    10ml", "* 2 Transbond XT 4g; * 1 Primer 6ml") ou mais de um recipiente
    ("Embalagem com 2 seringas"). Acessórios não contam: "1 seringa + 1
    ponteira" e "5g + acessórios" são a embalagem normal do item.
    """
    t = _strip_accents(package_excerpt(text).translate(_DASHES).lower())
    if not t:
        return None
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)

    contents: set[str] = set()
    for value, unit in _PKG_MEASURE_RE.findall(t):
        measure = _canonical_measure(value + _PKG_MEASURE_UNITS.get(unit, unit))
        if measure:
            contents.add(measure)

    # Quantidade do 1º item citado ("Kit com 02 Transbond XT…, 60 Pontas")
    count: Optional[int] = None
    unit = ""
    for number, word in _PKG_COUNT_RE.findall(t):
        if word in _PKG_MEASURE_UNITS or _NUMBER_RE.match("1" + word):
            continue
        count, unit = int(number), _package_unit(word)
        break
    if count is None:
        # "Refil 5un"
        m = _PKG_UNITS_RE.search(t)
        if m:
            count, unit = int(m.group(1)), "unidade"
    if count is None:
        # "Frasco com 6 ml", "Embalagem com 1 frasco" → 1 recipiente
        first = re.match(r"(?:embalagem\s+com\s*:?\s*)?([a-z]+)", t)
        found = _package_unit(first.group(1)) if first else ""
        if found in _CONTAINER_UNITS:
            count, unit = 1, found

    # Itens depois de "+", "*" ou ";", além do primeiro ("1 pó 12g + 1 líquido")
    extra_components = [
        w for w in _PKG_COMPONENT_RE.findall(t)
        if not _ACCESSORIES.intersection(_singular_forms(w))
    ]
    first_listed = bool(re.match(r"[^+*;]*?\b\d+\s+[a-z]", t))
    is_kit = (
        bool(re.search(r"\bkits?\b|\bgratis\b|\bbrindes?\b", t))
        or len(extra_components) + first_listed >= 2
        or (count or 0) > 1 and unit in _CONTAINER_UNITS
    )

    if not is_kit and not unit and not contents:
        return None
    return PackageInfo(is_kit=is_kit, count=count, unit=unit, contents=contents)


def with_package(
    sig: ProductSignature,
    pkg: Optional[PackageInfo],
    ref_kit: Optional[bool] = None,
) -> ProductSignature:
    """
    Assinatura com o kit indicado pela descrição: "Embalagem com 1 kit"
    (Endofill pó + líquido) ou "Kit com 2 Seringas…" num título igual ao da
    unidade. A penalidade kit × unidade continua sendo aplicada por ``score()``.

    Com ``ref_kit`` (o lado da Odonto Master), uma embalagem com vários itens
    soltos ("60 unidades + mandril", "5 unidades de 3g") não decide kit ×
    unidade — "Kit Disco Praxis 60unid." e o "1 kit" da Odonto Master podem
    ser essa embalagem —, e a comparação fica com a quantidade
    (``score_package``).
    """
    if pkg is None:
        return sig
    if pkg.is_kit:
        return sig if sig.is_kit else replace(sig, is_kit=True)
    if ref_kit is not None and (pkg.count or 0) > 1 and sig.is_kit != ref_kit:
        return replace(sig, is_kit=ref_kit)
    return sig


# ---------------------------------------------------------------------------
# Nome × descrição
# ---------------------------------------------------------------------------
#
# Cada loja põe a quantidade num lugar: a Paiva no nome ("Lima V-File (C/6
# Unidades)", descrição só comercial), a Odonto Master e a MedSul na
# descrição ("Embalagem com 6 unidades."). As funções abaixo cruzam as duas
# fontes para comparar a mesma informação dos dois lados.


def _name_quantity(sig: ProductSignature) -> Optional[int]:
    """Quantidade do nome ("C/6 Unidades", "Cx 100"), se houver uma só."""
    qty = [int(n[1:]) for n in sig.numbers if _QTY_RE.match(n)]
    return qty[0] if len(qty) == 1 else None


def package_with_name(sig: ProductSignature, pkg: Optional[PackageInfo]) -> Optional[PackageInfo]:
    """
    Embalagem completada pelo nome: sem descrição de embalagem, "Lima V-File
    (C/6 Unidades)" vale como "6 unidades"; com a descrição sem quantidade
    ("Frasco com 6 ml"), a do nome completa a informação.
    """
    qty = _name_quantity(sig)
    if not qty or qty < 2 or sig.is_kit:
        return pkg
    if pkg is None:
        return PackageInfo(is_kit=False, count=qty, unit="unidade")
    if pkg.count is None:
        return replace(pkg, count=qty, unit=pkg.unit or "unidade")
    return pkg


def share_quantities(
    ref: ProductSignature,
    ref_pkg: Optional[PackageInfo],
    cand: ProductSignature,
    cand_pkg: Optional[PackageInfo],
) -> tuple[ProductSignature, ProductSignature]:
    """
    Quantidade do nome de um lado × embalagem da descrição do outro: a
    Odonto Master diz "Embalagem com 6 unidades" e o concorrente "(C/6
    Unidades)" no nome → as duas assinaturas passam a ter "c/ 6" e o nome
    confere; "(C/3 Unidades)" vira conflito de quantidade. Só preenche um
    lado sem quantidade no nome quando o outro a tem.
    """

    def _fill(sig: ProductSignature, pkg: Optional[PackageInfo], other: ProductSignature):
        if _name_quantity(other) is None or any(_QTY_RE.match(n) for n in sig.numbers):
            return sig
        if pkg and (pkg.count or 0) > 1 and pkg.unit in _ITEM_UNITS:
            return replace(sig, numbers=sig.numbers | {f"q{pkg.count}"})
        return sig

    return _fill(ref, ref_pkg, cand), _fill(cand, cand_pkg, ref)


def score_package(
    ref_pkg: Optional[PackageInfo],
    cand_pkg: Optional[PackageInfo],
    ref_kit: bool,
    cand_kit: bool,
) -> tuple[float, list[str], Optional[bool]]:
    """
    Compara quantidade e conteúdo das embalagens (descrições). Retorna
    (multiplicador da nota, motivos, mesma embalagem?); ``None`` = sem dados
    para comparar. ``ref_kit``/``cand_kit`` vêm das assinaturas já ajustadas
    por ``with_package``: kit × unidade já foi penalizado em ``score()``.
    """
    if ref_kit != cand_kit:
        return 1.0, [], False
    if ref_pkg is None or cand_pkg is None:
        return 1.0, [], None

    compared = False
    if (
        ref_pkg.count is not None
        and cand_pkg.count is not None
        and ref_pkg.unit
        and cand_pkg.unit
        and (ref_pkg.unit == cand_pkg.unit or "unidade" in (ref_pkg.unit, cand_pkg.unit))
    ):
        compared = True
        if ref_pkg.count != cand_pkg.count:
            return 0.4, [f"{cand_pkg.describe()} × {ref_pkg.describe()}"], False

    if ref_pkg.contents and cand_pkg.contents:
        compared = True
        if not ref_pkg.contents & cand_pkg.contents:
            cand_c = "/".join(sorted(cand_pkg.contents))
            ref_c = "/".join(sorted(ref_pkg.contents))
            return 0.6, [f"conteúdo {cand_c} × {ref_c}"], False

    if not compared:
        return 1.0, [], None
    return 1.0, ["mesma embalagem"], True


def price_distance(ref_price: float, cand_price: float) -> float:
    """Distância relativa entre preços (0 = iguais), simétrica."""
    if ref_price <= 0 or cand_price <= 0:
        return math.inf
    return abs(math.log(cand_price / ref_price))


# ---------------------------------------------------------------------------
# Termos de busca
# ---------------------------------------------------------------------------


def _is_code(tok: str) -> bool:
    """Código de modelo/cor (Z350, A2, 18L): letras e dígitos, sem ser medida."""
    n = normalize(tok).replace(" ", "")
    return (
        any(c.isdigit() for c in n)
        and any(c.isalpha() for c in n)
        and not _canonical_measure(n)
        and not _QTY_RE.match(n)
    )


def build_queries(
    name: str,
    brand: Optional[str] = None,
    max_words: int = 6,
    package: Optional[PackageInfo] = None,
) -> list[str]:
    """
    Gera os termos de busca em ordem de tentativa:
      1. palavras significativas sem a marca (até ``max_words``); em nomes
         longos, os códigos de modelo/cor (Z350, A2) têm prioridade sobre
         as palavras do fim
      2. o mesmo termo + marca
      3. núcleo curto (3 primeiras palavras)
      4. primeira palavra + códigos + marca ("Resina Z350 A2 3M")
      5. com a embalagem da descrição (``package``) de um item avulso: termo
         1 + conteúdo ("Adesivo Ortodôntico Transbond XT 4g"), para achar
         a unidade com título diferente ("… Transbond XT Refil")
      6. termo 1 com a grafia alternativa de ``odontologia.ALIASES_BUSCA``
         ("Boticão Adulto 18R" → "forceps adulto 18r")

    Mantém a grafia original (com acentos) para não atrapalhar a busca das lojas.
    """
    base, suffix_brand = split_brand_suffix(name)
    brand_display = (brand or suffix_brand or "").strip()
    brand_words = _brand_words(canonical_brand(brand_display))

    base = re.sub(r"[\(\)\[\]\{\}]", " ", base)
    # Letra solta da linha fica junto do "File": "V FILE" → "V-FILE" (sozinha,
    # a letra seria descartada e a busca viraria "Lima Reciprocante FILE")
    base = re.sub(
        r"\b([A-Za-z])(\+?)[\s-]*(?=files?\b)",
        lambda m: m.group(1) + (m.group(2) or "-"),
        base,
        flags=re.IGNORECASE,
    )
    keep: list[str] = []
    for tok in base.split():
        n = normalize(tok)
        if not n or n in _STOPWORDS or n in ("com", "+", "-"):
            continue
        if _QTY_RE.match(n.replace(" ", "")):
            continue
        if n in brand_words:
            continue
        if len(n) < 2 and not n.isdigit():
            continue
        keep.append(tok.strip(",;:"))

    codes = [t for t in keep if _is_code(t)]
    if len(keep) > max_words:
        budget = max(max_words - len(codes), 2)
        chosen: list[str] = []
        for tok in keep:
            if tok in codes or budget > 0:
                if tok not in codes:
                    budget -= 1
                chosen.append(tok)
        main = chosen[: max_words + 2]
    else:
        main = keep

    queries: list[str] = []
    q1 = " ".join(main)
    if q1:
        queries.append(q1)
        if brand_display:
            queries.append(f"{q1} {brand_display}")
        if len(keep) > 3:
            short = keep[:3]
            if normalize(short[-1]) in _NEGATIONS:
                short = short[:-1]
            queries.append(" ".join(short))
        if codes:
            head = [keep[0]] if keep[0] not in codes else []
            queries.append(" ".join(head + codes + ([brand_display] if brand_display else [])))
        if package and not package.is_kit and len(package.contents) == 1:
            content = next(iter(package.contents))
            if content not in parse_name(q1).numbers:
                queries.append(f"{q1} {content}")
        # Grafia alternativa usada por outras lojas ("Boticão" → "Fórceps")
        alias = odonto.alias_de_busca(normalize(q1))
        if alias:
            queries.append(alias)
    elif brand_display:
        queries.append(brand_display)

    seen: set[str] = set()
    return [q for q in queries if not (q.lower() in seen or seen.add(q.lower()))]
