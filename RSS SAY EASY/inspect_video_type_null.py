#!/usr/bin/env python3
import sqlite3
from pathlib import Path
DB = Path(__file__).parent / 'videos.db'
if not DB.exists():
    print('videos.db not found at', DB)
    raise SystemExit(1)
conn = sqlite3.connect(str(DB))
cur = conn.cursor()

print('Total with video_type NULL:', cur.execute('SELECT COUNT(*) FROM videos WHERE video_type IS NULL').fetchone()[0])
print('\nTop 30 most common titles among NULL video_type:')
rows = cur.execute("SELECT title, COUNT(*) AS c FROM videos WHERE video_type IS NULL GROUP BY title ORDER BY c DESC LIMIT 30").fetchall()
for t, c in rows:
    print(c, t[:200].replace('\n',' '))

print('\nSample rows (first 30) with NULL video_type:')
rows2 = cur.execute("SELECT video_id, title, class_num, stream FROM videos WHERE video_type IS NULL LIMIT 30").fetchall()
for r in rows2:
    print(r)

conn.close()
