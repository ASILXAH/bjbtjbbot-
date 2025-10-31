"""import_old_videos_youtube_api.py

Use YouTube Data API v3 to fetch all videos from channels since a given date and
store them into `videos.db` using `db_manager`.

Requires an API key. Provide it via `--api-key` or place `YOUTUBE_API_KEY = '<key>'` in `config.py`.

Usage:
    python import_old_videos_youtube_api.py --api-key YOUR_KEY --since 2025-09-01
    python import_old_videos_youtube_api.py --since 2025-09-01 --channels UCF1...,UCb9...

Note: This will page through playlists and may take time for channels with many videos.
"""
import argparse
import logging
from datetime import datetime, timezone
import time
from typing import List, Optional

import httpx

import db_manager
from config import YOUTUBE_CHANNEL_IDS, SUBJECT_KEYWORDS

try:
    from config import YOUTUBE_API_KEY
except Exception:
    YOUTUBE_API_KEY = None


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

API_BASE = 'https://www.googleapis.com/youtube/v3'


def isoformat_rfc3339(date_str: str) -> str:
    # Accept YYYY-MM-DD and convert to RFC3339 start of day UTC
    try:
        dt = datetime.fromisoformat(date_str)
    except Exception:
        dt = datetime.strptime(date_str, '%Y-%m-%d')
    return dt.replace(tzinfo=timezone.utc).isoformat()


def get_uploads_playlist_id(api_key: str, channel_id: str) -> Optional[str]:
    url = f"{API_BASE}/channels"
    params = {'part': 'contentDetails', 'id': channel_id, 'key': api_key}
    # Use a small retry loop to avoid transient network/read timeouts
    retries = 3
    backoff = 1.5
    last_exc = None
    for attempt in range(retries):
        try:
            r = httpx.get(url, params=params, timeout=20.0)
            r.raise_for_status()
            data = r.json()
            break
        except Exception as e:
            last_exc = e
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
                continue
            raise
    items = data.get('items', [])
    if not items:
        return None
    return items[0].get('contentDetails', {}).get('relatedPlaylists', {}).get('uploads')


def fetch_playlist_videos(api_key: str, playlist_id: str, published_after: Optional[str] = None) -> List[dict]:
    """Return list of dicts: {video_id, title, publishedAt, link}"""
    results = []
    url = f"{API_BASE}/playlistItems"
    params = {
        'part': 'snippet,contentDetails',
        'playlistId': playlist_id,
        'maxResults': 50,
        'key': api_key
    }
    next_token = None
    # Helper: perform http GET with retries/backoff
    def _get_with_retries(url, params, timeout=30.0, retries=3, backoff=1.5):
        last_exc = None
        for attempt in range(retries):
            try:
                r = httpx.get(url, params=params, timeout=timeout)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                last_exc = e
                if attempt < retries - 1:
                    time.sleep(backoff * (2 ** attempt))
                    continue
                raise

    while True:
        if next_token:
            params['pageToken'] = next_token
        data = _get_with_retries(url, params, timeout=30.0, retries=3, backoff=1.5)
        items = data.get('items', [])

        for it in items:
            sn = it.get('snippet', {})
            cd = it.get('contentDetails', {})
            video_id = cd.get('videoId') or sn.get('resourceId', {}).get('videoId')
            title = sn.get('title')
            published_at = sn.get('publishedAt') or cd.get('videoPublishedAt')
            if not video_id or not published_at:
                continue

            # only include if published_at >= published_after (or all if published_after is None)
            try:
                pub_dt = datetime.fromisoformat(published_at.replace('Z', '+00:00'))
            except Exception:
                pub_dt = None

            if published_after is None:
                include = True
            else:
                if pub_dt is None:
                    include = True
                else:
                    include = pub_dt >= datetime.fromisoformat(published_after)

            if include:
                results.append({
                    'video_id': video_id,
                    'title': title,
                    'publishedAt': published_at,
                    'link': f'https://youtu.be/{video_id}'
                })

        next_token = data.get('nextPageToken')
        if not next_token:
            break
        # small delay to avoid quota spikes
        time.sleep(0.1)
    return results


