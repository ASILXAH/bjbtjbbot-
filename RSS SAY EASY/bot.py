# bot.py

import asyncio
import httpx  # Асинхронды HTTP сұраулары үшін
import xml.etree.ElementTree as ET # RSS (XML) оқу үшін
import json
import logging
import re  # Хэштегтерді "ақылды" талдау үшін (Regex)
from aiogram import Bot, Dispatcher
from aiogram.types import Message, CallbackQuery
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command

# Жаңа модульдер
import db_manager
import keyboards
from aiogram.exceptions import TelegramBadRequest
import re as _re
from datetime import datetime, timedelta
import import_old_videos_youtube_api as yt_api


def L(lang: str, key: str, **kwargs) -> str:
    """Simple localization helper: lang in ('kaz','rus')."""
    texts = {
        'choose_subject': {
            'kaz': 'Пәнді таңдаңыз:',
            'rus': 'Выберите предмет:'
        },
        'no_subjects': {
            'kaz': 'Бұл сыныпқа арналған пәндер базаға сақталмаған. Барлық пәндер тізімін көрсетейін бе?',
            'rus': 'Для этого класса предметы не найдены в базе. Показать весь список предметов?'
        },
        'choose_quarter': {
            'kaz': 'Тоқсанды таңдаңыз:',
            'rus': 'Выберите четверть:'
        },
        'all_subjects_choose': {
            'kaz': 'Барлық пәндер (таңдаңыз):',
            'rus': 'Все предметы (выберите):'
        },
        'choose_stream': {
            'kaz': 'Бағытын таңдаңыз:',
            'rus': 'Выберите направление:'
        },
        'choose_type': {
            'kaz': 'Түрін таңдаңыз:',
            'rus': 'Выберите тип:'
        },
        'choose_class': {
            'kaz': 'Сыныпты таңдаңыз:',
            'rus': 'Выберите класс:'
        },
        'search_started': {
            'kaz': 'Іздеу басталды...',
            'rus': 'Поиск начат...'
        },
        'results_found': {
            'kaz': '🔎 {total} видео табылды:\n\n',
            'rus': '🔎 Найдено {total} видео:\n\n'
        },
        'results_note': {
            'kaz': '\n\n_Ескерту: кейбір видеолардың түрі базада белгісіз. Нәтиже тип бойынша толық сенімді емес._',
            'rus': '\n\n_Примечание: у некоторых видео тип неизвестен в базе. Результат может быть не полностью точен по типу._'
        },
        'no_results': {
            'kaz': 'Кешіріңіз, сіздің сұранысыңызға сәйкес видео табылмады.',
            'rus': 'Извините, по вашему запросу ничего не найдено.'
        }
    }
    s = texts.get(key, {}).get(lang or 'kaz')
    if s is None:
        s = texts.get(key, {}).get('kaz', '')
    try:
        return s.format(**kwargs)
    except Exception:
        return s


# Dispatcher глобалды, сонда декораторлар жұмыс істейді
dp = Dispatcher()

try:
    from config import (
        BOT_TOKEN, 
        GROUP_CHAT_ID, 
        YOUTUBE_CHANNEL_IDS,  # Бірнеше ID сақтайтын ТІЗІМ
        CHECK_INTERVAL_SECONDS, 
        SUBJECT_KEYWORDS
    )
    from config import STARTUP_POST_DAYS, STARTUP_POST_LIMIT
except ImportError:
    print("--------------------------------------------------")
    print("!!! ҚАТЕ: 'config.py' файлын таба алмадым.")
    print("!!! Оны осы 'bot.py' файлымен бір папкада жасаңыз.")
    print("--------------------------------------------------")
    exit()


# Жіберілген видеолардың ID-ін сақтайтын "мәліметтер базасы" файлы
DB_FILE = "posted_videos.json"

# Логгингті баптау (қателерді анық көру үшін)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- 1. Мәліметтер базасы (JSON) функциялары ---

def load_posted_videos() -> set:
    """
    JSON файлдан бұрын жіберілген видео ID-лерінің тізімін оқиды.
    Жылдам іздеу үшін 'set' (жиын) түрінде қайтарады.
    """
    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            return set(json.load(f))
    except FileNotFoundError:
        # Егер файл әлі жоқ болса, бос жиынды қайтарады
        logging.warning(f"'{DB_FILE}' файлы табылмады. Жаңа файл жасалады.")
        return set()
    except json.JSONDecodeError:
        logging.error(f"'{DB_FILE}' файлы бұзылған. Жаңа бос файл жасалуда.")
        return set()

