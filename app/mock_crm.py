"""
A thin mock CRM 'tool'. This stands in for the real system an agent
would otherwise call directly. It has no awareness of permissions at
all - by design - because enforcement must happen in the proxy layer,
not the tool itself. This mirrors the real-world situation described
in the problem statement: infrastructure grants full access, and
nothing narrows it without an explicit enforcement layer in front.
"""
from sqlalchemy.orm import Session as DBSession
from app.models import CustomerRecord


def read_customer(db: DBSession, customer_id: str):
    record = db.query(CustomerRecord).filter_by(customer_id=customer_id).first()
    if not record or record.deleted:
        return None
    return {
        "customer_id": record.customer_id,
        "name": record.name,
        "email": record.email,
        "notes": record.notes,
    }


def write_customer(db: DBSession, customer_id: str, payload: dict):
    record = db.query(CustomerRecord).filter_by(customer_id=customer_id).first()
    if not record:
        record = CustomerRecord(customer_id=customer_id)
        db.add(record)
    for field in ("name", "email", "notes"):
        if field in (payload or {}):
            setattr(record, field, payload[field])
    db.commit()
    return {"customer_id": customer_id, "status": "updated"}


def delete_customer(db: DBSession, customer_id: str):
    record = db.query(CustomerRecord).filter_by(customer_id=customer_id).first()
    if not record:
        return {"customer_id": customer_id, "status": "not_found"}
    record.deleted = True
    db.commit()
    return {"customer_id": customer_id, "status": "deleted"}