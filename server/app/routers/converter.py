"""Конвертер і історія конвертацій (ТЗ 4.2, 5.2, задача BE-5).

Обидві адреси вимагають входу (ТЗ 5.1): кожна конвертація зберігається в історію користувача.
"""
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.dependencies import DbSession
from app.middleware.auth import CurrentUser
from app.models.conversion_history import ConversionHistory
from app.schemas.converter import ConversionOut, ConvertRequest, ConvertResult
from app.services.converter import RateUnavailable, convert

router = APIRouter(prefix="/converter", tags=["converter"])


@router.post("", response_model=ConvertResult)
def convert_amount(data: ConvertRequest, user: CurrentUser, db: DbSession):
    try:
        result = convert(db, data.from_type, data.from_code, data.to_type, data.to_code, data.amount)
    except RateUnavailable as error:
        raise HTTPException(status_code=503, detail=error.message) from None

    db.add(
        ConversionHistory(
            user_id=user.id,
            from_type=data.from_type,
            from_code=data.from_code,
            to_type=data.to_type,
            to_code=data.to_code,
            amount_from=data.amount,
            amount_to=result.amount_to,
            # Час із мікросекундами: на SQLite now() має точність до секунди,
            # і дві конвертації за секунду стояли б в історії в довільному порядку
            created_at=datetime.now(UTC),
        )
    )
    db.commit()
    return ConvertResult(amount_to=result.amount_to, rate=result.rate, updated_at=result.updated_at)


@router.get("/history", response_model=list[ConversionOut])
def conversion_history(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    rows = db.scalars(
        select(ConversionHistory)
        .where(ConversionHistory.user_id == user.id)
        .order_by(ConversionHistory.created_at.desc(), ConversionHistory.id)
        .limit(limit)
    )
    return [
        ConversionOut(
            id=row.id,
            from_type=row.from_type,
            from_code=row.from_code,
            to_type=row.to_type,
            to_code=row.to_code,
            amount_from=row.amount_from,
            amount_to=row.amount_to,
            created_at=row.created_at,
        )
        for row in rows
    ]