def save_posted_videos_to_db(posted_videos_set: set):
    """
    Жаңартылған видео ID-лерінің жиынын JSON файлға сақтайды.
    """
    try:
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            # JSON 'set'-ті сақтай алмайды, сондықтан оны 'list'-ке айналдырамыз
            json.dump(list(posted_videos_set), f, indent=2)
    except IOError as e:
        logging.critical(f"Файлға жазу мүмкін болмады: {e}")

# --- 2. "Ақылды" Хэштег жасау функциясы ---

def parse_hashtags(title: str) -> str:
    """
    Видеоның атауын (title) талдап, одан хэштегтер жасайды.
    """
    title_lower = title.lower() # Іздеуді жеңілдету үшін кіші әріпке келтіреміз
    hashtags = []

    # 1. Пәндерді іздеу (config.py-дан)
    for keyword, hashtag in SUBJECT_KEYWORDS.items():
        if keyword in title_lower:
            hashtags.append(hashtag)
            
    # 2. Сыныпты іздеу (Regex арқылы: "8-сынып", "8 сынып", "8сынып")
    # accept Kazakh 'сынып' (allow Latin 'c'), typo 'сын', Russian 'класс', or English 'class'
    class_match = re.search(r'(\d+)[-\s]?(?:[сc]ынып|сын|класс|class)', title_lower)
    if class_match:
        class_number = class_match.group(1)
        hashtags.append(f"#{class_number}сынып")
        
    # 3. Тоқсанды іздеу (Regex арқылы: "2-тоқсан", "2 тоқсан", "2тоқсан")
    quarter_match = re.search(r'(\d+)[-\s]?(тоқсан)', title_lower)
    if quarter_match:
        quarter_number = quarter_match.group(1)
        hashtags.append(f"#{quarter_number}тоқсан")

    # 4. Бақылау түрін іздеу
    if 'бжб' in title_lower:
        hashtags.append('#бжб')
    if 'тжб' in title_lower:
        hashtags.append('#тжб')
        
    # Қайталанбайтын хэштегтерді ғана қайтару
    unique_hashtags = list(dict.fromkeys(hashtags))
    return " ".join(unique_hashtags)


def parse_video_data(title: str) -> dict:
    """
    Тақырыптан сынып, пән, тоқсан, stream және video_type алу.
    Мысалы: '10 сынып Алгебра ЖМБ 1 тоқсан ТЖБ'
    Нәтиже: {'class_num':10, 'subject':'алгебра', 'quarter':1, 'stream':'жмб', 'video_type':'тжб'}
    """
    title_lower = (title or "").lower()
    data = {
        'class_num': None,
        'subject': None,
        'quarter': None,
        'stream': None,
        'video_type': None,
        'language': None
    }

    # Сынып
    # Accept Kazakh 'сынып' (allow Latin 'c'), typo 'сын', Russian 'класс', or English 'class' after the numeral
    m = re.search(r"(\d+)[-\s]?(?:[сc]ынып|сын|класс|class)", title_lower)
    if m:
        try:
            data['class_num'] = int(m.group(1))
        except ValueError:
            data['class_num'] = None

    # Тоқсан
    q = re.search(r"(\d+)[-\s]?(тоқсан)", title_lower)
    if q:
        try:
            data['quarter'] = int(q.group(1))
        except ValueError:
            data['quarter'] = None

    # Пән (SUBJECT_KEYWORDS кілттерінен табу)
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


# Қолданушы сессияларын жеңіл сақтау (RAM). Қажет болса JSON-ға шығаруға болады.
SESSIONS = {}  # user_id -> {'class_num':.., 'subject':.., 'quarter':.., 'stream':.., 'video_type':..}

# --- 3. Бір каналды тексеру логикасы ---

