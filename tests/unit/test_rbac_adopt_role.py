"""Adopting an account role records it in the control table without changing the account."""

from typing import Any

from src.domain.rbac.contracts import RoleBindingDTO, RoleDefinitionDTO
from src.domain.rbac.services import RBACService
from src.domain.rbac.validators import RBACValidator


class _Audit:
    """Audit logger fake that discards everything."""

    def log_success(self, *_args, **_kwargs):
        """Discard a success entry."""

    def log_failure(self, *_args, **_kwargs):
        """Discard a failure entry."""


class _Roles:
    """In-memory role repository."""

    def __init__(self, roles=()):
        self.roles = {r.role_name.upper(): r for r in roles}

    def find_by_name(self, name):
        """Look up a role by name."""
        return self.roles.get(name.upper())

    def find_all(self):
        """Return every stored role."""
        return list(self.roles.values())

    def save(self, role):
        """Store a role."""
        self.roles[role.role_name.upper()] = role
        return role


class _Bindings:
    """In-memory binding repository."""

    def __init__(self):
        self.saved: list[RoleBindingDTO] = []

    def save(self, binding):
        """Store a binding."""
        self.saved.append(binding)
        return binding

    def find_by_role(self, role_name):
        """Bindings stored for a role."""
        return [b for b in self.saved if b.role_name == role_name]


class _Executor:
    """Provider fake with a fixed set of roles, memberships and hierarchy. It records writes."""

    def __init__(self, roles, users=(), hierarchy=None):
        self._roles = roles
        self._users = list(users)
        self._hierarchy = hierarchy or {}
        self.writes = []

    def get_provider_roles(self):
        """Roles that exist in the account."""
        return self._roles

    def get_actual_role_hierarchy(self):
        """PARENT -> [CHILDREN]."""
        return self._hierarchy

    def get_role_users(self, _role_name):
        """Users the role is granted to."""
        return self._users

    def create_account_role(self, *args, **kwargs):
        """Adopting must never create roles."""
        self.writes.append(("create", args, kwargs))
        return True

    def grant_role_to_user(self, *args, **kwargs):
        """Adopting must never grant roles."""
        self.writes.append(("grant", args, kwargs))
        return True


def _service(executor, roles=()):
    repo, bindings = _Roles(roles), _Bindings()
    service = RBACService(
        repo, bindings, RBACValidator(repo), _Audit(), executor)  # type: ignore[arg-type]
    return service, repo, bindings


def _cast(value: Any) -> Any:
    return value


def test_adopting_records_the_role_users_and_parent_without_touching_the_account():
    """The role, its one non-system parent and its members are recorded; nothing is written."""
    executor = _Executor(
        roles=["LEGACY_ANALYST", "TEAM__LEAD"],
        users=["ADA", "BOB"],
        hierarchy={"TEAM__LEAD": ["LEGACY_ANALYST"], "SYSADMIN": ["TEAM__LEAD"]},
    )
    service, repo, bindings = _service(_cast(executor))

    result = service.adopt_role("legacy_analyst", business_owner=" owner@x.com ")

    assert result.success
    saved = repo.find_by_name("LEGACY_ANALYST")
    assert saved is not None
    assert saved.role_scope == "ACCOUNT"
    assert saved.parent_role_name == "TEAM__LEAD"
    assert saved.business_owner == "owner@x.com"
    assert [b.grantee_name for b in bindings.saved] == ["ADA", "BOB"]
    assert all(b.grantee_type == "USER" for b in bindings.saved)
    assert not executor.writes


def test_names_without_the_double_underscore_convention_can_be_adopted():
    """Existing roles keep their names, so the new-role naming rule is not applied."""
    executor = _Executor(roles=["INTERLOCK_DEPLOYER"])
    service, repo, _ = _service(_cast(executor))

    assert service.adopt_role("INTERLOCK_DEPLOYER").success
    assert repo.find_by_name("INTERLOCK_DEPLOYER") is not None


def test_user_bindings_can_be_left_out():
    """The caller can adopt the role alone and skip recording its members."""
    executor = _Executor(roles=["LEGACY_ANALYST"], users=["ADA"])
    service, _, bindings = _service(_cast(executor))

    result = service.adopt_role("LEGACY_ANALYST", import_user_bindings=False)

    assert result.success
    assert not bindings.saved


def test_a_system_parent_is_not_recorded_as_the_parent():
    """A role directly under SYSADMIN is adopted with no recorded parent."""
    executor = _Executor(roles=["LEGACY_ANALYST"], hierarchy={"SYSADMIN": ["LEGACY_ANALYST"]})
    service, repo, _ = _service(_cast(executor))

    service.adopt_role("LEGACY_ANALYST")

    saved = repo.find_by_name("LEGACY_ANALYST")
    assert saved is not None
    assert saved.parent_role_name is None


def test_system_roles_cannot_be_adopted():
    """Protected roles are refused."""
    service, repo, _ = _service(_cast(_Executor(roles=["SYSADMIN"])))

    result = service.adopt_role("SYSADMIN")

    assert not result.success
    assert result.errors is not None
    assert "system role" in result.errors[0]
    assert repo.find_by_name("SYSADMIN") is None


def test_a_role_already_in_the_control_table_is_refused():
    """Adopting twice would overwrite the owner and bindings, so it is rejected."""
    existing = RoleDefinitionDTO("LEGACY_ANALYST", "ACCOUNT", business_owner="keep@x.com")
    service, repo, _ = _service(_cast(_Executor(roles=["LEGACY_ANALYST"])), roles=[existing])

    result = service.adopt_role("LEGACY_ANALYST", business_owner="other@x.com")

    assert not result.success
    assert result.errors is not None
    assert "already in the control table" in result.errors[0]
    stored = repo.find_by_name("LEGACY_ANALYST")
    assert stored is not None
    assert stored.business_owner == "keep@x.com"


def test_a_role_that_does_not_exist_in_the_account_is_refused():
    """There is nothing to adopt if the account has no such role."""
    service, repo, _ = _service(_cast(_Executor(roles=["SOMETHING_ELSE"])))

    result = service.adopt_role("GHOST_ROLE")

    assert not result.success
    assert result.errors is not None
    assert "does not exist" in result.errors[0]
    assert repo.find_by_name("GHOST_ROLE") is None
