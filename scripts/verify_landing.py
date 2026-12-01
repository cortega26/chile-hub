import contextlib
import json
import re
import socket
import threading
import tomllib
from datetime import UTC, datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parents[1]
BUNDLE_PATH = ROOT_DIR / "data" / "normalized" / "hub_bundle.json"
# El ZIP publicable no se versiona (Plan 130): la landing lo descarga desde el
# asset del último GitHub Release. Mantener en sync con RELEASE_DOWNLOAD_BASE de app.js.
RELEASE_DOWNLOAD_BASE = "https://github.com/cortega26/chile-hub/releases/latest/download"
# Mirrors the confirmed host-wide Content-Security-Policy that Cloudflare serves for
# tooltician.com. Owner-confirmed 2026-09-13: includes the GA4 inline-bootstrap hash and the
# region1.google-analytics.com GA4 regional hit endpoint required by the site, plus
# chile-hub's DuckDB-Wasm origins. Since 2026-09-20 the /chile-hub/ path
# has its own Cloudflare rule that adds Cloudflare Web Analytics
# (static.cloudflareinsights.com, cloudflareinsights.com); the other paths (e.g. /polla/)
# keep the base policy. ADR-020 (2026-09-21) retiró el GoatCounter no autorizado:
# ningún origen de terceros de analítica debe volver a este espejo.
# Plan 114 (2026-09-29): las tipografías se auto-hospedan en vendor/fonts/;
# style-src y font-src ya no permiten orígenes de fuentes de terceros.
# Keep in sync with platform/tooltician-site/docs/cloudflare-security-headers.md.
PRODUCTION_CSP = (
    "default-src 'self'; base-uri 'self'; form-action 'self' https://formspree.io; "
    "frame-ancestors 'none'; object-src 'none'; "
    "script-src 'self' 'wasm-unsafe-eval' "
    "'sha256-TmHOajS6t5/QY5KaUTImfqGzR2lm8kRkwsvdwdyyJ2k=' "
    "'sha256-Jg+1a9BpA31iySvZGcqQpUpwXgkkS/6nQZErUKX8Es=' "
    "'sha256-AgdfQ26gNc5sf5Njp+l68xeI3QwSHUs5YBMqXmFAwUo=' "
    "'sha256-R+ThK1ExJbsszqXj3FZbVZ15e9+xFQeukNF1TYuHXp8=' "
    "'sha256-4IyZhVv+RWju+1/qJEKCsZqtEjlfkQeg7lwN85qT6Y8=' "
    "https://www.googletagmanager.com https://www.google-analytics.com "
    "https://static.cloudflareinsights.com; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; font-src 'self'; "
    "connect-src 'self' blob: https://formspree.io "
    "https://extensions.duckdb.org https://www.google-analytics.com "
    "https://region1.google-analytics.com https://www.googletagmanager.com "
    "https://cloudflareinsights.com; "
    "manifest-src 'self'; media-src 'self'; worker-src 'self' blob:; upgrade-insecure-requests"
)


def load_project_metadata():
    with open(ROOT_DIR / "pyproject.toml", "rb") as f:
        pyproject_data = tomllib.load(f)
    public_site_url = (
        pyproject_data.get("tool", {})
        .get("chile_hub", {})
        .get("public_site_url", "https://tooltician.com/chile-hub/")
    )
    return pyproject_data.get("project", {}), public_site_url.rstrip("/") + "/"


class LandingRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", PRODUCTION_CSP)
        super().end_headers()


def fail(message):
    print(f"ERROR: {message}")
    raise SystemExit(1)


def parse_iso_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def compute_runtime_freshness(dataset):
    refreshed_at = parse_iso_datetime(dataset.get("refreshed_at_utc"))
    max_age_hours = dataset.get("freshness", {}).get("max_age_hours")
    if refreshed_at is None or not isinstance(max_age_hours, (int, float)):
        return {"status": "unknown", "age_hours": None, "max_age_hours": max_age_hours}
    age_hours = max((datetime.now(UTC) - refreshed_at).total_seconds() / 3600, 0)
    return {
        "status": "fresh" if age_hours <= max_age_hours else "stale",
        "age_hours": round(age_hours, 2),
        "max_age_hours": max_age_hours,
    }


def status_rank(status):
    return {"ok": 0, "warn": 1, "error": 2}.get(status, 1)


def compute_runtime_overall_status(build_status, runtime_freshness):
    statuses = [entry["status"] for entry in runtime_freshness.values()]
    runtime_freshness_status = (
        "warn" if any(status in {"stale", "unknown"} for status in statuses) else "ok"
    )
    return (
        runtime_freshness_status
        if status_rank(runtime_freshness_status) > status_rank(build_status)
        else build_status
    )


def verify_local_site_asset(url_value, public_site_url, label):
    if not url_value:
        fail(f"Missing {label}")
    parsed_public = urlparse(public_site_url)
    parsed_url = urlparse(url_value)
    if parsed_url.scheme not in {"http", "https"}:
        fail(f"{label} must be an absolute URL: {url_value}")
    if parsed_url.netloc != parsed_public.netloc:
        return
    public_path = parsed_public.path.rstrip("/") + "/"
    if not parsed_url.path.startswith(public_path):
        fail(f"{label} is outside public site path: {url_value}")
    relative_path = parsed_url.path.removeprefix(public_path)
    root_path = ROOT_DIR.resolve()
    asset_path = (root_path / relative_path).resolve()
    try:
        asset_path.relative_to(root_path)
    except ValueError:
        fail(f"{label} is outside local root: {relative_path}")
    if not asset_path.is_file():
        fail(f"{label} points to missing local asset: {relative_path}")


def get_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def local_server():
    def handler(*args, **kwargs):
        return LandingRequestHandler(*args, directory=str(ROOT_DIR), **kwargs)

    port = get_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


