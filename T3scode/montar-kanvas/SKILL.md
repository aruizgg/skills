---
name: montar-kanvas
description: Monta Kanvas (el tablero de tareas de XMihura, github.com/XMihura/Kanvas) en el proyecto actual y lo abre en el navegador integrado de T3 Code. Si el proyecto no lo tiene, lo instala; si ya lo tiene, lo inicia y lo abre. Úsalo cuando el usuario pida montar, instalar, iniciar, arrancar o abrir Kanvas o "el canvas de Mihura". No lo uses para gestionar las tareas del tablero; de eso se encarga el skill `kanvas` del propio proyecto.
---

# Montar Kanvas

Resultado esperado: el tablero de este proyecto abierto en una pestaña de T3 Code.

Ejecuta todo desde la raíz del proyecto (`git rev-parse --show-toplevel`; si no es un repositorio git, la carpeta actual).

## 1. Comprobar el comando `kanvas`

Búscalo sin ejecutarlo: `Get-Command kanvas` en PowerShell, `command -v kanvas` en macOS y Linux. Si no existe:

- Con `uv` disponible: `uv tool install kanvas-board`. Si después sigue sin encontrarse, usa `uvx kanvas-board` en lugar de `kanvas` en todos los pasos.
- Sin `uv`: pide permiso al usuario para instalarlo (https://docs.astral.sh/uv/) y espera su respuesta.

El paquete es `kanvas-board`. El paquete `kanvas` de npm es otro proyecto.

## 2. Instalarlo en el proyecto, si falta

Está instalado si existen `kanvas.json` y `.agents/skills/kanvas/kanvas.py` en la raíz. Si están los dos, pasa al punto 3 sin ejecutar `init`.

Si falta alguno, ejecuta `kanvas init .`. No sobrescribe archivos del proyecto. Si ya había un `AGENTS.md`, puede imprimir una línea para añadirle: enséñasela al usuario, no la añadas por tu cuenta.

## 3. Iniciar el servidor

Un único servidor Kanvas atiende los tableros de todos los proyectos. No detengas uno que ya esté en marcha.

Este bloque pregunta primero si ya hay uno. Solo si no contesta ninguno arranca `serve`, como proceso independiente para que no muera con el turno, y espera lo justo hasta que responda. Ejecútalo entero, en una sola llamada y con un límite de 40 segundos.

Windows (PowerShell):

```powershell
function Test-Kanvas {
  $puertos = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port | Where-Object { $_ -ge 8765 -and $_ -le 8784 } | Sort-Object -Unique
  foreach ($p in $puertos) { try { if ((Invoke-RestMethod "http://127.0.0.1:$p/api/boards" -TimeoutSec 2).kanvas) { return $true } } catch {} }
  return $false
}
$listo = Test-Kanvas
if (-not $listo) {
  Start-Process kanvas -ArgumentList 'serve','--no-open' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden
  $limite = (Get-Date).AddSeconds(20)
  while (-not ($listo = Test-Kanvas) -and (Get-Date) -lt $limite) { Start-Sleep -Milliseconds 300 }
}
if ($listo) { kanvas serve --no-open } else { 'ERROR: Kanvas no ha arrancado' }
```

macOS y Linux:

```bash
kanvas_listo() {
  for p in $(seq 8765 8784); do
    curl -s -m 2 "http://127.0.0.1:$p/api/boards" | grep -q '"kanvas"' && return 0
  done
  return 1
}
if ! kanvas_listo; then
  nohup kanvas serve --no-open >/dev/null 2>&1 &
  for _ in $(seq 40); do kanvas_listo && break; sleep 0.3; done
fi
if kanvas_listo; then kanvas serve --no-open; else echo 'ERROR: Kanvas no ha arrancado'; fi
```

Con un servidor en marcha, `kanvas serve --no-open` no arranca otro: le pasa este tablero, termina enseguida e imprime `Opened in the Kanvas already running: http://127.0.0.1:<puerto>/<proyecto>/`. Usa esa URL tal cual: ni el puerto ni el nombre son siempre los esperados.

Si sale `ERROR`, busca la causa y no sigas al punto 4.

## 4. Abrirlo en T3 Code

Llama a `preview_open` (herramienta MCP de T3 Code; puede aparecer como `mcp__t3-code__preview_open` y cargarse bajo demanda) con el puerto y la ruta de la URL:

```json
{ "target": { "kind": "environment-port", "port": 8765, "path": "/mi-proyecto/" } }
```

Comprueba en su respuesta que la pestaña ha cargado el tablero de este proyecto y déjala abierta. Llama a `preview_status` solo si la respuesta no lo deja claro.

Si no tienes `preview_open`, no estás en T3 Code: da la URL al usuario y dile que no se ha podido abrir dentro.

## 5. Informar

Di si lo has instalado o ya estaba, la URL y, si lo has instalado, qué archivos ha creado. No hagas commit de esos archivos salvo que el usuario lo pida.

En un worktree, `kanvas.json` es una copia aparte de la del proyecto principal. Avisa si estás en uno.
