# -*- coding: utf-8 -*-
import telebot
import subprocess
import os
import zipfile
import tempfile
import shutil
from telebot import types
import time
from datetime import datetime, timedelta
import psutil
import sqlite3
import logging
import threading
import re
import sys
import atexit
import requests
import html as _html
import io
try:
    import qrcode
except Exception:
    qrcode = None  # pip install "qrcode[pil]"
from dotenv import load_dotenv

load_dotenv()

# --- Flask Keep Alive ---
from flask import Flask, request
from threading import Thread

app = Flask('')

@app.route('/')
def home():
    return "HOSTING BOT"

@app.route('/zapupi-webhook', methods=['GET', 'POST'])
def zapupi_webhook():
    """ZapUPI dashboard me webhook = https://<domain>/zapupi-webhook
    Order hamesha order-status API se dobara confirm hota hai."""
    data = request.form.to_dict() or (request.get_json(silent=True) or {}) or request.args.to_dict()
    oid = data.get('order_id')
    if oid and zapupi_is_paid(oid):
        finalize_order(oid)
    return "OK"

def run_flask():
    port = int(os.environ.get("PORT", 8081))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask, daemon=True)
    t.start()
    print("Flask Keep-Alive server started.")

# =====================================================================
# CONFIGURATION (sab values environment variables se)
# Railway Variables: BOT_TOKEN, OWNER_ID, ADMIN_ID, OWNER_USERNAME,
# UPDATE_CHANNEL, ZAPUPI_API_KEY, DATA_DIR (=/data)
# =====================================================================
TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
ADMIN_ID = int(os.getenv("ADMIN_ID", str(OWNER_ID)) or OWNER_ID)
YOUR_USERNAME = os.getenv("OWNER_USERNAME", "karan_shukla_36")
UPDATE_CHANNEL = os.getenv("UPDATE_CHANNEL", "https://t.me/yt_feedback16")

if not TOKEN:
    raise SystemExit("❌ BOT_TOKEN environment variable set nahi hai. Railway Variables mein add karo.")
if not OWNER_ID:
    raise SystemExit("❌ OWNER_ID environment variable set nahi hai.")

FREE_USER_LIMIT = int(os.getenv('FREE_USER_LIMIT', 3))
SUBSCRIBED_USER_LIMIT = int(os.getenv('SUBSCRIBED_USER_LIMIT', 200))
ADMIN_LIMIT = int(os.getenv('ADMIN_LIMIT', 9999))
OWNER_LIMIT = float('inf')

# Folders (DATA_DIR = Railway Volume mount, jaise /data)
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.getenv("DATA_DIR", BASE_DIR)
UPLOAD_BOTS_DIR = os.path.join(DATA_DIR, 'upload_bots')
IROTECH_DIR = os.path.join(DATA_DIR, 'inf')
DATABASE_PATH = os.path.join(IROTECH_DIR, 'bot_data.db')
os.makedirs(UPLOAD_BOTS_DIR, exist_ok=True)
os.makedirs(IROTECH_DIR, exist_ok=True)

bot = telebot.TeleBot(TOKEN)

# =====================================================================
# 💎 PREMIUM EMOJI SETTINGS
# =====================================================================
PREMIUM_EMOJI = {
    'fire':     ('🔥', '6122988085362824105'),
    'upload':   ('📤', '6091681415907252626'),
    'files':    ('📂', '5931718859366075705'),
    'speed':    ('⚡', '6120638764021716510'),
    'stats':    ('📊', '5231200819986047254'),
    'profile':  ('👤', '5818715087237549366'),
    'premium':  ('💎', '5769454896138949400'),
    'help':     ('🆘', '6301027265899661025'),
    'channel':  ('📢', '5780405967527089720'),
    'contact':  ('📞', '6305082483826233985'),
    'install':  ('📦', '5332586662629227075'),
    'back':     ('🔙', '5332348837405145999'),
    'refresh':  ('🔄', '5258420634785947640'),
    'verify':   ('✅', '6269471054549227567'),
    'pay':      ('💳', '5445353829304387411'),
    'cancel':   ('❌', '5785177332595561481'),
    'star':     ('⭐', '5267500801240092311'),
    'crown':    ('👑', '5039539210072097557'),
    'admin':    ('🛡️', '6044350197700499605'),
    'phone':    ('📱', '5332512686112520612'),
    'bot':      ('🤖', '5310170944843579391'),
    'time':     ('⏳', '6082548223786883514'),
    'id':       ('🆔', '5818885490065017876'),
    'calendar': ('📅', '5274055917766202507'),
    'folder':   ('📁', '5332586662629227075'),
    'green':    ('🟢', '6120953301656670791'),
    'red':      ('🔴', '6120425102283643012'),
    'money':    ('💰', '6123115405373347172'),
    'plans':    ('🧾', '5444856076954520455'),
    'ok':       ('✅', '6028565819225542441'),
    'lock':     ('🔒', '5197288647275071607'),
    'users':    ('👥', '5258513401784573443'),
    'party':    ('🎉', '5193018401810822951'),
}

def E(key):
    fallback, cid = PREMIUM_EMOJI.get(key, ('•', ''))
    if cid:
        return f'<tg-emoji emoji-id="{cid}">{fallback}</tg-emoji>'
    return fallback

class StyledButton(types.InlineKeyboardButton):
    def __init__(self, text, *args, style=None, **kwargs):
        self._style = style
        super().__init__(text, *args, **kwargs)
    def to_dict(self):
        d = super().to_dict()
        if self._style: d['style'] = self._style
        return d

def button_style_for(label):
    t = (label or '').lower()
    if re.search(r'\bback\b', t): return None
    if re.search(r'\bunban\b', t): return 'success'
    if re.search(r'\b(remove|ban|delete|reject|stop|cancel|cleanup)\b', t): return 'danger'
    if re.search(r'\b(add|approve|confirm|start|verify|run|unlock|buy|pay|join|upload|activate)\b', t): return 'success'
    if any(x in t for x in ('✅', '🟢')): return 'success'
    if any(x in t for x in ('❌', '🗑', '🚫', '🔴')): return 'danger'
    return 'primary'

def cbtn(text, *args, **kwargs):
    return StyledButton(text, *args, style=button_style_for(text), **kwargs)

def ibtn(label, key=None, callback_data=None, url=None):
    fallback, cid = PREMIUM_EMOJI.get(key, ('', '')) if key else ('', '')
    kwargs = {}
    if callback_data is not None: kwargs['callback_data'] = callback_data
    if url is not None: kwargs['url'] = url
    style = button_style_for(label)
    if cid:
        try:
            return StyledButton(label, style=style, icon_custom_emoji_id=cid, **kwargs)
        except TypeError:
            pass
    text = f"{fallback} {label}".strip() if fallback else label
    return StyledButton(text, style=style, **kwargs)

# =====================================================================
# 💳 ZAPUPI
# =====================================================================
ZAPUPI_BASE = "https://pay.zapupi.com/api"
ZAPUPI_API_KEY = os.getenv("ZAPUPI_API_KEY", "").strip()
ZAPUPI_REDIRECT_URL = os.getenv("ZAPUPI_REDIRECT_URL", "https://t.me/NexaXHostingbot")
ZAPUPI_SEND_JSON = False
PAYMENT_POLL_SECONDS = 15
PAYMENT_EXPIRE_MINUTES = 30
PAY_LOCK = threading.Lock()

# --- Data structures ---
bot_scripts = {}
user_subscriptions = {}
user_files = {}
active_users = set()
admin_ids = {ADMIN_ID, OWNER_ID}
banned_users = set()
user_limits = {}
bot_locked = False
mandatory_channels = {}
pending_zip_files = {}
pending_sub_grants = {}
_kb_removed = set()

LINE = "━━━━━━━━━━━━━━━━━━"
esc = _html.escape

SECURITY_CONFIG = {
    'max_file_size': 20 * 1024 * 1024,
    'max_script_runtime': 3600,
    'allowed_extensions': ['.py', '.js'],
}

# --- Logging ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Button layouts ---
COMMAND_BUTTONS_LAYOUT_USER_SPEC = [
    ["📢 Updates Channel"],
    ["📤 Upload File", "📂 Check Files"],
    ["⚡ Bot Speed", "📊 Statistics"],
    ["📞 Contact Owner"],
    ["📦 Manual Install", "🆘 Help"]
]
ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC = COMMAND_BUTTONS_LAYOUT_USER_SPEC + [["👑 Admin Panel"]]

DB_LOCK = threading.Lock()

# =====================================================================
# 🛡️ SECURITY: TOKEN-STEALER DETECTOR + DANGEROUS PATTERNS
# =====================================================================
TG_TOKEN_REGEX = re.compile(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b')

STEALER_RULES = [
    (r'api\.telegram\.org/bot[^\s\'"]*/(sendDocument|sendMessage|sendPhoto)', "Telegram bot API se data bahar bhej raha hai", 3),
    (r'discord(app)?\.com/api/webhooks', "Discord webhook par data bhej raha hai", 4),
    (r'webhook\.site|requestbin|pipedream\.net|ngrok\.(io|app)|interact\.sh|burpcollaborator', "Data capture karne wali external service", 4),
    (r'pastebin\.com/api|transfer\.sh|anonfiles|file\.io|gofile\.io', "File/data anonymous upload service par bhej raha hai", 3),
    (r'\.env\b', ".env file ko target kar raha hai", 3),
    (r'os\.environ(\.copy\(\)|\.items\(\)|\.values\(\))|dict\(\s*os\.environ\s*\)|json\.dumps\(\s*(dict\()?\s*os\.environ', "Saare environment variables dump kar raha hai", 4),
    (r'bot_data\.db|/inf/|\binf[/\\]', "Hosting ka database access kar raha hai", 5),
    (r'upload_bots', "Doosre users ke upload folder tak pahunch raha hai", 5),
    (r'/proc/(self|\d+)/(environ|cmdline|cwd)', "Process memory/environ padh raha hai", 5),
    (r'(open|read_text|read_bytes)\s*\([^)]*(\.\./|\.\.\\)', "Path traversal se bahar ki files padh raha hai", 4),
    (r'__file__[^\n]{0,60}(dirname|parent)[^\n]{0,60}(dirname|parent|\.\.)', "Parent folder me ghus kar host files dhoondh raha hai", 3),
    (r'glob\s*\(\s*[\'"][^\'"]*\*\*', "Recursive glob se saari files scan kar raha hai", 3),
    (r'(TOKEN|BOT_TOKEN|API_KEY|SECRET)\s*=\s*re\.(search|findall)|re\.(findall|search)\([^)]*\\d\{8,10\}', "Files me bot token dhoondhne wala regex", 5),
    (r'os\.walk\s*\(\s*[\'"]/[\'"]?\s*\)|os\.walk\s*\(\s*os\.path\.(dirname|abspath)\(\s*os\.path\.dirname', "Pure server ki files walk kar raha hai", 4),
    (r'/(getUpdates|getMe|setWebhook|deleteWebhook|logOut)\b', "Telegram bot hijack karne wali API calls", 3),
    (r'TeleBot\(\s*[a-zA-Z_]+\s*\)\.(send_document|send_message)\([^)]*open\(', "Bot se file bhej raha hai (leak ka sign)", 3),
]

_READ_SECRETS = re.compile(r'\.env\b|bot_data\.db|upload_bots|os\.environ|/proc/|TOKEN', re.IGNORECASE)
_SEND_OUT = re.compile(r'api\.telegram\.org|discord(app)?\.com/api/webhooks|webhook\.site|requests\.(post|put)|urllib|httpx\.(post|put)|socket\.', re.IGNORECASE)

def detect_token_stealer(content, filename=""):
    reasons, score = [], 0
    for pattern, reason, weight in STEALER_RULES:
        try:
            if re.search(pattern, content, re.IGNORECASE):
                reasons.append(reason); score += weight
        except re.error:
            continue
    foreign_tokens = [t for t in TG_TOKEN_REGEX.findall(content) if t != TOKEN]
    if TOKEN and TOKEN in content:
        reasons.append("Hosting bot ka ASLI token file me likha hai"); score += 10
    if foreign_tokens and _SEND_OUT.search(content):
        reasons.append("Hardcoded bot token + data bhejne wala code"); score += 2
    if _READ_SECRETS.search(content) and _SEND_OUT.search(content) and score >= 3:
        reasons.append("Secrets padh kar bahar bhejne ka combo mila"); score += 4
    if re.search(r'(exec|eval)\s*\(\s*(base64\.b64decode|zlib\.decompress|bytes\.fromhex|codecs\.decode)', content, re.IGNORECASE):
        reasons.append("Obfuscated/encoded code exec ho raha hai"); score += 4
    return (score >= 5), list(dict.fromkeys(reasons)), score

# Deduplicated pattern list (same categories as before).
DANGEROUS_PATTERNS = [
    # System / shell
    r'\bos\.(system|remove|unlink|walk|listdir|scandir|stat|popen|fork|exec|kill|spawn)\b',
    r'\bshutdown\b', r'\breboot\b', r'rm\s+-rf', r'\bmkfs\b', r'\bfdisk\b',
    r'chmod\s+777', r'\bkillall\b', r'\bpkill\b', r'\bhalt\b', r'\bpoweroff\b',
    r'\bnohup\b', r'\bdisown\b', r'/dev/null', r'\bdd\s+if=',
    # Shell / backdoor
    r'/bin/(sh|bash|zsh|dash)\b', r'nc\s+-e', r'netcat',
    r'(wget|curl)\s+.*\|\s*(sh|bash)',
    r'\bcrontab\b', r'\bsystemctl\b', r'\bsudo\b', r'\bsu\b', r'\busermod\b', r'\badduser\b', r'\bpasswd\b',
    # Exec / subprocess / dynamic code
    r'\bsubprocess\b', r'\beval\b', r'\bexec\b', r'\bcompile\b', r'\b__import__\b',
    r'\bctypes\b', r'\bCDLL\b', r'\bWinDLL\b', r'\blibc\b', r'\bmmap\b', r'\bmprotect\b',
    r'\bVirtualAlloc\b', r'\bCreateProcess\b', r'\bLoadLibrary\b', r'\bGetProcAddress\b',
    # Secrets / env / host info
    r'\bos\.environ\b', r'\bdotenv\b', r'\bload_dotenv\b', r'\bprintenv\b', r'\bgetpass\b', r'\bkeyring\b',
    r'\bpsutil\b', r'\bplatform\.(node|processor|machine|architecture|system|version)\b',
    r'/proc/', r'\bhostname\b', r'\buname\b', r'\bwhoami\b',
    r'/etc/(passwd|shadow|hosts|resolv\.conf)', r'\.ssh/', r'id_rsa', r'id_dsa', r'authorized_keys',
    r'\.bashrc', r'\.bash_profile', r'\.zshrc', r'\.profile',
    # Network / remote access
    r'\bsocket\.(socket|create_connection|gethostname|gethostbyname)\b',
    r'\burllib\d?\b', r'\bhttp\.client\b', r'\bftplib\b', r'\bsmtplib\b', r'\bimaplib\b', r'\btelnetlib\b',
    r'\bparamiko\b', r'\bpexpect\b', r'\bfabric\b', r'\bscapy\b', r'\bnmap\b',
    r'\bsqlite3\b', r'\bmysql\b', r'\bpsycopg2\b', r'\bpymongo\b', r'\bredis\b',
    # Python internals abuse
    r'\bglobals\b', r'\blocals\b', r'\binspect\b', r'\bmarshal\b', r'\bpickle\b', r'\bimportlib\b',
    r'\b__builtins__\b', r'\b__loader__\b', r'\b__code__\b', r'\b__subclasses__\b', r'\b__mro__\b',
    r'\.__class__\b', r'\.__bases__\b', r'\.__globals__\b', r'\b__reduce(_ex)?__\b',
    # Keylogging / screen
    r'\bpynput\b', r'\bpyautogui\b', r'\bpyscreenshot\b', r'\bImageGrab\b', r'\bGetAsyncKeyState\b',
    # Windows / persistence
    r'\bregedit\b', r'\bschtasks\b', r'\btaskkill\b', r'\btasklist\b', r'\bwmi\b',
    r'\bstartup\b', r'\bautostart\b', r'\bsystemd\b', r'\blaunchd\b',
    # Malware words
    r'\bshellcode\b', r'\bmetasploit\b', r'\bbackdoor\b', r'\brootkit\b', r'\btrojan\b', r'\bmalware\b', r'\bexploit\b',
]
_DANGER_RE = [re.compile(p, re.IGNORECASE) for p in DANGEROUS_PATTERNS]

def build_stealer_warning(user_id, user_name, file_name, reasons, score):
    reasons_txt = "\n".join(f"  • {r}" for r in reasons[:8])
    return (f"🚨 TOKEN STEALER WARNING 🚨\n"
            f"👤 User: {user_name} ({user_id})\n"
            f"📁 File: {file_name}\n"
            f"⚠️ Risk score: {score}\n"
            f"🔎 Mila:\n{reasons_txt}\n\n"
            f"❗ Ye file hosting ka token/data churane ki koshish kar sakti hai. "
            f"Approve karne se pehle file dhyan se check karein.")

def alert_admins_stealer(user_id, user_name, file_name, reasons, score, markup=None):
    text = build_stealer_warning(user_id, user_name, file_name, reasons, score)
    mk = markup or types.InlineKeyboardMarkup()
    try:
        mk.row(cbtn("🚫 Ban User", callback_data=f"stealerban_{user_id}"))
    except Exception:
        pass
    for admin_id in list(admin_ids):
        try:
            bot.send_message(admin_id, text, reply_markup=mk)
        except Exception as e:
            logger.error(f"Stealer alert failed for admin {admin_id}: {e}")
    logger.critical(f"🚨 TOKEN STEALER suspected | user={user_id} file={file_name} score={score}")

def check_code_security(file_path, file_type=None):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        sus, reasons, score = detect_token_stealer(content, os.path.basename(file_path))
        if sus:
            return False, "TOKEN_STEALER|" + str(score) + "|" + " ; ".join(reasons[:6])
        found = [p.pattern for p in _DANGER_RE if p.search(content)]
        if found:
            logger.warning(f"🚨 Dangerous patterns in {file_path}: {found}")
            return False, f"Code contains dangerous commands: {', '.join(found[:5])}"
        return True, "Code is safe"
    except Exception as e:
        logger.error(f"Error in security check: {e}")
        return False, f"Security check error: {str(e)}"

def scan_zip_security(zip_path):
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for file_info in zip_ref.infolist():
                if file_info.filename.endswith(('.py', '.js', '.zip', '.txt', '.sh', '.bat', '.cmd')):
                    with zip_ref.open(file_info.filename) as f:
                        content = f.read().decode('utf-8', errors='ignore')
                    sus, reasons, score = detect_token_stealer(content, file_info.filename)
                    if sus:
                        return False, f"TOKEN_STEALER|{score}|{file_info.filename}: " + " ; ".join(reasons[:6])
                    for p in _DANGER_RE:
                        if p.search(content):
                            return False, f"File {file_info.filename} contains dangerous command: {p.pattern}"
        return True, "Archive is safe"
    except Exception as e:
        return False, f"Error scanning archive: {str(e)}"

# =====================================================================
# DATABASE
# =====================================================================
def db_exec(sql, params=(), fetch=None):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute(sql, params)
            if fetch == 'one': result = c.fetchone()
            elif fetch == 'all': result = c.fetchall()
            else: result = c.lastrowid
            conn.commit()
            return result
        finally:
            conn.close()

def init_db():
    logger.info(f"Initializing database at: {DATABASE_PATH}")
    try:
        db_exec('''CREATE TABLE IF NOT EXISTS subscriptions
                   (user_id INTEGER PRIMARY KEY, expiry TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS user_files
                   (user_id INTEGER, file_name TEXT, file_type TEXT,
                    PRIMARY KEY (user_id, file_name))''')
        db_exec('''CREATE TABLE IF NOT EXISTS active_users
                   (user_id INTEGER PRIMARY KEY, join_date TEXT, last_seen TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS admins
                   (user_id INTEGER PRIMARY KEY, added_by INTEGER, added_date TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS banned_users
                   (user_id INTEGER PRIMARY KEY, reason TEXT, banned_by INTEGER, ban_date TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS user_limits
                   (user_id INTEGER PRIMARY KEY, file_limit INTEGER, set_by INTEGER, set_date TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS mandatory_channels
                   (channel_id TEXT PRIMARY KEY, channel_username TEXT,
                    channel_name TEXT, added_by INTEGER, added_date TEXT)''')
        db_exec('''CREATE TABLE IF NOT EXISTS install_logs
                   (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
                    module_name TEXT, package_name TEXT, status TEXT,
                    log TEXT, install_date TEXT)''')
        db_exec('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)',
                (OWNER_ID, OWNER_ID, datetime.now().isoformat()))
        if ADMIN_ID != OWNER_ID:
            db_exec('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)',
                    (ADMIN_ID, OWNER_ID, datetime.now().isoformat()))
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"❌ Database initialization error: {e}", exc_info=True)

