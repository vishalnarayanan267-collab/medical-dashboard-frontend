"""Secure, in-memory CSV validation and owner acceptance for Tally exports.

The source file is never persisted. Only explicitly mapped canonical fields are
stored after every row passes validation. This is a staging pipeline, not a
financial ledger or a Tally write-back integration.
"""
import csv
import hashlib
import io
import json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Principal, get_current_principal, require_roles
from ..models import AuditEvent, FinancialYear, ImportBatch, ImportRow, ReportingFact

router = APIRouter(prefix="/imports", tags=["financial data imports"])


class ReconciliationInput(BaseModel):
    control_row_count: int = Field(ge=0, le=10000)
    control_total: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=500)


class FinancialYearInput(BaseModel):
    label: str = Field(min_length=7, max_length=7)

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_ROWS = 10_000
PREVIEW_ROWS = 20

# Canonical fields are explicit. The user must map the exact Tally headers;
# no assumptions are made about a particular Tally export format.
REPORT_FIELDS = {
    "sales_invoices": {
        "required": {"invoice_number", "invoice_date", "customer_code", "total_amount", "outstanding_amount"},
        "optional": {"customer_name", "due_date", "status"},
        "types": {"invoice_date": "date", "due_date": "date", "total_amount": "money", "outstanding_amount": "money"},
    },
    "receipts": {
        "required": {"receipt_number", "receipt_date", "customer_code", "amount"},
        "optional": {"payment_mode", "reference"},
        "types": {"receipt_date": "date", "amount": "money"},
    },
    "purchases": {
        "required": {"purchase_invoice_number", "invoice_date", "supplier_code", "total_amount"},
        "optional": {"supplier_name", "due_date"},
        "types": {"invoice_date": "date", "due_date": "date", "total_amount": "money"},
    },
    "inventory": {
        "required": {"item_code", "item_name", "quantity", "unit", "rate", "as_of_date"},
        "optional": {"stock_value"},
        "types": {"quantity": "number", "rate": "money", "stock_value": "money", "as_of_date": "date"},
    },
}


def _audit(db: Session, request: Request, principal: Principal, action: str,
           batch_id: UUID, metadata: dict | None = None) -> None:
    db.add(AuditEvent(
        company_id=principal.company.id,
        actor_user_id=principal.user.id,
        action=action,
        resource_type="import",
        resource_id=str(batch_id),
        outcome="success",
        request_id=request.headers.get("X-Request-ID") or str(uuid4()),
        metadata_json=metadata or {},
    ))


def _parse_date(value: str) -> date:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError("invalid_date")


def _parse_decimal(value: str, allow_zero: bool = False) -> Decimal:
    cleaned = value.strip().replace(",", "").replace("₹", "").replace("INR", "").strip()
    try:
        number = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError("invalid_number")
    if not number.is_finite() or (number < 0 if allow_zero else number <= 0):
        raise ValueError("number_out_of_range")
    if number.as_tuple().exponent < -2:
        raise ValueError("too_many_decimal_places")
    return number.quantize(Decimal("0.01"))


def _convert(field: str, value: str, kind: str):
    if kind == "date":
        return _parse_date(value).isoformat()
    if kind == "money":
        return format(_parse_decimal(value, allow_zero=field in {"outstanding_amount", "stock_value", "rate"}), ".2f")
    if kind == "number":
        number = Decimal(value.strip().replace(",", ""))
        if not number.is_finite() or number < 0:
            raise ValueError("number_out_of_range")
        return format(number.normalize(), "f")
    return value.strip()


def _business_key(report_type: str, data: dict) -> str:
    if report_type == "sales_invoices":
        return data["invoice_number"].strip()
    if report_type == "receipts":
        return data["receipt_number"].strip()
    if report_type == "purchases":
        return data["purchase_invoice_number"].strip()
    if report_type == "inventory":
        return f"{data['as_of_date']}:{data['item_code'].strip()}"
    raise ValueError("unsupported_report_type")


def _business_date(report_type: str, data: dict) -> date:
    field = {
        "sales_invoices": "invoice_date",
        "receipts": "receipt_date",
        "purchases": "invoice_date",
        "inventory": "as_of_date",
    }[report_type]
    return date.fromisoformat(data[field])


