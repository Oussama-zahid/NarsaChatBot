"""Intention d'une question : les sujets qu'elle aborde, reconnus avant la recherche.

Les mêmes règles donnent ses thèmes à chaque passage de la base (`Passage.themes`) : la
recherche peut alors préférer un passage qui traite du sujet demandé (« téléphone au
volant ») à un passage qui appartient seulement au même domaine général (une autre règle de
conduite de la même fiche).

Les thèmes sont reconnus par des expressions écrites à la main, comparées sans accents ni
majuscules, en français, en anglais et en arabe. Établies à partir des fiches et du jeu dev
(evaluation/README.md), jamais du jeu test.
"""

import hashlib
import re
from dataclasses import dataclass

from nlp.text import fold

# Thème → expressions. En lettres latines : mots entiers, sans accents (expressions régulières).
# En arabe : fragments cherchés dans le texte, qui tolèrent les préfixes collés (ال، و، ب، ل).
THEMES: dict[str, tuple[str, ...]] = {
    "distance_securite": (
        r"distances? de securite",
        r"distances? (?:minimales? )?entre (?:les |deux )?vehicules",
        r"intervalles? de securite",
        r"safe(?:ty)? distance",
        r"following distance",
        "مسافة الأمان",
        "مسافة السلامة",
    ),
    "distance_freinage": (
        r"distances? de freinage",
        r"distances? d'arret",
        r"temps de reaction",
        r"braking distance",
        r"stopping distance",
        "مسافة الكبح",
        "مسافة التوقف",
    ),
    "vitesse": (
        r"vitesses?",
        r"km/h",
        r"trop vite",
        r"speed\w*",
        "سرعة",
    ),
    # La signalisation routière, pas « l'éclairage et la signalisation » d'un véhicule (visite technique)
    "signalisation": (
        r"signalisation (?:routiere|locale|verticale|horizontale)",
        r"signaux routiers",
        r"panneaux?",
        r"marquages? (?:au sol|sur (?:la )?chaussee)",
        r"sens interdit",
        r"road signs?",
        "إشارة",
        "الإشارات",
    ),
    # Feux, stop et lignes continues : trois sujets distincts. Le Résumé de R12 les cite dans un
    # même paragraphe ; avec un seul thème, une question sur le feu rouge commençait par le STOP.
    "feux": (
        r"signalisation lumineuse",
        r"signaux lumineux",
        r"feux? (?:rouges?|orange|jaunes?|verts?|tricolores|de signalisation)",
        r"traffic (?:lights?|signals?)",
        r"red lights?",
        "الضوء الأحمر",
    ),
    "stop": (
        r"stop",
        "علامة قف",
    ),
    "lignes_continues": (
        r"lignes? (?:continues?|discontinues?)",
        r"solid lines?",
        "الخط المتصل",
    ),
    "priorite": (
        r"priorites?",
        r"prioritaires?",
        r"giratoires?",
        r"ronds?-points?",
        r"ceder le passage",
        r"right of way",
        r"give way",
        r"roundabouts?",
        "أسبقية",
        "أولوية",
    ),
    "depassement": (
        # « dépassement défectueux », mais pas « dépassement de la vitesse » ni « du délai »
        r"depassements?(?!\s+(?:de|du|des|d')\b)",
        r"doubler",
        r"overtak\w*",
    ),
    "alcool": (
        r"alcool\w*",
        r"ivresse",
        r"stupefiants?",
        r"drogues?",
        r"alcohol\w*",
        r"drunk",
        r"g/l",
        "كحول",
        "مخدر",
        "حالة سكر",
    ),
    "telephone": (
        # Le téléphone au volant, pas le numéro de téléphone d'un service
        r"telephon\w* (?:au volant|en (?:main|conduisant)|pendant la conduite)",
        r"telephoner",
        r"(?:tenu|tenir|tient) en main",
        r"mains libres",
        r"portables? au volant",
        r"phones? (?:while|when) driving",
        r"(?:mobile|cell) phones?",
        r"texting",
        "الهاتف",
        "هاتف",
    ),
    "ceinture": (
        r"ceintures?",
        r"seat ?belts?",
        "حزام",
    ),
    "casque": (
        r"casques?",
        r"helmets?",
        "خوذة",
        "الخوذة",
    ),
    "pietons": (
        r"pietons?",
        r"pedestrians?",
        "الراجلين",
        "راجل",
    ),
    # Les enfants passagers : âge pour la place avant, sièges adaptés
    "enfants": (
        r"enfants? de moins de \d+ ans",
        r"(?:sieges?|places?) (?:avant|arriere)",
        r"(?:s'asseoir|assis|monter|voyager|place) (?:a l'|en )?(?:avant|arriere|devant)",
        r"a cote du conducteur",
        r"front seats?",
        r"sieges? (?:auto|enfants?|bebes?)",
        r"rehausseurs?",
        r"child (?:seats?|restraints?)",
        r"booster seats?",
        "مقعد الطفل",
        "الأطفال",
        "طفل",
        "المقعد الأمامي",
    ),
    "assurance": (
        r"assur\w*",
        r"fgac",
        r"insur\w*",
        "تأمين",
    ),
    "accident": (
        r"accidents?",
        r"collisions?",
        r"blesses?",
        r"blessures?",
        r"victimes?",
        r"secours",
        r"secourir",
        r"constats?",
        r"delits? de fuite",
        r"homicides?",
        r"premiers gestes",
        r"injur\w*",
        r"crash\w*",
        r"first aid",
        "حادث",
        "جرحى",
        "إسعاف",
    ),
    # Sous-thème d'« accident » : les blessés et les secours. Pour « accident avec blessés »,
    # il fait passer les premiers gestes avant le constat amiable, qui parle aussi d'accident.
    "blesses_secours": (
        r"blesses?",
        r"blessures?",
        r"victimes?",
        r"secours",
        r"secourir",
        r"secouristes?",
        r"premiers (?:gestes|secours)",
        r"samu",
        r"pompiers",
        r"ambulances?",
        r"injur\w*",
        r"wounded",
        r"first aid",
        "جرحى",
        "مصاب",
        "إسعاف",
    ),
    "permis": (
        r"permis",
        r"licen[cs]es?",
        r"rokhsa\w*",
        "رخصة",
        "بيرمي",
    ),
    "sanctions": (
        r"amendes?",
        r"sanction\w*",
        r"contraventions?",
        r"delits?",
        r"peines?",
        r"prison",
        r"emprisonnement",
        r"penalit\w*",
        r"puni\w*",
        r"risque\w*",
        r"atf",
        r"\d(?:re|e) classe",
        r"retraits? de (?:\d+ )?points?",
        r"fines?",
        r"penalt\w*",
        "غرامة",
        "غرامات",
        "عقوبة",
        "مخالفة",
    ),
}
# Thème si large qu'il ne dit rien du sujet précis : « permis » apparaît dans la moitié des
# fiches. Il aide au classement, mais ne sert pas à écarter un passage.
GENERAL_THEMES = frozenset({"permis"})
# Thème qui dit ce que l'on veut savoir (la sanction), pas de quoi l'on parle : dans « Quelle
# sanction pour le téléphone au volant ? », un passage sur les sanctions de l'alcool ne répond pas.
ASPECT_THEMES = frozenset({"sanctions"})
# Thèmes qui disent de quoi parle un texte : la recomposition retire d'un paragraphe les phrases
# qui parlent d'un autre de ces sujets que ceux de la question (rag/answer.py)
SUBJECT_THEMES = frozenset(THEMES) - GENERAL_THEMES - ASPECT_THEMES
# Thèmes dont les expressions n'ont de sens que sur la route (« feu rouge », « ceinture ») : une
# question qui en contient un relève du domaine, même sans mot du vocabulaire (nlp/text.py).
ROAD_THEMES = frozenset(
    {
        "distance_securite",
        "distance_freinage",
        "vitesse",
        "signalisation",
        "feux",
        "stop",
        "lignes_continues",
        "priorite",
        "depassement",
        "telephone",
        "ceinture",
        "casque",
        "pietons",
        "enfants",
    }
)


