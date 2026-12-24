"""Tests de la base : propriété des conversations, persistance, pannes, connexion à SQL Server."""

import pytest
from sqlalchemy import create_mock_engine, text
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.engine import STARTUP_ATTEMPTS, STARTUP_PAUSE_S, create_db_engine, create_tables, database_url
from app.db.models import Base
from tests.conftest import _build_client, register

CONVERSATIONS = "/api/conversations"
CHAT = "/api/chat/message"


def test_a_user_never_reaches_the_conversations_of_another(client):
    """`client` est Sara ; Omar connaît pourtant les identifiants exacts."""
    sara = client.post(CHAT, json={"message": "Question de Sara"}).json()
    omar = register(client, "omar@example.ma")
    conversation = f"{CONVERSATIONS}/{sara['conversation_id']}"

    assert client.get(CONVERSATIONS, headers=omar).json() == {"conversations": []}
    refused = [
        client.get(f"{conversation}/messages", headers=omar),
        client.delete(conversation, headers=omar),
        client.put(f"{conversation}/messages/{sara['message']['id']}/feedback", headers=omar, json={"rating": "down"}),
        client.post(CHAT, headers=omar, json={"message": "Q", "conversation_id": sara["conversation_id"]}),
    ]
    assert [response.status_code for response in refused] == [404] * 4

    messages = client.get(f"{conversation}/messages").json()["messages"]
    assert [m["content"] for m in messages][:1] == ["Question de Sara"]
    assert (len(messages), messages[1]["feedback"]) == (2, None)


def test_data_survives_a_restart(settings, fake_ai, tmp_path):
    settings.database_url = f"sqlite:///{tmp_path / 'narsa.db'}"
    with _build_client(settings, fake_ai) as before:
        headers = register(before, "sara@example.ma")
        before.post(CHAT, headers=headers, json={"message": "ما هي وثائق رخصة السياقة؟"})

    with _build_client(settings, fake_ai) as after:
        conversations = after.get(CONVERSATIONS, headers=headers).json()["conversations"]
        assert [c["title"] for c in conversations] == ["ما هي وثائق رخصة السياقة؟"]
        messages = after.get(f"{CONVERSATIONS}/{conversations[0]['id']}/messages", headers=headers).json()["messages"]
        assert [m["role"] for m in messages] == ["user", "assistant"]
        assert messages[0]["created_at"].endswith("Z")  # l'heure garde son fuseau


def test_database_failure_gives_503_without_details(anonymous, monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise OperationalError("SELECT secret FROM users", {}, Exception("connexion perdue"))

    headers = register(anonymous, "sara@example.ma")
    monkeypatch.setattr(anonymous.app.state.conversation_store, "list_all", fail)

    response = anonymous.get(CONVERSATIONS, headers=headers)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "secret" not in response.text + caplog.text


def test_health_reports_the_database(anonymous, monkeypatch):
    def fail():
        raise OperationalError("SELECT 1", {}, Exception("connexion perdue"))

    assert anonymous.get("/api/chat/health").json()["services"]["database"]["status"] == "up"

    monkeypatch.setattr(anonymous.app.state.db_engine, "connect", fail)
    data = anonymous.get("/api/chat/health").json()
    assert data["status"] == "degraded"
    assert data["services"]["database"]["status"] == "down"


def test_sql_server_url_accepts_any_password():
    settings = Settings(_env_file=None, db_host="sqlserver", db_port=1433, db_password="p@ss/wo:rd#1")

    url = database_url(settings)

    assert (url.drivername, url.host, url.port, url.database) == ("mssql+pymssql", "sqlserver", 1433, "NarsaChatbot")
    assert url.password == "p@ss/wo:rd#1"
    assert "p@ss" not in str(create_db_engine(settings).url)


def test_sql_server_tables_store_arabic():
    """Sous SQL Server, seul NVARCHAR garde l'arabe : aucune colonne ne doit être en VARCHAR."""
    statements = []
    engine = create_mock_engine("mssql+pymssql://", lambda sql, *_, **__: statements.append(sql))
    Base.metadata.create_all(engine, checkfirst=False)
    ddl = "\n".join(str(sql.compile(dialect=engine.dialect)) for sql in statements)

    assert "NVARCHAR" in ddl
    assert " VARCHAR" not in ddl
    assert " DATETIME " not in ddl


def test_creating_tables_twice_keeps_the_data(settings):
    engine = create_db_engine(settings)
    create_tables(engine)
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO users VALUES ('u1', 'Sara', 's@x.ma', 'h', 'citizen', '2026-01-01', NULL)")
        )
    create_tables(engine)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT COUNT(*) FROM users")) == 1


def _refuse_connections(monkeypatch, refusals: int) -> list[float]:
    """La base refuse les `refusals` premières connexions. Renvoie les pauses faites entre deux essais."""
    pauses: list[float] = []
    remaining = iter(range(refusals))

    def create_all(engine):
        if next(remaining, None) is not None:
            raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))

    monkeypatch.setattr(Base.metadata, "create_all", create_all)
    monkeypatch.setattr("app.db.engine.time.sleep", pauses.append)
    return pauses


def test_startup_waits_for_a_database_that_is_still_starting(settings, monkeypatch, caplog):
    pauses = _refuse_connections(monkeypatch, refusals=2)

    create_tables(create_db_engine(settings))

    assert pauses == [STARTUP_PAUSE_S, STARTUP_PAUSE_S]
    assert "essai 2/10" in caplog.text


def test_startup_fails_when_the_database_never_answers(settings, monkeypatch):
    pauses = _refuse_connections(monkeypatch, refusals=STARTUP_ATTEMPTS)

    with pytest.raises(OperationalError):
        create_tables(create_db_engine(settings))
    assert len(pauses) == STARTUP_ATTEMPTS - 1


def test_missing_jwt_secret_is_reported(fake_ai, caplog):
    settings = Settings(_env_file=None, database_url="sqlite://")
    with _build_client(settings, fake_ai):
        pass
    assert "JWT_SECRET absent" in caplog.text


@pytest.mark.parametrize("secret", ["db_password", "jwt_secret", "admin_signup_code"])
def test_secrets_are_hidden_when_settings_are_printed(secret):
    value = "valeur-secrete-de-plus-de-32-caracteres"
    assert value not in repr(Settings(_env_file=None, **{secret: value}))
