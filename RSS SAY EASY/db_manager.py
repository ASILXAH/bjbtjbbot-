import sqlite3
from typing import List, Dict, Optional
from pathlib import Path
import re
from collections import defaultdict

DB_PATH = Path(__file__).parent / "videos.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS videos (
            video_id TEXT PRIMARY KEY,
            title TEXT,
            link TEXT,
            class_num INTEGER,
            subject TEXT,
            quarter INTEGER,
            stream TEXT,
            video_type TEXT,
            language TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def add_video(video_id: str, title: str, link: str,
              class_num: Optional[int] = None, subject: Optional[str] = None,
              quarter: Optional[int] = None, stream: Optional[str] = None,
              video_type: Optional[str] = None,
              language: Optional[str] = None):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT OR IGNORE INTO videos
        (video_id, title, link, class_num, subject, quarter, stream, video_type, language)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (video_id, title, link, class_num, subject, quarter, stream, video_type, language)
    )
    conn.commit()
    conn.close()


def video_exists(video_id: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM videos WHERE video_id = ?", (video_id,))
    row = cur.fetchone()
    conn.close()
    return row is not None


def get_videos_by_filter(class_num: Optional[int] = None,
                         subject: Optional[str] = None,
                         quarter: Optional[int] = None,
                         stream: Optional[str] = None,
                         video_type: Optional[str] = None,
                         language: Optional[str] = None) -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    clauses = []
    params = []
    if class_num is not None:
        clauses.append("class_num = ?")
        params.append(class_num)
    if subject:
        clauses.append("subject = ?")
        params.append(subject)
    if quarter is not None:
        clauses.append("quarter = ?")
        params.append(quarter)
    if stream:
        # Treat 'ортақ' as videos without a stream (NULL) or explicitly marked 'ортақ'
        if stream == 'ортақ':
            clauses.append("(stream = ? OR stream IS NULL)")
            params.append(stream)
        else:
            clauses.append("stream = ?")
            params.append(stream)
    if video_type:
        clauses.append("video_type = ?")
        params.append(video_type)
    if language:
        clauses.append("language = ?")
        params.append(language)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    query = f"SELECT video_id, title, link, class_num, subject, quarter, stream, video_type, language FROM videos {where} ORDER BY rowid DESC"
    cur.execute(query, tuple(params))
    rows = cur.fetchall()
    conn.close()

    results = []
    for r in rows:
        results.append({
            'video_id': r[0],
            'title': r[1],
            'link': r[2],
            'class_num': r[3],
            'subject': r[4],
            'quarter': r[5],
            'stream': r[6],
            'video_type': r[7],
            'language': r[8]
        })
    return results


def get_distinct(field: str, db_path: str = DB_PATH, **filters):
    """Return distinct values for a column `field` applying optional filters.

    This is a small shim used by `keyboards.py` and other callers that expect
    a helper named `get_distinct(field, **filters)`. It returns a list of
    distinct non-NULL values ordered by frequency (most common first),
    falling back to alphabetical order if frequencies are equal.
    """
    if field is None:
        return []
    con = sqlite3.connect(db_path)
    cur = con.cursor()

    # Build WHERE clause and parameters from filters
    where_clauses = []
    params = []
    for k, v in filters.items():
        if v is None:
            continue
        where_clauses.append(f"{k} = ?")
        params.append(v)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    # Query distinct values and counts, prefer non-null values
    sql = f"SELECT {field}, COUNT(1) as cnt FROM videos {where_sql} AND {field} IS NOT NULL" if where_sql else f"SELECT {field}, COUNT(1) as cnt FROM videos WHERE {field} IS NOT NULL"
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
    except Exception:
        # Fallback: simpler query (avoid SQL injection by trusting callers within repo)
        sql = f"SELECT DISTINCT {field} FROM videos WHERE {field} IS NOT NULL"
        cur.execute(sql)
        rows = [(r[0], 1) for r in cur.fetchall()]

    con.close()

    # Sort by count desc then value
    rows_sorted = sorted(rows, key=lambda r: (-r[1], str(r[0])))
    return [r[0] for r in rows_sorted]


def get_distinct_subjects() -> List[str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT subject FROM videos WHERE subject IS NOT NULL ORDER BY subject")
    rows = [r[0] for r in cur.fetchall() if r[0] is not None]
    conn.close()
    return rows


def get_distinct_subjects_by_class(class_num: int) -> List[str]:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT DISTINCT subject FROM videos WHERE subject IS NOT NULL AND class_num = ? ORDER BY subject",
        (class_num,)
    )
    rows = [r[0] for r in cur.fetchall() if r[0] is not None]
    conn.close()
    return rows


def _normalize_text(s: str) -> str:
    if not s:
        return ""
    s = s.lower()
    # remove punctuation except cyrillic/latin letters and numbers and spaces
    s = re.sub(r"[^\w\s]|_", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def map_subject_to_keyword(db_subject: str, keywords: List[str]) -> Optional[str]:
    """Try to map a DB subject string to one of the canonical keywords.

    Strategy:
    - normalize both db_subject and keyword
    - exact match
    - keyword appears inside db_subject
    - db_subject appears inside keyword
    - otherwise return None
    """
    if not db_subject:
        return None
    n_db = _normalize_text(db_subject)
    for kw in keywords:
        n_kw = _normalize_text(kw)
        if not n_kw:
            continue
        if n_db == n_kw:
            return kw
    for kw in keywords:
        n_kw = _normalize_text(kw)
        if n_kw in n_db:
            return kw
    for kw in keywords:
        n_kw = _normalize_text(kw)
        if n_db in n_kw:
            return kw
    return None


def get_mapped_subjects_by_class(class_num: int, subject_keywords: Dict[str, str], sort_by: str = 'frequency', language: Optional[str] = None) -> List[str]:
    """Return a list of subject labels for a class mapped to canonical keywords when possible.

    - subject_keywords: dict mapping canonical keyword -> hashtag (from config)
    - sort_by: 'frequency' or 'alpha'
    Returns list of subject keys (canonical when mapped) or original DB subject if unmapped.
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    if language:
        cur.execute(
            "SELECT subject, COUNT(*) as cnt FROM videos WHERE subject IS NOT NULL AND class_num = ? AND language = ? GROUP BY subject",
            (class_num, language)
        )
    else:
        cur.execute(
            "SELECT subject, COUNT(*) as cnt FROM videos WHERE subject IS NOT NULL AND class_num = ? GROUP BY subject",
            (class_num,)
        )
    rows = cur.fetchall()
    conn.close()

    counts = defaultdict(int)
    keywords = list(subject_keywords.keys()) if subject_keywords else []
    for subj, cnt in rows:
        mapped = map_subject_to_keyword(subj, keywords)
        label = mapped if mapped is not None else subj
        counts[label] += cnt

    items = list(counts.items())
    if sort_by == 'frequency':
        items.sort(key=lambda x: x[1], reverse=True)
    else:
        items.sort(key=lambda x: (x[0] or "").lower())

    return [it[0] for it in items]


def get_classes_with_language(language: str) -> List[int]:
    """Return sorted list of class_num values that have at least one video with the given language."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT class_num FROM videos WHERE class_num IS NOT NULL AND language = ? ORDER BY class_num", (language,))
    rows = [r[0] for r in cur.fetchall() if r[0] is not None]
    conn.close()
    return rows


if __name__ == '__main__':
    init_db()
