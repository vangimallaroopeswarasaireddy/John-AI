"""AI Modes (10 modes) and Telugu/English intelligence routes for unified :8000 backend."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.brain.modes import AIModeId, list_modes, resolve_mode
from app.database.models import LanguageCorrection, LanguageTerm, User, UserPreference
from app.database.session import get_db
from app.language.bilingual import (
    LanguageCode,
    LanguagePreference,
    SUPPORTED_LANGUAGES,
    detect_language,
    resolve_language,
)

router = APIRouter(tags=["brain"])


class ClassifyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    requested_mode: AIModeId = "auto"
    preferred_language: LanguagePreference = "auto"


class LanguagePrefUpdate(BaseModel):
    preferred_language: LanguagePreference


class ModePrefUpdate(BaseModel):
    default_mode: AIModeId


class DetectRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class TermCreate(BaseModel):
    term: str = Field(min_length=1, max_length=160)
    translation: str = Field(min_length=1, max_length=240)
    source_lang: LanguageCode = "en"
    target_lang: LanguageCode = "te"
    notes: str = Field(default="", max_length=400)


class TermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_lang: str
    target_lang: str
    term: str
    translation: str
    notes: str
    created_at: datetime


class CorrectionCreate(BaseModel):
    language: LanguageCode
    original_text: str = Field(min_length=1, max_length=2000)
    corrected_text: str = Field(min_length=1, max_length=2000)
    reason: str = Field(default="", max_length=300)
    approved: bool = True


class CorrectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    language: str
    original_text: str
    corrected_text: str
    reason: str
    approved: bool
    created_at: datetime


def _get_pref(db: Session, user_id: int, key: str, default: str) -> str:
    row = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user_id, UserPreference.key == key)
        .first()
    )
    return row.value if row else default


def _set_pref(db: Session, user_id: int, key: str, value: str) -> None:
    row = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user_id, UserPreference.key == key)
        .first()
    )
    if row is None:
        db.add(UserPreference(user_id=user_id, key=key, value=value))
    else:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/modes")
def get_ai_modes() -> dict:
    return {"modes": list_modes()}


@router.post("/modes/classify")
def classify_message(payload: ClassifyRequest) -> dict:
    mode_spec = resolve_mode(payload.requested_mode, payload.message)
    lang_info = resolve_language(payload.message, payload.preferred_language)
    return {
        "requested_mode": payload.requested_mode,
        "resolved_mode": mode_spec.id,
        "label": mode_spec.label,
        "temperature": mode_spec.temperature,
        "prefer_offline": mode_spec.prefer_offline,
        "language": lang_info,
    }


@router.put("/modes/preference")
def set_mode_preference(
    payload: ModePrefUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _set_pref(db, current_user.id, "default_mode", payload.default_mode)
    return {"default_mode": payload.default_mode}


@router.get("/language")
def get_language_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "preferred_language": _get_pref(db, current_user.id, "preferred_language", "auto"),
        "default_mode": _get_pref(db, current_user.id, "default_mode", "auto"),
        "supported": SUPPORTED_LANGUAGES,
    }


@router.put("/language")
def set_language_preference(
    payload: LanguagePrefUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _set_pref(db, current_user.id, "preferred_language", payload.preferred_language)
    return {"preferred_language": payload.preferred_language}


@router.post("/language/detect")
def detect_text_language(payload: DetectRequest) -> dict:
    return detect_language(payload.text)


@router.get("/language/terms", response_model=list[TermOut])
def list_terms(
    q: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TermOut]:
    query = db.query(LanguageTerm).filter(LanguageTerm.user_id == current_user.id)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.filter(
            (LanguageTerm.term.ilike(needle)) | (LanguageTerm.translation.ilike(needle))
        )
    rows = query.order_by(LanguageTerm.id.desc()).limit(100).all()
    return [TermOut.model_validate(r) for r in rows]


@router.post("/language/terms", response_model=TermOut, status_code=status.HTTP_201_CREATED)
def create_term(
    payload: TermCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TermOut:
    entry = LanguageTerm(
        user_id=current_user.id,
        source_lang=payload.source_lang,
        target_lang=payload.target_lang,
        term=payload.term.strip(),
        translation=payload.translation.strip(),
        notes=payload.notes.strip(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return TermOut.model_validate(entry)


@router.delete("/language/terms/{term_id}")
def delete_term(
    term_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    entry = (
        db.query(LanguageTerm)
        .filter(LanguageTerm.id == term_id, LanguageTerm.user_id == current_user.id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Glossary term not found.")
    db.delete(entry)
    db.commit()
    return {"deleted": True, "id": term_id}


@router.get("/language/corrections", response_model=list[CorrectionOut])
def list_corrections(
    language: Literal["en", "te", "te-en", "te-roman"] | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CorrectionOut]:
    query = db.query(LanguageCorrection).filter(LanguageCorrection.user_id == current_user.id)
    if language:
        query = query.filter(LanguageCorrection.language == language)
    rows = query.order_by(LanguageCorrection.id.desc()).limit(100).all()
    return [CorrectionOut.model_validate(r) for r in rows]


@router.post(
    "/language/corrections",
    response_model=CorrectionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_correction(
    payload: CorrectionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorrectionOut:
    if not payload.approved:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Language corrections require explicit user approval.",
        )
    row = LanguageCorrection(
        user_id=current_user.id,
        language=payload.language,
        original_text=payload.original_text.strip(),
        corrected_text=payload.corrected_text.strip(),
        reason=payload.reason.strip(),
        approved=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return CorrectionOut.model_validate(row)


@router.delete("/language/corrections/{corr_id}")
def delete_correction(
    corr_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    row = (
        db.query(LanguageCorrection)
        .filter(LanguageCorrection.id == corr_id, LanguageCorrection.user_id == current_user.id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Correction not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": corr_id}
