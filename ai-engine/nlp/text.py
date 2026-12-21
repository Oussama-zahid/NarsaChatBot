"""Nettoyage du Markdown des fiches, détection simple de la langue, des salutations et du hors sujet."""

import re
import unicodedata
from typing import Literal

Language = Literal["fr", "ar", "en"]

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}")
_SPACES = re.compile(r"[ \t]+")
_WORDS = re.compile(r"\w+")

# Petits mots fréquents propres à chaque langue, pour distinguer l'anglais du français.
# Exclus car présents dans les deux langues : « a », « car », « on », « son », « fine »…
_ENGLISH_WORDS = frozenset(
    "the is are was how what which where when why who do does did can could should must my your "
    "i you we they it this that to of in for with from and or not have has need get hello hi thanks thank".split()
)
_FRENCH_WORDS = frozenset(
    "le la les un une des du de est sont comment quel quelle quels quelles quand pourquoi qui que quoi "
    "mon ma mes je tu nous vous ils elle il pour avec dans sur et ou pas faut dois peut puis bonjour merci".split()
)

# Mots de salutation, de remerciement et de politesse (français, arabe, anglais, darija en
# lettres latines). Un message composé uniquement de ces mots n'est pas une question.
_SMALL_TALK_WORDS = frozenset(
    """
    bonjour bonsoir salut coucou allo merci beaucoup bien bonne journee soiree au revoir a bientot
    ca va comment vas tu vous allez et toi ok okay daccord d accord super parfait pour ton votre aide
    hello hi hey thanks thank you very much good morning evening bye goodbye how are fine
    salam slm salamo alaikoum alikoum aleykoum labas chokran choukran shukran
    مرحبا اهلا أهلا السلام عليكم سلام شكرا جزيلا صباح مساء الخير النور كيف حالك حالكم بخير
    """.split()
)


def fold(text: str) -> str:
    """Minuscules, sans accents ni signes diacritiques : « Vérifié » → « verifie », « أ » → « ا »."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def is_small_talk(text: str) -> bool:
    """Vrai pour « Bonjour », « Merci beaucoup ! », « مرحبا، كيف حالك؟ » : rien à chercher.

    Une vraie question contient au moins un autre mot (« Bonjour, comment renouveler mon
    permis ? ») et suit le chemin normal. Les accents et signes diacritiques sont ignorés.
    """
    words = _WORDS.findall(fold(text))
    return bool(words) and all(word in _SMALL_TALK_WORDS for word in words)


# Vocabulaire des démarches routières. Une question qui n'en contient aucun mot est hors sujet,
# même si la recherche la juge proche d'une fiche : « Comment obtenir un passeport ? » obtient
# le même score qu'une vraie question (voir evaluation/README.md). Établi à partir des titres
# des fiches et du jeu dev, jamais du jeu test. Comparaison sans accents ni majuscules.
# Débuts de mots (français, anglais, darija en lettres latines) :
_DOMAIN_PREFIXES = tuple(
    """
    permis condui conduct auto voitur vehicul moto camion cyclomot tracteur remorque taxi
    immatricul plaque mutation duplicata concession dedouan douane visite techni controle
    rout vitesse radar amende contravention infraction delit alcool ceinture casque fourriere
    immobilis stationn circul roul accident assur constat pieton priorite signalisation panneau
    examen epreuve probatoire demarche procuration narsa rokhsa khadamat idarati multicanal timbre
    licen driv vehicle motor truck inspection insurance speed traffic road highway seatbelt helmet
    impound parking permit
    tomobil tonobil lpermis
    """.split()
)
# Mots courts ou ambigus en début de mot, comparés en entier. Les sigles sont ceux du lexique
# (knowledge/glossaire.yml) propres à la route : CNIE, PV ou HT ne suffisent pas à dire qu'une
# question porte sur une démarche routière.
_DOMAIN_WORDS = frozenset(
    """
    code grise point points car cars bus fine fines plate plates mre tgr ww volant
    atf ptac cneh fgac w18
    """.split()
)
# Arabe et darija en lettres arabes : fragments cherchés dans le texte, pour tolérer les
# préfixes collés au mot (ال، و، ب، ل) : « بالسيارة » contient « سيار ».
_DOMAIN_ARABIC = tuple(
    fold(fragment)
    for fragment in """
    رخص سياق سائق سيار مركب دراج شاحن حافل رمادي ترقيم فحص مخالف غرامة غرامات رادار سرعة تأمين
    محجز طرقي حادث خوذ حزام كحول مرور نارسا توكيل بيرمي كريز طوموبيل طونوبيل فيزيت
    """.split()
)


# Conseil d'achat : choisir ou comparer un produit (siège auto, GPS, pneus, voiture à acheter)
# n'est pas une démarche, même avec un mot du domaine : les fiches ne donnent ni marques ni prix
# de produits. Une question d'achat qui parle aussi d'une démarche (« J'achète une voiture
# d'occasion, quels papiers ? ») reste dans le domaine. Établi à partir du jeu dev et des
# limites connues (evaluation/README.md), jamais du jeu test2. En français seulement.
_PURCHASE = re.compile(
    r"\b(?:acheter|choisir|budget)\b|\bquelles? marques?\b"
    r"|\bmeilleure?s? (?!facon|moyen|maniere|solution|moment)\w"
    r"|\bcombien coute(?:nt)? (?:un|une|des)\b|\bprix d'une?\b"
)
_PROCEDURE_PREFIXES = tuple(
    """
    permis grise immatricul plaque mutation duplicata visite controle amende contravention
    infraction sanction point papier document piece dossier demarche procuration timbre examen
    epreuve formation ecole obligat interdi narsa assur fourriere radar occasion vend import
    """.split()
)
# « acheté », « achat » : un achat fait, donc une démarche (« achat d'une voiture d'occasion ») ;
# « acheter » seul est une question d'achat
_PROCEDURE_WORDS = frozenset({"achete", "achetee", "achetes", "achetees", "achat"})


def is_purchase_advice(text: str) -> bool:
    """Vrai si la question demande quel produit acheter ou choisir, sans parler d'une démarche."""
    plain = fold(text)
    if not _PURCHASE.search(plain):
        return False
    words = _WORDS.findall(plain)
    return not any(word in _PROCEDURE_WORDS or word.startswith(_PROCEDURE_PREFIXES) for word in words)