async def check_one_channel(bot: Bot, channel_id: str, posted_videos_set: set):
    """
    БІР ғана YouTube каналының RSS лентасын тексереді және жаңа видео болса, пост жасайды.
    """
    
    # RSS URL әр канал үшін осы жерде құрастырылады
    rss_feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    logging.info(f"Тексеру басталды: {channel_id}")
    
    # RSS лентаны httpx арқылы асинхронды түрде сұрау
    async with httpx.AsyncClient(follow_redirects=True) as client:
        try:
            response = await client.get(rss_feed_url, timeout=10.0)
            response.raise_for_status() # 4xx немесе 5xx қате болса, тоқтайды
        except (httpx.RequestError, httpx.HTTPStatusError) as e:
            logging.error(f"RSS лентасына ({channel_id}) сұрау жіберу қатесі: {e}")
            return # Қате болса, бұл каналды осы жолы өткізіп жібереміз

    # XML-ді талдау (парсинг)
    try:
        root = ET.fromstring(response.content)
        
        # YouTube XML-дегі namespace (атау кеңістігі)
        namespaces = {
            'atom': 'http://www.w3.org/2005/Atom',
            'yt': 'http://www.youtube.com/xml/schemas/2015'
        }
        
        # Соңғы 10 видеоны аламыз
        entries = root.findall('atom:entry', namespaces)[:10]
        
        if not entries:
            logging.info(f"Каналда ({channel_id}) видео табылмады.")
            return

        new_videos_to_post = [] # Жарияланатын жаңа видеолардың уақытша тізімі

        # RSS ең жаңасын бірінші береді, біз ескісінен бастап жіберу үшін тізімді кері айналдырамыз
        for entry in reversed(entries):
            video_id_element = entry.find('yt:videoId', namespaces)
            if video_id_element is None:
                continue # Егер videoId табылмаса, келесіге өтеміз
                
            video_id = video_id_element.text
            
            # Ең басты тексеру: бұл видеоны біз бұрын жібердік пе?
            if video_id not in posted_videos_set:
                video_title_element = entry.find('atom:title', namespaces)
                video_link_element = entry.find('atom:link', namespaces)
                
                if video_title_element is None or video_link_element is None:
                    continue # Егер атауы немесе сілтемесі жоқ болса

                video_title = video_title_element.text
                video_link = video_link_element.attrib['href']
                
                logging.info(f"ЖАҢА ВИДЕО ({channel_id}): {video_title}")
                
                # Пост жасау үшін тізімге қосамыз
                new_videos_to_post.append({
                    "id": video_id,
                    "title": video_title,
                    "link": video_link
                })
                # Видеоны дереу "жіберілді" деп жадыға белгілейміз
                posted_videos_set.add(video_id)
                # Базаны да жаңартамыз (parsed metadata)
                parsed_meta = parse_video_data(video_title)
                try:
                    db_manager.add_video(
                        video_id=video_id,
                        title=video_title,
                        link=video_link,
                        class_num=parsed_meta.get('class_num'),
                        subject=parsed_meta.get('subject'),
                        quarter=parsed_meta.get('quarter'),
                        stream=parsed_meta.get('stream'),
                        video_type=parsed_meta.get('video_type'),
                        language=parsed_meta.get('language')
                    )
                except Exception as e:
                    logging.error(f"DB-ға видео қосу қатесі ({video_id}): {e}")

        # Егер жаңа видео(лар) табылса...
        if new_videos_to_post:
            # Дереу мәліметтер базасын (JSON файлды) жаңартамыз
            save_posted_videos_to_db(posted_videos_set)
            
            # Барлық жаңа видеоларды ретімен группаға жібереміз
            for video in new_videos_to_post:
                # Post only title and link (no hashtags or markdown) per user request
                text = f"{video['title']}\n{video['link']}"
                try:
                    await safe_send_message(
                        bot,
                        GROUP_CHAT_ID,
                        text,
                        parse_mode=None,
                        disable_web_page_preview=False
                    )
                    # Telegram-нан спам-лимит алмау үшін әр пост арасында 1 сек күтеміз
                    await asyncio.sleep(1)
                except Exception as e:
                    logging.error(f"Хабарлама жіберу қатесі ({video['id']}): {e}")
        else:
            logging.info(f"Каналда ({channel_id}) жаңа видео жоқ.")

    except ET.ParseError as e:
        logging.error(f"RSS (XML) талдау қатесі ({channel_id}): {e}")
    except Exception as e:
        logging.error(f"Талдау кезінде белгісіз қате ({channel_id}): {e}")


