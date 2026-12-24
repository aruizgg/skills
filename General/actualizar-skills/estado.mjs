// Compara los skills del repositorio con los instalados, sin ejecutar el instalador.
// El hash de carpeta que guarda .skill-lock.json es el del árbol de git, así que basta una petición a GitHub.
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const REPO = "aruizgg/skills";
const casa = homedir();
const carpetas = [".agents/skills", ".claude/skills", ".gemini/config/skills"].map((c) => join(casa, c));

const r = await fetch(`https://api.github.com/repos/${REPO}/git/trees/HEAD?recursive=1`, {
  headers: { "User-Agent": "actualizar-skills" },
  signal: AbortSignal.timeout(15000),
});
if (!r.ok) throw new Error(`GitHub respondió ${r.status}`);
const { tree, truncated } = await r.json();
if (truncated) throw new Error("GitHub devolvió la lista incompleta");

const hashes = new Map(tree.filter((e) => e.type === "tree").map((e) => [e.path, e.sha]));
const remotos = new Map();
for (const { path } of tree) {
  if (!path.endsWith("/SKILL.md")) continue;
  const carpeta = path.slice(0, -"/SKILL.md".length);
  remotos.set(carpeta.split("/").pop(), hashes.get(carpeta));
}
if (!remotos.size) throw new Error("No hay skills en el repositorio");

const archivoLock = join(casa, ".agents/.skill-lock.json");
const lock = existsSync(archivoLock) ? (JSON.parse(readFileSync(archivoLock, "utf8")).skills ?? {}) : {};

const estado = { nuevos: [], cambiados: [], iguales: [], incompletos: [], conflictos: [], retirados: [] };
for (const [nombre, hash] of remotos) {
  const presentes = carpetas.filter((c) => existsSync(join(c, nombre, "SKILL.md"))).length;
  const local = lock[nombre];
  const nuestro = local?.source === REPO;
  if (presentes && !nuestro) estado.conflictos.push(nombre);
  else if (!presentes) estado.nuevos.push(nombre);
  else if (local.skillFolderHash !== hash) estado.cambiados.push(nombre);
  else if (presentes < carpetas.length) estado.incompletos.push(nombre);
  else estado.iguales.push(nombre);
}
for (const [nombre, s] of Object.entries(lock)) {
  if (s.source === REPO && !remotos.has(nombre)) estado.retirados.push(nombre);
}

for (const [clave, nombres] of Object.entries(estado)) console.log(`${clave}: ${nombres.join(", ") || "-"}`);
const pendientes = estado.nuevos.length + estado.cambiados.length + estado.incompletos.length;
console.log(pendientes ? "RESULTADO: instalar" : "RESULTADO: al día");
