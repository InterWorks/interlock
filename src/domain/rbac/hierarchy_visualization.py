"""Role Hierarchy Visualization - Display role relationships as tree"""

from dataclasses import dataclass, field
from typing import Any

from src.domain.core.exceptions import AppError
from src.domain.rbac.contracts import (
    RBACExecutionGateway,
    RoleDefinitionDTO,
    RoleRepository,
)


@dataclass
class HierarchyNode:
    """Node in role hierarchy tree"""
    role_name: str
    role_scope: str
    description: str = ""
    owner: str = ""
    children: list['HierarchyNode'] = field(default_factory=lambda: [])
    is_root: bool = False
    depth: int = 0  # Tree depth (0 for root, increments for descendants)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "name": self.role_name,
            "scope": self.role_scope,
            "description": self.description,
            "owner": self.owner,
            "children": [child.to_dict() for child in self.children],
            "is_root": self.is_root,
        }

    def add_child(self, child: 'HierarchyNode') -> None:
        """Add child node"""
        if child not in self.children:
            self.children.append(child)

    def get_all_descendants(self) -> list[str]:
        """Get all descendant role names"""
        descendants = [child.role_name for child in self.children]
        for child in self.children:
            descendants.extend(child.get_all_descendants())
        return descendants

    def get_depth(self) -> int:
        """Get maximum depth of subtree"""
        if not self.children:
            return 0
        return 1 + max(child.get_depth() for child in self.children)


