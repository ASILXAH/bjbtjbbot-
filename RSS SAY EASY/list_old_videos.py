"""List and export videos older than N days for configured channels.

Usage:
    python list_old_videos.py --days 365
    python list_old_videos.py --days 365 --channels UCF1...,UCb9...

Output:
    - Prints per-channel counts and total
    - Writes CSV files `old_videos_<channel_id>.csv` and `old_videos_all.csv` in the workspace
"""
from datetime import datetime, timedelta
import csv
import argparse
import logging
from typing import List

import import_old_videos_youtube_api as yt_api_mod
from config import YOUTUBE_CHANNEL_IDS
try:
    from config import YOUTUBE_API_KEY
except Exception:
    YOUTUBE_API_KEY = None


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def isoparse(dt_str: str) -> datetime:
    # publishedAt is ISO timestamp ending with Z
    try:
        return datetime.fromisoformat(dt_str.replace('Z', '+00:00'))
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser(description='List videos older than N days per channel')
    parser.add_argument('--days', type=int, default=365, help='Number of days to consider (default 365)')
    parser.add_argument('--channels', type=str, default=None, help='Comma-separated channel IDs to check')
    parser.add_argument('--no-csv', dest='no_csv', action='store_true', help="Don't write CSV files")
    args = parser.parse_args()

    api_key = YOUTUBE_API_KEY
    if not api_key:
        logging.error('No YOUTUBE_API_KEY found in config.py. Please set it or pass via environment.')
        return

    channels: List[str] = [c.strip() for c in args.channels.split(',')] if args.channels else YOUTUBE_CHANNEL_IDS
    cutoff = datetime.utcnow() - timedelta(days=args.days)
    logging.info(f'Checking videos older than {args.days} days (before {cutoff.date().isoformat()})')

    all_rows = []
    total_old = 0
    for ch in channels:
        try:
            logging.info(f'Processing channel {ch}')
            uploads = yt_api_mod.get_uploads_playlist_id(api_key, ch)
            if not uploads:
                logging.warning(f'Could not find uploads playlist for {ch}')
                continue
            videos = yt_api_mod.fetch_playlist_videos(api_key, uploads, published_after=None)
            old = [v for v in videos if isoparse(v.get('publishedAt')) and isoparse(v.get('publishedAt')) < cutoff]
            logging.info(f'Channel {ch}: total videos fetched={len(videos)}, older than {args.days} days={len(old)}')
            total_old += len(old)

            if not args.no_csv:
                fname = f'old_videos_{ch}.csv'
                with open(fname, 'w', newline='', encoding='utf-8') as fh:
                    w = csv.DictWriter(fh, fieldnames=['channel_id', 'video_id', 'title', 'link', 'publishedAt'])
                    w.writeheader()
                    for v in old:
                        w.writerow({'channel_id': ch, 'video_id': v.get('video_id'), 'title': v.get('title'), 'link': v.get('link'), 'publishedAt': v.get('publishedAt')})
                logging.info(f'Wrote {len(old)} rows to {fname}')

            all_rows.extend([{'channel_id': ch, **v} for v in old])
        except Exception as e:
            logging.exception(f'Failed processing channel {ch}: {e}')

    logging.info(f'Total videos older than {args.days} days across {len(channels)} channels: {total_old}')
    if not args.no_csv:
        out_all = 'old_videos_all.csv'
        with open(out_all, 'w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=['channel_id', 'video_id', 'title', 'link', 'publishedAt'])
            w.writeheader()
            for r in all_rows:
                w.writerow({'channel_id': r.get('channel_id'), 'video_id': r.get('video_id'), 'title': r.get('title'), 'link': r.get('link'), 'publishedAt': r.get('publishedAt')})
        logging.info(f'Wrote combined CSV {out_all} with {len(all_rows)} rows')


if __name__ == '__main__':
    main()
