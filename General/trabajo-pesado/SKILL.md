---
name: trabajo-pesado
description: Evita saturar la CPU y la RAM del equipo. Úsalo antes de lanzar simulaciones, entrenamientos, suites de tests completas o compilaciones largas, de repartir trabajo entre varios agentes en paralelo, o de buscar en toda la carpeta de usuario o en binarios grandes. También si los comandos empiezan a agotar su tiempo sin motivo claro.
---

# Trabajo pesado

Varios agentes comparten este equipo y ninguno ve lo que lanzan los demás. Mide antes de lanzar y deja sitio.

## 1. Mide

En T3 Code, `t3_environment_read` da la CPU y la RAM libre. Fuera de T3 Code:

```powershell
$so = Get-CimInstance Win32_OperatingSystem
"CPU {0}% de {1} hilos, {2:n1} GB de RAM libres" -f (Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average, $env:NUMBER_OF_PROCESSORS, ($so.FreePhysicalMemory/1MB)
```

En Linux: `nproc; uptime; free -h`. En macOS: `sysctl -n hw.ncpu; uptime; memory_pressure | tail -1`.

## 2. Decide cuánto lanzar

- **Con sitio:** usa como mucho los hilos menos 2, y no más procesos de los que caben en la RAM libre dejando 2 GB. Si no sabes cuánta RAM gasta uno, lanza uno solo y mídelo.
- **CPU por encima del 85 % o menos de 3 GB libres:** un solo proceso pesado. Si ya hay otro en marcha, espera a que acabe o pregunta al usuario cuál va primero. No detengas procesos que no hayas lanzado tú.
- **Varios agentes en paralelo:** el límite es para todos juntos, no para cada uno. Escribe en cada encargo cuántos procesos puede usar, y haz las simulaciones y las suites completas de uno en uno.

Son umbrales de partida: si el usuario o el proyecto fijan otros, usa esos.

## 3. Lánzalo sin estorbar

- En segundo plano y con prioridad baja, para que el equipo siga respondiendo: `nice -n 10 <comando>` en Bash (también en Git Bash), o en PowerShell `(Start-Process <programa> -ArgumentList <argumentos> -PassThru).PriorityClass = 'BelowNormal'`.
- Espera el aviso de fin en lugar de consultar el progreso en bucle.
- Mientras trabajas, ejecuta solo los tests de lo que has tocado. La suite completa, una vez, al final.
- Si un comando agota su tiempo, no lo repitas igual: sigue en segundo plano y gastarías el doble. Acótalo o espera.

## 4. Busca en poco sitio

- Nunca recorras entera la carpeta de usuario, `AppData`, `node_modules` ni los historiales de los agentes. Empieza por la carpeta concreta y limita la profundidad.
- Para buscar texto usa la herramienta de búsqueda (ripgrep), no `Get-ChildItem -Recurse | Select-String`.
- En binarios o archivos de cientos de MB, busca una cadena fija (`grep -aobF`) y lee solo lo que la rodea. Un patrón como `.{0,500}texto.{0,500}` sobre un binario de 270 MB puede tardar minutos.
