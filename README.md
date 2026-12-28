<img src="assets/icon.svg" width="64" height="64" alt="">

# skills

Skills para agentes de programación, agrupados por herramienta.

| Herramienta | Skill | Qué hace |
|---|---|---|
| T3 Code | [montar-kanvas](T3scode/montar-kanvas/SKILL.md) | Instala [Kanvas](https://github.com/XMihura/Kanvas) en el proyecto si falta, lo inicia y lo abre dentro de T3 Code |
| T3 Code | [orquestar-subagentes](T3scode/orquestar-subagentes/SKILL.md) | Enruta subagentes desde Orchestrator (Neon) por nivel mínimo de inteligencia, escalado automático y cuota/reset en vivo |
| General | [actualizar-skills](General/actualizar-skills/SKILL.md) | Instala los skills nuevos de este repositorio y actualiza los que han cambiado, sin borrar los locales |
| General | [catch-up](General/catch-up/SKILL.md) | Pone al día un hilo antiguo (rebasa y resume en 15 segundos) o lo descarta, cierra y limpia si ya no hace falta |
| General | [trabajo-pesado](General/trabajo-pesado/SKILL.md) | Mide la CPU y la RAM antes de lanzar trabajo pesado y limita cuánto se ejecuta a la vez |

## Instalar

La primera vez, en cada equipo:

```bash
npx skills add aruizgg/skills --skill '*' --agent claude-code antigravity codex opencode -g
```

Si ya tienes un skill propio con el mismo nombre que uno de estos, el comando lo sobrescribe; exclúyelo con `--exclude <nombre>`.

Después, pide a tu agente «actualizar skills».

Created in [T3 Code](https://t3.codes).