def is_in_domain(text: str) -> bool:
    """Vrai si le texte contient au moins un mot du vocabulaire des démarches routières."""
    plain = fold(text)
    if any(fragment in plain for fragment in _DOMAIN_ARABIC):
        return True
    return any(word in _DOMAIN_WORDS or word.startswith(_DOMAIN_PREFIXES) for word in _WORDS.findall(plain))


def first_url(markdown: str) -> str | None:
    """Premier lien Markdown du texte : la source citée pour ce passage."""
    match = _LINK.search(markdown)
    return match.group(2) if match else None


def to_plain_text(markdown: str) -> str:
    """Texte lisible sans syntaxe Markdown.

    Les liens gardent leur texte (l'URL est conservée à part, voir `first_url`).
    Les étiquettes de preuve comme [Officiel] sont gardées : elles disent ce que
    le chatbot a le droit d'affirmer (voir knowledge/README.md).
    Chaque ligne de tableau reprend les en-têtes de colonnes, pour rester
    compréhensible seule une fois le tableau découpé en passages.
    """
    return "\n".join(plain for _, plain in plain_lines(markdown) if plain)


def plain_lines(markdown: str) -> list[tuple[str, str]]:
    """Chaque ligne Markdown avec son texte brut (vide pour l'en-tête et le séparateur d'un tableau).

    Permet de retrouver de quelles lignes d'une fiche vient un passage, pour les afficher
    avec leur mise en forme d'origine.
    """
    lines: list[tuple[str, str]] = []
    header: list[str] | None = None
    for raw_line in markdown.splitlines():
        line = _ITALIC.sub(r"\1", _BOLD.sub(r"\1", _LINK.sub(r"\1", raw_line))).strip()
        if not line.startswith("|"):
            header = None
            lines.append((raw_line, _SPACES.sub(" ", line)))
        elif _TABLE_SEPARATOR.match(line):
            lines.append((raw_line, ""))  # ligne |---|---| sous les en-têtes
        elif header is None:
            header = _cells(line)  # première ligne du tableau : les en-têtes
            lines.append((raw_line, ""))
        else:
            lines.append((raw_line, _table_row(header, _cells(line))))
    return lines


def _cells(line: str) -> list[str]:
    return [_SPACES.sub(" ", cell.strip()) for cell in line.strip("|").split("|")]


def _table_row(header: list[str], cells: list[str]) -> str:
    """« | Véhicule léger | 200 DH | 70 DH | »
    → « Véhicule léger — Visite : 200 DH ; Visite complémentaire : 70 DH »."""
    details = " ; ".join(f"{name} : {value}" for name, value in zip(header[1:], cells[1:], strict=False) if value)
    return f"{cells[0]} — {details}" if details else cells[0]


def detect_language(text: str) -> Language:
    """Arabe si une bonne part des lettres est en alphabet arabe ; sinon anglais ou français.

    Volontairement simple, sans modèle de langue : on compte les petits mots propres à
    chaque langue (« the », « is », « how » contre « le », « est », « comment »). En cas
    de doute, français. Le Backend peut imposer la langue (`language` dans la requête).
    """
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return "fr"
    arabic = sum(1 for char in letters if "؀" <= char <= "ۿ")
    if arabic / len(letters) > 0.3:
        return "ar"
    words = _WORDS.findall(text.lower())
    english = sum(word in _ENGLISH_WORDS for word in words)
    french = sum(word in _FRENCH_WORDS for word in words)
    return "en" if english > french else "fr"