def _validate_csv(content: bytes, report_type: str, mapping: dict, fy: FinancialYear):
    schema = REPORT_FIELDS[report_type]
    required, optional = schema["required"], schema["optional"]
    if not isinstance(mapping, dict) or not required.issubset(mapping) or not set(mapping).issubset(required | optional):
        raise ValueError("mapping_must_cover_required_fields_only")
    if any(not isinstance(header, str) or not header.strip() for header in mapping.values()):
        raise ValueError("mapping_headers_must_be_non_empty_strings")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("mapping_headers_must_be_unique")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("file_must_be_utf8_csv")
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        headers = reader.fieldnames or []
        if not headers or any(not h or not h.strip() for h in headers):
            raise ValueError("csv_headers_missing_or_blank")
        if len(headers) != len(set(headers)):
            raise ValueError("duplicate_csv_headers")
        missing_headers = sorted(set(mapping.values()) - set(headers))
        if missing_headers:
            raise ValueError("mapped_headers_not_found")
        normalized_rows, errors = [], []
        seen_business_keys = set()
        parsed_count = 0
        for source_row_number, row in enumerate(reader, start=2):
            if source_row_number > MAX_ROWS + 1:
                raise ValueError("row_limit_exceeded")
            if row is None or not any((value or "").strip() for value in row.values() if isinstance(value, str)):
                continue
            parsed_count += 1
            if None in row:
                errors.append({"row": source_row_number, "field": "row_shape", "code": "unexpected_extra_columns"})
                continue
            normalized = {}
            row_errors = []
            for field, header in mapping.items():
                raw = row.get(header)
                if raw is None or not raw.strip():
                    if field in required:
                        row_errors.append({"row": source_row_number, "field": field, "code": "required_value_missing"})
                    continue
                try:
                    normalized[field] = _convert(field, raw, schema["types"].get(field, "text"))
                except (ValueError, InvalidOperation):
                    row_errors.append({"row": source_row_number, "field": field, "code": "invalid_value"})
            for date_field in ("invoice_date", "receipt_date", "due_date", "as_of_date"):
                if date_field in normalized:
                    parsed_date = date.fromisoformat(normalized[date_field])
                    if not fy.start_date <= parsed_date <= fy.end_date:
                        row_errors.append({"row": source_row_number, "field": date_field, "code": "outside_financial_year"})
            if "total_amount" in normalized and "outstanding_amount" in normalized:
                if Decimal(normalized["outstanding_amount"]) > Decimal(normalized["total_amount"]):
                    row_errors.append({"row": source_row_number, "field": "outstanding_amount", "code": "exceeds_invoice_total"})
            if not row_errors:
                business_key = _business_key(report_type, normalized)
                if business_key in seen_business_keys:
                    row_errors.append({"row": source_row_number, "field": "business_key", "code": "duplicate_business_key_in_file"})
                else:
                    seen_business_keys.add(business_key)
            if row_errors:
                errors.extend(row_errors)
            else:
                normalized_rows.append((source_row_number, normalized))
        if parsed_count == 0:
            raise ValueError("csv_contains_no_data_rows")
        if errors:
            return [], {"valid": False, "row_count": parsed_count, "valid_rows": 0,
                        "error_count": len(errors), "errors": errors[:100],
                        "errors_truncated": len(errors) > 100, "mapped_fields": sorted(mapping)}
        return normalized_rows, {"valid": True, "row_count": parsed_count, "valid_rows": len(normalized_rows),
                                  "error_count": 0, "errors": [], "mapped_fields": sorted(mapping)}
    except csv.Error:
        raise ValueError("malformed_csv")


def _batch_dict(batch: ImportBatch):
    return {
        "id": str(batch.id),
        "report_type": batch.report_type,
        "financial_year_id": str(batch.financial_year_id),
        "source_filename": batch.source_filename,
        "status": batch.status,
        "row_count": batch.row_count,
        "file_sha256": batch.file_sha256,
        "validation_summary": batch.validation_summary,
        "uploaded_by_user_id": str(batch.uploaded_by_user_id),
        "accepted_by_user_id": str(batch.accepted_by_user_id) if batch.accepted_by_user_id else None,
        "accepted_at": batch.accepted_at.isoformat() if batch.accepted_at else None,
        "reconciliation_status": batch.reconciliation_status,
        "control_row_count": batch.control_row_count,
        "control_total": format(batch.control_total, ".2f") if batch.control_total is not None else None,
        "reconciled_by_user_id": str(batch.reconciled_by_user_id) if batch.reconciled_by_user_id else None,
        "reconciled_at": batch.reconciled_at.isoformat() if batch.reconciled_at else None,
        "reconciliation_summary": batch.reconciliation_summary,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
    }



