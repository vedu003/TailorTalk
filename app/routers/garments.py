"""The garment and measurement lists, for building the order form."""

from fastapi import APIRouter

from app.core.auth import CurrentTailor
from app.helpers.garments import Garment, garments

router = APIRouter(prefix="/api/garments", tags=["garments"])


@router.get("")
def get_garments(tailor: CurrentTailor) -> dict[str, Garment]:
    return garments()
