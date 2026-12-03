\getenv app_password APP_DB_PASSWORD
\getenv identity_password KEYCLOAK_DB_PASSWORD
SELECT format('CREATE ROLE riskdesk LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'riskdesk') \gexec
SELECT 'CREATE DATABASE riskdesk OWNER riskdesk'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'riskdesk') \gexec
SELECT format('CREATE ROLE keycloak LOGIN PASSWORD %L', :'identity_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'keycloak') \gexec
SELECT 'CREATE DATABASE keycloak OWNER keycloak'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'keycloak') \gexec
REVOKE CONNECT ON DATABASE riskdesk FROM PUBLIC;
REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;
GRANT CONNECT ON DATABASE riskdesk TO riskdesk;
GRANT CONNECT ON DATABASE keycloak TO keycloak;
