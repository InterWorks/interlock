"""The deploy script renders the app files and builds the right SQL for the package."""

import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load():
    """Imports the hyphenated deploy script as a module."""
    spec = importlib.util.spec_from_file_location(
        "deploy_app_package", ROOT / "deploy-app-package.py")
    assert spec is not None and spec.loader is not None, "deploy-app-package.py not importable"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy = _load()


class _Cursor:
    """Records executed SQL; SHOW IMAGE REPOSITORIES returns one repository row."""

    def __init__(self, repo_name="interlock_dev_images"):
        self.sql = []
        url = "acct.registry/interlock_dev_img/images/repo"
        self._rows = [(None, repo_name, None, None, None, url)]

    def execute(self, statement):
        self.sql.append(statement)

    def __iter__(self):
        return iter(self._rows)


class _Conn:
    def __init__(self):
        self.cur = _Cursor()

    def cursor(self):
        return self.cur


def test_image_path_is_lower_case_and_rooted():
    repo = "interlock_dev_images"
    assert deploy.image_path("INTERLOCK_DEV_IMG", "IMAGES", repo, repo, "latest") == (
        "/interlock_dev_img/images/interlock_dev_images/interlock_dev_images:latest"
    )


def test_dev_and_prod_get_different_image_paths():
    dev = deploy.SPCSDeployer(None, "dev").manifest_image_path
    prod = deploy.SPCSDeployer(None, "prod").manifest_image_path
    assert dev != prod
    assert dev.startswith("/interlock_dev_img/")
    assert prod.startswith("/interlock_img/")


def test_rendered_files_have_the_image_path_and_stay_valid_yaml(tmp_path):
    path = "/interlock_dev_img/images/repo/repo:latest"
    rendered = deploy.render_app_files(ROOT, tmp_path, path)

    by_name = {file.name: (file, folder) for file, folder in rendered}
    assert set(by_name) == {"manifest.yml", "README.md", "setup_script.sql", "service_spec.yml"}
    assert by_name["service_spec.yml"][1] == "service"
    for name in ("manifest.yml", "service_spec.yml"):
        text = by_name[name][0].read_text(encoding="utf-8")
        assert deploy.IMAGE_PATH_PLACEHOLDER not in text
        assert path in text
        yaml.safe_load(text)  # still parses once rendered


def test_manifest_matches_what_the_setup_script_creates():
    manifest = yaml.safe_load((ROOT / "app" / "manifest.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/db/schema/repo/image:latest"))
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")

    assert manifest["artifacts"]["setup_script"] == "setup_script.sql"
    endpoint = manifest["artifacts"]["default_web_endpoint"]
    assert endpoint["service"] in setup  # interlock_core.interlock_service
    spec = yaml.safe_load((ROOT / "service_spec.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/db/schema/repo/image:latest"))
    assert endpoint["endpoint"] in [e["name"] for e in spec["spec"]["endpoints"]]
    assert "service/service_spec.yml" in setup
    privileges = [next(iter(p)) for p in manifest["privileges"]]
    assert privileges == ["CREATE COMPUTE POOL", "BIND SERVICE ENDPOINT"]


def test_missing_source_file_stops_the_upload(tmp_path):
    with pytest.raises(FileNotFoundError):
        deploy.render_app_files(tmp_path, tmp_path / "out", "/x")


def test_template_without_placeholder_is_rejected(tmp_path):
    for source, _ in deploy.APP_FILES:
        target = tmp_path / source
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("no placeholder here", encoding="utf-8")
    with pytest.raises(RuntimeError, match="placeholder"):
        deploy.render_app_files(tmp_path, tmp_path / "out", "/x")


def test_package_setup_creates_a_real_application_package():
    conn = _Conn()
    deployer = deploy.SPCSDeployer(None, "dev")

    deployer.setup_image_repository(conn)
    deployer.setup_application_package(conn)

    sql = "\n".join(conn.cur.sql)
    assert "CREATE APPLICATION PACKAGE IF NOT EXISTS INTERLOCK_DEV_PKG" in sql
    assert "CREATE STAGE IF NOT EXISTS INTERLOCK_DEV_PKG.INTERLOCK_APP_SRC.STAGE" in sql
    assert (
        "CREATE IMAGE REPOSITORY IF NOT EXISTS "
        "INTERLOCK_DEV_IMG.IMAGES.interlock_dev_images"
    ) in sql
    assert "GRANT READ ON IMAGE REPOSITORY INTERLOCK_DEV_IMG.IMAGES.interlock_dev_images" in sql
    assert "SHARE IN APPLICATION PACKAGE INTERLOCK_DEV_PKG" in sql
    assert "CREATE DATABASE IF NOT EXISTS INTERLOCK_DEV_PKG" not in sql


def test_application_is_installed_from_the_stage():
    conn = _Conn()
    deploy.SPCSDeployer(None, "dev").install_application(conn)

    drop, create, grant = conn.cur.sql
    assert drop == "DROP APPLICATION IF EXISTS INTERLOCK_DEV CASCADE;"
    assert create == (
        "CREATE APPLICATION INTERLOCK_DEV FROM APPLICATION PACKAGE INTERLOCK_DEV_PKG "
        "USING '@INTERLOCK_DEV_PKG.INTERLOCK_APP_SRC.STAGE';"
    )
    assert "INTERLOCK_APP_PUBLIC" in grant


def test_upload_puts_each_file_in_the_right_stage_folder():
    conn = _Conn()
    deploy.SPCSDeployer(None, "prod").upload_app_files(conn)

    puts = conn.cur.sql
    assert len(puts) == 4
    assert all(s.startswith("PUT 'file://") and "OVERWRITE=TRUE" in s for s in puts)
    assert any("@INTERLOCK_PKG.INTERLOCK_APP_SRC.STAGE/service/ " in s for s in puts)
    assert any("@INTERLOCK_PKG.INTERLOCK_APP_SRC.STAGE/ " in s for s in puts)
