import sqlite3
import csv
from pathlib import Path
DB = Path(__file__).parent / 'videos.db'
OUT = Path(__file__).parent / 'to_label_video_type.csv'
conn = sqlite3.connect(str(DB))
cur = conn.cursor()
q = "SELECT video_id, title, link, class_num, subject, quarter, stream, language FROM videos WHERE video_type IS NULL"
rows = cur.execute(q).fetchall()
print(f'Found {len(rows)} rows with video_type IS NULL')
with OUT.open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['video_id','title','link','class_num','subject','quarter','stream','language'])
    for r in rows:
        writer.writerow(r)
conn.close()
print('Wrote', OUT)
