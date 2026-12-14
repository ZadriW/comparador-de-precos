"""
Conhecimento odontológico usado na correspondência de produtos
==============================================================

Tabelas que ensinam ao comparador como as lojas escrevem os mesmos produtos
odontológicos de formas diferentes, e quais palavras separam produtos
diferentes. ``matching.py`` usa estas tabelas; para ensinar um termo novo,
basta ampliá-las e rodar os testes (``python -m unittest discover -s tests``).

Todos os textos ficam em forma normalizada: minúsculas, sem acentos, com
espaço no lugar de hífen e pontuação ("Ponta-Diamantada" → "ponta diamantada").
Nas frases de ``TERMOS``, ``TIPOS`` e ``ALIASES_BUSCA``, as preposições "de",
"do", "da"… entre as palavras são opcionais e o plural (s/es) é aceito.

Tabelas
-------
TERMOS         nomes alternativos → forma canônica ("boticão" → "forceps")
TIPOS          tipo de produto → palavras que o indicam no início do nome
FACETAS        atributos excludentes (látex × nitrilo, lima K × H, FG × CA):
               valores diferentes dos dois lados = produtos diferentes
VARIANTES      versões de uma linha (Flow, Bulk Fill): de um lado só = outro produto
PALAVRAS_FRACAS descritivos que não contam quando faltam do outro lado
LINHAS         linha comercial → marca (e atributos implícitos)
ALIASES_BUSCA  grafia alternativa para buscar nas lojas
ESPECIFICACOES números que precisam ser iguais (lima Nº25, agulha 30G,
               vasoconstritor 1:100.000), lidos por ``aplicar_contexto`` e
               ``especificacao_do_tipo`` conforme o tipo do produto

Só usa a biblioteca padrão.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

# ---------------------------------------------------------------------------
# Nomes alternativos (sinônimos) → forma canônica
# ---------------------------------------------------------------------------
# Aplicados ao nome do produto (não à marca nem aos termos de busca). A
# forma canônica pode repetir o tipo do produto ("k file" → "lima kfile"):
# palavras repetidas contam uma vez só.

TERMOS: dict[str, tuple[str, ...]] = {
    # Instrumentais e exodontia
    "forceps": ("boticao", "forcep"),
    "broca diamantada": ("ponta diamantada", "broca diamantada"),
    "carbide": ("carbide", "carbeto", "carbeto tungstenio"),
    "seringa carpule": (
        "seringa carpule", "seringa tipo carpule", "seringa anestesia",
        "seringa para anestesia",
    ),
    # Endodontia
    "lima kfile": ("k file", "kfile", "lima tipo k", "tipo k"),
    "lima hedstroem": (
        "h file", "hfile", "hedstroem", "hedstrom", "hedstron", "lima tipo h", "tipo h",
    ),
    "guta percha": ("guta percha", "gutta percha", "gutapercha", "guttapercha", "guta"),
    "cone papel": (
        "cone papel absorvente", "cone papel", "ponta papel absorvente", "ponta papel",
    ),
    "1 serie": ("primeira serie",),
    "2 serie": ("segunda serie",),
    "3 serie": ("terceira serie",),
    "mecanizada": ("mecanizado", "mecanizada"),
    "rotatoria": ("rotatoria", "rotatorio"),
    # Dentística e materiais
    "resina": ("resina composta", "composito"),
    "fotopolimerizavel": (
        "fotopolimerizavel", "foto polimerizavel", "fotoativada", "fotoativado",
        "foto ativada",
    ),
    "autopolimerizavel": (
        "autopolimerizavel", "auto polimerizavel", "quimicamente ativada",
        "quimicamente ativado", "autoativada", "autoativado", "auto ativada",
    ),
    "termopolimerizavel": (
        "termopolimerizavel", "termo polimerizavel", "termoativada", "termoativado",
    ),
    "dual": ("dual cure", "dupla polimerizacao", "dual"),
    "flow": ("flowable", "flow"),
    "bulkfill": ("bulk fill", "bulkfill", "bulk"),
    "ionomero vidro": (
        "cimento ionomero vidro", "ionomero vidro", "cimento ionomerico", "ionomerico",
        "ionomero", "civ",
    ),
    "acido fosforico": (
        "condicionador acido", "condicionamento acido", "acido fosforico",
        "acido ortofosforico",
    ),
    "hidroxido calcio": ("hidroxido calcio", "ca oh 2"),
    "fotopolimerizador": (
        "aparelho fotopolimerizador", "foto polimerizador", "fotopolimerizadora",
    ),
    # Moldagem e prótese
    "silicone adicao": (
        "silicone adicao", "polivinilsiloxano", "vinil polisiloxano", "vinilpolisiloxano",
        "pvs", "vps",
    ),
    "alginato": ("hidrocoloide irreversivel",),
    "pesada": ("putty", "massa densa", "pesado", "pesada"),
    "leve": ("light body", "light", "leve"),
    "flexofile": ("flexofile", "flexo file", "flex o file"),
    "niti": ("niti", "niquel titanio"),
    "aco": ("aco", "aco inox", "aco inoxidavel"),
    # Isolamento, acabamento e profilaxia
    "lencol borracha": ("lencol borracha", "dique borracha"),
    "papel articular": ("papel articular", "papel carbono", "carbono articular"),
    "escova robinson": ("escova robinson", "escova profilaxia", "escova profilatica"),
    "taca profilaxia": ("taca borracha", "taca profilaxia", "taca profilatica"),
    "pasta profilatica": ("pasta profilatica", "pasta profilaxia"),
    "tira lixa": ("tira lixa", "tira abrasiva", "lixa interproximal"),
    "disco lixa": ("disco lixa", "disco abrasivo"),
    "matriz": ("fita matriz",),
    # Cirurgia e periodontia
    "sutura": ("fio sutura",),
    "fio retrator": (
        "fio afastador gengival", "fio afastador", "fio retrator gengival", "fio retrator",
        "fio retracao gengival", "fio retracao",
    ),
    "nylon": ("nailon", "poliamida"),
    "extracurta": ("extra curta", "extra curto", "extracurta", "x curta", "xcurta"),
    # Anestesia
    "epinefrina": ("adrenalina",),
    "norepinefrina": ("noradrenalina",),
    "vasoconstritor": ("vaso constritor", "vaso"),
    "lidocaina": ("xylocaina", "xilocaina", "lidocaine"),
    "articaina": ("articaine",),
    "mepivacaina": ("mepivacaine",),
    "prilocaina": ("prilocaine",),
    # Ortodontia
    # Resina ortodôntica é o adesivo de colagem de braquetes (Transbond XT)
    "adesivo ortodontico": ("resina ortodontica", "resina ortodontico", "adesivo ortodontico"),
    "braquete": ("bracket", "braquete"),
    "elastico corrente": (
        "corrente elastica", "elastico corrente", "elastico cadeia", "cadeia elastica",
    ),
    "ligadura elastica": ("ligadura elastica",),
    "mini implante": ("mini implante", "mini parafuso", "microparafuso", "miniparafuso"),
    # Biossegurança e descartáveis
    "touca": ("gorro",),
    "avental": ("capote",),
    "babador": ("guardanapo",),
    "infantil": ("pediatrico", "pediatrica", "kids", "kid"),
    "clorexidina": ("clorhexidina", "chlorhexidine", "clorexidine"),
    "hipoclorito": ("hipoclorito sodio", "naocl"),
    "ultrassom": ("ultra som", "ultrasom", "ultrassonico"),
    "alta rotacao": ("caneta alta rotacao",),
    "caseiro": ("uso caseiro",),
}

# ---------------------------------------------------------------------------
# Tipos de produto
# ---------------------------------------------------------------------------
# O tipo é o primeiro destes termos entre as 3 primeiras palavras do nome
# (antes de "para"). Frases de 2 palavras têm prioridade sobre 1 palavra
# ("resina acrilica" antes de "resina"). Dois produtos de tipos diferentes
# nunca são o mesmo item.

TIPOS: dict[str, tuple[str, ...]] = {
    # Dentística
    "resina acrilica": ("resina acrilica", "acrilico"),
    "resina": ("resina",),
    "adesivo": ("adesivo", "bond"),
    "cimento endodontico": ("cimento endodontico", "cimento obturador", "sealer"),
    "ionomero": ("ionomero vidro",),
    "cimento": ("cimento",),
    "selante": ("selante",),
    "verniz": ("verniz",),
    "fluor": ("fluor", "fluoreto"),
    "clareador": ("clareador", "clareamento", "peroxido"),
    "dessensibilizante": ("dessensibilizante",),
    "acido fosforico": ("acido fosforico",),
    "hidroxido de calcio": ("hidroxido calcio",),
    "mta": ("mta",),
    "isolante": ("isolante",),
    # Brocas, endodontia e equipamentos
    "broca": ("broca", "fresa"),
    "lima": ("lima",),
    "cone": ("cone", "guta percha"),
    "localizador apical": ("localizador",),
    "motor endodontico": ("motor endodontico",),
    "fotopolimerizador": ("fotopolimerizador",),
    "ultrassom": ("ultrassom",),
    "autoclave": ("autoclave",),
    "seladora": ("seladora",),
    "contra angulo": ("contra angulo",),
    "peca reta": ("peca reta",),
    "alta rotacao": ("alta rotacao",),
    "micromotor": ("micromotor",),
    # Biossegurança e descartáveis
    "luva": ("luva",),
    "mascara": ("mascara",),
    "touca": ("touca",),
    "avental": ("avental",),
    "oculos": ("oculos",),
    "babador": ("babador",),
    "sugador": ("sugador",),
    "gaze": ("gaze",),
    "algodao": ("algodao", "rolete"),
    "campo": ("campo",),
    "envelope": ("envelope",),
    "indicador biologico": ("indicador biologico",),
    "desinfetante": ("desinfetante",),
    "detergente": ("detergente",),
    "hipoclorito": ("hipoclorito",),
    "clorexidina": ("clorexidina",),
    "edta": ("edta",),
    # Isolamento, acabamento e profilaxia
    "lencol de borracha": ("lencol borracha",),
    "grampo": ("grampo",),
    "arco": ("arco",),
    "porta matriz": ("porta matriz", "tofflemire"),
    "matriz": ("matriz",),
    "cunha": ("cunha",),
    "tira": ("tira",),
    "disco": ("disco",),
    "escova": ("escova",),
    "taca": ("taca",),
    "pasta profilatica": ("pasta profilatica",),
    "papel articular": ("papel articular",),
    "fio dental": ("fio dental", "fita dental"),
    "aplicador": ("aplicador", "microbrush"),
    "pincel": ("pincel",),
    # Cirurgia e anestesia
    "sutura": ("sutura",),
    "fio retrator": ("fio retrator",),
    "agulha": ("agulha",),
    "anestesico": (
        "anestesico", "lidocaina", "mepivacaina", "articaina", "prilocaina",
        "bupivacaina", "benzocaina",
    ),
    "seringa carpule": ("seringa carpule",),
    "seringa": ("seringa",),
    "lamina de bisturi": ("lamina bisturi", "lamina"),
    "cabo de bisturi": ("cabo bisturi",),
    "sonda": ("sonda",),
    "espelho": ("espelho",),
    "pinca": ("pinca",),
    "cureta": ("cureta",),
    "forceps": ("forceps",),
    "alavanca": ("alavanca",),
    "tesoura": ("tesoura",),
    "porta agulha": ("porta agulha",),
    "afastador": ("afastador",),
    "espatula": ("espatula",),
    "calcador": ("calcador",),
    "condensador": ("condensador",),
    "esculpidor": ("esculpidor",),
    "brunidor": ("brunidor",),
    # Prótese e moldagem
    "moldeira": ("moldeira",),
    "alginato": ("alginato",),
    "silicone": ("silicone",),
    "gesso": ("gesso",),
    "cera": ("cera",),
    "godiva": ("godiva",),
    "dente": ("dente",),
    "medidor": ("medidor", "dosador"),
    # Ortodontia e implante
    "braquete": ("braquete",),
    "elastico": ("elastico",),
    "ligadura": ("ligadura",),
    "banda": ("banda",),
    "mini implante": ("mini implante",),
    "implante": ("implante",),
}

# ---------------------------------------------------------------------------
# Atributos excludentes (facetas)
# ---------------------------------------------------------------------------
# faceta → valor → palavras (ou frases de 2 palavras) que indicam o valor.
# Valores diferentes dos dois lados = produtos diferentes (conflito). Sem o
# atributo de um lado, ele é "não informado": a palavra conta meio ponto.

FACETAS: dict[str, dict[str, tuple[str, ...]]] = {
    "faixa etaria": {"infantil": ("infantil",), "adulto": ("adulto", "adulta")},
    "forma": {"reta": ("reta", "reto"), "curva": ("curva", "curvo")},
    "espessura": {"fina": ("fina", "fino"), "grossa": ("grossa", "grosso")},
    "uso": {"procedimento": ("procedimento",), "cirurgica": ("cirurgica", "cirurgico")},
    "comprimento": {
        "extracurta": ("extracurta",),
        "curta": ("curta", "curto"),
        "longa": ("longa", "longo"),
    },
    "arcada": {"superior": ("superior",), "inferior": ("inferior",)},
    "lado": {"direito": ("direito", "direita"), "esquerdo": ("esquerdo", "esquerda")},
    "face": {"mesial": ("mesial",), "distal": ("distal",)},
    "encaixe": {"macho": ("macho",), "femea": ("femea",)},
    "material da luva": {"latex": ("latex",), "nitrilo": ("nitrilo",), "vinil": ("vinil",)},
    "polimerizacao": {
        "fotopolimerizavel": ("fotopolimerizavel",),
        "autopolimerizavel": ("autopolimerizavel",),
        "termopolimerizavel": ("termopolimerizavel",),
        "dual": ("dual",),
    },
    "haste": {"fg": ("fg",), "ca": ("ca", "ra", "contra angulo"), "pm": ("pm", "hp", "peca reta")},
    "tipo de broca": {
        "diamantada": ("diamantada",),
        "carbide": ("carbide",),
        "multilaminada": ("multilaminada",),
    },
    # Flexofile é uma lima tipo K
    "tipo de lima": {"kfile": ("kfile", "flexofile"), "hedstroem": ("hedstroem",)},
    "liga": {"niti": ("niti",), "aco": ("aco",)},
    # Sistemas de limas mecanizadas. Todo "letra + File" (V-File, V+File,
    # W-File, X-File…) também entra aqui, mesmo sem estar listado
    "sistema de lima": {
        "reciproc": ("reciproc",),
        "waveone": ("waveone",),
        "protaper": ("protaper",),
        "hyflex": ("hyflex",),
    },
    "acionamento": {
        "manual": ("manual",),
        "mecanizada": ("mecanizada", "rotatoria", "reciprocante"),
    },
    # Lima rotatória × reciprocante (uma palavra pode indicar mais de um atributo)
    "cinematica": {"rotatoria": ("rotatoria",), "reciprocante": ("reciprocante",)},
    "silicone": {"adicao": ("adicao",), "condensacao": ("condensacao",)},
    # "Regular" fica de fora: em clareadores é o sabor (Opalescence PF Regular)
    "consistencia": {"pesada": ("pesada",), "leve": ("leve",)},
    "sal anestesico": {
        "lidocaina": ("lidocaina",),
        "mepivacaina": ("mepivacaina",),
        "articaina": ("articaina",),
        "prilocaina": ("prilocaina",),
        "bupivacaina": ("bupivacaina",),
        "benzocaina": ("benzocaina",),
    },
    "vasoconstritor": {
        "epinefrina": ("epinefrina",),
        "norepinefrina": ("norepinefrina",),
        "felipressina": ("felipressina",),
        "fenilefrina": ("fenilefrina",),
    },
    "fio de sutura": {
        "seda": ("seda",),
        "nylon": ("nylon",),
        "catgut": ("catgut",),
        "poliglactina": ("poliglactina",),
        "poliglicolico": ("poliglicolico",),
        "polipropileno": ("polipropileno",),
    },
    "clareamento": {"consultorio": ("consultorio",), "caseiro": ("caseiro",)},
    "linha transbond": {
        "xt": ("transbond xt",),
        "plus": ("transbond plus",),
        "supreme": ("transbond supreme",),
    },
    "peroxido": {"carbamida": ("carbamida",), "hidrogenio": ("hidrogenio",)},
}

# Versões de uma linha: presentes de um lado só indicam outro produto
# ("Resina Z350 XT" × "Resina Z350 XT Flow")
VARIANTES = frozenset({"flow", "bulkfill"})

# Descritivos que não contam quando faltam do outro lado
PALAVRAS_FRACAS = frozenset(
    {
        "led", "bivolt", "odontologico", "odontologica", "odontologicos",
        "odontologicas", "descartavel", "descartaveis", "profissional", "refil",
        "refis", "reposicao", "ortodontico", "ortodontica", "composta", "injetavel",
        "gengival", "absorvente", "anestesico", "serie", "tubete", "tubetes",
    }
)

# Linha comercial → (marca canônica, atributos implícitos). A marca precisa
# existir em BRAND_ALIASES (matching.py) ou ser o próprio nome normalizado.
LINHAS: dict[str, tuple[str, dict[str, str]]] = {}


def _linhas(marca: str, nomes: Iterable[str], **facetas: str) -> None:
    for nome in nomes:
        LINHAS[nome] = (marca, dict(facetas))


_linhas("solventum", (
    "filtek", "z350", "z250", "z100", "p60", "transbond", "single bond", "scotchbond",
    "adper", "relyx", "ketac", "vitremer", "vitrebond", "clinpro", "impregum", "sof lex",
    "soflex",
))
_linhas("ultradent", ("valo", "opalescence", "ultra etch", "ultraetch", "permaflo", "ultrapak"))
_linhas("fgm", ("whiteness", "ambar", "vittra", "opus", "maxxion", "allcem", "condac", "llis"))
_linhas("dentsply sirona", (
    "protaper", "waveone", "wave one", "endofill", "ah plus", "sealer 26", "esthet x",
    "tph", "prime bond", "ceram x", "sdr", "jeltrate",
))
_linhas("vdw", ("reciproc",))
_linhas("tdk", ("vfile", "vplusfile", "wfile"))
_linhas("ivoclar", ("tetric", "variolink", "ips", "e max", "emax"))
_linhas("kulzer", ("charisma", "venus", "gluma", "optosil", "xantopren"))
_linhas("sdi", ("riva", "radii", "pola", "polanight", "poladay"))
_linhas("voco", ("grandio", "admira", "futurabond"))
_linhas("gc", ("fuji", "gradia", "equia"))
_linhas("kerr", ("optibond", "herculite", "harmonize", "tempbond", "temp bond"))
_linhas("coltene", ("speedex", "hyflex"))
_linhas("zhermack", ("zetaplus", "hydrogum"))
_linhas("septodont", ("septanest",), **{"sal anestesico": "articaina"})
_linhas("dfl", ("alphacaine",), **{"sal anestesico": "lidocaina"})
_linhas("dfl", ("mepiadre",), **{"sal anestesico": "mepivacaina"})

# Grafia alternativa para a busca nas lojas: (frase no termo, substituta).
# Só a primeira que aparecer gera um termo extra, no fim da cascata.
ALIASES_BUSCA: tuple[tuple[str, str], ...] = (
    ("boticao", "forceps"),
    ("forceps", "boticao"),
    ("ponta diamantada", "broca diamantada"),
    ("broca diamantada", "ponta diamantada"),
    ("lima k file", "lima k"),
    ("lima k", "lima k file"),
    ("dique borracha", "lencol borracha"),
    ("lencol borracha", "dique borracha"),
    ("bracket", "braquete"),
    ("braquete", "bracket"),
    ("corrente elastica", "elastico corrente"),
    ("elastico corrente", "corrente elastica"),
    ("polivinilsiloxano", "silicone adicao"),
    ("papel carbono", "papel articular"),
    ("papel articular", "papel carbono"),
    ("hidrocoloide irreversivel", "alginato"),
    ("fio afastador", "fio retrator"),
    ("fio retrator", "fio afastador"),
    ("adesivo ortodontico", "resina ortodontica"),
    ("resina ortodontica", "adesivo ortodontico"),
)

# ---------------------------------------------------------------------------
# Regex compiladas
# ---------------------------------------------------------------------------

# Preposições opcionais entre as palavras de uma frase
_GLUE = r"(?:\s+(?:de|do|da|dos|das|em))?\s+"


def _phrase_regex(phrase: str) -> str:
    """Frase normalizada → regex com plural e preposições opcionais."""
    words = phrase.split()
    parts = [re.escape(w) + ("" if w[-1].isdigit() else r"(?:s|es)?") for w in words]
    return r"\b" + _GLUE.join(parts) + r"\b"


def _alternation(phrases: Iterable[str]) -> re.Pattern:
    ordered = sorted(set(phrases), key=lambda p: (-len(p.split()), -len(p)))
    return re.compile("|".join(f"(?:{_phrase_regex(p)})" for p in ordered))


# Uma passada só, com a variante mais longa primeiro em cada posição
_TERM_CANON: list[tuple[re.Pattern, str]] = []
for _canon, _variants in TERMOS.items():
    for _v in _variants:
        _TERM_CANON.append((re.compile(f"^{_phrase_regex(_v)}$"), _canon))
_TERMS_RE = _alternation(v for vs in TERMOS.values() for v in vs)

_TYPE_BY_PHRASE: dict[str, str] = {}
for _tipo, _phrases in TIPOS.items():
    for _p in _phrases:
        _TYPE_BY_PHRASE[_p] = _tipo

_FACET_BY_PHRASE: dict[str, list[tuple[str, str]]] = {}
for _facet, _values in FACETAS.items():
    for _value, _phrases in _values.items():
        for _p in _phrases:
            _FACET_BY_PHRASE.setdefault(_p, []).append((_facet, _value))

FACET_WORDS = frozenset(p for p in _FACET_BY_PHRASE if " " not in p)

# Sistemas de lima "letra + File" ("vfile", "vplusfile", "xfile"); K e H são
# tipos de lima (FACETAS["tipo de lima"])
_LETTER_FILE_RE = re.compile(r"^[a-gi-jl-z](?:plus)?file$")


def _facet_hits(gram: str) -> list[tuple[str, str]]:
    hits = _FACET_BY_PHRASE.get(gram, [])
    if _LETTER_FILE_RE.match(gram):
        hits = hits + [("sistema de lima", gram)]
    return hits

_LINES_RE = _alternation(LINHAS)
_SEARCH_ALIASES = tuple((re.compile(_phrase_regex(a)), b) for a, b in ALIASES_BUSCA)

_STOP = frozenset({"de", "da", "do", "das", "dos", "e", "em", "a", "o", "com", "sem", "nao"})
_IGNORED_FOR_TYPE = frozenset({"kit", "kits", "combo", "+", "gratis", "brinde"})

# ---------------------------------------------------------------------------
# Funções usadas por matching.py
# ---------------------------------------------------------------------------


def aplicar_termos(text: str) -> str:
    """Troca os nomes alternativos pela forma canônica (texto normalizado)."""

    def _repl(m: re.Match) -> str:
        found = m.group(0)
        for pattern, canon in _TERM_CANON:
            if pattern.match(found):
                return canon
        return found

    return _TERMS_RE.sub(_repl, text)


def _grams(tokens: list[str]) -> list[tuple[int, str]]:
    """(posição, frase) com bigramas antes das palavras da mesma posição."""
    out: list[tuple[int, str]] = []
    for i, tok in enumerate(tokens):
        if i + 1 < len(tokens):
            out.append((i, f"{tok} {tokens[i + 1]}"))
        out.append((i, tok))
    return out


def _before_para(tokens: list[str]) -> list[str]:
    for marker in ("para", "compativel"):
        if marker in tokens[1:]:
            tokens = tokens[: tokens.index(marker, 1)]
    return tokens


def detectar_tipo(tokens: list[str], max_words: int = 3) -> str:
    """
    Tipo de produto pelo primeiro termo de ``TIPOS`` entre as ``max_words``
    primeiras palavras significativas antes de "para" ("" se não houver).
    """
    sig = [
        t for t in _before_para(tokens)
        if t not in _STOP and t not in _IGNORED_FOR_TYPE and not t[:1].isdigit()
    ][:max_words + 1]
    for pos, gram in _grams(sig):
        if pos >= max_words:
            break
        # Plural: "Limas Reciprocantes", "Brocas"
        tipo = _TYPE_BY_PHRASE.get(gram) or _TYPE_BY_PHRASE.get(_singular(gram))
        if tipo:
            return tipo
    return ""


def _singular(phrase: str) -> str:
    return " ".join(
        w[:-2] if w.endswith("oes") else w[:-1] if w.endswith("s") and len(w) > 3 else w
        for w in phrase.split()
    )


def detectar_facetas(
    tokens: list[str], negadas: Iterable[str] = ()
) -> dict[str, set[str]]:
    """Facetas presentes no nome; palavras negadas ("sem látex") não contam."""
    negadas = set(negadas)
    facets: dict[str, set[str]] = {}
    for _, gram in _grams(tokens):
        if gram in negadas:
            continue
        for facet, value in _facet_hits(gram):
            facets.setdefault(facet, set()).add(value)
    return facets


def facetas_da_palavra(word: str) -> list[tuple[str, str]]:
    """(faceta, valor) de uma palavra de atributo ("niti" → [("liga", "niti")])."""
    return _facet_hits(word)


_NEGATION_RE = re.compile(r"\b(?:sem|nao|livre de|isento de|isenta de)\s+\w+")


def palavras_de_atributo(text: str) -> dict[str, set[str]]:
    """
    Palavras de atributo citadas num texto já normalizado (descrição da
    loja), por faceta e depois dos sinônimos: "Com núcleo em NiTi" →
    {"liga": {"niti"}}. Trechos negados ("livre de látex", "sem pó") são
    descartados.
    """
    text = _NEGATION_RE.sub(" ", aplicar_termos(text))
    found: dict[str, set[str]] = {}
    for _, gram in _grams(text.split()):
        for facet, _value in _facet_hits(gram):
            found.setdefault(facet, set()).add(gram)
    return found


def detectar_linhas(text: str) -> tuple[set[str], dict[str, str]]:
    """
    Marcas e atributos implícitos pelas linhas comerciais citadas no nome
    (só antes de "para"/"compatível": "Ponteira para Valo" não é Ultradent).
    """
    text = " ".join(_before_para(text.split()))
    marcas: set[str] = set()
    facetas: dict[str, str] = {}
    for m in _LINES_RE.finditer(text):
        key = re.sub(r"\s+", " ", m.group(0))
        linha = LINHAS.get(key) or next(
            (v for k, v in LINHAS.items() if re.fullmatch(_phrase_regex(k), key)), None
        )
        if linha:
            marcas.add(linha[0])
            facetas.update(linha[1])
    return marcas, facetas


def peso_palavra(word: str) -> float:
    """
    Quanto uma palavra sem par do outro lado pesa na nota: descritivos não
    contam (0), atributos contam meio ponto (não informado ≠ diferente).
    """
    if word in PALAVRAS_FRACAS:
        return 0.0
    if word in FACET_WORDS or _LETTER_FILE_RE.match(word):
        return 0.5
    return 1.0


# Calibre de agulha ↔ diâmetro (mm)
_GAUGE_BY_MM = {"0.3": "g30", "0.3mm": "g30", "0.4": "g27", "0.4mm": "g27",
                "0.5": "g25", "0.5mm": "g25"}
_GAUGE_RE = re.compile(r"^(?:(\d{2})g|g(\d{2}))$")

# Limas endodônticas: numeração ISO e séries
_ISO_SIZES = frozenset({6, 8, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90,
                        100, 110, 120, 130, 140})
_SERIES = {"1": "iso15a40", "2": "iso45a80", "3": "iso90a140"}

# Especificações que precisam ser iguais dos dois lados (ficam junto dos
# números da assinatura): prefixo → nome exibido no motivo
ESPECIFICACOES = {"iso": "numeração", "g": "calibre", "v": "vasoconstritor"}
_SPEC_RE = re.compile(r"^(iso|g|v)(\d+(?:a\d+)?)$")


def especificacao(token: str) -> str:
    """Nome da especificação de um número da assinatura ("iso25" → "numeração"), ou ""."""
    m = _SPEC_RE.match(token)
    return ESPECIFICACOES[m.group(1)] if m else ""


def valor_especificacao(token: str) -> str:
    """Valor exibido: "iso15a40" → "15-40", "g30" → "30G", "v100" → "1:100.000"."""
    m = _SPEC_RE.match(token)
    if not m:
        return token
    value = m.group(2).replace("a", "-")
    if m.group(1) == "v":
        return f"1:{value}.000"
    return f"{value}G" if m.group(1) == "g" else value


def _iso_range(m: re.Match) -> str:
    a, b = int(m.group(1)), int(m.group(2))
    if a in _ISO_SIZES and b in _ISO_SIZES and a < b:
        return f"iso{a}a{b}"
    return m.group(0)


def _iso_size(m: re.Match) -> str:
    n = int(m.group(1))
    return f"iso{n}" if n in _ISO_SIZES else m.group(0)


def _vaso_ratio(m: re.Match) -> str:
    # 1:100.000 = 1:100 (abreviado por algumas lojas) → "v100"
    n = int(m.group(1))
    return f"v{n // 1000 if n >= 1000 else n}"


def aplicar_contexto(tipo: str, text: str) -> str:
    """Regras que dependem do tipo de produto (texto normalizado)."""
    if tipo == "lima":
        # "1ª Série" = Nº 15 a 40; "Nº 15-40"; "Nº25"; "Lima Manual K" = K-File
        text = re.sub(r"\b([123]) serie\b", lambda m: f"{_SERIES[m.group(1)]} serie", text)
        # Tamanho de lima reciprocante: "R25" = Nº25
        text = re.sub(r"\br(\d{2,3})\b", r"\1", text)
        text = re.sub(r"(?<![.\d])\b(\d{1,3}) (?:a )?(\d{2,3})\b(?!\.\d)", _iso_range, text)
        text = re.sub(r"(?<![.\d])\b(\d{1,3})\b(?!\.\d)", _iso_size, text)
        text = re.sub(r"\bk\b", "kfile", text)
        text = re.sub(r"\bh\b", "hedstroem", text)
    elif tipo == "anestesico":
        text = re.sub(r"\b1 (\d{2,6})\b(?!\.\d)", _vaso_ratio, text)
    elif tipo == "sutura":
        # Fio 4-0 / 4.0 → código "usp4"
        text = re.sub(r"\b([1-9])(?: |\.)0\b(?!\.\d)", r"usp\1", text)
    elif tipo == "resina":
        text = re.sub(r"\bfluid[ao]s?\b", "flow", text)
    elif tipo == "silicone":
        text = re.sub(r"\bfluid[ao]s?\b", "leve", text)
    return text


def especificacao_do_tipo(tipo: str, token: str) -> str:
    """
    Especificação de um token no contexto do tipo, ou "":
    agulha "30g"/"g30"/"0.3mm" → "g30" (calibre, não gramas); lima "iso25";
    anestésico "v100" (vasoconstritor 1:100.000).
    """
    if tipo == "agulha":
        m = _GAUGE_RE.match(token)
        if m:
            return f"g{m.group(1) or m.group(2)}"
        return _GAUGE_BY_MM.get(token, "")
    if (tipo == "lima" and token.startswith("iso")) or (tipo == "anestesico" and token[:1] == "v"):
        return token if especificacao(token) else ""
    return ""


def alias_de_busca(text: str) -> Optional[str]:
    """Termo de busca com a grafia alternativa do primeiro alias presente."""
    for pattern, repl in _SEARCH_ALIASES:
        if pattern.search(text):
            return pattern.sub(repl, text, count=1)
    return None
