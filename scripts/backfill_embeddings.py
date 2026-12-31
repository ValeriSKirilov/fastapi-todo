import argparse
import logging

from sqlalchemy import select

from app.database import SessionLocal
from app.models.item import Item
from app.services.embeddings import close_embed_client, embed_item_text

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def backfill_embeddings(batch_size: int = 20, force: bool = False) -> tuple[int, int]:
    db = SessionLocal()
    embedded = 0
    failed = 0
    pending = 0

    try:
        stmt = select(Item).order_by(Item.id.asc())
        if not force:
            stmt = stmt.where(Item.embedding.is_(None))

        items = db.scalars(stmt).all()
        total = len(items)
        logger.info("Found %d item(s) to embed.", total)

        for item in items:
            vector = embed_item_text(item.title, item.description)
            if vector is None:
                failed += 1
                logger.warning("Failed to embed item %d (%r).", item.id, item.title)
                continue

            item.embedding = vector
            embedded += 1
            pending += 1

            if pending >= batch_size:
                db.commit()
                pending = 0
                logger.info("Progress: %d/%d embedded...", embedded, total)

        if pending > 0:
            db.commit()

        logger.info(
            "Backfill complete: %d embedded, %d failed (out of %d).",
            embedded,
            failed,
            total,
        )
        return embedded, failed
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        close_embed_client()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate embeddings for items missing a vector in PostgreSQL."
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
        help="Number of items to commit per batch (default: 20).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-embed all items, even those that already have an embedding.",
    )
    args = parser.parse_args()
    backfill_embeddings(batch_size=args.batch_size, force=args.force)


if __name__ == "__main__":
    main()
