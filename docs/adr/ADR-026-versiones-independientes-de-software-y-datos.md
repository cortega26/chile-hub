# ADR-026: Versiones independientes de software y snapshots de datos

- **Estado:** accepted
- **Fecha:** 2026-12-01
- **Decisores:** mantenedor
- **Relación:** conserva las decisiones 1–2 de ADR-003 y sustituye su decisión 3
  (bundle público congelado entre tags de software).

## Contexto

El paquete PyPI `chile-hub==1.57.6` coexistió con GitHub Releases mostrando
`v1.57.0` como **Latest**. Aunque los tags `v1.57.1` a `v1.57.6` existían,
faltaban sus objetos GitHub Release. Además, las actualizaciones de datos y las
versiones del SDK tenían cadencias distintas, mientras el cliente resolvía
`data_version="latest"` mediante `releases/latest`. El mismo puntero terminaba
representando dos identidades incompatibles.

ADR-003 ya decide que los datos no deben provocar incrementos SemVer del
paquete. Su decisión de mantener los datos intermedios como snapshots de
desarrollo queda sustituida: cada publicación de datos verificada pasa a ser
un snapshot público fijable. Esta decisión concreta cómo identificar y
distribuir cada tipo de release sin acoplar sus ciclos.

## Decisión

1. **Una versión de software.** `pyproject.toml:project.version` sigue siendo
   la única versión SemVer. Cada publicación a PyPI crea un GitHub Release
   estable `vX.Y.Z` con el mismo número. El release de software se crea incluso
   cuando no hay un snapshot nuevo, y siempre conserva un bundle verificado.
2. **Identidad de datos independiente.** Cada publicación de datos recibe un
   tag inmutable `data-<fecha-UTC>-<run-id>-<12 caracteres del SHA-256 del
   bundle>`. Sus assets incluyen el bundle, checksum, procedencia del run y
   commit, fecha de generación y evidencia de perfil `publication` con
   `require_live: true`.
3. **Latest tiene un solo significado en GitHub.** Solo los releases `vX.Y.Z`
   de software pueden ser GitHub **Latest**. Las releases `data-*` se crean con
   `make_latest=false`.
4. **El cliente sigue el canal de datos.** `data_version="latest"` selecciona
   la release `data-*` más reciente que tenga bundle y checksum. Antes de que
   exista la primera release de datos, cae al bundle de `releases/latest` para
   mantener compatibilidad durante la migración. Los tags explícitos `data-*`
   y `vX.Y.Z` siguen siendo resolubles.
5. **Compatibilidad del SDK.** Antes de publicar a PyPI, el workflow verifica
   que exista un bundle de datos válido para el release. Todo release de
   software incluye ese bundle. Si la corrida no trae artefacto apto, reutiliza
   la última release de datos; antes de seedear el canal `data-*`, reutiliza el
   bundle del release de software vigente. Sin un bundle verificado no se
   publica la nueva versión en PyPI.
6. **Metadatos sin ambigüedad.** Un campo `version` dentro de los artefactos
   identifica la versión de software que los construyó. El tag `data-*` y
   `data-snapshot.json` identifican el contenido de datos; ninguno reemplaza al
   otro.

## Consecuencias

- PyPI y **Latest** en GitHub identifican el mismo release de software.
- Las actualizaciones de datos pueden avanzar sin publicar ni renumerar el
  paquete Python; cada snapshot se puede fijar por su tag exacto.
- Las instalaciones antiguas siguen encontrando un bundle en el GitHub Release
  más reciente, mientras clientes actuales pueden seguir el canal `data-*`.
- El primer snapshot `data-*` inicia la migración del cliente; hasta entonces,
  el fallback conserva el contrato histórico.

## Alternativas descartadas

- **Incrementar SemVer por cada refresh de datos:** mezcla ciclos de vida y
  genera publicaciones PyPI sin cambios de software.
- **Marcar snapshots `data-*` como GitHub Latest:** vuelve a mezclar el
  puntero de software con el de datos.
- **Eliminar el bundle de los releases de software:** rompe versiones del
  cliente que aún resuelven datos mediante `releases/latest`.
- **Mantener solo marcas temporales por dataset:** sirven para medir frescura,
  pero no identifican un bundle reproducible que se pueda fijar y descargar.
