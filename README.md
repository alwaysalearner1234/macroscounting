# macroscounting


C9 Draft & Scout: see `CLAUDE.md` for architecture and draft rules.

## Verify the backend

```powershell
# Local venv (from backend/)
python -m compileall -q app tests; python -m pytest
# Same suite on the Docker image's Python 3.10 + locked deps (from repo root)
docker build --target test --build-context sampledata=./data backend
```

## Production deploy (HTTPS)

`docker-compose.prod.yml` runs the API and web app behind [Caddy](https://caddyserver.com/) on a single
hostname: the UI at `https://$DOMAIN/` and the API at `https://$DOMAIN/api/` (OpenAPI docs at `/api/docs`).
Caddy gets and renews the Let's Encrypt certificate automatically, redirects HTTP to HTTPS, and adds HSTS and
security headers. Only ports 80/443 are published; the backend and frontend are reachable only through Caddy.

1. **Server**: any Linux VM with Docker Engine + Compose plugin.
2. **DNS**: create an A (and AAAA if IPv6) record for your domain that points at the server's IP.
   The certificate can't be issued until it resolves.
3. **Harden SSH** before exposing the host (see below).
4. **Configure**: `cp .env.production.example .env`, set `DOMAIN`, `ACME_EMAIL`, and
   `JWT_SECRET=$(openssl rand -hex 32)`. The API refuses to start in production with a placeholder or short secret.
5. **Run**: `docker compose -f docker-compose.prod.yml up -d --build`
6. **Check**: `curl -I https://$DOMAIN/api/health` should return 200 with a `Strict-Transport-Security` header.

### SSH hardening (on the server)

```bash
# From your machine: create a key and install it on the server
ssh-keygen -t ed25519 -C "c9-deploy"
ssh-copy-id -i ~/.ssh/id_ed25519.pub <user>@<server>

# On the server: key-only logins, no root login (keep your current session open while testing)
sudo tee /etc/ssh/sshd_config.d/10-hardening.conf >/dev/null <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
CONF
sudo sshd -t && sudo systemctl reload ssh   # the service is `sshd` on RHEL/Fedora

# Firewall: SSH + HTTP(S) only (HTTP is needed for ACME challenges and the HTTPS redirect)
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw allow 443/udp
sudo ufw enable
```

Note: Docker-published ports bypass `ufw`. This stack publishes only 80/443, so that's fine here, but
don't add `ports:` to other services in the prod file.
