"""Admin provisioning CLI (no public admin registration).
Usage: python -m app.cli create-admin --email a@b.com --name "Admin" --password '...'
       python -m app.cli seed
       python -m app.cli ai-status
       python -m app.cli dataset-register --file data.csv --name "Real cohort" [--synthetic]
       python -m app.cli train-smoke   (synthetic pipeline check; can never deploy)
"""
import argparse
import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Role, User
from app.db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(prog="skillbridge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", default="Platform Admin")
    admin.add_argument("--password", default=None, help="Prompted securely if omitted")
    sub.add_parser("seed")
    sub.add_parser("ai-status")
    sub.add_parser("train-smoke")
    dataset = sub.add_parser("dataset-register")
    dataset.add_argument("--file", required=True)
    dataset.add_argument("--name", required=True)
    dataset.add_argument("--task", default="performance_prediction")
    dataset.add_argument("--synthetic", action="store_true",
                         help="Mark SYNTHETIC_SMOKE (can never approve/deploy)")
    args = parser.parse_args()

    if args.command == "seed":
        from app.seed import seed_all
        with SessionLocal() as db:
            seed_all(db)
        return
    if args.command == "ai-status":
        import json

        from app.modules.ai.embeddings.providers import get_embedding_provider
        from app.modules.ai.providers.llm import get_llm_provider
        from app.modules.ai.wellbeing.status import wellbeing_ai_status
        print(json.dumps({"provider": get_llm_provider().status(),
                          "embedding": get_embedding_provider().status(),
                          "wellbeing": wellbeing_ai_status()}, indent=2))
        return
    if args.command in ("dataset-register", "train-smoke"):
        import hashlib
        import json
        from pathlib import Path

        from app.core.storage import get_storage
        from app.db.models_phase3 import AiDataset
        from app.modules.ai.training.linear import (parse_and_validate_csv,
                                                    rows_to_csv,
                                                    synthetic_smoke_rows)
        if args.command == "train-smoke":
            data = rows_to_csv(synthetic_smoke_rows())
            name, source = "Synthetic smoke (CLI)", "SYNTHETIC_SMOKE"
        else:
            data = Path(args.file).read_bytes()
            name = args.name
            source = "SYNTHETIC_SMOKE" if args.synthetic else "REAL"
        rows, report = parse_and_validate_csv(data)
        print(json.dumps(report, indent=2))
        if not report["valid"]:
            raise SystemExit("Dataset validation failed; not registered")
        with SessionLocal() as db:
            admin = db.scalar(select(User).where(User.role == Role.ADMIN))
            record = AiDataset(
                name=name, task="performance_prediction", source_type=source,
                status="REGISTERED",
                schema_json=json.dumps({"validation": report}),
                row_count=len(rows), checksum=hashlib.sha256(data).hexdigest(),
                created_by=admin.id if admin else None)
            record.storage_key = get_storage().save("ai-datasets", data, ".csv")
            db.add(record)
            db.commit()
            print(f"Dataset registered: {record.id} ({source}, {len(rows)} rows)")
            if args.command == "train-smoke":
                from app.modules.ai.services import train_model
                if admin is None:
                    raise SystemExit("train-smoke needs an admin user (seed first)")
                version = train_model(db, admin, record, "ridge", 1.0)
                db.commit()
                print(f"Smoke model trained: {version.version} "
                      f"status={version.status} metrics={version.metrics_json}")
                print("Synthetic model: approval/deployment are blocked by design.")
        return
    password = args.password or getpass.getpass("Admin password: ")
    if len(password) < 10:
        raise SystemExit("Admin password must be at least 10 characters")
    with SessionLocal() as db:
        email = args.email.lower()
        if db.scalar(select(User).where(User.email == email)):
            raise SystemExit("A user with that email already exists")
        db.add(User(email=email, password_hash=hash_password(password),
                    full_name=args.name, role=Role.ADMIN, email_verified=True))
        db.commit()
    print(f"Admin created: {email}")


if __name__ == "__main__":
    main()
