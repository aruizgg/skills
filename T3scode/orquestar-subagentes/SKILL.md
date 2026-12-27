---
name: orquestar-subagentes
description: Enruta subagentes desde Orchestrator (Neon) eligiendo el nivel mínimo de inteligencia necesario, escalando cuando la tarea lo exige y desempatando entre Antigravity, OpenCode y Claude según la cuota restante y la hora del próximo reset. Úsalo antes de delegar trabajo a subagentes o cuando haya que elegir modelo para una subtarea.
---

# Orquestar subagentes (Orchestrator Neon)

Esta guía define cómo delegar subtareas desde **Orchestrator (Neon)** usando el **mínimo nivel de inteligencia suficiente**, escalando automáticamente cuando la tarea lo requiere y desempatando entre proveedores según la cuota restante y el próximo reset.

## 1. Flujo rápido (3 pasos)

1. **Clasifica la tarea** en el nivel mínimo necesario (Nivel 0–4) y comprueba si se activa alguna señal de escalado.
2. **Si es Nivel 0**, resuélvelo directamente sin lanzar ningún subagente.
3. **Si es Nivel 1–4 y hay más de un proveedor válido**, ejecuta el script de cuotas antes de delegar:
   - Windows (PowerShell):
     ```powershell
     python "$env:USERPROFILE\.gemini\config\skills\orquestar-subagentes\scripts\check_quota.py"
     ```
   - macOS / Linux:
     ```bash
     python3 ~/.gemini/config/skills/orquestar-subagentes/scripts/check_quota.py
     ```
   - Desde este repositorio: [scripts/check_quota.py](./scripts/check_quota.py) (`--pretty` para resumen legible).

   Elige el proveedor que aparezca primero en `recommended_by_tier.tier_N.recommended`.

## 2. Niveles de inteligencia y modelos

| Nivel | Tipo de tarea | Antigravity (`invoke_subagent`) | OpenCode Token Pass (`delegate_task`, `opencode`) | Claude (`delegate_task`, `claudeAgent`) |
| :--- | :--- | :--- | :--- | :--- |
| **Nivel 0** | Respuestas cortas, edición trivial en 1 archivo o pregunta directa | Resolver directamente (sin subagente) | — | — |
| **Nivel 1** | Ligero, mecánico o alto volumen: búsquedas, resúmenes, docstrings, renombrados, tests repetitivos, scripts simples | `Gemini Hydrogen (Low/Medium)` o `Gemini Helium (Low)` (alias `flash_lite` / `flash`) | `vercel/deepseek/deepseek-v4.1-flash-1214` | — |
| **Nivel 2** | Implementación estándar bien acotada, tests unitarios con lógica, refactors de 2–4 archivos | `Gemini Helium (High/XHigh)` o `Gemini Carbon (Low/Medium)` | `vercel/zai/glm-5.3` o `vercel/amazon/ergo-1.0` | — |
| **Nivel 3** | Arquitectura, debugging complejo, review profundo, UI/frontend, >5 archivos acoplados | `Gemini Neon (Medium/High)` o `Gemini Carbon (High)` | `vercel/moonshotai/kimi-k3.1-pro` | `claude-opus-5-6` (`effort: "medium"`) — solo si ambos están en `conserve`/`blocked` o con override manual |
| **Nivel 4** | Crítico, 2+ fallos seguidos, seguridad/auth compleja o segunda opinión independiente | `Gemini Neon (XHigh)` | — | `claude-opus-5-6` (`effort: "high"` / `"xhigh"`) — preferido para segunda opinión independiente |

*(Solo se usan los 4 modelos verificados de Vercel Token Pass en OpenCode. Los demás modelos del catálogo de OpenCode requieren clave AI Gateway distinta.)*

## 3. Señales obligatorias de escalado

Sube de nivel o fija proveedor cuando ocurra cualquiera de estas condiciones:

- **2 fallos seguidos** en una subtarea → escala inmediatamente un nivel superior.
- **Más de 5 archivos acoplados**, concurrencia, migraciones de datos, seguridad/auth o diseño de arquitectura → empieza directamente en **Nivel 3**.
- **Imágenes, capturas de pantalla, PDFs visuales o tareas de UI/frontend visual** → usa **siempre Antigravity** (nunca OpenCode).
- **Revisión crítica o segunda opinión independiente** sobre código/plan hecho por Neon → usa otro proveedor (`vercel/moonshotai/kimi-k3.1-pro` en Nivel 3 o `claude-opus-5-6` en Nivel 4).
- **Ediciones paralelas en ramas separadas** → usa `delegate_task` con `isolation: "worktree"`.

## 4. Criterio de desempate por cuota ("úsala o piérdela")

`check_quota.py` aplica estas reglas en igualdad de capacidad:

1. **Prioriza ventanas de 5 h activas con saldo holgado y reset cercano** (`use_first`), siempre que la cuota semanal/mensual esté sana (≥ 20 % y dentro del ritmo sostenible).
2. **Protege la cuota semanal/mensual** (`conserve`): si queda < 15 % o vas muy por encima del ritmo sostenible, suprime el bonus de 5 h y penaliza ese proveedor.
3. **Piso de seguridad** (`blocked`): bajo 5 % en ventana larga o 5 h activa, no recomienda ese proveedor salvo que todos estén bloqueados.
4. **No abre relojes de 5 h innecesarios**: si una ventana de 5 h está inactiva, aplica una penalización leve (`-8`) para aprovechar antes la ventana ya abierta.
5. **Claude en modo reserva (`reserve`)**: no se toca `~/.claude/settings.json` ni los hooks de Orca. Si el usuario avisa en el chat de que le queda cuota de Claude próxima a resetear, pasa los flags manuales:
   ```powershell
   python "$env:USERPROFILE\.gemini\config\skills\orquestar-subagentes\scripts\check_quota.py" --claude-5h-rem 75 --claude-5h-reset-min 30
   ```
   (opcional: `--claude-7d-rem <porcentaje>`).
6. **Telemetría en vivo de Antigravity**: si `check_quota.py` marca Antigravity como `unavailable` pidiendo `agy login`, basta con ejecutar `agy login` una vez en terminal para que `agy usage --json` empiece a reportar sus ventanas reales de 5 h y 7 días.

## 5. Reglas de invocación y seguridad

- **Antigravity**: usar `invoke_subagent` (nativo).
- **OpenCode y Claude**: usar `delegate_task` de T3 Code (llamar `orchestrator_capabilities` una vez por hilo antes del primer `delegate_task`).
- **Evitar `opencode run` por CLI** como vía principal porque puede quedarse colgado en subagentes desatendidos; usar solo si T3 Code no está disponible.
- **Seguridad**: nunca modificar `~/.claude/settings.json` ni imprimir, citar o pasar API keys en prompts o logs.
