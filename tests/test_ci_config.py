"""Guardrails de configuración de CI/Make que no son expresables como tests de
Python puro, pero cuya regresión ya causó fallos reales de pipeline.

No parsean el YAML con un parser dedicado (evita depender de un paquete
transitivo como pyyaml que no es dependencia directa del proyecto); usan
comprobaciones de texto simples y suficientes para el guardrail específico.
"""

import contextlib
import datetime
import io
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import ClassVar
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_lighthouse
import check_pipeline_freshness
import check_source_urls
from check_companion_paths import (
    COMPANION_RULES,
    EXTRACTOR_RULE_EXCLUDED_PATHS,
    check_companions,
)

PIPELINE_CHECK_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "pipeline-check.yml"
PYPROJECT_TOML = ROOT_DIR / "pyproject.toml"
PRECOMMIT_CONFIG = ROOT_DIR / ".pre-commit-config.yaml"
MONTHLY_SCRAPE_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "monthly-scrape.yml"
ADOPTION_STATS_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "adoption-stats.yml"
GEOMETRIA_COMUNAL_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "geometria-comunal.yml"
PYPI_RELEASE_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "pypi-release.yml"
HF_PUBLISH_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "hf-publish.yml"
PAGES_DEPLOY_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "pages-deploy.yml"
MAKEFILE = ROOT_DIR / "Makefile"
MKDOCS_CONFIG = ROOT_DIR / "mkdocs.yml"
DOCS_DIR = ROOT_DIR / "docs"
PUBLISH_HF_SCRIPT = ROOT_DIR / "scripts" / "publish_hf_dataset.py"
LANDING_APP = ROOT_DIR / "app.js"
VERIFY_LANDING_SCRIPT = ROOT_DIR / "scripts" / "verify_landing.py"


