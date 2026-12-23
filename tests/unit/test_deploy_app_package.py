"""The deploy script renders the app files and builds the right SQL for the package."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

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

    # Column order as SHOW IMAGE REPOSITORIES returns it; Snowflake upper-cases the name.
    description = [
        ("created_on",), ("name",), ("database_name",), ("schema_name",),
        ("repository_url",), ("owner",), ("owner_role_type",), ("comment",),
    ]

    def __init__(self, repo_name="INTERLOCK_DEV_IMAGES"):
        """Starts with no recorded SQL and one repository row."""
        self.sql = []
        url = "acct.registry.snowflakecomputing.com/interlock_dev_img/images/interlock_dev_images"
        self._rows = [(None, repo_name, "INTERLOCK_DEV_IMG", "IMAGES", url, "ROLE", "ROLE", "")]

    def execute(self, statement):
        """Records the statement instead of running it."""
        self.sql.append(statement)

    def __iter__(self):
        """Iterates the canned SHOW IMAGE REPOSITORIES rows."""
        return iter(self._rows)


def _make_conn(cursor=None):
    """Builds a fake connection whose cursor records the SQL it is given."""
    cur = cursor or _Cursor()
    return SimpleNamespace(cur=cur, cursor=lambda: cur)


def test_image_path_is_lower_case_and_rooted():
    """The image path is lower case and starts with the image database."""
    repo = "interlock_dev_images"
    assert deploy.image_path("INTERLOCK_DEV_IMG", "IMAGES", repo, repo, "latest") == (
        "/interlock_dev_img/images/interlock_dev_images/interlock_dev_images:latest"
    )


def test_dev_and_prod_get_different_image_paths():
    """Dev and prod point at different image databases."""
    dev = deploy.SPCSDeployer(None, "dev").manifest_image_path
    prod = deploy.SPCSDeployer(None, "prod").manifest_image_path
    assert dev != prod
    assert dev.startswith("/interlock_dev_img/")
    assert prod.startswith("/interlock_img/")


def test_rendered_files_have_the_image_path_and_stay_valid_yaml(tmp_path):
    """Rendering fills in the image path and leaves valid YAML."""
    path = "/interlock_dev_img/images/repo/repo:latest"
    rendered = deploy.render_app_files(ROOT, tmp_path, path)

    by_name = {file.name: (file, folder) for file, folder in rendered}
    assert set(by_name) == {"manifest.yml", "README.md", "setup_script.sql", "service_spec.yml"}
    assert by_name["service_spec.yml"][1] == "service"
    for name in ("manifest.yml", "service_spec.yml"):
        text = by_name[name][0].read_text(encoding="utf-8")
        assert deploy.IMAGE_PATH_PLACEHOLDER not in text
        assert path in text
        # Snowflake fills {{ control_db }} at service creation, so do the same here.
        yaml.safe_load(text.replace("{{ control_db }}", '"MY_APP"'))


def test_manifest_matches_what_the_setup_script_creates():
    """The manifest names a service, endpoint and spec path that really exist."""
    manifest = yaml.safe_load((ROOT / "app" / "manifest.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/db/schema/repo/image:latest"))
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")

    assert manifest["artifacts"]["setup_script"] == "setup_script.sql"
    endpoint = manifest["artifacts"]["default_web_endpoint"]
    assert endpoint["service"] in setup  # interlock_core.interlock_service
    spec = yaml.safe_load((ROOT / "service_spec.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/db/schema/repo/image:latest").replace(
        "{{ control_db }}", '"MY_APP"'))
    assert endpoint["endpoint"] in [e["name"] for e in spec["spec"]["endpoints"]]
    assert "service/service_spec.yml" in setup
    privileges = [next(iter(p)) for p in manifest["privileges"]]
    assert privileges == ["CREATE COMPUTE POOL", "CREATE WAREHOUSE", "BIND SERVICE ENDPOINT"]


def test_missing_source_file_stops_the_upload(tmp_path):
    """A missing app file raises instead of uploading a half-built package."""
    with pytest.raises(FileNotFoundError):
        deploy.render_app_files(tmp_path, tmp_path / "out", "/x")


def test_template_without_placeholder_is_rejected(tmp_path):
    """A template with no image placeholder is rejected."""
    for source, _ in deploy.APP_FILES:
        target = tmp_path / source
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("no placeholder here", encoding="utf-8")
    with pytest.raises(RuntimeError, match="placeholder"):
        deploy.render_app_files(tmp_path, tmp_path / "out", "/x")


def test_package_setup_creates_a_real_application_package():
    """Setup creates an application package and stage, not a plain database."""
    conn = _make_conn()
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
    assert "SHARE IN APPLICATION PACKAGE" not in sql  # Snowflake rejects granting outside objects
    assert "CREATE DATABASE IF NOT EXISTS INTERLOCK_DEV_PKG" not in sql


def test_application_is_installed_from_the_stage():
    """The app is dropped, recreated from the staged files and granted its role."""
    conn = _make_conn()
    deploy.SPCSDeployer(None, "dev").install_application(conn)

    # Three install statements, then the best-effort grant of the privileges not auto-granted.
    assert len(conn.cur.sql) == 3 + len(deploy.APP_PRIVILEGE_GRANTS)
    drop, create, grant = conn.cur.sql[0], conn.cur.sql[1], conn.cur.sql[2]
    assert drop == "DROP APPLICATION IF EXISTS INTERLOCK_DEV CASCADE;"
    assert create == (
        "CREATE APPLICATION INTERLOCK_DEV FROM APPLICATION PACKAGE INTERLOCK_DEV_PKG "
        "USING '@INTERLOCK_DEV_PKG.INTERLOCK_APP_SRC.STAGE';"
    )
    assert "INTERLOCK_APP_PUBLIC" in grant


def test_upload_puts_each_file_in_the_right_stage_folder():
    """Each rendered file is PUT to the stage root or the service folder."""
    conn = _make_conn()
    deploy.SPCSDeployer(None, "prod").upload_app_files(conn)

    puts = conn.cur.sql
    assert len(puts) == 4
    assert all(s.startswith("PUT 'file://") and "OVERWRITE=TRUE" in s for s in puts)
    assert any("@INTERLOCK_PKG.INTERLOCK_APP_SRC.STAGE/service/ " in s for s in puts)
    assert any("@INTERLOCK_PKG.INTERLOCK_APP_SRC.STAGE/ " in s for s in puts)


def test_registry_url_is_read_by_column_name_and_case_insensitively():
    """The repository URL comes from the repository_url column, whatever the name's case."""
    conn = _make_conn()

    url = deploy.SPCSDeployer(None, "dev").setup_image_repository(conn)

    assert url == (
        "acct.registry.snowflakecomputing.com/interlock_dev_img/images/interlock_dev_images"
    )


