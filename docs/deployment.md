# Deployment

`docker-compose.yml` runs the whole system on one computer or server.

> **Not yet built or run with Docker.** The development computer has no Docker. The backend
> services were run without it, using the commands and settings from these files, and the
> web page was tested under the security policy in `nginx.conf`. The images, nginx and the
> connections between containers have not been tested. The `containers` job in
> `.github/workflows/ci.yml` tests them, once this code is on GitHub.

| Container | Job | Reachable from |
|---|---|---|
| `web` | nginx: serves the web app and forwards `/api` | this computer, port 8080 |
| `api` | FastAPI | `web` only |
| `worker` | Runs the agents and sends approved emails | nothing |
| `migrate` | Updates the database tables, then exits | nothing |
| `db` | PostgreSQL 18 | the backend containers only |

Only `worker` receives the AI key and the SMTP password.

## Try it on your computer

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` to a long random password of
   letters and digits.
2. To sign in with the demo accounts, also set `COMPOSE_APP_ENV=development`.
3. Start everything:

   ```sh
   docker compose up --build --detach
   ```

4. For the demo accounts and enquiries:

   ```sh
   docker compose run --rm api python -m app.db.seed
   ```

5. Open <http://localhost:8080>.

Without an AI key everything runs except the agents, and the app says so.

## Put it on a server

You need a Linux server with Docker and a domain name that points to it.

1. **Settings.** Create `.env` as above, but leave out `COMPOSE_APP_ENV` so that the server
   runs in production mode. That mode refuses demo accounts, hides the API docs and sends
   the session cookie over HTTPS only.
2. **HTTPS.** Signing in needs it. Port 8080 is open to the server itself only, so put an
   HTTPS proxy on the same server. With [Caddy](https://caddyserver.com), which gets the
   certificate by itself, the whole configuration is:

   ```text
   flowpilot.example.com {
       reverse_proxy 127.0.0.1:8080
   }
   ```

   Another proxy must pass `Host` unchanged, or the API refuses every change as coming from
   another site. It must also set `X-Forwarded-For` to the visitor's address, replacing any
   value the visitor sent, because the login limit counts by address.
3. **Email.** `EMAIL_BACKEND=file` sends nothing: approved emails are saved in the `mail`
   volume. To send them, use `smtp` and fill in `EMAIL_FROM` and the `SMTP_` settings.
4. **AI.** Set the key in `.env`. On Gemini's free tier Google may use what is sent to
   improve its products, so do not use it with real customers.
5. **Start** with `docker compose up --build --detach`, open the site and create an account.
   Anyone who can open the site can register, but sees only their own new workspace.

**Do not publish port 8080 to the internet** by removing `127.0.0.1` from
`docker-compose.yml`. Traffic would be unencrypted and visitors could fake their address.

## Look after it

| Task | Command |
|---|---|
| See what is running | `docker compose ps` |
| Read the logs | `docker compose logs --follow api worker` |
| Update, after `git pull` | `docker compose up --build --detach` |
| Run more agents at once | `docker compose up --detach --scale worker=3` |
| Back up the database | `docker compose exec -T db pg_dump -U flowpilot -Fc flowpilot > flowpilot.dump` |
| Restore a backup | `docker compose exec -T db pg_restore -U flowpilot -d flowpilot --clean --if-exists < flowpilot.dump` |

- Updating runs new migrations first. Back up beforehand: there is no automatic way back.
- Stop `api` and `worker` before restoring. A restore replaces the current data.
- `docker compose down` keeps the data. **Adding `--volumes` deletes the database.**
- `POSTGRES_PASSWORD` is stored when the database is first created. Changing it in `.env`
  later does not change the database's password, and the backend can no longer connect.
- `/api/health/ready` returns 200 when the API can reach the database. It does not cover
  the worker; the app shows a warning when no worker has reported for a minute.