@router.get("/financial-years")
def list_financial_years(principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                         db: Session = Depends(get_db)):
    years = db.scalars(
        select(FinancialYear).where(FinancialYear.company_id == principal.company.id)
        .order_by(FinancialYear.start_date.desc())
    ).all()
    return [{
        "id": str(year.id), "label": year.label,
        "start_date": year.start_date.isoformat(), "end_date": year.end_date.isoformat(),
        "is_closed": year.is_closed,
    } for year in years]


@router.post("/financial-years", status_code=status.HTTP_201_CREATED)
def create_financial_year(payload: FinancialYearInput, request: Request,
                          db: Session = Depends(get_db),
                          principal: Principal = Depends(require_roles("owner"))):
    label = payload.label
    if len(label) != 7 or label[4] != "-" or not label[:4].isdigit() or not label[5:].isdigit():
        raise HTTPException(status_code=422, detail="Financial year label must use YYYY-YY format.")
    start_year = int(label[:4])
    if start_year < 1900 or start_year > 9998:
        raise HTTPException(status_code=422, detail="Financial year is outside the supported date range.")
    if label != f"{start_year}-{(start_year + 1) % 100:02d}":
        raise HTTPException(status_code=422, detail="Financial year label must represent consecutive years.")
    start_date = date(start_year, 4, 1)
    end_date = date(start_year + 1, 3, 31)
    existing = db.scalar(select(FinancialYear).where(
        FinancialYear.company_id == principal.company.id,
        FinancialYear.label == label,
    ))
    if existing:
        raise HTTPException(status_code=409, detail="This financial year already exists.")
    year = FinancialYear(
        company_id=principal.company.id, label=label,
        start_date=start_date, end_date=end_date, is_closed=False,
    )
    db.add(year)
    db.flush()
    _audit(db, request, principal, "financial_year.created", year.id, {"label": label})
    db.commit()
    db.refresh(year)
    return {"id": str(year.id), "label": year.label, "start_date": year.start_date.isoformat(),
            "end_date": year.end_date.isoformat(), "is_closed": year.is_closed}


@router.get("")
def list_imports(principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                 db: Session = Depends(get_db)):
    batches = db.scalars(
        select(ImportBatch).where(ImportBatch.company_id == principal.company.id)
        .order_by(ImportBatch.created_at.desc()).limit(100)
    ).all()
    return [_batch_dict(batch) for batch in batches]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_import(
    request: Request,
    report_type: str = Form(...),
    financial_year_id: UUID = Form(...),
    column_mapping: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
):
    if report_type not in REPORT_FIELDS:
        raise HTTPException(status_code=422, detail="Unsupported report type.")
    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=415, detail="Only CSV files are supported.")
    raw = await file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds the 8 MiB upload limit.")
    if not raw:
        raise HTTPException(status_code=422, detail="CSV file is empty.")
    try:
        mapping = json.loads(column_mapping)
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=422, detail="Column mapping must be valid JSON.")
    fy = db.scalar(select(FinancialYear).where(
        FinancialYear.id == financial_year_id,
        FinancialYear.company_id == principal.company.id,
    ))
    if fy is None:
        raise HTTPException(status_code=404, detail="Financial year not found.")
    if fy.is_closed:
        raise HTTPException(status_code=409, detail="Closed financial years cannot receive new imports.")
    digest = hashlib.sha256(raw).hexdigest()
    duplicate = db.scalar(select(ImportBatch).where(
        ImportBatch.company_id == principal.company.id,
        ImportBatch.report_type == report_type,
        ImportBatch.financial_year_id == financial_year_id,
        ImportBatch.file_sha256 == digest,
    ))
    if duplicate and duplicate.status != "failed":
        raise HTTPException(status_code=409, detail=f"This exact file has already been uploaded as batch {duplicate.id}. Failed batches may be retried with corrected column mappings.")
    try:
        normalized_rows, summary = _validate_csv(raw, report_type, mapping, fy)
        batch_status = "validated" if summary["valid"] else "failed"
    except ValueError as exc:
        normalized_rows = []
        summary = {"valid": False, "row_count": 0, "valid_rows": 0, "error_count": 1,
                   "errors": [{"row": 0, "field": "file", "code": str(exc)}], "mapped_fields": []}
        batch_status = "failed"

    if duplicate:
        batch = duplicate
        db.query(ImportRow).filter(ImportRow.import_id == batch.id).delete(synchronize_session=False)
        batch.source_filename = Path(file.filename).name[:255]
        batch.uploaded_by_user_id = principal.user.id
        batch.status = batch_status
        batch.row_count = summary["row_count"]
        batch.validation_summary = summary
        batch.accepted_by_user_id = None
        batch.accepted_at = None
        batch.reconciliation_status = "pending"
        batch.control_row_count = None
        batch.control_total = None
        batch.reconciled_by_user_id = None
        batch.reconciled_at = None
        batch.reconciliation_summary = {}
    else:
        batch = ImportBatch(
            company_id=principal.company.id,
            financial_year_id=financial_year_id,
            report_type=report_type,
            file_sha256=digest,
            source_filename=Path(file.filename).name[:255],
            uploaded_by_user_id=principal.user.id,
            status=batch_status,
            row_count=summary["row_count"],
            validation_summary=summary,
        )
        db.add(batch)
    db.flush()
    # Validated rows only. The original file bytes are discarded after request handling.
    for source_row_number, normalized in normalized_rows:
        db.add(ImportRow(import_id=batch.id, source_row_number=source_row_number, normalized_data=normalized))
    _audit(db, request, principal, ("import.revalidated" if duplicate else ("import.validated" if batch_status == "validated" else "import.validation_failed")),
           batch.id, {"report_type": report_type, "row_count": batch.row_count, "error_count": summary["error_count"]})
    db.commit()
    db.refresh(batch)
    return _batch_dict(batch)


