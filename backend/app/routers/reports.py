"""Read-only reports over owner-accepted canonical reporting facts."""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Principal, require_roles
from ..models import FinancialYear, ReportingFact

router = APIRouter(prefix="/reports", tags=["business intelligence"])
REPORT_ROLES = ("owner", "admin", "reviewer")


def _year(db: Session, principal: Principal, financial_year_id: UUID | None):
    query = select(FinancialYear).where(FinancialYear.company_id == principal.company.id)
    if financial_year_id:
        query = query.where(FinancialYear.id == financial_year_id)
        year = db.scalar(query)
    else:
        year = db.scalar(query.order_by(FinancialYear.start_date.desc()).limit(1))
    if year is None:
        raise HTTPException(status_code=404, detail="Financial year not found. Create or select a financial year first.")
    return year


def _facts(db: Session, principal: Principal, year: FinancialYear):
    return db.scalars(
        select(ReportingFact).where(
            ReportingFact.company_id == principal.company.id,
            ReportingFact.financial_year_id == year.id,
        ).order_by(ReportingFact.business_date.asc(), ReportingFact.imported_at.desc())
    ).all()


def _amount(data: dict, field: str) -> Decimal:
    try:
        return Decimal(str(data.get(field) or "0"))
    except Exception:
        return Decimal("0")


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), ".2f")


def _overview(facts, year: FinancialYear):
    sales = [fact for fact in facts if fact.report_type == "sales_invoices"]
    receipts = [fact for fact in facts if fact.report_type == "receipts"]
    purchases = [fact for fact in facts if fact.report_type == "purchases"]
    inventory = [fact for fact in facts if fact.report_type == "inventory"]
    sales_total = sum((_amount(f.normalized_data, "total_amount") for f in sales), Decimal("0"))
    outstanding_total = sum((_amount(f.normalized_data, "outstanding_amount") for f in sales), Decimal("0"))
    receipt_total = sum((_amount(f.normalized_data, "amount") for f in receipts), Decimal("0"))
    purchase_total = sum((_amount(f.normalized_data, "total_amount") for f in purchases), Decimal("0"))
    overdue_count = 0
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    customer_codes = set()
    monthly = defaultdict(Decimal)
    for fact in sales:
        data = fact.normalized_data
        if data.get("customer_code"):
            customer_codes.add(data["customer_code"])
        if fact.business_date:
            monthly[fact.business_date.strftime("%Y-%m")] += _amount(data, "total_amount")
        due = data.get("due_date")
        if due and _amount(data, "outstanding_amount") > 0:
            try:
                if date.fromisoformat(due) < today:
                    overdue_count += 1
            except ValueError:
                pass
    latest_inventory_date = max((f.business_date for f in inventory if f.business_date), default=None)
    latest_inventory = [f for f in inventory if f.business_date == latest_inventory_date] if latest_inventory_date else []
    inventory_value = sum((
        _amount(f.normalized_data, "stock_value")
        if f.normalized_data.get("stock_value") is not None
        else _amount(f.normalized_data, "quantity") * _amount(f.normalized_data, "rate")
        for f in latest_inventory
    ), Decimal("0"))
    last_import = max((f.imported_at for f in facts if f.imported_at), default=None)
    return {
        "financial_year": {"id": str(year.id), "label": year.label, "start_date": year.start_date.isoformat(),
                           "end_date": year.end_date.isoformat(), "is_closed": year.is_closed},
        "currency": "INR",
        "sales_total": _money(sales_total),
        "outstanding_total": _money(outstanding_total),
        "receipts_total": _money(receipt_total),
        "purchases_total": _money(purchase_total),
        "inventory_value": _money(inventory_value),
        "sales_invoice_count": len(sales),
        "receipt_count": len(receipts),
        "purchase_invoice_count": len(purchases),
        "inventory_item_count": len(latest_inventory),
        "unique_customers": len(customer_codes),
        "overdue_invoice_count": overdue_count,
        "sales_by_month": [{"month": month, "sales": _money(value)} for month, value in sorted(monthly.items())],
        "last_imported_at": last_import.isoformat() if last_import else None,
        "data_sources": {"sales_invoices": len(sales), "receipts": len(receipts),
                         "purchases": len(purchases), "inventory": len(inventory)},
    }


@router.get("/overview")
def reports_overview(financial_year_id: UUID | None = Query(default=None),
                     principal: Principal = Depends(require_roles(*REPORT_ROLES)),
                     db: Session = Depends(get_db)):
    year = _year(db, principal, financial_year_id)
    return _overview(_facts(db, principal, year), year)


