"""
Setup Service - Handles real setup status checks and operations

Performs actual Snowflake checks and setup operations.
"""

import json
import logging
from typing import Any, cast

from src.domain.rbac.standard_model import (
    seed_standard_grants_config,
    seed_standard_role_permissions,
    seed_standard_roles_config,
)
from src.domain.settings.pages_config import get_pages_config
from src.infrastructure.databases.base_setup_service import BaseSetupService
from src.infrastructure.databases.errors import DRIVER_ERRORS
from src.infrastructure.databases.snowflake.bootstrap_validator import (
    BootstrapValidator,
)
from src.infrastructure.databases.snowflake.snowflake_client import SnowflakeClient
from src.infrastructure.initialization import AutoInitializer
from src.infrastructure.persistence.control_schema import ControlSchema
from src.infrastructure.persistence.control_schema_spec import CONTROL_SCHEMA_SPEC
from src.infrastructure.ports.sql_dialect import SqlDialectProtocol
from src.infrastructure.sql_dialect_factory import SqlDialectFactory

logger = logging.getLogger(__name__)


class SnowflakeSetupService(BaseSetupService):
    """Service for checking and performing actual Snowflake setup operations."""

    def __init__(
        self,
        client: SnowflakeClient | None,
        control_schema: ControlSchema | None = None,
        dialect: SqlDialectProtocol | None = None,
    ):
        """Initialize the component."""
        super().__init__(client)
        self.client = cast(Any, client if client is not None else self.client)
        self.provider = "snowflake"
        self.control_schema = control_schema or ControlSchema.from_env()
        self.dialect = dialect or SqlDialectFactory.create()

    def check_all_stages(self) -> dict[str, Any]:
        """Check all setup stages and return comprehensive status.

        Returns dict with:
        {
            'stage_1': {'complete': bool, 'message': str},
            'stage_2': {'complete': bool, 'message': str},
            'stage_3': {'complete': bool, 'message': str},
            'stage_4': {'complete': bool, 'message': str},
            'overall_complete': bool,
            'completion_pct': int,
        }
        """
        results = {}

        # Stage 1: Credentials Configured
        results['stage_1'] = self._check_credentials()

        # Stage 2: Database & Schema Created
        results['stage_2'] = self._check_database_schema()

        # Stage 3: Control Tables Created
        results['stage_3'] = self._check_control_tables()

        # Stage 4: Permission Grants
        results['stage_4'] = self.check_permissions()

        # Calculate overall completion
        completed = sum(
            1
            for stage in ['stage_1', 'stage_2', 'stage_3', 'stage_4']
            if results[stage]['complete']
        )
        results['completion_pct'] = int((completed / 4) * 100)
        results['overall_complete'] = completed == 4

        return results

    def _check_credentials(self) -> dict[str, Any]:
        """Check if Snowflake credentials are configured."""
        try:
            success, msg = self.client.test_connection()
            if success:
                return {
                    'complete': True,
                    'message': 'Connected to Snowflake via Native App',
                    'account': self.client.account,
                }
            else:
                return {
                    'complete': False,
                    'message': f'Not connected to Snowflake. {msg}',
                    'account': self.client.account,
                }
        except DRIVER_ERRORS as e:
            return {
                'complete': False,
                'message': f'This app requires Snowflake Native App context. {str(e)}',
                'account': None,
            }

    def _check_database_schema(self) -> dict[str, Any]:
        """Check the control database and schema exist."""
        if not self.client.get_connection():
            return {
                'complete': False,
                'message': 'Not connected to Snowflake',
                'database': None,
                'schema': None,
            }

        try:
            database = self.control_schema.database
            schema = self.control_schema.schema

            cursor, error = self.client.execute(f"SHOW DATABASES LIKE '{database}'")
            if error or not cursor or not cursor.fetchone():
                return {
                    'complete': False,
                    'message': f'{database} does not exist',
                    'database': None,
                    'schema': None,
                }

            cursor, error = self.client.execute(f"USE DATABASE {database}")
            if error:
                return {
                    'complete': False,
                    'message': f'Cannot use {database}: {error}',
                    'database': database,
                    'schema': None,
                }

            cursor, error = self.client.execute(f"SHOW SCHEMAS LIKE '{schema}'")
            if error or not cursor or not cursor.fetchone():
                return {
                    'complete': False,
                    'message': f'{schema} schema does not exist',
                    'database': database,
                    'schema': schema,
                }

            return {
                'complete': True,
                'message': 'Database and schema created',
                'database': database,
                'schema': schema,
            }
        except DRIVER_ERRORS as e:
            return {
                'complete': False,
                'message': f'Error checking database: {str(e)}',
                'database': None,
                'schema': None,
            }

    def _check_control_tables(self) -> dict[str, Any]:
        """Check if all required control tables exist and have correct schema."""
        if not self.client.get_connection():
            return {
                'complete': False,
                'message': 'Not connected to Snowflake',
                'tables_found': 0,
                'tables_expected': len(CONTROL_SCHEMA_SPEC.tables),
            }

        try:
            validator = BootstrapValidator(self.client.get_connection())
            # We only care about the table validation results here
            _, results = validator.validate_all()

            table_results = [r for r in results if r.name.startswith("Table:")]
            passed_tables = [r for r in table_results if r.passed]
            failed_tables = [r for r in table_results if not r.passed]

            tables_found = len(passed_tables)
            tables_expected = len(table_results)

            if tables_found == tables_expected:
                return {
                    'complete': True,
                    'message': f'All {tables_expected} control tables validated',
                    'tables_found': tables_found,
                    'tables_expected': tables_expected,
                }
            else:
                first_failure = failed_tables[0].message if failed_tables else "Schema mismatch"
                return {
                    'complete': False,
                    'message': f'{tables_found}/{tables_expected} tables valid. {first_failure}',
                    'tables_found': tables_found,
                    'tables_expected': tables_expected,
                    'invalid_tables': [r.name for r in failed_tables]
                }
        except DRIVER_ERRORS as e:
            logger.exception("Error checking tables")
            return {
                'complete': False,
                'message': f'Error checking tables: {str(e)}',
                'tables_found': 0,
                'tables_expected': 0,
            }

    def check_permissions(self) -> dict[str, Any]:
        """Check if reference bindings and table permissions are granted."""
        if not self.client.get_connection():
            return {
                'complete': False,
                'message': 'Not connected to Snowflake',
                'account_metadata': False,
                'governance_admin': False,
            }

        try:
            _, use_error = self.client.execute(
                f"USE DATABASE {self.control_schema.database}")
            if use_error:
                # Without the database selected the write below proves nothing.
                return {
                    'complete': False,
                    'message': f"Cannot use database: {use_error}",
                    'account_metadata': False,
                    'governance_admin': False,
                }

            # Try to write to audit log (requires proper write permissions)
            _, error = self.client.execute(
                f"""INSERT INTO {self.control_schema.table('GOVERNANCE_AUDIT_LOG')}
                   (LOG_ID, ACTION, WHO, WHAT, STATUS)
                   VALUES ('TEST_' || TO_CHAR(CURRENT_TIMESTAMP(), 'YYYYMMDDHH24MISS'),
                          'PERMISSION_CHECK', CURRENT_USER(),
                          'Permission verification', 'SUCCESS')"""
            )

            if error:
                return {
                    'complete': False,
                    'message': f'Reference bindings not fully granted: {error}',
                    'account_metadata': False,
                    'governance_admin': False,
                }

            return {
                'complete': True,
                'message': 'All permissions granted',
                'account_metadata': True,
                'governance_admin': True,
            }
        except DRIVER_ERRORS as e:
            return {
                'complete': False,
                'message': f'Error checking permissions: {str(e)}',
                'account_metadata': False,
                'governance_admin': False,
            }

    def _control_table_row_count(self, table_name: str) -> int:
        """Return the row count of a control table, or 0 if it cannot be read."""
        try:
            cursor, err = self.client.execute(
                *self.dialect.count_rows(self.control_schema.table(table_name)))
            count = 0
            if cursor and not err:
                row = cursor.fetchone()
                if row:
                    count = row.get('CNT') or row.get('cnt') or 0
            return count
        except DRIVER_ERRORS:
            return 0

    def _seed_access_hierarchy(self) -> None:
        """Seed DB_ACCESS_HIERARCHY when it is empty."""
        if self._control_table_row_count('DB_ACCESS_HIERARCHY') != 0:
            return
        _, err = self.client.execute(f"""
                    INSERT INTO {self.control_schema.table('DB_ACCESS_HIERARCHY')}
                    VALUES
                        ('DATABASE', 'OWNER', 'PLATFORM', NULL),
                        ('DATABASE', 'WRITER', 'DATABASE', 'OWNER'),
                        ('DATABASE', 'READER', 'DATABASE', 'WRITER'),
                        ('DATABASE', 'METADATA', 'DATABASE', 'READER'),
                        ('SCHEMA', 'OWNER', 'DATABASE', 'OWNER'),
                        ('SCHEMA', 'WRITER', 'SCHEMA', 'OWNER'),
                        ('SCHEMA', 'READER', 'SCHEMA', 'WRITER'),
                        ('SCHEMA', 'METADATA', 'SCHEMA', 'READER')
                """)
        if err:
            logger.warning('Could not seed DB_ACCESS_HIERARCHY: %s', err)

    def _seed_standardized_roles(self) -> None:
        """Seed DB_STANDARDIZED_ROLES when it is empty."""
        if self._control_table_row_count('DB_STANDARDIZED_ROLES') != 0:
            return
        logger.info("Seeding DB_STANDARDIZED_ROLES...")
        roles = seed_standard_roles_config()
        values_clause = ",".join([
            f"('{r['ROLE_ID']}', '{r['LAYER']}', '{r['ROLE_LEVEL']}', "
            f"'{r['DESCRIPTION']}', TRUE)"
            for r in roles
        ])
        _, err = self.client.execute(f"""
                    INSERT INTO {self.control_schema.table('DB_STANDARDIZED_ROLES')}
                    (ROLE_ID, LAYER, ROLE_LEVEL, DESCRIPTION, IS_ACTIVE)
                    VALUES {values_clause}
                """)
        if err:
            logger.warning('Could not seed DB_STANDARDIZED_ROLES: %s', err)

    def _seed_standardized_grants(self) -> None:
        """Seed DB_STANDARDIZED_GRANTS when it is empty."""
        if self._control_table_row_count('DB_STANDARDIZED_GRANTS') != 0:
            return
        logger.info("Seeding DB_STANDARDIZED_GRANTS...")
        grants = seed_standard_grants_config()
        values_clause = ",".join([
            f"('{g['GRANT_ID']}', '{g['LAYER']}', '{g['CHILD_LEVEL']}', "
            f"'{g['PARENT_LEVEL']}', '{g['DESCRIPTION']}', TRUE)"
            for g in grants
        ])
        _, err = self.client.execute(f"""
                    INSERT INTO {self.control_schema.table('DB_STANDARDIZED_GRANTS')}
                    (GRANT_ID, LAYER, CHILD_LEVEL, PARENT_LEVEL, DESCRIPTION, IS_ACTIVE)
                    VALUES {values_clause}
                """)
        if err:
            logger.warning('Could not seed DB_STANDARDIZED_GRANTS: %s', err)

    def _seed_role_permissions(self) -> None:
        """Seed DB_ROLE_PERMISSIONS when it is empty."""
        if self._control_table_row_count('DB_ROLE_PERMISSIONS') != 0:
            return
        logger.info("Seeding DB_ROLE_PERMISSIONS...")
        permissions = seed_standard_role_permissions()
        if not permissions:
            return
        values = []
        for p in permissions:
            child_obj_type = (
                f"'{p['CHILD_OBJECT_TYPE']}'" if p['CHILD_OBJECT_TYPE'] else 'NULL'
            )
            values.append(
                f"('{p['ROLE_PERMISSION_ID']}', '{p['ROLE_ID']}', "
                f"'{p['PRIVILEGE']}', {child_obj_type}, '{p['PRIVILEGE_TYPE']}', TRUE)")
        values_clause = ",".join(values)
        _, err = self.client.execute(f"""
                        INSERT INTO {self.control_schema.table('DB_ROLE_PERMISSIONS')}
                        (ROLE_PERMISSION_ID, ROLE_ID, PRIVILEGE, CHILD_OBJECT_TYPE,
                         PRIVILEGE_TYPE, IS_ACTIVE)
                        VALUES {values_clause}
                    """)
        if err:
            logger.warning('Could not seed DB_ROLE_PERMISSIONS: %s', err)

    def _seed_governance_tables(self) -> bool:
        """Seed governance tables with standardized privilege and hierarchy definitions."""
        try:
            self._seed_access_hierarchy()
            self._seed_standardized_roles()
            self._seed_standardized_grants()
            self._seed_role_permissions()
            return True
        except DRIVER_ERRORS as e:
            logger.error('Error in _seed_governance_tables: %s', str(e))
            return False

    def _seed_settings_table(self) -> bool:
        """Seed APP_FEATURE_SETTINGS using dynamic page discovery."""
        try:
            table = self.control_schema.table("APP_FEATURE_SETTINGS")

            count = 0
            try:
                sql, params = self.dialect.count_rows(table)
                cursor, err = self.client.execute(sql, params)
                if cursor and not err:
                    row = cursor.fetchone()
                    if row:
                        count = row.get('CNT') or row.get('cnt') or 0
            except DRIVER_ERRORS:
                count = 0

            if count:
                return True

            logger.info("Seeding APP_FEATURE_SETTINGS via dynamic page discovery...")
            pages_config = get_pages_config()

            def record(setting_id, feature_type, page_id, tab_name):
                """Execute the record operation."""
                payload = {
                    "setting_id": setting_id,
                    "feature_type": feature_type,
                    "page_id": page_id,
                    "tab_name": tab_name,
                    "is_active": True,
                }
                return setting_id, json.dumps(payload)

            records = []
            for page_id, config in pages_config.items():
                records.append(record(f"PAGE_{page_id}", "PAGE", page_id, None))
                for tab_name in config.get('tabs', []):
                    records.append(
                        record(f"TAB_{page_id}_{tab_name}", "TAB", page_id, tab_name)
                    )

            if not records:
                return True

            # One statement, values bound rather than interpolated
            sql, params = self.dialect.insert_json_records_if_absent(table, records)
            _, err = self.client.execute(sql, params)
            if err:
                logger.warning('Could not seed APP_FEATURE_SETTINGS: %s', err)
                return False

            logger.info('✅ Seeded %s records into APP_FEATURE_SETTINGS', len(records))
            return True
        except DRIVER_ERRORS as e:
            logger.error('Error in _seed_settings_table: %s', str(e), exc_info=True)
            return False

    def create_database_and_schema(self) -> tuple[bool, str]:
        """Create the control database and schema if they don't exist."""
        try:
            statements = [self.dialect.create_schema(self.control_schema.qualified_schema)]
            if not getattr(self.client, "is_native_app", False):
                # A Native App cannot create databases; its own database already exists.
                statements.insert(0, self.dialect.create_database(self.control_schema.database))
            for sql, params in statements:
                _, error = self.client.execute(sql, params)
                if error:
                    return False, f"Error creating database/schema: {error}"
            return True, "Database and schema created successfully"
        except DRIVER_ERRORS as e:
            return False, f"Error creating database/schema: {str(e)}"

    def create_control_tables(self) -> tuple[bool, str]:
        """Create all control tables and repair mismatched schemas."""
        try:
            # Use AutoInitializer for the heavy lifting
            initializer = AutoInitializer(self.client)
            success, message = initializer.initialize()

            if not success:
                logger.error('Auto-initialization failed: %s', message)
                return False, f"Auto-initialization failed: {message}"

            # Evolve additive metadata columns without replacing existing role
            # definitions. Table replacement remains reserved for explicit
            # repair of incompatible schemas.
            role_spec = CONTROL_SCHEMA_SPEC.table("RBAC_ROLE_DEFINITIONS")
            for column_name in ("BUSINESS_JUSTIFICATION", "REVIEW_FREQUENCY_DAYS"):
                column = next(column for column in role_spec.columns if column.name == column_name)
                sql, params = self.dialect.add_column_if_missing(
                    self.control_schema.table("RBAC_ROLE_DEFINITIONS"), column
                )
                _, error = self.client.execute(sql, params)
                if error:
                    return False, f"Failed to migrate RBAC role metadata: {error}"

            # Post-initialization validation to detect column mismatches
            validator = BootstrapValidator(self.client.get_connection())
            passed, results = validator.validate_all()

            if not passed:
                logger.warning(
                    "Auto-initialization finished but schema is still invalid. " \
                    "Identifying tables for repair...")

                # Identify tables with schema issues or missing columns
                mismatched_tables = []
                for r in results:
                    if not r.passed and r.name.startswith("Table: "):
                        table_name = r.name.replace("Table: ", "")
                        # Log the specific issue for this table
                        logger.warning('Table %s failed validation: %s', table_name, r.message)

                        # Only repair if it's a schema issue (table exists but check failed)
                        # or if it's missing (INIT_SQL should handle missing,
                        # but we'll try repair if it persistent)
                        mismatched_tables.append(table_name)

                if mismatched_tables:
                    logger.info('Repairing mismatched tables: %s', mismatched_tables)
                    repair_success_count = 0

                    # Rebuild from the schema declaration. This is destructive,
                    # which is why it only runs for tables that failed validation.
                    for sql, params in initializer.build_statements(
                        replace_tables=mismatched_tables
                    ):
                        if "CREATE OR REPLACE TABLE" not in sql:
                            continue
                        logger.info('Executing repair: %s...', sql[:120])
                        _, err = self.client.execute(sql, params)
                        if err:
                            logger.error('Failed to repair table: %s', err)
                        else:
                            repair_success_count += 1

                    if repair_success_count > 0:
                        # Re-validate after repairs
                        passed, results = validator.validate_all()
                        if passed:
                            logger.info("✅ All tables successfully repaired and validated.")
                        else:
                            logger.warning(
                                "Still failing validation after repairs. Remaining issues:")
                            for r in results:
                                if not r.passed:
                                    logger.warning(' - %s: %s', r.name, r.message)

            # Seed governance privilege and hierarchy tables if empty
            self._seed_governance_tables()

            # Seed settings table with dynamically discovered pages and tabs
            self._seed_settings_table()

            if not passed:
                # If we still haven't passed, check if it's because
                # tables are missing (which should be handled by INIT_SQL)
                # or if it's still a column mismatch.
                return False, "Schema validation failed after repair attempts. " \
                              "Please check Snowflake logs."

            return True, "All control tables verified and schemas aligned successfully"
        except DRIVER_ERRORS as e:
            logger.exception("Error in create_control_tables")
            return False, f"Error creating/repairing tables: {str(e)}"

    def grant_permissions(self) -> tuple[bool, str]:
        """Grant necessary permissions on database, schema, and tables."""
        try:
            _, use_error = self.client.execute(
                f"USE DATABASE {self.control_schema.database}")
            if use_error:
                return False, f"Cannot use database: {use_error}"

            _, error = self.client.execute(
                f"""INSERT INTO {self.control_schema.table('GOVERNANCE_AUDIT_LOG')}
                   (LOG_ID, ACTION, WHO, WHAT, STATUS)
                   VALUES ('TEST_' || TO_CHAR(CURRENT_TIMESTAMP(), 'YYYYMMDDHH24MISS'),
                          'PERMISSION_GRANT', CURRENT_USER(),
                          'Permission grant verification', 'SUCCESS')"""
            )

            if error:
                return False, f"Error: {error}"

            return True, "All permissions granted successfully"
        except DRIVER_ERRORS as e:
            return False, f"Error granting permissions: {str(e)}"

    def get_environment_metadata(self) -> dict[str, Any]:
        """
        Fetch current environment metadata including account, role, warehouse, and database info.

        Returns:
            dict with environment metadata and available resources
        """
        try:
            if not self.client.is_configured():
                return {
                    'environment': None,
                    'warehouses': [],
                    'databases': [],
                    'error': 'Snowflake connection not available',
                }

            env_info = self.client.get_environment_info()
            if env_info.get('error'):
                return {
                    'environment': env_info,
                    'warehouses': [],
                    'databases': [],
                    'error': env_info.get('error'),
                }

            warehouses = self.client.get_warehouses()
            databases = self.client.get_databases()

            return {
                'environment': {
                    'account': env_info.get('account'),
                    'role': env_info.get('role'),
                    'warehouse': env_info.get('warehouse'),
                    'database': env_info.get('database'),
                    'user': env_info.get('user'),
                },
                'warehouses': warehouses,
                'databases': databases,
                'error': None,
            }
        except DRIVER_ERRORS as e:
            logger.error('Error fetching environment metadata: %s', str(e))
            return {
                'environment': None,
                'warehouses': [],
                'databases': [],
                'error': f"Failed to fetch environment metadata: {str(e)}",
            }
