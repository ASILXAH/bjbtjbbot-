"""import_old_videos.py

Сценарий: берілген YouTube каналдарының RSS ленталарын қарап, берілген күннен (since)
бастап шыққан видеоларды локалдық `videos.db` базасына импорттайды.

Шектеулер: YouTube RSS тек соңғы бірнеше видеоны қайтарады (әдетте ~15). Егер сізге
тарихи барлық видеолар қажет болса — YouTube Data API пайдалану қажет.

Қолдану:
    python import_old_videos.py --since 2025-09-01
    python import_old_videos.py --since 2025-09-01 --channels UCF1...,UCb9...

"""
import argparse
import logging
from datetime import datetime, timezone
import httpx
import xml.etree.ElementTree as ET
from typing import Optional

import db_manager
from config import YOUTUBE_CHANNEL_IDS, SUBJECT_KEYWORDS


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def parse_published_date(pub_text: str) -> Optional[datetime]:
    if not pub_text:
        return None
    try:
        # Atom timestamps often look like: 2025-10-31T12:34:56+00:00 or with Z
        s = pub_text.strip()
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        return datetime.fromisoformat(s)
    except Exception:
        try:
            # fallback: try to parse without timezone
            return datetime.strptime(pub_text.split('.')[0], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
        except Exception:
            return None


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

    # Recognize Russian test terms: СОР -> treat as БЖБ, СОЧ -> treat as ТЖБ
    if 'сор' in title_lower:
        # if parser hasn't already set a video_type, or even if it has, map SOR -> бжб
        data['video_type'] = 'бжб'
    if 'соч' in title_lower:
        data['video_type'] = 'тжб'

    # Language detection heuristics
    # Russian cues
    rus_cues = ['класс', 'русский', 'русский язык', 'сор', 'соч', 'сочинение']
    # Kazakh cues
    kaz_cues = ['сынып', 'қазақ', 'қазақ тілі', 'бжб', 'тжб']
    # prefer explicit cues; if both present, prefer whichever appears first in title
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


def process_channel(channel_id: str, since_dt: datetime, stats: dict):
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    logging.info(f"Processing channel {channel_id} -> {rss_url}")
    try:
        resp = httpx.get(rss_url, timeout=15.0)
        resp.raise_for_status()
    except Exception as e:
        logging.error(f"Failed to fetch RSS for {channel_id}: {e}")
        stats['failed'] += 1
        return

    try:
        root = ET.fromstring(resp.content)
    except Exception as e:
        logging.error(f"Failed to parse XML for {channel_id}: {e}")
        stats['failed'] += 1
        return

    namespaces = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    entries = root.findall('atom:entry', namespaces)
    logging.info(f"Found {len(entries)} entries in RSS for {channel_id}")

    added = 0
    skipped = 0
    for entry in entries:
        vid_el = entry.find('yt:videoId', namespaces)
        title_el = entry.find('atom:title', namespaces)
        link_el = entry.find('atom:link', namespaces)
        pub_el = entry.find('atom:published', namespaces) or entry.find('published')

        if vid_el is None or title_el is None or link_el is None:
            continue

        video_id = vid_el.text
        title = title_el.text or ''
        link = link_el.attrib.get('href')
        pub_dt = parse_published_date((pub_el.text if pub_el is not None else None) or '')
        if pub_dt is None:
            # if no date, treat as recent -> include
            include = True
        else:
            include = pub_dt >= since_dt

        if not include:
            skipped += 1
            continue

        if db_manager.video_exists(video_id):
            skipped += 1
            continue

        # parse metadata and insert
        meta = parse_video_data(title)
        try:
            db_manager.add_video(
                video_id=video_id,
                title=title,
                link=link,
                    class_num=meta.get('class_num'),
                    subject=meta.get('subject'),
                    quarter=meta.get('quarter'),
                    stream=meta.get('stream'),
                    video_type=meta.get('video_type'),
                    language=meta.get('language')
            )
            added += 1
        except Exception as e:
            logging.error(f"DB insert error for {video_id}: {e}")
            skipped += 1

    stats['added'] += added
    stats['skipped'] += skipped
    logging.info(f"Channel {channel_id} done: added={added}, skipped={skipped}")


def main():
    parser = argparse.ArgumentParser(description='Import old videos from YouTube RSS into videos.db')
    parser.add_argument('--since', type=str, default=None, help='YYYY-MM-DD date to import from (inclusive)')
    parser.add_argument('--channels', type=str, default=None, help='Comma-separated channel IDs to process')
    args = parser.parse_args()

    if args.since:
        try:
            since_dt = datetime.fromisoformat(args.since)
        except Exception:
            try:
                since_dt = datetime.strptime(args.since, '%Y-%m-%d')
            except Exception:
                logging.error('Invalid --since value. Use YYYY-MM-DD')
                return
        # normalize to start of day UTC
        since_dt = since_dt.replace(tzinfo=timezone.utc)
    else:
        # default: 1st of current year Sept 1? We'll default to 2025-09-01 to follow request context
        since_dt = datetime(2025, 9, 1, tzinfo=timezone.utc)

    channels = [c.strip() for c in args.channels.split(',')] if args.channels else YOUTUBE_CHANNEL_IDS

    db_manager.init_db()

    stats = {'added': 0, 'skipped': 0, 'failed': 0}
    for ch in channels:
        process_channel(ch, since_dt, stats)

    logging.info(f"Import finished. added={stats['added']} skipped={stats['skipped']} failed={stats['failed']}")


if __name__ == '__main__':
    main()
