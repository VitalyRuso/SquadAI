"""Opt-in llama.cpp layer split over private loopback SSH forwards."""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import threading
import time

import setup_node as setup
from node_config import DIST_PORT, MODEL, load_json, private_write

BIN = setup.ROOT / "data" / "llama" / "b13357"
GPU = r"(CUDA|Vulkan|Metal|ROCm|SYCL)[0-9]+"
SESSION = setup.STATE / "distributed.json"


def binary(name):
    exe = name + (".exe" if os.name == "nt" else "")
    if (BIN / exe).is_file():
        return str(BIN / exe)
    path = shutil.which(exe)
    if not path:
        raise ValueError(f"Falta {name} con RPC. Instala llama.cpp b13357 en {BIN}. Ver prototype/DISTRIBUTED.md.")
    return path


def active_session():
    import psutil
    try:
        # A dead launcher or a recycled PID must not keep an old session advertised.
        if time.time() - SESSION.stat().st_mtime > 20:
            return None
        data = load_json(SESSION)
    except FileNotFoundError:
        return None
    if (not re.fullmatch(r"dist-[A-Za-z0-9][A-Za-z0-9_.:+-]{0,132}", data.get("model", ""))
            or not re.fullmatch(r"[0-9]+(?:\+[0-9]+){1,4} MiB", data.get("weights", ""))
            or type(data.get("pid")) is not int or data["pid"] <= 0):
        raise ValueError("Invalid distributed session")
    return data if psutil.pid_exists(data["pid"]) else None


def model_file(source):
    path = Path(source).expanduser()
    if path.suffix.lower() == ".gguf" and path.is_file():
        label = path.stem
    else:
        info = setup.local_api("/api/show", {"model": source})
        match = re.search(r"^FROM (.+)$", info.get("modelfile", ""), re.M)
        if not match or info.get("remote_host") or info.get("remote_model") or "completion" not in info.get("capabilities", []):
            raise ValueError("Se necesita un modelo local de texto GGUF.")
        path = Path(match[1].strip().strip('"'))
        label = source.removeprefix("squadai-").removesuffix("-8k")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+-]{0,132}", label):
        raise ValueError("Usa un nombre de modelo simple, sin espacios ni directorios.")
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("Este archivo no contiene un modelo GGUF.")
    return path.resolve(), "dist-" + label


def command(server, path, model, split, device):
    parts = split.split(",")
    if not 2 <= len(parts) <= 5 or any(not re.fullmatch("[1-9][0-9]{0,2}", p) for p in parts):
        raise ValueError("Indica entre 2 y 5 pesos positivos separados por comas, por ejemplo 80,20.")
    if not re.fullmatch(GPU, device):
        raise ValueError("Selecciona el identificador de una GPU local, por ejemplo CUDA0.")
    peers = range(len(parts) - 1)
    return [server, "--host", "127.0.0.1", "--port", str(DIST_PORT), "--no-webui", "--cors-origins", "localhost",
            "-m", str(path), "--alias", model, "--rpc", ",".join(f"127.0.0.1:{50052+i}" for i in peers),
            "--device", ",".join([device] + [f"RPC{i}" for i in peers]), "--split-mode", "layer",
            "--tensor-split", split, "-ngl", "all", "--fit", "off", "-c", "8192", "-np", "1",
            "--reasoning", "off", "--verbosity", "4"]


def chat_check(model):
    conn = http.client.HTTPConnection("127.0.0.1", DIST_PORT, timeout=90)
    try:
        body = {"model": model, "messages": [{"role": "user", "content": "Reply only OK."}], "max_tokens": 24}
        conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
        reply = json.load(conn.getresponse())
        if reply.get("model") != model or not reply["choices"][0]["message"]["content"].strip():
            raise ValueError("El modelo repartido no devolvió texto.")
    finally:
        conn.close()


def allocations(lines, devices):
    # shortcut: b13357 reports actual placement on stderr. Fail closed if its format changes.
    sizes = {}
    for line in lines:
        match = re.search(r"load_tensors:\s+(\w+)(?:\[[^]]+\])? model buffer size =\s+([0-9.]+) MiB", line)
        if match:
            sizes[match[1]] = round(float(match[2]))
        if "listening on http://" in line:
            if all(sizes.get(d, 0) > 0 for d in devices):
                return "+".join(str(sizes[d]) for d in devices) + " MiB"
            raise ValueError("No se pudo verificar el reparto en todos los dispositivos.")
    raise ValueError("Falló la carga. Comprueba los túneles, la memoria y la versión de llama.cpp.")


def run(args, model):
    devices = args[args.index("--device") + 1].split(",")
    child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
    try:
        weights = allocations(child.stdout, devices)
        # Drain logs without saving chat content or blocking the inference process.
        def drain():
            for _ in child.stdout:
                pass
        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        chat_check(model)
        if child.poll() is not None:
            raise ValueError("Se perdió la conexión con el motor.")
        private_write(SESSION, json.dumps({"pid": child.pid, "model": model, "weights": weights}))
        try:
            print(f"Modelo verificado · {model} · pesos local + remotos {weights}. Selecciónalo en el chat. Ctrl+C para volver a Ollama.", flush=True)
            while child.poll() is None:
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.utime(SESSION)
            raise ValueError("Se cerró el motor distribuido. Se recuperará el nodo habitual.")
        finally:
            SESSION.unlink(missing_ok=True)
    finally:
        setup.stop_children([child])
        child.stdout.close()


def main(action):
    print("RPC experimental. Solo entre equipos de confianza mediante SSH. Los participantes pueden inspeccionar datos del chat.")
    if action == "aportar":
        peer = binary("ggml-rpc-server")
        print("El control de pausa del chat y la detección de juegos no detienen este proceso. Detén la sesión con Ctrl+C.")
        device = setup.ask("Un único dispositivo (CUDA0, Vulkan0, Metal0 o CPU)", "CUDA0")
        if device != "CPU" and not re.fullmatch(GPU, device):
            raise ValueError("Indica un solo dispositivo.")
        if setup.confirm("¿Ceder este dispositivo a un equipo de confianza hasta pulsar Ctrl+C?"):
            return subprocess.call([peer, "-H", "127.0.0.1", "-p", "50052", "-d", device])
        return 0
    import node_service
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(("127.0.0.1", DIST_PORT)) == 0:
            raise ValueError("El puerto del motor ya está ocupado. Cierra la sesión anterior.")
    if not node_service.running():
        raise ValueError("Arranca primero el nodo vinculado en segundo plano.")
    server = binary("llama-server")
    subprocess.run([server, "--list-devices"], check=True)
    device = setup.ask("GPU local", "CUDA0")
    path, model = model_file(setup.ask("Modelo instalado en Ollama o ruta de un archivo GGUF", MODEL))
    print("Un túnel SSH por colaborador, desde el puerto local 50052 en adelante. Un dispositivo por túnel.")
    split = setup.ask("Pesos relativos en orden local y colaboradores", "90,10").replace(" ", "")
    args = command(server, path, model, split, device)
    if setup.confirm(f"¿Cargar {model} y sustituir temporalmente los modelos del nodo si supera la prueba?"):
        print("Cargando y verificando el reparto. Puede tardar varios minutos.", flush=True)
        run(args, model)
    return 0