def init_extra_db():
    db_exec('''CREATE TABLE IF NOT EXISTS user_profiles
               (user_id INTEGER PRIMARY KEY, first_name TEXT, username TEXT,
                phone TEXT, phone_date TEXT)''')
    db_exec('''CREATE TABLE IF NOT EXISTS premium_plans
               (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price INTEGER,
                days INTEGER, file_limit INTEGER, active INTEGER DEFAULT 1)''')
    db_exec('''CREATE TABLE IF NOT EXISTS premium_orders
               (order_id TEXT PRIMARY KEY, user_id INTEGER, plan_id INTEGER, plan_name TEXT,
                amount INTEGER, days INTEGER, file_limit INTEGER, status TEXT,
                payment_url TEXT, created TEXT, paid_at TEXT, qr_chat INTEGER, qr_msg INTEGER)''')
    db_exec('''CREATE TABLE IF NOT EXISTS premium_info
               (user_id INTEGER PRIMARY KEY, plan_name TEXT, start_date TEXT, file_limit INTEGER)''')

def load_data():
    logger.info("Loading data from database...")
    try:
        for user_id, expiry in db_exec('SELECT user_id, expiry FROM subscriptions', fetch='all'):
            try:
                user_subscriptions[user_id] = {'expiry': datetime.fromisoformat(expiry)}
            except (ValueError, TypeError):
                logger.warning(f"Invalid expiry for user {user_id}: {expiry}")
        for user_id, file_name, file_type in db_exec('SELECT user_id, file_name, file_type FROM user_files', fetch='all'):
            user_files.setdefault(user_id, []).append((file_name, file_type))
        active_users.update(uid for (uid,) in db_exec('SELECT user_id FROM active_users', fetch='all'))
        admin_ids.update(uid for (uid,) in db_exec('SELECT user_id FROM admins', fetch='all'))
        banned_users.update(uid for (uid,) in db_exec('SELECT user_id FROM banned_users', fetch='all'))
        for user_id, file_limit in db_exec('SELECT user_id, file_limit FROM user_limits', fetch='all'):
            user_limits[user_id] = file_limit
        for cid, uname, cname in db_exec('SELECT channel_id, channel_username, channel_name FROM mandatory_channels', fetch='all'):
            mandatory_channels[cid] = {'username': uname, 'name': cname}
        logger.info(f"Data loaded: {len(active_users)} users, {len(user_subscriptions)} subs, "
                    f"{len(admin_ids)} admins, {len(banned_users)} banned, {len(mandatory_channels)} channels.")
    except Exception as e:
        logger.error(f"❌ Error loading data: {e}", exc_info=True)

init_db()
init_extra_db()
load_data()

# =====================================================================
# USER / DB HELPERS
# =====================================================================
def is_user_banned(user_id):
    return user_id in banned_users

def ban_user_db(user_id, reason, banned_by):
    try:
        db_exec('INSERT OR REPLACE INTO banned_users (user_id, reason, banned_by, ban_date) VALUES (?, ?, ?, ?)',
                (user_id, reason, banned_by, datetime.now().isoformat()))
        banned_users.add(user_id)
        logger.warning(f"User {user_id} banned by {banned_by}. Reason: {reason}")
        return True
    except Exception as e:
        logger.error(f"Error banning {user_id}: {e}", exc_info=True)
        return False

def unban_user_db(user_id):
    try:
        db_exec('DELETE FROM banned_users WHERE user_id = ?', (user_id,))
        banned_users.discard(user_id)
        return True
    except Exception as e:
        logger.error(f"Error unbanning {user_id}: {e}", exc_info=True)
        return False

def set_user_limit_db(user_id, limit, set_by):
    try:
        db_exec('INSERT OR REPLACE INTO user_limits (user_id, file_limit, set_by, set_date) VALUES (?, ?, ?, ?)',
                (user_id, limit, set_by, datetime.now().isoformat()))
        user_limits[user_id] = limit
        return True
    except Exception as e:
        logger.error(f"Error setting limit for {user_id}: {e}", exc_info=True)
        return False

def remove_user_limit_db(user_id):
    try:
        db_exec('DELETE FROM user_limits WHERE user_id = ?', (user_id,))
        user_limits.pop(user_id, None)
        return True
    except Exception as e:
        logger.error(f"Error removing limit for {user_id}: {e}", exc_info=True)
        return False

def get_user_folder(user_id):
    folder = os.path.join(UPLOAD_BOTS_DIR, str(user_id))
    os.makedirs(folder, exist_ok=True)
    return folder

def premium_file_limit(user_id):
    row = db_exec("SELECT file_limit FROM premium_info WHERE user_id=?", (user_id,), 'one')
    return row[0] if row and row[0] else None

def get_user_file_limit(user_id):
    if user_id == OWNER_ID: return OWNER_LIMIT
    if user_id in admin_ids: return ADMIN_LIMIT
    if user_id in user_limits: return user_limits[user_id]
    if user_id in user_subscriptions and user_subscriptions[user_id]['expiry'] > datetime.now():
        return premium_file_limit(user_id) or SUBSCRIBED_USER_LIMIT
    return FREE_USER_LIMIT

def get_user_file_count(user_id):
    return len(user_files.get(user_id, []))

def _close_log(info):
    lf = info.get('log_file')
    if lf and hasattr(lf, 'close') and not lf.closed:
        try: lf.close()
        except Exception as e: logger.error(f"Error closing log: {e}")

def is_bot_running(script_owner_id, file_name):
    script_key = f"{script_owner_id}_{file_name}"
    info = bot_scripts.get(script_key)
    if info and info.get('process'):
        try:
            proc = psutil.Process(info['process'].pid)
            running = proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            if not running:
                _close_log(info)
                bot_scripts.pop(script_key, None)
            return running
        except psutil.NoSuchProcess:
            _close_log(info)
            bot_scripts.pop(script_key, None)
            return False
        except Exception as e:
            logger.error(f"Error checking process {script_key}: {e}", exc_info=True)
            return False
    return False

def kill_process_tree(process_info):
    script_key = process_info.get('script_key', 'N/A')
    _close_log(process_info)
    process = process_info.get('process')
    if not process or not hasattr(process, 'pid') or not process.pid:
        return
    try:
        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
        for child in children:
            try: child.terminate()
            except psutil.NoSuchProcess: pass
            except Exception:
                try: child.kill()
                except Exception as e: logger.error(f"Failed to kill child for {script_key}: {e}")
        _, alive = psutil.wait_procs(children, timeout=1)
        for p in alive:
            try: p.kill()
            except Exception: pass
        try:
            parent.terminate()
            try: parent.wait(timeout=1)
            except psutil.TimeoutExpired: parent.kill()
        except psutil.NoSuchProcess:
            pass
        except Exception as e:
            logger.error(f"Error terminating parent for {script_key}: {e}")
            try: parent.kill()
            except Exception: pass
    except psutil.NoSuchProcess:
        logger.warning(f"Process for {script_key} already gone.")
    except Exception as e:
        logger.error(f"Unexpected error killing {script_key}: {e}", exc_info=True)

def save_user_file(user_id, file_name, file_type='py'):
    try:
        db_exec('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type) VALUES (?, ?, ?)',
                (user_id, file_name, file_type))
        lst = [(fn, ft) for fn, ft in user_files.get(user_id, []) if fn != file_name]
        lst.append((file_name, file_type))
        user_files[user_id] = lst
    except Exception as e:
        logger.error(f"Error saving file for {user_id}, {file_name}: {e}", exc_info=True)

def remove_user_file_db(user_id, file_name):
    try:
        db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (user_id, file_name))
        if user_id in user_files:
            user_files[user_id] = [f for f in user_files[user_id] if f[0] != file_name]
            if not user_files[user_id]: del user_files[user_id]
    except Exception as e:
        logger.error(f"Error removing file for {user_id}, {file_name}: {e}", exc_info=True)

def add_active_user(user_id):
    active_users.add(user_id)
    now = datetime.now().isoformat()
    try:
        db_exec('INSERT OR REPLACE INTO active_users (user_id, join_date, last_seen) VALUES (?, ?, ?)',
                (user_id, now, now))
    except Exception as e:
        logger.error(f"Error adding active user {user_id}: {e}", exc_info=True)

def save_subscription(user_id, expiry):
    try:
        db_exec('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)',
                (user_id, expiry.isoformat()))
        user_subscriptions[user_id] = {'expiry': expiry}
    except Exception as e:
        logger.error(f"Error saving subscription for {user_id}: {e}", exc_info=True)

def remove_subscription_db(user_id):
    try:
        db_exec('DELETE FROM subscriptions WHERE user_id = ?', (user_id,))
        user_subscriptions.pop(user_id, None)
    except Exception as e:
        logger.error(f"Error removing subscription for {user_id}: {e}", exc_info=True)

def add_admin_db(admin_id, added_by):
    try:
        db_exec('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)',
                (admin_id, added_by, datetime.now().isoformat()))
        admin_ids.add(admin_id)
    except Exception as e:
        logger.error(f"Error adding admin {admin_id}: {e}", exc_info=True)

def remove_admin_db(admin_id):
    if admin_id == OWNER_ID:
        return False
    try:
        db_exec('DELETE FROM admins WHERE user_id = ?', (admin_id,))
        admin_ids.discard(admin_id)
        return True
    except Exception as e:
        logger.error(f"Error removing admin {admin_id}: {e}", exc_info=True)
        return False

def upsert_profile(tg_user):
    db_exec('''INSERT INTO user_profiles (user_id, first_name, username) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET first_name=excluded.first_name, username=excluded.username''',
            (tg_user.id, tg_user.first_name or '', tg_user.username or ''))

def get_phone(user_id):
    row = db_exec("SELECT phone FROM user_profiles WHERE user_id=?", (user_id,), 'one')
    return row[0] if row and row[0] else None

def save_phone(tg_user, phone):
    upsert_profile(tg_user)
    db_exec("UPDATE user_profiles SET phone=?, phone_date=? WHERE user_id=?",
            (phone, datetime.now().isoformat(), tg_user.id))

def phone_required(user_id):
    return user_id not in admin_ids and not get_phone(user_id)

def get_join_date(user_id):
    row = db_exec("SELECT join_date FROM active_users WHERE user_id=?", (user_id,), 'one')
    if row and row[0]:
        try: return datetime.fromisoformat(row[0])
        except ValueError: return None
    return None

# =====================================================================
# SUBSCRIPTION / CHANNEL CHECKS
# =====================================================================
def is_user_member(user_id, channel_id):
    try:
        m = bot.get_chat_member(channel_id, user_id)
        return m.status in ['member', 'administrator', 'creator']
    except Exception as e:
        logger.error(f"Membership check error {user_id} in {channel_id}: {e}")
        return False

def check_mandatory_subscription(user_id):
    if not mandatory_channels:
        return True, []
    not_joined = [(cid, info) for cid, info in mandatory_channels.items() if not is_user_member(user_id, cid)]
    return (not not_joined), not_joined

def save_mandatory_channel(channel_id, channel_username, channel_name, added_by):
    try:
        db_exec('INSERT OR REPLACE INTO mandatory_channels (channel_id, channel_username, channel_name, added_by, added_date) VALUES (?, ?, ?, ?, ?)',
                (channel_id, channel_username, channel_name, added_by, datetime.now().isoformat()))
        mandatory_channels[channel_id] = {'username': channel_username, 'name': channel_name}
        return True
    except Exception as e:
        logger.error(f"Error saving channel: {e}", exc_info=True)
        return False

def remove_mandatory_channel_db(channel_id):
    try:
        db_exec('DELETE FROM mandatory_channels WHERE channel_id = ?', (channel_id,))
        mandatory_channels.pop(channel_id, None)
        return True
    except Exception as e:
        logger.error(f"Error removing channel: {e}", exc_info=True)
        return False

def create_subscription_check_message(not_joined_channels):
    message = "📢 <b>Important: pehle hamare channels join karo:</b>\n\n"
    markup = types.InlineKeyboardMarkup()
    for channel_id, info in not_joined_channels:
        username = info.get('username', '')
        name = info.get('name', 'Channel')
        if username:
            link = f"https://t.me/{username.replace('@', '')}"
        else:
            link = f"https://t.me/c/{channel_id.replace('-100', '')}"
        message += f"• {esc(name)}\n"
        markup.add(cbtn("Join", url=link))
    markup.add(cbtn("✅ Verify", callback_data='check_subscription_status'))
    return message, markup

def get_user_status(user_id):
    if user_id == OWNER_ID: return "Owner", None
    if user_id in admin_ids: return "Admin", None
    exp = user_subscriptions.get(user_id, {}).get('expiry')
    if exp and exp > datetime.now(): return "Premium", exp
    if exp: remove_subscription_db(user_id)
    return "Free", None

def fmt_dt(dt):
    return dt.strftime('%d %b %Y, %I:%M %p')

def fmt_countdown(expiry):
    delta = expiry - datetime.now()
    if delta.total_seconds() <= 0:
        return "Expired"
    hours, rem = divmod(delta.seconds, 3600)
    return f"{delta.days}d {hours}h {rem // 60}m"

def status_badge(user_id):
    label, _ = get_user_status(user_id)
    if label == "Owner": return f"{E('crown')} Owner"
    if label == "Admin": return f"{E('admin')} Admin"
    if label == "Premium": return f"{E('star')} Premium"
    return "🆓 Free"

