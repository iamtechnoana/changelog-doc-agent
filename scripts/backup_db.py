"""Database backup — copies SQLite DB + ChromaDB to timestamped archive.

Usage: python scripts/backup_db.py
       python scripts/backup_db.py --output /backups/

Designed for cron: 0 4 * * * cd /app && python scripts/backup_db.py
"""

import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

BACKUP_DIR = Path("backups")


def backup(output_dir: str | None = None):
    dest = Path(output_dir) if output_dir else BACKUP_DIR
    dest.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    # SQLite DB
    db_src = Path("data/docagent.db")
    if db_src.exists():
        db_dest = dest / f"docagent_{ts}.db"
        shutil.copy2(db_src, db_dest)
        print(f"DB backup: {db_dest} ({db_dest.stat().st_size / 1024:.0f} KB)")
    else:
        print("DB file not found — skipping")

    # ChromaDB
    chroma_src = Path("data/chromadb")
    if chroma_src.exists():
        chroma_dest = dest / f"chromadb_{ts}"
        shutil.copytree(chroma_src, chroma_dest)
        size = sum(f.stat().st_size for f in chroma_dest.rglob("*") if f.is_file())
        print(f"ChromaDB backup: {chroma_dest} ({size / 1024:.0f} KB)")
    else:
        print("ChromaDB dir not found — skipping")

    # Cleanup old backups (keep last 7)
    db_backups = sorted(dest.glob("docagent_*.db"), reverse=True)
    for old in db_backups[7:]:
        old.unlink()
        print(f"Cleaned old backup: {old.name}")

    chroma_backups = sorted(dest.glob("chromadb_*"), reverse=True)
    for old in chroma_backups[7:]:
        shutil.rmtree(old)
        print(f"Cleaned old backup: {old.name}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Backup SQLite DB + ChromaDB")
    parser.add_argument("--output", help="Backup directory (default: ./backups/)")
    args = parser.parse_args()
    backup(args.output)
