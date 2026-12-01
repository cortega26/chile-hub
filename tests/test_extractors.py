import ast
import contextlib
import datetime
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

import polars as pl

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from unittest.mock import MagicMock, patch

import openpyxl
from requests import HTTPError

from src.extractors import (
    autoridades_electas_extractor,
    autoridades_locales_extractor,
    bcentral_extractor,
    calidad_aire_extractor,
    censo_extractor,
    censo_hogares_viviendas_extractor,
    electoral_extractor,
    estadisticas_vitales_extractor,
    geometria_comunal_extractor,
    mineduc_establecimientos_extractor,
    mineduc_resultados_extractor,
    partidos_politicos_extractor,
    permisos_edificacion_extractor,
    res_extractor,
    salud_extractor,
    siedu_extractor,
    sinim_finanzas_extractor,
    subdere_extractor,
)
from src.extractors.base import (
    BaseExtractor,
    write_raw_snapshot_atomic,
    write_staging_csv_atomic,
)
from src.extractors.ine_ipc import IneIpcReading

# ROOT_DIR is defined above


class _MinimalExtractor(BaseExtractor):
    @property
    def dataset_name(self):
        return "test_dataset"

    def fetch(self, **kwargs):
        return {"records": [{"id": 1}]}

    def normalize(self, raw_data):
        return raw_data["records"]

    def validate(self, df, metadata):
        return {"valid": True, "record_count": len(df), "issues": []}

    def write_staging(self, df, metadata):
        raise AssertionError("write_staging no debe ejecutarse durante dry_run")


BCN_FIXTURE = {
    "features": [
        {
            "attributes": {
                "nom_reg": "Tarapaca",
                "nom_prov": "Iquique",
                "nom_com": "Iquique",
                "cod_comuna": 1101,
                "codregion": 1,
            }
        },
        {
            "attributes": {
                "nom_reg": "Tarapaca",
                "nom_prov": "Iquique",
                "nom_com": "Alto Hospicio",
                "cod_comuna": 1107,
                "codregion": 1,
            }
        },
    ]
}


def mock_response(payload, status_code=200):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload
    response.__enter__.return_value = response
    if status_code >= 400:
        response.raise_for_status.side_effect = HTTPError(f"HTTP {status_code}")
    return response


def _write_censo_workbook(path: Path) -> None:
    workbook = openpyxl.Workbook()
    sheet_totals = workbook.active
    sheet_totals.title = "2"
    sheet_age = workbook.create_sheet("4")
    sheet_totals.append([])
    sheet_age.append([])
    sheet_totals.cell(row=6, column=1, value=1)
    sheet_totals.cell(row=6, column=2, value="Tarapaca")
    sheet_totals.cell(row=6, column=3, value=11)
    sheet_totals.cell(row=6, column=4, value="Iquique")
    sheet_totals.cell(row=6, column=5, value=1101)
    sheet_totals.cell(row=6, column=6, value="Iquique")
    sheet_totals.cell(row=6, column=7, value=100)
    sheet_totals.cell(row=6, column=8, value=48)
    sheet_totals.cell(row=6, column=9, value=52)
    sheet_totals.cell(row=6, column=10, value=92.3)

    age_rows = [
        ("0 a 4", 10),
        ("15 a 19", 20),
        ("30 a 34", 25),
        ("45 a 49", 30),
        ("65 a 69", 15),
    ]
    for offset, (label, value) in enumerate(age_rows, start=6):
        sheet_age.cell(row=offset, column=5, value=1101)
        sheet_age.cell(row=offset, column=7, value=label)
        sheet_age.cell(row=offset, column=8, value=value)

    workbook.save(path)


def _write_censo_hogares_viviendas_workbook(path: Path) -> None:
    workbook = openpyxl.Workbook()
    sheet_viviendas = workbook.active
    sheet_viviendas.title = "2"
    sheet_hogares = workbook.create_sheet("6")
    sheet_viviendas.cell(row=5, column=1, value=1)
    sheet_viviendas.cell(row=5, column=2, value="Tarapaca")
    sheet_viviendas.cell(row=5, column=3, value=11)
    sheet_viviendas.cell(row=5, column=4, value="Iquique")
    sheet_viviendas.cell(row=5, column=5, value=1101)
    sheet_viviendas.cell(row=5, column=6, value="Iquique")
    sheet_viviendas.cell(row=5, column=7, value=120)
    sheet_viviendas.cell(row=5, column=8, value=100)
    sheet_viviendas.cell(row=5, column=9, value=18)
    sheet_viviendas.cell(row=5, column=10, value=2)

    sheet_hogares.cell(row=5, column=5, value=1101)
    sheet_hogares.cell(row=5, column=7, value=90)
    sheet_hogares.cell(row=5, column=8, value=3.1)

    workbook.save(path)


def _write_salud_csv(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "EstablecimientoCodigo;EstablecimientoGlosa;TipoEstablecimientoGlosa;"
                "DependenciaAdministrativa;NivelAtencionEstabglosa;RegionCodigo;RegionGlosa;"
                "ComunaCodigo;ComunaGlosa;TieneServicioUrgencia;TipoUrgencia;Latitud;Longitud;"
                "EstadoFuncionamiento",
                "1001;Hospital Iquique;Hospital;SNSS;Alta;1;Tarapaca;1101;Iquique;Si;"
                "Urgencia;-20.214;-70.152;Vigente",
            ]
        ),
        encoding="utf-8",
    )