async def find_video_for_selection(selection: dict):
    """
    Return a LIST of matching videos for the given selection.

    We search the local DB first and return all matching rows (most recent first).
    If no DB rows match and the user requested a specific video_type, we try a
    relaxed search without video_type and mark those results with
    '_type_unknown_fallback' = True.

    If still nothing, perform a live RSS scan across channels and return any
    live matches (as a list). The function always returns a list (possibly
    empty) to simplify the caller logic.
    """
    # 1) DB search: try progressive relaxations but accumulate results until we
    # have enough candidates. This lets us return a small, diverse set of
    # videos (cap) while preferring strict matches.
    buffer_limit = 11   # how many candidates to collect while relaxing
    cap = 8             # final number of videos to return (6-8 as requested)
    per_channel_limit = 3

    def db_query_for_filters(filters: dict):
        return db_manager.get_videos_by_filter(
            class_num=filters.get('class_num'),
            subject=filters.get('subject'),
            quarter=filters.get('quarter'),
            stream=filters.get('stream'),
            video_type=filters.get('video_type'),
            language=filters.get('language')
        )

    base = {
        'class_num': selection.get('class_num'),
        'subject': selection.get('subject'),
        'quarter': selection.get('quarter'),
        'stream': selection.get('stream'),
        'video_type': selection.get('video_type'),
        'language': selection.get('language')
    }

    # relaxation plan: each element is a list of keys to drop at that step
    relax_plan = [[], ['video_type'], ['stream'], ['quarter'], ['subject']]

    accumulated = []
    seen_ids = set()

    for step in relax_plan:
        f = dict(base)
        for k in step:
            f.pop(k, None)
        try:
            rows = db_query_for_filters(f)
        except Exception:
            rows = []

        # Mark rows from the step that relaxed video_type
        mark_unknown_type = ('video_type' in step) and (base.get('video_type') is not None)

        for r in rows:
            vid = r.get('video_id')
            if not vid or vid in seen_ids:
                continue
            if mark_unknown_type:
                r['_type_unknown_fallback'] = True
            accumulated.append(r)
            seen_ids.add(vid)
            if len(accumulated) >= buffer_limit:
                break
        if len(accumulated) >= buffer_limit:
            break

    # If nothing found in DB, fall back to live RSS scanning (as before)
    if not accumulated:
        live_matches = []
        for channel_id in YOUTUBE_CHANNEL_IDS:
            rss_feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
            try:
                async with httpx.AsyncClient(follow_redirects=True) as client:
                    resp = await client.get(rss_feed_url, timeout=10.0)
                    resp.raise_for_status()
                    root = ET.fromstring(resp.content)
                    namespaces = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
                    entries = root.findall('atom:entry', namespaces)
                    for entry in entries:
                        title_el = entry.find('atom:title', namespaces)
                        link_el = entry.find('atom:link', namespaces)
                        vid_el = entry.find('yt:videoId', namespaces)
                        if title_el is None or link_el is None or vid_el is None:
                            continue
                        title = title_el.text or ''
                        parsed = parse_video_data(title)
                        match = True
                        for k in ('class_num', 'subject', 'quarter', 'stream', 'video_type'):
                            v = selection.get(k)
                            if v is None:
                                continue
                            if k == 'subject':
                                if parsed.get('subject') != v:
                                    match = False
                                    break
                            else:
                                if parsed.get(k) != v:
                                    match = False
                                    break
                        if match:
                            live_matches.append({
                                'video_id': vid_el.text,
                                'title': title,
                                'link': link_el.attrib.get('href')
                            })
            except Exception:
                continue
        return live_matches[:cap]

    # We have candidates in 'accumulated'. Now enforce channel diversity and cap.
    final = []
    per_channel_counts = {}

    for r in accumulated:
        if len(final) >= cap:
            break
        # attempt to determine channel id from link if present (yt link has watch?v= or /shorts/)
        link = r.get('link') or ''
        # simple heuristic to find channel fragment; if not found, treat as unknown
        # db rows may not include channel, so we just group by a host+path prefix
        channel_key = None
        try:
            if 'youtube.com' in link:
                # extract /channel/ID or /c/ or /user/ or domain
                m = re.search(r"/(?:channel|c|user)/([^/?&]+)", link)
                if m:
                    channel_key = m.group(1)
                else:
                    # fallback to hostname
                    channel_key = 'youtube'
            else:
                channel_key = 'other'
        except Exception:
            channel_key = 'other'

        cnt = per_channel_counts.get(channel_key, 0)
        if cnt >= per_channel_limit:
            continue
        final.append(r)
        per_channel_counts[channel_key] = cnt + 1

    # If we couldn't fill to cap due to per-channel limits, fill from accumulated ignoring channel limits
    if len(final) < cap:
        for r in accumulated:
            if len(final) >= cap:
                break
            if r in final:
                continue
            final.append(r)

    return final


