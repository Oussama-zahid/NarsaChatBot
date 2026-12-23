"""Réécriture de la question avant la recherche : darija traduite en français, fautes de frappe corrigées.

Le modèle d'embeddings et les thèmes (nlp/intent.py) comprennent le français, l'arabe standard
et l'anglais, mais pas la darija ni les mots mal écrits :

    « Wach téléphone f yeddi f tomobil mamnou3 ? »
        → « est-ce que téléphone en main en voiture interdit ? »
    « vitese maximal sur otoroute »  →  « vitesse maximal sur autoroute »

Deux étapes, sans modèle de langue :
1. darija (lettres latines ou arabes) : chaque mot ou expression du lexique est remplacé par son
   équivalent français ; en lettres arabes, les préfixes collés (ال، ف، ب، ل، و) sont tolérés ;
2. fautes de frappe : un mot latin d'au moins 4 lettres absent de la base est remplacé par le mot
   de la base le plus proche (difflib, similarité d'au moins 0,8), mais seulement si ce mot
   appartient au vocabulaire routier (domaine ou thèmes). Ainsi « amande » devient « amende »,
   alors qu'une question hors sujet n'est pas transformée en question du domaine. Une forme
   accordée d'un mot de la base (« autorisée » pour « autorise ») n'est pas une faute. Le mot
   corrigé doit commencer par le même son : on se trompe rarement sur le début d'un mot, et
   « brûle » (absent de la base) devenait « roule » ; « otoroute » devient bien « autoroute ».

La langue de la réponse reste celle de la question d'origine. Le lexique a été établi à partir
des fiches et du jeu dev (evaluation/README.md).
"""

import difflib
import re
from collections import Counter
from collections.abc import Iterable

from nlp.intent import detect_themes
from nlp.text import fold, is_in_domain

# Darija en lettres latines → français. Clés sans accents ni majuscules ; les expressions de
# plusieurs mots passent avant les mots seuls.
DARIJA_LATIN: dict[str, str] = {
    # Expressions
    "f yeddi": "en main",
    "f yedi": "en main",
    "fi yeddi": "en main",
    "f lyed": "en main",
    "b yeddi": "en main",
    "dou l7mer": "feu rouge",
    "dow l7mer": "feu rouge",
    "daw l7mer": "feu rouge",
    "do l7mer": "feu rouge",
    "dou lhmer": "feu rouge",
    "l'karta grise": "carte grise",
    "karta grise": "carte grise",
    "kart griz": "carte grise",
    "lkart griz": "carte grise",
    "visite tekni": "visite technique",
    # Mots interrogatifs et outils
    "wach": "est-ce que",
    "wech": "est-ce que",
    "wash": "est-ce que",
    "ch7al": "combien",
    "chhal": "combien",
    "chehal": "combien",
    "sh7al": "combien",
    "9adach": "combien",
    "kifach": "comment",
    "kifash": "comment",
    "kifax": "comment",
    "chno": "quoi",
    "chnou": "quoi",
    "achno": "quoi",
    "dyal": "de",
    "dial": "de",
    "diyal": "de",
    "ila": "si",
    "bla": "sans",
    "f": "dans",
    "fi": "dans",
    "3la": "sur",
    # Route et véhicules
    "tomobil": "voiture",
    "tomobile": "voiture",
    "tomobila": "voiture",
    "tonobil": "voiture",
    "ttomobil": "voiture",
    "lotomobil": "voiture",
    "lmotor": "moto",
    "triq": "route",
    "tri9": "route",
    "otoroute": "autoroute",
    "lotoroute": "autoroute",
    "pirmi": "permis",
    "lpirmi": "permis",
    "permi": "permis",
    "lpermi": "permis",
    "lpermis": "permis",
    "lfiziti": "visite",
    "fiziti": "visite",
    "lpieton": "piéton",
    "tilifoun": "téléphone",
    "tilifon": "téléphone",
    "ttilifoun": "téléphone",
    "portabl": "téléphone portable",
    "lportabl": "téléphone portable",
    "lportable": "téléphone portable",
    "smta": "ceinture",
    "ssmta": "ceinture",
    "semta": "ceinture",
    "lcasque": "casque",
    "kask": "casque",
    "lkask": "casque",
    "ksida": "accident",
    "lksida": "accident",
    "mjrouh": "blessé",
    "mjerhin": "blessés",
    "mjar7in": "blessés",
    "drari": "enfants",
    "wlidi": "enfant",
    "lwra": "arrière",
    "lor": "arrière",
    "lour": "arrière",
    "l9eddam": "avant",
    "lgoddam": "avant",
    "goddam": "avant",
    "l7mer": "rouge",
    "lhmer": "rouge",
    # Verbes et qualificatifs
    "mamnou3": "interdit",
    "mamnou": "interdit",
    "mamno3": "interdit",
    "memnou3": "interdit",
    "wajib": "obligatoire",
    "wajiba": "obligatoire",
    "wajeb": "obligatoire",
    "lazem": "obligatoire",
    "lazim": "obligatoire",
    "sou9": "conduire",
    "nsou9": "conduire",
    "kansou9": "conduis",
    "sya9a": "conduite",
    "siya9a": "conduite",
    "nkhalles": "payer",
    "nkhaless": "payer",
    "nkhles": "payer",
    "khlas": "paiement",
    "tkhless": "payer",
    "dazt": "passé",
    "tsra9": "volé",
    "tsr9at": "volée",
    "tser9at": "volée",
    "dya3": "perdu",
    "dya3li": "perdu",
    "ndir": "faire",
    "lamenda": "amende",
    "ghrama": "amende",
    "nokat": "points",
}

