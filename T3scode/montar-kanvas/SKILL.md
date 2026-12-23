---
name: montar-kanvas
description: Monta Kanvas (el tablero de tareas de XMihura, github.com/XMihura/Kanvas) en el proyecto actual y lo abre en el navegador integrado de T3 Code. Si el proyecto no lo tiene, lo instala; si ya lo tiene, lo inicia y lo abre. Úsalo cuando el usuario pida montar, instalar, iniciar, arrancar o abrir Kanvas o "el canvas de Mihura". No lo uses para gestionar las tareas del tablero; de eso se encarga el skill `kanvas` del propio proyecto.
---

# Montar Kanvas

Resultado esperado: el tablero de este proyecto abierto en una pestaña de T3 Code.

Ejecuta todo desde la raíz del proyecto (`git rev-parse --show-toplevel`; si no es un repositorio git, la carpeta actual).

## 1. Comprobar el comando `kanvas`

Ejecuta `kanvas -h`. Si no existe:

- Con `uv` disponible: `uv tool install kanvas-board`. Si después sigue sin encontrarse, usa `uvx kanvas-board` en lugar de `kanvas` en todos los pasos.
- Sin `uv`: pide permiso al usuario para instalarlo (https://docs.astral.sh/uv/) y espera su respuesta.

El paquete es `kanvas-board`. El paquete `kanvas` de npm es otro proyecto.

## 2. Instalarlo en el proyecto, si falta

Está instalado si existen `kanvas.json` y `.agents/skills/kanvas/kanvas.py` en la raíz. Si están los dos, pasa al punto 3 sin ejecutar `init`.

Si falta alguno, ejecuta `kanvas init .`. No sobrescribe archivos del proyecto. Si ya había un `AGENTS.md`, puede imprimir una línea para añadirle: enséñasela al usuario, no la añadas por tu cuenta.

## 3. Iniciar el servidor

Un único servidor Kanvas atiende los tableros de todos los proyectos. No detengas uno que ya esté en marcha.

Arranca `serve` como proceso independiente, para que no bloquee el turno ni muera con él. Usa siempre `--no-open`, que evita abrir el navegador del sistema.

Windows (PowerShell):

```powershell
Start-Process kanvas -ArgumentList 'serve','--no-open' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden
Start-Sleep 3
```

macOS y Linux:

```bash
nohup kanvas serve --no-open >/dev/null 2>&1 &
sleep 3
```

Después, obtén la URL ejecutando esto en primer plano, con un límite de unos 15 segundos:

```
kanvas serve --no-open
```

Como el servidor ya está en marcha, termina enseguida e imprime `Opened in the Kanvas already running: http://127.0.0.1:<puerto>/<proyecto>/`. Usa esa URL tal cual: ni el puerto ni el nombre son siempre los esperados.

Si el comando no termina, el proceso independiente no llegó a arrancar: córtalo, busca el error y no sigas al punto 4.

## 4. Abrirlo en T3 Code

Llama a `preview_open` (herramienta MCP de T3 Code; puede aparecer como `mcp__t3-code__preview_open` y cargarse bajo demanda) con el puerto y la ruta de la URL:

```json
{ "target": { "kind": "environment-port", "port": 8765, "path": "/mi-proyecto/" } }
```

Comprueba con `preview_status` que la pestaña ha cargado el tablero de este proyecto y déjala abierta.

Si no tienes `preview_open`, no estás en T3 Code: da la URL al usuario y dile que no se ha podido abrir dentro.

## 5. Informar

Di si lo has instalado o ya estaba, la URL y, si lo has instalado, qué archivos ha creado. No hagas commit de esos archivos salvo que el usuario lo pida.

En un worktree, `kanvas.json` es una copia aparte de la del proyecto principal. Avisa si estás en uno.
