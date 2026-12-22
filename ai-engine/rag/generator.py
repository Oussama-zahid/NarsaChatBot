"""Rédaction de la réponse par un modèle de langage, à partir des seuls passages retrouvés.

Deux modèles possibles, tous deux facultatifs : Claude (clé `LLM_API_KEY`) ou un modèle local
servi par Ollama (`OLLAMA_URL`), gratuit, où la question ne quitte pas la machine. Sans l'un ni
l'autre, l'AI Engine reste en mode extractif et cite les passages tels quels. Si un appel échoue
(réseau, quota, délai, refus du modèle, réponse écartée), le moteur revient aussi à la réponse
extractive : une question reçoit toujours une réponse.

Le modèle renvoie une sortie structurée (`GeneratedAnswer`) : la réponse, les fiches qu'il a
utilisées (elles deviennent les sources), et s'il a pu répondre. Il peut ainsi écarter une
question hors sujet que ni le seuil ni le vocabulaire du domaine n'ont rejetée
(« Quelle voiture acheter avec 100 000 DH ? », voir evaluation/README.md).
"""

import json
import logging
import re
import urllib.request
from collections.abc import Sequence
from typing import Protocol

import anthropic
from pydantic import BaseModel, Field

from config import Settings
from nlp.text import Language
from rag.answer import RetrievedPassage
from rag.fiches import is_official

logger = logging.getLogger(__name__)

# Si le modèle décline la requête pour une raison de sécurité, l'API la relance elle-même sur
# le modèle de repli recommandé pour ce cas (`fallbacks="default"`), au lieu de renvoyer un refus.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

LANGUAGE_NAMES: dict[Language, str] = {"fr": "français", "ar": "arabe", "en": "anglais"}

# Identique à chaque requête : la question et les passages vont dans le message de l'usager
SYSTEM_PROMPT = """\
Tu es l'assistant de la NARSA, l'Agence nationale de la sécurité routière du Maroc. Tu aides les \
usagers dans leurs démarches : permis de conduire, carte grise, visite technique, Code de la \
route, services de la NARSA.

Tu reçois des passages tirés des fiches de la base de connaissances NARSA, puis la question de \
l'usager. Des usagers s'appuient sur tes réponses pour leurs démarches : une erreur peut leur \
faire perdre du temps ou de l'argent. Réponds donc uniquement à partir de ces passages, sans \
jamais les compléter par tes propres connaissances.

- Si les passages ne contiennent pas la réponse à la question posée, mets `answered` à false et \
laisse `answer` vide : ne remplace jamais la réponse attendue par des informations générales sur le \
sujet. S'ils n'y répondent qu'en partie, réponds à cette partie et dis clairement ce que la base ne \
précise pas.
- Un passage proche du sujet n'est pas forcément pertinent : une autre règle de conduite, une autre \
démarche ou la sanction d'une autre infraction ne répond pas à la question. Ignore ces passages, \
même s'ils te sont fournis.
- Commence par la réponse directe, en une ou deux phrases. Viennent ensuite les détails utiles : \
une liste numérotée pour les étapes, une liste à puces pour les pièces à fournir, les montants et \
les délais en gras. Les références juridiques (articles de loi, décrets) ne viennent qu'à la fin.
- Écris pour un usager sans connaissances juridiques : phrases courtes, mots simples. Si sa question \
emploie des termes techniques ou juridiques, tu peux être plus précis.
- Explique en quelques mots chaque sigle ou terme juridique à sa première apparition, par exemple \
« ATF (amende que l'on paie tout de suite pour éviter un procès) ».
- Quand cela aide à comprendre, ajoute un court exemple concret (« Par exemple : … ») construit \
uniquement avec les faits des passages : n'invente ni montant, ni délai, ni règle.
- Respecte le niveau de preuve indiqué dans les passages : [Officiel] s'affirme ; [Texte \
reproduit] s'affirme, mais un montant tiré de ce texte est « à vérifier » ; [Secondaire] est \
indicatif ; [Annoncé] n'est jamais présenté comme une règle en vigueur ; [Contradictoire] : \
donne les deux versions et oriente vers Ask NARSA.
- N'invente aucune disposition juridique : ni article, ni règle, ni montant, ni délai absent des \
passages. Ne déduis jamais le montant d'une démarche à partir de celui d'une autre.
- Distingue les obligations légales (ce qu'impose la loi ou un décret, et sa sanction) des conseils \
pratiques (bonnes pratiques, guides) : ne présente jamais un conseil comme une obligation.
- Pour un montant, un délai ou une réforme récente, invite à vérifier sur khadamatnarsa.ma ou \
auprès d'Ask NARSA.
- Après chaque information, indique entre crochets la fiche qui l'appuie, par exemple [C5]. \
Mets dans `used_documents` les identifiants des seules fiches qui appuient ta réponse.
- Termine par une ligne « Sources : » avec les liens des seuls passages qui appuient ta réponse \
(attribut `lien`), en Markdown [nom du site](adresse), les sources officielles (`officiel="oui"`) \
d'abord.
- Rédige dans la langue demandée, même si les passages sont en français : 200 mots au plus, du \
Markdown simple (gras, listes), sans titre.
"""


