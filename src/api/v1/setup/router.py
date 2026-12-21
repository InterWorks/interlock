"""Setup API endpoints for database and schema initialization"""

from typing import Any, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from src.api.dependencies import get_setup_service
from src.infrastructure.ports.setup_service import SetupServiceProtocol
from src.infrastructure.provider_config import PROVIDER_DISPLAY_NAMES, resolve_provider

router = APIRouter(prefix="/api/v1/setup", tags=["setup"])


# ============================================================================
# PYDANTIC SCHEMAS
# ============================================================================

class SetupStageStatus(BaseModel):
    """Status of a single setup stage"""
    complete: bool
    message: str
    account: str | None = None
    database: str | None = None
    schema_name: str | None = None
    tables_found: int | None = None
    tables_expected: int | None = None
    account_metadata: bool | None = None
    governance_admin: bool | None = None
    invalid_tables: list[str] | None = None


class SetupStatusResponse(BaseModel):
    """Complete setup status with all stages"""
    stage_1: SetupStageStatus
    stage_2: SetupStageStatus
    stage_3: SetupStageStatus
    stage_4: SetupStageStatus
    overall_complete: bool
    completion_pct: int


class OperationResponse(BaseModel):
    """Response for setup operations"""
    success: bool
    message: str


class EnvironmentInfo(BaseModel):
    """Current Snowflake environment information"""
    account: str | None = None
    role: str | None = None
    warehouse: str | None = None
    database: str | None = None
    user: str | None = None


class WarehouseInfo(BaseModel):
    """Warehouse information"""
    name: str | None = None
    type: str | None = None
    size: str | None = None
    state: str | None = None


class DatabaseInfo(BaseModel):
    """Database information"""
    name: str | None = None
    type: str | None = None
    owner: str | None = None


class ProviderInfo(BaseModel):
    """Which database provider the backend is running against"""
    name: str
    display_name: str


class EnvironmentMetadataResponse(BaseModel):
    """Complete environment metadata response"""
    provider: ProviderInfo | None = None
    environment: EnvironmentInfo | None = None
    warehouses: list[WarehouseInfo] = []
    databases: list[DatabaseInfo] = []
    error: str | None = None


class RefreshResponse(BaseModel):
    """Response for cache refresh operation"""
    success: bool
    message: str
    cleared_items: int


ModelT = TypeVar("ModelT", bound=BaseModel)


def _as_model(model: type[ModelT], item: Any) -> ModelT:
    """Build a model from either a metadata dict or a bare name string.

    Providers may return simple name lists (e.g. SHOW WAREHOUSES reduced to names)
    or richer dicts; accept both so the response shape stays stable.
    """
    if isinstance(item, dict):
        return model(**item)
    return model(name=str(item))


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get("/status", response_model=SetupStatusResponse)
async def get_setup_status(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> SetupStatusResponse:
    """
    Check all setup stages and return completion status.

    Returns:
        SetupStatusResponse with status of all 4 stages and overall completion percentage
    """
    # Blocking Snowflake calls: run them off the event loop so other requests are not held up.
    status = await run_in_threadpool(service.check_all_stages)

    return SetupStatusResponse(
        stage_1=SetupStageStatus(**status['stage_1']),
        stage_2=SetupStageStatus(**status['stage_2']),
        stage_3=SetupStageStatus(**status['stage_3']),
        stage_4=SetupStageStatus(**status['stage_4']),
        overall_complete=status['overall_complete'],
        completion_pct=status['completion_pct'],
    )


@router.post("/stage-2/database", response_model=OperationResponse)
async def create_database(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> OperationResponse:
    """
    Create the control database and schema.

    Returns:
        OperationResponse with success status and message
    """
    success, message = service.create_database_and_schema()

    if not success:
        raise HTTPException(status_code=400, detail=message)

    return OperationResponse(success=True, message=message)


@router.post("/stage-3/control-tables", response_model=OperationResponse)
async def create_control_tables(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> OperationResponse:
    """
    Create all required control tables.

    Returns:
        OperationResponse with success status and message
    """
    success, message = await run_in_threadpool(service.create_control_tables)

    if not success:
        raise HTTPException(status_code=400, detail=message)

    return OperationResponse(success=True, message=message)


@router.post("/permissions/verify", response_model=OperationResponse)
async def verify_permissions(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> OperationResponse:
    """
    Verify that all required permissions are granted.

    Returns:
        OperationResponse with success status and message
    """
    status = service.check_permissions()

    if not status['complete']:
        raise HTTPException(status_code=400, detail=status['message'])

    return OperationResponse(success=True, message=status['message'])


@router.get("/environment", response_model=EnvironmentMetadataResponse)
async def get_environment(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> EnvironmentMetadataResponse:
    """
    Get current environment metadata including provider, account, role, warehouse and database info.

    Returns:
        EnvironmentMetadataResponse with current environment
        info, available warehouses, and databases
    """
    metadata = service.get_environment_metadata()

    provider_name = resolve_provider()
    return EnvironmentMetadataResponse(
        provider=ProviderInfo(
            name=provider_name,
            display_name=PROVIDER_DISPLAY_NAMES.get(provider_name, provider_name.title()),
        ),
        environment=EnvironmentInfo(**metadata['environment']) if metadata['environment'] else None,
        warehouses=[_as_model(WarehouseInfo, wh) for wh in metadata.get('warehouses', [])],
        databases=[_as_model(DatabaseInfo, db) for db in metadata.get('databases', [])],
        error=metadata.get('error'),
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_setup_cache(
    service: SetupServiceProtocol = Depends(get_setup_service)) -> RefreshResponse:
    """
    Clear cached setup status to force re-evaluation on next check.

    This endpoint clears any cached environment metadata, allowing clients to get fresh
    data from Snowflake on the next request.

    Returns:
        RefreshResponse with success status and count of cleared items
    """
    service.clear_environment_cache()

    cleared_items = 2

    return RefreshResponse(
        success=True,
        message="Setup cache cleared successfully. Environment will be re-evaluated on next check.",
        cleared_items=cleared_items
    )
