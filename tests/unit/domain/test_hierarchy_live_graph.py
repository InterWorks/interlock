"""Live role hierarchy must be deterministic and keep every parent of a role."""

import random
from unittest.mock import MagicMock

from src.domain.rbac.hierarchy_visualization import HierarchyVisualizationService


def _service(roles, hierarchy):
    executor = MagicMock()
    executor.get_provider_roles.return_value = roles
    executor.get_actual_role_hierarchy.return_value = hierarchy
    return HierarchyVisualizationService(MagicMock(), executor)


def _shape(nodes):
    return [(n.role_name, _shape(n.children)) for n in nodes]


def test_role_with_two_parents_appears_under_both():
    """Test that a role with two parents appears under both parents in the hierarchy."""
    svc = _service(["A", "B", "C"], {"A": ["C"], "B": ["C"]})
    roots = svc.build_hierarchy_tree("SNOWFLAKE")
    assert _shape(roots) == [("A", [("C", [])]), ("B", [("C", [])])]


def test_output_independent_of_provider_ordering():
    """Test that the output hierarchy is independent of the order of roles and grants."""
    roles = ["R1", "R2", "R3", "R4", "R5"]
    grants = [("R1", "R3"), ("R2", "R3"), ("R1", "R4"), ("R3", "R5"), ("R2", "R5")]
    shapes = set()
    for seed in range(20):
        rnd = random.Random(seed)
        rs = roles[:]
        gs = grants[:]
        rnd.shuffle(rs)
        rnd.shuffle(gs)
        hierarchy: dict[str, list[str]] = {}
        for p, c in gs:
            hierarchy.setdefault(p, []).append(c)
        shapes.add(repr(_shape(_service(rs, hierarchy).build_hierarchy_tree("SNOWFLAKE"))))
    assert len(shapes) == 1
