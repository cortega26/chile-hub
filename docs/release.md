# Proceso de publicación

`chile-hub` publica lanzamientos de software en PyPI y actualizaciones de datos
como artefactos normalizados verificados. Estos son flujos relacionados pero
intencionalmente separados.

## CHANGELOG

`CHANGELOG.md` se actualiza automáticamente en cada release mediante
`python-semantic-release`. La configuración `[tool.semantic_release.changelog]`
en `pyproject.toml` usa `mode = "update"`: PSR antepone la nueva sección al
archivo en el mismo commit de release (`chore(release): X.Y.Z`).

**Entradas auto-generadas:** los encabezados de sección siguen la convención de
Conventional Commits (en inglés), pero el cuerpo de cada entrada reproduce el
mensaje de commit tal como fue escrito. Las entradas manuales curadas que
anteceden a la versión 1.15.0 se conservan sin cambios.

**Filtros activos** (commits excluidos del changelog):
- `chore(data):` — actualizaciones diarias de datos
- `chore(release):` — commits del propio PSR
- `docs(backlog):` y `docs(plans):` — documentación interna de backlog

## Versionado

Usa Conventional Commits:

- `fix:` incrementa PATCH.
- `feat:` incrementa MINOR.
- `feat!:` o `BREAKING CHANGE:` incrementa MAJOR.
- `docs:`, `test:`, `style:` y los commits de actualización de datos no
  publican por defecto.

La versión canónica del software es `project.version` en `pyproject.toml`.
`python-semantic-release` la actualiza y crea el tag `vX.Y.Z`. El workflow publica
el paquete en PyPI Trusted Publishing y crea un GitHub Release estable con ese
mismo tag y versión. Por lo tanto, PyPI, el tag y el GitHub Release de software
deben coincidir exactamente.

### Versiones de datos

Las actualizaciones de datos usan releases inmutables con tags
`data-<fecha-UTC>-<run-id>-<12 caracteres del SHA-256 del bundle>`. Cada una
incluye el bundle, su checksum SHA-256, la fecha de generación y la procedencia
del run y commit que pasó el perfil `publication` con `require_live`. Los
snapshots no cambian la versión SemVer del paquete. Los campos `version` dentro de los artefactos
describen el software que los construyó; el tag `data-*` es la identidad del
contenido de datos.

Las releases `data-*` no se marcan como **Latest** en GitHub. La etiqueta
**Latest** y la ruta `releases/latest` quedan reservadas para el software. El
cliente `ChileHubDataManager(data_version="latest")` busca la release `data-*`
más reciente que tenga bundle y checksum válidos; durante la migración, antes de
que exista la primera, usa el bundle del GitHub Release de software vigente.
Una versión de datos explícita acepta tanto un tag `data-*` como un tag de
software `vX.Y.Z` existente.

Cada GitHub Release de software conserva siempre el último bundle verificado
para no romper versiones instaladas del cliente que todavía descargan
`releases/latest`. Si la corrida de release no trae un artefacto publicable,
reutiliza el bundle de la última release `data-*` o, antes del primer snapshot,
el del release de software previo. Si no hay bundle verificado disponible, el
workflow no publica una nueva versión en PyPI.

## TestPyPI

Usa el flujo manual `TestPyPI Package Smoke` antes de habilitar un lanzamiento
de producción para un cambio importante en el empaquetado. Compila el paquete,
lo publica en TestPyPI, instala el wheel en un entorno limpio, importa
`chile_hub` y ejecuta `chile-hub --help`.

## Cobertura

Las verificaciones locales de cobertura usan `make coverage`, que ejecuta
`pytest-cov` sobre `src/` y escribe tanto un reporte de terminal
`term-missing` como `coverage.xml`. El flujo principal del pipeline ejecuta el
mismo comando de cobertura durante las pruebas unitarias y de contrato, por lo
que los release candidates incluyen la señal de cobertura usada localmente.

## Producción PyPI

