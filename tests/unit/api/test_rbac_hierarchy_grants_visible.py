"""The hierarchy response says when the account's role grants could not be read."""

import importlib

from src.api.v1.rbac.schemas import RoleHierarchyNode, RoleHierarchyResponse

router = importlib.import_module("src.api.v1.rbac.router")


def _node(name, children=()):
    return RoleHierarchyNode(role_name=name, role_scope="ACCOUNT", children=list(children))


def test_several_roles_with_no_links_means_the_grants_are_not_visible():
    """25 roles on one row is what the app produced before SECURITY_VIEWER was granted."""
    roots = [_node("A"), _node("B"), _node("C")]

    assert router._grants_are_visible(roots, 3) is False  # pylint: disable=protected-access


def test_a_tree_with_links_is_visible():
    """Any parent and child link proves the grants were read."""
    roots = [_node("ACCOUNTADMIN", [_node("SYSADMIN")]), _node("PUBLIC")]

    assert router._grants_are_visible(roots, 3) is True  # pylint: disable=protected-access


def test_a_single_role_is_not_reported_as_a_problem():
    """One role cannot have links, so it must not show the warning."""
    assert router._grants_are_visible([_node("ONLY")], 1) is True  # pylint: disable=protected-access
    assert router._grants_are_visible([], 0) is True  # pylint: disable=protected-access


def test_response_defaults_to_visible_for_existing_callers():
    """Clients that never set the flag keep the old behaviour."""
    assert RoleHierarchyResponse(roles=[], total_count=0).grants_visible is True
