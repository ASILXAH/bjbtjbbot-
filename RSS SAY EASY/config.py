
BOT_TOKEN = "8129566760:AAFNC5AQL3Tr_SCWRjs-dxmkVZ7YCgjGJVw" 

GROUP_CHAT_ID = -1001758557683

YOUTUBE_CHANNEL_IDS = [
    "UCF1_u0Byl18TPDTpXoX2hHw",  # 1-ші каналдың ID-і
    "UCb9CREY8Fr0GuUrXWK3WugA",  
    "UCqYGzBqeuGSzkVFYVcRkXrw"  
]

CHECK_INTERVAL_SECONDS = 60

SUBJECT_KEYWORDS = {
    'қазақ тілі мен әдебиеті': '#қазақтіліменәдебиеті',
    'орыс тілі мен әдебиеті': '#орыстіліменәдебиеті',
    'қазақстан тарихы': '#қазақстантарихы',
    'дүниежүзі тарихы': '#дүниежүзітарихы',
    'құқық негіздері': '#құқықнегіздері',
    'әдебиеттік оқу': '#әдебиеттікоқу',
    
    # Жеке пәндер
    'математика': '#математика',
    'информатика': '#информатика',
    'алгебра': '#алгебра',
    'геометрия': '#геометрия',
    'физика': '#физика',
    'химия': '#химия',
    'биология': '#биология',
    'жаратылыстану': '#жаратылыстану',
    'география': '#география',
    'қазақ тілі': '#қазақтілі',
    'қазақ әдебиеті': '#қазақәдебиеті',
    'орыс тілі': '#орыстілі',
    'орыс әдебиеті': '#орысәдебиеті',
    'ағылшын тілі': '#ағылшынтілі',
    'дүниетану': '#дүниетану'
}

# YouTube Data API key (optional). If you prefer, you can instead pass the key
# on the command line to the importer scripts using --api-key.
# Example: YOUTUBE_API_KEY = "YOUR_API_KEY_HERE"
YOUTUBE_API_KEY = "AIzaSyB4qgW2fWfrQUBh7FaCj7yEFEqsdEdCUP8" 
BACKFILL_DAYS = 1000 # <-- paste your API key here
# On startup, post recent videos from the last N days to the group (set 0 to disable)
STARTUP_POST_DAYS = 2
# Maximum number of videos to post on startup (per bot run)
STARTUP_POST_LIMIT = 50