# Darija en lettres arabes → français. Mots de la darija seulement : l'arabe standard (السيارة,
# السرعة…) est déjà compris par le modèle et par les thèmes.
DARIJA_ARABIC: dict[str, str] = {
    "الضو الحمر": "feu rouge",
    "ضو الحمر": "feu rouge",
    "الفيزيت تكنيك": "visite technique",
    "فيزيت تكنيك": "visite technique",
    "واش": "est-ce que",
    "شحال": "combien",
    "بشحال": "combien",
    "كيفاش": "comment",
    "شنو": "quoi",
    "اشنو": "quoi",
    "ديال": "de",
    "التيليفون": "téléphone",
    "تيليفون": "téléphone",
    "التلفون": "téléphone",
    "تلفون": "téléphone",
    "البورطابل": "téléphone portable",
    "بورطابل": "téléphone portable",
    "اليد": "en main",
    "يدي": "en main",
    "ممنوع": "interdit",
    "ممنوعة": "interdit",
    "الطوموبيل": "voiture",
    "طوموبيل": "voiture",
    "الطونوبيل": "voiture",
    "طونوبيل": "voiture",
    "الموطور": "moto",
    "موطور": "moto",
    "كتخلص": "coûte",
    "نخلص": "payer",
    "الخلاص": "prix",
    "الفيزيت": "visite",
    "فيزيت": "visite",
    "تكنيك": "technique",
    "السمطة": "ceinture",
    "سمطة": "ceinture",
    "الكاسك": "casque",
    "كاسك": "casque",
    "البيرمي": "permis",
    "بيرمي": "permis",
    "الكريزة": "carte grise",
    "كريزة": "carte grise",
    "الكسيدة": "accident",
    "كسيدة": "accident",
    "الأوطوروت": "autoroute",
    "أوطوروت": "autoroute",
    "لور": "arrière",
    "القدام": "avant",
    "الدراري": "enfants",
    "نسوق": "conduire",
    "كنسوق": "conduis",
    "لامند": "amende",
    "لاموند": "amende",
}
# Préfixes collés aux mots arabes, les plus longs d'abord
_ARABIC_PREFIXES = tuple(fold(prefix) for prefix in ("وال", "فال", "بال", "ال", "و", "ف", "ب", "ل"))

# Petits mots qui existent aussi en français ou en anglais (« f », « dial ») : traduits seulement si
# la question contient un autre mot de darija
FUNCTION_WORDS = frozenset({"f", "fi", "ila", "bla", "3la", "dial"})

_TOKEN = re.compile(r"\w+|[^\w\s]|\s+")
_ARABIC_LETTER = re.compile(r"[؀-ۿ]")
MIN_TYPO_LENGTH = 4
# Terminaisons du féminin et du pluriel, sans accents
_INFLECTIONS = ("e", "s", "x", "es", "ee", "ees")
TYPO_CUTOFF = 0.8
MAX_PHRASE_WORDS = 3
# Débuts écrits autrement mais prononcés pareil (« otoroute », « kontrole ») : même son initial
_SAME_SOUND_STARTS = (("au", "o"), ("ph", "f"), ("qu", "k"), ("c", "k"), ("q", "k"))