El flujo `PyPI Release` corre tras un `Pipeline Check` exitoso en `main` o por
dispatch manual. Omite los commits con `[skip ci]` y calcula la siguiente versión
de software a partir de Conventional Commits. Una release nueva mantiene el
orden: tag y commit SemVer, verificación del bundle compatible, publicación en
PyPI y GitHub Release estable con la misma versión y los assets de datos.

## Actualizaciones solo de datos

Las actualizaciones programadas de datos continúan usando el flujo del
pipeline. Validan los datos en vivo, actualizan `data/normalized/` y realizan
un commit con:

```text
chore(data): daily refresh [skip ci]
```

Estos commits no crean una nueva versión en PyPI.

Cuando el run de datos fue publication-grade, `PyPI Release` publica además una
release `data-*` apuntando al commit fuente. Si esa corrida se dispara de nuevo,
el tag determinista permite completar los assets sin crear otra identidad. Los
errores de una fuente no promueven snapshots degradados ni mueven el canal de
datos `latest`.

## Notas de release legibles para humanos

Además del changelog automático, cada release **minor** y **major** lleva un bloque
narrativo escrito por un humano en `CHANGELOG.md`. El bloque usa el formato:

```
> 🎯 **Resumen:** uno a tres párrafos que cuentan *por qué* el release importa,
> cómo se conecta con la dirección del proyecto, y qué significa para quien lo lee.
```

**Cuándo se escribe:**
- Releases **minor** (`feat:`) y **major** (`feat!:` / `BREAKING CHANGE:`): **siempre**.
- Releases **patch** (`fix:`): **no llevan** resumen narrativo. El diff auto-generado
  es suficiente.

**Dónde se coloca:**
- Justo después de la línea `## X.Y.Z - FECHA`, antes de los encabezados categorizados
  (`### Agregado`, `### Corregido`, etc.).
- La lista categorizada que sigue es la bitácora automática de `python-semantic-release`;
  el resumen es la capa humana.

**Qué cubre el resumen:**
- El arco narrativo: qué problema resuelve este release en el contexto del proyecto.
- Conexión con planes activos (p. ej. "Este release completa el Plan 018…").
- Cambios de dirección o decisiones visibles para quien sigue el proyecto.
- NO es un duplicado de la lista de commits; es el *por qué*, no el *qué*.

**Quién lo escribe:**
- El mantenedor, al momento de hacer el release o justo después. El bloque se añade
  manualmente a `CHANGELOG.md` tras la publicación automática. Como PSR usa `mode = "update"`
  (antepone contenido), las notas de releases anteriores no se tocan.

**Convención de idioma:**
- Los resúmenes narrativos van en **español neutral**, como el resto de la documentación
  del proyecto. Las categorías auto-generadas por PSR heredan el idioma de los mensajes
  de commit (inglés o español, según como se escribieron).

## Merge queue (GitHub)

Los PRs a `main` se mergean con merge queue: GitHub crea ramas temporales
`gh-readonly-queue/main/...`, re-corre los checks requeridos contra el estado
final (main + PR + PRs en cola) y mergea en FIFO solo si pasan. Esto elimina
la carrera release-vs-merge (un release que pushea el bump de versión entre la
creación del PR y su merge ya no deja el CI del merge con el pin viejo).

**Cómo mergear un PR:** `gh pr merge <n> --auto --delete-branch` — agrega el PR
a la cola; GitHub lo mergea cuando los checks requeridos pasan en el merge
group. El PR debe tener los checks del pipeline verdes primero.

**Configuración (UI, no hay API):** Settings → Branches → regla de `main` →
"Require merge queue". Requiere que el workflow escuche el evento `merge_group`
(ya configurado en `pipeline-check.yml` — sin ese trigger la cola fallaría
todos los merges).

**Limitaciones:** la cola espera a los checks requeridos (Python quality, Build
and verify data, Landing smoke test, CodeQL) en el merge group; los jobs
condicionados a `push` a main (p. ej. `docs-autosync`) no corren en la cola —
correcto, la cola no debe escribir. Los commits de bot (`[skip ci]`) siguen
pusheando directo a main sin pasar por la cola.