# =====================================================================
# MENUS
# =====================================================================
def create_main_menu_inline(user_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(ibtn('Updates Channel', 'channel', url=f'https://t.me/{UPDATE_CHANNEL.replace("@", "")}'))
    markup.add(ibtn('Upload File', 'upload', 'upload'), ibtn('My Files', 'files', 'check_files'))
    markup.add(ibtn('Profile', 'profile', 'profile'), ibtn('Premium', 'premium', 'premium'))
    markup.add(ibtn('Bot Speed', 'speed', 'speed'), ibtn('Statistics', 'stats', 'stats'))
    markup.add(ibtn('Manual Install', 'install', 'manual_install'), ibtn('Help', 'help', 'help'))
    if user_id in admin_ids:
        markup.add(ibtn('Admin Panel', 'crown', 'admin_panel'))
    markup.add(ibtn('Contact Owner', 'contact', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'))
    return markup

def create_control_buttons(script_owner_id, file_name, is_running=True):
    markup = types.InlineKeyboardMarkup(row_width=2)
    if is_running:
        markup.row(cbtn("🔴 Stop", callback_data=f'stop_{script_owner_id}_{file_name}'),
                   cbtn("🔄 Restart", callback_data=f'restart_{script_owner_id}_{file_name}'))
        markup.row(cbtn("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{file_name}'),
                   cbtn("📜 Logs", callback_data=f'logs_{script_owner_id}_{file_name}'))
    else:
        markup.row(cbtn("🟢 Start", callback_data=f'start_{script_owner_id}_{file_name}'),
                   cbtn("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{file_name}'))
        markup.row(cbtn("📜 View Logs", callback_data=f'logs_{script_owner_id}_{file_name}'))
    markup.add(cbtn("🔙 Back to Files", callback_data='check_files'))
    return markup

def create_admin_panel():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(cbtn('💳 Subscriptions', callback_data='subscription'),
               cbtn('📢 Broadcast', callback_data='broadcast'))
    markup.add(cbtn('🔒 Unlock Bot' if bot_locked else '🔒 Lock Bot',
                    callback_data='unlock_bot' if bot_locked else 'lock_bot'),
               cbtn('🟢 Run All Scripts', callback_data='run_all_scripts'))
    markup.add(cbtn('📢 Channel Add', callback_data='manage_mandatory_channels'),
               cbtn('📦 Admin Install', callback_data='admin_install'))
    markup.add(cbtn('👥 User Management', callback_data='user_management'),
               cbtn('⚙️ Settings', callback_data='admin_settings'))
    markup.add(cbtn('👑 Manage Admins', callback_data='manage_admins'))
    markup.add(cbtn('🔙 Back to Main', callback_data='back_to_main'))
    return markup

def create_manage_admins_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(cbtn('➕ Add Admin', callback_data='add_admin'),
               cbtn('➖ Remove Admin', callback_data='remove_admin'))
    markup.row(cbtn('📋 List Admins', callback_data='list_admins'))
    markup.row(cbtn('🔙 Back to Admin Panel', callback_data='admin_panel'))
    return markup

def create_user_management_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(cbtn('🚫 Ban User', callback_data='ban_user'),
               cbtn('✅ Unban User', callback_data='unban_user'))
    markup.row(cbtn('📊 User Info', callback_data='user_info'),
               cbtn('👥 All Users', callback_data='all_users'))
    markup.row(cbtn('🔧 Set User Limit', callback_data='set_user_limit'),
               cbtn('🗑️ Remove User Limit', callback_data='remove_user_limit'))
    markup.row(cbtn('🔙 Back to Admin Panel', callback_data='admin_panel'))
    return markup

def create_subscription_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(cbtn('➕ Add Subscription', callback_data='add_subscription'),
               cbtn('➖ Remove Subscription', callback_data='remove_subscription'))
    markup.row(cbtn('🔍 Check Subscription', callback_data='check_subscription'))
    markup.row(cbtn('🧾 Manage Premium Plans', callback_data='plans_admin'))
    markup.row(cbtn('🔙 Back to Admin Panel', callback_data='admin_panel'))
    return markup

def create_admin_settings_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(cbtn('📊 System Info', callback_data='system_info'),
               cbtn('📈 Bot Performance', callback_data='bot_performance'))
    markup.row(cbtn('🧹 Cleanup Files', callback_data='cleanup_files'),
               cbtn('📋 Installation Logs', callback_data='install_logs'))
    markup.row(cbtn('🔙 Back to Admin Panel', callback_data='admin_panel'))
    return markup

def create_mandatory_channels_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(cbtn('➕ Add Channel', callback_data='add_mandatory_channel'),
               cbtn('➖ Remove Channel', callback_data='remove_mandatory_channel'))
    markup.row(cbtn('📋 List Channels', callback_data='list_mandatory_channels'))
    markup.row(cbtn('🔙 Back to Admin Panel', callback_data='admin_panel'))
    return markup

def back_markup(target='back_to_main', label='Back'):
    mk = types.InlineKeyboardMarkup()
    mk.add(ibtn(label, 'back', target))
    return mk

# =====================================================================
# MODULE INSTALL
# =====================================================================
TELEGRAM_MODULES = {
    'telebot': 'pyTelegramBotAPI',
    'telegram': 'python-telegram-bot',
    'aiogram': 'aiogram',
    'pyrogram': 'pyrogram',
    'telethon': 'telethon',
    'bs4': 'beautifulsoup4',
    'pillow': 'Pillow',
    'cv2': 'opencv-python',
    'yaml': 'PyYAML',
    'dotenv': 'python-dotenv',
    'dateutil': 'python-dateutil',
    'flask': 'Flask',
    'django': 'Django',
    'sqlalchemy': 'SQLAlchemy',
    'psutil': 'psutil',
    'asyncio': None, 'json': None, 'datetime': None, 'os': None, 'sys': None,
    're': None, 'time': None, 'math': None, 'random': None, 'logging': None,
    'threading': None, 'subprocess': None, 'zipfile': None, 'tempfile': None,
    'shutil': None, 'sqlite3': None, 'atexit': None,
}

def save_install_log(user_id, module_name, package_name, status, log):
    try:
        db_exec('INSERT INTO install_logs (user_id, module_name, package_name, status, log, install_date) VALUES (?, ?, ?, ?, ?, ?)',
                (user_id, module_name, package_name, status, log, datetime.now().isoformat()))
    except Exception as e:
        logger.error(f"Error saving install log: {e}", exc_info=True)

def attempt_install_pip(module_name, message, manual_request=False):
    package_name = TELEGRAM_MODULES.get(module_name.lower(), module_name)
    if package_name is None:
        return False, "Core module - no installation needed"
    try:
        if manual_request:
            bot.reply_to(message, f"🔄 Manual install: `{module_name}` -> `{package_name}`...", parse_mode='Markdown')
        else:
            bot.reply_to(message, f"🐍 Module `{module_name}` not found. Installing `{package_name}`...", parse_mode='Markdown')
        result = subprocess.run([sys.executable, '-m', 'pip', 'install', package_name],
                                capture_output=True, text=True, check=False, encoding='utf-8', errors='ignore')
        if result.returncode == 0:
            log_msg = f"Installed {package_name}. Output:\n{result.stdout}"
            bot.reply_to(message, f"✅ Package `{package_name}` installed successfully.", parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, package_name, "success", log_msg)
            return True, log_msg
        error_msg = f"❌ Failed to install `{package_name}`.\nLog:\n```\n{result.stderr or result.stdout}\n```"
        if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
        bot.reply_to(message, error_msg, parse_mode='Markdown')
        save_install_log(message.from_user.id, module_name, package_name, "failed", error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error installing `{package_name}`: {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, package_name, "error", error_msg)
        return False, error_msg

def attempt_install_npm(module_name, user_folder, message, manual_request=False):
    try:
        if manual_request:
            bot.reply_to(message, f"🔄 Manual Node install: `{module_name}`...", parse_mode='Markdown')
        else:
            bot.reply_to(message, f"🟠 Node package `{module_name}` not found. Installing locally...", parse_mode='Markdown')
        result = subprocess.run(['npm', 'install', module_name], capture_output=True, text=True,
                                check=False, cwd=user_folder, encoding='utf-8', errors='ignore')
        if result.returncode == 0:
            log_msg = f"Installed {module_name}. Output:\n{result.stdout}"
            bot.reply_to(message, f"✅ Node package `{module_name}` installed locally.", parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, module_name, "success", log_msg)
            return True, log_msg
        error_msg = f"❌ Failed to install Node package `{module_name}`.\nLog:\n```\n{result.stderr or result.stdout}\n```"
        if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
        bot.reply_to(message, error_msg, parse_mode='Markdown')
        save_install_log(message.from_user.id, module_name, module_name, "failed", error_msg)
        return False, error_msg
    except FileNotFoundError:
        error_msg = "❌ 'npm' not found. Node.js/npm installed hona chahiye."
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error installing Node package `{module_name}`: {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
        return False, error_msg

def _guard_user(message_or_call_msg, user_id, reply_fn):
    """Ban + mandatory channel check. True = stop."""
    if is_user_banned(user_id):
        reply_fn("❌ You are banned from using this bot.")
        return True
    if user_id not in admin_ids:
        ok, not_joined = check_mandatory_subscription(user_id)
        if not ok:
            text, mk = create_subscription_check_message(not_joined)
            reply_fn(text, mk)
            return True
    return False

def _reply_plain(message):
    return lambda text, mk=None: bot.reply_to(message, text, reply_markup=mk, parse_mode='HTML')

def manual_install_module_init(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked by admin. Try later.")
        return
    msg = bot.reply_to(message, "📦 Send module name to install (e.g., `requests` or `pillow`)\nFor Node.js: `npm:module_name`\n/cancel to cancel", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_manual_install_module)

def process_manual_install_module(message):
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Installation cancelled.")
        return
    module_name = (message.text or '').strip()
    if module_name.lower().startswith('npm:'):
        attempt_install_npm(module_name[4:].strip(), get_user_folder(user_id), message, manual_request=True)
    else:
        success, _ = attempt_install_pip(module_name, message, manual_request=True)
        if success:
            logger.info(f"User {user_id} manually installed module: {module_name}")

def _logic_admin_install(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    msg = bot.reply_to(message, "🛠️ Admin Module Installation\nSend user ID and module name (e.g., `12345678 requests`)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_admin_install)

def process_admin_install(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized.")
        return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Installation cancelled.")
        return
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Format: `user_id module_name`\nExample: `12345678 requests`", parse_mode='Markdown')
            return
        user_id = int(parts[0])
        module_name = ' '.join(parts[1:])
        if module_name.lower().startswith('npm:'):
            success, _ = attempt_install_npm(module_name[4:].strip(), get_user_folder(user_id), message, manual_request=True)
        else:
            success, _ = attempt_install_pip(module_name, message, manual_request=True)
        if success:
            try:
                bot.send_message(user_id, f"📦 Admin installed module `{module_name}` for you.", parse_mode='Markdown')
            except Exception as e:
                logger.error(f"Failed to notify user {user_id}: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error in admin install: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

# =====================================================================
# FILE HANDLING
# =====================================================================
def handle_zip_file(downloaded_file_content, file_name_zip, message):
    user_id = message.from_user.id
    user_folder = get_user_folder(user_id)
    temp_dir = None
    try:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        zip_path = os.path.join(temp_dir, file_name_zip)
        with open(zip_path, 'wb') as nf:
            nf.write(downloaded_file_content)

        is_safe, security_msg = scan_zip_security(zip_path)
        if not is_safe:
            markup = types.InlineKeyboardMarkup()
            markup.row(cbtn("✅ Approve", callback_data=f"approve_zip_{user_id}_{file_name_zip}"),
                       cbtn("❌ Reject", callback_data=f"reject_zip_{user_id}_{file_name_zip}"))
            if security_msg.startswith("TOKEN_STEALER|"):
                _, _sc, _rs = security_msg.split("|", 2)
                alert_admins_stealer(user_id, getattr(message.from_user, 'first_name', 'User'),
                                     file_name_zip, _rs.split(" ; "), _sc, markup)
                try:
                    bot.reply_to(message, "🚨 WARNING: Is archive me token/data churane jaisa code mila hai. "
                                          "Upload block kar diya gaya aur admin ko report bhej di gayi hai.")
                except Exception:
                    pass
            else:
                warn = f"🚨 File needs approval:\n👤 User: {user_id}\n📁 File: {file_name_zip}\n⚠️ Reason: {security_msg}"
                for admin_id in list(admin_ids):
                    try:
                        bot.send_message(admin_id, warn, reply_markup=markup)
                    except Exception as e:
                        logger.error(f"Failed to send security warning to {admin_id}: {e}")
                bot.reply_to(message, "⏳ File under security review. You will be notified upon approval.")
            pending_zip_files.setdefault(user_id, {})[file_name_zip] = downloaded_file_content
            return

        process_zip_file(zip_path, user_id, user_folder, file_name_zip, message, temp_dir)
    except zipfile.BadZipFile as e:
        logger.error(f"Bad zip from {user_id}: {e}")
        bot.reply_to(message, f"❌ Error: Invalid/corrupted ZIP. {e}")
    except Exception as e:
        logger.error(f"Error processing zip for {user_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing zip: {str(e)}")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

def process_zip_file(zip_path, user_id, user_folder, file_name_zip, message, temp_dir=None):
    cleanup_temp = False
    if temp_dir is None:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        cleanup_temp = True
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.infolist():
                member_path = os.path.abspath(os.path.join(temp_dir, member.filename))
                if not member_path.startswith(os.path.abspath(temp_dir)):
                    raise zipfile.BadZipFile(f"Zip has unsafe path: {member.filename}")
            zip_ref.extractall(temp_dir)

        items = os.listdir(temp_dir)
        py_files = [f for f in items if f.endswith('.py')]
        js_files = [f for f in items if f.endswith('.js')]

        if 'requirements.txt' in items:
            bot.reply_to(message, "🔄 Installing Python deps from `requirements.txt`...", parse_mode='Markdown')
            try:
                subprocess.run([sys.executable, '-m', 'pip', 'install', '-r',
                                os.path.join(temp_dir, 'requirements.txt')],
                               capture_output=True, text=True, check=True, encoding='utf-8', errors='ignore')
                bot.reply_to(message, "✅ Python deps installed.")
            except subprocess.CalledProcessError as e:
                err = f"❌ Failed to install Python deps.\nLog:\n```\n{e.stderr or e.stdout}\n```"
                if len(err) > 4000: err = err[:4000] + "\n... (Log truncated)"
                bot.reply_to(message, err, parse_mode='Markdown')
                return

        if 'package.json' in items:
            bot.reply_to(message, "🔄 Installing Node deps from `package.json`...", parse_mode='Markdown')
            try:
                subprocess.run(['npm', 'install'], capture_output=True, text=True, check=True,
                               cwd=temp_dir, encoding='utf-8', errors='ignore')
                bot.reply_to(message, "✅ Node deps installed.")
            except FileNotFoundError:
                bot.reply_to(message, "❌ 'npm' not found. Cannot install Node deps.")
                return
            except subprocess.CalledProcessError as e:
                err = f"❌ Failed to install Node deps.\nLog:\n```\n{e.stderr or e.stdout}\n```"
                if len(err) > 4000: err = err[:4000] + "\n... (Log truncated)"
                bot.reply_to(message, err, parse_mode='Markdown')
                return

        main_script, file_type = None, None
        for p in ['main.py', 'bot.py', 'app.py']:
            if p in py_files:
                main_script, file_type = p, 'py'; break
        if not main_script:
            for p in ['index.js', 'main.js', 'bot.js', 'app.js']:
                if p in js_files:
                    main_script, file_type = p, 'js'; break
        if not main_script:
            if py_files: main_script, file_type = py_files[0], 'py'
            elif js_files: main_script, file_type = js_files[0], 'js'
        if not main_script:
            bot.reply_to(message, "❌ No `.py` or `.js` script found in archive!")
            return

        for item_name in os.listdir(temp_dir):
            src = os.path.join(temp_dir, item_name)
            dst = os.path.join(user_folder, item_name)
            if os.path.isdir(dst): shutil.rmtree(dst)
            elif os.path.exists(dst): os.remove(dst)
            shutil.move(src, dst)

        save_user_file(user_id, main_script, file_type)
        main_path = os.path.join(user_folder, main_script)
        bot.reply_to(message, f"✅ Files extracted. Starting main script: `{main_script}`...", parse_mode='Markdown')

        if file_type == 'py':
            threading.Thread(target=run_script, args=(main_path, user_id, user_folder, main_script, message), daemon=True).start()
        else:
            threading.Thread(target=run_js_script, args=(main_path, user_id, user_folder, main_script, message), daemon=True).start()
    except Exception as e:
        logger.error(f"Error processing zip file: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing zip: {str(e)}")
    finally:
        if cleanup_temp and temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

def handle_js_file(file_path, script_owner_id, user_folder, file_name, message):
    save_user_file(script_owner_id, file_name, 'js')
    threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, file_name, message), daemon=True).start()

def handle_py_file(file_path, script_owner_id, user_folder, file_name, message):
    save_user_file(script_owner_id, file_name, 'py')
    threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, file_name, message), daemon=True).start()

# =====================================================================
# RUN SCRIPTS (Python / JS)
# =====================================================================
def _launch(cmd, script_owner_id, user_folder, file_name, ftype, message, label):
    script_key = f"{script_owner_id}_{file_name}"
    log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
    try:
        log_file = open(log_path, 'w', encoding='utf-8', errors='ignore')
    except Exception as e:
        bot.reply_to(message, f"❌ Failed to open log file '{log_path}': {e}")
        return False
    try:
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
        process = subprocess.Popen(cmd, cwd=user_folder, stdout=log_file, stderr=log_file,
                                   stdin=subprocess.PIPE, startupinfo=startupinfo,
                                   encoding='utf-8', errors='ignore')
        bot_scripts[script_key] = {
            'process': process, 'log_file': log_file, 'file_name': file_name,
            'chat_id': message.chat.id, 'script_owner_id': script_owner_id,
            'start_time': datetime.now(), 'user_folder': user_folder,
            'type': ftype, 'script_key': script_key
        }
        bot.reply_to(message, f"✅ {label} script '{file_name}' started! (PID: {process.pid}) (For User: {script_owner_id})")
        return True
    except FileNotFoundError:
        _close_log({'log_file': log_file})
        bot.reply_to(message, f"❌ Error: '{cmd[0]}' not found. Ensure {label} runtime is installed.")
        return False
    except Exception as e:
        _close_log({'log_file': log_file})
        bot.reply_to(message, f"❌ Error starting {label} script '{file_name}': {str(e)}")
        return False

def run_script(script_path, script_owner_id, user_folder, file_name, message, attempt=1):
    if attempt > 2:
        bot.reply_to(message, f"❌ Failed to run '{file_name}' after 2 attempts. Check logs.")
        return
    if not os.path.exists(script_path):
        bot.reply_to(message, f"❌ Error: Script '{file_name}' not found at '{script_path}'!")
        remove_user_file_db(script_owner_id, file_name)
        return

    if attempt == 1:
        check_proc = None
        try:
            check_proc = subprocess.Popen([sys.executable, script_path], cwd=user_folder,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='ignore')
            _, stderr = check_proc.communicate(timeout=5)
            if check_proc.returncode != 0 and stderr:
                m = re.search(r"ModuleNotFoundError: No module named '(.+?)'", stderr)
                if m:
                    module_name = m.group(1).strip().strip("'\"")
                    ok, _ = attempt_install_pip(module_name, message)
                    if ok:
                        bot.reply_to(message, f"🔄 Install successful. Retrying '{file_name}'...")
                        time.sleep(2)
                        threading.Thread(target=run_script, args=(script_path, script_owner_id, user_folder, file_name, message, attempt + 1), daemon=True).start()
                    else:
                        bot.reply_to(message, f"❌ Install failed. Cannot run '{file_name}'.")
                    return
                bot.reply_to(message, f"❌ Error in script pre-check for '{file_name}':\n```\n{stderr[:500]}\n```\nFix the script.", parse_mode='Markdown')
                return
        except subprocess.TimeoutExpired:
            # Script 5 second se zyada chala = imports theek hain, long run ke liye launch karo
            if check_proc and check_proc.poll() is None:
                check_proc.kill(); check_proc.communicate()
        except Exception as e:
            bot.reply_to(message, f"❌ Unexpected error in script pre-check for '{file_name}': {e}")
            return
        finally:
            if check_proc and check_proc.poll() is None:
                check_proc.kill(); check_proc.communicate()

    _launch([sys.executable, script_path], script_owner_id, user_folder, file_name, 'py', message, 'Python')

def run_js_script(script_path, script_owner_id, user_folder, file_name, message, attempt=1):
    if attempt > 2:
        bot.reply_to(message, f"❌ Failed to run '{file_name}' after 2 attempts. Check logs.")
        return
    if not os.path.exists(script_path):
        bot.reply_to(message, f"❌ Error: Script '{file_name}' not found at '{script_path}'!")
        remove_user_file_db(script_owner_id, file_name)
        return

    if attempt == 1:
        check_proc = None
        try:
            check_proc = subprocess.Popen(['node', script_path], cwd=user_folder,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='ignore')
            _, stderr = check_proc.communicate(timeout=5)
            if check_proc.returncode != 0 and stderr:
                m = re.search(r"Cannot find module '(.+?)'", stderr)
                if m:
                    module_name = m.group(1).strip().strip("'\"")
                    if not module_name.startswith('.') and not module_name.startswith('/'):
                        ok, _ = attempt_install_npm(module_name, user_folder, message)
                        if ok:
                            bot.reply_to(message, f"🔄 NPM install successful. Retrying '{file_name}'...")
                            time.sleep(2)
                            threading.Thread(target=run_js_script, args=(script_path, script_owner_id, user_folder, file_name, message, attempt + 1), daemon=True).start()
                        else:
                            bot.reply_to(message, f"❌ NPM install failed. Cannot run '{file_name}'.")
                        return
                bot.reply_to(message, f"❌ Error in JS pre-check for '{file_name}':\n```\n{stderr[:500]}\n```", parse_mode='Markdown')
                return
        except subprocess.TimeoutExpired:
            if check_proc and check_proc.poll() is None:
                check_proc.kill(); check_proc.communicate()
        except FileNotFoundError:
            bot.reply_to(message, "❌ Error: 'node' not found. Ensure Node.js is installed for JS files.")
            return
        except Exception as e:
            bot.reply_to(message, f"❌ Unexpected error in JS pre-check for '{file_name}': {e}")
            return
        finally:
            if check_proc and check_proc.poll() is None:
                check_proc.kill(); check_proc.communicate()

    _launch(['node', script_path], script_owner_id, user_folder, file_name, 'js', message, 'JS')

# =====================================================================
# USER SCREENS
# =====================================================================
def build_main_text(user_id, name):
    label, exp = get_user_status(user_id)
    limit = get_user_file_limit(user_id)
    limit_str = "Unlimited" if limit == float('inf') else str(limit)
    plan_line = status_badge(user_id)
    if exp: plan_line += f"  •  {fmt_countdown(exp)} left"
    return (f"{E('fire')} <b>Welcome, {esc(name or 'User')}!</b>\n"
            "Host &amp; run your Python / JS bots 24/7.\n"
            f"{LINE}\n"
            f"{E('id')} <b>User ID:</b> <code>{user_id}</code>\n"
            f"{E('premium')} <b>Plan:</b> {plan_line}\n"
            f"{E('folder')} <b>Files:</b> {get_user_file_count(user_id)} / {limit_str}\n"
            f"{LINE}\n"
            "👇 <b>Choose an option below</b>")

def build_stats_text(user_id):
    now = datetime.now()
    total_files = sum(len(f) for f in user_files.values())
    premium_users = sum(1 for v in user_subscriptions.values() if v.get('expiry') and v['expiry'] > now)
    running, mine = 0, 0
    for key, info in list(bot_scripts.items()):
        owner_id = int(key.split('_', 1)[0])
        if is_bot_running(owner_id, info['file_name']):
            running += 1
            if owner_id == user_id: mine += 1
    text = (f"{E('stats')} <b>BOT STATISTICS</b>\n{LINE}\n"
            f"{E('users')} <b>Total Users:</b> {len(active_users)}\n"
            f"{E('premium')} <b>Premium Users:</b> {premium_users}\n"
            f"{E('files')} <b>Total Files:</b> {total_files}\n"
            f"{E('green')} <b>Running Bots:</b> {running}\n"
            f"{E('bot')} <b>Your Running Bots:</b> {mine}\n")
    if user_id in admin_ids:
        text += (f"{LINE}\n"
                 f"🚫 <b>Banned Users:</b> {len(banned_users)}\n"
                 f"{E('lock')} <b>Bot Status:</b> {'🔴 Locked' if bot_locked else '🟢 Unlocked'}\n"
                 f"⚙️ <b>Custom Limits:</b> {len(user_limits)}\n")
    return text

def ask_phone(chat_id, name):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    kb.add(types.KeyboardButton("📱 Share Phone Number", request_contact=True))
    text = (f"{E('phone')} <b>Phone Verification</b>\n{LINE}\n"
            f"Hello <b>{esc(name or 'User')}</b>!\n\n"
            "To keep the service secure, please verify your phone number once.\n\n"
            "Tap <b>Share Phone Number</b> below 👇\n"
            "<i>Your number is stored privately and is visible only to the bot owner.</i>")
    bot.send_message(chat_id, text, reply_markup=kb, parse_mode='HTML')

@bot.message_handler(content_types=['contact'])
def handle_contact(message):
    contact = message.contact
    if contact.user_id != message.from_user.id:
        bot.send_message(message.chat.id, "⚠️ Please share <b>your own</b> number using the button.", parse_mode='HTML')
        ask_phone(message.chat.id, message.from_user.first_name)
        return
    phone = contact.phone_number if contact.phone_number.startswith('+') else '+' + contact.phone_number
    save_phone(message.from_user, phone)
    _kb_removed.add(message.chat.id)
    bot.send_message(message.chat.id, f"{E('ok')} <b>Phone number verified!</b>",
                     reply_markup=types.ReplyKeyboardRemove(), parse_mode='HTML')
    _logic_send_welcome(message)

def remove_old_keyboard(chat_id):
    if chat_id in _kb_removed: return
    _kb_removed.add(chat_id)
    try:
        m = bot.send_message(chat_id, "⏳", reply_markup=types.ReplyKeyboardRemove())
        bot.delete_message(chat_id, m.message_id)
    except Exception as e:
        logger.debug(f"remove_old_keyboard: {e}")

def screen(call, text, markup=None):
    chat_id, mid = call.message.chat.id, call.message.message_id
    if call.message.content_type == 'text':
        try:
            bot.edit_message_text(text, chat_id, mid, reply_markup=markup,
                                  parse_mode='HTML', disable_web_page_preview=True)
            return
        except telebot.apihelper.ApiTelegramException as e:
            if 'message is not modified' in str(e): return
    try: bot.delete_message(chat_id, mid)
    except Exception: pass
    bot.send_message(chat_id, text, reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)

def _logic_send_welcome(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    user_name = message.from_user.first_name
    if is_user_banned(user_id):
        bot.send_message(chat_id, "❌ You are banned from using this bot.")
        return
    ok, not_joined = check_mandatory_subscription(user_id)
    if not ok and user_id not in admin_ids:
        text, mk = create_subscription_check_message(not_joined)
        bot.send_message(chat_id, text, reply_markup=mk, parse_mode='HTML')
        return
    if bot_locked and user_id not in admin_ids:
        bot.send_message(chat_id, "⚠️ Bot locked by admin. Try later.")
        return
    if phone_required(user_id):
        ask_phone(chat_id, user_name)
        return
    upsert_profile(message.from_user)
    if user_id not in active_users:
        add_active_user(user_id)
        try:
            phone = get_phone(user_id) or 'N/A'
            uname = f"@{message.from_user.username}" if message.from_user.username else "N/A"
            bot.send_message(OWNER_ID,
                f"🎉 <b>New User!</b>\n👤 Name: {esc(user_name or 'User')}\n🔗 Username: {esc(uname)}\n"
                f"🆔 ID: <code>{user_id}</code>\n📱 Phone: <code>{esc(phone)}</code>", parse_mode='HTML')
        except Exception as e:
            logger.error(f"Failed to notify owner about new user {user_id}: {e}")
    remove_old_keyboard(chat_id)
    try:
        bot.send_message(chat_id, build_main_text(user_id, user_name),
                         reply_markup=create_main_menu_inline(user_id),
                         parse_mode='HTML', disable_web_page_preview=True)
    except Exception as e:
        logger.error(f"Error sending welcome to {user_id}: {e}", exc_info=True)

def _logic_updates_channel(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(cbtn('📢 Updates Channel', url=f'https://t.me/{UPDATE_CHANNEL.replace("@", "")}'))
    bot.reply_to(message, "Visit our Updates Channel:", reply_markup=markup)

def _logic_upload_file(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked by admin, cannot accept files.")
        return
    file_limit = get_user_file_limit(user_id)
    current = get_user_file_count(user_id)
    if current >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"⚠️ File limit ({current}/{limit_str}) reached. Delete files first.")
        return
    bot.reply_to(message, "📤 Send your Python (`.py`), JS (`.js`), or ZIP (`.zip`) file.", parse_mode='Markdown')

def _logic_check_files(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    files = user_files.get(user_id, [])
    if not files:
        bot.reply_to(message, "📂 Your files:\n\n(No files uploaded yet)")
        return
    markup = types.InlineKeyboardMarkup(row_width=1)
    for fn, ft in sorted(files):
        status = "🟢 Running" if is_bot_running(user_id, fn) else "🔴 Stopped"
        markup.add(cbtn(f"{fn} ({ft}) - {status}", callback_data=f'file_{user_id}_{fn}'))
    bot.reply_to(message, "📂 Your files:\nClick to manage.", reply_markup=markup)

def _logic_bot_speed(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    start = time.time()
    wait_msg = bot.reply_to(message, "🏃 Testing speed...")
    try:
        bot.send_chat_action(message.chat.id, 'typing')
        ms = round((time.time() - start) * 1000, 2)
        status = "🔓 Unlocked" if not bot_locked else "🔒 Locked"
        label, _ = get_user_status(user_id)
        level = {"Owner": "👑 Owner", "Admin": "🛡️ Admin", "Premium": "⭐ Premium"}.get(label, "🆓 Free User")
        bot.edit_message_text(f"⚡ Bot Speed & Status\n\n⏱️ API Response Time: {ms} ms\n\n🚦 Bot Status: {status}\n\n👤 Your Level: {level}",
                              message.chat.id, wait_msg.message_id)
    except Exception as e:
        logger.error(f"Error during speed test: {e}", exc_info=True)
        bot.edit_message_text("❌ Error during speed test.", message.chat.id, wait_msg.message_id)

def _logic_contact_owner(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(cbtn('📞 Contact Owner', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'))
    bot.reply_to(message, "Click to contact Owner:", reply_markup=markup)

def _logic_help(message):
    help_text = """
🤖 Nexa Hosting Bot

**📌 Basic Commands:**
• /start - Start the bot
• /help - Show this help message

**📁 File Management:**
• Upload `.py` or `.js` files directly
• Upload `.zip` archives with multiple files
• Auto-installs dependencies from `requirements.txt` or `package.json`

**📦 Module Installation:**
• Auto-install missing Python/Node modules
• Manual install via "📦 Manual Install" button

**⚙️ Tips:**
1. Make sure your scripts don't contain dangerous commands
2. Join all required channels
3. Contact owner for subscription upgrades
"""
    bot.reply_to(message, help_text, parse_mode='Markdown')

def _logic_statistics(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    bot.send_message(message.chat.id, build_stats_text(user_id), parse_mode='HTML', reply_markup=back_markup())

# =====================================================================
# ADMIN LOGIC (panel buttons, reply-keyboard shortcuts)
# =====================================================================
def _logic_subscriptions_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "💳 Subscription Management", reply_markup=create_subscription_menu())

def _logic_broadcast_init(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    msg = bot.reply_to(message, "📢 Send message to broadcast to all active users.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def _logic_toggle_lock_bot(message):
    global bot_locked
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot_locked = not bot_locked
    bot.reply_to(message, f"🔒 Bot has been {'locked' if bot_locked else 'unlocked'}.")

def _logic_admin_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "👑 Admin Panel\nSab admin options yahan hain.", reply_markup=create_admin_panel())

def _logic_user_management(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "👥 User Management\nManage users, set limits, ban/unban.", reply_markup=create_user_management_menu())

def _logic_admin_settings(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "⚙️ Admin Settings\nSystem information and management.", reply_markup=create_admin_settings_menu())

def _logic_manage_mandatory_channels(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "📢 Manage Mandatory Channels\nUse the buttons below:", reply_markup=create_mandatory_channels_menu())

def _logic_run_all_scripts(message_or_call):
    if isinstance(message_or_call, telebot.types.Message):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.chat.id
        reply_func = lambda text, **kw: bot.reply_to(message_or_call, text, **kw)
        target_msg = message_or_call
    else:
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.message.chat.id
        bot.answer_callback_query(message_or_call.id)
        reply_func = lambda text, **kw: bot.send_message(admin_chat_id, text, **kw)
        target_msg = message_or_call.message

    if admin_user_id not in admin_ids:
        reply_func("⚠️ Admin permissions required.")
        return

    reply_func("⏳ Starting process to run all user scripts. This may take a while...")
    started, attempted, skipped = 0, 0, 0
    errors = []
    for target_user_id, files_for_user in dict(user_files).items():
        if not files_for_user: continue
        attempted += 1
        user_folder = get_user_folder(target_user_id)
        for file_name, file_type in files_for_user:
            if is_bot_running(target_user_id, file_name):
                continue
            file_path = os.path.join(user_folder, file_name)
            if not os.path.exists(file_path):
                errors.append(f"`{file_name}` (User {target_user_id}) - File not found")
                skipped += 1
                continue
            if file_type == 'py':
                threading.Thread(target=run_script, args=(file_path, target_user_id, user_folder, file_name, target_msg), daemon=True).start()
                started += 1
            elif file_type == 'js':
                threading.Thread(target=run_js_script, args=(file_path, target_user_id, user_folder, file_name, target_msg), daemon=True).start()
                started += 1
            else:
                errors.append(f"`{file_name}` (User {target_user_id}) - Unknown type")
                skipped += 1
            time.sleep(0.7)

    summary = (f"✅ All Users' Scripts - Processing Complete:\n\n"
               f"▶️ Attempted to start: {started} scripts.\n"
               f"👥 Users processed: {attempted}.\n")
    if skipped:
        summary += f"⚠️ Skipped/Error files: {skipped}\n"
        summary += "\n".join(f"  - {e}" for e in errors[:5])
    reply_func(summary, parse_mode='Markdown')

# =====================================================================
# PREMIUM (plans, ZapUPI payments)
# =====================================================================
def _zapupi_post(endpoint, payload):
    payload = dict(payload, api_key=ZAPUPI_API_KEY)
    kwargs = {'json': payload} if ZAPUPI_SEND_JSON else {'data': payload}
    r = requests.post(f"{ZAPUPI_BASE}/{endpoint}", timeout=25, **kwargs)
    try:
        data = r.json()
    except ValueError:
        data = {'status': 'error', 'message': f'Non-JSON response (HTTP {r.status_code})'}
    logger.info(f"ZapUPI {endpoint} -> {str(data)[:300]}")
    return data

def zapupi_create_order(order_id, amount, user_id, note):
    try:
        data = _zapupi_post('create-order', {
            'amount': str(amount), 'order_id': order_id,
            'custom_data': str(user_id), 'remark': note,
            'redirect_url': ZAPUPI_REDIRECT_URL})
    except Exception as e:
        logger.error(f"ZapUPI create-order failed: {e}")
        return None, str(e)
    inner = data.get('data') if isinstance(data.get('data'), dict) else {}
    url = data.get('payment_url') or inner.get('payment_url')
    if str(data.get('status', '')).lower() == 'success' and url:
        return url, None
    return None, str(data.get('message') or data)[:200]

def zapupi_is_paid(order_id):
    try:
        data = _zapupi_post('order-status', {'order_id': order_id})
    except Exception as e:
        logger.error(f"ZapUPI order-status failed for {order_id}: {e}")
        return False
    inner = data.get('data') if isinstance(data.get('data'), dict) else None
    if inner is None:
        return False
    return str(inner.get('status', '')).strip().lower() in ('success', 'paid', 'completed')

def make_qr(text):
    if qrcode is None: return None
    try:
        bio = io.BytesIO()
        qrcode.make(text).save(bio, format='PNG')
        bio.seek(0); bio.name = 'payment_qr.png'
        return bio
    except Exception as e:
        logger.error(f"QR generation failed: {e}")
        return None

def get_plans(only_active=True):
    sql = "SELECT id, name, price, days, file_limit, active FROM premium_plans"
    if only_active: sql += " WHERE active=1"
    return db_exec(sql + " ORDER BY price ASC", fetch='all')

def premium_menu_data(user_id):
    plans = get_plans()
    label, exp = get_user_status(user_id)
    text = f"{E('premium')} <b>PREMIUM PLANS</b>\n{LINE}\n"
    if exp:
        text += f"{E('green')} <b>Active</b> • {fmt_countdown(exp)} left\n{LINE}\n"
    mk = types.InlineKeyboardMarkup()
    if not plans:
        text += "No plans are available right now.\nPlease contact the owner."
    else:
        medals = ['🥉', '🥈', '🥇', '💠', '👑']
        for i, (pid, name, price, days, flimit, _) in enumerate(plans):
            text += (f"{medals[min(i, len(medals) - 1)]} <b>{esc(name)}</b>\n"
                     f" ├ {E('money')} Price: ₹{price}\n"
                     f" ├ {E('time')} Validity: {days} days\n"
                     f" └ {E('folder')} Files: {flimit}\n\n")
            mk.add(ibtn(f"{name} • ₹{price} • {days}d", 'pay', f'buy_{pid}'))
        text += "👇 <b>Select a plan to purchase</b>"
    if exp or user_id in user_subscriptions:
        mk.add(ibtn('Check Premium Status', 'star', 'prem_status'))
    mk.add(ibtn('Contact Owner', 'contact', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'))
    mk.add(ibtn('Back', 'back', 'back_to_main'))
    return text, mk

def activate_order(order_id):
    with PAY_LOCK:
        row = db_exec('''SELECT user_id, plan_name, days, file_limit, amount, status, qr_chat, qr_msg
                         FROM premium_orders WHERE order_id=?''', (order_id,), 'one')
        if not row or row[5] == 'paid': return None
        user_id, plan_name, days, flimit, amount, _, qr_chat, qr_msg = row
        now = datetime.now()
        cur = user_subscriptions.get(user_id, {}).get('expiry')
        extending = bool(cur and cur > now)
        new_exp = (cur if extending else now) + timedelta(days=days)
        save_subscription(user_id, new_exp)
        old = db_exec("SELECT start_date FROM premium_info WHERE user_id=?", (user_id,), 'one')
        start_iso = old[0] if (extending and old and old[0]) else now.isoformat()
        db_exec("INSERT OR REPLACE INTO premium_info (user_id, plan_name, start_date, file_limit) VALUES (?,?,?,?)",
                (user_id, plan_name, start_iso, flimit))
        db_exec("UPDATE premium_orders SET status='paid', paid_at=? WHERE order_id=?", (now.isoformat(), order_id))
    return {'user_id': user_id, 'plan': plan_name, 'days': days, 'limit': flimit,
            'amount': amount, 'expiry': new_exp, 'qr_chat': qr_chat, 'qr_msg': qr_msg}

def finalize_order(order_id):
    res = activate_order(order_id)
    if not res: return False
    uid = res['user_id']
    if res['qr_chat'] and res['qr_msg']:
        try: bot.delete_message(res['qr_chat'], res['qr_msg'])
        except Exception: pass
    mk = types.InlineKeyboardMarkup()
    mk.add(ibtn('Check Premium Status', 'star', 'prem_status'))
    mk.add(ibtn('Main Menu', 'back', 'back_to_main'))
    try:
        bot.send_message(uid,
            f"{E('party')} <b>PAYMENT SUCCESSFUL</b>\n{LINE}\n"
            f"{E('premium')} <b>Plan:</b> {esc(res['plan'])}\n"
            f"{E('money')} <b>Paid:</b> ₹{res['amount']}\n"
            f"{E('folder')} <b>File Limit:</b> {res['limit']}\n"
            f"{E('calendar')} <b>Valid Till:</b> {fmt_dt(res['expiry'])}\n{LINE}\n"
            f"{E('ok')} <b>Premium activated automatically!</b>",
            parse_mode='HTML', reply_markup=mk)
    except Exception as e:
        logger.error(f"Could not notify user {uid}: {e}")
    try:
        bot.send_message(OWNER_ID,
            f"💰 <b>New Premium Purchase</b>\n👤 User: <code>{uid}</code>\n"
            f"💎 Plan: {esc(res['plan'])}\n💵 Amount: ₹{res['amount']}\n🧾 Order: <code>{order_id}</code>",
            parse_mode='HTML')
    except Exception as e:
        logger.error(f"Could not notify owner: {e}")
    return True

def payment_poller():
    logger.info("💳 Payment auto-check thread started.")
    while True:
        try:
            cutoff = (datetime.now() - timedelta(minutes=PAYMENT_EXPIRE_MINUTES)).isoformat()
            db_exec("UPDATE premium_orders SET status='expired' WHERE status='pending' AND created<?", (cutoff,))
            rows = db_exec("SELECT order_id FROM premium_orders WHERE status='pending'", fetch='all')
            for (oid,) in rows:
                if zapupi_is_paid(oid):
                    finalize_order(oid)
        except Exception as e:
            logger.error(f"payment_poller error: {e}", exc_info=True)
        time.sleep(PAYMENT_POLL_SECONDS)

def premium_menu_callback(call):
    bot.answer_callback_query(call.id)
    text, mk = premium_menu_data(call.from_user.id)
    screen(call, text, mk)

def premium_status_callback(call):
    uid = call.from_user.id
    label, exp = get_user_status(uid)
    mk = types.InlineKeyboardMarkup()
    if label == "Premium" and exp:
        info = db_exec("SELECT plan_name, start_date, file_limit FROM premium_info WHERE user_id=?", (uid,), 'one')
        plan_name = esc(info[0]) if info and info[0] else "Premium"
        try: start = fmt_dt(datetime.fromisoformat(info[1])) if info and info[1] else "N/A"
        except (ValueError, TypeError): start = "N/A"
        text = (f"{E('star')} <b>PREMIUM STATUS</b>\n{LINE}\n"
                f"{E('green')} <b>Status:</b> Active\n"
                f"{E('premium')} <b>Plan:</b> {plan_name}\n"
                f"{E('folder')} <b>File Limit:</b> {get_user_file_limit(uid)}\n"
                f"{E('calendar')} <b>Start Date:</b> {start}\n"
                f"{E('calendar')} <b>End Date:</b> {fmt_dt(exp)}\n{LINE}\n"
                f"{E('time')} <b>Time Left:</b> <code>{fmt_countdown(exp)}</code>")
        mk.add(ibtn('Refresh', 'refresh', 'prem_status'), ibtn('Renew', 'premium', 'premium'))
    else:
        text = (f"{E('star')} <b>PREMIUM STATUS</b>\n{LINE}\n"
                f"{E('red')} <b>Status:</b> Not Active\n\nBuy a plan to unlock more file slots.")
        mk.add(ibtn('View Plans', 'premium', 'premium'))
    mk.add(ibtn('Back', 'back', 'back_to_main'))
    bot.answer_callback_query(call.id, "🔄 Updated" if call.data == 'prem_status' else None)
    screen(call, text, mk)

def buy_plan_callback(call):
    uid = call.from_user.id
    try:
        pid = int(call.data.split('_', 1)[1])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    plan = db_exec("SELECT id, name, price, days, file_limit FROM premium_plans WHERE id=? AND active=1", (pid,), 'one')
    if not plan:
        bot.answer_callback_query(call.id, "❌ This plan is no longer available.", show_alert=True); return
    _, name, price, days, flimit = plan
    if not ZAPUPI_API_KEY:
        bot.answer_callback_query(call.id, "⚠️ Payment gateway is not configured yet. Contact owner.", show_alert=True)
        return
    bot.answer_callback_query(call.id, "⏳ Creating your payment…")
    order_id = f"NX{uid}{int(time.time())}"
    url, err = zapupi_create_order(order_id, price, uid, f"{name} plan")
    if not url:
        logger.error(f"Order creation failed for {uid}: {err}")
        bot.send_message(call.message.chat.id,
                         "❌ <b>Could not create the payment right now.</b>\nPlease try again or contact the owner.",
                         parse_mode='HTML')
        try: bot.send_message(OWNER_ID, f"⚠️ ZapUPI create-order failed for user {uid}: {esc(str(err))}")
        except Exception: pass
        return
    db_exec('''INSERT INTO premium_orders (order_id, user_id, plan_id, plan_name, amount, days, file_limit,
               status, payment_url, created) VALUES (?,?,?,?,?,?,?,?,?,?)''',
            (order_id, uid, pid, name, price, days, flimit, 'pending', url, datetime.now().isoformat()))
    caption = (f"{E('pay')} <b>COMPLETE YOUR PAYMENT</b>\n{LINE}\n"
               f"{E('premium')} <b>Plan:</b> {esc(name)}\n"
               f"{E('money')} <b>Amount:</b> ₹{price}  <i>(pay the exact amount)</i>\n"
               f"{E('time')} <b>Validity:</b> {days} days\n"
               f"{E('folder')} <b>Files:</b> {flimit}\n"
               f"🧾 <b>Order ID:</b> <code>{order_id}</code>\n{LINE}\n"
               "📲 Scan the QR or tap <b>Pay Now</b>.\n"
               f"{E('ok')} Premium starts <b>automatically</b> after payment — or tap <b>Verify Payment</b>.\n"
               f"⏰ Valid for {PAYMENT_EXPIRE_MINUTES} minutes.")
    mk = types.InlineKeyboardMarkup()
    mk.add(ibtn('Pay Now', 'pay', url=url))
    mk.add(ibtn('Verify Payment', 'verify', f'verify_{order_id}'))
    mk.add(ibtn('Cancel', 'cancel', f'cancelorder_{order_id}'))
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass
    qr = make_qr(url)
    if qr:
        sent = bot.send_photo(call.message.chat.id, qr, caption=caption, parse_mode='HTML', reply_markup=mk)
    else:
        sent = bot.send_message(call.message.chat.id, caption, parse_mode='HTML', reply_markup=mk)
    db_exec("UPDATE premium_orders SET qr_chat=?, qr_msg=? WHERE order_id=?", (sent.chat.id, sent.message_id, order_id))

def _own_order(call, prefix):
    order_id = call.data[len(prefix):]
    row = db_exec("SELECT user_id, status FROM premium_orders WHERE order_id=?", (order_id,), 'one')
    if not row or row[0] != call.from_user.id:
        bot.answer_callback_query(call.id, "❌ Order not found.", show_alert=True)
        return None, None
    return order_id, row[1]

def verify_payment_callback(call):
    order_id, status = _own_order(call, 'verify_')
    if not order_id: return
    if status == 'paid':
        bot.answer_callback_query(call.id, "✅ Already activated!", show_alert=True); return
    if zapupi_is_paid(order_id):
        bot.answer_callback_query(call.id, "✅ Payment received!")
        finalize_order(order_id)
    else:
        bot.answer_callback_query(call.id,
            "⏳ Payment not received yet.\nIf you already paid, wait 30–60 seconds and tap Verify again.",
            show_alert=True)

def cancel_order_callback(call):
    order_id, status = _own_order(call, 'cancelorder_')
    if not order_id: return
    if status != 'paid' and zapupi_is_paid(order_id):
        finalize_order(order_id)
        bot.answer_callback_query(call.id, "✅ Payment was received — premium activated!", show_alert=True)
        return
    db_exec("UPDATE premium_orders SET status='cancelled' WHERE order_id=? AND status!='paid'", (order_id,))
    bot.answer_callback_query(call.id, "Order cancelled.")
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass
    text, mk = premium_menu_data(call.from_user.id)
    bot.send_message(call.message.chat.id, text, reply_markup=mk, parse_mode='HTML')

def plans_admin_data():
    plans = get_plans(only_active=False)
    text = f"{E('plans')} <b>MANAGE PREMIUM PLANS</b>\n{LINE}\n"
    mk = types.InlineKeyboardMarkup()
    if not plans:
        text += "No plans yet. Tap <b>Add Plan</b> to create one."
    for pid, name, price, days, flimit, active in plans:
        state = "🟢 Active" if active else "⚪ Hidden"
        text += f"<b>#{pid} {esc(name)}</b> — ₹{price} • {days}d • {flimit} files • {state}\n"
        mk.row(cbtn(("Hide" if active else "Show") + f" #{pid}", callback_data=f'plan_toggle_{pid}'),
               cbtn(f"Delete #{pid}", callback_data=f'plan_del_{pid}'))
    mk.add(cbtn('Add Plan', callback_data='plan_add'))
    mk.add(cbtn('Back', callback_data='subscription'))
    return text, mk

def plans_admin_callback(call):
    bot.answer_callback_query(call.id)
    text, mk = plans_admin_data()
    screen(call, text, mk)

def plan_add_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
        f"{E('plans')} <b>Add Premium Plan</b>\n\nSend in this format:\n"
        "<code>Name | Price(₹) | Days | FileLimit</code>\n\n"
        "Example: <code>Pro | 99 | 30 | 100</code>\n/cancel to abort.", parse_mode='HTML')
    bot.register_next_step_handler(msg, process_plan_add)

def process_plan_add(message):
    if message.from_user.id not in admin_ids: return
    if (message.text or '').strip().lower() == '/cancel':
        bot.reply_to(message, "Cancelled."); return
    try:
        name, price, days, flimit = [p.strip() for p in (message.text or '').split('|')]
        price, days, flimit = int(price), int(days), int(flimit)
        if not name or price <= 0 or days <= 0 or flimit <= 0: raise ValueError
    except ValueError:
        msg = bot.reply_to(message, "⚠️ Invalid format. Use: <code>Name | Price | Days | FileLimit</code>\nor /cancel", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_plan_add); return
    pid = db_exec("INSERT INTO premium_plans (name, price, days, file_limit, active) VALUES (?,?,?,?,1)",
                  (name, price, days, flimit))
    text, mk = plans_admin_data()
    bot.send_message(message.chat.id, f"✅ Plan <b>#{pid} {esc(name)}</b> added!\n\n{text}",
                     parse_mode='HTML', reply_markup=mk)

def plan_toggle_callback(call):
    pid = int(call.data.rsplit('_', 1)[1])
    db_exec("UPDATE premium_plans SET active = 1 - active WHERE id=?", (pid,))
    plans_admin_callback(call)

def plan_delete_callback(call):
    pid = int(call.data.rsplit('_', 1)[1])
    db_exec("DELETE FROM premium_plans WHERE id=?", (pid,))
    plans_admin_callback(call)

# =====================================================================
# PROFILE
# =====================================================================
def build_profile_caption(tg_user):
    uid = tg_user.id
    join = get_join_date(uid)
    label, exp = get_user_status(uid)
    files = user_files.get(uid, [])
    running_names = {fn for fn, _ in files if is_bot_running(uid, fn)}
    if exp:
        info = db_exec("SELECT plan_name FROM premium_info WHERE user_id=?", (uid,), 'one')
        plan_name = esc(info[0]) if info and info[0] else "Premium"
        prem = f"{E('green')} Active • {plan_name}\n   {E('time')} Expires: {fmt_dt(exp)} ({fmt_countdown(exp)})"
    elif label in ("Owner", "Admin"):
        prem = f"{E('green')} Unlimited access"
    else:
        prem = f"{E('red')} Not Active"
    header = (f"{E('profile')} <b>YOUR PROFILE</b>\n{LINE}\n"
              f"{E('profile')} <b>Name:</b> {esc(tg_user.first_name or 'User')}\n"
              f"{E('id')} <b>User ID:</b> <code>{uid}</code>\n"
              f"{E('calendar')} <b>Member Since:</b> {join.strftime('%d %b %Y') if join else 'N/A'}\n"
              f"🏷️ <b>Account Type:</b> {status_badge(uid)}\n"
              f"{E('premium')} <b>Premium Status:</b> {prem}\n"
              f"{E('bot')} <b>Total Hosted Bot:</b> {len(files)} ({len(running_names)} running)\n"
              f"{LINE}\n{E('files')} <b>MY HOSTED BOT</b>\n")
    if not files:
        return header + "<i>No bots hosted yet. Tap Upload File to start!</i>"
    lines, shown = [], 0
    for i, (fn, _) in enumerate(files, 1):
        dot = E('green') if fn in running_names else E('red')
        line = f"{i}. {dot} <code>{esc(fn)}</code>"
        if len(header) + sum(len(l) + 1 for l in lines) + len(line) > 950: break
        lines.append(line); shown += 1
    text = header + "\n".join(lines)
    if shown < len(files):
        text += f"\n<i>+ {len(files) - shown} more…</i>"
    return text

def send_profile(chat_id, tg_user):
    caption = build_profile_caption(tg_user)
    mk = types.InlineKeyboardMarkup()
    mk.add(ibtn('Premium', 'premium', 'premium'))
    mk.add(ibtn('Back', 'back', 'back_to_main'))
    try:
        photos = bot.get_user_profile_photos(tg_user.id, limit=1)
        if photos.total_count > 0:
            bot.send_photo(chat_id, photos.photos[0][-1].file_id, caption=caption, parse_mode='HTML', reply_markup=mk)
            return
    except Exception as e:
        logger.warning(f"Profile photo fetch failed for {tg_user.id}: {e}")
    bot.send_message(chat_id, caption, parse_mode='HTML', reply_markup=mk)

# =====================================================================
# COMMAND & TEXT HANDLERS
# =====================================================================
@bot.message_handler(commands=['start', 'help'])
def command_send_welcome(message):
    if message.text == '/help':
        _logic_help(message)
    else:
        _logic_send_welcome(message)

@bot.message_handler(commands=['profile'])
def command_profile(message):
    if is_user_banned(message.from_user.id) or phone_required(message.from_user.id): return
    send_profile(message.chat.id, message.from_user)

@bot.message_handler(commands=['premium'])
def command_premium(message):
    if is_user_banned(message.from_user.id) or phone_required(message.from_user.id): return
    text, mk = premium_menu_data(message.from_user.id)
    bot.send_message(message.chat.id, text, reply_markup=mk, parse_mode='HTML')

@bot.message_handler(commands=['status', 'statistics'])
def command_statistics(message):
    _logic_statistics(message)

@bot.message_handler(commands=['ping'])
def ping(message):
    user_id = message.from_user.id
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    start = time.time()
    msg = bot.reply_to(message, "Pong!")
    latency = round((time.time() - start) * 1000, 2)
    bot.edit_message_text(f"Pong! Latency: {latency} ms", message.chat.id, msg.message_id)

BUTTON_TEXT_TO_LOGIC = {
    "📢 Updates Channel": _logic_updates_channel,
    "📤 Upload File": _logic_upload_file,
    "📂 Check Files": _logic_check_files,
    "⚡ Bot Speed": _logic_bot_speed,
    "📞 Contact Owner": _logic_contact_owner,
    "📊 Statistics": _logic_statistics,
    "💳 Subscriptions": _logic_subscriptions_panel,
    "📢 Broadcast": _logic_broadcast_init,
    "🔒 Lock Bot": _logic_toggle_lock_bot,
    "🟢 Running All Code": _logic_run_all_scripts,
    "👑 Admin Panel": _logic_admin_panel,
    "📢 Channel Add": _logic_manage_mandatory_channels,
    "👥 User Management": _logic_user_management,
    "⚙️ Settings": _logic_admin_settings,
    "📦 Manual Install": manual_install_module_init,
    "🆘 Help": _logic_help,
}
ADMIN_ONLY_BUTTON_TEXTS = {"💳 Subscriptions", "📢 Broadcast", "🔒 Lock Bot", "🟢 Running All Code",
                           "👑 Admin Panel", "📢 Channel Add", "👥 User Management", "⚙️ Settings"}

@bot.message_handler(func=lambda m: m.text in BUTTON_TEXT_TO_LOGIC)
def handle_button_text(message):
    if message.text in ADMIN_ONLY_BUTTON_TEXTS and message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required."); return
    if phone_required(message.from_user.id):
        ask_phone(message.chat.id, message.from_user.first_name); return
    BUTTON_TEXT_TO_LOGIC[message.text](message)

@bot.message_handler(content_types=['document'])
def handle_file_upload_doc(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    if phone_required(user_id):
        ask_phone(chat_id, message.from_user.first_name); return
    if _guard_user(message, user_id, _reply_plain(message)):
        return
    doc = message.document
    logger.info(f"Doc from {user_id}: {doc.file_name} ({doc.mime_type}), Size: {doc.file_size}")

    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked, cannot accept files.")
        return
    file_limit = get_user_file_limit(user_id)
    current = get_user_file_count(user_id)
    if current >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"⚠️ File limit ({current}/{limit_str}) reached. Delete files via /checkfiles.")
        return

    file_name = doc.file_name
    if not file_name:
        bot.reply_to(message, "⚠️ No file name. Ensure file has a name."); return
    file_ext = os.path.splitext(file_name)[1].lower()
    if file_ext not in ['.py', '.js', '.zip']:
        bot.reply_to(message, "⚠️ Unsupported type! Only `.py`, `.js`, `.zip` allowed.", parse_mode='Markdown')
        return
    if doc.file_size > SECURITY_CONFIG['max_file_size']:
        bot.reply_to(message, f"⚠️ File too large (Max: {SECURITY_CONFIG['max_file_size'] // 1024 // 1024} MB).")
        return

    try:
        try:
            bot.forward_message(OWNER_ID, chat_id, message.message_id)
            bot.send_message(OWNER_ID, f"⬆️ File '{file_name}' from {message.from_user.first_name} (`{user_id}`)", parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Failed to forward uploaded file to owner: {e}")

        wait_msg = bot.reply_to(message, f"⏳ Downloading `{file_name}`...", parse_mode='Markdown')
        file_info = bot.get_file(doc.file_id)
        content = bot.download_file(file_info.file_path)
        bot.edit_message_text(f"✅ Downloaded `{file_name}`. Processing...", chat_id, wait_msg.message_id, parse_mode='Markdown')

        user_folder = get_user_folder(user_id)
        if file_ext == '.zip':
            handle_zip_file(content, file_name, message)
            return

        file_path = os.path.join(user_folder, file_name)
        with open(file_path, 'wb') as f:
            f.write(content)

        is_safe, security_msg = check_code_security(file_path, file_ext[1:])
        if not is_safe:
            markup = types.InlineKeyboardMarkup()
            markup.row(cbtn("✅ Approve", callback_data=f"approve_file_{user_id}_{file_name}"),
                       cbtn("❌ Reject", callback_data=f"reject_file_{user_id}_{file_name}"))
            if security_msg.startswith("TOKEN_STEALER|"):
                _, _sc, _rs = security_msg.split("|", 2)
                alert_admins_stealer(user_id, message.from_user.first_name, file_name, _rs.split(" ; "), _sc, markup)
                bot.reply_to(message, "🚨 WARNING: Is file me token/data churane jaisa code mila hai. "
                                      "File run nahi hogi aur admin ko report bhej di gayi hai.")
            else:
                warn = f"🚨 File needs approval:\n👤 User: {user_id}\n📁 File: {file_name}\n⚠️ Reason: {security_msg}"
                for admin_id in list(admin_ids):
                    try:
                        bot.send_message(admin_id, warn, reply_markup=markup)
                    except Exception as e:
                        logger.error(f"Failed to send security warning to {admin_id}: {e}")
                bot.reply_to(message, "⏳ File under security review. You will be notified upon approval.")
            return

        if file_ext == '.js':
            handle_js_file(file_path, user_id, user_folder, file_name, message)
        else:
            handle_py_file(file_path, user_id, user_folder, file_name, message)
    except telebot.apihelper.ApiTelegramException as e:
        logger.error(f"Telegram API error for {user_id}: {e}", exc_info=True)
        if "file is too big" in str(e).lower():
            bot.reply_to(message, "❌ Telegram API Error: File too large to download (~20MB limit).")
        else:
            bot.reply_to(message, f"❌ Telegram API Error: {str(e)}. Try later.")
    except Exception as e:
        logger.error(f"General error handling file for {user_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Unexpected error: {str(e)}")

# =====================================================================
# CALLBACKS
# =====================================================================
def admin_required_callback(call, func):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin permissions required.", show_alert=True)
        return
    func(call)

def owner_required_callback(call, func):
    if call.from_user.id != OWNER_ID:
        bot.answer_callback_query(call.id, "⚠️ Owner permissions required.", show_alert=True)
        return
    func(call)

@bot.callback_query_handler(func=lambda call: call.data.startswith('users_page_'))
def handle_users_page(call):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True); return
    try:
        page = int(call.data.split('_')[2])
        users_list = list(active_users)
        chunk = 20
        total = (len(users_list) + chunk - 1) // chunk
        if 0 <= page < total:
            bot.answer_callback_query(call.id)
            display_users_list(call.message.chat.id, call.message.message_id, users_list, page, total, chunk)
    except Exception as e:
        logger.error(f"Error handling users page: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error.", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == 'noop')
def handle_noop(call):
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == 'cancel_broadcast')
def handle_cancel_broadcast(call):
    bot.answer_callback_query(call.id, "Broadcast cancelled.")
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass

@bot.callback_query_handler(func=lambda call: call.data.startswith('confirm_broadcast_'))
def handle_confirm_broadcast(call):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True); return
    chat_id = call.message.chat.id
    try:
        original = call.message.reply_to_message
        if not original:
            raise ValueError("Could not retrieve original message.")
        text = photo_id = video_id = caption = None
        if original.text:
            text = original.text
        elif original.photo:
            photo_id = original.photo[-1].file_id
            caption = original.caption
        elif original.video:
            video_id = original.video.file_id
            caption = original.caption
        else:
            raise ValueError("Message has no text or supported media.")
        bot.answer_callback_query(call.id, "🚀 Starting broadcast...")
        bot.edit_message_text(f"📢 Broadcasting to {len(active_users)} users...", chat_id, call.message.message_id, reply_markup=None)
        threading.Thread(target=execute_broadcast, args=(text, photo_id, video_id, caption, chat_id), daemon=True).start()
    except ValueError as ve:
        bot.edit_message_text(f"❌ Error starting broadcast: {ve}", chat_id, call.message.message_id, reply_markup=None)
    except Exception as e:
        logger.error(f"Error in handle_confirm_broadcast: {e}", exc_info=True)
        bot.edit_message_text("❌ Unexpected error during broadcast confirm.", chat_id, call.message.message_id, reply_markup=None)

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    user_id = call.from_user.id
    data = call.data
    logger.info(f"Callback: User={user_id}, Data='{data}'")

    if is_user_banned(user_id) and data not in ['back_to_main']:
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return
    if phone_required(user_id) and data != 'check_subscription_status':
        bot.answer_callback_query(call.id, "📱 Please verify your phone number first. Send /start", show_alert=True)
        return

    if data not in ['check_subscription_status', 'back_to_main', 'manual_install']:
        ok, not_joined = check_mandatory_subscription(user_id)
        if not ok and user_id not in admin_ids:
            text, mk = create_subscription_check_message(not_joined)
            bot.answer_callback_query(call.id)
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode='HTML')
            except Exception:
                bot.send_message(call.message.chat.id, text, reply_markup=mk, parse_mode='HTML')
            return

    if bot_locked and user_id not in admin_ids and data not in ['back_to_main', 'speed', 'stats', 'check_subscription_status', 'manual_install']:
        bot.answer_callback_query(call.id, "⚠️ Bot locked by admin.", show_alert=True)
        return

    try:
        if data.startswith('stealerban_'):
            if user_id not in admin_ids:
                bot.answer_callback_query(call.id, "❌ Admin only.", show_alert=True); return
            target = int(data.split('_', 1)[1])
            ban_user_db(target, 'Token stealer upload', user_id)
            bot.answer_callback_query(call.id, f"🚫 User {target} banned.", show_alert=True)
            return

        # User actions
        if data == 'upload': upload_callback(call)
        elif data == 'check_files': check_files_callback(call)
        elif data.startswith('file_'): file_control_callback(call)
        elif data.startswith('start_'): start_bot_callback(call)
        elif data.startswith('stop_'): stop_bot_callback(call)
        elif data.startswith('restart_'): restart_bot_callback(call)
        elif data.startswith('delete_'): delete_bot_callback(call)
        elif data.startswith('logs_'): logs_bot_callback(call)
        elif data == 'speed': speed_callback(call)
        elif data == 'stats': stats_callback(call)
        elif data == 'back_to_main': back_to_main_callback(call)
        elif data == 'manual_install': manual_install_callback(call)
        elif data == 'profile': profile_callback(call)
        elif data == 'help': help_callback(call)
        elif data == 'premium': premium_menu_callback(call)
        elif data == 'prem_status': premium_status_callback(call)
        elif data.startswith('buy_'): buy_plan_callback(call)
        elif data.startswith('verify_'): verify_payment_callback(call)
        elif data.startswith('cancelorder_'): cancel_order_callback(call)
        elif data == 'check_subscription_status': check_subscription_status_callback(call)

        # Admin actions
        elif data == 'subscription': admin_required_callback(call, subscription_management_callback)
        elif data == 'lock_bot': admin_required_callback(call, lock_bot_callback)
        elif data == 'unlock_bot': admin_required_callback(call, unlock_bot_callback)
        elif data == 'run_all_scripts': admin_required_callback(call, _logic_run_all_scripts)
        elif data == 'broadcast': admin_required_callback(call, broadcast_init_callback)
        elif data == 'admin_panel': admin_required_callback(call, admin_panel_callback)
        elif data == 'manage_admins': admin_required_callback(call, manage_admins_callback)
        elif data == 'add_admin': owner_required_callback(call, add_admin_init_callback)
        elif data == 'remove_admin': owner_required_callback(call, remove_admin_init_callback)
        elif data == 'list_admins': admin_required_callback(call, list_admins_callback)
        elif data == 'add_subscription': admin_required_callback(call, add_subscription_init_callback)
        elif data == 'remove_subscription': admin_required_callback(call, remove_subscription_init_callback)
        elif data == 'check_subscription': admin_required_callback(call, check_subscription_init_callback)
        elif data == 'user_management': admin_required_callback(call, user_management_callback)
        elif data == 'ban_user': admin_required_callback(call, ban_user_callback)
        elif data == 'unban_user': admin_required_callback(call, unban_user_callback)
        elif data == 'user_info': admin_required_callback(call, user_info_callback)
        elif data == 'all_users': admin_required_callback(call, all_users_callback)
        elif data == 'set_user_limit': admin_required_callback(call, set_user_limit_callback)
        elif data == 'remove_user_limit': admin_required_callback(call, remove_user_limit_callback)
        elif data == 'admin_settings': admin_required_callback(call, admin_settings_callback)
        elif data == 'system_info': admin_required_callback(call, system_info_callback)
        elif data == 'bot_performance': admin_required_callback(call, bot_performance_callback)
        elif data == 'cleanup_files': admin_required_callback(call, cleanup_files_callback)
        elif data == 'install_logs': admin_required_callback(call, install_logs_callback)
        elif data == 'admin_install': admin_required_callback(call, admin_install_callback)
        elif data == 'plans_admin': admin_required_callback(call, plans_admin_callback)
        elif data == 'plan_add': admin_required_callback(call, plan_add_callback)
        elif data.startswith('plan_toggle_'): admin_required_callback(call, plan_toggle_callback)
        elif data.startswith('plan_del_'): admin_required_callback(call, plan_delete_callback)
        elif data == 'manage_mandatory_channels': admin_required_callback(call, manage_mandatory_channels_callback)
        elif data == 'add_mandatory_channel': admin_required_callback(call, add_mandatory_channel_callback)
        elif data == 'remove_mandatory_channel': admin_required_callback(call, remove_mandatory_channel_callback)
        elif data == 'list_mandatory_channels': admin_required_callback(call, list_mandatory_channels_callback)
        elif data.startswith('remove_channel_'): admin_required_callback(call, process_remove_channel)
        elif data.startswith('approve_file_'): admin_required_callback(call, process_approve_file)
        elif data.startswith('reject_file_'): admin_required_callback(call, process_reject_file)
        elif data.startswith('approve_zip_'): admin_required_callback(call, process_approve_zip)
        elif data.startswith('reject_zip_'): admin_required_callback(call, process_reject_zip)
        else:
            bot.answer_callback_query(call.id, "Unknown action.")
    except Exception as e:
        logger.error(f"Error handling callback '{data}' for {user_id}: {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "Error processing request.", show_alert=True)
        except Exception: pass

def upload_callback(call):
    user_id = call.from_user.id
    if _guard_user(call.message, user_id, lambda t, mk=None: (
            bot.answer_callback_query(call.id),
            bot.send_message(call.message.chat.id, t, reply_markup=mk, parse_mode='HTML'))):
        return
    file_limit = get_user_file_limit(user_id)
    current = get_user_file_count(user_id)
    if current >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.answer_callback_query(call.id, f"⚠️ File limit ({current}/{limit_str}) reached.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "📤 Send your Python (`.py`), JS (`.js`), or ZIP (`.zip`) file.", parse_mode='Markdown')

def check_files_callback(call):
    user_id = call.from_user.id
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True); return
    files = user_files.get(user_id, [])
    if not files:
        bot.answer_callback_query(call.id, "⚠️ No files uploaded.", show_alert=True)
        try:
            mk = types.InlineKeyboardMarkup()
            mk.add(cbtn("🔙 Back to Main", callback_data='back_to_main'))
            bot.edit_message_text("📂 Your files:\n\n(No files uploaded)", call.message.chat.id, call.message.message_id, reply_markup=mk)
        except Exception as e:
            logger.error(f"Error editing empty file list: {e}")
        return
    bot.answer_callback_query(call.id)
    markup = types.InlineKeyboardMarkup(row_width=1)
    for fn, ft in sorted(files):
        status = "🟢 Running" if is_bot_running(user_id, fn) else "🔴 Stopped"
        markup.add(cbtn(f"{fn} ({ft}) - {status}", callback_data=f'file_{user_id}_{fn}'))
    markup.add(cbtn("🔙 Back to Main", callback_data='back_to_main'))
    try:
        bot.edit_message_text("📂 Your files:\nClick to manage.", call.message.chat.id, call.message.message_id, reply_markup=markup)
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e):
            logger.error(f"Error editing file list: {e}")

def _parse_owner_file(call):
    _, owner_str, file_name = call.data.split('_', 2)
    return int(owner_str), file_name

def _can_manage(call, owner_id):
    return call.from_user.id == owner_id or call.from_user.id in admin_ids

def file_control_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ You can only manage your own files.", show_alert=True)
            check_files_callback(call); return
        files = user_files.get(owner_id, [])
        if not any(f[0] == file_name for f in files):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True)
            check_files_callback(call); return
        bot.answer_callback_query(call.id)
        running = is_bot_running(owner_id, file_name)
        ftype = next((f[1] for f in files if f[0] == file_name), '?')
        bot.edit_message_text(
            f"⚙️ Controls for: `{file_name}` ({ftype}) of User `{owner_id}`\nStatus: {'🟢 Running' if running else '🔴 Stopped'}",
            call.message.chat.id, call.message.message_id,
            reply_markup=create_control_buttons(owner_id, file_name, running), parse_mode='Markdown')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid action data.", show_alert=True)
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e):
            logger.error(f"file_control error: {e}")
    except Exception as e:
        logger.error(f"file_control_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)

def _start_script(owner_id, file_name, ftype, file_path, user_folder, target_msg):
    if ftype == 'py':
        threading.Thread(target=run_script, args=(file_path, owner_id, user_folder, file_name, target_msg), daemon=True).start()
    elif ftype == 'js':
        threading.Thread(target=run_js_script, args=(file_path, owner_id, user_folder, file_name, target_msg), daemon=True).start()
    else:
        return False
    return True

def _refresh_controls(call, owner_id, file_name, ftype, running, status_text):
    try:
        bot.edit_message_text(
            f"⚙️ Controls for: `{file_name}` ({ftype}) of User `{owner_id}`\nStatus: {status_text}",
            call.message.chat.id, call.message.message_id,
            reply_markup=create_control_buttons(owner_id, file_name, running), parse_mode='Markdown')
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise

def start_bot_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ Permission denied to start this script.", show_alert=True); return
        file_info = next((f for f in user_files.get(owner_id, []) if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return
        ftype = file_info[1]
        user_folder = get_user_folder(owner_id)
        file_path = os.path.join(user_folder, file_name)
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ File `{file_name}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(owner_id, file_name); check_files_callback(call); return
        if is_bot_running(owner_id, file_name):
            bot.answer_callback_query(call.id, f"⚠️ Script '{file_name}' already running.", show_alert=True)
            try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id,
                                               reply_markup=create_control_buttons(owner_id, file_name, True))
            except Exception: pass
            return
        bot.answer_callback_query(call.id, f"⏳ Attempting to start {file_name}...")
        if not _start_script(owner_id, file_name, ftype, file_path, user_folder, call.message):
            bot.send_message(call.message.chat.id, f"❌ Unknown file type '{ftype}' for '{file_name}'."); return
        time.sleep(1.5)
        running = is_bot_running(owner_id, file_name)
        _refresh_controls(call, owner_id, file_name, ftype, running, '🟢 Running' if running else '🟡 Starting (or failed, check logs)')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid start command.", show_alert=True)
    except Exception as e:
        logger.error(f"start_bot_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error starting script.", show_alert=True)

def stop_bot_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        file_info = next((f for f in user_files.get(owner_id, []) if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return
        ftype = file_info[1]
        script_key = f"{owner_id}_{file_name}"
        if not is_bot_running(owner_id, file_name):
            bot.answer_callback_query(call.id, f"⚠️ Script '{file_name}' already stopped.", show_alert=True)
            _refresh_controls(call, owner_id, file_name, ftype, False, '🔴 Stopped')
            return
        bot.answer_callback_query(call.id, f"⏳ Stopping {file_name}...")
        info = bot_scripts.get(script_key)
        if info:
            kill_process_tree(info)
            bot_scripts.pop(script_key, None)
        _refresh_controls(call, owner_id, file_name, ftype, False, '🔴 Stopped')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid stop command.", show_alert=True)
    except Exception as e:
        logger.error(f"stop_bot_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error stopping script.", show_alert=True)

def restart_bot_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        file_info = next((f for f in user_files.get(owner_id, []) if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return
        ftype = file_info[1]
        user_folder = get_user_folder(owner_id)
        file_path = os.path.join(user_folder, file_name)
        script_key = f"{owner_id}_{file_name}"
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ File `{file_name}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(owner_id, file_name)
            bot_scripts.pop(script_key, None)
            check_files_callback(call); return
        bot.answer_callback_query(call.id, f"⏳ Restarting {file_name}...")
        if is_bot_running(owner_id, file_name):
            info = bot_scripts.get(script_key)
            if info: kill_process_tree(info)
            bot_scripts.pop(script_key, None)
            time.sleep(1.5)
        if not _start_script(owner_id, file_name, ftype, file_path, user_folder, call.message):
            bot.send_message(call.message.chat.id, f"❌ Unknown type '{ftype}' for '{file_name}'."); return
        time.sleep(1.5)
        running = is_bot_running(owner_id, file_name)
        _refresh_controls(call, owner_id, file_name, ftype, running, '🟢 Running' if running else '🟡 Starting (or failed)')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid restart command.", show_alert=True)
    except Exception as e:
        logger.error(f"restart_bot_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error restarting.", show_alert=True)

def delete_bot_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        if not any(f[0] == file_name for f in user_files.get(owner_id, [])):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return
        bot.answer_callback_query(call.id, f"🗑️ Deleting {file_name}...")
        script_key = f"{owner_id}_{file_name}"
        if is_bot_running(owner_id, file_name):
            info = bot_scripts.get(script_key)
            if info: kill_process_tree(info)
            bot_scripts.pop(script_key, None)
            time.sleep(0.5)
        user_folder = get_user_folder(owner_id)
        deleted = []
        for p in [os.path.join(user_folder, file_name),
                  os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")]:
            if os.path.exists(p):
                try:
                    os.remove(p); deleted.append(os.path.basename(p))
                except OSError as e:
                    logger.error(f"Error deleting {p}: {e}")
        remove_user_file_db(owner_id, file_name)
        deleted_str = ", ".join(f"`{f}`" for f in deleted) if deleted else "associated files"
        try:
            bot.edit_message_text(f"🗑️ Record `{file_name}` (User `{owner_id}`) and {deleted_str} deleted!",
                                  call.message.chat.id, call.message.message_id, reply_markup=None, parse_mode='Markdown')
        except Exception:
            bot.send_message(call.message.chat.id, f"🗑️ Record `{file_name}` deleted.", parse_mode='Markdown')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid delete command.", show_alert=True)
    except Exception as e:
        logger.error(f"delete_bot_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error deleting.", show_alert=True)

def logs_bot_callback(call):
    try:
        owner_id, file_name = _parse_owner_file(call)
        if not _can_manage(call, owner_id):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        if not any(f[0] == file_name for f in user_files.get(owner_id, [])):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return
        user_folder = get_user_folder(owner_id)
        log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        if not os.path.exists(log_path):
            bot.answer_callback_query(call.id, f"⚠️ No logs for '{file_name}'.", show_alert=True); return
        bot.answer_callback_query(call.id)
        max_bytes = 100 * 1024
        size = os.path.getsize(log_path)
        if size == 0:
            content = "(Log empty)"
        elif size > max_bytes:
            with open(log_path, 'rb') as f:
                f.seek(-max_bytes, os.SEEK_END)
                content = "...\n" + f.read().decode('utf-8', errors='ignore')
        else:
            with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
        if len(content) > 4000:
            content = "...\n" + content[-4000:]
        if not content.strip():
            content = "(No visible content)"
        bot.send_message(call.message.chat.id,
                         f"📜 Logs for `{file_name}` (User `{owner_id}`):\n```\n{content}\n```",
                         parse_mode='Markdown')
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid logs command.", show_alert=True)
    except Exception as e:
        logger.error(f"logs_bot_callback error: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error fetching logs.", show_alert=True)

def speed_callback(call):
    user_id = call.from_user.id
    if _guard_user(call.message, user_id, lambda t, mk=None: bot.send_message(call.message.chat.id, t, reply_markup=mk, parse_mode='HTML')):
        bot.answer_callback_query(call.id)
        return
    start = time.time()
    try:
        bot.edit_message_text("🏃 Testing speed...", call.message.chat.id, call.message.message_id)
        ms = round((time.time() - start) * 1000, 2)
        status = "🔓 Unlocked" if not bot_locked else "🔒 Locked"
        label, _ = get_user_status(user_id)
        level = {"Owner": "👑 Owner", "Admin": "🛡️ Admin", "Premium": "⭐ Premium"}.get(label, "🆓 Free User")
        bot.answer_callback_query(call.id)
        bot.edit_message_text(f"⚡ Bot Speed & Status:\n\n⏱️ API Response Time: {ms} ms\n🚦 Bot Status: {status}\n👤 Your Level: {level}",
                              call.message.chat.id, call.message.message_id,
                              reply_markup=create_main_menu_inline(user_id))
    except Exception as e:
        logger.error(f"Error during speed test: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error in speed test.", show_alert=True)

def stats_callback(call):
    bot.answer_callback_query(call.id)
    screen(call, build_stats_text(call.from_user.id), back_markup())

def back_to_main_callback(call):
    user_id = call.from_user.id
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True); return
    ok, not_joined = check_mandatory_subscription(user_id)
    if not ok and user_id not in admin_ids:
        text, mk = create_subscription_check_message(not_joined)
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode='HTML')
        except Exception:
            bot.send_message(call.message.chat.id, text, reply_markup=mk, parse_mode='HTML')
        return
    bot.answer_callback_query(call.id)
    screen(call, build_main_text(user_id, call.from_user.first_name), create_main_menu_inline(user_id))

def manual_install_callback(call):
    bot.answer_callback_query(call.id)
    manual_install_module_init(call.message)

def profile_callback(call):
    bot.answer_callback_query(call.id)
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass
    send_profile(call.message.chat.id, call.from_user)

def help_callback(call):
    bot.answer_callback_query(call.id)
    _logic_help(call.message)

def subscription_management_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("💳 Subscription Management\nSelect action:",
                              call.message.chat.id, call.message.message_id, reply_markup=create_subscription_menu())
    except Exception as e:
        logger.error(f"Error showing sub menu: {e}")

def lock_bot_callback(call):
    global bot_locked
    bot_locked = True
    bot.answer_callback_query(call.id, "🔒 Bot locked.")
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id,
                                       reply_markup=create_main_menu_inline(call.from_user.id))
    except Exception as e: logger.error(f"Error updating menu (lock): {e}")

def unlock_bot_callback(call):
    global bot_locked
    bot_locked = False
    bot.answer_callback_query(call.id, "🔓 Bot unlocked.")
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id,
                                       reply_markup=create_main_menu_inline(call.from_user.id))
    except Exception as e: logger.error(f"Error updating menu (unlock): {e}")

def broadcast_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "📢 Send message to broadcast.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def process_broadcast_message(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text and message.text.lower() == '/cancel':
        bot.reply_to(message, "Broadcast cancelled."); return
    if not message.text and not (message.photo or message.video):
        bot.reply_to(message, "⚠️ Cannot broadcast empty message. Send text/photo/video, or /cancel.")
        msg = bot.send_message(message.chat.id, "📢 Send broadcast message or /cancel.")
        bot.register_next_step_handler(msg, process_broadcast_message)
        return
    markup = types.InlineKeyboardMarkup()
    markup.row(cbtn("✅ Confirm & Send", callback_data=f"confirm_broadcast_{message.message_id}"),
               cbtn("❌ Cancel", callback_data="cancel_broadcast"))
    preview = (message.text or "(Media message)")[:1000].strip()
    bot.reply_to(message, f"⚠️ Confirm Broadcast:\n\n```\n{preview}\n```\nTo **{len(active_users)}** users. Sure?",
                 reply_markup=markup, parse_mode='Markdown')

def execute_broadcast(text, photo_id, video_id, caption, admin_chat_id):
    sent = failed = blocked = 0
    targets = list(active_users)
    start = time.time()
    for i, uid in enumerate(targets):
        try:
            if text:
                bot.send_message(uid, text)
            elif photo_id:
                bot.send_photo(uid, photo_id, caption=caption)
            elif video_id:
                bot.send_video(uid, video_id, caption=caption)
            sent += 1
        except telebot.apihelper.ApiTelegramException as e:
            err = str(e).lower()
            if any(s in err for s in ["bot was blocked", "user is deactivated", "chat not found", "kicked from", "restricted"]):
                blocked += 1
            elif "flood control" in err or "too many requests" in err:
                m = re.search(r"retry after (\d+)", err)
                time.sleep(int(m.group(1)) + 1 if m else 5)
                try:
                    if text: bot.send_message(uid, text)
                    elif photo_id: bot.send_photo(uid, photo_id, caption=caption)
                    elif video_id: bot.send_video(uid, video_id, caption=caption)
                    sent += 1
                except Exception:
                    failed += 1
            else:
                failed += 1
        except Exception:
            failed += 1
        if (i + 1) % 25 == 0 and i < len(targets) - 1:
            time.sleep(1.5)
        elif i % 5 == 0:
            time.sleep(0.2)
    result = (f"📢 Broadcast Complete!\n\n✅ Sent: {sent}\n❌ Failed: {failed}\n"
              f"🚫 Blocked/Inactive: {blocked}\n👥 Targets: {len(targets)}\n"
              f"⏱️ Duration: {round(time.time() - start, 2)}s")
    try: bot.send_message(admin_chat_id, result)
    except Exception as e: logger.error(f"Failed to send broadcast result: {e}")

def manage_admins_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("👑 Manage Admins\nAdd / remove / list admins.",
                              call.message.chat.id, call.message.message_id, reply_markup=create_manage_admins_menu())
    except Exception as e: logger.error(f"Error showing manage admins: {e}")

def admin_panel_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("👑 Admin Panel\nSab admin options yahan hain.",
                              call.message.chat.id, call.message.message_id, reply_markup=create_admin_panel())
    except Exception as e: logger.error(f"Error showing admin panel: {e}")

def add_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID to promote to Admin.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_admin_id)

def process_add_admin_id(message):
    if message.from_user.id != OWNER_ID:
        bot.reply_to(message, "⚠️ Owner only."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "Admin promotion cancelled."); return
    try:
        new_id = int(message.text.strip())
        if new_id <= 0: raise ValueError("ID must be positive")
        if new_id == OWNER_ID: bot.reply_to(message, "⚠️ Owner is already Owner."); return
        if new_id in admin_ids: bot.reply_to(message, f"⚠️ User `{new_id}` already Admin.", parse_mode='Markdown'); return
        add_admin_db(new_id, message.from_user.id)
        bot.reply_to(message, f"✅ User `{new_id}` promoted to Admin.", parse_mode='Markdown')
        try: bot.send_message(new_id, "🎉 Congrats! You are now an Admin.")
        except Exception as e: logger.error(f"Failed to notify new admin {new_id}: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter User ID to promote or /cancel.")
        bot.register_next_step_handler(msg, process_add_admin_id)

def remove_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID of Admin to remove.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_admin_id)

def process_remove_admin_id(message):
    if message.from_user.id != OWNER_ID:
        bot.reply_to(message, "⚠️ Owner only."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "Admin removal cancelled."); return
    try:
        rem_id = int(message.text.strip())
        if rem_id <= 0: raise ValueError("ID must be positive")
        if rem_id == OWNER_ID: bot.reply_to(message, "⚠️ Owner cannot remove self."); return
        if rem_id not in admin_ids: bot.reply_to(message, f"⚠️ User `{rem_id}` not Admin.", parse_mode='Markdown'); return
        if remove_admin_db(rem_id):
            bot.reply_to(message, f"✅ Admin `{rem_id}` removed.", parse_mode='Markdown')
            try: bot.send_message(rem_id, "ℹ️ You are no longer an Admin.")
            except Exception as e: logger.error(f"Failed to notify removed admin {rem_id}: {e}")
        else:
            bot.reply_to(message, f"❌ Failed to remove admin `{rem_id}`.", parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter Admin ID to remove or /cancel.")
        bot.register_next_step_handler(msg, process_remove_admin_id)

def list_admins_callback(call):
    bot.answer_callback_query(call.id)
    try:
        lst = "\n".join(f"- `{aid}` {'(Owner)' if aid == OWNER_ID else ''}" for aid in sorted(admin_ids)) or "(No Owner/Admins configured!)"
        bot.edit_message_text(f"👑 Current Admins:\n\n{lst}", call.message.chat.id, call.message.message_id,
                              reply_markup=create_manage_admins_menu(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error listing admins: {e}")

def add_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID & days (e.g., `12345678 30`).\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_add_subscription_details)

def set_sub_file_limit(user_id, file_limit, was_active):
    existing = db_exec("SELECT plan_name, start_date, file_limit FROM premium_info WHERE user_id=?", (user_id,), 'one')
    if file_limit is None and existing:
        file_limit = existing[2]
    plan_name = existing[0] if (was_active and existing and existing[0]) else "Admin Subscription"
    start_date = existing[1] if (was_active and existing and existing[1]) else datetime.now().isoformat()
    db_exec("INSERT OR REPLACE INTO premium_info (user_id, plan_name, start_date, file_limit) VALUES (?,?,?,?)",
            (user_id, plan_name, start_date, file_limit))

def process_add_subscription_details(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "Sub add cancelled."); return
    try:
        parts = message.text.split()
        if len(parts) != 2: raise ValueError("Incorrect format")
        sub_user_id, days = int(parts[0]), int(parts[1])
        if sub_user_id <= 0 or days <= 0: raise ValueError("User ID/days must be positive")
        pending_sub_grants[admin_id] = {'user_id': sub_user_id, 'days': days}
        msg = bot.send_message(message.chat.id,
            f"📁 User `{sub_user_id}` ko kitni files host karne doge?\n"
            f"Number bhejo (jaise `50`) ya `/skip` karo default ({SUBSCRIBED_USER_LIMIT}) ke liye.\n/cancel to abort.",
            parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_add_subscription_file_limit)
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {e}. Format: `ID days` or /cancel.", parse_mode='Markdown')
        msg = bot.send_message(message.chat.id, "💳 Enter User ID & days, or /cancel.")
        bot.register_next_step_handler(msg, process_add_subscription_details)

def process_add_subscription_file_limit(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    grant = pending_sub_grants.get(admin_id)
    text = (message.text or '').strip().lower()
    if text == '/cancel':
        pending_sub_grants.pop(admin_id, None)
        bot.reply_to(message, "Sub add cancelled."); return
    if not grant:
        bot.reply_to(message, "⚠️ Session expire ho gaya. Subscriptions se dobara shuru karo."); return
    try:
        file_limit = None if text == '/skip' else int(text)
        if file_limit is not None and file_limit <= 0:
            raise ValueError("File limit positive honi chahiye")
        sub_user_id, days = grant['user_id'], grant['days']
        pending_sub_grants.pop(admin_id, None)
        current_expiry = user_subscriptions.get(sub_user_id, {}).get('expiry')
        was_active = bool(current_expiry and current_expiry > datetime.now())
        base = current_expiry if was_active else datetime.now()
        new_expiry = base + timedelta(days=days)
        save_subscription(sub_user_id, new_expiry)
        set_sub_file_limit(sub_user_id, file_limit, was_active)
        effective = premium_file_limit(sub_user_id) or SUBSCRIBED_USER_LIMIT
        bot.reply_to(message, f"✅ Sub for `{sub_user_id}` by {days} days.\n📁 File limit: {effective}\nNew expiry: {new_expiry:%Y-%m-%d}",
                     parse_mode='Markdown')
        try:
            bot.send_message(sub_user_id, f"🎉 Sub activated/extended by {days} days! Expires: {new_expiry:%Y-%m-%d}.\n📁 Aap {effective} files host kar sakte ho.")
        except Exception as e:
            logger.error(f"Failed to notify {sub_user_id}: {e}")
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {e}. Number bhejo ya `/skip` ya /cancel.", parse_mode='Markdown')
        msg = bot.send_message(message.chat.id, "📁 File limit number bhejo, `/skip`, ya /cancel.")
        bot.register_next_step_handler(msg, process_add_subscription_file_limit)

def remove_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to remove sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_subscription_id)

def process_remove_subscription_id(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "Sub removal cancelled."); return
    try:
        uid = int(message.text.strip())
        if uid <= 0: raise ValueError("ID must be positive")
        if uid not in user_subscriptions:
            bot.reply_to(message, f"⚠️ User `{uid}` no active sub in memory.", parse_mode='Markdown'); return
        remove_subscription_db(uid)
        db_exec("DELETE FROM premium_info WHERE user_id=?", (uid,))
        bot.reply_to(message, f"✅ Sub for `{uid}` removed.", parse_mode='Markdown')
        try: bot.send_message(uid, "ℹ️ Your subscription removed by admin.")
        except Exception as e: logger.error(f"Failed to notify {uid}: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to remove sub from, or /cancel.")
        bot.register_next_step_handler(msg, process_remove_subscription_id)

def check_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to check sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_check_subscription_id)

def process_check_subscription_id(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "Sub check cancelled."); return
    try:
        uid = int(message.text.strip())
        if uid <= 0: raise ValueError("ID must be positive")
        exp = user_subscriptions.get(uid, {}).get('expiry')
        if exp:
            if exp > datetime.now():
                bot.reply_to(message, f"✅ User `{uid}` active sub.\nExpires: {exp:%Y-%m-%d %H:%M:%S} ({(exp - datetime.now()).days} days left).", parse_mode='Markdown')
            else:
                bot.reply_to(message, f"⚠️ User `{uid}` expired sub (On: {exp:%Y-%m-%d %H:%M:%S}).", parse_mode='Markdown')
                remove_subscription_db(uid)
        else:
            bot.reply_to(message, f"ℹ️ User `{uid}` no active sub record.", parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to check, or /cancel.")
        bot.register_next_step_handler(msg, process_check_subscription_id)

def user_management_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("👥 User Management\nSelect action:", call.message.chat.id,
                              call.message.message_id, reply_markup=create_user_management_menu())
    except Exception as e: logger.error(f"Error showing user management: {e}")

def ban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🚫 Enter User ID to ban and reason (e.g., `12345678 Spamming`)\n/cancel to cancel", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_ban_user)

def process_ban_user(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Ban cancelled."); return
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Format: `user_id reason`", parse_mode='Markdown'); return
        uid = int(parts[0])
        reason = ' '.join(parts[1:])
        if uid <= 0: raise ValueError("ID must be positive")
        if uid == OWNER_ID: bot.reply_to(message, "⚠️ Cannot ban owner."); return
        if uid in admin_ids: bot.reply_to(message, "⚠️ Cannot ban admin."); return
        if ban_user_db(uid, reason, admin_id):
            bot.reply_to(message, f"✅ User `{uid}` banned.\nReason: {reason}", parse_mode='Markdown')
            for fn, _ in user_files.get(uid, []):
                key = f"{uid}_{fn}"
                if key in bot_scripts:
                    kill_process_tree(bot_scripts[key])
                    bot_scripts.pop(key, None)
            try: bot.send_message(uid, f"🚫 You have been banned from using this bot.\nReason: {reason}")
            except Exception as e: logger.error(f"Failed to notify banned user {uid}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to ban user.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")

def unban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "✅ Enter User ID to unban\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_unban_user)

def process_unban_user(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Unban cancelled."); return
    try:
        uid = int(message.text.strip())
        if uid <= 0: raise ValueError("ID must be positive")
        if uid not in banned_users:
            bot.reply_to(message, f"ℹ️ User `{uid}` is not banned.", parse_mode='Markdown'); return
        if unban_user_db(uid):
            bot.reply_to(message, f"✅ User `{uid}` unbanned.", parse_mode='Markdown')
            try: bot.send_message(uid, "✅ Your ban has been lifted. You can now use the bot again.")
            except Exception as e: logger.error(f"Failed to notify unbanned user {uid}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to unban user.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")

def user_info_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👤 Enter User ID to get info\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_user_info)

def process_user_info(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Info request cancelled."); return
    try:
        uid = int(message.text.strip())
        if uid <= 0: raise ValueError("ID must be positive")
        parts = [f"👤 **User ID:** `{uid}`"]
        exp = user_subscriptions.get(uid, {}).get('expiry')
        if uid == OWNER_ID:
            parts.append("👑 **Status:** Owner")
        elif uid in admin_ids:
            parts.append("🛡️ **Status:** Admin")
        elif uid in banned_users:
            parts.append("🚫 **Status:** Banned")
        elif exp and exp > datetime.now():
            parts.append(f"⭐ **Status:** Premium (Expires in {(exp - datetime.now()).days} days)")
        else:
            parts.append("🆓 **Status:** Free User")
        limit = get_user_file_limit(uid)
        parts.append(f"📁 **Files:** {get_user_file_count(uid)}/{'Unlimited' if limit == float('inf') else limit}")
        if uid in user_limits:
            parts.append(f"⚙️ **Custom Limit:** {user_limits[uid]}")
        running = sum(1 for fn, _ in user_files.get(uid, []) if is_bot_running(uid, fn))
        parts.append(f"🤖 **Running Scripts:** {running}")
        bot.reply_to(message, "\n".join(parts), parse_mode='Markdown')
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")

def all_users_callback(call):
    bot.answer_callback_query(call.id)
    if not active_users:
        bot.edit_message_text("👥 No active users yet.", call.message.chat.id, call.message.message_id)
        return
    users_list = list(active_users)
    chunk = 20
    total = (len(users_list) + chunk - 1) // chunk
    display_users_list(call.message.chat.id, call.message.message_id, users_list, 0, total, chunk)

def display_users_list(chat_id, message_id, users_list, page, total_pages, chunk_size):
    start = page * chunk_size
    end = min(start + chunk_size, len(users_list))
    text = f"👥 **Active Users** (Page {page + 1}/{total_pages})\n\n"
    now = datetime.now()
    for i, uid in enumerate(users_list[start:end], start=start + 1):
        if uid == OWNER_ID: status = "👑"
        elif uid in admin_ids: status = "🛡️"
        elif uid in banned_users: status = "🚫"
        elif uid in user_subscriptions and user_subscriptions[uid].get('expiry', datetime.min) > now: status = "⭐"
        else: status = "🆓"
        text += f"{i}. `{uid}` {status}\n"
    markup = types.InlineKeyboardMarkup(row_width=3)
    if total_pages > 1:
        btns = []
        if page > 0: btns.append(cbtn("⬅️ Previous", callback_data=f"users_page_{page - 1}"))
        btns.append(cbtn(f"{page + 1}/{total_pages}", callback_data="noop"))
        if page < total_pages - 1: btns.append(cbtn("Next ➡️", callback_data=f"users_page_{page + 1}"))
        markup.row(*btns)
    markup.row(cbtn("🔙 Back to User Management", callback_data='user_management'))
    try:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error editing users list: {e}")

def set_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🔧 Enter User ID and new limit (e.g., `12345678 50`)\n/cancel to cancel", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_set_user_limit)

def process_set_user_limit(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Limit set cancelled."); return
    try:
        parts = message.text.split()
        if len(parts) != 2: raise ValueError("Format: user_id limit")
        uid, limit = int(parts[0]), int(parts[1])
        if uid <= 0 or limit <= 0: raise ValueError("ID and limit must be positive")
        if set_user_limit_db(uid, limit, message.from_user.id):
            bot.reply_to(message, f"✅ Set file limit {limit} for user `{uid}`", parse_mode='Markdown')
            try: bot.send_message(uid, f"⚙️ Your file upload limit has been set to {limit}")
            except Exception as e: logger.error(f"Failed to notify {uid}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to set limit.")
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid input: {e}\nFormat: `user_id limit`", parse_mode='Markdown')

def remove_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🗑️ Enter User ID to remove custom limit\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_remove_user_limit)

def process_remove_user_limit(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Limit removal cancelled."); return
    try:
        uid = int(message.text.strip())
        if uid <= 0: raise ValueError("ID must be positive")
        if uid not in user_limits:
            bot.reply_to(message, f"ℹ️ User `{uid}` has no custom limit.", parse_mode='Markdown'); return
        if remove_user_limit_db(uid):
            bot.reply_to(message, f"✅ Removed custom limit for user `{uid}`", parse_mode='Markdown')
            try: bot.send_message(uid, "⚙️ Your custom file limit has been removed")
            except Exception as e: logger.error(f"Failed to notify {uid}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to remove limit.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")

def admin_settings_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("⚙️ Admin Settings\nSelect action:", call.message.chat.id,
                              call.message.message_id, reply_markup=create_admin_settings_menu())
    except Exception as e: logger.error(f"Error showing admin settings: {e}")

def system_info_callback(call):
    bot.answer_callback_query(call.id)
    try:
        import platform
        parts = ["🤖 **Bot Information:**",
                 f"• Python: {platform.python_version()}",
                 f"• Platform: {platform.platform()}",
                 f"• Uptime: {time.strftime('%H:%M:%S', time.gmtime(time.time() - psutil.boot_time()))}",
                 "\n💻 **System Information:**"]
        try:
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage(DATA_DIR)
            parts.append(f"• CPU Usage: {psutil.cpu_percent(interval=1)}%")
            parts.append(f"• Memory: {mem.percent}% used ({mem.used//1024//1024}MB/{mem.total//1024//1024}MB)")
            parts.append(f"• Disk: {disk.percent}% used ({disk.used//1024//1024}MB/{disk.total//1024//1024}MB)")
        except Exception as e:
            parts.append(f"• System stats error: {str(e)}")
        parts += ["\n📊 **Bot Statistics:**",
                  f"• Active Users: {len(active_users)}",
                  f"• Running Scripts: {len(bot_scripts)}",
                  f"• Total Files: {sum(len(f) for f in user_files.values())}",
                  f"• Bot Status: {'🔒 Locked' if bot_locked else '🔓 Unlocked'}"]
        bot.edit_message_text("\n".join(parts), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing system info: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing system info.", show_alert=True)

def bot_performance_callback(call):
    bot.answer_callback_query(call.id)
    try:
        running = len(bot_scripts)
        total = sum(len(f) for f in user_files.values())
        pct = f"{running / total * 100:.1f}%" if total else "N/A"
        parts = ["📈 **Bot Performance Metrics:**",
                 f"• Running Scripts: {running}",
                 f"• Total Scripts: {total}",
                 f"• Uptime Ratio: {running}/{total} ({pct})"]
        try:
            me = psutil.Process()
            parts.append("\n💾 **Resource Usage:**")
            parts.append(f"• Memory: {me.memory_info().rss / 1024 / 1024:.1f} MB")
            parts.append(f"• CPU: {me.cpu_percent(interval=0.5):.1f}%")
        except Exception as e:
            parts.append(f"\n⚠️ Resource stats error: {str(e)}")
        parts += ["\n🗄️ **Database:**",
                  f"• Active Users: {len(active_users)}",
                  f"• Subscriptions: {len(user_subscriptions)}",
                  f"• Banned Users: {len(banned_users)}",
                  f"• Custom Limits: {len(user_limits)}"]
        bot.edit_message_text("\n".join(parts), call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing performance: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing performance.", show_alert=True)

def cleanup_files_callback(call):
    bot.answer_callback_query(call.id, "🧹 Cleaning up temporary files...")
    try:
        cleaned_dirs = cleaned_files = 0
        for user_dir in os.listdir(UPLOAD_BOTS_DIR):
            user_path = os.path.join(UPLOAD_BOTS_DIR, user_dir)
            if not os.path.isdir(user_path): continue
            if not os.listdir(user_path):
                try:
                    os.rmdir(user_path); cleaned_dirs += 1
                except Exception as e:
                    logger.error(f"Error removing empty dir {user_path}: {e}")
            else:
                for fn in os.listdir(user_path):
                    if fn.endswith('.log'):
                        fp = os.path.join(user_path, fn)
                        try:
                            if time.time() - os.path.getmtime(fp) > 7 * 24 * 3600:
                                os.remove(fp); cleaned_files += 1
                        except Exception as e:
                            logger.error(f"Error cleaning log {fp}: {e}")
        bot.edit_message_text(f"🧹 **Cleanup Complete:**\n• Removed empty directories: {cleaned_dirs}\n• Cleared old log files: {cleaned_files}",
                              call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error during cleanup: {e}", exc_info=True)
        bot.edit_message_text(f"❌ Cleanup error: {str(e)}", call.message.chat.id, call.message.message_id)

def install_logs_callback(call):
    bot.answer_callback_query(call.id)
    try:
        logs = db_exec('SELECT user_id, module_name, package_name, status, install_date FROM install_logs ORDER BY install_date DESC LIMIT 20', fetch='all')
        if not logs:
            bot.edit_message_text("📋 **No installation logs found**", call.message.chat.id, call.message.message_id,
                                  reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
            return
        text = "📋 **Recent Installation Logs (Last 20):**\n\n"
        for uid, mod, pkg, status, date in logs:
            icon = "✅" if status == "success" else "❌" if status == "failed" else "⚠️"
            text += f"{icon} `{uid}`: {mod} -> {pkg}\n   📅 {date[:19]}\n\n"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing install logs: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing logs.", show_alert=True)

def admin_install_callback(call):
    bot.answer_callback_query(call.id)
    _logic_admin_install(call.message)

def manage_mandatory_channels_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("📢 Manage Mandatory Channels\nChoose desired action:",
                              call.message.chat.id, call.message.message_id, reply_markup=create_mandatory_channels_menu())
    except Exception as e: logger.error(f"Error showing channel menu: {e}")

def add_mandatory_channel_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "📢 Send channel ID or username (example: @channel_username or -1001234567890)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_add_channel)

def process_add_channel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized."); return
    if (message.text or '').lower() == '/cancel':
        bot.reply_to(message, "❌ Channel addition cancelled."); return
    identifier = message.text.strip()
    try:
        chat = bot.get_chat(identifier)
        channel_id = str(chat.id)
        username = f"@{chat.username}" if chat.username else ""
        try:
            me = bot.get_chat_member(channel_id, bot.get_me().id)
            if me.status not in ['administrator', 'creator']:
                bot.reply_to(message, "❌ Bot is not admin in the channel! Must be promoted first."); return
        except Exception:
            bot.reply_to(message, "❌ Bot is not admin in the channel or cannot access it!"); return
        if save_mandatory_channel(channel_id, username, chat.title, message.from_user.id):
            bot.reply_to(message, f"✅ Mandatory channel added:\n**{chat.title}**\n{username or channel_id}", parse_mode='Markdown')
        else:
            bot.reply_to(message, "❌ Failed to add channel. Try again.")
    except Exception as e:
        logger.error(f"Error adding channel: {e}")
        bot.reply_to(message, f"❌ Error adding channel: {str(e)}")

def remove_mandatory_channel_callback(call):
    if not mandatory_channels:
        bot.answer_callback_query(call.id, "❌ No mandatory channels.", show_alert=True); return
    bot.answer_callback_query(call.id)
    markup = types.InlineKeyboardMarkup()
    for cid, info in mandatory_channels.items():
        markup.add(cbtn(f"🗑️ {info.get('name', 'Unknown')}", callback_data=f'remove_channel_{cid}'))
    markup.add(cbtn("🔙 Back", callback_data='manage_mandatory_channels'))
    try:
        bot.edit_message_text("📢 Choose channel to delete:", call.message.chat.id, call.message.message_id, reply_markup=markup)
    except Exception as e: logger.error(f"Error showing remove channel menu: {e}")

def process_remove_channel(call):
    cid = call.data.replace('remove_channel_', '')
    if cid not in mandatory_channels:
        bot.answer_callback_query(call.id, "❌ Channel not found.", show_alert=True); return
    name = mandatory_channels[cid].get('name', 'Unknown')
    if remove_mandatory_channel_db(cid):
        bot.answer_callback_query(call.id, f"✅ Channel deleted: {name}")
        try:
            bot.edit_message_text(f"✅ Mandatory channel deleted: **{name}**", call.message.chat.id, call.message.message_id,
                                  reply_markup=create_mandatory_channels_menu(), parse_mode='Markdown')
        except Exception as e: logger.error(f"Error updating message after channel removal: {e}")
    else:
        bot.answer_callback_query(call.id, "❌ Failed to delete channel.", show_alert=True)

def list_mandatory_channels_callback(call):
    bot.answer_callback_query(call.id)
    if not mandatory_channels:
        text = "📢 **No mandatory channels currently**"
    else:
        text = "📢 **Mandatory Channels:**\n\n"
        for cid, info in mandatory_channels.items():
            text += f"• **{info.get('name', 'Unknown')}**\n  {info.get('username') or cid}\n\n"
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_mandatory_channels_menu(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error listing channels: {e}")

def check_subscription_status_callback(call):
    user_id = call.from_user.id
    ok, not_joined = check_mandatory_subscription(user_id)
    if ok or user_id in admin_ids:
        bot.answer_callback_query(call.id, "✅ You are subscribed to all required channels!", show_alert=True)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        _logic_send_welcome(call.message)
    else:
        bot.answer_callback_query(call.id, "❌ You haven't joined all required channels yet!", show_alert=True)
        text, mk = create_subscription_check_message(not_joined)
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode='HTML')
        except Exception as e: logger.error(f"Error updating subscription message: {e}")

def _parse_approval(call):
    parts = call.data.split('_')
    if len(parts) < 4:
        return None, None
    return int(parts[2]), '_'.join(parts[3:])

def process_approve_file(call):
    user_id, file_name = _parse_approval(call)
    if user_id is None:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    user_folder = get_user_folder(user_id)
    file_path = os.path.join(user_folder, file_name)
    if not os.path.exists(file_path):
        bot.answer_callback_query(call.id, "❌ File not found.", show_alert=True); return
    ext = os.path.splitext(file_name)[1].lower()
    try:
        if ext == '.js':
            handle_js_file(file_path, user_id, user_folder, file_name, call.message)
        elif ext == '.py':
            handle_py_file(file_path, user_id, user_folder, file_name, call.message)
        bot.answer_callback_query(call.id, "✅ File approved!")
        bot.edit_message_text(f"✅ File `{file_name}` approved for user `{user_id}`",
                              call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        try: bot.send_message(user_id, f"✅ Your file `{file_name}` has been approved and started.", parse_mode='Markdown')
        except Exception as e: logger.error(f"Failed to notify user {user_id}: {e}")
    except Exception as e:
        logger.error(f"Error processing approved file: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "❌ Error processing file.", show_alert=True)

def process_reject_file(call):
    user_id, file_name = _parse_approval(call)
    if user_id is None:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    file_path = os.path.join(get_user_folder(user_id), file_name)
    if os.path.exists(file_path):
        try: os.remove(file_path)
        except Exception as e: logger.error(f"Error deleting rejected file: {e}")
    bot.answer_callback_query(call.id, "❌ File rejected!")
    bot.edit_message_text(f"❌ File `{file_name}` rejected for user `{user_id}`",
                          call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    try: bot.send_message(user_id, f"❌ Your file `{file_name}` has been rejected for security reasons.", parse_mode='Markdown')
    except Exception as e: logger.error(f"Failed to notify user {user_id}: {e}")

def process_approve_zip(call):
    user_id, file_name = _parse_approval(call)
    if user_id is None:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    content = pending_zip_files.get(user_id, {}).get(file_name)
    if content is None:
        bot.answer_callback_query(call.id, "❌ File content not found. Ask user to re-upload.", show_alert=True); return
    user_folder = get_user_folder(user_id)
    temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_approve_")
    try:
        zip_path = os.path.join(temp_dir, file_name)
        with open(zip_path, 'wb') as f:
            f.write(content)
        process_zip_file(zip_path, user_id, user_folder, file_name, call.message, temp_dir)
        pending_zip_files[user_id].pop(file_name, None)
        if not pending_zip_files[user_id]:
            pending_zip_files.pop(user_id, None)
        bot.answer_callback_query(call.id, "✅ Archive approved!")
        bot.edit_message_text(f"✅ Archive `{file_name}` approved for user `{user_id}`",
                              call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        try: bot.send_message(user_id, f"✅ Your archive `{file_name}` has been approved and processed.", parse_mode='Markdown')
        except Exception as e: logger.error(f"Failed to notify user {user_id}: {e}")
    except Exception as e:
        logger.error(f"Error processing approved zip: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "❌ Error processing archive.", show_alert=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def process_reject_zip(call):
    user_id, file_name = _parse_approval(call)
    if user_id is None:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True); return
    if user_id in pending_zip_files:
        pending_zip_files[user_id].pop(file_name, None)
        if not pending_zip_files[user_id]:
            pending_zip_files.pop(user_id, None)
    bot.answer_callback_query(call.id, "❌ Archive rejected!")
    bot.edit_message_text(f"❌ Archive `{file_name}` rejected for user `{user_id}`",
                          call.message.chat.id, call.message.message_id, parse_mode='Markdown')
    try: bot.send_message(user_id, f"❌ Your archive `{file_name}` has been rejected for security reasons.", parse_mode='Markdown')
    except Exception as e: logger.error(f"Failed to notify user {user_id}: {e}")

# =====================================================================
# SHUTDOWN
# =====================================================================
def cleanup():
    logger.warning("Shutdown. Cleaning up processes...")
    for key in list(bot_scripts.keys()):
        if key in bot_scripts:
            kill_process_tree(bot_scripts[key])
    logger.warning("Cleanup finished.")

atexit.register(cleanup)

# =====================================================================
# MAIN
# =====================================================================
if __name__ == '__main__':
    logger.info("=" * 50 + f"\n🤖 Hosting Bot Starting Up...\n🐍 Python: {sys.version.split()[0]}\n"
                f"📊 Data Dir: {DATA_DIR}\n🔑 Owner ID: {OWNER_ID}\n🛡️ Admins: {len(admin_ids)}\n" + "=" * 50)
    keep_alive()
    threading.Thread(target=payment_poller, daemon=True).start()
    logger.info("🚀 Starting polling...")
    while True:
        try:
            bot.infinity_polling(logger_level=logging.INFO, timeout=60, long_polling_timeout=30)
        except requests.exceptions.ReadTimeout:
            logger.warning("Polling ReadTimeout. Restarting in 5s...")
            time.sleep(5)
        except requests.exceptions.ConnectionError as ce:
            logger.error(f"Polling ConnectionError: {ce}. Retrying in 15s...")
            time.sleep(15)
        except Exception as e:
            logger.critical(f"💥 Unrecoverable polling error: {e}", exc_info=True)
            time.sleep(30)
