# Fixed-domain production deployment

Architecture: `review network -> fixed HTTPS domain -> Caddy -> Flask + faster-whisper`.

Use an Ubuntu 22.04/24.04 VM with at least 4 vCPU and 8 GB RAM (16 GB recommended), a public IPv4 address, and inbound TCP 80/443. Point the chosen service domain A record to the VM address. Do not expose port 10000.

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin git
git clone https://github.com/dasonibinari24-coder/-.git hwaseong-ai-call-assistant
cd hwaseong-ai-call-assistant
cp .env.production.example .env
nano .env
sudo docker compose up -d --build
sudo docker compose ps
```

Set `APP_DOMAIN` and `ACME_EMAIL` in `.env`. Set `HF_TOKEN` only on the VM if speaker diarization needs it. Caddy automatically requests and renews the TLS certificate after DNS is set.

Give the exact fixed domain to the review organizer or network administrator and request HTTPS (TCP 443) allowlisting for the review period.
