"""RBAC Service - Business logic orchestration"""

# Provider and repository boundaries intentionally normalize heterogeneous
# failures into Result values for the API layer.


from dataclasses import replace
from typing import Any

from src.domain.core.contracts import AuditLogger, Result
from src.domain.core.exceptions import AppError
from src.domain.rbac.contracts import (
    RBACExecutionGateway,
    RoleBindingDTO,
    RoleBindingRepository,
    RoleDefinitionDTO,
    RoleRepository,
    RoleValidator,
)
from src.infrastructure.sql_identifiers import validate_identifier


class RBACService:
    """
    Service for RBAC operations.

    Single Responsibility: Orchestrate RBAC business logic
    """

    def __init__(
        self,
        role_repository: RoleRepository,
        binding_repository: RoleBindingRepository,
        validator: RoleValidator,
        audit_logger: AuditLogger,
        executor: RBACExecutionGateway | None = None,
    ) -> None:
        """Initialize the component."""
        self.role_repo = role_repository
        self.binding_repo = binding_repository
        self.validator = validator
        self.audit = audit_logger
        self.executor = executor

    # ============================================================================
    # ROLE MANAGEMENT
    # ============================================================================

    def generate_role_name(self, prefix: str, suffix: str) -> str:
        """
        Produce a standard role name based on the naming policy.
        Example: Produce 'ANALYTICS__READ' from ('ANALYTICS', 'READ')
        """
        prefix_clean = prefix.upper().strip()
        suffix_clean = suffix.strip()
        if suffix_clean.startswith("_"):
            suffix_clean = suffix_clean[1:]

        return f"{prefix_clean}__{suffix_clean}"

    def create_role(self, role_def: RoleDefinitionDTO) -> Result[RoleDefinitionDTO]:
        """
        Create new role with validation.

        Flow:
        1. Validate business rules
        2. Persist role
        3. Audit log action
        """
        # Step 1: Validate
        errors = self.validator.validate_definition(role_def)
        if errors:
            self.audit.log_failure("CREATE_ROLE", role_def.role_name, errors)
            return Result.fail(errors)

        # Step 2: Persist
        try:
            saved = self.role_repo.save(role_def)
        except AppError as e:
            error_msg = f"Failed to save role: {str(e)}"
            self.audit.log_failure("CREATE_ROLE", role_def.role_name, [error_msg])
            return Result.fail([error_msg])

        # Step 2b: Execute in Snowflake (if executor available)
        if self.executor:
            try:
                success = self.executor.create_account_role(
                    role_name=role_def.role_name,
                    comment=f"InterLock managed role - {role_def.role_scope}"
                )
                if not success:
                    error_msg = "Failed to create role in Snowflake"
                    self.audit.log_failure("CREATE_ROLE_SNOWFLAKE", role_def.role_name, [error_msg])
                    return Result.fail([error_msg])
            except AppError as e:
                error_msg = f"Failed to execute role creation in Snowflake: {str(e)}"
                self.audit.log_failure("CREATE_ROLE_SNOWFLAKE", role_def.role_name, [error_msg])
                return Result.fail([error_msg])

        # Step 3: Audit
        self.audit.log_success("CREATE_ROLE", role_def.role_name, {
            "scope": role_def.role_scope,
            "bespoke": role_def.is_bespoke,
        })

        return Result.ok(saved)

    def update_role(self, role_name: str, updates: dict[str, Any]) -> Result[RoleDefinitionDTO]:
        """Update existing role"""
        # Step 1: Retrieve current
        current = self.role_repo.find_by_name(role_name)
        if not current:
            return Result.fail([f"Role '{role_name}' not found"])

        # Step 2: Apply updates and validate
        updated = RoleDefinitionDTO(
            role_name=current.role_name,
            role_scope=updates.get('role_scope', current.role_scope),
            access_level=updates.get('access_level', current.access_level),
            database_name=updates.get('database_name', current.database_name),
            schema_name=updates.get('schema_name', current.schema_name),
            parent_role_name=updates.get('parent_role_name', current.parent_role_name),
            is_bespoke=updates.get('is_bespoke', current.is_bespoke),
            is_enabled=updates.get('is_enabled', current.is_enabled),
            business_owner=updates.get('business_owner', current.business_owner),
        )

        errors = self.validator.validate_definition(updated)
        if errors:
            self.audit.log_failure("UPDATE_ROLE", role_name, errors)
            return Result.fail(errors)

        # Step 3: Persist
        try:
            saved = self.role_repo.save(updated)
        except AppError as e:
            return Result.fail([f"Failed to update role: {str(e)}"])

        # Step 4: Audit
        self.audit.log_success("UPDATE_ROLE", role_name, {"updates": updates})

        return Result.ok(saved)

    def archive_role(self, role_name: str) -> Result[RoleDefinitionDTO]:
        """Disable a managed role without dropping it from the provider."""
        current = self.role_repo.find_by_name(role_name)
        if not current:
            return Result.fail([f"Role '{role_name}' not found"])
        if not current.is_enabled:
            return Result.ok(current)

        archived = self.update_role(role_name, {"is_enabled": False})
        if archived.is_success():
            self.audit.log_success("ARCHIVE_ROLE", role_name, {"provider_role_dropped": False})
        return archived

    def get_all_roles(self) -> Result[list[RoleDefinitionDTO]]:
        """Retrieve all roles"""
        try:
            roles = self.role_repo.find_all()
            return Result.ok(roles)
        except AppError as e:
            return Result.fail([f"Error retrieving roles: {str(e)}"])

    def get_role(self, role_name: str) -> Result[RoleDefinitionDTO | None]:
        """Retrieve specific role"""
        try:
            role = self.role_repo.find_by_name(role_name)
            return Result.ok(role)
        except AppError as e:
            return Result.fail([f"Error retrieving role: {str(e)}"])

    def get_all_role_names(self) -> Result[list[str]]:
        """Retrieve all role names"""
        try:
            names = self.role_repo.find_all_names()
            return Result.ok(names)
        except AppError as e:
            return Result.fail([f"Error retrieving role names: {str(e)}"])

    # ============================================================================
    # ROLE BINDING MANAGEMENT
    # ============================================================================

    def grant_role(self, binding_def: RoleBindingDTO) -> Result[RoleBindingDTO]:
        """
        Grant role to user/role with validation.

        Flow:
        1. Validate role exists
        2. Validate binding rules
        3. Persist binding
        4. Audit log
        """
        # Step 1: Validate role exists
        role = self.role_repo.find_by_name(binding_def.role_name)
        if not role:
            msg = f"Role '{binding_def.role_name}' does not exist"
            self.audit.log_failure("GRANT_ROLE", binding_def.role_name, [msg])
            return Result.fail([msg])

        # Step 2: Validate binding
        errors = self.validator.validate_binding(binding_def)
        if errors:
            self.audit.log_failure("GRANT_ROLE", binding_def.role_name, errors)
            return Result.fail(errors)

        # Step 2b: Validate hierarchy if granting role to role
        if binding_def.grantee_type == "ROLE":
            hierarchy_errors = self.validator.validate_hierarchy(
                parent_role=binding_def.grantee_name,
                child_role=binding_def.role_name,
            )
            if hierarchy_errors:
                self.audit.log_failure(
                    "GRANT_ROLE_HIERARCHY",
                    binding_def.role_name,
                    hierarchy_errors,
                )
                return Result.fail(hierarchy_errors)

        # Step 3: Persist
        try:
            saved = self.binding_repo.save(binding_def)
        except AppError as e:
            msg = f"Failed to grant role: {str(e)}"
            self.audit.log_failure("GRANT_ROLE", binding_def.role_name, [msg])
            return Result.fail([msg])

        # Step 3b: Execute in Snowflake (if executor available)
        if self.executor:
            try:
                if binding_def.grantee_type == "USER":
                    success = self.executor.grant_role_to_user(
                        role_name=binding_def.role_name,
                        user_name=binding_def.grantee_name,
                    )
                elif binding_def.grantee_type == "ROLE":
                    success = self.executor.grant_role_to_role(
                        parent_role=binding_def.grantee_name,
                        child_role=binding_def.role_name,
                    )
                else:
                    success = False

                if not success:
                    msg = "Failed to grant role in Snowflake"
                    self.audit.log_failure("GRANT_ROLE_SNOWFLAKE", binding_def.role_name, [msg])
                    return Result.fail([msg])
            except AppError as e:
                msg = f"Failed to execute role grant in Snowflake: {str(e)}"
                self.audit.log_failure("GRANT_ROLE_SNOWFLAKE", binding_def.role_name, [msg])
                return Result.fail([msg])

        # Step 4: Audit
        target = f"{binding_def.role_name} → {binding_def.grantee_name}"
        self.audit.log_success("GRANT_ROLE", target, {
            "grantee_type": binding_def.grantee_type,
            "reason": binding_def.binding_reason,
        })

        return Result.ok(saved)

    def revoke_role(self, role_name: str, grantee_name: str) -> Result[bool]:
        """Revoke role from user/role"""
        try:
            deleted = self.binding_repo.delete_binding(role_name, grantee_name)

            if deleted:
                # Execute in Snowflake (if executor available)
                if self.executor:
                    try:
                        success = self.executor.revoke_role_from_user(
                            role_name=role_name,
                            user_name=grantee_name,
                        )
                        if not success:
                            msg = "Failed to revoke role in Snowflake"
                            self.audit.log_failure("REVOKE_ROLE_SNOWFLAKE", role_name, [msg])
                            return Result.fail([msg])
                    except AppError as e:
                        msg = f"Failed to execute role revocation in Snowflake: {str(e)}"
                        self.audit.log_failure("REVOKE_ROLE_SNOWFLAKE", role_name, [msg])
                        return Result.fail([msg])

                target = f"{role_name} ← {grantee_name}"
                self.audit.log_success("REVOKE_ROLE", target, {})
                return Result.ok(True)
            else:
                msg = f"Role binding not found: {role_name} → {grantee_name}"
                return Result.fail([msg])

        except AppError as e:
            msg = f"Failed to revoke role: {str(e)}"
            self.audit.log_failure("REVOKE_ROLE", role_name, [msg])
            return Result.fail([msg])

    def get_role_bindings(self, role_name: str) -> Result[list[RoleBindingDTO]]:
        """Get all bindings for a role"""
        try:
            bindings = self.binding_repo.find_by_role(role_name)
            return Result.ok(bindings)
        except AppError as e:
            return Result.fail([f"Error retrieving role bindings: {str(e)}"])

    def get_grantee_roles(self, grantee_name: str) -> Result[list[RoleBindingDTO]]:
        """Get all roles assigned to a grantee"""
        try:
            bindings = self.binding_repo.find_by_grantee(grantee_name)
            return Result.ok(bindings)
        except AppError as e:
            return Result.fail([f"Error retrieving grantee roles: {str(e)}"])

    def get_all_role_bindings(self) -> Result[list[RoleBindingDTO]]:
        """Get all role bindings"""
        try:
            bindings = self.binding_repo.find_all()
            return Result.ok(bindings)
        except AppError as e:
            return Result.fail([f"Error retrieving role bindings: {str(e)}"])

    # ============================================================================
    # ADOPTING EXISTING ROLES
    # ============================================================================

    def get_live_role_users(self, role_name: str) -> list[str]:
        """Users the provider has this role granted to (empty when it cannot be read)."""
        if not self.executor:
            return []
        try:
            return self.executor.get_role_users(role_name)
        except AppError:
            return []

    def adopt_role(
        self,
        role_name: str,
        business_owner: str | None = None,
        import_user_bindings: bool = True,
    ) -> Result[dict[str, Any]]:
        """Record a role that already exists in the provider in the control table.

        Nothing is changed in the provider: the role, its grants and its members stay as they
        are. Adopted roles keep whatever name they have, so the "__" naming rule that applies
        to newly created roles is not enforced here.
        """
        name = role_name.strip().upper()
        if self.is_protected_role(name):
            msg = f"'{name}' is a system role and cannot be added to the control table"
            self.audit.log_failure("ADOPT_ROLE", name, [msg])
            return Result.fail([msg])

        if self.role_repo.find_by_name(name):
            msg = f"Role '{name}' is already in the control table"
            self.audit.log_failure("ADOPT_ROLE", name, [msg])
            return Result.fail([msg])

        if self.executor:
            existing = {str(r).upper() for r in self.executor.get_provider_roles()}
            if name not in existing:
                msg = f"Role '{name}' does not exist in the account, so there is nothing to adopt"
                self.audit.log_failure("ADOPT_ROLE", name, [msg])
                return Result.fail([msg])

        parent = self._live_parent_to_record(name)
        definition = RoleDefinitionDTO(
            role_name=name,
            role_scope="ACCOUNT",
            parent_role_name=parent,
            business_owner=(business_owner or "").strip() or None,
        )
        try:
            self.role_repo.save(definition)
        except AppError as e:
            msg = f"Failed to save role: {str(e)}"
            self.audit.log_failure("ADOPT_ROLE", name, [msg])
            return Result.fail([msg])

        imported = 0
        if import_user_bindings:
            for user in self.get_live_role_users(name):
                try:
                    self.binding_repo.save(RoleBindingDTO(
                        role_name=name,
                        grantee_type="USER",
                        grantee_name=user,
                        binding_reason="Adopted from the account's existing grants",
                    ))
                    imported += 1
                except AppError as e:
                    self.audit.log_failure("ADOPT_ROLE_BINDING", f"{name} -> {user}", [str(e)])

        self.audit.log_success("ADOPT_ROLE", name, {
            "parent": parent,
            "business_owner": definition.business_owner,
            "bindings_imported": imported,
        })
        return Result.ok({"role_name": name, "parent_role": parent, "bindings_imported": imported})

    def _live_parent_to_record(self, role_name: str) -> str | None:
        """The role's live parent, if there is exactly one that is not a system role."""
        if not self.executor:
            return None
        try:
            hierarchy = self.executor.get_actual_role_hierarchy()
        except AppError:
            return None
        parents = [
            parent.upper() for parent, children in hierarchy.items()
            if role_name in {child.upper() for child in children}
            and not self.is_protected_role(parent.upper())
        ]
        return parents[0] if len(parents) == 1 else None

    # ============================================================================
    # UTILITY
    # ============================================================================

    def is_protected_role(self, role_name: str) -> bool:
        """Check if role is system-protected"""
        return self.validator.is_protected_role(role_name)

    # ------------------------------------------------------------------
    # PARENT / OWNER UPDATES
    # ------------------------------------------------------------------

    def _parent_change_errors(
        self, current: RoleDefinitionDTO, new_parent_name: str | None
    ) -> list[str]:
        """Rules a parent change must satisfy before anything is written."""
        name = current.role_name
        if self.validator.is_protected_role(name):
            return [f"Role '{name}' is system-protected and cannot be modified"]
        if not new_parent_name:
            return []
        try:
            validate_identifier(name, "role name")
            validate_identifier(new_parent_name, "parent role name")
        except ValueError as e:
            return [str(e)]
        if new_parent_name.upper() == name.upper():
            return ["A role cannot be its own parent"]
        # Same rule role creation applies (RoleDefinition.validate, rule 5).
        if self.validator.is_protected_role(new_parent_name.upper()):
            return [f"Cannot set protected role '{new_parent_name}' as parent"]
        parents = {r.role_name.upper(): r.parent_role_name for r in self.role_repo.find_all()}
        if new_parent_name.upper() not in parents:
            return [f"Parent role not found: {new_parent_name}"]
        # Cycle: walking up from the proposed parent must never reach this role.
        # A visited set stops on any cycle already present in the data.
        seen = set()
        cursor = new_parent_name.upper()
        while cursor and cursor not in seen:
            if cursor == name.upper():
                return [
                    f"Circular dependency detected: making {new_parent_name} the parent of "
                    f"{name} would create a cycle"
                ]
            seen.add(cursor)
            nxt = parents.get(cursor)
            cursor = nxt.upper() if nxt else None
        return []

    @staticmethod
    def _parent_change_statements(
        role_name: str, old_parent: str | None, new_parent: str | None
    ) -> list[str]:
        """The provider statements a synced parent change would run (display only)."""
        statements = []
        if old_parent:
            statements.append(
                f"REVOKE ROLE {validate_identifier(role_name, 'role name')} "
                f"FROM ROLE {validate_identifier(old_parent, 'parent role name')};"
            )
        if new_parent:
            statements.append(
                f"GRANT ROLE {validate_identifier(role_name, 'role name')} "
                f"TO ROLE {validate_identifier(new_parent, 'parent role name')};"
            )
        return statements

    def preview_role_parent_change(
        self, role_name: str, new_parent_name: str | None
    ) -> Result[dict[str, Any]]:
        """Validate a parent change and describe it without changing anything."""
        try:
            current = self.role_repo.find_by_name(role_name)
            if not current:
                return Result.fail([f"Role '{role_name}' not found"])
            errors = self._parent_change_errors(current, new_parent_name)
            if errors:
                return Result.fail(errors)
            old = current.parent_role_name
            statements: list[str] = []
            if (old or None) != (new_parent_name or None):
                statements = self._parent_change_statements(
                    current.role_name, old, new_parent_name)
            return Result.ok({
                "role_name": current.role_name,
                "old_parent": old,
                "new_parent": new_parent_name,
                "unchanged": (old or None) == (new_parent_name or None),
                "provider_statements": statements,
                "provider_sync_available": self.executor is not None,
            })
        except AppError as e:
            return Result.fail([f"Failed to preview role parent change: {str(e)}"])

    def update_role_parent(
        self,
        role_name: str,
        new_parent_name: str | None,
        sync_provider: bool = False,
    ) -> Result[RoleDefinitionDTO]:
        """Update a role's parent (for hierarchy changes).

        By default only the governance record changes. With ``sync_provider``
        the old grant is revoked and the new one granted through the execution
        gateway first; the record is only written if that succeeds, and a
        failed grant restores the previous parent grant.
        """
        try:
            current = self.role_repo.find_by_name(role_name)
            if not current:
                msg = f"Role '{role_name}' not found"
                self.audit.log_failure("UPDATE_ROLE_PARENT", role_name, [msg])
                return Result.fail([msg])

            errors = self._parent_change_errors(current, new_parent_name)
            if errors:
                self.audit.log_failure("UPDATE_ROLE_PARENT_HIERARCHY", role_name, errors)
                return Result.fail(errors)

            old_parent = current.parent_role_name
            changed = (old_parent or None) != (new_parent_name or None)
            if sync_provider and changed:
                if self.executor is None:
                    msg = "No provider connection is configured, so the change cannot be synced"
                    self.audit.log_failure("UPDATE_ROLE_PARENT", role_name, [msg])
                    return Result.fail([msg])
                sync_error = self._sync_parent_grant(current.role_name, old_parent, new_parent_name)
                if sync_error:
                    self.audit.log_failure("UPDATE_ROLE_PARENT_PROVIDER", role_name, [sync_error])
                    return Result.fail([sync_error])

            saved = self.role_repo.save(replace(current, parent_role_name=new_parent_name))
            self.audit.log_success("UPDATE_ROLE_PARENT", role_name, {
                "old_parent": old_parent,
                "new_parent": new_parent_name,
                "provider_synced": bool(sync_provider and changed),
            })
            return Result.ok(saved)

        except AppError as e:
            msg = f"Failed to update role parent: {str(e)}"
            self.audit.log_failure("UPDATE_ROLE_PARENT", role_name, [msg])
            return Result.fail([msg])

    def _sync_parent_grant(
        self, role_name: str, old_parent: str | None, new_parent: str | None
    ) -> str | None:
        """Move the provider grant; returns an error message, or None on success."""
        assert self.executor is not None
        revoked = False
        if old_parent:
            if not self.executor.revoke_role_from_role(
                parent_role=old_parent, child_role=role_name
            ):
                return f"Failed to revoke {role_name} from {old_parent} in the provider"
            revoked = True
        if new_parent and not self.executor.grant_role_to_role(
            parent_role=new_parent, child_role=role_name
        ):
            if revoked and old_parent:
                self.executor.grant_role_to_role(parent_role=old_parent, child_role=role_name)
            return f"Failed to grant {role_name} to {new_parent} in the provider"
        return None

    def update_role_owner(self, role_name: str, new_owner: str) -> Result[RoleDefinitionDTO]:
        """Update a role's business owner"""
        try:
            owner = (new_owner or "").strip()
            if not owner:
                msg = "Business owner is required"
                self.audit.log_failure("UPDATE_ROLE_OWNER", role_name, [msg])
                return Result.fail([msg])
            if len(owner) > 255 or any(ch.isspace() or ord(ch) < 32 for ch in owner):
                msg = (
                    "Business owner must be a single token (e.g. an email address) "
                    "up to 255 characters"
                )
                self.audit.log_failure("UPDATE_ROLE_OWNER", role_name, [msg])
                return Result.fail([msg])

            current = self.role_repo.find_by_name(role_name)
            if not current:
                msg = f"Role '{role_name}' not found"
                self.audit.log_failure("UPDATE_ROLE_OWNER", role_name, [msg])
                return Result.fail([msg])
            if self.validator.is_protected_role(current.role_name):
                msg = f"Role '{current.role_name}' is system-protected and cannot be modified"
                self.audit.log_failure("UPDATE_ROLE_OWNER", role_name, [msg])
                return Result.fail([msg])

            saved = self.role_repo.save(replace(current, business_owner=owner))
            self.audit.log_success("UPDATE_ROLE_OWNER", role_name, {
                "old_owner": current.business_owner,
                "new_owner": owner,
            })
            return Result.ok(saved)

        except AppError as e:
            msg = f"Failed to update role owner: {str(e)}"
            self.audit.log_failure("UPDATE_ROLE_OWNER", role_name, [msg])
            return Result.fail([msg])