async def safe_send_message(bot: Bot, chat_id, text: str, **kwargs):
    """Send message with fallbacks for parse errors and flood control.

    - If Telegram complains about entities parsing, retry without parse_mode.
    - If Telegram returns flood control (retry after N), sleep N seconds and retry once.
    """
    try:
        return await bot.send_message(chat_id=chat_id, text=text, **kwargs)
    except TelegramBadRequest as e:
        desc = str(e).lower()
        logging.error(f"SendMessage BadRequest: {desc}")
        # If can't parse entities, retry without parse_mode
        if ("can't parse entities" in desc) or ("can't find end of the entity" in desc):
            try:
                return await bot.send_message(chat_id=chat_id, text=text, parse_mode=None, disable_web_page_preview=kwargs.get('disable_web_page_preview', False))
            except Exception as e2:
                logging.error(f"Retry without parse_mode failed: {e2}")
                raise
        # If flood control indicated, extract seconds
        m = _re.search(r'retry after (\d+)', desc)
        if m:
            wait = int(m.group(1))
            logging.warning(f"Flood control, sleeping for {wait} seconds before retry")
            await asyncio.sleep(wait)
            try:
                return await bot.send_message(chat_id=chat_id, text=text, **kwargs)
            except Exception as e3:
                logging.error(f"Retry after flood wait failed: {e3}")
                raise
        # otherwise re-raise
        raise
    except Exception as e:
        # Generic handler: if contains 'retry after' parse and wait
        desc = str(e)
        m = _re.search(r'retry after (\d+)', desc)
        if m:
            wait = int(m.group(1))
            logging.warning(f"Flood control (generic), sleeping {wait}s")
            await asyncio.sleep(wait)
            try:
                return await bot.send_message(chat_id=chat_id, text=text, **kwargs)
            except Exception as e2:
                logging.error(f"Retry failed after waiting: {e2}")
                raise
        logging.error(f"Unexpected error sending message: {e}")
        raise


async def safe_edit_message(message, text: str, **kwargs):
    """Edit a message with the same robust fallbacks as safe_send_message.

    - Retry without parse_mode when Telegram complains about entities.
    - If edit fails entirely, fallback to sending a new message to chat.
    """
    try:
        return await message.edit_text(text, **kwargs)
    except TelegramBadRequest as e:
        desc = str(e).lower()
        logging.error(f"EditMessage BadRequest: {desc}")
        if ("can't parse entities" in desc) or ("can't find end of the entity" in desc):
            try:
                # Retry without parse_mode
                kwargs_pop = dict(kwargs)
                kwargs_pop.pop('parse_mode', None)
                return await message.edit_text(text, **kwargs_pop)
            except Exception as e2:
                logging.error(f"Retry edit without parse_mode failed: {e2}")
                # As a last resort, send a plain message to the chat so user gets feedback
                try:
                    return await safe_send_message(message.bot, message.chat.id, text, parse_mode=None, disable_web_page_preview=kwargs.get('disable_web_page_preview', False))
                except Exception as e3:
                    logging.error(f"Fallback send after edit failure also failed: {e3}")
                    raise
        # Other TelegramBadRequest: re-raise
        raise
    except Exception as e:
        logging.error(f"Unexpected error editing message: {e}")
        # Try to send a new message as fallback
        try:
            return await safe_send_message(message.bot, message.chat.id, text, parse_mode=None, disable_web_page_preview=kwargs.get('disable_web_page_preview', False))
        except Exception as e2:
            logging.error(f"Fallback send after unexpected edit error failed: {e2}")
            raise


# ------------------ Handlers (aiogram) ------------------
@dp.message(Command("start"))
async def cmd_start(message: Message):
    # Only work in private chat for interactive flow
    if message.chat.type != "private":
        await message.reply("Бұл интерактивті бөлім тек жеке чатта жұмыс істейді. Ботпен жеке чат ашып, /start басыңыз.")
        return
    # Ask for language first
    await message.answer("Тілді таңдаңыз:", reply_markup=keyboards.create_language_keyboard())


