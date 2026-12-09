# Raspberry Pi Setup Guide (24/7 Gateway & WoL Coordinator)

The Raspberry Pi runs 24/7 as the lightweight coordinator for authentication, job routing, and Wake-on-LAN for both brothers' PCs on the home router. **Do not run LLMs on the Raspberry Pi.**

---

## 1. Physical Connection & OS Prep

1. Connect the Raspberry Pi to your home router via **Ethernet cable** (required for stable 24/7 uptime and reliable Wake-on-LAN).
2. Update packages and install required utilities:
   ```bash
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y git python3-venv python3-pip wakeonlan ufw
   ```
3. Check your Pi model and RAM (share this in the group chat):
   ```bash
   cat /proc/device-tree/model && free -h
   ```

---

## 2. Join the Shared Tailscale Network

1. Install Tailscale:
   ```bash
   curl -fsSL [https://tailscale.com/install.sh](https://tailscale.com/install.sh) | sh
   sudo tailscale up
   ```
2. Open the printed authentication URL in a browser and sign in to the shared SquadAI tailnet.
3. Get the Pi's permanent Tailscale IP (`PI_TAILSCALE_IP`):
   ```bash
   tailscale ip -4
   ```

---

## 3. Clone SquadAI & Configure the Gateway

1. Clone the repository into `/opt/squadai` (or `~/SquadAI`):
   ```bash
   git clone [https://github.com/VitalyRuso/SquadAI.git](https://github.com/VitalyRuso/SquadAI.git) ~/SquadAI
   cd ~/SquadAI/prototype/gateway
   ```
2. Create a Python virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Generate a strong shared `AUTH_TOKEN` and create `.env`:
   ```bash
   python3 -c "import secrets; print('AUTH_TOKEN=' + secrets.token_urlsafe(32))" > .env
   cat .env
   ```
   *Save this `AUTH_TOKEN` — every GPU worker (`RTX 5070 Ti`, `RX 6950 XT`, `RX 9070 XT`, `GTX 1650`) needs it.*

---

## 4. Enable 24/7 Auto-Start (`systemd`)

> [!IMPORTANT]
> Keep Uvicorn configured with **strictly `--workers 1`** while the prototype uses in-memory GPU slot reservations.

1. Create `/etc/systemd/system/squadai-gateway.service` (replace `<PI_USER>` with your Linux username, e.g. `pi`):
   ```ini
   [Unit]
   Description=SquadAI Gateway (Prototype)
   After=network-online.target tailscaled.service
   Wants=network-online.target

   [Service]
   User=<PI_USER>
   WorkingDirectory=/home/<PI_USER>/SquadAI/prototype/gateway
   EnvironmentFile=/home/<PI_USER>/SquadAI/prototype/gateway/.env
   ExecStart=/home/<PI_USER>/SquadAI/prototype/gateway/.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
   Restart=always
   RestartSec=3

   [Install]
   WantedBy=multi-user.target
   ```
2. Enable and start the service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now squadai-gateway
   sudo systemctl status squadai-gateway
   ```
3. **Verification:** From any device in Tailscale, open `http://<PI_TAILSCALE_IP>:8000/docs` or `/health` and confirm the gateway responds.

---

## 5. Firewall & Wake-on-LAN Test (For Both Brothers' PCs)

1. Restrict port `8000` so only Tailscale devices can reach the gateway:
   ```bash
   sudo ufw allow in on tailscale0 to any port 8000 proto tcp
   sudo ufw allow ssh
   sudo ufw enable
   ```
2. Once both brothers enable Wake-on-LAN on their PCs and give you their MAC addresses, test waking them from the Pi:
   ```bash
   # Test waking Brother #1 (RTX 5070 Ti)
   wakeonlan <BROTHER1_MAC_ADDRESS>

   # Test waking Brother #2 (RX 6950 XT)
   wakeonlan <BROTHER2_MAC_ADDRESS>
   ```