def test_missing_repository_is_reported_with_its_name():
    """A repository that is not listed raises an error naming it."""
    conn = _make_conn(_Cursor(repo_name="SOMETHING_ELSE"))

    with pytest.raises(RuntimeError, match="interlock_dev_images not found"):
        deploy.SPCSDeployer(None, "dev").setup_image_repository(conn)


def test_registry_host_comes_from_the_repository_url():
    """The login host is the org-account host Snowflake returned, not the account locator."""
    url = "yalsgen-gp80424.registry.snowflakecomputing.com/interlock_dev_img/images/repo"
    assert deploy.registry_host_from_url(url) == "yalsgen-gp80424.registry.snowflakecomputing.com"
    with pytest.raises(RuntimeError):
        deploy.registry_host_from_url("")


def test_registry_login_passes_the_password_on_stdin_without_a_shell(monkeypatch):
    """A password full of shell characters is sent verbatim and never put on a command line."""
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(deploy.subprocess, "run", fake_run)
    password = 'p"a$s`s!w\\ord'

    assert deploy.SPCSRegistryAuthenticator("reg.example.com", "ci_user", password).login()

    command, kwargs = calls[0]
    assert command == ["docker", "login", "reg.example.com", "-u", "ci_user", "--password-stdin"]
    assert kwargs["input"] == password
    assert not kwargs.get("shell")
    assert password not in " ".join(command)


def test_app_role_can_use_the_schema_that_holds_the_procedures():
    """Granting USAGE on a procedure is not enough: the app role also needs the schema."""
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")
    assert "GRANT USAGE ON SCHEMA interlock_core TO APPLICATION ROLE interlock_app_public" in setup