@dp.callback_query()
async def handle_callback(query: CallbackQuery):
    data = (query.data or "")
    user_id = query.from_user.id

    try:
        if data.startswith("class:"):
            cls = int(data.split(":", 1)[1])
            sess = SESSIONS.setdefault(user_id, {})
            sess['class_num'] = cls
            # Build subject list from DB for this class so user sees only subjects that exist for the chosen class
            subjects = db_manager.get_mapped_subjects_by_class(cls, SUBJECT_KEYWORDS, sort_by='frequency', language=sess.get('language'))
            if subjects:
                SESSIONS[user_id]['subject_options'] = subjects
                lang = sess.get('language')
                await safe_edit_message(query.message, L(lang, 'choose_subject'), reply_markup=keyboards.create_subject_keyboard(subjects, cls, language=lang))
            else:
                # No subjects in DB for this class — offer to show all subjects or cancel
                lang = sess.get('language')
                await safe_edit_message(
                    query.message,
                    L(lang, 'no_subjects'),
                    reply_markup=keyboards.create_subject_keyboard([], cls, show_all_button=True, language=lang)
                )
            await query.answer()
            return

        if data.startswith("subject:"):
            # callback: subject:<class>:<index>
            parts = data.split(":", 2)
            _, cls, idx = parts
            cls = int(cls)
            idx = int(idx)
            sess = SESSIONS.setdefault(user_id, {})
            # Resolve the subject from saved options; if missing, try to get from DB
            subj = None
            if 'subject_options' in sess:
                try:
                    subj = sess['subject_options'][idx]
                except Exception:
                    subj = None
            if subj is None:
                opts = db_manager.get_mapped_subjects_by_class(cls, SUBJECT_KEYWORDS, sort_by='frequency')
                if idx < len(opts):
                    subj = opts[idx]
            sess.update({'class_num': cls, 'subject': subj})
            lang = sess.get('language')
            await safe_edit_message(query.message, L(lang, 'choose_quarter'), reply_markup=keyboards.create_quarter_keyboard(cls, subj, language=lang))
            await query.answer()
            return

        if data.startswith("subject_all:"):
            # User requested to see all subjects (fallback from class with no DB entries)
            _, cls = data.split(":", 1)
            cls = int(cls)
            subjects = list(SUBJECT_KEYWORDS.keys())
            # Save subject options mapping
            SESSIONS[user_id] = {'class_num': cls, 'subject_options': subjects}
            lang = SESSIONS[user_id].get('language')
            await safe_edit_message(query.message, L(lang, 'all_subjects_choose'), reply_markup=keyboards.create_subject_keyboard(subjects, cls, language=lang))
            await query.answer()
            return

        if data.startswith("quarter:"):
            # callback: quarter:<class>:<quarter>
            _, cls, q = data.split(":", 2)
            cls = int(cls); q = int(q)
            sess = SESSIONS.setdefault(user_id, {})
            # subject already stored in session from previous step
            sess.update({'class_num': cls, 'quarter': q})
            subj = sess.get('subject')
            lang = sess.get('language')
            if cls in (10, 11):
                await safe_edit_message(query.message, L(lang, 'choose_stream'), reply_markup=keyboards.create_stream_keyboard(cls, subj, q, language=lang))
            else:
                await safe_edit_message(query.message, L(lang, 'choose_type'), reply_markup=keyboards.create_type_keyboard(cls, subj, q, 'ортақ', language=lang))
            await query.answer()
            return

        if data.startswith("stream:"):
            # stream:<class>:<quarter>:<stream>
            parts = data.split(":", 3)
            _, cls, q, stream = parts
            cls = int(cls); q = int(q)
            sess = SESSIONS.setdefault(user_id, {})
            subj = sess.get('subject')
            sess.update({'class_num': cls, 'subject': subj, 'quarter': q, 'stream': stream})
            lang = sess.get('language')
            await safe_edit_message(query.message, L(lang, 'choose_type'), reply_markup=keyboards.create_type_keyboard(cls, subj, q, stream, language=lang))
            await query.answer()
            return

        if data.startswith("lang:"):
            # lang:kaz or lang:rus
            _, lang = data.split(":", 1)
            # save language in session, then show class keyboard filtered by language
            sess = SESSIONS.setdefault(user_id, {})
            sess['language'] = lang
            # Query DB for which classes exist for this language
            classes = db_manager.get_classes_with_language(lang)
            if not classes:
                # fallback to 1..11
                classes = list(range(1, 12))
            # pass tuples to create localized labels
            classes_for_keyboard = [(c, lang) for c in classes]
            await safe_edit_message(query.message, L(lang, 'choose_class'), reply_markup=keyboards.create_class_keyboard(classes_for_keyboard))
            await query.answer()
            return

        if data.startswith("type:"):
            # type:<class>:<quarter>:<stream>:<vtype>
            parts = data.split(":", 4)
            _, cls, q, stream, vtype = parts
            cls = int(cls); q = int(q)
            sess = SESSIONS.setdefault(user_id, {})
            subj = sess.get('subject')
            sess.update({'class_num': cls, 'subject': subj, 'quarter': q, 'stream': stream, 'video_type': (vtype if vtype != 'барлығы' else None)})
            lang = sess.get('language')
            await query.answer(L(lang, 'search_started'))
            selection = sess.copy()
            results = await find_video_for_selection(selection)
            if results:
                # results is a list of matches (possibly marked with '_type_unknown_fallback')
                total = len(results)
                unknown_any = any(r.get('_type_unknown_fallback') for r in results)
                note = ""
                if unknown_any:
                    note = L(lang, 'results_note')

                # Limit how many we include in a single message to avoid oversized messages
                LIMIT = 20
                to_show = results[:LIMIT]
                lines = []
                for i, r in enumerate(to_show, start=1):
                    t = r.get('title') or ''
                    lnk = r.get('link') or r.get('link')
                    # sanitize newlines a bit
                    t = t.replace('\n', ' ').strip()
                    lines.append(f"{i}. *{t}*\n{lnk}")

                header = L(lang, 'results_found', total=total)
                body = "\n\n".join(lines)
                footer = ""
                if total > LIMIT:
                    footer = f"\n\n(Тізім қысқартылды — көрсетілген {LIMIT} элемент. Барлығы: {total}.)"

                text = header + body + footer + note
                await safe_edit_message(query.message, text, parse_mode="Markdown", disable_web_page_preview=False)
            else:
                await safe_edit_message(query.message, "Кешіріңіз, сіздің сұранысыңызға сәйкес видео табылмады.")
            return

    except Exception as e:
        logging.exception(f"Callback өңдеу қатесі: {e}")
        try:
            await query.answer()
        except Exception:
            pass