@router.get("/{batch_id}")
def get_import(batch_id: UUID, principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
               db: Session = Depends(get_db)):
    batch = db.scalar(select(ImportBatch).where(
        ImportBatch.id == batch_id, ImportBatch.company_id == principal.company.id,
    ))
    if batch is None:
        raise HTTPException(status_code=404, detail="Import batch not found.")
    rows = db.scalars(select(ImportRow).where(ImportRow.import_id == batch.id)
                      .order_by(ImportRow.source_row_number).limit(PREVIEW_ROWS)).all()
    result = _batch_dict(batch)
    result["preview_rows"] = [{"source_row_number": row.source_row_number, "data": row.normalized_data} for row in rows]
    return result


def _promote_reporting_facts(db: Session, batch: ImportBatch, now: datetime) -> int:
    rows = db.scalars(
        select(ImportRow).where(ImportRow.import_id == batch.id).order_by(ImportRow.source_row_number)
    ).all()
    if len(rows) != batch.row_count:
        raise HTTPException(status_code=409, detail="Validated import rows are incomplete; acceptance was stopped.")
    values = []
    for row in rows:
        data = row.normalized_data
        values.append({
            "company_id": batch.company_id,
            "financial_year_id": batch.financial_year_id,
            "source_import_id": batch.id,
            "report_type": batch.report_type,
            "business_key": _business_key(batch.report_type, data),
            "business_date": _business_date(batch.report_type, data),
            "normalized_data": data,
            "source_row_number": row.source_row_number,
            "imported_at": now,
        })
    for start in range(0, len(values), 500):
        chunk = values[start:start + 500]
        statement = pg_insert(ReportingFact).values(chunk)
        statement = statement.on_conflict_do_update(
            index_elements=["company_id", "financial_year_id", "report_type", "business_key"],
            set_={
                "source_import_id": statement.excluded.source_import_id,
                "business_date": statement.excluded.business_date,
                "normalized_data": statement.excluded.normalized_data,
                "source_row_number": statement.excluded.source_row_number,
                "imported_at": statement.excluded.imported_at,
            },
        )
        db.execute(statement)
    return len(values)


