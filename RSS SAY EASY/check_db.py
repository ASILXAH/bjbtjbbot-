import sqlite3
import json
from pathlib import Path

DB = Path(__file__).parent / 'videos.db'

if not DB.exists():
    print('videos.db not found at', DB)
    raise SystemExit(1)

conn = sqlite3.connect(DB)
cur = conn.cursor()
cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='videos'")
if cur.fetchone()[0] == 0:
    print('Table videos does not exist')
    conn.close()
    raise SystemExit(1)

cur.execute('SELECT count(*) FROM videos')
cnt = cur.fetchone()[0]
print('rows =', cnt)
cur.execute('SELECT video_id,title,link,class_num,subject,quarter,stream,video_type FROM videos LIMIT 20')
rows = cur.fetchall()
print(json.dumps(rows, ensure_ascii=False, indent=2))
conn.close()
