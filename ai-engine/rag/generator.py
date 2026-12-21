"""Rédaction de la réponse par Claude, à partir des seuls passages retrouvés.

Facultative : sans clé d'API (`LLM_API_KEY` vide), l'AI Engine reste en mode extractif et cite
les passages tels quels. Si un appel échoue (réseau, quota, délai, refus du modèle), le moteur
revient aussi à la réponse extractive : une question reçoit toujours une réponse.

Claude renvoie une sortie structurée (`GeneratedAnswer`, validée par le SDK) : la réponse, les
fiches qu'il a utilisées (elles deviennent les sources), et s'il a pu répondre. Il peut ainsi
écarter une question hors sujet que ni le seuil ni le vocabulaire du domaine n'ont rejetée
(« Quelle voiture acheter avec 100 000 DH ? », voir evaluation/README.md).
"""

import logging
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


def create_generator(settings: Settings) -> ClaudeGenerator | None:
    """Générateur Claude si une clé est configurée ; sinon None (mode extractif).

    La clé est passée explicitement : le service n'utilise jamais une clé ou une connexion
    trouvée ailleurs sur la machine (variable ANTHROPIC_API_KEY, profil `ant auth login`).
    """
    if settings.llm_api_key is None:
        logger.info("Aucune clé LLM_API_KEY : réponses en mode extractif (passages cités)")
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
