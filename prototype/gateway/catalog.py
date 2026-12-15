"""Public Ollama metadata only. Never send node inventory or chat credentials upstream."""
import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

SEARCH = "https://ollama.com/search?c=local&o=newest"
# Download sizes in decimal GB from the Ollama library, for offline browsing.
BASE = {"qwen3.5:9b": 7.6, "qwen3.5:4b": 4.0, "qwen2.5-coder:7b": 4.7, "qwen3.5:27b": 20}
GIB = 1024**3


def disk_gib():
    directory = os.getenv("OLLAMA_MODELS")
    system = Path("/usr/share/ollama/.ollama/models")
    try:
        path = system if system.is_dir() else Path.home() / ".ollama/models"
        if directory:
            path = Path(directory).expanduser()
        return shutil.disk_usage(path).free // GIB
    except OSError:
        return None


def read_public(url):
    with urlopen(url, timeout=4) as response:
        return response.read(1_000_000)


def manifest_size(source):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,62}:[a-z0-9][a-z0-9._-]{0,46}", source):
        return None
    name, tag = source.split(":")
    if "cloud" in tag:
        return None
    try:
        manifest = json.loads(read_public(f"https://registry.ollama.ai/v2/library/{name}/manifests/{tag}"))
        layers = manifest["layers"]
        if not any(layer["mediaType"] == "application/vnd.ollama.image.model" for layer in layers):
            return None
        size = sum(layer["size"] for layer in layers)
        return size if 0 < size < 4096 * GIB else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def catalog():
    recent = {}
    try:
        page = read_public(SEARCH).decode("utf-8")
        # shortcut: Ollama publishes this ordering as HTML. Keep the offline list if markup changes.
        sources = []
        for card in page.split("</li>"):
            match = re.search(r'href="/library/([a-z0-9][a-z0-9._-]{0,62})"', card)
            if not match or re.search(r">(audio|embedding|decision|cloud)<", card):
                continue
            sources.append(match[1] + ":latest")
        sources = list(dict.fromkeys(sources))[:10]
        with ThreadPoolExecutor(max_workers=5) as pool:
            recent = {key: size for key, size in zip(sources, pool.map(manifest_size, sources)) if size}
    except (OSError, ValueError):
        pass
    items = [{"source": key, "model": f"squadai-{key}-8k", "bytes": size, "recent": key in recent}
             for key, size in {**recent, **{k: int(v*1e9) for k, v in BASE.items()}}.items()]
    return {"items": items, "source": SEARCH, "checked": int(time.time()) if recent else None}
