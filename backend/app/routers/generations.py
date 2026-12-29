from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import User, get_current_user
from app.core.supabase import get_service_client
from app.models.generation import (
    GenerateRequest,
    GenerationDetailResponse,
    GenerationHistoryPage,
    GenerationOptions,
    GenerationResponse,
)
from app.services import generation_history
from app.services import generations as generation_service
from app.services.presets import generation_options

router = APIRouter(prefix="/brands/{brand_id}", tags=["generations"])

# Outside /brands/{brand_id}: the options are the same for every Brand.
options_router = APIRouter(tags=["generations"])


@options_router.get("/generation-options", response_model=GenerationOptions)
async def list_generation_options(
    _current_user: User = Depends(get_current_user),
) -> GenerationOptions:
    return generation_options()


@router.post("/generate", response_model=GenerationResponse)
async def generate_image(
    brand_id: UUID,
    body: GenerateRequest,
    current_user: User = Depends(get_current_user),
) -> GenerationResponse:
    return await generation_service.generate(get_service_client(), current_user.id, brand_id, body)


@router.get("/generations", response_model=GenerationHistoryPage)
async def list_generation_history(
    brand_id: UUID,
    current_user: User = Depends(get_current_user),
    provider: str | None = Query(None),
    status: str | None = Query(None),
    cursor: str | None = Query(None),
) -> GenerationHistoryPage:
    return generation_history.list_generations(
        get_service_client(),
        current_user.id,
        brand_id,
        provider=provider,
        status=status,
        cursor=cursor,
    )


@router.get("/generations/{generation_id}", response_model=GenerationDetailResponse)
async def get_generation_detail(
    brand_id: UUID,
    generation_id: UUID,
    current_user: User = Depends(get_current_user),
) -> GenerationDetailResponse:
    return generation_history.get_generation(
        get_service_client(), current_user.id, brand_id, generation_id
    )


@router.delete("/generations/{generation_id}", status_code=204)
async def delete_generation(
    brand_id: UUID,
    generation_id: UUID,
    current_user: User = Depends(get_current_user),
) -> None:
    generation_history.delete_generation(
        get_service_client(), current_user.id, brand_id, generation_id
    )
