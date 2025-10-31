import httpx
import xml.etree.ElementTree as ET
from config import YOUTUBE_CHANNEL_IDS

def fetch_channel_videos(channel_id, limit=5):
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            r = client.get(url)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            ns = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
            entries = root.findall('atom:entry', ns)
            out = []
            for e in entries[:limit]:
                title_el = e.find('atom:title', ns)
                link_el = e.find('atom:link', ns)
                vid_el = e.find('yt:videoId', ns)
                title = title_el.text if title_el is not None else '<no title>'
                link = link_el.attrib.get('href') if link_el is not None else (f'https://youtu.be/{vid_el.text}' if vid_el is not None else '<no link>')
                out.append((title.strip(), link))
            return out
    except Exception as e:
        return [('ERROR: ' + str(e), '')]

def main():
    for ch in YOUTUBE_CHANNEL_IDS:
        print(f"=== Channel: {ch} ===")
        vids = fetch_channel_videos(ch, limit=10)
        if not vids:
            print("(no videos)")
            continue
        for t, l in vids:
            print(f"- {t}\n  {l}")
        print()

if __name__ == '__main__':
    main()
