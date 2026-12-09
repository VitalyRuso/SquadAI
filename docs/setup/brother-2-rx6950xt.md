# Node 03 Setup Guide — Brother #2 (`AMD RX 6950 XT 16 GB`)

Your PC handles everyday reasoning (`SMART`), **Legal Pro**, and document workloads whenever you are not gaming. On Windows, using the **Vulkan** backend of `llama.cpp` gives fast RDNA2 inference with standard AMD Adrenalin drivers—no ROCm installation required.

---

## 1. Install Tailscale

1. Download and install **Tailscale for Windows** from [tailscale.com/download](https://tailscale.com/download).
2. Sign in to the shared SquadAI tailnet.
3. Open **PowerShell** and check your Tailscale IP (`NODE3_TAILSCALE_IP`):
   ```powershell
   tailscale ip -4
   ```

---

## 2. Start the Local Inference Server (`llama.cpp` Vulkan)

1. Make sure your AMD Adrenalin drivers are up to date.
2. Download the latest Windows **Vulkan** release of `llama.cpp` (`llama-...-bin-win-vulkan-x64.zip`) from [github.com/ggml-org/llama.cpp/releases](https://github.com/ggml-org/llama.cpp/releases) and extract it to `D:\AI\llama-cpp`.
3. Download a 16 GB VRAM GGUF model into `D:\AI\models\` (for example `Qwen3-14B-Q4_K_M.gguf`).
4. Start `llama-server.exe` bound to `0.0.0.0:8080` so the Raspberry Pi can reach it over Tailscale:
   ```powershell
   cd D:\AI\llama-cpp
   .\llama-server.exe -m D:\AI\models\Qwen3-14B-Q4_K_M.gguf --host 0.0.0.0 --port 8080 -ngl 99 -c 8192
   ```
5. **Verification:** Open `http://<NODE3_TAILSCALE_IP>:8080/v1/models` in a browser on another Tailscale device and verify it returns JSON with your model name.

---

## 3. Lock Port `8080` to Tailscale Only (Windows Firewall)

Run **PowerShell as Administrator** so your LLM server is never exposed outside your private Tailscale network:

```powershell
New-NetFirewallRule -DisplayName "SquadAI LLM (Tailscale Only)" -Direction Inbound -Protocol TCP -LocalPort 8080 -RemoteAddress 100.64.0.0/10 -Action Allow
```

---

## 4. Configure & Run the SquadAI Node Worker

1. Clone the repository and set up the worker environment:
   ```powershell
   git clone [https://github.com/VitalyRuso/SquadAI.git](https://github.com/VitalyRuso/SquadAI.git) D:\SquadAI
   cd D:\SquadAI\prototype\node-worker
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Create `D:\SquadAI\prototype\node-worker\.env` with the Raspberry Pi IP and shared token:
   ```ini
   GATEWAY_URL=http://<PI_TAILSCALE_IP>:8000
   NODE_ID=brother2-rx6950xt
   NODE_NAME=RX 6950 XT
   GPU_MODEL=RX 6950 XT
   LOCAL_LLM_URL=[http://127.0.0.1:8080](http://127.0.0.1:8080)
   NODE_ENDPOINT_URL=http://<NODE3_TAILSCALE_IP>:8080
   AUTH_TOKEN=<SHARED_TOKEN_FROM_PI>
   GPU_THRESHOLD=35
   ```
3. Start the worker:
   ```powershell
   .\.venv\Scripts\python.exe worker.py
   ```
   *(If Windows AMD performance counters need explicit mode selection, test `worker.py --mode online` when idle and switch to Gaming Mode before launching heavy games.)*

---

## 5. Enable Wake-on-LAN (So the Raspberry Pi Can Wake Your PC)

1. **BIOS:** Reboot into BIOS → enable **Power On By PCI-E / Onboard LAN** (and disable **ErP Ready** if enabled).
2. **Windows Device Manager:**
   - Open *Device Manager → Network adapters → Right-click your Ethernet/Wi-Fi adapter → Properties*.
   - Under **Power Management**, check *"Allow this device to wake the computer"* and *"Only allow a magic packet to wake the computer"*.
   - Under **Advanced**, enable **Wake on Magic Packet**.
3. **Get your MAC address** in PowerShell and share it with your brother for the Raspberry Pi:
   ```powershell
   getmac /v
   ```