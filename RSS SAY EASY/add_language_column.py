import sqlite3
conn = sqlite3.connect('videos.db')
cur = conn.cursor()
cur.execute("PRAGMA table_info(videos)")
cols = [r[1] for r in cur.fetchall()]
print('existing cols:', cols)
if 'language' not in cols:
    print('Adding language column...')
    cur.execute("ALTER TABLE videos ADD COLUMN language TEXT")
    conn.commit()
    print('Added language column')
else:
    print('language column already present')
conn.close()
