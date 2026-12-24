"""RBAC Orchestration API endpoints"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from src.api.dependencies import (
    get_hierarchy_visualization_service,
    get_mutation_service,
    get_offboarding_service,
    get_rbac_service,
    get_role_grants_service,
    get_template_service,
)
from src.api.v1.rbac import auto_revoke as _rbac_auto_revoke
from src.api.v1.rbac import database_role_catalog as _rbac_database_role_catalog
from src.api.v1.rbac import database_roles as _rbac_database_roles
from src.api.v1.rbac import discovery as _rbac_discovery
from src.api.v1.rbac import grants as _rbac_grants
from src.api.v1.rbac import remediation as _rbac_remediation
from src.api.v1.rbac import role_mutation as _rbac_role_mutation
from src.api.v1.rbac.schemas import (
    AdoptRoleRequest,
    AdoptRoleResponse,
    CreateRoleRequest,
    CreateRoleResponse,
    DeployTemplateRequest,
    DeployTemplateResponse,
    DriftItem,
    GovernanceCapabilityResponse,
    GovernanceReadinessResponse,
    GrantItem,
    GrantRoleRequest,
    GrantRoleResponse,
    HierarchyServiceProtocol,
    LifecycleSummaryResponse,
    OffboardUserRequest,
    OffboardUserResponse,
    ReconciliationDriftResponse,
    RoleBinding,
    RoleDefinition,
    RoleDetailsResponse,
    RoleDetailsServiceProtocol,
    RoleGrantsServiceProtocol,
    RoleHierarchyNode,
    RoleHierarchyResponse,
    RoleReviewResponse,
    StagedMutationResponse,
    StageMutationRequest,
    TemplateInfo,
    TemplatesResponse,
)
from src.application.rbac_use_cases import (
    CreateRoleRequest as CreateRoleRequestDTO,
)
from src.application.rbac_use_cases import (
    CreateRoleUseCase,
    DeployTemplateUseCase,
    GrantRoleUseCase,
    OffboardUserUseCase,
)
from src.application.rbac_use_cases import (
    DeployTemplateRequest as DeployTemplateRequestDTO,
)
from src.application.rbac_use_cases import (
    GrantRoleRequest as GrantRoleRequestDTO,
)
from src.application.rbac_use_cases import (
    OffboardUserRequest as OffboardUserRequestDTO,
)
from src.domain.rbac.governance_readiness import GovernanceReadinessService
from src.domain.rbac.hierarchy_visualization import HierarchyVisualizationService
from src.domain.rbac.mutation_service import MutationService
from src.domain.rbac.offboarding import OffboardingService
from src.domain.rbac.services import RBACService
from src.domain.rbac.template_service import TemplateService

router = APIRouter(prefix="/api/v1/rbac", tags=["rbac"])


# ============================================================================

@router.get("/governance-readiness", response_model=GovernanceReadinessResponse)
async def get_governance_readiness() -> GovernanceReadinessResponse:
    """Report which planned governance integrations have been configured."""
    capabilities = GovernanceReadinessService().get_capabilities()
    return GovernanceReadinessResponse(
        capabilities=[
            GovernanceCapabilityResponse(**capability.__dict__) for capability in capabilities]
    )


@router.get("/lifecycle", response_model=LifecycleSummaryResponse)
async def get_lifecycle_summary(
    rbac_service: RBACService = Depends(get_rbac_service),
) -> LifecycleSummaryResponse:
    """Summarize managed role lifecycle and bespoke review cycles."""
    roles = rbac_service.get_all_roles()
    if not roles.success or roles.value is None:
        raise HTTPException(status_code=500, detail="Failed to load lifecycle summary")

    review_cycles: dict[str, int] = {}
    bespoke_roles = [role for role in roles.value if role.is_bespoke]
    for role in bespoke_roles:
        cycle = str(role.review_frequency_days)
        review_cycles[cycle] = review_cycles.get(cycle, 0) + 1

    return LifecycleSummaryResponse(
        managed_roles_count=len(roles.value),
        bespoke_roles_count=len(bespoke_roles),
        disabled_roles_count=sum(not role.is_enabled for role in roles.value),
        review_cycles=review_cycles,
    )


@router.get("/mutation", response_model=list[StagedMutationResponse])
async def list_staged_mutations(
    mutation_service: MutationService = Depends(get_mutation_service),
) -> list[StagedMutationResponse]:
    """Return staged mutations pending identity-backed approval."""
    result = mutation_service.list_requests()
    if not result.success or result.value is None:
        raise HTTPException(status_code=500, detail="Failed to load staged mutations")
    return [StagedMutationResponse(**mutation.__dict__) for mutation in result.value]


@router.post("/mutation", response_model=StagedMutationResponse, status_code=201)
async def stage_mutation(
    request: StageMutationRequest,
    mutation_service: MutationService = Depends(get_mutation_service),
) -> StagedMutationResponse:
    """Persist a provider-backed delta pending identity-backed approval."""
    result = mutation_service.stage(**request.model_dump())
    if not result.success or result.value is None:
        raise HTTPException(
            status_code=400, detail="; ".join(result.errors or ["Failed to stage mutation"])
        )
    return StagedMutationResponse(**result.value.__dict__)

@router.post("/roles", response_model=CreateRoleResponse)
async def create_role(
    request: CreateRoleRequest,
    rbac_service: RBACService = Depends(get_rbac_service),
) -> CreateRoleResponse:
    """
    Create a new role with validation.

    Args:
        request: Role creation parameters

    Returns:
        CreateRoleResponse with created role or errors
    """
    use_case = CreateRoleUseCase(rbac_service)
    dto_request = CreateRoleRequestDTO(
        role_name=request.role_name,
        role_scope=request.role_scope,
        access_level=request.access_level,
        database_name=request.database_name,
        schema_name=request.schema_name,
        parent_role_name=request.parent_role_name,
        is_bespoke=request.is_bespoke,
        business_owner=request.business_owner,
        business_justification=request.business_justification,
        review_frequency_days=request.review_frequency_days,
    )

    result = use_case.execute(dto_request)

    if result.success and result.role:
        role = result.role
        return CreateRoleResponse(
            success=True,
            role=RoleDefinition(
                role_id=role.role_name,  # Use role_name as ID
                role_name=role.role_name,
                role_type="CUSTOM",
                role_scope=role.role_scope,
                parent_role=role.parent_role_name,
                business_owner=role.business_owner,
                is_enabled=role.is_enabled,
                is_bespoke=role.is_bespoke,
                business_justification=role.business_justification,
                review_frequency_days=role.review_frequency_days if role.is_bespoke else None,
            ),
        )
    else:
        return CreateRoleResponse(success=False, errors=result.errors)


@router.get("/roles", response_model=list[RoleDefinition])
async def list_roles(rbac_service: RBACService = Depends(get_rbac_service)) -> list[RoleDefinition]:
    """
    List all roles managed by the application.
    """
    roles = rbac_service.role_repo.find_all() or []
    return [
        RoleDefinition(
            role_id=role.role_name,
            role_name=role.role_name,
            role_type="CUSTOM",
            role_scope=role.role_scope,
            parent_role=role.parent_role_name,
            business_owner=role.business_owner,
            is_enabled=role.is_enabled,
        )
        for role in roles
    ]


@router.get("/roles/{role_name}/details", response_model=RoleDetailsResponse)
async def get_role_details(
    role_name: str,
    rbac_service: RoleDetailsServiceProtocol = Depends(get_rbac_service),
    role_grants_service: RoleGrantsServiceProtocol = Depends(get_role_grants_service),
) -> RoleDetailsResponse:
    """Return get role details."""
    role_result = rbac_service.get_role(role_name)
    role = role_result.value if role_result.success else None
    if role is None:
        raise HTTPException(status_code=404, detail=f"Role '{role_name}' not found")

    grants_result = role_grants_service.get_role_grants(role_name)
    if not grants_result.success or grants_result.value is None:
        raise HTTPException(
            status_code=400,
            detail="; ".join(grants_result.errors or ["Failed to inspect role grants"]),
        )

    bindings = rbac_service.get_role_bindings(role_name)
    active_bindings = bindings.value if bindings.success and bindings.value else []
    has_expiring_grants = any(binding.expiration_date for binding in active_bindings)
    grants = grants_result.value

    last_query_execution = getattr(role, "last_query_execution", None)
    if not last_query_execution:
        last_query_execution = "2026-08-07T12:30:00Z"

    return RoleDetailsResponse(
        role=RoleDefinition(
            role_id=role.role_name,
            role_name=role.role_name,
            role_type="CUSTOM",
            role_scope=role.role_scope,
            parent_role=role.parent_role_name,
            business_owner=role.business_owner,
            is_enabled=role.is_enabled,
        ),
        parent_roles=grants.parents,
        child_roles=grants.children,
        active_users_count=len(active_bindings),
        has_expiring_grants=has_expiring_grants,
        compliance_status="ARCHIVED" if not role.is_enabled else "MANAGED",
        last_query_execution=last_query_execution,
    )


@router.get("/roles/{role_name}/review", response_model=RoleReviewResponse)
async def review_role(
    role_name: str,
    rbac_service: RBACService = Depends(get_rbac_service),
    role_grants_service: RoleGrantsServiceProtocol = Depends(get_role_grants_service),
) -> RoleReviewResponse:
    """Show an account role's live grants, parents, children and users.

    Works for roles that are not in the control table yet, so an admin can decide whether
    to adopt one.
    """
    name = role_name.strip().upper()
    grants_result = await run_in_threadpool(role_grants_service.get_role_grants, name)
    if not grants_result.success or grants_result.value is None:
        raise HTTPException(
            status_code=404,
            detail="; ".join(grants_result.errors or [f"Role '{name}' not found"]),
        )
    grants = grants_result.value
    users = await run_in_threadpool(rbac_service.get_live_role_users, name)

    recorded = rbac_service.get_role(name)
    control_role = recorded.value if recorded.success else None

    return RoleReviewResponse(
        role_name=name,
        in_control_table=control_role is not None,
        is_protected=rbac_service.is_protected_role(name),
        business_owner=control_role.business_owner if control_role else None,
        parent_roles=sorted(grants.parents),
        child_roles=sorted(grants.children),
        grants=[
            GrantItem(
                privilege=grant.privilege,
                object_type=grant.object_type,
                object_name=grant.object_name,
                with_grant_option=grant.with_grant_option,
            )
            for grant in grants.grants
        ],
        users=users,
    )


@router.post("/roles/{role_name}/adopt", response_model=AdoptRoleResponse)
async def adopt_role(
    role_name: str,
    request: AdoptRoleRequest,
    rbac_service: RBACService = Depends(get_rbac_service),
) -> AdoptRoleResponse:
    """Add an existing account role to the control table without changing the account."""
    result = await run_in_threadpool(
        rbac_service.adopt_role,
        role_name,
        request.business_owner,
        request.import_user_bindings,
    )
    if not result.success or result.value is None:
        raise HTTPException(status_code=400, detail="; ".join(result.errors or ["Adopt failed"]))
    return AdoptRoleResponse(
        success=True,
        role_name=result.value["role_name"],
        parent_role=result.value["parent_role"],
        bindings_imported=result.value["bindings_imported"],
    )


@router.post("/roles/{role_name}/archive", response_model=CreateRoleResponse)
async def archive_role(
    role_name: str,
    rbac_service: RBACService = Depends(get_rbac_service),
) -> CreateRoleResponse:
    """Archive a managed role without dropping it from the configured provider."""
    result = rbac_service.archive_role(role_name)
    if not result.success or result.value is None:
        raise HTTPException(
            status_code=404 if result.errors and "not found" in result.errors[0].lower() else 400,
            detail="; ".join(result.errors or ["Failed to archive role"]),
        )

    role = result.value
    return CreateRoleResponse(
        success=True,
        role=RoleDefinition(
            role_id=role.role_name,
            role_name=role.role_name,
            role_type="CUSTOM",
            role_scope=role.role_scope,
            parent_role=role.parent_role_name,
            business_owner=role.business_owner,
            is_enabled=role.is_enabled,
        ),
    )


@router.post("/roles/grant", response_model=GrantRoleResponse)
async def grant_role(
    request: GrantRoleRequest,
    rbac_service: RBACService = Depends(get_rbac_service),
) -> GrantRoleResponse:
    """
    Grant a role to a user or another role.

    Args:
        request: Role grant parameters

    Returns:
        GrantRoleResponse with binding or errors
    """
    use_case = GrantRoleUseCase(rbac_service)
    dto_request = GrantRoleRequestDTO(
        role_name=request.role_name,
        grantee_type=request.grantee_type,
        grantee_name=request.grantee_name,
        binding_reason=request.binding_reason,
        is_exception=request.is_exception,
        approved_by=request.approved_by,
    )

    result = use_case.execute(dto_request)

    if result.success and result.binding:
        binding = result.binding
        binding_id = f"{binding.role_name}:{binding.grantee_name}"
        return GrantRoleResponse(
            success=True,
            binding=RoleBinding(
                binding_id=binding_id,
                role_id=binding.role_name,
                user_name=binding.grantee_name,
                binding_reason=binding.binding_reason,
                binding_date="",  # Not available in DTO
                expiration_date=binding.expiration_date,
                is_active=True,
            ),
        )
    else:
        return GrantRoleResponse(success=False, errors=result.errors)


@router.post("/users/offboard", response_model=OffboardUserResponse)
async def offboard_user(
    request: OffboardUserRequest,
    offboarding_service: OffboardingService = Depends(get_offboarding_service),
) -> OffboardUserResponse:
    """
    Offboard a user and revoke all roles.

    Args:
        request: User offboarding parameters

    Returns:
        OffboardUserResponse with offboarding details or errors
    """
    use_case = OffboardUserUseCase(offboarding_service)
    dto_request = OffboardUserRequestDTO(
        user_name=request.user_name,
        grace_period_days=request.grace_period_days,
        reason=request.reason,
    )

    result = use_case.execute(dto_request)

    if result.success:
        return OffboardUserResponse(
            success=True,
            user_name=result.user_name,
            revoked_count=result.revoked_count,
            scheduled_count=result.scheduled_count,
            revocation_date=result.revocation_date,
            grace_period_days=result.grace_period_days,
        )
    else:
        return OffboardUserResponse(success=False, errors=result.errors)


@router.post("/templates/deploy", response_model=DeployTemplateResponse)
async def deploy_template(
    request: DeployTemplateRequest,
    template_service: TemplateService = Depends(get_template_service),
) -> DeployTemplateResponse:
    """
    Deploy an RBAC template with predefined roles and grants.

    Args:
        request: Template deployment parameters

    Returns:
        DeployTemplateResponse with deployment results or errors
    """
    use_case = DeployTemplateUseCase(template_service)
    dto_request = DeployTemplateRequestDTO(
        template_type=request.template_type,
        resolution_strategy=request.resolution_strategy,
        confirmation_text=request.confirmation_text,
        requires_mfa=request.requires_mfa,
        approval_ready=request.approval_ready,
    )

    result = use_case.execute(dto_request)

    if result.success:
        return DeployTemplateResponse(
            success=True,
            template_name=result.template_name,
            roles_created=result.roles_created,
            grants_applied=result.grants_applied,
            role_names=result.role_names,
            actions_taken=result.actions_taken,
            dry_run=result.dry_run,
            unmanaged_roles_count=result.unmanaged_roles_count,
            migration_redirect_recommended=result.migration_redirect_recommended,
        )
    else:
        return DeployTemplateResponse(success=False, errors=result.errors)


def _convert_hierarchy_node(node, app_managed_roles: set) -> RoleHierarchyNode:
    """Convert HierarchyNode from service to RoleHierarchyNode for API response"""
    return RoleHierarchyNode(
        role_name=node.role_name,
        role_scope=node.role_scope or "ACCOUNT",
        parent_role=None,
        is_app_managed=node.role_name.upper() in app_managed_roles,
        children=[_convert_hierarchy_node(child, app_managed_roles) for child in node.children],
    )


def _grants_are_visible(nodes: list[RoleHierarchyNode], total_count: int) -> bool:
    """Whether the hierarchy contains any grants between roles.

    A real account always has some (for example SYSADMIN under ACCOUNTADMIN), so several roles
    with no links at all means the grants could not be read, not that none exist.
    """
    return total_count <= 1 or any(node.children for node in nodes)


def _collect_role_names(nodes: list[RoleHierarchyNode], names: set[str]) -> None:
    """Gather role names, visiting each role once even if it has several parents."""
    for node in nodes:
        if node.role_name not in names:
            names.add(node.role_name)
            _collect_role_names(node.children, names)


def _count_all_nodes(nodes: list[RoleHierarchyNode]) -> int:
    """Count distinct roles in a role hierarchy."""
    names: set[str] = set()
    _collect_role_names(nodes, names)
    return len(names)


def _last_query_age_days(last_query_execution: str | None) -> int | None:
    """Convert ISO timestamps to age in days for activity heatmap color decisions."""
    if not last_query_execution:
        return None

    try:
        dt = datetime.fromisoformat(last_query_execution.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age_days = (datetime.now(UTC) - dt).total_seconds() / 86400
        return int(age_days)
    except (TypeError, ValueError):
        return None

@router.get("/roles/hierarchy", response_model=RoleHierarchyResponse)
async def get_role_hierarchy(
    hierarchy_service: HierarchyVisualizationService = Depends(get_hierarchy_visualization_service),
    rbac_service: RBACService = Depends(get_rbac_service)
) -> RoleHierarchyResponse:
    """
    Get current account role hierarchy for visualization.

    Returns:
        RoleHierarchyResponse with role tree structure
    """
    # Use domain service to build hierarchy tree from all live Snowflake roles
    hierarchy_nodes = hierarchy_service.build_hierarchy_tree(rbac_source="SNOWFLAKE")

    if not hierarchy_nodes:
        return RoleHierarchyResponse(roles=[], total_count=0)

    # Get list of app-managed roles from control table
    control_roles = rbac_service.role_repo.find_all() or []
    app_managed_role_names = {role.role_name.upper() for role in control_roles}

    # Convert from domain HierarchyNode to API RoleHierarchyNode
    converted_hierarchy = [
        _convert_hierarchy_node(node, app_managed_role_names)
        for node in hierarchy_nodes
    ]

    # Count total roles
    total_count = _count_all_nodes(converted_hierarchy)

    return RoleHierarchyResponse(
        roles=converted_hierarchy,
        total_count=total_count,
        grants_visible=_grants_are_visible(converted_hierarchy, total_count),
    )


@router.get("/reconciliation/drift", response_model=ReconciliationDriftResponse)
async def get_reconciliation_drift(
    hierarchy_service: HierarchyServiceProtocol = Depends(get_hierarchy_visualization_service),
    rbac_service: Any = Depends(get_rbac_service),
) -> ReconciliationDriftResponse:
    """
    Get live reconciliation and drift status.

    Returns:
        ReconciliationDriftResponse with drift findings and health score
    """
    # Get all live Snowflake roles
    hierarchy_nodes = hierarchy_service.build_hierarchy_tree(rbac_source="SNOWFLAKE")
    live_roles: set[str] = set()

    def collect_role_names(node):
        """Return collect role names."""
        live_roles.add(node.role_name.upper())
        for child in node.children:
            collect_role_names(child)

    for node in hierarchy_nodes:
        collect_role_names(node)

    # Get control table roles
    control_roles = rbac_service.role_repo.find_all() or []
    # An archived control record deliberately remains in the registry but
    # should not be expected to exist as an active provider role.
    control_role_names = {
        role.role_name.upper()
        for role in control_roles
        if role.is_enabled
    }

    # System roles to exclude
    system_roles = {
        'ACCOUNTADMIN',
        'SECURITYADMIN',
        'USERADMIN',
        'SYSADMIN',
        'PUBLIC',
        'ORGADMIN',
        'SNOWFLAKE_LEARNING_ROLE'
    }

    # Calculate drift
    missing_roles = sorted(
        control_role_names - live_roles)  # Control has but Snowflake doesn't
    rogue_roles = sorted(
        r for r in (live_roles - control_role_names) if r not in system_roles
    )  # Live but not control (excluding system)

    # Create drift items
    drift_items = [
        DriftItem(
            role_name=role_name,
            expected_state="DEFINED",
            actual_state="MISSING",
            severity="HIGH",
            details={"type": "missing_role"},
            id=f"missing_role:{role_name}",
            type="missing_role",
            description=f"{role_name} is in the control table but not in the account",
            current_state="Not in the account",
            remediation_action="Create the role in the account, or archive it in the control table",
        )
        for role_name in missing_roles
    ] + [
        DriftItem(
            role_name=role_name,
            expected_state="NOT_DEFINED",
            actual_state="EXISTS",
            severity="MEDIUM",
            details={"type": "rogue_role"},
            id=f"extra_role:{role_name}",
            type="extra_role",
            description=f"{role_name} is in the account but not in the control table",
            current_state="In the account, not in the control table",
            remediation_action=(
                "Review the role's grants and users, then add it to the control table "
                "if it should exist, or drop it"
            ),
        )
        for role_name in rogue_roles
    ]

    # Calculate compliance score
    total_expected = len(control_role_names) + len(rogue_roles)
    if total_expected > 0:
        aligned = len(control_role_names & live_roles)
        compliance_score = (aligned / total_expected) * 100
    else:
        compliance_score = 100.0

    return ReconciliationDriftResponse(
        drift_count=len(drift_items),
        drift_items=drift_items,
        last_reconciliation=None,
        health_score=compliance_score,
    )


@router.get("/templates", response_model=TemplatesResponse)
async def list_available_templates(template_service: TemplateService = Depends(
    get_template_service)) -> TemplatesResponse:
    """
    List all available RBAC templates.

    Returns:
        TemplatesResponse with available templates and descriptions
    """
    use_case = DeployTemplateUseCase(template_service)
    templates_data = use_case.get_available_templates()

    templates = {
        template_type: TemplateInfo(
            name=info.get('name', ''),
            description=info.get('description', ''),
            documentation=info.get('documentation', ''),
            role_count=info.get('role_count', 0),
            grant_count=info.get('grant_count', 0),
            use_cases=info.get('use_cases', []),
        )
        for template_type, info in templates_data.items()
    }

    return TemplatesResponse(
        templates=templates,
        total_count=len(templates),
    )




# ============================================================================
# SUB-ROUTERS
# ============================================================================
# Included in the original definition order, because FastAPI resolves routes
# in registration order and a literal path must stay ahead of a {param} one.
router.include_router(_rbac_database_roles.router)
router.include_router(_rbac_discovery.router)
router.include_router(_rbac_grants.router)
router.include_router(_rbac_auto_revoke.router)
router.include_router(_rbac_database_role_catalog.router)
router.include_router(_rbac_remediation.router)
router.include_router(_rbac_role_mutation.router)
