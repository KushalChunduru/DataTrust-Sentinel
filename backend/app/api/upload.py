"""CSV / Parquet file upload endpoint."""

import uuid
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.config import settings
from app.logging_config import redact_text
from app.models.asset import Asset
from app.models.asset import Column as ColumnModel
from app.models.source import Source
from app.services.event_bus import EventType, emit
from app.services.profiler import infer_schema, profile_dataframe
from app.services.upload_checks import check_upload

router = APIRouter()

UPLOAD_DIR = Path(settings.UPLOAD_DIR)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/csv")
async def upload_csv(
    _auth=require_permission("sources", "c"),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_session),
):
    """Upload a CSV or Parquet file and register it as a source and asset."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".csv", ".parquet", ".tsv"):
        raise HTTPException(status_code=400, detail="Only CSV, TSV, and Parquet files are supported")

    file_id = uuid.uuid4()
    save_path = UPLOAD_DIR / f"{file_id}{suffix}"

    limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB} MB")
    rejection = check_upload(suffix, file.content_type, content)
    if rejection:
        raise HTTPException(status_code=415, detail=rejection)
    save_path.write_bytes(content)

    try:
        if suffix == ".parquet":
            df = pd.read_parquet(save_path)
        elif suffix == ".tsv":
            df = pd.read_csv(save_path, sep="\t")
        else:
            df = pd.read_csv(save_path)
    except Exception as e:
        save_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {redact_text(str(e))[:200]}") from e

    source = Source(
        org_id=_auth.org_id,
        name=f"Upload: {file.filename}"[:255],
        source_type="csv" if suffix != ".parquet" else "parquet",
        description=f"Uploaded file {file.filename}",
        connection_params={"path": str(save_path)},
        status="active",
    )
    db.add(source)
    await db.flush()

    base_name = Path(file.filename).stem[:200]
    fqn = f"uploads.csv.{base_name}"

    asset = Asset(
        source_id=source.id,
        name=base_name,
        fully_qualified_name=fqn,
        asset_type="table",
        row_count=len(df),
        domain="Uploaded",
    )
    db.add(asset)
    await db.flush()

    schema = infer_schema(df)
    for col_def in schema:
        col = ColumnModel(
            asset_id=asset.id,
            name=col_def["name"],
            data_type=col_def["data_type"],
            ordinal_position=col_def["ordinal_position"],
            is_nullable=col_def["is_nullable"],
        )
        db.add(col)

    profile_result = profile_dataframe(df)
    emit(db, EventType.PROFILING_COMPLETE, "asset", asset.id, f"Uploaded and profiled {base_name}")

    await db.commit()

    return {
        "source_id": str(source.id),
        "asset_id": str(asset.id),
        "filename": file.filename,
        "row_count": profile_result["row_count"],
        "column_count": profile_result["column_count"],
        "columns": [
            {
                "name": c["column_name"],
                "data_type": c["data_type"],
                "null_pct": c["null_pct"],
                "unique_pct": c["unique_pct"],
            }
            for c in profile_result["columns"]
        ],
        "profiled_at": profile_result["profiled_at"],
    }