class RemoteStagingStepGuardrailTests(unittest.TestCase):
    """El staging remoto debe aplicarse ANTES del build y seguir siendo opcional.

    Plan 153: cuatro fuentes (MINEDUC x2, MDS, Senado) bloquean el egress de
    GitHub y responden desde la VM de OCI. La VM escribe el espejo y el pipeline
    lo copia en `data/staging/` justo antes de construir. Si el paso se mueve
    después del build, los datos remotos no llegan a los artefactos y la
    regresión es silenciosa: el build usaría los fallbacks locales.
    """

    def test_pipeline_applies_remote_staging_before_building(self):
        workflow = (ROOT_DIR / ".github" / "workflows" / "pipeline-check.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("scripts/apply_remote_staging.py", workflow)
        self.assertLess(
            workflow.index("scripts/apply_remote_staging.py"),
            workflow.index("name: Build outputs"),
            "El staging remoto debe aplicarse antes de 'Build outputs'.",
        )
        # Opcional por diseño: si el espejo no responde, el pipeline continúa.
        self.assertIn("Espejo remoto no disponible", workflow)


class SinimDailyJobGuardrailTests(unittest.TestCase):
    """Regresión: el job diario de Pipeline Check corría
    sinim_finanzas_extractor.py (un stub que siempre escribe 3 filas de
    FALLBACK_ROWS) incondicionalmente, sobrescribiendo el snapshot mensual
    real que Monthly Scrape ya había commiteado a git. finanzas_municipales
    es stable_publishable desde 2026-06-30 (commit ca698ea) y requiere datos
    reales — esto bloqueó "publish" todos los días hasta el fix de 5ba983e.
    """

    def test_pipeline_check_daily_extract_does_not_call_sinim_stub_extractor(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn(
            "src/extractors/sinim_finanzas_extractor.py",
            content,
            "El job diario de Pipeline Check no debe invocar el extractor "
            "stub de SINIM — finanzas_municipales es de cadencia mensual "
            "(ver Monthly Scrape workflow) y su snapshot vive versionado "
            "en git, no se re-extrae cada día.",
        )

    def test_pipeline_check_restores_versioned_sinim_snapshot(self):
        """Guardia positiva: el paso que protege el snapshot mensual de una
        restauración de actions/cache obsoleta sigue presente."""
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Restore versioned SINIM snapshot", content)
        self.assertIn(
            "git checkout -- data/staging/finanzas_municipales.csv "
            "data/staging/finanzas_municipales.metadata.json",
            content,
        )

    def test_makefile_extract_target_does_not_call_sinim_stub_extractor(self):
        content = MAKEFILE.read_text(encoding="utf-8")
        extract_target = _extract_make_target(content, "extract")
        self.assertNotIn("sinim_finanzas_extractor.py", extract_target)

    def test_monthly_scrape_commit_step_force_adds_gitignored_paths(self):
        """Regresión relacionada: el paso de commit del scrape mensual usaba
        `git add` sin `-f` sobre rutas cubiertas por `data/*` en .gitignore,
        lo que abortaba el step bajo `bash -e` sin dejar rastro útil en el
        log (fix en 57e6eaf)."""
        content = MONTHLY_SCRAPE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('git add -f "$path"', content)
        self.assertNotIn('git add "$path"', content)

    def test_extractors_belong_to_exactly_one_lane(self):
        """TECHDEBT-06: un extractor no puede correr en dos carriles.

        Los extractores del carril diario viven solo en `make extract`
        (Makefile); los mensuales solo en `monthly-scrape.yml`; el stub SINIM
        y los candidate en ningún job programado. Un extractor en dos carriles
        duplicaría trabajo o sobrescribiría snapshots (el caso SINIM bloqueó el
        publish diario en 2026-06).
        """
        daily = _extract_make_target(MAKEFILE.read_text(encoding="utf-8"), "extract")
        daily_extractors = {
            line.strip()
            for line in daily.splitlines()
            if "extractors/" in line and "_extractor.py" in line
        }
        monthly = MONTHLY_SCRAPE_WORKFLOW.read_text(encoding="utf-8")
        # delincuencia_comunal degradado a rejected 2026-09-15: su extractor
        # está neutralizado y fuera del workflow; el único mensual es SINIM.
        monthly_extractors = {
            f"src/extractors/{name}"
            for name in ("sinim_finanzas_live_extractor.py",)
            if f"{name}" in monthly
        }
        overlap = daily_extractors & monthly_extractors
        self.assertEqual(overlap, set(), f"Extractores en dos carriles: {overlap}")
        self.assertNotIn("sinim_finanzas_extractor.py", daily_extractors)

    def test_extraction_lanes_doc_is_referenced_from_agents(self):
        """TECHDEBT-06: la vista de carriles (`docs/extraction-lanes.md`) debe
        seguir referenciada desde AGENTS.md §3 para que el split diario/mensual
        no vuelva a quedar solo en el código."""
        agents = (ROOT_DIR / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("docs/extraction-lanes.md", agents)


class FinanzasCoverageSyncGuardrailTests(unittest.TestCase):
    """Plan 143: el catálogo describía `finanzas_municipales` como
    "3 de 346 comunas (0.9%)" mientras el parquet normalizado contenía 345
    filas live del scrape mensual SINIM — la doc mentía y el carril
    `stable_publishable` perdía credibilidad. La copia que renderiza es el
    DatasetSpec (`documentation.description`, con overlay sobre el catálogo
    legacy), y `expected_record_count` se proyecta desde el contrato; este
    guardrail vigila esa copia efectiva, no solo el JSON legacy."""

    SPEC_PATH = ROOT_DIR / "data" / "dataset_specs" / "finanzas_municipales.json"
    CONTRACT_PATH = ROOT_DIR / "contracts" / "datasets" / "finanzas_municipales.schema.json"

    def test_finanzas_coverage_literals_match_live_build(self):
        spec = json.loads(self.SPEC_PATH.read_text(encoding="utf-8"))
        description = spec["documentation"]["description"]
        self.assertNotIn(
            "3 de 346",
            description,
            "La descripción de finanzas_municipales volvió al texto stale "
            "de 3 comunas (el build live cubre 345/346).",
        )
        self.assertNotIn(
            "0.9",
            description,
            "La descripción de finanzas_municipales volvió al coverage_pct "
            "stale de 0.9% (Plan 143).",
        )
        self.assertIsNone(
            spec.get("coverage_note"),
            "coverage_note stale resucitado en el spec (Plan 143 lo eliminó).",
        )
        self.assertIsNone(
            spec.get("coverage_pct"),
            "coverage_pct stale resucitado en el spec (Plan 143 lo eliminó).",
        )
        self.assertNotIn(
            "Pendiente: workflow mensual",
            spec["source"]["next_action"],
            "El next_action volvió al texto 'Pendiente 3.3/3.4' ya cerrado "
            "y verificado en 2026-10-15 (Plan 143).",
        )
        contract = json.loads(self.CONTRACT_PATH.read_text(encoding="utf-8"))
        self.assertIsNotNone(
            contract.get("expected_record_count"),
            "expected_record_count volvió a null: el build live produce "
            "345 filas y el contrato debe declararlo (Plan 143).",
        )


class AutoridadesElectasScraplingGuardrailTests(unittest.TestCase):
    """Regresión: en el job diario de Pipeline Check (cache-miss → extracción
    completa), autoridades_electas_extractor.py corría con el python del venv
    del job, que no puede incluir scrapling (el extra scraping conflicta con
    dev vía click — ver pyproject.toml). El extractor degradaba a 155 registros
    (155 diputados, 0 senadores) mientras lo publicado tiene 205 (155+50), y el
    paso "Check build-synced files" abortó los schedule de 2026-07-19 y
    2026-07-20 bloqueando el publish diario. Fix: invocar el extractor vía
    `uv run --no-project` (entorno efímero con scrapling).
    """

    def test_daily_extract_uses_ephemeral_scrapling_env_for_autoridades(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        ephemeral_lines = [
            line
            for line in content.splitlines()
            if "autoridades_electas_extractor.py" in line and "uv run --no-project" in line
        ]
        self.assertTrue(
            ephemeral_lines,
            "pipeline-check.yml debe invocar autoridades_electas_extractor.py "
            "vía `uv run --no-project` (entorno efímero con scrapling) — el "
            "venv del job no puede incluirlo (conflicto de click).",
        )
        self.assertIn("scrapling[fetchers]", ephemeral_lines[0])

    def test_no_bare_venv_invocation_of_autoridades_electas_remains(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        bare = [
            line.strip()
            for line in content.splitlines()
            if line.strip() == "python src/extractors/autoridades_electas_extractor.py"
        ]
        self.assertEqual(
            bare,
            [],
            "Queda una invocación directa (venv) de "
            "autoridades_electas_extractor.py — sin scrapling degrada a "
            "155 registros (0 senadores) y rompe el publish diario.",
        )


class EphemeralInstallPinGuardrailTests(unittest.TestCase):
    """Supply-chain: los entornos efímeros de CI instalaban paquetes
    resolviendo "la última versión" en cada corrida, fuera de uv.lock.

    Tres rutas: `uv pip install --system huggingface_hub` en el job
    `hf-publish` de pypi-release.yml y `uv run --no-project --with
    huggingface_hub` en hf-publish.yml (ambos con HF_TOKEN), y los siete
    `--with` sin versión del fetch de autoridades_electas en
    pipeline-check.yml (alimenta datos publicados: sin scrapling el
    extractor degrada a 155 registros y el publish diario se aborta). Una
    release upstream comprometida o rompedora cambiaba el resultado de un
    job privilegiado sin ningún diff en el repo. Fix (Plan 112): extra
    `publish` pinneado + lock, y `==` en cada `--with`.

    Cuarta ruta (2026-10-13): `uvx twine check dist/*` en package-quality
    (pipeline-check.yml) y testpypi.yml resolvía twine latest fuera del
    lock. Fix (ADR-024): `uv run --frozen --extra dev twine` desde el lock,
    más este guardrail de que todo `uvx` declare `@X.Y.Z`.
    """

    def test_ephemeral_scrapling_fetch_pins_every_with_flag(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        fetch_lines = [
            line
            for line in content.splitlines()
            if "autoridades_electas_extractor.py" in line and "uv run --no-project" in line
        ]
        self.assertTrue(fetch_lines, "No se encontró el fetch efímero de autoridades_electas.")
        tokens = re.findall(r"--with\s+(\"[^\"]+\"|\S+)", fetch_lines[0])
        self.assertTrue(tokens, "El fetch efímero no declara ningún --with.")
        unpinned = [token for token in tokens if "==" not in token]
        self.assertEqual(
            unpinned,
            [],
            "Todo `--with` del entorno efímero debe fijar versión exacta "
            "(sin pin, uv resuelve latest en cada corrida fuera del lock): "
            f"{unpinned}",
        )

    def test_workflows_pin_every_uvx_invocation(self):
        """`uvx` sin `@X.Y.Z` resuelve latest fuera de uv.lock (ruta twine,
        2026-10-13). Preferir `uv run --frozen` desde el lock; si hace falta
        `uvx`, siempre con versión fija."""
        unpinned = []
        for workflow in sorted((ROOT_DIR / ".github" / "workflows").glob("*.yml")):
            for lineno, line in enumerate(
                workflow.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if line.lstrip().startswith("#"):
                    continue
                for tool in re.findall(r"\buvx\s+([^\s]+)", line):
                    if "@" not in tool:
                        unpinned.append(f"{workflow.name}:{lineno}: uvx {tool}")
        self.assertEqual(
            unpinned, [], "uvx sin versión fija (fuera de uv.lock): " + "; ".join(unpinned)
        )

    def test_pypi_release_uses_locked_publish_extra_for_hf(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn(
            "uv pip install --system huggingface_hub",
            content,
            "El job hf-publish no debe instalar huggingface_hub sin pin: "
            "debe usar el extra `publish` desde uv.lock.",
        )
        self.assertIn("--extra publish", content)

    def test_hf_publish_dispatch_uses_locked_publish_extra(self):
        content = HF_PUBLISH_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("--extra publish", content)
        self.assertNotIn("--with huggingface_hub", content)


class SingleSourceToolingGuardrailTests(unittest.TestCase):
    """Regresión: las versiones de ruff/mypy vivieron duplicadas en tres
    superficies (dev-pin de `pyproject.toml`, `rev` de los repos de
    pre-commit, `uvx ruff@` del workflow) y cada bump de Dependabot dejaba
    CI o `main` rojo hasta alinear a mano: ruff 0.16.7→0.16.8 (b5f31e8),
    0.16.9→0.16.10 (7f5d467), 0.16.10→0.17.0 (#160 → run 38394297445 →
    #165); mypy 2.4.0 vs mirrors-mypy v2.3.1 y `tenacity==9.1.4` vs lock
    9.2.1 (auditoría 2026-10-13).

    Plan 094 sincronizaba las tres superficies con un guardrail de igualdad;
    ADR-024 eliminó la duplicación: hooks y CI corren `uv run ruff|mypy`
    (pyproject dev-pin + uv.lock) y no hay segunda superficie que pueda
    divergir. Des-brittlear aplica a valores (un literal de pin móvil se
    cambia por el invariante); la igualdad entre superficies solo se
    reemplaza por una eliminación real, nunca se relaja a ciegas.
    """

    REMOVED_HOOK_REPOS = ("astral-sh/ruff-pre-commit", "pre-commit/mirrors-mypy")

    def test_precommit_runs_tools_from_the_locked_project_env(self):
        content = PRECOMMIT_CONFIG.read_text(encoding="utf-8")
        for removed_repo in self.REMOVED_HOOK_REPOS:
            self.assertNotIn(
                removed_repo,
                content,
                f"{removed_repo} reintroduce una superficie de versión duplicada: "
                "usar `uv run` (ADR-024).",
            )
        for entry in (
            "entry: uv run ruff check",
            "entry: uv run ruff format",
            "entry: uv run mypy",
        ):
            self.assertIn(entry, content)

    def test_ci_lints_with_uv_run_instead_of_a_duplicated_pin(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("uvx ruff@", content)
        self.assertIn("uv run ruff check src/ tests/ scripts/", content)
        self.assertIn("uv run ruff format --check src/ tests/ scripts/", content)

    def test_pyproject_keeps_the_single_source_pins(self):
        content = PYPROJECT_TOML.read_text(encoding="utf-8")
        self.assertRegex(content, r'"ruff==[\d.]+"')
        self.assertRegex(content, r'"mypy==[\d.]+"')


class RuffRatchetGuardrailTests(unittest.TestCase):
    """Auditoría 2026-10-13 (plan 131): el select de ruff vivía en `E,W,F,I`;
    el audit encontró god functions (C901 ×44), branch-complexity y 767 errores
    `mypy --strict` que ningún gate veía. Este guardrail fija el trinquete: los
    conjuntos habilitados no vuelven atrás y los `ignore` no crecen sin una
    decisión explícita registrada aquí.
    """

    REQUIRED_SELECT: ClassVar[set[str]] = {
        "E",
        "W",
        "F",
        "I",
        "B",
        "C4",
        "RET",
        "RUF",
        "SIM",
        "UP",
        "C90",
    }
    DOCUMENTED_IGNORES: ClassVar[set[str]] = {
        "E501",
        "E402",
        "COM812",
        "RUF001",
        "RUF002",
        "RUF003",
        "SIM117",
    }

    def _ruff_lint_config(self) -> dict:
        with open(PYPROJECT_TOML, "rb") as handle:
            return tomllib.load(handle)["tool"]["ruff"]["lint"]

    def test_select_keeps_the_audit_ratchet(self):
        select = set(self._ruff_lint_config().get("select", []))
        missing = self.REQUIRED_SELECT - select
        self.assertEqual(
            missing,
            set(),
            f"El select de ruff perdió conjuntos del trinquete (plan 131): {sorted(missing)}",
        )

    def test_ignores_do_not_grow_without_a_documented_decision(self):
        ignores = set(self._ruff_lint_config().get("ignore", []))
        undocumented = ignores - self.DOCUMENTED_IGNORES
        self.assertEqual(
            undocumented,
            set(),
            "Ignore nuevos sin decisión documentada (audit 2026-10-13): sumarlos a "
            f"DOCUMENTED_IGNORES con su porqué: {sorted(undocumented)}",
        )


class NoHardcodedActionPinGuardrailTests(unittest.TestCase):
    """Regresión (PR #163, run 38387365191): el guardrail de Lighthouse fijaba
    el SHA exacto de `actions/upload-artifact@v7.0.1`; el bump de Dependabot a
    v7.0.2 puso rojo "Build and verify data", y la respuesta correcta fue
    des-brittlear el guardrail (PR #165), no actualizar el literal.

    Un test o gate no fija el valor de un pin que Dependabot mueve: verifica
    el invariante (p. ej. que el workflow use un SHA de 40 hex) y deja el
    valor en su única superficie (el workflow). ADR-024.
    """

    PIN_LITERAL_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\b")
    SCANNED_DIRS = (ROOT_DIR / "tests", ROOT_DIR / "scripts")

    def test_tests_and_scripts_do_not_embed_action_pin_literals(self):
        offenders = []
        for base_dir in self.SCANNED_DIRS:
            for path in sorted(base_dir.rglob("*.py")):
                for lineno, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), start=1
                ):
                    if self.PIN_LITERAL_PATTERN.search(line):
                        offenders.append(f"{path.relative_to(ROOT_DIR)}:{lineno}")
        self.assertEqual(
            offenders,
            [],
            "Pin de acción embebido como literal; el valor debe vivir solo en el "
            f"workflow (guardrail por invariante, ADR-024): {offenders}",
        )


class SyncDocsHookTriggerTests(unittest.TestCase):
    """Regresión: el hook local `sync-docs` declaraba `files:` con directorios
    anclados por `$` (`tests/|docs/adr/|...`), que matchean el nombre literal
    del directorio pero jamás un archivo dentro (`tests/test_x.py`). El hook
    nunca disparaba en la práctica. El patrón debe matchear archivos de cada
    superficie que `make sync-docs` puede regenerar.
    """

    def _hook_files_pattern(self) -> str:
        content = PRECOMMIT_CONFIG.read_text(encoding="utf-8")
        hook_pos = content.find("id: sync-docs")
        self.assertNotEqual(hook_pos, -1, "No se encontró el hook sync-docs.")
        match = re.search(r"files:\s*(\^.*)$", content[hook_pos:], re.MULTILINE)
        self.assertIsNotNone(match, "El hook sync-docs no declara `files:`.")
        return match.group(1).strip()

    def test_files_pattern_matches_hook_surfaces(self):
        pattern = self._hook_files_pattern()

        def matches(path: str) -> bool:
            return re.fullmatch(pattern, path) is not None

        for path in (
            "pyproject.toml",
            "README.md",
            "AGENTS.md",
            "src/chile_hub/datasets.py",
            "src/builders/landing.py",
            "scripts/sync_docs.py",
            "docs/adr/ADR-001-x.md",
            "tests/test_x.py",
            "data/dataset_catalog_config.json",
            "contracts/datasets/comunas.schema.json",
        ):
            self.assertTrue(matches(path), f"El patrón del hook sync-docs no matchea {path!r}.")

    def test_files_pattern_ignores_unrelated_paths(self):
        pattern = self._hook_files_pattern()

        def matches(path: str) -> bool:
            return re.fullmatch(pattern, path) is not None

        for path in (
            "data/normalized/foo.parquet",
            "src/chile_hub/core.py",
            "docs/datasets/comunas.md",
        ):
            self.assertFalse(
                matches(path), f"El patrón del hook sync-docs no debe matchear {path!r}."
            )


class MkDocsReferenceSlugGuardrailTests(unittest.TestCase):
    """Regresión: la documentación se publica bajo /reference/ y la página de
    API también se llamaba reference.md, por lo que los enlaces generados desde
    el home terminaban en /reference/reference/. La página de API debe usar un
    slug distinto al directorio publicado.
    """

    def test_api_reference_page_slug_does_not_duplicate_site_dir(self):
        content = MKDOCS_CONFIG.read_text(encoding="utf-8")
        self.assertIn("site_dir: reference", content)
        self.assertIn("- Referencia de API: api.md", content)
        self.assertNotIn("- Referencia de API: reference.md", content)
        self.assertTrue((DOCS_DIR / "api.md").is_file())
        self.assertFalse((DOCS_DIR / "reference.md").exists())


class DependabotWorkflowGuardrailTests(unittest.TestCase):
    """Dependency-only workflow PRs must not require unrelated documentation.

    Dependabot updates action pins across all workflows. The companion checker
    previously required AGENTS.md for pipeline/monthly workflow edits, causing
    PRs #31 and #35 to fail before their actual checks ran.
    """

    def test_action_pin_updates_do_not_require_agents_documentation(self):
        changed_workflows = [
            ".github/workflows/adoption-stats.yml",
            ".github/workflows/monthly-scrape.yml",
            ".github/workflows/pages-deploy.yml",
            ".github/workflows/pipeline-check.yml",
            ".github/workflows/pypi-release.yml",
            ".github/workflows/testpypi.yml",
        ]
        self.assertEqual(check_companions(changed_workflows), [])


class CompanionPathsRuleTests(unittest.TestCase):
    """Caracteriza `check_companions` regla por regla.

    El test de Dependabot pasa paths que no disparan ninguna regla, así que
    una regresión de `COMPANION_RULES` (p. ej. un prefijo borrado o mal
    escrito) apagaría el gate anti-drift de AGENTS §12 en silencio. La tabla
    se deriva de `COMPANION_RULES` para fallar ruidosamente si entra una
    regla sin representante.
    """

    # Path representativo por prefijo disparador (debe cubrir COMPANION_RULES).
    TRIGGER_REPRESENTATIVES: ClassVar[dict[str, str]] = {
        "data/dataset_catalog_config.json": "data/dataset_catalog_config.json",
        "data/source_registry.json": "data/source_registry.json",
        "contracts/datasets/": "contracts/datasets/comunas.schema.json",
        "src/validation/": "src/validation/_dpa.py",
        "src/extractors/": "src/extractors/calidad_aire_extractor.py",
        "src/build_dev_db.py": "src/build_dev_db.py",
        "src/chile_hub/core.py": "src/chile_hub/core.py",
        "Makefile": "Makefile",
        "scripts/check_agents_sync.py": "scripts/check_agents_sync.py",
        "scripts/check_source_urls.py": "scripts/check_source_urls.py",
        "src/builders/doc_sync.py": "src/builders/doc_sync.py",
        "data/dataset_specs/": "data/dataset_specs/comunas.json",
    }

    @staticmethod
    def _errors_for_rule(errors, trigger_prefix):
        return [e for e in errors if e.startswith(f"'{trigger_prefix}' cambió")]

    def test_representatives_cover_every_rule(self):
        self.assertEqual(set(self.TRIGGER_REPRESENTATIVES), set(COMPANION_RULES))

    def test_rule_without_companion_fails_and_names_expected_routes(self):
        for trigger_prefix, companions in COMPANION_RULES.items():
            trigger = self.TRIGGER_REPRESENTATIVES[trigger_prefix]
            with self.subTest(trigger=trigger):
                errors = check_companions([trigger])
                self.assertEqual(len(errors), 1, errors)
                # El mensaje debe nombrar tanto el trigger como las rutas
                # compañeras esperadas (para que el PR sepa qué tocar).
                self.assertIn(trigger, errors[0])
                for companion in companions:
                    self.assertIn(companion, errors[0])

    def test_rule_with_each_companion_passes(self):
        for trigger_prefix, companions in COMPANION_RULES.items():
            trigger = self.TRIGGER_REPRESENTATIVES[trigger_prefix]
            for companion in companions:
                with self.subTest(trigger=trigger, companion=companion):
                    # El compañero puede disparar a su vez su propia regla
                    # (p. ej. data/source_registry.json): solo se exige que
                    # esta regla quede satisfecha.
                    errors = check_companions([trigger, companion])
                    self.assertEqual(self._errors_for_rule(errors, trigger_prefix), [])

    def test_extractor_shared_modules_do_not_trigger_the_rule(self):
        """`base.py`/`http_utils.py`/etc. no representan un dataset propio."""
        for excluded in sorted(EXTRACTOR_RULE_EXCLUDED_PATHS):
            with self.subTest(excluded=excluded):
                self.assertTrue(excluded.startswith("src/extractors/"))
                self.assertEqual(check_companions([excluded]), [])

    def test_catalog_change_with_agents_md_passes(self):
        changed = ["data/dataset_catalog_config.json", "AGENTS.md"]
        self.assertEqual(check_companions(changed), [])

    def test_path_without_any_rule_passes(self):
        for changed in (
            ["README.md"],
            ["docs/product-spec.md"],
            ["tests/test_ci_config.py"],
            ["src/chile_hub/cli.py"],
        ):
            with self.subTest(changed=changed):
                self.assertEqual(check_companions(changed), [])


class AdoptionBadgeGuardrailTests(unittest.TestCase):
    """The README badge must resolve to a versioned Pages artifact."""

    def test_adoption_workflow_stages_both_published_badge_artifacts(self):
        content = ADOPTION_STATS_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "git add data/normalized/adoption.json data/normalized/adoption_badge.json",
            content,
        )

    def test_adoption_stats_completion_triggers_pages_deploy(self):
        content = (ROOT_DIR / ".github" / "workflows" / "pages-deploy.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('"Adoption Stats (PyPI + GitHub Releases)"', content)

    def test_release_falls_back_to_a_publication_grade_artifact(self):
        """El release debe poder adjuntar datos verificados.

        El run que dispara PyPI Release es casi siempre `push`, y esos
        construyen con perfil `readiness`; los artefactos publication-grade
        vienen de `schedule`/`workflow_dispatch`. Un artefacto anterior sirve
        para el bundle de compatibilidad, pero solo el run actual puede crear
        una nueva release `data-*`. El fallback nunca relaja el criterio:
        exige `verification_profile == publication` con `require_live`.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("is_publication_grade", content)
        self.assertIn('select(.event=="schedule" or .event=="workflow_dispatch")', content)
        self.assertIn('p.get("verification_profile") == "publication"', content)
        self.assertIn('p.get("require_live") is True', content)
        # Degradacion segura: sin artefacto actual no se publica un nuevo snapshot.
        self.assertIn('echo "ready=false" >> "$GITHUB_OUTPUT"', content)

    def test_release_push_is_atomic(self):
        """El push del commit de release y su tag debe ser atomico.

        `git push` no es atomico por defecto: empuja cada ref por separado. Si
        `main` es rechazado por una carrera con otro commit de bot, el tag queda
        publicado igual y bloquea el release de forma permanente —
        semantic-release ve su propio tag y responde "already released" en cada
        run posterior, en verde. Ocurrio el 2026-07-10 con v1.22.0.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("git push --atomic origin HEAD:main", content)
        self.assertNotIn("git push origin HEAD:main", content)

    def test_release_downloads_to_staging_and_only_adopts_verified_artifacts(self):
        """El paso pipeline-assets no debe borrar `data/normalized/` del checkout
        antes de validar un artefacto publication-grade.

        Regresion 2026-08-11 (runs 31530278428 y 31532875763): el paso hacia
        `rm -rf data/normalized` al inicio y en cada `try_download`. Cuando no
        existia ningun artefacto publication-grade (caso tipico: el run que
        dispara el release es `push`, perfil `readiness`), el paso terminaba con
        `ready=false` pero con `data/normalized/` vacio; el paso siguiente
        (`sync_release_artifact_version.py`) fallaba con "Missing generated
        artifacts: pipeline_metadata.json, hub_bundle.json, datapackage.json" y
        el release entero moria. Ahora la descarga va a `.pipeline-assets/` y
        solo se copia sobre `data/normalized/` tras validar el artefacto, de
        modo que sin artefacto verificado el release procede usando los
        artefactos commiteados.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        # La descarga nunca adopta sobre data/normalized sin pasar por la validacion.
        self.assertLess(
            content.index("is_publication_grade"),
            content.index("rm -rf data/normalized"),
            "rm -rf data/normalized debe aparecer despues de is_publication_grade",
        )
        # La validacion ocurre sobre el staging, no sobre el checkout.
        self.assertIn('is_publication_grade "$staging_dir"', content)
        self.assertIn('staging_dir=".pipeline-assets/$candidate"', content)
        # Sin artefacto publication-grade, el release continua con los artefactos
        # commiteados (no se aborta): el wipe solo ocurre en la ruta de adopcion.
        self.assertIn('echo "ready=false" >> "$GITHUB_OUTPUT"', content)

    def test_release_installs_pipeline_extra_for_require_live_verification(self):
        """El job release debe instalar el extra `pipeline`, no solo `dev`.

        El paso pipeline-assets corre `verify_pipeline.py --require-live`
        sobre el artefacto descargado; ese script importa `duckdb` vía
        `build_dev_db` → `builders.formats`, y `duckdb` vive en el extra
        `pipeline`. Regresion 2026-08-11 (run 31533777382): el primer release
        que encontró un artefacto publication-grade murió con
        "ModuleNotFoundError: No module named 'duckdb'" en la verificación
        --require-live — con `uv sync --extra dev` a secas, la verificación
        nunca pudo pasar en el entorno del release.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("uv sync --extra dev --extra pipeline", content)
        self.assertNotIn("uv sync --extra dev\n", content)

    def test_release_degrades_to_ready_false_when_recheck_fails(self):
        """La re-verificacion del artefacto no debe matar el release.

        Regresion 2026-08-11 (run 31544671830): el release adopto el unico
        artefacto publication-grade disponible, cuya provenance era de antes
        de que el override se registrara (sin allow_stale_backfills), y la
        re-verificacion rechazo ipc stale — el case abortaba el release
        COMPLETO con exit 1. El diseno correcto (y el del propio workflow en
        ready=false) es degradar: el paquete PyPI se publica igual y su GitHub
        Release reutiliza el último bundle verificado.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        # El fallo se captura con un `if` (no con recheck_status=$?, que bajo
        # set -e moriria antes de asignar — P1 de la review del PR #57).
        self.assertIn("if python scripts/verify_pipeline.py --profile release", content)
        self.assertIn("se conservara el bundle verificado anterior", content)
        # La degradacion ocurre DENTRO del case 0 (tras la re-verificacion),
        # no en el branch de error (*) que aborta.
        self.assertIn('echo "ready=false" >> "$GITHUB_OUTPUT"', content)

    def test_release_syncs_readme_pin_before_commit(self):
        """El release debe sincronizar el README (pin de version) en el mismo
        commit del bump.

        Regresion 2026-08-12: el release 1.23.1 bumpo pyproject.toml pero no
        toco README.md (no estaba en el git add del release workflow), dejando
        el pin en 1.23.0; el siguiente push a main (merge del PR #58) fallo el
        gate sync_readme_version_pin_example del job quality y cancelo Pages
        Deploy. El commit de release ahora corre `python scripts/sync_docs.py
        --version-only` (fix/write-races: el sync COMPLETO regeneraria bloques
        de datos desde un artifact potencialmente viejo) e incluye README.md
        en el git add — sin data/normalized ni index/app.

        Regresion release 1.44.1 (2026-09-29): el bloque de pines de
        docs/installation.md (Plan 127) tambien deriva de la version, pero
        `--version-only` solo sincronizaba el pin del README y el git add del
        release no incluia installation.md; main quedo con `sync_docs --check`
        rojo tras cada release. Ambas mitades se cubren aqui.

        Desde 2026-09-29 el release tambien versiona server.json (manifest del
        registro MCP: `version` top-level y de cada paquete) y lo incluye en el
        git add; si no, el manifest queda atras en cada release.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("python scripts/sync_docs.py --version-only", content)
        self.assertIn("python scripts/check_landing_sync.py", content)
        self.assertIn(
            "git add CHANGELOG.md pyproject.toml uv.lock README.md index.html app.js docs/installation.md server.json",
            content,
        )
        sync_script = (ROOT_DIR / "scripts" / "sync_docs.py").read_text(encoding="utf-8")
        version_only_block = sync_script.split("if args.version_only:", 1)[1].split("else:", 1)[0]
        self.assertIn("sync_installation_pins(check_only=args.check)", version_only_block)
        # Guardrail de comportamiento: el modo release debe EJECUTARSE de verdad.
        # Un import faltante en sync_docs.py pasaba el chequeo textual y moria
        # con NameError en el job de release (detectado al preparar 1.44.1).
        subprocess.run(
            [sys.executable, "scripts/sync_docs.py", "--version-only", "--check"],
            cwd=ROOT_DIR,
            check=True,
            capture_output=True,
        )
        # El commit del release ya NO incluye data/normalized (fix/write-races):
        # la data de main la escribe solo el publish diario. index/app sí van
        # (cache-buster de version).
        self.assertNotIn("data/normalized/ README.md index.html app.js", content)
        self.assertNotIn("uv.lock data/normalized/", content)
        # El sync debe correr ANTES del commit (mismo commit de release).
        landing_sync_index = content.index("python scripts/check_landing_sync.py")
        sync_index = content.index("python scripts/sync_docs.py")
        commit_index = content.index('git commit -m "chore(release)')
        self.assertLess(landing_sync_index, commit_index)
        self.assertLess(sync_index, commit_index)

    def test_hf_publish_uses_the_adopted_publication_grade_run(self):
        """hf-publish debe bajar el run que release efectivamente adopto.

        En la ruta fallback, el artefacto publication-grade viene de
        `assets_run_id` (un run schedule/dispatch), no del run que disparo el
        release (`run_id`, casi siempre push/readiness). Si hf-publish bajara
        `run_id`, publicaria en HF el artefacto no verificado del push.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("assets_run_id: ${{ steps.pipeline-assets.outputs.assets_run_id }}", content)
        self.assertIn('run_id="${{ needs.release.outputs.assets_run_id }}"', content)
        self.assertIn('if [[ -z "$run_id" ]]; then', content)

    def test_release_replays_stale_backfill_override_from_provenance(self):
        """El release debe re-verificar el artefacto con el mismo override con
        el que se publico.

        Regresion 2026-08-11: el pipeline publico el artefacto con
        `--allow-stale-backfills ipc` (issue #43), pero el release re-corria
        `verify_pipeline.py --require-live` sin ese override, con lo que el
        gate de ADR-016 rechazaba un artefacto ya verificado. La provenance
        debe registrar el override y el release debe releerlo y pasarlo.
        """
        pipeline_content = (ROOT_DIR / ".github" / "workflows" / "pipeline-check.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            '"allow_stale_backfills": os.environ.get("ALLOW_STALE_BACKFILLS", "")',
            pipeline_content,
        )
        release_content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('p.get("allow_stale_backfills", "")', release_content)
        self.assertIn("--allow-stale-backfills", release_content)
        self.assertIn("python scripts/verify_pipeline.py --profile release", release_content)

    def test_release_verifies_with_release_profile_not_require_live(self):
        """El release debe re-verificar con el perfil `release`, no con
        `--require-live` (perfil publication).

        Regresion 2026-08-11 (run 31539295351): `--require-live` exige
        `data/staging/*.csv` (gitignored, 298 MB, no viaja en el artefacto),
        asi que la re-verificacion fallaba con "Missing required files:
        data/staging/..." en TODO release. El perfil `release` verifica la
        publication policy sobre lo que viaja (normalized) sin staging.
        """
        release_content = (ROOT_DIR / ".github" / "workflows" / "pypi-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("--profile release", release_content)
        # La invocacion real de verify_pipeline en el release no puede usar
        # --require-live (perfil publication, exige staging). Los comentarios
        # pueden mencionarlo al documentar la regresion — se filtra la primera
        # columna de comando (lineas sin `#`).
        command_lines = [
            line
            for line in release_content.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertFalse(
            any("verify_pipeline.py --require-live" in line for line in command_lines),
            "verify_pipeline.py --require-live no debe invocarse en el release",
        )
        verify_content = (ROOT_DIR / "scripts" / "verify_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('if profile == "release":', verify_content)
        self.assertIn('choices=["dev", "readiness", "publication", "release"]', verify_content)

    def test_out_of_band_staging_is_excluded_from_the_freshness_guard(self):
        """El carril candidate no lo construye `make build` (ADR-012), asi que su
        staging no puede disparar el guardian de frescura: seria un falso
        positivo permanente tras cada refresh de CI (Plan 064)."""
        from scripts.verify_pipeline import OUT_OF_BAND_STAGING_METADATA

        self.assertIn("geometria_comunal.metadata.json", OUT_OF_BAND_STAGING_METADATA)

    def test_every_data_committing_workflow_triggers_pages_deploy(self):
        """Todo workflow que commitea datos con GITHUB_TOKEN debe estar en el
        `workflow_run` de Pages.

        Los commits hechos con el GITHUB_TOKEN por defecto no disparan eventos
        `push`, así que sin esta lista Pages nunca redespliega y el sitio sirve
        datos viejos — o un 404, como pasó con el GeoParquet comunal: el
        workflow del Plan 064 commiteó el artefacto y Pages siguió sin servirlo.
        """
        content = (ROOT_DIR / ".github" / "workflows" / "pages-deploy.yml").read_text(
            encoding="utf-8"
        )
        trigger_block = content.split("workflow_dispatch")[0]
        for workflow in (
            "Pipeline Check",
            "PyPI Release",
            "Adoption Stats (PyPI + GitHub Releases)",
            "Refresh Candidate Comunal Geometry",
        ):
            with self.subTest(workflow=workflow):
                self.assertIn(f'"{workflow}"', trigger_block)

    def test_adoption_badge_artifact_exists_and_has_shields_schema(self):
        badge_path = ROOT_DIR / "data" / "normalized" / "adoption_badge.json"
        self.assertTrue(badge_path.is_file(), "Falta el recurso del badge de instalaciones")
        badge = json.loads(badge_path.read_text(encoding="utf-8"))
        self.assertEqual(badge["schemaVersion"], 1)
        self.assertEqual(badge["label"], "instalaciones/mes")


class LandingSyncGateGuardrailTests(unittest.TestCase):
    """El gate real de la landing ("Check build-synced files") solo corre en la
    vía schedule/workflow_dispatch y después de un build completo, así que una
    deriva de index.html queda latente hasta el siguiente run programado — pasó
    con autoridades_locales (#270) y se repitió con geometria_comunal, que
    reventó el publish diario del 2026-07-24 al 26.

    check_landing_sync.py adelanta esa detección a cada push/PR; estos guardrails
    evitan que se desconecte silenciosamente del job rápido o de `make doctor`.
    """

    def test_quality_job_runs_landing_sync_gate(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python scripts/check_landing_sync.py", content)

    def test_doctor_target_runs_landing_sync_gate(self):
        body = _extract_make_target(MAKEFILE.read_text(encoding="utf-8"), "doctor")
        self.assertIn(
            "scripts/check_landing_sync.py",
            body,
            "`make doctor` debe correr el gate de landing antes de commit.",
        )

    def test_package_version_badge_uses_the_versioned_app_asset(self):
        """El bundle de datos puede llegar después que una release de paquete.

        En 1.28.7, ``hub_bundle.json`` seguía en 1.28.4 y app.js sobrescribió
        el badge de la navbar con ese valor. El cache-buster de app.js se
        sincroniza desde pyproject.toml en cada release, por lo que es la fuente
        correcta para la versión del paquete que el sitio anuncia.
        """
        app_content = LANDING_APP.read_text(encoding="utf-8")
        verification_content = VERIFY_LANDING_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            "packageVersionBadge.textContent = `v${CHILE_HUB_ASSET_VERSION}`;",
            app_content,
        )
        self.assertNotIn('versionBadge.textContent = "v" + bundle.version;', app_content)
        self.assertIn("expected_version = project_version", verification_content)

    def test_health_table_escapes_status_values_in_class_attributes(self):
        """SEC-03: los valores de estado del dashboard de salud deben escaparse
        también en los atributos `class`, no solo en el texto.

        `hub_health.json` es generado por el pipeline (valores enum internos),
        pero la tabla de salud es la unica superficie donde un valor externo
        (p. ej. un severity malformado) se interpolaba crudo en `class=` — un
        vector de attribute injection. Los seis estados (severity, source_mode,
        validation_status, freshness_status, coverage_status, drift_status)
        deben pasar por escapeHtml antes de entrar a la clase.
        """
        content = (ROOT_DIR / "app.js").read_text(encoding="utf-8")
        for var, status in (
            ("sev", "severity"),
            ("sourceMode", "source_mode"),
            ("validationStatus", "validation_status"),
            ("freshnessStatus", "freshness_status"),
            ("coverageStatus", "coverage_status"),
            ("driftStatus", "drift_status"),
        ):
            with self.subTest(status=status):
                self.assertIn(f"const {var} = escapeHtml(entry.{status}", content)
                self.assertIn(f"class=\"pill ' + {var}", content)


class DocsSyncGateGuardrailTests(unittest.TestCase):
    """El gate de sync de docs debe auto-corregirse en push a main (carrera
    con releases) pero seguir bloqueante en PRs.

    Regresion 2026-08-12 (x2): semantic-release publico 1.23.1, 1.24.0 y
    1.24.1 en menos de una hora; el release pushea el bump de version entre
    la creacion de un PR y su merge, dejando el pin del README con la version
    anterior. El CI del merge fallaba con "sync_readme_version_pin_example"
    pese a que el PR no tenia regresion — un drift operativamente inevitable.
    """

    def test_quality_job_runs_docs_sync_gate(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python scripts/sync_docs.py --check", content)

    def test_pipeline_workflow_listens_to_merge_group(self):
        """El workflow de Pipeline Check debe escuchar el evento merge_group.

        Requisito de la merge queue de GitHub: la cola crea ramas temporales
        gh-readonly-queue/main/... y dispara el evento merge_group; sin este
        trigger, los checks requeridos nunca se reportan y la cola falla todos
        los merges. Sin esto, habilitar "Require merge queue" en la branch
        protection romperia todos los merges futuros.
        """
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("merge_group:", content)
        # La cola no debe cancelar builds en curso (prueba varios PRs en paralelo).
        cancel_line = next(line for line in content.splitlines() if "cancel-in-progress:" in line)
        self.assertNotIn("merge_group", cancel_line)

    def test_required_codeql_check_listens_to_merge_group(self):
        """CodeQL es un check requerido de la rama: debe escuchar merge_group.

        P1 de la review del PR #61: con CodeQL en los checks requeridos pero
        sin el trigger merge_group en codeql.yml, cada merge en cola esperaria
        un check que nunca se reporta y la cola se bloquearia para siempre.
        """
        codeql = (ROOT_DIR / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8")
        self.assertIn("merge_group:", codeql)

    def test_docs_auto_heal_lives_in_separate_main_only_job(self):
        """El auto-heal debe vivir en un job separado (docs-autosync),
        condicionado a push a main, NUNCA en el job quality (que debe
        permanecer read-only).

        P1 de la review del PR #60: dar contents: write al job quality
        permitiria que un PR de una rama del repo ejecute codigo controlado
        por el PR con un token de escritura. El job separado corre el codigo
        de main (push aprobado), nunca el de una rama de PR.
        """
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        # El job separado existe y esta condicionado a push a main.
        self.assertIn("  docs-autosync:", content)
        self.assertIn("name: Auto-sync docs (push a main)", content)
        self.assertIn(
            "if: github.event_name == 'push' && github.ref == 'refs/heads/main' && always()",
            content,
        )
        # El commit del bot usa GITHUB_TOKEN (no dispara workflows push -> sin loop).
        self.assertIn("git push origin HEAD:main", content)
        self.assertIn('git commit -m "docs: auto-sync tras carrera con release [skip ci]"', content)
        # El gate del job quality es el check puro (read-only): el bloque entre
        # el header del job quality y el comentario del job docs-autosync no
        # debe contener un bloque de permissions propio.
        quality_section = content.split("  quality:")[1].split("  # Auto-heal de docs")[0]
        self.assertIn("python scripts/sync_docs.py --check", quality_section)
        self.assertNotIn("permissions:", quality_section)

    def test_docs_gate_still_blocking_on_pr(self):
        """En PRs el gate sigue exigiendo el sync del autor (quality falla)."""
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python scripts/sync_docs.py --check", content)
        # El auto-heal nunca corre en PRs (job condicionado a push a main).
        self.assertIn(
            "if: github.event_name == 'push' && github.ref == 'refs/heads/main' && always()",
            content,
        )


class AgentsSyncGateGuardrailTests(unittest.TestCase):
    """AGENTS.md es prosa curada: sus hechos contables (anclas de líneas,
    listas de módulos del §2, tabla de capas del §1) no se regeneran con
    `sync_docs.py` y por eso stale (conteos de líneas y módulos desactualizados
    detectados 2026-08). `check_agents_sync.py` los verifica contra el código;
    estos guardrails evitan que el gate se desconecte del job rápido o de
    `make doctor`."""

    def test_quality_job_runs_agents_sync_gate(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python scripts/check_agents_sync.py", content)

    def test_doctor_target_runs_agents_sync_gate(self):
        body = _extract_make_target(MAKEFILE.read_text(encoding="utf-8"), "doctor")
        self.assertIn(
            "scripts/check_agents_sync.py",
            body,
            "`make doctor` debe correr el gate de AGENTS.md antes de commit.",
        )

    def test_agents_do_not_reintroduce_an_archived_source_mode(self):
        """Regresión (Plan 117): AGENTS.md §6 instruía `source_mode: "archived"`
        para congelar un dataset, pero el state machine válido es
        `VALID_SOURCE_MODES = {"live", "fallback", "monthly"}` y
        `verify_pipeline.py` rechaza cualquier otro modo — seguir el protocolo
        documentado abortaba el build/verify. El retiro se expresa en
        `data/source_registry.json` (`maturity_status: "deprecated"`, ADR-015),
        nunca dentro de `source_mode`."""
        agents = (ROOT_DIR / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn(
            'source_mode: "archived"',
            agents,
            "AGENTS.md no debe documentar un modo `archived` inexistente: el "
            "congelamiento se marca en el registry (ADR-015).",
        )
        from src.builders._shared import VALID_SOURCE_MODES

        self.assertEqual(
            VALID_SOURCE_MODES,
            {"live", "fallback", "monthly"},
            "Cambiar VALID_SOURCE_MODES exige actualizar AGENTS.md §6 y este "
            "guardrail en el mismo cambio (Plan 117).",
        )


class GeometriaCandidateWorkflowGuardrailTests(unittest.TestCase):
    """La geometría comunal es candidate y supera el límite local de 500 KB.

    Su publicación debe pasar por un workflow manual que valide el GeoParquet
    antes de forzar exclusivamente los artefactos permitidos. Esto preserva el
    guard de archivos grandes y evita que la geometría entre por accidente al
    build diario o al bundle estable.
    """

    def setUp(self):
        self.content = GEOMETRIA_COMUNAL_WORKFLOW.read_text(encoding="utf-8")

    def test_workflow_is_manual_only_with_locked_pipeline_dependencies(self):
        self.assertIn("workflow_dispatch:", self.content)
        self.assertNotIn("schedule:", self.content)
        self.assertIn("contents: write", self.content)
        self.assertIn("uv lock --locked", self.content)
        self.assertIn("uv sync --extra pipeline --extra dev --locked", self.content)

    def test_validates_standalone_builder_before_commit(self):
        build_index = self.content.index("scripts/build_geometria_comunal.py")
        validation_index = self.content.index("Validate candidate GeoParquet")
        commit_index = self.content.index("Commit validated candidate artifacts")
        self.assertLess(build_index, validation_index)
        self.assertLess(validation_index, commit_index)
        self.assertIn("gpd.read_parquet", self.content)
        self.assertIn("frame.crs.to_epsg() == 4326", self.content)
        self.assertIn("frame.geometry.is_empty.any()", self.content)
        self.assertIn('frame["codigo_comuna"].is_unique', self.content)
        self.assertIn("len(value) == 5 and value.isdigit()", self.content)
        self.assertIn("len(value) == 2 and value.isdigit()", self.content)
        self.assertIn('metadata.get("source_mode") == "live"', self.content)
        self.assertIn("Missing staging CSV", self.content)
        self.assertIn("Missing staging metadata", self.content)
        self.assertIn("Missing raw BCN geometry snapshot", self.content)

    def test_workflow_never_reuses_staging_or_publishes_fallback_data(self):
        self.assertNotIn("--skip-fetch", self.content)
        self.assertIn('metadata.get("source_mode") == "live"', self.content)

    def test_commit_stages_only_durable_geometry_artifacts(self):
        """ADR-021: el commit lleva parquet + metadata + checksum + geojson del mapa.

        Raw (JSON de BCN) y CSV intermedio salen a los assets del prerelease
        `geometry-audit`: en git inflaban el tarball de cada tag (~240 MB).
        El GeoJSON del mapa es un asset derivado *versionado* que consume la
        landing (coropleto): ADR-021 excluye raw e imágenes, no este archivo.
        """
        expected_paths = [
            "data/normalized/geometria_comunal.parquet",
            "data/staging/geometria_comunal.metadata.json",
            "data/normalized/geometria_comunal.parquet.sha256",
            "data/normalized/mapa_comunal.geojson",
        ]
        self.assertIn("sha256sum -c geometria_comunal.parquet.sha256", self.content)
        self.assertIn('git add -f "$path"', self.content)
        self.assertIn("[skip ci]", self.content)

        commit_block = self.content.split("Commit validated candidate artifacts", 1)[1].split(
            "- name: Upload raw audit to release assets", 1
        )[0]
        staged_paths = [
            line.strip().rstrip("\\").strip()
            for line in commit_block.splitlines()
            if "data/" in line
        ]
        self.assertEqual(staged_paths, expected_paths)
        self.assertNotIn("data/raw/", commit_block)

    def test_raw_audit_is_uploaded_to_audit_release(self):
        audit_block = self.content.split("Upload raw audit to release assets", 1)[1].split(
            "- name: Summary", 1
        )[0]
        self.assertIn("gh release upload geometry-audit", audit_block)
        self.assertIn("data/raw/bcn_geometria_comunal_*.json", audit_block)
        self.assertIn("data/staging/geometria_comunal.csv", audit_block)
        self.assertIn("--clobber", audit_block)
        self.assertIn("--prerelease", audit_block)

    def test_workflow_does_not_call_stable_pipeline_or_bundle(self):
        self.assertNotIn("make build", self.content)
        self.assertNotIn("make extract", self.content)
        self.assertNotIn("package-bundle", self.content)
        self.assertNotIn("build_dev_db.py", self.content)


class ReleaseSnapshotWeightGuardrailTests(unittest.TestCase):
    """ADR-021: el árbol de cada tag debe quedar liviano para Zenodo.

    Regresión real (2026-09-25): el tarball de v1.37.6 pesaba 412 MB (2 JSON de
    geometría de 81 MB + CSV de 75 MB + wasm EH de 36 MB) y la ingesta de
    Zenodo quedó ~1 h en "Received" sin emitir el DOI.
    """

    def test_unused_duckdb_eh_wasm_is_gone(self):
        self.assertFalse(
            (ROOT_DIR / "vendor" / "duckdb" / "duckdb-eh.wasm").exists(),
            "duckdb-eh.wasm no está referenciado y no debe volver",
        )
        playground = (ROOT_DIR / "playground.js").read_text(encoding="utf-8")
        self.assertNotIn("duckdb-eh", playground)

    def test_geometry_raw_and_csv_are_not_tracked(self):
        import subprocess

        result = subprocess.run(
            ["git", "ls-files", "data/raw", "data/staging"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        tracked = result.stdout
        self.assertNotIn("bcn_geometria_comunal", tracked)
        self.assertNotIn("geometria_comunal.csv", tracked)
        self.assertIn("geometria_comunal.metadata.json", tracked)

    def test_tracked_tree_stays_under_budget(self):
        """Mide el set versionado actual (workspace), no HEAD: así el guardrail
        también falla antes de commitear si alguien re-agrega un archivo pesado."""
        import subprocess

        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        total = 0
        for name in result.stdout.split("\0"):
            if not name:
                continue
            path = ROOT_DIR / name
            if path.is_file():
                total += path.stat().st_size
        # El histórico DGAC incorporó CSV y Parquet oficiales. Su costo
        # se mide por separado, sin elevar el presupuesto de otros archivos.
        dgac_files = {
            "data/staging/precipitaciones_dgac.csv",
            "data/normalized/precipitaciones_dgac.csv",
            "data/normalized/precipitaciones_dgac.parquet",
        }
        dgac_size = sum(
            (ROOT_DIR / path).stat().st_size for path in dgac_files if (ROOT_DIR / path).is_file()
        )
        self.assertLess(dgac_size, 75 * 1024 * 1024, "DGAC superó su presupuesto propio")
        self.assertLess(
            total - dgac_size,
            160 * 1024 * 1024,
            f"árbol sin DGAC pesa {(total - dgac_size) / 1024 / 1024:.1f} MB (>160 MB)",
        )

    def test_publishable_bundle_zip_is_not_tracked(self):
        """Plan 130: el ZIP publicable (~30 MB, regenerado a diario) se
        re-commiteaba en cada publish y engordaba el pack y el tarball de cada
        tag (ADR-021). Ahora viaja como asset del último GitHub Release y
        espejo HF; el `.sha256` lo acompaña. No re-agregar las negaciones
        `!data/normalized/*.zip` / `!data/normalized/*.sha256`."""
        import subprocess

        tracked = subprocess.run(
            ["git", "ls-files", "data/normalized"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertNotIn("chile-hub-publishable-bundle.zip", tracked)

        ignored = subprocess.run(
            ["git", "check-ignore", "data/normalized/chile-hub-publishable-bundle.zip"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            ignored.returncode,
            0,
            "el ZIP publicable debe quedar ignorado por .gitignore",
        )


def _extract_make_target(makefile_content: str, target_name: str) -> str:
    """Extrae el cuerpo (líneas con tab-indent) de un target de Makefile."""
    lines = makefile_content.splitlines()
    target_prefix = f"{target_name}:"
    body_lines = []
    in_target = False
    for line in lines:
        if line.startswith(target_prefix):
            in_target = True
            continue
        if in_target:
            if line.startswith("\t"):
                body_lines.append(line)
            elif line.strip() == "":
                continue
            else:
                break
    return "\n".join(body_lines)


class HfPublishJobGuardrailTests(unittest.TestCase):
    """Canal de distribución Hugging Face Hub agregado 2026-07 (Plan 059).

    Regresiones a evitar: que el job desaparezca silenciosamente del
    workflow de release, que el script deje de excluir el carril
    `candidate` por construcción, o que otro job pase a depender de
    `hf-publish` convirtiéndolo en bloqueante del release (viola el diseño:
    HF es un canal de descubrimiento best-effort, nunca debe bloquear PyPI
    ni GitHub Releases).
    """

    def test_workflow_has_hf_publish_job_with_token_secret(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("hf-publish:", content)
        self.assertIn("secrets.HF_TOKEN", content)

    def test_publish_script_exists_with_redistribution_and_dry_run(self):
        content = PUBLISH_HF_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("redistribution_ok", content)
        self.assertIn("--dry-run", content)

    def test_publish_script_filters_by_publication_track_from_registry(self):
        """El script HF debe filtrar por `publication_track` del registry, no
        inferir el carril de `outputs` del catálogo.

        Plan 070: la asunción "candidate nunca declara outputs" era falsa —
        perfil_territorial_comunal y consumo_electrico_comunal (candidate,
        el segundo deprecated) tienen outputs y llegaron al mirror HF como
        si fueran publicables. El registry es la fuente de verdad del carril.
        """
        content = PUBLISH_HF_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("SOURCE_REGISTRY_PATH", content)
        self.assertIn("publication_track", content)
        self.assertIn('track != "stable_publishable"', content)

    def test_publish_script_dry_run_excludes_candidate_and_deprecated(self):
        """El dry-run debe listar 18 capas (no 19): candidate/deprecated fuera.

        Regresión del Plan 070: con el catálogo real, consumo (candidate/
        deprecated) no debe aparecer en la lista de parquets del mirror.
        perfil_territorial_comunal SÍ debe aparecer desde el Plan 084
        (promovido a stable_publishable 2026-08-12).
        """
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, str(PUBLISH_HF_SCRIPT), "--dry-run"],
            capture_output=True,
            text=True,
            cwd=ROOT_DIR,
            env={**__import__("os").environ, "HF_TOKEN": "x"},
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("data/regiones.parquet", result.stdout)
        self.assertIn("data/perfil_territorial_comunal.parquet", result.stdout)
        self.assertNotIn("data/consumo_electrico_comunal.parquet", result.stdout)

    def test_workflow_never_names_candidate_lane_datasets(self):
        """El carril candidate se excluye por construcción (ausencia de
        `outputs` en el catálogo) — nunca por una lista hardcodeada en el
        workflow, que podría quedar stale si se agrega un candidate nuevo."""
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("delincuencia_comunal", content)
        self.assertNotIn("autoridades_locales", content)

    def test_hf_publish_is_not_a_blocking_dependency(self):
        """Ningún otro job debe listar hf-publish en su `needs` — es el
        último eslabón de la cadena y su falla no debe afectar a nadie más.

        Cubre tanto `needs: hf-publish` / `needs: [hf-publish]` (inline, en la
        misma línea) como el estilo YAML de lista de bloque:
            needs:
              - hf-publish
        """
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        lines = content.splitlines()
        in_needs_block = False
        needs_indent = None
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("needs:"):
                if "hf-publish" in stripped:
                    self.fail(
                        f"Un job depende de hf-publish, lo que lo volveria bloqueante: {line!r}"
                    )
                # `needs:` sin valor en la misma linea -> puede venir una lista
                # de bloque en las lineas siguientes, mas indentadas.
                in_needs_block = stripped == "needs:"
                needs_indent = len(line) - len(line.lstrip(" "))
                continue
            if in_needs_block:
                current_indent = len(line) - len(line.lstrip(" "))
                if stripped.startswith("-") and current_indent > needs_indent:
                    if "hf-publish" in stripped:
                        self.fail(f"Un job depende de hf-publish (lista de bloque): {line!r}")
                    continue
                in_needs_block = False


class LandingCandidateLaneGuardrailTests(unittest.TestCase):
    """Plan 082: la landing debe exponer el carril candidate sin contaminar
    el catálogo estable.

    Antes de este plan, hub_bundle.json producía candidate_datasets que
    ninguna UI consumía — perfil_territorial_comunal (346/346, validation
    ok) era invisible en la superficie principal. Si una futura refactor de
    app.js eliminara el render candidate o el contador del buscador volviera
    a contar candidate cards, los consumidores del sitio perderían la única
    señal visual de qué datasets NO están en el bundle público.
    """

    def _app_js(self):
        return (ROOT_DIR / "app.js").read_text(encoding="utf-8")

    def test_app_js_renders_candidate_section_from_bundle(self):
        content = self._app_js()
        self.assertIn("renderCandidateSection", content)
        self.assertIn('dataUrl("data/source_registry.json")', content)
        self.assertIn("renderCandidateSection(sourceRegistry, catalogGrid)", content)
        self.assertNotIn("bundle.candidate_datasets", content)
        self.assertIn('section.id = "cat-candidate"', content)
        self.assertIn('class="dataset-badge candidate"', content)
        self.assertIn("candidate-next-action", content)
        self.assertIn('href="data/normalized/hub_bundle.json"', content)

    def test_search_count_excludes_candidate_cards(self):
        content = self._app_js()
        self.assertIn('.dataset-card:not(.candidate-card)")', content)
        self.assertIn("stableVisibleCount", content)
        self.assertIn("catalogCount.textContent = `", content)
        no_result = "if (visibleCount === 0 && cards.length > 0)"
        self.assertIn(no_result, content)

    def test_verify_landing_checks_candidate_section(self):
        content = (ROOT_DIR / "scripts" / "verify_landing.py").read_text(encoding="utf-8")
        self.assertIn("#cat-candidate", content)
        self.assertIn("active_candidates", content)
        self.assertIn("source_registry.json", content)
        self.assertIn(".candidate-card", content)
        self.assertIn('"0 capas"', content)


class BotWriteRaceGuardrailTests(unittest.TestCase):
    """Regresión 2026-08-13 (fix/write-races): tres carreras encadenadas
    sobre main por escritores de bot:

    R1. El release 1.28.2/1.28.3 bajaba el artifact del pipeline MÁS
        RECIENTE EXITOSO (posiblemente de un commit anterior al último
        merge) y lo commitaba a main junto con README/index.html/app.js
        regenerados desde esa data vieja — pisando data fresca y el README
        del Plan 084 (94.2 vs 95.2), rompiendo los gates de todos los PRs
        siguientes.
    R2. El publish diario NO commitaba README.md, así que el bloque de
        health/quality regenerado quedaba desincronizado en main hasta el
        siguiente push (gap que dejó el README en 94.2 tras el release).
    R3. Los bots escribían main sin serialización: dos pull --rebase
        concurrentes podían colisionar sin retry.

    Solución original: el release solo versiona (nunca data), el publish
    commiteaba README, y todos los bots comparten el grupo de concurrency
    `bot-writes-main`.

    Plan 109 (2026-09-29): README.md dejó de llevar datos volátiles, así que
    el publish ya no lo commitea y el archivo compartido entre bots
    desaparece — estos guardrails ahora fijan la AUSENCIA de README.md en el
    add del publish.
    """

    def test_release_never_commits_data_or_derived_assets(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        # El commit del release NO debe incluir data/normalized: los datos
        # de main los escribe solo el publish diario. El release SÍ usa
        # data/normalized para adjuntar assets al GitHub Release y para
        # hf-publish — eso no es commitear a main, y el guard no debe
        # confundirlo. index.html/app.js SÍ van en el commit (cache-buster
        # de version regenerado por sync_release_artifact_version.py, P1 de
        # la review del PR #77).
        commit_block = content.split("git commit -m")[0].split("git add")[-1]
        self.assertNotIn("data/normalized", commit_block)
        self.assertIn("index.html", commit_block)
        self.assertIn("app.js", commit_block)

    def test_release_uses_version_only_sync_docs(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("sync_docs.py --version-only", content)
        # No debe correr el sync completo (regeneraría bloques de data desde
        # el artifact potencialmente viejo).
        self.assertNotIn("python scripts/sync_docs.py\n", content)

    def test_publish_does_not_commit_readme(self):
        """Plan 109: README.md sin datos volátiles sale del add del publish.

        La tabla de capas y los resúmenes de salud/calidad ya no dependen de
        data/normalized, así que commitearlo cada día solo agregaba ruido al
        historial y mantenía el archivo compartido con el release (carreras
        R1/R2 de esta clase).
        """
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        publish_block = content.split("Commit refreshed artifacts")[1].split(
            "Close schedule failure issue"
        )[0]
        add_lines = [line.strip() for line in publish_block.splitlines() if "git add" in line]
        self.assertEqual(add_lines, ["git add --all data/normalized/ index.html app.js"])

    def test_all_bot_writers_share_concurrency_group(self):
        for path in (
            PIPELINE_CHECK_WORKFLOW,
            PYPI_RELEASE_WORKFLOW,
            MONTHLY_SCRAPE_WORKFLOW,
            GEOMETRIA_COMUNAL_WORKFLOW,
            ADOPTION_STATS_WORKFLOW,
        ):
            content = path.read_text(encoding="utf-8")
            self.assertIn(
                "group: bot-writes-main", content, f"{path.name} sin grupo de concurrency"
            )
            self.assertIn("cancel-in-progress: false", content, f"{path.name} con cancel permitido")

    def test_sync_docs_version_only_flag_exists(self):
        content = (ROOT_DIR / "scripts" / "sync_docs.py").read_text(encoding="utf-8")
        self.assertIn("--version-only", content)
        self.assertIn("sync_readme_version_pin_example", content)


class SysPathIdiomTests(unittest.TestCase):
    """El idiom `sys.path` de extractores es load-bearing y canónico (Plan 099,
    documentado en `src/extractors/base.py`): cada extractor corre como script
    (`make extract`) y como paquete (tests/build), y los imports absolutos
    `src.*` solo resuelven con ROOT_DIR en `sys.path`. Este gate congela el
    idiom — falla ante cualquier OTRA manipulación de `sys.path` en
    `src/extractors/`, no ante el idiom en sí (los shims
    `src/pipeline_status_utils.py` y `src/build_dev_db.py` viven fuera de
    `src/extractors/` y tienen su propio propósito documentado)."""

    def test_extractors_only_use_canonical_sys_path_idiom(self):
        import re

        # Solo mutaciones reales (insert/append/asignación); menciones en
        # prosa o comentarios (p. ej. el docstring de base.py que documenta
        # el idiom) no cuentan.
        mutation = re.compile(r"sys\.path\s*(\[|=|\.insert|\.append)")
        guards = {
            "if ROOT_DIR not in sys.path:",
            "if str(ROOT_DIR) not in sys.path:",
        }
        inserts = {
            "sys.path.insert(0, ROOT_DIR)",
            "sys.path.insert(0, str(ROOT_DIR))",
        }
        extractors_dir = ROOT_DIR / "src" / "extractors"
        offenders = []
        for path in sorted(extractors_dir.glob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines):
                stripped = line.strip()
                if not mutation.search(stripped):
                    continue
                prev_stripped = lines[i - 1].strip() if i > 0 else ""
                if stripped not in inserts or prev_stripped not in guards:
                    offenders.append(f"{path.name}:{i + 1}: {stripped}")
        self.assertEqual(
            offenders,
            [],
            "Manipulación de sys.path fuera del idiom canónico "
            "(ver docstring de src/extractors/base.py):\n" + "\n".join(offenders),
        )


class UnauthorizedTelemetryGuardrailTests(unittest.TestCase):
    """Regresión: la landing cargó un contador GoatCounter hacia un endpoint
    (`chile-hub.goatcounter.com`) para el que el mantenedor jamás abrió una
    cuenta (PR #101, 2026-09-20; retirado en ADR-020 el 2026-09-21). Los pings
    salían de cada visita a un tercero desconocido y el endpoint respondía
    HTTP 400 — cero valor, todo el riesgo. Además existían cambios locales sin
    commitear que habrían eliminado la medición de otra forma: la regla es que
    la telemetría de terceros requiere cuenta del mantenedor + aprobación
    explícita + privacy.html + este guardrail; sin esos cuatro elementos, el
    commit se revierte.
    """

    # Archivos que se sirven tal cual a los visitantes: ninguna mención al
    # contador, ni siquiera en comentarios (un copy-paste futuro podría
    # reactivarlo sin que nadie note el origen).
    SERVED_SURFACE = (
        ROOT_DIR / "app.js",
        ROOT_DIR / "playground.js",
        ROOT_DIR / "index.html",
    )

    # Orígenes reales del servicio retirado: el loader y el endpoint de conteo.
    # Se buscan con contexto de URL para no colisionar con la nota histórica
    # de privacy.html ni con los selectores negativos del propio check.
    COUNTER_ORIGINS = (
        "chile-hub.goatcounter.com",
        "gc.zgo.at",
    )

    def test_no_counter_in_served_files(self):
        offenders = []
        for path in self.SERVED_SURFACE:
            content = path.read_text(encoding="utf-8").lower()
            for marker in ("goatcounter", "zgo.at"):
                if marker in content:
                    offenders.append(f"{path.name}: {marker}")
        self.assertEqual(
            offenders,
            [],
            "Contador de terceros en archivos servidos (ADR-020): la landing "
            "no debe referenciarlo ni en código ni en comentarios.\n" + "\n".join(offenders),
        )

    def test_csp_mirror_has_no_counter_origins(self):
        """El espejo CSP de verify_landing.py no debe autorizar los orígenes
        del contador: si vuelven al espejo, la regla de Cloudflare los
        permitiría aunque nada los cargue hoy."""
        content = (ROOT_DIR / "scripts" / "verify_landing.py").read_text(encoding="utf-8")
        offenders = [o for o in self.COUNTER_ORIGINS if o in content]
        self.assertEqual(
            offenders,
            [],
            "El espejo CSP autoriza orígenes del contador retirado (ADR-020): "
            + ", ".join(offenders),
        )

    def test_privacy_page_makes_no_active_counter_claim(self):
        """privacy.html puede nombrar el incidente en pasado (nota 2026-09-21),
        pero no debe afirmar un servicio activo ni enlazar su sitio/dashboard."""
        content = (ROOT_DIR / "privacy.html").read_text(encoding="utf-8").lower()
        offenders = []
        for marker in ("goatcounter.com", "dashboard de estadísticas es accesible"):
            if marker in content:
                offenders.append(marker)
        self.assertEqual(
            offenders,
            [],
            "privacy.html afirma un contador activo (ADR-020): " + ", ".join(offenders),
        )


class HfDatasetCardGuardrailTests(unittest.TestCase):
    """Plan 101: la card de HF debe conservar los placeholders que sustituye
    `scripts/publish_hf_dataset.py`, y el acceso `hf://` debe estar documentado.

    Regresión a evitar: alguien "limpia" los placeholders al editar la card y
    el README del mirror queda con el conteo/tabla/configs congelados; o el
    único camino cero-instalación (DuckDB `hf://`) desaparece de la docs.
    """

    def test_card_template_keeps_placeholders(self):
        content = (DOCS_DIR / "hf" / "dataset-card.md").read_text(encoding="utf-8")
        for marker in ("{{DATASET_COUNT}}", "{{DATASET_TABLE}}", "{{DATASET_CONFIGS}}"):
            self.assertIn(marker, content, f"la card perdió {marker}")
        self.assertNotIn("data_files=", content, "el ejemplo debe usar el config name")

    def test_card_license_name_matches_hf_pattern(self):
        """HF rechaza el upload si `license_name` no cumple /^[a-z0-9-.]+$/.

        Regresión real (2026-09-25): el primer publish manual con `configs:`
        falló en `upload_folder` con "Invalid metadata in README.md" porque
        `license_name` decía "Licencias por capa (ver DATA_LICENSES.md)".
        Se valida el README **generado** (el que sube a HF), no la plantilla:
        la plantilla tiene el placeholder `{{DATASET_CONFIGS}}`, que no es YAML
        válido por sí solo.
        """
        import tempfile

        import polars as pl
        import yaml

        from scripts.publish_hf_dataset import build_staging_dir

        with tempfile.TemporaryDirectory() as tmpdir:
            parquet = Path(tmpdir) / "comunas.parquet"
            pl.DataFrame({"codigo_comuna": ["01101"]}).write_parquet(parquet)
            dest = Path(tmpdir) / "staging"
            build_staging_dir(dest, [("comunas", parquet)], [])

            readme = (dest / "README.md").read_text(encoding="utf-8")
            metadata = yaml.safe_load(readme.split("---", 2)[1])
            license_name = metadata.get("license_name")
            self.assertIsNotNone(license_name)
            self.assertRegex(license_name, r"^[a-z0-9-.]+$")

    def test_http_access_documents_hf_url(self):
        content = (DOCS_DIR / "http-access.md").read_text(encoding="utf-8")
        self.assertIn("hf://datasets/cortega26/chile-hub", content)
        self.assertIn('load_dataset("cortega26/chile-hub", "comunas"', content)


class DistributionSeoGuardrailTests(unittest.TestCase):
    """Plan 102: descubrimiento del sitio (sitemap index, JSON-LD, llms.txt).

    Regresión a evitar: que el sitemap raíz vuelva a ser una sola URL, que el
    deploy deje de inyectar el schema.org de datasets, o que desaparezca el
    `llms.txt` que guía a los agentes.
    """

    def test_sitemap_is_an_index_with_all_children(self):
        content = (ROOT_DIR / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("<sitemapindex", content)
        for child in ("sitemap-pages.xml", "reference/sitemap.xml", "comunas/sitemap.xml"):
            self.assertIn(child, content, f"el índice no declara {child}")

    def test_pages_deploy_injects_dataset_json_ld(self):
        content = (ROOT_DIR / ".github" / "workflows" / "pages-deploy.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("inject_dataset_json_ld.py", content)

    def test_robots_declares_an_existing_sitemap(self):
        robots = (ROOT_DIR / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Sitemap:", robots)
        self.assertTrue((ROOT_DIR / "sitemap.xml").is_file())

    def test_llms_txt_lists_catalog_and_mirror(self):
        content = (ROOT_DIR / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("data.json", content)
        self.assertIn("huggingface.co/datasets/cortega26/chile-hub", content)

    def test_pages_deploy_builds_comuna_pages(self):
        """Plan 105: el deploy debe generar las páginas por comuna antes de subir."""
        content = (ROOT_DIR / ".github" / "workflows" / "pages-deploy.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("build_comuna_pages.py", content)
        self.assertIn("--out-dir comunas", content)

    def test_comunas_dir_is_gitignored(self):
        content = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/comunas/", content)


class CitationFileGuardrailTests(unittest.TestCase):
    """Plan 103: citación canónica (CITATION.cff + docs + ruta DOI Zenodo).

    Regresión a evitar: que desaparezca el botón "Cite this repository" por
    perder el archivo o sus claves mínimas, y que `version:` se agregue a
    CITATION.cff (derivaría con cada release de PSR — la versión vive sólo en
    pyproject.toml, AGENTS.md §7).
    """

    def test_citation_cff_has_required_keys_and_no_version(self):
        import yaml

        content = (ROOT_DIR / "CITATION.cff").read_text(encoding="utf-8")
        data = yaml.safe_load(content)
        self.assertEqual(data["cff-version"], "1.2.0")
        self.assertEqual(data["type"], "software")
        self.assertTrue(data.get("authors"))
        self.assertIn("repository-code", data)
        self.assertIn("license", data)
        self.assertNotIn("version", data, "CITATION.cff no debe declarar version (drift con PSR)")

    def test_citation_page_is_in_mkdocs_nav(self):
        nav = MKDOCS_CONFIG.read_text(encoding="utf-8")
        self.assertIn("citation.md", nav)
        self.assertTrue((DOCS_DIR / "citation.md").is_file())

    def test_datasets_index_is_in_mkdocs_nav(self):
        nav = MKDOCS_CONFIG.read_text(encoding="utf-8")
        self.assertIn("datasets/README.md", nav)
        self.assertTrue((DOCS_DIR / "datasets" / "README.md").is_file())

    def test_notebooks_readme_has_colab_badges(self):
        content = (ROOT_DIR / "examples" / "notebooks" / "README.md").read_text(encoding="utf-8")
        # Un enlace "Open in Colab" por notebook (el badge SVG también contiene
        # el dominio, por eso se cuenta el path al repo, no el dominio).
        self.assertEqual(
            content.count("colab.research.google.com/github/cortega26/chile-hub/blob/main"),
            4,
        )

    def test_notebooks_are_committed_with_outputs(self):
        """Los notebooks se commitean ejecutados (GitHub/Colab muestran resultados).

        Regresión a evitar: el bug original donde los 4 notebooks viajaban con
        0 outputs y la portada del repo no mostraba ni una tabla ni un gráfico.
        Se refrescan con `make notebooks` (scripts/refresh_notebooks.py).
        """
        notebook_paths = sorted((ROOT_DIR / "examples" / "notebooks").glob("*.ipynb"))
        self.assertEqual(len(notebook_paths), 4)
        for path in notebook_paths:
            with self.subTest(notebook=path.name):
                notebook = json.loads(path.read_text(encoding="utf-8"))
                code_cells = [c for c in notebook["cells"] if c["cell_type"] == "code"]
                cells_with_output = [c for c in code_cells if c.get("outputs")]
                self.assertTrue(cells_with_output, f"{path.name} no tiene celdas con output")
                for cell in code_cells:
                    for output in cell.get("outputs", []):
                        self.assertNotEqual(
                            output.get("output_type"),
                            "error",
                            f"{path.name} contiene un output de error",
                        )
                sources = "\n".join("".join(c["source"]) for c in code_cells)
                self.assertIn(
                    "%pip install -q chile-hub",
                    sources,
                    f"{path.name} perdió la celda de instalación para Colab",
                )

    def test_notebook_charts_are_committed(self):
        """Las recetas territoriales incluyen un gráfico como prueba visual."""
        for name in ("01_comunas_censo.ipynb", "04_perfil_territorial_pobreza.ipynb"):
            with self.subTest(notebook=name):
                notebook = json.loads(
                    (ROOT_DIR / "examples" / "notebooks" / name).read_text(encoding="utf-8")
                )
                has_png = any(
                    "image/png" in (output.get("data") or {})
                    for cell in notebook["cells"]
                    for output in cell.get("outputs", [])
                )
                self.assertTrue(has_png, f"{name} no tiene gráfico (image/png)")


class McpPackagingGuardrailTests(unittest.TestCase):
    """Plan 104: el servidor MCP debe quedar opcional y no romper el import base.

    Regresión a evitar: mover el import de `mcp` al nivel de módulo (rompería
    `import chile_hub` para todo el que no instaló el extra) o perder el
    console script que usan los clientes MCP.
    """

    def test_pyproject_declares_optional_mcp_extra_and_script(self):
        content = (ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("mcp = [", content)
        self.assertIn('chile-hub-mcp = "chile_hub.mcp_server:main"', content)

    def test_server_imports_mcp_lazily(self):
        content = (ROOT_DIR / "src" / "chile_hub" / "mcp_server.py").read_text(encoding="utf-8")
        before_build = content.split("def build_server", 1)[0]
        self.assertNotIn(
            "from mcp.server.mcpserver import MCPServer",
            before_build,
            "el import de mcp debe vivir dentro de build_server",
        )
        self.assertIn("from mcp.server.mcpserver import MCPServer", content)
        self.assertIn("chile-hub[mcp]", content)

    def test_docs_mcp_page_is_in_nav(self):
        nav = MKDOCS_CONFIG.read_text(encoding="utf-8")
        self.assertIn("mcp.md", nav)
        self.assertTrue((DOCS_DIR / "mcp.md").is_file())


class HfMirrorDispatchGuardrailTests(unittest.TestCase):
    """Plan 101: canal manual de resincronización del mirror de HF.

    Contexto real: el job `hf-publish` de `pypi-release.yml` sólo corre con un
    release NUEVO + artefacto publication-grade. Tras el release 1.37.0 el
    mirror quedó en 18 parquet sin `configs:` porque no había release
    pendiente; este dispatch lo resincroniza. Regresiones a evitar: que el
    workflow pierda el secret, que use otro script (dos fuentes de verdad de
    qué es publicable) o que commitee al repo.
    """

    HF_DISPATCH_WORKFLOW = ROOT_DIR / ".github" / "workflows" / "hf-publish.yml"

    def test_dispatch_workflow_uses_the_shared_secret_and_script(self):
        content = self.HF_DISPATCH_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", content)
        self.assertIn("secrets.HF_TOKEN", content)
        self.assertIn("scripts/publish_hf_dataset.py", content)
        self.assertIn("--repo-id cortega26/chile-hub", content)

    def test_dispatch_workflow_is_read_only_and_never_commits(self):
        content = self.HF_DISPATCH_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("contents: read", content)
        self.assertNotIn("git commit", content)
        self.assertNotIn("git push", content)


class PermisosSnapshotGuardrailTests(unittest.TestCase):
    """permisos_edificacion desde CI: snapshot versionado + modo monthly.

    Contexto real (2026-09-25): los runners de GitHub no pueden descargar
    catalogo.minvu.cl (bloqueo por IP, todos los transportes TLS fallan), el
    extractor caía a fallback de 2 filas y el README diario quedaba en drift.
    La fuente sigue accesible desde la máquina del mantenedor; el snapshot se
    versiona en `data/raw/` y el extractor lo reutiliza con `source_mode:
    monthly` (lane no-fallback, como finanzas_municipales).
    """

    def test_daily_extract_runs_permisos_even_on_cache_hit(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        cache_hit_block = content.split("Cache de staging encontrado")[1].split("else")[0]
        self.assertIn(
            "permisos_edificacion_extractor.py",
            cache_hit_block,
            "la rama de cache-hit debe ejecutar permisos_edificacion siempre",
        )

    def test_daily_extract_has_versioned_snapshot_sanity_check(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Sanity-check versioned MINVU snapshot", content)
        self.assertIn("minvu_permisos_edificacion_anual_", content)

    def test_versioned_snapshot_exists_and_fits_large_file_limit(self):
        snapshots = sorted(
            (ROOT_DIR / "data" / "raw").glob("minvu_permisos_edificacion_anual_*.xlsx")
        )
        self.assertTrue(snapshots, "falta el snapshot versionado de MINVU CEDOC")
        # check-added-large-files usa --maxkb=500 (500*1024 bytes).
        self.assertLess(snapshots[-1].stat().st_size, 500 * 1024)


class HttpAccessDocsGuardrailTests(unittest.TestCase):
    """El ejemplo Python de acceso HTTP no debe volver al patrón roto.

    Regresión real (2026-09-25): `pl.read_parquet("https://…")` falla contra
    GitHub Pages con "Content-Length Header missing from response"; el ejemplo
    documentado y el snippet del playground usaban justamente eso.
    """

    def test_http_access_python_example_downloads_with_requests(self):
        content = (DOCS_DIR / "http-access.md").read_text(encoding="utf-8")
        self.assertNotIn('pl.read_parquet("https://', content)
        self.assertIn("io.BytesIO(requests.get(url", content)

    def test_landing_python_snippet_downloads_with_requests(self):
        content = (ROOT_DIR / "index.html").read_text(encoding="utf-8")
        # Los dos ejemplos remotos (playground y tarjeta quickstart) deben
        # descargar con requests; ninguno puede pasar la URL directo a polars.
        self.assertGreaterEqual(content.count("io.BytesIO(requests.get(url"), 2)
        self.assertNotIn("pl.read_parquet(url)", content)
        self.assertNotRegex(content, r'pl\.read_parquet\(\s*<span class="string">"https://')


class PlanLinkGuardrailTests(unittest.TestCase):
    """Todo enlace a un plan desde docs/ debe resolver a un archivo real.

    Regresión real (2026-09-29): cinco documentos citaban `plans/NNN-…md`
    después de que los planes 008/011/021/022/023 se archivaran en
    `plans/archive/`, dejando 404s en el sitio MkDocs. Se acepta `plans/` o
    `plans/archive/` para no fallar por planes aún activos.
    """

    PLAN_LINK_PATTERN = re.compile(r"plans/(\d{3}-[a-z0-9-]+\.md)")

    def test_plan_links_resolve_to_plans_or_archive(self):
        files = [*sorted(DOCS_DIR.rglob("*.md")), ROOT_DIR / "plans" / "README.md"]
        broken = []
        for path in files:
            content = path.read_text(encoding="utf-8")
            for match in self.PLAN_LINK_PATTERN.finditer(content):
                name = match.group(1)
                in_plans = (ROOT_DIR / "plans" / name).is_file()
                in_archive = (ROOT_DIR / "plans" / "archive" / name).is_file()
                if not in_plans and not in_archive:
                    broken.append(f"{path.relative_to(ROOT_DIR)} → plans/{name}")
        self.assertEqual(
            broken,
            [],
            "Enlaces a planes inexistentes (deben apuntar a plans/ o plans/archive/): "
            + ", ".join(broken),
        )


class ReleaseArtifactLayoutGuardrailTests(unittest.TestCase):
    """El artifact de pipeline anida `data/normalized/` (PR #77).

    Regresión real (2026-09-25): `is_publication_grade` buscaba la provenance
    en la raíz del artifact y `try_download` copiaba `$dir/.`; con el layout
    anidado, ningún release validaba el artifact publication-grade
    (`ready=false` siempre) y `hf-publish` descargaba a
    `data/normalized/data/normalized/`. Resultado: releases sin datos adjuntos
    y mirror HF nunca actualizado por CI.
    """

    def test_release_accepts_nested_provenance(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('"$dir/data/normalized/pipeline_artifact_provenance.json"', content)

    def test_release_adopts_nested_normalized(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('cp -a "$staging_dir/data/normalized/." data/normalized/', content)

    def test_hf_publish_adopts_nested_normalized(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('cp -a "$staging/data/normalized/." data/normalized/', content)

    def test_each_software_release_keeps_a_verified_compatibility_bundle(self):
        """Los releases de software deben existir y servir bundle aunque no
        haya datos nuevos; el marcador Latest queda reservado al SemVer.

        Incidente: PyPI publicaba SemVer sin crear el GitHub Release cuando no
        había artifact publication-grade (run #712, 2026-12-01), así que
        PyPI mostraba 1.57.6 mientras GitHub Releases seguía en v1.57.0.
        """
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        prepare_bundle = content.split(
            "- name: Prepare compatible data bundle for software release", 1
        )[1].split("- name: Create software GitHub Release", 1)[0]
        software_release = content.split("- name: Create software GitHub Release", 1)[1].split(
            "\n  hf-publish:", 1
        )[0]

        self.assertIn("gh release download", prepare_bundle)
        self.assertIn('sort_by(.published_at // "")', prepare_bundle)
        self.assertIn('sha256sum "$assets_dir/chile-hub-publishable-bundle.zip"', prepare_bundle)
        self.assertIn('"$actual_sha256" == "$expected_sha256"', prepare_bundle)
        self.assertIn(".prerelease == false", prepare_bundle)
        self.assertLess(
            content.index("- name: Prepare compatible data bundle for software release"),
            content.index("- name: Publish package to PyPI"),
        )
        self.assertIn("if: steps.semantic-release.outputs.released == 'true'", software_release)
        self.assertIn(
            'gh release create "$tag" --notes "Release $tag" --verify-tag --latest',
            software_release,
        )
        self.assertIn('gh release upload "$tag" "${release_assets[@]}" --clobber', software_release)
        self.assertNotIn("ready == 'true'", software_release)

    def test_data_snapshot_release_requires_a_fresh_publication_grade_run(self):
        """Solo un artefacto vivo del run actual puede avanzar el canal data-*.

        El fallback a un run publication-grade anterior sigue sirviendo para
        compatibilidad del bundle, pero no puede duplicar ni adelantar latest.
        """
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        snapshot_step = content.split("- name: Publish immutable data snapshot release", 1)[
            1
        ].split("- name: Python semantic release", 1)[0]

        self.assertIn("steps.pipeline-assets.outputs.ready == 'true'", snapshot_step)
        self.assertIn("steps.pipeline-assets.outputs.assets_run_id == ''", snapshot_step)
        self.assertIn("github.event.workflow_run.event == 'schedule'", snapshot_step)
        self.assertIn("github.event.workflow_run.event == 'workflow_dispatch'", snapshot_step)
        self.assertIn("prepare_data_snapshot.py", snapshot_step)
        self.assertIn('-f "make_latest=false"', snapshot_step)
        self.assertIn('gh release upload "$snapshot_tag"', snapshot_step)

    def test_installation_docs_keep_software_and_data_pins_independent(self):
        """La guía no debe derivar el tag de datos del SemVer de PyPI."""
        installation = (ROOT_DIR / "docs" / "installation.md").read_text(encoding="utf-8")
        sync_source = (ROOT_DIR / "src" / "builders" / "doc_sync.py").read_text(encoding="utf-8")

        self.assertIn("pip install chile-hub==", installation)
        self.assertIn("chile-hub cache update --data-version latest", installation)
        self.assertIn("tag `data-*` exacto", installation)
        self.assertIn('"chile-hub cache update --data-version latest\\n"', sync_source)
        self.assertNotIn('f"chile-hub cache update --data-version v{version}', sync_source)

    def test_publish_restamps_adopted_artifact_version(self):
        """Race release↔publish (2026-09-25): el artifact puede ser anterior al
        release y el publish pisaba el cache-buster/pin con la versión vieja.
        El publish debe re-estampar la versión de main antes de commitear."""
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        publish_block = content.split("Commit refreshed artifacts")[1].split("git commit")[0]
        self.assertIn("sync_release_artifact_version.py", publish_block)
        self.assertIn("sync_docs.py --version-only", publish_block)


class WorkflowRunTrustGuardrailTests(unittest.TestCase):
    """Riesgo: PyPI Release y Pages Deploy se disparan con `workflow_run` de
    Pipeline Check filtrando solo por nombre de branch (`branches: [main]`).

    Un run de un PR de fork tambien sube el artefacto (pipeline-check.yml no
    lo gatea por evento), el filtro `branches` evalua la branch head del run
    disparador (la del fork) y nada miraba `head_repository`: un artifact
    producido fuera del repo podia entrar al release, al espejo HF y disparar
    un deploy del sitio. El gate de identidad exige repo + branch + evento y,
    en defensa en profundidad, revalida el run descargado via la API REST
    (`.head_repository`, que `gh run view --json` no expone) y exige ancestria
    real del SHA del artifact respecto de main, en vez de solo avisar.
    """

    def test_release_job_gates_on_repository_and_event(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("head_repository.full_name == github.repository", content)
        self.assertIn("head_branch == 'main'", content)
        self.assertIn("event != 'pull_request'", content)

    def test_pages_deploy_job_gates_on_repository_and_event(self):
        content = PAGES_DEPLOY_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("head_repository.full_name == github.repository", content)
        self.assertIn("head_branch == 'main'", content)
        self.assertIn("event != 'pull_request'", content)

    def test_release_revalidates_downloaded_run_via_rest_api(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("is_trusted_run", content)
        self.assertIn('gh api "repos/$GITHUB_REPOSITORY/actions/runs/$rid"', content)
        self.assertIn(".head_repository.full_name", content)
        self.assertIn('is_trusted_run "$candidate" || continue', content)

    def test_release_rejects_non_ancestor_artifact_sha(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("git merge-base --is-ancestor", content)


class BuildSyncedGateGuardrailTests(unittest.TestCase):
    """Plan 109: README.md ya no lleva datos del día, así que vuelve al gate duro.

    El plan 108 lo sacó del `exit 1` de "Check build-synced files" porque cada
    cambio legítimo de conteo abortaba el publish que lo habría commiteado
    (deadlock 2026-08-13 -> 2026-09-26). El plan 109 ataca la causa: la tabla de
    capas y los resúmenes de salud/calidad son estables y el publish no commitea
    README.md. Estos guardrails fijan que la deriva de README vuelva a ser un
    error, que index/app sigan fallando ruidoso y que el publish no lo agregue.
    """

    def _gate_step(self) -> str:
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        start = content.index("- name: Check build-synced files")
        end = content.index("- name:", start + 1)
        return content[start:end]

    def test_readme_diff_fails_loud_again(self):
        step = self._gate_step()
        self.assertIn("git diff --quiet -- README.md index.html app.js", step)
        self.assertIn("::error::", step)
        self.assertIn("exit 1", step)
        self.assertNotIn("::notice::", step)

    def test_publish_no_longer_commits_readme(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("git add --all data/normalized/ index.html app.js", content)
        self.assertNotIn("git add --all data/normalized/ index.html app.js README.md", content)

    def test_record_drop_override_is_wired_and_not_interpolated(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("allow_record_drop:", content)
        self.assertIn('--allow-record-drop "$ALLOW_RECORD_DROP"', content)
        self.assertNotIn('--allow-record-drop "${{', content)
        self.assertIn('"allow_record_drop": os.environ.get("ALLOW_RECORD_DROP", "")', content)

    def test_free_text_dispatch_inputs_are_never_interpolated_in_scripts(self):
        """Los inputs de texto libre del dispatch solo pueden aparecer como
        valor de una variable `env:`, nunca dentro de un `run:` (inyección de
        shell o de código Python en el heredoc de provenance)."""
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        for name in ("allow_stale_backfills", "allow_record_drop"):
            for line in content.splitlines():
                if "${{ inputs." + name + " }}" in line:
                    self.assertRegex(line.strip(), r"^[A-Z_]+: \$\{\{ inputs\." + name)

    def test_release_replays_record_drop_override(self):
        content = PYPI_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('p.get("allow_record_drop", "")', content)
        self.assertIn('--allow-record-drop "$record_drop"', content)


class ScheduleFailureAlertGuardrailTests(unittest.TestCase):
    """Plan 109: una falla del schedule debe avisar a alguien.

    El schedule falló seis semanas seguidas (2026-08-13 -> 2026-09-26) sin que
    nadie lo notara. El job `notify-schedule-failure` abre/actualiza un issue
    fijo ("Schedule diario roto", label `ci-schedule`) con el link al run y las
    anotaciones de error, y el publish exitoso lo cierra. Regresiones a evitar:
    que la alerta corra fuera de la vía schedule, que el permiso de issues se
    amplíe al workflow completo, o que el issue pierda su título/label fijos.
    """

    def _notify_job(self) -> str:
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        return content[content.index("\n  notify-schedule-failure:") :]

    def _publish_job(self) -> str:
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        return content[
            content.index("\n  publish:") : content.index("\n  notify-schedule-failure:")
        ]

    def test_workflow_yaml_parses_with_the_new_job(self):
        import yaml

        data = yaml.safe_load(PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8"))
        job = data["jobs"]["notify-schedule-failure"]
        self.assertEqual(job["if"], "failure() && github.event_name == 'schedule'")
        self.assertEqual(job["needs"], ["build-and-test", "publish"])
        self.assertEqual(job["permissions"], {"checks": "read", "issues": "write"})

    def test_notify_job_only_runs_on_schedule_failure(self):
        job = self._notify_job()
        self.assertIn("if: failure() && github.event_name == 'schedule'", job)
        self.assertIn("needs: [build-and-test, publish]", job)
        self.assertIn("timeout-minutes: 10", job)

    def test_issue_permission_is_job_scoped_not_workflow_wide(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        workflow_permissions = content.split("permissions:", 1)[1].split("env:", 1)[0]
        self.assertEqual(workflow_permissions.strip(), "contents: read")
        # Solo los dos jobs que tocan issues (notify abre/actualiza, publish
        # cierra) declaran el scope; el resto del workflow queda read-only.
        self.assertEqual(content.count("issues: write"), 2)
        self.assertIn("issues: write", self._notify_job())
        self.assertIn("issues: write", self._publish_job())

    def test_tracking_issue_has_fixed_title_and_label(self):
        job = self._notify_job()
        self.assertIn('gh issue create --title "Schedule diario roto" --label ci-schedule', job)
        self.assertIn('gh issue comment "$issue" --body "$body"', job)
        self.assertIn("gh issue list --label ci-schedule --state open", job)

    def test_issue_body_includes_run_link_and_annotations(self):
        job = self._notify_job()
        self.assertIn("actions/runs/${GITHUB_RUN_ID}", job)
        self.assertIn("$run_url", job)
        self.assertIn("/check-runs/${job_id}/annotations", job)
        self.assertIn('annotation_level == "failure"', job)
        self.assertIn('select(.conclusion == "failure")', job)

    def test_publish_success_closes_the_issue(self):
        job = self._publish_job()
        self.assertIn('gh issue close "$number"', job)
        self.assertIn("--label ci-schedule --state open", job)


class PipelineFreshnessSloTests(unittest.TestCase):
    """Plan 109: SLO de frescura de 48 h en `make doctor`.

    Un schedule roto seis semanas (2026-08-13 -> 2026-09-26) no se notó; el
    issue de `notify-schedule-failure` tapa el caso CI y este chequeo local
    avisa cuando el `pipeline_metadata.json` publicado está viejo. Es un aviso
    (exit 0), no un gate: un clon sin build no debe romper `make doctor`.
    """

    def _run(self, path, now=None):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check_pipeline_freshness.check(path=path, now=now)
        return code, buffer.getvalue()

    def test_doctor_runs_the_freshness_check(self):
        body = _extract_make_target(MAKEFILE.read_text(encoding="utf-8"), "doctor")
        self.assertIn("scripts/check_pipeline_freshness.py", body)

    def test_stale_metadata_warns_without_failing(self):
        now = datetime.datetime(2026, 9, 29, 12, 0, tzinfo=datetime.UTC)
        generated = (now - datetime.timedelta(hours=72)).isoformat()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "pipeline_metadata.json"
            path.write_text(json.dumps({"generated_at_utc": generated}), encoding="utf-8")
            code, output = self._run(path, now=now)
        self.assertEqual(code, 0)
        self.assertIn("WARNING", output)
        self.assertIn("72.0 h", output)
        self.assertIn("Schedule diario roto", output)

    def test_fresh_metadata_passes(self):
        now = datetime.datetime(2026, 9, 29, 12, 0, tzinfo=datetime.UTC)
        generated = (now - datetime.timedelta(hours=1)).isoformat()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "pipeline_metadata.json"
            path.write_text(json.dumps({"generated_at_utc": generated}), encoding="utf-8")
            code, output = self._run(path, now=now)
        self.assertEqual(code, 0)
        self.assertIn("Frescura: OK", output)
        self.assertNotIn("WARNING", output)

    def test_missing_or_malformed_metadata_warns_without_failing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "pipeline_metadata.json"
            code, output = self._run(missing)
            self.assertEqual(code, 0)
            self.assertIn("WARNING", output)

            malformed = Path(tmpdir) / "malformed.json"
            malformed.write_text("{no json", encoding="utf-8")
            code, output = self._run(malformed)
            self.assertEqual(code, 0)
            self.assertIn("WARNING", output)


class LighthouseGuardrailTests(unittest.TestCase):
    """Plan Fase 4: Lighthouse en CI con umbrales (a11y/SEO/best practices 100).

    Regresión a evitar: que el paso desaparezca, que se despine la versión de
    Lighthouse (resultados no comparables), que no se resuelva el Chromium de
    Playwright (`make bootstrap` no instala Chrome del sistema: Lighthouse no
    encontraría navegador en un entorno limpio), o que el chequeo de umbrales
    deje de ejecutarse después del audit. CI y `make lighthouse` comparten
    `scripts/run_lighthouse.sh`.

    Plan 121: `performance` se mide y se sube como artefacto, pero SIN umbral
    bloqueante — la varianza de un runner compartido haría ruidoso el gate.
    """

    RUN_LIGHTHOUSE = ROOT_DIR / "scripts" / "run_lighthouse.sh"

    def test_workflow_delegates_to_the_shared_script(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("run: bash scripts/run_lighthouse.sh", content)

    def test_script_pins_lighthouse_resolves_chrome_and_checks_thresholds(self):
        self.assertTrue(self.RUN_LIGHTHOUSE.is_file())
        content = self.RUN_LIGHTHOUSE.read_text(encoding="utf-8")
        self.assertIn("lighthouse@12.8.2", content)
        self.assertIn("--only-categories=accessibility,seo,best-practices,performance", content)
        self.assertIn("CHROME_PATH", content)
        self.assertIn("ms-playwright/chromium-*/chrome-linux/chrome", content)
        self.assertIn("check_lighthouse.py", content)

    def test_workflow_uploads_lighthouse_report_always(self):
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        start = content.index("- name: Upload Lighthouse report")
        end = content.index("- name:", start + 1)
        step = content[start:end]
        # `if: always()`: el reporte interesa justo cuando el audit falla.
        self.assertIn("if: always()", step)
        # Pin completo (40 hex) sin exigir una versión exacta: cada bump de
        # Dependabot rompía este guardrail (p. ej. PR #163, v7.0.1 → v7.0.2).
        # El invariante de pin repo-wide lo posee
        # `test_pipeline_check_workflow_pins_third_party_actions` (test_chile_hub.py).
        self.assertRegex(step, r"actions/upload-artifact@[0-9a-f]{40}\b")
        self.assertIn("name: lighthouse-report", step)
        self.assertIn("path: /tmp/chile-hub-lighthouse.json", step)

    def test_makefile_exposes_lighthouse_target_with_shared_script(self):
        content = MAKEFILE.read_text(encoding="utf-8")
        self.assertIn("\nlighthouse:", content)
        self.assertIn("bash scripts/run_lighthouse.sh", content)
        self.assertIn("make lighthouse", content)


class DatasetContributionGuideGuardrailTests(unittest.TestCase):
    """La puerta pública para aportar o pedir datasets debe existir y estar conectada.

    Contexto: los leads llegan desde LinkedIn con fuentes y licencias por aclarar.
    La guía convierte los criterios en una lectura de 2 minutos y separa dos
    intenciones: **solicitar** (señal de demanda) y **aportar** (oferta de fuente o
    trabajo). Regresión a evitar: perder el link en el nav, dejar una de las dos
    plantillas sin enlace cruzado, o que los formularios vuelvan al inglés.
    `dataset_request.yml` conserva su nombre porque es la señal de demanda que mide
    `docs/adoption-review.md`.
    """

    TEMPLATES = ROOT_DIR / ".github" / "ISSUE_TEMPLATE"
    GUIDE_PATH = DOCS_DIR / "contribuir-datasets.md"

    def test_guide_is_in_mkdocs_nav_and_links_both_forms_and_criteria(self):
        nav = MKDOCS_CONFIG.read_text(encoding="utf-8")
        self.assertIn("contribuir-datasets.md", nav)
        guide = self.GUIDE_PATH.read_text(encoding="utf-8")
        self.assertIn("template=dataset_request.yml", guide)
        self.assertIn("template=dataset_contribution.yml", guide)
        self.assertIn("dataset-inclusion-criteria.md", guide)
        index = (DOCS_DIR / "index.md").read_text(encoding="utf-8")
        self.assertIn("contribuir-datasets.md", index)

    def test_request_template_is_spanish_and_points_to_contribution(self):
        template = (self.TEMPLATES / "dataset_request.yml").read_text(encoding="utf-8")
        self.assertIn("name: Solicitar un dataset", template)
        self.assertIn("template=dataset_contribution.yml", template)
        self.assertIn("reference/contribuir-datasets/", template)

    def test_contribution_template_is_spanish_and_links_guide_and_contributing(self):
        template = (self.TEMPLATES / "dataset_contribution.yml").read_text(encoding="utf-8")
        self.assertIn("name: Aportar un dataset", template)
        self.assertIn("reference/contribuir-datasets/", template)
        self.assertIn("CONTRIBUTING.md", template)

    def test_issue_template_chooser_links_the_guide(self):
        config = (self.TEMPLATES / "config.yml").read_text(encoding="utf-8")
        self.assertIn("reference/contribuir-datasets/", config)


class CheckLighthouseScriptTests(unittest.TestCase):
    """El chequeo de umbrales es stdlib puro: se testea con reportes sintéticos.

    Plan 121: `performance` se imprime siempre como observación; solo falla si
    se pasa `--min-performance` y queda bajo el umbral.
    """

    def _report(self, accessibility, seo, best_practices, performance=100):
        def category(score):
            return {"score": score / 100, "auditRefs": []}

        categories = {
            "accessibility": category(accessibility),
            "seo": category(seo),
            "best-practices": category(best_practices),
        }
        if performance is not None:
            categories["performance"] = category(performance)
        return {"categories": categories, "audits": {}}

    def _run(self, report, *extra_args):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "lh.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            return check_lighthouse.main([str(path), *extra_args])

    def _run_capture(self, report, *extra_args):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = self._run(report, *extra_args)
        return code, buffer.getvalue()

    def test_all_thresholds_pass(self):
        self.assertEqual(self._run(self._report(100, 100, 100)), 0)

    def test_low_accessibility_fails(self):
        self.assertEqual(self._run(self._report(90, 100, 100)), 1)

    def test_missing_category_fails(self):
        self.assertEqual(self._run({"categories": {}, "audits": {}}), 1)

    def test_performance_is_reported_without_threshold(self):
        code, output = self._run_capture(self._report(100, 100, 100, performance=42))
        self.assertEqual(code, 0)
        self.assertIn("lighthouse performance: 42/100 (sin umbral", output)

    def test_min_performance_enforces_threshold(self):
        report = self._report(100, 100, 100, performance=42)
        self.assertEqual(self._run(report, "--min-performance", "90"), 1)
        self.assertEqual(self._run(report, "--min-performance", "40"), 0)

    def test_missing_performance_category_fails(self):
        self.assertEqual(self._run(self._report(100, 100, 100, performance=None)), 1)


class SourceUrlsWorkflowGuardrailTests(unittest.TestCase):
    """Regresión: source-urls.yml corría `uv run python scripts/check_source_urls.py`
    sin extras. El script importa src/extractors/http_utils (tenacity, extra
    `pipeline`), así que el monitor semanal de URLs muertas moría en el import
    sin revisar ninguna URL (fallos 2026-09-07/14/21).
    """

    def test_source_url_check_installs_pipeline_extra(self):
        content = (ROOT_DIR / ".github" / "workflows" / "source-urls.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("uv run --extra pipeline python scripts/check_source_urls.py", content)

    def test_check_script_still_depends_on_pipeline_extra_module(self):
        script = (ROOT_DIR / "scripts" / "check_source_urls.py").read_text(encoding="utf-8")
        pyproject = (ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8")
        pipeline_extra = pyproject.split("pipeline = [", 1)[1].split("]", 1)[0]
        self.assertIn("http_utils", script)
        self.assertIn("tenacity", pipeline_extra)


class SourceUrlsCheckerTests(unittest.TestCase):
    """Caracteriza la clasificación del liveness checker de fuentes.

    El protocolo §6 ("fuente permanentemente caída") depende de que el
    workflow semanal falle con DEAD y no con WARN; si la clasificación o los
    códigos de salida de main() se rompen, las fuentes muertas dejan de
    avisar (solo había guardrails de texto).
    """

    @staticmethod
    def _response(status_code: int):
        response = MagicMock()
        response.status_code = status_code
        return response

    def test_source_urls_load_urls_keeps_unique_http_urls(self):
        registry = [
            {"official_url": "https://a.example"},
            {"official_url": "http://b.example"},
            {"official_url": "https://a.example"},
            {"official_url": "ftp://c.example"},
            {"official_url": "https://d.example "},
            {"official_url": ""},
            {"official_url": None},
            {},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            registry_path = Path(tmpdir) / "source_registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            with patch.object(check_source_urls, "SOURCE_REGISTRY_PATH", str(registry_path)):
                urls = check_source_urls.load_urls()
        self.assertEqual(urls, ["http://b.example", "https://a.example", "https://d.example"])

    def test_source_urls_check_url_classifies_status_codes(self):
        cases = {
            200: "OK",
            301: "OK",
            399: "OK",
            403: "WARN",
            404: "WARN",
            499: "WARN",
            500: "DEAD",
            503: "DEAD",
        }
        for status_code, expected in cases.items():
            with (
                self.subTest(status_code=status_code),
                patch.object(
                    check_source_urls,
                    "fetch_with_retry",
                    return_value=self._response(status_code),
                ),
            ):
                self.assertEqual(check_source_urls.check_url("https://x.example"), expected)

    def test_source_urls_check_url_network_error_is_dead(self):
        import requests

        with patch.object(
            check_source_urls,
            "fetch_with_retry",
            side_effect=requests.RequestException("timeout"),
        ):
            self.assertEqual(check_source_urls.check_url("https://x.example"), "DEAD")

    def _run_main(self, urls: list[str], statuses: list[str]) -> int:
        with (
            patch.object(check_source_urls, "load_urls", return_value=urls),
            patch.object(check_source_urls, "check_url", side_effect=statuses),
            patch.object(check_source_urls.time, "sleep"),
        ):
            return check_source_urls.main()

    def test_source_urls_main_without_urls_fails(self):
        self.assertEqual(self._run_main([], []), 1)

    def test_source_urls_main_with_dead_url_fails(self):
        self.assertEqual(self._run_main(["https://dead.example"], ["DEAD"]), 1)

    def test_source_urls_main_with_warn_only_passes(self):
        urls = ["https://ok.example", "https://warn.example"]
        self.assertEqual(self._run_main(urls, ["OK", "WARN"]), 0)


class TestSignalIntegrityGuardrailTests(unittest.TestCase):
    """Regresión doble (Plan 122): la señal de tests de CI mentía en dos frentes.

    1. `[tool.coverage.run] source = ["src", "scripts"]` declara `scripts/`,
       pero `Makefile` y `pipeline-check.yml` corrían `--cov=src`, y `--cov`
       REEMPLAZA el `source` de config: ~2.8k statements de `scripts/`
       (incluido `verify_pipeline.py`, 1 940 líneas y el gate diario de
       publicación) no se medían nunca — el badge de cobertura era vanidoso.
    2. El extra `mcp` no se sincronizaba en CI (`uv sync --extra pipeline
       --extra dev`), así que `build_server()` jamás se construía en el runner
       y el test MCP tomaba siempre la rama ImportError (rama muerta).

    Además, el pytest de CI corría serial aunque el Plan 080 ya verificó que
    `-n auto` baja la suite completa de ~66s a ~18s en `make test`.
    """

    def _step(self, name: str) -> str:
        """Cuerpo del step de `pipeline-check.yml` (steps a 6 espacios)."""
        content = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        start = content.index(f"- name: {name}")
        end = content.index("\n      - name:", start + 1)
        return content[start:end]

    def test_makefile_coverage_target_measures_scripts(self):
        body = _extract_make_target(MAKEFILE.read_text(encoding="utf-8"), "coverage")
        self.assertIn(
            "--cov=src --cov=scripts",
            body,
            "`make coverage` sin --cov=scripts deja scripts/ fuera del badge "
            "(el --cov explícito reemplaza el source de pyproject.toml).",
        )

    def test_ci_test_step_measures_scripts(self):
        step = self._step("Run unit and contract tests")
        self.assertIn("--cov=src --cov=scripts", step)

    def test_ci_test_step_uses_xdist(self):
        step = self._step("Run unit and contract tests")
        self.assertIn(
            "-n auto",
            step,
            "el pytest de CI debe correr con xdist (Plan 080): sin -n auto el "
            "feedback loop de PR es 3-4x más lento que `make test`.",
        )

    def test_coverage_report_enforces_a_regression_floor(self):
        with open(PYPROJECT_TOML, "rb") as handle:
            report_config = tomllib.load(handle)["tool"]["coverage"]["report"]
        self.assertGreaterEqual(
            report_config.get("fail_under", 0),
            80,
            "la cobertura combinada de src/ y scripts/ debe conservar un piso de 80%",
        )

    def test_ci_smokes_mcp_extra(self):
        step = self._step("MCP server smoke (extra [mcp])")
        self.assertIn("--extra mcp", step)
        self.assertIn("build_server", step)


class SyncDocsEntryPointBehaviorTests(unittest.TestCase):
    """Comprueba los dos modos CLI del shim de sincronización de documentación."""

    def test_version_only_syncs_only_version_dependent_blocks(self):
        import contextlib
        import io

        from scripts import sync_docs

        with (
            patch.object(sync_docs, "sync_readme_version_pin_example", return_value=True) as readme,
            patch.object(sync_docs, "sync_installation_pins", return_value=False) as install,
            patch("sys.argv", ["sync_docs.py", "--version-only"]),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            sync_docs.main()
        readme.assert_called_once_with(check_only=False)
        install.assert_called_once_with(check_only=False)

    def test_check_mode_fails_with_exact_changed_blocks(self):
        from scripts import sync_docs

        with (
            patch.object(sync_docs, "sync_readme_version_pin_example", return_value=True),
            patch.object(sync_docs, "sync_installation_pins", return_value=True),
            patch("sys.argv", ["sync_docs.py", "--version-only", "--check"]),
            self.assertRaisesRegex(
                SystemExit,
                "sync_readme_version_pin_example, sync_installation_pins",
            ),
        ):
            sync_docs.main()

    def test_full_sync_check_passes_when_all_blocks_are_current(self):
        import contextlib
        import io

        from scripts import sync_docs

        output = io.StringIO()
        with (
            patch.object(sync_docs, "sync_readme_layers_table", return_value=False) as layers,
            patch.object(sync_docs, "sync_all_docs", return_value=[]) as docs,
            patch("sys.argv", ["sync_docs.py", "--check"]),
            contextlib.redirect_stdout(output),
        ):
            sync_docs.main()
        layers.assert_called_once_with(check_only=True)
        docs.assert_called_once_with(check_only=True)
        self.assertIn("README.md y AGENTS.md al día", output.getvalue())

    def test_full_sync_reports_generated_changes(self):
        import contextlib
        import io

        from scripts import sync_docs

        output = io.StringIO()
        with (
            patch.object(sync_docs, "sync_readme_layers_table", return_value=True),
            patch.object(sync_docs, "sync_all_docs", return_value=["sync_readme_test_count"]),
            patch("sys.argv", ["sync_docs.py"]),
            contextlib.redirect_stdout(output),
        ):
            sync_docs.main()
        self.assertIn("sync_readme_layers_table, sync_readme_test_count", output.getvalue())


class LandingPublicationRegistryTests(unittest.TestCase):
    """Evita anuncios falsos de candidatas tras cambios del catálogo o bundle."""

    def test_counts_active_deprecated_and_stable_without_bundle(self):
        from src.builders.landing import publication_counts_from_registry

        sample = [
            {
                "dataset": "a",
                "publication_track": "stable_publishable",
                "maturity_status": "stable",
            },
            {"dataset": "b", "publication_track": "candidate", "maturity_status": "candidate"},
            {"dataset": "c", "publication_track": "candidate", "maturity_status": "deprecated"},
            {"dataset": "d", "publication_track": "candidate", "maturity_status": "under-review"},
        ]
        self.assertEqual(
            publication_counts_from_registry(sample),
            {"stable": 1, "active_candidate": 2, "deprecated_candidate": 1},
        )

    def test_rejects_duplicate_dataset_entries_in_public_status(self):
        from src.builders.landing import publication_counts_from_registry

        duplicate = [
            {"dataset": "a", "publication_track": "stable_publishable"},
            {"dataset": "a", "publication_track": "stable_publishable"},
        ]
        with self.assertRaisesRegex(ValueError, "duplicado"):
            publication_counts_from_registry(duplicate)

    def test_hero_generated_from_real_registry_and_gate_rejects_drift(self):
        from check_landing_sync import check_hero_publication_status

        from src.builders.landing import publication_counts_from_registry

        html = (ROOT_DIR / "index.html").read_text(encoding="utf-8")
        counts = publication_counts_from_registry()
        self.assertEqual(check_hero_publication_status(html), [])
        self.assertNotIn('id="investigacion"', html)
        self.assertNotIn("research-feature", html)
        self.assertNotIn("investigación DGAC verificada", html)
        self.assertIn('href="reference/"', html)
        outdated = html.replace(
            f"{counts['active_candidate']} candidatas activas",
            "99 candidatas activas",
            1,
        )
        self.assertNotEqual(check_hero_publication_status(outdated), [])

    def test_web_candidate_cards_use_fresh_registry_not_stale_bundle(self):
        script = LANDING_APP.read_text(encoding="utf-8")
        self.assertIn('dataUrl("data/source_registry.json")', script)
        self.assertIn("renderCandidateSection(sourceRegistry, catalogGrid)", script)
        self.assertIn('source.maturity_status !== "deprecated"', script)
        self.assertNotIn("renderCandidateSection(bundle, catalogGrid", script)


class DgacPublicationGateTests(unittest.TestCase):
    """La fuente es CKAN/CSV, pero el registro exige enums canónicos."""

    def test_registry_and_spec_use_known_access_and_fallback_policies(self):
        registry = json.loads((ROOT_DIR / "data/source_registry.json").read_text(encoding="utf-8"))
        spec = json.loads(
            (ROOT_DIR / "data/dataset_specs/precipitaciones_dgac.json").read_text(encoding="utf-8")
        )
        dgac = next(row for row in registry if row["dataset"] == "precipitaciones_dgac")
        for item in (dgac, spec["source"]):
            self.assertEqual(item["access_method"], "api")
            self.assertEqual(item["fallback_policy"], "none")
            self.assertTrue(item["live_ready"])
            self.assertTrue(item["publish_blocking"])
        self.assertEqual(dgac["publication_track"], "stable_publishable")


class CommittedSnapshotVerificationTests(unittest.TestCase):
    """Rechaza archivos alterados; nunca certifica un release por accidente."""

    def test_manifest_guard_rejects_bad_paths_duplicates_missing_and_stale_hashes(self):
        import hashlib

        from scripts import verify_committed_snapshot as snapshot

        def write_manifest(root, artifacts, artifact_count=None):
            path = root / snapshot.MANIFEST
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {
                        "artifact_count": len(artifacts)
                        if artifact_count is None
                        else artifact_count,
                        "artifacts": artifacts,
                    }
                ),
                encoding="utf-8",
            )

        invalid_manifests = [
            ("inconsistent count", [], 1, "artifact_count"),
            ("non-string path", [{"path": None}], None, "Ruta fuera"),
            ("outside normalized", [{"path": "data/staging/input.csv"}], None, "Ruta fuera"),
            ("parent traversal", [{"path": "data/normalized/../secret.json"}], None, "Ruta fuera"),
        ]
        for name, artifacts, count, message in invalid_manifests:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                write_manifest(root, artifacts, count)
                with self.assertRaisesRegex(ValueError, message):
                    snapshot.verify_manifest_artifacts(root)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "data/normalized").mkdir(parents=True)
            payload = b"published"
            (root / "data/normalized/item.json").write_bytes(payload)
            valid = {
                "path": "data/normalized/item.json",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
            duplicate = [dict(valid), dict(valid)]
            write_manifest(root, duplicate)
            with self.assertRaisesRegex(ValueError, "duplicado"):
                snapshot.verify_manifest_artifacts(root)

            for name, artifact, expected in (
                ("missing file", {"path": "data/normalized/missing.json"}, "Falta archivo"),
                ("empty file", {"path": "data/normalized/empty.json"}, "Falta archivo"),
                ("wrong size", {**valid, "size_bytes": 1}, "Tamaño de artefacto"),
                ("wrong hash", {**valid, "sha256": "0" * 64}, "SHA-256 de artefacto"),
            ):
                with self.subTest(case=name):
                    if name == "empty file":
                        (root / "data/normalized/empty.json").write_bytes(b"")
                    write_manifest(root, [artifact])
                    with self.assertRaisesRegex(ValueError, expected):
                        snapshot.verify_manifest_artifacts(root)

            cyclic = root / "data/normalized/hub_bundle.json"
            cyclic.write_text("{}", encoding="utf-8")
            write_manifest(root, [{"path": "data/normalized/hub_bundle.json"}])
            self.assertEqual(
                snapshot.verify_manifest_artifacts(root)["manifest_artifacts_verified"], 0
            )

    def test_snapshot_guard_rejects_dgac_provenance_and_coverage_failures(self):
        import hashlib

        from scripts import verify_committed_snapshot as snapshot

        def seed(root, updates=None):
            staging = root / "data/staging"
            normalized = root / "data/normalized"
            staging.mkdir(parents=True)
            normalized.mkdir(parents=True)
            csv_path = staging / snapshot.DGAC_CSV.name
            csv_path.write_bytes(b"official data")
            metadata = {
                "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
                "months": 143,
                "record_count": 120_000,
                "station_count": 20,
                "source_mode": "live",
            }
            metadata.update(updates or {})
            (staging / snapshot.DGAC_META.name).write_text(json.dumps(metadata), encoding="utf-8")
            (normalized / snapshot.MANIFEST.name).write_text(
                json.dumps({"artifact_count": 0, "artifacts": []}),
                encoding="utf-8",
            )
            (root / "data/source_registry.json").write_text("[]", encoding="utf-8")

        failures = (
            ({"sha256": "0" * 64}, "SHA-256 de origen"),
            ({"months": 142}, "Cobertura histórica"),
            ({"record_count": 119_999}, "Cobertura histórica"),
            ({"station_count": 19}, "Cobertura histórica"),
            ({"source_mode": "fallback"}, "fuente oficial verificada"),
        )
        for updates, message in failures:
            with self.subTest(updates=updates), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                seed(root, updates)
                with self.assertRaisesRegex(ValueError, message):
                    snapshot.verify_snapshot(root)

    def test_snapshot_cli_prints_notice_only_for_unpublished_stable_layers(self):
        from scripts import verify_committed_snapshot as snapshot

        for pending, expects_notice in (([], False), (["new_layer"], True)):
            output = io.StringIO()
            with (
                patch.object(
                    snapshot,
                    "verify_snapshot",
                    return_value={"stable_layers_awaiting_canonical_publication": pending},
                ),
                contextlib.redirect_stdout(output),
            ):
                snapshot.main()
            self.assertEqual("NOTICE:" in output.getvalue(), expects_notice)

    def test_snapshot_integrity_without_staging_of_other_sources(self):
        import hashlib

        from scripts.verify_committed_snapshot import verify_snapshot

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "data/normalized").mkdir(parents=True)
            (root / "data/staging").mkdir(parents=True)
            payload = b"published"
            (root / "data/normalized/legacy.json").write_bytes(payload)
            (root / "data/staging/precipitaciones_dgac.csv").write_bytes(b"official")
            (root / "data/staging/precipitaciones_dgac.metadata.json").write_text(
                json.dumps(
                    {
                        "sha256": hashlib.sha256(b"official").hexdigest(),
                        "months": 143,
                        "record_count": 141436,
                        "station_count": 33,
                        "source_mode": "live",
                    }
                ),
                encoding="utf-8",
            )
            (root / "data/normalized/artifact_manifest.json").write_text(
                json.dumps(
                    {
                        "artifact_count": 1,
                        "artifacts": [
                            {
                                "path": "data/normalized/legacy.json",
                                "dataset": "legacy",
                                "size_bytes": len(payload),
                                "sha256": hashlib.sha256(payload).hexdigest(),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "data/source_registry.json").write_text(
                json.dumps(
                    [
                        {"dataset": "legacy", "publication_track": "stable_publishable"},
                        {
                            "dataset": "precipitaciones_dgac",
                            "publication_track": "stable_publishable",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            result = verify_snapshot(root)
            self.assertEqual(
                result["stable_layers_awaiting_canonical_publication"],
                ["precipitaciones_dgac"],
            )
            self.assertFalse(result["publication_certified"])
            (root / "data/normalized/legacy.json").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "desfasado"):
                verify_snapshot(root)

    def test_pr_verification_cannot_claim_live_publication(self):
        workflow = PIPELINE_CHECK_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python scripts/verify_committed_snapshot.py", workflow)
        self.assertIn(
            "if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'",
            workflow,
        )
        self.assertIn("python scripts/verify_pipeline.py --profile", workflow)


class SocialCardPreviewTests(unittest.TestCase):
    """Evita la regresión a la miniatura ilegible de LinkedIn (noviembre de 2026)."""

    def test_artwork_has_social_card_dimensions_and_copy(self):
        from xml.etree import ElementTree

        svg = ElementTree.parse(ROOT_DIR / "social-card-source.svg").getroot()
        self.assertEqual(svg.attrib["width"], "1200")
        self.assertEqual(svg.attrib["height"], "630")
        self.assertEqual(svg.attrib["viewBox"], "0 0 1200 630")
        copy = " ".join(element.text or "" for element in svg.iter())
        self.assertIn("chile-hub", copy)
        self.assertIn("Capas de Datos de Chile", copy)
        self.assertIn("normalizados y validados", copy)

    def test_og_and_twitter_use_new_raster_asset_and_dimensions(self):
        html = (ROOT_DIR / "index.html").read_text(encoding="utf-8")
        image_url = "https://tooltician.com/chile-hub/social-card.png?v=2"
        self.assertIn(f'<meta property="og:image" content="{image_url}">', html)
        self.assertIn(f'<meta property="og:image:secure_url" content="{image_url}">', html)
        self.assertIn(f'<meta name="twitter:image" content="{image_url}">', html)
        self.assertIn('<meta property="og:image:type" content="image/png">', html)
        self.assertIn('<meta property="og:image:width" content="1200">', html)
        self.assertIn('<meta property="og:image:height" content="630">', html)
        self.assertIn('<meta property="og:image:alt"', html)
        self.assertIn('<meta name="twitter:image:alt"', html)

    def test_pages_builds_preview_before_uploading(self):
        workflow = PAGES_DEPLOY_WORKFLOW.read_text(encoding="utf-8")
        self.assertLess(
            workflow.index("Render social preview (1200x630 PNG)"),
            workflow.index("- name: Upload Pages artifact"),
        )
        self.assertIn('cairosvg.svg2png(url="social-card-source.svg"', workflow)
        self.assertIn('struct.unpack(">II", data[16:24]) == (1200, 630)', workflow)


if __name__ == "__main__":
    import pytest

    sys.exit(pytest.main(sys.argv))
