"""Count and export videos older than N days using direct YouTube Data API calls.

This script avoids importing other project modules that may have side-effects.
"""
from datetime import datetime, timedelta, timezone
import httpx
import csv
import argparse
import logging
from config import YOUTUBE_CHANNEL_IDS
try:
    from config import YOUTUBE_API_KEY
except Exception:
    YOUTUBE_API_KEY = None

API_BASE = 'https://www.googleapis.com/youtube/v3'

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def get_uploads_playlist_id(api_key: str, channel_id: str):
    url = f"{API_BASE}/channels"
    params = {'part': 'contentDetails', 'id': channel_id, 'key': api_key}
    r = httpx.get(url, params=params, timeout=20.0)
    r.raise_for_status()
    data = r.json()
    items = data.get('items', [])
    if not items:
        return None
    return items[0].get('contentDetails', {}).get('relatedPlaylists', {}).get('uploads')


def iter_playlist_items(api_key: str, playlist_id: str):
    url = f"{API_BASE}/playlistItems"
    params = {'part': 'snippet,contentDetails', 'playlistId': playlist_id, 'maxResults': 50, 'key': api_key}
    next_token = None
    while True:
        if next_token:
            params['pageToken'] = next_token
        r = httpx.get(url, params=params, timeout=30.0)
        r.raise_for_status()
        data = r.json()
        items = data.get('items', [])
        for it in items:
            sn = it.get('snippet', {})
            cd = it.get('contentDetails', {})
            video_id = cd.get('videoId') or sn.get('resourceId', {}).get('videoId')
            title = sn.get('title')
            published_at = sn.get('publishedAt') or cd.get('videoPublishedAt')
            if not video_id or not published_at:
                continue
            yield {'video_id': video_id, 'title': title, 'publishedAt': published_at, 'link': f'https://youtu.be/{video_id}'}
        next_token = data.get('nextPageToken')
        if not next_token:
            break


def main():
    parser = argparse.ArgumentParser(description='Count videos older than N days per channel (direct API)')
    parser.add_argument('--days', type=int, default=365)
    parser.add_argument('--channels', type=str, default=None)
    parser.add_argument('--no-csv', dest='no_csv', action='store_true')
    args = parser.parse_args()

    api_key = YOUTUBE_API_KEY
    if not api_key:
        logging.error('YOUTUBE_API_KEY not set in config.py')
        return

    channels = [c.strip() for c in args.channels.split(',')] if args.channels else YOUTUBE_CHANNEL_IDS
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    total_old = 0
    all_rows = []
    for ch in channels:
        logging.info(f'Processing channel {ch}')
        uploads = get_uploads_playlist_id(api_key, ch)
        if not uploads:
            logging.warning(f'No uploads playlist for {ch}')
            continue
        count_total = 0
        old_list = []
        for item in iter_playlist_items(api_key, uploads):
            count_total += 1
            try:
                pub = datetime.fromisoformat(item['publishedAt'].replace('Z', '+00:00'))
            except Exception:
                pub = None
            if pub and pub < cutoff:
                old_list.append(item)
        logging.info(f'Channel {ch}: total videos={count_total}, older than {args.days} days={len(old_list)}')
        total_old += len(old_list)
        if not args.no_csv:
            fname = f'old_videos_{ch}.csv'
            with open(fname, 'w', newline='', encoding='utf-8') as fh:
                w = csv.DictWriter(fh, fieldnames=['channel_id', 'video_id', 'title', 'link', 'publishedAt'])
                w.writeheader()
                for v in old_list:
                    w.writerow({'channel_id': ch, 'video_id': v['video_id'], 'title': v['title'], 'link': v['link'], 'publishedAt': v['publishedAt']})
            logging.info(f'Wrote {len(old_list)} rows to {fname}')
        all_rows.extend([{'channel_id': ch, **v} for v in old_list])

    logging.info(f'Total old videos across {len(channels)} channels: {total_old}')
    if not args.no_csv:
        out_all = 'old_videos_all.csv'
        with open(out_all, 'w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=['channel_id', 'video_id', 'title', 'link', 'publishedAt'])
            w.writeheader()
            for r in all_rows:
                w.writerow({'channel_id': r['channel_id'], 'video_id': r['video_id'], 'title': r['title'], 'link': r['link'], 'publishedAt': r['publishedAt']})
        logging.info(f'Wrote combined CSV {out_all} with {len(all_rows)} rows')


if __name__ == '__main__':
    main()
