---
name: actualizar-skills
description: Sincroniza los skills de este equipo con el repositorio github.com/aruizgg/skills. Instala los nuevos y reinstala los que hayan cambiado, sin borrar los skills locales. Úsalo cuando el usuario diga "actualizar skills", "actualiza mis skills", "sincroniza los skills" o "instala mis skills nuevos". No lo uses para crear o editar un skill.
---

# Actualizar skills

Trae a este equipo todos los skills de `aruizgg/skills`, para todos los proyectos. Lo que solo existe en local no se toca.

La petición del usuario ya autoriza la instalación. Pregunta solo si hay un conflicto de nombres.

## 1. Comparar antes de instalar

Ejecuta `estado.mjs`, que está junto a este archivo:

```
node "<carpeta de este skill>/estado.mjs"
```

Hace una sola petición a GitHub y clasifica cada skill:

- **nuevos**, **cambiados** e **incompletos** (falta el enlace de algún agente): hay que instalar.
- **iguales**: ya están al día.
- **conflictos**: hay un skill local con ese nombre que no vino de `aruizgg/skills`. El instalador lo sobrescribiría sin avisar.
- **retirados**: ya no están en el repositorio, pero su copia local sigue instalada.

Si termina en `RESULTADO: al día`, no ejecutes el instalador: ve al punto 3.

Si el script falla (sin red o límite de GitHub), usa `npx --yes skills add aruizgg/skills --list` y comprueba a mano los conflictos: un nombre que ya existe en `~/.agents/skills/`, `~/.claude/skills/` o `~/.gemini/config/skills/` y cuyo `skills.<nombre>.source` en `~/.agents/.skill-lock.json` no es `aruizgg/skills`.

## 2. Instalar, solo si hace falta

```
npx --yes skills add aruizgg/skills --skill '*' --agent claude-code antigravity codex opencode -g -y
```

No quites `--agent`: sin él, el instalador no crea el enlace en `~/.gemini/config/skills`, la única carpeta global de skills del usuario que lee el Antigravity (Gemini) de T3 Code.

Con conflictos, añade `--exclude <nombre>` por cada uno. Instala el resto y pregunta al usuario qué hacer con los excluidos; no los sobrescribas sin su respuesta.

No uses `skills remove` ni `--prune`, ni borres carpetas de skills.

Después, ejecuta otra vez `estado.mjs`: debe decir `RESULTADO: al día`.

## 3. Informar

Di en pocas líneas, con lo que dio la primera comparación:

- cuáles son nuevos, cuáles han cambiado y cuáles seguían igual;
- los conflictos y los retirados, si los hay. No borres los retirados salvo que el usuario lo pida;
- si has instalado algo, que los cambios se ven en un hilo nuevo.
