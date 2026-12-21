"""
Auto-initialization system for InterLock

Automatically detects and creates missing database objects on app startup.
This eliminates manual setup for new clients.

The schema itself is declared in control_schema_spec.py; the DDL is rendered by
the configured provider's dialect, so this module contains no provider SQL.
"""

import logging
from typing import Any

from src.infrastructure.databases.base_setup_service import SupportsConnection
from src.infrastructure.databases.snowflake.bootstrap_validator import (
    BootstrapValidator,
)
from src.infrastructure.persistence.control_schema import ControlSchema
from src.infrastructure.persistence.control_schema_spec import CONTROL_SCHEMA_SPEC
from src.infrastructure.persistence.schema_model import SchemaSpec
from src.infrastructure.ports.sql_dialect import SqlDialectProtocol
from src.infrastructure.sql_dialect_factory import SqlDialectFactory

logger = logging.getLogger(__name__)


class AutoInitializer:
    """Automatically provision control-layer infrastructure on app startup."""

    def __init__(
        self,
        client: SupportsConnection,
        control_schema: ControlSchema | None = None,
        dialect: SqlDialectProtocol | None = None,
        schema_spec: SchemaSpec | None = None,
    ) -> None:
        """Initialize the component."""
        self.client = client
        self.control_schema = control_schema or ControlSchema.from_env()
        self.dialect = dialect or SqlDialectFactory.create()
        self.schema_spec = schema_spec or CONTROL_SCHEMA_SPEC

    def build_statements(self, replace_tables: list[str] | None = None) -> list[tuple[str, Any]]:
        """Render the full provisioning script as (sql, params) pairs.

        Args:
            replace_tables: tables to rebuild rather than create-if-absent.
                Destructive, so only the repair path supplies this.
        """
        rebuild = set(replace_tables or ())
        statements: list[tuple[str, Any]] = []
        if not getattr(self.client, "is_native_app", False):
            # Inside a Native App the control database is the app itself: it already
            # exists, and CREATE DATABASE on it fails ("already exists as APPLICATION").
            statements.append(self.dialect.create_database(self.control_schema.database))
        statements.append(self.dialect.create_schema(self.control_schema.qualified_schema))
        for spec in self.schema_spec.tables:
            statements.append(
                self.dialect.create_table(
                    self.control_schema.table(spec.name),
                    spec,
                    self.control_schema.table,
                    replace=spec.name in rebuild,
                )
            )
        return statements

    def initialize(self, force: bool = False) -> tuple[bool, str]:
        """
        Auto-initialize the database if needed.

        Args:
            force: If True, bypass validation and re-run all provisioning.
                  Tables are still created only if absent, so this does not
                  repair schema mismatches.
        """
        validator = BootstrapValidator(self.client.get_connection())
        passed, results = validator.validate_all()

        if passed and not force:
            logger.info("✅ InterLock is already initialized")
            return True, "Already initialized"

        if not passed:
            logger.warning("⚠️ Schema validation failed. Attempting to initialize...")
            mismatched_tables = [
                r.name.replace("Table: ", "")
                for r in results
                if not r.passed and "missing columns" in r.message
            ]
            if mismatched_tables:
                # Rebuilding is destructive, so it is left to the setup wizard's
                # explicit repair path rather than done silently here.
                logger.warning(
                    "Detected mismatched schema in tables: %s. Run the " \
                    "setup wizard's repair step to rebuild them.", mismatched_tables
                )

        logger.info("🔄 Auto-initializing InterLock database objects...")

        try:
            for sql, params in self.build_statements():
                _, error = self.client.execute(sql, params)
                if error:
                    logger.error('Failed to execute: %s... Error: %s', sql[:60], error)
                    return False, f"Initialization failed: {error}"

            logger.info("✅ InterLock initialization complete")
            return True, "Initialized successfully"

        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            logger.error('❌ Initialization error: %s', error)
            return False, f"Initialization failed: {error}"
    def get_status(self) -> dict:
        """Get detailed initialization status."""
        if not self.client.is_configured():
            return {
                "status": "NOT_CONFIGURED",
                "message": "Database credentials not configured",
                "details": self.client.get_missing_credentials(),
            }

        if not self.client.get_connection():
            return {
                "status": "DISCONNECTED",
                "message": "Cannot connect to the database",
                "details": self.client.get_error(),
            }

        try:
            validator = BootstrapValidator(self.client.get_connection())
            passed, results = validator.validate_all()

            return {
                "status": "INITIALIZED" if passed else "INCOMPLETE",
                "message": "All checks passed" if passed else "Some checks failed",
                "details": [
                    {
                        "name": r.name,
                        "passed": r.passed,
                        "message": r.message,
                    }
                    for r in results
                ],
            }
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            return {
                "status": "ERROR",
                "message": f"Error checking status: {error}",
                "details": str(error),
            }
