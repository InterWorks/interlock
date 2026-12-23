"""
InterLock SPCS Deployment Engine

Deploys InterLock as a Snowflake Native App using SPCS (Snowflake Pure Cloud Services)
with Docker container images.

Usage:
    python deploy-app-package.py --connection developer-testing --environment dev

Profiles (in ~/.snowflake/connections.toml):
    developer-testing  your own account, for local work
    dev-interlock      the deployed dev app; written by CI from GitHub secrets
    prod-interlock     production only; written by CI from GitHub secrets

Prerequisites:
    - Docker installed and running
    - Snowflake credentials configured in ~/.snowflake/connections.toml
    - SNOWFLAKE_PASSWORD environment variable set for registry authentication
    - ACCOUNTADMIN role available
"""

# The hyphenated filename is an established CI/CD command contract.

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import snowflake.connector


class Colors:
    """ANSI color codes for terminal output."""
    GREEN = '\033[92m'
    BLUE = '\033[94m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    END = '\033[0m'


class Logger:
    """Simple logger for console output with colors."""
    @staticmethod
    def _format(text: str, args: object) -> str:
        """Format optional printf-style arguments for console output."""
        return text % args if args else text

    @staticmethod
    def header(text: str, *args: object) -> None:
        """Execute the header operation."""
        text = Logger._format(text, args)
        print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}")
        print(f"{Colors.BOLD}{Colors.BLUE}{text:^60}{Colors.END}")
        print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}\n")

    @staticmethod
    def success(text: str, *args: object) -> None:
        """Execute the success operation."""
        text = Logger._format(text, args)
        print(f"{Colors.GREEN}✅ {text}{Colors.END}")

    @staticmethod
    def error(text: str, *args: object) -> None:
        """Execute the error operation."""
        text = Logger._format(text, args)
        print(f"{Colors.RED}❌ {text}{Colors.END}")

    @staticmethod
    def warning(text: str, *args: object) -> None:
        """Print a warning that does not stop the deploy."""
        text = Logger._format(text, args)
        print(f"{Colors.YELLOW}⚠️  {text}{Colors.END}")

    @staticmethod
    def info(text: str, *args: object) -> None:
        """Execute the info operation."""
        text = Logger._format(text, args)
        print(f"{Colors.BLUE}ℹ️  {text}{Colors.END}")


class SnowflakeConnectionContext:
    """Manages a single authenticated runtime session."""
    def __init__(self, connection_name: str):
        """Initialize the component."""
        self.connection_name = connection_name
        self.conn: snowflake.connector.SnowflakeConnection | None = None

    def connect(self) -> snowflake.connector.SnowflakeConnection:
        """Execute the connect operation."""
        if not self.conn:
            Logger.info('Establishing single authentication context via: %s', self.connection_name)
            # Automatically extracts credentials from
            # your ~/.snowflake/connections.toml configuration file
            self.conn = snowflake.connector.connect(connection_name=self.connection_name)
            Logger.success("Session authenticated successfully.")
        return self.conn

    def close(self) -> None:
        """Execute the close operation."""
        if self.conn:
            self.conn.close()


