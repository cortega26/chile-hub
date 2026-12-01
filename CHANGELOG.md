# Registro de cambios

Este proyecto usa Conventional Commits y `python-semantic-release` para versionar
las publicaciones en PyPI. Los commits de actualización de datos
(`chore(data): daily refresh [skip ci]`) no representan releases de software
y se excluyen intencionalmente de estas notas.

Los bloques `> 🎯 **Resumen:**` que acompañan a algunos releases minor/major son
**notas narrativas escritas por un humano**: cuentan *por qué* el release importa
y cómo se conecta con la dirección del proyecto. Las listas categorizadas debajo
son la bitácora automática generada desde los Conventional Commits.

<!-- version list -->

## 1.58.0 - 2026-12-01

> 🎯 **Resumen:** Separa la evolución del SDK de la actualización de datos:
> PyPI y GitHub Latest comparten una versión SemVer, mientras cada snapshot de
> datos verificado recibe un tag `data-*` fijable. Así, los datos pueden
> actualizarse sin publicar una nueva versión del software.

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`4841882`](https://github.com/cortega26/chile-hub/commit/4841882ac23b0e384b9cf15110fe40974a394bb4))

### Agregado

- **release**: Separate software and data snapshot versions
  ([#275](https://github.com/cortega26/chile-hub/pull/275),
  [`10beed5`](https://github.com/cortega26/chile-hub/commit/10beed5922f7c2207ee82ced5446f7ef0a522d37))

### Tests

- Raise combined coverage floor to 80%
  ([`bf50be1`](https://github.com/cortega26/chile-hub/commit/bf50be1cfbaa5d60bbaea3f7287d80936d658306))

- Raise coverage floor and harden DGAC validation
  ([`7ff4b30`](https://github.com/cortega26/chile-hub/commit/7ff4b30153d89d0f7ea895e65e8be7a64e03fd1a))

- **docs**: Assert independent data channel pin
  ([#276](https://github.com/cortega26/chile-hub/pull/276),
  [`0cad9dc`](https://github.com/cortega26/chile-hub/commit/0cad9dcfccd2399076fbda4cf4ad57bbd149c4cd))


## 1.57.6 - 2026-12-01

### Corregido

- Enforce dataset nullability and census validation
  ([#271](https://github.com/cortega26/chile-hub/pull/271),
  [`7ba3626`](https://github.com/cortega26/chile-hub/commit/7ba36264579e532039f484e802870485b6556b6e))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`db65bfa`](https://github.com/cortega26/chile-hub/commit/db65bfa8e46e3636c30403d3503630c4b45ed488))

- **deps**: Bump the codeql-action group with 2 updates
  ([#263](https://github.com/cortega26/chile-hub/pull/263),
  [`e9162ea`](https://github.com/cortega26/chile-hub/commit/e9162ea179fe2774d689d111ed5f9926d4ef6c2f))

- **deps**: Sync uv.lock [skip ci] ([#261](https://github.com/cortega26/chile-hub/pull/261),
  [`09ba90e`](https://github.com/cortega26/chile-hub/commit/09ba90e408de662b99d9d0f46df36a4d5a543dc8))

- **deps**: Sync uv.lock [skip ci] ([#262](https://github.com/cortega26/chile-hub/pull/262),
  [`8b7fad9`](https://github.com/cortega26/chile-hub/commit/8b7fad9f007db28de3ef41ba53a1a29e3ceb9fc5))

- **deps-dev**: Bump huggingface-hub ([#262](https://github.com/cortega26/chile-hub/pull/262),
  [`8b7fad9`](https://github.com/cortega26/chile-hub/commit/8b7fad9f007db28de3ef41ba53a1a29e3ceb9fc5))

- **deps-dev**: Bump huggingface-hub from 2.4.0 to 2.5.0 in the python-dev group
  ([#262](https://github.com/cortega26/chile-hub/pull/262),
  [`8b7fad9`](https://github.com/cortega26/chile-hub/commit/8b7fad9f007db28de3ef41ba53a1a29e3ceb9fc5))

- **deps-dev**: Bump xlsxwriter ([#261](https://github.com/cortega26/chile-hub/pull/261),
  [`09ba90e`](https://github.com/cortega26/chile-hub/commit/09ba90e408de662b99d9d0f46df36a4d5a543dc8))

- **deps-dev**: Bump xlsxwriter from 3.3.3 to 3.3.4 in the python-pipeline group
  ([#261](https://github.com/cortega26/chile-hub/pull/261),
  [`09ba90e`](https://github.com/cortega26/chile-hub/commit/09ba90e408de662b99d9d0f46df36a4d5a543dc8))

### Documentación

- Add repo-local ub-mode skill
  ([`18a8e3e`](https://github.com/cortega26/chile-hub/commit/18a8e3e65cd05ee75a8a6428cfca58415e7aeae5))

- Clarify ub-mode skill invocation
  ([`22ff325`](https://github.com/cortega26/chile-hub/commit/22ff325bf80dd5f0056652870a78407bf862ab1c))


## 1.57.5 - 2026-12-01

### Corregido

- Retain published authorities snapshot on outage
  ([#268](https://github.com/cortega26/chile-hub/pull/268),
  [`56f4500`](https://github.com/cortega26/chile-hub/commit/56f4500785f9f593987efff3f4c197bfac346be8))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`a1e358f`](https://github.com/cortega26/chile-hub/commit/a1e358f518dcc10e8a10ea7d6bcbdf800616bab1))


## 1.57.4 - 2026-12-01

### Corregido

- Retain published parties snapshot on source outage
  ([#267](https://github.com/cortega26/chile-hub/pull/267),
  [`c985575`](https://github.com/cortega26/chile-hub/commit/c98557566dcf2af83dee9e1bfee0d8ec4ec44b73))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`ef8c697`](https://github.com/cortega26/chile-hub/commit/ef8c697773f3bbf2f5fe9f485f94e706d9a092ea))


## 1.57.3 - 2026-11-30

### Corregido

- Recover missing MINSAL commune codes ([#266](https://github.com/cortega26/chile-hub/pull/266),
  [`da69baa`](https://github.com/cortega26/chile-hub/commit/da69baad2e88d6ce363ec39efdcdf1d49607bebd))


## 1.57.2 - 2026-11-30

### Corregido

- Keep empty data releases from becoming latest
  ([#265](https://github.com/cortega26/chile-hub/pull/265),
  [`1e1e816`](https://github.com/cortega26/chile-hub/commit/1e1e81646af913ac66d898af9aff80c945aaa886))


## 1.57.1 - 2026-11-30

### Corregido

- Address deep audit findings ([#264](https://github.com/cortega26/chile-hub/pull/264),
  [`f98b358`](https://github.com/cortega26/chile-hub/commit/f98b35861e95c43cc6d05ce743fc535b0e38b593))

### Mantenimiento

- **deps**: Bump actions/dependency-review-action from 5.0.0 to 5.0.1
  ([#260](https://github.com/cortega26/chile-hub/pull/260),
  [`840f42a`](https://github.com/cortega26/chile-hub/commit/840f42a5762637e9c4dd0510182bc918b09399bd))

- **deps**: Bump astral-sh/setup-uv from 10.3.3 to 10.4.0
  ([#259](https://github.com/cortega26/chile-hub/pull/259),
  [`2384a42`](https://github.com/cortega26/chile-hub/commit/2384a425d452b2adf80fe379516df1de17e30900))

- **deps**: Bump opentelemetry-api ([#254](https://github.com/cortega26/chile-hub/pull/254),
  [`26943ca`](https://github.com/cortega26/chile-hub/commit/26943ca4a255709affba78fd2b7d846e5d8b06bf))

- **deps**: Bump the codeql-action group with 2 updates
  ([#258](https://github.com/cortega26/chile-hub/pull/258),
  [`6a8831c`](https://github.com/cortega26/chile-hub/commit/6a8831cabd27c23ada2f26e4ad4567a174765ce8))

- **deps**: Bump the codeql-action group with 2 updates
  ([#252](https://github.com/cortega26/chile-hub/pull/252),
  [`b7b9ece`](https://github.com/cortega26/chile-hub/commit/b7b9ece4030cab1ccc4764f00fcb906f92582adf))

- **deps**: Sync uv.lock [skip ci] ([#256](https://github.com/cortega26/chile-hub/pull/256),
  [`71804d5`](https://github.com/cortega26/chile-hub/commit/71804d57b6edf0f28566060665cb41be8d7dbcdb))

- **deps**: Sync uv.lock [skip ci] ([#257](https://github.com/cortega26/chile-hub/pull/257),
  [`90275c6`](https://github.com/cortega26/chile-hub/commit/90275c6870886697727df3c008a62a508313b84b))

- **deps**: Sync uv.lock [skip ci] ([#251](https://github.com/cortega26/chile-hub/pull/251),
  [`aeecf95`](https://github.com/cortega26/chile-hub/commit/aeecf9560967961c805987da7dc9182e952980ad))

- **deps**: Sync uv.lock [skip ci] ([#250](https://github.com/cortega26/chile-hub/pull/250),
  [`184b737`](https://github.com/cortega26/chile-hub/commit/184b7370e58416d82d25d34b2f1198e89640f17a))

- **deps-dev**: Bump pandas ([#250](https://github.com/cortega26/chile-hub/pull/250),
  [`184b737`](https://github.com/cortega26/chile-hub/commit/184b7370e58416d82d25d34b2f1198e89640f17a))

- **deps-dev**: Bump pandas from 3.1.0 to 3.1.1 in the python-pipeline group
  ([#250](https://github.com/cortega26/chile-hub/pull/250),
  [`184b737`](https://github.com/cortega26/chile-hub/commit/184b7370e58416d82d25d34b2f1198e89640f17a))

- **deps-dev**: Bump the python-dev group across 1 directory with 4 updates
  ([#257](https://github.com/cortega26/chile-hub/pull/257),
  [`90275c6`](https://github.com/cortega26/chile-hub/commit/90275c6870886697727df3c008a62a508313b84b))

- **deps-dev**: Bump the python-dev group with 2 updates
  ([#251](https://github.com/cortega26/chile-hub/pull/251),
  [`aeecf95`](https://github.com/cortega26/chile-hub/commit/aeecf9560967961c805987da7dc9182e952980ad))

- **deps-dev**: Bump xlsxwriter ([#256](https://github.com/cortega26/chile-hub/pull/256),
  [`71804d5`](https://github.com/cortega26/chile-hub/commit/71804d57b6edf0f28566060665cb41be8d7dbcdb))

- **deps-dev**: Bump xlsxwriter from 3.3.1 to 3.3.3 in the python-pipeline group
  ([#256](https://github.com/cortega26/chile-hub/pull/256),
  [`71804d5`](https://github.com/cortega26/chile-hub/commit/71804d57b6edf0f28566060665cb41be8d7dbcdb))


## 1.57.0 - 2026-11-08

### Corregido

- **pages**: Render new raster social card during deployment
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

- **site**: Emit separate valid Open Graph HTML meta tags
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

- **site**: Publish cache-busted rich LinkedIn/Open Graph image metadata
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

- **site**: Replace LinkedIn social preview card
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

### Code Style

- **test**: Apply Ruff formatting to social-card regression checks
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

- **test**: Match Ruff class separation ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

### Documentación

- Synchronize test count after social preview regression checks
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

### Agregado

- **site**: Add source artwork for crisp 1200x630 social card
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

### Refactorizado

- **test**: Keep social-card regression coverage in existing CI test module
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

### Tests

- **ci**: Guard regenerated Open Graph social-card asset
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))

- **pages**: Guard OG social preview metadata and raster generation
  ([#249](https://github.com/cortega26/chile-hub/pull/249),
  [`4ce3e38`](https://github.com/cortega26/chile-hub/commit/4ce3e38e3eeb9fbadc2689ef4c775c35403ed1d5))


## 1.56.1 - 2026-11-07

### Corregido

- **extractors**: Make curl exception handlers type-check with optional dependency
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

- **extractors**: Recover MINVU snapshot on curl_cffi certificate errors
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

- **extractors**: Recuperar snapshot MINVU ante error TLS de curl_cffi
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

- **extractors**: Type optional curl error tuple for mypy
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

### Code Style

- **tests**: Match Ruff formatting for TLS regression fixture
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

- **tests**: Separate third-party and local imports
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

### Documentación

- Sync README test count after MINVU TLS regression test
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))

### Tests

- **extractors**: Cover MINVU curl_cffi TLS fallback and discovery
  ([#246](https://github.com/cortega26/chile-hub/pull/246),
  [`3514f29`](https://github.com/cortega26/chile-hub/commit/3514f29175120daad51b2f833e54d7a7768e50be))


## 1.56.0 - 2026-11-06

### Agregado

- **mcp**: Agrega tool describe_dataset ([#244](https://github.com/cortega26/chile-hub/pull/244),
  [`a775209`](https://github.com/cortega26/chile-hub/commit/a77520925fee6f967c79e788db1b478e5eb97c54))


## 1.55.4 - 2026-11-06

### Corregido

- **mcp**: Resuelve alias de dataset al Parquet canónico
  ([#241](https://github.com/cortega26/chile-hub/pull/241),
  [`a82a04e`](https://github.com/cortega26/chile-hub/commit/a82a04e7ba2f5fde6f58e07e0e6adc4ffcf81dac))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`ca5aafd`](https://github.com/cortega26/chile-hub/commit/ca5aafdb490261d7db700bfd696ac3428249f93d))


## 1.55.3 - 2026-11-06

### Corregido

- **ci**: Checkout del ref del evento para PRs desde forks y merge queue
  ([#242](https://github.com/cortega26/chile-hub/pull/242),
  [`302f507`](https://github.com/cortega26/chile-hub/commit/302f507f08cd8ba1aee88e834208601e897fc47c))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`10fc3a7`](https://github.com/cortega26/chile-hub/commit/10fc3a74c0bd0312d01134b066621fc954a539ee))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`4afad30`](https://github.com/cortega26/chile-hub/commit/4afad305198f89607f85254213c80afd12fd3663))

- **deps**: Bump astral-sh/setup-uv from 10.3.2 to 10.3.3
  ([#239](https://github.com/cortega26/chile-hub/pull/239),
  [`5bfa063`](https://github.com/cortega26/chile-hub/commit/5bfa063bb4d85e7e7c674de0289bf4af0ca4a3a5))

- **deps**: Sync uv.lock [skip ci] ([#238](https://github.com/cortega26/chile-hub/pull/238),
  [`a6e3ce7`](https://github.com/cortega26/chile-hub/commit/a6e3ce7801eda2acc1eaf7e1f6d5d8adde8f9fdc))

- **deps**: Sync uv.lock [skip ci] ([#237](https://github.com/cortega26/chile-hub/pull/237),
  [`132425e`](https://github.com/cortega26/chile-hub/commit/132425ee2cffd2192022fae2562f686d641ba192))

- **deps-dev**: Bump the python-dev group across 1 directory with 7 updates
  ([#238](https://github.com/cortega26/chile-hub/pull/238),
  [`a6e3ce7`](https://github.com/cortega26/chile-hub/commit/a6e3ce7801eda2acc1eaf7e1f6d5d8adde8f9fdc))

- **deps-dev**: Bump xlsxwriter ([#237](https://github.com/cortega26/chile-hub/pull/237),
  [`132425e`](https://github.com/cortega26/chile-hub/commit/132425ee2cffd2192022fae2562f686d641ba192))

- **deps-dev**: Bump xlsxwriter from 3.3.0 to 3.3.1 in the python-pipeline group
  ([#237](https://github.com/cortega26/chile-hub/pull/237),
  [`132425e`](https://github.com/cortega26/chile-hub/commit/132425ee2cffd2192022fae2562f686d641ba192))


## 1.55.2 - 2026-10-30

### Corregido

- **deps**: Remediate msgpack CVE-2026-114613
  ([`c5c677d`](https://github.com/cortega26/chile-hub/commit/c5c677dcad79d57ad553853d259a9ac2c09afcac))

### Mantenimiento

- **agent**: Deny chrome-devtools tools in this repo
  ([`cf5a2c0`](https://github.com/cortega26/chile-hub/commit/cf5a2c02aca011641123920aea3fb2f0757a54d1))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`e25f34f`](https://github.com/cortega26/chile-hub/commit/e25f34f023c97e2e53e6babc1197dcffed3f7559))

### Documentación

- **adopcion**: Corregir el sitemap — ya estaba enviado desde el 26-sep
  ([#234](https://github.com/cortega26/chile-hub/pull/234),
  [`69b0293`](https://github.com/cortega26/chile-hub/commit/69b02937d5ce173bfe072444c2ca0abe440d584d))

- **agent**: Aclarar el contrato de enrutamiento CodeGraph/Serena
  ([`8fef234`](https://github.com/cortega26/chile-hub/commit/8fef2348647f9880a29272a7a9aad9a84e926a26))


## 1.55.1 - 2026-10-26

### Corregido

- **ci**: Register MCP tests in canonical docs generator
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

### Mantenimiento

- **agent**: Configure complementary Serena + CodeGraph MCP routing
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **agent**: Integrate Serena with CodeGraph via scoped MCP routing
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **agent**: Keep Serena local state out of Git and enforce guard
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **deps**: Bump astral-sh/setup-uv from 10.3.0 to 10.3.2
  ([#214](https://github.com/cortega26/chile-hub/pull/214),
  [`fca5f09`](https://github.com/cortega26/chile-hub/commit/fca5f096854a3a77ad7635104559d4867199de0b))

- **deps**: Bump the codeql-action group with 2 updates
  ([#213](https://github.com/cortega26/chile-hub/pull/213),
  [`310c2c7`](https://github.com/cortega26/chile-hub/commit/310c2c79bb66735afa77751093142fa757c117b2))

- **deps**: Sync uv.lock [skip ci] ([#212](https://github.com/cortega26/chile-hub/pull/212),
  [`3570324`](https://github.com/cortega26/chile-hub/commit/357032469f3f98012741dd1fd2f1a856e08f72a5))

- **deps-dev**: Bump the python-dev group with 5 updates
  ([#212](https://github.com/cortega26/chile-hub/pull/212),
  [`3570324`](https://github.com/cortega26/chile-hub/commit/357032469f3f98012741dd1fd2f1a856e08f72a5))

- **mcp**: Disable Serena memories and REPL duplication
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

### Code Style

- **tests**: Apply Ruff-compatible MCP config test formatting
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

### Integración continua

- **deps**: Ignorar el salto de major de duckdb en Dependabot
  ([#226](https://github.com/cortega26/chile-hub/pull/226),
  [`4162afe`](https://github.com/cortega26/chile-hub/commit/4162afeeed3893344d406d72567d51d32a843167))

### Documentación

- **adopcion**: Registrar Search Console y corregir la etapa 4
  ([#233](https://github.com/cortega26/chile-hub/pull/233),
  [`f5f614c`](https://github.com/cortega26/chile-hub/commit/f5f614ce66bd184e7fb3926230bccb882748c24b))

- **agent**: Align canonical navigation map with CodeGraph and Serena
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **ci**: Regenerate AGENTS test inventory for MCP guard
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **ci**: Sync README test count after MCP contract tests
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **ci**: Synchronize AGENTS test-tree count with new regression tests
  ([#232](https://github.com/cortega26/chile-hub/pull/232),
  [`489545a`](https://github.com/cortega26/chile-hub/commit/489545a82218a62ac4b8d8046131675783c1a0b9))

- **outreach**: Borrador de solicitud de acceso técnico a SINCA
  ([#225](https://github.com/cortega26/chile-hub/pull/225),
  [`903fc98`](https://github.com/cortega26/chile-hub/commit/903fc9847cb9575b04120a0d55280c6d8aec7716))

- **plan 153**: Cuarta red probada (Fly.io) para SINCA
  ([#224](https://github.com/cortega26/chile-hub/pull/224),
  [`8bd785d`](https://github.com/cortega26/chile-hub/commit/8bd785dda12a2668f6d4704d7ac4a82662b40509))

- **plan 153**: Probar scrapling de verdad contra SINCA y corregir el registro
  ([#223](https://github.com/cortega26/chile-hub/pull/223),
  [`45472fe`](https://github.com/cortega26/chile-hub/commit/45472fe98314176c7799a9025bbef5d90f28ec85))

- **plan 153**: Registrar los descartes de calidad_aire
  ([#222](https://github.com/cortega26/chile-hub/pull/222),
  [`5c5b6b4`](https://github.com/cortega26/chile-hub/commit/5c5b6b4dfdff264ba9290719ae64e7955a5de8d8))

- **readme**: Argumento de trabajo repetido, con cifras medidas
  ([#229](https://github.com/cortega26/chile-hub/pull/229),
  [`6c0507e`](https://github.com/cortega26/chile-hub/commit/6c0507e58a7bbf492dfbd5e27391c66a610d62b5))

- **readme**: Cerrar el hero con el argumento del artefacto reproducible
  ([#228](https://github.com/cortega26/chile-hub/pull/228),
  [`a034dc1`](https://github.com/cortega26/chile-hub/commit/a034dc1d07655be4376c727787c43c39f913f726))

- **readme**: Emojis en los encabezados de sección para escaneo rápido
  ([#227](https://github.com/cortega26/chile-hub/pull/227),
  [`2a72058`](https://github.com/cortega26/chile-hub/commit/2a720581a9b64c9f749981e91630e1a08e9d7fda))

- **sinca**: Registrar el envío de la solicitud y su fecha de seguimiento
  ([#231](https://github.com/cortega26/chile-hub/pull/231),
  [`6fd3501`](https://github.com/cortega26/chile-hub/commit/6fd35017c433e3b9e97628d1b8d4a2832ab4abbc))


## 1.55.0 - 2026-10-26

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`28e9184`](https://github.com/cortega26/chile-hub/commit/28e91842ed97db22ee9e85ba31726516e0d04985))

- **docs**: Sincronizar el contador de tests tras el rebase
  ([#220](https://github.com/cortega26/chile-hub/pull/220),
  [`8c4fe01`](https://github.com/cortega26/chile-hub/commit/8c4fe01965945338571ecd6e1b8566f7d0efaf3d))

### Agregado

- **extracción**: Staging remoto desde la VM OCI para las fuentes que bloquean GitHub
  ([#220](https://github.com/cortega26/chile-hub/pull/220),
  [`8c4fe01`](https://github.com/cortega26/chile-hub/commit/8c4fe01965945338571ecd6e1b8566f7d0efaf3d))


## 1.54.1 - 2026-10-26

### Corregido

- **ci**: Refrescar el manifiesto cuando DGAC commitea artefactos
  ([#221](https://github.com/cortega26/chile-hub/pull/221),
  [`82a19d0`](https://github.com/cortega26/chile-hub/commit/82a19d08673129d344d2407b18864cd3da0e4a8c))

- **deps**: Revertir duckdb 2.0.0 — eliminó .pl() y rompió ChileHub.sql()
  ([#221](https://github.com/cortega26/chile-hub/pull/221),
  [`82a19d0`](https://github.com/cortega26/chile-hub/commit/82a19d08673129d344d2407b18864cd3da0e4a8c))

### Mantenimiento

- **deps**: Bump actions/setup-python from 7.0.0 to 7.1.0
  ([#216](https://github.com/cortega26/chile-hub/pull/216),
  [`4b4ccf8`](https://github.com/cortega26/chile-hub/commit/4b4ccf848e1a8f63122b43b605596404bbca91d7))

- **deps**: Bump pypa/gh-action-pypi-publish from 1.14.2 to 1.14.3
  ([#215](https://github.com/cortega26/chile-hub/pull/215),
  [`3a0d86c`](https://github.com/cortega26/chile-hub/commit/3a0d86cdce4661e0c3daee36c354d7fbc69e36a8))

- **deps**: Sync uv.lock [skip ci] ([#211](https://github.com/cortega26/chile-hub/pull/211),
  [`d99c549`](https://github.com/cortega26/chile-hub/commit/d99c5497d0862cf14c5c6970a56c40131ec43656))

- **deps-dev**: Bump the python-pipeline group with 3 updates
  ([#211](https://github.com/cortega26/chile-hub/pull/211),
  [`d99c549`](https://github.com/cortega26/chile-hub/commit/d99c5497d0862cf14c5c6970a56c40131ec43656))


## 1.54.0 - 2026-10-26

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`8ab9228`](https://github.com/cortega26/chile-hub/commit/8ab92288e3c533ef7f1bda6cb04708bbddebd8f2))

### Agregado

- **ops**: Triaje semanal automático de señales
  ([#218](https://github.com/cortega26/chile-hub/pull/218),
  [`fee0932`](https://github.com/cortega26/chile-hub/commit/fee093277859d533b70b43c6b8d29c3825d39d6f))


## 1.53.0 - 2026-10-26

### Agregado

- **publicación**: La recuperación válida de indicadores no bloquea el publish
  ([#217](https://github.com/cortega26/chile-hub/pull/217),
  [`47952e2`](https://github.com/cortega26/chile-hub/commit/47952e20259c0394539482edd783d2a851e1c9a2))


## 1.52.5 - 2026-10-26

### Corregido

- **bundle**: Exponer held_overdue_count en el bundle público
  ([#210](https://github.com/cortega26/chile-hub/pull/210),
  [`0b2b463`](https://github.com/cortega26/chile-hub/commit/0b2b46325f314eb5efc8570cd5afa354a3ad0fd1))


## 1.52.4 - 2026-10-26

### Corregido

- **publicación**: Honrar fallback_policy y no congelar el hub al escalar
  ([#209](https://github.com/cortega26/chile-hub/pull/209),
  [`20f9d7b`](https://github.com/cortega26/chile-hub/commit/20f9d7bb4573cf35bccc04800ad57c2d83acaaaa))

### Documentación

- Completar la documentación de precipitaciones_dgac
  ([#208](https://github.com/cortega26/chile-hub/pull/208),
  [`69257d4`](https://github.com/cortega26/chile-hub/commit/69257d405d7017e6e74408468edf4f97558fafcc))


## 1.52.3 - 2026-10-26

### Corregido

- **calidad_aire**: El Parquet publicado es el piso de la serie, no solo el respaldo
  ([#207](https://github.com/cortega26/chile-hub/pull/207),
  [`0ed7f2e`](https://github.com/cortega26/chile-hub/commit/0ed7f2ef55bd4eafa6509827c6d1ef4be5f66fc3))

### Documentación

- **adr**: ADR-025 aceptado por el mantenedor (2026-10-26)
  ([#206](https://github.com/cortega26/chile-hub/pull/206),
  [`ce9b0a0`](https://github.com/cortega26/chile-hub/commit/ce9b0a0493486552571412e42ffcff7f5b220172))


## 1.52.2 - 2026-10-26

### Corregido

- **bundle**: Exponer held_count en el bundle público
  ([#205](https://github.com/cortega26/chile-hub/pull/205),
  [`c5f93d0`](https://github.com/cortega26/chile-hub/commit/c5f93d06a4a2fdfe2746718c2bf7f38ca48c639f))

### Documentación

- **sostenibilidad**: Investigación de financiamiento 2026 sin prospección comercial
  ([#202](https://github.com/cortega26/chile-hub/pull/202),
  [`d4ac00b`](https://github.com/cortega26/chile-hub/commit/d4ac00b69941cb1e1a50e4390123ffb333b95458))


## 1.52.1 - 2026-10-26

### Corregido

- **build**: Escalamiento de retención por días, no por número de builds
  ([#204](https://github.com/cortega26/chile-hub/pull/204),
  [`b90bd09`](https://github.com/cortega26/chile-hub/commit/b90bd0950dbb8c9cb959091e0b4d15f740a4e4ba))


## 1.52.0 - 2026-10-26

### Corregido

- **build**: Markdown sin trailing whitespace y gate de snapshot coherente
  ([#203](https://github.com/cortega26/chile-hub/pull/203),
  [`87a6365`](https://github.com/cortega26/chile-hub/commit/87a63657fcb84d13669ef4459ef1b48ac2c0fa73))

- **landing**: Tarjeta de precipitaciones_dgac en el catálogo
  ([#203](https://github.com/cortega26/chile-hub/pull/203),
  [`87a6365`](https://github.com/cortega26/chile-hub/commit/87a63657fcb84d13669ef4459ef1b48ac2c0fa73))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`3ce0390`](https://github.com/cortega26/chile-hub/commit/3ce0390c5f18a34db2830cc80cb6772676e0627d))

- **deps**: Bump opentelemetry-api ([#201](https://github.com/cortega26/chile-hub/pull/201),
  [`3400c81`](https://github.com/cortega26/chile-hub/commit/3400c81051019bfd57afd1d10aa32ed554db99e6))

### Agregado

- **build**: Publicación parcial con retención marcada
  ([#203](https://github.com/cortega26/chile-hub/pull/203),
  [`87a6365`](https://github.com/cortega26/chile-hub/commit/87a63657fcb84d13669ef4459ef1b48ac2c0fa73))


## 1.51.0 - 2026-10-24

### Corregido

- **site**: Ordenar búsqueda de comunas por relevancia
  ([#199](https://github.com/cortega26/chile-hub/pull/199),
  [`61c393b`](https://github.com/cortega26/chile-hub/commit/61c393b14cc064972de54e34a76c27f8b2a12149))

### Mantenimiento

- **deps**: Actualiza dependencias transitivas con CVEs de pip-audit
  ([#200](https://github.com/cortega26/chile-hub/pull/200),
  [`0d41668`](https://github.com/cortega26/chile-hub/commit/0d41668fd860c9a14904ea3344929bd5af4819fe))

- **deps**: Bump the codeql-action group with 2 updates
  ([#197](https://github.com/cortega26/chile-hub/pull/197),
  [`940a637`](https://github.com/cortega26/chile-hub/commit/940a63783461f11ff39e948c5e0b80bf10a1afff))

- **deps**: Sync uv.lock [skip ci] ([#196](https://github.com/cortega26/chile-hub/pull/196),
  [`12638e8`](https://github.com/cortega26/chile-hub/commit/12638e89f1983430d3ff12e55aaf26113f0a5f7e))

- **deps-dev**: Bump the python-dev group with 5 updates
  ([#196](https://github.com/cortega26/chile-hub/pull/196),
  [`12638e8`](https://github.com/cortega26/chile-hub/commit/12638e89f1983430d3ff12e55aaf26113f0a5f7e))

### Documentación

- **outreach**: Add one-pager con 4 acciones de ROADMAP §7 para datos.gob.cl y SGD
  ([`ef7a85d`](https://github.com/cortega26/chile-hub/commit/ef7a85d585de977dec978129e68838a4c90a49b3))

- **sostenibilidad**: Pre-revisión gate 2026-11-01, HOLD mantenido (veredicto D)
  ([`2c014b6`](https://github.com/cortega26/chile-hub/commit/2c014b6fc26118f2ac4a9af693e67d907f4192b7))

- **sostenibilidad**: Registrar outreach 148 en cronología (sin contacto externo ni pedido de
  dinero)
  ([`179bc97`](https://github.com/cortega26/chile-hub/commit/179bc973ef6a1b7f96d03b85650f06664e713cd6))

### Agregado

- **deps**: Soporta Python 3.15
  ([`06946c2`](https://github.com/cortega26/chile-hub/commit/06946c27e9b68ca38fdf712a736de49f78daaea4))

### Tests

- **workflow**: Matriz CI incluye Python 3.15 (plan 128)
  ([`70be6e9`](https://github.com/cortega26/chile-hub/commit/70be6e9a0e85d35a3d5fd04402c0ddbbbcf124e3))


## 1.50.0 - 2026-10-17

### Corregido

- **calidad_aire**: Fetch listado SINCA via stealth_get (anti-403)
  ([`5d0fcf6`](https://github.com/cortega26/chile-hub/commit/5d0fcf6e6ea108dfe54c919923a47e98c06ae431))

- **ci**: Generate truthful current-run readiness provenance before syncing coverage badge
  ([`cfcf7a9`](https://github.com/cortega26/chile-hub/commit/cfcf7a9f54fd6f94f0a9621900300bc4819310e4))

- **ci**: Monthly scrape rebuild uses uv run for project deps
  ([`1f20cb6`](https://github.com/cortega26/chile-hub/commit/1f20cb6d863748f6f01efa6e5129856b25c0c831))

- **ci**: Restore real PR/push verification, DGAC regression tests and schedule alerts
  ([#194](https://github.com/cortega26/chile-hub/pull/194),
  [`4e7a6e0`](https://github.com/cortega26/chile-hub/commit/4e7a6e0bac6e70b3720d873cde54371b312b0da2))

- **ci**: Verify immutable DGAC snapshot on main pushes before canonical publication
  ([#193](https://github.com/cortega26/chile-hub/pull/193),
  [`5942dc7`](https://github.com/cortega26/chile-hub/commit/5942dc7940ec6fff92b95f03da6f07a03db72842))

- **dgac**: Repair source registry enums and trigger canonical publication
  ([#192](https://github.com/cortega26/chile-hub/pull/192),
  [`73f5e91`](https://github.com/cortega26/chile-hub/commit/73f5e91199e3e8c2acd83eb87df62c2666210e4c))

- **site**: Align publication and active candidate counters with source registry
  ([#189](https://github.com/cortega26/chile-hub/pull/189),
  [`0f6f9a4`](https://github.com/cortega26/chile-hub/commit/0f6f9a4989f1fc62a4cc383a684441328109a4a3))

- **site**: Remove individual DGAC research feature from homepage
  ([#190](https://github.com/cortega26/chile-hub/pull/190),
  [`bc31e56`](https://github.com/cortega26/chile-hub/commit/bc31e56b4cdf843148422420441cc8037a78b757))

### Mantenimiento

- **adoption**: Publish reproducible territorial value proof
  ([`6ff375c`](https://github.com/cortega26/chile-hub/commit/6ff375c207bb0839b3e008cb6afcb4adbe4c0360))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`be5b2d6`](https://github.com/cortega26/chile-hub/commit/be5b2d6e47fcf30336f8ab96e05e65ccb15bcfc2))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`126ec0f`](https://github.com/cortega26/chile-hub/commit/126ec0f25bf87133e0c04397bd4abb3035a2f0d4))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`0b7a5f5`](https://github.com/cortega26/chile-hub/commit/0b7a5f5a18d11720ca1df347e88aaa341652ffcc))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`c09613d`](https://github.com/cortega26/chile-hub/commit/c09613d88254d61bf59c532a4454f766ea237521))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`d4419ca`](https://github.com/cortega26/chile-hub/commit/d4419ca725af57dc19d15c93a701305069db331f))

- **geometria**: Close-out decision (C), conditioned review_by 2026-12-31
  ([`553b254`](https://github.com/cortega26/chile-hub/commit/553b25435774ac11ef9e9920c6c1ec8867bc5db5))

- **sync**: Regenerate derived blocks after plans 141-143 merge (landing JSON-LD, README
  layers/schema)
  ([`9a41961`](https://github.com/cortega26/chile-hub/commit/9a4196176999813b7c5afb01057b5339c8e5b214))

- **sync**: Test-count badge after plan 147
  ([`ecaa668`](https://github.com/cortega26/chile-hub/commit/ecaa668eb0d61758669ebc09b01a27b34ef16a73))

### Documentación

- **adopcion**: Embudo honesto sin telemetria pre-revision 2026-11-01
  ([`fe3d205`](https://github.com/cortega26/chile-hub/commit/fe3d20514b579984be00f5087fe132576629c9f7))

- **adopcion**: Refresh Anexo M 2026-10-15 + fila cronologia plan 144
  ([`a241a72`](https://github.com/cortega26/chile-hub/commit/a241a72d495c73b2c7fa9d813b86088392cd90a5))

- **finanzas**: Sync coverage to 345-row live build across spec, catalog, registry, contract
  ([`f46655b`](https://github.com/cortega26/chile-hub/commit/f46655b60a603156636e9caff7868ae84419232e))

- **perfil**: Contract+doc+spec+registry for pobreza SAE columns
  ([`719245f`](https://github.com/cortega26/chile-hub/commit/719245fef65932660524456a05a3134cd205cd5a))

- **perfil**: Empresas tributaria-vs-DPA spike note, defer density column
  ([`c4d2dcb`](https://github.com/cortega26/chile-hub/commit/c4d2dcba39d0b58b31eaa143c8509cbed7d43693))

- **readme**: Remove DGAC research spotlight and proof-of-value promotional blocks
  ([`77bcd97`](https://github.com/cortega26/chile-hub/commit/77bcd9783c06b908d786e4d55f030417cc941841))

- **site**: Showcase verified DGAC precipitation research across site and guides
  ([#188](https://github.com/cortega26/chile-hub/pull/188),
  [`c0fb654`](https://github.com/cortega26/chile-hub/commit/c0fb65461751940c0265b80e9f6f32623115b67e))

### Agregado

- **cli**: Add resolve-coords subcommand (plan 142 step 3)
  ([`8fedcc2`](https://github.com/cortega26/chile-hub/commit/8fedcc2aedc87b27b859f60e65bc65820df930cc))

- **data**: Publish DGAC historical precipitation layer (2013–2026)
  ([#191](https://github.com/cortega26/chile-hub/pull/191),
  [`f0ab451`](https://github.com/cortega26/chile-hub/commit/f0ab451afd098782191484aaf72995fae8faecd8))

- **mcp**: Add resolve_by_coords tool with lazy geo (plan 142 step 2)
  ([`8bfaef2`](https://github.com/cortega26/chile-hub/commit/8bfaef2bc498b4a4b5a1453437debfdf8ed992c8))

- **mcp**: Add resolve_regiones tool (plan 142 step 1)
  ([`77d5dee`](https://github.com/cortega26/chile-hub/commit/77d5dee5da7314c3f0803f8897adae51b2932958))

- **perfil**: Thread pobreza SAE summary into perfil_territorial_comunal
  ([`2b94608`](https://github.com/cortega26/chile-hub/commit/2b94608ae73d964caac05b8a1a5d9d4fa17f8b22))

- **research**: DGAC daily precipitation reproducible candidate
  ([#186](https://github.com/cortega26/chile-hub/pull/186),
  [`6cf3f79`](https://github.com/cortega26/chile-hub/commit/6cf3f79bfd82b97de7be701a4ed3a12fc5136f69))

- **research**: Extend DGAC precipitation archive to 143 valid months, 2013–2026
  ([#187](https://github.com/cortega26/chile-hub/pull/187),
  [`7fb3f7b`](https://github.com/cortega26/chile-hub/commit/7fb3f7b8e85fe745c1a6495aba0424a32cfd23db))

### Refactorizado

- **chile_hub**: ArtifactStore con caché por instancia; B019 fuera (plan 134a)
  ([#177](https://github.com/cortega26/chile-hub/pull/177),
  [`5380adb`](https://github.com/cortega26/chile-hub/commit/5380adb995d7e7ae5e1971e797206d457b6f0a41))

- **chile_hub**: Guardrail de superficie + ArtifactStore con caché por instancia (plan 134a)
  ([#177](https://github.com/cortega26/chile-hub/pull/177),
  [`5380adb`](https://github.com/cortega26/chile-hub/commit/5380adb995d7e7ae5e1971e797206d457b6f0a41))

- **chile_hub**: Motor de consulta a _query; sql() se queda (plan 134c)
  ([#179](https://github.com/cortega26/chile-hub/pull/179),
  [`6219f50`](https://github.com/cortega26/chile-hub/commit/6219f503ec6b6a7af704b448c203e15a3b92d4b1))

- **chile_hub**: Renderizadores de tablas a _reporting con goldens (plan 134b)
  ([#178](https://github.com/cortega26/chile-hub/pull/178),
  [`8f924f0`](https://github.com/cortega26/chile-hub/commit/8f924f0f42e74529a8938d11f2b65ad129400e2e))

- **extractores**: Descompone _parse_comuna_sheet y fetch_data (plan 133c)
  ([#176](https://github.com/cortega26/chile-hub/pull/176),
  [`3a5c54c`](https://github.com/cortega26/chile-hub/commit/3a5c54cf9fb557b3ba4474c1a5a109889ae9186e))

- **extractores**: Fetch_mode y centinelas por retorno explícito (plan 133b)
  ([#175](https://github.com/cortega26/chile-hub/pull/175),
  [`e1348f4`](https://github.com/cortega26/chile-hub/commit/e1348f499c66b1e9df417999da0a7a99fc73c4dc))

- **validation**: Paquete por dominio con fachada (plan 135)
  ([#180](https://github.com/cortega26/chile-hub/pull/180),
  [`e0b0ea5`](https://github.com/cortega26/chile-hub/commit/e0b0ea5551d22ccd851b5a150916336f48803912))

### Tests

- Resolver parity guardrail + fuzzy spike note (plan 142 step 4)
  ([`0b9e28e`](https://github.com/cortega26/chile-hub/commit/0b9e28eb15fa8d1c6804934831d3743fbea2af9d))

- **calidad_aire**: Cover stealth_get wiring, 403 fallback, no-curl_cffi degrade
  ([`b931f63`](https://github.com/cortega26/chile-hub/commit/b931f6367420f690df234fa9245663b0819805ee))

- **ci**: Guardrail against finanzas coverage re-drift (plan 143)
  ([`bee90fa`](https://github.com/cortega26/chile-hub/commit/bee90faafc0f57858ae3e3011ac0d4dffe6a6e48))

- **core**: Guardrail de superficie pública de ChileHub + regla companion (134a)
  ([#177](https://github.com/cortega26/chile-hub/pull/177),
  [`5380adb`](https://github.com/cortega26/chile-hub/commit/5380adb995d7e7ae5e1971e797206d457b6f0a41))

- **extractores**: Cubre los helpers extraídos de las god functions (133c)
  ([#176](https://github.com/cortega26/chile-hub/pull/176),
  [`3a5c54c`](https://github.com/cortega26/chile-hub/commit/3a5c54cf9fb557b3ba4474c1a5a109889ae9186e))


## 1.49.2 - 2026-10-13

### Corregido

- **extractores**: Import por paquete del SCHEMA compartido (CI #174)
  ([#174](https://github.com/cortega26/chile-hub/pull/174),
  [`7a11e57`](https://github.com/cortega26/chile-hub/commit/7a11e5715f349f51668a807fd9a34edc0e741610))

### Mantenimiento

- **ci**: Debug-133a dispara en push para diagnóstico del import
  ([#174](https://github.com/cortega26/chile-hub/pull/174),
  [`7a11e57`](https://github.com/cortega26/chile-hub/commit/7a11e5715f349f51668a807fd9a34edc0e741610))

- **ci**: Workflow temporal de diagnóstico para el import de autoridades_shared
  ([#174](https://github.com/cortega26/chile-hub/pull/174),
  [`7a11e57`](https://github.com/cortega26/chile-hub/commit/7a11e5715f349f51668a807fd9a34edc0e741610))

### Refactorizado

- **build**: Tabla única de insumos + _load_inputs como fachada (plan 132a)
  ([#169](https://github.com/cortega26/chile-hub/pull/169),
  [`d4eba57`](https://github.com/cortega26/chile-hub/commit/d4eba57d96e9a4583317514f767553b5e2a7776a))

- **build**: Tabla única de insumos + fachada _load_inputs (plan 132a)
  ([#169](https://github.com/cortega26/chile-hub/pull/169),
  [`d4eba57`](https://github.com/cortega26/chile-hub/commit/d4eba57d96e9a4583317514f767553b5e2a7776a))

- **builders**: Descompone build_dataset_metadata en helpers (plan 132c)
  ([#171](https://github.com/cortega26/chile-hub/pull/171),
  [`258d36b`](https://github.com/cortega26/chile-hub/commit/258d36b775bf2ca893652b844b54bc5a704f6baa))

- **cli**: Parser por grupos y dispatch por handlers (plan 132d)
  ([#172](https://github.com/cortega26/chile-hub/pull/172),
  [`7dec1f9`](https://github.com/cortega26/chile-hub/commit/7dec1f9bf1320833b93c6fcf6205dc3825545f19))

- **extractores**: Fuente única para SINIM y SCHEMA de autoridades (plan 133a)
  ([#174](https://github.com/cortega26/chile-hub/pull/174),
  [`7a11e57`](https://github.com/cortega26/chile-hub/commit/7a11e5715f349f51668a807fd9a34edc0e741610))

- **registry**: Descompone parse_dataset_spec + trinquete C901 (plan 132e)
  ([#173](https://github.com/cortega26/chile-hub/pull/173),
  [`66988fb`](https://github.com/cortega26/chile-hub/commit/66988fbe888b47870c265527ee2cc511faa59405))

- **reports**: Descompone build_hub_health en helpers (plan 132b)
  ([#170](https://github.com/cortega26/chile-hub/pull/170),
  [`1639ee8`](https://github.com/cortega26/chile-hub/commit/1639ee8c8c76e79248f93d9c59075603fed64011))

### Tests

- **build**: Invariantes de STAGING_INPUTS (plan 132a)
  ([#169](https://github.com/cortega26/chile-hub/pull/169),
  [`d4eba57`](https://github.com/cortega26/chile-hub/commit/d4eba57d96e9a4583317514f767553b5e2a7776a))


## 1.49.1 - 2026-10-13

### Corregido

- **audit**: Limpia re-export de UTC y companions del batch de lint
  ([#168](https://github.com/cortega26/chile-hub/pull/168),
  [`92966c5`](https://github.com/cortega26/chile-hub/commit/92966c51dd131406b859071e6dcf6a1c660f345a))

- **audit**: Plan 131 — correctitud P0 + trinquete de lint
  ([#168](https://github.com/cortega26/chile-hub/pull/168),
  [`92966c5`](https://github.com/cortega26/chile-hub/commit/92966c51dd131406b859071e6dcf6a1c660f345a))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`b72c40d`](https://github.com/cortega26/chile-hub/commit/b72c40dfe8a1eff5d5e232e6a8b5c6cb70fd5018))

### Documentación

- **audit**: Auditoría de prácticas 2026-10-13 + planes 131–138
  ([#167](https://github.com/cortega26/chile-hub/pull/167),
  [`f3e923c`](https://github.com/cortega26/chile-hub/commit/f3e923c82a4dca69be32e0156d30e8c493d11545))


## 1.49.0 - 2026-10-13

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`5160a37`](https://github.com/cortega26/chile-hub/commit/5160a37efe992ba88ce0a6c8f02326a10fedec41))

- **deps**: Bump actions/upload-artifact from 7.0.1 to 7.0.2
  ([#163](https://github.com/cortega26/chile-hub/pull/163),
  [`0cb4e10`](https://github.com/cortega26/chile-hub/commit/0cb4e106c70c116ee275d65dc8768f62c90dcba7))

### Integración continua

- Reemplaza el uvx twine sin pin por uv run desde el lock (ADR-024)
  ([#166](https://github.com/cortega26/chile-hub/pull/166),
  [`cd976c2`](https://github.com/cortega26/chile-hub/commit/cd976c2ddca762d74efaef4fe92be6d50bb3b8e7))

### Agregado

- **ci**: Adopta la política de autosanación (ADR-024)
  ([#166](https://github.com/cortega26/chile-hub/pull/166),
  [`cd976c2`](https://github.com/cortega26/chile-hub/commit/cd976c2ddca762d74efaef4fe92be6d50bb3b8e7))

### Tests

- **ci**: La aserción del matrix usa twine desde el lock (ADR-024)
  ([#166](https://github.com/cortega26/chile-hub/pull/166),
  [`cd976c2`](https://github.com/cortega26/chile-hub/commit/cd976c2ddca762d74efaef4fe92be6d50bb3b8e7))


## 1.48.3 - 2026-10-13

### Corregido

- **ci**: Align ruff pins and decouple Lighthouse guardrail from exact action SHA
  ([#165](https://github.com/cortega26/chile-hub/pull/165),
  [`9f1badd`](https://github.com/cortega26/chile-hub/commit/9f1badd63e996654d431a739d1f0053d5e78b327))

### Mantenimiento

- **deps**: Bump actions/download-artifact from 8.0.1 to 8.0.2
  ([#164](https://github.com/cortega26/chile-hub/pull/164),
  [`de370ff`](https://github.com/cortega26/chile-hub/commit/de370ff17412b94e97c76933deabffbcab63898c))

- **deps**: Bump astral-sh/setup-uv from 10.2.0 to 10.3.0
  ([#162](https://github.com/cortega26/chile-hub/pull/162),
  [`80c4f6f`](https://github.com/cortega26/chile-hub/commit/80c4f6f56fb220e7a79f26b955bb5b4287efeef1))

- **deps**: Bump the codeql-action group with 2 updates
  ([#161](https://github.com/cortega26/chile-hub/pull/161),
  [`d9c19e9`](https://github.com/cortega26/chile-hub/commit/d9c19e922f2cfe10be7e96ec479f8edf7807e509))

- **deps**: Sync uv.lock [skip ci] ([#160](https://github.com/cortega26/chile-hub/pull/160),
  [`d2b459a`](https://github.com/cortega26/chile-hub/commit/d2b459ae5ee16facf3d498f42786fdb796db6632))

- **deps**: Sync uv.lock [skip ci] ([#159](https://github.com/cortega26/chile-hub/pull/159),
  [`2fd1bf7`](https://github.com/cortega26/chile-hub/commit/2fd1bf76b5e4f0bc102da7863da4501a43e69a98))

- **deps**: Update polars requirement ([#159](https://github.com/cortega26/chile-hub/pull/159),
  [`2fd1bf7`](https://github.com/cortega26/chile-hub/commit/2fd1bf76b5e4f0bc102da7863da4501a43e69a98))

- **deps**: Update polars requirement from <2,>=1.44.1 to >=1.44.1,<3 in the python-runtime group
  ([#159](https://github.com/cortega26/chile-hub/pull/159),
  [`2fd1bf7`](https://github.com/cortega26/chile-hub/commit/2fd1bf76b5e4f0bc102da7863da4501a43e69a98))

- **deps-dev**: Bump the python-dev group with 4 updates
  ([#160](https://github.com/cortega26/chile-hub/pull/160),
  [`d2b459a`](https://github.com/cortega26/chile-hub/commit/d2b459ae5ee16facf3d498f42786fdb796db6632))

### Integración continua

- Align ruff pins with pyproject 0.17.0 after Dependabot bump
  ([#165](https://github.com/cortega26/chile-hub/pull/165),
  [`9f1badd`](https://github.com/cortega26/chile-hub/commit/9f1badd63e996654d431a739d1f0053d5e78b327))

### Tests

- **ci**: Make Lighthouse upload guardrail survive action pin bumps
  ([#165](https://github.com/cortega26/chile-hub/pull/165),
  [`9f1badd`](https://github.com/cortega26/chile-hub/commit/9f1badd63e996654d431a739d1f0053d5e78b327))


## 1.48.2 - 2026-10-10

### Corregido

- Recover RES archives across updated CKAN cutoff names
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))

- Recover RES snapshots across renamed annual cutoffs in capture-time order
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))

- Use regex digit classes to parse annual RES archive timestamps
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`b5a94d9`](https://github.com/cortega26/chile-hub/commit/b5a94d9512a06890dd30968cb9d598a710f42247))

### Code Style

- Align collision test path formatting with Ruff
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))

### Documentación

- Reflect six RES named-cutoff regression tests in inventory
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))

### Tests

- Recover renamed annual RES captures safely by timestamp, type and year
  ([#158](https://github.com/cortega26/chile-hub/pull/158),
  [`9ab5b9e`](https://github.com/cortega26/chile-hub/commit/9ab5b9ef2c9f7b12e51c6f31eb8901939238119a))


## 1.48.1 - 2026-10-10

### Corregido

- Archive RES raw captures exclusively instead of overwriting same-second snapshots
  ([#157](https://github.com/cortega26/chile-hub/pull/157),
  [`e3c125e`](https://github.com/cortega26/chile-hub/commit/e3c125e56971ef9f97401d116d05b4365bc71680))

- Preserve immutable RES raw captures across timestamp collisions
  ([#157](https://github.com/cortega26/chile-hub/pull/157),
  [`e3c125e`](https://github.com/cortega26/chile-hub/commit/e3c125e56971ef9f97401d116d05b4365bc71680))

### Code Style

- Align RES raw immutability regression tests with Ruff
  ([#157](https://github.com/cortega26/chile-hub/pull/157),
  [`e3c125e`](https://github.com/cortega26/chile-hub/commit/e3c125e56971ef9f97401d116d05b4365bc71680))

### Documentación

- Sync 1360-test inventory after RES raw immutability regressions
  ([#157](https://github.com/cortega26/chile-hub/pull/157),
  [`e3c125e`](https://github.com/cortega26/chile-hub/commit/e3c125e56971ef9f97401d116d05b4365bc71680))

### Tests

- Verify immutable same-second RAW archives and RES recovery with name collisions
  ([#157](https://github.com/cortega26/chile-hub/pull/157),
  [`e3c125e`](https://github.com/cortega26/chile-hub/commit/e3c125e56971ef9f97401d116d05b4365bc71680))


## 1.48.0 - 2026-10-10

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`ddba5f9`](https://github.com/cortega26/chile-hub/commit/ddba5f97079d61ee3d45f33e42b596988bdafb5a))

### Agregado

- **landing**: Rediseño editorial de chile-hub
  ([#154](https://github.com/cortega26/chile-hub/pull/154),
  [`57306cf`](https://github.com/cortega26/chile-hub/commit/57306cfe19a390121024e6b9977f3a9a699b6253))


## 1.47.18 - 2026-10-10

### Corregido

- Enforce annual RES resource year on live and snapshot recovery
  ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))

- Validate RES annual resource year before accepting data
  ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`faf8de1`](https://github.com/cortega26/chile-hub/commit/faf8de1714520af2ed2002e5a41f4daf12c7b1d7))

### Code Style

- Format RES year-alignment tests with Ruff
  ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))

- Ruff-format RES annual year guard ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))

### Documentación

- Sync test count for annual RES data-integrity guards
  ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))

### Tests

- Reject wrong-year RES data, recover older backups and allow legitimate overlaps
  ([#155](https://github.com/cortega26/chile-hub/pull/155),
  [`2ba1cad`](https://github.com/cortega26/chile-hub/commit/2ba1cada78e33e96f9bc3243d69e321f3d8840eb))


## 1.47.17 - 2026-10-10

### Corregido

- Reject invalid RES HTTP 200 bodies before accepting live data
  ([#153](https://github.com/cortega26/chile-hub/pull/153),
  [`1d2aaf1`](https://github.com/cortega26/chile-hub/commit/1d2aaf1c85e8d22c6c5b9ee1cf5bbe9e91b7d8f4))

- Validate RES HTTP 200 bodies before treating them as live
  ([#153](https://github.com/cortega26/chile-hub/pull/153),
  [`1d2aaf1`](https://github.com/cortega26/chile-hub/commit/1d2aaf1c85e8d22c6c5b9ee1cf5bbe9e91b7d8f4))

### Code Style

- Align RES mixed-response regression with Ruff formatter
  ([#153](https://github.com/cortega26/chile-hub/pull/153),
  [`1d2aaf1`](https://github.com/cortega26/chile-hub/commit/1d2aaf1c85e8d22c6c5b9ee1cf5bbe9e91b7d8f4))

### Documentación

- Sync README to 1352 collected tests ([#153](https://github.com/cortega26/chile-hub/pull/153),
  [`1d2aaf1`](https://github.com/cortega26/chile-hub/commit/1d2aaf1c85e8d22c6c5b9ee1cf5bbe9e91b7d8f4))

### Tests

- Cover HTTP 200 RES validation, snapshot recovery and fail-closed behavior
  ([#153](https://github.com/cortega26/chile-hub/pull/153),
  [`1d2aaf1`](https://github.com/cortega26/chile-hub/commit/1d2aaf1c85e8d22c6c5b9ee1cf5bbe9e91b7d8f4))


## 1.47.16 - 2026-10-10

### Corregido

- Reject unusable RES CSV snapshots and retry older versions
  ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))

- Validate RES CSV snapshots before recovery
  ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))

### Code Style

- Align RES snapshot sort with Ruff format ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))

### Documentación

- Update test inventory for four RES recovery regressions
  ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))

### Tests

- Cover RES snapshot validation, recovery ordering and fail-closed behavior
  ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))

- Encode realistic RES fixture and malformed UTF-8 correctly
  ([#152](https://github.com/cortega26/chile-hub/pull/152),
  [`ab8417c`](https://github.com/cortega26/chile-hub/commit/ab8417cc09efc39fe82c8d3252f8d39bd5448a97))


## 1.47.15 - 2026-10-10

### Corregido

- Disclose recovered RES snapshots in provenance
  ([#151](https://github.com/cortega26/chile-hub/pull/151),
  [`c1f0f50`](https://github.com/cortega26/chile-hub/commit/c1f0f5096e5fd5d6353942fa938c3c8bb81fc161))

- Disclose RES snapshot recovery instead of claiming live data
  ([#151](https://github.com/cortega26/chile-hub/pull/151),
  [`c1f0f50`](https://github.com/cortega26/chile-hub/commit/c1f0f5096e5fd5d6353942fa938c3c8bb81fc161))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`1e9f99c`](https://github.com/cortega26/chile-hub/commit/1e9f99ca4a24bb87e713cc0568d7ad4a6596bf2d))

### Documentación

- Sync README count after RES provenance regressions
  ([#151](https://github.com/cortega26/chile-hub/pull/151),
  [`c1f0f50`](https://github.com/cortega26/chile-hub/commit/c1f0f5096e5fd5d6353942fa938c3c8bb81fc161))

### Tests

- Cover RES mixed and snapshot-only provenance and fail-closed path
  ([#151](https://github.com/cortega26/chile-hub/pull/151),
  [`c1f0f50`](https://github.com/cortega26/chile-hub/commit/c1f0f5096e5fd5d6353942fa938c3c8bb81fc161))


## 1.47.14 - 2026-10-10

### Corregido

- Recover usable Censo 2024 communal workbooks
  ([#150](https://github.com/cortega26/chile-hub/pull/150),
  [`c2541d4`](https://github.com/cortega26/chile-hub/commit/c2541d495bbb25443fcbc08abc356bc8afba1900))

- Recover usable censo comunal XLSX snapshots
  ([#150](https://github.com/cortega26/chile-hub/pull/150),
  [`c2541d4`](https://github.com/cortega26/chile-hub/commit/c2541d495bbb25443fcbc08abc356bc8afba1900))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`225fb7e`](https://github.com/cortega26/chile-hub/commit/225fb7e08f7ef5e107b25917d45e0c76d6099249))

### Code Style

- Apply exact Ruff formatting for iteration 13
  ([#150](https://github.com/cortega26/chile-hub/pull/150),
  [`c2541d4`](https://github.com/cortega26/chile-hub/commit/c2541d495bbb25443fcbc08abc356bc8afba1900))

### Documentación

- Sync test count after four censo recovery regressions
  ([#150](https://github.com/cortega26/chile-hub/pull/150),
  [`c2541d4`](https://github.com/cortega26/chile-hub/commit/c2541d495bbb25443fcbc08abc356bc8afba1900))

### Tests

- Cover censo live validation and snapshot recovery
  ([#150](https://github.com/cortega26/chile-hub/pull/150),
  [`c2541d4`](https://github.com/cortega26/chile-hub/commit/c2541d495bbb25443fcbc08abc356bc8afba1900))


## 1.47.13 - 2026-10-10

### Corregido

- Recover Censo homes from validated Excel snapshots
  ([#149](https://github.com/cortega26/chile-hub/pull/149),
  [`674f0e8`](https://github.com/cortega26/chile-hub/commit/674f0e82f7ab7c7d2d4ac7eb429e659147603536))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`bebd0ec`](https://github.com/cortega26/chile-hub/commit/bebd0ec7480c1455f4524c97a8d4bc74db392d5a))


## 1.47.12 - 2026-10-10

### Corregido

- Validate MINSAL CSV and recover usable snapshots
  ([#148](https://github.com/cortega26/chile-hub/pull/148),
  [`d26fc4f`](https://github.com/cortega26/chile-hub/commit/d26fc4ff30827518ab62309f7fa95b57edeb6a97))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`0ca473a`](https://github.com/cortega26/chile-hub/commit/0ca473a13c460e56b75f1ab2dfdec6a278508e20))


## 1.47.11 - 2026-10-10

### Corregido

- Recover SINCA from valid JSON snapshots ([#147](https://github.com/cortega26/chile-hub/pull/147),
  [`85b5c86`](https://github.com/cortega26/chile-hub/commit/85b5c86b561495ccd8c62d99ef8a9f5acb70df47))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`14cd542`](https://github.com/cortega26/chile-hub/commit/14cd54277c72f2ed98b22a4e7e430563455f6e1e))


## 1.47.10 - 2026-10-10

### Corregido

- Recover MINEDUC rendimiento when unrar is missing
  ([#146](https://github.com/cortega26/chile-hub/pull/146),
  [`2221e41`](https://github.com/cortega26/chile-hub/commit/2221e41a16e0dd510b2f0f78e8964381885ea0af))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`253dd46`](https://github.com/cortega26/chile-hub/commit/253dd4665cf174ef050d76bcecf97a0d0642fee4))


## 1.47.9 - 2026-10-10

### Corregido

- Recover CNE consumption from validated Excel snapshots
  ([#145](https://github.com/cortega26/chile-hub/pull/145),
  [`9cd3c4e`](https://github.com/cortega26/chile-hub/commit/9cd3c4e76695ef8c8ed706237a4522fada1ed665))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`d8cc31f`](https://github.com/cortega26/chile-hub/commit/d8cc31f0c904854b8d48fbe754018e19a36d525c))


## 1.47.8 - 2026-10-10

### Corregido

- Recover MDS poverty estimates from nonempty XLSX snapshots
  ([#144](https://github.com/cortega26/chile-hub/pull/144),
  [`67c67fc`](https://github.com/cortega26/chile-hub/commit/67c67fc4c90a4bdbc71ef9572c4e6cbbc555fc13))


## 1.47.7 - 2026-10-10

### Corregido

- Recover MINEDUC from validated CSV snapshots
  ([#143](https://github.com/cortega26/chile-hub/pull/143),
  [`db1dbd7`](https://github.com/cortega26/chile-hub/commit/db1dbd78755b00f79f8f1d14e8db4493ab29b0fd))


## 1.47.6 - 2026-10-10

### Corregido

- Honor SINIM SpreadsheetML sparse cell indices
  ([#142](https://github.com/cortega26/chile-hub/pull/142),
  [`581b362`](https://github.com/cortega26/chile-hub/commit/581b362267031378f3098a74db93066485f69ee9))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`e814e58`](https://github.com/cortega26/chile-hub/commit/e814e5801da077ec789346a2d9645e030c11a947))


## 1.47.5 - 2026-10-10

### Corregido

- Skip corrupt MDS XLSX snapshots and use latest readable backup
  ([#141](https://github.com/cortega26/chile-hub/pull/141),
  [`3121cf0`](https://github.com/cortega26/chile-hub/commit/3121cf090ebee0b6bdc3f784e442208fab7760c4))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`78b11eb`](https://github.com/cortega26/chile-hub/commit/78b11ebf7b672940cd52ec175224b9b34e05c1a5))

### Documentación

- Sync test count for MDS recovery regression suite
  ([#141](https://github.com/cortega26/chile-hub/pull/141),
  [`3121cf0`](https://github.com/cortega26/chile-hub/commit/3121cf090ebee0b6bdc3f784e442208fab7760c4))

### Tests

- Recover poverty data from readable XLSX snapshots
  ([#141](https://github.com/cortega26/chile-hub/pull/141),
  [`3121cf0`](https://github.com/cortega26/chile-hub/commit/3121cf090ebee0b6bdc3f784e442208fab7760c4))

- Verify MDS corrupt workbook fallback and valid live provenance
  ([#141](https://github.com/cortega26/chile-hub/pull/141),
  [`3121cf0`](https://github.com/cortega26/chile-hub/commit/3121cf090ebee0b6bdc3f784e442208fab7760c4))


## 1.47.4 - 2026-10-09

### Corregido

- Honor MINEDUC CSV fallback when unrar is unavailable
  ([#140](https://github.com/cortega26/chile-hub/pull/140),
  [`7630919`](https://github.com/cortega26/chile-hub/commit/7630919dbf2e72b509d96f6de27c2fb7ae0b6e40))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`eff1614`](https://github.com/cortega26/chile-hub/commit/eff1614ef9c67f2a0d5b7f7124da26ad751d4ef3))

### Code Style

- Format MINEDUC recovery fixture tests ([#140](https://github.com/cortega26/chile-hub/pull/140),
  [`7630919`](https://github.com/cortega26/chile-hub/commit/7630919dbf2e72b509d96f6de27c2fb7ae0b6e40))

### Documentación

- Sync MINEDUC regression test count ([#140](https://github.com/cortega26/chile-hub/pull/140),
  [`7630919`](https://github.com/cortega26/chile-hub/commit/7630919dbf2e72b509d96f6de27c2fb7ae0b6e40))

### Tests

- Cover MINEDUC RAR extraction and failover without network
  ([#140](https://github.com/cortega26/chile-hub/pull/140),
  [`7630919`](https://github.com/cortega26/chile-hub/commit/7630919dbf2e72b509d96f6de27c2fb7ae0b6e40))

- Exercise MINEDUC fallback when unrar is missing
  ([#140](https://github.com/cortega26/chile-hub/pull/140),
  [`7630919`](https://github.com/cortega26/chile-hub/commit/7630919dbf2e72b509d96f6de27c2fb7ae0b6e40))


## 1.47.3 - 2026-10-09

### Corregido

- Degrade optional senate source on malformed Next.js JSON
  ([#139](https://github.com/cortega26/chile-hub/pull/139),
  [`3da34f7`](https://github.com/cortega26/chile-hub/commit/3da34f78ef9aab7d95754b87296d5f7ce17babaa))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`f312530`](https://github.com/cortega26/chile-hub/commit/f312530c99f6b27be10d8f66fc8b9edaf8712ea8))

### Documentación

- Sync collected test count after senate source regression tests
  ([#139](https://github.com/cortega26/chile-hub/pull/139),
  [`3da34f7`](https://github.com/cortega26/chile-hub/commit/3da34f78ef9aab7d95754b87296d5f7ce17babaa))

### Tests

- Cover Senate Next.js failures and Chamber district enrichment
  ([#139](https://github.com/cortega26/chile-hub/pull/139),
  [`3da34f7`](https://github.com/cortega26/chile-hub/commit/3da34f78ef9aab7d95754b87296d5f7ce17babaa))

- Cover Senate source failures and district enrichment
  ([#139](https://github.com/cortega26/chile-hub/pull/139),
  [`3da34f7`](https://github.com/cortega26/chile-hub/commit/3da34f78ef9aab7d95754b87296d5f7ce17babaa))


## 1.47.2 - 2026-10-09

### Corregido

- Normalize comuna keys for Wikipedia mandate enrichment
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- **test**: Reuse existing extractor import in inlined source tests
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

### Mantenimiento

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`2955694`](https://github.com/cortega26/chile-hub/commit/29556944b083012601cbf4b63c75d84714cefb8a))

- **ci**: Sync coverage badge from verified tests [skip ci]
  ([`87b0607`](https://github.com/cortega26/chile-hub/commit/87b0607da21e852678456470173d016c77f3c7de))

- **deps**: Bump astral-sh/setup-uv from 10.1.0 to 10.2.0
  ([#123](https://github.com/cortega26/chile-hub/pull/123),
  [`58295f0`](https://github.com/cortega26/chile-hub/commit/58295f06d0c37526963d835e8f32f90beda37b70))

- **deps**: Bump the codeql-action group with 2 updates
  ([#122](https://github.com/cortega26/chile-hub/pull/122),
  [`79cb73d`](https://github.com/cortega26/chile-hub/commit/79cb73d8a831c2c0ae7544e43b4a6328634bb81f))

- **deps**: Integra el bump de python-dev y retira el ignore de PYSEC-2026-2132
  ([#121](https://github.com/cortega26/chile-hub/pull/121),
  [`3ee0751`](https://github.com/cortega26/chile-hub/commit/3ee0751915ab0257c9478551ece889334b96b772))

- **deps**: Sync uv.lock [skip ci] ([#129](https://github.com/cortega26/chile-hub/pull/129),
  [`ee3a4ce`](https://github.com/cortega26/chile-hub/commit/ee3a4ce9e1a94094a2fa137ec6f4f6581053c67a))

- **deps**: Sync uv.lock [skip ci] ([#130](https://github.com/cortega26/chile-hub/pull/130),
  [`0a8d875`](https://github.com/cortega26/chile-hub/commit/0a8d87566e30f02e03592166c35cf90a8c76a02b))

- **deps**: Sync uv.lock [skip ci] ([#121](https://github.com/cortega26/chile-hub/pull/121),
  [`3ee0751`](https://github.com/cortega26/chile-hub/commit/3ee0751915ab0257c9478551ece889334b96b772))

- **deps-dev**: Bump duckdb ([#129](https://github.com/cortega26/chile-hub/pull/129),
  [`ee3a4ce`](https://github.com/cortega26/chile-hub/commit/ee3a4ce9e1a94094a2fa137ec6f4f6581053c67a))

- **deps-dev**: Bump duckdb from 1.5.5 to 1.5.6 in the python-pipeline group
  ([#129](https://github.com/cortega26/chile-hub/pull/129),
  [`ee3a4ce`](https://github.com/cortega26/chile-hub/commit/ee3a4ce9e1a94094a2fa137ec6f4f6581053c67a))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([#121](https://github.com/cortega26/chile-hub/pull/121),
  [`3ee0751`](https://github.com/cortega26/chile-hub/commit/3ee0751915ab0257c9478551ece889334b96b772))

- **deps-dev**: Bump the python-dev group with 4 updates
  ([#130](https://github.com/cortega26/chile-hub/pull/130),
  [`0a8d875`](https://github.com/cortega26/chile-hub/commit/0a8d87566e30f02e03592166c35cf90a8c76a02b))

### Code Style

- Format source fallback test fixture ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Keep source-contract fixtures compact and Ruff-formatted
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

### Integración continua

- Align ruff pins across pyproject, pre-commit and workflow
  ([`5d8f40f`](https://github.com/cortega26/chile-hub/commit/5d8f40f7cb1570072818ffeddb63532641f05a51))

- Sync verified coverage badge on successful main runs
  ([#137](https://github.com/cortega26/chile-hub/pull/137),
  [`9c18643`](https://github.com/cortega26/chile-hub/commit/9c18643292e394d66322b87997c7d53c3c566e77))

### Documentación

- Correct unsupported adoption claims in public engineering evidence
  ([#134](https://github.com/cortega26/chile-hub/pull/134),
  [`41836b3`](https://github.com/cortega26/chile-hub/commit/41836b39447d49dbf0c762711d203a8245e014f9))

- Make the README sell the value faster ([#131](https://github.com/cortega26/chile-hub/pull/131),
  [`83461eb`](https://github.com/cortega26/chile-hub/commit/83461eb97c0586c44342faa84824b80f50838d18))

- Refresh autoridades review and source notes
  ([`5d8f40f`](https://github.com/cortega26/chile-hub/commit/5d8f40f7cb1570072818ffeddb63532641f05a51))

- Refresh partidos review evidence
  ([`5d8f40f`](https://github.com/cortega26/chile-hub/commit/5d8f40f7cb1570072818ffeddb63532641f05a51))

- Sync collected test count after source-contract tests
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Sync generated README count after eleven regression tests
  ([#135](https://github.com/cortega26/chile-hub/pull/135),
  [`709c5da`](https://github.com/cortega26/chile-hub/commit/709c5dadf029fae6b7b530f4f8901dc4871738c6))

- Synchronize generated README test count (1286)
  ([#136](https://github.com/cortega26/chile-hub/pull/136),
  [`26f479c`](https://github.com/cortega26/chile-hub/commit/26f479c6d453765aea8568e9422bbd922ed7365b))

- **citation**: Añade ORCID del autor ([#128](https://github.com/cortega26/chile-hub/pull/128),
  [`2066d2e`](https://github.com/cortega26/chile-hub/commit/2066d2e05598429fd5c839f132f58815ef047fe2))

- **sostenibilidad**: Registra la decisión de no buscar sponsors por ahora
  ([#125](https://github.com/cortega26/chile-hub/pull/125),
  [`95800c9`](https://github.com/cortega26/chile-hub/commit/95800c9c0911d3b46169b1d60f5bfb09851c1f90))

- **trust**: Correct draft adoption and reliability claims
  ([#134](https://github.com/cortega26/chile-hub/pull/134),
  [`41836b3`](https://github.com/cortega26/chile-hub/commit/41836b39447d49dbf0c762711d203a8245e014f9))

- **trust**: Remove unsupported PyPI installation and zero-error claims
  ([#134](https://github.com/cortega26/chile-hub/pull/134),
  [`41836b3`](https://github.com/cortega26/chile-hub/commit/41836b39447d49dbf0c762711d203a8245e014f9))

### Refactorizado

- Isolate stagnation policy evaluation without changing gates
  ([#133](https://github.com/cortega26/chile-hub/pull/133),
  [`de318fa`](https://github.com/cortega26/chile-hub/commit/de318fa69eb4e53e2609ffefa38e25c70fa47511))

- Simplify stagnation policy gate and lock regression behavior
  ([#133](https://github.com/cortega26/chile-hub/pull/133),
  [`de318fa`](https://github.com/cortega26/chile-hub/commit/de318fa69eb4e53e2609ffefa38e25c70fa47511))

### Tests

- Apply Ruff formatting to bundle mock ([#136](https://github.com/cortega26/chile-hub/pull/136),
  [`26f479c`](https://github.com/cortega26/chile-hub/commit/26f479c6d453765aea8568e9422bbd922ed7365b))

- Backfill SIEDU parsing and MINEDUC aggregation regressions
  ([#135](https://github.com/cortega26/chile-hub/pull/135),
  [`709c5da`](https://github.com/cortega26/chile-hub/commit/709c5dadf029fae6b7b530f4f8901dc4871738c6))

- Characterize stagnation severity and deadline boundaries
  ([#133](https://github.com/cortega26/chile-hub/pull/133),
  [`de318fa`](https://github.com/cortega26/chile-hub/commit/de318fa69eb4e53e2609ffefa38e25c70fa47511))

- Correct parser fixture count and format long assertions
  ([#135](https://github.com/cortega26/chile-hub/pull/135),
  [`709c5da`](https://github.com/cortega26/chile-hub/commit/709c5dadf029fae6b7b530f4f8901dc4871738c6))

- Cover published health badges and bundle integrity
  ([#136](https://github.com/cortega26/chile-hub/pull/136),
  [`26f479c`](https://github.com/cortega26/chile-hub/commit/26f479c6d453765aea8568e9422bbd922ed7365b))

- Cover truthful badges and publishable archive failure paths
  ([#136](https://github.com/cortega26/chile-hub/pull/136),
  [`26f479c`](https://github.com/cortega26/chile-hub/commit/26f479c6d453765aea8568e9422bbd922ed7365b))

- Declare manifest explicitly in cleanup fixture
  ([#136](https://github.com/cortega26/chile-hub/pull/136),
  [`26f479c`](https://github.com/cortega26/chile-hub/commit/26f479c6d453765aea8568e9422bbd922ed7365b))

- Keep local-authority regression cases with existing extractor suite
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Local authority source fallbacks and comuna matching
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Match newline delimiters in workflow job guards
  ([#137](https://github.com/cortega26/chile-hub/pull/137),
  [`9c18643`](https://github.com/cortega26/chile-hub/commit/9c18643292e394d66322b87997c7d53c3c566e77))

- Protect local-authority source precedence and outages
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Raise meaningful coverage of SIEDU and MINEDUC extractors
  ([#135](https://github.com/cortega26/chile-hub/pull/135),
  [`709c5da`](https://github.com/cortega26/chile-hub/commit/709c5dadf029fae6b7b530f4f8901dc4871738c6))

- Remove redundant standalone suite to preserve test inventory
  ([#138](https://github.com/cortega26/chile-hub/pull/138),
  [`4010a32`](https://github.com/cortega26/chile-hub/commit/4010a32308960eca67d6424a8088587c2bfd335d))

- Satisfy Ruff formatting for MINEDUC HTTP mock
  ([#135](https://github.com/cortega26/chile-hub/pull/135),
  [`709c5da`](https://github.com/cortega26/chile-hub/commit/709c5dadf029fae6b7b530f4f8901dc4871738c6))

- Update workflow contracts and enforce coverage sync guardrails
  ([#137](https://github.com/cortega26/chile-hub/pull/137),
  [`9c18643`](https://github.com/cortega26/chile-hub/commit/9c18643292e394d66322b87997c7d53c3c566e77))


## 1.47.1 - 2026-09-30

### Corregido

- **deps**: Sube urllib3 2.8.0 y virtualenv 21.14.1 por CVEs de pip-audit
  ([`00aa568`](https://github.com/cortega26/chile-hub/commit/00aa5682275d184356826a7b9249a2891ffd3981))

### Documentación

- **sostenibilidad**: Anexa comparables y riesgo de host a la Auditoría 3
  ([#125](https://github.com/cortega26/chile-hub/pull/125),
  [`38e0abd`](https://github.com/cortega26/chile-hub/commit/38e0abd21a8fa4577e5f8a9d5a4cbd3f82f92c16))

- **sostenibilidad**: Registra la Auditoría 3 (veredicto D) e índice de decisiones
  ([#127](https://github.com/cortega26/chile-hub/pull/127),
  [`da479b3`](https://github.com/cortega26/chile-hub/commit/da479b36d08220fc865495845d61c6ef8642fc94))


## 1.47.0 - 2026-09-30

### Corregido

- **ci**: Resumen de auditoría legal estable en README (revisión plan 109)
  ([`cbeb572`](https://github.com/cortega26/chile-hub/commit/cbeb57228996164bd5589cb6a721d9dfaa039d93))

### Documentación

- **readme**: Sincroniza bloques generados tras merge de 109 + phase4
  ([`63f0848`](https://github.com/cortega26/chile-hub/commit/63f084801fd698bb39afba6fb7f41cab6aabedb8))

### Agregado

- **ci**: README sin datos volátiles y alerta de schedule roto
  ([`efad585`](https://github.com/cortega26/chile-hub/commit/efad58555c96416997ce9a3abf228a101553f1dc))


## 1.46.1 - 2026-09-30

### Corregido

- **release**: Sincroniza la version de server.json en el bump
  ([`54c1691`](https://github.com/cortega26/chile-hub/commit/54c1691511c603a4e9a7b80fc2bfaf6bef061620))

- **verify**: Readiness ya no exige el ZIP publicable no versionado
  ([`8261c39`](https://github.com/cortega26/chile-hub/commit/8261c390e3d98c5da09de1ab2704140b2f3cef1f))

### Mantenimiento

- **repo**: Deja de versionar el ZIP publicable
  ([`2fb7d15`](https://github.com/cortega26/chile-hub/commit/2fb7d15bb68df5362e03eea56dd073a3d0d1627d))

### Documentación

- **readme**: Sincroniza el conteo de tests tras W4 + server.json sync
  ([`22a755d`](https://github.com/cortega26/chile-hub/commit/22a755dd837a8205bea418c4f55e17a1323c2664))


## 1.46.0 - 2026-09-29

### Corregido

- **types**: Mypy verde en region_utils y _resolve_names_to_frame
  ([`62b1ff1`](https://github.com/cortega26/chile-hub/commit/62b1ff1763cbeb9c207e06040796f1dc30e7fabb))

### Mantenimiento

- **ci**: Mide performance en Lighthouse y sube el reporte
  ([`9c26728`](https://github.com/cortega26/chile-hub/commit/9c2672850cc89e538e05a69fab5bb76054d4293d))

### Code Style

- **tests**: Aplica ruff format a los tests de calidad_aire
  ([`3f0105a`](https://github.com/cortega26/chile-hub/commit/3f0105a975f94efca9487d4d243716487e5bf6c2))

- **tests**: Ordena el import de sync_release_artifact_version (ruff I001)
  ([`81f98ff`](https://github.com/cortega26/chile-hub/commit/81f98ff48c1ed3a07a3674c70b5218465cbb0816))

### Documentación

- **agents**: Alinea el protocolo de fuente caída con el código
  ([`7fc72b0`](https://github.com/cortega26/chile-hub/commit/7fc72b097b3f903dde0c23f6ddf58860a68390ab))

- **mcp**: Registry oficial + claim del README
  ([`5203d3a`](https://github.com/cortega26/chile-hub/commit/5203d3a59d3ccb506293483e958109bebf7a111b))

- **readme**: Sincroniza conteo de tests tras el backfill de gates (1181 -> 1211)
  ([`81701a6`](https://github.com/cortega26/chile-hub/commit/81701a68b7c5b482444e6a68231cdab3340f08e0))

### Agregado

- **core**: Resolve_regiones()
  ([`d64def0`](https://github.com/cortega26/chile-hub/commit/d64def03f0738a8fbae886f3b7692403e6a427a6))

- **dist**: Mide HF en adoption.json
  ([`e2ef696`](https://github.com/cortega26/chile-hub/commit/e2ef6964d8377dd255eeabeeffa9cbbb336ccf92))

### Mejorado

- **core**: Paraleliza check_sources y cachea el GeoParquet de resolve_by_coords
  ([`da4be85`](https://github.com/cortega26/chile-hub/commit/da4be859b3bbbcfaf1a6c661f7a352fdff2bae1e))

### Refactorizado

- **extractors**: Consolida write_staging en BaseExtractor
  ([`9ff7255`](https://github.com/cortega26/chile-hub/commit/9ff725592ec71c3c058b3feef28c1408ff6069f0))

### Tests

- **calidad-aire**: Cubre merge incremental de process_calidad_aire
  ([`0b1473f`](https://github.com/cortega26/chile-hub/commit/0b1473fe3c6b7d9c355074a125b687d7b37a941f))

- **ci**: Cubre check_companions regla por regla
  ([`98e90e0`](https://github.com/cortega26/chile-hub/commit/98e90e0bdab9eccc4b9baa654df5371b6c1ab2b2))

- **ci**: Cubre check_source_urls (clasificación y códigos de salida)
  ([`34d921c`](https://github.com/cortega26/chile-hub/commit/34d921cf45673788ed8f4e83f8c82ccf111d8f48))

- **release**: Cubre sync_release_artifact_version.main()
  ([`73cf443`](https://github.com/cortega26/chile-hub/commit/73cf44338c11737b414b66431075dbd8c53f8347))

- **verify**: Cubre ramas de fallo de indicadores diagnostics y top_issue
  ([`fcdc082`](https://github.com/cortega26/chile-hub/commit/fcdc082b12756adc22d103c420b40862fb5ce955))


## 1.45.0 - 2026-09-29

### Corregido

- **ci**: Pasa github.head_ref por env en dependabot-lock
  ([`d614467`](https://github.com/cortega26/chile-hub/commit/d614467a4ce1b2e4967d21e12cbe67130be478c6))

- **ci**: Pinnea entornos efímeros de publicación
  ([`f0e8746`](https://github.com/cortega26/chile-hub/commit/f0e8746f9864026ad6ad7beea4043431ae75e311))

- **dx**: Package-smoke prueba el CLI del venv, no el binario global
  ([`ee5becf`](https://github.com/cortega26/chile-hub/commit/ee5becfb346fb994e2d6b69589996bacd4afc86c))

- **landing**: Escapa HTML en los emisores JSON-LD
  ([`223dfe1`](https://github.com/cortega26/chile-hub/commit/223dfe1e272897afd2a2f40a1cf9f3ab10306d4a))

- **landing**: Sirve las fuentes localmente
  ([`d51f721`](https://github.com/cortega26/chile-hub/commit/d51f7218c164f21bb6d3de0432a57a83acccd748))

- **security**: Aborta la publicacion HF si la seleccion publicable queda vacia
  ([`6ddb705`](https://github.com/cortega26/chile-hub/commit/6ddb705a8bbdac4c9552484ac08ca75399ee138c))

- **security**: Extrae el RAR de MINEDUC en directorio temporal con unrar e
  ([`ba85f3c`](https://github.com/cortega26/chile-hub/commit/ba85f3cd1fb5d2dfe90a970cbc3783b3bb87f39b))

- **tooling**: Hace disparar el hook sync-docs con patrones de archivo
  ([`5ec16bb`](https://github.com/cortega26/chile-hub/commit/5ec16bbd57f25f5c5f0c03b7777ad1ef955a2161))

- **tooling**: Sincroniza ruff 0.16.8 en pre-commit y CI con pyproject
  ([`94fddf6`](https://github.com/cortega26/chile-hub/commit/94fddf6eecbc3dedc4efd107eb05e09c8108b95e))

### Mantenimiento

- **dx**: Doctor verifica uv.lock con --locked como CI
  ([`206f828`](https://github.com/cortega26/chile-hub/commit/206f82875ca03df5431f4e478c0c970db2c536ac))

- **tooling**: Elimina el shim inalcanzable src/chile_hub.py
  ([`6ee17e0`](https://github.com/cortega26/chile-hub/commit/6ee17e075f0822c507bb8af9ad84ab967c7c79c6))

- **vendor**: Actualiza DuckDB-Wasm del playground
  ([`915ee8c`](https://github.com/cortega26/chile-hub/commit/915ee8c8119027e23eea0cc98ce343d9389f2322))

### Documentación

- **dx**: Documenta la extraccion local stealth de autoridades_electas
  ([`8b2a634`](https://github.com/cortega26/chile-hub/commit/8b2a6349158ac4bf674927c7cc178e8566baa014))

- **dx**: Documenta uv como prerrequisito y falla claro en bootstrap
  ([`41367c5`](https://github.com/cortega26/chile-hub/commit/41367c5809767cbaf4ba1ebfbf17dcdb87d3ca65))

- **readme**: Sincroniza el conteo de tests tras la Wave 2 R1 (114/119/124)
  ([`f7636a6`](https://github.com/cortega26/chile-hub/commit/f7636a6c1fe9801057d5bf476ff29c522502878e))

- **readme**: Sincroniza el conteo de tests tras la Wave 2 R2 (112/113)
  ([`2085a07`](https://github.com/cortega26/chile-hub/commit/2085a07dfcefc3f14b9e64a5a1a87cca2972ee88))

### Agregado

- **registry**: Cierra cohort DatasetSpec con 3 specs y gate
  ([`1121cdc`](https://github.com/cortega26/chile-hub/commit/1121cdc948ca49b8c913edf16f7f890027613953))

### Mejorado

- **mcp**: Cachea parquet por proceso en las tools
  ([`3e766b3`](https://github.com/cortega26/chile-hub/commit/3e766b3062ba24796f1c999228e78bad9b8dda7f))


## 1.44.2 - 2026-09-29

### Corregido

- **release**: --version-only sincroniza los pines de installation.md
  ([`def1086`](https://github.com/cortega26/chile-hub/commit/def10866c6690c3be602fc454a57ee32b96a222e))


## 1.44.1 - 2026-09-29

### Corregido

- **ci**: Commitea el geojson del mapa junto al parquet candidate
  ([`4afef66`](https://github.com/cortega26/chile-hub/commit/4afef66fc29ee4cd084d294144e1fcc44dd0de95))

- **security**: Gatea release y pages por repo y evento del run disparador
  ([`661d77c`](https://github.com/cortega26/chile-hub/commit/661d77c96264a95ccfa6ecfa0dcfd50a44eb5e37))

- **seo**: Corrige año de finanzas, descargas por site-url y explorador SQL
  ([`832bd6f`](https://github.com/cortega26/chile-hub/commit/832bd6f95ea5545ccaddec8ecee04775186c816c))

- **tests**: Mide scripts/ en cobertura y corre MCP en CI
  ([`023c437`](https://github.com/cortega26/chile-hub/commit/023c4370450c5554606440eff3fd10c32a79de3c))

### Mantenimiento

- **docs**: Sincroniza conteo de tests de README (1147 -> 1151)
  ([`4a40723`](https://github.com/cortega26/chile-hub/commit/4a40723cf054ec62c49da63171852b9eff6e9dfe))

### Documentación

- Sincroniza pin de instalación, repunta planes archivados y agrega guardrails
  ([`7d172a3`](https://github.com/cortega26/chile-hub/commit/7d172a3b74222f437c551117e70edf814b2831fd))

- **agents**: Corrige hechos falsos del carril, capas y comandos CodeGraph
  ([`b1df764`](https://github.com/cortega26/chile-hub/commit/b1df76478ea265361a1aa482dec4c01fde110519))

- **readme**: Regenera conteo de tests tras plan 118
  ([`3526884`](https://github.com/cortega26/chile-hub/commit/3526884b407ba6dc18a5b2d5e1885008c0f91ba9))

- **readme**: Sincroniza el conteo de tests (1151) tras los guardrails del Plan 122
  ([`8ace7fc`](https://github.com/cortega26/chile-hub/commit/8ace7fc3f28e35c40e07400ce66af5876c6c72ad))

- **readme**: Sincroniza el conteo de tests tras Plan 115
  ([`96a24f8`](https://github.com/cortega26/chile-hub/commit/96a24f8f6307e1d57ba790a1a1424cfc5434a10a))

### Mejorado

- **vitales**: Descarga incremental de anuarios
  ([`14ec4ff`](https://github.com/cortega26/chile-hub/commit/14ec4fff2aa7cf4a73a24b52a970138760260fb3))

### Tests

- **ci**: Guardrail del gate de identidad de workflow_run
  ([`3a6f49d`](https://github.com/cortega26/chile-hub/commit/3a6f49d9eeef7cf080b6dd53f9c4408723192de7))


## 1.44.0 - 2026-09-29

### Documentación

- **adr**: ADR-023 — chile-hub es la última milla de los datos oficiales, no un portal
  ([#124](https://github.com/cortega26/chile-hub/pull/124),
  [`1464109`](https://github.com/cortega26/chile-hub/commit/1464109969428b856c10797fa0f1704dd060b998))

### Agregado

- Reposiciona chile-hub como la última milla de los datos oficiales (ADR-023)
  ([#124](https://github.com/cortega26/chile-hub/pull/124),
  [`1464109`](https://github.com/cortega26/chile-hub/commit/1464109969428b856c10797fa0f1704dd060b998))


## 1.43.1 - 2026-09-27

### Corregido

- **ci**: Source-urls instala el extra pipeline
  ([`cde52b6`](https://github.com/cortega26/chile-hub/commit/cde52b68c174da8b255282a55221d458a150ac4c))


## 1.43.0 - 2026-09-27

### Mantenimiento

- **deps**: Bump anyio in the uv group across 1 directory
  ([#100](https://github.com/cortega26/chile-hub/pull/100),
  [`c6fa487`](https://github.com/cortega26/chile-hub/commit/c6fa48785fc8817ab4b04651ce535b1dffafbd18))

- **deps**: Bump the codeql-action group with 2 updates
  ([#106](https://github.com/cortega26/chile-hub/pull/106),
  [`c0352fa`](https://github.com/cortega26/chile-hub/commit/c0352fae061757abf39ea3393a98051202d62818))

- **deps**: Sync uv.lock [skip ci] ([#105](https://github.com/cortega26/chile-hub/pull/105),
  [`b5f31e8`](https://github.com/cortega26/chile-hub/commit/b5f31e8a5ac699fa6daeff0212eb3597452cc53d))

- **deps**: Sync uv.lock [skip ci] ([#104](https://github.com/cortega26/chile-hub/pull/104),
  [`3b1b059`](https://github.com/cortega26/chile-hub/commit/3b1b059dd89090ea678271f96ee1fb98483455b4))

- **deps-dev**: Bump pandas from 3.0.3 to 3.0.6 in the python-pipeline group
  ([#104](https://github.com/cortega26/chile-hub/pull/104),
  [`3b1b059`](https://github.com/cortega26/chile-hub/commit/3b1b059dd89090ea678271f96ee1fb98483455b4))

- **deps-dev**: Bump pandas in the python-pipeline group
  ([#104](https://github.com/cortega26/chile-hub/pull/104),
  [`3b1b059`](https://github.com/cortega26/chile-hub/commit/3b1b059dd89090ea678271f96ee1fb98483455b4))

- **deps-dev**: Bump the python-dev group with 2 updates
  ([#105](https://github.com/cortega26/chile-hub/pull/105),
  [`b5f31e8`](https://github.com/cortega26/chile-hub/commit/b5f31e8a5ac699fa6daeff0212eb3597452cc53d))

### Agregado

- **docs**: Separa solicitar/aportar datasets con guía de 2 minutos
  ([#119](https://github.com/cortega26/chile-hub/pull/119),
  [`5b0e439`](https://github.com/cortega26/chile-hub/commit/5b0e4393e9809302f24e41028bb3d5e26ddbccc1))


## 1.42.0 - 2026-09-26

### Corregido

- **ci**: Resuelve CHROME_PATH en make lighthouse vía script compartido
  ([#118](https://github.com/cortega26/chile-hub/pull/118),
  [`7e958ce`](https://github.com/cortega26/chile-hub/commit/7e958cef05bdc7151968de227e4b856cc70e1def))

### Agregado

- **docs+ci**: Índice de capas en la doc, rutas por perfil y Lighthouse en CI
  ([#118](https://github.com/cortega26/chile-hub/pull/118),
  [`7e958ce`](https://github.com/cortega26/chile-hub/commit/7e958cef05bdc7151968de227e4b856cc70e1def))

- **docs+ci**: Índice de capas, rutas por perfil y Lighthouse en CI (Fase 3+4)
  ([#118](https://github.com/cortega26/chile-hub/pull/118),
  [`7e958ce`](https://github.com/cortega26/chile-hub/commit/7e958cef05bdc7151968de227e4b856cc70e1def))


## 1.41.0 - 2026-09-26

### Agregado

- **ux**: SQL Explorer 2.0 y shell de páginas por comuna
  ([`6e6cd97`](https://github.com/cortega26/chile-hub/commit/6e6cd9762130bd631707670ff82348aec949f67d))


## 1.40.0 - 2026-09-26

### Agregado

- **mapa**: Métricas del mapa en un asset propio y año de permisos completo
  ([`34f8593`](https://github.com/cortega26/chile-hub/commit/34f85935b7fbf163f5e1ba00e6b32f90213a7c08))


## 1.39.1 - 2026-09-26

### Corregido

- **mapa**: Elimina huecos y solapamientos entre comunas
  ([`6761352`](https://github.com/cortega26/chile-hub/commit/67613528c267306e1fdbb5c2f302299326da9061))


## 1.39.0 - 2026-09-26

### Agregado

- **mapa**: Choropleth interactivo de comunas con GeoJSON simplificado
  ([`4b19fdb`](https://github.com/cortega26/chile-hub/commit/4b19fdbe3f5ce8715f85c69c98a1c762458bc36b))


## 1.38.0 - 2026-09-26

### Corregido

- **landing**: Editor SQL a ancho completo y nav desktop en una línea
  ([`4f89006`](https://github.com/cortega26/chile-hub/commit/4f890067ad2559d67227bd47c9e920097f5de94f))

### Mantenimiento

- **readme**: Sync test count (1123) tras el guardián de notebooks
  ([`7ca5008`](https://github.com/cortega26/chile-hub/commit/7ca50081efed5627a888222f9bfbc7e66d5258b5))

### Documentación

- **distribution**: Causa del fallo del schedule en registro de adopción
  ([`7f201b9`](https://github.com/cortega26/chile-hub/commit/7f201b92abb9f7a4056c95f7512b148b63cadaf2))

- **distribution**: Registro de adopción 2026-09-26
  ([`7fc1aaf`](https://github.com/cortega26/chile-hub/commit/7fc1aaf4c3fc9e90a4a5f179da305a166fd72e37))

- **notebooks**: Ejecuta las recetas con outputs, gráficos y guardián
  ([`2024dc1`](https://github.com/cortega26/chile-hub/commit/2024dc1bcfb84117ab8fb5b852d593949d4ea3ce))

- **readme**: Capturas del sitio y clip WebP del explorador SQL
  ([`811eaba`](https://github.com/cortega26/chile-hub/commit/811eaba6e5899fa750ad85185dbda39fdd062b41))

### Agregado

- **landing**: Nav móvil, nombres legibles, conteos honestos y sin emojis
  ([`05362ac`](https://github.com/cortega26/chile-hub/commit/05362ac26c70bd2c1e6281b0fd953191a44ced28))


## 1.37.8 - 2026-09-26

### Corregido

- **ci**: Desarma el deadlock del gate build-synced y mueve la señal a verify
  ([`7652568`](https://github.com/cortega26/chile-hub/commit/76525685442ef09ecd94b27b8c15b0633dd9aa48))

- **ci**: Inputs del dispatch fuera del heredoc de provenance
  ([`d429a69`](https://github.com/cortega26/chile-hub/commit/d429a6945a13a9b6ba9bca7dfa88a4bcbbcb414d))

### Documentación

- **adr**: ADR-022 + plan 109 (README sin datos volátiles, alerta de schedule)
  ([`d4fc5aa`](https://github.com/cortega26/chile-hub/commit/d4fc5aa0a8326dc9fc0e96141452654b1f8d018e))

- **citation**: Agrega el DOI de Zenodo (concept 10.5281/zenodo.22968698)
  ([`6b0307f`](https://github.com/cortega26/chile-hub/commit/6b0307f5e6bfabc6fb047f097bb044ef908cfb03))

- **distribution**: Activación post-lanzamiento — caso de estudio, launch pack y adoption review
  ([`52d41dd`](https://github.com/cortega26/chile-hub/commit/52d41dd1cf4b5b227a51a3e25e80f3d0f4008806))

- **distribution**: Handoff de activación para agente + issues de leads
  ([`056baf7`](https://github.com/cortega26/chile-hub/commit/056baf7f0149e345c4bcf7cc82afc8706bcb70e2))


## 1.37.7 - 2026-09-25

### Corregido

- **release**: Snapshot liviano — geometría cruda fuera de git y wasm EH eliminado
  ([`9b4e559`](https://github.com/cortega26/chile-hub/commit/9b4e559b2cc69905f67555203b245e3708ba454d))


## 1.37.6 - 2026-09-25

### Corregido

- **ci**: Publish re-estampa la versión de main sobre el artifact adoptado
  ([`b2ac307`](https://github.com/cortega26/chile-hub/commit/b2ac3071f6b97d8064186cc5cb0be3f28c93d8c5))

### Documentación

- **todo**: Cierra el incidente con la cadena CI verificada end-to-end
  ([`61b65b8`](https://github.com/cortega26/chile-hub/commit/61b65b87d6f469bdae9e8a29c4ca2c6ebee6f584))


## 1.37.5 - 2026-09-25

### Corregido

- **ci**: Release y hf-publish adoptan el artifact anidado (data/normalized/)
  ([`58a9d34`](https://github.com/cortega26/chile-hub/commit/58a9d341963f1a1ee9f7a00d39022ff39d572261))


## 1.37.4 - 2026-09-25

### Corregido

- **http**: Descarga el Parquet remoto con requests (GitHub Pages sin Content-Length)
  ([`68d339d`](https://github.com/cortega26/chile-hub/commit/68d339d36bb56d036edd89d84f21db74d6172321))

### Mantenimiento

- **ci**: Amplía diagnóstico MINVU a matriz de fingerprints + browsers scrapling
  ([`b5686a2`](https://github.com/cortega26/chile-hub/commit/b5686a22c6f1329edb8f468c89080860267054f7))

- **ci**: Diagnóstico temporal de scrapling contra catalogo.minvu.cl
  ([`feac4a0`](https://github.com/cortega26/chile-hub/commit/feac4a09e84ec036e9aa10f2534a5f2af4e8ab42))

- **landing**: Sincroniza cache-buster a 1.37.3 + cierre de incidente MINVU
  ([`79cfaf1`](https://github.com/cortega26/chile-hub/commit/79cfaf14799faa90bde6067c43e987644d87483c))

### Documentación

- **permisos**: Documenta que scrapling no sortea el bloqueo de catalogo.minvu.cl
  ([`c23a6ab`](https://github.com/cortega26/chile-hub/commit/c23a6ab34815ce3a71c9b216c88c4cd02c81c452))


## 1.37.3 - 2026-09-25

### Corregido

- **extractores**: Permisos_edificacion en modo monthly con snapshot versionado + refresh de datos
  ([`8d30636`](https://github.com/cortega26/chile-hub/commit/8d3063607d4fcfed89a3b0a863b9c31d225114f5))

### Mantenimiento

- **ci**: Workflow temporal de diagnóstico de transporte MINVU
  ([`2e7cc89`](https://github.com/cortega26/chile-hub/commit/2e7cc89fb950c7beb70df43ccfab78f84dee094f))


## 1.37.2 - 2026-09-25

### Corregido

- **extractores**: Stealth_get compartido anti-403 + diagnóstico de fallback
  ([`ef37bb6`](https://github.com/cortega26/chile-hub/commit/ef37bb68737958d355eba79d92edf648ad058d0d))


## 1.37.1 - 2026-09-25

### Corregido

- **hf**: License_name válido para el schema de Hugging Face
  ([`83de106`](https://github.com/cortega26/chile-hub/commit/83de1065c371bed6611e873ade7f25d353366e74))

### Integración continua

- **hf**: Workflow manual para resincronizar el mirror de Hugging Face
  ([`425281a`](https://github.com/cortega26/chile-hub/commit/425281ac1f1bb915f836973f85cb3c4accf59b23))


## 1.37.0 - 2026-09-25

### Documentación

- **citation**: CITATION.cff, guía de citación y ruta DOI Zenodo
  ([`edd41a3`](https://github.com/cortega26/chile-hub/commit/edd41a31deeb25d39d0463f07f9b3c4b5f992b79))

### Agregado

- **hf**: Subsets por capa en el visor de Hugging Face + acceso hf://
  ([`5c3fd32`](https://github.com/cortega26/chile-hub/commit/5c3fd32510bd7c4bee61c581e778d1428604a8a2))

- **mcp**: Servidor MCP opcional (chile-hub[mcp]) para agentes
  ([`25b00ed`](https://github.com/cortega26/chile-hub/commit/25b00ed601e7e878091642fc70cdc2e805b075a8))

- **seo**: JSON-LD por dataset, sitemap index y llms.txt
  ([`528220f`](https://github.com/cortega26/chile-hub/commit/528220f32a58653d0efbda139b80ff90a7b7928f))

- **seo**: Páginas por comuna generadas en el deploy
  ([`330786e`](https://github.com/cortega26/chile-hub/commit/330786ee64e9b214caf3be27532a8ea9228c7ba9))


## 1.36.5 - 2026-09-21

### Corregido

- **analytics**: Make GoatCounter and download tracking work under the production CSP
  ([#101](https://github.com/cortega26/chile-hub/pull/101),
  [`88f7d96`](https://github.com/cortega26/chile-hub/commit/88f7d9640bdd7ab826aa670348fa70007a1448e5))

- **analytics**: Retira el contador GoatCounter no autorizado (ADR-020)
  ([#102](https://github.com/cortega26/chile-hub/pull/102),
  [`1fa810a`](https://github.com/cortega26/chile-hub/commit/1fa810a3ca73971a1e20543ae6cd67ee88b3e536))

- **tests**: Oráculo independiente para el top issue en vivo
  ([#103](https://github.com/cortega26/chile-hub/pull/103),
  [`3f7aad6`](https://github.com/cortega26/chile-hub/commit/3f7aad6c9e8f475349c2bc25e56e21427651a3f5))

- **tests**: Top issue en vivo por consistencia, no por nombre fijado
  ([#103](https://github.com/cortega26/chile-hub/pull/103),
  [`3f7aad6`](https://github.com/cortega26/chile-hub/commit/3f7aad6c9e8f475349c2bc25e56e21427651a3f5))

### Mantenimiento

- **deps**: Bump gitpython to 3.1.62 (PYSEC-2026-3982/3983/3984)
  ([#101](https://github.com/cortega26/chile-hub/pull/101),
  [`88f7d96`](https://github.com/cortega26/chile-hub/commit/88f7d9640bdd7ab826aa670348fa70007a1448e5))

### Documentación

- **python-badge**: Versiones desde requires-python, sin 3.10
  ([`e8e07d1`](https://github.com/cortega26/chile-hub/commit/e8e07d1fbd07db8132e23df8789b1ea8175412fb))


## 1.36.4 - 2026-09-15

### Corregido

- **adopcion**: User-Agent + reintentos + exit 1 si todo falla
  ([`700b432`](https://github.com/cortega26/chile-hub/commit/700b432ccd4415cdcaee1000a3290b071804fb4c))

### Documentación

- Auto-sync tras carrera con release [skip ci]
  ([`c8a0f07`](https://github.com/cortega26/chile-hub/commit/c8a0f072ea7007d7ec0f7632fe470135b3b780b7))

- **wave-6**: Marca 077-079 DONE/verificado con evidencia
  ([`f7f0727`](https://github.com/cortega26/chile-hub/commit/f7f0727437a9b34a9b45d412983e72bbc53ddff9))

- **wave-6**: SHAs de tracking tras rebase sobre 1.36.3
  ([`dff699a`](https://github.com/cortega26/chile-hub/commit/dff699ad3ef322f7296dd737d916425ea8441ff3))

### Tests

- **geo**: Round-trip GeoParquet 1.0/WKB del writer (079)
  ([`5d9b0a8`](https://github.com/cortega26/chile-hub/commit/5d9b0a86287b0f72f0587a1dd939304ccd250690))


## 1.36.3 - 2026-09-15

### Corregido

- **091-cierre + delincuencia**: Spec sync, retired tests y datos regenerados
  ([`be5eddb`](https://github.com/cortega26/chile-hub/commit/be5eddb3f88eae3b616a003673252e2bbfc45c41))

- **registry**: Delincuencia a maturity deprecated + live fallback_only
  ([`38e7f87`](https://github.com/cortega26/chile-hub/commit/38e7f87cc8f2963a226a3f05a4dc08c455972c92))

### Documentación

- **pendientes**: Tracking resuelto (091 cerrada, delincuencia, polars 1.44.2)
  ([`c6a774c`](https://github.com/cortega26/chile-hub/commit/c6a774c8aebe388e100a0abc23c066c2c9c0542a))


## 1.36.2 - 2026-09-15

### Corregido

- **099-seguimiento**: Inventario doc_sync + ancora base.py
  ([`261374b`](https://github.com/cortega26/chile-hub/commit/261374bc87bc632cfa07a8cb2d42ceb58c35c451))

### Documentación

- **097**: Counts, convencion de capas y criterios como puntero
  ([`de12198`](https://github.com/cortega26/chile-hub/commit/de12198892d5035bf3dffd231b1264262126b97d))

- **098**: Un hecho un dueño + anti-drift a 3 docs + regex fix
  ([`4fdc4ce`](https://github.com/cortega26/chile-hub/commit/4fdc4ce054be8493e779a11c35c96ef748a4f8b7))

- **wave-4**: Marca 097-098 DONE con commits y scoreboard
  ([`9463983`](https://github.com/cortega26/chile-hub/commit/9463983dee073384c2ccad2937999977f2ef8188))

- **wave-4**: SHAs de tracking tras rebase sobre 1.36.1
  ([`3976669`](https://github.com/cortega26/chile-hub/commit/39766697937ea1080e66da35d32fdcf5b929648e))

- **wave-5**: Marca 099-100 DONE con evidencia y scoreboard
  ([`3a9f1a8`](https://github.com/cortega26/chile-hub/commit/3a9f1a888de5ad440fee576a0e1b6d4493d2d515))

### Refactorizado

- **deuda**: _sinim_shared + idiom sys.path congelado
  ([`6763d00`](https://github.com/cortega26/chile-hub/commit/6763d003308a3833176abd419278d9bdfb6daab9))

- **sinim**: Normalize/metadata compartidos en _sinim_shared
  ([`8c5123c`](https://github.com/cortega26/chile-hub/commit/8c5123c317fe480b9894c4de22eeb6261210489f))


## 1.36.1 - 2026-09-15

### Corregido

- **sec**: XML de red via defusedxml (B314) + duckdb query acotado + pip-audit expiry
  ([`7beda93`](https://github.com/cortega26/chile-hub/commit/7beda9300b9077f648740fb3e08562b83640eece))

### Code Style

- **isort**: Orden canonico de ruff 0.16.7 (tomllib)
  ([`238bc10`](https://github.com/cortega26/chile-hub/commit/238bc10564eacd8528889e73df467ca41d12fd6d))

### Documentación

- **wave-3**: Marca 094-096 DONE con commits y scoreboard
  ([`896a380`](https://github.com/cortega26/chile-hub/commit/896a380c350c429b9aeeb397e381778c6fe21dcb))

- **wave-3**: SHAs de tracking tras rebase sobre 1.36.0
  ([`40a33a7`](https://github.com/cortega26/chile-hub/commit/40a33a73afb40c4c971b7bf3af22548bd5f32000))


## 1.36.0 - 2026-09-15

### Documentación

- Sync conteos tras wave-2 (tests 1030, anclas de lineas)
  ([`a9cdebc`](https://github.com/cortega26/chile-hub/commit/a9cdebc0b8436668f9adbfe536b0025616d0d10d))

- **roadmap**: Rastrea fix regex checker hallado en wave-2
  ([`24853a1`](https://github.com/cortega26/chile-hub/commit/24853a1dde1a628781e72e5a7d0c7c55cd73133b))

- **wave-2**: 092+093 DONE, 091 revertida con razon
  ([`8e49383`](https://github.com/cortega26/chile-hub/commit/8e493833855604449f2efbfa06fc0d1d30a90083))

- **wave-2**: Completa tracking DONE de 092 y 093
  ([`af6af5c`](https://github.com/cortega26/chile-hub/commit/af6af5cdf09e1ec4739c7799af84401a36ec3cda))

### Agregado

- **build**: Ausencia stable_publishable sin staging aborta ruidoso
  ([`bc3e02f`](https://github.com/cortega26/chile-hub/commit/bc3e02ff9bf5d3622bbdbecaee1b82814333069a))

### Mejorado

- **build**: Indicadores_hoy solo ultima fecha por codigo; sin paralelizar
  ([`c9d8c2a`](https://github.com/cortega26/chile-hub/commit/c9d8c2a716a38bb8ac70440e70f841c19b6aedf3))

- **validacion**: Partition_by, allowlist unica y cache LRU acotado
  ([`3a155bd`](https://github.com/cortega26/chile-hub/commit/3a155bd111546a2dfa997f5afe590b679f9304a3))


## 1.35.0 - 2026-09-15

### Corregido

- **bcentral**: Fechas UTC y throttle por submits espaciados
  ([`fbddeaa`](https://github.com/cortega26/chile-hub/commit/fbddeaad70c183aefb260a8b5cbca60dbb54e230))

- **calidad-aire**: Snapshot SINCA se reporta fallback, no live
  ([`2522d7d`](https://github.com/cortega26/chile-hub/commit/2522d7d79c076cbea11fb2b22f60460f176d744d))

- **landing**: Sync_landing_metadata falla ruidoso en vez de print
  ([`b751717`](https://github.com/cortega26/chile-hub/commit/b751717b62bfce4aa31a7c717fb92a0119ff844c))

### Documentación

- **wave-1**: Marca 086-090 DONE con commits y scoreboard
  ([`d9f0e95`](https://github.com/cortega26/chile-hub/commit/d9f0e9534a561ddfaf93fffb14543c8bbdf79c27))

### Agregado

- **gates**: Cobertura catalogo-validacion con exenciones explicitas
  ([`48a60be`](https://github.com/cortega26/chile-hub/commit/48a60be51de7a95fca6e2721f9363f2299f47cb7))

### Mejorado

- **build**: Una sola conversion to_pandas y skip pre-conversion
  ([`62143ac`](https://github.com/cortega26/chile-hub/commit/62143ac23f11aa6cf937311e8b7dcda5dd31d0d9))


## 1.34.2 - 2026-09-15

### Corregido

- **ci**: Import perezoso del shim en reports.py + guardrail AST
  ([#99](https://github.com/cortega26/chile-hub/pull/99),
  [`dec962c`](https://github.com/cortega26/chile-hub/commit/dec962c3311374462f363403c87017807a52a533))

### Mejorado

- **pipeline**: Snapshots atómicos, fix de timezone y fetch concurrente
  ([#99](https://github.com/cortega26/chile-hub/pull/99),
  [`dec962c`](https://github.com/cortega26/chile-hub/commit/dec962c3311374462f363403c87017807a52a533))


## 1.34.1 - 2026-09-15

### Corregido

- **landing**: Segunda ocurrencia hardcodeada del conteo (review PR #98)
  ([#98](https://github.com/cortega26/chile-hub/pull/98),
  [`2b780d7`](https://github.com/cortega26/chile-hub/commit/2b780d7aa8e640a8d59dcc219ab33dc804667680))

### Documentación

- Alinea README, landing y SOURCE_OF_TRUTH con el estado actual
  ([#98](https://github.com/cortega26/chile-hub/pull/98),
  [`2b780d7`](https://github.com/cortega26/chile-hub/commit/2b780d7aa8e640a8d59dcc219ab33dc804667680))

- **delincuencia**: Cuerpo en pasado/deprecated (responde review PR #97)
  ([`79598af`](https://github.com/cortega26/chile-hub/commit/79598afed8195d838b5771122014ae38ecd6a2ba))


## 1.34.0 - 2026-09-15

### Agregado

- **datasets**: Perfil_territorial_comunal consolida vitales, permisos y aire
  ([#95](https://github.com/cortega26/chile-hub/pull/95),
  [`0c8b693`](https://github.com/cortega26/chile-hub/commit/0c8b6937b2fcbaea3cb1032c5580dff1d481d241))


## 1.33.0 - 2026-09-15

### Mantenimiento

- **deps**: Bump astral-sh/setup-uv from 10.0.1 to 10.1.0
  ([#92](https://github.com/cortega26/chile-hub/pull/92),
  [`2d81233`](https://github.com/cortega26/chile-hub/commit/2d81233dc76a5cb68a18b0cc5843e7b6a00a7913))

- **deps**: Bump the codeql-action group across 1 directory with 2 updates
  ([#91](https://github.com/cortega26/chile-hub/pull/91),
  [`536ba17`](https://github.com/cortega26/chile-hub/commit/536ba170583f8ed4bd232255466205c9e2bb8297))

- **deps**: Sync uv.lock [skip ci] ([#90](https://github.com/cortega26/chile-hub/pull/90),
  [`0762ff1`](https://github.com/cortega26/chile-hub/commit/0762ff1d2e032d33494275fc7243649be6db3ec3))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([#90](https://github.com/cortega26/chile-hub/pull/90),
  [`0762ff1`](https://github.com/cortega26/chile-hub/commit/0762ff1d2e032d33494275fc7243649be6db3ec3))

### Agregado

- **datasets**: Add calidad_aire (SINCA, serie diaria incremental)
  ([#94](https://github.com/cortega26/chile-hub/pull/94),
  [`12061c4`](https://github.com/cortega26/chile-hub/commit/12061c4ad6758b30c4361205827a8e0876307693))


## 1.32.0 - 2026-09-15

### Corregido

- **datasets**: Gates de integridad para vitales y permisos (review PR #93)
  ([#93](https://github.com/cortega26/chile-hub/pull/93),
  [`f00dbc4`](https://github.com/cortega26/chile-hub/commit/f00dbc4b810d0c576eb7bd9b1726deaf3f5b27ae))

- **deps**: Ignore acotado de PYSEC-2026-2132 en pip-audit
  ([#93](https://github.com/cortega26/chile-hub/pull/93),
  [`f00dbc4`](https://github.com/cortega26/chile-hub/commit/f00dbc4b810d0c576eb7bd9b1726deaf3f5b27ae))

### Mantenimiento

- **deps**: Bump actions/deploy-pages from 5.0.0 to 5.0.1
  ([#89](https://github.com/cortega26/chile-hub/pull/89),
  [`607b1fe`](https://github.com/cortega26/chile-hub/commit/607b1fe7583b6023b511d49c454f495a4ba720a8))

- **deps**: Sync uv.lock [skip ci] ([#88](https://github.com/cortega26/chile-hub/pull/88),
  [`871e8f8`](https://github.com/cortega26/chile-hub/commit/871e8f873a564ad1519964618825189c7effbd6f))

- **deps-dev**: Bump the python-dev group with 4 updates
  ([#88](https://github.com/cortega26/chile-hub/pull/88),
  [`871e8f8`](https://github.com/cortega26/chile-hub/commit/871e8f873a564ad1519964618825189c7effbd6f))

### Agregado

- **datasets**: Add estadisticas_vitales (INE, 2010-2023)
  ([#93](https://github.com/cortega26/chile-hub/pull/93),
  [`f00dbc4`](https://github.com/cortega26/chile-hub/commit/f00dbc4b810d0c576eb7bd9b1726deaf3f5b27ae))

- **datasets**: Add permisos_edificacion (MINVU CEDOC, 2002-2026)
  ([#93](https://github.com/cortega26/chile-hub/pull/93),
  [`f00dbc4`](https://github.com/cortega26/chile-hub/commit/f00dbc4b810d0c576eb7bd9b1726deaf3f5b27ae))


## 1.31.1 - 2026-09-03

### Corregido

- **ci**: Prevent stale normalized + lock drift
  ([`f19b34e`](https://github.com/cortega26/chile-hub/commit/f19b34e1053ab2634f9ddadd85d6337a99735ce1))

### Mantenimiento

- **deps**: Bump the codeql-action group with 2 updates
  ([#87](https://github.com/cortega26/chile-hub/pull/87),
  [`cee5f63`](https://github.com/cortega26/chile-hub/commit/cee5f6331b611c93dd73f6cdec8bc020a201186c))

- **deps**: Sync uv.lock after dependabot bumps [skip ci]
  ([`c581a93`](https://github.com/cortega26/chile-hub/commit/c581a9372aebd77fa3c42999234b500ee6f9ca20))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([#86](https://github.com/cortega26/chile-hub/pull/86),
  [`e1120cf`](https://github.com/cortega26/chile-hub/commit/e1120cf9073fb617def08e5f5af707194cf35b41))


## 1.31.0 - 2026-08-24

### Agregado

- **registry**: Phase 3C alias and derived cohort (2 datasets)
  ([`936494b`](https://github.com/cortega26/chile-hub/commit/936494b3910449861b825e85a46fddfaa79f9549))

- **registry**: Phase 3D exceptional cohort (7 datasets) — complete 22-spec migration
  ([`5c4c1a9`](https://github.com/cortega26/chile-hub/commit/5c4c1a9f6e10e73ab86bc50df98f388254983773))


## 1.30.0 - 2026-08-24

### Agregado

- **registry**: Phase 3A direct stable cohort (9 datasets)
  ([`b2b4a96`](https://github.com/cortega26/chile-hub/commit/b2b4a9673d64efe59656c052f124cbccda18b133))

- **registry**: Phase 3B shared-source cohort (regiones, provincias, comunas)
  ([`3f024e3`](https://github.com/cortega26/chile-hub/commit/3f024e3a238082ae0533d9240021643761fcb12e))


## 1.29.0 - 2026-08-24

### Corregido

- **landing**: Show current package version
  ([`6658c30`](https://github.com/cortega26/chile-hub/commit/6658c300961456a480a12381ef89b6e1c137b0c1))

### Documentación

- Auto-sync tras carrera con release [skip ci]
  ([`52aa686`](https://github.com/cortega26/chile-hub/commit/52aa6867c2830bb31fb30175f4a683f4a72e80f6))

### Agregado

- **registry**: Phase 2 DatasetSpec pilot for partidos_politicos
  ([`10ebf71`](https://github.com/cortega26/chile-hub/commit/10ebf711ef8ecf55c9b1c51d6b7d3feed0e8a950))


## 1.28.8 - 2026-08-22

### Corregido

- **landing**: Polish mobile layout
  ([`e00caa9`](https://github.com/cortega26/chile-hub/commit/e00caa9933bff72ccf852e729e046f8a4278c67c))


## 1.28.7 - 2026-08-22

### Corregido

- **release**: Verify landing metadata before commit
  ([`11ad400`](https://github.com/cortega26/chile-hub/commit/11ad4003f904c0fd1f66b8e82b0ede7ac873feca))

### Mantenimiento

- **deps**: Bump astral-sh/setup-uv from 9.0.0 to 10.0.1
  ([#81](https://github.com/cortega26/chile-hub/pull/81),
  [`bd01786`](https://github.com/cortega26/chile-hub/commit/bd01786b48264515a9a2c1142d04f5b84ab09d17))

- **deps**: Bump the codeql-action group with 2 updates
  ([#80](https://github.com/cortega26/chile-hub/pull/80),
  [`efb3d10`](https://github.com/cortega26/chile-hub/commit/efb3d1068003988b0d7828fc010cbf17ff3fe05d))

- **deps-dev**: Bump the python-dev group across 1 directory with 4 updates
  ([#82](https://github.com/cortega26/chile-hub/pull/82),
  [`3bb923c`](https://github.com/cortega26/chile-hub/commit/3bb923ca1bd9017088c74ef17cdb221749d4d7a8))


## 1.28.6 - 2026-08-22

### Corregido

- **deps**: Upgrade pip to resolve audit finding
  ([`57b06f9`](https://github.com/cortega26/chile-hub/commit/57b06f942cd90c2c0c8f35ec3064e3fae1516e33))

- **landing**: Sync app cache version
  ([`0cabffc`](https://github.com/cortega26/chile-hub/commit/0cabffc45a81452d89d58f88be41723168233a9a))

- **res**: Tipos Date en fecha_* de empresas; codigo_comuna en fallback de cead
  ([`2de14af`](https://github.com/cortega26/chile-hub/commit/2de14af67898db6612d8be069e2f5a1701ede75b))

### Mantenimiento

- **codegraph**: Ignora todo .codegraph/ salvo .gitignore
  ([`80da68f`](https://github.com/cortega26/chile-hub/commit/80da68f8951ac969e788972bcf7e45767abce38e))

### Documentación

- Auto-sync tras carrera con release [skip ci]
  ([`273abbe`](https://github.com/cortega26/chile-hub/commit/273abbe3c269afa88930ddfdd44354ad7ec279b6))

### Refactorizado

- **build**: Registro central de tipos de staging (schema_overrides)
  ([`5e60466`](https://github.com/cortega26/chile-hub/commit/5e6046695a6d79bd97691ea02ca3f39b84c48f7a))


## 1.28.5 - 2026-08-13

### Corregido

- **landing**: Tolerancia direccional de version en el badge (misma ventana release->publish)
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))

- **res**: Tipos canonicos en el merge incremental — anio/capital/fechas
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))

- **res**: Tipos canónicos en el merge incremental (bug del dispatch)
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))

- **verify**: Tolerancia direccional de version en hub_bundle (mismo patron que pipeline_metadata)
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))

- **verify**: Tolerancia direccional de version en pipeline_metadata
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))

### Tests

- Version futura con +5 (robusto a la ventana release->publish)
  ([#78](https://github.com/cortega26/chile-hub/pull/78),
  [`8a246b6`](https://github.com/cortega26/chile-hub/commit/8a246b6fff8ffc701ede86178b25b14d37ab1686))


## 1.28.4 - 2026-08-13

### Corregido

- **ci**: Eliminar carreras de escritura sobre main (release no escribe datos)
  ([#77](https://github.com/cortega26/chile-hub/pull/77),
  [`c2d1455`](https://github.com/cortega26/chile-hub/commit/c2d145529d878973da8b0476903265b2528c1fb3))

- **ci**: Eliminar carreras de escritura sobre main — release no escribe datos (write-races)
  ([#77](https://github.com/cortega26/chile-hub/pull/77),
  [`c2d1455`](https://github.com/cortega26/chile-hub/commit/c2d145529d878973da8b0476903265b2528c1fb3))

- **ci**: P1x2 + P2 de la review del PR #77 — artifact lleva derivados, release commitea index/app
  ([#77](https://github.com/cortega26/chile-hub/pull/77),
  [`c2d1455`](https://github.com/cortega26/chile-hub/commit/c2d145529d878973da8b0476903265b2528c1fb3))


## 1.28.3 - 2026-08-13

### Corregido

- **test**: INDICADORES_NON_SYNTHETIC_DELIVERY incluye ine_override
  ([#76](https://github.com/cortega26/chile-hub/pull/76),
  [`1f37e2d`](https://github.com/cortega26/chile-hub/commit/1f37e2d9bbb2376da3672bf9733905f616b4f47d))

### Documentación

- Auto-sync tras carrera con release [skip ci]
  ([`ff8dd74`](https://github.com/cortega26/chile-hub/commit/ff8dd740780971d63f162192853bbcb668291e26))

- Auto-sync tras carrera con release [skip ci]
  ([`aa8274e`](https://github.com/cortega26/chile-hub/commit/aa8274ec64aefecab25fadcd8c4874f953ada2ec))

- Quality summary 95.2 — destraba Check build-synced files del publish
  ([`89276e4`](https://github.com/cortega26/chile-hub/commit/89276e43002e3af5dabdcd31a4878cf1f3b41ed9))

- README quality summary 94.2 -> 95.2 (Plan 084)
  ([`3cfb158`](https://github.com/cortega26/chile-hub/commit/3cfb158ce0e54e1475d224c756fe3dae63777791))

- **e2e**: Quita el ejemplo de script individual archivado
  ([#75](https://github.com/cortega26/chile-hub/pull/75),
  [`d18088e`](https://github.com/cortega26/chile-hub/commit/d18088e9abcf039512cd017050172d2e21a285e7))

### Tests

- Higiene — sin red real, sleeps inyectados, guards, e2e congelados (Plan 080)
  ([#75](https://github.com/cortega26/chile-hub/pull/75),
  [`d18088e`](https://github.com/cortega26/chile-hub/commit/d18088e9abcf039512cd017050172d2e21a285e7))

- Higiene — sin red real, sleeps, guards, e2e congelados (Plan 080)
  ([#75](https://github.com/cortega26/chile-hub/pull/75),
  [`d18088e`](https://github.com/cortega26/chile-hub/commit/d18088e9abcf039512cd017050172d2e21a285e7))


## 1.28.2 - 2026-08-13

### Corregido

- **res**: Contrato del merge incremental — padding de regiones y dedup por clave
  ([#74](https://github.com/cortega26/chile-hub/pull/74),
  [`7988f98`](https://github.com/cortega26/chile-hub/commit/7988f985fa3208901765aeab4e5e388fffae6866))

### Mejorado

- **res**: Fetch incremental — solo el anio en curso (Plan 076)
  ([#74](https://github.com/cortega26/chile-hub/pull/74),
  [`7988f98`](https://github.com/cortega26/chile-hub/commit/7988f985fa3208901765aeab4e5e388fffae6866))

- **res**: Fetch incremental — solo el año en curso (Plan 076)
  ([#74](https://github.com/cortega26/chile-hub/pull/74),
  [`7988f98`](https://github.com/cortega26/chile-hub/commit/7988f985fa3208901765aeab4e5e388fffae6866))


## 1.28.1 - 2026-08-13

### Corregido

- **ine**: Acoplar valor y periodo en el regex del override (Plan 075)
  ([#73](https://github.com/cortega26/chile-hub/pull/73),
  [`3181254`](https://github.com/cortega26/chile-hub/commit/318125410ce60b7952f1689aea166ab9971fed40))

- **ine**: Acoplar valor y período en el regex del override (Plan 075)
  ([#73](https://github.com/cortega26/chile-hub/pull/73),
  [`3181254`](https://github.com/cortega26/chile-hub/commit/318125410ce60b7952f1689aea166ab9971fed40))

- **ine**: Rechazar apertura de contenedor anidado en el span (Plan 075)
  ([#73](https://github.com/cortega26/chile-hub/pull/73),
  [`3181254`](https://github.com/cortega26/chile-hub/commit/318125410ce60b7952f1689aea166ab9971fed40))

### Documentación

- **adr**: ADR-017 — cadena multi-fuente para el override de IPC (Plan 085)
  ([#72](https://github.com/cortega26/chile-hub/pull/72),
  [`37a9b4d`](https://github.com/cortega26/chile-hub/commit/37a9b4dc5f988710b6f47ba64f2ccffdd3accdfc))

- **adr**: Alcance exacto del escape hatch del ADR-017
  ([#72](https://github.com/cortega26/chile-hub/pull/72),
  [`37a9b4d`](https://github.com/cortega26/chile-hub/commit/37a9b4dc5f988710b6f47ba64f2ccffdd3accdfc))


## 1.28.0 - 2026-08-13

### Agregado

- **registry**: 4 fixes de la review del PR #71 (Plan 084)
  ([#71](https://github.com/cortega26/chile-hub/pull/71),
  [`384376d`](https://github.com/cortega26/chile-hub/commit/384376dd65ca3194e0fdbbaf46f258e3d8bb2ab5))

- **registry**: Promover perfil_territorial_comunal al bundle estable (Plan 084)
  ([#71](https://github.com/cortega26/chile-hub/pull/71),
  [`384376d`](https://github.com/cortega26/chile-hub/commit/384376dd65ca3194e0fdbbaf46f258e3d8bb2ab5))

### Tests

- **chile_hub**: Bundle_summary agnostico a la generacion de datos
  ([#71](https://github.com/cortega26/chile-hub/pull/71),
  [`384376d`](https://github.com/cortega26/chile-hub/commit/384376dd65ca3194e0fdbbaf46f258e3d8bb2ab5))


## 1.27.0 - 2026-08-13

### Corregido

- **verify**: Gate de review counts tolerante a datos del ultimo publish
  ([#70](https://github.com/cortega26/chile-hub/pull/70),
  [`b723048`](https://github.com/cortega26/chile-hub/commit/b723048924eb9f3edcfdbca79b810ffadc58a05b))

### Agregado

- **health**: Senal proactiva de review_by upcoming/due (Plan 083)
  ([#70](https://github.com/cortega26/chile-hub/pull/70),
  [`b723048`](https://github.com/cortega26/chile-hub/commit/b723048924eb9f3edcfdbca79b810ffadc58a05b))

- **health**: Señal proactiva de review_by upcoming/due (Plan 083)
  ([#70](https://github.com/cortega26/chile-hub/pull/70),
  [`b723048`](https://github.com/cortega26/chile-hub/commit/b723048924eb9f3edcfdbca79b810ffadc58a05b))


## 1.26.0 - 2026-08-12

### Documentación

- Quickstart R, marcas de carril, inventario de extractores (Plan 081)
  ([#68](https://github.com/cortega26/chile-hub/pull/68),
  [`a20ceeb`](https://github.com/cortega26/chile-hub/commit/a20ceeb3a32e819d2c9d3ef3cb3aeeb5e5cccda4))

- **r-quickstart**: Opcion C sin INSTALL httpfs (rutas locales, offline-safe)
  ([#68](https://github.com/cortega26/chile-hub/pull/68),
  [`a20ceeb`](https://github.com/cortega26/chile-hub/commit/a20ceeb3a32e819d2c9d3ef3cb3aeeb5e5cccda4))

### Agregado

- **landing**: Carril candidate visible en la landing (Plan 082)
  ([#69](https://github.com/cortega26/chile-hub/pull/69),
  [`afaa96b`](https://github.com/cortega26/chile-hub/commit/afaa96bd88663bff04b38d8dbf4581a24aedb3cb))

- **landing**: Seccion candidate visible + fix grid estables (Plan 082)
  ([#69](https://github.com/cortega26/chile-hub/pull/69),
  [`afaa96b`](https://github.com/cortega26/chile-hub/commit/afaa96bd88663bff04b38d8dbf4581a24aedb3cb))

### Tests

- **landing**: Deriva el nombre candidate del bundle en el smoke test
  ([#69](https://github.com/cortega26/chile-hub/pull/69),
  [`afaa96b`](https://github.com/cortega26/chile-hub/commit/afaa96bd88663bff04b38d8dbf4581a24aedb3cb))


## 1.25.1 - 2026-08-12

### Corregido

- **validation**: El punto más reciente ≤0 se evalúa con detector de nivel (Plan 074)
  ([`efa42a2`](https://github.com/cortega26/chile-hub/commit/efa42a2ddbcbccd057ff425269fb7dc161a8b614))

- **validation**: Ruptura de serie constante con MAD=0 se reporta (P2 del 074)
  ([`aef3e3f`](https://github.com/cortega26/chile-hub/commit/aef3e3fd077406c3c2ffa667ed0bfe556d32c271))

### Mantenimiento

- Ignora codegraph.lock (artefacto local del indexador)
  ([`b12bf72`](https://github.com/cortega26/chile-hub/commit/b12bf72acbbd51dbf22c27edb58b97bd999357c2))

### Documentación

- Sincroniza conteo de validation.py (1505)
  ([`631443e`](https://github.com/cortega26/chile-hub/commit/631443eac5977691b79fb8d43061b68b1ff3469e))


## 1.25.0 - 2026-08-12

### Corregido

- **artifacts**: El catálogo del bundle ZIP solo declara capas incluidas
  ([`e9d6041`](https://github.com/cortega26/chile-hub/commit/e9d6041f5ed9cd704f594be259cbd0271c6fd023))

- **artifacts**: El manifest embebido describe el catálogo filtrado del ZIP
  ([`ee99e7a`](https://github.com/cortega26/chile-hub/commit/ee99e7a6ea9cc3a35b2a57ad795a7e7c93e66f27))

- **artifacts**: Tipo del catálogo filtrado (mypy) y round-trip con catálogo
  ([`76e123a`](https://github.com/cortega26/chile-hub/commit/76e123abbaaaabdb509ed582917083819630027f))

- **ci**: CodeQL tambien escucha merge_group (check requerido de la cola)
  ([`f41143f`](https://github.com/cortega26/chile-hub/commit/f41143f9518b32a963adac7b420807eef4c67938))

- **data_manager**: Validar el ZIP antes de borrar la caché verificada
  ([`19d1608`](https://github.com/cortega26/chile-hub/commit/19d1608582526f95022e29522ea5b150e0496414))

- **data_manager**: Zip-slip guard en _extract_bundle (Plan 072)
  ([`a1e50d3`](https://github.com/cortega26/chile-hub/commit/a1e50d3aef6a3cdd5abf446fd52d33ff22fea37c))

- **extractors**: El override INE es delivery visible, no backfill enmascarado
  ([`6ef22fd`](https://github.com/cortega26/chile-hub/commit/6ef22fdd2ff96368261f94e773336fa725bdb08b))

- **hf**: Delete_patterns en el mirror, e2e 059 a 17, AGENTS.md 17 capas
  ([`cc4cc8e`](https://github.com/cortega26/chile-hub/commit/cc4cc8ebea7ad4fa450e1d82d53bbcdb60ad67c3))

- **hf**: El mirror filtra por publication_track del registry (nunca candidate)
  ([`d34462f`](https://github.com/cortega26/chile-hub/commit/d34462fdfa43945fe47dea2627db97107c59c626))

- **package**: El contrato del wheel sobrevive a as_file() efímero (P2)
  ([`84f84e3`](https://github.com/cortega26/chile-hub/commit/84f84e310a57dc6cde815e0089be6d80852c0132))

- **package**: Incluir contracts en el sdist (build sdist→wheel en CI)
  ([`df91b93`](https://github.com/cortega26/chile-hub/commit/df91b93d2eb74db9e01f654711526c830c369230))

- **release**: El override INE es age-gated (no puede publicar stale indefinidamente)
  ([`17ff5de`](https://github.com/cortega26/chile-hub/commit/17ff5debb2d6d417b5dc9801a793a54848d6fa7c))

### Mantenimiento

- Trigger CI en merge-queue-ready (fix CodeQL + sync docs)
  ([`9e9e253`](https://github.com/cortega26/chile-hub/commit/9e9e2533df264c8e3040200f520e5e38eb959919))

- Trigger CI on docs-gate-auto-heal branch
  ([`8c72956`](https://github.com/cortega26/chile-hub/commit/8c72956c04967fcf8511bfeba639d6c3edd982b8))

- Trigger CI tras fix P1 (job docs-autosync separado)
  ([`fd672e7`](https://github.com/cortega26/chile-hub/commit/fd672e711615f71e78bb469ac46b394233428435))

### Integración continua

- **docs**: Auto-heal del gate de sync en push a main (carrera con releases)
  ([`5e81f86`](https://github.com/cortega26/chile-hub/commit/5e81f86e29ce0709fd647b644c6c5bb04e25bc63))

- **docs**: Auto-heal del gate de sync en push a main (carrera con releases)
  ([`c067db0`](https://github.com/cortega26/chile-hub/commit/c067db010f0939bcf0f22f3468c0b9feee7ec650))

### Documentación

- Sincroniza conteo de tests tras guardrail de merge group [skip ci]
  ([`b6a47b4`](https://github.com/cortega26/chile-hub/commit/b6a47b4ad326c1539862652495107101255018cb))

### Agregado

- **ci**: Prepara el workflow para la merge queue de GitHub (evento merge_group)
  ([`53781e2`](https://github.com/cortega26/chile-hub/commit/53781e2c8224633d73b3021a46ce53e7e049f427))

- **package**: Contratos disponibles para consumidores instalados (Plan 073)
  ([`6691476`](https://github.com/cortega26/chile-hub/commit/66914763e2a8ed3c56a04a69110ede3ae26078eb))


## 1.24.1 - 2026-08-12

### Corregido

- **release**: Sincroniza README (pin de version) en el commit de release
  ([`e6848d8`](https://github.com/cortega26/chile-hub/commit/e6848d879aa68d86a210c96452767fb90d3c3a0a))

### Mantenimiento

- Trigger pipeline tras sync del pin 1.24.0
  ([`b030e13`](https://github.com/cortega26/chile-hub/commit/b030e13fadd9c9d53d3b10efaa5e50dd33490634))

### Documentación

- Sincroniza pin de README con 1.24.0 tras release intermedio [skip ci]
  ([`22896c0`](https://github.com/cortega26/chile-hub/commit/22896c0c6c8b78501e94a1ff9ba208f63cdabee4))


## 1.24.0 - 2026-08-12

### Corregido

- **landing**: Copy factual preciso tras review (17 capas, match exacto, 345 geometrías)
  ([`eabb9d2`](https://github.com/cortega26/chile-hub/commit/eabb9d209915e33374d4efe747f266280a35ace6))

### Mantenimiento

- Trigger pipeline tras sync de README (1.23.1)
  ([`b416ea3`](https://github.com/cortega26/chile-hub/commit/b416ea36d434aa12de43cbbb8dae7c795456ec87))

### Documentación

- Sincroniza README con 1.23.1 tras release intermedio [skip ci]
  ([`7dd1d83`](https://github.com/cortega26/chile-hub/commit/7dd1d839ff101529783bf2298ceb30a6a015a97b))

### Agregado

- **landing**: Hero rediseñado, sección Capacidades y footer estructurado
  ([`75f7010`](https://github.com/cortega26/chile-hub/commit/75f7010a4e2c6ded2f121d8ea7fcea14e6a974a7))

- **landing**: Reveal al scroll y scrollspy del nav
  ([`9ef56c9`](https://github.com/cortega26/chile-hub/commit/9ef56c9ebc357c94f1f269bb1aea5b94738073f8))


## 1.23.1 - 2026-08-11

### Corregido

- **release**: Degrada a ready=false cuando la re-verificacion del artefacto falla
  ([`e72c176`](https://github.com/cortega26/chile-hub/commit/e72c176b83c36332e4612457442a292176b54c95))

- **release**: Usa 'if' para capturar el fallo de re-verificacion bajo set -e
  ([`d119bb1`](https://github.com/cortega26/chile-hub/commit/d119bb1d90e2acc88d578eec7de335ed08207fba))

### Documentación

- Sincroniza README tras merge de main (856 tests, pin 1.23.0)
  ([`4f9969f`](https://github.com/cortega26/chile-hub/commit/4f9969fcf42529be502bdbb9119decbf0b42c2ac))


## 1.23.0 - 2026-08-11

### Corregido

- **extractors**: Censo 2024 responde 404 al UA de requests (anti-bot INE)
  ([`dd4a711`](https://github.com/cortega26/chile-hub/commit/dd4a7117841d991a4190cc99e0d3053f69ba1f30))

- **extractors**: Sube el timeout de mindicador.cl y registra latencia por llamada
  ([`531a16e`](https://github.com/cortega26/chile-hub/commit/531a16e2528ef8f1e6ec44c8234aecd25fa51ecb))

- **hardening**: SEC-02 is_relative_to, SEC-03 escapeHtml en salud
  ([`82717ca`](https://github.com/cortega26/chile-hub/commit/82717ca412182737bd1cf8ebec784f021482b93a))

- **release**: Adjunta datos verificados al release y explica el bache de 1.22.0
  ([`dc9f532`](https://github.com/cortega26/chile-hub/commit/dc9f532f245f8de45bdf5a2aa00394b67c966657))

- **release**: Perfil 'release' en verify_pipeline — sin exigir staging en el release job
  ([`a824a9c`](https://github.com/cortega26/chile-hub/commit/a824a9c9f717788d8c80793ab679cefdbc5a2501))

- **release**: Repara la cadena de publicacion (staging, extra pipeline, replay de overrides)
  ([`c39cce5`](https://github.com/cortega26/chile-hub/commit/c39cce51d6f8cf86bd3426420e1eb2d803c8c36d))

- **review**: P1 preserve IPC months en override INE + P2 sentinel pyproject ajeno
  ([`a2fa8c3`](https://github.com/cortega26/chile-hub/commit/a2fa8c34da34d9343fadcb12348909ae901c250f))

### Mantenimiento

- Trigger CI on batch branch (HEAD tenia [skip ci])
  ([`991c4ab`](https://github.com/cortega26/chile-hub/commit/991c4ab47cddc5e8fa18508356baa78b9057c361))

- **deps**: Bump actions/setup-python from 6.3.0 to 7.0.0
  ([#49](https://github.com/cortega26/chile-hub/pull/49),
  [`e29b6df`](https://github.com/cortega26/chile-hub/commit/e29b6df41e6a46048a3ed672ee99d37a429bc399))

- **deps**: Bump astral-sh/setup-uv from 8.3.0 to 9.0.0
  ([#48](https://github.com/cortega26/chile-hub/pull/48),
  [`b953c6a`](https://github.com/cortega26/chile-hub/commit/b953c6a18e3f9bfd997e0396ec370b8f518a4256))

- **deps**: Bump pypa/gh-action-pypi-publish from 1.14.1 to 1.14.2
  ([#50](https://github.com/cortega26/chile-hub/pull/50),
  [`a17761a`](https://github.com/cortega26/chile-hub/commit/a17761a429680d8d7c2f2fe2c9cf39ee6705f4c9))

- **deps**: Bump the codeql-action group with 2 updates
  ([`adbe259`](https://github.com/cortega26/chile-hub/commit/adbe2598762d9cd93eaae1415480103ff038eabc))

- **deps**: Bump the codeql-action group with 2 updates
  ([#47](https://github.com/cortega26/chile-hub/pull/47),
  [`cbf1bde`](https://github.com/cortega26/chile-hub/commit/cbf1bded458e3cc5c96009015886bfa61562a34a))

- **deps**: Sincroniza uv.lock con pyproject.toml [skip ci]
  ([`8446b85`](https://github.com/cortega26/chile-hub/commit/8446b857c9ac8ca02babb1af0c3ebefa37180818))

- **deps**: Trigger CI re-run on updated branch
  ([`348a7e8`](https://github.com/cortega26/chile-hub/commit/348a7e846f0d46f7fbdc041a182ff0f34615a68e))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([`84eda0b`](https://github.com/cortega26/chile-hub/commit/84eda0b47825b77144065ea2fab5de9e9a7416aa))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([#46](https://github.com/cortega26/chile-hub/pull/46),
  [`d649230`](https://github.com/cortega26/chile-hub/commit/d649230218f916bbcccd61e52dfb263aa4c58ab2))

- **docs**: Sincroniza conteo de tests (804)
  ([`0c5b002`](https://github.com/cortega26/chile-hub/commit/0c5b002405f6993fc13da0bb75fd6d032d01a977))

- **docs**: Sincroniza conteo de tests en README (833 tras guardrails nuevos)
  ([`bfd5123`](https://github.com/cortega26/chile-hub/commit/bfd5123afbaf2726544abbf40c82206fb75ba63b))

- **plans**: Archiva el plan 053 (geometria comunal, completado)
  ([`e6bfa6a`](https://github.com/cortega26/chile-hub/commit/e6bfa6a852de97e388a45ec4ed6668ff639c4af1))

### Documentación

- Sincroniza AGENTS.md y README con el refactor (lineas core/cli, 13 archivos de tests, carriles)
  [skip ci]
  ([`36990df`](https://github.com/cortega26/chile-hub/commit/36990df86dc90615df37e9f439e5285122203b7c))

### Agregado

- Notify users about data updates ([#45](https://github.com/cortega26/chile-hub/pull/45),
  [`e62d9e7`](https://github.com/cortega26/chile-hub/commit/e62d9e7f20c03405476d0d298700aaec690e1e80))

- **ci**: Expone override allow_stale_backfills en workflow_dispatch
  ([`7126b0d`](https://github.com/cortega26/chile-hub/commit/7126b0d0aa69dc476f8f88da152d64ffb4f26758))

- **extractors**: IPC desde la fuente autoritativa INE cuando mindicador no lo entrega
  ([`61ec8e4`](https://github.com/cortega26/chile-hub/commit/61ec8e4276343391e56652bd46cf2e1b2e39322e))

- **geo**: Agrega resolve_by_coords para comunas
  ([`d9d5deb`](https://github.com/cortega26/chile-hub/commit/d9d5debcbc3745e5c029ef5b7862d045eecc7b23))

- **quality**: Guardrails anti-drift de documentación y fuentes
  ([`36f794d`](https://github.com/cortega26/chile-hub/commit/36f794d60dfbe194cffd43f632020b176e8403b2))

### Refactorizado

- **cli**: TECHDEBT-02 — mueve build_parser/_main/main/_print_result de core.py a cli.py
  ([`fddcf7e`](https://github.com/cortega26/chile-hub/commit/fddcf7edcd3e12e36f63889a5bee7468e5af0ae3))

- **paths**: TECHDEBT-05/06 — raiz unica _paths.find_root() y docs de carriles de extraccion
  ([`1c6e6d4`](https://github.com/cortega26/chile-hub/commit/1c6e6d4e52d75762ec30ff811dee2e06fb41863d))

- **tests**: TC-07 — extrae ChileHubDataManager y GeoCache a test_data_manager.py
  ([`085768f`](https://github.com/cortega26/chile-hub/commit/085768f96c08ed8ea22633cc0d1263ce0b480448))


## 1.22.0 - 2026-07-29

> 🎯 **Resumen:** El release más grande de la historia del proyecto, y no por
> diseño: **la publicación estuvo bloqueada 19 días sin que nada lo señalara.**
> El 2026-07-10 un `git push` no atómico dejó el tag `v1.22.0` publicado mientras
> el commit de bump era rechazado por una carrera con otro bot. Desde entonces
> `python-semantic-release` calculaba esa misma versión, veía su propio tag y
> respondía *"already released"* — en verde, porque los pasos de build y publish
> quedaban `skipped`. Resultado: 59 commits `feat`/`fix` acumulados en una sola
> versión, en vez de las ~6 minor que habrían salido con cadencia normal. El tag
> huérfano se eliminó y el push ahora usa `--atomic`, con un guardrail en
> `tests/test_ci_config.py` porque este fallo no produce ninguna señal roja.
>
> **Nada se perdió**: estas notas cubren el rango completo desde `v1.21.1`, así
> que los cambios que habrían aparecido en las versiones intermedias están todos
> listados abajo. Lo que se perdió fue la *granularidad* — no el registro.
>
> Qué trae, agrupado por hilo de trabajo:
>
> - **Confianza en el dato.** Detección de anomalías temporales en series
>   numéricas con rechazo de publicación override-able (ADR-013); backfill
>   consciente de la edad, que impide que una serie muerta se esconda tras un
>   reuso del último artefacto publicado (ADR-016 — descubierto porque `ipc`
>   llevaba 240 días congelado y nadie lo veía); y separación de *drift esperado*
>   vs *drift real* (ADR-014), que bajó `drifted_count` de 8 a 3 sin relajar un
>   solo gate ni tocar un dato.
> - **Salud legible.** Estado `retired` para fuentes muertas, derivado del
>   registry (ADR-015); historial append-only `hub_health_history.jsonl` con
>   sparkline en la landing; y contadores que por fin distinguen ruido
>   estructural de trabajo pendiente.
> - **Distribución.** Catálogo DCAT `data.json`, publicación del bundle en
>   Hugging Face Hub, GeoParquet comunal publicado por CI y servido desde Pages
>   (carril `candidate`, fuera del bundle estable), y señal de adopción
>   PyPI + GitHub Releases.
> - **API.** `resolve_comunas()` para mapear nombres a códigos CUT (ADR-009) y
>   `from_datapackage()` aceptando URLs (ADR-010).
> - **Landing.** Explorador SQL con DuckDB-Wasm, overhaul tipográfico, ritmo
>   visual, skeletons de carga y unificación de idioma y tokens de color.
> - **Anti-drift.** Campo `extractor` en las 22 entradas del catálogo, tabla de
>   extractores auto-generada, y cuatro fases de `doc-sync` que eliminan bloques
>   de documentación mantenidos a mano.


### Corregido

- **api**: From_datapackage acepta URLs
  ([`1ae710d`](https://github.com/cortega26/chile-hub/commit/1ae710d8dd03bd6ef17d60eadd9bb9c28de5edd9))

- **ci**: Ejecuta autoridades_electas con scrapling en entorno efimero
  ([`a04fe3f`](https://github.com/cortega26/chile-hub/commit/a04fe3fe1314adc6aa3d9b44bb798a24c81cd295))

- **ci**: Elimina condicion de carrera en la resolucion de run_id de hf-publish
  ([`bb5cfe6`](https://github.com/cortega26/chile-hub/commit/bb5cfe6ec76b95537728632caaf159b6898c4d8c))

- **ci**: Excluye el carril candidate del guardian de frescura
  ([`a30d56b`](https://github.com/cortega26/chile-hub/commit/a30d56bf39944609aa1d6d544fb7ca81c5915f72))

- **ci**: Redespliega Pages tras el refresh de geometria comunal
  ([`510da34`](https://github.com/cortega26/chile-hub/commit/510da348638bf2f6b3e9b91ba350efcf6ef8f5e6))

- **ci**: Remove outputs from autoridades_locales catalog entry
  ([`00e917d`](https://github.com/cortega26/chile-hub/commit/00e917dd5e26605ea9a8299b00a4b764784ada50))

- **ci**: Unblock dependency updates and publish adoption badge
  ([`bacd872`](https://github.com/cortega26/chile-hub/commit/bacd872f51a6d7cf8945be20714dbdfd0a08aba1))

- **landing**: Agrega color al badge .dataset-badge.monthly
  ([`4006f12`](https://github.com/cortega26/chile-hub/commit/4006f12c4cdd331ed28922fade26c631c546e215))

- **landing**: Agrega estilo de pill a .dataset-tag en tarjetas del catálogo
  ([`a965e8e`](https://github.com/cortega26/chile-hub/commit/a965e8ea92535d666dce19785ce3224f66e4115f))

- **landing**: Alinea privacy.html con el sistema de diseño del sitio
  ([`00ef134`](https://github.com/cortega26/chile-hub/commit/00ef134e2753f4f723aa93d681b03cf0e55b1c16))

- **landing**: Consolida CSS duplicado de .dataset-card y quita !important de .catalog-grid (plan
  048)
  ([`5417a12`](https://github.com/cortega26/chile-hub/commit/5417a12696f9442e6c7ad9f147ef039bc5cdba35))

- **landing**: Correct parquet base URL computation in playground.js
  ([`2ebed21`](https://github.com/cortega26/chile-hub/commit/2ebed216c59b8fa5854e3d4ef9e7c29ed4b2c3cb))

- **landing**: Correct variable name — wasmResp not resp
  ([`901f5b9`](https://github.com/cortega26/chile-hub/commit/901f5b91ef9af44f7eab11326682891e8193deb1))

- **landing**: Corrige var(--space-lg) no definida y fuente Fira Code no cargada (plan 047)
  ([`d338675`](https://github.com/cortega26/chile-hub/commit/d338675a363d462d197c503baa7926d18dda8204))

- **landing**: Envuelve resultados del Explorador SQL en contenedor con scroll
  ([`3b05681`](https://github.com/cortega26/chile-hub/commit/3b05681cab1b13822a9b06df88b95cce418fa2e6))

- **landing**: Force DuckDB-Wasm MVP variant to avoid EH signature mismatch
  ([`af870b7`](https://github.com/cortega26/chile-hub/commit/af870b734b212a64029564b61473d63e065e6535))

- **landing**: Pre-fetch WASM + Blob URL approach (worker fetch corrupted via CDN)
  ([`9843cfa`](https://github.com/cortega26/chile-hub/commit/9843cfa3e65fbac13a6acb3f459e6fe0d354656b))

- **landing**: Pre-fetch WASM in main thread via Blob URL to bypass CDN corruption
  ([`c630afb`](https://github.com/cortega26/chile-hub/commit/c630afb5c6329b8a77bf15ffd376c9d81b6b69fc))

- **landing**: Register parquet files via DuckDB-Wasm registerFileURL
  ([`5635cf6`](https://github.com/cortega26/chile-hub/commit/5635cf639574625de43329424ddecc85c78910eb))

- **landing**: Remove meta CSP — single HTTP header CSP avoids dual-policy intersection
  ([`d238038`](https://github.com/cortega26/chile-hub/commit/d23803807b097f182c65091245ed30b2c1e133b4))

- **landing**: Set explicit Blob MIME type for WASM to satisfy nosniff
  ([`9025aa5`](https://github.com/cortega26/chile-hub/commit/9025aa55a2bb4d37f3d519ee782c86615d3ec54c))

- **landing**: Simplify WASM loading — XCTO removed server-side fixes the issue
  ([`8a2686d`](https://github.com/cortega26/chile-hub/commit/8a2686d0e0134ba4826de40f6ff8180f32eda20b))

- **landing**: Use fetch+registerFileBuffer for parquet; add CSP hashes
  ([`c6f2453`](https://github.com/cortega26/chile-hub/commit/c6f245370bbdd324cef55fd450516a2dd8dd08c3))

- **landing**: Use page-relative path for WASM fetch
  ([`f2668e0`](https://github.com/cortega26/chile-hub/commit/f2668e03daa9c5a3d6b8ae3a22799968e2bcae58))

- **metadata**: Separa drift esperado de drift real en la taxonomia de salud
  ([`ddfc128`](https://github.com/cortega26/chile-hub/commit/ddfc1284264fa88c7bc60bb8fd6ef62edded70d3))

- **quality**: Repara umbral local de interrogate para que coincida con su propio comentario
  ([`17cb961`](https://github.com/cortega26/chile-hub/commit/17cb96105617f8c71f98aad14fa762e4898bcaf9))

- **release**: Usa --atomic al publicar el commit de release y su tag
  ([`667ed3f`](https://github.com/cortega26/chile-hub/commit/667ed3fbe53a87ce47d1c2bb00f6a2b59ac3cab0))

- **tooling**: Deja pre-commit run --all-files en verde
  ([`976417b`](https://github.com/cortega26/chile-hub/commit/976417bb93cf0ce72143dc71051398fa452c8349))

- **validation**: Elimina ruido de validacion en empresas
  ([#42](https://github.com/cortega26/chile-hub/pull/42),
  [`29d198d`](https://github.com/cortega26/chile-hub/commit/29d198d86d44091901a4dd18a8d04de7459edaf5))

### Mantenimiento

- **deps**: Bump actions/checkout from 7.0.0 to 7.0.1
  ([#40](https://github.com/cortega26/chile-hub/pull/40),
  [`9986287`](https://github.com/cortega26/chile-hub/commit/9986287be8b69e3137ca1050a2891cd4ac7ae175))

- **deps**: Bump actions/setup-python from 6.3.0 to 7.0.0
  ([#35](https://github.com/cortega26/chile-hub/pull/35),
  [`bd7fbcc`](https://github.com/cortega26/chile-hub/commit/bd7fbcc5dc54bafb3eb9555e3ffd07b1ee7592cb))

- **deps**: Bump astral-sh/setup-uv from 8.2.0 to 9.0.0
  ([#31](https://github.com/cortega26/chile-hub/pull/31),
  [`91997fe`](https://github.com/cortega26/chile-hub/commit/91997fe9ec1db5b51ba65df463b8cb0dac6fab8c))

- **deps**: Bump pypa/gh-action-pypi-publish from 1.14.0 to 1.14.1
  ([#34](https://github.com/cortega26/chile-hub/pull/34),
  [`1034aa9`](https://github.com/cortega26/chile-hub/commit/1034aa97fb3986baf36148745cf6fc141d71f863))

- **deps**: Bump the codeql-action group with 2 updates
  ([#39](https://github.com/cortega26/chile-hub/pull/39),
  [`d662e28`](https://github.com/cortega26/chile-hub/commit/d662e28bb2a6c9dcd7e04e5cb3fcb97b41191e64))

- **deps**: Bump the codeql-action group with 2 updates
  ([#33](https://github.com/cortega26/chile-hub/pull/33),
  [`8d2bd45`](https://github.com/cortega26/chile-hub/commit/8d2bd45a5766588745dad11575882df39b52b689))

- **deps**: Bump the codeql-action group with 2 updates
  ([#30](https://github.com/cortega26/chile-hub/pull/30),
  [`b8d9bef`](https://github.com/cortega26/chile-hub/commit/b8d9bef662458615d1b91eb93aec8b4d0cc7adde))

- **deps**: Regenera uv.lock (drift acumulado de bumps de dependabot)
  ([`5f3068e`](https://github.com/cortega26/chile-hub/commit/5f3068e9cb18aa496e2829ce3f05ae53811d4e2d))

- **deps**: Sincroniza uv.lock con pyproject.toml
  ([`ec15c25`](https://github.com/cortega26/chile-hub/commit/ec15c2579ef44d6a3c9b7198b7be285f0a15d8d8))

- **deps-dev**: Bump duckdb in the python-pipeline group
  ([#37](https://github.com/cortega26/chile-hub/pull/37),
  [`b3314bc`](https://github.com/cortega26/chile-hub/commit/b3314bcde3f018eb70a02de49c4af128eb5022bd))

- **deps-dev**: Bump the python-dev group across 1 directory with 5 updates
  ([#32](https://github.com/cortega26/chile-hub/pull/32),
  [`d1a23e7`](https://github.com/cortega26/chile-hub/commit/d1a23e721d55f4d4725232c27842b75a0e647148))

- **deps-dev**: Bump the python-dev group with 3 updates
  ([#38](https://github.com/cortega26/chile-hub/pull/38),
  [`0530cf6`](https://github.com/cortega26/chile-hub/commit/0530cf6369951b27e40bb8fb8f68ae23f5faad14))

- **docs**: Sincroniza conteo de tests (801)
  ([`2964b07`](https://github.com/cortega26/chile-hub/commit/2964b07cae828630ac0ca4590ea7689ac5ac3887))

- **landing**: Sincroniza JSON-LD con geometria_comunal (sync_landing_metadata)
  ([`2bae7f2`](https://github.com/cortega26/chile-hub/commit/2bae7f2e11f266c78d49cf1d01139c9e217f1631))

- **landing**: Sincroniza JSON-LD con geometria_comunal (sync_landing_metadata)
  ([`63cc106`](https://github.com/cortega26/chile-hub/commit/63cc1067cd068baa2ce090322fdf2151663020cf))

- **todo**: Newline final (end-of-file-fixer)
  ([`1e0b5fe`](https://github.com/cortega26/chile-hub/commit/1e0b5fe9bfb7f6926c9d63324c6e30f6b4fc56ef))

### Documentación

- Agrega spec/todo de orquestacion de la cola de planes activos
  ([`f172cdf`](https://github.com/cortega26/chile-hub/commit/f172cdf4515aaf1ea175184b4ba48699119e7621))

- Amplia nota de conflictos esperados en spec.md (checkpoint 2)
  ([`fc08573`](https://github.com/cortega26/chile-hub/commit/fc085738d3a72aa906137ce634bb736fb198dc3c))

- Incorpora hallazgos del checkpoint 1 (revision de gaps post 058+057)
  ([`0bd5eca`](https://github.com/cortega26/chile-hub/commit/0bd5eca258bb7355e90b0958a4bfbfdb1a29fa97))

- Marca Plan 050 completo en todo.md
  ([`6e2b13c`](https://github.com/cortega26/chile-hub/commit/6e2b13c8cb0ad622f876eb77cf9c2971103ae631))

- Marca Plan 051 completo en todo.md
  ([`a626ca7`](https://github.com/cortega26/chile-hub/commit/a626ca700596e4af71f99a1d574cde5399c6766b))

- Marca Plan 054 completo en todo.md
  ([`bde19e2`](https://github.com/cortega26/chile-hub/commit/bde19e26663a314747b44471a75e945653ca813d))

- Marca Plan 057 completo en todo.md
  ([`4b9dfc7`](https://github.com/cortega26/chile-hub/commit/4b9dfc794d7358ce2b4ca2c00b23d939d1ffdbdb))

- Marca Plan 058 completo en todo.md
  ([`07db232`](https://github.com/cortega26/chile-hub/commit/07db23294a9ecefb4ed130717386ef7694b8a0a2))

- Marca Plan 059 completo en todo.md
  ([`726d752`](https://github.com/cortega26/chile-hub/commit/726d7522689944e27a5bb90d03992d256a9bfa9f))

- Marca Plan 063 completo en todo.md
  ([`ac5f264`](https://github.com/cortega26/chile-hub/commit/ac5f2644241c1ba111235f374a516f99ffc668e3))

- Optimize documentation for AI assistants with YAML frontmatter and professional structure
  ([`577ceb1`](https://github.com/cortega26/chile-hub/commit/577ceb1278cbee453c96a7eedfc8b3a4f1c3cedc))

- Registra Checkpoint 4 (final) y confirma bloqueo de Plan 053 en todo.md
  ([`8c42815`](https://github.com/cortega26/chile-hub/commit/8c428155e808a2c77d3f00f5a8f370dab2469a13))

- Registra checkpoints 1-3 completos en todo.md
  ([`1b5779f`](https://github.com/cortega26/chile-hub/commit/1b5779f1ae512a2e5ba094bf150783454de5a469))

- Remove README metadata front matter
  ([`4c249b7`](https://github.com/cortega26/chile-hub/commit/4c249b7ba07c7204466a1191d9deb5bf92bcf54e))

- Remove redundant downloads badge
  ([`bd81e1c`](https://github.com/cortega26/chile-hub/commit/bd81e1c52b34f46bd9ab20de702c9a249fea568e))

- Update Documentation URL in pyproject.toml
  ([`5c47439`](https://github.com/cortega26/chile-hub/commit/5c474398c585bf6ff8ab71a8c350b6739332ecb0))

- **adr**: ADR-011 (estrategia construir-por-delante-de-demanda, proposed) y ADR-012 (licencia
  geometria comunal, accepted)
  ([`fcb5f03`](https://github.com/cortega26/chile-hub/commit/fcb5f0321ad621e73ecec1ecb63b165f13128d77))

- **adr**: Agrega ADR-010 (acceso HTTP estatico + catalogo DCAT)
  ([`dea3621`](https://github.com/cortega26/chile-hub/commit/dea36211c35d9a82a102e90116fcdbb1c38ba7dd))

- **adr**: Agrega ADR-013 (validacion de anomalias temporales)
  ([`4eaf581`](https://github.com/cortega26/chile-hub/commit/4eaf581e09858b9bbf23705855644ee49882a1b0))

- **adr**: Ratifica ADR-011 (proposed -> accepted)
  ([`f23e3c2`](https://github.com/cortega26/chile-hub/commit/f23e3c215e71c95f94e506f6ff39bbcbe2a68329))

- **agents**: Documenta hub_health_history.jsonl en propietarios canonicos
  ([`8400a7c`](https://github.com/cortega26/chile-hub/commit/8400a7cee2bd73366256cac96d2baa9f11f5e020))

- **agents**: Registra check_landing_sync en la politica anti-drift (§12)
  ([`b79461f`](https://github.com/cortega26/chile-hub/commit/b79461fb1faded29e92673796f41a0a9a408abf0))

- **api**: Documenta y verifica la unica divergencia intencional en normalize_comuna_name
  ([`864ee3f`](https://github.com/cortega26/chile-hub/commit/864ee3f49eedce5abb201d4a6db359e4bcc2e671))

- **ci**: Documenta el job hf-publish en AGENTS.md + badge HF en README
  ([`76f217f`](https://github.com/cortega26/chile-hub/commit/76f217f5a0796e3e56d1363c10a33a304efab840))

- **contributing**: Playbook de contribucion de extractores via carril candidate
  ([`928cec1`](https://github.com/cortega26/chile-hub/commit/928cec1bcfd053356273f8f88a63ce1ade81e922))

- **dist**: Documenta el modo de acceso HTTP estatico
  ([`e8157cb`](https://github.com/cortega26/chile-hub/commit/e8157cb36c549063ca36742c29e1063eab6cbb33))

- **examples**: Add flagship notebook (formatted)
  ([`8cd298c`](https://github.com/cortega26/chile-hub/commit/8cd298c987f4d3416f83faf35143e5a05a2b1b54))

- **landing**: Clarify dual position:sticky usage, scope Plan 056 criterion
  ([`b24d8ac`](https://github.com/cortega26/chile-hub/commit/b24d8ac7ae4b817acbfef9e8a57658771787969d))

- **r**: Quickstart de consumo desde R con arrow y duckdb
  ([`26e8409`](https://github.com/cortega26/chile-hub/commit/26e8409d8d84c4349601599c7f7427f3a95d49ea))

- **readme**: Resincroniza TEST_COUNT (690 -> 697)
  ([`a759e2a`](https://github.com/cortega26/chile-hub/commit/a759e2ad96f9feeb731455fbcb46f0638cd90658))

- **todo**: Registra el cierre de los issues #42, #43 y #44
  ([`020491f`](https://github.com/cortega26/chile-hub/commit/020491fbf9d9603495676a6758d686eb36682e12))

- **validation**: Documenta y verifica la precedencia fallback-vs-anomalia
  ([`62eb17d`](https://github.com/cortega26/chile-hub/commit/62eb17dc9338f7191e349f89d2e2aa99170e8609))

### Agregado

- **api**: Agrega resolve_comunas() para mapear nombres a codigos CUT
  ([`3189cc7`](https://github.com/cortega26/chile-hub/commit/3189cc7f1d144049e023153d121d7ad418a543d2))

- **catalog**: Agrega campo extractor a las 22 entradas del catalogo
  ([`5d4446f`](https://github.com/cortega26/chile-hub/commit/5d4446fdabb4f982b4c86a891c214c6474feed1a))

- **ci**: Adelanta la deteccion de deriva de la landing a cada push/PR
  ([`71e4da3`](https://github.com/cortega26/chile-hub/commit/71e4da3babeeee4b8f9eb89878226b139cfbf919))

- **ci**: Agrega job hf-publish tras release
  ([`13acb16`](https://github.com/cortega26/chile-hub/commit/13acb160569c03e4398d08325ff0cd016a48cd41))

- **ci**: Publica GeoParquet comunal bajo demanda
  ([`b3d7335`](https://github.com/cortega26/chile-hub/commit/b3d7335376d4eb94a53545b34cac163e88ff15eb))

- **ci**: Publica señal de adopción PyPI + GitHub Releases
  ([`91a8b09`](https://github.com/cortega26/chile-hub/commit/91a8b0965a46e6e24f005c8eff5435666c9e28c3))

- **ci**: Rechaza publicacion ante anomalia temporal no revisada
  ([`6bc0415`](https://github.com/cortega26/chile-hub/commit/6bc0415ce2d2b81995c8e9587a2cd1d4b214595c))

- **ci**: Valida extractores en check_companion_paths registry
  ([`603ca1f`](https://github.com/cortega26/chile-hub/commit/603ca1f04a44141baf7f9400579c44f3dba62c70))

- **data**: Promueve autoridades_locales a stable_publishable
  ([`39fc13a`](https://github.com/cortega26/chile-hub/commit/39fc13a581959135ae651100e55e3a8e8a3a093c))

- **dist**: Genera catalogo DCAT data.json
  ([`5e79c3b`](https://github.com/cortega26/chile-hub/commit/5e79c3b43e1892a363c36a92cf4f1092940d118d))

- **dist**: Publica bundle en Hugging Face Hub tras release
  ([`a264b06`](https://github.com/cortega26/chile-hub/commit/a264b06a88692a62abcd1834920293bf5db1032d))

- **doc-sync**: Fase 1 — conteo de datasets en AGENTS.md auto-generado
  ([`4a20a26`](https://github.com/cortega26/chile-hub/commit/4a20a265c765099e43c4dbe71e89c242a9e792bf))

- **doc-sync**: Fase 2 — tabla de tests en AGENTS.md auto-generada
  ([`6a211af`](https://github.com/cortega26/chile-hub/commit/6a211af62ce3bdf2c69f58b10255ac04301253de))

- **doc-sync**: Fase 3 — schema details del README desde contratos
  ([`7a237dd`](https://github.com/cortega26/chile-hub/commit/7a237ddebbc47d43be389dc7ae3442b405e0bbdc))

- **doc-sync**: Fase 4 — lista de extractores en AGENTS.md auto-generada
  ([`f6b643b`](https://github.com/cortega26/chile-hub/commit/f6b643b044cec38e40de33808eb76d3f1b98103d))

- **docs**: Auto-genera tabla de extractores de README
  ([`bbd73cd`](https://github.com/cortega26/chile-hub/commit/bbd73cd294ddda4ea9ff924746263c0eee9d1e75))

- **extractors**: Geometria_comunal_extractor.py — Plan 053 Step 2
  ([`c9009c7`](https://github.com/cortega26/chile-hub/commit/c9009c7b8eaf3d71d633a0fb893fedbee1e230ac))

- **geo**: Validador, writer GeoParquet y registro candidate de geometria_comunal
  ([`56cd9d5`](https://github.com/cortega26/chile-hub/commit/56cd9d58d6ede215348cfaefdf0e7da83bec1871))

- **health**: Excluye fuentes retiradas de la contabilidad de salud
  ([#44](https://github.com/cortega26/chile-hub/pull/44),
  [`7df3ff0`](https://github.com/cortega26/chile-hub/commit/7df3ff00d77766ed516a788e4255cb2f215c88e5))

- **health**: Sincroniza landing, docs y ADR-014 de la taxonomia de drift
  ([`0bdbb04`](https://github.com/cortega26/chile-hub/commit/0bdbb04d6ca45707eac260589422931753be8338))

- **indicadores**: Hace el backfill consciente de la edad
  ([#43](https://github.com/cortega26/chile-hub/pull/43),
  [`9508368`](https://github.com/cortega26/chile-hub/commit/9508368c53416b867d37213d71a87ea2fae644b5))

- **landing**: Add skeleton loading states for catalog and KPIs
  ([`1056d51`](https://github.com/cortega26/chile-hub/commit/1056d51871d99a6b9c8839a6b179a244d8b12575))

- **landing**: Add sticky header with backdrop blur
  ([`660fed8`](https://github.com/cortega26/chile-hub/commit/660fed8aa2f7e187243f3bdc60a60d1bf05df796))

- **landing**: Differentiate section spacing and add visual separators
  ([`794cace`](https://github.com/cortega26/chile-hub/commit/794cace797996d6be7034aa5c12a518c32eaf745))

- **landing**: Explorador SQL DuckDB-Wasm. Closes plan 020. Co-Authored-By: Claude
  <noreply@anthropic.com>
  ([`24145e8`](https://github.com/cortega26/chile-hub/commit/24145e8cd67192de2ed85c68757aabf3b57c4176))

- **landing**: Sparkline de salud historica en dashboard
  ([`f2cca74`](https://github.com/cortega26/chile-hub/commit/f2cca74be4635a7a13db422795e6ea2537fc3831))

- **landing**: Typography overhaul to Inter, JetBrains Mono, and Source Serif 4
  ([`8aa59c9`](https://github.com/cortega26/chile-hub/commit/8aa59c973ef860f58d5761673cae15daad3e493b))

- **pipeline**: Historial append-only de salud del hub (hub_health_history.jsonl)
  ([`be2cc71`](https://github.com/cortega26/chile-hub/commit/be2cc71a5fe4cafc5626d3256efbb0ac7d545483))

- **pipeline**: Propaga anomalias temporales a drift_status
  ([`e823cce`](https://github.com/cortega26/chile-hub/commit/e823cce6a98a3d5a0ce874ae2a6a73258b5d6412))

- **validation**: Detecta anomalias temporales en indicadores
  ([`c3b1723`](https://github.com/cortega26/chile-hub/commit/c3b1723dd3645a66deaea09b613bcb81f01730e7))

### Refactorizado

- **indicadores**: Elimina la copia duplicada del calculo de edades
  ([`215e5be`](https://github.com/cortega26/chile-hub/commit/215e5be39146c7cb345de133f2932bb8c6eedb21))

### Tests

- Agrega tests de registro de extractores y tabla README
  ([`2e26186`](https://github.com/cortega26/chile-hub/commit/2e26186e9572aa22d6c92181d5b5b4687506c805))

- **ci**: Guardrails del job hf-publish
  ([`3c41c9b`](https://github.com/cortega26/chile-hub/commit/3c41c9b1ba23c77c9557dd2a04d945c5f3783746))

- **health**: Cubre la taxonomia de drift esperado vs real
  ([`1d79924`](https://github.com/cortega26/chile-hub/commit/1d79924284731088a63e0427a903ab0b9263e1ad))

- **pipeline**: Tests de append_hub_health_history
  ([`930ac60`](https://github.com/cortega26/chile-hub/commit/930ac60be53fc3ee191f636a8115cd2d604aada4))


## 1.21.1 - 2026-07-10

### Corregido

- Amplía cobertura del hook sync-docs a builders, catalog y contratos
  ([`3959c79`](https://github.com/cortega26/chile-hub/commit/3959c79f697e2e8bbddccb4c1f03853402dc56b5))

- **metadata**: Actualiza fuente y licencia de autoridades_locales a BCN SIIT
  ([`0064191`](https://github.com/cortega26/chile-hub/commit/00641916d81c3b5497e04e8276d28443ce114b17))

### Documentación

- Actualiza referencias a autoridades_locales en AGENTS.md y docs/
  ([`425e943`](https://github.com/cortega26/chile-hub/commit/425e94338fa19994e62e22e5eb67031b993a23e3))

- Completa actualización de referencias a BCN SIIT en autoridades_locales
  ([`bd42251`](https://github.com/cortega26/chile-hub/commit/bd42251073dd9db0112de758c687e6537ed5db8d))


## 1.21.0 - 2026-07-10

### Corregido

- Agrega --skip-build a make release
  ([`ba96fa4`](https://github.com/cortega26/chile-hub/commit/ba96fa4c2ab9e5fdf6c0211affc5893ef3bda5da))

- Usa --no-verify en bump-version y release
  ([`ba01e5c`](https://github.com/cortega26/chile-hub/commit/ba01e5c20456e03183483ada70655e5b775121fd))

### Integración continua

- Añade cache-suffix por job para evitar colisiones de caché de setup-uv
  ([`055a780`](https://github.com/cortega26/chile-hub/commit/055a7808e212d72caabd42443420f91625e2eca8))

### Documentación

- Sincroniza README.md con versión actual (1.20.0)
  ([`65f349f`](https://github.com/cortega26/chile-hub/commit/65f349f5f5389231387787eff945dd5dceeebd81))

### Agregado

- Agrega make bump-version y hook pre-commit sync-docs auto-stage
  ([`5c9261c`](https://github.com/cortega26/chile-hub/commit/5c9261ccc263388fe898b6f534b87495239c44cc))

- Bump-version auto-commitea y agrega make release
  ([`4be3b86`](https://github.com/cortega26/chile-hub/commit/4be3b8695f6bcd71d8a4843340b01cee57790b06))


## 1.20.0 - 2026-07-10

### Corregido

- **core**: Reemplaza type: ignore por cast explícito para compatibilidad mypy
  ([`7b072a8`](https://github.com/cortega26/chile-hub/commit/7b072a83e814cba4ffdc64c2cabc17f1d70a3d94))

- **data**: Agrega headers de navegador para BCN SIIT (resuelve HTTP 403)
  ([`eea47a2`](https://github.com/cortega26/chile-hub/commit/eea47a2e135687fe7fbcb4d37db7dddc9d5ea24d))

### Agregado

- **core**: Add ChileHub.sql() query surface over Parquet via DuckDB views
  ([`b0ee156`](https://github.com/cortega26/chile-hub/commit/b0ee156b3e56f83ebd937fa1f32b840bbe0e9af3))

- **core**: Add from_datapackage() and frictionless_validate() via Frictionless
  ([`ce23ee5`](https://github.com/cortega26/chile-hub/commit/ce23ee54c962698f6bc8f696d4c9511c84960672))

- **data**: Reemplaza fuente de alcaldes con BCN SIIT (100% cobertura, 346/346)
  ([`27ba534`](https://github.com/cortega26/chile-hub/commit/27ba534a971528bcbf1af5597f2cc76befab1b37))


## 1.19.16 - 2026-07-10

### Mantenimiento

- **deps**: Mueve deps solo-pipeline fuera de runtime del paquete
  ([`8032069`](https://github.com/cortega26/chile-hub/commit/8032069786fc8bf85092f1f0800f302ebd9631d3))

- **deps**: Mueve deps solo-pipeline fuera de runtime del paquete
  ([`660cc9f`](https://github.com/cortega26/chile-hub/commit/660cc9f0527b862e3d8ac4325cf17517584f44b7))

- **plans**: Archiva planes 032 y 033 (DONE) — deps runtime e higiene CI
  ([`2fc121d`](https://github.com/cortega26/chile-hub/commit/2fc121d46fcd8673f4e9cced75dafc0d63f0e437))

- **plans**: Archiva planes 032 y 033 (DONE) — deps runtime e higiene CI
  ([`8cebcd8`](https://github.com/cortega26/chile-hub/commit/8cebcd849bf7fd244ba3f01614ce2bc4244236fe))

- **plans**: Elimina archivo original del Plan 039 (ya movido a archive/)
  ([`a8ff660`](https://github.com/cortega26/chile-hub/commit/a8ff6608d3676e388cb4d4c4701ac110e0da8000))

### Integración continua

- **quality**: Ejecuta mypy/bandit/pip-audit/interrogate en CI
  ([`06d78ba`](https://github.com/cortega26/chile-hub/commit/06d78bab295a43b2e7b0cfc52cd996aa56b1b2e7))

- **quality**: Ejecuta mypy/bandit/pip-audit/interrogate en CI
  ([`84cffe3`](https://github.com/cortega26/chile-hub/commit/84cffe3d43ca4dc1e358da6d679bfa2808401212))

### Documentación

- **adr**: Document comunal coverage decisions (ADR-006)
  ([`3d27596`](https://github.com/cortega26/chile-hub/commit/3d27596482782581291c294af4660dd057410c25))

### Mejorado

- **validation**: Vectoriza DV de RUT y elimina dependencia rutificador
  ([`6062f45`](https://github.com/cortega26/chile-hub/commit/6062f45db29a659a7ac3e66102f7f421682a67d2))

### Refactorizado

- Deduplica pipeline_status_utils via re-export shim
  ([`77931b2`](https://github.com/cortega26/chile-hub/commit/77931b2ee16b39f3d59d6e1220b8389362428480))

### Tests

- **builders**: Golden round-trip para writers de formatos y bundle
  ([`4310cf6`](https://github.com/cortega26/chile-hub/commit/4310cf6bc130d8fb3d6dae9c1d0789187f47fe65))

- **verify**: Caracteriza el gate de publicación y lo hace visible a coverage
  ([`8488302`](https://github.com/cortega26/chile-hub/commit/84883025d46f573aa0f808095b1a3133604a5a4e))


## 1.19.15 - 2026-07-09

### Corregido

- **api**: Restaura docstrings de load_polars/validate_* (orden de sentencias)
  ([`1d7a963`](https://github.com/cortega26/chile-hub/commit/1d7a9636800daf02ab86a965c97a47c42e057cd5))

### Mantenimiento

- **plans**: Actualiza índice — Ola 1 (027-031) completa
  ([`09869ee`](https://github.com/cortega26/chile-hub/commit/09869eedfdd3f56904356446cb7be82f08b82fec))

- **plans**: Archiva plan 028 (DONE) — elimina verificación unrar no-op
  ([`e33cd3b`](https://github.com/cortega26/chile-hub/commit/e33cd3bc4b843b84dad3df321f3d7158a0f688eb))

- **plans**: Archiva plan 029 (DONE) — docstrings restaurados en core.py
  ([`42bf34a`](https://github.com/cortega26/chile-hub/commit/42bf34aa1864d5d56627afbaffa5d8c133f6a632))

- **plans**: Archiva plan 030 (DONE) — guardia Excel + dedup SHA bundle
  ([`6949f65`](https://github.com/cortega26/chile-hub/commit/6949f6581e8cefff4d6ec3432934db4625eee406))

- **plans**: Archiva plan 031 (DONE) — cache de load_polars en ruta por defecto
  ([`4df4947`](https://github.com/cortega26/chile-hub/commit/4df494795d81fec4bc1f87a5241cb1fe039ee312))

### Documentación

- Update README release metadata
  ([`e5947da`](https://github.com/cortega26/chile-hub/commit/e5947da71f55c2f54685c04181d36484d12dd0f9))

### Mejorado

- **api**: Cachea Parquet en load_polars también en la ruta por defecto
  ([`7b1f065`](https://github.com/cortega26/chile-hub/commit/7b1f065f24ab78eed67e018e68f4d98812470cc9))

- **build**: Omite Excel para tablas masivas y evita doble hash del bundle
  ([`a6aa9ef`](https://github.com/cortega26/chile-hub/commit/a6aa9ef5247f206d9f758e1f0f19e3f0f387e274))


## 1.19.14 - 2026-07-09

### Corregido

- **extractors**: Etiqueta provenance real en scrape SINIM exitoso
  ([`a478f50`](https://github.com/cortega26/chile-hub/commit/a478f50c78f566d244b28c4d210851c3028b9aac))

- **extractors**: Etiqueta provenance real en scrape SINIM exitoso.
  ([`4690fec`](https://github.com/cortega26/chile-hub/commit/4690fec06e443f4828acabd8853dc8635ae54195))

### Mantenimiento

- **plans**: Archiva plan 027 (DONE) — provenance real en scrape SINIM
  ([`a478f50`](https://github.com/cortega26/chile-hub/commit/a478f50c78f566d244b28c4d210851c3028b9aac))

### Documentación

- Update pinned version example
  ([`f269868`](https://github.com/cortega26/chile-hub/commit/f269868be7e2f69c753c57d5ac3689693e9abb50))


## 1.19.13 - 2026-07-08

### Corregido

- **docs**: Avoid duplicate reference slug
  ([`7ef9df7`](https://github.com/cortega26/chile-hub/commit/7ef9df7f7da7feb3e632792ea3bd8127dbf2e376))

### Mantenimiento

- Centralize hardcoded README facts (DRY single-source sync)
  ([#28](https://github.com/cortega26/chile-hub/pull/28),
  [`378eba0`](https://github.com/cortega26/chile-hub/commit/378eba061a707f96f60bbba4952c8b9da6ec7df1))

- Centralize hardcoded README facts into a single-source sync mechanism
  ([#28](https://github.com/cortega26/chile-hub/pull/28),
  [`378eba0`](https://github.com/cortega26/chile-hub/commit/378eba061a707f96f60bbba4952c8b9da6ec7df1))

### Documentación

- Hide unnecessary mkdocs sidebar scrollbars
  ([`12e23b9`](https://github.com/cortega26/chile-hub/commit/12e23b97ab4a5c60a087156868031ab658a82c3f))

- Improve documentation discoverability
  ([`b9acaf7`](https://github.com/cortega26/chile-hub/commit/b9acaf70a4fd135c57361ef457d062fbd4bb5533))

- Normalize changelog language and refresh docs
  ([`db6c3af`](https://github.com/cortega26/chile-hub/commit/db6c3af183cb4179ed2d4f220755a177e72b48e5))

- Suppress mkdocs sidebar scrollbars broadly
  ([`0090fc3`](https://github.com/cortega26/chile-hub/commit/0090fc34c6629d5a7193af9a6b793acb382989db))

- Sync README test count
  ([`3bad640`](https://github.com/cortega26/chile-hub/commit/3bad640170a8a6fd45d5da91e2d941c648950acd))


## 1.19.12 - 2026-07-08

### Corregido

- Keep landing data version in sync
  ([`df0999e`](https://github.com/cortega26/chile-hub/commit/df0999e1a53c1e9d03ea9eb39bdc921a37e9dcab))

### Documentación

- Harden AGENTS.md with test policy + doc/test anti-drift gate
  ([#27](https://github.com/cortega26/chile-hub/pull/27),
  [`32d7e35`](https://github.com/cortega26/chile-hub/commit/32d7e35bfe8871ea343d9fbc08e5843129a21c8a))

### Tests

- Regression coverage for the Pipeline Check #270 fix chain + recent gaps
  ([`354ad6e`](https://github.com/cortega26/chile-hub/commit/354ad6e1ed3a1290c6281b8dfda327f4017f4f39))


## 1.19.11 - 2026-07-08

### Corregido

- **datos**: Corrige el mapeo de columnas XLSX de pobreza_comunal y sincroniza las pruebas con el registro
  ([`3f968ab`](https://github.com/cortega26/chile-hub/commit/3f968ab2a4765a7761d16d689199ccbce6aa9f5c))

- **despliegue**: Mantiene el enlace top_issue en el bundle público solo durante el build
  ([`9b85a23`](https://github.com/cortega26/chile-hub/commit/9b85a2309d55d54b044537fefbaa5fe6a11369a5))


## 1.19.10 - 2026-07-08

### Corregido

- **ci**: Evita que el job diario sobrescriba el snapshot mensual de SINIM
  ([`5ba983e`](https://github.com/cortega26/chile-hub/commit/5ba983e9b31ab7e32efa39348618f70ad052ba7f))


## 1.19.9 - 2026-07-08

### Corregido

- **ci**: Resincroniza el JSON-LD de index.html con source_registry (Pipeline Check #270)
  ([`fcc7f6f`](https://github.com/cortega26/chile-hub/commit/fcc7f6f11b809dfe299fd597a60afdb3d2f5c4ee))


## 1.19.8 - 2026-07-08

### Corregido

- **ci**: Fuerza la inclusión de salidas mensuales de scraping ignoradas por git y depreca consumo_electrico_comunal
  ([`57e6eaf`](https://github.com/cortega26/chile-hub/commit/57e6eafb5492878f08395419e4d624d0aaaea314))


## 1.19.7 - 2026-07-08

### Corregido

- **ci**: Hace tolerantes los commits del scraping mensual
  ([`974b502`](https://github.com/cortega26/chile-hub/commit/974b502cb4f6975e168f6ba6adbcfe312a085ea2))

- **ci**: Silencia la sonda heredada de Python en CodeQL
  ([`f056684`](https://github.com/cortega26/chile-hub/commit/f0566844d5f02a5153f5385f20306849eb1fd31f))

- **ci**: Configura el ejecutable de Python para CodeQL
  ([`0229cc3`](https://github.com/cortega26/chile-hub/commit/0229cc32d89662fed27ad1a0924d4ac122ff9f7a))

- **ci**: Prepara de forma segura las salidas del scraping mensual
  ([`f0f8096`](https://github.com/cortega26/chile-hub/commit/f0f80964b83f88fb0538bc4bb8faeb033b0c56ea))


## 1.19.6 - 2026-07-08

### Corregido

- **ci**: Fija la versión de extracción Python de CodeQL
  ([`e2f3710`](https://github.com/cortega26/chile-hub/commit/e2f3710676899ffe13ded10f335cf3d24a47b62b))

- **ci**: Redespliega Pages después de commits automatizados en main
  ([`fd23f12`](https://github.com/cortega26/chile-hub/commit/fd23f120ddbaa719771ff03612967aa25ec37780))


## 1.19.5 - 2026-07-08

### Corregido

- **ci**: Aclara la preparación y reduce el ruido de los logs de release
  ([`dc5a882`](https://github.com/cortega26/chile-hub/commit/dc5a88259eebcc433e09a8e957fa6369e3f6e884))


## 1.19.4 - 2026-07-08

### Corregido

- **ci**: Endurece las compuertas de artefactos de release
  ([`4ebca99`](https://github.com/cortega26/chile-hub/commit/4ebca99768d2f99415f221a41fda226fcebfbfa0))


## 1.19.3 - 2026-07-07

### Corregido

- **api**: Agrega datasets faltantes al enum Dataset
  ([`88187f0`](https://github.com/cortega26/chile-hub/commit/88187f031f0ef856c1260d0d282a93efbd066af0))

### Mantenimiento

- **dependencias**: Sincroniza uv.lock después del incremento de versión
  ([`0a95440`](https://github.com/cortega26/chile-hub/commit/0a95440635c552c960a9115ea9d72482169d441a))


## 1.19.2 - 2026-07-07

### Corregido

- **extractores**: Preserva ceros CUT y usa isoformat en consumo/pobreza
  ([`3ad6ab9`](https://github.com/cortega26/chile-hub/commit/3ad6ab9a378bb8e42eec89bae745f1c525d05b83))

### Mantenimiento

- **dependencias**: Regenera uv.lock y añade guardia --locked en CI
  ([`a6b22b8`](https://github.com/cortega26/chile-hub/commit/a6b22b82cc0e1702b9a1b33138054204ad1e03ca))


## 1.19.1 - 2026-07-06

### Corregido

- **ci**: Sincroniza versiones de inicio/análisis de codeql-action y agrupa incrementos futuros
  ([#25](https://github.com/cortega26/chile-hub/pull/25),
  [`b80e728`](https://github.com/cortega26/chile-hub/commit/b80e728de6af506d10e700223533c3a5ff854834))

### Documentación

- **readme**: Sincroniza tabla y menciones de capas tras promover 2 datasets
  ([#26](https://github.com/cortega26/chile-hub/pull/26),
  [`c1419e9`](https://github.com/cortega26/chile-hub/commit/c1419e94951b199cb4da23eb7ba562ce77ca7d2d))


## 1.19.0 - 2026-07-06

### Mantenimiento

- **dependencias**: Actualiza astral-sh/setup-uv de 8.2.0 a 8.3.0
  ([#23](https://github.com/cortega26/chile-hub/pull/23),
  [`5671b54`](https://github.com/cortega26/chile-hub/commit/5671b545a8014f6d15bed9134dc06843319eae05))

- **dependencias-dev**: Actualiza el grupo python-dev con 2 cambios
  ([#20](https://github.com/cortega26/chile-hub/pull/20),
  [`23ac012`](https://github.com/cortega26/chile-hub/commit/23ac0126273f56b0ac3723996bd34ee40e47c742))

### Documentación

- **sitio**: Publica referencia de API con MkDocs Material (Plan 021)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

### Agregado

- **datos**: Autoridades_electas v1 — diputados con distrito vía Scrapling (Plan 023 Ola A)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Autoridades_electas — cargo senadores + cableado candidate (Plan 023)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Autoridades_locales — alcaldes (345 comunas, con mejor esfuerzo) vía API MediaWiki
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Autoridades_locales — gobernadores (Wikipedia CC-BY-SA, segregado) (Plan 023)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Extractor partidos_politicos desde Cámara + Plan 023
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Promueve partidos_politicos y autoridades_electas a stable_publishable
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

- **datos**: Registra partidos_politicos en carril candidate (Plan 023)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))

### Pruebas

- **cobertura**: Mide todo el pipeline, no solo la librería (TC-02)
  ([#24](https://github.com/cortega26/chile-hub/pull/24),
  [`b3a8deb`](https://github.com/cortega26/chile-hub/commit/b3a8deb5df7cf7bfe4bfd263f550169de5ffc477))


## 1.18.1 - 2026-07-01

### Corregido

- **ci**: Elimina la bandera obsoleta que forzaba Node 24
  ([#19](https://github.com/cortega26/chile-hub/pull/19),
  [`4ae8957`](https://github.com/cortega26/chile-hub/commit/4ae8957f85ffbb8bddffabe065cdb20f967b3ff7))

### Mantenimiento

- Elimina plan 014 de plans/ (ya archivado)
  ([`2c39890`](https://github.com/cortega26/chile-hub/commit/2c39890d60648499c986f45a0173f6fc7952e56f))

### Documentación

- Actualiza docstring de source_adapter — estándar recomendado
  ([`ef118bc`](https://github.com/cortega26/chile-hub/commit/ef118bc6eb691cbf5d6f230f82db2105d72ac044))

- Actualiza README para 17 capas — badges, métricas, schemas y extractores
  ([`77e58ea`](https://github.com/cortega26/chile-hub/commit/77e58eaa2a3ccf4074be3d2b32de68d73c275bf0))

- Archiva Plan 014 como DONE
  ([`f51ac1d`](https://github.com/cortega26/chile-hub/commit/f51ac1d6137d608aa68fe7deec6c8021b13ebd23))

- Documenta BaseExtractor.run() como entry point programático
  ([`c7f3392`](https://github.com/cortega26/chile-hub/commit/c7f3392b4fb4a8cd3a64ad13e36e2a28d0d4326c))

- Tabla README — delincuencia_comunal como «próximamente» + leyenda
  ([`0aea153`](https://github.com/cortega26/chile-hub/commit/0aea153524b40d0bf9063c1a11ec6f72c96a1c7f))

### Refactorizado

- Remueve bloques try/except ModuleNotFoundError de subdere_extractor
  ([`97dec70`](https://github.com/cortega26/chile-hub/commit/97dec7098bf945e6e6986cd09deacc6dfe4371bf))

- Simplifica entrada comunas_enriquecidas en metadata.py como alias
  ([`c48ff0e`](https://github.com/cortega26/chile-hub/commit/c48ff0e91f321155b2069e2cc78c1086efe56e65))


## 1.18.0 - 2026-06-30

### Corregido

- Preparación de CI — respaldo para pobreza_comunal y consumo_electrico_comunal + archivar Plan 022
  ([`b0ba125`](https://github.com/cortega26/chile-hub/commit/b0ba12579aef7c56980bdcd7b23dc12a85f72e24))

- Despliegue — añade pobreza_comunal y consumo_electrico_comunal a categorías CATEGORIES
  ([`63244a5`](https://github.com/cortega26/chile-hub/commit/63244a54ba8d2bce1e0287bb3a5327e7b86fa41b))

### Agregado

- Fase 1 — honestidad de datos y base de confianza (plan 022)
  ([`1d97b49`](https://github.com/cortega26/chile-hub/commit/1d97b49daf2d722ee901d7e1d643f5b55519d5a6))

- Fase 2 — narrativa técnica visible y Ola B1 — CASEN + CNE (plan 022)
  ([`7e7d63b`](https://github.com/cortega26/chile-hub/commit/7e7d63b7acdab646b55e6337d475a26499ba227e))

- Fase 3 — señales pasivas operativas y sanación de fuentes vía scraping (plan 022)
  ([`ca698ea`](https://github.com/cortega26/chile-hub/commit/ca698ea19001b117703d60b62afa669e37b9ccc9))

- Fase 4 — distribución sobre lo validado + Ola B2 — CEAD delincuencia + investigación electoral (plan
  022)
  ([`8e3e579`](https://github.com/cortega26/chile-hub/commit/8e3e579bdb26cc888c637b95f5f257dc352965d4))


## 1.17.1 - 2026-06-30

### Corregido

- **insignia**: Usa URL de shields.io y la mueve a la última posición
  ([`46604ca`](https://github.com/cortega26/chile-hub/commit/46604ca028991630d7d497d669d358247b049638))

### Mantenimiento

- **dependencias**: Actualiza actions/cache de 5.0.5 a 6.1.0
  ([#16](https://github.com/cortega26/chile-hub/pull/16),
  [`d61298b`](https://github.com/cortega26/chile-hub/commit/d61298becc001f500b329c0dec92967dd76545f2))

- **dependencias**: Actualiza actions/setup-python de 6.2.0 a 6.3.0
  ([#17](https://github.com/cortega26/chile-hub/pull/17),
  [`491847f`](https://github.com/cortega26/chile-hub/commit/491847fed3cb2a5f08340abb1d1ef4430ec1f425))

- **dependencias-dev**: Actualiza el grupo python-dev con 2 cambios
  ([#15](https://github.com/cortega26/chile-hub/pull/15),
  [`56a3843`](https://github.com/cortega26/chile-hub/commit/56a3843e4cce9480e8ae9c5d5df936419625d636))


## 1.17.0 - 2026-06-30

> 🎯 **Resumen:** Este release cierra los pendientes estratégicos de ingeniería y posiciona
> a chile-hub como parte del ecosistema Tooltician. Se completan tres frentes diferidos
> desde la auditoría inicial: contratos de tipos en tiempo de ejecución (`contracts.py`), el enum
> `Dataset` que unifica la referencia a capas, y el panel de salud programático
> (`hub_health.json`). La librería ahora valida tipos al importar y expone un panel de
> salud consultable sin abrir un Parquet. La identidad visual se alinea con Tooltician
> (insignia + lema en español), cerrando la brecha entre la ingeniería real y su cara
> pública. Este release es la base técnica sobre la que se construye la narrativa de
> confiabilidad del Plan 022.

### Documentación

- **insignia**: Insignia Tooltician -> Parte de Tooltician
  ([`74c0064`](https://github.com/cortega26/chile-hub/commit/74c00645f3e94e69e5f1802943d21e8c6582be33))

- **readme**: Añade insignia y lema del ecosistema Tooltician
  ([`39bda6a`](https://github.com/cortega26/chile-hub/commit/39bda6a395cbbbbde323bf32da9d716d0e21dff7))

- **readme**: Insignia y lema Tooltician en español
  ([`0d8c179`](https://github.com/cortega26/chile-hub/commit/0d8c179770231ac433870f2370564327f70d0cb0))

### Agregado

- **pendientes**: Completa #2 #3 #5 — contratos en tiempo de ejecución, enum Dataset y panel de salud
  ([`a3ef978`](https://github.com/cortega26/chile-hub/commit/a3ef9782fb3c4dbf557d63d7fda226c15c42ac2a))


## 1.16.0 - 2026-06-29

> 🎯 **Resumen:** Lanzamiento de madurez de UX y estándares. La CLI migra de relleno manual
> a tablas formateadas con `rich` (Plan 018): `chile-hub info`, `list datasets` y
> `show` ahora renderizan tablas con bordes, colores y columnas auto-ajustadas. El
> pipeline publica `datapackage.json` en formato Frictionless Data (Plan 019), derivado
> automáticamente de los contratos `contracts/datasets/*.json`, dando interoperabilidad
> estándar sin mantenimiento adicional. Se institucionaliza la disciplina de archivado de
> planes: los planes DONE se mueven a `archive/` de inmediato. La experiencia de uso
> y la apertura de datos dan un salto sin tocar la lógica de negocio.

### Mantenimiento

- **dependencias-dev**: Actualiza duckdb ([#10](https://github.com/cortega26/chile-hub/pull/10),
  [`140c8ea`](https://github.com/cortega26/chile-hub/commit/140c8ea034c9068aabb9b108760c45e1fda08543))

- **dependencias-dev**: Actualiza el grupo python-dev con 3 cambios
  ([#11](https://github.com/cortega26/chile-hub/pull/11),
  [`cd2e046`](https://github.com/cortega26/chile-hub/commit/cd2e0463af5e99dfcbc8eff0c70a188dcd0d1775))

- **planes**: Archiva planes DONE y añade instrucción de archivado automático
  ([`faf90c2`](https://github.com/cortega26/chile-hub/commit/faf90c2eb3859d5828d29125347babca9503df35))

### Agregado

- **pipeline**: Publica datapackage.json (Frictionless) derivado de contratos
  ([`0d1fcc8`](https://github.com/cortega26/chile-hub/commit/0d1fcc80959d3dff06135f7ae8c73a11b21ea21c))

### Refactorizado

- **cli**: Renderiza tablas con rich en vez de relleno manual
  ([`85ef69f`](https://github.com/cortega26/chile-hub/commit/85ef69f61c341974de3e4f3f43c4eded24080963))


## 1.15.1 - 2026-06-24

### Corregido

- **build**: Mueve ajuste de sys.path antes de importaciones de src.* en build_dev_db.py
  ([`643f89c`](https://github.com/cortega26/chile-hub/commit/643f89c8d289c87cff6f842be7f7fcfa3a8cffa0))

### Mantenimiento

- **dependencias**: Actualiza actions/checkout de 6.0.3 a 7.0.0
  ([#12](https://github.com/cortega26/chile-hub/pull/12),
  [`581748f`](https://github.com/cortega26/chile-hub/commit/581748f34b2c20c6bb4dfe209571f2f02748085b))

- **dependencias**: Actualiza astral-sh/setup-uv de 8.1.0 a 8.2.0
  ([#13](https://github.com/cortega26/chile-hub/pull/13),
  [`79edd13`](https://github.com/cortega26/chile-hub/commit/79edd1351a6208bf245cddb513d4b0b929342bca))

- **dependencias**: Actualiza codecov/codecov-action de 5 a 7
  ([#14](https://github.com/cortega26/chile-hub/pull/14),
  [`3494e86`](https://github.com/cortega26/chile-hub/commit/3494e865489a578892f58edae52848ce5b84a237))

### Documentación

- **changelog**: Actualizar registro de cambios y configurar generación automática en español
  ([`c0796f4`](https://github.com/cortega26/chile-hub/commit/c0796f48fe4c17e25395578a724f3451c5ab6991))

- **datasets**: Evalúa candidatos y agrega estado under-review
  ([`a0978a3`](https://github.com/cortega26/chile-hub/commit/a0978a38cf2889b19b65b88b610edf443d7ecfe4))


---

## 1.15.0 - 2026-06-21

> 🎯 **Resumen:** Lanzamiento de robustez de ingeniería. Todos los extractores HTTP ahora
> reintentan automáticamente con backoff exponencial (vía `tenacity`): los fallos
> transitorios de red —frecuentes en CI y en portales gubernamentales— ya no rompen
> el build. La gestión de dependencias migra a `uv` en todos los flujos de CI,
> dando resolución determinista y reduciendo el tiempo de instalación significativamente.
> Estas dos mejoras eliminan las dos fuentes más comunes de falsos negativos en el
> pipeline diario, haciendo que "CI roja = problema real" por primera vez.

### Agregado

- Reintentos HTTP con backoff exponencial (vía `tenacity`) en todos los extractores:
  los fallos transitorios de red se reintentan automáticamente hasta 3 veces con espera
  creciente entre intentos, eliminando errores espúreos de CI por cortes momentáneos.

### Cambiado

- Gestión de dependencias migrada a `uv` en todos los flujos de CI, reduciendo
  significativamente el tiempo de instalación y garantizando resolución determinista
  de versiones.

---

## 1.14.1 - 2026-06-21

### Corregido

- Uso de `shutil.which()` para resolver la ruta del binario `unrar` desde el `PATH`
  del sistema en la verificación de integridad, evitando fallos cuando el binario
  existe pero no está en la ubicación por defecto.

---

## 1.14.0 - 2026-06-20

### Agregado

- Integración de `rutificador` en `validate_empresas()` para verificar matemáticamente
  el dígito verificador de cada RUT en el dataset de empresas, detectando valores
  corruptos o generados incorrectamente.

### Interno

- Cobertura de pruebas incrementada de 88.1 % a 90.4 % sobre el código de librería.

---

## 1.13.1 - 2026-06-20

### Cambiado

- `build_dev_db.py` descompuesto en el paquete `src/builders/` con módulos
  especializados (`_shared`, `io_utils`, `formats`, `metadata`, `reports`,
  `artifacts`, `datasets`, `catalog`, `landing`). El orquestador delega en estos
  módulos, reduciendo su tamaño y complejidad de forma significativa.

### Interno

- Incorporadas herramientas de calidad al entorno de desarrollo: `mypy` (tipado
  estático), `pip-audit` (auditoría de dependencias), `interrogate` (cobertura de
  docstrings), `bandit` (escaneo de seguridad estático), `pytest-xdist` (pruebas en
  paralelo), `hypothesis` (pruebas basadas en propiedades) y `structlog` (registro
  estructurado del pipeline).
- Corregida compatibilidad de `pytest-xdist` en CI removiendo `-n auto` de
  `addopts`.
- Reparadas insignias de cobertura y frescura de datos en el README.

---

## 1.13.0 - 2026-06-20

### Cambiado

- Rediseño de la landing page con cajón lateral deslizante
  para mostrar detalles de cada dataset, reemplazando el panel anterior. La
  navegación es ahora más fluida y funciona correctamente en dispositivos móviles.

---

## 1.12.0 - 2026-06-20

### Agregado

- Extractor en vivo para **SIEDU** (Sistema de Indicadores y Estándares de Desarrollo
  Urbano del MINVU): descarga directa desde la API oficial, eliminando la
  dependencia de snapshots locales.
- Extractor en vivo para **MINEDUC Resultados Educacionales**: obtención en vivo desde
  la fuente oficial del Ministerio de Educación.
- Ambos datasets pasan de modo `fallback` a modo `live`, cerrando las incidencias #6 y #7.

---

## 1.11.1 - 2026-06-19

### Corregido

- Corregidos metadatos `source_mode` engañosos en varios extractores; URLs alineadas
  con los puntos de acceso reales de cada fuente.
- Dataset SINIM degradado a carril `candidate` al confirmarse que su fuente requiere
  revisión de redistribución.

---

## 1.11.0 - 2026-06-19

### Agregado

- `ChileHub.cross_view()`: cruza dos datasets por código CUT en una sola llamada.
- `ChileHub.validate_user_data()`: valida un DataFrame externo contra el esquema
  de un dataset del hub.
- `ChileHub.search_datasets()`: búsqueda de datasets por palabras clave.
- Bandera `--exit-code` en la CLI para integración programática con scripts de CI y
  orquestación.

### Cambiado

- Catálogo extraído como archivo externo `dataset_catalog_config.json`;
  `build_dev_db.py` ya no lo embebe como código fuente, simplificando el
  orquestador y corrigiendo `PYTHONPATH` en entornos de desarrollo.

### Corregido

- Eliminada ventana TOCTOU en la descarga del paquete: el hash SHA-256 se calcula
  en tránsito, no sobre el archivo ya escrito en disco.
- Verificación de integridad del binario `unrar` antes de invocarlo, evitando la
  ejecución de binarios no confiables.
- Mensajes de error en `build_dev_db.py` usan rutas relativas para no filtrar
  rutas absolutas del sistema de archivos del servidor.
- `_load_catalog` envuelve la carga con `try/except` para propagar
  `ChileHubDataError` en lugar de excepciones genéricas.
- `DataManager.clear()` valida la ruta antes de borrar para prevenir eliminaciones
  fuera del directorio de caché.
- Los datasets alias ya no sobrescriben los artefactos del dataset canónico en
  `artifact_manifest`.
- `dataset_catalog_config.json` rastreado en git para evitar `FileNotFoundError`
  en CI.

---

## 1.10.0 - 2026-06-19

### Mejorado

- Caché en memoria para cargas de artefactos en la API pública: llamadas repetidas a
  `load_polars()`, `load_duckdb()` y métodos relacionados retornan desde caché sin
  releer disco.
- Caché de datos de staging en los flujos diarios de CI para reducir tiempos de
  ejecución en corridas sin cambios de código.

### Corregido

- Cierre correcto de respuestas HTTP mediante context managers en todos los extractores.
- Tipado estricto de excepciones: `except Exception` reemplazado por tipos
  específicos en extractores para evitar captura silenciosa de errores inesperados.
- Añadida llamada `drop_nulls()` en `validate_censo_hogares_viviendas()` para
  evitar errores al procesar filas con celdas vacías.
- Corregido `TypeError` por celdas `None` en el extractor de `censo_hogares_viviendas`.
- Libros Excel abiertos con context manager en `openpyxl` para garantizar cierre
  del recurso.

---

## 1.9.0 - 2026-06-19

### Agregado

- Insignia dinámica de frescura de datos en el README que refleja la antigüedad del
  último pipeline de extracción exitoso.

---

## 1.8.0 - 2026-06-19

### Interno

- Cobertura de pruebas alcanza el 89 % sobre el código de librería central
  (`src/chile_hub`), con nuevas suites que cubren casos límite de `core.py`,
  tablas de reportes y funciones puras de utilidades.

---

## 1.7.0 - 2026-06-19

### Agregado

- Implementación de mejoras prioritarias de la auditoría de calidad: context managers
  en todos los recursos externos, tipado estricto de excepciones y eliminación de
  condiciones de carrera en operaciones de archivo.
- Pendientes de mejoras estratégicas con hoja de ruta priorizada documentada en
  `docs/backlog/`.

### Interno

- Token Codecov configurado en CI y umbrales de cobertura ajustados al nivel real
  alcanzado por la suite de pruebas.

---

## 1.6.0 - 2026-06-19

### Agregado

- Nuevo comando CLI `chile-hub export`: exporta un dataset a un archivo en el
  formato especificado (CSV, JSON, Parquet, Excel).
- Nuevo comando CLI `chile-hub check-sources`: verifica el estado de accesibilidad
  de las fuentes de origen en vivo.
- Rangos de versiones de dependencias flexibilizados en `pyproject.toml` para
  mejorar la compatibilidad de instalación en distintos entornos.

---

## 1.5.0 - 2026-06-18

### Agregado

- Suite de pruebas de integración ampliada: cobertura de `pipeline_status_utils`,
  valores límite de `core.py`, ocho extractores parcialmente cubiertos, todos los
  validadores restantes, puntos de entrada de la CLI y `source_adapter.py`.
- Carga del diagrama del pipeline en orientación vertical en la documentación.

### Cambiado

- Integración formal del Plan 009: la separación de pistas publicables y candidatas
  ahora opera como política explícita en el motor del pipeline (no solo en el
  registro de fuentes).

### Interno

- Corregida instalación del paquete `chile_hub` en el job de CI.
- `codecov-action` anclado a la etiqueta estable `v5` en lugar de un SHA de confirmación.

---

## 1.4.0 - 2026-06-18

### Agregado

- Separación de carriles (`publication_track`) en el registro de fuentes: 11 datasets como `stable_publishable` y 4 como `candidate`.
- Restricción del empaquetado público: los datasets marcados como candidatas son excluidos del manifest oficial, del bundle ZIP público y del indexado general de descargas.
- Estructuración en `hub_bundle.json` para diferenciar claramente entre datasets públicos listos y datasets candidatos.

### Cambiado

- Refactorización de `verify_pipeline.py` para aplicar políticas de publicación inteligentes dependientes del carril asignado.

## 1.3.1 - 2026-06-18

### Agregado

- Creación de `source_adapter.py` para abstraer y unificar el comportamiento de los extractores de datasets candidatos.
- Enlaces de soporte y contacto del proyecto en la landing page y documentación.

### Corregido

- Corrección en la suite de pruebas eliminando la dependencia directa de snapshots `raw` locales.
- Aseguramiento de `pyarrow` como dependencia explícita requerida para la exportación y registro de Polars con DuckDB.

## 1.3.0 - 2026-06-18

### Agregado

- Registro unificado de fuentes (`data/source_registry.json`) con metadatos sobre madurez, políticas de fallback, cronograma de revisión y umbral de estancamiento.
- Contratos de esquema en formato JSON Schema (`contracts/datasets/*.schema.json`) para los 15 datasets activos.
- Generación de reportes automáticos de preparación (`source_readiness`) y calidad (`dataset_quality`) en formato JSON/Markdown con sus respectivas integraciones en API y CLI.
- Sistema de detección de estancamiento de datos (`verify_readiness`) según reglas diferenciadas por tipo de capa.
- Política de compatibilidad de datasets (`docs/dataset-compatibility-policy.md`) con cálculo automático de severidad de cambios de esquema (major/minor/patch/none).

### Cambiado

- Estandarización de toda la documentación y comentarios del código a español neutro.

## 1.2.2 - 2026-06-17

### Cambiado

- Sincronización dinámica de la insignia de versión en el navbar de la landing page, leyéndola directamente de `hub_bundle.json` en lugar de estar hardcodeada.

## 1.2.1 - 2026-06-17

### Cambiado

- Migración del despliegue de GitHub Pages al flujo moderno basado en GitHub Actions.

### Corregido

- Control de clics en las pestañas de curl para evitar errores interactivos en datasets que no generan salida JSON.

## 1.2.0 - 2026-06-17

### Agregado

- Agregada nueva superficie de dataset público: `empresas` (Registro de Empresas y
  Sociedades del Ministerio de Economía, ~1.57M registros con RUT, razón
  social, tipo societario y comuna tributaria).
- Agregado `res_extractor.py` con obtención en vivo desde datos.gob.cl, snapshot
  cruda, staging CSV y generación de metadatos.
- Agregada `validate_empresas()` en `src/validation.py` con verificaciones de
  integridad referencial contra el DPA.
- Agregada lógica de división automática en `build_excel()` para datasets que
  exceden el límite de 1,048,576 filas de Excel (`empresas` se divide en múltiples
  hojas numeradas automáticamente).
- Agregado `docs/datasets/empresas.md` con esquema, fuente, licencia y ejemplos
  de uso completos.

### Cambiado

- Catálogo activo expandido de 14 a 15 datasets.
- Gestión de versión centralizada: `pyproject.toml` es la fuente única de
  verdad; `__init__.py` la lee dinámicamente.
- Optimizado `build_dev_db.py`: conversión única `.to_pandas()` (antes 2×),
  inserciones SQLite multi-fila, omisión de JSON para tablas >100K filas,
  salida de progreso.
- Actualizados README, SOURCE_OF_TRUTH.md, AGENTS.md y CHANGELOG para reflejar
  el catálogo actual de 15 capas, la estructura del paquete y el conteo de líneas.

### Eliminado

- `puntos_interes` (POI de OpenStreetMap) — extractor, configuración, pruebas, CI y
  documentación. La API de Overpass resultó demasiado inestable para CI; se
  reconsiderará cuando haya una fuente oficial chilena de POIs disponible.
  `validate_puntos_interes()` se conserva en `src/validation.py` para
  reutilización futura.

### Notas

- `empresas` se extrae en vivo desde datos.gob.cl (CC-BY 3.0 CL); la salida
  Excel se divide en múltiples hojas para mantenerse dentro del límite de filas de Excel.

## 1.1.0 - 2026-06-17

### Agregado

- Agregadas cuatro nuevas superficies de dataset público: `finanzas_municipales`,
  `resultados_educacionales`, `indicadores_urbanos_siedu` y el derivado
  `perfil_territorial_comunal`.
- Agregadas integración de extractor, metadatos de staging, validación centralizada,
  Parquet/JSON normalizado, DuckDB, SQLite, Excel, catálogo, procedencia,
  redistribución, salud, paquete, CI y documentación para las nuevas capas.
- Agregados artefactos operativos legibles por máquina `dataset_status.json` y
  `dataset_changelog.json`.
- Agregados `ChileHub.dataset_status()`, `ChileHub.dataset_changelog()` y los
  comandos CLI correspondientes `chile-hub dataset-status` y `chile-hub dataset-changelog`.

### Cambiado

- Catálogo activo expandido de 10 a 14 datasets.
- Actualizadas las pruebas de humo del landing page y las expectativas de
  incidencias principales para que las capas de respaldo puedan convertirse en
  la prioridad operativa correctamente identificada.

### Notas

- `finanzas_municipales`, `resultados_educacionales` e
  `indicadores_urbanos_siedu` actualmente se construyen en modo `fallback` hasta
  que se configuren exportaciones directas estables. `make verify` pasa;
  se espera que `make verify-live` rechace esas capas hasta que se complete la
  extracción en vivo.

## 1.0.1 - 2026-06-17

### Agregado

- Agregado `pytest-cov` a la cadena de herramientas de desarrollo, con soporte
  local de `make coverage` y reportes de cobertura en CI para el paquete `src/`.
- Actualizadas las dependencias de desarrollo y publicación a sus últimas
  versiones estables compatibles, incluyendo `build`, `pre-commit`, `pytest-cov`
  y `python-semantic-release`.

### Corregido

- Restaurada la compatibilidad con Python 3.10 reemplazando el uso de
  `datetime.UTC` (solo Python 3.11) con `datetime.timezone.utc`.
- Corregido el flujo de publicación en PyPI para que `python-semantic-release`
  omita su paso de compilación interna y el entorno del job use la compilación
  del paquete.