INLINE_HANDLER_RE = re.compile(
    r"""\son(?:click|dblclick|change|input|submit|load|error|focus|blur|key\w+|mouse\w+)\s*=\s*["']"""
)


def verify_no_inline_handlers():
    """La CSP de producción bloquea `onclick=` y similares: no deben volver."""
    for name in ("index.html", "app.js"):
        text = (ROOT_DIR / name).read_text(encoding="utf-8")
        match = INLINE_HANDLER_RE.search(text)
        if match:
            fail(
                f"{name} contiene un handler inline ({match.group(0).strip()}), bloqueado por "
                "la CSP de producción. Usa data-* + listener delegado (ver initAnalyticsClicks)."
            )


def verify_landing():  # noqa: C901  # plan 136
    verify_no_inline_handlers()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        fail(
            "Playwright no está disponible en el entorno actual. "
            "Instala dependencias con `make bootstrap` o `uv sync --extra dev`."
        )

    bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
    health = bundle.get("health", {})
    datasets = bundle.get("datasets", [])
    datasets_by_name = {dataset.get("dataset"): dataset for dataset in datasets}
    top_issue = health.get("top_issue") or bundle.get("top_issue") or {}
    top_issue_dataset = top_issue.get("dataset")
    top_issue_source_detail = top_issue.get("source_detail") or datasets_by_name.get(
        top_issue_dataset, {}
    ).get("source_detail")
    runtime_freshness = {
        dataset["dataset"]: compute_runtime_freshness(dataset) for dataset in datasets
    }

    unknown_freshness_count = sum(
        1 for freshness in runtime_freshness.values() if freshness["status"] == "unknown"
    )
    degraded_count = health.get("degraded_count", 0)
    partial_coverage_count = health.get("partial_coverage_count", 0)
    drifted_count = health.get("drifted_count", 0)
    review_terms_count = health.get("review_terms_count", 0)
    top_issue_warning_count = datasets_by_name.get(top_issue_dataset, {}).get("warning_count", 0)
    top_issue_reason = top_issue.get("diagnostic_summary")
    top_issue_action = top_issue.get("recommended_action")
    build_overall_status = bundle.get("overall_status", "unknown")
    current_overall_status = compute_runtime_overall_status(build_overall_status, runtime_freshness)
    zip_package = next(
        (package for package in bundle.get("packages", []) if package.get("package_type") == "zip"),
        None,
    )
    default_zip_path = "data/normalized/chile-hub-publishable-bundle.zip"
    zip_path = (zip_package or {}).get("path") or default_zip_path
    checksum_path = (zip_package or {}).get("checksum_path") or f"{default_zip_path}.sha256"
    verification_command = (zip_package or {}).get("verification_command") or (
        f"shasum -a 256 -c {checksum_path}"
    )
    expected_zip_href = f"{RELEASE_DOWNLOAD_BASE}/{zip_path.rsplit('/', 1)[-1]}"
    expected_verification_command = "\n".join(
        [
            f"curl -L -o {zip_path} {expected_zip_href}",
            f"curl -L -o {checksum_path} {RELEASE_DOWNLOAD_BASE}/{checksum_path.rsplit('/', 1)[-1]}",
            verification_command,
        ]
    )

    with local_server() as url, sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1600})
        browser_errors = []
        page.on(
            "console",
            lambda message: (
                browser_errors.append(message.text) if message.type == "error" else None
            ),
        )
        page.on("pageerror", lambda error: browser_errors.append(str(error)))
        font_requests = []
        page.on(
            "request",
            lambda request: (
                font_requests.append(request.url) if request.resource_type == "font" else None
            ),
        )
        page.goto(url, wait_until="networkidle")

        if browser_errors:
            fail(f"Browser errors while rendering landing: {browser_errors}")

        # Plan 114: las tipografías se sirven desde vendor/fonts (mismo origen)
        # y las tres familias deben cargar. Ninguna petición de fuente puede
        # salir del sitio (el CSP solo permite font-src 'self').
        external_font_requests = [
            request_url for request_url in font_requests if not request_url.startswith(url)
        ]
        if external_font_requests:
            fail(f"La landing solicita tipografías fuera del origen: {external_font_requests}")
        font_state = page.evaluate(
            """async () => {
                await document.fonts.ready;
                const loaded = (family) =>
                    Array.from(document.fonts).some(
                        (face) =>
                            face.family.replace(/['"]/g, "") === family &&
                            face.status === "loaded"
                    );
                return {
                    sansLoaded: loaded("Inter"),
                    serifLoaded: loaded("Source Serif 4"),
                    monoLoaded: loaded("JetBrains Mono"),
                    serifComputed: getComputedStyle(
                        document.querySelector(".intro h2")
                    ).fontFamily,
                    monoComputed: getComputedStyle(
                        document.querySelector(".intro .intro-eyebrow")
                    ).fontFamily,
                };
            }"""
        )
        if not (
            font_state["sansLoaded"] and font_state["serifLoaded"] and font_state["monoLoaded"]
        ):
            fail(f"Las tipografías auto-hospedadas no cargaron: {font_state}")
        if "Source Serif 4" not in font_state["serifComputed"]:
            fail(f"El titular .intro h2 no usa Source Serif 4: {font_state['serifComputed']}")
        if "JetBrains Mono" not in font_state["monoComputed"]:
            fail(
                "El eyebrow .intro .intro-eyebrow no usa JetBrains Mono: "
                f"{font_state['monoComputed']}"
            )

        # Analítica: la landing no carga ningún contador de terceros
        # (ADR-020: se retiró el GoatCounter no autorizado el 2026-09-21).
        # Solo Cloudflare Web Analytics (beacon del edge, sin script local).
        if page.evaluate(
            "Boolean(document.querySelector('script[data-goatcounter]'))"
            " || Boolean(document.querySelector('script[src*=\"zgo.at\"]'))"
        ):
            fail(
                "La landing carga un contador de terceros; solo se permite el beacon de Cloudflare"
            )

        # Version and public URL verification.
        # The versioned app.js URL is generated from pyproject.toml on every
        # package release. hub_bundle.json is a data artifact that can validly
        # lag behind, so it must not control the package version in the navbar.
        project_metadata, public_site_url = load_project_metadata()
        public_data_base = public_site_url + "data/normalized"
        bundle_version = bundle.get("version")
        if not bundle_version:
            fail("hub_bundle.json is missing version field")
        project_version = project_metadata.get("version")
        if bundle_version != project_version:
            # Misma tolerancia direccional que verify_pipeline (write-races):
            # entre release y publish, la data de main puede ser una versión
            # anterior — el smoke de PR no debe fallar. Version
            # futura o no parseable sigue siendo error duro.
            def _vt(version: str) -> tuple:
                try:
                    return tuple(int(part) for part in version.split("."))
                except ValueError:
                    return ()

            if not _vt(bundle_version) or _vt(bundle_version) > _vt(project_version):
                fail(
                    f"hub_bundle.json version is stale: expected {project_version}, "
                    f"got {bundle_version}"
                )
            print(
                "WARNING [verify_landing]: hub_bundle.json version "
                f"{bundle_version} es anterior a la del codigo ({project_version}); "
                "la data se regenerara en el proximo publish diario."
            )
        expected_version = project_version
        navbar_badge = page.locator(".badge-alpha")
        if navbar_badge.count() != 1:
            fail("Expected exactly one .badge-alpha version badge in the navbar")
        # Espera a que app.js haya poblado el badge desde el cache-buster de
        # release, independiente de la cadencia del bundle de datos.
        try:
            page.wait_for_function(
                "document.querySelector('.badge-alpha')?.textContent?.startsWith('v')",
                timeout=5000,
            )
        except Exception:
            fail("Version badge was not populated by app.js within 5 seconds")
        navbar_badge_text = navbar_badge.inner_text()
        if navbar_badge_text != f"v{expected_version}":
            fail(
                f"Version badge mismatch: expected 'v{expected_version}', got '{navbar_badge_text}'"
            )

        # SEO Verification
        canonical = page.locator("link[rel='canonical']").get_attribute("href")
        if canonical != public_site_url:
            fail(f"Unexpected canonical link: {canonical}")

        description = page.locator("meta[name='description']").get_attribute("content")
        if not description or "chile-hub" not in description:
            fail(f"Unexpected or missing description: {description}")

        robots = page.locator("meta[name='robots']").get_attribute("content")
        if robots != "index, follow":
            fail(f"Unexpected robots meta: {robots}")

        og_title = page.locator("meta[property='og:title']").get_attribute("content")
        if og_title != "chile-hub — Capas de Datos de Chile":
            fail(f"Unexpected og:title: {og_title}")

        og_image = page.locator("meta[property='og:image']").get_attribute("content")
        verify_local_site_asset(og_image, public_site_url, "og:image")

        twitter_card = page.locator("meta[name='twitter:card']").get_attribute("content")
        if twitter_card != "summary_large_image":
            fail(f"Unexpected twitter:card: {twitter_card}")

        twitter_image = page.locator("meta[name='twitter:image']").get_attribute("content")
        verify_local_site_asset(twitter_image, public_site_url, "twitter:image")

        json_ld_count = page.locator("script[type='application/ld+json']").count()
        if json_ld_count < 2:
            fail(f"Expected at least 2 JSON-LD script tags, found {json_ld_count}")

        # Accessibility (a11y) Verification
        skip_link = page.locator("a.skip-link")
        if skip_link.count() != 1:
            fail("Expected exactly one skip link element")
        if skip_link.get_attribute("href") != "#main-content":
            fail(f"Unexpected skip link href: {skip_link.get_attribute('href')}")

        main_content = page.locator("main#main-content")
        if main_content.count() != 1:
            fail("Expected exactly one main element with id='main-content'")

        catalog_label = page.locator("#catalog-search-input").get_attribute("aria-label")
        if catalog_label != "Filtrar catálogo de capas":
            fail(f"Unexpected or missing aria-label for #catalog-search-input: {catalog_label}")

        search_label = page.locator("#search-input").get_attribute("aria-label")
        if search_label != "Buscar comuna, provincia o región":
            fail(f"Unexpected or missing aria-label for #search-input: {search_label}")

        region_label = page.locator("#region-filter").get_attribute("aria-label")
        if region_label != "Filtrar comunas por región":
            fail(f"Unexpected or missing aria-label for #region-filter: {region_label}")

        # Navegación móvil declarada: toggle con ARIA y panel colapsable por CSS
        nav_toggle = page.locator("#nav-toggle")
        if nav_toggle.count() != 1:
            fail("Expected exactly one #nav-toggle button")
        if nav_toggle.get_attribute("aria-controls") != "site-nav":
            fail("Unexpected nav-toggle aria-controls")
        if nav_toggle.get_attribute("aria-expanded") != "false":
            fail("Expected nav-toggle to start collapsed")
        if nav_toggle.is_visible():
            fail("Expected #nav-toggle to be hidden on desktop viewport")

        # Nombres legibles: la tarjeta muestra el nombre curado, no la clave canónica
        display_name = page.locator(
            "#dataset-establecimientos_educacionales .dataset-name"
        ).inner_text()
        if display_name != "Establecimientos Educacionales":
            fail(f"Unexpected dataset display name: {display_name}")

        # Enlaces a las páginas por comuna (SEO programático)
        comuna_links = page.locator("#comunas-table .comuna-link")
        if comuna_links.count() == 0:
            fail("Expected comuna links in the explorer table")
        first_comuna_href = comuna_links.first.get_attribute("href")
        if not first_comuna_href or not first_comuna_href.startswith("comunas/"):
            fail(f"Unexpected comuna link href: {first_comuna_href}")

        # Sin emojis en la landing (consistencia con el README)
        health_summary_text = page.locator("#health-summary").inner_text()
        for emoji in ("✅", "⚠️", "❌"):
            if emoji in health_summary_text:
                fail(f"Unexpected emoji {emoji!r} in #health-summary")

        # Estado de publicación vivo: la fuente es source_registry.json,
        # NO el bundle (que puede estar desfasado tras una falla de CI).
        source_registry = json.loads(
            (ROOT_DIR / "data" / "source_registry.json").read_text(encoding="utf-8")
        )
        stable_sources = [
            source
            for source in source_registry
            if source["publication_track"] == "stable_publishable"
        ]
        active_candidates = [
            source
            for source in source_registry
            if source["publication_track"] == "candidate"
            and source["maturity_status"] != "deprecated"
        ]
        deprecated_candidates = [
            source
            for source in source_registry
            if source["publication_track"] == "candidate"
            and source["maturity_status"] == "deprecated"
        ]
        # inner_text conserva saltos de línea del layout; compara palabras, no wrapping.
        hero_status = " ".join(
            page.locator(".hero-signals .hero-signal").first.inner_text().split()
        )
        if (
            f"{len(stable_sources)} capas publicadas" not in hero_status
            or f"{len(active_candidates)} candidatas activas" not in hero_status
        ):
            fail(f"Hero no coincide con source_registry.json: {hero_status}")
        # Ninguna serie individual ocupa una tarjeta promocional en portada.
        if page.locator("#investigacion, .research-feature").count() != 0:
            fail("Hay un panel de investigación individual en la portada")
        if page.locator('a[href="reference/"]').count() == 0:
            fail("Falta la navegación hacia las fichas en la documentación")

        # La nueva entrada orientada a tareas lleva a herramientas reales.
        paths = page.locator(".use-paths .use-path")
        expected_paths = [
            ("#catalogo", "Buscar un dataset"),
            ("#mapa", "Explorar el territorio"),
            ("#explorador", "Ejecutar una consulta"),
        ]
        if paths.count() != len(expected_paths):
            fail(f"Expected three task paths, got {paths.count()}")
        for index, (href, heading) in enumerate(expected_paths):
            path = paths.nth(index)
            if path.get_attribute("href") != href or heading not in path.inner_text():
                fail(f"Incorrect task path {index}: {path.inner_text()}")
            if page.locator(href).count() != 1:
                fail(f"Task path points to a missing or duplicate section: {href}")

        main_order = page.locator("main > *").evaluate_all(
            "(nodes) => nodes.map(node => node.id).filter(Boolean)"
        )
        expected_order = ["catalogo", "mapa", "comunas", "uso", "explorador"]
        if any(value not in main_order for value in expected_order):
            fail(f"Missing principal section in landing journey: {main_order}")
        if [main_order.index(value) for value in expected_order] != sorted(
            main_order.index(value) for value in expected_order
        ):
            fail(f"Principal sections are out of discovery order: {main_order}")

        hero_copy_button = page.locator("#play-py .quickstart-copy")
        if hero_copy_button.count() != 1:
            fail("Missing copy action for the first hero example")
        hero_copy_button.click()
        page.wait_for_timeout(150)
        if hero_copy_button.inner_text() != "Copiado":
            fail("Hero example copy action did not acknowledge copying")

        # Las pestañas de código deben cambiar el panel visible y soportar teclado.
        hero_tabs = page.locator(".console-tabs [role='tab']")
        if hero_tabs.count() != 3:
            fail("Expected three accessible code example tabs")
        hero_tabs.nth(1).click()
        if (
            hero_tabs.nth(1).get_attribute("aria-selected") != "true"
            or not page.locator("#play-sql").is_visible()
            or page.locator("#play-py").is_visible()
        ):
            fail("DuckDB tab did not activate its code panel")
        hero_tabs.nth(1).press("ArrowRight")
        if (
            hero_tabs.nth(2).get_attribute("aria-selected") != "true"
            or not page.locator("#play-bash").is_visible()
        ):
            fail("Hero code tabs did not respond to ArrowRight")
        hero_tabs.nth(2).press("Home")
        if (
            hero_tabs.first.get_attribute("aria-selected") != "true"
            or not page.locator("#play-py").is_visible()
        ):
            fail("Hero code tabs did not respond to Home")

        # Geometría declarada como candidata, no como disponible
        geometry_card = page.locator(".capability-card", has_text="Geometría comunal")
        if geometry_card.count() != 1:
            fail("Expected exactly one geometry capability card")
        geometry_text = geometry_card.inner_text()
        if "candidato" not in geometry_text.lower() or "bundle público" not in geometry_text:
            fail(f"Geometry capability must disclose candidate lane: {geometry_text}")

        # Validate catalog search filtering logic (CSS specificity and visibility)
        page.fill("#catalog-search-input", "censo")
        page.wait_for_timeout(200)

        censo_card = page.locator("#dataset-censo_comunal")
        if not censo_card.is_visible():
            fail("Expected #dataset-censo_comunal to be visible when searching 'censo'")

        empresas_card = page.locator("#dataset-empresas")
        if empresas_card.is_visible():
            fail("Expected #dataset-empresas to be hidden when searching 'censo'")

        page.fill("#catalog-search-input", "")
        page.wait_for_timeout(200)

        # Candidate lane: mostrar solo candidatas ACTIVAS del registro actual.
        # El snapshot hub_bundle puede contener candidatas deprecadas viejas.
        expected_candidate_count = len(active_candidates)
        candidate_section = page.locator("#cat-candidate")
        if expected_candidate_count > 0:
            if not candidate_section.is_visible():
                fail(
                    "Expected #cat-candidate section to be visible with candidate datasets in the bundle"
                )
            candidate_cards = page.locator(".candidate-card")
            if candidate_cards.count() != expected_candidate_count:
                fail(
                    f"Expected {expected_candidate_count} candidate cards, got {candidate_cards.count()}"
                )
            for index in range(candidate_cards.count()):
                card = candidate_cards.nth(index)
                badge = card.locator(".dataset-badge.candidate")
                if badge.count() != 1 or badge.inner_text().strip().lower() != "candidate":
                    fail(f"Expected candidate badge on candidate card {index}")
                next_action = card.locator(".candidate-next-action").inner_text()
                if not next_action.strip():
                    fail(f"Expected non-empty next_action on candidate card {index}")
            candidate_summary = page.locator("#cat-candidate .candidate-summary-note").inner_text()
            if f"{len(deprecated_candidates)} deprecadas" not in candidate_summary:
                fail(f"El catálogo no distingue capas deprecadas: {candidate_summary}")
            for source in deprecated_candidates:
                if page.locator(f"#candidate-{source['dataset']}").count() != 0:
                    fail(f"Se muestra una capa deprecada como activa: {source['dataset']}")
            for source in active_candidates:
                if page.locator(f"#candidate-{source['dataset']}").count() != 1:
                    fail(f"Falta candidata activa en el catálogo: {source['dataset']}")
            first_candidate_name = active_candidates[0]["dataset"]
            page.fill("#catalog-search-input", first_candidate_name)
            page.wait_for_timeout(200)
            if not page.locator(f"#candidate-{first_candidate_name}").is_visible():
                fail(f"Expected candidate card to be found by search: {first_candidate_name}")
            stable_count_text = page.locator("#catalog-count").inner_text()
            if stable_count_text != "0 capas":
                fail(
                    f"Expected candidate search to keep stable count at 0, got '{stable_count_text}'"
                )
            page.fill("#catalog-search-input", "")
            page.wait_for_timeout(200)
            stable_count_text = page.locator("#catalog-count").inner_text()
            expected_stable = str(len(bundle.get("datasets", [])))
            if stable_count_text.split(" ")[0] != expected_stable:
                fail(f"Expected stable catalog count {expected_stable}, got '{stable_count_text}'")

        repo_href = page.get_by_role("link", name="GitHub Repo").get_attribute("href")
        if repo_href != "https://github.com/cortega26/chile-hub":
            fail(f"Unexpected repo href: {repo_href}")

        docs_nav_href = page.locator(".site-nav a", has_text="Documentación").get_attribute("href")
        if docs_nav_href != "reference/":
            fail(f"Unexpected docs nav href: {docs_nav_href}")

        docs_cta_href = page.get_by_role("link", name="Ver documentación").get_attribute("href")
        if docs_cta_href != "reference/":
            fail(f"Unexpected docs CTA href: {docs_cta_href}")

        support_nav_href = page.get_by_role("link", name="Apoyar").get_attribute("href")
        if support_nav_href != "#apoyar":
            fail(f"Unexpected support nav href: {support_nav_href}")

        support_actions = page.locator("#support-actions a")
        support_labels = support_actions.all_inner_texts()
        if support_labels != ["GitHub Sponsors", "Buy Me a Coffee"]:
            fail(f"Unexpected support actions: {support_labels}")
        support_hrefs = [
            support_actions.nth(index).get_attribute("href")
            for index in range(support_actions.count())
        ]
        if support_hrefs != [
            "https://github.com/sponsors/cortega26",
            "https://www.buymeacoffee.com/cortega26",
        ]:
            fail(f"Unexpected support hrefs: {support_hrefs}")

        page.locator(".technical-details").click()
        status_actions = page.locator("#status-actions .dataset-action").all_inner_texts()
        expected_status_actions = [
            "Status",
            "Status JSON",
            "Health JSON",
            "Health MD",
            "Bundle JSON",
            "Reuse JSON",
            "Reuse MD",
            "Provenance JSON",
            "Provenance MD",
            "Drift JSON",
            "Drift MD",
            "Overview JSON",
            "Overview MD",
            "Catalog JSON",
            "Catalog MD",
            "Manifest",
            "Ver top issue",
        ]
        if status_actions != expected_status_actions:
            fail(f"Unexpected status actions: {status_actions}")
        top_issue_href = page.get_by_role("link", name="Ver top issue").get_attribute("href")
        if top_issue_href != f"#dataset-{top_issue_dataset}":
            fail(f"Unexpected top issue href: {top_issue_href}")

        status_subtitle = page.locator("#status-subtitle").inner_text()
        expected_substring = f"{len(datasets)} capas disponibles. Último build:"
        if expected_substring not in status_subtitle:
            fail(f"Unexpected status subtitle: {status_subtitle}")
        status_meta_locator = page.locator("#status-meta")
        if status_meta_locator.count() != 1:
            fail("Expected exactly one #status-meta element")
        status_meta = status_meta_locator.inner_text()
        if top_issue_dataset:
            parts = [f"{top_issue_dataset}: {top_issue_reason}"]
            if top_issue_action:
                parts.append(top_issue_action)
            if top_issue_source_detail and top_issue_source_detail != "unknown":
                parts.append(f"Fuente: {top_issue_source_detail}")
            expected_status_meta = " · ".join(parts)
        else:
            expected_status_meta = ""
        if status_meta != expected_status_meta:
            fail(f"Unexpected status meta: {status_meta}")

        status_pills = page.locator("#status-pills .status-pill").all_inner_texts()
        if f"Estado build: {build_overall_status}" not in status_pills:
            fail(f"Build status pill not found: {status_pills}")
        if f"Estado actual: {current_overall_status}" not in status_pills:
            fail(f"Current status pill not found: {status_pills}")
        if f"Top issue: {top_issue_dataset}" not in status_pills:
            fail(f"Top issue pill not found: {status_pills}")
        if f"Review terms: {review_terms_count}" not in status_pills:
            fail(f"Review terms pill not found: {status_pills}")
        if f"Degraded: {degraded_count}" not in status_pills:
            fail(f"Degraded pill not found: {status_pills}")
        if f"Drifted: {drifted_count}" not in status_pills:
            fail(f"Drifted pill not found: {status_pills}")
        if f"Freshness unknown: {unknown_freshness_count}" not in status_pills:
            fail(f"Freshness unknown pill not found: {status_pills}")
        if f"Partial coverage: {partial_coverage_count}" not in status_pills:
            fail(f"Partial coverage pill not found: {status_pills}")

        package_actions = [
            action.strip()
            for action in page.locator("#package-actions .dataset-action").all_inner_texts()
        ]
        if (
            len(package_actions) != 4
            or not package_actions[0].startswith("Bundle ZIP · ")
            or package_actions[1:] != ["SHA256", "Bundle JSON", "Manifest"]
        ):
            fail(f"Unexpected package actions: {package_actions}")

        zip_action_href = page.locator("#package-actions .dataset-action").first.get_attribute(
            "href"
        )
        if zip_action_href != expected_zip_href:
            fail(f"Unexpected Bundle ZIP href: {zip_action_href}")

        package_meta = page.locator("#package-meta").inner_text()
        if "Tamaño:" not in package_meta or "último GitHub Release" not in package_meta:
            fail(f"Unexpected package meta: {package_meta}")

        page.locator(".package-verify summary").click()
        package_verify_title = page.locator(".package-verify-title").inner_text()
        if package_verify_title != "Verificar integridad":
            fail(f"Unexpected package verify title: {package_verify_title}")

        package_verify_command = page.locator("#package-verify-code").inner_text()
        if package_verify_command != expected_verification_command:
            fail(f"Unexpected package verify command: {package_verify_command}")

        package_copy = page.locator("#package-verify-copy")
        package_copy.click()
        page.wait_for_timeout(150)
        if package_copy.inner_text() != "Copiado":
            fail(f"Package verify copy button did not change label: {package_copy.inner_text()}")

        quickstart_titles = page.locator(".quickstart-title").all_inner_texts()
        if quickstart_titles != [
            "Python + Polars",
            "DuckDB directo",
            "JSON + curl",
        ]:
            fail(f"Unexpected quickstart titles: {quickstart_titles}")

        quickstart_code = page.locator("#quickstart-python").inner_text()
        if f"{public_data_base}/comunas.parquet" not in quickstart_code:
            fail(f"Public data URL missing from quickstart: {quickstart_code}")

        target_card = page.locator(f"#dataset-{top_issue_dataset}")

        # Open the Drawer by clicking "Ver Ficha"
        target_card.locator(".btn-details").click()
        drawer = page.locator("#dataset-drawer")
        drawer.wait_for(state="visible")
        drawer.locator(".dataset-artifact-meta").first.wait_for(state="visible")

        # Check if JSON exists by looking at whether the JSON download is present or if preview tab is available
        _preview_tab = drawer.locator("#drawer-tab-preview")
        _has_json = drawer.locator(".dataset-artifact-meta", has_text="tipo: json").count() > 0

        if _has_json:
            _preview_tab.click()
            preview_rows = drawer.locator(".dataset-preview-table tbody tr")
            preview_rows.first.wait_for()
            preview_row_count = preview_rows.count()
            if preview_row_count > 10:
                fail(f"Unexpected preview row count: {preview_row_count}")
            if drawer.locator(".dataset-preview-table th").count() == 0:
                fail("Dataset preview did not render column headers")

            # Switch back to Ficha Técnica
            drawer.locator("#drawer-tab-ficha").click()

        artifact_meta = drawer.locator(".dataset-artifact-meta").all_inner_texts()
        if len(artifact_meta) < 1 or not any(
            "tipo: parquet · sha256: " in line for line in artifact_meta
        ):
            fail(f"Unexpected artifact metadata: {artifact_meta}")
        if _has_json and (
            len(artifact_meta) < 2
            or not any("tipo: json · sha256: " in line for line in artifact_meta)
        ):
            fail(f"Missing JSON artifact metadata: {artifact_meta}")

        first_card_facts = drawer.locator(".dataset-fact").all_inner_texts()
        first_card_facts_text = "\n".join(first_card_facts).upper()
        if (
            "CONFIANZA\n" not in first_card_facts_text
            and "CONFIENZA\n" not in first_card_facts_text
        ):
            fail(f"Confianza fact not found in drawer: {first_card_facts}")
        if "COVERAGE\n" not in first_card_facts_text:
            fail(f"Coverage fact not found in drawer: {first_card_facts}")
        if "DRIFT\n" not in first_card_facts_text:
            fail(f"Drift fact not found in drawer: {first_card_facts}")
        if "REUSO\n" not in first_card_facts_text:
            fail(f"Reuse fact not found in drawer: {first_card_facts}")
        if "DEGRADACIÓN\n" not in first_card_facts_text:
            fail(f"Degradation fact not found in drawer: {first_card_facts}")

        first_card_meta = drawer.locator(".dataset-meta-line").first.inner_text()
        if "Requiere atribución: sí" not in first_card_meta:
            fail(f"Reuse attribution metadata not found in drawer: {first_card_meta}")
        provenance_meta = drawer.locator(".dataset-meta-line").nth(1).inner_text()
        if (
            "Procedencia técnica:" not in provenance_meta
            or top_issue_source_detail not in provenance_meta
            or f"Warnings: {top_issue_warning_count}" not in provenance_meta
        ):
            fail(f"Technical provenance metadata not found in drawer: {provenance_meta}")
        freshness_meta = drawer.locator(".dataset-meta-line").nth(2).inner_text()
        if "Freshness build:" not in freshness_meta or "Freshness actual:" not in freshness_meta:
            fail(f"Runtime freshness metadata not found in drawer: {freshness_meta}")

        # Switch to Recetas Tab
        drawer.locator("#drawer-tab-receta").click()

        example_title = drawer.locator(".dataset-example-title").inner_text()
        if example_title.upper() != "RECETA DE USO":
            fail(f"Unexpected dataset example title: {example_title}")

        initial_line = drawer.locator(".dataset-example-code").inner_text().splitlines()[0]
        if initial_line != "import polars as pl":
            fail(f"Unexpected initial example line: {initial_line}")

        if public_site_url not in drawer.locator(".dataset-example-code").inner_text():
            fail("Dataset recipe does not use a public URL")

        drawer.locator(".dataset-example-tab", has_text="duckdb").click()
        page.wait_for_timeout(100)
        after_tab_line = drawer.locator(".dataset-example-code").inner_text().splitlines()[0]
        if after_tab_line != "SELECT *":
            fail(f"Unexpected duckdb example line: {after_tab_line}")

        # Solo hace clic en curl si el dataset tiene salida JSON
        curl_tab = drawer.locator(".dataset-example-tab", has_text="curl")
        if curl_tab.count() > 0:
            curl_tab.click()
            page.wait_for_timeout(100)
        copy_button = drawer.locator(".dataset-example-copy")
        copy_button.click()
        page.wait_for_timeout(150)
        if copy_button.inner_text() != "Copiado":
            fail(f"Dataset example copy button did not change label: {copy_button.inner_text()}")
        copied_class = copy_button.evaluate("el => el.classList.contains('copied')")
        if not copied_class:
            fail("Dataset example copy button did not activate copied class")

        monedario_bridges = page.locator(".monedario-bridge")
        if monedario_bridges.count() != 1:
            fail(f"Expected one Monedario bridge, found {monedario_bridges.count()}")

        # Close drawer first
        drawer.locator("#drawer-close").click(force=True)
        drawer.wait_for(state="hidden")

        monedario_bridge = page.locator("#dataset-indicadores .monedario-bridge")
        if monedario_bridge.count() != 1:
            fail("Monedario bridge must belong to the indicadores card")
        monedario_copy = monedario_bridge.text_content() or ""
        if "Chile Hub publica los datos; Monedario explica" not in monedario_copy:
            fail(f"Unexpected Monedario bridge copy: {monedario_copy}")
        monedario_href = monedario_bridge.locator("a").get_attribute("href")
        if monedario_href != "https://monedario.cl/guias/uf-costo-de-vida/":
            fail(f"Unexpected Monedario href: {monedario_href}")

        request_dataset_href = page.get_by_role("link", name="Solicitar un dataset").get_attribute(
            "href"
        )
        if "github.com/cortega26/chile-hub/issues/new" not in request_dataset_href:
            fail(f"Unexpected dataset request href: {request_dataset_href}")
        share_project_href = page.get_by_role("link", name="Compartir un proyecto").get_attribute(
            "href"
        )
        if "github.com/cortega26/chile-hub/issues/new" not in share_project_href:
            fail(f"Unexpected project sharing href: {share_project_href}")

        page.get_by_role("link", name="Ver top issue").click()
        page.wait_for_timeout(100)
        hash_value = page.evaluate("() => window.location.hash")
        if hash_value != f"#dataset-{top_issue_dataset}":
            fail(f"Unexpected hash after top issue click: {hash_value}")
        drawer.wait_for(state="visible")
        top_issue_meta = drawer.locator(".dataset-meta-line").all_inner_texts()
        if not any(f"Warnings: {top_issue_warning_count}" in line for line in top_issue_meta):
            fail(f"Warning count not found in top issue card metadata: {top_issue_meta}")
        if not any("Acción recomendada:" in line for line in top_issue_meta):
            fail(f"Recommended action not found in top issue card metadata: {top_issue_meta}")

        # Explorador SQL: verificar presencia (no ejecutar — evita descargar WASM en CI)
        if page.locator("#sql-run-btn").count() != 1:
            fail("Falta el botón del explorador SQL (#sql-run-btn)")
        if page.locator("#sql-input").count() != 1:
            fail("Falta el textarea del explorador SQL (#sql-input)")
        sql_input_box = page.locator("#sql-input").bounding_box()
        if not sql_input_box or sql_input_box["width"] < 500:
            fail(f"El editor SQL debe ocupar el ancho en desktop: {sql_input_box}")

        # SQL Explorer 2.0: ejemplos precargados, export CSV y pista de teclado.
        example_select = page.locator("#sql-example")
        if example_select.count() != 1:
            fail("Falta el selector de ejemplos SQL (#sql-example)")
        if example_select.locator("option").count() < 6:
            fail("El selector de ejemplos SQL debe ofrecer al menos 6 consultas")
        page.select_option("#sql-example", "censo")
        page.wait_for_timeout(100)
        if "poblacion_censada" not in page.locator("#sql-input").input_value():
            fail("El ejemplo de SQL no se cargó en el editor")
        sql_export = page.locator("#sql-export")
        if sql_export.count() != 1 or not sql_export.is_disabled():
            fail("El botón de exportar CSV debe existir y partir deshabilitado")
        if "Ctrl" not in page.locator(".sql-hint").inner_text():
            fail("Falta la pista de teclado (Ctrl + Enter) del explorador SQL")

        # Plan 128: además de la presencia de la UI, ejecuta una consulta real
        # contra un Parquet publicado. Cubre de punta a punta el bundle
        # DuckDB-Wasm vendorizado (loader ESM, worker MVP, wasm y registro de
        # archivos). El drawer de la ficha sigue abierto: su overlay intercepta
        # el clic, ciérralo primero vía hash (mismo mecanismo que la app).
        if drawer.locator("#drawer-close").is_visible():
            page.evaluate("() => { window.location.hash = ''; }")
            drawer.wait_for(state="hidden")
        page.fill(
            "#sql-input",
            "SELECT count(*) AS n FROM read_parquet('data/normalized/comunas.parquet');",
        )
        page.click("#sql-run-btn")
        try:
            page.wait_for_function(
                """() => {
                    const el = document.querySelector('#sql-status');
                    if (!el) return false;
                    const text = el.textContent || '';
                    return text.includes('filas') || text.startsWith('Error');
                }""",
                timeout=120000,
            )
        except Exception:
            fail("El explorador SQL no terminó la consulta dentro de 120 s")
        sql_status = page.locator("#sql-status").inner_text()
        if "filas" not in sql_status:
            fail(f"La consulta de smoke del explorador SQL falló: {sql_status}")
        sql_count = page.locator("#sql-result tbody td").first.inner_text().strip()
        if sql_count != "346":
            fail(f"COUNT(*) inesperado del explorador SQL: {sql_count} (esperado 346)")

        # Mapa territorial: Leaflet + GeoJSON simplificado + panel de lectura.
        # El mapa se inicializa en diferido cuando entra al viewport.
        # El flujo anterior deja el drawer abierto: ciérralo vía hash (mismo
        # mecanismo de la app) antes de interactuar con el mapa.
        if drawer.locator("#drawer-close").is_visible():
            page.evaluate("() => { window.location.hash = ''; }")
            drawer.wait_for(state="hidden")
        page.locator("#mapa").scroll_into_view_if_needed()
        try:
            page.wait_for_selector("#map-comunal path.leaflet-interactive", timeout=15000)
        except Exception:
            fail("El mapa territorial no renderizó comunas (Leaflet o GeoJSON ausentes)")
        map_paths = page.locator("#map-comunal path.leaflet-interactive").count()
        if map_paths < 300:
            fail(f"Se esperaban >=300 comunas en el mapa, hay {map_paths}")
        map_options = page.locator("#map-metric option").count()
        if map_options < 6:
            fail(f"Se esperaban >=6 métricas en el mapa, hay {map_options}")
        if page.locator("#map-ranking li").count() != 5:
            fail("El ranking del mapa debe mostrar 5 comunas")
        if page.locator("#map-legend .map-legend-item").count() < 5:
            fail("La leyenda del mapa debe tener al menos 5 tramos")
        legend_before = page.locator("#map-legend").inner_text()
        page.select_option("#map-metric", "pobreza_ingresos")
        page.wait_for_timeout(300)
        if page.locator("#map-legend").inner_text() == legend_before:
            fail("La leyenda no se recalculó al cambiar de métrica")
        page.locator('[data-map-view="centro"]').click()
        page.wait_for_timeout(300)
        if page.locator('[data-map-view="centro"].is-active').count() != 1:
            fail("La vista rápida 'Centro' no quedó activa")
        if browser_errors:
            fail(f"Errores de navegador al renderizar el mapa: {browser_errors}")

        # Móvil: el toggle reemplaza las 3 líneas de enlaces del nav
        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.goto(url, wait_until="networkidle")
        # Los ejemplos de código no pueden ensanchar el documento móvil.
        mobile_width = mobile.evaluate(
            "() => [document.documentElement.clientWidth, document.documentElement.scrollWidth]"
        )
        if mobile_width[1] > mobile_width[0] + 1:
            fail(f"Horizontal overflow on mobile: viewport/document widths {mobile_width}")
        mobile_toggle = mobile.locator("#nav-toggle")
        mobile_nav = mobile.locator("#site-nav")
        if not mobile_toggle.is_visible():
            fail("Expected #nav-toggle to be visible on mobile viewport")
        if mobile_nav.is_visible():
            fail("Expected nav panel collapsed on mobile viewport")
        mobile_toggle.click()
        mobile_nav.wait_for(state="visible")
        if mobile_toggle.get_attribute("aria-expanded") != "true":
            fail("Expected nav-toggle aria-expanded=true after click")
        mobile_nav.locator("a", has_text="Catálogo").click()
        mobile_nav.wait_for(state="hidden")

        # Capturas de QA tras verificar las interacciones. El CSS reveal se
        # muestra como lo vería un usuario que recorriera todas las secciones.
        # No se suben al sitio publicado: solo al artefacto de CI.
        qa_dir = Path("/tmp/chile-hub-visual-qa")
        qa_dir.mkdir(parents=True, exist_ok=True)
        page.evaluate(
            "() => document.querySelectorAll('.reveal').forEach(el => el.classList.add('is-visible'))"
        )
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")
        page.screenshot(path=str(qa_dir / "desktop.png"), full_page=True)
        mobile.locator("#mapa").scroll_into_view_if_needed()
        mobile.wait_for_selector("#map-comunal path.leaflet-interactive", timeout=15000)
        mobile.evaluate(
            "() => document.querySelectorAll('.reveal').forEach(el => el.classList.add('is-visible'))"
        )
        mobile.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")
        mobile.screenshot(path=str(qa_dir / "mobile.png"), full_page=True)
        mobile.close()

        browser.close()

    print(
        "Landing verification passed: status, package surface, freshness, coverage, drift, reuse metadata, "
        "public quickstart, previews, feedback actions, artifact metadata, dataset examples and copy interactions, "
        "SQL explorer presence."
    )


if __name__ == "__main__":
    verify_landing()