class SubdereExtractorTests(unittest.TestCase):
    def test_fetch_bcn_comunas_normalizes_codes_and_saves_snapshot(self):
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(subdere_extractor, "RAW_DIR", tmpdir),
            patch.object(
                subdere_extractor,
                "_stealth_get",
                return_value=mock_response(BCN_FIXTURE),
            ),
        ):
            df, skipped, deduped, supplemental = subdere_extractor.fetch_bcn_comunas()

            self.assertEqual(df.filter(df["codigo_comuna"] == "01101").height, 1)
            self.assertEqual(skipped, 0)
            self.assertEqual(deduped, 0)
            self.assertGreaterEqual(supplemental, 1)
            self.assertEqual(len(list(Path(tmpdir).glob("bcn_comunas_*.json"))), 1)

    def test_fetch_bcn_comunas_skips_null_codes_deduplicates_and_supplements(self):
        payload = {
            "features": [
                {
                    "attributes": {
                        "nom_reg": "Tarapacá",
                        "nom_prov": "Iquique",
                        "nom_com": "Iquique",
                        "cod_comuna": 1101,
                        "codregion": 1,
                    }
                },
                {
                    "attributes": {
                        "nom_reg": "Tarapacá",
                        "nom_prov": "Iquique",
                        "nom_com": "Iquique duplicada",
                        "cod_comuna": 1101,
                        "codregion": 1,
                    }
                },
                {
                    "attributes": {
                        "nom_reg": "Tarapacá",
                        "nom_prov": "Iquique",
                        "nom_com": "Sin CUT comunal",
                        "cod_comuna": None,
                        "codregion": 1,
                    }
                },
                {
                    "attributes": {
                        "nom_reg": "Tarapacá",
                        "nom_prov": "Iquique",
                        "nom_com": "Sin CUT regional",
                        "cod_comuna": 1107,
                        "codregion": None,
                    }
                },
            ]
        }
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(subdere_extractor, "RAW_DIR", tmpdir),
            patch.object(subdere_extractor, "_stealth_get", return_value=mock_response(payload)),
        ):
            df, skipped, deduped, supplemental = subdere_extractor.fetch_bcn_comunas()

        iquique = df.filter(df["codigo_comuna"] == "01101")
        antartica = df.filter(df["codigo_comuna"] == "12202")
        self.assertEqual(skipped, 2)
        self.assertEqual(deduped, 1)
        self.assertEqual(supplemental, 1)
        self.assertEqual(iquique.height, 1)
        self.assertEqual(iquique["nombre_comuna"].item(), "Iquique")
        self.assertEqual(iquique["codigo_provincia"].item(), "011")
        self.assertEqual(antartica.height, 1)

    def test_fetch_bcn_comunas_raises_on_http_error(self):
        with (
            patch.object(subdere_extractor, "_stealth_get", return_value=mock_response({}, 503)),
            self.assertRaises(HTTPError),
        ):
            subdere_extractor.fetch_bcn_comunas()

    def test_normalize_dpa_writes_required_columns(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            metadata_path = str(Path(tmpdir) / "comunas.metadata.json")
            with (
                patch.object(subdere_extractor, "STAGING_DIR", tmpdir),
                patch.object(subdere_extractor, "METADATA_PATH", metadata_path),
                patch.object(subdere_extractor, "fetch_bcn_comunas") as fetch,
            ):
                fetch.return_value = (
                    subdere_extractor.pl.DataFrame(subdere_extractor.DPA_FALLBACK_DATA[:2]),
                    0,
                    0,
                    0,
                )
                output_path = subdere_extractor.normalize_dpa()

            df = subdere_extractor.pl.read_csv(
                output_path,
                schema_overrides={
                    "codigo_region": subdere_extractor.pl.String,
                    "codigo_provincia": subdere_extractor.pl.String,
                    "codigo_comuna": subdere_extractor.pl.String,
                },
            )
            required = {
                "codigo_comuna",
                "nombre_comuna",
                "nombre_comuna_clean",
                "codigo_provincia",
                "nombre_provincia",
                "codigo_region",
                "nombre_region",
                "latitud_cabecera",
                "longitud_cabecera",
                "poblacion_estimada",
            }
            self.assertTrue(required.issubset(df.columns))
            self.assertEqual(df["codigo_comuna"].dtype, subdere_extractor.pl.String)


class BCentralExtractorTests(unittest.TestCase):
    def _payload(self, codigo="uf", year=2026, count=3):
        return {
            "codigo": codigo,
            "serie": [
                {
                    "fecha": datetime.date(year, 1, index + 1).isoformat() + "T00:00:00.000Z",
                    "valor": 39000.0 + index,
                }
                for index in range(count)
            ],
        }

    def test_fetch_indicator_year_parses_records_and_saves_snapshot(self):
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(bcentral_extractor, "RAW_DIR", tmpdir),
            patch.object(
                bcentral_extractor,
                "fetch_with_retry",
                return_value=mock_response(self._payload()),
            ),
        ):
            records = bcentral_extractor.fetch_indicator_year("uf", 2026)

            self.assertEqual(len(records), 3)
            self.assertEqual(records[0]["codigo_indicador"], "uf")
            self.assertEqual(len(list(Path(tmpdir).glob("mindicador_uf_2026_*.json"))), 1)

    def test_fetch_indicator_year_raises_on_http_error(self):
        with (
            patch.object(
                bcentral_extractor, "fetch_with_retry", return_value=mock_response({}, 503)
            ),
            self.assertRaises(HTTPError),
        ):
            bcentral_extractor.fetch_indicator_year("uf", 2026)

    def test_crashed_snapshot_write_leaves_no_partial_file(self):
        """Plan 009: un crash a mitad de escritura no debe dejar un snapshot
        parcial — el snapshot previo sigue siendo el último válido que lee
        load_latest_raw_snapshot (escritura atómica vía tmp + os.replace)."""
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(bcentral_extractor, "RAW_DIR", tmpdir),
        ):
            bcentral_extractor.save_raw_snapshot(self._payload(count=2), "uf", 2026)
            self.assertEqual(len(bcentral_extractor.load_latest_raw_snapshot("uf", 2026)), 2)

            # Simula un crash entre la escritura del tmp y el rename.
            with (
                patch("os.replace", side_effect=OSError("simulated crash")),
                self.assertRaises(OSError),
            ):
                bcentral_extractor.save_raw_snapshot(self._payload(count=5), "uf", 2026)

            # Sin archivo parcial en la ruta final: solo el previo, intacto.
            snapshots = sorted(Path(tmpdir).glob("mindicador_uf_2026_*.json"))
            self.assertEqual(len(snapshots), 1)
            records = bcentral_extractor.load_latest_raw_snapshot("uf", 2026)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["valor"], 39000.0)

    def test_write_raw_snapshot_atomic_round_trips_all_payload_types(self):
        """El helper cubre los tres usos reales: dict JSON (bcentral, subdere,
        electoral), str y bytes (XML de autoridades_electas)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "snap.json"
            write_raw_snapshot_atomic(json_path, {"serie": [{"valor": 1}]})
            self.assertEqual(
                json.loads(json_path.read_text(encoding="utf-8"))["serie"][0]["valor"], 1
            )

            text_path = Path(tmpdir) / "snap.txt"
            write_raw_snapshot_atomic(text_path, "hola")
            self.assertEqual(text_path.read_text(encoding="utf-8"), "hola")

            bytes_path = Path(tmpdir) / "snap.xml"
            write_raw_snapshot_atomic(bytes_path, b"<root/>")
            self.assertEqual(bytes_path.read_bytes(), b"<root/>")

    def test_fetch_indicator_year_uses_timeout_above_observed_ipc_latency(self):
        """El timeout de mindicador.cl debe cubrir la latencia erratica de `ipc`.

        Issue #43: el endpoint /api/ipc/2026 respondio en 13.7s y dio
        TimeoutError a los 40s, contra ~1.2s del resto; el timeout=15s anterior
        confundia "la fuente no respondio" con "serie vacia". Regresion de
        mantener MINDICADOR_TIMEOUT_SECONDS >= 30s.
        """
        self.assertGreaterEqual(bcentral_extractor.MINDICADOR_TIMEOUT_SECONDS, 30)

    def test_fetch_indicator_year_reports_latency_and_point_count(self):
        """El fetch debe registrar la latencia y el conteo de puntos.

        Diagnostico del issue #43: sin ese log, una serie vacia y una fuente
        caida son indistinguibles en el log de CI. La linea imprime
        `codigo/año: N puntos en X.Xs` con la latencia real de la llamada.
        """
        payload = self._payload()
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(bcentral_extractor, "RAW_DIR", tmpdir),
            patch.object(
                bcentral_extractor,
                "fetch_with_retry",
                return_value=mock_response(payload),
            ),
            patch.object(bcentral_extractor.time, "monotonic", side_effect=[1.0, 14.7]),
            patch("builtins.print") as mock_print,
        ):
            records = bcentral_extractor.fetch_indicator_year("uf", 2026)

            self.assertEqual(len(records), 3)
            latency_line = mock_print.call_args.args[0]
            self.assertRegex(latency_line, r"^  uf/2026: 3 puntos en 13\.7s$")

    def test_fetch_all_history_continues_after_one_indicator_fails(self):
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "uf":
                raise HTTPError("503")
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(bcentral_extractor, "load_latest_raw_snapshot", return_value=[]),
            patch.object(bcentral_extractor.time, "sleep"),
        ):
            df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertIsNotNone(df)
        self.assertTrue(any(item.startswith("uf/") for item in diagnostics["fetch_failures"]))
        self.assertNotIn("uf", set(df["codigo_indicador"].unique()))
        self.assertEqual(set(df["codigo_indicador"].unique()), {"dolar", "euro", "utm", "ipc"})

    def test_fetch_all_history_incremental_with_monthly_gap_and_empty_series(self):
        """Incremental: monthly gap (ipc) is silent, non-monthly empty (dolar) logs warning."""
        import polars as pl

        current_year = datetime.date.today().year
        existing_df = pl.DataFrame(
            {
                "fecha": [datetime.date(current_year - 1, 1, 1)] * 5,
                "codigo_indicador": ["uf", "dolar", "euro", "utm", "ipc"],
                "valor": [39000.0, 900.0, 1040.0, 70000.0, 0.2],
            }
        ).with_columns(pl.col("fecha").cast(pl.Date))

        def fetch(codigo, year):
            if codigo == "ipc" and year == current_year:
                return []
            if codigo == "dolar":
                return []
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(existing_df, None, []),
            ),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(bcentral_extractor, "load_latest_raw_snapshot", return_value=[]),
            patch.object(bcentral_extractor.time, "sleep"),
        ):
            df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertIsNotNone(df)
        ipc_empty = [p for p in diagnostics["empty_live_pairs"] if p.startswith("ipc/")]
        self.assertEqual(len(ipc_empty), 0, "ipc monthly gap should not appear in empty_live_pairs")
        dolar_empty = [p for p in diagnostics["empty_live_pairs"] if p.startswith("dolar/")]
        self.assertEqual(len(dolar_empty), 1, "dolar empty should appear in empty_live_pairs")
        self.assertIn("dolar", diagnostics["published_backfills"])
        self.assertEqual(
            set(df["codigo_indicador"].unique()),
            {"uf", "dolar", "euro", "utm", "ipc"},
        )

    def test_fetch_all_history_raw_recovery_and_preserved_pairs(self):
        """Incremental with fetch failures: raw recovery for one, preserved existing for another."""
        import polars as pl

        current_year = datetime.date.today().year
        existing_df = pl.DataFrame(
            {
                "fecha": [datetime.date(current_year - 1, 1, 1)] * 5,
                "codigo_indicador": ["uf", "dolar", "euro", "utm", "ipc"],
                "valor": [39000.0, 900.0, 1040.0, 70000.0, 0.2],
            }
        ).with_columns(pl.col("fecha").cast(pl.Date))

        def fetch(codigo, year):
            if codigo == "uf":
                raise HTTPError("503 for uf")
            if codigo == "ipc":
                raise HTTPError("503 for ipc")
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        def raw_snapshot(codigo, year):
            if codigo == "uf":
                return [{"fecha": f"{year}-01-01", "codigo_indicador": "uf", "valor": 39001.0}]
            return []

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(existing_df, None, []),
            ),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(bcentral_extractor, "load_latest_raw_snapshot", side_effect=raw_snapshot),
            patch.object(bcentral_extractor.time, "sleep"),
        ):
            df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertIsNotNone(df)
        self.assertTrue(any("uf/" in f for f in diagnostics["fetch_failures"]))
        self.assertTrue(any("uf/" in r for r in diagnostics["raw_recoveries"]))
        self.assertTrue(any("ipc/" in f for f in diagnostics["fetch_failures"]))
        self.assertTrue(any("ipc/" in p for p in diagnostics["preserved_existing_pairs"]))
        self.assertEqual(
            set(df["codigo_indicador"].unique()),
            {"uf", "dolar", "euro", "utm", "ipc"},
        )
        uf_rows = df.filter(pl.col("codigo_indicador") == "uf")
        self.assertIn(39001.0, uf_rows["valor"].to_list())

    def test_fetch_all_history_spaces_submissions(self):
        """Plan 089: los submits al pool van espaciados REQUEST_DELAY_SECONDS
        (cortesía real contra mindicador.cl). El sleep solapado dentro del
        worker no espaciaba nada: N hilos dormían en paralelo."""
        import threading
        import time as _time

        current_year = datetime.date.today().year
        call_times = []
        lock = threading.Lock()

        def fetch(codigo, year):
            with lock:
                call_times.append(_time.monotonic())
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "REQUEST_DELAY_SECONDS", 0.05),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(bcentral_extractor, "load_latest_raw_snapshot", return_value=[]),
        ):
            df, _ = bcentral_extractor.fetch_all_history()

        self.assertIsNotNone(df)
        # 5 pares (un año): los inicios de fetch van espaciados ~delay.
        # Cota tolerante al 50% (el scheduling solo puede AUMENTAR gaps, no
        # reducirlos bajo el espaciamiento de submits menos jitter de hilos).
        self.assertEqual(len(call_times), 5)
        gaps = [b - a for a, b in zip(sorted(call_times), sorted(call_times)[1:], strict=False)]
        self.assertTrue(gaps, "se esperaban llamadas espaciadas")
        self.assertGreaterEqual(min(gaps), 0.025)

    def test_extract_indicadores_preserves_partial_source_diagnostics(self):
        df = pl.DataFrame(
            {
                "fecha": [datetime.date(2026, 1, 1)],
                "codigo_indicador": ["uf"],
                "valor": [39000.0],
            }
        )
        diagnostics = {
            "raw_recoveries": ["uf/2026"],
            "preserved_existing_pairs": ["ipc/2026"],
            "empty_live_pairs": ["dolar/2026"],
            "ine_override_pairs": ["ipc/2025"],
        }
        with (
            patch.object(bcentral_extractor, "fetch_all_history", return_value=(df, diagnostics)),
            patch.object(
                bcentral_extractor.BCentralExtractor,
                "validate",
                return_value={"status": "ok"},
            ),
        ):
            result = bcentral_extractor.extract_indicadores()

        self.assertEqual(result.source_mode, "live")
        self.assertEqual(result.source_detail, "public_api_with_raw_recovery_partial")
        self.assertIn("raw_recovery_used_for_pairs: uf/2026", result.notes)
        self.assertIn("preserved_existing_pairs_due_to_fetch_failure: ipc/2026", result.notes)
        self.assertIn("empty_live_pairs: dolar/2026", result.notes)
        self.assertIn("ine_override_used_for_pairs: ipc/2025", result.notes)

    def test_extract_indicadores_uses_labeled_fallback_when_live_fetch_fails(self):
        df = pl.DataFrame(
            {
                "fecha": [datetime.date(2026, 1, 1)],
                "codigo_indicador": ["uf"],
                "valor": [39000.0],
            }
        )
        with (
            patch.object(bcentral_extractor, "fetch_all_history", return_value=(None, None)),
            patch.object(bcentral_extractor, "generate_fallback_indicators", return_value=df),
            patch.object(
                bcentral_extractor.BCentralExtractor,
                "validate",
                return_value={"status": "ok"},
            ),
        ):
            result = bcentral_extractor.extract_indicadores()

        self.assertEqual(result.source_mode, "fallback")
        self.assertEqual(result.source_detail, "generated_fallback")
        self.assertIn("fallback_due_to_live_fetch_failure", result.notes)

    def test_extract_indicadores_fails_closed_on_validation_error(self):
        df = pl.DataFrame(
            {
                "fecha": [datetime.date(2026, 1, 1)],
                "codigo_indicador": ["uf"],
                "valor": [39000.0],
            }
        )
        with (
            patch.object(bcentral_extractor, "fetch_all_history", return_value=(df, {})),
            patch.object(
                bcentral_extractor.BCentralExtractor,
                "validate",
                return_value={"status": "error", "errors": ["serie inválida"]},
            ),
            self.assertRaisesRegex(SystemExit, "serie inválida"),
        ):
            bcentral_extractor.extract_indicadores()


class IneIpcExtractorTests(unittest.TestCase):
    """Override de IPC desde la fuente autoritativa INE (issue #43).

    El patrón de parseo replica el validado en el proyecto Monedario
    (ineIpc.ts): anclado al <h1> del IPC para no tomar tarjetas hermanas
    (ICT/IPP). El fixture es el HTML real descargado del INE (2026-08-11).
    """

    FIXTURE = ROOT_DIR / "tests" / "fixtures" / "ine_ipc_page.html"

    def _load_fixture(self) -> str:
        return self.FIXTURE.read_text(encoding="utf-8")

    def test_parse_real_ine_page_returns_july_2026(self):
        from src.extractors.ine_ipc import parse_ine_ipc

        reading = parse_ine_ipc(self._load_fixture())
        self.assertIsNotNone(reading)
        self.assertEqual(reading.date_iso, "2026-07-01")
        self.assertAlmostEqual(reading.value, 0.1, places=6)

    def test_parse_anchors_to_ipc_card_not_sibling_card(self):
        """El match debe anclar al <h1> del IPC: la página contiene ICT (-2,9%)
        e IPP (0,6%) con las mismas clases; el resultado debe ser el IPC."""
        from src.extractors.ine_ipc import parse_ine_ipc

        reading = parse_ine_ipc(self._load_fixture())
        self.assertIsNotNone(reading)
        self.assertAlmostEqual(reading.value, 0.1, places=6)

    def test_parse_rejects_mismatched_sibling_card(self):
        """Plan 075: si una tarjeta hermana se intercala entre el h1 del IPC y
        su cifra, el parser no puede casar el valor ajeno con el período del
        IPC — el span acotado no cruza el cierre del contenedor de la tarjeta
        hermana, así que devuelve None (degradación) antes que un valor
        erróneo silencioso."""
        from src.extractors.ine_ipc import parse_ine_ipc

        html = """
        <div class="cuadroIndV3">
          <h1>Índice de Precios al Consumidor - IPC</h1>
        </div>
        <div class="cuadroIndV3">
          <p class="cifraV3">-2,9%</p>
          <p class="periodoCifraV3">Variación mensual julio 2026</p>
        </div>
        """
        self.assertIsNone(parse_ine_ipc(html))

    def test_parse_sibling_card_between_h1_and_value(self):
        """Plan 075: una tarjeta hermana (ICT) completa intercalada entre el
        h1 del IPC y su cifra NO puede contaminar el valor: el h1 y su cifra
        deben compartir contenedor."""
        from src.extractors.ine_ipc import parse_ine_ipc

        html = """
        <div class="cuadroIndV3">
          <h1>Índice de Precios al Consumidor - IPC</h1>
        </div>
        <div class="cuadroIndV3">
          <p class="cifraV3">-2,9%</p>
          <p class="periodoCifraV3">Variación mensual junio 2026</p>
        </div>
        <div class="cuadroIndV3">
          <p class="cifraV3">0,1%</p>
          <p class="periodoCifraV3">Variación mensual julio 2026</p>
        </div>
        """
        reading = parse_ine_ipc(html)
        # La tarjeta hermana cierra su contenedor antes de la cifra del IPC:
        # sin cruce de </div>, el parser no llega a la cifra posterior.
        self.assertIsNone(reading)

    def test_parse_same_card_value_and_period_ok(self):
        """Plan 075 (contra-test): cuando cifra y período están en el MISMO
        contenedor que el h1, el parseo funciona — el acotado no rompe el
        layout actual."""
        from src.extractors.ine_ipc import parse_ine_ipc

        html = """
        <div class="cuadroIndV3">
          <h1>Índice de Precios al Consumidor - IPC</h1>
          <p class="cifraV3">0,1%</p>
          <p class="periodoCifraV3">Variación mensual julio 2026</p>
        </div>
        """
        reading = parse_ine_ipc(html)
        self.assertIsNotNone(reading)
        self.assertEqual(reading.date_iso, "2026-07-01")
        self.assertAlmostEqual(reading.value, 0.1, places=6)

    def test_parse_rejects_nested_sibling_card_after_h1(self):
        """Plan 075 (P2 de la review del PR #73): una tarjeta hermana
        ANIDADA como <div> hijo tras el h1 del IPC no puede entregar su
        valor como si fuera el IPC — el span acotado rechaza también la
        apertura de un nuevo contenedor, no solo su cierre."""
        from src.extractors.ine_ipc import parse_ine_ipc

        html = """
        <div class="cuadroIndV3">
          <h1>Índice de Precios al Consumidor - IPC</h1>
          <div class="cuadroIndV3">
            <p class="cifraV3">-2,9%</p>
            <p class="periodoCifraV3">Variación mensual julio 2026</p>
          </div>
        </div>
        """
        self.assertIsNone(parse_ine_ipc(html))

    def test_parse_negative_variation(self):
        from src.extractors.ine_ipc import parse_ine_ipc

        html = (
            "<h1>Índice de Precios al Consumidor - IPC</h1>"
            '<p class="cifraV3">-1,3%</p>'
            '<p class="periodoCifraV3">Variación mensual abril 2026'
            "<br>Base anual 2023=100</p>"
        )
        reading = parse_ine_ipc(html)
        self.assertIsNotNone(reading)
        self.assertEqual(reading.date_iso, "2026-04-01")
        self.assertAlmostEqual(reading.value, -1.3, places=6)

    def test_parse_returns_none_on_redesigned_page(self):
        from src.extractors.ine_ipc import parse_ine_ipc

        self.assertIsNone(parse_ine_ipc("<html><body>sin tarjetas</body></html>"))

    def test_parse_tolerates_adjacent_classes(self):
        from src.extractors.ine_ipc import parse_ine_ipc

        html = (
            "<h1>Índice de Precios al Consumidor - IPC</h1>"
            '<p class="cifraV3 highlight">0,2%</p>'
            '<p class="periodoCifraV3 xyz">Variación mensual mayo 2026</p>'
        )
        reading = parse_ine_ipc(html)
        self.assertIsNotNone(reading)
        self.assertAlmostEqual(reading.value, 0.2, places=6)
        self.assertEqual(reading.date_iso, "2026-05-01")

    def test_fetch_uses_injected_getter(self):
        """fetch_ine_ipc con get_html inyectado no toca la red."""
        from src.extractors.ine_ipc import fetch_ine_ipc

        reading = fetch_ine_ipc(get_html=lambda url: self._load_fixture())
        self.assertIsNotNone(reading)
        self.assertAlmostEqual(reading.value, 0.1, places=6)

    def test_fetch_returns_none_on_http_failure(self):
        from src.extractors.ine_ipc import fetch_ine_ipc

        reading = fetch_ine_ipc(get_html=lambda url: None)
        self.assertIsNone(reading)


class IneIpcOverrideIntegrationTests(unittest.TestCase):
    """El override INE debe activarse solo cuando mindicador no entrega `ipc`
    del año en curso, y debe marcar el par como refreshed (no backfill)."""

    def test_empty_ipc_year_triggers_ine_override(self):
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "ipc" and year == current_year:
                return []  # mindicador no entrega IPC (serie muerta)
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(
                bcentral_extractor,
                "fetch_ine_ipc",
                return_value=IneIpcReading(value=0.1, date_iso=f"{current_year}-07-01"),
            ),
        ):
            df, diagnostics = bcentral_extractor.fetch_all_history()

        self.assertIsNotNone(df)
        self.assertIn(f"ipc/{current_year}", diagnostics["ine_override_pairs"])
        self.assertNotIn("ipc", diagnostics["published_backfills"])
        ipc_rows = df.filter(pl.col("codigo_indicador") == "ipc")
        self.assertEqual(ipc_rows.height, 1)
        self.assertEqual(ipc_rows["valor"][0], 0.1)

    def test_ine_override_preserves_prior_mindicador_months(self):
        """El override INE no debe truncar los meses del año ya entregados por
        mindicador (regresion detectada en review, PR #56).

        El registro INE se fusiona por fecha con el staging existente; no marca
        (ipc, year) como refreshed, porque eso haria que el merge eliminara
        TODO el slice ipc del año y lo reemplazara solo por el mes del INE.
        """
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "ipc" and year == current_year:
                return []  # mindicador muerto para ipc este año
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        existing = pl.DataFrame(
            {
                "fecha": [f"{current_year}-01-01", f"{current_year}-03-01"],
                "codigo_indicador": ["ipc", "ipc"],
                "valor": [0.5, 0.7],
            }
        ).with_columns(pl.col("fecha").str.to_date("%Y-%m-%d"))
        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(existing, current_year, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(
                bcentral_extractor,
                "fetch_ine_ipc",
                return_value=IneIpcReading(value=0.1, date_iso=f"{current_year}-07-01"),
            ),
        ):
            df, diagnostics = bcentral_extractor.fetch_all_history()

        ipc_rows = df.filter(pl.col("codigo_indicador") == "ipc").sort("fecha")
        # Los meses previos de mindicador se preservan + el mes del INE se suma
        self.assertEqual(ipc_rows.height, 3)
        dates = ipc_rows["fecha"].dt.strftime("%Y-%m-%d").to_list()
        self.assertEqual(
            dates,
            [f"{current_year}-01-01", f"{current_year}-03-01", f"{current_year}-07-01"],
        )
        self.assertIn(f"ipc/{current_year}", diagnostics["ine_override_pairs"])

    def test_no_override_when_mindicador_delivers_ipc(self):
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(bcentral_extractor, "fetch_ine_ipc") as ine_mock,
        ):
            _df, diagnostics = bcentral_extractor.fetch_all_history()

        ine_mock.assert_not_called()
        self.assertEqual(diagnostics["ine_override_pairs"], [])

    def test_no_override_for_historical_years(self):
        """El override solo aplica al año en curso (el INE publica el último
        mes, no historial)."""
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "ipc":
                return []  # vacío en TODOS los años
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year - 1),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(
                bcentral_extractor,
                "fetch_ine_ipc",
                return_value=IneIpcReading(value=0.1, date_iso=f"{current_year}-07-01"),
            ) as ine_mock,
        ):
            _df, diagnostics = bcentral_extractor.fetch_all_history()

        ine_mock.assert_called_once()
        self.assertEqual(len(diagnostics["ine_override_pairs"]), 1)

    def test_override_coexists_with_published_backfill_delivery_visible(self):
        """El delivery `ine_override` debe ganar cuando co-ocurre con un
        published_backfill del staging previo (el caso de producción).

        Plan 069: en producción, `load_existing_staging` devuelve
        `published_backfills=['ipc']` (staging previo con la serie muerta).
        El bucle de `published_backfills` en `process_indicators` corre
        DESPUÉS del de `ine_override_pairs` y sobrescribe el delivery a
        `published_backfill` — enmascarando el valor scrapeado del INE como
        "reutilización del último artefacto publicado" (falso) y dejando
        inerte el gate de publicación ADR-016.
        """
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "ipc" and year == current_year:
                return []
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        existing = pl.DataFrame(
            {
                "fecha": [f"{current_year - 1}-12-01", f"{current_year}-01-01"],
                "codigo_indicador": ["ipc", "uf"],
                "valor": [-0.2, 1.0],
            }
        ).with_columns(pl.col("fecha").str.to_date("%Y-%m-%d"))

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(bcentral_extractor, "RAW_DIR", tmpdir),
            patch.object(bcentral_extractor, "STAGING_DIR", tmpdir),
            patch.object(
                bcentral_extractor,
                "METADATA_PATH",
                str(Path(tmpdir) / "indicadores.metadata.json"),
            ),
            patch.object(
                bcentral_extractor,
                "STAGING_CSV_PATH",
                str(Path(tmpdir) / "indicadores.csv"),
            ),
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(existing, current_year, ["ipc"]),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(
                bcentral_extractor,
                "fetch_ine_ipc",
                return_value=IneIpcReading(value=0.1, date_iso=f"{current_year}-07-01"),
            ),
        ):
            bcentral_extractor.process_indicators()
            metadata = json.loads(
                (Path(tmpdir) / "indicadores.metadata.json").read_text(encoding="utf-8")
            )

        self.assertEqual(metadata["indicator_delivery"]["ipc"], "ine_override")
        self.assertTrue(any("ine_override_used_for_pairs" in n for n in metadata.get("notes", [])))

    def test_process_indicators_records_ine_override_in_metadata(self):
        """El metadata debe registrar `ine_override` en indicator_delivery y
        el note correspondiente (provenance honesta: la serie llegó del INE,
        no de un backfill del artefacto publicado)."""
        current_year = datetime.date.today().year

        def fetch(codigo, year):
            if codigo == "ipc" and year == current_year:
                return []
            return [{"fecha": f"{year}-01-01", "codigo_indicador": codigo, "valor": 1.0}]

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(bcentral_extractor, "RAW_DIR", tmpdir),
            patch.object(bcentral_extractor, "STAGING_DIR", tmpdir),
            patch.object(
                bcentral_extractor,
                "METADATA_PATH",
                str(Path(tmpdir) / "indicadores.metadata.json"),
            ),
            patch.object(
                bcentral_extractor,
                "STAGING_CSV_PATH",
                str(Path(tmpdir) / "indicadores.csv"),
            ),
            patch.object(
                bcentral_extractor,
                "load_existing_staging",
                return_value=(None, None, []),
            ),
            patch.object(bcentral_extractor, "HISTORY_START_YEAR", current_year),
            patch.object(bcentral_extractor, "fetch_indicator_year", side_effect=fetch),
            patch.object(
                bcentral_extractor,
                "fetch_ine_ipc",
                return_value=IneIpcReading(value=0.1, date_iso=f"{current_year}-07-01"),
            ),
        ):
            bcentral_extractor.process_indicators()
            metadata = json.loads(
                (Path(tmpdir) / "indicadores.metadata.json").read_text(encoding="utf-8")
            )

        self.assertEqual(metadata["indicator_delivery"]["ipc"], "ine_override")
        self.assertNotIn("ipc", metadata.get("published_backfills", []))
        self.assertTrue(any("ine_override_used_for_pairs" in n for n in metadata.get("notes", [])))


class SinimFinanzasExtractorTests(unittest.TestCase):
    def test_normalize_rows_writes_required_schema(self):
        df = sinim_finanzas_extractor.normalize_rows(sinim_finanzas_extractor.FALLBACK_ROWS)
        required = {
            "anio",
            "codigo_comuna",
            "nombre_comuna",
            "ingresos_totales",
            "gastos_totales",
            "ingresos_propios_permanentes",
            "fondo_comun_municipal",
            "gasto_personal",
            "gasto_inversion",
        }
        self.assertTrue(required.issubset(df.columns))
        self.assertEqual(df["codigo_comuna"].dtype, sinim_finanzas_extractor.pl.String)

    def test_run_dry_run_returns_validation_without_writing(self):
        with patch.object(
            sinim_finanzas_extractor,
            "fetch_data",
            return_value=(sinim_finanzas_extractor.FALLBACK_ROWS, "fallback", "url", []),
        ):
            result = sinim_finanzas_extractor.SinimFinanzasExtractor().run(dry_run=True)
        self.assertEqual(result["status"], "ok")

    def test_stub_and_live_share_normalization(self):
        """Plan 099 (TECHDEBT-03): stub y scraper delegan en `_sinim_shared` —
        misma fixture, mismo DataFrame y misma metadata (a igual política)."""
        from src.extractors import _sinim_shared, sinim_finanzas_live_extractor

        rows = sinim_finanzas_extractor.FALLBACK_ROWS
        df_stub = sinim_finanzas_extractor.normalize_rows(rows)
        df_live = sinim_finanzas_live_extractor.normalize_rows(rows)
        self.assertTrue(df_stub.equals(df_live))

        # Los wrappers conservan la firma de 4 args (compat); la equivalencia
        # real se prueba sobre la implementación compartida de 5 args.
        policy = sinim_finanzas_extractor.REUSE_POLICY
        meta_stub = _sinim_shared.build_metadata(df_stub, "fallback", "url", [], policy)
        meta_live = _sinim_shared.build_metadata(df_live, "fallback", "url", [], policy)
        # refreshed_at_utc difiere por microsegundos entre llamadas: se
        # compara todo lo demás.
        for meta in (meta_stub, meta_live):
            self.assertIn("refreshed_at_utc", meta)
            del meta["refreshed_at_utc"]
        self.assertEqual(meta_stub, meta_live)
        # Y los wrappers delegan (misma salida a igual política).
        meta_wrapped = sinim_finanzas_extractor.build_metadata(df_stub, "fallback", "url", [])
        del meta_wrapped["refreshed_at_utc"]
        self.assertEqual(meta_wrapped, meta_stub)

    def test_fallback_rows_have_single_source(self):
        """Plan 133a (auditoría 2026-10-13): la muestra fallback vive solo en
        `_sinim_shared`; stub y scraper la comparten (antes era una copia
        byte a byte en cada uno)."""
        from src.extractors import _sinim_shared, sinim_finanzas_live_extractor

        self.assertIs(sinim_finanzas_extractor.FALLBACK_ROWS, _sinim_shared.FALLBACK_ROWS)
        self.assertIs(
            sinim_finanzas_live_extractor._get_fallback_rows(),
            _sinim_shared.FALLBACK_ROWS,
        )


class SinimLiveXmlParseTests(unittest.TestCase):
    """Auditoría 2026-10-13 (plan 131): `_extract_number` era un closure sobre
    la variable de loop `cells` (B023) y solo funcionaba por invocarse antes de
    la iteración siguiente. El helper ahora recibe la fila explícita; este test
    fija que cada fila conserva sus propios valores."""

    @staticmethod
    def _row_xml(codigo: str, nombre: str, values: dict[int, str], width: int = 72) -> str:
        cells = []
        for index in range(width):
            if index == 0:
                value = codigo
            elif index == 1:
                value = nombre
            else:
                value = values.get(index, str(index))
            cells.append(f"<Cell><Data>{value}</Data></Cell>" if value else "<Cell/>")
        return "<Row>" + "".join(cells) + "</Row>"

    def test_parse_xml_spreadsheet_keeps_row_values_independent(self):
        from src.extractors import sinim_finanzas_live_extractor as live

        xml = (
            "<Workbook><Worksheet><Table>"
            "<Row><Cell><Data>titulo</Data></Cell></Row>"
            "<Row><Cell><Data>encabezados</Data></Cell></Row>"
            "<Row><Cell><Data>tipos</Data></Cell></Row>"
            + self._row_xml("13101", "Santiago", {14: "1000", 39: "2000"})
            + self._row_xml("13102", "Cerrillos", {14: "3000", 39: "4000", 71: ""})
            + "</Table></Worksheet></Workbook>"
        )
        rows = live._parse_xml_spreadsheet(xml)
        self.assertEqual([row["codigo_comuna"] for row in rows], ["13101", "13102"])
        self.assertEqual(rows[0]["ingresos_totales"], 1000.0 * 1000)
        self.assertEqual(rows[1]["ingresos_totales"], 3000.0 * 1000)
        self.assertEqual(rows[0]["gastos_totales"], 2000.0 * 1000)
        self.assertEqual(rows[1]["gastos_totales"], 4000.0 * 1000)
        # Celda ausente → None (no 0): el guard `cell_index not in cells` sigue vivo.
        self.assertIsNone(rows[1]["gasto_inversion"])


class MineducResultadosExtractorTests(unittest.TestCase):
    def test_normalize_rows_writes_required_schema(self):
        df = mineduc_resultados_extractor.normalize_rows(mineduc_resultados_extractor.FALLBACK_ROWS)
        required = {
            "anio",
            "codigo_comuna",
            "matricula_total",
            "asistencia_promedio",
            "tasa_aprobacion",
            "tasa_reprobacion",
            "tasa_retiro",
            "establecimientos_reportados",
        }
        self.assertTrue(required.issubset(df.columns))
        self.assertEqual(df["codigo_comuna"].dtype, mineduc_resultados_extractor.pl.String)

    def test_run_dry_run_returns_validation_without_writing(self):
        with patch.object(
            mineduc_resultados_extractor,
            "fetch_data",
            return_value=(mineduc_resultados_extractor.FALLBACK_ROWS, "fallback", "url", []),
        ):
            result = mineduc_resultados_extractor.MineducResultadosExtractor().run(dry_run=True)
        self.assertEqual(result["status"], "ok")


class SieduExtractorTests(unittest.TestCase):
    def test_normalize_rows_writes_required_schema(self):
        df = siedu_extractor.normalize_rows(siedu_extractor.FALLBACK_ROWS)
        required = {
            "anio",
            "codigo_comuna",
            "codigo_indicador",
            "nombre_indicador",
            "categoria",
            "valor",
            "unidad",
            "fuente_original",
            "cobertura_tipo",
        }
        self.assertTrue(required.issubset(df.columns))
        self.assertEqual(df["codigo_comuna"].dtype, siedu_extractor.pl.String)

    def test_run_dry_run_returns_validation_without_writing(self):
        with patch.object(
            siedu_extractor,
            "fetch_data",
            return_value=(siedu_extractor.FALLBACK_ROWS, "fallback", "url", []),
        ):
            result = siedu_extractor.SieduExtractor().run(dry_run=True)
        self.assertEqual(result["status"], "ok")


class BaseExtractorContractTests(unittest.TestCase):
    def test_base_class_is_abstract(self):
        with self.assertRaises(TypeError):
            BaseExtractor()

    def test_run_dry_run_returns_validation_without_writing(self):
        result = _MinimalExtractor().run(dry_run=True)
        self.assertTrue(result["valid"])
        self.assertEqual(result["record_count"], 1)

    def test_concrete_extractors_publish_dataset_names(self):
        self.assertEqual(subdere_extractor.SubdereExtractor().dataset_name, "comunas")
        self.assertEqual(bcentral_extractor.BCentralExtractor().dataset_name, "indicadores")
        self.assertEqual(censo_extractor.CensoExtractor().dataset_name, "censo_comunal")
        self.assertEqual(
            censo_hogares_viviendas_extractor.CensoHogaresViviendasExtractor().dataset_name,
            "censo_hogares_viviendas",
        )
        self.assertEqual(salud_extractor.SaludExtractor().dataset_name, "establecimientos_salud")

    def test_censo_parser_preserves_cut_codes_and_age_totals(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "censo_comunal.xlsx"
            _write_censo_workbook(workbook)

            df = censo_extractor.parse_workbook(workbook)

        self.assertEqual(df.height, 1)
        self.assertEqual(df["codigo_comuna"].item(), "01101")
        age_total = sum(df[column] for column in censo_extractor.AGE_BANDS)
        self.assertEqual(df.filter(age_total != df["poblacion_censada"]).height, 0)

    def test_salud_parser_preserves_cut_codes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "salud.csv"
            _write_salud_csv(source)

            df = salud_extractor.parse_csv(source)

        self.assertEqual(df.height, 1)
        self.assertEqual(df["codigo_comuna"].item(), "01101")

    def test_censo_hogares_viviendas_parser_preserves_cut_codes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "censo_hogares_viviendas.xlsx"
            _write_censo_hogares_viviendas_workbook(workbook)

            df = censo_hogares_viviendas_extractor.parse_workbook(workbook)

        self.assertEqual(df.height, 1)
        self.assertEqual(df["codigo_comuna"].item(), "01101")

    def test_censo_hogares_viviendas_parser_maps_dash_average_to_null(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook_path = Path(tmpdir) / "censo_hogares_viviendas.xlsx"
            _write_censo_hogares_viviendas_workbook(workbook_path)
            workbook = openpyxl.load_workbook(workbook_path)
            workbook["6"].cell(row=5, column=8, value="-")
            workbook.save(workbook_path)
            workbook.close()

            df = censo_hogares_viviendas_extractor.parse_workbook(workbook_path)

        self.assertEqual(df["codigo_comuna"].item(), "01101")
        self.assertIsNone(df["promedio_personas_hogar"].item())

    def test_censo_hogares_viviendas_write_staging_persists_csv_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "censo_hogares_viviendas.xlsx"
            _write_censo_hogares_viviendas_workbook(workbook)
            df = censo_hogares_viviendas_extractor.parse_workbook(workbook)
            csv_path = Path(tmpdir) / "censo_hogares_viviendas.csv"
            metadata_path = Path(tmpdir) / "censo_hogares_viviendas.metadata.json"
            with (
                patch.object(censo_hogares_viviendas_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(
                    censo_hogares_viviendas_extractor, "METADATA_PATH", str(metadata_path)
                ),
            ):
                censo_hogares_viviendas_extractor.CensoHogaresViviendasExtractor().write_staging(
                    df, {"source_mode": "fallback"}
                )

            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(csv_path.exists())
            self.assertEqual(metadata["record_count"], df.height)

    def test_concrete_write_staging_persists_csv_and_metadata(self):
        df = bcentral_extractor.generate_fallback_indicators()
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "indicadores.csv"
            metadata_path = Path(tmpdir) / "indicadores.metadata.json"
            with (
                patch.object(bcentral_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(bcentral_extractor, "METADATA_PATH", str(metadata_path)),
            ):
                bcentral_extractor.BCentralExtractor().write_staging(
                    df, {"source_mode": "fallback"}
                )

            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertTrue(csv_path.exists())
            self.assertEqual(metadata["dataset"], "indicadores")
            self.assertEqual(metadata["record_count"], df.height)


class WriteStagingConsolidationTests(unittest.TestCase):
    """Guardrails de la consolidación de `write_staging` (Plan 125)."""

    def test_write_staging_csv_atomic_writes_atomic_and_canonical(self):
        df = pl.DataFrame({"codigo_comuna": ["01101"], "valor": [1.5]})
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "demo.csv"
            metadata_path = Path(tmpdir) / "demo.metadata.json"

            result = write_staging_csv_atomic(
                df, csv_path, metadata_path, {"dataset": "demo", "source_mode": "live"}
            )

            self.assertEqual(result, csv_path)
            self.assertTrue(csv_path.exists())
            self.assertEqual(pl.read_csv(csv_path).height, df.height)
            # Sin temporales huérfanos: CSV y metadata se escribieron con
            # tmp + os.replace.
            self.assertEqual(list(Path(tmpdir).glob("*.tmp")), [])
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(metadata["dataset"], "demo")
            self.assertEqual(metadata["record_count"], df.height)
            self.assertEqual(metadata["fields"], df.columns)
            self.assertEqual(metadata["source_mode"], "live")
            # refreshed_at_utc se completa cuando el caller no lo provee.
            datetime.datetime.fromisoformat(metadata["refreshed_at_utc"])

    def test_all_write_staging_overrides_use_helper(self):
        """Todo override concreto de `write_staging` delega en el helper único.

        Excepciones documentadas: `base.py` define el contrato abstracto (sin
        escritura) y `cead_delincuencia_live_extractor.py` está neutralizado
        (`raise NotImplementedError`, dataset deprecated 2026-09-15).
        """
        extractors_dir = ROOT_DIR / "src" / "extractors"
        exceptions = {"base.py", "cead_delincuencia_live_extractor.py"}
        overrides_checked = 0
        without_helper = []
        for path in sorted(extractors_dir.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.FunctionDef) and node.name == "write_staging"):
                    continue
                if path.name in exceptions:
                    continue
                overrides_checked += 1
                calls_helper = any(
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                    and call.func.id == "write_staging_csv_atomic"
                    for call in ast.walk(node)
                )
                if not calls_helper:
                    without_helper.append(f"{path.name}:{node.lineno}")
        # Los 21 overrides concretos listados en el Plan 125 deben usar el helper.
        self.assertGreaterEqual(overrides_checked, 21)
        self.assertEqual(without_helper, [])


class ResExtractorTests(unittest.TestCase):
    """Tests para el extractor del Registro de Empresas y Sociedades (RES)."""

    def test_extractor_class_contract(self):
        """El extractor cumple con el contrato de BaseExtractor."""
        extractor = res_extractor.ResExtractor()
        self.assertEqual(extractor.dataset_name, "empresas")

    def test_parse_resources_smoke(self):
        """Parseo de un CSV sintetico con las columnas esperadas del RES."""
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            "1;76286049-K;Servicios Digitales EIRL;02-05-2022;02-05-2022;02-05-2022;"
            "2022;Mayo;Providencia;13;EIRL;CONSTITUCION;7000000;Providencia;13\n"
            "2;76286055-4;Comercial ABC SpA;03-06-2022;03-06-2022;03-06-2022;"
            "2022;Junio;Las Condes;13;SPA;CONSTITUCION;25000000;Las Condes;13\n"
            "3;96567890-1;Distribuidora Sur SRL;15-06-2022;15-06-2022;15-06-2022;"
            "2022;Junio;Valparaiso;05;SRL;CONSTITUCION;5000000;Valparaiso;05\n"
        )
        contents = [csv_content.encode("utf-8")]
        df, _ = res_extractor.parse_resources(contents)

        self.assertGreater(df.height, 0)
        self.assertIn("rut", df.columns)
        self.assertIn("razon_social", df.columns)
        self.assertIn("codigo_sociedad", df.columns)
        self.assertIn("capital", df.columns)
        self.assertIn("region_tributaria", df.columns)
        self.assertIn("comuna_tributaria", df.columns)

        # Verificar normalizacion de tipos
        ruts = df["rut"].to_list()
        self.assertIn("76286049-K", ruts)

        # codigo_sociedad debe estar mapeado a formato canonico
        sociedades = df["codigo_sociedad"].to_list()
        self.assertIn("EIRL", sociedades)
        self.assertIn("SpA", sociedades)  # SPA -> SpA (title case canonico)
        self.assertIn("SRL", sociedades)

    def test_parse_resources_drops_rut_sentinel_rows(self):
        """El RUT "0" es un marcador de "sin dato" de la fuente, no un RUT:
        se descarta y el conteo queda expuesto para los metadatos (issue #42)."""
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            "1;76286049-K;Servicios Digitales EIRL;02-05-2022;02-05-2022;02-05-2022;"
            "2022;Mayo;Providencia;13;EIRL;CONSTITUCION;7000000;Providencia;13\n"
            "2;0;Empresa Sin RUT Spa;03-06-2022;03-06-2022;03-06-2022;"
            "2022;Junio;Las Condes;13;SPA;CONSTITUCION;25000000;Las Condes;13\n"
        )
        df, drop = res_extractor.parse_resources([csv_content.encode("utf-8")])

        self.assertEqual(df.height, 1)
        self.assertNotIn("0", df["rut"].to_list())
        self.assertEqual(drop, 1)

    def test_parse_resources_keeps_valid_ruts_and_resets_sentinel_count(self):
        """Sin centinelas, el contador vuelve a cero (no arrastra la corrida previa)."""
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            "1;76286049-K;Servicios Digitales EIRL;02-05-2022;02-05-2022;02-05-2022;"
            "2022;Mayo;Providencia;13;EIRL;CONSTITUCION;7000000;Providencia;13\n"
        )
        df, drop = res_extractor.parse_resources([csv_content.encode("utf-8")])

        self.assertEqual(df.height, 1)
        self.assertEqual(drop, 0)

    def test_parse_resources_handles_empty(self):
        """Parseo de lista vacia lanza SystemExit."""
        with self.assertRaises(SystemExit):
            res_extractor.parse_resources([])

    def test_write_staging_dry_run(self):
        """El extractor en dry_run no persiste archivos."""

        # Datos sinteticos minimos para evitar llamadas de red
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            "1;76286049-K;Test EIRL;02-05-2022;02-05-2022;02-05-2022;"
            "2022;Mayo;Santiago;13;EIRL;CONSTITUCION;1000000;Santiago;13\n"
        )
        fake_contents = [csv_content.encode("utf-8")]

        with patch.object(
            res_extractor, "fetch_resources", return_value=(fake_contents, "live", "full", "test")
        ):
            extractor = res_extractor.ResExtractor()
            result = extractor.run(dry_run=True)
            self.assertIn("status", result)
            self.assertIn(result["status"], ("ok", "error"))

    def test_reuse_policy(self):
        """La politica de reutilizacion esta definida y es abierta."""
        policy = res_extractor.REUSE_POLICY
        self.assertEqual(policy["status"], "open-attribution")
        self.assertTrue(policy["redistribution_ok"])
        self.assertIn("CC-BY", policy["license"])

    # ── Plan 076: fetch incremental (solo el año en curso) ────────────────

    @staticmethod
    def _resource(name: str, year: int) -> dict:
        return {
            "name": f"Constituciones del año {year}",
            "format": "csv",
            "url": f"https://datos.gob.cl/resource/{name}.csv",
        }

    @staticmethod
    def _response_mock(content: bytes = b"a;b\n1;2\n"):
        resp = MagicMock()
        resp.raise_for_status = lambda: None
        resp.content = content
        resp.__enter__.return_value = resp
        return resp

    @staticmethod
    def _package_mock(resources: list[dict]):
        pkg = MagicMock()
        pkg.raise_for_status = lambda: None
        pkg.json.return_value = {"result": {"resources": resources}}
        pkg.__enter__.return_value = pkg
        return pkg

    @staticmethod
    def _valid_res_csv(year: int = 2026) -> bytes:
        """CSV anual realista: columnas requeridas, delimitador y un RUT útil."""
        return (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            f"1;76286049-K;Empresa Ejemplo EIRL;02-05-{year};02-05-{year};"
            f"02-05-{year};{year};Mayo;Santiago;13;EIRL;CONSTITUCION;"
            "1000000;Santiago;13\n"
        ).encode()

    def _write_staging(self, tmpdir: str, years: list[int]) -> None:
        """Escribe un staging consolidado sintético (columnas normalizadas,
        como las escribe write_csv del extractor) con filas de los años dados."""
        rows = []
        for year in years:
            rows.append(
                f"76286049-K,Test EIRL,EIRL,CONSTITUCION,1000000,"
                f"{year}-05-02,{year}-05-02,{year}-05-02,"
                f"{year},Mayo,Santiago,13,Santiago,13"
            )
        header = (
            "rut,razon_social,codigo_sociedad,tipo_actuacion,capital,"
            "fecha_actuacion,fecha_registro,fecha_aprobacion_sii,"
            "anio,mes,comuna_tributaria,region_tributaria,comuna_social,region_social"
        )
        content = header + "\n" + "\n".join(rows) + "\n"
        staging_path = Path(tmpdir) / "empresas.csv"
        staging_path.write_text(content, encoding="utf-8")
        return staging_path

    def test_incremental_only_fetches_current_year(self):
        """Plan 076: con staging previo presente, el fetch solo pide recursos
        del año en curso (+ el año anterior si falta del staging)."""
        current_year = datetime.date.today().year
        resources = [self._resource(f"y{year}", year) for year in range(2013, current_year + 2)]
        package_mock = self._package_mock([r | {"name": r["name"]} for r in resources])
        response_mock = self._response_mock(self._valid_res_csv())

        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_staging(tmpdir, list(range(2013, current_year)))
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "STAGING_CSV_PATH", str(Path(tmpdir) / "empresas.csv")),
                patch.object(
                    res_extractor, "fetch_with_retry", side_effect=[package_mock, response_mock]
                ),
            ):
                contents, mode, fetch_mode, _ = res_extractor.fetch_resources()

        # El año anterior ya está en el staging → solo se descarga el actual
        self.assertEqual(mode, "live")
        self.assertEqual(len(contents), 1)
        self.assertEqual(fetch_mode, "incremental")

    def test_res_renamed_yearly_resource_recovers_previous_cut(self):
        """Un cambio de fecha de corte en CKAN no debe ocultar el RAW anterior."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones del año 2026, corte octubre"
        package = self._package_mock([resource])
        saved = self._valid_res_csv(2026)
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = (
                Path(tmpdir)
                / "res_Constituciones_del_año_2026,_corte_septiembre_20261001T010101Z.csv"
            )
            snapshot.write_bytes(saved)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual((contents, mode), ([saved], "fallback"))
        self.assertIn(snapshot.name, detail)

    def test_res_renamed_cut_http_200_html_preserves_and_recovers_old_snapshot(self):
        """HTTP 200 HTML de un corte nuevo conserva evidencia y recupera otro corte."""
        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones del año 2026, corte octubre"
        package = self._package_mock([resource])
        valid = self._valid_res_csv(2026)
        invalid = b"<html>upstream error</html>"
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            old = raw / "res_Constituciones_del_año_2026,_corte_julio_20260901T010101Z.csv"
            old.write_bytes(valid)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(invalid)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            files = list(raw.glob("res_*.csv"))
            self.assertEqual((contents, mode), ([valid], "fallback"))
            self.assertIn(old.name, detail)
            self.assertEqual(old.read_bytes(), valid)
            self.assertEqual(len(files), 2)
            self.assertTrue(any(p.read_bytes() == invalid for p in files))

    def test_res_renamed_cut_uses_capture_timestamp_not_cutoff_lexicography(self):
        """El corte 'z' antiguo no debe ganar al corte 'a' capturado después."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones del año 2026, corte vigente"
        package = self._package_mock([resource])
        older_data = self._valid_res_csv(2026)
        newer_data = older_data.replace(b"Empresa Ejemplo", b"Empresa Actualizada")
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "res_Constituciones_del_año_2026,_corte_z_20260901T010101Z.csv"
            newer = raw / "res_Constituciones_del_año_2026,_corte_a_20261001T010101Z.csv"
            older.write_bytes(older_data)
            newer.write_bytes(newer_data)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual((contents, mode), ([newer_data], "fallback"))
        self.assertIn(newer.name, detail)
        self.assertNotIn(older.name, detail)

    def test_res_renamed_cut_excludes_other_year_and_resource_family(self):
        """Ninguna recuperación puede cruzar de año ni de tipo de recurso RES."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones del año 2026, corte octubre"
        package = self._package_mock([resource])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            (raw / "res_Constituciones_del_año_2025_20261001T010101Z.csv").write_bytes(
                self._valid_res_csv(2026)
            )
            (raw / "res_Modificaciones_del_año_2026_20261001T010101Z.csv").write_bytes(
                self._valid_res_csv(2026)
            )
            (raw / "res_Constituciones_del_año_20260_20261001T010101Z.csv").write_bytes(
                self._valid_res_csv(2026)
            )
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
                self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo utilizable"),
            ):
                res_extractor.fetch_resources()

    def test_res_renamed_cut_prefers_later_collision_suffix(self):
        """Entre dos capturas del mismo segundo, gana la secuencia más alta."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones del año 2026, corte octubre"
        package = self._package_mock([resource])
        older_data = self._valid_res_csv(2026)
        newer_data = older_data.replace(b"Empresa Ejemplo", b"Empresa Revisada")
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "res_Constituciones_del_año_2026,_corte_julio_20261001T010101Z.csv"
            newer = raw / "res_Constituciones_del_año_2026,_corte_julio_20261001T010101Z_0001.csv"
            older.write_bytes(older_data)
            newer.write_bytes(newer_data)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual((contents, mode), ([newer_data], "fallback"))
        self.assertIn(newer.name, detail)

    def test_res_unknown_year_snapshot_recovery_stays_exact(self):
        """Sin año inferible no cruzar a otro nombre desconocido del mismo RES."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones RES edición actual"
        package = self._package_mock([resource])
        with tempfile.TemporaryDirectory() as tmpdir:
            old = Path(tmpdir) / "res_Constituciones_RES_edición_anterior_20261001T010101Z.csv"
            old.write_bytes(self._valid_res_csv(2026))
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
                self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo utilizable"),
            ):
                res_extractor.fetch_resources()

    def test_res_raw_archive_collision_never_overwrites_existing_bytes(self):
        """Invariante AGENTS 4.3: capturas RAW del mismo segundo son inmutables."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(res_extractor, "RAW_DIR", tmpdir):
                a = res_extractor._archive_res_raw(
                    "Constituciones_2026", "20261010T120000Z", b"first"
                )
                b = res_extractor._archive_res_raw(
                    "Constituciones_2026", "20261010T120000Z", b"second"
                )
                c = res_extractor._archive_res_raw(
                    "Constituciones_2026", "20261010T120000Z", b"third"
                )
                self.assertEqual(
                    (a.read_bytes(), b.read_bytes(), c.read_bytes()),
                    (b"first", b"second", b"third"),
                )
                self.assertEqual(
                    [a.name, b.name, c.name],
                    [
                        "res_Constituciones_2026_20261010T120000Z.csv",
                        "res_Constituciones_2026_20261010T120000Z_0001.csv",
                        "res_Constituciones_2026_20261010T120000Z_0002.csv",
                    ],
                )

    def test_res_same_second_duplicate_live_resources_preserve_both_raw_files(self):
        """CKAN puede repetir nombre en un lote; ambas respuestas permanecen auditables."""
        resource = self._resource("current", 2026)
        package = self._package_mock([resource, resource])
        first = self._valid_res_csv()
        second = first.replace(b"Empresa Ejemplo", b"Empresa Distinta")
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(first), self._response_mock(second)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            files = sorted(Path(tmpdir).glob("res_Constituciones_del_año_2026_*.csv"))
            self.assertEqual(
                (contents, mode, detail), ([first, second], "live", "datos_gob_cl_ckan_api")
            )
            self.assertEqual(len(files), 2)
            self.assertEqual([p.read_bytes() for p in files], [first, second])
            self.assertTrue(files[1].name.endswith("_0001.csv"))

    def test_res_same_second_bad_http_200_recovers_unmodified_first_snapshot(self):
        """HTML posterior no puede destruir el RAW válido que necesita el fallback."""
        resource = self._resource("current", 2026)
        package = self._package_mock([resource, resource])
        good = self._valid_res_csv()
        bad = b"<html>upstream unavailable</html>"
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(good), self._response_mock(bad)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            files = sorted(Path(tmpdir).glob("res_Constituciones_del_año_2026_*.csv"))
            self.assertEqual((contents, mode), ([good, good], "fallback"))
            self.assertEqual(len(files), 2)
            self.assertEqual([p.read_bytes() for p in files], [good, bad])
            self.assertIn(files[0].name, detail)
            self.assertNotIn(files[1].name, detail)

    def test_res_valid_http_response_is_live_and_keeps_raw(self):
        """Un CSV HTTP 200 utilizable conserva modo live y raw auditado."""
        package = self._package_mock([self._resource("current", 2026)])
        live_bytes = self._valid_res_csv()
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(live_bytes)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            saved = list(Path(tmpdir).glob("res_Constituciones_del_año_2026_*.csv"))

        self.assertEqual((contents, mode, detail), ([live_bytes], "live", "datos_gob_cl_ckan_api"))
        self.assertEqual(len(saved), 1)

    def test_res_http_200_html_recovers_older_snapshot(self):
        """HTML con HTTP 200 se archiva pero no se declara live."""
        package = self._package_mock([self._resource("current", 2026)])
        invalid = b"<html><body>Temporarily unavailable</body></html>"
        backup = self._valid_res_csv()
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "res_Constituciones_del_año_2026_20261001T010101Z.csv"
            older.write_bytes(backup)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(invalid)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            new_files = [p for p in raw.glob("res_Constituciones_del_año_2026_*.csv") if p != older]
            self.assertEqual((contents, mode), ([backup], "fallback"))
            self.assertIn(older.name, detail)
            self.assertEqual(older.read_bytes(), backup)
            self.assertEqual(len(new_files), 1)
            self.assertEqual(new_files[0].read_bytes(), invalid)

    def test_res_http_200_header_only_without_backup_fails_closed(self):
        """No publicar un CSV de solo cabecera aunque HTTP indique éxito."""
        package = self._package_mock([self._resource("current", 2026)])
        invalid = self._valid_res_csv().split(b"\n", 1)[0] + b"\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(invalid)],
                ),
                self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo utilizable"),
            ):
                res_extractor.fetch_resources()
            saved = list(Path(tmpdir).glob("res_Constituciones_del_año_2026_*.csv"))
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0].read_bytes(), invalid)

    def test_res_mixed_invalid_live_utf8_recovery_preserves_provenance(self):
        """Una descarga live corrupta degrada todo el lote a fallback."""
        package = self._package_mock(
            [
                self._resource("previous", 2025),
                self._resource("current", 2026),
            ]
        )
        live_bytes = self._valid_res_csv(2025)
        backup = self._valid_res_csv(2026)
        invalid = b"RUT;Razon Social\n\xff\xfe"
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "res_Constituciones_del_año_2026_20261001T010101Z.csv"
            older.write_bytes(backup)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[
                        package,
                        self._response_mock(live_bytes),
                        self._response_mock(invalid),
                    ],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            self.assertEqual((contents, mode), ([live_bytes, backup], "fallback"))
            self.assertIn(older.name, detail)
            self.assertEqual(older.read_bytes(), backup)
            self.assertTrue(any(p.read_bytes() == invalid for p in raw.glob("*.csv")))

    def test_res_wrong_year_http_200_uses_matching_snapshot(self):
        """Un CSV estructuralmente válido de 2025 no representa el recurso 2026."""
        package = self._package_mock([self._resource("current", 2026)])
        wrong_year = self._valid_res_csv(2025)
        correct_year = self._valid_res_csv(2026)
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            snapshot = raw / "res_Constituciones_del_año_2026_20261001T010101Z.csv"
            snapshot.write_bytes(correct_year)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, self._response_mock(wrong_year)],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
            self.assertEqual((contents, mode), ([correct_year], "fallback"))
            self.assertIn(snapshot.name, detail)
            self.assertTrue(any(p.read_bytes() == wrong_year for p in raw.glob("*.csv")))

    def test_res_wrong_year_latest_snapshot_uses_older_matching_one(self):
        """Saltarse un backup de año erróneo aunque tenga columnas y RUT."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "res_Constituciones_del_año_2026_20261001T010101Z.csv"
            newer = raw / "res_Constituciones_del_año_2026_20261002T010101Z.csv"
            older.write_bytes(self._valid_res_csv(2026))
            newer.write_bytes(self._valid_res_csv(2025))
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual((contents, mode), ([self._valid_res_csv(2026)], "fallback"))
        self.assertIn(older.name, detail)
        self.assertNotIn(newer.name, detail)

    def test_res_wrong_year_without_matching_backup_fails_closed(self):
        """No aceptar datos de otro año cuando no hay copia válida."""
        package = self._package_mock([self._resource("current", 2026)])
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(res_extractor, "RAW_DIR", tmpdir),
            patch.object(res_extractor, "_staging_years_present", return_value=None),
            patch.object(
                res_extractor,
                "fetch_with_retry",
                side_effect=[package, self._response_mock(self._valid_res_csv(2025))],
            ),
            self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo utilizable"),
        ):
            res_extractor.fetch_resources()

    def test_res_year_validator_accepts_annual_overlap(self):
        """Un recurso anual puede incluir filas de otro año si conserva su año."""
        csv_2026 = self._valid_res_csv(2026)
        csv_2025 = self._valid_res_csv(2025)
        header, row_2026 = csv_2026.split(b"\n", 1)
        row_2025 = csv_2025.split(b"\n", 1)[1]
        overlapping = header + b"\n" + row_2025 + row_2026
        package = self._package_mock([self._resource("current", 2026)])
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(res_extractor, "RAW_DIR", tmpdir),
            patch.object(res_extractor, "_staging_years_present", return_value=None),
            patch.object(
                res_extractor,
                "fetch_with_retry",
                side_effect=[package, self._response_mock(overlapping)],
            ),
        ):
            contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual((contents, mode, detail), ([overlapping], "live", "datos_gob_cl_ckan_api"))

    def test_res_unknown_resource_year_keeps_structural_validation(self):
        """Naming CKAN desconocido no debe rechazar CSV por año no inferible."""
        resource = self._resource("current", 2026)
        resource["name"] = "Constituciones RES sin año identificable"
        package = self._package_mock([resource])
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(res_extractor, "RAW_DIR", tmpdir),
            patch.object(res_extractor, "_staging_years_present", return_value=None),
            patch.object(
                res_extractor,
                "fetch_with_retry",
                side_effect=[package, self._response_mock(self._valid_res_csv(2025))],
            ),
        ):
            contents, mode, _, detail = res_extractor.fetch_resources()
        self.assertEqual(
            (contents, mode, detail), ([self._valid_res_csv(2025)], "live", "datos_gob_cl_ckan_api")
        )

    def test_res_mixed_live_and_snapshot_is_fallback(self):
        """Una descarga de un año desde raw impide declarar live al RES completo."""
        from requests import RequestException

        resources = [self._resource("previous", 2025), self._resource("current", 2026)]
        package = self._package_mock(resources)
        live_bytes = self._valid_res_csv(2026)
        old_bytes = self._valid_res_csv(2025)
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            snapshot = raw / "res_Constituciones_del_año_2025_20261001T010101Z.csv"
            snapshot.write_bytes(old_bytes)
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[
                        package,
                        RequestException("resource unavailable"),
                        self._response_mock(live_bytes),
                    ],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()

            self.assertEqual(contents, [old_bytes, live_bytes])
            self.assertEqual(mode, "fallback")
            self.assertIn("raw_snapshot_recovery", detail)
            self.assertIn(snapshot.name, detail)
            self.assertEqual(snapshot.read_bytes(), old_bytes)

    def test_res_snapshot_only_does_not_claim_live(self):
        """Un recurso anual recuperado también identifica su origen en el detalle."""
        from requests import RequestException

        resource = self._resource("current", 2026)
        package = self._package_mock([resource])
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = Path(tmpdir) / "res_Constituciones_del_año_2026_20261001T010101Z.csv"
            snapshot.write_bytes(self._valid_res_csv())
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()

        self.assertEqual((contents, mode), ([self._valid_res_csv()], "fallback"))
        self.assertIn(snapshot.name, detail)

    def test_res_failed_resource_without_snapshot_fails_closed(self):
        """No se declara un fetch exitoso si la fuente y el respaldo fallan."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(res_extractor, "RAW_DIR", tmpdir),
            patch.object(res_extractor, "_staging_years_present", return_value=None),
            patch.object(
                res_extractor,
                "fetch_with_retry",
                side_effect=[package, RequestException("offline")],
            ),
            self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo"),
        ):
            res_extractor.fetch_resources()

    def test_res_recovery_skips_html_and_header_only_newer_snapshots(self):
        """La captura más reciente puede ser HTML 200 o CSV sin registros."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            prefix = "res_Constituciones_del_año_2026_"
            older = raw / f"{prefix}20261001T010101Z.csv"
            newer_empty = raw / f"{prefix}20261002T010101Z.csv"
            newest_html = raw / f"{prefix}20261003T010101Z.csv"
            good_bytes = self._valid_res_csv()
            older.write_bytes(good_bytes)
            newer_empty.write_bytes(good_bytes.split(b"\n", 1)[0] + b"\n")
            newest_html.write_bytes(b"<html>Temporarily unavailable</html>")
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()

            self.assertEqual((contents, mode), ([good_bytes], "fallback"))
            self.assertIn(older.name, detail)
            self.assertNotIn(newest_html.name, detail)
            self.assertNotIn(newer_empty.name, detail)
            self.assertEqual(newest_html.read_bytes(), b"<html>Temporarily unavailable</html>")

    def test_res_recovery_skips_invalid_utf8_newer_snapshot(self):
        """Un CSV con bytes inválidos no oculta el respaldo anterior."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            prefix = "res_Constituciones_del_año_2026_"
            older = raw / f"{prefix}20261001T010101Z.csv"
            newest = raw / f"{prefix}20261002T010101Z.csv"
            older.write_bytes(self._valid_res_csv())
            newest.write_bytes(b"RUT;Razon Social\n\xff\xfe")
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()

        self.assertEqual((contents, mode), ([self._valid_res_csv()], "fallback"))
        self.assertIn(older.name, detail)

    def test_res_recovery_all_snapshots_invalid_fails_closed(self):
        """No publicar CSV vacío o corrupto cuando faltan respaldos utilizables."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            (raw / "res_Constituciones_del_año_2026_20261001T010101Z.csv").write_bytes(
                b"<html>Error 503</html>"
            )
            (raw / "res_Constituciones_del_año_2026_20261002T010101Z.csv").write_bytes(
                b"RUT;Razon Social\n"
            )
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
                self.assertRaisesRegex(SystemExit, "No hay snapshot raw de respaldo utilizable"),
            ):
                res_extractor.fetch_resources()

    def test_res_recovery_prefers_newest_usable_snapshot(self):
        """Selecciona el más reciente de dos CSV válidos y declara fallback."""
        from requests import RequestException

        package = self._package_mock([self._resource("current", 2026)])
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            prefix = "res_Constituciones_del_año_2026_"
            older = raw / f"{prefix}20261001T010101Z.csv"
            newest = raw / f"{prefix}20261002T010101Z.csv"
            older.write_bytes(self._valid_res_csv(2025))
            newest.write_bytes(self._valid_res_csv(2026))
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "_staging_years_present", return_value=None),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package, RequestException("offline")],
                ),
            ):
                contents, mode, _, detail = res_extractor.fetch_resources()

        self.assertEqual((contents, mode), ([self._valid_res_csv(2026)], "fallback"))
        self.assertIn(newest.name, detail)
        self.assertNotIn(older.name, detail)

    def test_incremental_fetches_previous_year_when_missing(self):
        """Plan 076: si el año anterior falta del staging (la fuente puede
        publicarlo con retraso), se descarga junto con el año en curso."""
        current_year = datetime.date.today().year
        resources = [self._resource(f"y{year}", year) for year in (current_year - 1, current_year)]
        package_mock = self._package_mock([r | {"name": r["name"]} for r in resources])
        response_mocks = [
            self._response_mock(self._valid_res_csv(year))
            for year in (current_year - 1, current_year)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            # staging solo con años viejos (falta current_year - 1)
            self._write_staging(tmpdir, list(range(2013, current_year - 1)))
            with (
                patch.object(res_extractor, "RAW_DIR", tmpdir),
                patch.object(res_extractor, "STAGING_CSV_PATH", str(Path(tmpdir) / "empresas.csv")),
                patch.object(
                    res_extractor,
                    "fetch_with_retry",
                    side_effect=[package_mock, *response_mocks],
                ),
            ):
                contents, _, fetch_mode, _ = res_extractor.fetch_resources()

        self.assertEqual(len(contents), 2)
        self.assertEqual(fetch_mode, "incremental")

    def test_full_fetch_when_no_staging(self):
        """Plan 076: sin staging previo, el fetch descarga el histórico
        completo (todos los recursos)."""
        current_year = datetime.date.today().year
        resources = [self._resource(f"y{year}", year) for year in range(2013, current_year + 1)]
        package_mock = self._package_mock([r | {"name": r["name"]} for r in resources])
        response_mocks = [
            self._response_mock(self._valid_res_csv(year)) for year in range(2013, current_year + 1)
        ]

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(res_extractor, "RAW_DIR", tmpdir),
            patch.object(res_extractor, "STAGING_CSV_PATH", str(Path(tmpdir) / "empresas.csv")),
            patch.object(
                res_extractor,
                "fetch_with_retry",
                side_effect=[package_mock, *response_mocks],
            ),
        ):
            contents, _, fetch_mode, _ = res_extractor.fetch_resources()

        self.assertEqual(len(contents), len(resources))
        self.assertEqual(fetch_mode, "full")

    def test_incremental_merge_keeps_canonical_types_for_validation(self):
        """Regresión 2026-08-13 (dispatch de validación de write-races): el
        merge lee el staging con infer_schema_length=0 (para preservar el
        padding de regiones, P1 del PR #74) y eso deja anio/capital/fechas
        como string — validate_empresas compara contra números y explota
        ("cannot compare string with numeric type"). El merge debe restaurar
        los tipos canónicos (Int32/Int64/Date) y el resultado debe pasar
        validate_empresas."""
        import polars as pl

        from src.extractors import res_extractor

        current_year = datetime.date.today().year
        prev_year = current_year - 1
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            f"9;12345678-5;Antigua SA;01-01-{prev_year};01-01-{prev_year};01-01-{prev_year};"
            f"{prev_year};Enero;Santiago;01;SA;CONSTITUCION;9000000;Santiago;01\n"
            f"10;87654321-4;Nueva SpA;02-06-{current_year};02-06-{current_year};02-06-{current_year};"
            f"{current_year};Junio;Providencia;13;SPA;CONSTITUCION;8000000;Providencia;13\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_path = self._write_staging(tmpdir, [2013, prev_year])
            # El staging con padding "01" en regiones (el caso que motivó
            # infer_schema_length=0 en el merge).
            df_nuevo, _ = res_extractor.parse_resources([csv_content.encode("utf-8")])
            with patch.object(res_extractor, "STAGING_CSV_PATH", str(staging_path)):
                merged = res_extractor._merge_incremental(df_nuevo)

        self.assertEqual(merged.schema["anio"], pl.Int32)
        self.assertEqual(merged.schema["capital"], pl.Int64)
        self.assertEqual(merged.schema["fecha_registro"], pl.Date)
        self.assertEqual(merged["region_tributaria"].str.len_chars().min(), 2)
        from src.validation import validate_empresas

        result = validate_empresas(merged, {"notes": []})
        self.assertEqual(result["status"], "ok", result.get("errors", [])[:3])

    def test_incremental_merge_preserves_history_and_dedups(self):
        """Plan 076: el merge incremental conserva las filas históricas y
        deduplica el solapamiento del año en curso."""
        current_year = datetime.date.today().year
        prev_year = current_year - 1
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);"
            "Fecha de registro (ultima firma);Fecha de aprobacion x SII;"
            "Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            # fila del año anterior que YA está en staging (solapamiento)
            f"9;12345678-5;Antigua SA;01-01-{prev_year};01-01-{prev_year};01-01-{prev_year};"
            f"{prev_year};Enero;Santiago;13;SA;CONSTITUCION;9000000;Santiago;13\n"
            # fila nueva del año en curso
            f"10;87654321-4;Nueva SpA;02-06-{current_year};02-06-{current_year};02-06-{current_year};"
            f"{current_year};Junio;Providencia;13;SPA;CONSTITUCION;8000000;Providencia;13\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_path = self._write_staging(tmpdir, [2013, prev_year])
            df_nuevo, _ = res_extractor.parse_resources([csv_content.encode("utf-8")])
            with patch.object(res_extractor, "STAGING_CSV_PATH", str(staging_path)):
                merged = res_extractor._merge_incremental(df_nuevo)

        # Historial preservado (fila 2013 + la previa) + la nueva del año actual
        merged_ruts = merged["rut"].to_list()
        self.assertIn("12345678-5", merged_ruts)  # fila previa solapada dedup/keep
        self.assertIn("87654321-4", merged_ruts)  # fila nueva
        self.assertIn("76286049-K", merged_ruts)  # histórico 2013
        # Orden final: fecha_registro descendente
        dates = merged["fecha_registro"].to_list()
        self.assertEqual(dates, sorted(dates, reverse=True))


class SourceAdapterTests(unittest.TestCase):
    """Tests para los helpers reutilizables de extractores (source_adapter.py)."""

    def test_fetch_url_snapshot_success(self):
        """fetch_url_snapshot exitoso retorna success=True con contenido."""
        from src.extractors.source_adapter import fetch_url_snapshot

        mock_content = b"<html><body>datos</body></html>"
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = mock_content
        mock_resp.__enter__.return_value = mock_resp
        with patch("src.extractors.source_adapter.fetch_with_retry", return_value=mock_resp):
            with tempfile.TemporaryDirectory() as tmp:
                raw_dir = Path(tmp) / "raw"
                success, content, note, data_parsed = fetch_url_snapshot(
                    "https://example.com/data", raw_dir, "test_dataset"
                )
                self.assertTrue(success)
                self.assertEqual(content, mock_content)
                self.assertEqual(note, "official_landing_snapshot_saved")
                self.assertFalse(data_parsed)  # snapshot crudo, no procesado aún
                # Verifica que el snapshot se guardó en disco
                snapshots = list(raw_dir.glob("test_dataset_*.html"))
                self.assertEqual(len(snapshots), 1)

    def test_fetch_url_snapshot_failure(self):
        """fetch_url_snapshot ante error de red retorna success=False."""
        from src.extractors.source_adapter import fetch_url_snapshot

        with (
            patch(
                "src.extractors.source_adapter.fetch_with_retry",
                side_effect=ConnectionError("timeout"),
            ),
            tempfile.TemporaryDirectory() as tmp,
        ):
            raw_dir = Path(tmp) / "raw"
            success, content, note, data_parsed = fetch_url_snapshot(
                "https://example.com/data", raw_dir, "test_dataset"
            )
            self.assertFalse(success)
            self.assertIsNone(content)
            self.assertIn("official_landing_unavailable", note)
            self.assertIn("timeout", note)
            self.assertFalse(data_parsed)

    def test_source_mode_from_live_success(self):
        """source_mode_from_live_success: True → live, False → fallback."""
        from src.extractors.source_adapter import source_mode_from_live_success

        # Sin data_parsed, incluso HTTP exitoso es fallback (snapshot no procesado)
        self.assertEqual(source_mode_from_live_success(True), "fallback")
        self.assertEqual(source_mode_from_live_success(False), "fallback")
        # Solo cuando success=True Y data_parsed=True se considera live genuino
        self.assertEqual(source_mode_from_live_success(True, data_parsed=True), "live")
        self.assertEqual(source_mode_from_live_success(False, data_parsed=True), "fallback")
        self.assertEqual(source_mode_from_live_success(True, data_parsed=False), "fallback")

    def test_fallback_metadata_note(self):
        """fallback_metadata_note produce nota con prefijo estandarizado."""
        from src.extractors.source_adapter import fallback_metadata_note

        note = fallback_metadata_note("endpoint no disponible")
        self.assertIn("fallback_curated_rows_used:", note)
        self.assertIn("endpoint no disponible", note)

    def test_build_standard_metadata(self):
        """build_standard_metadata produce dict con todos los campos requeridos."""
        import polars as pl

        from src.extractors.source_adapter import build_standard_metadata

        df = pl.DataFrame({"codigo": ["13101", "13102"], "nombre": ["Santiago", "Iquique"]})
        meta = build_standard_metadata(
            dataset="test_dataset",
            source_name="API de prueba",
            source_url="https://example.com",
            source_mode="live",
            source_detail="public_api",
            df=df,
            notes=["prueba"],
            reuse_policy={"status": "open-attribution", "license": "CC-BY"},
        )
        self.assertEqual(meta["dataset"], "test_dataset")
        self.assertEqual(meta["source_name"], "API de prueba")
        self.assertEqual(meta["source_url"], "https://example.com")
        self.assertEqual(meta["source_mode"], "live")
        self.assertEqual(meta["source_detail"], "public_api")
        self.assertEqual(meta["record_count"], 2)
        self.assertEqual(meta["fields"], ["codigo", "nombre"])
        self.assertIn("prueba", meta["notes"])
        self.assertEqual(meta["reuse_policy"]["status"], "open-attribution")


class BaseExtractorEdgeTests(unittest.TestCase):
    """Tests de borde para el contrato BaseExtractor."""

    def test_ensure_staging_directories_idempotent(self):
        """ensure_staging_directories no falla si los directorios ya existen."""
        from src.extractors.base import ensure_staging_directories

        # Llamar dos veces: la primera crea, la segunda es idempotente
        ensure_staging_directories()
        ensure_staging_directories()
        # Si no lanza excepción, el test pasa


class ElectoralExtractorTests(unittest.TestCase):
    """Tests para el extractor de mapeo electoral (electoral_extractor.py)."""

    @classmethod
    def setUpClass(cls):
        cls._orig_staging_dir = electoral_extractor.STAGING_DIR

    def _write_comunas_stub(self, staging_dir: Path) -> Path:
        """Escribe un CSV de comunas mínimo para alimentar build_electoral_df."""
        csv_path = staging_dir / "comunas.csv"
        csv_path.write_text(
            "codigo_region,codigo_comuna,nombre_comuna,nombre_comuna_clean\n"
            "01,01101,Iquique,iquique\n"
            "13,13101,Santiago,santiago\n"
            "13,13114,Las Condes,las condes\n"
            "13,13120,Nunoa,nunoa\n"
        )
        return csv_path

    def test_build_electoral_df_no_comunas_csv_raises(self):
        """build_electoral_df lanza FileNotFoundError sin comunas.csv."""
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(electoral_extractor, "STAGING_DIR", tmp):
                with self.assertRaises(FileNotFoundError):
                    electoral_extractor.build_electoral_df()

    def test_build_electoral_df_produces_expected_columns(self):
        """build_electoral_df produce row con columnas requeridas."""
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            self._write_comunas_stub(staging)
            with patch.object(electoral_extractor, "STAGING_DIR", str(staging)):
                df = electoral_extractor.build_electoral_df()
            self.assertIn("distrito_electoral", df.columns)
            self.assertIn("circunscripcion_senatorial", df.columns)
            self.assertIn("codigo_comuna", df.columns)
            self.assertIn("nombre_comuna", df.columns)
            self.assertGreaterEqual(df.height, 1)

    def test_build_electoral_df_maps_every_region_and_district_split(self):
        rows = [
            ("15", "15001", "arica", "1", "1"),
            ("01", "01101", "iquique", "2", "2"),
            ("02", "02101", "antofagasta", "3", "3"),
            ("03", "03101", "copiapo", "4", "4"),
            ("04", "04101", "laserena", "5", "5"),
            ("16", "16101", "chillan", "19", "16"),
            ("14", "14101", "valdivia", "24", "12"),
            ("11", "11101", "coyhaique", "27", "14"),
            ("12", "12101", "puntaarenas", "28", "15"),
            ("05", "05101", "valparaiso", "7", "6"),
            ("05", "05102", "quillota", "6", "6"),
            ("06", "06101", "san fernando", "16", "8"),
            ("06", "06102", "rancagua", "15", "8"),
            ("07", "07101", "linares", "18", "9"),
            ("07", "07102", "talca", "17", "9"),
            ("08", "08101", "arauco", "21", "10"),
            ("08", "08102", "concepcion", "20", "10"),
            ("09", "09101", "angol", "22", "11"),
            ("09", "09102", "temuco", "23", "11"),
            ("10", "10101", "osorno", "25", "13"),
            ("10", "10102", "puertomontt", "26", "13"),
            ("13", "13101", "colina", "8", "7"),
            ("13", "13102", "renca", "9", "7"),
            ("13", "13103", "nunoa", "10", "7"),
            ("13", "13104", "las condes", "11", "7"),
            ("13", "13105", "puente alto", "12", "7"),
            ("13", "13106", "san miguel", "13", "7"),
            ("13", "13107", "melipilla", "14", "7"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            csv_rows = "".join(
                f"{region},{code},Comuna {code},{name}\n"
                for region, code, name, _district, _circ in rows
            )
            (staging / "comunas.csv").write_text(
                "codigo_region,codigo_comuna,nombre_comuna,nombre_comuna_clean\n" + csv_rows,
                encoding="utf-8",
            )
            with patch.object(electoral_extractor, "STAGING_DIR", str(staging)):
                df = electoral_extractor.build_electoral_df()

        actual = {
            row["codigo_comuna"]: (
                row["distrito_electoral"],
                row["circunscripcion_senatorial"],
            )
            for row in df.iter_rows(named=True)
        }
        expected = {code: (district, circ) for _region, code, _name, district, circ in rows}
        self.assertEqual(actual, expected)

    def test_build_electoral_df_rejects_unmapped_comunas_and_circunscripciones(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            csv_path = staging / "comunas.csv"
            csv_path.write_text(
                "codigo_region,codigo_comuna,nombre_comuna,nombre_comuna_clean\n"
                "13,13999,Unknown,unknown\n",
                encoding="utf-8",
            )
            with patch.object(electoral_extractor, "STAGING_DIR", str(staging)):
                with self.assertRaisesRegex(ValueError, "sin distrito electoral"):
                    electoral_extractor.build_electoral_df()

            csv_path.write_text(
                "codigo_region,codigo_comuna,nombre_comuna,nombre_comuna_clean\n"
                "01,01101,Iquique,iquique\n",
                encoding="utf-8",
            )
            circunscripciones = dict(electoral_extractor.REGION_TO_CIRCUNSCRIPCION)
            circunscripciones.pop("01")
            with (
                patch.object(electoral_extractor, "STAGING_DIR", str(staging)),
                patch.dict(
                    electoral_extractor.REGION_TO_CIRCUNSCRIPCION,
                    circunscripciones,
                    clear=True,
                ),
            ):
                with self.assertRaisesRegex(ValueError, "sin circunscripcion senatorial"):
                    electoral_extractor.build_electoral_df()

    def test_electoral_extractor_dry_run(self):
        """ElectoralExtractor.run(dry_run=True) retorna validación sin escribir."""
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            self._write_comunas_stub(staging)
            with patch.object(electoral_extractor, "STAGING_DIR", str(staging)):
                extractor = electoral_extractor.ElectoralExtractor()
                result = extractor.run(dry_run=True)
            self.assertIn("status", result)
            # No debe crear archivos en staging durante dry_run
            csv_candidates = list(staging.glob("distritos_electorales*"))
            self.assertEqual(len(csv_candidates), 0)

    def test_electoral_extractor_dataset_name(self):
        """dataset_name retorna el identificador canónico."""
        self.assertEqual(
            electoral_extractor.ElectoralExtractor().dataset_name,
            "distritos_electorales",
        )


class MineducEstablecimientosExtractorTests(unittest.TestCase):
    """Tests para el extractor de establecimientos educacionales MINEDUC."""

    _CSV_HEADER = (
        "RBD;DGV_RBD;NOM_RBD;COD_REG_RBD;COD_COM_RBD;COD_DEPE2;LATITUD;LONGITUD;ESTADO_ESTAB\n"
    )

    def _write_fixture_csv(self, path: Path, extra_rows: str = "") -> Path:
        # El CSV oficial de MINEDUC usa coma como separador decimal en latitud/longitud
        rows = (
            "1;5;Escuela Uno;13;13101;1;-33,45;-70,65;1\n"
            "2;7;Liceo Dos;13;13114;2;-33,42;-70,60;2\n"
            "99;3;Colegio Cerrado;13;13101;3;-33,44;-70,63;3\n"
        )
        path.write_text(self._CSV_HEADER + rows + extra_rows, encoding="utf-8")
        return path

    def test_parse_csv_filters_closed_establishments(self):
        """parse_csv excluye establecimientos con ESTADO_ESTAB=3 (Cerrado)."""
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "test_ee.csv"
            self._write_fixture_csv(csv_path)
            df = mineduc_establecimientos_extractor.parse_csv(csv_path)
            # El registro con ESTADO_ESTAB=3 debe ser filtrado
            self.assertEqual(df.height, 2)
            rbd_values = df["rbd"].to_list()
            self.assertIn("1", rbd_values)
            self.assertIn("2", rbd_values)
            self.assertNotIn("99", rbd_values)

    def test_parse_csv_required_columns(self):
        """parse_csv produce las columnas del esquema canónico."""
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "test_ee.csv"
            self._write_fixture_csv(csv_path)
            df = mineduc_establecimientos_extractor.parse_csv(csv_path)
            expected = {
                "rbd",
                "dv_rbd",
                "nombre_establecimiento",
                "codigo_region",
                "codigo_comuna",
                "dependencia_administrativa",
                "latitud",
                "longitud",
                "estado_funcionamiento",
            }
            self.assertEqual(set(df.columns), expected)

    def test_parse_csv_cut_codes_are_fixed_width(self):
        """parse_csv asegura codigo_comuna de 5 chars y codigo_region de 2 chars."""
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "test_ee.csv"
            self._write_fixture_csv(csv_path)
            df = mineduc_establecimientos_extractor.parse_csv(csv_path)
            self.assertEqual(df["codigo_comuna"].str.len_chars().unique().to_list(), [5])
            self.assertEqual(df["codigo_region"].str.len_chars().unique().to_list(), [2])

    def test_extractor_dry_run(self):
        """MineducEstablecimientosExtractor.run(dry_run=True) no escribe archivos."""
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "test_ee.csv"
            self._write_fixture_csv(csv_path)
            with (
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_data",
                    return_value=(csv_path, "live", "https://example.com"),
                ),
                patch.object(mineduc_establecimientos_extractor, "STAGING_DIR", tmp),
                patch.object(
                    mineduc_establecimientos_extractor, "METADATA_PATH", Path(tmp) / "meta.json"
                ),
            ):
                extractor = mineduc_establecimientos_extractor.MineducEstablecimientosExtractor()
                result = extractor.run(dry_run=True)
                self.assertIn("status", result)
                # No debe escribir staging CSV
                csv_files = list(Path(tmp).glob("*.csv"))
                self.assertEqual(len(csv_files), 1)  # solo el fixture

    @staticmethod
    def _rar_response():
        response = MagicMock()
        response.content = b"synthetic RAR payload"
        response.__enter__.return_value = response
        return response

    def test_fetch_data_missing_unrar_recovers_offline_csv(self):
        """A missing system binary must not bypass the snapshot fallback."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            snapshot = self._write_fixture_csv(raw / "2025_Directorio_Oficial_EE.csv")
            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ROOT_DIR", tmp),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    return_value=self._rar_response(),
                ),
                patch.object(mineduc_establecimientos_extractor.shutil, "which", return_value=None),
                patch.object(mineduc_establecimientos_extractor.subprocess, "run") as extract,
            ):
                result = mineduc_establecimientos_extractor.fetch_data()

            self.assertEqual(
                result, (snapshot, "fallback", mineduc_establecimientos_extractor.DOWNLOAD_URL)
            )
            self.assertFalse((raw / "mineduc_directorio_2025.rar").exists())
            extract.assert_not_called()

    def test_fetch_data_missing_unrar_without_snapshot_fails_closed(self):
        """No snapshot: raise a specific error rather than inventing live data."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ROOT_DIR", tmp),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    return_value=self._rar_response(),
                ),
                patch.object(mineduc_establecimientos_extractor.shutil, "which", return_value=None),
                self.assertRaisesRegex(FileNotFoundError, "No hay snapshots locales"),
            ):
                mineduc_establecimientos_extractor.fetch_data()

            self.assertFalse((raw / "mineduc_directorio_2025.rar").exists())

    def test_fetch_data_failed_unrar_execution_recovers_snapshot(self):
        """Corrupt RAR should reuse the snapshot and remove the downloaded RAR."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            snapshot = self._write_fixture_csv(raw / "2025_Directorio_Oficial_EE.csv")
            failed = MagicMock(returncode=3, stderr="invalid RAR")
            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ROOT_DIR", tmp),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    return_value=self._rar_response(),
                ),
                patch.object(
                    mineduc_establecimientos_extractor.shutil,
                    "which",
                    return_value="/usr/bin/unrar",
                ),
                patch.object(
                    mineduc_establecimientos_extractor.subprocess,
                    "run",
                    return_value=failed,
                ) as extract,
            ):
                result = mineduc_establecimientos_extractor.fetch_data()

            self.assertEqual(result[0], snapshot)
            self.assertEqual(result[1], "fallback")
            self.assertFalse((raw / "mineduc_directorio_2025.rar").exists())
            extract.assert_called_once()

    def test_fetch_data_valid_unrar_extracts_and_saves_live_csv(self):
        """Success path copies the extracted CSV and reports live provenance."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()

            def extract_csv(command, **_kwargs):
                self._write_fixture_csv(Path(command[-1]) / "2025_Directorio_Oficial_EE.csv")
                return MagicMock(returncode=0, stderr="")

            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ROOT_DIR", tmp),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    return_value=self._rar_response(),
                ),
                patch.object(
                    mineduc_establecimientos_extractor.shutil,
                    "which",
                    return_value="/usr/bin/unrar",
                ),
                patch.object(
                    mineduc_establecimientos_extractor.subprocess,
                    "run",
                    side_effect=extract_csv,
                ) as extract,
            ):
                path, mode, source_url = mineduc_establecimientos_extractor.fetch_data()

            self.assertEqual(mode, "live")
            self.assertEqual(source_url, mineduc_establecimientos_extractor.DOWNLOAD_URL)
            self.assertEqual(path.parent, raw)
            self.assertTrue(path.exists())
            self.assertEqual(mineduc_establecimientos_extractor.parse_csv(path).height, 2)
            self.assertFalse((raw / "mineduc_directorio_2025.rar").exists())
            extract.assert_called_once()

    def test_fallback_skips_corrupt_and_empty_newer_csv_snapshots(self):
        """El respaldo más reciente puede no tener registros utilizables."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            older = self._write_fixture_csv(raw / "2024_Directorio_Oficial_EE.csv")
            (raw / "2025_Directorio_Oficial_EE.csv").write_bytes(b"<html>offline</html>")
            (raw / "2026_Directorio_Oficial_EE.csv").write_text(self._CSV_HEADER, encoding="utf-8")
            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    side_effect=OSError("download offline"),
                ),
            ):
                result = mineduc_establecimientos_extractor.fetch_data()

            self.assertEqual(
                result, (older, "fallback", mineduc_establecimientos_extractor.DOWNLOAD_URL)
            )

    def test_invalid_csv_extracted_from_rar_does_not_replace_good_backup(self):
        """Un RAR extraído exitosamente puede contener un CSV vacío."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            older = self._write_fixture_csv(raw / "2024_Directorio_Oficial_EE.csv")

            def extract_empty_csv(command, **_kwargs):
                (Path(command[-1]) / "2025_Directorio_Oficial_EE.csv").write_text(
                    self._CSV_HEADER, encoding="utf-8"
                )
                return MagicMock(returncode=0, stderr="")

            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ROOT_DIR", tmp),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    return_value=self._rar_response(),
                ),
                patch.object(
                    mineduc_establecimientos_extractor.shutil,
                    "which",
                    return_value="/usr/bin/unrar",
                ),
                patch.object(
                    mineduc_establecimientos_extractor.subprocess,
                    "run",
                    side_effect=extract_empty_csv,
                ),
            ):
                result = mineduc_establecimientos_extractor.fetch_data()

            self.assertEqual(result[0], older)
            self.assertEqual(result[1], "fallback")
            self.assertFalse((raw / "2025_Directorio_Oficial_EE.csv").exists())
            self.assertFalse((raw / "mineduc_directorio_2025.rar").exists())

    def test_only_unreadable_csv_backups_fail_closed(self):
        """Sin respaldo interpretable se informa ausencia de datos."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            (raw / "2025_Directorio_Oficial_EE.csv").write_bytes(b"bad header")
            with (
                patch.object(mineduc_establecimientos_extractor, "RAW_DIR", str(raw)),
                patch.object(mineduc_establecimientos_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_establecimientos_extractor,
                    "fetch_with_retry",
                    side_effect=OSError("offline"),
                ),
                self.assertRaisesRegex(FileNotFoundError, "No hay snapshots locales válidos"),
            ):
                mineduc_establecimientos_extractor.fetch_data()

    def test_extractor_dataset_name(self):
        """dataset_name retorna el identificador canónico."""
        self.assertEqual(
            mineduc_establecimientos_extractor.MineducEstablecimientosExtractor().dataset_name,
            "establecimientos_educacionales",
        )


