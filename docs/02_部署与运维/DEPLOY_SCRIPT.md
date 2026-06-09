# Linux Re-deploy Script

Use [`deploy.sh`](/d:/Thinvent/02_DataDetection_V/02_DataDetection/deploy.sh) for repeat deployments on the same Linux server.

## What it does

-   Validates `.env` database settings consistency:
    -   `POSTGRES_PASSWORD == DB_PASSWORD`
    -   `POSTGRES_USER == DB_ACCOUNT`
    -   `POSTGRES_DB == DB_NAME`
-   Warns on risky DB host mapping:
    -   `POSTGRES_HOST_BIND_IP=0.0.0.0` (DB exposed to network)
    -   `POSTGRES_HOST_PORT=5432` (easy to confuse with host PostgreSQL)
-   Runs in-place upgrade:
    -   `docker compose up -d --build`
-   Waits for container health and checks app HTTP endpoint.
-   Verifies PostgreSQL identity from inside the container after deployment.
-   On failure, prints recent logs for `data_detection_postgres` and `data_detection_app`.

## Usage

```bash
cd /path/to/02_DataDetection
chmod +x deploy.sh
./deploy.sh
```

## Important

-   Keep `.env` stable between releases.
-   Do not use `docker compose down -v` for normal upgrades (it removes DB volume).
-   Recommended safe defaults in `.env`:
    -   `POSTGRES_HOST_BIND_IP=127.0.0.1`
    -   `POSTGRES_HOST_PORT=15432`
-   For DB GUI tools (DBeaver, DataGrip), connect to `127.0.0.1:15432` on the server.
-   If you intentionally need external DB access, set `POSTGRES_HOST_BIND_IP=0.0.0.0` and open firewall/security group carefully.