def parse_video_data(title: str) -> dict:
    title_lower = (title or "").lower()
    data = {
        'class_num': None,
        'subject': None,
        'quarter': None,
        'stream': None,
        'video_type': None,
        'language': None
    }
    import re
    # accept Kazakh 'сынып' (allow Latin 'c' too), typo 'сын', Russian 'класс', or English 'class'
    m = re.search(r"(\d+)[-\s]?(?:[сc]ынып|сын|класс|class)", title_lower)
    if m:
        try:
            data['class_num'] = int(m.group(1))
        except Exception:
            pass
    q = re.search(r"(\d+)[-\s]?(тоқсан)", title_lower)
    if q:
        try:
            data['quarter'] = int(q.group(1))
        except Exception:
            pass
    for keyword in SUBJECT_KEYWORDS.keys():
        if keyword in title_lower:
            data['subject'] = keyword
            break
    # Stream detection (ЖМБ / ҚГБ / ортақ) — accept variations with dots/spaces
    if re.search(r"ж\s*\.?\s*м\s*\.?\s*б", title_lower) or 'жмб' in title_lower:
        data['stream'] = 'жмб'
    elif re.search(r"қ\s*\.?\s*г\s*\.?\s*б", title_lower) or 'қгб' in title_lower:
        data['stream'] = 'қгб'
    elif 'ортақ' in title_lower or 'барлығы' in title_lower:
        data['stream'] = 'ортақ'
    # video_type detection (бжб / тжб) allowing spaces/dots/hyphens
    if re.search(r"б\s*\.?\s*ж\s*\.?\s*б", title_lower) or 'бжб' in title_lower:
        data['video_type'] = 'бжб'
    elif re.search(r"т\s*\.?\s*ж\s*\.?\s*б", title_lower) or 'тжб' in title_lower:
        data['video_type'] = 'тжб'
    # Recognize Russian test terms: СОР -> БЖБ, СОЧ -> ТЖБ
    if 'сор' in title_lower:
        data['video_type'] = 'бжб'
    if 'соч' in title_lower:
        data['video_type'] = 'тжб'
    # Language detection
    rus_cues = ['класс', 'русский', 'русский язык', 'сор', 'соч', 'сочинение']
    kaz_cues = ['сынып', 'қазақ', 'қазақ тілі', 'бжб', 'тжб']
    lang = None
    for cue in rus_cues:
        if cue in title_lower:
            lang = 'rus'
            break
    if lang is None:
        for cue in kaz_cues:
            if cue in title_lower:
                lang = 'kaz'
                break
    data['language'] = lang
    return data


def main():
    parser = argparse.ArgumentParser(description='Import old videos using YouTube Data API')
    parser.add_argument('--api-key', type=str, default=None, help='YouTube Data API key')
    parser.add_argument('--since', type=str, default=None, help='YYYY-MM-DD date to import from (inclusive)')
    parser.add_argument('--all', dest='all', action='store_true', help='Fetch all videos from uploads playlist (ignore --since)')
    parser.add_argument('--channels', type=str, default=None, help='Comma-separated channel IDs to process')
    args = parser.parse_args()

    api_key = args.api_key or YOUTUBE_API_KEY
    if not api_key:
        logging.error('API key is required. Provide --api-key or set YOUTUBE_API_KEY in config.py')
        return

    if not args.since and not args.all:
        logging.error('Either --since or --all must be provided. Use --all to fetch the entire uploads playlist.')
        return
    published_after = None if args.all else isoformat_rfc3339(args.since)

    channels = [c.strip() for c in args.channels.split(',')] if args.channels else YOUTUBE_CHANNEL_IDS

    db_manager.init_db()
    stats = {'added': 0, 'skipped': 0, 'failed': 0}

    for ch in channels:
        try:
            logging.info(f'Processing channel {ch}')
            uploads_playlist = get_uploads_playlist_id(api_key, ch)
            if not uploads_playlist:
                logging.warning(f'Could not find uploads playlist for {ch}')
                stats['failed'] += 1
                continue
            videos = fetch_playlist_videos(api_key, uploads_playlist, published_after)
            if args.all:
                logging.info(f'Found {len(videos)} videos (all) in channel {ch}')
            else:
                logging.info(f'Found {len(videos)} videos (published after {args.since}) in channel {ch}')
            for v in videos:
                vid = v['video_id']
                if db_manager.video_exists(vid):
                    stats['skipped'] += 1
                    continue
                meta = parse_video_data(v.get('title'))
                # Import all videos regardless of whether video_type was detected.
                # Previously we skipped videos without a detected БЖБ/ТЖБ, but
                # we want the DB to contain all videos (video_type may be NULL).
                try:
                    db_manager.add_video(
                        video_id=vid,
                        title=v.get('title'),
                        link=v.get('link'),
                        class_num=meta.get('class_num'),
                        subject=meta.get('subject'),
                        quarter=meta.get('quarter'),
                        stream=meta.get('stream'),
                        video_type=meta.get('video_type'),
                        language=meta.get('language')
                    )
                    stats['added'] += 1
                except Exception as e:
                    logging.error(f'Error inserting {vid}: {e}')
                    stats['failed'] += 1
            # small pause to avoid quota bursts
            time.sleep(0.2)
        except Exception as e:
            logging.exception(f'Channel {ch} processing failed: {e}')
            stats['failed'] += 1

    logging.info(f"Import finished. added={stats['added']} skipped={stats['skipped']} failed={stats['failed']}")


if __name__ == '__main__':
    main()
