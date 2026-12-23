// Test de charge du chatbot avec k6 : la pile complète, par Nginx, comme le navigateur.
//
//   docker compose --profile load run --rm k6
//   docker compose --profile load run --rm -e CHAT_USERS=5 k6
//
// Deux scénarios en même temps, une minute :
// - navigation : jusqu'à 30 utilisateurs qui rouvrent l'application (session, conversations) ;
// - questions  : CHAT_USERS utilisateurs qui posent une question, lisent, puis recommencent.
//   Avec le modèle local, un seul GPU rédige une réponse à la fois : c'est lui qui limite.
//
// Le test échoue (code 99) si un seuil est dépassé. Il crée un seul compte, « charge-k6@example.com »,
// et supprime ses conversations à la fin : elles ne restent pas dans les statistiques.

import { check, sleep } from 'k6'
import http from 'k6/http'
import { Counter, Trend } from 'k6/metrics'

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080/api'
const CHAT_USERS = Number(__ENV.CHAT_USERS || 2)

// Au-delà de 30 s, le Frontend abandonne la question
const FRONTEND_TIMEOUT_MS = 30000

const QUESTIONS = [
  'Combien coûte la visite technique ?',
  'Comment renouveler mon permis de conduire ?',
  "Quel est l'âge minimum pour passer le permis B ?",
  'Quelle est la vitesse maximale sur autoroute ?',
  'Comment changer le propriétaire d’une carte grise ?',
  'Quelle est la sanction pour le téléphone au volant ?',
  'كم عدد النقاط في رخصة السياقة بالنقط؟',
  'Où se trouve le bon restaurant du quartier ?', // hors sujet : le chatbot doit refuser
]

const answerTime = new Trend('answer_time', true)
const draftedAnswers = new Counter('answers_drafted_by_model')
const extractiveAnswers = new Counter('answers_without_model')

export const options = {
  scenarios: {
    navigation: {
      executor: 'ramping-vus',
      exec: 'browse',
      stages: [
        { duration: '15s', target: 30 },
        { duration: '35s', target: 30 },
        { duration: '10s', target: 0 },
      ],
    },
    questions: { executor: 'constant-vus', exec: 'ask', vus: CHAT_USERS, duration: '60s', gracefulStop: '30s' },
  },
  thresholds: {
    checks: ['rate>0.99'],
    http_req_failed: ['rate<0.01'],
    'http_req_duration{scenario:navigation}': ['p(95)<1000'],
    answer_time: [`p(95)<${FRONTEND_TIMEOUT_MS}`],
  },
}

const json = { headers: { 'Content-Type': 'application/json' } }

/** Un seul compte pour tout le test : créé la première fois, réutilisé ensuite. */
export function setup() {
  const email = 'charge-k6@example.com'
  const password = 'mot-de-passe-du-test-de-charge'
  // 409 : le compte existe déjà, c'est normal à partir du deuxième test
  const registered = http.post(
    `${BASE_URL}/auth/register`,
    JSON.stringify({ full_name: 'Test de charge', email, password }),
    { ...json, responseCallback: http.expectedStatuses(201, 409) },
  )
  const session =
    registered.status === 201
      ? registered
      : http.post(`${BASE_URL}/auth/login`, JSON.stringify({ email, password }), json)
  if (!session.json('access_token')) throw new Error(`Connexion impossible : ${session.status} ${session.body}`)
  return { headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${session.json('access_token')}` } }
}

export function browse(auth) {
  const responses = http.batch([
    ['GET', `${BASE_URL}/auth/me`, null, auth],
    ['GET', `${BASE_URL}/conversations`, null, auth],
  ])
  check(responses, { 'session et conversations : 200': (all) => all.every((r) => r.status === 200) })
  sleep(1)
}

export function ask(auth) {
  const question = QUESTIONS[Math.floor(Math.random() * QUESTIONS.length)]
  const response = http.post(`${BASE_URL}/chat/message`, JSON.stringify({ message: question }), {
    ...auth,
    timeout: FRONTEND_TIMEOUT_MS,
  })
  answerTime.add(response.timings.duration)
  const answered = check(response, {
    'question : 200': (r) => r.status === 200,
    'réponse non vide': (r) => r.status === 200 && r.json('message.content').length > 0,
  })
  if (answered) {
    const drafted = response.json('message.trace.answer_mode') === 'generative'
    ;(drafted ? draftedAnswers : extractiveAnswers).add(1)
  }
  sleep(2)
}

export function teardown(auth) {
  const { conversations } = http.get(`${BASE_URL}/conversations`, auth).json()
  http.batch(conversations.map(({ id }) => ['DELETE', `${BASE_URL}/conversations/${id}`, null, auth]))
}
