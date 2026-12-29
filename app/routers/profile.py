"""The tailor's own settings."""

from fastapi import APIRouter

from app.core.auth import CurrentTailor, Tailor
from app.database.models import Profile, SavedProfile
from app.helpers.errors import AppError

router = APIRouter(prefix="/api/profile", tags=["settings"])

COLUMNS = ",".join(SavedProfile.model_fields)


def load_profile(tailor: Tailor) -> SavedProfile:
    rows = tailor.db.table("tailors").select(COLUMNS).eq("id", str(tailor.id)).execute().data
    if not rows:
        raise AppError(404, "profile_missing", "Please fill in your settings first.")
    return SavedProfile(**rows[0])


@router.get("")
def get_profile(tailor: CurrentTailor) -> SavedProfile:
    return load_profile(tailor)


@router.put("")
def save_profile(form: Profile, tailor: CurrentTailor) -> SavedProfile:
    tailor.db.table("tailors").upsert({"id": str(tailor.id), **form.model_dump()}).execute()
    return SavedProfile(id=tailor.id, **form.model_dump())
