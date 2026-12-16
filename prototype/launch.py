"""Open the shared chat. Only enroll this PC at the user's request."""

import http.client
import json
import re
import subprocess
import sys
import webbrowser

from node_config import MODEL, PUBLIC_GATEWAY, private_write, validate_invite
import setup_node


def claim(code):
    code = code.lower().replace(" ", "").replace("-", "")
    if not re.fullmatch("[a-f0-9]{16}", code):
        raise ValueError("Usa el código de Vincular PC, distinto del código de acceso al chat.")
    server = http.client.HTTPSConnection(PUBLIC_GATEWAY.removeprefix("https://"), timeout=15)
    try:
        server.request("POST", "/api/pair/claim", json.dumps({"code": code}), {"Content-Type": "application/json"})
        response = server.getresponse()
        if response.status == 403:
            raise ValueError("Código de vinculación incorrecto o caducado. Genera otro en la web.")
        if response.status != 200:
            raise ValueError("No se pudo vincular el equipo. Comprueba la red y el límite de equipos.")
        invite = json.loads(response.read(65536))
        request = {"version": 2, "model": MODEL, "node_id": invite["node_id"], "name": "PC", "gpu_label": "GPU"}
        return validate_invite(invite, request)
    finally:
        server.close()


def main():
    if sys.argv[1:] in (["distribuir"], ["aportar"]):
        import distributed
        try:
            return distributed.main(sys.argv[1])
        except (subprocess.SubprocessError, IndexError, AttributeError) as exc:
            raise ValueError(f"No se pudo iniciar llama.cpp. {exc}") from exc
    if sys.argv[1:] == ["modelos"]:
        import models
        return models.main()
    print(f"SquadAI   {PUBLIC_GATEWAY}", flush=True)
    webbrowser.open(PUBLIC_GATEWAY + "/")
    state = setup_node.STATE
    pending = state / "pairing.json"
    if (state / "invite.json").exists() and not pending.exists():
        import node_service
        if node_service.running():
            print("Nodo en ejecución. Puedes pausar las tareas desde la web.")
            return 0
        if not setup_node.confirm("Este PC ya está vinculado. ¿Arrancar también el nodo?"):
            return 0
        args = ["--background"] if (state / "service.json").exists() else ["--run"]
    else:
        print("Para usar solo el chat puedes cerrar esta ventana. Compartir la GPU es opcional.")
        if pending.exists():
            if not setup_node.confirm("¿Continuar la instalación pendiente del nodo?"):
                return 0
        else:
            if (state / "request.json").exists():
                print("Hay un alta previa pendiente. Continúa con setup_node.py para conservar tu identidad.")
                return 0
            code = input("Para aportar cómputo, pulsa Vincular PC en la web y pega aquí el código (Enter para salir): ").strip()
            if not code:
                return 0
            setup_node.prerequisites(remote=True)
            state.mkdir(parents=True, exist_ok=True, mode=0o700)
            private_write(pending, json.dumps(claim(code)))
        args = ["--invite", str(pending)]
    result = subprocess.run([sys.executable, str(setup_node.ROOT / "setup_node.py"), *args])
    if result.returncode == 0:
        pending.unlink(missing_ok=True)
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nSe cerró el asistente.")
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException) as exc:
        print(f"No se pudo iniciar el nodo. {exc}", file=sys.stderr)
        raise SystemExit(1)