def test_manifest_v2_starts_the_service_from_the_setup_script():
    """Version 2 has no grant_callback, so the setup script must create and call start_app."""
    manifest = yaml.safe_load((ROOT / "app" / "manifest.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/db/schema/repo/image:latest"))
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")

    assert manifest["manifest_version"] == 2
    assert "configuration" not in manifest  # grant_callback is not invoked under version 2
    assert "CREATE OR REPLACE PROCEDURE app_public.start_app()" in setup
    assert "CREATE OR ALTER VERSIONED SCHEMA app_public" in setup
    assert "GRANT USAGE ON PROCEDURE app_public.start_app()" in setup
    assert "\nCALL app_public.start_app();" in setup
    # It must start the very service the manifest's web endpoint points at.
    service = manifest["artifacts"]["default_web_endpoint"]["service"]
    assert f"CREATE SERVICE IF NOT EXISTS {service}" in setup
    # Starting is reported, never allowed to fail the install.
    assert "EXCEPTION" in setup and "SQLERRM" in setup


def test_service_spec_points_control_tables_at_the_app_database():
    """The container must use the app's own database, which the setup script fills in."""
    spec_text = (ROOT / "service_spec.yml").read_text(encoding="utf-8")
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")

    assert "INTERLOCK_CONTROL_DATABASE" in spec_text
    assert "INTERLOCK_CONTROL_SCHEMA: INTERLOCK_CORE" in spec_text
    assert "SPECIFICATION_TEMPLATE_FILE" in setup
    assert "control_db =>" in setup
    assert "SPECIFICATION_FILE =" not in setup


def test_native_app_provisioning_never_creates_the_control_database():
    """Inside a Native App the database is the app, so CREATE DATABASE must be skipped."""
    # pylint: disable=import-outside-toplevel
    from src.infrastructure.initialization import AutoInitializer

    def statements(is_native_app):
        client = cast(Any, SimpleNamespace(is_native_app=is_native_app))
        return [sql for sql, _ in AutoInitializer(client).build_statements()]

    assert not any("CREATE DATABASE" in sql for sql in statements(True))
    assert any("CREATE SCHEMA" in sql for sql in statements(True))
    assert any("CREATE DATABASE" in sql for sql in statements(False))


def test_service_gets_a_query_warehouse_the_app_creates():
    """The container has no warehouse by default, so the app must create and assign one."""
    setup = (ROOT / "setup_script.sql").read_text(encoding="utf-8")

    assert "CREATE WAREHOUSE IF NOT EXISTS" in setup
    assert setup.count("QUERY_WAREHOUSE = IDENTIFIER") == 1


def _deployer():
    """A deployer for the dev app that never touches Snowflake."""
    deployer = deploy.SPCSDeployer.__new__(deploy.SPCSDeployer)
    deployer.app_name = "INTERLOCK_DEV"
    return deployer


def test_deploy_grants_the_snowflake_role_the_manifest_requests():
    """Version 2 auto-grants the manifest privileges; the SNOWFLAKE database role is separate."""
    statements: list[str] = []
    cur = SimpleNamespace(execute=statements.append)

    _deployer().grant_account_privileges(cur)

    assert statements == [
        "GRANT DATABASE ROLE SNOWFLAKE.SECURITY_VIEWER TO APPLICATION INTERLOCK_DEV;"]
    manifest = yaml.safe_load((ROOT / "app" / "manifest.yml").read_text(encoding="utf-8").replace(
        deploy.IMAGE_PATH_PLACEHOLDER, "/x"))
    requested = {f"SNOWFLAKE.{next(iter(r))}" for r in manifest["snowflake_database"]["roles"]}
    # The deploy grants exactly the SNOWFLAKE roles the manifest asks for, and nothing else.
    assert {name for name, _ in deploy.APP_PRIVILEGE_GRANTS} == requested


def test_a_failed_grant_only_warns():
    """Missing grant rights must not fail the deploy."""
    def execute(_sql):
        raise deploy.snowflake.connector.errors.ProgrammingError("not allowed")

    _deployer().grant_account_privileges(SimpleNamespace(execute=execute))
