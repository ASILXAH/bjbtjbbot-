#!/usr/bin/env python3
import sqlite3
from pathlib import Path
DB = Path(__file__).parent / 'videos.db'
if not DB.exists():
    print('videos.db not found at', DB)
    raise SystemExit(1)
conn = sqlite3.connect(str(DB))
cur = conn.cursor()

total = cur.execute('SELECT COUNT(*) FROM videos').fetchone()[0]
null_class = cur.execute('SELECT COUNT(*) FROM videos WHERE class_num IS NULL').fetchone()[0]
null_video_type = cur.execute('SELECT COUNT(*) FROM videos WHERE video_type IS NULL').fetchone()[0]
null_stream = cur.execute('SELECT COUNT(*) FROM videos WHERE stream IS NULL').fetchone()[0]
print(f'total_rows={total}')
print(f'class_num NULL={null_class}')
print(f'video_type NULL={null_video_type}')
print(f'stream NULL={null_stream}')

print('\nCounts per class (1..11):')
for c in range(1,12):
    cnt = cur.execute('SELECT COUNT(*) FROM videos WHERE class_num=?',(c,)).fetchone()[0]
    cnt_stream = cur.execute('SELECT COUNT(*) FROM videos WHERE class_num=? AND stream IS NOT NULL',(c,)).fetchone()[0]
    cnt_vt = cur.execute('SELECT COUNT(*) FROM videos WHERE class_num=? AND video_type IS NOT NULL',(c,)).fetchone()[0]
    print(f'class {c}: total={cnt}, with_stream={cnt_stream}, with_video_type={cnt_vt}')

print('\nSample rows with class_num NULL (up to 10):')
rows = cur.execute('SELECT video_id, title, link FROM videos WHERE class_num IS NULL LIMIT 10').fetchall()
for r in rows:
    print(r)

conn.close()
