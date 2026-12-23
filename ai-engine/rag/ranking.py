"""Reclassement des passages selon le sujet de la question.

La similarité des vecteurs juge la proximité générale : tous les passages d'une fiche
« vitesse, alcool, ceinture, téléphone » se ressemblent, car le titre de la fiche fait partie
du texte indexé. Pour « Quelle est la sanction pour le téléphone au volant ? », le passage
« Alcool » de cette fiche arrivait en tête. Le reclassement fait passer devant les passages
qui traitent des sujets précis de la question (thèmes, voir nlp/intent.py) :

    pertinence = similarité + W_THEME × part des thèmes précis de la question présents dans le passage

Le poids est petit : les similarités d'e5 sont tassées (écart médian de 0,01 entre les deux
premières fiches), il suffit de peu pour départager. Une question sans thème précis garde le
classement par similarité. Mesures et pistes écartées (BM25, pénalité des autres thèmes) :
evaluation/README.md.
"""

from collections.abc import Sequence

import numpy as np

from nlp.intent import QueryIntent

W_THEME = 0.02


def relevance_scores(
    similarities: np.ndarray, intent: QueryIntent, passage_themes: Sequence[Sequence[str]]
) -> np.ndarray:
    """Pertinence de chaque passage : sa similarité, plus le bonus des thèmes de la question qu'il traite."""
    asked = intent.specific_themes
    if not asked:
        return similarities
    shares = np.array([len(asked & set(themes)) / len(asked) for themes in passage_themes])
    return similarities + W_THEME * shares


def matches_intent(intent: QueryIntent, themes: Sequence[str], *, aspect_suffices: bool = False) -> bool:
    """Vrai si le passage traite du sujet de la question, ou si elle n'a pas de sujet précis.

    Les thèmes généraux (« permis ») ne comptent pas : presque tous les passages d'une question
    sur le permis les contiennent. Pour « Quelle sanction pour le téléphone au volant ? », le
    passage doit parler du téléphone : parler de sanctions ne suffit pas (nlp/intent.py), sauf
    avec `aspect_suffices`, pour un passage d'une fiche déjà retenue pour son sujet.
    """
    required = intent.specific_themes if aspect_suffices else intent.required_themes
    return not required or bool(required & set(themes))
