# Deploying SatyaScan for free (Oracle Cloud Always Free)

SatyaScan used to run on Railway (paid after the trial). It now runs as a plain
Docker Compose stack on **one always-free VM**: the app plus
[Caddy](https://caddyserver.com) for automatic HTTPS. Nothing here is
Oracle-specific, so the same steps work on any Ubuntu VM (Azure, GCP, a VPS).

## Why Oracle Cloud

| Option | Cost after free period | Fit for SatyaScan |
|---|---|---|
| **Oracle Always Free – Ampere A1** | **$0 forever**: up to 4 ARM cores, 24 GB RAM, 200 GB disk | ✅ Always on, persistent disk for SQLite/Chroma, plenty of RAM for chromadb + ffmpeg |
| Azure free account | B1s VM free for 12 months only, then billed | ⚠️ Free for one year only |
| Google Cloud e2-micro | $0, but 1 GB RAM, US regions only | ⚠️ Too little memory for chromadb + ffmpeg |
| Render / Koyeb / HF Spaces free tiers | $0, but sleep when idle and have no persistent disk | ❌ Cold starts make Meta retry webhooks; the DB is wiped |

## 1. Create the VM (one time, ~15 min)

1. Sign up at <https://signup.cloud.oracle.com>. A card is required for
   identity verification only. Always Free resources are never charged unless
   you click "Upgrade to Pay As You Go". Pick a **home region** close to your
   users (e.g. *India West (Mumbai)* or *India South (Hyderabad)*). You can't
   change the home region later, and Always Free ARM capacity only exists there.
2. **Compute → Instances → Create instance**
   - Image: **Canonical Ubuntu 24.04**
   - Shape: **Ampere → VM.Standard.A1.Flex**, 2 OCPU / 12 GB is plenty
     (the Always Free limit is 4 OCPU / 24 GB in total)
   - Networking: keep "Assign a public IPv4 address" checked
   - SSH keys: upload your public key (`~/.ssh/id_ed25519.pub`) or download the generated one
   - If you get *"Out of capacity"*, try another availability domain or retry
     later. This is common for free ARM shapes.
3. **Open ports 80 and 443**: Instance → Subnet → Default Security List →
   *Add Ingress Rules*: source `0.0.0.0/0`, TCP, destination port `80,443`.

## 2. Install SatyaScan on the VM

```bash
ssh ubuntu@<PUBLIC_IP>
curl -fsSL https://raw.githubusercontent.com/Maziyaaaaay/satyascan/main/deploy/bootstrap.sh | bash
```

The script installs Docker, opens the VM's own firewall, clones the repo to
`~/satyascan` and creates `.env` with a fresh encryption key, a fresh secret
key and `DOMAIN=<your-ip>.sslip.io`. sslip.io is a free wildcard DNS name,
so HTTPS works with no domain purchase.

Then fill in the API keys:

```bash
nano ~/satyascan/.env
```

`WHATSAPP_APP_SECRET` (Meta App → *App settings → Basic → App secret*) is
**required in production**: without it the webhook rejects every request,
because unsigned requests could otherwise make the bot message anyone. At
startup the app logs a `production_provider_not_configured` error for each
missing key, so check `logs backend` after the first start.

**Moving from Railway?** Copy every variable from Railway → service → *Variables*
into `.env`, and **use Railway's `FIELD_ENCRYPTION_KEY`, not the generated one**,
or the phone numbers already stored in the database can't be decrypted. Keep the
`DOMAIN` line.

Start it:

```bash
cd ~/satyascan
sudo docker compose -f docker/docker-compose.prod.yml up -d --build
curl https://$(grep ^DOMAIN= .env | cut -d= -f2)/health    # -> {"status":"ok"}
```

The first build takes ~5–10 min. Caddy fetches the TLS certificate on the first request.

### Optional: bring the Railway data across

The SQLite DB lives on Railway's volume at `/app/data/satyascan.db`. Only
user/consent and verification history are in it. Chroma data is transient and
wiped on every boot. To keep it, take a consistent snapshot first. The app
runs SQLite in WAL mode, so copying the raw file while it's running can lose
recent writes. Using the Railway CLI on your laptop:

```bash
railway ssh -- python -c "import sqlite3;s=sqlite3.connect('/app/data/satyascan.db');d=sqlite3.connect('/tmp/snap.db');s.backup(d);d.close()"
railway ssh -- base64 /tmp/snap.db > snap.b64 && base64 -d snap.b64 > satyascan.db
scp satyascan.db ubuntu@<PUBLIC_IP>:~/satyascan/data/satyascan.db
```

Do this *before* the first `up` on the VM.
Starting fresh is also fine.

## 3. Point WhatsApp at the new server

Meta App dashboard → **WhatsApp → Configuration → Webhook → Edit**:

- Callback URL: `https://<DOMAIN>/webhook/whatsapp`
- Verify token: the same `WHATSAPP_VERIFY_TOKEN` as in `.env`

Click *Verify and save*, and make sure the `messages` field is still
subscribed. Send the number a message to confirm, then delete the Railway
service so it stops consuming credit.

## 4. Auto-deploy on every push to `main` (replaces Railway's)

`.github/workflows/deploy.yml` SSHes in and rebuilds after CI passes. Enable
it under GitHub → repo → *Settings → Secrets and variables → Actions*:

| Secret | Value |
|---|---|
| `DEPLOY_HOST` | the VM's public IP |
| `DEPLOY_USER` | `ubuntu` |
| `DEPLOY_SSH_KEY` | a private key whose public half is in the VM's `~/.ssh/authorized_keys` (make a dedicated one: `ssh-keygen -t ed25519 -f satyascan_deploy -N ""`) |

Until `DEPLOY_HOST` is set, the workflow skips itself.

## Day-2 operations

```bash
cd ~/satyascan
sudo docker compose -f docker/docker-compose.prod.yml logs -f backend   # live logs
sudo docker compose -f docker/docker-compose.prod.yml up -d             # after editing .env (restart would keep the old values)
./deploy/backup.sh                                                      # DB snapshot to ~/satyascan-backups
(crontab -l 2>/dev/null; echo "0 3 * * * $HOME/satyascan/deploy/backup.sh >/dev/null 2>&1") | crontab -
```

**Keep a copy off the VM.** `backup.sh` writes to the same disk as the data.
If the instance is lost, both go together. Periodically copy
`~/satyascan-backups` somewhere else (e.g. `scp` to your laptop, or `rclone`
to OCI Object Storage, which has 20 GB Always Free). Store your `.env`
somewhere safe too, such as a password manager. Without its
`FIELD_ENCRYPTION_KEY`, a restored database can't decrypt phone numbers.

**Custom domain later:** point an A record at the VM IP (or use a free
DuckDNS name), change `DOMAIN` in `.env`, then run `up -d`. Remember to update
the Meta webhook URL.

**Keeping the free VM:** Oracle may reclaim Always Free instances that sit
idle (under ~20% CPU/network/memory over 7 days) on free-tier-only accounts. A
live WhatsApp bot plus the daily backup normally avoids this. Upgrading the
account to Pay-As-You-Go removes the reclaim rule and still charges $0 while
you stay within the Always Free limits.
