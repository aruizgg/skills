---
name: actualizar-skills
description: Sincroniza los skills de este equipo con el repositorio github.com/aruizgg/skills. Instala los nuevos y reinstala los que hayan cambiado, sin borrar los skills locales. Úsalo cuando el usuario diga "actualizar skills", "actualiza mis skills", "sincroniza los skills" o "instala mis skills nuevos". No lo uses para crear o editar un skill.
---

# Actualizar skills

Trae a este equipo todos los skills de `aruizgg/skills`, para todos los proyectos. Lo que solo existe en local no se toca.

La petición del usuario ya autoriza la instalación. Pregunta solo si hay un conflicto de nombres.

## 1. Ver qué hay en el repositorio

```
npx --yes skills add aruizgg/skills --list
```

## 2. Buscar conflictos de nombre

El instalador sobrescribe sin avisar cualquier skill local que se llame igual que uno del repositorio. Por eso, antes de instalar, comprueba cada nombre de la lista:

1. ¿Existe ya `<nombre>` en `~/.agents/skills/`, `~/.claude/skills/` o `~/.gemini/config/skills/`? Si no, es nuevo.
2. Si existe, busca `skills.<nombre>.source` en `~/.agents/.skill-lock.json`. Si es `aruizgg/skills`, vino del repositorio y se puede actualizar.
3. Si tiene otro origen, no aparece o no existe el archivo, es un **conflicto**: ese skill es local.

Guarda también el hash del `SKILL.md` de los que ya estaban, para saber después cuáles han cambiado.

## 3. Instalar

Sin conflictos:

```
npx --yes skills add aruizgg/skills --skill '*' --agent claude-code antigravity codex opencode -g -y
```

No quites `--agent`: sin él, el instalador no crea el enlace en `~/.gemini/config/skills`, la única carpeta global de skills del usuario que lee el Antigravity (Gemini) de T3 Code.

Con conflictos, añade `--exclude <nombre>` por cada uno. Instala el resto y pregunta al usuario qué hacer con los excluidos; no los sobrescribas sin su respuesta.

No uses `skills remove` ni `--prune`, ni borres carpetas de skills.

## 4. Informar

Comprueba que cada skill instalado existe en `~/.agents/skills/`, `~/.claude/skills/` y `~/.gemini/config/skills/`, y di en pocas líneas:

- cuáles son nuevos, cuáles han cambiado y cuáles seguían igual;
- los conflictos, si los hay;
- que los cambios se ven en un hilo nuevo.

Si un skill se quitó del repositorio, su copia local sigue instalada. Menciónalo si lo detectas en `.skill-lock.json`, pero no la borres salvo que el usuario lo pida.