class DockerBuilder:
    """Manages Docker image building and pushing to Snowflake registry."""
    def __init__(self, image_name: str, tag: str = "latest"):
        """Initialize the component."""
        self.image_name = image_name
        self.tag = tag
        self.full_image_name = f"{image_name}:{tag}"

    def build(self, dockerfile_path: str = "Dockerfile", context: str = ".") -> bool:
        """Build Docker image locally."""
        Logger.info('Building Docker image: %s', self.full_image_name)
        try:
            result = subprocess.run(
                ["docker", "build", "--platform", "linux/amd64", "-t", self.full_image_name,
                 "-f", dockerfile_path, context],
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
            if result.returncode != 0:
                Logger.error('Docker build failed: %s', result.stderr)
                return False
            Logger.success(f"Docker image built: {self.full_image_name}")
            return True
        except FileNotFoundError:
            Logger.error("Docker is not installed or not in PATH")
            return False
        except subprocess.TimeoutExpired:
            Logger.error("Docker build timed out (exceeded 10 minutes)")
            return False
        except (OSError, subprocess.SubprocessError) as e:
            Logger.error('Docker build error: %s', e)
            return False

    def push_to_snowflake_registry(self, registry_url: str) -> bool:
        """Push Docker image to Snowflake registry."""
        target_image = f"{registry_url}/{self.image_name}:{self.tag}"
        Logger.info('Tagging image as: %s', target_image)

        try:
            # Tag image for registry
            subprocess.run(
                ["docker", "tag", self.full_image_name, target_image],
                capture_output=True,
                timeout=60,
                check=True
            )

            # Push to registry
            Logger.info("Pushing to Snowflake registry...")
            result = subprocess.run(
                ["docker", "push", target_image],
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
            if result.returncode != 0:
                Logger.error('Docker push failed: %s', result.stderr)
                return False
            Logger.success("Image pushed to Snowflake registry")
            return True
        except subprocess.TimeoutExpired:
            Logger.error("Docker push timed out")
            return False
        except (OSError, subprocess.SubprocessError) as e:
            Logger.error('Docker push error: %s', e)
            return False


class SPCSRegistryAuthenticator:
    """Handles authentication with Snowflake's image registry."""
    def __init__(self, registry_host: str, user: str, password: str):
        """Initialize the component.

        ``registry_host`` is the host part of the image repository URL (for example
        ``org-account.registry.snowflakecomputing.com``). It is taken from Snowflake rather
        than built from CURRENT_ACCOUNT(), which returns the account locator, and the
        registry does not resolve under that name.
        """
        self.registry_host = registry_host
        self.user = user
        self.password = password

    def login(self) -> bool:
        """Authenticate Docker with Snowflake registry."""
        Logger.info('Authenticating with Snowflake registry: %s', self.registry_host)
        try:
            # The password goes in on stdin with no shell, so special characters in it are
            # safe and it never appears in the process list.
            result = subprocess.run(
                ["docker", "login", self.registry_host, "-u", self.user, "--password-stdin"],
                input=self.password,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if result.returncode != 0:
                Logger.error('Registry authentication failed: %s', result.stderr)
                return False
            Logger.success("Registry authentication successful")
            return True
        except subprocess.TimeoutExpired:
            Logger.error("Registry authentication timed out")
            return False
        except (OSError, subprocess.SubprocessError) as e:
            Logger.error('Registry authentication error: %s', e)
            return False


#: Placeholder in app/manifest.yml and service_spec.yml, replaced with the image path.
IMAGE_PATH_PLACEHOLDER = "__IMAGE_PATH__"

#: Schema and stage that hold the app files inside the application package.
APP_SRC_SCHEMA = "INTERLOCK_APP_SRC"
APP_STAGE = "STAGE"

#: Schema (in the image database) that holds the image repository.
IMAGE_SCHEMA = "IMAGES"

#: App files and where each lands on the stage: (repo-relative source, stage folder).
#: ``manifest.yml`` and ``service_spec.yml`` are templates rendered with the image path.
APP_FILES = (
    ("app/manifest.yml", ""),
    ("app/README.md", ""),
    ("setup_script.sql", ""),
    ("service_spec.yml", "service"),
)
# Privileges the deploy grants itself. manifest_version 2 grants the compute pool, warehouse and
# service endpoint privileges automatically at install; IMPORTED PRIVILEGES ON SNOWFLAKE DB is the
# one Snowflake never auto-grants, so a consumer (or this deploy, for our own account) does it.
APP_PRIVILEGE_GRANTS = (
    ("IMPORTED PRIVILEGES ON SNOWFLAKE DB",
     "GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO APPLICATION {app};"),
)

TEMPLATED_FILES = ("app/manifest.yml", "service_spec.yml")


def image_path(database: str, schema: str, repository: str, image: str, tag: str) -> str:
    """Return the image path the manifest and service spec use.

    Snowflake requires ``/<database>/<schema>/<repository>/<image>:<tag>`` in lower case
    form, and the database is the *provider's* image database, so it differs per environment.
    """
    return f"/{database}/{schema}/{repository}/{image}:{tag}".lower()


def registry_host_from_url(repository_url: str) -> str:
    """Return the registry host from an image repository URL (everything before the first /)."""
    host = repository_url.split("/", 1)[0].strip()
    if not host:
        raise RuntimeError(f"Could not read a registry host from {repository_url!r}")
    return host


def render_app_files(repo_root: Path, dest: Path, path_for_image: str) -> list[tuple[Path, str]]:
    """Write the app files, with the image path filled in, to ``dest``.

    Returns ``(local file, stage folder)`` pairs ready to upload. Raises ``FileNotFoundError``
    when a source file is missing, so a half-built package is never uploaded.
    """
    rendered: list[tuple[Path, str]] = []
    for source, stage_folder in APP_FILES:
        source_path = repo_root / source
        if not source_path.is_file():
            raise FileNotFoundError(f"App file not found: {source_path}")
        text = source_path.read_text(encoding="utf-8")
        if source in TEMPLATED_FILES:
            if IMAGE_PATH_PLACEHOLDER not in text:
                raise RuntimeError(f"{source} has no {IMAGE_PATH_PLACEHOLDER} placeholder")
            text = text.replace(IMAGE_PATH_PLACEHOLDER, path_for_image)
        target = dest / stage_folder / source_path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        rendered.append((target, stage_folder))
    return rendered


class SPCSDeployer:
    """Orchestrates SPCS-based Native App deployment using Docker images.

    The deploy follows the container Native App model: the image lives in a regular
    database in this account, the app files live on a stage inside an application
    package, and the application is installed from that stage.
    """
    def __init__(self, context: SnowflakeConnectionContext, environment: str = "prod"):
        """Initialize the component."""
        self.context = context
        self.environment = environment.lower()

        # Environment-specific naming
        if self.environment == "dev":
            self.package_name = "INTERLOCK_DEV_PKG"
            self.app_name = "INTERLOCK_DEV"
            self.image_database = "INTERLOCK_DEV_IMG"
            self.image_repo = "interlock_dev_images"
        else:  # prod
            self.package_name = "INTERLOCK_PKG"
            self.app_name = "INTERLOCK"
            self.image_database = "INTERLOCK_IMG"
            self.image_repo = "interlock_images"

        self.image_tag = "latest"
        self.stage_path = f"{self.package_name}.{APP_SRC_SCHEMA}.{APP_STAGE}"

    @property
    def manifest_image_path(self) -> str:
        """Image path written into the manifest and service spec."""
        return image_path(
            self.image_database, IMAGE_SCHEMA, self.image_repo, self.image_repo, self.image_tag)

    def setup_image_repository(self, conn: snowflake.connector.SnowflakeConnection) -> str:
        """Create the image database, schema and repository, and return the registry URL."""
        Logger.info("Setting up image repository...")
        cursor = conn.cursor()
        schema = f"{self.image_database}.{IMAGE_SCHEMA}"

        try:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.image_database};")
            cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};")
            cursor.execute(f"CREATE IMAGE REPOSITORY IF NOT EXISTS {schema}.{self.image_repo};")

            cursor.execute(f"SHOW IMAGE REPOSITORIES IN SCHEMA {schema};")
            # Read columns by name, not position, and compare names case-insensitively:
            # Snowflake stores unquoted identifiers in upper case.
            columns = [column[0].lower() for column in cursor.description]
            for row in cursor:
                record = dict(zip(columns, row))
                if str(record.get("name", "")).lower() == self.image_repo.lower():
                    registry_url = f"{record['repository_url']}"
                    Logger.success(f"Image repository ready: {registry_url}")
                    return registry_url

            raise RuntimeError(
                f"Image repository {self.image_repo} not found in {schema} after creating it")
        except (OSError, RuntimeError, snowflake.connector.errors.Error) as e:
            # Matches the tuple used by the other deploy steps in this file.
            Logger.error('Repository setup failed: %s', e)
            raise

    def setup_application_package(self, conn: snowflake.connector.SnowflakeConnection) -> None:
        """Create the application package and the stage that holds the app files.

        No grant is needed for the image: Snowflake rejects granting an outside database to
        the package ("only objects inside the application package can be granted"). The
        manifest names the image by path and the deploying role reads it directly.
        """
        Logger.info("Setting up application package %s...", self.package_name)
        cursor = conn.cursor()
        try:
            cursor.execute(f"CREATE APPLICATION PACKAGE IF NOT EXISTS {self.package_name};")
            cursor.execute(
                f"CREATE SCHEMA IF NOT EXISTS {self.package_name}.{APP_SRC_SCHEMA};")
            cursor.execute(f"CREATE STAGE IF NOT EXISTS {self.stage_path};")
            Logger.success(f"Application package ready: {self.package_name}")
        except (OSError, RuntimeError, snowflake.connector.errors.Error) as e:
            Logger.error('Application package setup failed: %s', e)
            raise

    def upload_app_files(self, conn: snowflake.connector.SnowflakeConnection) -> None:
        """Render the app files and upload them to the package stage."""
        Logger.info("Uploading app files to @%s...", self.stage_path)
        repo_root = Path(__file__).resolve().parent
        cursor = conn.cursor()
        with tempfile.TemporaryDirectory() as tmp:
            for local_file, stage_folder in render_app_files(
                    repo_root, Path(tmp), self.manifest_image_path):
                target = f"@{self.stage_path}/{stage_folder}".rstrip("/")
                cursor.execute(
                    f"PUT 'file://{local_file.as_posix()}' {target}/ "
                    "AUTO_COMPRESS=FALSE OVERWRITE=TRUE;")
        Logger.success("App files uploaded")

    def install_application(self, conn: snowflake.connector.SnowflakeConnection) -> None:
        """(Re)create the application from the staged files and grant its app role."""
        Logger.info("Installing application %s from the stage...", self.app_name)
        cursor = conn.cursor()
        # An app installed straight from staged files cannot be upgraded in place, so it
        # is recreated each deploy. Versioned upgrades for prod are a later step.
        cursor.execute(f"DROP APPLICATION IF EXISTS {self.app_name} CASCADE;")
        cursor.execute(
            f"CREATE APPLICATION {self.app_name} "
            f"FROM APPLICATION PACKAGE {self.package_name} "
            f"USING '@{self.stage_path}';")
        Logger.info("Configuring application privileges...")
        cursor.execute(
            f"GRANT APPLICATION ROLE {self.app_name}.INTERLOCK_APP_PUBLIC TO ROLE ACCOUNTADMIN;")
        self.grant_account_privileges(cursor)

    def grant_account_privileges(self, cursor: Any) -> None:
        """Best effort: grant the privilege Snowflake does not grant automatically.

        This is the provider's own install, so granting here saves running SQL by hand. It
        needs a deploy role holding the privilege WITH GRANT OPTION (see
        docs/deployment/SNOWFLAKE_CI_SETUP.sql). A failure only warns: the deploy still
        succeeded and the manual step still works. Clients installing from a listing grant
        this themselves.
        """
        for privilege, statement in APP_PRIVILEGE_GRANTS:
            try:
                cursor.execute(statement.format(app=self.app_name))
            except snowflake.connector.errors.Error as error:
                Logger.warning(
                    f"Could not grant {privilege} to {self.app_name} ({error}). "
                    "Grant it manually, see docs/deployment/SPCS_DEPLOYMENT_GUIDE.md.")

    def run(self, dockerfile_path: str = "Dockerfile") -> bool:
        """Execute the run operation."""
        Logger.header("Deploying with SPCS (Docker Image)")
        try:
            conn = self.context.connect()

            # Step 1: Image repository and application package
            registry_url = self.setup_image_repository(conn)
            self.setup_application_package(conn)

            # Step 2: Work out who and where to log in to the registry
            cursor = conn.cursor()
            cursor.execute("SELECT CURRENT_USER();")
            user_row = cursor.fetchone()
            if not user_row:
                raise RuntimeError("Failed to retrieve current user")
            current_user = user_row[0]
            registry_host = registry_host_from_url(registry_url)

            # Step 3: Authenticate with registry
            Logger.info("Retrieving registry credentials...")
            # For SPCS, use current session token or prompt for password
            password = os.environ.get("SNOWFLAKE_PASSWORD")
            if not password:
                Logger.error("SNOWFLAKE_PASSWORD environment variable not set")
                Logger.info(
                    "Set your Snowflake password: export SNOWFLAKE_PASSWORD='your_password'")
                return False

            authenticator = SPCSRegistryAuthenticator(registry_host, current_user, password)
            if not authenticator.login():
                return False

            # Step 4: Build and push Docker image
            builder = DockerBuilder(self.image_repo, self.image_tag)
            if not builder.build(dockerfile_path):
                return False

            if not builder.push_to_snowflake_registry(registry_url):
                return False

            # Step 5: Upload the app files and install the application
            self.upload_app_files(conn)
            self.install_application(conn)

            Logger.header("✅ SPCS Deployment Complete! App image deployed and ready.")
            return True

        except (OSError, RuntimeError, snowflake.connector.errors.Error) as e:
            Logger.error('SPCS deployment pipeline halted: %s', e)
            return False


def main():
    """Execute the main operation."""
    parser = argparse.ArgumentParser(
        description="InterLock SPCS Deployment - Deploy to Snowflake Native App using Docker",
        epilog="""
Environment Variables (for CI/CD):
  SNOWFLAKE_CONNECTION  Snowflake connection profile name
  SNOWFLAKE_PASSWORD    Password for Snowflake account (required for registry auth)
  DOCKERFILE_PATH       Path to Dockerfile (default: Dockerfile)
  DEPLOY_ENV            Environment: 'dev' or 'prod' (default: dev)

Examples:
  Local testing of the deploy itself (updates the shared INTERLOCK_DEV app):
    export SNOWFLAKE_PASSWORD='your_password'
    python deploy-app-package.py --connection developer-testing --environment dev

  CI/CD - Development (push to dev-layer; run by GitHub Actions, not by hand):
    python deploy-app-package.py --connection dev-interlock --environment dev

  CI/CD - Production (push to main, after approval; run by GitHub Actions only):
    python deploy-app-package.py --connection prod-interlock --environment prod
        """
    )
    parser.add_argument(
        "--connection",
        default=os.environ.get("SNOWFLAKE_CONNECTION", "developer-testing"),
        help="Snowflake connection profile (from ~/.snowflake/connections.toml)"
    )
    parser.add_argument(
        "--dockerfile",
        default=os.environ.get("DOCKERFILE_PATH", "Dockerfile"),
        help="Path to Dockerfile (default: Dockerfile)"
    )
    parser.add_argument(
        "--environment",
        default=os.environ.get("DEPLOY_ENV", "dev"),
        choices=["dev", "prod"],
        help="Deployment environment: 'dev' or 'prod' (default: dev or $DEPLOY_ENV)"
    )
    args = parser.parse_args()

    # Validate required environment variable
    if not os.environ.get("SNOWFLAKE_PASSWORD"):
        Logger.error("SNOWFLAKE_PASSWORD environment variable not set")
        Logger.info("For local development: export SNOWFLAKE_PASSWORD='your_password'")
        Logger.info("For CI/CD: Set as a secret in GitHub Actions")
        sys.exit(1)

    Logger.header(f"🚀 Deploying to {args.environment.upper()} environment")

    context = SnowflakeConnectionContext(connection_name=args.connection)
    success = False

    try:
        deployer = SPCSDeployer(context, environment=args.environment)
        success = deployer.run(args.dockerfile)
    finally:
        context.close()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
