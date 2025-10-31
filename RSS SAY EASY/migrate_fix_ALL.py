#!/usr/bin/env python3
"""Full migration: re-parse titles and fill class_num and video_type (and optionally stream/subject/quarter).

This script will:
 - find rows where class_num IS NULL OR video_type IS NULL
 - re-run the latest parse_video_data (from import_old_videos.py)
 - update the DB row fields when parsed values are available

Use --dry-run to preview changes without applying them.
"""
from pathlib import Path
import sqlite3
import argparse
import logging
import sys

ROOT = Path(__file__).parent
DB_PATH = ROOT / 'videos.db'

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def load_parser():
    try:
        import import_old_videos as importer
        return importer.parse_video_data
    except Exception as e:
        logging.error(f'Failed to import parser from import_old_videos.py: {e}')
        return None


def run(dry_run: bool = False, limit: int | None = None, do_all: bool = False):
    parse_fn = load_parser()
    if parse_fn is None:
        return 2

    if not DB_PATH.exists():
        logging.error(f'Database not found at {DB_PATH}')
        return 3

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    if do_all:
        q = "SELECT video_id, title, class_num, video_type, stream, subject, quarter, language FROM videos"
    else:
        q = "SELECT video_id, title, class_num, video_type, stream, subject, quarter, language FROM videos WHERE class_num IS NULL OR video_type IS NULL OR language IS NULL"
    if limit:
        q = q + f" LIMIT {int(limit)}"
    cur.execute(q)
    rows = cur.fetchall()
    if do_all:
        logging.info(f'Found {len(rows)} rows (full table re-parse)')
    else:
        logging.info(f'Found {len(rows)} rows with class_num NULL or video_type NULL or language NULL')

    updates = []
    for vid, title, class_num, video_type, stream, subject, quarter, language in rows:
        title_text = title or ''
        parsed = parse_fn(title_text)
        if not isinstance(parsed, dict):
            continue
        new_class = parsed.get('class_num')
        new_vtype = parsed.get('video_type')
        new_lang = parsed.get('language')
        new_stream = parsed.get('stream')
        new_subject = parsed.get('subject')
        new_quarter = parsed.get('quarter')

        to_set = {}
        # Only set these core fields when we can confidently detect them.
        # When running with --all we still only overwrite language/video_type/class
        # when the parser gives a confident value.
        if (class_num is None or do_all) and isinstance(new_class, int) and 1 <= new_class <= 11:
            to_set['class_num'] = new_class
        if (video_type is None or do_all) and new_vtype in ('бжб', 'тжб'):
            to_set['video_type'] = new_vtype
        if (language is None or do_all) and new_lang in ('kaz', 'rus'):
            to_set['language'] = new_lang
        # Optionally fill stream/subject/quarter if they are NULL and parsed
        if stream is None and new_stream:
            to_set['stream'] = new_stream
        if subject is None and new_subject:
            to_set['subject'] = new_subject
        if quarter is None and isinstance(new_quarter, int) and 1 <= new_quarter <= 4:
            to_set['quarter'] = new_quarter

        if to_set:
            updates.append((vid, to_set))

    logging.info(f'Parser suggests updates for {len(updates)} rows')

    if dry_run:
        for vid, changes in updates:
            print(f'Would update {vid}: {changes}')
        logging.info('Dry-run complete. No DB changes applied.')
        conn.close()
        return 0

    applied = 0
    for vid, changes in updates:
        cols = []
        vals = []
        for k, v in changes.items():
            cols.append(f"{k} = ?")
            vals.append(v)
        vals.append(vid)
        sql = f"UPDATE videos SET {', '.join(cols)} WHERE video_id = ?"
        try:
            cur.execute(sql, tuple(vals))
            applied += cur.rowcount
        except Exception as e:
            logging.error(f'Failed to update {vid}: {e}')
    conn.commit()
    conn.close()
    logging.info(f'Applied updates to {applied} rows')
    return 0


def main():
    parser = argparse.ArgumentParser(description='Repair class_num and video_type NULLs by re-parsing titles')
    parser.add_argument('--dry-run', action='store_true', help='Do not modify DB; only show proposed changes')
    parser.add_argument('--limit', type=int, default=None, help='Limit rows processed (for testing)')
    parser.add_argument('--all', dest='do_all', action='store_true', help='Re-parse the entire videos table (all rows)')
    args = parser.parse_args()
    code = run(dry_run=args.dry_run, limit=args.limit, do_all=args.do_all)
    sys.exit(code)


if __name__ == '__main__':
    main()
