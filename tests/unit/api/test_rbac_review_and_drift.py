"""Reviewing an account role, and the drift list the Reconciliation tab shows."""

import asyncio
import importlib
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from src.domain.core.contracts import Result
from src.domain.rbac.contracts import RoleDefinitionDTO
from src.domain.rbac.role_grants_service import GrantInfo, RoleGrants

router = importlib.import_module("src.api.v1.rbac.router")


def _node(name):
    return SimpleNamespace(role_name=name, children=[])


class _Hierarchy:
    """Hierarchy service fake returning a fixed set of live roles."""

    def __init__(self, names):
        self._names = names

    def build_hierarchy_tree(self, rbac_source="CONTROL"):
        """Return one root node per live role."""
        assert rbac_source == "SNOWFLAKE"
        return [_node(n) for n in self._names]

    def get_hierarchy(self):
        """Unused; present so the fake has a second public method."""
        return []


class _Rbac:
    """RBAC service fake with a control table, live users and a protected-role rule."""

    def __init__(self, control=(), users=()):
        self.role_repo = SimpleNamespace(find_all=lambda: list(control))
        self._control = {r.role_name: r for r in control}
        self._users = list(users)

    def get_role(self, name):
        """Control-table lookup wrapped in a Result."""
        return Result.ok(self._control.get(name))

    def get_live_role_users(self, _name):
        """Users the role is granted to."""
        return self._users

    def is_protected_role(self, name):
        """Only SYSADMIN is protected in this fake."""
        return name == "SYSADMIN"


class _Grants:
    """Role grants service fake."""

    def __init__(self, result):
        self._result = result

    def get_role_grants(self, _name):
        """Return the prepared result."""
        return self._result

    def list_grants(self):
        """Unused; present so the fake has a second public method."""
        return []


def _run(coro):
    return asyncio.run(coro)


def test_drift_items_carry_the_fields_the_reconciliation_tab_reads():
    """Extra and missing roles come with id, type, description and a remediation hint."""
    control = [RoleDefinitionDTO("CTRL__ONLY", "ACCOUNT"), RoleDefinitionDTO("BOTH__X", "ACCOUNT")]
    response = _run(router.get_reconciliation_drift(
        _Hierarchy(["BOTH__X", "LEGACY_ROLE", "SYSADMIN"]),  # type: ignore[arg-type]
        _Rbac(control)))
    by_role = {item.role_name: item for item in response.drift_items}

    extra = by_role["LEGACY_ROLE"]
    assert extra.type == "extra_role"
    assert extra.id == "extra_role:LEGACY_ROLE"
    assert "not in the control table" in extra.description
    assert "add it to the control table" in extra.remediation_action

    missing = by_role["CTRL__ONLY"]
    assert missing.type == "missing_role"
    assert "SYSADMIN" not in by_role  # system roles are never drift


def test_review_shows_grants_parents_children_and_users_for_an_unmanaged_role():
    """A role that is not in the control table can still be reviewed in full."""
    grants = RoleGrants(
        role_name="LEGACY_ROLE",
        grants=[GrantInfo("SELECT", "TABLE", "DB.SCH.T", with_grant_option=True)],
        parents=["TEAM__LEAD"],
        children=["KID__ONE", "KID__TWO"],
    )

    review = _run(router.review_role(
        "legacy_role", _Rbac(users=["ADA"]), _Grants(Result.ok(grants))))  # type: ignore[arg-type]

    assert review.role_name == "LEGACY_ROLE"
    assert review.in_control_table is False
    assert review.parent_roles == ["TEAM__LEAD"]
    assert review.child_roles == ["KID__ONE", "KID__TWO"]
    assert review.users == ["ADA"]
    assert review.grants[0].privilege == "SELECT"
    assert review.grants[0].with_grant_option is True


def test_review_reports_a_managed_role_as_in_the_control_table():
    """The review says when the role is already recorded, and who owns it."""
    control = [RoleDefinitionDTO("OWNED__ROLE", "ACCOUNT", business_owner="o@x.com")]
    grants = RoleGrants(role_name="OWNED__ROLE", grants=[], parents=[], children=[])

    review = _run(router.review_role(
        "OWNED__ROLE", _Rbac(control), _Grants(Result.ok(grants))))  # type: ignore[arg-type]

    assert review.in_control_table is True
    assert review.business_owner == "o@x.com"


def test_review_of_a_role_that_does_not_exist_is_a_404():
    """An unknown role is reported as not found rather than an empty review."""
    failure: Any = Result.fail(["Role 'GHOST' not found"])

    with pytest.raises(HTTPException) as caught:
        _run(router.review_role("GHOST", _Rbac(), _Grants(failure)))  # type: ignore[arg-type]

    assert caught.value.status_code == 404
