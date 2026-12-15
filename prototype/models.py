"""Install a local chat model only on the contributor's explicit request."""
import os
import re
import subprocess

import setup_node as setup
from gateway.catalog import GIB, disk_gib, manifest_size
from node_config import MODEL, private_write


def check_model(name):
    info = setup.local_api("/api/show", {"model": name})
    if info.get("remote_host") or info.get("remote_model") or "completion" not in info.get("capabilities", []):
        raise ValueError("Se necesita un modelo local de texto.")
    return info


def install(source):
    size = manifest_size(source)
    if not size:
        raise ValueError("No se pudo verificar el modelo local y su tamaño en el registro oficial de Ollama.")
    name = f"squadai-{source}-8k"
    installed = {item["name"] for item in setup.local_api("/api/tags")["models"]}
    download = source not in installed and name not in installed
    free = disk_gib()
    if download:
        print(f"Descarga estimada de {source} · {size/1e9:.2f} GB. Se reserva 1 GiB de margen.")
        if free is None:
            print("No se pudo medir el disco de Ollama. Comprueba el espacio antes de continuar.")
        elif free * GIB < size + GIB:
            raise ValueError(f"Faltan aproximadamente {(size + GIB)/GIB - free:.1f} GiB en el disco de Ollama.")
    else:
        print("Ya está instalado. Se reutilizarán los archivos locales.")
    if not setup.confirm(f"¿Preparar {source} con 8K de contexto, probarlo y compartirlo en SquadAI si funciona?"):
        return
    if download:
        subprocess.run(["ollama", "pull", source], check=True,
                       env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"})
    if name not in installed:
        check_model(source)
        result = setup.local_api("/api/create", {"model": name, "from": source,
                                 "parameters": {"num_ctx": 8192}, "stream": False}, timeout=180)
        if result.get("status") != "success":
            raise ValueError("Ollama no pudo preparar el modelo.")
    info = check_model(name)
    if not re.search(r"(?m)^\s*num_ctx\s+8192\s*$", info.get("parameters", "")):
        raise ValueError("El modelo existente no tiene 8K de contexto. Se conserva sin modificar.")
    body = {"model": name, "messages": [{"role": "user", "content": "Reply only OK."}],
            "stream": False, "max_tokens": 128}
    if name.startswith("squadai-qwen3.5:"):
        body["reasoning_effort"] = "none"
    response = setup.local_api("/v1/chat/completions", body, timeout=180)
    if response.get("model") != name or not response["choices"][0]["message"]["content"].strip():
        raise ValueError("La prueba de chat local no produjo texto. Comprueba el modelo y tu versión de Ollama.")
    path = setup.STATE / "models.txt"
    entries = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    if name != MODEL and name not in entries:
        if len(entries) >= 31:
            raise ValueError("La lista local ya contiene 31 modelos adicionales.")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        private_write(path, "\n".join([*entries, name, ""]))
    print(f"Prueba superada · {name}. Aparecerá cuando el nodo actualizado esté activo.")
    subprocess.run(["ollama", "ps"], env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"})


def main():
    source = input("Pega el identificador de Ollama del catálogo de SquadAI (Enter para salir) > ").strip()
    if not source:
        return 0
    children = []
    try:
        setup.prerequisites(remote=True)
        setup.ensure_ollama(children, subprocess.DEVNULL)
        install(source)
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"No se pudo completar la instalación. {exc}")
        return 1
    finally:
        setup.stop_children(children)