class HierarchyVisualizationService:
    """Service for visualizing role hierarchies"""

    def __init__(
        self,
        role_repository: RoleRepository,
        executor: RBACExecutionGateway | None = None,
    ):
        """Initialize the component."""
        self.role_repo = role_repository
        self.executor = executor

    def build_hierarchy_tree(self, rbac_source: str = "CONTROL") -> list[HierarchyNode]:
        """
        Build complete role hierarchy tree (returns root nodes only).

        Args:
            rbac_source: "CONTROL" (Interlock tables), "SNOWFLAKE" (Live SF), or "HYBRID" (Both)
        """
        try:
            # Detect source and fetch roles
            extra_edges: list[tuple[str, str]] | None = None
            if rbac_source == "SNOWFLAKE":
                # Live discovery via the injected provider gateway; falls back to
                # the control layer when no gateway is available.
                all_roles, extra_edges = self._fetch_live_provider_graph()
            else:
                all_roles = self.role_repo.find_all()

            if not all_roles:
                return []

            # Create nodes for all roles
            nodes_map: dict[str, HierarchyNode] = {}
            for role in all_roles:
                node = HierarchyNode(
                    role_name=role.role_name,
                    role_scope=role.role_scope,
                    description=f"{role.role_scope} scope",
                    owner=role.business_owner or "unassigned",
                    depth=0,
                )
                nodes_map[role.role_name] = node

            # Build parent-child relationships
            # 1. Collect every (parent, child) edge. Live data supplies the full
            # grant graph (a role can have several parents); control data has one
            # parent per role.
            edges: list[tuple[str, str]] = []
            if extra_edges is not None:
                edges = list(extra_edges)
            else:
                for role in all_roles:
                    if role.parent_role_name:
                        edges.append((role.parent_role_name.upper(), role.role_name.upper()))

            child_has_parent = set()
            # Sorted so the result never depends on provider row order.
            for parent_name, current_name in sorted(set(edges)):
                # SYSTEM ROLE ANCHORING: If the parent is a system role (like SYSADMIN)
                # and NOT in our node map (e.g. from InterLock source),
                # create a virtual node for it so it appears in the tree.
                if parent_name not in nodes_map and parent_name in [
                    "SYSADMIN",
                    "SECURITYADMIN",
                    "ACCOUNTADMIN",
                    "USERADMIN",
                    "ORGADMIN",
                    "PUBLIC"]:
                    nodes_map[parent_name] = HierarchyNode(
                        role_name=parent_name,
                        role_scope="SYSTEM",
                        description="Snowflake System Role",
                        owner="Snowflake",
                        depth=0,
                    )

                if parent_name in nodes_map and current_name in nodes_map:
                    nodes_map[parent_name].add_child(nodes_map[current_name])
                    child_has_parent.add(current_name)

            # 2. Second pass: Determine roots
            # A node is only a root if NOBODY was found to be its parent.
            for node_name, node in nodes_map.items():
                if node_name not in child_has_parent:
                    node.is_root = True
                else:
                    node.is_root = False

            for node in nodes_map.values():
                node.children.sort(key=lambda n: n.role_name)

            # Calculate depths
            def set_depths(
                    node: HierarchyNode, current_depth: int = 0,
                    current_visited: set[str] | None = None):
                """Apply the set depths operation."""
                if current_visited is None:
                    current_visited = set()

                if node.role_name in current_visited:
                    return # Avoid infinite recursion on cycles

                current_visited.add(node.role_name)
                node.depth = current_depth
                for child in node.children:
                    set_depths(child, current_depth + 1, current_visited.copy())

            # Set root nodes
            root_nodes: list[HierarchyNode] = [node for node in nodes_map.values() if node.is_root]
            for root in root_nodes:
                set_depths(root)

            return sorted(root_nodes, key=lambda n: n.role_name)

        except AppError as e:
            print(f"❌ Error building hierarchy tree: {str(e)}")
            return []

    def _fetch_live_provider_graph(
        self,
    ) -> tuple[list[RoleDefinitionDTO], list[tuple[str, str]] | None]:
        """Fetch all roles and every parent->child grant live from the provider.

        Returns (roles, edges). edges is None when the control layer was used instead.
        """
        if self.executor is None:
            return self.role_repo.find_all(), None

        try:
            live_roles = self.executor.get_provider_roles()
            live_hierarchy = self.executor.get_actual_role_hierarchy()  # PARENT -> [CHILDREN]

            edges = [
                (parent.upper(), child.upper())
                for parent, children in live_hierarchy.items()
                for child in children
            ]

            roles_dto = [
                RoleDefinitionDTO(
                    role_name=role_name.upper(),
                    role_scope="ACCOUNT",  # Default for live discovery
                    parent_role_name=None,
                    business_owner=None,
                    is_enabled=True,
                )
                for role_name in sorted({r.upper() for r in live_roles})
            ]
            return roles_dto, edges
        except AppError as e:
            print(f"❌ Error fetching live provider roles: {str(e)}")
            return self.role_repo.find_all(), None

    def get_role_family(self, role_name: str) -> dict[str, Any] | None:
        """Get a role's parent chain and children (the 'family tree')"""
        try:
            role = self.role_repo.find_by_name(role_name)
            if not role:
                return None

            # Get parent chain (ancestors)
            ancestors: list[dict[str, str]] = []
            current = role
            visited: set[str] = set()
            while current and current.role_name not in visited:
                if current.parent_role_name:
                    parent = self.role_repo.find_by_name(current.parent_role_name)
                    if parent:
                        ancestors.insert(0, {
                            "name": parent.role_name,
                            "scope": parent.role_scope,
                            "owner": parent.business_owner or "unassigned",
                        })
                        current = parent
                    else:
                        break
                else:
                    break
                visited.add(current.role_name)

            # Get children (direct reports)
            all_roles = self.role_repo.find_all()
            direct_children: list[dict[str, str]] = [
                {
                    "name": r.role_name,
                    "scope": r.role_scope,
                    "owner": r.business_owner or "unassigned",
                }
                for r in all_roles
                if r.parent_role_name == role_name
            ]

            # Get all descendants
            def get_descendants(parent_name: str) -> list[str]:
                """Return get descendants."""
                descendants: list[str] = []
                all_roles = self.role_repo.find_all()
                for r in all_roles:
                    if r.parent_role_name == parent_name:
                        descendants.append(r.role_name)
                        descendants.extend(get_descendants(r.role_name))
                return descendants

            all_descendants = get_descendants(role_name)

            return {
                "role_name": role_name,
                "scope": role.role_scope,
                "owner": role.business_owner or "unassigned",
                "ancestors": ancestors,  # parent chain going up
                "direct_children": direct_children,  # direct reports
                "all_descendants": all_descendants,  # all subordinates
                "hierarchy_level": len(ancestors),  # depth from root
            }

        except AppError as e:
            print(f"❌ Error getting role family: {str(e)}")
            return None

    def get_role_lineage(self, role_name: str) -> set[str]:
        """Get full lineage (ancestors + descendants) for a role"""
        lineage = {role_name}
        family = self.get_role_family(role_name)
        if family:
            lineage.update(a["name"] for a in family.get("ancestors", []))
            lineage.update(family.get("all_descendants", []))
        return lineage

    def filter_tree_by_lineage(
            self, nodes: list[HierarchyNode], lineage: set[str]) -> list[HierarchyNode]:
        """Recursive filter to keep only lineage nodes in the display tree"""
        filtered = []
        for node in nodes:
            if node.role_name in lineage:
                # Clone node but with filtered children
                new_node = HierarchyNode(
                    role_name=node.role_name,
                    role_scope=node.role_scope,
                    description=node.description,
                    owner=node.owner,
                    depth=node.depth,
                    is_root=node.is_root
                )
                new_node.children = self.filter_tree_by_lineage(node.children, lineage)
                filtered.append(new_node)
            else:
                # Check if any descendants are in lineage
                children_lineage = self.filter_tree_by_lineage(node.children, lineage)
                if children_lineage:
                    new_node = HierarchyNode(
                        role_name=node.role_name,
                        role_scope=node.role_scope,
                        description=node.description,
                        owner=node.owner,
                        depth=node.depth,
                        is_root=node.is_root
                    )
                    new_node.children = children_lineage
                    filtered.append(new_node)
        return filtered

    def find_roles_by_object_access(
            self, object_path: str, roles: list[RoleDefinitionDTO]) -> set[str]:
        """Heuristic search for roles that might have access to an object based on name/scope"""
        if not object_path:
            return set()

        parts = object_path.upper().split('.')
        highlight_set = set()

        for role in roles:
            # Simple heuristic: if role name contains parts of the object path
            if any(p in role.role_name.upper() for p in parts if len(p) > 2):
                highlight_set.add(role.role_name)

        return highlight_set

    def get_hierarchy_stats(self) -> dict[str, Any]:
        """Get statistics about the role hierarchy"""
        try:
            all_roles = self.role_repo.find_all()
            if not all_roles:
                return {
                    "total_roles": 0,
                    "root_roles": 0,
                    "leaf_roles": 0,
                    "max_depth": 0,
                    "avg_depth": 0.0,
                }

            # Count by type
            root_count = len([r for r in all_roles if not r.parent_role_name])

            # Find leaf roles (no children)
            all_role_names: set[str] = {r.role_name for r in all_roles}
            roles_with_children: set[str] = {
                r.parent_role_name for r in all_roles if r.parent_role_name}
            leaf_count = len(all_role_names - roles_with_children)

            # Calculate depth
            tree = self.build_hierarchy_tree()
            depths: list[int] = [node.get_depth() for node in tree]
            max_depth = max(depths) if depths else 0

            return {
                "total_roles": len(all_roles),
                "root_roles": root_count,
                "leaf_roles": leaf_count,
                "max_depth": max_depth,
                "avg_depth": sum(depths) / len(depths) if depths else 0.0,
                "by_scope": self._get_roles_by_scope(all_roles),
            }

        except AppError as e:
            print(f"❌ Error calculating hierarchy stats: {str(e)}")
            return {}

    def _get_roles_by_scope(self, roles: list[RoleDefinitionDTO]) -> dict[str, int]:
        """Count roles by scope"""
        by_scope: dict[str, int] = {}
        for role in roles:
            by_scope[role.role_scope] = by_scope.get(role.role_scope, 0) + 1
        return by_scope

    def generate_mermaid_graph(self) -> str:
        """Generate Mermaid graph syntax for role hierarchy"""
        try:
            tree = self.build_hierarchy_tree()
            lines: list[str] = ["graph TD"]

            def add_node(node: HierarchyNode, parent_id: str | None = None) -> None:
                """Apply the add node operation."""
                node_id = f"N_{node.role_name.replace('_', '')}"
                # Add node with scope indicator
                scope_icon = {
                    "ACCOUNT": "👤", "DATABASE": "🗄️", "SCHEMA": "📁"}.get(node.role_scope, "")
                lines.append(f'{node_id}["{scope_icon} {node.role_name}"]')

                # Add edge from parent
                if parent_id:
                    lines.append(f"{parent_id} --> {node_id}")

                # Recursively add children
                for child in node.children:
                    add_node(child, node_id)

            for root in tree:
                add_node(root)

            return "\n".join(lines)

        except AppError as e:
            print(f"❌ Error generating Mermaid graph: {str(e)}")
            return ""

    def find_circular_dependencies(self) -> list[str]:
        """Find Any circular dependencies in the hierarchy (should never exist)"""
        try:
            issues: list[str] = []
            all_roles = self.role_repo.find_all()

            for role in all_roles:
                visited: set[str] = set()
                current = role
                path = [role.role_name]

                while current.parent_role_name:
                    if current.parent_role_name in visited:
                        # Found a cycle
                        cycle_start = path.index(current.parent_role_name)
                        cycle = " → ".join(path[cycle_start:] + [current.parent_role_name])
                        issues.append(f"🔴 Circular dependency: {cycle}")
                        break

                    visited.add(current.parent_role_name)
                    parent = self.role_repo.find_by_name(current.parent_role_name)
                    if not parent:
                        break
                    current = parent
                    path.append(current.role_name)

            return issues

        except AppError as e:
            print(f"❌ Error finding circular dependencies: {str(e)}")
            return []

    def search_hierarchy(self, search_term: str) -> list[dict[str, Any]]:
        """Search for roles in the hierarchy"""
        try:
            all_roles = self.role_repo.find_all()
            search_lower = search_term.lower()

            results: list[dict[str, Any]] = [
                {
                    "name": role.role_name,
                    "scope": role.role_scope,
                    "owner": role.business_owner or "unassigned",
                    "parent": role.parent_role_name or "root",
                    "match_type": self._get_match_type(role, search_lower),
                }
                for role in all_roles
                if search_lower in role.role_name.lower() or
                   search_lower in (role.business_owner or "").lower()
            ]

            return sorted(results, key=lambda r: r["name"])

        except AppError as e:
            print(f"❌ Error searching hierarchy: {str(e)}")
            return []

    def _get_match_type(self, role: RoleDefinitionDTO, search_term: str) -> str:

        """Determine what part of the role matched the search"""
        if search_term in role.role_name.lower():
            return "name"
        elif search_term in (role.business_owner or "").lower():
            return "owner"
        return "other"
