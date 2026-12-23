-- Base et compte de l'application. Les tables sont créées par le Backend (backend/app/db/models.py).
-- $(DB_PASSWORD) est lu par sqlcmd dans l'environnement du conteneur.
SET NOCOUNT ON;

IF DB_ID(N'NarsaChatbot') IS NULL
    CREATE DATABASE NarsaChatbot;
GO

-- La page d'administration peut lire pendant que les citoyens écrivent, sans attente
IF EXISTS (SELECT 1 FROM sys.databases WHERE name = N'NarsaChatbot' AND is_read_committed_snapshot_on = 0)
    ALTER DATABASE NarsaChatbot SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE;
GO

-- Le Backend n'utilise jamais « sa » : son compte n'a de droits que sur cette base
IF SUSER_ID(N'narsa_app') IS NULL
    CREATE LOGIN narsa_app WITH PASSWORD = N'$(DB_PASSWORD)', DEFAULT_DATABASE = NarsaChatbot;
ELSE
    ALTER LOGIN narsa_app WITH PASSWORD = N'$(DB_PASSWORD)';
GO

USE NarsaChatbot;
GO

IF USER_ID(N'narsa_app') IS NULL
    CREATE USER narsa_app FOR LOGIN narsa_app;
ALTER ROLE db_owner ADD MEMBER narsa_app;
GO