@router.get("/sales")
def reports_sales(financial_year_id: UUID | None = Query(default=None),
                  limit: int = Query(default=100, ge=1, le=500),
                  principal: Principal = Depends(require_roles(*REPORT_ROLES)),
                  db: Session = Depends(get_db)):
    year = _year(db, principal, financial_year_id)
    facts = [f for f in _facts(db, principal, year) if f.report_type == "sales_invoices"]
    rows = []
    for fact in sorted(facts, key=lambda f: f.business_date or date.min, reverse=True)[:limit]:
        data = fact.normalized_data
        rows.append({
            "invoice_number": data.get("invoice_number"), "invoice_date": data.get("invoice_date"),
            "customer_code": data.get("customer_code"), "customer_name": data.get("customer_name"),
            "total_amount": data.get("total_amount"), "outstanding_amount": data.get("outstanding_amount"),
            "due_date": data.get("due_date"), "status": data.get("status"),
        })
    top_customers = defaultdict(lambda: {"customer_code": "", "customer_name": "", "sales": Decimal("0"), "invoices": 0})
    for fact in facts:
        data = fact.normalized_data
        code = data.get("customer_code", "UNKNOWN")
        item = top_customers[code]
        item["customer_code"] = code
        item["customer_name"] = data.get("customer_name") or code
        item["sales"] += _amount(data, "total_amount")
        item["invoices"] += 1
    ranked = sorted(top_customers.values(), key=lambda x: x["sales"], reverse=True)[:20]
    return {
        "financial_year": year.label, "rows": rows,
        "top_customers": [{**item, "sales": _money(item["sales"])} for item in ranked],
        "invoice_count": len(facts),
        "sales_total": _money(sum((_amount(f.normalized_data, "total_amount") for f in facts), Decimal("0"))),
    }


@router.get("/receivables")
def reports_receivables(financial_year_id: UUID | None = Query(default=None),
                        limit: int = Query(default=100, ge=1, le=500),
                        principal: Principal = Depends(require_roles(*REPORT_ROLES)),
                        db: Session = Depends(get_db)):
    year = _year(db, principal, financial_year_id)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    rows = []
    for fact in _facts(db, principal, year):
        if fact.report_type != "sales_invoices":
            continue
        data = fact.normalized_data
        amount = _amount(data, "outstanding_amount")
        if amount <= 0:
            continue
        due = date.fromisoformat(data["due_date"]) if data.get("due_date") else None
        rows.append({
            "invoice_number": data.get("invoice_number"), "customer_code": data.get("customer_code"),
            "customer_name": data.get("customer_name") or data.get("customer_code"),
            "invoice_date": data.get("invoice_date"), "due_date": due.isoformat() if due else None,
            "outstanding_amount": _money(amount),
            "days_overdue": max(0, (today - due).days) if due else None,
        })
    rows.sort(key=lambda row: Decimal(row["outstanding_amount"]), reverse=True)
    return {"financial_year": year.label, "rows": rows[:limit],
            "outstanding_total": _money(sum((Decimal(row["outstanding_amount"]) for row in rows), Decimal("0"))),
            "open_invoice_count": len(rows)}


@router.get("/inventory")
def reports_inventory(financial_year_id: UUID | None = Query(default=None),
                      limit: int = Query(default=200, ge=1, le=1000),
                      principal: Principal = Depends(require_roles(*REPORT_ROLES)),
                      db: Session = Depends(get_db)):
    year = _year(db, principal, financial_year_id)
    facts = [f for f in _facts(db, principal, year) if f.report_type == "inventory" and f.business_date]
    latest = max((f.business_date for f in facts), default=None)
    rows = []
    for fact in facts:
        if fact.business_date != latest:
            continue
        data = fact.normalized_data
        quantity = _amount(data, "quantity")
        rate = _amount(data, "rate")
        value = _amount(data, "stock_value") if data.get("stock_value") is not None else quantity * rate
        rows.append({
            "item_code": data.get("item_code"), "item_name": data.get("item_name"),
            "quantity": format(quantity.normalize(), "f"), "unit": data.get("unit"),
            "rate": _money(rate), "stock_value": _money(value), "as_of_date": fact.business_date.isoformat(),
        })
    rows.sort(key=lambda row: Decimal(row["stock_value"]), reverse=True)
    return {"financial_year": year.label, "as_of_date": latest.isoformat() if latest else None,
            "rows": rows[:limit], "item_count": len(rows),
            "inventory_value": _money(sum((Decimal(row["stock_value"]) for row in rows), Decimal("0")))}
