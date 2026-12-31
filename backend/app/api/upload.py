"""CSV / Parquet file upload endpoint.

Handles the CONNECT step of the processing lifecycle:
Upload a file → create source + asset → profile the data.
"""

import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_default_org_id, get_session
from app.models.asset import Asset, Column as ColumnModel
from app.models.source import Source
from app.services.profiler import infer_schema, profile_dataframe

router = APIRouter()

UPLOAD_DIR = Path("/tmp/datatrust_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/csv")
async def upload_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_session),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".csv", ".parquet", ".tsv"):
        raise HTTPException(status_code=400, detail="Only CSV, TSV, and Parquet files are supported")

    org_id = get_default_org_id()
    file_id = uuid.uuid4()
    save_path = UPLOAD_DIR / f"{file_id}{suffix}"

    content = await file.read()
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
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {e}")

    source = Source(
        org_id=org_id,
        name=f"Upload: {file.filename}",
        source_type="csv" if suffix != ".parquet" else "parquet",
        description=f"Uploaded file {file.filename}",
        connection_params={"path": str(save_path)},
        status="active",
    )
    db.add(source)
    await db.flush()

    base_name = Path(file.filename).stem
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