# ── B6: Tests extendidos para extractores con cobertura parcial ──


class SaludExtractorExtendedTests(unittest.TestCase):
    """Fetch/write_staging/dry_run para salud_extractor (43% → +cobertura)."""

    def test_parse_csv_recovers_missing_codes_from_exact_dpa_match(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging = Path(tmpdir)
            source = staging / "salud.csv"
            _write_salud_csv(source)
            with source.open("a", encoding="utf-8") as handle:
                handle.write(
                    "\n202494;SOCIEDAD HERMANOS FUSTER LIMITADA;Centro Médico;Privado;Ambulatoria;07;Maule;None;Linares;No;;-35.85;-71.57;Vigente"
                    "\n202530;Centro Médico y Dental White Clinical;Centro Médico;Privado;Ambulatoria;09;La Araucanía;None;Curacautín;No;;-38.68;-71.87;Vigente"
                )
            (staging / "comunas.csv").write_text(
                "codigo_region,codigo_comuna,nombre_comuna_clean\n"
                "07,07401,linares\n09,09203,curacautin\n",
                encoding="utf-8",
            )

            with patch.object(salud_extractor, "STAGING_DIR", tmpdir):
                df = salud_extractor.parse_csv(source)

        repaired = df.filter(pl.col("codigo_establecimiento").is_in(["202494", "202530"]))
        self.assertEqual(repaired["codigo_comuna"].to_list(), ["07401", "09203"])

    def test_parse_csv_leaves_unmatched_missing_code_null(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging = Path(tmpdir)
            source = staging / "salud.csv"
            _write_salud_csv(source)
            with source.open("a", encoding="utf-8") as handle:
                handle.write(
                    "\n202530;Centro Médico y Dental White Clinical;Centro Médico;Privado;Ambulatoria;09;La Araucanía;None;Curacautín;No;;-38.68;-71.87;Vigente"
                )
            (staging / "comunas.csv").write_text(
                "codigo_region,codigo_comuna,nombre_comuna_clean\n07,07401,linares\n",
                encoding="utf-8",
            )

            with patch.object(salud_extractor, "STAGING_DIR", tmpdir):
                df = salud_extractor.parse_csv(source)

        unmatched = df.filter(pl.col("codigo_establecimiento") == "202530")
        self.assertIsNone(unmatched["codigo_comuna"].item())

    def test_fetch_csv_missing_resource_recovers_valid_snapshot(self):
        """Un catálogo CKAN sin recurso CSV activa el respaldo disponible."""
        package = MagicMock()
        package.json.return_value = {"result": {"resources": []}}
        package.__enter__.return_value = package

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "minsal_establecimientos_salud_20260101T000000Z.csv"
            _write_salud_csv(older)
            with (
                patch.object(salud_extractor, "RAW_DIR", tmpdir),
                patch.object(salud_extractor, "ensure_staging_directories"),
                patch.object(salud_extractor, "fetch_with_retry", return_value=package) as fetch,
            ):
                path, mode, url = salud_extractor.fetch_csv()

        self.assertEqual((path, mode, url), (older, "fallback", salud_extractor.PACKAGE_API_URL))
        fetch.assert_called_once()

    def test_fetch_csv_skips_corrupt_and_empty_newer_snapshots(self):
        """Los snapshots más nuevos pueden ser HTML o tener solo cabecera."""
        from requests import RequestException

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "minsal_establecimientos_salud_20260101T000000Z.csv"
            _write_salud_csv(older)
            (raw / "minsal_establecimientos_salud_20261008T000000Z.csv").write_text(
                "<html>offline</html>", encoding="utf-8"
            )
            empty = raw / "minsal_establecimientos_salud_20261009T000000Z.csv"
            empty.write_text(older.read_text(encoding="utf-8").splitlines()[0], encoding="utf-8")
            with (
                patch.object(salud_extractor, "RAW_DIR", tmpdir),
                patch.object(salud_extractor, "ensure_staging_directories"),
                patch.object(
                    salud_extractor, "fetch_with_retry", side_effect=RequestException("offline")
                ),
            ):
                path, mode, url = salud_extractor.fetch_csv()

        self.assertEqual((path, mode, url), (older, "fallback", salud_extractor.PACKAGE_API_URL))

    def test_fetch_csv_empty_live_download_recovers_previous_snapshot(self):
        """Un HTTP 200 con CSV vacío no debe declararse live."""
        package = MagicMock()
        package.json.return_value = {
            "result": {"resources": [{"format": "CSV", "url": "https://example.test/minsal.csv"}]}
        }
        package.__enter__.return_value = package

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "minsal_establecimientos_salud_20260101T000000Z.csv"
            _write_salud_csv(older)
            response = MagicMock()
            response.content = older.read_bytes().splitlines()[0] + b"\n"
            response.__enter__.return_value = response
            with (
                patch.object(salud_extractor, "RAW_DIR", tmpdir),
                patch.object(salud_extractor, "ensure_staging_directories"),
                patch.object(
                    salud_extractor, "fetch_with_retry", side_effect=[package, response]
                ) as fetch,
            ):
                path, mode, url = salud_extractor.fetch_csv()

            self.assertEqual(
                (path, mode, url), (older, "fallback", salud_extractor.PACKAGE_API_URL)
            )
            self.assertEqual(fetch.call_count, 2)

    def test_fetch_csv_valid_download_remains_live(self):
        """Una descarga MINSAL válida conserva la URL de origen y modo live."""
        package = MagicMock()
        package.json.return_value = {
            "result": {"resources": [{"format": "csv", "url": "https://example.test/minsal.csv"}]}
        }
        package.__enter__.return_value = package

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            source = raw / "fixture.csv"
            _write_salud_csv(source)
            response = MagicMock()
            response.content = source.read_bytes()
            response.__enter__.return_value = response
            with (
                patch.object(salud_extractor, "RAW_DIR", tmpdir),
                patch.object(salud_extractor, "ensure_staging_directories"),
                patch.object(salud_extractor, "fetch_with_retry", side_effect=[package, response]),
            ):
                path, mode, url = salud_extractor.fetch_csv()

            self.assertEqual(mode, "live")
            self.assertEqual(url, "https://example.test/minsal.csv")
            self.assertEqual(salud_extractor.parse_csv(path).height, 1)

    def test_write_staging_persists_csv_and_metadata(self):
        df = pl.DataFrame(
            {
                "codigo_establecimiento": ["1001"],
                "nombre_establecimiento": ["Hospital Test"],
                "tipo_establecimiento": ["Hospital"],
                "dependencia_administrativa": ["SNSS"],
                "nivel_atencion": ["Alta"],
                "codigo_region": ["01"],
                "nombre_region": ["Tarapaca"],
                "codigo_comuna": ["01101"],
                "nombre_comuna": ["Iquique"],
                "tiene_servicio_urgencia": ["Si"],
                "tipo_urgencia": ["Urgencia"],
                "latitud": [-20.214],
                "longitud": [-70.152],
                "estado_funcionamiento": ["Vigente"],
            }
        )
        metadata = {
            "dataset": "establecimientos_salud",
            "source_mode": "live",
            "record_count": df.height,
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "establecimientos_salud.csv"
            metadata_path = Path(tmpdir) / "establecimientos_salud.metadata.json"
            with (
                patch.object(salud_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(salud_extractor, "METADATA_PATH", str(metadata_path)),
            ):
                result = salud_extractor.SaludExtractor().write_staging(df, metadata)
            self.assertEqual(result, csv_path)
            self.assertTrue(csv_path.exists())
            self.assertTrue(metadata_path.exists())
            saved_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(saved_meta["record_count"], df.height)

    def test_run_dry_run_returns_validation_without_writing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "test_salud.csv"
            _write_salud_csv(csv_path)
            staging_csv = Path(tmpdir) / "establecimientos_salud.csv"
            staging_meta = Path(tmpdir) / "establecimientos_salud.metadata.json"
            with (
                patch.object(salud_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(salud_extractor, "METADATA_PATH", str(staging_meta)),
                patch.object(
                    salud_extractor,
                    "fetch_csv",
                    return_value=(csv_path, "live", "https://example.com"),
                ),
            ):
                extractor = salud_extractor.SaludExtractor()
                result = extractor.run(dry_run=True)
            self.assertIn("status", result)
            self.assertFalse(staging_csv.exists())
            self.assertFalse(staging_meta.exists())


class SieduExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para siedu_extractor (52% → +cobertura)."""

    def test_write_staging_persists_csv_and_metadata(self):
        df = siedu_extractor.normalize_rows(siedu_extractor.FALLBACK_ROWS)
        metadata = {
            "dataset": "indicadores_urbanos_siedu",
            "source_mode": "fallback",
            "record_count": df.height,
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "indicadores_urbanos_siedu.csv"
            metadata_path = Path(tmpdir) / "indicadores_urbanos_siedu.metadata.json"
            with (
                patch.object(siedu_extractor, "STAGING_CSV_PATH", csv_path),
                patch.object(siedu_extractor, "METADATA_PATH", metadata_path),
            ):
                result = siedu_extractor.SieduExtractor().write_staging(df, metadata)
            self.assertEqual(result, csv_path)
            self.assertTrue(csv_path.exists())
            saved_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(saved_meta["record_count"], df.height)


class MineducResultadosExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para mineduc_resultados_extractor (54% → +cobertura)."""

    def test_fetch_and_normalize_produces_expected_schema(self):
        with patch.object(
            mineduc_resultados_extractor,
            "fetch_data",
            return_value=(
                mineduc_resultados_extractor.FALLBACK_ROWS,
                "fallback",
                "https://example.com",
                [],
            ),
        ):
            extractor = mineduc_resultados_extractor.MineducResultadosExtractor()
            raw = extractor.fetch()
            df = extractor.normalize(raw)
        required = {
            "anio",
            "codigo_comuna",
            "matricula_total",
            "asistencia_promedio",
            "tasa_aprobacion",
            "tasa_reprobacion",
            "tasa_retiro",
            "establecimientos_reportados",
        }
        self.assertTrue(required.issubset(df.columns))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)

    def test_run_dry_run_does_not_write_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            staging_dir = Path(tmp)
            csv_path = staging_dir / "resultados_educacionales.csv"
            meta_path = staging_dir / "resultados_educacionales.metadata.json"
            with (
                patch.object(
                    mineduc_resultados_extractor,
                    "fetch_data",
                    return_value=(
                        mineduc_resultados_extractor.FALLBACK_ROWS,
                        "fallback",
                        "url",
                        [],
                    ),
                ),
                patch.object(mineduc_resultados_extractor, "STAGING_DIR", staging_dir),
                patch.object(mineduc_resultados_extractor, "STAGING_CSV_PATH", csv_path),
                patch.object(mineduc_resultados_extractor, "METADATA_PATH", meta_path),
            ):
                result = mineduc_resultados_extractor.MineducResultadosExtractor().run(dry_run=True)
            self.assertEqual(result["status"], "ok")
            self.assertFalse(csv_path.exists())
            self.assertFalse(meta_path.exists())

    def test_fetch_data_uses_labeled_fallback_when_unrar_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir)
            response = MagicMock()
            response.content = b"RAR archive"
            response.__enter__.return_value = response
            missing_unrar = str(raw_dir / "unrar-not-installed")
            with (
                patch.object(mineduc_resultados_extractor, "RAW_DIR", raw_dir),
                patch.object(mineduc_resultados_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_resultados_extractor, "fetch_with_retry", return_value=response
                ),
                patch.object(
                    mineduc_resultados_extractor, "_find_unrar", return_value=missing_unrar
                ),
                patch.object(mineduc_resultados_extractor.shutil, "which", return_value=None),
            ):
                rows, mode, source_url, notes = mineduc_resultados_extractor.fetch_data()

        self.assertEqual(rows, mineduc_resultados_extractor.FALLBACK_ROWS)
        self.assertEqual(mode, "fallback")
        self.assertEqual(source_url, mineduc_resultados_extractor.DOWNLOAD_URL)
        self.assertTrue(any("RuntimeError: unrar no está disponible" in note for note in notes))

    def test_process_aborts_before_staging_when_validation_fails(self):
        with (
            patch.object(
                mineduc_resultados_extractor,
                "fetch_data",
                return_value=(
                    mineduc_resultados_extractor.FALLBACK_ROWS,
                    "fallback",
                    "https://example.test/results.rar",
                    [],
                ),
            ),
            patch.object(
                mineduc_resultados_extractor.MineducResultadosExtractor,
                "validate",
                return_value={"status": "error", "errors": ["registro inválido"]},
            ),
            patch.object(
                mineduc_resultados_extractor.MineducResultadosExtractor, "write_staging"
            ) as write_staging,
            self.assertRaisesRegex(SystemExit, "registro inválido"),
        ):
            mineduc_resultados_extractor.process_mineduc_resultados()

        write_staging.assert_not_called()


class SinimFinanzasExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para sinim_finanzas_extractor (54% → +cobertura)."""

    def test_fetch_and_normalize_produces_expected_schema(self):
        with patch.object(
            sinim_finanzas_extractor,
            "fetch_data",
            return_value=(
                sinim_finanzas_extractor.FALLBACK_ROWS,
                "fallback",
                "https://example.com",
                [],
            ),
        ):
            extractor = sinim_finanzas_extractor.SinimFinanzasExtractor()
            raw = extractor.fetch()
            df = extractor.normalize(raw)
        required = {
            "anio",
            "codigo_comuna",
            "nombre_comuna",
            "ingresos_totales",
            "gastos_totales",
            "ingresos_propios_permanentes",
            "fondo_comun_municipal",
            "gasto_personal",
            "gasto_inversion",
        }
        self.assertTrue(required.issubset(df.columns))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)


class CensoExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para censo_extractor (56% → +cobertura)."""

    def test_dry_run_does_not_write_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "censo.xlsx"
            _write_censo_workbook(workbook)
            csv_path = Path(tmpdir) / "censo_comunal.csv"
            meta_path = Path(tmpdir) / "censo_comunal.metadata.json"
            with (
                patch.object(censo_extractor, "fetch_workbook", return_value=(workbook, "live")),
                patch.object(censo_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(censo_extractor, "METADATA_PATH", str(meta_path)),
            ):
                result = censo_extractor.CensoExtractor().run(dry_run=True)
            self.assertIn("status", result)
            self.assertFalse(csv_path.exists())
            self.assertFalse(meta_path.exists())

    def test_valid_live_censo_workbook_retains_provenance(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            fixture = raw / "fixture.xlsx"
            _write_censo_workbook(fixture)
            target = raw / "ine_censo2024_comunal_20261010T160000Z.xlsx"
            response = MagicMock()
            response.content = fixture.read_bytes()
            response.__enter__.return_value = response
            with (
                patch.object(censo_extractor, "RAW_DIR", str(raw)),
                patch.object(censo_extractor, "_snapshot_path", return_value=target),
                patch.object(censo_extractor, "ensure_staging_directories"),
                patch.object(censo_extractor, "fetch_with_retry", return_value=response),
            ):
                path, mode = censo_extractor.fetch_workbook()
                df = censo_extractor.parse_workbook(path)
                result = censo_extractor._build_extraction_result(
                    df, path, mode, datetime.datetime.now(datetime.UTC)
                )

            self.assertEqual((path, mode), (target, "live"))
            self.assertEqual(df.height, 1)
            self.assertEqual(result.snapshot_hash, result.compute_hash(target))
            self.assertEqual(result.raw_snapshot_path, target)
            self.assertEqual(result.source_detail, "official_xlsx")

    def test_invalid_live_censo_workbook_recovers_valid_snapshot(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            backup = raw / "ine_censo2024_comunal_20260901T010101Z.xlsx"
            _write_censo_workbook(backup)
            target = raw / "ine_censo2024_comunal_20261010T160000Z.xlsx"
            response = MagicMock()
            response.content = b"<html>source unavailable</html>"
            response.__enter__.return_value = response
            with (
                patch.object(censo_extractor, "RAW_DIR", str(raw)),
                patch.object(censo_extractor, "_snapshot_path", return_value=target),
                patch.object(censo_extractor, "ensure_staging_directories"),
                patch.object(censo_extractor, "fetch_with_retry", return_value=response),
            ):
                path, mode = censo_extractor.fetch_workbook()
                result = censo_extractor._build_extraction_result(
                    censo_extractor.parse_workbook(path),
                    path,
                    mode,
                    datetime.datetime.now(datetime.UTC),
                )
            metadata = result.to_staging_metadata("INE", censo_extractor.CENSO_URL)
            self.assertEqual((path, mode), (backup, "fallback"))
            self.assertEqual(result.snapshot_hash, result.compute_hash(backup))
            self.assertEqual(metadata["snapshot_reference"], str(backup))
            self.assertEqual(metadata["source_mode"], "fallback")
            self.assertEqual(metadata["source_detail"], "raw_snapshot_recovery")
            self.assertEqual(target.read_bytes(), response.content)

    def test_censo_network_failure_skips_empty_and_corrupt_newer_snapshots(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            backup = raw / "ine_censo2024_comunal_20260901T010101Z.xlsx"
            _write_censo_workbook(backup)
            (raw / "ine_censo2024_comunal_20260902T010101Z.xlsx").write_bytes(b"not an xlsx")
            empty = raw / "ine_censo2024_comunal_20260903T010101Z.xlsx"
            workbook = openpyxl.Workbook()
            workbook.active.title = "2"
            workbook.create_sheet("4")
            workbook.save(empty)
            with (
                patch.object(censo_extractor, "RAW_DIR", str(raw)),
                patch.object(censo_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_extractor,
                    "fetch_with_retry",
                    side_effect=censo_extractor.requests.RequestException("offline"),
                ),
            ):
                path, mode = censo_extractor.fetch_workbook()

            self.assertEqual((path, mode), (backup, "fallback"))

    def test_censo_no_usable_snapshot_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            (raw / "ine_censo2024_comunal_20260901T010101Z.xlsx").write_bytes(b"broken snapshot")
            target = raw / "ine_censo2024_comunal_20261010T160000Z.xlsx"
            response = MagicMock()
            response.content = b"broken live xlsx"
            response.__enter__.return_value = response
            with (
                patch.object(censo_extractor, "RAW_DIR", str(raw)),
                patch.object(censo_extractor, "_snapshot_path", return_value=target),
                patch.object(censo_extractor, "ensure_staging_directories"),
                patch.object(censo_extractor, "fetch_with_retry", return_value=response),
                self.assertRaises(censo_extractor.BadZipFile),
            ):
                censo_extractor.fetch_workbook()

    def test_process_censo_writes_validated_staging_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            workbook = root / "censo.xlsx"
            _write_censo_workbook(workbook)
            csv_path = root / "censo_comunal.csv"
            metadata_path = root / "censo_comunal.metadata.json"
            with (
                patch.object(censo_extractor, "fetch_workbook", return_value=(workbook, "live")),
                patch.object(
                    censo_extractor.CensoExtractor,
                    "validate",
                    return_value={"status": "ok"},
                ),
                patch.object(censo_extractor, "ensure_staging_directories"),
                patch.object(censo_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(censo_extractor, "METADATA_PATH", str(metadata_path)),
            ):
                written_path = censo_extractor.process_censo()

            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(written_path, str(csv_path))
            self.assertTrue(csv_path.is_file())
            self.assertEqual(metadata["dataset"], "censo_comunal")
            self.assertEqual(metadata["source_mode"], "live")
            self.assertEqual(metadata["source_detail"], "official_xlsx")
            self.assertEqual(metadata["record_count"], 1)

    def test_process_censo_aborts_before_staging_when_validation_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "censo.xlsx"
            _write_censo_workbook(workbook)
            csv_path = Path(tmpdir) / "censo_comunal.csv"
            with (
                patch.object(censo_extractor, "fetch_workbook", return_value=(workbook, "live")),
                patch.object(
                    censo_extractor.CensoExtractor,
                    "validate",
                    return_value={"status": "error", "errors": ["censo inválido"]},
                ),
                patch.object(censo_extractor, "STAGING_CSV_PATH", str(csv_path)),
                self.assertRaisesRegex(SystemExit, "censo inválido"),
            ):
                censo_extractor.process_censo()

            self.assertFalse(csv_path.exists())


class CensoHogaresViviendasExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para censo_hogares_viviendas (60% → +cobertura)."""

    def test_fetch_workbook_rejects_truncated_household_sheet_and_recovers_snapshot(self):
        """Una hoja de hogares truncada no debe aceptarse como workbook utilizable."""
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            backup = raw / "ine_censo2024_hogares_viviendas_20260901T010101Z.xlsx"
            _write_censo_hogares_viviendas_workbook(backup)

            invalid_live = raw / "truncated.xlsx"
            workbook = openpyxl.Workbook()
            viviendas = workbook.active
            viviendas.title = "2"
            viviendas.cell(row=5, column=1, value=1)
            viviendas.cell(row=5, column=2, value="Tarapacá")
            viviendas.cell(row=5, column=3, value=11)
            viviendas.cell(row=5, column=4, value="Iquique")
            viviendas.cell(row=5, column=5, value=1101)
            viviendas.cell(row=5, column=6, value="Iquique")
            viviendas.cell(row=5, column=7, value=120)
            viviendas.cell(row=5, column=8, value=100)
            viviendas.cell(row=5, column=9, value=18)
            viviendas.cell(row=5, column=10, value=2)
            hogares = workbook.create_sheet("6")
            hogares.cell(row=5, column=5, value=1101)
            hogares.cell(row=5, column=7, value=90)
            workbook.save(invalid_live)
            workbook.close()

            response = MagicMock()
            response.content = invalid_live.read_bytes()
            response.__enter__.return_value = response
            with (
                patch.object(censo_hogares_viviendas_extractor, "RAW_DIR", raw),
                patch.object(censo_hogares_viviendas_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_with_retry",
                    return_value=response,
                ),
            ):
                path, mode = censo_hogares_viviendas_extractor.fetch_workbook()

            self.assertEqual((path, mode), (backup, "fallback"))
            df = censo_hogares_viviendas_extractor.parse_workbook(path)
            self.assertIn("hogares_censados", df.columns)
            self.assertEqual(df["hogares_censados"].item(), 90)

    def test_fetch_workbook_invalid_live_xlsx_uses_previous_valid_snapshot(self):
        """Un HTTP 200 con contenido inválido no se declara como datos live."""
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            backup = raw / "ine_censo2024_hogares_viviendas_20260901T010101Z.xlsx"
            _write_censo_hogares_viviendas_workbook(backup)
            response = MagicMock()
            response.content = b"<html>fuente fuera de servicio</html>"
            response.__enter__.return_value = response
            with (
                patch.object(censo_hogares_viviendas_extractor, "RAW_DIR", raw),
                patch.object(censo_hogares_viviendas_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_with_retry",
                    return_value=response,
                ),
            ):
                path, mode = censo_hogares_viviendas_extractor.fetch_workbook()

            self.assertEqual((path, mode), (backup, "fallback"))
            self.assertEqual(censo_hogares_viviendas_extractor.parse_workbook(path).height, 1)

    def test_fetch_workbook_skips_empty_and_corrupt_recent_snapshots(self):
        """Con la red caída, recupera un XLSX más antiguo realmente parseable."""
        import requests as _requests

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            backup = raw / "ine_censo2024_hogares_viviendas_20260901T010101Z.xlsx"
            _write_censo_hogares_viviendas_workbook(backup)
            newer = raw / "ine_censo2024_hogares_viviendas_20260902T010101Z.xlsx"
            newer.write_bytes(b"not an xlsx")
            empty = raw / "ine_censo2024_hogares_viviendas_20260903T010101Z.xlsx"
            wb = openpyxl.Workbook()
            wb.active.title = "2"
            wb.create_sheet("6")
            wb.save(empty)
            with (
                patch.object(censo_hogares_viviendas_extractor, "RAW_DIR", raw),
                patch.object(censo_hogares_viviendas_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_with_retry",
                    side_effect=_requests.RequestException("offline"),
                ),
            ):
                path, mode = censo_hogares_viviendas_extractor.fetch_workbook()

        self.assertEqual((path, mode), (backup, "fallback"))

    def test_fetch_workbook_no_usable_snapshots_raises(self):
        """No inventa una recuperación exitosa cuando todos los XLSX fallan."""
        from zipfile import BadZipFile

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            (raw / "ine_censo2024_hogares_viviendas_20260901T010101Z.xlsx").write_bytes(
                b"broken snapshot"
            )
            response = MagicMock()
            response.content = b"bad live xlsx"
            response.__enter__.return_value = response
            with (
                patch.object(censo_hogares_viviendas_extractor, "RAW_DIR", raw),
                patch.object(censo_hogares_viviendas_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_with_retry",
                    return_value=response,
                ),
                self.assertRaises(BadZipFile),
            ):
                censo_hogares_viviendas_extractor.fetch_workbook()

    def test_fetch_workbook_valid_live_xlsx_remains_live(self):
        """La descarga oficial correcta conserva su modo y contenido."""
        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            fixture = raw / "fixture.xlsx"
            _write_censo_hogares_viviendas_workbook(fixture)
            response = MagicMock()
            response.content = fixture.read_bytes()
            response.__enter__.return_value = response
            with (
                patch.object(censo_hogares_viviendas_extractor, "RAW_DIR", raw),
                patch.object(censo_hogares_viviendas_extractor, "ensure_staging_directories"),
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_with_retry",
                    return_value=response,
                ),
            ):
                path, mode = censo_hogares_viviendas_extractor.fetch_workbook()
                df = censo_hogares_viviendas_extractor.parse_workbook(path)

            self.assertEqual(mode, "live")
            self.assertEqual(df.height, 1)
            self.assertEqual(df["codigo_comuna"].to_list(), ["01101"])

    def test_dry_run_does_not_write_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workbook = Path(tmpdir) / "hogares.xlsx"
            _write_censo_hogares_viviendas_workbook(workbook)
            csv_path = Path(tmpdir) / "censo_hogares_viviendas.csv"
            meta_path = Path(tmpdir) / "censo_hogares_viviendas.metadata.json"
            with (
                patch.object(
                    censo_hogares_viviendas_extractor,
                    "fetch_workbook",
                    return_value=(workbook, "live"),
                ),
                patch.object(censo_hogares_viviendas_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(censo_hogares_viviendas_extractor, "METADATA_PATH", str(meta_path)),
            ):
                result = censo_hogares_viviendas_extractor.CensoHogaresViviendasExtractor().run(
                    dry_run=True
                )
            self.assertIn("status", result)
            self.assertFalse(csv_path.exists())


class ResExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para res_extractor (60% → +cobertura)."""

    def test_write_staging_persists_csv_and_metadata(self):
        df = pl.DataFrame(
            {
                "rut": ["76286049-K"],
                "razon_social": ["Test EIRL"],
                "codigo_sociedad": ["EIRL"],
                "tipo_actuacion": ["CONSTITUCION"],
                "capital": [1000000],
                "fecha_actuacion": [datetime.date(2022, 5, 2)],
                "fecha_registro": [datetime.date(2022, 5, 2)],
                "fecha_aprobacion_sii": [datetime.date(2022, 5, 2)],
                "anio": [2022],
                "mes": ["Mayo"],
                "comuna_tributaria": ["Santiago"],
                "region_tributaria": ["13"],
                "comuna_social": ["Santiago"],
                "region_social": ["13"],
            }
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "empresas.csv"
            meta_path = Path(tmpdir) / "empresas.metadata.json"
            with (
                patch.object(res_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(res_extractor, "METADATA_PATH", str(meta_path)),
            ):
                result = res_extractor.ResExtractor().write_staging(df, {"source_mode": "fallback"})
            self.assertEqual(result, csv_path)
            self.assertTrue(csv_path.exists())
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["dataset"], "empresas")

    def test_dry_run_does_not_write_files(self):
        csv_content = (
            "ID;RUT;Razon Social;Fecha de actuacion (1era firma);Fecha de registro (ultima firma);"
            "Fecha de aprobacion x SII;Anio;Mes;Comuna Tributaria;Region Tributaria;"
            "Codigo de sociedad;Tipo de actuacion;Capital;Comuna Social;Region Social\n"
            "1;76286049-K;Test EIRL;02-05-2022;02-05-2022;02-05-2022;"
            "2022;Mayo;Santiago;13;EIRL;CONSTITUCION;1000000;Santiago;13\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "empresas.csv"
            meta_path = Path(tmpdir) / "empresas.metadata.json"
            with (
                patch.object(
                    res_extractor,
                    "fetch_resources",
                    return_value=([csv_content.encode("utf-8")], "live", "full", "test"),
                ),
                patch.object(res_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(res_extractor, "METADATA_PATH", str(meta_path)),
            ):
                result = res_extractor.ResExtractor().run(dry_run=True)
                self.assertIn("status", result)
                self.assertFalse(csv_path.exists())
                self.assertFalse(meta_path.exists())


class SubdereExtractorExtendedTests(unittest.TestCase):
    """Tests extendidos para subdere_extractor (54% → +cobertura)."""

    def test_dry_run_does_not_write_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            meta_path = Path(tmpdir) / "comunas.metadata.json"
            with (
                patch.object(subdere_extractor, "STAGING_DIR", tmpdir),
                patch.object(subdere_extractor, "METADATA_PATH", str(meta_path)),
                patch.object(subdere_extractor, "fetch_bcn_comunas") as fetch,
            ):
                fetch.return_value = (
                    pl.DataFrame(subdere_extractor.DPA_FALLBACK_DATA[:2]),
                    0,
                    0,
                    0,
                )
                result = subdere_extractor.SubdereExtractor().run(dry_run=True)
                self.assertIn("status", result)
                self.assertFalse(meta_path.exists())

    def test_write_staging_persists_csv_and_metadata(self):
        df = pl.DataFrame(subdere_extractor.DPA_FALLBACK_DATA[:2])
        with tempfile.TemporaryDirectory() as tmpdir:
            meta_path = Path(tmpdir) / "comunas.metadata.json"
            with (
                patch.object(subdere_extractor, "STAGING_DIR", tmpdir),
                patch.object(subdere_extractor, "METADATA_PATH", str(meta_path)),
            ):
                result = subdere_extractor.SubdereExtractor().write_staging(
                    df, {"source_mode": "live"}
                )
            output_csv = Path(tmpdir) / "comunas.csv"
            self.assertEqual(result, output_csv)
            self.assertTrue(output_csv.exists())
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["dataset"], "comunas")


class HttpUtilsRetryTests(unittest.TestCase):
    """Tests de reintentos HTTP para http_utils.fetch_with_retry e _is_retryable."""

    def test_succeeds_on_first_attempt(self):
        """Sin fallos, retorna la respuesta directamente sin reintentar."""
        from src.extractors.http_utils import fetch_with_retry

        ok_resp = mock_response({"ok": True})
        mock_get = MagicMock(return_value=ok_resp)
        result = fetch_with_retry("https://example.com", get_fn=mock_get, timeout=5)
        self.assertEqual(result.status_code, 200)
        mock_get.assert_called_once_with("https://example.com", timeout=5)

    def test_retries_on_connection_error_and_succeeds(self):
        """Reintenta en ConnectionError transitorio y retorna respuesta al tercer intento.

        El sleep se inyecta (Plan 080): tenacity captura nap.sleep en
        import-time, así que @patch("tenacity.nap.sleep") no surte efecto y
        los tests dormían 2+4=6s reales. Con sleep=mock, se verifica el
        backoff sin esperar."""
        import requests as _req

        from src.extractors.http_utils import fetch_with_retry

        ok_resp = mock_response({"ok": True})
        mock_get = MagicMock(
            side_effect=[
                _req.exceptions.ConnectionError("fallo transitorio 1"),
                _req.exceptions.ConnectionError("fallo transitorio 2"),
                ok_resp,
            ]
        )
        mock_sleep = MagicMock()
        result = fetch_with_retry(
            "https://example.com",
            get_fn=mock_get,
            max_attempts=3,
            sleep=mock_sleep,
            timeout=5,
        )
        self.assertEqual(mock_get.call_count, 3)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(mock_sleep.call_count, 2)

    def test_raises_after_max_attempts_exhausted(self):
        """Propaga ConnectionError tras agotar todos los reintentos (reraise=True)."""
        import requests as _req

        from src.extractors.http_utils import fetch_with_retry

        mock_get = MagicMock(side_effect=_req.exceptions.ConnectionError("sin red"))
        mock_sleep = MagicMock()
        with self.assertRaises(_req.exceptions.ConnectionError):
            fetch_with_retry(
                "https://example.com",
                get_fn=mock_get,
                max_attempts=2,
                sleep=mock_sleep,
                timeout=5,
            )
        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(mock_sleep.call_count, 1)

    def test_does_not_retry_4xx(self):
        """No reintenta errores del cliente (4xx) — los retorna tal cual."""
        from src.extractors.http_utils import fetch_with_retry

        not_found = mock_response(None, status_code=404)
        mock_get = MagicMock(return_value=not_found)
        mock_sleep = MagicMock()
        result = fetch_with_retry(
            "https://example.com", get_fn=mock_get, sleep=mock_sleep, timeout=5
        )
        self.assertEqual(result.status_code, 404)
        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

    def test_retries_on_5xx_and_succeeds(self):
        """Reintenta respuestas 5xx hasta recuperarse en el segundo intento."""
        import requests as _req

        from src.extractors.http_utils import fetch_with_retry

        err_resp = MagicMock()
        err_resp.status_code = 503
        err_resp.raise_for_status.side_effect = _req.exceptions.HTTPError(
            "503 Service Unavailable", response=err_resp
        )
        ok_resp = mock_response({"ok": True})
        mock_get = MagicMock(side_effect=[err_resp, ok_resp])
        mock_sleep = MagicMock()
        result = fetch_with_retry(
            "https://example.com",
            get_fn=mock_get,
            max_attempts=3,
            sleep=mock_sleep,
            timeout=5,
        )
        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(mock_sleep.call_count, 1)

    def test_is_retryable_connection_error(self):
        """_is_retryable: True para requests.exceptions.ConnectionError."""
        import requests as _req

        from src.extractors.http_utils import _is_retryable

        self.assertTrue(_is_retryable(_req.exceptions.ConnectionError()))

    def test_is_retryable_timeout(self):
        """_is_retryable: True para requests.exceptions.Timeout."""
        import requests as _req

        from src.extractors.http_utils import _is_retryable

        self.assertTrue(_is_retryable(_req.exceptions.Timeout()))

    def test_is_retryable_5xx(self):
        """_is_retryable: True para HTTPError con status >= 500."""
        import requests as _req

        from src.extractors.http_utils import _is_retryable

        resp = MagicMock()
        resp.status_code = 503
        exc = _req.exceptions.HTTPError(response=resp)
        self.assertTrue(_is_retryable(exc))

    def test_is_not_retryable_4xx(self):
        """_is_retryable: False para HTTPError con status < 500."""
        import requests as _req

        from src.extractors.http_utils import _is_retryable

        resp = MagicMock()
        resp.status_code = 404
        exc = _req.exceptions.HTTPError(response=resp)
        self.assertFalse(_is_retryable(exc))

    def test_is_not_retryable_generic_exception(self):
        """_is_retryable: False para excepciones no HTTP."""
        from src.extractors.http_utils import _is_retryable

        self.assertFalse(_is_retryable(ValueError("algo inesperado")))


class StealthGetTests(unittest.TestCase):
    """`http_utils.stealth_get`: anti-403 por fingerprint TLS / User-Agent.

    Contexto real (2026-09-25): el extractor de permisos de edificación cayó a
    fallback en CI dos veces consecutivas (MINVU/CEDOC) mientras la fuente
    respondía 200 desde local; `subdere` ya usaba este patrón y se consolidó
    como helper compartido. Regresión a evitar: que el GET vuelva a salir con
    el cliente por defecto sin impersonación ni headers de navegador.
    """

    def test_uses_chrome_impersonation_when_curl_cffi_available(self):
        from src.extractors import http_utils as hu

        captured = {}

        def fake_fetch(url, **kwargs):
            captured.update(kwargs)
            return mock_response({"ok": True})

        with (
            patch.object(hu, "_CURL_CFFI_AVAILABLE", True),
            patch.object(hu, "fetch_with_retry", side_effect=fake_fetch),
        ):
            hu.stealth_get("https://example.com", timeout=5)
        self.assertEqual(captured.get("impersonate"), "chrome124")
        self.assertIn("get_fn", captured)

    def test_falls_back_to_browser_headers_without_curl_cffi(self):
        from src.extractors import http_utils as hu

        captured = {}

        def fake_fetch(url, **kwargs):
            captured.update(kwargs)
            return mock_response({"ok": True})

        with (
            patch.object(hu, "_CURL_CFFI_AVAILABLE", False),
            patch.object(hu, "fetch_with_retry", side_effect=fake_fetch),
        ):
            hu.stealth_get("https://example.com", timeout=5)
        self.assertIn("Mozilla", captured["headers"]["User-Agent"])
        self.assertIn("es-CL", captured["headers"]["Accept-Language"])
        self.assertNotIn("impersonate", captured)

    def test_caller_headers_win_over_defaults(self):
        from src.extractors import http_utils as hu

        captured = {}

        def fake_fetch(url, **kwargs):
            captured.update(kwargs)
            return mock_response({"ok": True})

        with (
            patch.object(hu, "_CURL_CFFI_AVAILABLE", False),
            patch.object(hu, "fetch_with_retry", side_effect=fake_fetch),
        ):
            hu.stealth_get("https://example.com", headers={"X-Test": "1"})
        self.assertEqual(captured["headers"]["X-Test"], "1")
        self.assertIn("Mozilla", captured["headers"]["User-Agent"])


class PobrezaComunalExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de pobreza comunal (CASEN / SAE)."""

    @staticmethod
    def _write_mds_xlsx(path: Path) -> Path:
        """Create a real but tiny MDS-layout workbook without external requests."""
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Estimaciones pobreza comunal"])
        sheet.append([])
        sheet.append(["Código", "Región", "Comuna", "Población", "Pobreza", "Tasa", "LI", "LS"])
        sheet.append([1101, "Tarapacá", "Iquique", 229674, 18000, 0.05, 0.04, 0.06])
        workbook.save(path)
        return path

    @staticmethod
    def _write_empty_mds_xlsx(path: Path) -> Path:
        """XLSX con estructura válida pero sin estimaciones comunales."""
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Estimaciones pobreza comunal"])
        sheet.append([])
        sheet.append(["Código", "Región", "Comuna", "Población", "Pobreza", "Tasa", "LI", "LS"])
        workbook.save(path)
        return path

    def test_invalid_live_xlsx_recovers_latest_valid_older_snapshot(self):
        """An HTTP-success HTML payload must not supersede a valid old workbook."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            older = self._write_mds_xlsx(raw / "mds_pobreza_comunal_ingresos_20260101T000000Z.xlsx")
            corrupt = raw / "mds_pobreza_comunal_ingresos_20261009T000000Z.xlsx"
            corrupt.write_bytes(b"<html>service temporarily unavailable</html>")

            def download(_url, label):
                if label == "ingresos":
                    return corrupt
                raise OSError("multidimensional offline")

            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=download),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["codigo_comuna"], "01101")
        self.assertEqual(rows[0]["dimension"], "ingresos")
        self.assertEqual(mode, "fallback")
        self.assertTrue(any(corrupt.name in note and "inválido" in note for note in notes))
        self.assertTrue(any(older.name in note for note in notes))

    def test_corrupt_snapshots_without_valid_backup_use_labeled_fallback(self):
        """Unavailable or corrupt source data must not masquerade as live."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            corrupt = Path(tmp) / "mds_pobreza_comunal_ingresos_20261009T000000Z.xlsx"
            corrupt.write_bytes(b"not a zip file")

            def download(_url, label):
                if label == "ingresos":
                    return corrupt
                raise OSError("multidimensional offline")

            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=download),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(rows, pobreza_extractor.FALLBACK_ROWS)
        self.assertTrue(any("sin datos" in note for note in notes))
        self.assertTrue(any("snapshot inválido" in note for note in notes))

    def test_http_failure_skips_corrupt_newest_stored_snapshot(self):
        """A failed download should search older snapshots until one parses."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            older = self._write_mds_xlsx(raw / "mds_pobreza_comunal_ingresos_20260101T000000Z.xlsx")
            bad = raw / "mds_pobreza_comunal_ingresos_20261009T000000Z.xlsx"
            bad.write_bytes(b"broken xlsx")
            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=OSError("offline")),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual([row["codigo_comuna"] for row in rows], ["01101"])
        self.assertTrue(any(bad.name in note for note in notes))
        self.assertTrue(any(older.name in note for note in notes))

    def test_valid_xlsx_download_remains_live(self):
        """The successful path must not be mislabeled as snapshot fallback."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            valid = self._write_mds_xlsx(Path(tmp) / "download.xlsx")

            def download(_url, label):
                if label == "ingresos":
                    return valid
                raise OSError("multidimensional offline")

            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=download),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "live")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["dimension"], "ingresos")
        self.assertTrue(any("1 comunas" in note for note in notes))

    def test_empty_live_xlsx_recovers_older_valid_snapshot(self):
        """Un HTTP 200 con XLSX vacío no debe bloquear el respaldo ni marcar live."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            older = self._write_mds_xlsx(raw / "mds_pobreza_comunal_ingresos_20260101T000000Z.xlsx")
            empty = self._write_empty_mds_xlsx(
                raw / "mds_pobreza_comunal_ingresos_20261009T000000Z.xlsx"
            )

            def download(_url, label):
                if label == "ingresos":
                    return empty
                raise OSError("multidimensional offline")

            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=download),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual([row["codigo_comuna"] for row in rows], ["01101"])
        self.assertTrue(any(empty.name in n and "inválido" in n for n in notes))
        self.assertTrue(any(older.name in n for n in notes))
        self.assertFalse(any("desde URL oficial" in n for n in notes))

    def test_offline_fetch_skips_parseable_but_empty_newer_snapshot(self):
        """Un snapshot XLSX legible pero sin datos no desplaza otro anterior."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            older = self._write_mds_xlsx(raw / "mds_pobreza_comunal_ingresos_20260101T000000Z.xlsx")
            empty = self._write_empty_mds_xlsx(
                raw / "mds_pobreza_comunal_ingresos_20261009T000000Z.xlsx"
            )
            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=OSError("offline")),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["dimension"], "ingresos")
        self.assertTrue(any(empty.name in n and "inválido" in n for n in notes))
        self.assertTrue(any(older.name in n for n in notes))

    def test_all_empty_live_xlsx_use_labeled_minimal_fallback(self):
        """Ninguna estimación real: solo devolver fallback explícito."""
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            ingresos = self._write_empty_mds_xlsx(raw / "ingresos.xlsx")
            multi = self._write_empty_mds_xlsx(raw / "multidimensional.xlsx")

            def download(_url, label):
                return ingresos if label == "ingresos" else multi

            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmp),
                patch.object(pobreza_extractor, "ensure_staging_directories"),
                patch.object(pobreza_extractor, "_download_xlsx", side_effect=download),
            ):
                rows, mode, _, notes = pobreza_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(rows, pobreza_extractor.FALLBACK_ROWS)
        self.assertEqual(sum("sin datos" in n for n in notes), 2)
        self.assertFalse(any("desde URL oficial" in n for n in notes))

    def test_normalize_rows_writes_required_schema(self):
        """normalize_rows produce las columnas requeridas con tipos correctos."""
        from src.extractors.pobreza_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        required = {
            "codigo_region",
            "codigo_comuna",
            "nombre_comuna",
            "anio",
            "dimension",
            "tasa",
            "limite_inferior",
            "limite_superior",
            "metodologia",
            "fuente",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertEqual(df["codigo_region"].dtype, pl.String)
        self.assertGreater(df.height, 0)

    def test_normalize_rows_fills_missing_optional_fields_with_contract_types(self):
        from src.extractors.pobreza_extractor import normalize_rows

        df = normalize_rows(
            [{"codigo_region": "1", "codigo_comuna": "1101", "nombre_comuna": "Iquique"}]
        )

        self.assertEqual(df["anio"].item(), 2022)
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertIsNone(df["tasa"].item())
        self.assertIsNone(df["limite_inferior"].item())
        self.assertIsNone(df["limite_superior"].item())
        self.assertEqual(df["dimension"].item(), "")

    def test_extract_aborts_when_validation_fails(self):
        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(pobreza_extractor, "RAW_DIR", tmpdir),
                patch.object(
                    pobreza_extractor,
                    "fetch_data",
                    return_value=(
                        pobreza_extractor.FALLBACK_ROWS,
                        "fallback",
                        pobreza_extractor.POBREZA_INGRESOS_URL,
                        [],
                    ),
                ),
                patch.object(
                    pobreza_extractor.PobrezaComunalExtractor,
                    "validate",
                    return_value={"status": "error", "errors": ["tasa inválida"]},
                ),
                self.assertRaisesRegex(SystemExit, "tasa inválida"),
            ):
                pobreza_extractor.extract_pobreza_comunal()

    def test_normalize_rows_dimensions(self):
        """Las filas de fallback tienen ambas dimensiones (ingresos y multidimensional)."""
        from src.extractors.pobreza_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        dims = set(df["dimension"].unique().to_list())
        self.assertTrue({"ingresos", "multidimensional"}.issubset(dims))

    def test_dataset_name(self):
        """El extractor reporta el nombre canónico."""
        from src.extractors.pobreza_extractor import PobrezaComunalExtractor

        extractor = PobrezaComunalExtractor()
        self.assertEqual(extractor.dataset_name, "pobreza_comunal")

    def test_run_dry_run_returns_validation_without_writing(self):
        """Dry run ejecuta fetch + normalize + validate sin persistir."""
        import tempfile
        from unittest.mock import patch

        from src.extractors import pobreza_extractor

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "pobreza_comunal.csv"
            metadata_path = Path(tmpdir) / "pobreza_comunal.metadata.json"
            with (
                patch.object(pobreza_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(pobreza_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(pobreza_extractor, "RAW_DIR", tmpdir),
                patch.object(pobreza_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    pobreza_extractor,
                    "fetch_data",
                    return_value=(
                        pobreza_extractor.FALLBACK_ROWS,
                        "fallback",
                        pobreza_extractor.POBREZA_INGRESOS_URL,
                        ["test"],
                    ),
                ),
            ):
                result = pobreza_extractor.PobrezaComunalExtractor().run(dry_run=True)
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())

    def test_normalize_empty_rows(self):
        """normalize_rows con lista vacía retorna DataFrame con columnas esperadas."""
        from src.extractors.pobreza_extractor import normalize_rows

        df = normalize_rows([])
        required = {"codigo_region", "codigo_comuna", "nombre_comuna", "anio", "dimension"}
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df.height, 0)

    def test_parse_pobreza_xlsx_matches_real_mds_column_layout(self):
        """Regresión: el XLSX real del MDS tiene título+fila en blanco+header en
        las filas 1-3, y sus columnas son [codigo_comuna, nombre_region (texto),
        nombre_comuna, poblacion, personas_pobreza, tasa (fracción 0-1),
        limite_inferior, limite_superior, presencia_muestra, tipo_estimacion] —
        SIN código de región numérico. Un parser que asuma
        [codigo_region, region, codigo_comuna, comuna, tasa, li, ls, ...]
        (el layout documentado pero incorrecto que tenía este extractor hasta
        2026-07-08) lee `int("Iquique")` en la posición de codigo_comuna y
        descarta cada fila silenciosamente, cayendo siempre a fallback.
        """
        from src.extractors.pobreza_extractor import _parse_pobreza_xlsx

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "pobreza_ingresos.xlsx"
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.title = "Estimaciones"
            sheet.append(["Estimaciones de Tasa de Pobreza por ingresos por comuna (SAE) 2022"])
            sheet.append([])
            sheet.append(
                [
                    "Código",
                    "Región",
                    "Nombre comuna",
                    "Número de personas según proyecciones de población (*)",
                    "Número de personas en situación de pobreza por ingresos (**)",
                    "Porcentaje de personas en situación de pobreza por ingresos 2022",
                    "Límite inferior\n (***)",
                    "Límite superior",
                    "Presencia de la comuna en la muestra Casen",
                    "Tipo de estimación SAE \n(****)",
                ]
            )
            sheet.append(
                [
                    1101,
                    "Tarapacá",
                    "Iquique",
                    229674,
                    18122,
                    0.07890380841254656,
                    0.06490288337885841,
                    0.0929047334462347,
                    "Sí",
                    "Directa y Sintética (Fay-Herriot)",
                ]
            )
            sheet.append(
                [
                    13101,
                    "Metropolitana",
                    "Santiago",
                    404495,
                    50000,
                    0.1236,
                    0.10,
                    0.15,
                    "Sí",
                    "Directa y Sintética (Fay-Herriot)",
                ]
            )
            workbook.save(path)

            rows = _parse_pobreza_xlsx(path, "ingresos", anio=2022)

        self.assertEqual(len(rows), 2)
        iquique = next(r for r in rows if r["codigo_comuna"] == "01101")
        # codigo_region se deriva de codigo_comuna, no de la columna "Región"
        # (que es texto y nunca podría convertirse a un código numérico).
        self.assertEqual(iquique["codigo_region"], "01")
        self.assertEqual(iquique["nombre_comuna"], "Iquique")
        self.assertEqual(iquique["dimension"], "ingresos")
        # La fuente entrega fracción (0-1); el dataset usa convención de
        # porcentaje (ver FALLBACK_ROWS), así que debe escalarse x100.
        self.assertAlmostEqual(iquique["tasa"], 7.890380841254656)
        self.assertAlmostEqual(iquique["limite_inferior"], 6.490288337885841)
        self.assertAlmostEqual(iquique["limite_superior"], 9.29047334462347)

        santiago = next(r for r in rows if r["codigo_comuna"] == "13101")
        self.assertEqual(santiago["codigo_region"], "13")
        self.assertEqual(santiago["nombre_comuna"], "Santiago")
        self.assertAlmostEqual(santiago["tasa"], 12.36)

    def test_parse_pobreza_xlsx_skips_malformed_rows(self):
        """Filas sin código de comuna numérico (encabezados repetidos, notas al
        pie, filas totalmente vacías) se descartan sin abortar el parseo."""
        from src.extractors.pobreza_extractor import _parse_pobreza_xlsx

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "pobreza_multidimensional.xlsx"
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.append(["Título"])
            sheet.append([])
            sheet.append(["Código", "Región", "Nombre comuna"])
            sheet.append(
                [1101, "Tarapacá", "Iquique", 229674, 18122, 0.05, 0.04, 0.06, "Sí", "SAE"]
            )
            sheet.append([None, None, None, None, None, None, None, None, None, None])
            sheet.append(["Nota: fuente INE 2022", None, None, None, None])
            workbook.save(path)

            rows = _parse_pobreza_xlsx(path, "multidimensional", anio=2022)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["codigo_comuna"], "01101")
        self.assertEqual(rows[0]["dimension"], "multidimensional")


class ConsumoElectricoExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de consumo eléctrico comunal (CNE)."""

    @staticmethod
    def _write_cne_xlsx(path: Path, *, include_data: bool = True) -> Path:
        """XLSX sintético de CNE sin requerir descargas externas."""
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Región", "Comuna", "Año", "Tipo", "Consumo", "Clientes"])
        if include_data:
            sheet.append(["Biobío", "Concepcion", 2023, "Residencial", 1234.5, 11])
        workbook.save(path)
        return path

    @staticmethod
    def _write_cne_lookup(staging: Path) -> None:
        staging.mkdir()
        (staging / "comunas.csv").write_text(
            "codigo_region,codigo_comuna,nombre_comuna\n08,08101,Concepcion\n",
            encoding="utf-8",
        )

    def test_fallback_skips_corrupt_and_empty_newer_snapshots(self):
        """Se recupera un Excel más antiguo en vez de abortar con el último."""
        from src.extractors import consumo_electrico_extractor as cne

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            staging = Path(tmp) / "staging"
            self._write_cne_lookup(staging)
            older = self._write_cne_xlsx(raw / "cne_consumo_electrico_comunal_20260101.xlsx")
            corrupt = raw / "cne_consumo_electrico_comunal_20261008.xlsx"
            corrupt.write_bytes(b"<html>portal fuera de servicio</html>")
            empty = self._write_cne_xlsx(
                raw / "cne_consumo_electrico_comunal_20261009.xlsx", include_data=False
            )
            with (
                patch.object(cne, "RAW_DIR", str(raw)),
                patch.object(cne, "STAGING_DIR", str(staging)),
                patch.object(cne, "ensure_staging_directories"),
                patch.object(cne, "_download_excel", side_effect=OSError("offline")),
            ):
                rows, mode, url, notes = cne.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(url, cne.DOWNLOAD_URL)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["codigo_comuna"], "08101")
        self.assertEqual(rows[0]["consumo_kwh"], 1234.5)
        self.assertTrue(any(corrupt.name in note and "inválido" in note for note in notes))
        self.assertTrue(any(empty.name in note and "inválido" in note for note in notes))
        self.assertTrue(any(older.name in note for note in notes))

    def test_empty_live_excel_uses_older_snapshot_without_claiming_live(self):
        """Un archivo descargado correctamente pero vacío no es una fuente live."""
        from src.extractors import consumo_electrico_extractor as cne

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            staging = Path(tmp) / "staging"
            self._write_cne_lookup(staging)
            older = self._write_cne_xlsx(raw / "cne_consumo_electrico_comunal_20260101.xlsx")
            empty = self._write_cne_xlsx(
                raw / "cne_consumo_electrico_comunal_20261010.xlsx", include_data=False
            )
            with (
                patch.object(cne, "RAW_DIR", str(raw)),
                patch.object(cne, "STAGING_DIR", str(staging)),
                patch.object(cne, "ensure_staging_directories"),
                patch.object(cne, "_download_excel", return_value=empty),
            ):
                rows, mode, _, notes = cne.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(rows[0]["codigo_comuna"], "08101")
        self.assertTrue(any(older.name in note for note in notes))
        self.assertFalse(any(note.startswith("live:") for note in notes))

    def test_corrupt_live_and_snapshots_use_explicit_minimal_fallback(self):
        """Todos los XLSX inutilizables preservan la procedencia fallback."""
        from src.extractors import consumo_electrico_extractor as cne

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            bad = raw / "cne_consumo_electrico_comunal_20261010.xlsx"
            bad.write_bytes(b"invalid zip payload")
            with (
                patch.object(cne, "RAW_DIR", str(raw)),
                patch.object(cne, "ensure_staging_directories"),
                patch.object(cne, "_download_excel", return_value=bad),
            ):
                rows, mode, _, notes = cne.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(rows, cne.FALLBACK_ROWS)
        self.assertTrue(any(bad.name in note and "inválido" in note for note in notes))
        self.assertTrue(any("usando datos de muestra" in note for note in notes))

    def test_valid_live_excel_remains_live(self):
        """El cambio no interfiere con la ruta legítima de éxito."""
        from src.extractors import consumo_electrico_extractor as cne

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            staging = Path(tmp) / "staging"
            self._write_cne_lookup(staging)
            valid = self._write_cne_xlsx(raw / "cne_consumo_electrico_comunal_20261010.xlsx")
            with (
                patch.object(cne, "RAW_DIR", str(raw)),
                patch.object(cne, "STAGING_DIR", str(staging)),
                patch.object(cne, "ensure_staging_directories"),
                patch.object(cne, "_download_excel", return_value=valid),
            ):
                rows, mode, _, notes = cne.fetch_data()

        self.assertEqual(mode, "live")
        self.assertEqual(rows[0]["codigo_comuna"], "08101")
        self.assertEqual(rows[0]["consumo_kwh"], 1234.5)
        self.assertTrue(any(note.startswith("live: 1 filas") for note in notes))

    def test_normalize_rows_writes_required_schema(self):
        from src.extractors.consumo_electrico_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        required = {
            "codigo_region",
            "codigo_comuna",
            "nombre_comuna",
            "anio",
            "tipo_cliente",
            "consumo_kwh",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertGreater(df.height, 0)

    def test_normalize_rows_zero_pads_cut_codes(self):
        from src.extractors.consumo_electrico_extractor import normalize_rows

        df = normalize_rows(
            [
                {
                    "codigo_region": 8,
                    "codigo_comuna": 8101,
                    "nombre_comuna": "Concepcion",
                    "anio": 2023,
                    "tipo_cliente": "Regulado",
                    "consumo_kwh": 123.4,
                    "numero_clientes": 10,
                    "fuente": "test",
                    "url_fuente": "https://example.test",
                    "fecha_fuente": "2026-07-07",
                }
            ]
        )

        self.assertEqual(df.item(0, "codigo_region"), "08")
        self.assertEqual(df.item(0, "codigo_comuna"), "08101")

    def test_enrich_with_cut_preserves_leading_zeroes_from_staging(self):
        import tempfile
        from unittest.mock import patch

        from src.extractors import consumo_electrico_extractor

        rows = [
            {
                "codigo_region": "",
                "codigo_comuna": "",
                "nombre_comuna": "Concepcion",
                "anio": 2023,
                "tipo_cliente": "Regulado",
                "consumo_kwh": 123.4,
                "numero_clientes": 10,
                "fuente": "test",
                "url_fuente": "https://example.test",
                "fecha_fuente": "2026-07-07",
            }
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            comunas_csv = Path(tmpdir) / "comunas.csv"
            comunas_csv.write_text(
                "codigo_region,codigo_comuna,nombre_comuna\n08,08101,Concepcion\n",
                encoding="utf-8",
            )
            with patch.object(consumo_electrico_extractor, "STAGING_DIR", tmpdir):
                enriched = consumo_electrico_extractor._enrich_with_cut(rows)

        self.assertEqual(enriched[0]["codigo_region"], "08")
        self.assertEqual(enriched[0]["codigo_comuna"], "08101")

    def test_dataset_name(self):
        from src.extractors.consumo_electrico_extractor import ConsumoElectricoExtractor

        extractor = ConsumoElectricoExtractor()
        self.assertEqual(extractor.dataset_name, "consumo_electrico_comunal")

    def test_run_dry_run_returns_validation_without_writing(self):
        import tempfile
        from unittest.mock import patch

        from src.extractors import consumo_electrico_extractor

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "consumo_electrico_comunal.csv"
            metadata_path = Path(tmpdir) / "consumo_electrico_comunal.metadata.json"
            with (
                patch.object(consumo_electrico_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(consumo_electrico_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(consumo_electrico_extractor, "RAW_DIR", tmpdir),
                patch.object(consumo_electrico_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    consumo_electrico_extractor,
                    "fetch_data",
                    return_value=(
                        consumo_electrico_extractor.FALLBACK_ROWS,
                        "fallback",
                        consumo_electrico_extractor.DOWNLOAD_URL,
                        ["test"],
                    ),
                ),
            ):
                result = consumo_electrico_extractor.ConsumoElectricoExtractor().run(dry_run=True)
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())

    def test_normalize_empty_rows(self):
        from src.extractors.consumo_electrico_extractor import normalize_rows

        df = normalize_rows([])
        required = {"codigo_region", "codigo_comuna", "tipo_cliente", "consumo_kwh"}
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df.height, 0)


class PartidosPoliticosExtractorTests(unittest.TestCase):
    """Tests del extractor de partidos políticos (Plan 023 · Ola B)."""

    XML = (
        '<?xml version="1.0" encoding="utf-8"?>'
        "<PartidosPoliticosColeccion "
        'xmlns="http://opendata.camara.cl/camaradiputados/v1">'
        "<PartidoPolitico><Id>FA</Id><Nombre>Frente Amplio</Nombre>"
        "<Alias>FA</Alias></PartidoPolitico>"
        "<PartidoPolitico><Id>DC</Id><Nombre>Partido Demócrata Cristiano</Nombre>"
        "<Alias>DC</Alias></PartidoPolitico>"
        "<PartidoPolitico><Id>FA</Id><Nombre>Frente Amplio</Nombre>"
        "<Alias>FA</Alias></PartidoPolitico>"  # duplicado: debe deduplicarse
        "<PartidoPolitico><Id></Id><Nombre>Sin id</Nombre></PartidoPolitico>"  # se descarta
        "</PartidosPoliticosColeccion>"
    ).encode()

    # Bomba de entidades en miniatura (Plan 096): con ET.fromstring expandiría
    # memoria de forma exponencial; defusedxml debe rechazarla al parsear.
    ENTITY_BOMB = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b"<!DOCTYPE lolz ["
        b'<!ENTITY lol "lollollollollollollollollollol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        b'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
        b"]>"
        b"<PartidosPoliticosColeccion "
        b'xmlns="http://opendata.camara.cl/camaradiputados/v1">'
        b"<PartidoPolitico><Id>XX</Id><Nombre>&lol3;</Nombre></PartidoPolitico>"
        b"</PartidosPoliticosColeccion>"
    )

    def test_parse_partidos_rejects_entity_expansion_bomb(self):
        """Plan 096 (B314): XML con entidades debe fallar cerrado, no expandir."""
        from defusedxml.common import DefusedXmlException

        with self.assertRaises(DefusedXmlException):
            partidos_politicos_extractor.parse_partidos(self.ENTITY_BOMB)

    def test_parse_partidos_maps_schema_and_dedupes(self):
        df = partidos_politicos_extractor.parse_partidos(self.XML)
        self.assertEqual(df.height, 2)  # deduplicado + descarta el sin id
        self.assertEqual(
            df.columns,
            [
                "id_partido",
                "nombre",
                "sigla",
                "estado_legal",
                "fecha_constitucion",
                "ambito",
                "fuente",
                "url_fuente",
                "fecha_consulta",
            ],
        )
        self.assertEqual(sorted(df["id_partido"].to_list()), ["DC", "FA"])
        # Campos no provistos por la fuente quedan nulos en v1.
        self.assertTrue(df["estado_legal"].is_null().all())

    def test_no_personal_data_columns(self):
        df = partidos_politicos_extractor.parse_partidos(self.XML)
        personales = {"rut", "run", "domicilio", "rutdv"}
        self.assertFalse(personales & {c.lower() for c in df.columns})

    def test_validate_flags_low_count(self):
        df = partidos_politicos_extractor.parse_partidos(self.XML)
        result = partidos_politicos_extractor.PartidosPoliticosExtractor().validate(df, {})
        self.assertEqual(result["status"], "error")  # 2 < MIN_EXPECTED_PARTIES
        self.assertEqual(result["record_count"], 2)

    def test_parse_partidos_con_servel_lookup(self):
        """El join con SERVEL completa estado_legal/fecha_constitucion; ambito queda nulo."""
        servel_lookup = {"partido democrata cristiano": ("constituido", "1988-05-02")}
        df = partidos_politicos_extractor.parse_partidos(self.XML, servel_lookup)
        dc = df.filter(pl.col("id_partido") == "DC").row(0, named=True)
        self.assertEqual(dc["estado_legal"], "constituido")
        self.assertEqual(dc["fecha_constitucion"], "1988-05-02")
        self.assertIsNone(dc["ambito"])
        fa = df.filter(pl.col("id_partido") == "FA").row(0, named=True)
        self.assertIsNone(fa["estado_legal"])  # sin match en SERVEL, no se inventa

    def test_parse_fecha_espanol(self):
        f = partidos_politicos_extractor._parse_fecha_espanol
        self.assertEqual(f("2 de mayo de 1988"), "1988-05-02")
        self.assertEqual(f("13 de abril de 2017"), "2017-04-13")
        self.assertIsNone(f("fecha desconocida"))

    def test_norm_partido_quita_sufijo_de_chile(self):
        f = partidos_politicos_extractor._norm_partido
        self.assertEqual(f("Partido Comunista"), f("Partido Comunista de Chile"))

    def test_parse_servel_tabla_constituidos(self):
        html_fragment = (
            "<table>"
            "<tr><td>Partidos Políticos</td><td>Fecha de constitución</td><td>Ver</td></tr>"
            "<tr><td>Fecha Constitución Partidos Políticos</td><td>12 de junio de 2026</td>"
            "<td></td></tr>"
            "<tr><td>Partido Demócrata Cristiano</td><td>2 de mayo de 1988</td><td></td></tr>"
            "</table>"
        )
        filas = partidos_politicos_extractor._parse_servel_tabla(html_fragment, con_fecha=True)
        self.assertEqual(filas, [("Partido Demócrata Cristiano", "2 de mayo de 1988")])

    def test_fetch_servel_estado_legal_degrada_si_falla_la_red(self):
        with patch.object(
            partidos_politicos_extractor,
            "fetch_with_retry",
            side_effect=OSError("sin red"),
        ):
            lookup = partidos_politicos_extractor.fetch_servel_estado_legal()
        self.assertEqual(lookup, {})

    def test_fetch_servel_estado_legal_combina_ambas_paginas(self):
        constituidos_html = (
            "<table><tr><td>Partido Demócrata Cristiano</td>"
            "<td>2 de mayo de 1988</td><td></td></tr></table>"
        )
        en_formacion_html = (
            "<table><tr><td>Partido Cristiano de Chile</td><td>Ver</td></tr></table>"
        )

        def _fake_fetch(url, **kwargs):
            resp = MagicMock()
            resp.text = (
                constituidos_html
                if url == partidos_politicos_extractor.SERVEL_CONSTITUIDOS_URL
                else en_formacion_html
            )
            return resp

        with patch.object(
            partidos_politicos_extractor, "fetch_with_retry", side_effect=_fake_fetch
        ):
            lookup = partidos_politicos_extractor.fetch_servel_estado_legal()
        self.assertEqual(lookup["partido democrata cristiano"], ("constituido", "1988-05-02"))
        self.assertEqual(lookup["partido cristiano"], ("en_formacion", None))

    def test_process_uses_published_snapshot_when_allowed_live_source_fails(self):
        import json

        from requests import HTTPError

        from src.builders.publication_gate import evaluate_holds

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            normalized = data_dir / "normalized"
            staging = data_dir / "staging"
            raw = data_dir / "raw"
            normalized.mkdir()
            staging.mkdir()
            raw.mkdir()
            ids = [
                f"party-{index}"
                for index in range(partidos_politicos_extractor.MIN_EXPECTED_PARTIES)
            ]
            frame = pl.DataFrame(
                {
                    "id_partido": ids,
                    "nombre": [f"Partido {index}" for index in range(len(ids))],
                    "sigla": [f"P{index}" for index in range(len(ids))],
                    "estado_legal": [None] * len(ids),
                    "fecha_constitucion": [None] * len(ids),
                    "ambito": [None] * len(ids),
                    "fuente": ["Cámara"] * len(ids),
                    "url_fuente": [partidos_politicos_extractor.SOURCE_URL] * len(ids),
                    "fecha_consulta": ["2026-11-08"] * len(ids),
                }
            )
            frame.write_parquet(normalized / "partidos_politicos.parquet")
            (data_dir / "source_registry.json").write_text(
                json.dumps(
                    [
                        {
                            "dataset": "partidos_politicos",
                            "publication_track": "stable_publishable",
                            "public_bundle_eligible": True,
                            "fallback_policy": "fallback_to_last_snapshot",
                            "fallback_allowed": True,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (normalized / "dataset_catalog.json").write_text(
                json.dumps(
                    {
                        "datasets": [
                            {
                                "dataset": "partidos_politicos",
                                "record_count": len(ids),
                                "refreshed_at_utc": "2026-11-08T16:29:23+00:00",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(partidos_politicos_extractor, "DATA_DIR", tmpdir),
                patch.object(partidos_politicos_extractor, "RAW_DIR", str(raw)),
                patch.object(partidos_politicos_extractor, "STAGING_DIR", str(staging)),
                patch.object(
                    partidos_politicos_extractor,
                    "STAGING_CSV_PATH",
                    str(staging / "partidos_politicos.csv"),
                ),
                patch.object(
                    partidos_politicos_extractor,
                    "METADATA_PATH",
                    str(staging / "partidos_politicos.metadata.json"),
                ),
                patch.object(partidos_politicos_extractor, "ensure_staging_directories"),
                patch.object(
                    partidos_politicos_extractor.PartidosPoliticosExtractor,
                    "fetch",
                    side_effect=HTTPError("503 Service Unavailable"),
                ),
            ):
                partidos_politicos_extractor.process_partidos_politicos()

            metadata = json.loads((staging / "partidos_politicos.metadata.json").read_text())
            staged = pl.read_csv(staging / "partidos_politicos.csv")
            holds = evaluate_holds(
                {"partidos_politicos": metadata},
                json.loads((data_dir / "source_registry.json").read_text()),
                str(normalized),
            )

        self.assertEqual(metadata["source_mode"], "fallback")
        self.assertEqual(metadata["source_detail"], "published_snapshot_recovery")
        self.assertEqual(metadata["record_count"], len(ids))
        self.assertEqual(staged["id_partido"].to_list(), ids)
        self.assertIn("partidos_politicos", holds)
        self.assertFalse(holds["partidos_politicos"].cap_applies)

    def test_process_still_fails_when_no_published_snapshot_exists(self):
        from requests import HTTPError

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            (data_dir / "staging").mkdir()
            (data_dir / "raw").mkdir()
            with (
                patch.object(partidos_politicos_extractor, "DATA_DIR", tmpdir),
                patch.object(partidos_politicos_extractor, "RAW_DIR", str(data_dir / "raw")),
                patch.object(partidos_politicos_extractor, "ensure_staging_directories"),
                patch.object(
                    partidos_politicos_extractor.PartidosPoliticosExtractor,
                    "fetch",
                    side_effect=HTTPError("503 Service Unavailable"),
                ),
                self.assertRaises(HTTPError),
            ):
                partidos_politicos_extractor.process_partidos_politicos()


class AutoridadesElectasExtractorTests(unittest.TestCase):
    """Tests del extractor de autoridades electas (Plan 023 · Ola A, cargo diputados)."""

    XML = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<DiputadosPeriodoColeccion xmlns="http://opendata.camara.cl/camaradiputados/v1">'
        "<DiputadoPeriodo><Diputado><Id>1009</Id><Nombre>Jorge</Nombre>"
        "<ApellidoPaterno>Alessandri</ApellidoPaterno><ApellidoMaterno>Vergara</ApellidoMaterno>"
        "<RUT>1</RUT><Sexo>Masculino</Sexo>"
        "<Militancias><Militancia><FechaInicio>2018-03-11T00:00:00</FechaInicio>"
        "<FechaTermino>2022-03-10T23:59:59</FechaTermino>"
        "<Partido><Id>UDI</Id><Nombre>Unión Demócrata Independiente</Nombre></Partido></Militancia>"
        "<Militancia><FechaInicio>2022-03-11T00:00:00</FechaInicio><FechaTermino></FechaTermino>"
        "<Partido><Id>UDI</Id><Nombre>Unión Demócrata Independiente</Nombre></Partido></Militancia>"
        "</Militancias></Diputado></DiputadoPeriodo>"
        "<DiputadoPeriodo><Diputado><Id>1015</Id><Nombre>Jorge</Nombre>"
        "<ApellidoPaterno>Brito</ApellidoPaterno><ApellidoMaterno>Hasbún</ApellidoMaterno>"
        "<Militancias><Militancia><FechaInicio>2022-03-11T00:00:00</FechaInicio>"
        "<FechaTermino></FechaTermino>"
        "<Partido><Id>FA</Id><Nombre>Frente Amplio</Nombre></Partido></Militancia></Militancias>"
        "</Diputado></DiputadoPeriodo>"
        "</DiputadosPeriodoColeccion>"
    ).encode()

    DISTRITOS: ClassVar[dict[str, str]] = {"1009": "10", "1015": "7"}

    # Bomba de entidades en miniatura (Plan 096): ver comentario equivalente
    # en PartidosPoliticosExtractorTests.ENTITY_BOMB.
    ENTITY_BOMB = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b"<!DOCTYPE lolz ["
        b'<!ENTITY lol "lollollollollollollollollollol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        b"]>"
        b'<DiputadosPeriodoColeccion xmlns="http://opendata.camara.cl/camaradiputados/v1">'
        b"<DiputadoPeriodo><Diputado><Id>1</Id><Nombre>&lol2;</Nombre>"
        b"</Diputado></DiputadoPeriodo>"
        b"</DiputadosPeriodoColeccion>"
    )

    def test_build_rejects_entity_expansion_bomb(self):
        """Plan 096 (B314): XML con entidades debe fallar cerrado, no expandir."""
        from defusedxml.common import DefusedXmlException

        with self.assertRaises(DefusedXmlException):
            autoridades_electas_extractor.build_autoridades_df(self.ENTITY_BOMB, {})

    def test_build_maps_schema_partido_y_distrito(self):
        df = autoridades_electas_extractor.build_autoridades_df(self.XML, self.DISTRITOS)
        self.assertEqual(df.height, 2)
        self.assertEqual(df["cargo"].unique().to_list(), ["diputado"])
        row = df.filter(pl.col("id_autoridad") == "diputado_1009").row(0, named=True)
        self.assertEqual(row["nombre"], "Jorge Alessandri Vergara")
        self.assertEqual(row["partido"], "Unión Demócrata Independiente")  # militancia vigente
        self.assertEqual(row["distrito_electoral"], "10")  # unido por id
        self.assertEqual(row["estado_mandato"], "vigente")

    def test_distrito_nulo_si_no_hay_mapa(self):
        df = autoridades_electas_extractor.build_autoridades_df(self.XML, {})
        self.assertTrue(df["distrito_electoral"].is_null().all())

    def test_sin_columnas_personales(self):
        df = autoridades_electas_extractor.build_autoridades_df(self.XML, self.DISTRITOS)
        personales = {"rut", "rutdv", "run", "fecha_nacimiento", "domicilio", "sexo"}
        self.assertFalse(personales & {c.lower() for c in df.columns})

    def test_incluye_senadores(self):
        senadores = [
            {
                "ID_PARLAMENTARIO": 1110,
                "NOMBRE_COMPLETO": "Pedro Araya Guerrero",
                "PARTIDO": "P.P.D.",
                "CIRCUNSCRIPCION_ID": 3,
                "REGION": "Región de Antofagasta",
                "EMAIL": "x@senado.cl",
                "PERIODOS": [
                    {"DESDE": "2022", "HASTA": "2026", "VIGENTE": 0},
                    {"DESDE": "2026", "HASTA": "2030", "VIGENTE": 1},
                ],
            }
        ]
        df = autoridades_electas_extractor.build_autoridades_df(self.XML, self.DISTRITOS, senadores)
        self.assertEqual(df.height, 3)  # 2 diputados + 1 senador
        sen = df.filter(pl.col("cargo") == "senador").row(0, named=True)
        self.assertEqual(sen["id_autoridad"], "senador_1110")
        self.assertEqual(sen["nombre"], "Pedro Araya Guerrero")
        self.assertEqual(sen["circunscripcion_senatorial"], "3")
        self.assertEqual(sen["institucion"], "Senado")
        self.assertEqual(sen["codigo_region"], "02")
        self.assertEqual(sen["periodo_inicio"], "2026-03-11")
        self.assertEqual(sen["periodo_fin"], "2030-03-10")
        # el email no debe filtrarse como columna
        self.assertNotIn("email", {c.lower() for c in df.columns})

    @staticmethod
    def _fake_scrapling(html: str = "", *, failure: Exception | None = None):
        """Inject a deterministic Scrapling stub without installing the optional extra."""
        from types import ModuleType

        package = ModuleType("scrapling")
        package.__path__ = []
        fetchers = ModuleType("scrapling.fetchers")
        fetcher = MagicMock()
        if failure is not None:
            fetcher.get.side_effect = failure
        else:
            fetcher.get.return_value.html_content = html
        fetchers.Fetcher = fetcher
        return patch.dict(sys.modules, {"scrapling": package, "scrapling.fetchers": fetchers})

    def test_fetch_senadores_nested_next_data_selects_current_roster(self):
        payload = {
            "props": {
                "pageProps": {
                    "previous": [{"NOMBRE_COMPLETO": "Antiguo", "ID_PARLAMENTARIO": 1}],
                    "current": [
                        {"NOMBRE_COMPLETO": "Titular Uno", "ID_PARLAMENTARIO": 2},
                        {"NOMBRE_COMPLETO": "Titular Dos", "ID_PARLAMENTARIO": 3},
                    ],
                }
            }
        }
        html = f'<script id="__NEXT_DATA__">{json.dumps(payload)}</script>'
        with self._fake_scrapling(html):
            rows = autoridades_electas_extractor.fetch_senadores()

        self.assertEqual([row["ID_PARLAMENTARIO"] for row in rows], [2, 3])

    def test_fetch_senadores_invalid_next_data_does_not_abort_diputados(self):
        html = '<script id="__NEXT_DATA__">{truncated-json</script>'
        with self._fake_scrapling(html):
            self.assertEqual(autoridades_electas_extractor.fetch_senadores(), [])

    def test_fetch_senadores_missing_next_data_is_empty(self):
        with self._fake_scrapling("<html><body>Markup changed</body></html>"):
            self.assertEqual(autoridades_electas_extractor.fetch_senadores(), [])

    def test_fetch_senadores_fetch_failure_degrades_without_network(self):
        with self._fake_scrapling(failure=OSError("Senado offline")):
            self.assertEqual(autoridades_electas_extractor.fetch_senadores(), [])

    def test_fetch_distritos_diputados_parses_ids_and_ignores_incomplete_cards(self):
        html = (
            '<article><a href="/diputados/detalle?prmID=1009">Diputado</a> Distrito: Nº 10'
            '<article><a href="/diputados/detalle?prmID=1015">Diputado</a> Distrito: N° 7'
            '<article><a href="/diputados/detalle?prmID=9999">Sin distrito</a>'
        )
        with self._fake_scrapling(html):
            result = autoridades_electas_extractor.fetch_distritos_diputados()

        self.assertEqual(result, {"1009": "10", "1015": "7"})

    def test_fetch_distritos_diputados_failure_returns_empty_enrichment(self):
        with self._fake_scrapling(failure=OSError("Cámara offline")):
            self.assertEqual(autoridades_electas_extractor.fetch_distritos_diputados(), {})

    def test_senador_sin_periodo_vigente_queda_nulo(self):
        senadores = [
            {
                "ID_PARLAMENTARIO": 1111,
                "NOMBRE_COMPLETO": "Alguien Sin Vigente",
                "REGION": "Región de Magallanes y la Antártica Chilena",
                "PERIODOS": [{"DESDE": "2018", "HASTA": "2022", "VIGENTE": 0}],
            }
        ]
        df = autoridades_electas_extractor.build_autoridades_df(self.XML, self.DISTRITOS, senadores)
        sen = df.filter(pl.col("id_autoridad") == "senador_1111").row(0, named=True)
        self.assertIsNone(sen["periodo_inicio"])
        self.assertIsNone(sen["periodo_fin"])
        self.assertEqual(sen["codigo_region"], "12")  # variante real de senado.cl

    def test_schema_is_single_source(self):
        """Plan 133a (auditoría 2026-10-13): `SCHEMA` de autoridades vive solo
        en `autoridades_shared`; ambos extractores lo comparten (antes eran
        dos copias idénticas de 16 columnas)."""
        from src.extractors import (
            autoridades_electas_extractor,
            autoridades_locales_extractor,
            autoridades_shared,
        )

        self.assertIs(autoridades_electas_extractor.SCHEMA, autoridades_shared.SCHEMA)
        self.assertIs(autoridades_locales_extractor.SCHEMA, autoridades_shared.SCHEMA)

    def test_process_uses_published_snapshot_when_allowed_live_source_fails(self):
        from src.builders.publication_gate import evaluate_holds

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            normalized = data_dir / "normalized"
            staging = data_dir / "staging"
            raw = data_dir / "raw"
            normalized.mkdir()
            staging.mkdir()
            raw.mkdir()
            rows = []
            for index in range(autoridades_electas_extractor.EXPECTED_DIPUTADOS):
                row = dict.fromkeys(autoridades_electas_extractor.SCHEMA)
                row.update(
                    {
                        "id_autoridad": f"diputado_{index}",
                        "nombre": f"Diputado {index}",
                        "cargo": "diputado",
                        "institucion": "Cámara",
                        "periodo_inicio": "2026-03-11",
                        "periodo_fin": "2030-03-10",
                        "estado_mandato": "vigente",
                        "fuente": "Cámara",
                        "url_fuente": autoridades_electas_extractor.DIPUTADOS_URL,
                        "fecha_consulta": "2026-11-08",
                    }
                )
                rows.append(row)
            frame = pl.DataFrame(rows, schema=autoridades_electas_extractor.SCHEMA)
            frame.write_parquet(normalized / "autoridades_electas.parquet")
            registry = [
                {
                    "dataset": "autoridades_electas",
                    "publication_track": "stable_publishable",
                    "public_bundle_eligible": True,
                    "fallback_policy": "fallback_to_last_snapshot",
                    "fallback_allowed": True,
                }
            ]
            (data_dir / "source_registry.json").write_text(json.dumps(registry), encoding="utf-8")
            (normalized / "dataset_catalog.json").write_text(
                json.dumps(
                    {
                        "datasets": [
                            {
                                "dataset": "autoridades_electas",
                                "record_count": frame.height,
                                "refreshed_at_utc": "2026-11-08T16:29:23+00:00",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(autoridades_electas_extractor, "DATA_DIR", tmpdir),
                patch.object(autoridades_electas_extractor, "RAW_DIR", str(raw)),
                patch.object(autoridades_electas_extractor, "STAGING_DIR", str(staging)),
                patch.object(
                    autoridades_electas_extractor,
                    "STAGING_CSV_PATH",
                    str(staging / "autoridades_electas.csv"),
                ),
                patch.object(
                    autoridades_electas_extractor,
                    "METADATA_PATH",
                    str(staging / "autoridades_electas.metadata.json"),
                ),
                patch.object(autoridades_electas_extractor, "ensure_staging_directories"),
                patch.object(
                    autoridades_electas_extractor.AutoridadesElectasExtractor,
                    "fetch",
                    side_effect=HTTPError("503 Service Unavailable"),
                ),
            ):
                autoridades_electas_extractor.process_autoridades_electas()

            metadata = json.loads((staging / "autoridades_electas.metadata.json").read_text())
            staged = pl.read_csv(staging / "autoridades_electas.csv")
            holds = evaluate_holds(
                {"autoridades_electas": metadata},
                registry,
                str(normalized),
            )

        self.assertEqual(metadata["source_mode"], "fallback")
        self.assertEqual(metadata["source_detail"], "published_snapshot_recovery")
        self.assertEqual(metadata["record_count"], autoridades_electas_extractor.EXPECTED_DIPUTADOS)
        self.assertEqual(staged["id_autoridad"].to_list(), frame["id_autoridad"].to_list())
        self.assertIn("autoridades_electas", holds)
        self.assertFalse(holds["autoridades_electas"].cap_applies)

    def test_process_fails_closed_when_no_published_snapshot_exists(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            (data_dir / "staging").mkdir()
            (data_dir / "raw").mkdir()
            with (
                patch.object(autoridades_electas_extractor, "DATA_DIR", tmpdir),
                patch.object(autoridades_electas_extractor, "RAW_DIR", str(data_dir / "raw")),
                patch.object(autoridades_electas_extractor, "ensure_staging_directories"),
                patch.object(
                    autoridades_electas_extractor.AutoridadesElectasExtractor,
                    "fetch",
                    side_effect=HTTPError("503 Service Unavailable"),
                ),
                self.assertRaises(HTTPError),
            ):
                autoridades_electas_extractor.process_autoridades_electas()


# Compact alias for the offline multi-source regression fixtures below.
local = autoridades_locales_extractor


class AutoridadesLocalesExtractorTests(unittest.TestCase):
    """Tests del extractor de autoridades locales (Plan 023 · Ola A, gobernadores)."""

    def test_region_from_title_variantes(self):
        f = autoridades_locales_extractor._region_from_title
        self.assertEqual(f("Gobernador regional de Arica y Parinacota"), "Arica y Parinacota")
        self.assertEqual(f("Gobernadora regional de Atacama"), "Atacama")  # femenino
        self.assertEqual(f("Gobernador regional del Maule"), "Maule")  # "del"
        self.assertEqual(f("Gobernador regional Metropolitano de Santiago"), "Santiago")
        self.assertIsNone(f("Renovación Nacional"))  # no es región

    def test_normalize_mapea_codigo_region(self):
        gobs = [
            {"region": "Maule", "nombre": "Pedro X", "partido": "UDI", "pacto": "Chile Vamos"},
            {"region": "Santiago", "nombre": "Claudio Y", "partido": "Ind.", "pacto": ""},
        ]
        df = autoridades_locales_extractor.build_autoridades_locales_df(gobs)
        self.assertEqual(df.height, 2)
        maule = df.filter(pl.col("nombre") == "Pedro X").row(0, named=True)
        self.assertEqual(maule["codigo_region"], "07")
        self.assertEqual(maule["cargo"], "gobernador_regional")
        self.assertEqual(maule["id_autoridad"], "gobernador_07")
        stgo = df.filter(pl.col("nombre") == "Claudio Y").row(0, named=True)
        self.assertEqual(stgo["codigo_region"], "13")

    def test_licencia_cc_by_sa(self):
        self.assertEqual(autoridades_locales_extractor.REUSE_POLICY["license"], "CC-BY-SA")

    def test_comuna_name_from_title_quita_prefijo_y_desambiguador(self):
        f = autoridades_locales_extractor._comuna_name_from_title
        self.assertEqual(f("Anexo:Alcaldes de Concepción (Chile)"), "Concepción")
        self.assertEqual(f("Anexo:Alcaldes de Alhué"), "Alhué")

    def test_extract_alcalde_actual_via_titular(self):
        wikitext = (
            "{{Ficha de cargo\n"
            "| titular = [[Orlando Vargas Pizarro]]\n"
            "| inicio = {{fecha|6|12|2024}}\n"
            "| imagen =\n"
            "}}"
        )
        nombre, inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertEqual(nombre, "Orlando Vargas Pizarro")
        self.assertEqual(inicio, "2024-12-06")

    def test_extract_alcalde_actual_titular_una_linea_no_se_come_otros_campos(self):
        # Bug real: infobox con varios campos en una sola línea separados por "|".
        wikitext = "|titular=Patricio Ferreira Rivera|inicio=6 de diciembre de 2016|dirige=[[Alto Hospicio]]|sede=[[Municipalidad]]"
        nombre, _inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertEqual(nombre, "Patricio Ferreira Rivera")

    def test_extract_alcalde_actual_titular_vacio_cae_a_fallback(self):
        # Bug real: "titular = " vacío no debe tragarse el campo siguiente.
        wikitext = (
            "|titular         = \n"
            "|inicio          = {{Fecha|6|12|2012}}\n"
            "|en_ejercicio    = Centauri Dios\n"
        )
        nombre, _inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertNotIn("inicio", (nombre or ""))
        self.assertNotIn("{{Fecha", (nombre or ""))

    def test_extract_alcalde_actual_fallback_tabla_respeta_wikilink_con_pipe(self):
        # Bug real: dividir la fila por "|" a secas rompe [[X|Y]] a la mitad.
        wikitext = (
            "{|\n"
            "|-\n"
            "|[[Sacha Razmilic|Sacha Razmilic Burgos]]\n"
            "|6 de diciembre de 2024\n"
            "|''En el cargo''\n"
            "|[[Evolución Política|Evópoli]]\n"
            "|}"
        )
        nombre, _inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertEqual(nombre, "Sacha Razmilic Burgos")

    def test_extract_alcalde_actual_fallback_descarta_ordinal_e_imagen(self):
        # Bug real: la celda ordinal ("31°") y la de imagen no deben tomarse como nombre.
        wikitext = (
            "{|\n"
            "|-\n"
            "|'''31°'''\n"
            "|[[Archivo:Falta_imagen_hombre.svg|100x100px]]\n"
            "|Rodrigo Cornejo Inostroza\n"
            "|2024-en el cargo\n"
            "|}"
        )
        nombre, _inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertEqual(nombre, "Rodrigo Cornejo Inostroza")

    def test_extract_alcalde_actual_sin_evidencia_retorna_none(self):
        # Sin titular ni marca de vigencia explícita: no se inventa un nombre.
        wikitext = "{|\n|-\n|Juan Pérez\n|1990\n|1994\n|}"
        nombre, inicio = autoridades_locales_extractor._extract_alcalde_actual(wikitext)
        self.assertIsNone(nombre)
        self.assertIsNone(inicio)

    def test_normalize_alcaldes_matchea_codigo_comuna(self):
        alcaldes = [{"comuna": "Arica", "nombre": "X Y", "periodo_inicio": None}]
        lookup = {"arica": ("01101", "15")}
        df = autoridades_locales_extractor.build_autoridades_locales_df([], alcaldes, lookup)
        row = df.filter(pl.col("cargo") == "alcalde").row(0, named=True)
        self.assertEqual(row["codigo_comuna"], "01101")
        self.assertEqual(row["codigo_region"], "15")
        self.assertEqual(row["estado_mandato"], "vigente")

    def test_normalize_alcaldes_sin_nombre_marca_sin_identificar(self):
        alcaldes = [{"comuna": "Antofagasta", "nombre": None, "periodo_inicio": None}]
        df = autoridades_locales_extractor.build_autoridades_locales_df([], alcaldes, {})
        row = df.filter(pl.col("cargo") == "alcalde").row(0, named=True)
        self.assertIsNone(row["nombre"])
        self.assertEqual(row["estado_mandato"], "sin_identificar")

    def test_sin_columnas_personales_alcaldes(self):
        alcaldes = [{"comuna": "Arica", "nombre": "X Y", "periodo_inicio": None}]
        df = autoridades_locales_extractor.build_autoridades_locales_df([], alcaldes, {})
        personales = {"rut", "run", "domicilio", "fecha_nacimiento"}
        self.assertFalse(personales & {c.lower() for c in df.columns})

    def test_fetch_alcalde_bcn_extrae_nombre(self):
        """Parseo del HTML de BCN SIIT con HTML sintético (sin red, Plan 080).

        La liveness de la fuente la cubre source-urls.yml semanalmente; aquí
        solo se prueba que fetch_alcalde_bcn extrae el nombre del campo
        Alcalde y lo limpia."""
        html = (
            '<table class="table table-striped">'
            "<tr><td>Superficie</td><td>1345.0 km2</td></tr>"
            "<tr><td>Alcalde</td><td>Olavarría&nbsp;Bravo&nbsp;Carolina</td></tr>"
            "<tr><td>N de concejales</td><td>8</td></tr>"
            "</table>"
        )
        fake_resp = MagicMock(text=html)
        fake_resp.raise_for_status = lambda: None
        with patch.object(
            autoridades_locales_extractor, "fetch_with_retry", return_value=fake_resp
        ):
            nombre = autoridades_locales_extractor.fetch_alcalde_bcn("13501")
        self.assertIsNotNone(nombre)
        self.assertIn("Olavarría", nombre)
        self.assertNotIn("&nbsp;", nombre)
        self.assertNotIn("<td>", nombre)

    def test_fetch_alcalde_bcn_html_sintetico(self):
        """Prueba unitaria del parseo de HTML (sin HTTP)."""
        import re as _re_module

        # Simular el HTML de BCN SIIT
        html = (
            '<table class="table table-striped">'
            "<tr><td>Superficie</td><td>1345.0 km2</td></tr>"
            "<tr><td>Alcalde</td><td>Apellido1 Apellido2 Nombres</td></tr>"
            "<tr><td>N de concejales</td><td>8</td></tr>"
            "</table>"
        )
        match = _re_module.search(
            r"<td[^>]*>\s*Alcalde\s*</td>\s*<td[^>]*>\s*(.+?)\s*</td>",
            html,
            _re_module.I,
        )
        self.assertIsNotNone(match)
        nombre = match.group(1).strip()
        self.assertEqual(nombre, "Apellido1 Apellido2 Nombres")

    def test_fetch_alcalde_bcn_html_sin_alcalde(self):
        """HTML sin campo Alcalde devuelve None."""
        import re as _re_module

        html = "<table><tr><td>Superficie</td><td>1345.0 km2</td></tr></table>"
        match = _re_module.search(
            r"<td[^>]*>\s*Alcalde\s*</td>\s*<td[^>]*>\s*(.+?)\s*</td>",
            html,
            _re_module.I,
        )
        self.assertIsNone(match)

    def test_fetch_alcalde_bcn_limpia_nbsp(self):
        """Los &nbsp; en el nombre se limpian a espacios normales."""
        import re as _re_module

        html = "<td>Alcalde</td><td>Nombre&nbsp;Con&nbsp;Espacios</td>"
        match = _re_module.search(
            r"<td[^>]*>\s*Alcalde\s*</td>\s*<td[^>]*>\s*(.+?)\s*</td>",
            html,
            _re_module.I,
        )
        nombre = match.group(1).strip()
        nombre = nombre.replace("&nbsp;", " ").replace("\xa0", " ")
        nombre = _re_module.sub(r"\s+", " ", nombre).strip()
        self.assertEqual(nombre, "Nombre Con Espacios")

    def test_fetch_alcaldes_bcn_cobertura_total(self):
        """El flujo completo (lookup → fetch → filas) cubre todas las comunas.

        Sin red real (Plan 080): fetch_alcalde_bcn se parchea con un fake —
        la señal de liveness de BCN la cubre source-urls.yml. Lo que se
        prueba aquí es el orquestador: construye una tarea por comuna,
        recolecta los resultados y no pierde ninguna."""
        lookup = autoridades_locales_extractor._load_comunas_lookup()
        if not lookup:
            self.skipTest("comunas.csv no disponible")
        reales = {
            (nombre, codigo)
            for nombre, (codigo, region) in lookup.items()
            if codigo and len(codigo) == 5 and codigo != "00000"
        }
        with patch.object(
            autoridades_locales_extractor,
            "fetch_alcalde_bcn",
            side_effect=lambda codigo: f"Alcalde Test {codigo}",
        ):
            filas = autoridades_locales_extractor.fetch_alcaldes_bcn(lookup, max_workers=5)
        self.assertGreaterEqual(len(filas), 340)
        con_nombre = sum(1 for f in filas if f["nombre"])
        self.assertEqual(con_nombre, len(reales), f"Solo {con_nombre} alcaldes con nombre")

    def test_normalize_alcaldes_fuente_bcn(self):
        """Las filas de alcalde usan BCN SIIT como fuente (no Wikipedia)."""
        alcaldes = [
            {
                "comuna": "Melipilla",
                "nombre": "Olavarría Baeza Lorena Catalina",
                "periodo_inicio": None,
            }
        ]
        lookup = {"melipilla": ("13501", "13")}
        df = autoridades_locales_extractor.build_autoridades_locales_df([], alcaldes, lookup)
        row = df.filter(pl.col("cargo") == "alcalde").row(0, named=True)
        self.assertEqual(row["fuente"], "BCN SIIT")
        self.assertIn("idcom=13501", row["url_fuente"])

    def test_bcn_name_wins_and_wikipedia_date_matches_accented_comuna(self):
        title = "Anexo:Alcaldes de Ñuñoa"
        with (
            patch.object(local, "_load_comunas_lookup", return_value={"nunoa": ("13120", "13")}),
            patch.object(
                local,
                "fetch_alcaldes_bcn",
                return_value=[{"comuna": "nunoa", "nombre": "Titular BCN", "periodo_inicio": None}],
            ),
            patch.object(local, "fetch_alcalde_titles", return_value=[title]),
            patch.object(
                local,
                "fetch_alcaldes_wikitext",
                return_value={
                    title: "| titular = [[Otra persona]]\n| inicio = {{fecha|6|12|2024}}\n"
                },
            ),
        ):
            rows = local.fetch_alcaldes()

        self.assertEqual(
            rows,
            [{"comuna": "nunoa", "nombre": "Titular BCN", "periodo_inicio": "2024-12-06"}],
        )

    def test_wikipedia_supplies_name_only_for_bcn_vacancy(self):
        title = "Anexo:Alcaldes de Arica"
        with (
            patch.object(
                local,
                "_load_comunas_lookup",
                return_value={"arica": ("15101", "15"), "iquique": ("01101", "01")},
            ),
            patch.object(
                local,
                "fetch_alcaldes_bcn",
                return_value=[
                    {"comuna": "arica", "nombre": None, "periodo_inicio": None},
                    {"comuna": "iquique", "nombre": "Titular BCN", "periodo_inicio": None},
                ],
            ),
            patch.object(local, "fetch_alcalde_titles", return_value=[title]),
            patch.object(
                local,
                "fetch_alcaldes_wikitext",
                return_value={title: "| titular = [[Titular WP]]\n"},
            ),
        ):
            rows = local.fetch_alcaldes()

        by_comuna = {row["comuna"]: row for row in rows}
        self.assertEqual(set(by_comuna), {"arica", "iquique"})
        self.assertEqual(by_comuna["arica"]["nombre"], "Titular WP")
        self.assertEqual(by_comuna["iquique"]["nombre"], "Titular BCN")

    def test_wikipedia_outage_keeps_official_bcn_rows(self):
        with (
            patch.object(local, "_load_comunas_lookup", return_value={"arica": ("15101", "15")}),
            patch.object(
                local,
                "fetch_alcaldes_bcn",
                return_value=[{"comuna": "arica", "nombre": "Titular BCN", "periodo_inicio": None}],
            ),
            patch.object(local, "fetch_alcalde_titles", side_effect=OSError("wiki offline")),
            patch.object(local, "fetch_alcaldes_wikitext") as fetch_text,
        ):
            rows = local.fetch_alcaldes()

        self.assertEqual(
            rows, [{"comuna": "arica", "nombre": "Titular BCN", "periodo_inicio": None}]
        )
        fetch_text.assert_not_called()

    def test_total_bcn_outage_falls_back_to_wikipedia(self):
        title = "Anexo:Alcaldes de Arica"
        with (
            patch.object(local, "_load_comunas_lookup", return_value={"arica": ("15101", "15")}),
            patch.object(local, "fetch_alcaldes_bcn", side_effect=OSError("BCN offline")),
            patch.object(local, "fetch_alcalde_titles", return_value=[title]),
            patch.object(
                local,
                "fetch_alcaldes_wikitext",
                return_value={title: "| titular = [[Titular WP]]\n"},
            ),
        ):
            rows = local.fetch_alcaldes()

        self.assertEqual(
            rows, [{"comuna": "Arica", "nombre": "Titular WP", "periodo_inicio": None}]
        )

    def test_both_sources_offline_do_not_invent_authorities(self):
        with (
            patch.object(local, "_load_comunas_lookup", return_value={"arica": ("15101", "15")}),
            patch.object(local, "fetch_alcaldes_bcn", side_effect=OSError("BCN offline")),
            patch.object(local, "fetch_alcalde_titles", side_effect=OSError("wiki offline")),
        ):
            self.assertEqual(local.fetch_alcaldes(), [])

    def test_missing_comuna_lookup_short_circuits_all_requests(self):
        with (
            patch.object(local, "_load_comunas_lookup", return_value={}),
            patch.object(local, "fetch_alcaldes_bcn") as bcn,
            patch.object(local, "fetch_alcalde_titles") as wikipedia,
        ):
            self.assertEqual(local.fetch_alcaldes(), [])

        bcn.assert_not_called()
        wikipedia.assert_not_called()

    def test_bcn_batch_skips_invalid_codes_and_preserves_missing_names(self):
        lookup = {
            "arica": ("15101", "15"),
            "santiago": ("13101", "13"),
            "chile": ("00000", "00"),
            "invalid": ("7", "01"),
        }

        def resolve(codigo):
            return "Titular BCN" if codigo == "15101" else None

        with patch.object(local, "fetch_alcalde_bcn", side_effect=resolve) as fetch:
            rows = local.fetch_alcaldes_bcn(lookup, max_workers=2)

        by_comuna = {row["comuna"]: row for row in rows}
        self.assertEqual(set(by_comuna), {"arica", "santiago"})
        self.assertEqual(by_comuna["arica"]["nombre"], "Titular BCN")
        self.assertIsNone(by_comuna["santiago"]["nombre"])
        self.assertEqual({call.args[0] for call in fetch.call_args_list}, {"15101", "13101"})

    def test_bcn_missing_placeholder_and_network_error_return_none(self):
        for cell in ("Vacante", "No Disponible", " "):
            response = MagicMock(text=f"<td>Alcalde</td><td>{cell}</td>")
            with (
                self.subTest(cell=cell),
                patch.object(local, "fetch_with_retry", return_value=response),
            ):
                self.assertIsNone(local.fetch_alcalde_bcn("15101"))

        with patch.object(local, "fetch_with_retry", side_effect=OSError("offline")):
            self.assertIsNone(local.fetch_alcalde_bcn("15101"))


def _sinim_xml_row(cell_values: dict) -> str:
    """Construye una fila del XML Spreadsheet 2003 de SINIM con celdas en las
    posiciones indicadas por `cell_values` (0-indexed); el resto quedan
    vacías. Coincide con el formato real que exporta el portal SINIM."""
    from src.extractors.sinim_finanzas_live_extractor import VARIABLE_COLUMN_MAP

    max_index = max(VARIABLE_COLUMN_MAP.values())
    cells = []
    for i in range(max_index + 1):
        value = cell_values.get(i)
        if value is None:
            cells.append("<Cell></Cell>")
        else:
            cells.append(f'<Cell><Data ss:Type="String">{value}</Data></Cell>')
    return f"<Row>{''.join(cells)}</Row>"


class SinimFinanzasLiveExtractorTests(unittest.TestCase):
    """Tests para _parse_xml_spreadsheet (src/extractors/sinim_finanzas_live_extractor.py),
    la lógica de parseo del "XML Spreadsheet 2003" que exporta el portal
    SINIM — la única parte de este extractor testeable sin un navegador real
    (el resto es sesión Playwright: setup, clicks, esperas)."""

    def test_parse_xml_spreadsheet_extracts_mapped_columns_scaled_to_pesos(self):
        from src.extractors.sinim_finanzas_live_extractor import (
            VARIABLE_COLUMN_MAP,
            _parse_xml_spreadsheet,
        )

        row = _sinim_xml_row(
            {
                0: "01101",
                1: "Iquique",
                VARIABLE_COLUMN_MAP["ingresos_totales"]: "104723.522",
                VARIABLE_COLUMN_MAP["gastos_totales"]: "110061.007",
                VARIABLE_COLUMN_MAP["ingresos_propios_permanentes"]: "47463.055",
                VARIABLE_COLUMN_MAP["fondo_comun_municipal"]: "7496.937",
                VARIABLE_COLUMN_MAP["gasto_personal"]: "21389.293",
                VARIABLE_COLUMN_MAP["gasto_inversion"]: "2793.773",
            }
        )
        # Filas 0-2 (título, headers, tipos) se saltan sin importar contenido.
        xml = f"<Workbook><Worksheet><Table>{'<Row></Row>' * 3}{row}</Table></Worksheet></Workbook>"

        rows = _parse_xml_spreadsheet(xml)

        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["codigo_comuna"], "01101")
        self.assertEqual(r["nombre_comuna"], "Iquique")
        self.assertEqual(r["anio"], 2024)
        # Los valores vienen en miles de pesos → se escalan x1000.
        self.assertAlmostEqual(r["ingresos_totales"], 104723522.0)
        self.assertAlmostEqual(r["gastos_totales"], 110061007.0)
        self.assertAlmostEqual(r["ingresos_propios_permanentes"], 47463055.0)
        self.assertAlmostEqual(r["fondo_comun_municipal"], 7496937.0)
        self.assertAlmostEqual(r["gasto_personal"], 21389293.0)
        self.assertAlmostEqual(r["gasto_inversion"], 2793773.0)

    def test_parse_xml_spreadsheet_fixes_latin1_encoded_comuna_names(self):
        """SINIM entrega nombres de comuna en latin-1; el parser debe
        recuperar los caracteres acentuados/ñ correctamente."""
        from src.extractors.sinim_finanzas_live_extractor import (
            VARIABLE_COLUMN_MAP,
            _parse_xml_spreadsheet,
        )

        nombre_mal_codificado = "Ñuñoa".encode().decode("latin-1")
        row = _sinim_xml_row(
            {
                0: "13120",
                1: nombre_mal_codificado,
                VARIABLE_COLUMN_MAP["ingresos_totales"]: "1000",
            }
        )
        xml = f"<Workbook><Table>{'<Row></Row>' * 3}{row}</Table></Workbook>"

        rows = _parse_xml_spreadsheet(xml)

        self.assertEqual(rows[0]["nombre_comuna"], "Ñuñoa")

    def test_parse_xml_spreadsheet_skips_incomplete_rows(self):
        """Una fila con menos celdas que la columna mapeada más alta se
        descarta en vez de lanzar un IndexError."""
        from src.extractors.sinim_finanzas_live_extractor import _parse_xml_spreadsheet

        short_row = "<Row><Cell><Data>01101</Data></Cell><Cell><Data>Iquique</Data></Cell></Row>"
        xml = f"<Workbook><Table>{'<Row></Row>' * 3}{short_row}</Table></Workbook>"

        rows = _parse_xml_spreadsheet(xml)

        self.assertEqual(rows, [])

    def test_parse_xml_spreadsheet_raises_when_too_few_rows(self):
        """Regresión de forma: si el portal cambia de layout y entrega menos
        de 4 filas, debe fallar explícitamente en vez de silenciar el error
        (matching el comportamiento fallback+aviso del resto del pipeline)."""
        from src.extractors.sinim_finanzas_live_extractor import _parse_xml_spreadsheet

        xml = "<Workbook><Table><Row></Row><Row></Row></Table></Workbook>"

        with self.assertRaisesRegex(RuntimeError, "solo 2 filas"):
            _parse_xml_spreadsheet(xml)

    def test_parse_xml_spreadsheet_respects_sparse_cell_indices(self):
        """Un salto ss:Index no debe mover importes entre indicadores."""
        from src.extractors.sinim_finanzas_live_extractor import _parse_xml_spreadsheet

        row = (
            "<Row>"
            "<Cell><Data>01101</Data></Cell>"
            "<Cell><Data>Iquique</Data></Cell>"
            '<Cell ss:Index="15"><Data>100</Data></Cell>'
            '<Cell ss:Index="17"><Data>50</Data></Cell>'
            '<Cell ss:Index="40"><Data>80</Data></Cell>'
            '<Cell ss:Index="72"><Data>30</Data></Cell>'
            "</Row>"
        )
        xml = f"<Workbook><Table>{'<Row></Row>' * 3}{row}</Table></Workbook>"

        result = _parse_xml_spreadsheet(xml)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["codigo_comuna"], "01101")
        self.assertEqual(result[0]["ingresos_totales"], 100000.0)
        self.assertEqual(result[0]["fondo_comun_municipal"], 50000.0)
        self.assertEqual(result[0]["gastos_totales"], 80000.0)
        self.assertEqual(result[0]["gasto_inversion"], 30000.0)
        self.assertIsNone(result[0]["gasto_personal"])

    def test_parse_xml_spreadsheet_does_not_shift_dense_row_after_index_gap(self):
        """Incluso con 72 celdas físicas, ss:Index desplaza los valores posteriores."""
        from src.extractors.sinim_finanzas_live_extractor import _parse_xml_spreadsheet

        row = _sinim_xml_row({0: "01101", 1: "Iquique", 14: "999", 15: "321"})
        row = row.replace(
            '<Cell><Data ss:Type="String">999</Data></Cell>',
            '<Cell ss:Index="16"><Data ss:Type="String">999</Data></Cell>',
            1,
        )
        xml = f"<Workbook><Table>{'<Row></Row>' * 3}{row}</Table></Workbook>"

        result = _parse_xml_spreadsheet(xml)

        self.assertIsNone(result[0]["ingresos_totales"])
        self.assertEqual(result[0]["fondo_comun_municipal"], 321000.0)

    def test_parse_xml_spreadsheet_rejects_invalid_cell_indices(self):
        """Índices inválidos o retrocesos no deben producir columnas incorrectas."""
        from src.extractors.sinim_finanzas_live_extractor import _parse_xml_spreadsheet

        for index in ("0", "1", "not-a-number"):
            with self.subTest(index=index):
                row = (
                    "<Row><Cell><Data>01101</Data></Cell>"
                    f'<Cell ss:Index="{index}"><Data>Iquique</Data></Cell></Row>'
                )
                xml = f"<Workbook><Table>{'<Row></Row>' * 3}{row}</Table></Workbook>"
                with self.assertRaisesRegex(RuntimeError, "ss:Index"):
                    _parse_xml_spreadsheet(xml)


class CeadDelincuenciaLiveExtractorTests(unittest.TestCase):
    """El extractor CEAD está neutralizado (deprecated 2026-09-15, AGENTS.md
    §5 paso 4): toda invocación levanta NotImplementedError con el motivo."""

    def test_fetch_raises_not_implemented(self):
        from src.extractors import cead_delincuencia_live_extractor

        with self.assertRaises(NotImplementedError):
            cead_delincuencia_live_extractor.fetch_data()

    def test_process_raises_not_implemented(self):
        from src.extractors import cead_delincuencia_live_extractor

        with self.assertRaises(NotImplementedError):
            cead_delincuencia_live_extractor.process_cead_delincuencia()

    def test_extractor_methods_raise_not_implemented(self):
        from src.extractors import cead_delincuencia_live_extractor

        extractor = cead_delincuencia_live_extractor.CeaddelincuenciaLiveExtractor()
        self.assertEqual(extractor.dataset_name, "delincuencia_comunal")
        with self.assertRaises(NotImplementedError):
            extractor.fetch()
        with self.assertRaises(NotImplementedError):
            extractor.validate(None, {})


class GeometriaComunalExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de geometría comunal (BCN ArcGIS)."""

    def _feature(self, cod_comuna, nom_com="Santiago", codregion=13, nom_reg="RM"):
        return {
            "type": "Feature",
            "properties": {
                "cod_comuna": cod_comuna,
                "nom_com": nom_com,
                "nom_reg": nom_reg,
                "codregion": codregion,
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[-70.6, -33.4], [-70.5, -33.4], [-70.5, -33.5], [-70.6, -33.4]]],
            },
        }

    def test_arcgis_query_helpers_keep_region_filters_and_skip_placeholder_codes(self):
        feature = self._feature(1101, "Iquique", 1, "Tarapacá")
        responses = [MagicMock() for _ in range(4)]
        responses[0].json.return_value = {"features": [feature]}
        responses[1].json.return_value = {
            "features": [
                {"attributes": {"cod_comuna": "1101"}},
                {"attributes": {"cod_comuna": 0}},
                {"attributes": {}},
            ]
        }
        responses[2].json.return_value = {"features": [feature]}
        responses[3].json.return_value = {"features": []}

        with patch.object(
            geometria_comunal_extractor,
            "fetch_with_retry",
            side_effect=responses,
        ) as fetch:
            self.assertEqual(geometria_comunal_extractor._fetch_region(1), [feature])
            self.assertEqual(geometria_comunal_extractor._fetch_region_comuna_codes(1), [1101])
            self.assertEqual(geometria_comunal_extractor._fetch_comuna(1101), feature)
            self.assertIsNone(geometria_comunal_extractor._fetch_comuna(1102))

        region_params = fetch.call_args_list[0].kwargs["params"]
        self.assertEqual(region_params["where"], "codregion=1")
        self.assertEqual(region_params["returnGeometry"], "true")
        self.assertEqual(region_params["f"], "geojson")
        codes_params = fetch.call_args_list[1].kwargs["params"]
        self.assertEqual(codes_params["outFields"], "cod_comuna")
        self.assertEqual(codes_params["returnGeometry"], "false")
        comuna_params = fetch.call_args_list[2].kwargs["params"]
        self.assertEqual(comuna_params["where"], "cod_comuna=1101")
        self.assertEqual(comuna_params["returnGeometry"], "true")
        for response in responses:
            response.raise_for_status.assert_called_once_with()

    def test_fetch_geometria_comunal_falls_back_per_comuna_and_keeps_failure_notes(self):
        direct_feature = self._feature(101, "Comuna directa", 1, "Región 1")
        recovered_feature = self._feature(201, "Comuna recuperada", 2, "Región 2")
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir) / "raw"
            with (
                patch.object(geometria_comunal_extractor, "REGION_CODES", [1, 2, 3]),
                patch.object(geometria_comunal_extractor, "RAW_DIR", raw_dir),
                patch.object(geometria_comunal_extractor, "ensure_staging_directories"),
                patch.object(
                    geometria_comunal_extractor,
                    "_fetch_region",
                    side_effect=[
                        [direct_feature],
                        OSError("payload too large"),
                        OSError("offline"),
                    ],
                ),
                patch.object(
                    geometria_comunal_extractor,
                    "_fetch_region_comuna_codes",
                    side_effect=[[201, 202, 203], OSError("codes unavailable")],
                ),
                patch.object(
                    geometria_comunal_extractor,
                    "_fetch_comuna",
                    side_effect=[recovered_feature, None, OSError("single feature unavailable")],
                ),
            ):
                features, notes = geometria_comunal_extractor.fetch_geometria_comunal()

            self.assertEqual(features, [direct_feature, recovered_feature])
            self.assertTrue(any("región 1: 1 comunas" in note for note in notes))
            self.assertTrue(any("1/3 comunas vía fallback" in note for note in notes))
            self.assertTrue(any("comuna 203" in note for note in notes))
            self.assertTrue(any("fallback por-comuna también falló" in note for note in notes))
            snapshots = list(raw_dir.glob("bcn_geometria_comunal_*.json"))
            self.assertEqual(len(snapshots), 1)
            self.assertEqual(
                json.loads(snapshots[0].read_text(encoding="utf-8")),
                {"features": features},
            )

    def test_normalize_features_zero_pads_codigo_comuna(self):
        """Invariante #1: cod_comuna=1101 (Tarapacá) no debe perder el cero inicial."""
        df = geometria_comunal_extractor.normalize_features(
            [self._feature(1101, "Iquique", 1, "Tarapacá")]
        )
        self.assertEqual(df["codigo_comuna"].to_list(), ["01101"])
        self.assertEqual(df["codigo_region"].to_list(), ["01"])
        self.assertEqual(df["nombre_comuna_clean"].to_list(), ["iquique"])

    def test_normalize_features_drops_placeholder_and_dedupes(self):
        """cod_comuna=0 ('Zona sin demarcar') se descarta; duplicados se colapsan."""
        features = [
            self._feature(0, "Zona sin demarcar", 0, "Zona sin demarcar"),
            self._feature(13101),
            self._feature(13101),  # duplicado real observado en la fuente (Rancagua-like)
        ]
        df = geometria_comunal_extractor.normalize_features(features)
        self.assertEqual(df.height, 1)
        self.assertEqual(df["codigo_comuna"].to_list(), ["13101"])

    def test_normalize_empty_features(self):
        df = geometria_comunal_extractor.normalize_features([])
        required = {
            "codigo_region",
            "codigo_comuna",
            "nombre_comuna",
            "nombre_comuna_clean",
            "nombre_region",
            "geometry_wkt",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df.height, 0)

    def test_dataset_name(self):
        extractor = geometria_comunal_extractor.GeometriaComunalExtractor()
        self.assertEqual(extractor.dataset_name, "geometria_comunal")

    def test_validate_ok_for_full_coverage(self):
        df = geometria_comunal_extractor.normalize_features(
            [self._feature(i, f"Comuna {i}") for i in range(1, 341)]
        )
        extractor = geometria_comunal_extractor.GeometriaComunalExtractor()
        result = extractor.validate(df, {})
        self.assertEqual(result["status"], "ok")

    def test_validate_warns_on_partial_coverage(self):
        df = geometria_comunal_extractor.normalize_features(
            [self._feature(i, f"Comuna {i}") for i in range(1, 51)]
        )
        extractor = geometria_comunal_extractor.GeometriaComunalExtractor()
        result = extractor.validate(df, {})
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("cobertura parcial" in w for w in result["warnings"]))

    def test_validate_empty_dataset_is_warning_not_error(self):
        """Carril candidate: dataset vacío es advertencia, no bloquea el build."""
        df = geometria_comunal_extractor.normalize_features([])
        extractor = geometria_comunal_extractor.GeometriaComunalExtractor()
        result = extractor.validate(df, {})
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("vacío" in w for w in result["warnings"]))

    def test_run_dry_run_returns_validation_without_writing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "geometria_comunal.csv"
            metadata_path = Path(tmpdir) / "geometria_comunal.metadata.json"
            fixture_features = [self._feature(i, f"Comuna {i}") for i in range(1, 341)]
            with (
                patch.object(geometria_comunal_extractor, "STAGING_CSV_PATH", staging_csv),
                patch.object(geometria_comunal_extractor, "METADATA_PATH", metadata_path),
                patch.object(geometria_comunal_extractor, "RAW_DIR", Path(tmpdir)),
                patch.object(geometria_comunal_extractor, "STAGING_DIR", Path(tmpdir)),
                patch.object(
                    geometria_comunal_extractor,
                    "fetch_geometria_comunal",
                    return_value=(fixture_features, ["test"]),
                ),
            ):
                result = geometria_comunal_extractor.GeometriaComunalExtractor().run(dry_run=True)
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())


class EstadisticasVitalesExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de estadísticas vitales (INE)."""

    FAKE_LOOKUP: ClassVar[dict[str, tuple[str, str, str]]] = {
        "santiago": ("13101", "13", "Santiago"),
        "puente alto": ("13201", "13", "Puente Alto"),
        "concepcion": ("08101", "08", "Concepción"),
    }
    FAKE_PROVINCES: ClassVar[set[str]] = {"santiago", "cordillera", "concepcion"}

    def _rows_2023_layout(self):
        """Mini-hoja estilo anuario 2023: split por sexo, provincia indentada."""
        return [
            ["INDICE", None, None, None, None, None, None],
            [
                "1.2.2-04:",
                "NACIDOS VIVOS, DEFUNCIONES GENERALES POR COMUNA",
                None,
                None,
                None,
                None,
                None,
            ],
            [None, None, None, None, None, None, None],
            [None, None, None, None, None, None, None],
            [
                "REGIÓN, PROVINCIA Y",
                "Nacidos Vivos",
                None,
                None,
                "Defunciones Generales",
                None,
                None,
            ],
            [
                "COMUNA DE RESIDENCIA",
                "Hombre",
                "Mujer",
                "Indeterminado",
                "Hombre",
                "Mujer",
                "Indeterminado",
            ],
            ["TOTAL PAIS", 100, 90, 1, 80, 70, 0],
            ["METROPOLITANA", None, None, None, None, None, None],
            ["  Santiago", 60, 50, 0, 40, 35, 0],
            ["Santiago", 59, 49, 0, 39, 34, 0],
            ["  Cordillera", 41, 41, 1, 41, 36, 0],
            ["Puente Alto", 41, 41, 1, 41, 36, 0],
            ["BIOBÍO", None, None, None, None, None, None],
            ["  Concepción", 0, 0, 0, 0, 0, 0],
            ["Concepción", 0, 0, 0, 0, 0, 0],
            [
                "FUENTE: Instituto Nacional de Estadísticas (INE).",
                None,
                None,
                None,
                None,
                None,
                None,
            ],
        ]

    def _rows_2015_layout(self):
        """Mini-hoja estilo anuario 2015: totales sin sexo, provincia con prefijo."""
        return [
            ["volver", None, None, None],
            ["1.2.2-04: NACIDOS VIVOS, MATRIMONIOS, DEFUNCIONES", None, None, None],
            [None, None, None, None],
            [
                "REGIÓN, PROVINCIA Y COMUNA DE RESIDENCIA",
                "Nacidos vivos",
                "Matrimonios",
                "DEFUNCIONES",
            ],
            [None, None, None, "Generales"],
            ["TOTAL", 191, 50, 150],
            ["METROPOLITANA", 100, 30, 80],
            ["Provincia Santiago", 100, 30, 80],
            ["Santiago", 59, 20, 44],
            ["Puente Alto", 41, 10, 36],
        ]

    def test_dataset_name(self):
        extractor = estadisticas_vitales_extractor.EstadisticasVitalesExtractor()
        self.assertEqual(extractor.dataset_name, "estadisticas_vitales")

    def test_normalize_rows_writes_required_schema(self):
        from src.extractors.estadisticas_vitales_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        required = {
            "anio",
            "codigo_region",
            "codigo_comuna",
            "nombre_comuna",
            "evento",
            "sexo",
            "cantidad",
            "estado_dato",
            "fuente",
            "url_fuente",
            "fecha_fuente",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertEqual(df["anio"].dtype, pl.Int64)
        self.assertEqual(df["cantidad"].dtype, pl.Int64)
        self.assertGreater(df.height, 0)

    def test_normalize_empty_rows(self):
        from src.extractors.estadisticas_vitales_extractor import normalize_rows

        df = normalize_rows([])
        self.assertEqual(df.height, 0)
        self.assertIn("cantidad", df.columns)

    def test_parse_2023_layout_with_sexo_split(self):
        """Layout 2021-2023: 3 columnas por evento; la provincia indentada se
        descarta y la comuna conserva sus valores (no los de la provincia)."""
        from src.extractors.estadisticas_vitales_extractor import _parse_comuna_sheet

        rows, totals, notas = _parse_comuna_sheet(
            self._rows_2023_layout(),
            2023,
            self.FAKE_LOOKUP,
            self.FAKE_PROVINCES,
            "http://ejemplo/x.xlsx",
            "2026-09-14",
        )
        self.assertEqual(notas, [])
        # 3 comunas x 2 eventos x 3 sexos
        self.assertEqual(len(rows), 18)
        df = pl.DataFrame(rows)
        santiago_nac_h = df.filter(
            (pl.col("codigo_comuna") == "13101")
            & (pl.col("evento") == "nacimiento")
            & (pl.col("sexo") == "hombre")
        )["cantidad"].to_list()
        # 59 = valor de la comuna; 60 (provincia) debe quedar fuera
        self.assertEqual(santiago_nac_h, [59])
        self.assertEqual(
            totals,
            {
                "nacimiento_hombre": 100,
                "nacimiento_mujer": 90,
                "nacimiento_indeterminado": 1,
                "defuncion_hombre": 80,
                "defuncion_mujer": 70,
                "defuncion_indeterminado": 0,
            },
        )

    def test_parse_2015_layout_totals_without_sexo(self):
        """Layout 2010-2020: totales sin split; 'Provincia X' se descarta y
        'DEFUNCIONES'+'Generales' en dos filas mapea a defuncion."""
        from src.extractors.estadisticas_vitales_extractor import _parse_comuna_sheet

        rows, totals, notas = _parse_comuna_sheet(
            self._rows_2015_layout(),
            2015,
            self.FAKE_LOOKUP,
            self.FAKE_PROVINCES,
            "http://ejemplo/x.xlsx",
            "2026-09-14",
        )
        self.assertEqual(notas, [])
        # 2 comunas x 2 eventos x sexo total
        self.assertEqual(len(rows), 4)
        df = pl.DataFrame(rows)
        self.assertEqual(set(df["sexo"].unique().to_list()), {"total"})
        puente_def = df.filter(
            (pl.col("codigo_comuna") == "13201") & (pl.col("evento") == "defuncion")
        )["cantidad"].to_list()
        self.assertEqual(puente_def, [36])
        self.assertEqual(totals, {"nacimiento_total": 191, "defuncion_total": 150})

    def test_parse_skips_unknown_labels_with_note(self):
        """Etiquetas sin match CUT no tumban el parseo; quedan en notes."""
        from src.extractors.estadisticas_vitales_extractor import _parse_comuna_sheet

        rows = self._rows_2015_layout()
        rows.append(["Comuna Inexistente", 1, 2, 3])
        _, _, notas = _parse_comuna_sheet(
            rows, 2015, self.FAKE_LOOKUP, self.FAKE_PROVINCES, "u", "x"
        )
        self.assertTrue(any("Comuna Inexistente" in n for n in notas))

    def test_discover_skips_non_nacimientos_defunciones_docs(self):
        """El descubrimiento elige anuarios con nacimientos/defunciones y omite
        matrimonios-only o años sin anuario (solo provisionales)."""
        from src.extractors import estadisticas_vitales_extractor as ev

        folders = {"folder": [{"Titulo": "2022", "Id": "f2022"}, {"Titulo": "Series", "Id": "fs"}]}
        docs_2022 = {
            "documento": [
                {
                    "Titulo": "Anuario de estadísticas vitales 2022, matrimonios y AUC",
                    "Url": "http://m",
                },
                {
                    "Titulo": "Anuario de estadísticas vitales 2022, nacimientos y defunciones",
                    "Url": "http://n",
                },
            ]
        }

        def fake_post(url, payload):
            if url == ev.FOLDERS_URL:
                return folders
            return docs_2022

        with patch.object(ev, "_post_json", side_effect=fake_post):
            found = ev._discover_anuario_docs()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], 2022)
        # http://n normalizado a https://n por el extractor
        self.assertEqual(found[0][2], "https://n")

    def test_gate_reconciliacion_drops_mismatched_event(self):
        """P2 review: el grupo que no cuadra con la fila TOTAL se omite (el
        validador detecta el evento faltante y aborta ruidosamente)."""
        from src.extractors.estadisticas_vitales_extractor import _gate_reconciliacion

        rows = [
            {"evento": "nacimiento", "sexo": "total", "cantidad": 60},
            {"evento": "defuncion", "sexo": "total", "cantidad": 40},
        ]
        totals = {"nacimiento_total": 999, "defuncion_total": 40}
        kept, errors = _gate_reconciliacion(rows, totals)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["evento"], "defuncion")
        self.assertTrue(any("ERROR" in e for e in errors))

    def test_gate_reconciliacion_keeps_matching_rows(self):
        from src.extractors.estadisticas_vitales_extractor import _gate_reconciliacion

        rows = [
            {"evento": "nacimiento", "sexo": "total", "cantidad": 60},
            {"evento": "defuncion", "sexo": "total", "cantidad": 40},
        ]
        totals = {"nacimiento_total": 60, "defuncion_total": 40}
        kept, errors = _gate_reconciliacion(rows, totals)
        self.assertEqual(len(kept), 2)
        self.assertEqual(errors, [])

    def test_gate_reconciliacion_without_totals_keeps_rows(self):
        from src.extractors.estadisticas_vitales_extractor import _gate_reconciliacion

        rows = [{"evento": "nacimiento", "sexo": "total", "cantidad": 60}]
        kept, errors = _gate_reconciliacion(rows, {})
        self.assertEqual(len(kept), 1)
        self.assertEqual(errors, [])

    def test_fetch_recovers_from_snapshots_when_discovery_fails(self):
        """Si el sitio INE no responde, el extractor reconstruye desde
        snapshots crudos locales en vez de caer a fallback."""
        from requests import RequestException

        from src.extractors import estadisticas_vitales_extractor as ev

        with tempfile.TemporaryDirectory() as tmpdir:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["volver"])
            ws.append(["1.2.2-04: NACIDOS VIVOS"])
            ws.append([])
            ws.append(
                [
                    "REGIÓN, PROVINCIA Y COMUNA DE RESIDENCIA",
                    "Nacidos vivos",
                    "Matrimonios",
                    "DEFUNCIONES",
                ]
            )
            ws.append([None, None, None, "Generales"])
            ws.append(["TOTAL", 60, 30, 40])
            ws.append(["METROPOLITANA", 60, 30, 40])
            ws.append(["Provincia Santiago", 60, 30, 40])
            ws.append(["Santiago", 60, 30, 40])
            snap = Path(tmpdir) / "ine_estadisticas_vitales_2015_20200101T000000Z.xlsx"
            wb.save(snap)
            fake_lookup = {"santiago": ("13101", "13", "Santiago")}
            with (
                patch.object(ev, "_discover_anuario_docs", side_effect=RequestException("down")),
                patch.object(ev, "RAW_DIR", tmpdir),
                patch.object(ev, "_load_comunas_lookup", return_value=(fake_lookup, set())),
            ):
                rows, mode, _fetch_mode, _url, notes = ev.fetch_data()
        self.assertEqual(mode, "live")
        self.assertTrue(any(r["codigo_comuna"] == "13101" for r in rows))
        self.assertTrue(any("snapshots locales" in n for n in notes))

    # ── Plan 118: fetch incremental (solo anuarios ausentes + el último) ──

    @staticmethod
    def _write_staging_vitales(path: Path, years: list[int]) -> None:
        """Escribe un staging sintético canónico (ambos eventos por año)."""
        rows = []
        for year in years:
            for evento in ("nacimiento", "defuncion"):
                rows.append(
                    {
                        "anio": year,
                        "codigo_region": "13",
                        "codigo_comuna": "13101",
                        "nombre_comuna": "Santiago",
                        "evento": evento,
                        "sexo": "total",
                        "cantidad": 0,
                        "estado_dato": "definitivo",
                        "fuente": "test",
                        "url_fuente": "test",
                        "fecha_fuente": "2020-01-01",
                    }
                )
        estadisticas_vitales_extractor.normalize_rows(rows).write_csv(path)

    @staticmethod
    def _write_fake_anuario(path: Path) -> None:
        """Mini XLSX layout 2015 con una comuna que reconcilia con su TOTAL."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["volver"])
        ws.append(["1.2.2-04: NACIDOS VIVOS"])
        ws.append([])
        ws.append(
            [
                "REGIÓN, PROVINCIA Y COMUNA DE RESIDENCIA",
                "Nacidos vivos",
                "Matrimonios",
                "DEFUNCIONES",
            ]
        )
        ws.append([None, None, None, "Generales"])
        ws.append(["TOTAL", 60, 30, 40])
        ws.append(["METROPOLITANA", 60, 30, 40])
        ws.append(["Provincia Santiago", 60, 30, 40])
        ws.append(["Santiago", 60, 30, 40])
        wb.save(path)

    @staticmethod
    def _fake_anuario_rows(nuevos_years: list[int], cantidad: int) -> list[dict]:
        return [
            {
                "anio": year,
                "codigo_region": "13",
                "codigo_comuna": "13101",
                "nombre_comuna": "Santiago",
                "evento": evento,
                "sexo": "total",
                "cantidad": cantidad,
                "estado_dato": "definitivo",
                "fuente": "test",
                "url_fuente": "test",
                "fecha_fuente": "2026-09-29",
            }
            for year in nuevos_years
            for evento in ("nacimiento", "defuncion")
        ]

    def _downloads_recorder(self, tmpdir: str) -> tuple[list[int], object]:
        descargados: list[int] = []

        def fake_download(_url, year):
            descargados.append(year)
            path = Path(tmpdir) / f"anuario_{year}.xlsx"
            self._write_fake_anuario(path)
            return path

        return descargados, fake_download

    def test_fetch_incremental_descarga_solo_faltantes_y_ultimo(self):
        """Plan 118: con staging legible solo se descargan los anuarios
        ausentes + el más reciente (aunque ya esté en el staging)."""
        from src.extractors import estadisticas_vitales_extractor as ev

        anuarios = [
            (year, f"Anuario de estadísticas vitales {year}", f"https://x/{year}.xlsx")
            for year in (2020, 2021, 2022, 2023)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            self._write_staging_vitales(staging_csv, [2020, 2022])
            descargados, fake_download = self._downloads_recorder(tmpdir)

            with (
                patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
                patch.object(ev, "_download_xlsx", side_effect=fake_download),
                patch.object(
                    ev,
                    "_load_comunas_lookup",
                    return_value=({"santiago": ("13101", "13", "Santiago")}, set()),
                ),
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
            ):
                rows, mode, fetch_mode, _url, notes = ev.fetch_data()

        # 2021 falta del staging; 2023 es el máximo (se re-descarga siempre).
        self.assertEqual(sorted(descargados), [2021, 2023])
        self.assertEqual(mode, "live")
        self.assertEqual(fetch_mode, "incremental")
        self.assertEqual({r["anio"] for r in rows}, {2021, 2023})
        self.assertTrue(any("fetch incremental: 2 de 4" in n for n in notes))

    def test_process_merge_preserva_años_no_fetcheados(self):
        """Plan 118: el merge conserva los años históricos del staging y
        agrega el año recién descargado, con metadata recalculada."""
        from src.extractors import estadisticas_vitales_extractor as ev

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            metadata_path = Path(tmpdir) / "estadisticas_vitales.metadata.json"
            self._write_staging_vitales(staging_csv, [2020, 2021])
            nuevos = self._fake_anuario_rows([2022], cantidad=7)

            with (
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(ev, "METADATA_PATH", str(metadata_path)),
                patch.object(
                    ev,
                    "fetch_data",
                    return_value=(nuevos, "live", "incremental", ev.EEVV_PAGE, ["test"]),
                ),
            ):
                metadata = ev.process_estadisticas_vitales()

            df = pl.read_csv(
                staging_csv,
                schema_overrides={"codigo_comuna": pl.String, "codigo_region": pl.String},
            )
            metadata_json = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertEqual(sorted(df["anio"].unique().to_list()), [2020, 2021, 2022])
        self.assertEqual(df.height, 6)
        # El merge no degrada los tipos canónicos exigidos por el validador.
        self.assertEqual(df["anio"].dtype, pl.Int64)
        self.assertEqual(df["cantidad"].dtype, pl.Int64)
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertEqual(metadata["record_count"], 6)
        self.assertEqual(metadata_json["record_count"], 6)

    def test_process_merge_reemplaza_año_refetcheado(self):
        """Plan 118: un año re-descargado reemplaza su versión previa del
        staging en vez de duplicar la clave primaria (anio, comuna, evento, sexo)."""
        from src.extractors import estadisticas_vitales_extractor as ev

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            metadata_path = Path(tmpdir) / "estadisticas_vitales.metadata.json"
            self._write_staging_vitales(staging_csv, [2020, 2021])
            nuevos = self._fake_anuario_rows([2021], cantidad=7)

            with (
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(ev, "METADATA_PATH", str(metadata_path)),
                patch.object(
                    ev,
                    "fetch_data",
                    return_value=(nuevos, "live", "incremental", ev.EEVV_PAGE, ["test"]),
                ),
            ):
                ev.process_estadisticas_vitales()

            df = pl.read_csv(
                staging_csv,
                schema_overrides={"codigo_comuna": pl.String, "codigo_region": pl.String},
            )

        self.assertEqual(df.height, 4)
        filas_2021 = df.filter(pl.col("anio") == 2021)
        self.assertEqual(filas_2021.height, 2)
        self.assertEqual(set(filas_2021["cantidad"].to_list()), {7})

    def test_force_full_por_env_ignora_staging(self):
        """Plan 118: el refresh total forzado ignora el staging legible."""
        from src.extractors import estadisticas_vitales_extractor as ev

        anuarios = [
            (year, f"Anuario de estadísticas vitales {year}", f"https://x/{year}.xlsx")
            for year in (2020, 2021, 2022, 2023)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            self._write_staging_vitales(staging_csv, [2020, 2021, 2022])
            descargados, fake_download = self._downloads_recorder(tmpdir)

            with (
                patch.dict("os.environ", {"CHILE_HUB_VITALES_FULL": "1"}),
                patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
                patch.object(ev, "_download_xlsx", side_effect=fake_download),
                patch.object(
                    ev,
                    "_load_comunas_lookup",
                    return_value=({"santiago": ("13101", "13", "Santiago")}, set()),
                ),
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
            ):
                rows, _mode, fetch_mode, _url, notes = ev.fetch_data()

        # Sin el override, con staging 2020-2022 solo se bajaría 2023.
        self.assertEqual(sorted(descargados), [2020, 2021, 2022, 2023])
        self.assertEqual(fetch_mode, "full")
        self.assertFalse(any("incremental" in n for n in notes))
        self.assertEqual({r["anio"] for r in rows}, {2020, 2021, 2022, 2023})

    def test_sin_staging_fetch_completo(self):
        """Plan 118 (no regresión): sin staging legible se descarga todo."""
        from src.extractors import estadisticas_vitales_extractor as ev

        anuarios = [
            (year, f"Anuario de estadísticas vitales {year}", f"https://x/{year}.xlsx")
            for year in (2020, 2021, 2022, 2023)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            descargados, fake_download = self._downloads_recorder(tmpdir)

            with (
                patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
                patch.object(ev, "_download_xlsx", side_effect=fake_download),
                patch.object(
                    ev,
                    "_load_comunas_lookup",
                    return_value=({"santiago": ("13101", "13", "Santiago")}, set()),
                ),
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
            ):
                rows, _mode, fetch_mode, _url, notes = ev.fetch_data()

        self.assertEqual(sorted(descargados), [2020, 2021, 2022, 2023])
        self.assertEqual(fetch_mode, "full")
        self.assertFalse(any("incremental" in n for n in notes))
        self.assertEqual({r["anio"] for r in rows}, {2020, 2021, 2022, 2023})

    def test_staging_corrupto_degrada_a_full(self):
        """Plan 118: un staging ilegible (sin columna anio) degrada a full."""
        from src.extractors import estadisticas_vitales_extractor as ev

        anuarios = [
            (year, f"Anuario de estadísticas vitales {year}", f"https://x/{year}.xlsx")
            for year in (2020, 2021, 2022, 2023)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            staging_csv.write_text("esto no es un csv de vitales\n", encoding="utf-8")
            descargados, fake_download = self._downloads_recorder(tmpdir)

            with (
                patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
                patch.object(ev, "_download_xlsx", side_effect=fake_download),
                patch.object(
                    ev,
                    "_load_comunas_lookup",
                    return_value=({"santiago": ("13101", "13", "Santiago")}, set()),
                ),
                patch.object(ev, "STAGING_CSV_PATH", str(staging_csv)),
            ):
                self.assertIsNone(ev._staging_years_present())
                _rows, _mode, fetch_mode, _url, notes = ev.fetch_data()

        self.assertEqual(sorted(descargados), [2020, 2021, 2022, 2023])
        self.assertEqual(fetch_mode, "full")
        self.assertFalse(any("incremental" in n for n in notes))

    def test_run_dry_run_returns_validation_without_writing(self):
        """Dry run ejecuta fetch + normalize + validate sin persistir."""
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "estadisticas_vitales.csv"
            metadata_path = Path(tmpdir) / "estadisticas_vitales.metadata.json"
            with (
                patch.object(estadisticas_vitales_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(estadisticas_vitales_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(estadisticas_vitales_extractor, "RAW_DIR", tmpdir),
                patch.object(estadisticas_vitales_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    estadisticas_vitales_extractor,
                    "fetch_data",
                    return_value=(
                        estadisticas_vitales_extractor.FALLBACK_ROWS,
                        "fallback",
                        "full",
                        estadisticas_vitales_extractor.EEVV_PAGE,
                        ["test"],
                    ),
                ),
            ):
                result = estadisticas_vitales_extractor.EstadisticasVitalesExtractor().run(
                    dry_run=True
                )
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())


class FetchModeIsolationTests(unittest.TestCase):
    """Plan 133b (auditoría 2026-10-13): el modo de fetch y el conteo de
    centinelas ya no son estado mutable de módulo — viajan por retorno
    explícito, así dos corridas consecutivas no se contaminan (el bug que el
    global permitía). Los tests de merge de vitales PASAN el modo por el mock
    de `fetch_data`: con el global viejo no habrían mergeado."""

    def test_modules_no_longer_expose_last_state_globals(self):
        from src.extractors import estadisticas_vitales_extractor as ev

        self.assertFalse(hasattr(ev, "_LAST_FETCH_MODE"))
        self.assertFalse(hasattr(res_extractor, "_LAST_FETCH_MODE"))
        self.assertFalse(hasattr(res_extractor, "_LAST_SENTINEL_DROP_COUNT"))


class VitalesGodFunctionHelpersTests(unittest.TestCase):
    """Plan 133c (auditoría 2026-10-13): contratos de los helpers extraídos al
    descomponer las god functions de vitales (`_parse_comuna_sheet` F61 y
    `fetch_data` E40) — pines de los seams internos, no duplican el coverage
    de `_parse_comuna_sheet` end-to-end."""

    def test_build_colmap_mapea_defunciones_repartidas_y_sexo(self):
        from src.extractors.estadisticas_vitales_extractor import _build_colmap

        group_row = ["", "nacidos vivos", "", "defunciones", ""]
        prev_row = ["", "", "", "", ""]
        next_row = ["", "hombre", "mujer", "generales", ""]
        colmap = _build_colmap(group_row, prev_row, next_row, has_sexo=True)
        # La etiqueta "DEFUNCIONES" + "Generales" (2015/2019) se combina en una
        # sola columna total; nacimientos se abre por sexo.
        self.assertEqual(colmap[1], ("nacimiento", "hombre"))
        self.assertEqual(colmap[2], ("nacimiento", "mujer"))
        self.assertEqual(colmap[3], ("defuncion", "total"))
        self.assertEqual(set(colmap), {1, 2, 3})

    def test_skip_reason_clasifica_estructura_vs_comuna(self):
        from src.extractors.estadisticas_vitales_extractor import _skip_reason

        lookup = {"santiago": ("13101", "13", "Santiago")}
        provinces = {"santiago"}
        casos = [
            # TOTAL va primero: es la única fila que además acumula totales.
            (("TOTAL", "TOTAL", "TOTAL", "total"), "total"),
            (("FUENTE: INE", "FUENTE: INE", "FUENTE: INE", "fuente: ine"), "pie"),
            (
                (
                    "ARICA Y PARINACOTA",
                    "ARICA Y PARINACOTA",
                    "ARICA Y PARINACOTA",
                    "arica y parinacota",
                ),
                "region",
            ),
            # Comuna real (provincia homónima presente en lookup): sin skip.
            (("Santiago", "Santiago", "SANTIAGO", "santiago"), ""),
        ]
        for (label_raw, label, upper, clean), esperado in casos:
            with self.subTest(caso=label):
                self.assertEqual(
                    _skip_reason(
                        label_raw, label, upper, clean, 0, {}, provinces, lookup, "indent", True
                    ),
                    esperado,
                )

    def test_select_anuario_jobs_modos(self):
        from src.extractors import estadisticas_vitales_extractor as ev

        anuarios = [
            (2020, "Anuario 2020", "https://x/2020.xlsx"),
            (2021, "Anuario 2021", "https://x/2021.xlsx"),
            (2022, "Anuario 2022", "https://x/2022.xlsx"),
        ]
        with (
            patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
            patch.object(ev, "_staging_years_present", return_value=None),
        ):
            jobs, mode, notes = ev._select_anuario_jobs(force_full=False)
        self.assertEqual(len(jobs), 3)
        self.assertEqual(mode, "full")
        self.assertEqual(notes, [])

        with (
            patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
            patch.object(ev, "_staging_years_present", return_value={2020, 2021}),
        ):
            jobs, mode, notes = ev._select_anuario_jobs(force_full=False)
        # Faltantes + el más reciente: solo 2022 (también es el latest).
        self.assertEqual([j[0] for j in jobs], [2022])
        self.assertEqual(mode, "incremental")
        self.assertTrue(any("fetch incremental: 1 de 3" in n for n in notes))

        with (
            patch.object(ev, "_discover_anuario_docs", return_value=anuarios),
            patch.object(ev, "_staging_years_present", return_value={2020, 2021, 2022}),
        ):
            jobs, mode, _notes = ev._select_anuario_jobs(force_full=True)
        self.assertEqual(len(jobs), 3)
        self.assertEqual(mode, "full")


class PermisosEdificacionExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de permisos de edificación (MINVU CEDOC)."""

    FAKE_LOOKUP: ClassVar[dict[str, tuple[str, str, str]]] = {
        "santiago": ("13101", "13", "Santiago"),
        "puente alto": ("13201", "13", "Puente Alto"),
        "chillan": ("16101", "16", "Chillán"),
    }

    def _sheet_rows(self):
        return [
            [None, None, None, None],
            [None, None, None, None],
            ["Región", "Comuna", 2022, "2023 (*)"],
            [None, None, None, None],
            ["Total País ", None, 1000, 900],
            [None, None, None, None],
            ["Metropolitana", None, 600, 500],
            ["Metropolitana", "Santiago", 590, 490],
            ["Metropolitana", "Puente Alto", 10, 10],
            ["Biobío", None, 0, 0],
            ["Ñuble (ex-Biobío)", "Chillán", 50, 0],
            ["Ñuble", "Chillán", 0, 40],
            [None, "Notas: (*)", None, None],
        ]

    def test_dataset_name(self):
        extractor = permisos_edificacion_extractor.PermisosEdificacionExtractor()
        self.assertEqual(extractor.dataset_name, "permisos_edificacion")

    def test_normalize_rows_writes_required_schema(self):
        from src.extractors.permisos_edificacion_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        required = {
            "anio",
            "codigo_region",
            "codigo_comuna",
            "nombre_comuna",
            "unidades_total",
            "superficie_m2_total",
            "unidades_casas",
            "superficie_m2_casas",
            "unidades_departamentos",
            "superficie_m2_departamentos",
            "estado_dato",
            "fuente",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertEqual(df["anio"].dtype, pl.Int64)
        self.assertEqual(df["unidades_total"].dtype, pl.Int64)
        self.assertGreater(df.height, 0)

    def test_normalize_empty_rows(self):
        from src.extractors.permisos_edificacion_extractor import normalize_rows

        df = normalize_rows([])
        self.assertEqual(df.height, 0)
        self.assertIn("unidades_total", df.columns)

    def test_sheet_target_mapping(self):
        from src.extractors.permisos_edificacion_extractor import _sheet_target

        self.assertEqual(_sheet_target("número_total"), "unidades_total")
        self.assertEqual(_sheet_target("m2_total"), "superficie_m2_total")
        self.assertEqual(_sheet_target("número_casas"), "unidades_casas")
        self.assertEqual(_sheet_target("m2_casas"), "superficie_m2_casas")
        self.assertEqual(_sheet_target("número_departamentos"), "unidades_departamentos")
        self.assertEqual(_sheet_target("m2_departamentos"), "superficie_m2_departamentos")
        self.assertIsNone(_sheet_target("Serie Nacimientos"))

    def test_year_from_header_marks_star_provisional(self):
        from src.extractors.permisos_edificacion_extractor import _year_from_header

        self.assertEqual(_year_from_header(2022), (2022, False))
        self.assertEqual(_year_from_header("2024 (*)"), (2024, True))
        # (***) es nota metodológica, no provisionalidad
        self.assertEqual(_year_from_header("2018 (***)"), (2018, False))
        self.assertEqual(_year_from_header(None), (None, False))

    def test_parse_sheet_merges_nuble_split_sections(self):
        """Las secciones 'Ñuble (ex-Biobío)' y 'Ñuble' traen series
        complementarias (corte 2018): se fusionan sumando por comuna."""
        from src.extractors.permisos_edificacion_extractor import _parse_sheet

        valores, totales, provisionales = _parse_sheet(self._sheet_rows(), "unidades_total")
        self.assertEqual(totales, {2022: 1000, 2023: 900})
        self.assertEqual(provisionales, [2023])
        # Chillán fusionado: 50 (ex-Biobío, 2022) + 40 (Ñuble, 2023)
        self.assertEqual(valores["chillan"], {2022: 50, 2023: 40})
        self.assertEqual(valores["santiago"], {2022: 590, 2023: 490})
        # Regiones y notas no entran a valores
        self.assertNotIn("metropolitana", valores)
        self.assertNotIn("notas: (*)", valores)

    def test_discover_resolves_biblionumber_link(self):
        """El descubrimiento extrae el `uri` del link con biblionumber=25583."""
        from src.extractors import permisos_edificacion_extractor as pe

        html = (
            '<a href="https://catalogo.minvu.cl/cgi-bin/koha/tracklinks.pl'
            '?uri=https%3A%2F%2Fcatalogo.minvu.cl%2Ff.xlsx&amp;biblionumber=25583">DL</a>'
        )
        fake_response = MagicMock()
        fake_response.text = html
        with patch.object(pe, "_stealth_get", return_value=fake_response):
            url, metodo = pe._discover_xlsx_url()
        self.assertEqual(url, "https://catalogo.minvu.cl/f.xlsx")
        self.assertEqual(metodo, "repositorio-biblionumber")

    def test_discover_falls_back_to_hardcoded_url(self):
        """Si el repositorio no responde, se usa la URL directa conocida."""
        from requests import RequestException

        pe = permisos_edificacion_extractor
        with patch.object(pe, "_stealth_get", side_effect=RequestException("down")):
            url, metodo = pe._discover_xlsx_url()
        self.assertEqual(url, pe.HARDCODED_XLSX_URL)
        self.assertTrue(metodo.startswith("directa-conocida"))

    def _wide_row(self, anio, unidades_total, codigo_comuna="13101"):
        return {
            "anio": anio,
            "codigo_comuna": codigo_comuna,
            "unidades_total": unidades_total,
            "superficie_m2_total": unidades_total * 80,
            "unidades_casas": unidades_total,
            "superficie_m2_casas": unidades_total * 80,
            "unidades_departamentos": 0,
            "superficie_m2_departamentos": 0,
        }

    def test_gate_reconciliacion_anual_drops_mismatched_year(self):
        """El año que no cuadra con Total País se descarta completo (el
        validador exige cobertura total por año y aborta ruidosamente)."""
        from src.extractors.permisos_edificacion_extractor import _gate_reconciliacion_anual

        rows = [self._wide_row(2022, 100), self._wide_row(2023, 50)]
        totals = {
            ("unidades_total", 2022): 100,
            ("superficie_m2_total", 2022): 8000,
            ("unidades_total", 2023): 999,
            ("superficie_m2_total", 2023): 4000,
        }
        kept, errors = _gate_reconciliacion_anual(rows, totals)
        self.assertEqual([r["anio"] for r in kept], [2022])
        self.assertTrue(any("ERROR" in e and "2023" in e for e in errors))

    def test_gate_reconciliacion_anual_keeps_matching_years(self):
        from src.extractors.permisos_edificacion_extractor import _gate_reconciliacion_anual

        rows = [self._wide_row(2022, 100)]
        totals = {("unidades_total", 2022): 100, ("superficie_m2_total", 2022): 8000}
        kept, errors = _gate_reconciliacion_anual(rows, totals)
        self.assertEqual(len(kept), 1)
        self.assertEqual(errors, [])

    def test_snapshot_refreshed_at_parses_filename(self):
        """El timestamp del snapshot es la fecha honesta del modo monthly."""
        from src.extractors.permisos_edificacion_extractor import _snapshot_refreshed_at

        path = Path("minvu_permisos_edificacion_anual_20260925T190842Z.xlsx")
        self.assertEqual(_snapshot_refreshed_at(path), "2026-09-25T19:08:42+00:00")
        self.assertIsNone(_snapshot_refreshed_at(Path("snapshot_sin_fecha.xlsx")))

    def test_minvu_discovery_curl_cffi_certificate_error_uses_known_url(self):
        """Un fallo TLS en la página CEDOC debe usar la URL directa conocida.

        Regresión schedule 2026-11-06 (#240): curl_cffi no hereda de requests.
        """
        from curl_cffi.requests.exceptions import CertificateVerifyError

        pe = permisos_edificacion_extractor
        with patch.object(
            pe, "_stealth_get", side_effect=CertificateVerifyError("local issuer certificate")
        ):
            url, metodo = pe._discover_xlsx_url()

        self.assertEqual(url, pe.HARDCODED_XLSX_URL)
        self.assertIn("descubrimiento falló", metodo)

    def test_fetch_data_reuses_versioned_snapshot_as_monthly(self):
        """Si la descarga live falla y hay snapshot versionado, el modo es
        `monthly` (no `fallback` ni `live`) y refreshed_at sale del nombre.

        Contexto real: CI no puede descargar catalogo.minvu.cl (bloqueo por
        IP); el snapshot vive en data/raw/ versionado en git.
        """
        from curl_cffi.requests.exceptions import CertificateVerifyError

        from src.extractors import permisos_edificacion_extractor as pe

        fake_lookup = self.FAKE_LOOKUP

        class _FakeSheet:
            def __init__(self, rows):
                self._rows = rows

            def iter_rows(self, values_only=True):
                return iter(self._rows)

        class _FakeWorkbook:
            sheetnames: ClassVar[list[str]] = [
                "Número Total",
                "M2 Total",
                "Número Casas",
                "M2 Casas",
                "Número Departamentos",
                "M2 Departamentos",
            ]

            def __init__(self, rows):
                self._rows = rows

            def __getitem__(self, name):
                return _FakeSheet(self._rows)

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as tmpdir:
            snap = Path(tmpdir) / "minvu_permisos_edificacion_anual_20260925T190842Z.xlsx"
            snap.write_bytes(b"placeholder")

            # Total País ajustado a la suma real de comunas del fixture
            # (650/540) para que el gate de reconciliación no descarte los años.
            rows_fixture = self._sheet_rows()
            rows_fixture[4] = ["Total País ", None, 650, 540]

            with (
                patch.object(pe, "RAW_DIR", tmpdir),
                patch.object(pe, "_load_comunas_lookup", return_value=fake_lookup),
                patch.object(
                    pe, "_discover_xlsx_url", return_value=(pe.HARDCODED_XLSX_URL, "test")
                ),
                patch.object(
                    pe,
                    "_download_xlsx",
                    side_effect=CertificateVerifyError("unable to get local issuer certificate"),
                ),
                patch.object(
                    pe.openpyxl,
                    "load_workbook",
                    side_effect=lambda *a, **k: _FakeWorkbook(rows_fixture),
                ),
            ):
                rows, mode, _url, notes, refreshed_at = pe.fetch_data()

        self.assertEqual(mode, "monthly")
        self.assertEqual(refreshed_at, "2026-09-25T19:08:42+00:00")
        self.assertTrue(any("snapshot versionado" in n for n in notes))
        self.assertTrue(rows)

    def test_fetch_data_without_snapshot_is_fallback(self):
        """Sin snapshot versionado, un fallo de descarga sigue siendo fallback."""
        from src.extractors import permisos_edificacion_extractor as pe

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(pe, "RAW_DIR", tmpdir),
            patch.object(pe, "_load_comunas_lookup", return_value={}),
            patch.object(pe, "_discover_xlsx_url", return_value=(pe.HARDCODED_XLSX_URL, "test")),
            patch.object(pe, "_download_xlsx", side_effect=OSError("bloqueado por IP")),
        ):
            _rows, mode, _url, _notes, refreshed_at = pe.fetch_data()
        self.assertEqual(mode, "fallback")
        self.assertIsNone(refreshed_at)

    def test_fetch_data_unparseable_snapshot_timestamp_is_fallback(self):
        """Un snapshot sin fecha confiable no debe aparentar frescura mensual."""
        from src.extractors import permisos_edificacion_extractor as pe

        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = Path(tmpdir) / "minvu_permisos_edificacion_anual_20261301T250000Z.xlsx"
            snapshot.write_bytes(b"snapshot sin fecha valida")
            with (
                patch.object(pe, "RAW_DIR", tmpdir),
                patch.object(pe, "ensure_staging_directories"),
                patch.object(pe, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP),
                patch.object(
                    pe, "_discover_xlsx_url", return_value=(pe.HARDCODED_XLSX_URL, "test")
                ),
                patch.object(pe, "_download_xlsx", side_effect=OSError("descarga bloqueada")),
                patch.object(pe.openpyxl, "load_workbook") as load_workbook,
            ):
                rows, mode, _url, notes, refreshed_at = pe.fetch_data()

        self.assertEqual(rows, pe.FALLBACK_ROWS)
        self.assertEqual(mode, "fallback")
        self.assertIsNone(refreshed_at)
        self.assertTrue(any("no se puede fechar" in note for note in notes))
        load_workbook.assert_not_called()

    def test_process_preserves_monthly_snapshot_timestamp_in_staging_metadata(self):
        """La fecha real del snapshot debe sobrevivir hasta el metadata escrito."""
        from src.extractors import permisos_edificacion_extractor as pe

        refreshed_at = "2026-09-25T19:08:42+00:00"
        notes = ["snapshot versionado reutilizado"]
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "permisos_edificacion.csv"
            metadata_path = Path(tmpdir) / "permisos_edificacion.metadata.json"
            with (
                patch.object(pe, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(pe, "METADATA_PATH", str(metadata_path)),
                patch.object(pe, "ensure_staging_directories"),
                patch.object(
                    pe,
                    "fetch_data",
                    return_value=(
                        pe.FALLBACK_ROWS,
                        "monthly",
                        pe.REPOSITORIO_URL,
                        notes,
                        refreshed_at,
                    ),
                ),
            ):
                metadata = pe.process_permisos_edificacion()

            written_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            staged = pl.read_csv(staging_csv, schema_overrides={"codigo_comuna": pl.String})

        self.assertEqual(metadata["source_mode"], "monthly")
        self.assertEqual(metadata["refreshed_at_utc"], refreshed_at)
        self.assertEqual(written_metadata["refreshed_at_utc"], refreshed_at)
        self.assertEqual(written_metadata["source_mode"], "monthly")
        self.assertEqual(written_metadata["notes"], notes)
        self.assertEqual(written_metadata["record_count"], staged.height)
        self.assertEqual(staged.height, len(pe.FALLBACK_ROWS))

    def test_run_dry_run_returns_validation_without_writing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "permisos_edificacion.csv"
            metadata_path = Path(tmpdir) / "permisos_edificacion.metadata.json"
            with (
                patch.object(permisos_edificacion_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(permisos_edificacion_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(permisos_edificacion_extractor, "RAW_DIR", tmpdir),
                patch.object(permisos_edificacion_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    permisos_edificacion_extractor,
                    "fetch_data",
                    return_value=(
                        permisos_edificacion_extractor.FALLBACK_ROWS,
                        "fallback",
                        permisos_edificacion_extractor.REPOSITORIO_URL,
                        ["test"],
                        None,
                    ),
                ),
            ):
                result = permisos_edificacion_extractor.PermisosEdificacionExtractor().run(
                    dry_run=True
                )
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())


class CalidadAireExtractorTests(unittest.TestCase):
    """Tests unitarios para el extractor de calidad del aire (SINCA)."""

    FAKE_LOOKUP: ClassVar[dict[str, tuple[str, str, str]]] = {
        "quilicura": ("13144", "13", "Quilicura"),
        "santiago": ("13101", "13", "Santiago"),
    }

    def _serie(self, code, puntos):
        return {
            "code": code,
            "name": "MP-2,5" if code == "PM25" else code,
            "info": {"rows": [{"c": [{"v": hora}, {"v": valor}]} for hora, valor in puntos]},
        }

    def _payload(self):
        return [
            {
                "key": "271",
                "nombre": "Quilicura",
                "comuna": "Quilicura",
                "region": "Región Metropolitana",
                "latitud": -33.36,
                "longitud": -70.73,
                "realtime": [
                    self._serie(
                        "PM25",
                        [("2026-09-14 22:00", 10.0), ("2026-09-14 23:00", 20.0)],
                    ),
                    self._serie("XXXX", [("2026-09-14 22:00", 1.0)]),
                ],
            },
            {
                "key": "999",
                "nombre": "Sin Comuna",
                "comuna": "Comuna Inexistente",
                "region": "Región Metropolitana",
                "latitud": None,
                "longitud": None,
                "realtime": [self._serie("PM25", [("2026-09-14 22:00", 5.0)])],
            },
        ]

    def test_dataset_name(self):
        extractor = calidad_aire_extractor.CalidadAireExtractor()
        self.assertEqual(extractor.dataset_name, "calidad_aire")

    def test_normalize_rows_writes_required_schema(self):
        from src.extractors.calidad_aire_extractor import FALLBACK_ROWS, normalize_rows

        df = normalize_rows(FALLBACK_ROWS)
        required = {
            "fecha",
            "id_estacion",
            "codigo_comuna",
            "codigo_contaminante",
            "valor_promedio_diario",
            "valor_max_horario",
            "horas_validas",
            "estado_dato",
        }
        self.assertTrue(required.issubset(set(df.columns)))
        self.assertEqual(df["codigo_comuna"].dtype, pl.String)
        self.assertEqual(df["valor_promedio_diario"].dtype, pl.Float64)
        self.assertEqual(df["horas_validas"].dtype, pl.Int64)
        self.assertGreater(df.height, 0)

    def test_normalize_empty_rows(self):
        from src.extractors.calidad_aire_extractor import normalize_rows

        df = normalize_rows([])
        self.assertEqual(df.height, 0)
        self.assertIn("valor_promedio_diario", df.columns)

    def test_parse_listado_aggregates_daily_and_maps_comuna(self):
        """Agrega 24h a promedio+máximo, mapea comuna a CUT, omite códigos
        desconocidos y estaciones sin match (con nota)."""
        from src.extractors.calidad_aire_extractor import _parse_listado

        rows, notas, _ = _parse_listado(
            self._payload(), self.FAKE_LOOKUP, "http://ejemplo", "2026-09-15", "2026-09-15"
        )
        # Solo Quilicura/PM25 aporta (código XXXX se omite, Sin Comuna sin match)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["codigo_comuna"], "13144")
        self.assertEqual(row["codigo_contaminante"], "mp25")
        self.assertEqual(row["valor_promedio_diario"], 15.0)
        self.assertEqual(row["valor_max_horario"], 20.0)
        self.assertEqual(row["horas_validas"], 2)
        self.assertEqual(row["estado_dato"], "definitivo")
        self.assertTrue(any("Sin Comuna" in n for n in notas))

    def test_parse_realtime_series_skips_empty_values(self):
        from src.extractors.calidad_aire_extractor import _parse_realtime_series

        canon, puntos = _parse_realtime_series(
            self._serie("PM25", [("2026-09-14 22:00", None), ("2026-09-14 23:00", 7.5)])
        )
        self.assertEqual(canon, "mp25")
        self.assertEqual(puntos, [("2026-09-14 23:00", 7.5)])
        canon, puntos = _parse_realtime_series(self._serie("ZZZZ", []))
        self.assertEqual((canon, puntos), ("", []))

    def test_fetch_data_snapshot_recovery_is_not_live(self):
        """Plan 086: si el listado cae y se usa un snapshot de disco, el modo
        debe ser "fallback" (no "live") e identificar el snapshot en notas."""
        import requests as _requests

        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = Path(tmpdir) / "sinca_listadomapa_test.json"
            snapshot.write_text(json.dumps(self._payload()), encoding="utf-8")
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    calidad_aire_extractor,
                    "_stealth_get",
                    side_effect=_requests.RequestException("listado caído"),
                ),
            ):
                rows, mode, _, notes = calidad_aire_extractor.fetch_data()
            self.assertTrue(len(rows) > 0)
            self.assertEqual(mode, "fallback")
            self.assertTrue(any("sinca_listadomapa_test.json" in n for n in notes))

    def test_snapshot_recovery_skips_corrupt_and_empty_newer_files(self):
        """Un JSON corrupto o sin mediciones no bloquea un respaldo anterior."""
        import requests as _requests

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            older = raw / "sinca_listadomapa_20261001.json"
            older.write_text(json.dumps(self._payload()), encoding="utf-8")
            (raw / "sinca_listadomapa_20261002.json").write_text("invalid json", encoding="utf-8")
            (raw / "sinca_listadomapa_20261003.json").write_text(
                json.dumps({"error": "offline"}), encoding="utf-8"
            )
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "_stealth_get",
                    side_effect=_requests.RequestException("offline"),
                ),
            ):
                rows, mode, _, notes = calidad_aire_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["codigo_comuna"], "13144")
        self.assertTrue(any(older.name in n and "usando snapshot" in n for n in notes))
        self.assertTrue(any("20261002" in n and "inválido" in n for n in notes))
        self.assertTrue(any("20261003" in n and "inválido" in n for n in notes))

    def test_snapshot_recovery_all_invalid_uses_curated_fallback(self):
        """Sin snapshots legibles y útiles, se preserva la procedencia fallback."""
        import requests as _requests

        with tempfile.TemporaryDirectory() as tmpdir:
            raw = Path(tmpdir)
            (raw / "sinca_listadomapa_20261001.json").write_text("invalid json", encoding="utf-8")
            (raw / "sinca_listadomapa_20261002.json").write_text("[]", encoding="utf-8")
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "_stealth_get",
                    side_effect=_requests.RequestException("offline"),
                ),
            ):
                rows, mode, _, notes = calidad_aire_extractor.fetch_data()

        self.assertEqual(mode, "fallback")
        self.assertEqual(rows, calidad_aire_extractor.FALLBACK_ROWS)
        self.assertEqual(sum("snapshot SINCA inválido" in n for n in notes), 2)
        self.assertTrue(any("sin snapshots SINCA válidos" in n for n in notes))

    def test_valid_sinca_download_remains_live(self):
        """Una descarga correcta sigue marcada live y almacena su captura."""
        response = MagicMock()
        response.content = json.dumps(self._payload()).encode("utf-8")
        response.json.return_value = self._payload()

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "sinca_listadomapa_20261010.json"
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "_snapshot_path", return_value=target),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(calidad_aire_extractor, "_stealth_get", return_value=response),
            ):
                rows, mode, _, notes = calidad_aire_extractor.fetch_data()

            self.assertEqual(mode, "live")
            self.assertEqual(len(rows), 1)
            self.assertTrue(target.exists())
            self.assertTrue(any("filas diarias nuevas" in n for n in notes))

    def test_fetch_data_without_snapshot_is_fallback(self):
        import requests as _requests

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    calidad_aire_extractor,
                    "_stealth_get",
                    side_effect=_requests.RequestException("listado caído"),
                ),
            ):
                rows, mode, _, _ = calidad_aire_extractor.fetch_data()
            self.assertEqual(rows, calidad_aire_extractor.FALLBACK_ROWS)
            self.assertEqual(mode, "fallback")

    def test_fetch_data_uses_stealth_get_for_listado(self):
        """Plan 147: el listado SINCA sale por `_stealth_get` (anti-403,
        mismo patrón que permisos 2026-09-25), no por requests desnudo."""
        response = MagicMock()
        response.content = json.dumps(self._payload()).encode("utf-8")
        response.json.return_value = self._payload()

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "sinca_listadomapa_20261010.json"
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "_snapshot_path", return_value=target),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor, "_stealth_get", return_value=response
                ) as stealth,
            ):
                rows, mode, _, _ = calidad_aire_extractor.fetch_data()
            stealth.assert_called_once_with(calidad_aire_extractor.LISTADO_URL, timeout=120)
            self.assertEqual(mode, "live")
            self.assertEqual(len(rows), 1)

    def test_fetch_data_403_uses_snapshot_fallback(self):
        """Plan 147: un 403 del WAF (runners CI 2026-10-16) no se reintenta y
        cae al snapshot de disco en fallback."""
        import requests as _requests

        err = _requests.HTTPError("403 Client Error: Forbidden")
        err.response = MagicMock(status_code=403)
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = Path(tmpdir) / "sinca_listadomapa_20261015.json"
            snapshot.write_text(json.dumps(self._payload()), encoding="utf-8")
            with (
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "STAGING_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "_stealth_get", side_effect=err),
            ):
                rows, mode, _, notes = calidad_aire_extractor.fetch_data()
            self.assertEqual(mode, "fallback")
            self.assertTrue(len(rows) > 0)
            self.assertTrue(any("sinca_listadomapa_20261015.json" in n for n in notes))

    def test_fetch_data_degrades_without_curl_cffi(self):
        """Plan 147: sin curl_cffi, `_stealth_get` degrada a requests con
        headers de navegador y el listado sigue marcado live (sin red real)."""
        from src.extractors import http_utils as hu

        captured = {}
        response = MagicMock()
        response.content = json.dumps(self._payload()).encode("utf-8")
        response.json.return_value = self._payload()

        def fake_fetch(url, **kwargs):
            captured.update(kwargs)
            return response

        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "sinca_listadomapa_20261010.json"
            with (
                patch.object(hu, "_CURL_CFFI_AVAILABLE", False),
                patch.object(hu, "fetch_with_retry", side_effect=fake_fetch),
                patch.object(
                    calidad_aire_extractor, "_load_comunas_lookup", return_value=self.FAKE_LOOKUP
                ),
                patch.object(calidad_aire_extractor, "_snapshot_path", return_value=target),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
            ):
                rows, mode, _, _ = calidad_aire_extractor.fetch_data()
            self.assertEqual(mode, "live")
            self.assertEqual(len(rows), 1)
            self.assertIn("Mozilla", captured["headers"]["User-Agent"])
            self.assertNotIn("impersonate", captured)

    def test_run_dry_run_returns_validation_without_writing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "RAW_DIR", tmpdir),
                patch.object(calidad_aire_extractor, "STAGING_DIR", tmpdir),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        calidad_aire_extractor.FALLBACK_ROWS,
                        "fallback",
                        calidad_aire_extractor.LISTADO_URL,
                        ["test"],
                    ),
                ),
            ):
                result = calidad_aire_extractor.CalidadAireExtractor().run(dry_run=True)
                self.assertEqual(result["status"], "ok")
                self.assertFalse(staging_csv.exists())

    # ── process_calidad_aire: merge incremental de la serie ────────────────

    def _row(self, fecha, valor=10.0, codigo_contaminante="mp25", id_estacion="271"):
        """Fila canónica de una estación/contaminante para un día."""
        return {
            "fecha": fecha,
            "id_estacion": id_estacion,
            "nombre_estacion": "Quilicura",
            "codigo_region": "13",
            "codigo_comuna": "13144",
            "nombre_comuna": "Quilicura",
            "latitud": -33.36,
            "longitud": -70.73,
            "codigo_contaminante": codigo_contaminante,
            "nombre_contaminante": "MP2.5",
            "unidad": "µg/m³",
            "valor_promedio_diario": valor,
            "valor_max_horario": valor * 2,
            "horas_validas": 24,
            "estado_dato": "definitivo",
            "fuente": "SINCA",
            "url_fuente": "http://ejemplo",
            "fecha_fuente": fecha,
        }

    def _read_staging_csv(self, path):
        """Lee el staging escrito por process_calidad_aire preservando CUTs."""
        return pl.read_csv(
            str(path),
            schema_overrides={
                "codigo_region": pl.String,
                "codigo_comuna": pl.String,
                "id_estacion": pl.String,
                "horas_validas": pl.Int64,
            },
        )

    def test_process_calidad_aire_seeds_history_from_parquet(self):
        """Sin staging, la serie se siembra desde el Parquet publicado.

        Sin esta siembra un cache-miss de CI reiniciaría la serie en
        silencio (excepción documentada en el docstring del extractor).
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            seeded = calidad_aire_extractor.normalize_rows([self._row("2026-09-13", valor=7.0)])
            seed_mock = MagicMock(return_value=seeded)
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        [self._row("2026-09-14", valor=15.0)],
                        "live",
                        calidad_aire_extractor.LISTADO_URL,
                        [],
                    ),
                ),
                patch.object(calidad_aire_extractor, "_seed_history_from_parquet", seed_mock),
            ):
                metadata = calidad_aire_extractor.process_calidad_aire()

            seed_mock.assert_called_once()
            self.assertEqual(metadata["record_count"], 2)
            self.assertIn(
                "historial: sembrado desde Parquet publicado (1 filas)",
                metadata["notes"],
            )
            df = self._read_staging_csv(staging_csv)
            self.assertEqual(df.height, 2)
            self.assertEqual(df["fecha"].to_list(), ["2026-09-13", "2026-09-14"])
            self.assertEqual(df["fecha"].dtype, pl.String)
            self.assertEqual(df["valor_promedio_diario"].dtype, pl.Float64)
            self.assertEqual(df["id_estacion"].dtype, pl.String)
            # El metadata persistido refleja el frame fusionado, no solo lo nuevo.
            written = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(written["record_count"], 2)
            self.assertEqual(written["source_mode"], "live")

    def test_process_calidad_aire_merges_existing_staging(self):
        """Con staging existente: concat diagonal + dedup y sort final."""
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            # Staging en orden inverso al canónico: el sort final debe reordenar.
            calidad_aire_extractor.normalize_rows(
                [
                    self._row("2026-09-14", valor=8.0),
                    self._row("2026-09-13", valor=7.0),
                ]
            ).write_csv(str(staging_csv))
            seed_mock = MagicMock(return_value=None)
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        [self._row("2026-09-15", valor=9.0)],
                        "live",
                        calidad_aire_extractor.LISTADO_URL,
                        [],
                    ),
                ),
                patch.object(calidad_aire_extractor, "_seed_history_from_parquet", seed_mock),
            ):
                metadata = calidad_aire_extractor.process_calidad_aire()

            # El Parquet se consulta siempre (piso de la serie); aquí no hay
            # historia publicada, así que el merge es solo staging + nuevo.
            seed_mock.assert_called_once()
            self.assertIn("historial: fusionado con staging existente", metadata["notes"])
            df = self._read_staging_csv(staging_csv)
            self.assertEqual(df.height, 3)
            self.assertEqual(df["fecha"].to_list(), ["2026-09-13", "2026-09-14", "2026-09-15"])
            self.assertEqual(df["fecha"].dtype, pl.String)
            self.assertEqual(df["valor_promedio_diario"].dtype, pl.Float64)

    def test_process_calidad_aire_corrupt_staging_starts_from_new(self):
        """Staging ilegible: se parte de lo nuevo y se anota el motivo."""
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            # CSV bien formado cuyo valor de horas_validas no castea a Int64
            # (schema_override del merge): dispara la rama except.
            staging_csv.write_text(
                "fecha,id_estacion,horas_validas,valor_promedio_diario\n"
                "2026-09-14,271,no-numero,NaN\n",
                encoding="utf-8",
            )
            seed_mock = MagicMock(return_value=None)
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        [self._row("2026-09-15", valor=9.0)],
                        "live",
                        calidad_aire_extractor.LISTADO_URL,
                        [],
                    ),
                ),
                patch.object(calidad_aire_extractor, "_seed_history_from_parquet", seed_mock),
            ):
                metadata = calidad_aire_extractor.process_calidad_aire()

            # Staging corrupto: se anota y se continúa con lo disponible.
            seed_mock.assert_called_once()
            notes = [n for n in metadata["notes"] if n.startswith("historial: staging ilegible")]
            self.assertEqual(len(notes), 1, metadata["notes"])
            self.assertIn("se continúa con lo disponible", notes[0])
            df = self._read_staging_csv(staging_csv)
            self.assertEqual(df.height, 1)
            self.assertEqual(df["fecha"].to_list(), ["2026-09-15"])

    def test_process_calidad_aire_reseed_same_key_keeps_new_row(self):
        """Re-cosecha del mismo día: keep='last' deja el valor más fresco.

        El JSON de SINCA solo trae 24 h; una re-cosecha del mismo día debe
        actualizar (no duplicar) la fila ya presente en staging.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            calidad_aire_extractor.normalize_rows([self._row("2026-09-14", valor=10.0)]).write_csv(
                str(staging_csv)
            )
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        [self._row("2026-09-14", valor=99.0)],
                        "live",
                        calidad_aire_extractor.LISTADO_URL,
                        [],
                    ),
                ),
                patch.object(
                    calidad_aire_extractor, "_seed_history_from_parquet", return_value=None
                ),
            ):
                metadata = calidad_aire_extractor.process_calidad_aire()

            df = self._read_staging_csv(staging_csv)
            self.assertEqual(df.height, 1)
            self.assertEqual(df["valor_promedio_diario"].to_list(), [99.0])
            self.assertEqual(df["valor_max_horario"].to_list(), [198.0])
            self.assertEqual(metadata["record_count"], 1)

    def test_process_calidad_aire_tops_up_a_truncated_staging_from_parquet(self):
        """Un staging parcial no debe recortar la serie publicada.

        Regresión 2026-10-26: la siembra solo ocurría cuando staging NO
        existía. Un staging truncado (cache-miss parcial, copia vieja) se
        fusionaba consigo mismo y perdía los días que el Parquet publicado sí
        tenía: la serie cayó de 8.462 a 2.244 filas y el gate de publicación la
        retuvo por caída de record_count. El Parquet es el piso de la serie.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            staging_csv = Path(tmpdir) / "calidad_aire.csv"
            metadata_path = Path(tmpdir) / "calidad_aire.metadata.json"
            # El Parquet publicado tiene dos días; el staging solo uno (truncado).
            seeded = calidad_aire_extractor.normalize_rows(
                [self._row("2026-09-12", valor=5.0), self._row("2026-09-13", valor=7.0)]
            )
            staged = calidad_aire_extractor.normalize_rows([self._row("2026-09-13", valor=7.0)])
            staged.write_csv(staging_csv)
            seed_mock = MagicMock(return_value=seeded)
            with (
                patch.object(calidad_aire_extractor, "STAGING_CSV_PATH", str(staging_csv)),
                patch.object(calidad_aire_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(calidad_aire_extractor, "ensure_staging_directories"),
                patch.object(
                    calidad_aire_extractor,
                    "fetch_data",
                    return_value=(
                        [self._row("2026-09-14", valor=15.0)],
                        "live",
                        calidad_aire_extractor.LISTADO_URL,
                        [],
                    ),
                ),
                patch.object(calidad_aire_extractor, "_seed_history_from_parquet", seed_mock),
            ):
                metadata = calidad_aire_extractor.process_calidad_aire()

            seed_mock.assert_called_once()
            self.assertEqual(metadata["record_count"], 3)
            self.assertIn(
                "historial: sembrado desde Parquet publicado (2 filas)",
                metadata["notes"],
            )
            self.assertIn("historial: fusionado con staging existente", metadata["notes"])
            df = self._read_staging_csv(staging_csv)
            self.assertEqual(df["fecha"].to_list(), ["2026-09-12", "2026-09-13", "2026-09-14"])


class SieduParsingRegressionTests(unittest.TestCase):
    """Regresiones offline de XLSM SIEDU: parser, años, fallback y publicación."""

    @staticmethod
    def _add_measurement_sheet(ws, *, cut=1101, value="71,4"):
        # Formato oficial: identificadores fila 11, unidades 13, nombres 14,
        # observaciones desde fila 15; columna 7 contiene el CUT.
        for _ in range(10):
            ws.append([None] * 10)
        ws.append([None] * 7 + ["BPU_29", "DE_1", "ZZ_9"])
        ws.append([None] * 10)
        ws.append([None] * 7 + ["m²/hab", "minutos", "índice"])
        ws.append([None] * 7 + ["Áreas verdes.", "Viajes.", None])
        ws.append([None] * 6 + [cut, value, "Sin medición", "3.5"])

    def test_parse_sheet_rejects_incomplete_measurement(self):
        wb = openpyxl.Workbook()
        self.assertEqual(siedu_extractor._parse_sheet(wb.active, 2022), [])

    def test_parse_sheet_preserves_cut_and_skips_invalid_values(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        self._add_measurement_sheet(ws)
        ws.append([None] * 6 + ["no-es-cut", "8", "8", "8"])
        ws.append([None] * 6 + [13101, "no-numérico", "36", None])
        ws.append([None] * 6 + [None, "10", "20", "30"])
        ws.append([None] * 6 + [5109, None, "Sin valor", ""])
        ws.append([None] * 6 + [8101, 0, " ", "valor inválido"])

        rows = siedu_extractor._parse_sheet(ws, 2022)
        by_key = {(r["codigo_comuna"], r["codigo_indicador"]): r for r in rows}
        self.assertEqual(len(rows), 4)
        self.assertEqual(by_key["01101", "BPU_29"]["valor"], 71.4)
        self.assertEqual(by_key["01101", "BPU_29"]["categoria"], "Bienes Públicos Urbanos")
        self.assertEqual(by_key["01101", "BPU_29"]["nombre_indicador"], "Áreas verdes")
        self.assertEqual(by_key["01101", "ZZ_9"]["categoria"], "ZZ")
        self.assertEqual(by_key["13101", "DE_1"]["valor"], 36.0)
        self.assertEqual(by_key["08101", "BPU_29"]["valor"], 0.0)
        self.assertTrue(all(len(row["codigo_comuna"]) == 5 for row in rows))

    def test_parse_workbook_keeps_most_recent_measurement_for_each_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "siedu.xlsm"
            wb = openpyxl.Workbook()
            old = wb.active
            old.title = "LÍNEA DE BASE"
            self._add_measurement_sheet(old, value="10,0")
            recent = wb.create_sheet("QUINTA MEDICIÓN")
            self._add_measurement_sheet(recent, value="20,5")
            wb.save(path)
            rows = siedu_extractor._parse_siedu_xlsm(path)

        by_key = {(r["codigo_comuna"], r["codigo_indicador"]): r for r in rows}
        self.assertEqual(len(by_key), 2)
        self.assertEqual(by_key["01101", "BPU_29"]["anio"], 2022)
        self.assertEqual(by_key["01101", "BPU_29"]["valor"], 20.5)
        self.assertEqual(by_key["01101", "ZZ_9"]["anio"], 2022)

    def test_fetch_live_writes_snapshot_and_reports_parsed_records(self):
        response = MagicMock()
        response.content = b"fixture-xlsm"
        response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            with (
                patch.object(siedu_extractor, "RAW_DIR", raw_dir),
                patch.object(siedu_extractor, "ensure_staging_directories"),
                patch.object(siedu_extractor, "fetch_with_retry", return_value=response),
                patch.object(
                    siedu_extractor,
                    "_parse_siedu_xlsm",
                    return_value=siedu_extractor.FALLBACK_ROWS[:2],
                ),
            ):
                rows, mode, url, notes = siedu_extractor.fetch_data("https://example.test/siedu")
            self.assertEqual((mode, url), ("live", "https://example.test/siedu"))
            self.assertEqual(len(rows), 2)
            self.assertEqual(
                (raw_dir / siedu_extractor.XLSM_FILENAME).read_bytes(), b"fixture-xlsm"
            )
            self.assertTrue(any("2 comunas, 1 indicadores" in note for note in notes))

    def test_fetch_failure_or_empty_parser_falls_back_without_claiming_live(self):
        response = MagicMock()
        response.content = b"empty-xlsm"
        response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(siedu_extractor, "RAW_DIR", Path(tmp)),
                patch.object(siedu_extractor, "ensure_staging_directories"),
                patch.object(
                    siedu_extractor,
                    "fetch_with_retry",
                    side_effect=ConnectionError("sin red"),
                ),
            ):
                rows, mode, _, notes = siedu_extractor.fetch_data()
            self.assertEqual(mode, "fallback")
            self.assertEqual(rows, siedu_extractor.FALLBACK_ROWS)
            self.assertTrue(any("ConnectionError" in note for note in notes))

            with (
                patch.object(siedu_extractor, "RAW_DIR", Path(tmp)),
                patch.object(siedu_extractor, "ensure_staging_directories"),
                patch.object(siedu_extractor, "fetch_with_retry", return_value=response),
                patch.object(siedu_extractor, "_parse_siedu_xlsm", return_value=[]),
            ):
                rows, mode, _, notes = siedu_extractor.fetch_data()
            self.assertEqual(mode, "fallback")
            self.assertEqual(rows, siedu_extractor.FALLBACK_ROWS)
            self.assertTrue(any("no produjo registros válidos" in note for note in notes))

    def test_metadata_labels_partial_urban_coverage_not_national(self):
        df = siedu_extractor.normalize_rows(siedu_extractor.FALLBACK_ROWS)
        for mode in ("live", "fallback"):
            metadata = siedu_extractor.build_metadata(df, mode, "https://example.test", [])
            self.assertEqual(metadata["source_mode"], mode)
            self.assertEqual(metadata["coverage"]["status"], "partial_expected")
            self.assertEqual(metadata["coverage"]["coverage_ratio"], round(3 / 346, 4))
            self.assertIn("346 comunas", metadata["coverage"]["expected_scope"])
            self.assertIn(
                "xlsm" if mode == "live" else "fallback",
                metadata["source_detail"],
            )

    def test_process_refuses_to_publish_invalid_data(self):
        with (
            patch.object(
                siedu_extractor,
                "fetch_data",
                return_value=(siedu_extractor.FALLBACK_ROWS, "fallback", "url", []),
            ),
            patch.object(
                siedu_extractor.SieduExtractor,
                "validate",
                return_value={"status": "error", "errors": ["bad data"]},
            ),
            patch.object(siedu_extractor.SieduExtractor, "write_staging") as writer,
        ):
            with self.assertRaisesRegex(SystemExit, "bad data"):
                siedu_extractor.process_siedu()
            writer.assert_not_called()

    def test_process_persists_valid_data_with_source_provenance(self):
        with (
            patch.object(
                siedu_extractor,
                "fetch_data",
                return_value=(siedu_extractor.FALLBACK_ROWS, "live", "url", ["parsed"]),
            ),
            patch.object(
                siedu_extractor.SieduExtractor,
                "validate",
                return_value={"status": "ok", "errors": []},
            ),
            patch.object(siedu_extractor.SieduExtractor, "write_staging") as writer,
        ):
            output = siedu_extractor.process_siedu()
            self.assertEqual(output, str(siedu_extractor.STAGING_CSV_PATH))
            writer.assert_called_once()
            df, meta = writer.call_args.args
            self.assertEqual(df.height, len(siedu_extractor.FALLBACK_ROWS))
            self.assertEqual(meta["source_mode"], "live")
            self.assertIn("parsed", meta["notes"])


class MineducAggregationRegressionTests(unittest.TestCase):
    """Protege el cálculo de deserción y asistencia sin utilizar datos de alumnos reales."""

    CSV = (
        "AGNO;COD_COM_RBD;RBD;ASISTENCIA;SIT_FIN_R\n"
        "2024;1101;10;90;P\n"
        "2024;1101;11;70;R\n"
        "2024;1101;11;100;T\n"
        "2024;1101;12;80;Y\n"
        "2024;13101;20;0;T\n"
        "2024;13101;21;0;Y\n"
        "2025;1101;10;95;P\n"
    )

    def test_aggregate_excludes_transfers_from_dropout_and_attendance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rendimiento.csv"
            path.write_text(self.CSV, encoding="utf-8")
            rows = mineduc_resultados_extractor._aggregate_rendimiento(path)

        keyed = {(row["anio"], row["codigo_comuna"]): row for row in rows}
        self.assertEqual(len(keyed), 3)
        s2024 = keyed[2024, "01101"]
        self.assertEqual(s2024["matricula_total"], 4)
        self.assertEqual(s2024["asistencia_promedio"], 80.0)
        self.assertEqual(s2024["tasa_aprobacion"], 25.0)
        self.assertEqual(s2024["tasa_reprobacion"], 25.0)
        self.assertEqual(s2024["tasa_retiro"], 25.0)  # Y, no T
        self.assertEqual(s2024["establecimientos_reportados"], 3)
        self.assertEqual(keyed[2024, "13101"]["asistencia_promedio"], 0.0)
        self.assertEqual(keyed[2024, "13101"]["tasa_retiro"], 50.0)
        self.assertEqual(keyed[2025, "01101"]["asistencia_promedio"], 95.0)

    def test_fetch_missing_unrar_uses_curated_fallback(self):
        """La ausencia de unrar no debe abortar antes del fallback declarado."""
        response = MagicMock()
        response.content = b"synthetic-rar"
        response.__enter__.return_value = response

        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(mineduc_resultados_extractor, "RAW_DIR", Path(tmp)),
                patch.object(mineduc_resultados_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_resultados_extractor, "fetch_with_retry", return_value=response
                ),
                patch.object(mineduc_resultados_extractor, "_find_unrar", return_value="unrar"),
                patch.object(mineduc_resultados_extractor.shutil, "which", return_value=None),
                patch.object(mineduc_resultados_extractor.subprocess, "run") as extract,
            ):
                rows, mode, url, notes = mineduc_resultados_extractor.fetch_data(
                    "https://example.test/rendimiento.rar"
                )

        self.assertEqual(rows, mineduc_resultados_extractor.FALLBACK_ROWS)
        self.assertEqual(mode, "fallback")
        self.assertEqual(url, "https://example.test/rendimiento.rar")
        self.assertTrue(any("RuntimeError" in note and "unrar" in note for note in notes))
        extract.assert_not_called()

    def test_fetch_failed_unrar_uses_curated_fallback(self):
        """Un RAR inválido conserva source_mode=fallback sin generar agregados."""
        response = MagicMock()
        response.content = b"invalid-rar"
        response.__enter__.return_value = response

        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(mineduc_resultados_extractor, "RAW_DIR", Path(tmp)),
                patch.object(mineduc_resultados_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_resultados_extractor, "fetch_with_retry", return_value=response
                ),
                patch.object(mineduc_resultados_extractor, "_find_unrar", return_value="unrar"),
                patch.object(
                    mineduc_resultados_extractor.shutil, "which", return_value="/usr/bin/unrar"
                ),
                patch.object(
                    mineduc_resultados_extractor.subprocess,
                    "run",
                    return_value=MagicMock(returncode=3, stderr="invalid RAR"),
                ) as extract,
            ):
                rows, mode, _, notes = mineduc_resultados_extractor.fetch_data()

        self.assertEqual(rows, mineduc_resultados_extractor.FALLBACK_ROWS)
        self.assertEqual(mode, "fallback")
        self.assertTrue(any("RuntimeError" in note and "invalid RAR" in note for note in notes))
        extract.assert_called_once()

    def test_fetch_live_aggregates_extracted_csv_with_no_network(self):
        response = MagicMock()
        response.content = b"fixture-rar"
        response.__enter__.return_value = response

        def fake_unrar(command, **kwargs):
            Path(command[-1], "rendimiento.csv").write_text(self.CSV, encoding="utf-8")
            return MagicMock(returncode=0, stderr="")

        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            with (
                patch.object(mineduc_resultados_extractor, "RAW_DIR", raw_dir),
                patch.object(mineduc_resultados_extractor, "ensure_staging_directories"),
                patch.object(
                    mineduc_resultados_extractor, "fetch_with_retry", return_value=response
                ),
                patch.object(mineduc_resultados_extractor, "_find_unrar", return_value="unrar"),
                patch.object(
                    mineduc_resultados_extractor.shutil, "which", return_value="/bin/unrar"
                ),
                patch.object(
                    mineduc_resultados_extractor.subprocess, "run", side_effect=fake_unrar
                ),
            ):
                rows, mode, url, notes = mineduc_resultados_extractor.fetch_data(
                    "https://example.test/rendimiento.rar"
                )

            self.assertEqual(mode, "live")
            self.assertEqual(url, "https://example.test/rendimiento.rar")
            self.assertEqual(
                (raw_dir / mineduc_resultados_extractor.RAR_FILENAME).read_bytes(), b"fixture-rar"
            )
            self.assertEqual(len(rows), 3)
            self.assertTrue(any("comunas_agregadas: 3" in note for note in notes))

    def test_fetch_network_failure_preserves_fallback_provenance(self):
        with (
            patch.object(mineduc_resultados_extractor, "ensure_staging_directories"),
            patch.object(
                mineduc_resultados_extractor,
                "fetch_with_retry",
                side_effect=ConnectionError("offline"),
            ),
        ):
            rows, mode, _, notes = mineduc_resultados_extractor.fetch_data()
        self.assertEqual(mode, "fallback")
        self.assertEqual(rows, mineduc_resultados_extractor.FALLBACK_ROWS)
        self.assertTrue(any("ConnectionError" in note for note in notes))


class DgacProductionExtractorTests(unittest.TestCase):
    def test_atomic_canonical_snapshot_contains_actual_license_and_provenance(self):
        from src.extractors import precipitaciones_dgac_extractor as production

        with tempfile.TemporaryDirectory() as dirname:
            output = Path(dirname) / "precipitaciones_dgac.csv"

            def fixture_harvest(temp_output):
                temp_output.write_text("fecha,id_estacion\\n2026-01-01,180005\\n", encoding="utf-8")
                temp_output.with_suffix(".metadata.json").write_text("{}", encoding="utf-8")
                return {
                    "dataset": "precipitaciones_dgac",
                    "months": 143,
                    "record_count": 141436,
                    "generated_at_utc": "2026-10-17T00:00:00+00:00",
                    "fields": ["fecha", "id_estacion"],
                    "source_files": [{"license": "cc-by", "sha256": "abc"}],
                    "sha256": "abc",
                }

            with patch.object(production, "harvest", side_effect=fixture_harvest):
                metadata = production.extract(output)
            saved = json.loads(output.with_suffix(".metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["publication_track"], "stable_publishable")
            self.assertEqual(saved["source_files"][0]["license"], "cc-by")
            self.assertEqual(saved["source_mode"], "live")
            self.assertTrue(output.exists())


if __name__ == "__main__":
    import sys

    import pytest

    sys.exit(pytest.main(sys.argv))


class SinimLiveFetchTests(unittest.TestCase):
    """Cubre el scrape mensual sin abrir navegador ni contactar SINIM."""

    @staticmethod
    def _rows(count):
        return [{"codigo_comuna": f"{index:05d}"} for index in range(count)]

    def test_fetch_data_marks_complete_scrape_monthly(self):
        from src.extractors import sinim_finanzas_live_extractor as sinim

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(sinim, "RAW_DIR", Path(tmpdir)),
            patch.object(sinim, "ensure_staging_directories"),
            patch.object(sinim, "_setup_sinim_session", return_value=("session-id", "agent")),
            patch.object(sinim, "_download_excel_xml", return_value="xml") as download,
            patch.object(sinim, "_parse_xml_spreadsheet", return_value=self._rows(100)),
        ):
            rows, mode, source_url, notes = sinim.fetch_data()

        self.assertEqual(len(rows), 100)
        self.assertEqual(mode, "monthly")
        self.assertEqual(source_url, sinim.SINIM_DATOS_MUNICIPALES_URL)
        self.assertTrue(any("100 municipios extraídos" in note for note in notes))
        self.assertEqual(download.call_args.args[:2], ("session-id", "agent"))
        self.assertTrue(download.call_args.args[2].name.endswith(".xlsx"))

    def test_fetch_data_falls_back_when_scrape_returns_too_few_municipalities(self):
        from src.extractors import sinim_finanzas_live_extractor as sinim

        fallback = [{"codigo_comuna": "01101"}]
        with (
            patch.object(sinim, "ensure_staging_directories"),
            patch.object(sinim, "_setup_sinim_session", return_value=("session-id", "agent")),
            patch.object(sinim, "_download_excel_xml", return_value="xml"),
            patch.object(sinim, "_parse_xml_spreadsheet", return_value=self._rows(99)),
            patch.object(sinim, "_get_fallback_rows", return_value=fallback),
        ):
            rows, mode, _source_url, notes = sinim.fetch_data()

        self.assertEqual(rows, fallback)
        self.assertEqual(mode, "fallback")
        self.assertTrue(any("solo 99 municipios" in note for note in notes))

    def test_download_excel_xml_writes_the_raw_response_and_decodes_latin1(self):
        from src.extractors import sinim_finanzas_live_extractor as sinim

        response = MagicMock()
        response.status_code = 200
        response.headers = {"content-type": "application/vnd.ms-excel"}
        response.content = "Municipio: Ñuñoa".encode("latin-1")
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_path = Path(tmpdir) / "snapshot.xls"
            with patch("requests.get", return_value=response) as get:
                xml = sinim._download_excel_xml("session-id", "agent", raw_path)

            self.assertEqual(xml, "Municipio: Ñuñoa")
            self.assertEqual(raw_path.read_bytes(), response.content)
            self.assertEqual(get.call_args.kwargs["cookies"], {"PHPSESSID": "session-id"})

    def test_download_excel_xml_rejects_http_errors_and_short_html(self):
        from src.extractors import sinim_finanzas_live_extractor as sinim

        with tempfile.TemporaryDirectory() as tmpdir:
            raw_path = Path(tmpdir) / "snapshot.xls"
            response = MagicMock(status_code=503, text="unavailable")
            with patch("requests.get", return_value=response):
                with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                    sinim._download_excel_xml("session-id", "agent", raw_path)

            response.status_code = 200
            response.headers = {"content-type": "text/html"}
            response.content = b"<html>login</html>"
            with patch("requests.get", return_value=response):
                with self.assertRaisesRegex(RuntimeError, "HTML en vez de Excel"):
                    sinim._download_excel_xml("session-id", "agent", raw_path)

            self.assertFalse(raw_path.exists())

    def test_setup_session_configures_filters_and_closes_browser(self):
        import types

        from src.extractors import sinim_finanzas_live_extractor as sinim

        class Locator:
            first = None

            def __init__(self):
                self.clicked = False
                self.first = self

            def filter(self, **_kwargs):
                return self

            def count(self):
                return 1

            def click(self):
                self.clicked = True

        class Page:
            def __init__(self):
                self.selects = []
                self.locator_result = Locator()
                self.url = None

            def goto(self, url, **_kwargs):
                self.url = url

            def wait_for_timeout(self, _milliseconds):
                pass

            def evaluate(self, script, argument=None):
                if isinstance(argument, dict):
                    self.selects.append(argument["id"])
                    return None
                if isinstance(argument, str):
                    return 346
                if "navigator.userAgent" in script:
                    return "test-agent"
                return None

            def locator(self, _selector):
                return self.locator_result

        page = Page()
        browser = types.SimpleNamespace(new_context=lambda: context, close=MagicMock())
        context = types.SimpleNamespace(
            new_page=lambda: page,
            cookies=lambda: [{"name": "PHPSESSID", "value": "session-id"}],
        )
        playwright = types.SimpleNamespace(
            chromium=types.SimpleNamespace(launch=lambda **_kwargs: browser)
        )

        class PlaywrightManager:
            def __enter__(self):
                return playwright

            def __exit__(self, *_args):
                return False

        package = types.ModuleType("playwright")
        package.__path__ = []
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = PlaywrightManager
        with patch.dict(sys.modules, {"playwright": package, "playwright.sync_api": api}):
            session_id, user_agent = sinim._setup_sinim_session()

        self.assertEqual((session_id, user_agent), ("session-id", "test-agent"))
        self.assertEqual(page.url, sinim.SINIM_DATOS_MUNICIPALES_URL)
        self.assertEqual(
            page.selects,
            ["dato_area", "dato_subarea", "variables", "periodos", "regiones", "municipios"],
        )
        self.assertTrue(page.locator_result.clicked)
        browser.close.assert_called_once_with()

    def test_setup_session_fails_closed_without_session_cookie(self):
        import types

        from src.extractors import sinim_finanzas_live_extractor as sinim

        class Locator:
            def __init__(self):
                self.first = self

            def filter(self, **_kwargs):
                return self

            def count(self):
                return 0

            def click(self):
                raise AssertionError("unavailable link must not be clicked")

        class Page:
            def goto(self, *_args, **_kwargs):
                pass

            def wait_for_timeout(self, _milliseconds):
                pass

            def evaluate(self, _script, argument=None):
                return 346 if isinstance(argument, str) else "agent"

            def locator(self, _selector):
                return types.SimpleNamespace(
                    filter=lambda **_kwargs: self, first=self, count=lambda: 0
                )

        page = Page()
        locator = Locator()
        page.locator = lambda _selector: locator
        browser = types.SimpleNamespace(new_context=lambda: context, close=lambda: None)
        context = types.SimpleNamespace(new_page=lambda: page, cookies=lambda: [])
        playwright = types.SimpleNamespace(
            chromium=types.SimpleNamespace(launch=lambda **_kwargs: browser)
        )

        class PlaywrightManager:
            def __enter__(self):
                return playwright

            def __exit__(self, *_args):
                return False

        package = types.ModuleType("playwright")
        package.__path__ = []
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = PlaywrightManager
        with patch.dict(sys.modules, {"playwright": package, "playwright.sync_api": api}):
            with self.assertRaisesRegex(RuntimeError, "PHPSESSID"):
                sinim._setup_sinim_session()

    def test_wait_for_options_returns_or_reports_timeout(self):
        from src.extractors import sinim_finanzas_live_extractor as sinim

        ready_page = MagicMock()
        ready_page.evaluate.return_value = 2
        sinim._wait_for_options(ready_page, "dato_subarea", min_options=2, timeout_ms=0)

        empty_page = MagicMock()
        empty_page.evaluate.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "#municipios: 0 opciones"):
            sinim._wait_for_options(empty_page, "municipios", min_options=300, timeout_ms=0)


class SubdereFallbackCoverageTests(unittest.TestCase):
    """Cubre la selección live/ fallback y la escritura sin tocar staging real."""

    def _temporary_outputs(self, tmpdir):
        staging = Path(tmpdir) / "staging"
        staging.mkdir()
        return patch.multiple(
            subdere_extractor,
            STAGING_DIR=str(staging),
            METADATA_PATH=str(staging / "comunas.metadata.json"),
        )

    def test_normalize_dpa_uses_embedded_rows_when_remote_sources_fail(self):
        sample = {
            **subdere_extractor.DPA_FALLBACK_DATA[0],
            "codigo_region": "13",
            "codigo_provincia": "131",
            "codigo_comuna": "13120",
            "nombre_comuna": "Ñuñoa",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                self._temporary_outputs(tmpdir),
                patch.object(subdere_extractor, "DPA_FALLBACK_DATA", [sample]),
                patch.object(
                    subdere_extractor, "fetch_bcn_comunas", side_effect=OSError("offline")
                ),
                patch.object(subdere_extractor, "download_subdere_file", return_value=None),
            ):
                output_path = subdere_extractor.normalize_dpa()

            frame = pl.read_csv(
                output_path,
                schema_overrides={
                    "codigo_region": pl.String,
                    "codigo_provincia": pl.String,
                    "codigo_comuna": pl.String,
                },
            )
            metadata = json.loads((Path(tmpdir) / "staging/comunas.metadata.json").read_text())

        self.assertEqual(metadata["source_mode"], "fallback")
        self.assertEqual(metadata["source_detail"], "embedded_sample")
        self.assertIn("fallback_due_to_missing_remote_file", metadata["notes"])
        self.assertIn("nunoa", frame["nombre_comuna_clean"].to_list())

    def test_empty_successful_bcn_response_is_not_marked_live(self):
        sample = subdere_extractor.DPA_FALLBACK_DATA[:1]
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir) / "raw"
            raw_dir.mkdir()
            with (
                self._temporary_outputs(tmpdir),
                patch.object(subdere_extractor, "RAW_DIR", str(raw_dir)),
                patch.object(subdere_extractor, "DPA_FALLBACK_DATA", sample),
                patch.object(
                    subdere_extractor,
                    "_stealth_get",
                    return_value=mock_response({"features": []}),
                ),
                patch.object(subdere_extractor, "download_subdere_file", return_value=None),
            ):
                output_path = subdere_extractor.normalize_dpa()

            metadata = json.loads((Path(tmpdir) / "staging/comunas.metadata.json").read_text())
            raw_snapshots = list(raw_dir.glob("bcn_comunas_*.json"))
            frame = pl.read_csv(
                output_path,
                schema_overrides={
                    "codigo_region": pl.String,
                    "codigo_provincia": pl.String,
                    "codigo_comuna": pl.String,
                },
            )

        self.assertEqual(metadata["source_mode"], "fallback")
        self.assertEqual(metadata["source_detail"], "embedded_sample")
        self.assertTrue(
            any(
                note == "bcn_fetch_error: BCN ArcGIS did not return features"
                for note in metadata["notes"]
            )
        )
        self.assertEqual(frame.height, 1)
        self.assertEqual(len(raw_snapshots), 1)

    def test_normalize_dpa_records_live_cleanup_counts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                self._temporary_outputs(tmpdir),
                patch.object(
                    subdere_extractor,
                    "fetch_bcn_comunas",
                    return_value=(pl.DataFrame(subdere_extractor.DPA_FALLBACK_DATA[:2]), 1, 2, 3),
                ),
            ):
                output_path = subdere_extractor.normalize_dpa()
                self.assertTrue(Path(output_path).is_file())
            metadata = json.loads((Path(tmpdir) / "staging/comunas.metadata.json").read_text())

        self.assertEqual(metadata["source_mode"], "live")
        self.assertEqual(metadata["source_detail"], "bcn_arcgis")
        self.assertEqual(
            metadata["notes"],
            [
                "bcn_skipped_null_code_records: 1",
                "bcn_deduped_codigo_comuna_records: 2",
                "bcn_supplemented_missing_comunas: 3",
            ],
        )

    def test_normalize_dpa_parses_downloaded_subdere_table_and_pads_codes(self):
        import types

        source = pl.DataFrame(
            {
                "Código Región": ["1"],
                "Nombre Región": ["Tarapacá"],
                "Código Provincia": ["11"],
                "Nombre Provincia": ["Iquique"],
                "Código Comuna": ["1101"],
                "Nombre Comuna": ["Iquique"],
            }
        )
        pandas = types.ModuleType("pandas")
        pandas.read_excel = MagicMock(return_value=object())
        with tempfile.TemporaryDirectory() as tmpdir:
            downloaded = Path(tmpdir) / "cut_2018.xls"
            downloaded.write_bytes(b"fixture")
            with (
                self._temporary_outputs(tmpdir),
                patch.object(
                    subdere_extractor, "fetch_bcn_comunas", side_effect=OSError("offline")
                ),
                patch.object(
                    subdere_extractor, "download_subdere_file", return_value=str(downloaded)
                ),
                patch.object(subdere_extractor.pl, "from_pandas", return_value=source),
                patch.dict(sys.modules, {"pandas": pandas}),
            ):
                output_path = subdere_extractor.normalize_dpa()
            frame = pl.read_csv(
                output_path,
                schema_overrides={
                    "codigo_region": pl.String,
                    "codigo_provincia": pl.String,
                    "codigo_comuna": pl.String,
                },
            )
            metadata = json.loads((Path(tmpdir) / "staging/comunas.metadata.json").read_text())

        self.assertEqual(frame["codigo_region"].to_list(), ["01"])
        self.assertEqual(frame["codigo_provincia"].to_list(), ["011"])
        self.assertEqual(frame["codigo_comuna"].to_list(), ["01101"])
        self.assertEqual(metadata["source_mode"], "live")
        self.assertEqual(metadata["source_detail"], "subdere_xls")
        pandas.read_excel.assert_called_once_with(str(downloaded), dtype=str)

    def test_download_subdere_file_writes_success_and_degrades_on_http_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            response = MagicMock(status_code=200, content=b"xls-fixture")
            with (
                patch.object(subdere_extractor, "RAW_DIR", tmpdir),
                patch.object(subdere_extractor, "_stealth_get", return_value=response) as get,
            ):
                success_path = subdere_extractor.download_subdere_file()
            self.assertEqual(Path(success_path).read_bytes(), b"xls-fixture")
            get.assert_called_once_with(subdere_extractor.SUBDERE_DPA_URL, timeout=10)

            with (
                patch.object(subdere_extractor, "RAW_DIR", tmpdir),
                patch.object(
                    subdere_extractor, "_stealth_get", return_value=mock_response({}, 503)
                ),
            ):
                self.assertIsNone(subdere_extractor.download_subdere_file())


class AutoridadesLocalesFetchCoverageTests(unittest.TestCase):
    """Prueba la integración oficial/Wikipedia con respuestas pequeñas y offline."""

    def test_fetch_alcalde_titles_filters_index_and_unrelated_links(self):
        response = mock_response(
            {
                "parse": {
                    "links": [
                        {"title": "Anexo:Alcaldes de Ñuñoa"},
                        {"title": autoridades_locales_extractor.ALCALDES_INDICE_TITULO},
                        {"title": "Alcaldes de Chile"},
                    ]
                }
            }
        )
        with patch.object(
            autoridades_locales_extractor, "fetch_with_retry", return_value=response
        ) as fetch:
            titles = autoridades_locales_extractor.fetch_alcalde_titles()

        self.assertEqual(titles, ["Anexo:Alcaldes de Ñuñoa"])
        self.assertEqual(fetch.call_args.args[0], autoridades_locales_extractor.MEDIAWIKI_API)
        self.assertEqual(fetch.call_args.kwargs["timeout"], 30)

    def test_fetch_alcaldes_wikitext_batches_and_skips_missing_pages(self):
        titles = [f"Anexo:Alcaldes de Comuna {index}" for index in range(51)]
        responses = [
            mock_response(
                {
                    "query": {
                        "pages": [
                            {
                                "title": titles[0],
                                "revisions": [{"slots": {"main": {"content": "wiki first"}}}],
                            },
                            {"title": titles[1], "missing": True},
                            {"title": titles[2], "revisions": []},
                        ]
                    }
                }
            ),
            mock_response(
                {
                    "query": {
                        "pages": [
                            {
                                "title": titles[50],
                                "revisions": [{"slots": {"main": {"content": "wiki last"}}}],
                            }
                        ]
                    }
                }
            ),
        ]
        with patch.object(
            autoridades_locales_extractor, "fetch_with_retry", side_effect=responses
        ) as fetch:
            content = autoridades_locales_extractor.fetch_alcaldes_wikitext(titles)

        self.assertEqual(content, {titles[0]: "wiki first", titles[50]: "wiki last"})
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fetch.call_args_list[0].kwargs["params"]["titles"].count("|"), 49)
        self.assertEqual(fetch.call_args_list[1].kwargs["params"]["titles"], titles[50])

    def test_fetch_alcaldes_keeps_bcn_names_and_uses_wikipedia_when_bcn_is_blank(self):
        titles = ["Anexo:Alcaldes de Ñuñoa", "Anexo:Alcaldes de Iquique"]
        wikitext = dict.fromkeys(titles, "fixture")
        bcn_rows = [
            {"comuna": "Ñuñoa", "nombre": None},
            {"comuna": "Iquique", "nombre": "Autoridad oficial"},
        ]
        with (
            patch.object(
                autoridades_locales_extractor,
                "_load_comunas_lookup",
                return_value={"nunoa": ("13120", "13"), "iquique": ("01101", "01")},
            ),
            patch.object(
                autoridades_locales_extractor, "fetch_alcaldes_bcn", return_value=bcn_rows
            ),
            patch.object(
                autoridades_locales_extractor, "fetch_alcalde_titles", return_value=titles
            ),
            patch.object(
                autoridades_locales_extractor, "fetch_alcaldes_wikitext", return_value=wikitext
            ),
            patch.object(
                autoridades_locales_extractor,
                "_extract_alcalde_actual",
                side_effect=[("Wikipedia Ñuñoa", "2024-12-06"), ("Wikipedia Iquique", None)],
            ),
        ):
            rows = autoridades_locales_extractor.fetch_alcaldes()

        self.assertEqual(
            rows,
            [
                {"comuna": "Ñuñoa", "nombre": "Wikipedia Ñuñoa", "periodo_inicio": "2024-12-06"},
                {"comuna": "Iquique", "nombre": "Autoridad oficial", "periodo_inicio": None},
            ],
        )

    def test_fetch_alcaldes_degrades_to_wikipedia_after_complete_bcn_failure(self):
        title = "Anexo:Alcaldes de Concepción (Chile)"
        with (
            patch.object(
                autoridades_locales_extractor,
                "_load_comunas_lookup",
                return_value={"concepcion": ("08101", "08")},
            ),
            patch.object(
                autoridades_locales_extractor,
                "fetch_alcaldes_bcn",
                side_effect=RuntimeError("BCN unavailable"),
            ),
            patch.object(
                autoridades_locales_extractor, "fetch_alcalde_titles", return_value=[title]
            ),
            patch.object(
                autoridades_locales_extractor,
                "fetch_alcaldes_wikitext",
                return_value={title: "wikitext"},
            ),
            patch.object(
                autoridades_locales_extractor,
                "_extract_alcalde_actual",
                return_value=("Wikipedia titular", "2024-12-06"),
            ),
        ):
            rows = autoridades_locales_extractor.fetch_alcaldes()

        self.assertEqual(
            rows,
            [
                {
                    "comuna": "Concepción",
                    "nombre": "Wikipedia titular",
                    "periodo_inicio": "2024-12-06",
                }
            ],
        )

    def test_fetch_gobernadores_parses_links_and_skips_rows_without_region(self):
        import types

        class Node:
            def __init__(self, *, text="", title=None, children=None):
                self.text = text
                self.attrib = {"title": title} if title else {}
                self.children = children or {}

            def css(self, selector):
                return self.children.get(selector, [])

        links = [
            Node(title="Gobernador regional de Valparaíso", text="Valparaíso"),
            Node(title="Persona", text="Gobernador titular"),
            Node(title="Partido Socialista", text="PS"),
            Node(title="Coalición", text="Coalición C"),
        ]
        valid_row = Node(children={"td": [Node()], "a": links})
        no_region_row = Node(children={"td": [Node()], "a": [Node(title="Persona", text="Nombre")]})
        header_row = Node(children={"td": [], "a": []})
        table = Node(children={"tr": [header_row, valid_row, no_region_row]})
        page = Node(children={"table.wikitable": [table]})
        fetchers = types.ModuleType("scrapling.fetchers")
        fetchers.Fetcher = types.SimpleNamespace(get=MagicMock(return_value=page))
        package = types.ModuleType("scrapling")
        package.__path__ = []
        with patch.dict(sys.modules, {"scrapling": package, "scrapling.fetchers": fetchers}):
            rows = autoridades_locales_extractor.fetch_gobernadores()

        self.assertEqual(
            rows,
            [
                {
                    "region": "Valparaíso",
                    "nombre": "Gobernador titular",
                    "partido": "Partido Socialista",
                    "pacto": "Coalición C",
                }
            ],
        )

    def test_fetch_gobernadores_degrades_on_fetch_failure_or_missing_table(self):
        import types

        fetchers = types.ModuleType("scrapling.fetchers")
        fetchers.Fetcher = types.SimpleNamespace(get=MagicMock(side_effect=OSError("offline")))
        package = types.ModuleType("scrapling")
        package.__path__ = []
        with patch.dict(sys.modules, {"scrapling": package, "scrapling.fetchers": fetchers}):
            self.assertEqual(autoridades_locales_extractor.fetch_gobernadores(), [])

        empty_page = MagicMock()
        empty_page.css.return_value = []
        fetchers.Fetcher.get = MagicMock(return_value=empty_page)
        with patch.dict(sys.modules, {"scrapling": package, "scrapling.fetchers": fetchers}):
            self.assertEqual(autoridades_locales_extractor.fetch_gobernadores(), [])

    def test_normalize_rejects_wrong_source_shapes(self):
        extractor = autoridades_locales_extractor.AutoridadesLocalesExtractor()
        with self.assertRaisesRegex(TypeError, "gobernadores debe ser list"):
            extractor.normalize({"gobernadores": ""})
        with self.assertRaisesRegex(TypeError, "alcaldes debe ser list"):
            extractor.normalize({"gobernadores": [], "alcaldes": ""})
        with self.assertRaisesRegex(TypeError, "comunas_lookup debe ser dict"):
            extractor.normalize({"gobernadores": [], "alcaldes": [], "comunas_lookup": []})

    def test_process_writes_metadata_and_warns_when_mayor_coverage_is_low(self):
        raw_data = {
            "gobernadores": [],
            "alcaldes": [{"comuna": "Ñuñoa", "nombre": None, "periodo_inicio": None}],
            "comunas_lookup": {"nunoa": ("13120", "13")},
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            staging = Path(tmpdir) / "staging"
            staging.mkdir()
            csv_path = staging / "autoridades_locales.csv"
            metadata_path = staging / "autoridades_locales.metadata.json"
            output = io.StringIO()
            with (
                patch.object(autoridades_locales_extractor, "STAGING_DIR", str(staging)),
                patch.object(autoridades_locales_extractor, "STAGING_CSV_PATH", str(csv_path)),
                patch.object(autoridades_locales_extractor, "METADATA_PATH", str(metadata_path)),
                patch.object(autoridades_locales_extractor, "MIN_ALCALDES_CON_TITULAR", 1),
                patch.object(
                    autoridades_locales_extractor.AutoridadesLocalesExtractor,
                    "fetch",
                    return_value=raw_data,
                ),
                contextlib.redirect_stdout(output),
            ):
                result = autoridades_locales_extractor.process_autoridades_locales()

            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            frame = pl.read_csv(csv_path)

        self.assertEqual(result, str(csv_path))
        self.assertEqual(metadata["record_count"], 1)
        self.assertEqual(metadata["source_mode"], "live")
        self.assertEqual(frame["estado_mandato"].to_list(), ["sin_identificar"])
        self.assertIn("0/1 comunas con alcalde identificado", output.getvalue())

    def test_process_aborts_when_governor_count_violates_contract(self):
        raw_data = {
            "gobernadores": [
                {"region": "Valparaíso", "nombre": "Persona", "partido": "P", "pacto": "C"}
            ],
            "alcaldes": [],
            "comunas_lookup": {},
        }
        with (
            patch.object(
                autoridades_locales_extractor.AutoridadesLocalesExtractor,
                "fetch",
                return_value=raw_data,
            ),
            self.assertRaisesRegex(SystemExit, "Gobernadores esperados"),
        ):
            autoridades_locales_extractor.process_autoridades_locales()
