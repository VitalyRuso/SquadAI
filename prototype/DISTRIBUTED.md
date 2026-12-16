# Repartir un modelo entre PCs de confianza

SquadAI puede ejecutar una conversación con las capas de un GGUF repartidas entre una GPU principal y de uno a cuatro colaboradores. Los participantes necesitan la misma compilación compatible de [llama.cpp con RPC](https://github.com/ggml-org/llama.cpp/blob/b13357/tools/rpc/README.md). El coordinador sigue reservando un único nodo, el principal. Solo ese equipo necesita el archivo del modelo.

**Uso experimental.** RPC carece de autenticación propia. Úsalo solo en máquinas de confianza, preferiblemente aisladas y en la misma red privada. Cualquier proceso con acceso a los puertos locales podría usar estos servicios. Nunca publiques los puertos 50052–50055 o 11439 en la LAN, Internet o Cloudflare. Los participantes pueden inspeccionar datos de la inferencia. Activar un nodo normal no autoriza a otros usuarios a iniciar el reparto.

## Preparación

1. Actualiza la rama en ambos PCs. En el principal, configura el nodo vinculado en segundo plano y reinícialo tras actualizar según [los controles del nodo](NODE_SETUP.md#background-controls). Espera a que aparezca en el chat compartido. El lanzador de prueba individual de localhost usa Ollama por separado.
2. En cada equipo extrae la [versión b13357](https://github.com/ggml-org/llama.cpp/releases/tag/b13357) para tu sistema y GPU en `prototype/data/llama/b13357/`, o incluye los ejecutables en PATH. Conserva las bibliotecas junto a los ejecutables. Instala el entorno CUDA compatible si tu paquete lo requiere. Comprueba con `llama-server --list-devices` y `ggml-rpc-server --help`. Se validó en Linux con CUDA y CPU remota. Para compilar desde el código fuente activa `-DGGML_RPC=ON` junto con el backend de la GPU.
3. Deja libre memoria en los equipos. Por ejemplo, si el modelo sigue en memoria en Ollama, comprueba `ollama ps` y usa `ollama stop nombre-del-modelo` cuando nadie lo esté utilizando. Pausa el nodo normal del auxiliar si también comparte su GPU para evitar atender dos trabajos a la vez.

## Una sesión

1. En el PC auxiliar ejecuta `./squadai aportar` o en Windows `.\run aportar`. Elige un solo dispositivo, por ejemplo CUDA0, Metal0, Vulkan0 o CPU. Confirma la cesión solo para esta sesión. El proceso está limitado a 127.0.0.1. Si usas CPU, vigila la RAM libre, ya que el proceso puede detectar más memoria de la disponible.
2. En una terminal del principal, crea un túnel con una cuenta SSH autorizada del auxiliar. Verifica la clave de host por un canal de confianza. Mantén abierta la terminal.

   ```sh
   ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -L 127.0.0.1:50052:127.0.0.1:50052 usuario@equipo-auxiliar
   ```

   Para cada PC adicional abre otro túnel sustituyendo solo el **primer** 50052 por 50053, 50054 o 50055, en orden. Cada auxiliar debe ofrecer un solo dispositivo. Si prefieres conectar desde el auxiliar con SSH inverso, mantén ambos extremos restringidos a loopback y deshabilita GatewayPorts en el servidor SSH.
3. En otra terminal del principal ejecuta `./squadai distribuir` o `.\run distribuir`. Elige la GPU local y el nombre de un modelo de texto local de Ollama o la ruta de un único archivo GGUF de confianza. El nombre del archivo debe ser sencillo, sin espacios. Si el servicio de Ollama usa otra cuenta y no puedes leer el archivo, usa un GGUF accesible a tu usuario. No se descargan modelos.
4. Introduce los pesos relativos en orden local y después túneles. Prueba `90,10` con CPU auxiliar, `50,50` con dos GPU de memoria libre similar o `4,3,3` con tres equipos. Estos valores guían la división por capas. El tamaño de cada capa y los búferes de cálculo y contexto afectan al uso de memoria. El catálogo estima si hay suficiente VRAM para probar. No conoce la velocidad de la red ni los permisos de cada colaborador.
5. Tras verificar los pesos por dispositivo y generar texto, el nodo cambia temporalmente de Ollama a llama.cpp con 8192 tokens de contexto y una solicitud a la vez. En [SquadAI](https://squadai-network.pages.dev/) abre **Modelo** y elige **Distribuido**. El monitor muestra los MiB de pesos en el orden de los dispositivos. La velocidad puede bajar, sobre todo con CPU o Wi-Fi. Las transferencias iniciales pueden tardar minutos. Las respuestas largas siguen sujetas al tiempo límite del coordinador.
6. Para terminar pulsa Ctrl+C primero en el principal, luego en el túnel y en el auxiliar. La pausa web evita nuevas asignaciones al principal. No descarga el modelo ni detiene el proceso del auxiliar, que requiere cierre manual. Si un túnel se corta durante la sesión, la pérdida puede detectarse en la siguiente petición. Cierra la sesión, repara el túnel y repite. Al volver a Ollama elige el modelo normal en el chat que usaba el distribuido. El modelo guardado nunca se sustituye automáticamente.