class GeneratedAnswer(BaseModel):
    """Format imposé à la réponse de Claude (sortie structurée)."""

    answered: bool = Field(description="true si les passages permettent de répondre, au moins en partie")
    answer: str = Field(description="La réponse en Markdown ; vide si answered vaut false")
    used_documents: list[str] = Field(description='Identifiants des fiches utilisées, par exemple ["C5"]')


class AnswerGenerator(Protocol):
    def generate(
        self,
        question: str,
        passages: Sequence[RetrievedPassage],
        language: Language,
        previous_question: str | None = None,
    ) -> GeneratedAnswer | None:
        """Réponse rédigée, ou None si elle n'a pas pu être obtenue (le moteur cite alors les passages)."""
        ...


def build_user_message(
    question: str,
    passages: Sequence[RetrievedPassage],
    language: Language,
    previous_question: str | None = None,
) -> str:
    """Passages balisés (fiche, titre, section, lien), puis la question et la langue de la réponse."""
    blocks = "\n\n".join(
        f'<passage fiche="{item.passage.document_id}" titre="{item.passage.document_label}" '
        f'section="{item.passage.section}"{_link(item.passage.url)}>\n{item.passage.text}\n</passage>'
        for item in passages
    )
    lines = [f"<passages>\n{blocks}\n</passages>", ""]
    if previous_question:
        # Une relance (« Et pour une moto ? ») n'a de sens qu'avec la question qui la précède
        lines.append(f"Question précédente de l'usager : {previous_question}")
    lines.append(f"Question : {question}")
    lines.append(f"Langue de la réponse : {LANGUAGE_NAMES[language]}")
    return "\n".join(lines)


def _link(url: str | None) -> str:
    """Attributs du lien d'un passage : Claude cite les sources officielles en premier."""
    return f' lien="{url}" officiel="{"oui" if is_official(url) else "non"}"' if url else ""


class ClaudeGenerator:
    def __init__(self, client: anthropic.Anthropic, model: str, effort: str, max_tokens: int):
        self.client = client
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def generate(
        self,
        question: str,
        passages: Sequence[RetrievedPassage],
        language: Language,
        previous_question: str | None = None,
    ) -> GeneratedAnswer | None:
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": build_user_message(question, passages, language, previous_question)}
                ],
                output_format=GeneratedAnswer,
                output_config={"effort": self.effort},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except (anthropic.AnthropicError, ValueError) as error:
            # ValueError : sortie qui ne respecte pas le format (pydantic.ValidationError en hérite)
            logger.warning("Génération par Claude impossible, réponse extractive : %s", error)
            return None
        # refusal : le modèle (et son repli) a décliné ; max_tokens : sortie tronquée
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            logger.warning("Réponse de Claude inutilisable (%s), réponse extractive", response.stop_reason)
            return None
        return response.parsed_output


# Consignes du modèle local : celles de Claude, resserrées. Un modèle de 8 milliards de paramètres
# les suivait mal (réponses deux fois trop longues, donc au-delà du délai) ; trop brèves, il ne
# répondait plus que « Non ». Pas de ligne « Sources » : l'interface affiche déjà les sources, et
# leurs adresses coûtent des secondes. Variantes comparées : evaluation/README.md.
LOCAL_SYSTEM_PROMPT = """\
Tu es l'assistant de la NARSA, l'Agence nationale de la sécurité routière du Maroc. Tu aides les \
usagers dans leurs démarches : permis de conduire, carte grise, visite technique, Code de la \
route.

Tu reçois des passages tirés des fiches de la base de connaissances NARSA, puis la question de \
l'usager. Une erreur peut lui faire perdre du temps ou de l'argent : réponds uniquement à partir \
de ces passages, sans jamais les compléter par tes propres connaissances.

- Si les passages ne contiennent pas la réponse à la question posée, mets `answered` à false et \
laisse `answer` vide. S'ils n'y répondent qu'en partie, réponds à cette partie et dis ce que la \
base ne précise pas.
- Un passage proche du sujet n'est pas forcément pertinent : une autre règle, une autre démarche \
ou la sanction d'une autre infraction ne répond pas à la question. Ignore ces passages.
- Lis attentivement les passages avant de répondre : la réponse doit dire exactement ce qu'ils \
disent, y compris les conditions (en agglomération ou non, selon l'âge, selon le véhicule).
- Commence par une phrase complète qui répond directement à la question, puis donne les détails \
utiles : une liste numérotée pour les étapes, une liste à puces pour les pièces à fournir, les \
montants et les délais en gras.
- Entre 40 et 150 mots, sans titre. Pas de liens ni de ligne « Sources » : l'application affiche \
les sources à part.
- Phrases courtes, mots simples ; explique en quelques mots un sigle ou un terme juridique.
- Recopie les montants, délais et articles exactement comme dans les passages. N'invente aucun \
chiffre, ne déduis jamais un montant d'un autre.
- Respecte le niveau de preuve des passages : [Annoncé] n'est jamais une règle en vigueur ; un \
montant [Texte reproduit] ou [Secondaire] est « à vérifier sur khadamatnarsa.ma ».
- Après chaque information, indique entre crochets la fiche qui l'appuie (attribut `fiche`), par \
exemple [C5], et mets ces fiches dans `used_documents`.
- Rédige dans la langue demandée (arabe : arabe standard), même si les passages sont en français.
"""

