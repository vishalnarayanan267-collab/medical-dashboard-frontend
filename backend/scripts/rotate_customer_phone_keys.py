"""Re-encrypt customer phone values with the active key version.

Dry-run is the default. Use --apply only after a verified backup and a reviewed
keyring rollout containing both old and new key versions.
"""
import argparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.database import get_engine
from app.models import Customer
from app.phone_crypto import decrypt_customer_phone, encrypt_customer_phone
from app.config import get_settings


def main():
    parser = argparse.ArgumentParser(description="Rotate encrypted customer phone key versions.")
    parser.add_argument("--company-id", required=True, type=UUID)
    parser.add_argument("--batch-size", type=int, default=250)
    parser.add_argument("--apply", action="store_true", help="Commit changes; otherwise perform a dry run.")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 1000:
        parser.error("--batch-size must be between 1 and 1000.")

    active_version = get_settings().customer_phone_active_key_version
    factory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    scanned = changed = 0
    last_id = None

    with factory() as db:
        db.info["company_id"] = str(args.company_id)
        while True:
            query = select(Customer).where(
                Customer.company_id == args.company_id,
                Customer.phone_ciphertext.is_not(None),
                Customer.phone_key_version != active_version,
            )
            if last_id is not None:
                query = query.where(Customer.id > last_id)
            batch = db.scalars(query.order_by(Customer.id).limit(args.batch_size)).all()
            if not batch:
                break
            for customer in batch:
                phone = decrypt_customer_phone(
                    customer.phone_ciphertext,
                    customer.phone_key_version or "",
                    str(customer.company_id),
                )
                encrypted, version = encrypt_customer_phone(phone, str(customer.company_id))
                scanned += 1
                if args.apply:
                    customer.phone_ciphertext = encrypted
                    customer.phone_key_version = version
                    changed += 1
            last_id = batch[-1].id
            if args.apply:
                db.commit()
            else:
                db.rollback()
                db.info["company_id"] = str(args.company_id)
        if not args.apply:
            db.rollback()

    mode = "APPLIED" if args.apply else "DRY RUN"
    print(f"{mode}: scanned={scanned}, re-encrypted={changed}, target_key_version={active_version}")
    if not args.apply:
        print("No database changes were committed. Re-run with --apply only after backup verification.")


if __name__ == "__main__":
    main()