def _compile(fragments: tuple[str, ...]) -> re.Pattern[str]:
    latin = [fragment for fragment in fragments if fragment.isascii()]
    arabic = [re.escape(fold(fragment)) for fragment in fragments if not fragment.isascii()]
    alternatives = [rf"(?<!\w)(?:{'|'.join(latin)})(?!\w)"] if latin else []
    if arabic:
        alternatives.append("|".join(arabic))
    return re.compile("|".join(alternatives))


_THEME_PATTERNS = {theme: _compile(fragments) for theme, fragments in THEMES.items()}
# Change dès qu'une expression change : l'index, qui garde les thèmes des passages, est reconstruit
THEMES_VERSION = hashlib.sha256(repr(sorted(THEMES.items())).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class QueryIntent:
    themes: frozenset[str]  # sujets reconnus dans la question

    @property
    def specific_themes(self) -> frozenset[str]:
        """Thèmes précis : ceux qui permettent de juger qu'un passage parle d'autre chose."""
        return self.themes - GENERAL_THEMES

    @property
    def required_themes(self) -> frozenset[str]:
        """Thèmes dont un passage doit traiter au moins un pour répondre : le sujet de la question
        (« téléphone »), ou à défaut l'aspect demandé (« sanctions »)."""
        return (self.specific_themes - ASPECT_THEMES) or self.specific_themes

    @property
    def is_road_question(self) -> bool:
        """Vrai si la question parle d'un sujet propre à la route (« Que signifie un feu rouge ? »)."""
        return bool(self.themes & ROAD_THEMES)


def detect_themes(text: str) -> tuple[str, ...]:
    """Thèmes présents dans le texte, dans l'ordre de THEMES."""
    folded = fold(text)
    return tuple(theme for theme, pattern in _THEME_PATTERNS.items() if pattern.search(folded))


def themes_in_order(text: str) -> list[str]:
    """Thèmes présents dans le texte, dans l'ordre de leur première apparition."""
    folded = fold(text)
    found = [(match.start(), theme) for theme, pattern in _THEME_PATTERNS.items() if (match := pattern.search(folded))]
    return [theme for _, theme in sorted(found)]


def analyze_question(text: str) -> QueryIntent:
    """Sujets de la question, reconnus avant la recherche."""
    return QueryIntent(frozenset(detect_themes(text)))
