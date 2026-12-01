import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import polars as pl

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chile_hub import (
    ChileHub,
    ChileHubDataError,
    ChileHubDatasetError,
    ChileHubExampleError,
    ChileHubOutputError,
)
from chile_hub.data_manager import ChileHubDataManager
from src.validation import validate_indicadores

# ── Staleness guard ───────────────────────────────────────────────────────────
_STAGING_DIR = ROOT_DIR / "data" / "staging"
_NORMALIZED_SENTINEL = ROOT_DIR / "data" / "normalized" / "pipeline_metadata.json"
INDICADORES_RECOVERY_SOURCE_DETAILS = {
    "public_api_with_published_backfill",
    "public_api_with_raw_recovery",
    "public_api_with_raw_recovery_partial",
    "public_api_partial",
}
INDICADORES_NON_SYNTHETIC_DELIVERY = {
    "live",
    "published_backfill",
    "raw_recovery",
    "preserved_existing",
    # Override de último recurso desde el INE (Plan 069, ADR-017): delivery
    # visible para que el gate de publicación evalúe el dato real scrapeado.
    "ine_override",
}
EXPECTED_DATASET_COUNT = 23


# Datasets candidate (p. ej. consumo_electrico_comunal) no tienen tarjeta en
# la landing page, así que build_hub_health filtra el top_issue de los
# artefactos estáticos (hub_health.json/hub_bundle.json/overview.json y
# scripts/pipeline_status.py) a solo datasets con tarjeta pública real.
# ChileHub.top_issue()/overview()/runtime_status()/snapshot_text() (y sus
# equivalentes CLI) recalculan en vivo sin ese filtro — a propósito, ya que
# no están atados a ningún enlace HTML — así que legítimamente difieren.
# Top issue del build: se LEE del artefacto publicado en vez de congelar un
# nombre. El valor cambia con la salud real de las fuentes —`calidad_aire`
# cuando está en fallback o drifted, `indicadores` cuando aquélla está sana y
# queda el backfill del IPC—, así que fijarlo obligaba a editar el test cada
# vez que una fuente se recuperaba o caía. Lo que este archivo debe garantizar
# es que TODOS los reportes coincidan en el mismo top issue, no cuál es.
def _published_top_issue() -> str:
    health_path = ROOT_DIR / "data" / "normalized" / "hub_health.json"
    health = json.loads(health_path.read_text(encoding="utf-8"))
    dataset = (health.get("top_issue") or {}).get("dataset")
    if not isinstance(dataset, str) or not dataset:
        raise AssertionError(f"hub_health.json sin top_issue.dataset válido: {dataset!r}")
    return dataset


EXPECTED_BUILD_TOP_ISSUE = _published_top_issue()


def _assert_summary_has_recovery_source_detail(test_case, summary):
    test_case.assertTrue(
        any(source_detail in summary for source_detail in INDICADORES_RECOVERY_SOURCE_DETAILS),
        summary,
    )


def _assert_normalized_not_stale():
    """
    Fail fast if any staging metadata file is newer than the normalized
    pipeline_metadata.json sentinel.  This catches the common mistake of
    running an extractor and then running tests without rebuilding first.

    10s grace + confirmación por contenido (refreshed_at_utc vs
    generated_at_utc) igual que scripts/verify_pipeline.py — evita falsos
    positivos por orden de checkout (0.5-2.4s, hasta 100s en worktrees sucios).
    """
    if not _NORMALIZED_SENTINEL.exists():
        raise AssertionError(
            "data/normalized/pipeline_metadata.json not found. "
            "Run 'make build' (or 'python src/build_dev_db.py') before pytest."
        )
    sentinel_mtime = _NORMALIZED_SENTINEL.stat().st_mtime
    # Misma exclusión que scripts/verify_pipeline.py: el staging que `make build`
    # no consume por diseño (carril candidate, ADR-012) no puede implicar que los
    # artefactos estén desactualizados. Se importa de allí para no mantener dos
    # listas capaces de divergir.
    from scripts.verify_pipeline import OUT_OF_BAND_STAGING_METADATA

    stale_by_mtime = [
        p
        for p in _STAGING_DIR.glob("*.metadata.json")
        if p.name not in OUT_OF_BAND_STAGING_METADATA and p.stat().st_mtime > sentinel_mtime + 10
    ]
    if not stale_by_mtime:
        return
    # Confirmar con contenido para no fallar por simple skew de checkout
    try:
        sentinel_data = json.loads(_NORMALIZED_SENTINEL.read_text(encoding="utf-8"))
        gen = sentinel_data.get("generated_at_utc")
        sentinel_dt = datetime.fromisoformat(gen) if gen else None
        if sentinel_dt and sentinel_dt.tzinfo is None:
            sentinel_dt = sentinel_dt.replace(tzinfo=UTC)
    except Exception:
        sentinel_dt = None
    if sentinel_dt is not None:
        truly_stale = []
        for p in stale_by_mtime:
            try:
                refreshed = json.loads(p.read_text(encoding="utf-8")).get("refreshed_at_utc")
                if not refreshed:
                    truly_stale.append(p)
                    continue
                ref_dt = datetime.fromisoformat(refreshed)
                if ref_dt.tzinfo is None:
                    ref_dt = ref_dt.replace(tzinfo=UTC)
                if ref_dt > sentinel_dt:
                    truly_stale.append(p)
            except Exception:
                truly_stale.append(p)
        if not truly_stale:
            return
        stale_files = truly_stale
    else:
        stale_files = stale_by_mtime
    names = ", ".join(sorted(p.name for p in stale_files))
    raise AssertionError(
        f"Normalized artifacts are older than staging metadata: [{names}]. "
        "Run 'make build' (or 'python src/build_dev_db.py') to rebuild, "
        "then re-run pytest."
    )


def _expected_top_issue_dataset(hub):
    """Oráculo INDEPENDIENTE del top issue en vivo: no llama hub.top_issue()
    ni compute_top_issue. Reconstruye el ganador desde los reportes públicos
    (summary, freshness_audit, catálogo) aplicando la regla documentada de
    prioridad — accionable/stale/unknown = 0, drift/degradación = 1,
    sano = 2, desempate alfabético.

    El top issue en vivo ROTA con los datos: el 2026-09-21 calidad_aire
    (serie diaria stale) desplazó a consumo_electrico_comunal (fallback
    drifted) — la regla funcionando según diseño, no una regresión. Fijar un
    nombre aquí es frágil por construcción (10 tests cayeron en CI por eso);
    la REGLA se fija además con entradas sintéticas en test_pipeline_logic.py.

    La duplicación intencional de la regla es el punto: si la regla cambia a
    propósito, este oráculo y los tests sintéticos deben cambiar con ella
    (política del repo: explicar el porqué, nunca relajar en silencio).

    (Posición a propósito tras _assert_normalized_not_stale: la tabla de
    tests de AGENTS.md detecta "data/normalized" en los primeros 4096 bytes
    del archivo — ver _test_file_requires_normalized en doc_sync.py.)
    """

    def priority(actionable, freshness, drift, degradation):
        if actionable > 0 or freshness in {"stale", "unknown"}:
            return 0
        if drift == "drifted" or degradation in {"warning", "degraded"}:
            return 1
        return 2

    catalog_by_dataset = {entry.get("dataset"): entry for entry in hub.catalog.get("datasets", [])}
    current_by_dataset = {
        entry.get("dataset"): entry.get("current_freshness_status", "unknown")
        for entry in hub.freshness_audit().get("datasets", [])
    }
    ranked = []
    for entry in hub.summary():
        name = entry.get("dataset")
        actionable = len(catalog_by_dataset.get(name, {}).get("actionable_warnings", []))
        ranked.append(
            (
                priority(
                    actionable,
                    current_by_dataset.get(name, "unknown"),
                    entry.get("drift_status"),
                    entry.get("degradation_status"),
                ),
                name,
            )
        )
    if not ranked:
        return None
    ranked.sort()
    best_priority, best_name = ranked[0]
    if best_priority >= 2:
        return None
    return best_name


class ChileHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _assert_normalized_not_stale()
        cls.hub = ChileHub()
        cls.normalized_dir = ROOT_DIR / "data" / "normalized"
        cls.catalog = cls.hub.catalog
        cls.catalog_by_dataset = {
            entry["dataset"]: entry for entry in cls.catalog.get("datasets", [])
        }
        cls.health = cls.hub.health()
        cls.bundle = cls.hub.bundle()

    def test_list_datasets(self):
        self.assertEqual(
            self.hub.list_datasets(),
            [
                "regiones",
                "provincias",
                "comunas",
                "comunas_enriquecidas",
                "indicadores",
                "censo_comunal",
                "establecimientos_salud",
                "establecimientos_educacionales",
                "censo_hogares_viviendas",
                "distritos_electorales",
                "finanzas_municipales",
                "resultados_educacionales",
                "indicadores_urbanos_siedu",
                "perfil_territorial_comunal",
                "empresas",
                "pobreza_comunal",
                "consumo_electrico_comunal",
                "partidos_politicos",
                "autoridades_electas",
                "estadisticas_vitales",
                "permisos_edificacion",
                "calidad_aire",
                "precipitaciones_dgac",
            ],
        )

    def test_get_output_path(self):
        path = self.hub.get_output_path("comunas", "parquet")
        self.assertTrue(path.exists())
        self.assertEqual(path.name, "comunas.parquet")

    def test_load_polars(self):
        df = self.hub.load_polars("comunas")
        self.assertEqual(df.height, self.catalog_by_dataset["comunas"]["record_count"])
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)

    def test_load_polars_regiones(self):
        df = self.hub.load_polars("regiones")
        self.assertEqual(df.height, self.catalog_by_dataset["regiones"]["record_count"])
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_region", df.columns)

    def test_load_polars_comunas_enriquecidas(self):
        df = self.hub.load_polars("comunas_enriquecidas")
        self.assertEqual(df.height, self.catalog_by_dataset["comunas_enriquecidas"]["record_count"])
        self.assertGreater(df.filter(pl.col("latitud_cabecera") != 0.0).height, 300)
        self.assertGreater(df.filter(pl.col("poblacion_estimada") > 0).height, 300)

    def test_load_polars_new_layers(self):
        censo = self.hub.load_polars("censo_comunal")
        salud = self.hub.load_polars("establecimientos_salud")
        finanzas = self.hub.load_polars("finanzas_municipales")
        resultados = self.hub.load_polars("resultados_educacionales")
        siedu = self.hub.load_polars("indicadores_urbanos_siedu")
        perfil = self.hub.load_polars("perfil_territorial_comunal")
        self.assertEqual(censo.height, 346)
        self.assertGreater(salud.height, 5000)
        self.assertGreater(finanzas.height, 0)
        self.assertGreater(resultados.height, 0)
        self.assertGreater(siedu.height, 0)
        self.assertEqual(perfil.height, 346)
        self.assertEqual(censo["codigo_comuna"].str.len_chars().min(), 5)
        self.assertEqual(salud["codigo_comuna"].str.len_chars().min(), 5)

    def test_load_polars_empresas(self):
        """Carga condicional del dataset empresas (puede no estar presente)."""
        if "empresas" not in self.catalog_by_dataset:
            self.skipTest("Dataset empresas no esta en el catalogo — extractor no ejecutado aun.")
        df = self.hub.load_polars("empresas")
        self.assertGreater(df.height, 0)
        self.assertIn("rut", df.columns)
        self.assertIn("razon_social", df.columns)
        self.assertIn("codigo_sociedad", df.columns)
        # Verificar que los RUT son strings con formato esperado
        self.assertEqual(df["rut"].dtype, pl.String)

    def test_load_polars_estadisticas_vitales(self):
        """Serie anual de nacimientos/defunciones por comuna (INE, 2010 en adelante)."""
        df = self.hub.load_polars("estadisticas_vitales")
        self.assertEqual(df.height, self.catalog_by_dataset["estadisticas_vitales"]["record_count"])
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)
        self.assertEqual(df["codigo_comuna"].str.len_chars().min(), 5)
        # Cobertura total: 346 comunas por (anio, evento)
        self.assertEqual(
            df.filter((pl.col("anio") == 2023) & (pl.col("evento") == "nacimiento"))[
                "codigo_comuna"
            ].n_unique(),
            346,
        )
        # Totales 2023 reconcilian con el anuario INE publicado
        total_nac_2023 = df.filter((pl.col("anio") == 2023) & (pl.col("evento") == "nacimiento"))[
            "cantidad"
        ].sum()
        self.assertEqual(total_nac_2023, 174057)

    def test_load_polars_permisos_edificacion(self):
        """Serie anual de viviendas autorizadas por comuna (MINVU CEDOC, 2002 en adelante)."""
        df = self.hub.load_polars("permisos_edificacion")
        self.assertEqual(df.height, self.catalog_by_dataset["permisos_edificacion"]["record_count"])
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)
        self.assertEqual(df["codigo_comuna"].str.len_chars().min(), 5)
        # Cobertura total: 346 comunas en 2023
        self.assertEqual(
            df.filter(pl.col("anio") == 2023)["codigo_comuna"].n_unique(),
            346,
        )
        # Invariante fuente: total == casas + departamentos
        self.assertTrue(
            (df["unidades_total"] == df["unidades_casas"] + df["unidades_departamentos"]).all()
        )

    def test_load_polars_calidad_aire(self):
        """Serie diaria de calidad del aire por estación (SINCA, incremental)."""
        df = self.hub.load_polars("calidad_aire")
        self.assertEqual(df.height, self.catalog_by_dataset["calidad_aire"]["record_count"])
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)
        self.assertEqual(df["codigo_comuna"].str.len_chars().min(), 5)
        # Clave primaria única y métricas no negativas
        self.assertEqual(
            df.group_by(["fecha", "id_estacion", "codigo_contaminante"]).len().height,
            df.height,
        )
        self.assertTrue((df["valor_promedio_diario"] >= 0).all())

    def test_load_polars_missing_dataset(self):
        """load_polars con dataset inexistente lanza ChileHubDatasetError."""
        with self.assertRaises(ChileHubDatasetError) as ctx:
            self.hub.load_polars("dataset_inexistente")
        self.assertIn("dataset_inexistente", str(ctx.exception))

    def test_load_polars_corrupt_parquet(self):
        """load_polars con Parquet corrupto lanza ChileHubDatasetError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Crear un catálogo mínimo y un Parquet inválido
            catalog = {
                "datasets": [
                    {
                        "dataset": "corrupto",
                        "outputs": {"parquet": "corrupto.parquet"},
                    }
                ],
                "dataset_count": 1,
            }
            catalog_path = Path(tmpdir) / "dataset_catalog.json"
            catalog_path.write_text(json.dumps(catalog))
            (Path(tmpdir) / "corrupto.parquet").write_text("esto no es parquet")

            hub = ChileHub(data_dir=tmpdir)
            with self.assertRaises(ChileHubDatasetError) as ctx:
                hub.load_polars("corrupto")
            self.assertIn("corrupto", str(ctx.exception))

    def test_init_missing_catalog(self):
        """Constructor con data_dir inexistente lanza ChileHubDataError."""
        with self.assertRaises(ChileHubDataError) as ctx:
            ChileHub(data_dir="/tmp/no_existe_chile_hub_test")
        self.assertIn("Catálogo de datasets no encontrado", str(ctx.exception))

    def test_cache_clear_safety(self):
        """clear() con ruta fuera del cache esperado lanza ChileHubDataError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            os.environ["CHILE_HUB_CACHE_DIR"] = tmpdir
            try:
                # Si la ruta no está bajo user_cache_dir, debe lanzar error
                from platformdirs import user_cache_dir

                expected = user_cache_dir("chile-hub")
                if not str(Path(tmpdir).resolve()).startswith(str(Path(expected).resolve())):
                    with self.assertRaises(ChileHubDataError) as ctx:
                        ChileHubDataManager().clear()
                    self.assertIn("Por seguridad", str(ctx.exception))
                else:
                    # Si por alguna razón está dentro, clear debería funcionar
                    manager = ChileHubDataManager()
                    manager.clear()
            finally:
                del os.environ["CHILE_HUB_CACHE_DIR"]

    def test_cache_clear_rejects_sibling_path_with_shared_prefix(self):
        """SEC-02: un directorio hermano con prefijo compartido no es hijo.

        El guard anterior usaba `str.startswith`, que acepta
        `/home/user/.cache/chile-hub-malicioso` como si estuviera DENTRO de
        `/home/user/.cache/chile-hub` (el sufijo `-malicioso` no es un
        separador de path). Con `is_relative_to` el prefijo compartido ya no
        basta: se exige descendencia real de directorio.
        """
        from platformdirs import user_cache_dir

        expected_parent = Path(user_cache_dir("chile-hub")).resolve()
        sibling = expected_parent.parent / f"{expected_parent.name}-evil"
        sibling.mkdir(parents=True, exist_ok=True)
        try:
            os.environ["CHILE_HUB_CACHE_DIR"] = str(sibling)
            with self.assertRaises(ChileHubDataError) as ctx:
                ChileHubDataManager().clear()
            self.assertIn("Por seguridad", str(ctx.exception))
        finally:
            del os.environ["CHILE_HUB_CACHE_DIR"]

    def test_summary_statuses(self):
        summary = self.hub.summary()
        statuses = {item["dataset"]: item["validation_status"] for item in summary}
        self.assertEqual(
            statuses,
            {
                "regiones": "ok",
                "provincias": "ok",
                "comunas": "ok",
                "comunas_enriquecidas": "ok",
                "indicadores": "ok",
                "censo_comunal": "ok",
                "establecimientos_salud": "ok",
                "establecimientos_educacionales": "ok",
                "censo_hogares_viviendas": "ok",
                "distritos_electorales": "ok",
                "finanzas_municipales": "ok",
                "resultados_educacionales": "ok",
                "indicadores_urbanos_siedu": "ok",
                "perfil_territorial_comunal": "ok",
                "empresas": "ok",
                "pobreza_comunal": "ok",
                "consumo_electrico_comunal": "ok",
                "partidos_politicos": "ok",
                "autoridades_electas": "ok",
                "estadisticas_vitales": "ok",
                "permisos_edificacion": "ok",
                "calidad_aire": "ok",
                # 23 desde el 2026-10-25: precipitaciones_dgac graduó a
                # stable_publishable (plan 150 / registry).
                "precipitaciones_dgac": "ok",
            },
        )
        warning_counts = {item["dataset"]: item["warning_count"] for item in summary}
        freshness_statuses = {item["dataset"]: item["freshness_status"] for item in summary}
        reuse_statuses = {item["dataset"]: item["reuse_status"] for item in summary}
        for dataset_name, entry in self.catalog_by_dataset.items():
            self.assertIn(freshness_statuses[dataset_name], {"fresh", "stale", "unknown"})
            self.assertEqual(warning_counts[dataset_name], len(entry.get("warnings", [])))
            self.assertEqual(
                reuse_statuses[dataset_name],
                entry.get("reuse_policy", {}).get("status"),
            )
            self.assertIn(
                next(item for item in summary if item["dataset"] == dataset_name)[
                    "coverage_status"
                ],
                {"full", "partial", "unknown", "not_applicable"},
            )
            self.assertIn(
                next(item for item in summary if item["dataset"] == dataset_name)["drift_status"],
                {"healthy", "drifted"},
            )
            self.assertIn(
                next(item for item in summary if item["dataset"] == dataset_name)[
                    "degradation_status"
                ],
                {"none", "warning", "degraded"},
            )

    def test_summary_table(self):
        table = self.hub.summary_table()
        self.assertIn("chile-hub summary", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("records", table)
        self.assertIn("comunas", table)
        self.assertIn("indicadores", table)

    def test_example_usage(self):
        example = self.hub.example_usage("comunas", "python")
        self.assertIn("ChileHub", example)
        self.assertIn("load_polars('comunas')", example)

    def test_artifacts_filtered_for_dataset(self):
        artifacts = self.hub.artifacts("comunas")
        paths = {artifact["path"] for artifact in artifacts}
        self.assertIn("data/normalized/comunas.parquet", paths)
        self.assertIn("data/normalized/comunas.json", paths)
        self.assertNotIn("data/normalized/indicadores.parquet", paths)

    def test_shared_artifacts_semantic_filtering(self):
        artifacts = self.hub.shared_artifacts("hub_health", "json")
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["path"], "data/normalized/hub_health.json")
        status_artifacts = self.hub.shared_artifacts("hub_status", "json")
        self.assertEqual(len(status_artifacts), 1)
        self.assertEqual(status_artifacts[0]["path"], "data/normalized/hub_status.json")

    def test_get_report(self):
        report = self.hub.get_report("drift_report", "markdown")
        self.assertEqual(report["shared_type"], "drift_report")
        self.assertEqual(report["format"], "markdown")
        self.assertEqual(report["path"], "data/normalized/drift_report.md")
        overview_report = self.hub.get_report("overview", "json")
        self.assertEqual(overview_report["shared_type"], "overview")
        self.assertEqual(overview_report["format"], "json")
        self.assertEqual(overview_report["path"], "data/normalized/overview.json")
        status_report = self.hub.get_report("hub_status", "json")
        self.assertEqual(status_report["shared_type"], "hub_status")
        self.assertEqual(status_report["format"], "json")
        self.assertEqual(status_report["path"], "data/normalized/hub_status.json")

    def test_report_index(self):
        report_index = self.hub.report_index()
        report_keys = {entry["report_key"] for entry in report_index}
        self.assertIn("health_json", report_keys)
        self.assertIn("status_json", report_keys)
        self.assertIn("overview_markdown", report_keys)
        self.assertTrue(all(entry["shared_type"] for entry in report_index))
        self.assertTrue(all(entry["path"] for entry in report_index))

    def test_report_index_table(self):
        table = self.hub.report_index_table()
        self.assertIn("chile-hub report index", table)
        self.assertIn("report_key", table)
        self.assertIn("health_json", table)
        self.assertIn("status_json", table)
        self.assertIn("overview_markdown", table)

    def test_shared_artifacts_table(self):
        table = self.hub.shared_artifacts_table("hub_health", "json")
        self.assertIn("chile-hub shared artifacts", table)
        self.assertIn("hub_health", table)
        self.assertIn("data/normalized/hub_health.json", table)
        status_table = self.hub.shared_artifacts_table("hub_status", "json")
        self.assertIn("hub_status", status_table)
        self.assertIn("data/normalized/hub_status.json", status_table)

    def test_overview(self):
        overview = self.hub.overview()
        self.assertIn(overview["overall_status"], {"ok", "warn", "error"})
        self.assertIn(overview["build_overall_status"], {"ok", "warn", "error"})
        self.assertIn(overview["current_overall_status"], {"ok", "warn", "error"})
        self.assertEqual(overview["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertGreaterEqual(overview["shared_artifact_count"], 1)
        self.assertGreaterEqual(overview["package_count"], 1)
        self.assertEqual(
            overview["current_fresh_count"]
            + overview["current_stale_count"]
            + overview["current_unknown_count"],
            EXPECTED_DATASET_COUNT,
        )
        self.assertTrue(overview["current_checked_at_utc"])
        self.assertIsNotNone(overview["top_issue"])
        live_top_issue = _expected_top_issue_dataset(self.hub)
        self.assertEqual(overview["top_issue"]["dataset"], live_top_issue)
        self.assertIn(live_top_issue, overview["top_issue_summary"])
        self.assertTrue(overview["top_issue"]["diagnostic_summary"])
        self.assertEqual(overview["primary_package"]["package_type"], "zip")
        self.assertEqual(
            overview["primary_package"]["checksum_path"],
            "data/normalized/chile-hub-publishable-bundle.zip.sha256",
        )
        self.assertEqual(
            overview["primary_package"]["verification_command"],
            "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
        )
        self.assertIn("health_json", overview["report_keys"])
        self.assertIn("status_json", overview["report_keys"])
        self.assertIn("drift_json", overview["report_keys"])
        self.assertEqual(len(overview["datasets"]), EXPECTED_DATASET_COUNT)

    def test_status(self):
        status = self.hub.status()
        self.assertIn(status["overall_status"], {"ok", "warn", "error"})
        self.assertEqual(status["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertIsNotNone(status["top_issue"])
        self.assertEqual(status["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, status["top_issue_summary"])

    def test_dataset_status_and_changelog(self):
        status = self.hub.dataset_status()
        changelog = self.hub.dataset_changelog()
        self.assertEqual(status["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(changelog["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(
            {entry["dataset"] for entry in status["datasets"]},
            set(self.catalog_by_dataset),
        )
        self.assertIn("record_count_delta", changelog["datasets"][0])

    def test_status_table(self):
        table = self.hub.status_table()
        self.assertIn("chile-hub status", table)
        self.assertIn("overall_status", table)
        self.assertIn("top_issue", table)
        self.assertIn("top_issue_summary", table)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, table)

    def test_overview_table(self):
        table = self.hub.overview_table()
        self.assertIn("chile-hub overview", table)
        self.assertIn("build_overall_status", table)
        self.assertIn("current_overall_status", table)
        self.assertIn("top_issue", table)
        self.assertIn("top_issue_reason", table)
        self.assertIn("top_issue_action", table)
        self.assertIn("top_issue_summary", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("validation", table)
        self.assertIn("indicadores", table)

    def test_runtime_status_audit(self):
        audit = self.hub.runtime_status_audit()
        self.assertIn(audit["build_overall_status"], {"ok", "warn", "error"})
        self.assertIn(audit["current_overall_status"], {"ok", "warn", "error"})
        self.assertEqual(
            audit["fresh_count"] + audit["stale_count"] + audit["unknown_count"],
            EXPECTED_DATASET_COUNT,
        )
        self.assertTrue(audit["checked_at_utc"])

    def test_runtime_status(self):
        runtime = self.hub.runtime_status()
        self.assertIn(runtime["build_overall_status"], {"ok", "warn", "error"})
        self.assertIn(runtime["current_overall_status"], {"ok", "warn", "error"})
        self.assertEqual(
            runtime["fresh_count"] + runtime["stale_count"] + runtime["unknown_count"],
            EXPECTED_DATASET_COUNT,
        )
        self.assertEqual(runtime["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(len(runtime["datasets"]), EXPECTED_DATASET_COUNT)
        self.assertIsNotNone(runtime["top_issue"])
        live_top_issue = _expected_top_issue_dataset(self.hub)
        self.assertEqual(runtime["top_issue"]["dataset"], live_top_issue)
        self.assertIn(live_top_issue, runtime["top_issue_summary"])
        self.assertTrue(runtime["top_issue"]["diagnostic_summary"])
        indicadores = next(
            entry for entry in runtime["datasets"] if entry["dataset"] == "indicadores"
        )
        self.assertIn(indicadores["build_freshness_status"], {"fresh", "stale", "unknown"})
        self.assertIn(indicadores["current_freshness_status"], {"fresh", "stale", "unknown"})
        self.assertIn(
            indicadores["coverage_status"],
            {"full", "partial", "unknown", "not_applicable"},
        )
        self.assertIn(indicadores["drift_status"], {"healthy", "drifted"})

    def test_runtime_status_table(self):
        table = self.hub.runtime_status_table()
        self.assertIn("chile-hub runtime status", table)
        self.assertIn("build=", table)
        self.assertIn("current=", table)
        self.assertIn("top_issue_reason=", table)
        self.assertIn("top_issue_action=", table)
        self.assertIn("top_issue_summary=", table)
        self.assertIn(f"top_issue={_expected_top_issue_dataset(self.hub)}", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("severity", table)
        self.assertIn("indicadores", table)

    def test_top_issue(self):
        top_issue = self.hub.top_issue()
        self.assertIsNotNone(top_issue)
        self.assertEqual(top_issue["dataset"], _expected_top_issue_dataset(self.hub))
        self.assertIn(top_issue["build_freshness_status"], {"fresh", "stale", "unknown"})
        self.assertIn(top_issue["current_freshness_status"], {"fresh", "stale", "unknown"})
        self.assertIn(top_issue["drift_status"], {"healthy", "drifted"})
        self.assertTrue(top_issue["diagnostic_summary"])

    def test_top_issue_table(self):
        table = self.hub.top_issue_table()
        self.assertIn("chile-hub top issue", table)
        self.assertIn("dataset", table)
        self.assertIn("source_detail", table)
        self.assertIn("diagnostic_summary", table)
        self.assertIn("recommended_action", table)
        self.assertIn(_expected_top_issue_dataset(self.hub), table)

    def test_primary_package_and_verification(self):
        package = self.hub.primary_package()
        verification = self.hub.package_verification()
        self.assertEqual(package["package_type"], "zip")
        self.assertEqual(package["path"], "data/normalized/chile-hub-publishable-bundle.zip")
        self.assertEqual(verification["checksum_algorithm"], "sha256")
        self.assertEqual(
            verification["verification_command"],
            "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
        )
        self.assertEqual(verification["path"], package["path"])

    def test_packages_table(self):
        table = self.hub.packages_table()
        self.assertIn("chile-hub packages", table)
        self.assertIn("package_type", table)
        self.assertIn("zip", table)
        self.assertIn("data/normalized/chile-hub-publishable-bundle.zip", table)

    def test_snapshot_text(self):
        snapshot = self.hub.snapshot_text()
        self.assertIn("chile-hub snapshot", snapshot)
        self.assertIn(f"status_build: {self.health['overall_status']}", snapshot)
        self.assertIn("status_current:", snapshot)
        self.assertIn("current_freshness:", snapshot)
        self.assertIn(f"top_issue: {_expected_top_issue_dataset(self.hub)}", snapshot)
        self.assertIn("top_issue_reason:", snapshot)
        self.assertIn("top_issue_action:", snapshot)
        self.assertIn("package: data/normalized/chile-hub-publishable-bundle.zip", snapshot)
        self.assertIn(
            "verify: shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
            snapshot,
        )
        self.assertIn("- comunas:", snapshot)
        self.assertIn("freshness_build=", snapshot)
        self.assertIn("freshness_now=", snapshot)

    def test_snapshot_table(self):
        snapshot = self.hub.snapshot_table()
        self.assertIn("chile-hub snapshot table", snapshot)
        self.assertIn("build_overall_status", snapshot)
        self.assertIn("current_overall_status", snapshot)
        self.assertIn("current_fresh", snapshot)
        self.assertIn("current_stale", snapshot)
        self.assertIn("current_unknown", snapshot)
        self.assertIn("top_issue", snapshot)
        self.assertIn("top_issue_reason", snapshot)
        self.assertIn("top_issue_action", snapshot)
        self.assertIn("package_path", snapshot)
        self.assertIn("dataset", snapshot)
        self.assertIn("mode", snapshot)
        self.assertIn("validation", snapshot)
        self.assertIn("build", snapshot)
        self.assertIn("current", snapshot)
        self.assertIn("comunas", snapshot)

    def test_inventory_contains_artifact_types(self):
        inventory = self.hub.inventory()
        comunas = next(item for item in inventory if item["dataset"] == "comunas")
        self.assertEqual(comunas["published_outputs"], ["json", "parquet"])
        self.assertEqual(comunas["artifact_count"], 2)
        self.assertGreater(comunas["total_size_bytes"], 0)
        self.assertIn(comunas["freshness_status"], {"fresh", "stale", "unknown"})
        self.assertIsInstance(comunas["freshness_age_hours"], float)
        self.assertEqual(
            comunas["warning_count"],
            len(self.catalog_by_dataset["comunas"].get("warnings", [])),
        )
        self.assertEqual(
            comunas["reuse_status"],
            self.catalog_by_dataset["comunas"].get("reuse_policy", {}).get("status"),
        )
        self.assertEqual(
            comunas["reuse_license"],
            self.catalog_by_dataset["comunas"].get("reuse_policy", {}).get("license"),
        )
        self.assertEqual(
            comunas["attribution_required"],
            self.catalog_by_dataset["comunas"].get("reuse_policy", {}).get("attribution_required"),
        )
        self.assertIn(comunas["coverage_status"], {"full", "partial", "unknown", "not_applicable"})
        self.assertIn(comunas["drift_status"], {"healthy", "drifted"})
        self.assertIn(comunas["degradation_status"], {"none", "warning", "degraded"})

    def test_inventory_table(self):
        table = self.hub.inventory_table()
        self.assertIn("chile-hub inventory", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("records", table)
        self.assertIn("comunas", table)
        self.assertIn("indicadores", table)

    def test_unknown_dataset_raises(self):
        with self.assertRaises(KeyError):
            self.hub.get_dataset("no-existe")

    def test_typed_errors_keep_key_error_compatibility(self):
        with self.assertRaises(ChileHubDatasetError) as dataset_error:
            self.hub.get_dataset("comuna")
        self.assertIsInstance(dataset_error.exception, KeyError)
        self.assertIn("Quizás quisiste decir 'comunas'", str(dataset_error.exception))

        with self.assertRaises(ChileHubOutputError) as output_error:
            self.hub.get_output_path("comunas", "csv")
        self.assertIsInstance(output_error.exception, KeyError)
        self.assertIn("Output 'csv' no existe", str(output_error.exception))

        with self.assertRaises(ChileHubExampleError) as example_error:
            self.hub.example_usage("comunas", "sql")
        self.assertIsInstance(example_error.exception, KeyError)
        self.assertIn("Example 'sql' no existe", str(example_error.exception))

    def test_health_summary(self):
        """Invariantes de suma de hub_health.

        Desde ADR-015 los contadores describen el conjunto **activo**: el
        inventario es `dataset_count`, y los datasets retirados (fuente muerta,
        marcados `retired: true`) quedan fuera de cada suma. La diferencia entre
        ambos es exactamente `retired_count`.
        """
        health = self.health
        self.assertIn(health["overall_status"], {"ok", "warn", "error"})
        self.assertEqual(health["dataset_count"], EXPECTED_DATASET_COUNT)

        active = [entry for entry in health["datasets"] if not entry["retired"]]
        active_count = EXPECTED_DATASET_COUNT - health["retired_count"]
        self.assertEqual(len(active), active_count)

        self.assertEqual(
            health["ok_count"] + health["warn_count"] + health["error_count"],
            active_count,
        )
        self.assertEqual(
            health["publishable_count"]
            + health["review_terms_count"]
            + health["unknown_reuse_count"],
            active_count,
        )
        self.assertEqual(
            health["degraded_count"]
            + health["degradation_warning_count"]
            + sum(1 for entry in active if entry["degradation_status"] == "none"),
            active_count,
        )
        self.assertEqual(
            health["partial_coverage_count"]
            + health["unknown_coverage_count"]
            + sum(1 for entry in active if entry["coverage_status"] in {"full", "not_applicable"}),
            active_count,
        )
        self.assertEqual(
            health["drifted_count"]
            + sum(1 for entry in active if entry["drift_status"] == "healthy"),
            active_count,
        )

    def test_health_table(self):
        table = self.hub.health_table()
        self.assertIn("chile-hub health", table)
        self.assertIn(f"overall={self.health['overall_status']}", table)
        self.assertIn("dataset", table)
        self.assertIn("severity", table)
        self.assertIn("mode", table)
        self.assertIn("comunas", table)

    def test_freshness_audit(self):
        audit = self.hub.freshness_audit()
        self.assertEqual(audit["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(
            audit["fresh_count"] + audit["stale_count"] + audit["unknown_count"],
            EXPECTED_DATASET_COUNT,
        )
        indicadores = next(
            entry for entry in audit["datasets"] if entry["dataset"] == "indicadores"
        )
        refreshed_at = datetime.fromisoformat(indicadores["refreshed_at_utc"]).astimezone(UTC)
        age_hours = max((datetime.now(UTC) - refreshed_at).total_seconds() / 3600, 0)
        expected_status = "fresh" if age_hours <= indicadores["max_age_hours"] else "stale"
        self.assertEqual(indicadores["current_freshness_status"], expected_status)

    def test_freshness_audit_table(self):
        table = self.hub.freshness_audit_table()
        self.assertIn("chile-hub freshness audit", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("build", table)
        self.assertIn("indicadores", table)

    def test_bundle_summary(self):
        bundle = self.bundle
        self.assertEqual(bundle["overall_status"], self.health["overall_status"])
        self.assertEqual(bundle["dataset_count"], EXPECTED_DATASET_COUNT)
        # Coherencia estructural (contrato del bundle, independiente de la
        # generación de datos): ambas listas son disjuntas y cada conteo
        # coincide con su lista. El conteo absoluto (18/1 tras el Plan 084,
        # perfil promovido a stable) lo garantiza verify publication en el
        # publish diario con datos frescos — en el job de PR este bundle es
        # el del último publish (generación anterior, aún 17/2) y fijar 18
        # aquí rompería el PR hasta el próximo daily refresh (mismo patrón
        # de tolerancia documentada que el gate del Plan 083).
        self.assertEqual(len(bundle["datasets"]), bundle["public_dataset_count"])
        self.assertEqual(len(bundle["candidate_datasets"]), bundle["candidate_dataset_count"])
        stable_names = {e["dataset"] for e in bundle["datasets"]}
        candidate_names = {e["dataset"] for e in bundle["candidate_datasets"]}
        self.assertTrue(stable_names.isdisjoint(candidate_names))
        # perfil_territorial_comunal vive en una de las dos listas según la
        # generación del bundle (candidate hasta el Plan 084, estable desde
        # entonces) — pero nunca en ambas.
        self.assertEqual(
            "perfil_territorial_comunal" in stable_names,
            "perfil_territorial_comunal" not in candidate_names,
        )
        self.assertEqual(
            bundle["reports"]["health_json"]["path"], "data/normalized/hub_health.json"
        )
        self.assertEqual(
            bundle["reports"]["provenance_json"]["path"],
            "data/normalized/provenance_report.json",
        )
        self.assertEqual(
            bundle["reports"]["overview_json"]["path"], "data/normalized/overview.json"
        )
        self.assertEqual(
            bundle["reports"]["overview_markdown"]["path"],
            "data/normalized/overview.md",
        )
        self.assertEqual(bundle["health"]["publishable_count"], self.health["publishable_count"])
        self.assertEqual(bundle["health"]["review_terms_count"], self.health["review_terms_count"])
        self.assertEqual(
            bundle["health"]["partial_coverage_count"],
            self.health["partial_coverage_count"],
        )
        self.assertEqual(bundle["health"]["drifted_count"], self.health["drifted_count"])
        self.assertIsNotNone(bundle["top_issue"])
        self.assertEqual(bundle["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertEqual(bundle["health"]["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertEqual(bundle["packages"][0]["package_type"], "zip")
        self.assertEqual(bundle["packages"][0]["checksum_algorithm"], "sha256")
        self.assertTrue(bundle["packages"][0]["checksum_path"].endswith(".sha256"))
        self.assertEqual(
            bundle["packages"][0]["verification_command"],
            "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
        )
        comunas = next(entry for entry in bundle["datasets"] if entry["dataset"] == "comunas")
        self.assertIn(comunas["severity"], {"ok", "warn", "error"})
        self.assertTrue(comunas["artifacts"])
        self.assertTrue(comunas["source_detail"])
        self.assertTrue(comunas["refreshed_at_utc"])
        self.assertEqual(
            comunas["reuse_policy"]["status"],
            self.catalog_by_dataset["comunas"]["reuse_policy"]["status"],
        )
        self.assertIn(comunas["publishability_status"], {"ready", "review_terms", "unknown"})
        self.assertIn(
            comunas["coverage"]["status"],
            {"full", "partial", "unknown", "not_applicable"},
        )
        self.assertIn(comunas["drift"]["status"], {"healthy", "drifted"})
        self.assertIn(comunas["degradation"]["status"], {"none", "warning", "degraded"})
        indicadores = next(
            entry for entry in bundle["datasets"] if entry["dataset"] == "indicadores"
        )
        self.assertTrue(indicadores["source_detail"])
        self.assertTrue(indicadores["refreshed_at_utc"])
        self.assertEqual(
            indicadores["reuse_policy"]["status"],
            self.catalog_by_dataset["indicadores"]["reuse_policy"]["status"],
        )
        self.assertIn(indicadores["publishability_status"], {"ready", "review_terms", "unknown"})

    def test_redistribution_report(self):
        report = self.hub.redistribution()
        self.assertEqual(report["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(
            report["ready_count"] + report["review_terms_count"] + report["unknown_count"],
            EXPECTED_DATASET_COUNT,
        )
        indicadores = next(
            entry for entry in report["datasets"] if entry["dataset"] == "indicadores"
        )
        self.assertIn(indicadores["publishability_status"], {"ready", "review_terms", "unknown"})
        self.assertTrue(indicadores["recommended_action"])

    def test_redistribution_table(self):
        table = self.hub.redistribution_table()
        self.assertIn("chile-hub redistribution", table)
        self.assertIn("ready=", table)
        self.assertIn("dataset", table)
        self.assertIn("status", table)
        self.assertIn("indicadores", table)

    def test_provenance_report(self):
        report = self.hub.provenance()
        self.assertEqual(report["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(report["live_count"] + report["fallback_count"], EXPECTED_DATASET_COUNT)
        comunas = next(entry for entry in report["datasets"] if entry["dataset"] == "comunas")
        self.assertTrue(comunas["source_name"])
        self.assertTrue(comunas["source_detail"])
        self.assertIn(comunas["freshness_status"], {"fresh", "stale", "unknown"})
        indicadores = next(
            entry for entry in report["datasets"] if entry["dataset"] == "indicadores"
        )
        self.assertGreaterEqual(indicadores["warning_count"], 1)
        self.assertTrue(indicadores["diagnostic_summary"])

    def test_provenance_table(self):
        table = self.hub.provenance_table()
        self.assertIn("chile-hub provenance", table)
        self.assertIn("dataset", table)
        self.assertIn("mode", table)
        self.assertIn("source", table)
        self.assertIn("warnings", table)
        self.assertIn("comunas", table)

    def test_drift_report(self):
        report = self.hub.drift()
        self.assertEqual(report["dataset_count"], EXPECTED_DATASET_COUNT)
        self.assertEqual(report["drifted_count"] + report["healthy_count"], EXPECTED_DATASET_COUNT)
        comunas = next(entry for entry in report["datasets"] if entry["dataset"] == "comunas")
        self.assertIn(comunas["drift_status"], {"healthy", "drifted"})
        self.assertIn(comunas["coverage_status"], {"full", "partial", "unknown", "not_applicable"})
        self.assertIn(comunas["degradation_status"], {"none", "warning", "degraded"})
        self.assertTrue(comunas["recommended_action"])
        indicadores = next(
            entry for entry in report["datasets"] if entry["dataset"] == "indicadores"
        )
        self.assertGreaterEqual(indicadores["warning_count"], 1)
        self.assertTrue(indicadores["diagnostic_summary"])

    def test_drift_table(self):
        table = self.hub.drift_table()
        self.assertIn("chile-hub drift", table)
        self.assertIn("dataset", table)
        self.assertIn("drift", table)
        self.assertIn("mode", table)
        self.assertIn("warnings", table)
        self.assertIn("indicadores", table)

    def test_validate_indicadores_warns_on_partial_live_refresh_recovery(self):
        df = self.hub.load_polars("indicadores")
        result = validate_indicadores(
            df,
            {
                "source_mode": "live",
                "empty_live_pairs": ["ipc/2026"],
                "published_backfills": ["ipc"],
            },
        )
        self.assertEqual(result["status"], "ok")
        self.assertIn(
            "indicadores live refresh returned empty series for: ipc/2026",
            result["warnings"],
        )
        self.assertIn(
            "indicadores live refresh reused last published artifact for missing codes: ipc",
            result["warnings"],
        )

    # ── cross_view tests ────────────────────────────────────────────────────────

    def test_cross_view_basic(self):
        df = self.hub.cross_view(["comunas", "censo_comunal"])
        self.assertEqual(df.height, 346)
        self.assertIn("comunas_nombre_comuna", df.columns)
        self.assertIn("censo_comunal_poblacion_censada", df.columns)

    def test_cross_view_single_dataset_error(self):
        with self.assertRaises(ChileHubDatasetError):
            self.hub.cross_view(["comunas"])

    def test_cross_view_three_datasets(self):
        df = self.hub.cross_view(["comunas", "censo_comunal", "censo_hogares_viviendas"])
        self.assertEqual(df.height, 346)
        self.assertIn("comunas_nombre_comuna", df.columns)
        self.assertIn("censo_comunal_poblacion_censada", df.columns)
        self.assertIn("censo_hogares_viviendas_viviendas_censadas", df.columns)

    # ── validate_user_data tests ────────────────────────────────────────────────

    def test_validate_user_data_ok(self):
        import polars as pl

        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101", "01107"],
                "nombre_comuna": ["Iquique", "Alto Hospicio"],
                "codigo_provincia": ["011", "011"],
                "codigo_region": ["01", "01"],
                "nombre_comuna_clean": ["iquique", "alto hospicio"],
            }
        )
        result = self.hub.validate_user_data(df, "comunas")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["errors"], [])

    def test_validate_user_data_missing_column(self):
        import polars as pl

        df = pl.DataFrame({"codigo_comuna": ["01101"]})
        result = self.hub.validate_user_data(df, "comunas")
        self.assertEqual(result["status"], "error")
        self.assertGreater(len(result["errors"]), 0)

    def test_validate_user_data_unknown_dataset(self):
        import polars as pl

        df = pl.DataFrame({"codigo_comuna": ["01101"]})
        with self.assertRaises(ChileHubDatasetError):
            self.hub.validate_user_data(df, "no_existe")

    def test_validate_user_data_resolves_contracts_from_self_root_dir(self):
        """CORRECTNESS-04: validate_user_data debe resolver el contrato desde
        `self.root_dir`, no desde el ROOT_DIR del módulo.

        En modo instalado (wheel), el ROOT_DIR del módulo apunta al
        site-packages, que no contiene contracts/; `self.root_dir` es la raíz
        del directorio de datos del hub (donde sí viven los contratos en un
        checkout). Antes usaba ROOT_DIR, lo que rompía la validación para
        consumidores instalados con un data_dir propio.
        """
        import polars as pl

        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101", "01107"],
                "nombre_comuna": ["Iquique", "Alto Hospicio"],
                "codigo_provincia": ["011", "011"],
                "codigo_region": ["01", "01"],
                "nombre_comuna_clean": ["iquique", "alto hospicio"],
            }
        )
        with patch.object(self.hub, "root_dir", self.hub.normalized_dir.parents[1]):
            result = self.hub.validate_user_data(df, "comunas")
            self.assertEqual(result["status"], "ok")

        # Con un root_dir sin contratos debe fallar con ChileHubDatasetError,
        # no con FileNotFoundError: evidencia de que la ruta se resuelve
        # contra self.root_dir y no contra el ROOT_DIR del módulo.
        with tempfile.TemporaryDirectory() as tmpdir:
            self.hub.root_dir = Path(tmpdir)
            with self.assertRaises(ChileHubDatasetError):
                self.hub.validate_user_data(df, "comunas")

    def test_validate_user_data_duplicate_pk(self):
        import polars as pl

        df = pl.DataFrame(
            {
                "codigo_comuna": ["01101", "01101"],
                "nombre_comuna": ["Iquique", "Iquique"],
                "codigo_provincia": ["011", "011"],
                "codigo_region": ["01", "01"],
                "nombre_comuna_clean": ["iquique", "iquique"],
            }
        )
        result = self.hub.validate_user_data(df, "comunas")
        self.assertEqual(result["status"], "error")
        self.assertTrue(
            any("duplicados" in e for e in result["errors"]),
            f"Esperaba error de duplicados, obtuve: {result['errors']}",
        )

    # ── validate_dataset tests ─────────────────────────────────────────────────

    def test_validate_dataset_ok(self):
        """Valida que un dataset del hub pase su propio contrato."""
        result = self.hub.validate_dataset("comunas")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["errors"], [])

    def test_validate_dataset_unknown(self):
        """Valida que pedir un dataset inexistente lance error."""
        with self.assertRaises(ChileHubDatasetError):
            self.hub.validate_dataset("no_existe")

    def test_load_polars_validate_ok(self):
        """Valida que load_polars(validate=True) funcione con datos correctos."""
        df = self.hub.load_polars("comunas", validate=True)
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)

    def test_load_polars_validate_default(self):
        """Valida que load_polars() sin validate=True no lance validación."""
        df = self.hub.load_polars("comunas")
        self.assertGreater(df.height, 0)

    # ── search_datasets tests ───────────────────────────────────────────────────

    def test_search_datasets_query(self):
        results = self.hub.search_datasets(query="salud")
        self.assertGreaterEqual(len(results), 1)
        names = [r["name"] for r in results]
        self.assertIn("establecimientos_salud", names)

    def test_search_datasets_source(self):
        results = self.hub.search_datasets(source_name="INE")
        self.assertGreaterEqual(len(results), 1)

    def test_search_datasets_maturity(self):
        results = self.hub.search_datasets(maturity="stable")
        self.assertGreaterEqual(len(results), 1)

    def test_search_datasets_no_results(self):
        results = self.hub.search_datasets(query="zzz_no_existe")
        self.assertEqual(len(results), 0)


class ArtifactContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _assert_normalized_not_stale()
        cls.normalized_dir = ROOT_DIR / "data" / "normalized"
        cls.catalog = json.loads((cls.normalized_dir / "dataset_catalog.json").read_text())
        cls.manifest = json.loads((cls.normalized_dir / "artifact_manifest.json").read_text())
        cls.health = json.loads((cls.normalized_dir / "hub_health.json").read_text())
        cls.bundle = json.loads((cls.normalized_dir / "hub_bundle.json").read_text())
        cls.overview = json.loads((cls.normalized_dir / "overview.json").read_text())
        cls.health_markdown = (cls.normalized_dir / "hub_health.md").read_text()
        cls.overview_markdown = (cls.normalized_dir / "overview.md").read_text()
        cls.pipeline_status_markdown = (cls.normalized_dir / "pipeline_status.md").read_text()

    def test_catalog_dataset_count(self):
        self.assertEqual(self.catalog["dataset_count"], EXPECTED_DATASET_COUNT)

    def test_manifest_contains_expected_publishable_files(self):
        artifact_paths = {entry["path"] for entry in self.manifest["artifacts"]}
        self.assertIn("data/normalized/dataset_catalog.json", artifact_paths)
        self.assertIn("data/normalized/pipeline_status.md", artifact_paths)
        self.assertIn("data/normalized/hub_health.json", artifact_paths)
        self.assertIn("data/normalized/hub_status.json", artifact_paths)
        self.assertIn("data/normalized/dataset_status.json", artifact_paths)
        self.assertIn("data/normalized/dataset_changelog.json", artifact_paths)
        self.assertIn("data/normalized/hub_health.md", artifact_paths)
        self.assertIn("data/normalized/hub_bundle.json", artifact_paths)
        self.assertIn("data/normalized/redistribution_report.json", artifact_paths)
        self.assertIn("data/normalized/redistribution_report.md", artifact_paths)
        self.assertIn("data/normalized/provenance_report.json", artifact_paths)
        self.assertIn("data/normalized/provenance_report.md", artifact_paths)
        self.assertIn("data/normalized/drift_report.json", artifact_paths)
        self.assertIn("data/normalized/drift_report.md", artifact_paths)
        self.assertIn("data/normalized/overview.json", artifact_paths)
        self.assertIn("data/normalized/overview.md", artifact_paths)
        self.assertIn("data/normalized/regiones.parquet", artifact_paths)
        self.assertIn("data/normalized/provincias.parquet", artifact_paths)
        self.assertIn("data/normalized/comunas.parquet", artifact_paths)

    def test_manifest_dataset_metadata_present_for_dataset_outputs(self):
        by_path = {entry["path"]: entry for entry in self.manifest["artifacts"]}
        self.assertEqual(by_path["data/normalized/comunas.parquet"]["dataset"], "comunas")
        self.assertEqual(by_path["data/normalized/comunas.parquet"]["output_type"], "parquet")
        self.assertEqual(by_path["data/normalized/indicadores_hoy.json"]["dataset"], "indicadores")
        self.assertEqual(by_path["data/normalized/indicadores_hoy.json"]["output_type"], "json")
        self.assertEqual(by_path["data/normalized/hub_health.json"]["shared_type"], "hub_health")
        self.assertEqual(by_path["data/normalized/hub_health.json"]["format"], "json")
        self.assertEqual(by_path["data/normalized/hub_status.json"]["shared_type"], "hub_status")
        self.assertEqual(by_path["data/normalized/hub_status.json"]["format"], "json")
        self.assertEqual(
            by_path["data/normalized/dataset_status.json"]["shared_type"], "dataset_status"
        )
        self.assertEqual(by_path["data/normalized/dataset_status.json"]["format"], "json")
        self.assertEqual(
            by_path["data/normalized/dataset_changelog.json"]["shared_type"],
            "dataset_changelog",
        )
        self.assertEqual(by_path["data/normalized/dataset_changelog.json"]["format"], "json")
        self.assertEqual(by_path["data/normalized/drift_report.md"]["shared_type"], "drift_report")
        self.assertEqual(by_path["data/normalized/drift_report.md"]["format"], "markdown")
        self.assertEqual(by_path["data/normalized/overview.json"]["shared_type"], "overview")
        self.assertEqual(by_path["data/normalized/overview.json"]["format"], "json")

    def test_catalog_usage_examples_present(self):
        for dataset in self.catalog["datasets"]:
            examples = dataset.get("usage_examples", {})
            self.assertIn("python", examples)
            self.assertIn("duckdb", examples)
            self.assertIn("cli", examples)

    def test_catalog_reuse_policy_present(self):
        for dataset in self.catalog["datasets"]:
            reuse_policy = dataset.get("reuse_policy", {})
            self.assertIn(
                reuse_policy.get("status"),
                {"open-attribution", "public-api-review-terms"},
            )
            self.assertTrue(reuse_policy.get("license"))
            self.assertTrue(reuse_policy.get("summary"))

    def test_catalog_freshness_present(self):
        for dataset in self.catalog["datasets"]:
            self.assertIn(
                dataset.get("freshness", {}).get("status"),
                {"fresh", "stale", "unknown"},
            )
            self.assertTrue(dataset.get("freshness_policy", {}).get("max_age_hours"))
            if dataset.get("freshness", {}).get("status") in {"stale", "unknown"}:
                self.assertGreater(len(dataset.get("warnings", [])), 0)

    def test_catalog_coverage_present(self):
        for dataset in self.catalog["datasets"]:
            coverage = dataset.get("coverage", {})
            self.assertIn(coverage.get("status"), {"full", "partial", "unknown", "not_applicable"})
            self.assertTrue(coverage.get("summary"))

    def test_catalog_drift_present(self):
        for dataset in self.catalog["datasets"]:
            drift = dataset.get("drift", {})
            self.assertIn(drift.get("status"), {"healthy", "drifted"})
            self.assertTrue(drift.get("summary"))

    def test_manifest_hashes_present(self):
        for artifact in self.manifest["artifacts"]:
            self.assertTrue(artifact["sha256"])
            self.assertGreater(artifact["size_bytes"], 0)
        self.assertEqual(self.manifest["packages"][0]["package_type"], "zip")
        self.assertEqual(self.manifest["packages"][0]["checksum_algorithm"], "sha256")
        self.assertTrue(self.manifest["packages"][0]["checksum_path"].endswith(".sha256"))
        self.assertEqual(
            self.manifest["packages"][0]["verification_command"],
            "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
        )

    def test_publishable_zip_exists_and_contains_bundle(self):
        zip_path = self.normalized_dir / "chile-hub-publishable-bundle.zip"
        checksum_path = self.normalized_dir / "chile-hub-publishable-bundle.zip.sha256"
        if not zip_path.exists():
            # Plan 130: el ZIP es artefacto de build, ya no se versiona; en el
            # checkout de push/PR (sin build) no existe y no es un fallo.
            self.skipTest(
                "el ZIP es artefacto de build (Plan 130); correr make build antes de make test"
            )
        self.assertTrue(zip_path.exists())
        self.assertTrue(checksum_path.exists())
        with zipfile.ZipFile(zip_path) as archive:
            names = set(archive.namelist())
        self.assertIn("data/normalized/hub_status.json", names)
        self.assertIn("data/normalized/hub_bundle.json", names)
        self.assertIn("data/normalized/artifact_manifest.json", names)
        self.assertIn("data/normalized/overview.json", names)

    def test_top_issue_is_persisted_in_shared_artifacts(self):
        self.assertIsNotNone(self.health["top_issue"])
        self.assertEqual(self.health["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, self.health["top_issue_summary"])
        self.assertTrue(self.health["top_issue"]["diagnostic_summary"])
        self.assertTrue(self.health["top_issue"]["source_detail"])
        self.assertIsNotNone(self.bundle["top_issue"])
        self.assertEqual(self.bundle["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, self.bundle["top_issue_summary"])
        self.assertTrue(self.bundle["top_issue"]["diagnostic_summary"])
        self.assertEqual(self.bundle["health"]["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, self.bundle["health"]["top_issue_summary"])
        self.assertTrue(self.bundle["health"]["top_issue"]["diagnostic_summary"])
        self.assertIsNotNone(self.overview["top_issue"])
        self.assertEqual(self.overview["top_issue"]["dataset"], EXPECTED_BUILD_TOP_ISSUE)
        self.assertIn(EXPECTED_BUILD_TOP_ISSUE, self.overview["top_issue_summary"])
        self.assertTrue(self.overview["top_issue"]["diagnostic_summary"])

    def test_top_issue_is_exposed_in_markdown_reports(self):
        self.assertIn(f"- `top_issue`: `{EXPECTED_BUILD_TOP_ISSUE}`", self.overview_markdown)
        self.assertIn(f"- `top_issue`: `{EXPECTED_BUILD_TOP_ISSUE}`", self.pipeline_status_markdown)
        self.assertIn("- `top_issue_reason`:", self.overview_markdown)
        self.assertIn("- `top_issue_reason`:", self.health_markdown)
        self.assertIn("- `top_issue_reason`:", self.pipeline_status_markdown)
        self.assertIn("- `top_issue_action`:", self.overview_markdown)
        self.assertIn("- `top_issue_action`:", self.health_markdown)
        self.assertIn("- `top_issue_action`:", self.pipeline_status_markdown)
        self.assertIn("- `top_issue_summary`:", self.overview_markdown)
        self.assertIn("- `top_issue_summary`:", self.health_markdown)
        self.assertIn("- `top_issue_summary`:", self.pipeline_status_markdown)
        self.assertIn(
            "- `hub_status_json`: `data/normalized/hub_status.json`",
            self.pipeline_status_markdown,
        )
        self.assertIn("- `warning_count`:", self.pipeline_status_markdown or "")

    def test_indicadores_partial_refresh_contract_is_published(self):
        indicadores_catalog = next(
            dataset for dataset in self.catalog["datasets"] if dataset["dataset"] == "indicadores"
        )
        self.assertIn(indicadores_catalog["source_detail"], INDICADORES_RECOVERY_SOURCE_DETAILS)
        self.assertEqual(
            indicadores_catalog["indicator_codes"],
            ["dolar", "euro", "ipc", "uf", "utm"],
        )
        for delivery in indicadores_catalog["indicator_delivery"].values():
            self.assertIn(delivery, INDICADORES_NON_SYNTHETIC_DELIVERY)
        self.assertTrue(indicadores_catalog["notes"])
        self.assertTrue(indicadores_catalog["warnings"])
        provenance = self.bundle["reports"]["provenance_json"]["path"]
        drift = self.bundle["reports"]["drift_json"]["path"]
        self.assertEqual(provenance, "data/normalized/provenance_report.json")
        self.assertEqual(drift, "data/normalized/drift_report.json")


class ChileHubCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Staleness guard (Plan 080): sin él, esta clase pasaba contra
        # artefactos stale — el guard solo se llamaba en 3 de 9 clases.
        _assert_normalized_not_stale()
        cls.health = ChileHub().health()
        cls.hub = ChileHub()

    def run_cli(self, *args):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR)
        return subprocess.run(
            [sys.executable, "-m", "chile_hub", *args],
            cwd=ROOT_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

    def run_cli_raw(self, *args):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR)
        return subprocess.run(
            [sys.executable, "-m", "chile_hub", *args],
            cwd=ROOT_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def run_script(self, script_path):
        return subprocess.run(
            [sys.executable, script_path],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )

    def test_cli_list(self):
        result = self.run_cli("list")
        self.assertEqual(
            result.stdout.strip().splitlines(),
            [
                "regiones",
                "provincias",
                "comunas",
                "comunas_enriquecidas",
                "indicadores",
                "censo_comunal",
                "establecimientos_salud",
                "establecimientos_educacionales",
                "censo_hogares_viviendas",
                "distritos_electorales",
                "finanzas_municipales",
                "resultados_educacionales",
                "indicadores_urbanos_siedu",
                "perfil_territorial_comunal",
                "empresas",
                "pobreza_comunal",
                "consumo_electrico_comunal",
                "partidos_politicos",
                "autoridades_electas",
                "estadisticas_vitales",
                "permisos_edificacion",
                "calidad_aire",
                "precipitaciones_dgac",
            ],
        )

    def test_cli_summary_table(self):
        result = self.run_cli("summary", "--format", "table")
        self.assertIn("chile-hub summary", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("records", result.stdout)
        self.assertIn("comunas", result.stdout)

    def test_cli_path(self):
        result = self.run_cli("path", "comunas", "--output", "parquet")
        self.assertTrue(result.stdout.strip().endswith("data/normalized/comunas.parquet"))

    def test_cli_unknown_dataset_prints_clean_error(self):
        result = self.run_cli_raw("show", "comuna")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Error: Dataset 'comuna' no es válido", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_cli_example(self):
        result = self.run_cli("example", "indicadores", "--kind", "duckdb")
        self.assertIn("data/normalized/indicadores.parquet", result.stdout)

    def test_cli_artifacts(self):
        result = self.run_cli("artifacts", "regiones")
        self.assertIn("data/normalized/regiones.parquet", result.stdout)
        self.assertIn("data/normalized/regiones.json", result.stdout)

    def test_cli_shared_artifacts(self):
        result = self.run_cli(
            "shared-artifacts",
            "--shared-type",
            "hub_health",
            "--artifact-format",
            "json",
        )
        self.assertIn('"shared_type": "hub_health"', result.stdout)
        self.assertIn('"path": "data/normalized/hub_health.json"', result.stdout)

    def test_cli_shared_artifacts_table(self):
        result = self.run_cli(
            "shared-artifacts",
            "--shared-type",
            "hub_health",
            "--artifact-format",
            "json",
            "--output",
            "table",
        )
        self.assertIn("chile-hub shared artifacts", result.stdout)
        self.assertIn("hub_health", result.stdout)
        self.assertIn("data/normalized/hub_health.json", result.stdout)

    def test_cli_reports(self):
        result = self.run_cli("reports")
        self.assertIn('"report_key": "health_json"', result.stdout)
        self.assertIn('"report_key": "status_json"', result.stdout)
        self.assertIn('"report_key": "dataset_status_json"', result.stdout)
        self.assertIn('"report_key": "dataset_changelog_json"', result.stdout)
        self.assertIn('"report_key": "overview_markdown"', result.stdout)

    def test_cli_reports_table(self):
        result = self.run_cli("reports", "--format", "table")
        self.assertIn("chile-hub report index", result.stdout)
        self.assertIn("health_json", result.stdout)
        self.assertIn("status_json", result.stdout)
        self.assertIn("dataset_status_json", result.stdout)
        self.assertIn("overview_markdown", result.stdout)

    def test_cli_dataset_status_and_changelog(self):
        status = self.run_cli("dataset-status")
        changelog = self.run_cli("dataset-changelog")
        self.assertIn(f'"dataset_count": {EXPECTED_DATASET_COUNT}', status.stdout)
        self.assertIn('"dataset": "perfil_territorial_comunal"', status.stdout)
        self.assertIn(f'"dataset_count": {EXPECTED_DATASET_COUNT}', changelog.stdout)
        self.assertIn('"record_count_delta"', changelog.stdout)

    def test_cli_report(self):
        result = self.run_cli("report", "drift_report", "--format", "markdown")
        self.assertIn('"shared_type": "drift_report"', result.stdout)
        self.assertIn('"path": "data/normalized/drift_report.md"', result.stdout)
        overview_result = self.run_cli("report", "overview", "--format", "json")
        self.assertIn('"shared_type": "overview"', overview_result.stdout)
        self.assertIn('"path": "data/normalized/overview.json"', overview_result.stdout)

    def test_cli_inventory(self):
        result = self.run_cli("inventory")
        self.assertIn('"dataset": "comunas"', result.stdout)
        self.assertIn('"published_outputs": [', result.stdout)
        self.assertIn('"artifact_count": 2', result.stdout)
        self.assertIn('"freshness_status":', result.stdout)
        self.assertIn('"coverage_status":', result.stdout)
        self.assertIn('"warning_count":', result.stdout)
        self.assertIn('"drift_status":', result.stdout)
        self.assertIn('"reuse_status":', result.stdout)
        self.assertIn('"degradation_status":', result.stdout)

    def test_cli_inventory_table(self):
        result = self.run_cli("inventory", "--format", "table")
        self.assertIn("chile-hub inventory", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("records", result.stdout)
        self.assertIn("comunas", result.stdout)

    def test_cli_snapshot(self):
        result = self.run_cli("snapshot")
        self.assertIn("chile-hub snapshot", result.stdout)
        self.assertIn(f"status_build: {self.health['overall_status']}", result.stdout)
        self.assertIn("status_current:", result.stdout)
        self.assertIn("current_freshness:", result.stdout)
        self.assertIn(f"top_issue: {_expected_top_issue_dataset(self.hub)}", result.stdout)
        self.assertIn("top_issue_reason:", result.stdout)
        self.assertIn("top_issue_action:", result.stdout)
        self.assertIn("package: data/normalized/chile-hub-publishable-bundle.zip", result.stdout)
        self.assertIn(
            "verify: shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256",
            result.stdout,
        )

    def test_cli_status(self):
        result = self.run_cli("status")
        self.assertIn('"overall_status":', result.stdout)
        self.assertIn('"top_issue": {', result.stdout)
        self.assertIn('"top_issue_summary":', result.stdout)

    def test_cli_status_table(self):
        result = self.run_cli("status", "--format", "table")
        self.assertIn("chile-hub status", result.stdout)
        self.assertIn("overall_status", result.stdout)
        self.assertIn("top_issue", result.stdout)
        self.assertIn("top_issue_summary", result.stdout)

    def test_cli_snapshot_table(self):
        result = self.run_cli("snapshot", "--format", "table")
        self.assertIn("chile-hub snapshot table", result.stdout)
        self.assertIn("build_overall_status", result.stdout)
        self.assertIn("current_overall_status", result.stdout)
        self.assertIn("top_issue", result.stdout)
        self.assertIn("current_fresh", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("validation", result.stdout)
        self.assertIn("build", result.stdout)
        self.assertIn("current", result.stdout)
        self.assertIn("comunas", result.stdout)

    def test_cli_overview(self):
        result = self.run_cli("overview")
        self.assertIn('"overall_status":', result.stdout)
        self.assertIn('"top_issue": {', result.stdout)
        self.assertIn('"shared_artifact_count":', result.stdout)
        self.assertIn('"primary_package": {', result.stdout)
        self.assertIn(
            '"verification_command": "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256"',
            result.stdout,
        )
        self.assertIn('"report_keys":', result.stdout)

    def test_cli_overview_table(self):
        result = self.run_cli("overview", "--format", "table")
        self.assertIn("chile-hub overview", result.stdout)
        self.assertIn("build_overall_status", result.stdout)
        self.assertIn("current_overall_status", result.stdout)
        self.assertIn("top_issue", result.stdout)
        self.assertIn("top_issue_reason", result.stdout)
        self.assertIn("top_issue_action", result.stdout)
        self.assertIn("top_issue_summary", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("validation", result.stdout)
        self.assertIn("indicadores", result.stdout)

    def test_cli_health(self):
        result = self.run_cli("health")
        self.assertIn('"overall_status":', result.stdout)
        self.assertIn(f'"dataset_count": {EXPECTED_DATASET_COUNT}', result.stdout)
        self.assertIn('"review_terms_count":', result.stdout)
        self.assertIn('"partial_coverage_count":', result.stdout)
        self.assertIn('"drifted_count":', result.stdout)

    def test_cli_health_table(self):
        result = self.run_cli("health", "--format", "table")
        self.assertIn("chile-hub health", result.stdout)
        self.assertIn(f"overall={self.health['overall_status']}", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("severity", result.stdout)
        self.assertIn("mode", result.stdout)

    def test_pipeline_status_script_text(self):
        result = self.run_script("scripts/pipeline_status.py")
        self.assertIn("chile-hub pipeline status", result.stdout)
        self.assertIn(f"top_issue: {EXPECTED_BUILD_TOP_ISSUE}", result.stdout)
        self.assertIn("top_issue_reason:", result.stdout)
        self.assertIn("top_issue_action:", result.stdout)
        self.assertIn("hub_status_json: data/normalized/hub_status.json", result.stdout)

    def test_cli_bundle(self):
        result = self.run_cli("bundle")
        self.assertIn('"overall_status":', result.stdout)
        self.assertIn('"shared_artifacts"', result.stdout)
        self.assertIn('"reports"', result.stdout)

    def test_cli_freshness_audit_table(self):
        result = self.run_cli("freshness-audit", "--format", "table")
        self.assertIn("chile-hub freshness audit", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("build", result.stdout)
        self.assertIn("indicadores", result.stdout)

    def test_cli_runtime_status(self):
        result = self.run_cli("runtime-status")
        self.assertIn('"build_overall_status":', result.stdout)
        self.assertIn('"current_overall_status":', result.stdout)
        self.assertIn('"top_issue": {', result.stdout)
        self.assertIn('"checked_at_utc":', result.stdout)
        self.assertIn('"dataset": "indicadores"', result.stdout)

    def test_cli_runtime_status_table(self):
        result = self.run_cli("runtime-status", "--format", "table")
        self.assertIn("chile-hub runtime status", result.stdout)
        self.assertIn("build=", result.stdout)
        self.assertIn("current=", result.stdout)
        self.assertIn("top_issue_reason=", result.stdout)
        self.assertIn("top_issue_action=", result.stdout)
        self.assertIn("top_issue_summary=", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("severity", result.stdout)
        self.assertIn("indicadores", result.stdout)

    def test_cli_top_issue(self):
        result = self.run_cli("top-issue")
        live_dataset = _expected_top_issue_dataset(self.hub)
        self.assertIn(f'"dataset": "{live_dataset}"', result.stdout)
        top_issue = self.hub.top_issue()
        self.assertIsNotNone(top_issue)
        self.assertEqual(top_issue["dataset"], live_dataset)
        self.assertIn(f'"drift_status": "{top_issue["drift_status"]}"', result.stdout)

    def test_cli_top_issue_text(self):
        result = self.run_cli("top-issue", "--format", "text")
        self.assertIn("chile-hub top issue", result.stdout)
        live_top_issue = _expected_top_issue_dataset(self.hub)
        self.assertIn(f"dataset={live_top_issue}", result.stdout)
        self.assertIn(live_top_issue, result.stdout)
        self.assertIn("reason=", result.stdout)
        self.assertIn("action=", result.stdout)

    def test_cli_top_issue_table(self):
        result = self.run_cli("top-issue", "--format", "table")
        self.assertIn("chile-hub top issue", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn(_expected_top_issue_dataset(self.hub), result.stdout)

    def test_cli_packages(self):
        result = self.run_cli("packages")
        self.assertIn('"package_type": "zip"', result.stdout)
        self.assertIn('"path": "data/normalized/chile-hub-publishable-bundle.zip"', result.stdout)
        self.assertIn('"checksum_algorithm": "sha256"', result.stdout)
        self.assertIn(
            '"verification_command": "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256"',
            result.stdout,
        )

    def test_cli_packages_table(self):
        result = self.run_cli("packages", "--format", "table")
        self.assertIn("chile-hub packages", result.stdout)
        self.assertIn("package_type", result.stdout)
        self.assertIn("data/normalized/chile-hub-publishable-bundle.zip", result.stdout)

    def test_cli_package(self):
        result = self.run_cli("package")
        self.assertIn('"package_type": "zip"', result.stdout)

    def test_cli_verify_package(self):
        result = self.run_cli("verify-package")
        self.assertIn('"checksum_algorithm": "sha256"', result.stdout)
        self.assertIn(
            '"checksum_path": "data/normalized/chile-hub-publishable-bundle.zip.sha256"',
            result.stdout,
        )
        self.assertIn(
            '"verification_command": "shasum -a 256 -c data/normalized/chile-hub-publishable-bundle.zip.sha256"',
            result.stdout,
        )

    def test_cli_redistribution(self):
        result = self.run_cli("redistribution")
        self.assertIn('"review_terms_count":', result.stdout)
        self.assertIn('"dataset": "indicadores"', result.stdout)

    def test_cli_redistribution_table(self):
        result = self.run_cli("redistribution", "--format", "table")
        self.assertIn("chile-hub redistribution", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("status", result.stdout)
        self.assertIn("indicadores", result.stdout)

    def test_cli_provenance(self):
        result = self.run_cli("provenance")
        self.assertIn('"live_count":', result.stdout)
        self.assertIn('"source_name":', result.stdout)

    def test_cli_provenance_table(self):
        result = self.run_cli("provenance", "--format", "table")
        self.assertIn("chile-hub provenance", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("source", result.stdout)
        self.assertIn("comunas", result.stdout)

    def test_cli_drift(self):
        result = self.run_cli("drift")
        self.assertIn('"drifted_count":', result.stdout)
        self.assertIn('"coverage_status":', result.stdout)

    def test_cli_drift_table(self):
        result = self.run_cli("drift", "--format", "table")
        self.assertIn("chile-hub drift", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("drift", result.stdout)
        self.assertIn("mode", result.stdout)
        self.assertIn("indicadores", result.stdout)

    def test_cli_export(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "regiones_export.csv")
            result = self.run_cli("export", "regiones", "--format", "csv", "--output", out_file)
            self.assertIn("exportado exitosamente", result.stdout)
            self.assertTrue(os.path.exists(out_file))
            with open(out_file, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("codigo_region", content)

    def test_cli_check_sources(self):
        # Sin red real (Plan 080): el subprocess carga un sitecustomize que
        # parchea requests.head antes de que chile_hub lo importe — el CLI
        # solo prueba el formato de salida, la liveness la cubre
        # source-urls.yml semanalmente.
        import subprocess as _subprocess
        import sys as _sys

        sitecustomize = (
            "import datetime\n"
            "from unittest.mock import MagicMock\n"
            "import requests\n"
            "def _fake(url, **kwargs):\n"
            "    r = MagicMock(status_code=200, elapsed=datetime.timedelta(milliseconds=5))\n"
            "    r.close = lambda: None\n"
            "    return r\n"
            "requests.head = _fake\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "sitecustomize.py").write_text(sitecustomize, encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONPATH"] = f"{tmpdir}{os.pathsep}{SRC_DIR}"
            result = _subprocess.run(
                [
                    _sys.executable,
                    "-m",
                    "chile_hub",
                    "check-sources",
                    "--timeout",
                    "2",
                    "--format",
                    "table",
                ],
                cwd=ROOT_DIR,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
        self.assertIn("chile-hub check-sources", result.stdout)
        self.assertIn("dataset", result.stdout)
        self.assertIn("status", result.stdout)

    def test_cli_cross(self):
        result = self.run_cli("cross", "comunas", "censo_comunal", "--format", "json")
        self.assertIn("comunas_nombre_comuna", result.stdout)
        self.assertIn("censo_comunal_poblacion_censada", result.stdout)

    def test_cli_search(self):
        result = self.run_cli("search", "salud")
        self.assertIn("establecimientos_salud", result.stdout)

    def test_cli_search_source(self):
        result = self.run_cli("search", "--source", "INE")
        self.assertGreater(len(result.stdout.strip()), 0)

    def test_cli_search_maturity(self):
        result = self.run_cli("search", "--maturity", "stable")
        self.assertGreater(len(result.stdout.strip()), 0)

    def test_cli_validate_dataset_ok(self):
        """Valida que chile-hub validate comunas (sin path) funcione."""
        result = self.run_cli("validate", "comunas")
        self.assertIn('"status": "ok"', result.stdout)

    def test_cli_validate_dataset_error(self):
        """Valida que chile-hub validate no_existe muestre error."""
        result = self.run_cli_raw("validate", "no_existe")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no es válido", result.stderr)

    def test_cli_validate_ok(self):
        import polars as pl

        with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
            csv_path = f.name
            pl.DataFrame(
                {
                    "codigo_comuna": ["01101"],
                    "nombre_comuna": ["Iquique"],
                    "codigo_provincia": ["011"],
                    "codigo_region": ["01"],
                    "nombre_comuna_clean": ["iquique"],
                }
            ).write_csv(csv_path)
        try:
            result = self.run_cli("validate", csv_path, "--dataset", "comunas")
            self.assertIn('"status": "ok"', result.stdout)
        finally:
            os.unlink(csv_path)

    def test_cli_validate_error(self):
        import polars as pl

        with tempfile.NamedTemporaryFile(suffix=".csv", mode="w", delete=False) as f:
            csv_path = f.name
            pl.DataFrame(
                {
                    "codigo_comuna": ["01101"],
                }
            ).write_csv(csv_path)
        try:
            result = self.run_cli_raw("validate", csv_path, "--dataset", "comunas")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Columnas requeridas faltantes", result.stdout)
        finally:
            os.unlink(csv_path)

    def test_cli_health_exit_code(self):
        # Solo verifica que no crashea (exit code depende del estado real)
        result = self.run_cli_raw("health", "--exit-code", "--format", "json")
        self.assertIn("overall_status", result.stdout)


class WorkflowContractTests(unittest.TestCase):
    CRITICAL_STEP_NAMES_IN_ORDER: ClassVar[list[str]] = [
        "Extract source data (conditional)",
        "Build outputs",
        "Verify pipeline artifacts",
        "Run unit and contract tests",
        "Generate pipeline status",
        "Publish job summary",
        "Upload generated pipeline output",
        "Download generated pipeline output",
        "Verify landing page",
        "Download verified pipeline output",
        "Commit refreshed artifacts",
    ]

    @classmethod
    def setUpClass(cls):
        cls.workflow_text = (ROOT_DIR / ".github" / "workflows" / "pipeline-check.yml").read_text()
        cls.release_workflow_text = (
            ROOT_DIR / ".github" / "workflows" / "pypi-release.yml"
        ).read_text()
        cls.codeql_workflow_text = (ROOT_DIR / ".github" / "workflows" / "codeql.yml").read_text()
        cls.lgtm_text = (ROOT_DIR / "lgtm.yml").read_text()
        cls.monthly_workflow_text = (
            ROOT_DIR / ".github" / "workflows" / "monthly-scrape.yml"
        ).read_text()
        cls.workflow_lines = cls.workflow_text.splitlines()
        cls.step_names = []

        for line in cls.workflow_lines:
            stripped = line.strip()
            if stripped.startswith("- name: "):
                cls.step_names.append(stripped.removeprefix("- name: "))

    def assertSequenceContainsOrderedSubsequence(self, actual, expected):
        positions = []
        for item in expected:
            self.assertIn(item, actual)
            positions.append(actual.index(item))
        self.assertEqual(
            positions,
            sorted(positions),
            msg=f"Expected ordered subsequence {expected}, got positions {positions} in {actual}",
        )

    def test_pipeline_check_workflow_uses_split_bounded_jobs(self):
        for job in (
            "quality:",
            "docs-autosync:",
            "build-and-test:",
            "package-quality:",
            "landing:",
            "sync-coverage-badge:",
            "publish:",
            # Plan 109: alerta de schedule roto (issue fijo + anotaciones).
            "notify-schedule-failure:",
        ):
            self.assertIn(job, self.workflow_text)
        self.assertEqual(self.workflow_text.count("timeout-minutes:"), 8)
        self.assertIn("concurrency:", self.workflow_text)

    def test_pipeline_check_workflow_uses_one_generated_output_artifact(self):
        self.assertIn("PIPELINE_ARTIFACT: pipeline-output-${{ github.run_id }}", self.workflow_text)
        # El artifact incluye data/normalized + los derivados del build
        # (index/app) para que el publish los adopte frescos (P1 de la review
        # del PR #77). README.md no viaja: no depende de los datos y el publish
        # no lo adopta (plan 109).
        self.assertIn("data/normalized/", self.workflow_text)
        self.assertIn("index.html\n            app.js", self.workflow_text)
        self.assertNotIn("README.md\n            index.html", self.workflow_text)
        self.assertEqual(self.workflow_text.count("name: ${{ env.PIPELINE_ARTIFACT }}"), 4)
        self.assertNotIn("data/normalized/hub_status.json\n", self.workflow_text)
        # The fourth consumer only synchronizes the verified coverage badge
        # on successful main pushes, never the smoke-test dataset bundle.
        badge_job = self.workflow_text.split("\n  sync-coverage-badge:", 1)[1].split(
            "\n  publish:", 1
        )[0]
        self.assertIn("needs: [build-and-test, package-quality, landing]", badge_job)
        self.assertIn("github.event_name == 'push'", badge_job)
        self.assertIn("group: bot-writes-main", badge_job)
        self.assertIn('provenance.get("source_sha")', badge_job)
        self.assertIn('provenance.get("source_run_id")', badge_job)
        self.assertIn("git add -- data/normalized/coverage_badge.json", badge_job)
        self.assertNotIn("git add --all data/normalized", badge_job)

    def test_pipeline_check_workflow_has_guarded_least_privilege_publication(self):
        self.assertIn("permissions:\n  contents: read", self.workflow_text)
        self.assertIn("contents: write", self.workflow_text)
        self.assertIn("python scripts/verify_pipeline.py", self.workflow_text)
        self.assertIn("profile=publication", self.workflow_text)
        self.assertIn("profile=readiness", self.workflow_text)
        self.assertIn(
            "github.event_name == 'schedule' || inputs.publish == true", self.workflow_text
        )
        self.assertIn("chore(data): daily refresh [skip ci]", self.workflow_text)

    def test_all_workflows_pin_third_party_actions(self):
        """Todo `uses:` de terceros, en cualquier workflow, va a SHA completo.

        Regresión (PR #163 / ADR-024): este barrido cubría solo
        pipeline-check.yml y el prefijo `actions/`, así que
        `codecov/codecov-action@v7` (sin pin) quedó sin señal. El valor del
        pin vive únicamente en el workflow; los guardrails verifican el
        invariante (40 hex), nunca un SHA concreto.
        """
        workflows = sorted((ROOT_DIR / ".github" / "workflows").glob("*.yml"))
        self.assertTrue(workflows, "No se encontraron workflows bajo .github/workflows/.")
        missing_pin, missing_comment = [], []
        for workflow in workflows:
            for line in workflow.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped.startswith("uses: "):
                    continue
                target = stripped.split("uses: ", 1)[1].split()[0]
                if target.startswith("./"):
                    continue  # workflow reutilizable local: no aplica pin
                revision = target.rsplit("@", 1)[-1]
                if not re.fullmatch(r"[0-9a-f]{40}", revision):
                    missing_pin.append(f"{workflow.name}: {target}")
                elif " # v" not in stripped:
                    missing_comment.append(f"{workflow.name}: {target}")
        self.assertEqual(missing_pin, [], "Uses sin SHA completo: " + "; ".join(missing_pin))
        self.assertEqual(
            missing_comment, [], "Uses sin comentario de versión: " + "; ".join(missing_comment)
        )

    def test_pipeline_check_workflow_orders_critical_steps_consistently(self):
        self.assertSequenceContainsOrderedSubsequence(
            self.step_names,
            self.CRITICAL_STEP_NAMES_IN_ORDER,
        )

    def test_pipeline_check_workflow_builds_installable_package_matrix(self):
        # Plan 095 + Plan 128: floor >=3.11, soporte 3.15 (3.10 EOL 2026-10-31 +
        # fork pandas 2.3.3/3.0.3 en el lock). La matriz ya no incluye 3.10 a
        # propósito y añade 3.15 para forward-compat.
        self.assertIn(
            'python-version: ["3.11", "3.12", "3.13", "3.14", "3.15"]', self.workflow_text
        )
        self.assertNotIn('"3.10"', self.workflow_text)
        self.assertNotIn('"3.10"', self.workflow_text)
        self.assertIn("uv build", self.workflow_text)
        # ADR-024: twine corre desde el lock (twine==7.0.0 del dev-pin), no
        # con `uvx` sin versión que resolvía latest en cada corrida.
        self.assertIn("uv run --frozen --extra dev twine check dist/*", self.workflow_text)
        self.assertIn(
            'python -c "from chile_hub import ChileHub; print(ChileHub)"', self.workflow_text
        )
        self.assertIn("chile-hub cache status", self.workflow_text)

    def test_pypi_release_workflow_uses_trusted_publishing_and_release_assets(self):
        self.assertIn("id-token: write", self.release_workflow_text)
        self.assertIn("python -m semantic_release version --skip-build", self.release_workflow_text)
        self.assertIn(
            "steps.semantic-release.outputs.released == 'true'", self.release_workflow_text
        )
        self.assertIn("pypa/gh-action-pypi-publish", self.release_workflow_text)
        self.assertIn(
            "data/normalized/chile-hub-publishable-bundle.zip", self.release_workflow_text
        )
        self.assertIn("dataset_catalog.json", self.release_workflow_text)
        self.assertNotIn(
            'gh release create "$tag" --notes "Release $tag" || true', self.release_workflow_text
        )
        self.assertIn('gh release view "$tag"', self.release_workflow_text)

    def test_pipeline_artifact_records_publication_provenance(self):
        self.assertIn("pipeline_artifact_provenance.json", self.workflow_text)
        self.assertIn('"verification_profile": profile', self.workflow_text)
        self.assertIn('"require_live": profile == "publication"', self.workflow_text)
        self.assertIn('"source_run_event": "${{ github.event_name }}"', self.workflow_text)
        self.assertIn(
            "Readiness profile: this run may pass with fallback or sample data.", self.workflow_text
        )
        self.assertIn("Publication profile: live-source gates are enforced", self.workflow_text)

    def test_data_snapshot_requires_publication_grade_artifact(self):
        self.assertIn("pipeline_artifact_provenance.json", self.release_workflow_text)
        self.assertIn(
            "python scripts/verify_pipeline.py --profile release", self.release_workflow_text
        )
        self.assertIn("steps.pipeline-assets.outputs.ready == 'true'", self.release_workflow_text)
        self.assertIn("no se crea un snapshot data-* nuevo", self.release_workflow_text)
        self.assertIn("prepare_data_snapshot.py", self.release_workflow_text)

    def test_pypi_release_keeps_uv_lock_in_release_commit(self):
        self.assertIn("--no-commit --no-tag --no-push --no-vcs-release", self.release_workflow_text)
        self.assertIn("uv lock", self.release_workflow_text)
        self.assertIn("uv lock --locked", self.release_workflow_text)
        self.assertIn("python scripts/sync_release_artifact_version.py", self.release_workflow_text)
        self.assertIn("python scripts/sync_docs.py --version-only", self.release_workflow_text)
        # Fix/write-races: el commit del release ya NO incluye data/normalized
        # ni index/app — la data de main la escribe solo el publish diario.
        self.assertIn(
            "git add CHANGELOG.md pyproject.toml uv.lock README.md", self.release_workflow_text
        )
        self.assertNotIn("data/normalized/ README.md index.html app.js", self.release_workflow_text)

    def test_monthly_scrape_uses_project_extras_not_dependency_groups(self):
        # 2 → 1 el 2026-09-15: delincuencia_comunal degradado a rejected,
        # su job CEAD salió del workflow; solo queda el job SINIM.
        self.assertNotIn("uv sync --group dev", self.monthly_workflow_text)
        self.assertEqual(
            self.monthly_workflow_text.count("uv sync --extra pipeline --extra dev"), 1
        )
        self.assertEqual(self.monthly_workflow_text.count("uv lock --locked"), 1)
        self.assertIn("Validate SINIM staging output", self.monthly_workflow_text)
        self.assertNotIn("uv run make build", self.monthly_workflow_text)
        self.assertNotIn("git add --ignore-missing", self.monthly_workflow_text)
        self.assertEqual(
            self.monthly_workflow_text.count('[ -e "$path" ] && git add -f "$path"'), 1
        )

    def test_codeql_python_analysis_uses_no_build_mode(self):
        self.assertIn("languages: python", self.codeql_workflow_text)
        self.assertIn("build-mode: none", self.codeql_workflow_text)
        self.assertIn(
            "CODEQL_EXTRACTOR_PYTHON_OPTION_PYTHON_EXECUTABLE_NAME: python3",
            self.codeql_workflow_text,
        )
        self.assertIn("Provide Python 2 legacy probe shim", self.codeql_workflow_text)
        self.assertIn("python_setup:", self.lgtm_text)
        self.assertIn("version: 3", self.lgtm_text)

    def test_testpypi_workflow_smoke_tests_installed_console_script(self):
        testpypi_text = (ROOT_DIR / ".github" / "workflows" / "testpypi.yml").read_text()
        self.assertIn("repository-url: https://test.pypi.org/legacy/", testpypi_text)
        self.assertIn("uv build", testpypi_text)
        self.assertIn("from chile_hub import ChileHub", testpypi_text)
        self.assertIn("chile-hub --help", testpypi_text)


class MakefileContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.makefile_text = (ROOT_DIR / "Makefile").read_text()

    def test_clean_publishable_uses_manifest_driven_cleanup(self):
        self.assertIn("clean-publishable:", self.makefile_text)
        self.assertIn("scripts/package_publishable_bundle.py --clean", self.makefile_text)
        self.assertNotIn("rm -f data/normalized/*.json", self.makefile_text)
        self.assertNotIn("rm -f data/normalized/*.parquet", self.makefile_text)


# ── Dataset enum tests ─────────────────────────────────────────────────────


class DatasetEnumTests(unittest.TestCase):
    """Tests para el enum Dataset en src/chile_hub/datasets.py."""

    def test_members_are_strings(self):
        from src.chile_hub.datasets import Dataset

        for member in Dataset:
            self.assertIsInstance(member.value, str)
            self.assertIsInstance(member, str)

    def test_from_string_exact(self):
        from src.chile_hub.datasets import Dataset

        self.assertIs(Dataset.from_string("comunas"), Dataset.COMUNAS)
        self.assertIs(Dataset.from_string("regiones"), Dataset.REGIONES)
        self.assertIs(Dataset.from_string("empresas"), Dataset.EMPRESAS)

    def test_from_string_with_typo_suggests(self):
        from src.chile_hub.datasets import Dataset

        with self.assertRaises(ValueError) as ctx:
            Dataset.from_string("comuna")
        self.assertIn("Quizás quisiste decir 'comunas'", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx:
            Dataset.from_string("indicadore")
        self.assertIn("Quizás quisiste decir 'indicadores'", str(ctx.exception))

    def test_from_string_unknown_raises(self):
        from src.chile_hub.datasets import Dataset

        with self.assertRaises(ValueError):
            Dataset.from_string("no_existe")

    def test_values_match_catalog(self):
        import json
        from pathlib import Path

        from src.chile_hub.datasets import Dataset

        # El enum sigue el catálogo de configuración del código actual.
        # data/normalized/dataset_catalog.json es el último snapshot de datos
        # publicado y puede estar legítimamente una publicación por detrás del registro.
        catalog_path = Path("data/dataset_catalog_config.json")
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        catalog_ids = set(catalog)
        registry = json.loads(Path("data/source_registry.json").read_text(encoding="utf-8"))
        published = {
            entry["dataset"]
            for entry in registry
            if entry["publication_track"] == "stable_publishable"
        }

        vals = Dataset.values()
        # El enum cubre todas las capas estables; conserva algunos nombres
        # históricos aunque ahora sean candidatos. No contiene candidatos
        # nuevos sin API (geometría, delincuencia, autoridades locales).
        self.assertTrue(published <= set(vals))
        self.assertTrue(set(vals) <= catalog_ids)
        self.assertIn("comunas", vals)
        self.assertIn("regiones", vals)
        self.assertIn("empresas", vals)

    def test_all_datasets_have_corresponding_contract(self):
        from pathlib import Path

        from src.chile_hub.datasets import Dataset

        contracts_dir = Path(__file__).resolve().parents[1] / "contracts" / "datasets"
        for member in Dataset:
            contract_path = contracts_dir / f"{member.value}.schema.json"
            self.assertTrue(
                contract_path.exists(),
                f"Dataset '{member.value}' no tiene contrato en {contract_path}",
            )

    def test_load_polars_with_enum(self):
        from src.chile_hub.datasets import Dataset

        hub = self._get_hub()
        df = hub.load_polars(Dataset.COMUNAS)
        self.assertGreater(df.height, 0)
        self.assertIn("codigo_comuna", df.columns)

    def test_load_polars_with_enum_validate(self):
        from src.chile_hub.datasets import Dataset

        hub = self._get_hub()
        df = hub.load_polars(Dataset.COMUNAS, validate=True)
        self.assertGreater(df.height, 0)

    def test_get_dataset_with_enum(self):
        from src.chile_hub.datasets import Dataset

        hub = self._get_hub()
        meta = hub.get_dataset(Dataset.COMUNAS)
        self.assertEqual(meta["dataset"], "comunas")

    def test_cross_view_with_enum(self):
        from src.chile_hub.datasets import Dataset

        hub = self._get_hub()
        df = hub.cross_view([Dataset.COMUNAS, Dataset.CENSO_COMUNAL])
        self.assertGreater(df.height, 0)

    def _get_hub(self):
        from src.chile_hub import ChileHub

        return ChileHub()


class ChileHubCliDispatchTests(unittest.TestCase):
    """Plan 132d (auditoría 2026-10-13): el dispatch de `_main` se cubre
    in-process — antes era `# pragma: no cover` y solo smoke por subprocess."""

    def _run_main(self, argv):
        import contextlib
        import io

        from chile_hub import cli

        stdout = io.StringIO()
        exit_code = None
        with contextlib.redirect_stdout(stdout):
            try:
                cli._main(argv)
            except SystemExit as exc:
                exit_code = exc.code
        return exit_code, stdout.getvalue()

    def test_version_returns_without_hub(self):
        exit_code, output = self._run_main(["version"])
        self.assertIsNone(exit_code)
        self.assertTrue(output.strip())

    def test_list_dispatches_to_hub(self):
        exit_code, output = self._run_main(["list"])
        self.assertIsNone(exit_code)
        self.assertIn("comunas", output.splitlines())

    def test_summary_json_is_parseable(self):
        exit_code, output = self._run_main(["summary", "--format", "json"])
        self.assertIsNone(exit_code)
        payload = json.loads(output)
        self.assertIsInstance(payload, list)

    def test_unknown_command_exits_2(self):
        exit_code, _ = self._run_main(["no-existe"])
        self.assertEqual(exit_code, 2)

    def test_resolve_coords_help_exits_0(self):
        """Plan 142 Step 3: `resolve-coords --help` sale con código 0."""
        exit_code, output = self._run_main(["resolve-coords", "--help"])
        self.assertEqual(exit_code, 0)
        self.assertIn("LAT,LON", output)

    def test_resolve_coords_dispatches_parsed_floats(self):
        """Plan 142 Step 3: el CLI parsea "LAT,LON" y delega en hub.resolve_by_coords (mock, sin red)."""
        from chile_hub import cli

        df = pl.DataFrame(
            {
                "input_lat": [-33.4489],
                "input_lon": [-70.6693],
                "codigo_comuna": ["13101"],
                "nombre_comuna": ["Santiago"],
                "matched": [True],
            }
        )
        with patch.object(cli, "ChileHub") as mock_hub_cls:
            mock_hub_cls.return_value.resolve_by_coords.return_value = df
            # `--`: las coordenadas empiezan con `-` y argparse las tomaría por flags.
            exit_code, _ = self._run_main(["resolve-coords", "--", "-33.4489,-70.6693"])
        self.assertIsNone(exit_code)
        mock_hub_cls.return_value.resolve_by_coords.assert_called_once_with([(-33.4489, -70.6693)])

    def test_resolve_coords_invalid_format_raises_clean_error(self):
        """Un par malformado levanta ChileHubError (error limpio, sin traceback)."""
        from chile_hub.exceptions import ChileHubError

        with self.assertRaises(ChileHubError):
            self._run_main(["resolve-coords", "no-es-coordenada"])


class EntryPointTests(unittest.TestCase):
    """Smoke tests para puntos de entrada y código de inicialización."""

    def test_module_main_executable(self):
        """python -m chile_hub --help ejecuta sin errores."""
        result = subprocess.run(
            [sys.executable, "-m", "chile_hub", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("chile-hub", result.stdout)

    def test_get_version_fallback_to_hardcoded(self):
        """_get_version retorna '0.0.0' cuando pyproject.toml no existe
        e importlib.metadata.version lanza PackageNotFoundError."""
        from importlib.metadata import PackageNotFoundError
        from pathlib import Path as _Path

        from src.chile_hub.__init__ import _get_version

        with (
            patch.object(_Path, "is_file", return_value=False),
            patch(
                "importlib.metadata.version",
                side_effect=PackageNotFoundError("package not found"),
            ),
        ):
            version = _get_version()
            self.assertEqual(version, "0.0.0")

    def test_chile_hub_key_error_empty_args(self):
        """_ChileHubKeyError sin args produce string vacío."""
        from src.chile_hub.exceptions import _ChileHubKeyError

        error = _ChileHubKeyError()
        self.assertEqual(str(error), "")

    def test_chile_hub_key_error_with_message(self):
        """_ChileHubKeyError con mensaje produce el mensaje."""
        from src.chile_hub.exceptions import _ChileHubKeyError

        error = _ChileHubKeyError("dataset no encontrado")
        self.assertEqual(str(error), "dataset no encontrado")


class ChileHubConstructorTests(unittest.TestCase):
    """Edge cases del constructor ChileHub."""

    def test_rejects_both_catalog_path_and_data_dir(self):
        """catalog_path + data_dir simultáneos lanza ValueError."""
        from chile_hub import ChileHub

        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            ChileHub(catalog_path=Path(tmp) / "catalog.json", data_dir=tmp)

    def test_falls_back_to_data_manager_when_no_catalog(self):
        """Usa el catálogo empaquetado cuando no hay data_dir ni catalog_path explícito."""
        from chile_hub import ChileHub

        hub = ChileHub()
        self.assertIsNotNone(hub.catalog)
        self.assertIn("dataset_count", hub.catalog)

    def test_constructor_with_explicit_catalog_path(self):
        """Constructor acepta catalog_path directo a un JSON de catálogo."""
        from chile_hub import ChileHub

        with tempfile.TemporaryDirectory() as tmp:
            import json

            cat = {"datasets": [], "dataset_count": 0}
            cat_path = Path(tmp) / "catalog.json"
            cat_path.write_text(json.dumps(cat))
            hub = ChileHub(catalog_path=str(cat_path))
            self.assertEqual(hub.catalog, cat)

    def test_format_available_with_values(self):
        """_format_available sugiere datasets disponibles."""
        from src.chile_hub.core import _format_available

        result = _format_available(["comunas", "regiones", "provincias"], "comunas")
        self.assertIn("Disponibles", result)

    def test_format_available_exact_match(self):
        """_format_available sin match sugiere valores cercanos."""
        from src.chile_hub.core import _format_available

        result = _format_available(["comuna", "comunas_enriquecidas"], "comunas")
        self.assertIn("Quizas", result)

    def test_format_available_empty_values(self):
        """_format_available con lista vacía."""
        from src.chile_hub.core import _format_available

        result = _format_available([], "x")
        self.assertIn("Disponibles", result)


class ChileHubReportTablesTests(unittest.TestCase):
    """Tests de smoke para métodos de tabla de reportes."""

    @classmethod
    def setUpClass(cls):
        _assert_normalized_not_stale()
        cls.hub = ChileHub()

    def test_freshness_audit_table_output(self):
        table = self.hub.freshness_audit_table()
        self.assertIn("chile-hub freshness audit", table)
        self.assertIn("dataset", table)

    def test_redistribution_table_output(self):
        table = self.hub.redistribution_table()
        self.assertIn("chile-hub", table)

    def test_provenance_table_output(self):
        table = self.hub.provenance_table()
        self.assertIn("chile-hub", table)

    def test_drift_table_output(self):
        table = self.hub.drift_table()
        self.assertIn("chile-hub", table)

    def test_overview_table_output(self):
        table = self.hub.overview_table()
        self.assertIn("chile-hub", table)


class DgacDatasetApiRegistrationTests(unittest.TestCase):
    def test_dgac_is_a_typed_public_dataset_identifier(self):
        from chile_hub.datasets import Dataset
        from src.chile_hub.core import _resolve_dataset_name

        self.assertEqual(Dataset.PRECIPITACIONES_DGAC.value, "precipitaciones_dgac")
        self.assertEqual(_resolve_dataset_name("precipitaciones_dgac"), "precipitaciones_dgac")


if __name__ == "__main__":
    import pytest

    sys.exit(pytest.main(sys.argv))