def initial_sound(word: str) -> str:
    """Son initial d'un mot sans accents : « autoroute » et « otoroute » → « o »."""
    for start, sound in _SAME_SOUND_STARTS:
        if word.startswith(start):
            return sound
    return word[:1]


class QueryRewriter:
    """Réécrit une question avec le lexique de la darija et le vocabulaire de la base."""

    def __init__(self, vocabulary: Iterable[str]):
        # Forme la plus fréquente de chaque mot de la base, accents compris : « vitesse »
        forms: dict[str, Counter[str]] = {}
        for word in vocabulary:
            forms.setdefault(fold(word), Counter())[word.lower()] += 1
        self._known = {folded: counts.most_common(1)[0][0] for folded, counts in forms.items()}
        # Mots de la base qui peuvent remplacer une faute, par son initial ; une faute n'est corrigée
        # que si un mot routier (domaine ou thèmes) en est proche
        self._words: dict[str, list[str]] = {}
        self._targets: dict[str, list[str]] = {}
        for folded in sorted(self._known):
            if len(folded) >= MIN_TYPO_LENGTH and folded.isalpha():
                self._words.setdefault(initial_sound(folded), []).append(folded)
                if is_in_domain(folded) or detect_themes(folded):
                    self._targets.setdefault(initial_sound(folded), []).append(folded)
        self._lexicon = {fold(key): value for key, value in (*DARIJA_LATIN.items(), *DARIJA_ARABIC.items())}

    @classmethod
    def from_texts(cls, texts: Iterable[str]) -> "QueryRewriter":
        return cls(word for text in texts for word in re.findall(r"[^\W\d_]+", text))

    def rewrite(self, text: str) -> str:
        """La question réécrite ; inchangée si elle ne contient ni darija ni faute reconnue."""
        tokens = _TOKEN.findall(text)
        words = [index for index, token in enumerate(tokens) if token[0].isalnum() or token[0] == "_"]
        output = list(tokens)
        darija = any(
            (folded := fold(tokens[index])) in self._lexicon and folded not in FUNCTION_WORDS for index in words
        )
        position = 0
        while position < len(words):
            replaced = self._replace_phrase(tokens, words, position, output)
            if replaced:
                position += replaced
                continue
            index = words[position]
            output[index] = self._replace_word(tokens[index], darija)
            position += 1
        return "".join(output)

    def _replace_phrase(self, tokens: list[str], words: list[int], position: int, output: list[str]) -> int:
        """Remplace l'expression du lexique qui commence à ce mot ; nombre de mots remplacés (0 : aucune)."""
        for size in range(min(MAX_PHRASE_WORDS, len(words) - position), 1, -1):
            first, last = words[position], words[position + size - 1]
            # Mots séparés seulement par des espaces ou une apostrophe : « l'karta grise »
            phrase = fold("".join(tokens[first : last + 1]))
            phrase = re.sub(r"\s+", " ", phrase)
            if phrase in self._lexicon:
                output[first] = self._lexicon[phrase]
                for index in range(first + 1, last + 1):
                    output[index] = ""
                return size
        return 0

    def _replace_word(self, word: str, darija: bool) -> str:
        folded = fold(word)
        if folded in self._lexicon and (darija or folded not in FUNCTION_WORDS):
            return self._lexicon[folded]
        if _ARABIC_LETTER.search(word):
            for prefix in _ARABIC_PREFIXES:
                if folded.startswith(prefix) and (rest := folded[len(prefix) :]) in self._lexicon:
                    return self._lexicon[rest]
            return word
        if folded in self._known or len(folded) < MIN_TYPO_LENGTH or not folded.isalpha():
            return word
        if any(folded.endswith(end) and folded[: -len(end)] in self._known for end in _INFLECTIONS):
            return word  # forme accordée d'un mot de la base (« autorisée » pour « autorise ») : pas une faute
        sound = initial_sound(folded)
        if not difflib.get_close_matches(folded, self._targets.get(sound, []), n=1, cutoff=TYPO_CUTOFF):
            return word
        # Le mot de la base le plus proche, même hors du domaine : « renouvler » → renouveler (0,95),
        # pas rouler (0,80), qui changerait la question
        closest = difflib.get_close_matches(folded, self._words[sound], n=1, cutoff=TYPO_CUTOFF)
        return self._known[closest[0]]
