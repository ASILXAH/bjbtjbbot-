#!/usr/bin/env python3
"""Migration script: re-parse titles and fix class_num NULL rows in videos.db.

Usage:
    python migrate_fix_classnum.py        # will apply updates
    python migrate_fix_classnum.py --dry-run  # just show what would change

This script imports the same parser used by `import_old_videos.py` so the
parsing logic stays consistent with recent fixes.
"""
from pathlib import Path
import sqlite3
import argparse
import logging
import sys

ROOT = Path(__file__).parent
DB_PATH = ROOT / "videos.db"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def load_parser():
    # import the RSS/API parser which contains parse_video_data
    # we import by filename module import_old_videos
    try:
        import import_old_videos as importer
        return importer.parse_video_data
    except Exception as e:
        logging.error(f"Failed to import parser from import_old_videos.py: {e}")
        return None


def run(dry_run: bool = False, limit: int | None = None):
    parse_fn = load_parser()
    if parse_fn is None:
        logging.error("Parser not available; aborting.")
        return 1

    if not DB_PATH.exists():
        logging.error(f"Database not found at {DB_PATH}")
        return 1

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    # find rows where class_num IS NULL
    q = "SELECT video_id, title, class_num FROM videos WHERE class_num IS NULL"
    if limit:
        q = q + f" LIMIT {int(limit)}"
    cur.execute(q)
    rows = cur.fetchall()
    logging.info(f"Found {len(rows)} rows with class_num IS NULL")

    to_update = []
    for vid, title, _ in rows:
        if not title:
            continue
        parsed = parse_fn(title)
        cls = parsed.get('class_num') if isinstance(parsed, dict) else None
        if isinstance(cls, int) and 1 <= cls <= 11:
            to_update.append((vid, cls))

    logging.info(f"Parser suggests {len(to_update)} rows to update")

    if dry_run:
        for vid, cls in to_update:
            print(f"Would update: {vid} -> class_num={cls}")
        logging.info("Dry run complete. No DB changes applied.")
        conn.close()
        return 0

    # apply updates
    updated = 0
    for vid, cls in to_update:
        try:
            cur.execute("UPDATE videos SET class_num = ? WHERE video_id = ?", (cls, vid))
            updated += cur.rowcount
        except Exception as e:
            logging.error(f"Failed to update {vid}: {e}")
    conn.commit()
    conn.close()
    logging.info(f"Applied updates to {updated} rows")
    return 0


def main():
    parser = argparse.ArgumentParser(description='Repair class_num NULLs by re-parsing titles')
    parser.add_argument('--dry-run', action='store_true', help='Do not modify DB; only show proposed changes')
    parser.add_argument('--limit', type=int, default=None, help='Limit rows processed (for testing)')
    args = parser.parse_args()
    code = run(dry_run=args.dry_run, limit=args.limit)
    sys.exit(code)


if __name__ == '__main__':
    main()