# --- 4. Ботты іске қосу және негізгі цикл ---

async def main():
    # BOT_TOKEN дұрыс екенін тексереміз
    if not BOT_TOKEN or "123456" in BOT_TOKEN:
        logging.critical("!!! ҚАТЕ: 'config.py' файлындағы BOT_TOKEN дұрыс енгізілмеген!")
        return

    # GROUP_CHAT_ID дұрыс екенін тексереміз
    if not GROUP_CHAT_ID or GROUP_CHAT_ID == 0:
        logging.critical("!!! ҚАТЕ: 'config.py' файлындағы GROUP_CHAT_ID дұрыс енгізілмеген!")
        return
        
    # Канал ID тізімі бос емес екенін тексереміз
    if not YOUTUBE_CHANNEL_IDS:
        logging.critical("!!! ҚАТЕ: 'config.py' файлындағы YOUTUBE_CHANNEL_IDS тізімі бос!")
        return

    bot = Bot(token=BOT_TOKEN)
    logging.info("Бот іске қосылуда...")

    # DB init
    db_manager.init_db()

    # --- BACKFILL: YouTube Data API based startup import (B-variant) ---
    # If YOUTUBE_API_KEY is present in config, run a backfill to fetch recent videos
    try:
        from config import YOUTUBE_API_KEY, BACKFILL_DAYS
    except Exception:
        YOUTUBE_API_KEY = None
        BACKFILL_DAYS = 365

    async def run_backfill_async(days_back: int = None):
        if days_back is None:
            days_back = BACKFILL_DAYS
        if not YOUTUBE_API_KEY:
            logging.info("YOUTUBE_API_KEY жоқ — backfill өткізіледі.")
            return
        logging.info(f"Backfill басталды: соңғы {days_back} күн ішіндегі видеолар тексеріледі...")
        def _do_backfill():
            stats = {'added': 0, 'skipped': 0, 'failed': 0}
            published_after = (datetime.utcnow() - timedelta(days=days_back)).date().isoformat()
            api_key = YOUTUBE_API_KEY
            channels = YOUTUBE_CHANNEL_IDS
            for ch in channels:
                try:
                    uploads = yt_api.get_uploads_playlist_id(api_key, ch)
                    if not uploads:
                        logging.warning(f"Backfill: uploads playlist табылмады для {ch}")
                        stats['failed'] += 1
                        continue
                    videos = yt_api.fetch_playlist_videos(api_key, uploads, yt_api.isoformat_rfc3339(published_after))
                    logging.info(f"Backfill: канал {ch} — табылды {len(videos)} видео (соңғы {days_back} күн)")
                    for v in videos:
                        vid = v.get('video_id')
                        if not vid:
                            continue
                        if db_manager.video_exists(vid):
                            stats['skipped'] += 1
                            continue
                        meta = yt_api.parse_video_data(v.get('title'))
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
                            logging.error(f"Backfill DB қосу қатесі {vid}: {e}")
                            stats['failed'] += 1
                except Exception as e:
                    logging.exception(f"Backfill каналды өңдеу қатесі {ch}: {e}")
                    stats['failed'] += 1
            return stats

        stats = await asyncio.to_thread(_do_backfill)
        logging.info(f"Backfill аяқталды: added={stats['added']} skipped={stats['skipped']} failed={stats['failed']}")

    # Run backfill before starting RSS daemon
    await run_backfill_async()

    # Ең басында жіберілген видеолар тізімін жадыға (RAM) жүктеп аламыз
    posted_videos_set = load_posted_videos()
    logging.info(f"{len(posted_videos_set)} видео базадан оқылды.")

    # On startup: collect recent videos (last STARTUP_POST_DAYS) from RSS feeds
    async def collect_startup_candidates(days: int, limit: int):
        candidates = []
        cutoff = datetime.utcnow() - timedelta(days=days)
        namespaces = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
        async with httpx.AsyncClient(follow_redirects=True) as client:
            for channel_id in YOUTUBE_CHANNEL_IDS:
                rss_feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
                try:
                    resp = await client.get(rss_feed_url, timeout=10.0)
                    resp.raise_for_status()
                    root = ET.fromstring(resp.content)
                    entries = root.findall('atom:entry', namespaces)
                    for entry in entries:
                        pub_el = entry.find('atom:published', namespaces)
                        vid_el = entry.find('yt:videoId', namespaces)
                        title_el = entry.find('atom:title', namespaces)
                        link_el = entry.find('atom:link', namespaces)
                        if not (pub_el is not None and vid_el is not None and title_el is not None and link_el is not None):
                            continue
                        try:
                            pub_dt = datetime.fromisoformat(pub_el.text.replace('Z', '+00:00'))
                        except Exception:
                            continue
                        if pub_dt < cutoff:
                            continue
                        vid = vid_el.text
                        if vid in posted_videos_set:
                            continue
                        candidates.append({'video_id': vid, 'title': title_el.text or '', 'link': link_el.attrib.get('href'), 'publishedAt': pub_dt})
                        if len(candidates) >= limit:
                            break
                except Exception:
                    continue
        # sort by published date ascending so older first
        candidates.sort(key=lambda r: r['publishedAt'])
        return candidates

    # Collect and show candidates (dry-run): list which videos would be posted on startup
    if STARTUP_POST_DAYS and STARTUP_POST_DAYS > 0:
        try:
            candidates = await collect_startup_candidates(STARTUP_POST_DAYS, STARTUP_POST_LIMIT)
            if candidates:
                logging.info(f"Startup: {len(candidates)} recent videos would be posted (last {STARTUP_POST_DAYS} days).\n" + "\n".join([f"{c['title']} -- {c['link']}" for c in candidates]))
                # Ask user by logging; by default we will not auto-post without confirmation.
                # To actually post on startup automatically, set STARTUP_AUTO_POST = True in config.py (not set by default).
            else:
                logging.info("Startup: no recent videos to post.")
        except Exception as e:
            logging.error(f"Startup candidates collection failed: {e}")

    # RSS daemon: бұрынғы циклімізді фон процеске айналдырамыз
    async def rss_daemon():
        while True:
            logging.info(f"{len(YOUTUBE_CHANNEL_IDS)} каналды тексеру басталды...")
            tasks = [check_one_channel(bot, channel_id, posted_videos_set) for channel_id in YOUTUBE_CHANNEL_IDS]
            try:
                await asyncio.gather(*tasks)
            except Exception as e:
                logging.critical(f"Негізгі циклда үлкен қате орын алды: {e}")
            logging.info(f"Барлық каналдар тексерілді. {CHECK_INTERVAL_SECONDS} секунд күту...")
            await asyncio.sleep(CHECK_INTERVAL_SECONDS)

    rss_task = asyncio.create_task(rss_daemon())

    # Start aiogram polling (interactive handlers). Бұл шақыру блоктайды, сондықтан rss_daemon фонда жұмыс істейді.
    try:
        # Ensure no webhook is set (prevents TelegramConflictError when polling)
        try:
            await bot.delete_webhook(drop_pending_updates=True)
        except Exception:
            # ignore if unable to delete webhook
            pass
        await dp.start_polling(bot)
    finally:
        rss_task.cancel()
        await bot.session.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        # Ctrl+C басқанда ботты әдемілеп тоқтатамыз
        logging.info("Бот қолданушы тарапынан тоқтатылды.")