@router.post("/{batch_id}/accept")
def accept_import(batch_id: UUID, request: Request,
                  db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("owner"))):
    batch = db.scalar(select(ImportBatch).where(
        ImportBatch.id == batch_id, ImportBatch.company_id == principal.company.id,
    ).with_for_update())
    if batch is None:
        raise HTTPException(status_code=404, detail="Import batch not found.")
    if batch.status != "validated":
        raise HTTPException(status_code=409, detail="Only fully validated batches can be accepted.")
    now = datetime.now(timezone.utc)
    batch.status = "accepted"
    batch.accepted_by_user_id = principal.user.id
    batch.accepted_at = now
    _audit(db, request, principal, "import.accepted", batch.id,
           {"report_type": batch.report_type, "row_count": batch.row_count, "file_sha256": batch.file_sha256})
    db.commit()
    db.refresh(batch)
    return _batch_dict(batch)


@router.post("/{batch_id}/reconcile")
def reconcile_import(batch_id: UUID, payload: ReconciliationInput, request: Request,
                     db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("owner"))):
    batch = db.scalar(select(ImportBatch).where(
        ImportBatch.id == batch_id, ImportBatch.company_id == principal.company.id,
    ).with_for_update())
    if batch is None:
        raise HTTPException(status_code=404, detail="Import batch not found.")
    if batch.status != "accepted":
        raise HTTPException(status_code=409, detail="Only accepted batches can be reconciled.")
    if batch.reconciliation_status == "matched":
        raise HTTPException(status_code=409, detail="This batch has already been reconciled.")
    rows = db.scalars(
        select(ImportRow).where(ImportRow.import_id == batch.id).order_by(ImportRow.source_row_number)
    ).all()
    if len(rows) != batch.row_count:
        raise HTTPException(status_code=409, detail="Staged rows are incomplete; reconciliation was stopped.")

    imported_total = Decimal("0")
    for row in rows:
        data = row.normalized_data
        if batch.report_type == "receipts":
            imported_total += Decimal(str(data.get("amount") or "0"))
        elif batch.report_type == "inventory":
            if data.get("stock_value") is not None:
                imported_total += Decimal(str(data["stock_value"]))
            else:
                imported_total += Decimal(str(data.get("quantity") or "0")) * Decimal(str(data.get("rate") or "0"))
        else:
            imported_total += Decimal(str(data.get("total_amount") or "0"))

    matched = payload.control_row_count == batch.row_count and abs(payload.control_total - imported_total) <= Decimal("0.01")
    now = datetime.now(timezone.utc)
    batch.control_row_count = payload.control_row_count
    batch.control_total = payload.control_total
    batch.reconciliation_status = "matched" if matched else "mismatch"
    batch.reconciled_by_user_id = principal.user.id if matched else None
    batch.reconciled_at = now if matched else None
    batch.reconciliation_summary = {
        "control_row_count": payload.control_row_count,
        "imported_row_count": batch.row_count,
        "control_total": format(payload.control_total, ".2f"),
        "imported_total": format(imported_total.quantize(Decimal("0.01")), ".2f"),
        "matched": matched,
        "note": payload.note.strip() if payload.note else None,
    }
    promoted_count = 0
    if matched:
        promoted_count = _promote_reporting_facts(db, batch, now)
    _audit(db, request, principal, "import.reconciled" if matched else "import.reconciliation_mismatch",
           batch.id, {"report_type": batch.report_type, "row_count": batch.row_count,
                      "promoted_count": promoted_count, "matched": matched})
    db.commit()
    db.refresh(batch)
    result = _batch_dict(batch)
    result["promoted_count"] = promoted_count
    return result


@router.post("/{batch_id}/reject")
def reject_import(batch_id: UUID, request: Request,
                  db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("owner"))):
    batch = db.scalar(select(ImportBatch).where(
        ImportBatch.id == batch_id, ImportBatch.company_id == principal.company.id,
    ).with_for_update())
    if batch is None:
        raise HTTPException(status_code=404, detail="Import batch not found.")
    if batch.status not in {"validated", "failed", "accepted"} or batch.reconciliation_status == "matched":
        raise HTTPException(status_code=409, detail="This import batch cannot be rejected in its current state.")
    db.query(ImportRow).filter(ImportRow.import_id == batch.id).delete(synchronize_session=False)
    batch.status = "rejected"
    _audit(db, request, principal, "import.rejected", batch.id,
           {"report_type": batch.report_type, "row_count": batch.row_count, "file_sha256": batch.file_sha256})
    db.commit()
    db.refresh(batch)
    return _batch_dict(batch)
