"""
InterLock SPCS Deployment Engine

Deploys InterLock as a Snowflake Native App using SPCS (Snowflake Pure Cloud Services)
with Docker container images.

Usage:
    python deploy-app-package.py --connection personal-testing

Prerequisites:
    - Docker installed and running
    - Snowflake credentials configured in ~/.snowflake/config.toml
    - SNOWFLAKE_PASSWORD environment variable set for registry authentication
    - ACCOUNTADMIN role available
"""

# The hyphenated filename is an established CI/CD command contract.

import argparse
import os
import subprocess
import sys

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
            # your ~/.snowflake/config.toml configuration file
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
                ["docker", "build", "-t", self.full_image_name, "-f", dockerfile_path, context],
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
    def __init__(self, account: str, user: str, password: str):
        """Initialize the component."""
        self.account = account
        self.user = user
        self.password = password
        self.registry_url = f"{account}.registry.snowflakecomputing.com"

    def login(self) -> bool:
        """Authenticate Docker with Snowflake registry."""
        Logger.info('Authenticating with Snowflake registry: %s', self.registry_url)
        try:
            # Use echo + pipe to avoid password in command history
            result = subprocess.run(
                f'echo "{self.password}" | '
                f'docker login {self.registry_url} -u {self.user} --password-stdin',
                shell=True,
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


class SPCSDeployer:
    """Orchestrates SPCS-based Native App deployment using Docker images."""
    def __init__(self, context: SnowflakeConnectionContext, environment: str = "prod"):
        """Initialize the component."""
        self.context = context
        self.environment = environment.lower()

        # Environment-specific naming
        if self.environment == "dev":
            self.package_name = "INTERLOCK_DEV_PKG"
            self.app_name = "INTERLOCK_DEV"
            self.image_repo = "interlock_dev_images"
        else:  # prod
            self.package_name = "INTERLOCK_PKG"
            self.app_name = "INTERLOCK"
            self.image_repo = "interlock_images"

        self.image_tag = "latest"

    def setup_image_repository(self, conn: snowflake.connector.SnowflakeConnection) -> str:
        """Create image repository and return registry URL."""
        Logger.info("Setting up image repository...")
        cursor = conn.cursor()

        try:
            # Create database and schema for images if needed
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.package_name};")
            cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {self.package_name}.INTERLOCK_APP_SRC;")

            # Create image repository
            cursor.execute(
                "CREATE IMAGE REPOSITORY IF NOT EXISTS "
                f"{self.package_name}.INTERLOCK_APP_SRC.{self.image_repo};"
            )

            # Get registry URL
            cursor.execute(f"SHOW IMAGE REPOSITORIES IN {self.package_name}.INTERLOCK_APP_SRC;")
            for row in cursor:
                if row[1] == self.image_repo:  # row[1] is repository name
                    registry_url = f"{row[5]}"  # row[5] is repository_url
                    Logger.success(f"Image repository ready: {registry_url}")
                    return registry_url

            raise RuntimeError("Failed to retrieve image repository URL")
        except (OSError, RuntimeError, snowflake.connector.errors.Error) as e:
            # Matches the tuple used by the other deploy steps in this file.
            Logger.error('Repository setup failed: %s', e)
            raise

    def run(self, dockerfile_path: str = "Dockerfile") -> bool:
        """Execute the run operation."""
        Logger.header("Deploying with SPCS (Docker Image)")
        try:
            conn = self.context.connect()

            # Step 1: Setup image repository
            registry_url = self.setup_image_repository(conn)

            # Step 2: Extract account info for registry authentication
            cursor = conn.cursor()
            cursor.execute("SELECT CURRENT_ACCOUNT();")
            account_row = cursor.fetchone()
            if not account_row:
                raise RuntimeError("Failed to retrieve account identifier")
            account_identifier = account_row[0]

            cursor.execute("SELECT CURRENT_USER();")
            user_row = cursor.fetchone()
            if not user_row:
                raise RuntimeError("Failed to retrieve current user")
            current_user = user_row[0]

            # Step 3: Authenticate with registry
            Logger.info("Retrieving registry credentials...")
            # For SPCS, use current session token or prompt for password
            password = os.environ.get("SNOWFLAKE_PASSWORD")
            if not password:
                Logger.error("SNOWFLAKE_PASSWORD environment variable not set")
                Logger.info(
                    "Set your Snowflake password: export SNOWFLAKE_PASSWORD='your_password'")
                return False

            authenticator = SPCSRegistryAuthenticator(account_identifier, current_user, password)
            if not authenticator.login():
                return False

            # Step 4: Build and push Docker image
            builder = DockerBuilder(self.image_repo, self.image_tag)
            if not builder.build(dockerfile_path):
                return False

            if not builder.push_to_snowflake_registry(registry_url):
                return False

            # Step 5: Create application package with image reference
            Logger.info("Creating application with image reference...")

            create_app_sql = f"""
            DROP APPLICATION IF EXISTS {self.app_name};
            CREATE APPLICATION {self.app_name}
              FROM APPLICATION PACKAGE {self.package_name}
              USING '@{self.package_name}.INTERLOCK_APP_SRC.{self.image_repo}';
            """

            cursor = conn.cursor()
            for statement in [s.strip() for s in create_app_sql.split(";") if s.strip()]:
                cursor.execute(statement)

            # Step 6: Grant privileges
            Logger.info("Configuring application privileges...")
            grant_sql = f"""
            GRANT APPLICATION ROLE {self.app_name}.INTERLOCK_APP_PUBLIC TO ROLE ACCOUNTADMIN;
            """
            cursor = conn.cursor()
            for statement in [s.strip() for s in grant_sql.split(";") if s.strip()]:
                cursor.execute(statement)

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
  DEPLOY_ENV            Environment: 'dev' or 'prod' (default: prod)

Examples:
  Local development:
    export SNOWFLAKE_PASSWORD='your_password'
    python deploy-app-package.py --connection personal-testing --environment dev

  CI/CD - Development (dev-layer branch):
    python deploy-app-package.py --connection dev-interlock --environment dev

  CI/CD - Production (main branch):
    python deploy-app-package.py --connection prod-interlock --environment prod
        """
    )
    parser.add_argument(
        "--connection",
        default=os.environ.get("SNOWFLAKE_CONNECTION", "personal-testing"),
        help="Snowflake connection profile (from ~/.snowflake/config.toml)"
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