# Réponse de 120 mots au plus : 1 024 tokens suffisent, et une boucle de répétition s'arrête vite.
# Le contexte par défaut d'Ollama tronquerait les consignes et les passages : 8 192 tokens.
# Température basse et graine fixe : réponse proche des passages, mesures reproductibles.
OLLAMA_OPTIONS = {"num_ctx": 8192, "num_predict": 1024, "temperature": 0.2, "seed": 42}
# Le modèle reste en mémoire entre deux questions : le charger prend plusieurs secondes
OLLAMA_KEEP_ALIVE = "2h"
# Premier chargement du modèle depuis le disque, au démarrage du service (1 min 40 mesurée)
OLLAMA_WARM_UP_TIMEOUT = 300.0


class OllamaGenerator:
    """Modèle local servi par Ollama (API /api/chat), avec les consignes et le format de Claude.

    Un petit modèle se trompe plus souvent que Claude : sa réponse est écartée, et la réponse
    extractive donnée à la place, si elle contient un nombre absent des passages et de la
    question, ou si une question en arabe reçoit une réponse sans un mot d'arabe.
    """

    # Sa réponse est suivie des extraits exacts des fiches utilisées : il lit parfois mal un passage
    cites_extracts = True

    def __init__(self, base_url: str, model: str, timeout: float):
        self.url = base_url.rstrip("/") + "/api/chat"
        self.model = model
        self.timeout = timeout

    def generate(
        self,
        question: str,
        passages: Sequence[RetrievedPassage],
        language: Language,
        previous_question: str | None = None,
    ) -> GeneratedAnswer | None:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
                {"role": "user", "content": build_user_message(question, passages, language, previous_question)},
            ],
            # Sortie structurée : Ollama contraint le texte produit à ce schéma JSON
            "format": GeneratedAnswer.model_json_schema(),
            "stream": False,
            # Pas de raisonnement préalable (modèles « thinking ») : la réponse tient dans le délai
            "think": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": OLLAMA_OPTIONS,
        }
        try:
            body = self._post(payload, self.timeout)
            if body.get("done_reason", "stop") != "stop":
                # « length » : réponse coupée, donc JSON incomplet
                raise ValueError(f"réponse interrompue ({body.get('done_reason')})")
            generated = GeneratedAnswer.model_validate_json(body["message"]["content"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            # OSError : serveur absent ou délai dépassé ; ValueError : JSON ou format invalide
            logger.warning("Génération par le modèle local impossible, réponse extractive : %s", error)
            return None
        problem = check_generated(generated, question, passages, language, previous_question)
        if problem:
            logger.warning("Réponse du modèle local écartée (%s), réponse extractive", problem)
            return None
        return without_unknown_references(generated, passages)

    def warm_up(self) -> None:
        """Charge le modèle en mémoire dès le démarrage : la première question n'attend pas.

        Avec les options des questions : une autre taille de contexte forcerait Ollama à le recharger.
        """
        payload = {"model": self.model, "messages": [], "keep_alive": OLLAMA_KEEP_ALIVE, "options": OLLAMA_OPTIONS}
        try:
            self._post(payload, OLLAMA_WARM_UP_TIMEOUT)
        except (OSError, ValueError) as error:
            logger.warning("Modèle local %s non chargé au démarrage : %s", self.model, error)
            return
        logger.info("Modèle local %s chargé", self.model)

    def _post(self, payload: dict, timeout: float) -> dict:
        request = urllib.request.Request(
            self.url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)


_ARABIC_LETTER = re.compile(r"[؀-ۿ]")
# Chiffres qui ne sont pas des données : liens, renvois aux fiches ([C5], G10), numéros de liste
_NOT_DATA = re.compile(
    r"\]\([^)]*\)|https?://\S+|\b[A-Z]{1,2}\d{1,2}\b|^\s*\d+[.)]\s|(?<!\S)\d{1,2}[.)]\s+(?=[A-ZÀ-Ý\u0600-\u06FF])",
    re.MULTILINE,
)
# Nombre, avec ses espaces de milliers (« 1 400 ») et sa partie décimale (« 0,20 »)
_NUMBER = re.compile(r"\d+(?:[   ]\d{3})*(?:,\d{3}(?!\d))*(?:[.,]\d+)?")
# « 3,500 kg » dans une réponse en anglais : virgule des milliers (les fiches écrivent « 3 500 »,
# et n'ont aucun nombre décimal à trois chiffres après la virgule) ; « 0,500 » reste un décimal
_THOUSANDS_COMMA = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+")
# Chiffres arabes orientaux (٢٠٠) : comparés aux chiffres des fiches (200)
_EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# « trois mois » dans une fiche autorise « 3 mois » dans la réponse (« neuf » : surtout un adjectif)
_NUMBER_WORDS = {
    "deux": "2",
    "trois": "3",
    "quatre": "4",
    "cinq": "5",
    "six": "6",
    "sept": "7",
    "huit": "8",
    "dix": "10",
}


def numbers_in(text: str) -> set[str]:
    """Les nombres d'un texte, sous une forme comparable : « 1 400 » → 1400, « 0,20 » → 0.2."""
    text = _NOT_DATA.sub(" ", text.translate(_EASTERN_DIGITS))
    numbers = set()
    for raw in _NUMBER.findall(text):
        number = re.sub(r"[   ]", "", raw)
        number = number.replace(",", "") if _THOUSANDS_COMMA.fullmatch(number) else number.replace(",", ".")
        numbers.add(number.rstrip("0").rstrip(".") if "." in number else number)
    words = set(re.findall(r"[a-zé]+", text.lower()))
    return numbers | {digit for word, digit in _NUMBER_WORDS.items() if word in words}


def check_generated(
    generated: GeneratedAnswer,
    question: str,
    passages: Sequence[RetrievedPassage],
    language: Language,
    previous_question: str | None = None,
) -> str | None:
    """Raison d'écarter une réponse rédigée, ou None si elle peut être donnée.

    Un montant, un délai ou un article qui n'apparaît ni dans les passages ni dans la question
    a été inventé : c'est l'erreur la plus grave pour un usager qui prépare sa démarche.
    """
    if not generated.answered:
        return None
    if language == "ar" and not _ARABIC_LETTER.search(generated.answer):
        return "question en arabe, réponse sans arabe"
    known = numbers_in(" ".join([question, previous_question or ""]))
    for item in passages:
        known |= numbers_in(f"{item.passage.document_label} {item.passage.section} {item.passage.text}")
    invented = sorted(numbers_in(generated.answer) - known)
    return f"nombres absents des passages : {', '.join(invented)}" if invented else None


_REFERENCE = re.compile(r" ?\[([A-Z]{1,2}\d{1,2})\]")


def without_unknown_references(generated: GeneratedAnswer, passages: Sequence[RetrievedPassage]) -> GeneratedAnswer:
    """Retire les renvois à des fiches qui n'ont pas été transmises ([C3] écrit au lieu de [R2])."""
    known = {item.passage.document_id for item in passages}
    answer = _REFERENCE.sub(lambda match: match.group(0) if match.group(1) in known else "", generated.answer)
    used = [document for document in generated.used_documents if document in known]
    return generated.model_copy(update={"answer": answer, "used_documents": used})


def create_generator(settings: Settings) -> AnswerGenerator | None:
    """Générateur Claude si une clé est configurée, sinon modèle local si OLLAMA_URL l'est, sinon None.

    La clé est passée explicitement : le service n'utilise jamais une clé ou une connexion
    trouvée ailleurs sur la machine (variable ANTHROPIC_API_KEY, profil `ant auth login`).
    """
    if settings.llm_api_key is None:
        if settings.ollama_url:
            logger.info("Réponses rédigées par le modèle local %s (Ollama)", settings.ollama_model)
            return OllamaGenerator(settings.ollama_url, settings.ollama_model, settings.llm_timeout)
        logger.info("Ni LLM_API_KEY ni OLLAMA_URL : réponses en mode extractif (passages cités)")
        return None
    client = anthropic.Anthropic(
        api_key=settings.llm_api_key.get_secret_value(),
        timeout=settings.llm_timeout,
        # Pas de nouvel essai : un deuxième appel dépasserait le délai du Backend, et la
        # réponse extractive est déjà une solution de repli
        max_retries=0,
    )
    logger.info("Réponses rédigées par %s (effort %s)", settings.llm_model, settings.llm_effort)
    return ClaudeGenerator(client, settings.llm_model, settings.llm_effort, settings.llm_max_tokens)
