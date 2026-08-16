from __future__ import annotations
import asyncio
import logging
import time
import uuid
import re
import csv
import io
import os
import random
import string
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Tuple

import aiohttp
import requests
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters
)

from fik_config import (
    BOT_TOKEN, G2BULK_API_KEY, G2BULK_BASE_URL,
    ADMIN_USERNAME, ADMIN_CHAT_ID, UPDATES_CHANNEL, SUPPORT_WEBSITE,
    TELEBIRR_PHONE, MIN_DEPOSIT_BIRR, MIN_WITHDRAW_BIRR,
    EXCHANGE_RATE, MARKUP_PERCENT,
    VERIFY_API_BASE_URL, VERIFY_API_KEY, EXPECTED_RECEIVER_NAME,
    CACHE_TTL, DB_PATH, PROOF_CHANNEL_ID, REPORT_CHANNEL_ID,
    CBE_PHONE, CBE_RECEIVER_NAME
)

TELEBIRR_PHONE = "0911416932"

# ===================================================================
# EMOJI DEFINITIONS
# ===================================================================
ID_CHECK = "5382350120815713040"
ID_CROSS = "5240241223632954241"
ID_CONFIRM = "5857044938755149915"
ID_CANCEL = "5240241223632954241"
ID_BACK = "5391090636961099009"
ID_DEPOSIT = "5224641412787630992"
ID_WITHDRAW = "5987880246865565644"
ID_PROFILE = "5904630315946611415"
ID_ORDER = "5258024802010026053"
ID_HELP = "6305243923056954377"
ID_HOME = "5920332557466997677"
ID_STAR = "5954135079662916434"
ID_PREMIUM = "5789440723292000849"
ID_TELEBIRR = "5796366529855494419"
ID_CBE = "5961054379350955385"
ID_GAME = "6170064612008924065"
ID_MORE = "5397916757333654639"
ID_SUPPORT = "6028346797368283073"
ID_WALLET = "5769126056262898415"
ID_SUCCESS = "6170055790146098906"
ID_FAIL = "5260293700088511294"
ID_INFO = "5936017305585586269"
ID_WARNING = "5447644880824181073"
ID_USER = "5920052658743283381"
ID_CALENDAR = "5039534051816375152"
ID_MONEY = "5224257782013769471"
ID_SETTINGS = ID_INFO
ID_MEGAPHONE = ID_MORE
ID_ADD = ID_MORE
ID_LIST = ID_ORDER
ID_DELETE = ID_CANCEL
ID_TOGGLE = ID_INFO
ID_BAN = ID_CROSS
ID_UNBAN = ID_CHECK
ID_SEARCH = ID_ORDER
ID_CLOCK = ID_CALENDAR
ID_MAIL = ID_SUPPORT

def emoji_tag(emoji_id: str, fallback: str) -> str:
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'

EMOJI_CHECK = emoji_tag(ID_CHECK, "✅")
EMOJI_CROSS = emoji_tag(ID_CROSS, "❌")
EMOJI_CONFIRM = emoji_tag(ID_CONFIRM, "✔️")
EMOJI_CANCEL = emoji_tag(ID_CANCEL, "✖️")
EMOJI_BACK = emoji_tag(ID_BACK, "🔙")
EMOJI_DEPOSIT = emoji_tag(ID_DEPOSIT, "💰")
EMOJI_WITHDRAW = emoji_tag(ID_WITHDRAW, "💸")
EMOJI_PROFILE = emoji_tag(ID_PROFILE, "👤")
EMOJI_ORDER = emoji_tag(ID_ORDER, "📦")
EMOJI_HELP = emoji_tag(ID_HELP, "❓")
EMOJI_HOME = emoji_tag(ID_HOME, "🏠")
EMOJI_STAR = emoji_tag(ID_STAR, "⭐")
EMOJI_PREMIUM = emoji_tag(ID_PREMIUM, "💎")
EMOJI_TELEBIRR = emoji_tag(ID_TELEBIRR, "📱")
EMOJI_CBE = emoji_tag(ID_CBE, "🏦")
EMOJI_GAME = emoji_tag(ID_GAME, "🎮")
EMOJI_MORE = emoji_tag(ID_MORE, "➕")
EMOJI_SUPPORT = emoji_tag(ID_SUPPORT, "💬")
EMOJI_WALLET = emoji_tag(ID_WALLET, "👛")
EMOJI_SUCCESS = emoji_tag(ID_SUCCESS, "✅")
EMOJI_FAIL = emoji_tag(ID_FAIL, "❌")
EMOJI_INFO = emoji_tag(ID_INFO, "ℹ️")
EMOJI_WARNING = emoji_tag(ID_WARNING, "⚠️")
EMOJI_USER = emoji_tag(ID_USER, "👤")
EMOJI_CALENDAR = emoji_tag(ID_CALENDAR, "📅")
EMOJI_MONEY = emoji_tag(ID_MONEY, "💵")
EMOJI_BAN = emoji_tag(ID_BAN, "🚫")
EMOJI_UNBAN = emoji_tag(ID_UNBAN, "✅")
EMOJI_TOGGLE = emoji_tag(ID_TOGGLE, "🔄")
EMOJI_SETTINGS = emoji_tag(ID_SETTINGS, "⚙️")
EMOJI_MEGAPHONE = emoji_tag(ID_MEGAPHONE, "📢")
EMOJI_ADD = emoji_tag(ID_ADD, "➕")
EMOJI_LIST = emoji_tag(ID_LIST, "📋")
EMOJI_DELETE = emoji_tag(ID_DELETE, "🗑️")
EMOJI_CLOCK = emoji_tag(ID_CLOCK, "⏰")
EMOJI_MAIL = emoji_tag(ID_MAIL, "📧")
EMOJI_SEARCH = emoji_tag(ID_SEARCH, "🔍")

# ===================================================================
# CONFIGURATION
# ===================================================================
NOTICE_CHANNEL_ID = REPORT_CHANNEL_ID

if isinstance(ADMIN_CHAT_ID, int):
    ADMIN_CHAT_IDS = [ADMIN_CHAT_ID]
else:
    ADMIN_CHAT_IDS = list(ADMIN_CHAT_ID) if ADMIN_CHAT_ID else []

REPORT_CHAT_ID = REPORT_CHANNEL_ID if REPORT_CHANNEL_ID else PROOF_CHANNEL_ID

MAINTENANCE_MODE = False
WITHDRAWAL_FEE_PERCENT = 0.0
MAX_DEPOSIT_LIMIT = 100000
MAX_WITHDRAW_LIMIT = 50000
MAX_DAILY_ORDERS = 50
REPORT_EVENTS = True
DEFAULT_MARKUP = MARKUP_PERCENT

TELEGRAM_STARS_MARKUP = 0.0
TELEGRAM_PREMIUM_MARKUP = 0.0

ADMIN_PASSWORD = "EXYNOS39@#$%&*HSSH671S"
REFERRAL_REWARD = 2.0
MAX_TXN_AGE_MINUTES = 15

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("G2BulkResellerBot")

# ---------- Channel membership ----------
async def check_channel_membership(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user_id = update.effective_user.id
    channels = []
    if PROOF_CHANNEL_ID:
        channels.append(("Proof Channel", PROOF_CHANNEL_ID))
    if NOTICE_CHANNEL_ID and NOTICE_CHANNEL_ID != PROOF_CHANNEL_ID:
        channels.append(("Notice Channel", NOTICE_CHANNEL_ID))
    if not channels:
        return True
    missing = []
    for name, channel_id in channels:
        try:
            member = await context.bot.get_chat_member(chat_id=channel_id, user_id=user_id)
            if member.status not in ["member", "administrator", "creator"]:
                missing.append((name, channel_id))
        except Exception as e:
            logger.warning(f"Could not check membership for {name} (ID {channel_id}): {e}")
            missing.append((name, channel_id))
    if not missing:
        return True
    msg = f"{EMOJI_WARNING} <b>You must join the following channels to use this bot:</b>\n\n"
    for name, channel_id in missing:
        invite_link = None
        try:
            invite_link = await context.bot.create_chat_invite_link(
                chat_id=channel_id, member_limit=1
            )
            link_text = invite_link.invite_link
        except Exception:
            try:
                chat = await context.bot.get_chat(channel_id)
                if chat.username:
                    link_text = f"https://t.me/{chat.username}"
                else:
                    link_text = f"Channel ID: {channel_id}"
            except:
                link_text = f"Channel ID: {channel_id}"
        msg += f"• <b>{name}</b>: <a href='{link_text}'>Join here</a>\n"
    msg += "\nAfter joining, restart the bot or type /start again."
    if update.message:
        await update.message.reply_text(msg, parse_mode="HTML")
    elif update.callback_query:
        await update.callback_query.answer("Please join the required channels first.", show_alert=True)
        await update.callback_query.message.reply_text(msg, parse_mode="HTML")
    return False

# ---------- Utility functions ----------
def api_price_to_birr(api_price: float, markup_amount: float = 0.0) -> float:
    return api_price * EXCHANGE_RATE + markup_amount

def parse_amount(s: str) -> Optional[int]:
    s = s.strip().lower().replace(',', '')
    if s.endswith('k'):
        try:
            return int(float(s[:-1]) * 1000)
        except ValueError:
            return None
    try:
        return int(float(s))
    except ValueError:
        return None

def parse_telegram_name(name: str) -> Optional[Tuple[str, int]]:
    s = name.lower().strip()
    stars_match = re.search(r'(\S+)\s*stars?', s)
    if stars_match:
        amount_str = stars_match.group(1)
        amount = parse_amount(amount_str)
        if amount is not None:
            return ("stars", amount)
    premium_match = re.search(r'(\S+)\s*(?:months?|month|year|yr)\s*premium', s)
    if premium_match:
        amount_str = premium_match.group(1)
        amount = parse_amount(amount_str)
        if amount is not None:
            if 'year' in s or 'yr' in s:
                amount *= 12
            return ("premium", amount)
    return None

def format_telegram_display(name: str, birr_price: float) -> str:
    parsed = parse_telegram_name(name)
    if parsed:
        type_, amount = parsed
        if type_ == "stars":
            return f"{amount} stars - {int(birr_price)}ETB"
        elif type_ == "premium":
            return f"{amount} Months premium - {int(birr_price)}ETB"
    return f"{name} - {int(birr_price)}ETB"

def get_clean_telegram_name(name: str) -> str:
    parsed = parse_telegram_name(name)
    if parsed:
        type_, amount = parsed
        if type_ == "stars":
            return f"{amount} stars"
        elif type_ == "premium":
            return f"{amount} Months premium"
    return name

def extract_last4(account: str) -> str:
    if not account:
        return ""
    digits = re.sub(r'\D', '', account)
    if len(digits) >= 4:
        return digits[-4:]
    return digits

def format_deposit_id(dep_id: int) -> str:
    return f"EX{dep_id + 100}"

def format_withdrawal_id(wth_id: str) -> str:
    if wth_id.startswith("WTH-"):
        return wth_id
    if wth_id.isdigit():
        return f"EX{int(wth_id) + 200}"
    return wth_id

def parse_formatted_id(formatted: str) -> Optional[str]:
    m = re.fullmatch(r"EX(\d+)", formatted.strip().upper())
    if not m:
        return None
    num = int(m.group(1))
    if 101 <= num <= 199:
        return str(num - 100)
    elif 201 <= num <= 299:
        return str(num - 200)
    return None

def generate_withdrawal_id() -> str:
    """Generate ID like WTH-MSSYOOPB-9799"""
    random_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    numeric_part = str(int(time.time() * 1000) % 10000)  # last 4 digits of timestamp
    return f"WTH-{random_part}-{numeric_part}"

async def report_event(context: ContextTypes.DEFAULT_TYPE, text: str, parse_mode="HTML"):
    if not REPORT_EVENTS or not REPORT_CHAT_ID:
        return
    try:
        await context.bot.send_message(chat_id=REPORT_CHAT_ID, text=text, parse_mode=parse_mode)
    except Exception as e:
        logger.error(f"Failed to send report: {e}")

# ---------- Payment verification ----------
async def verify_payment(reference: str, method: str = "telebirr") -> Optional[Dict[str, Any]]:
    url = f"{VERIFY_API_BASE_URL}/verify"
    headers = {"Content-Type": "application/json", "x-api-key": VERIFY_API_KEY}
    payload = {"reference": reference}
    timeout = aiohttp.ClientTimeout(total=60, connect=15, sock_read=30)
    for attempt in range(3):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=timeout) as resp:
                    logger.info(f"Verification attempt {attempt+1} -> status {resp.status}")
                    if resp.status != 200:
                        if attempt < 2:
                            await asyncio.sleep(2 ** (attempt + 1))
                            continue
                        return None
                    data = await resp.json()
                    logger.info(f"API response: {data}")
                    amount = None
                    receiver_name = ""
                    payment_date = None
                    txn_ref = None
                    receiver_account = None
                    inner = data.get("data", {})
                    if inner:
                        amount_str = inner.get("settledAmount") or inner.get("amount") or inner.get("Amount")
                        if amount_str:
                            match = re.search(r'[\d,.]+', str(amount_str))
                            if match:
                                amount = float(match.group().replace(',', ''))
                        receiver_name = inner.get("receiverName") or inner.get("receiver") or ""
                        payment_date = inner.get("paymentDate") or inner.get("transactionDate") or inner.get("date") or ""
                        txn_ref = inner.get("transactionNumber") or inner.get("reference") or reference
                        receiver_account = inner.get("receiverAccount") or inner.get("creditedPartyAccount") or inner.get("receiver")
                    else:
                        amount_str = data.get("amount") or data.get("Amount") or data.get("settledAmount")
                        if amount_str is not None:
                            match = re.search(r'[\d,.]+', str(amount_str))
                            if match:
                                amount = float(match.group().replace(',', ''))
                        receiver_name = data.get("receiver") or data.get("receiverName") or ""
                        payment_date = data.get("date") or data.get("paymentDate") or data.get("transactionDate") or ""
                        txn_ref = data.get("reference") or data.get("transactionNumber") or reference
                        receiver_account = data.get("receiverAccount") or data.get("creditedPartyAccount") or data.get("receiver")
                    if amount is None:
                        return None
                    expected_account = TELEBIRR_PHONE if method == "telebirr" else CBE_PHONE
                    if expected_account and receiver_account:
                        if extract_last4(receiver_account) != extract_last4(expected_account):
                            logger.warning(f"Receiver account mismatch: {receiver_account} vs expected {expected_account}")
                            return None
                    expected_name = EXPECTED_RECEIVER_NAME if method == "telebirr" else CBE_RECEIVER_NAME
                    if expected_name and receiver_name:
                        if receiver_name.strip().upper() != expected_name.strip().upper():
                            logger.warning(f"Receiver name mismatch: {receiver_name} vs expected {expected_name}")
                            return None
                    if payment_date:
                        try:
                            for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%d-%m-%Y %H:%M:%S"):
                                try:
                                    txn_dt = datetime.strptime(payment_date, fmt)
                                    break
                                except ValueError:
                                    continue
                            else:
                                txn_dt = None
                            if txn_dt:
                                txn_dt = txn_dt.replace(tzinfo=timezone.utc)
                                now = datetime.now(timezone.utc)
                                age = now - txn_dt
                                if age > timedelta(minutes=MAX_TXN_AGE_MINUTES):
                                    logger.info(f"Transaction too old: {age.total_seconds()/60:.1f} min")
                                    return None
                        except Exception as e:
                            logger.warning(f"Could not parse date {payment_date}: {e}")
                    return {
                        "amount": amount,
                        "receiver_name": receiver_name,
                        "payment_date": payment_date,
                        "reference": txn_ref or reference,
                        "receiver_account": receiver_account
                    }
        except Exception as e:
            logger.error(f"Verification attempt {attempt+1} error: {e}", exc_info=True)
            if attempt < 2:
                await asyncio.sleep(2 ** (attempt + 1))
            else:
                return None
    return None

# ===================================================================
# FIRESTORE DATABASE (REST) – FULLY FIXED
# ===================================================================
class FirestoreDatabase:
    def __init__(self):
        self.project_id = "calcium-medium-1zp2g"
        self.database_id = "ai-studio-remixuntitled-f88a34da-8ff4-4244-ac0c-da9284afc9f5"
        self.api_key = "AIzaSyBLNq9vnIB_K5YJhWnaGiSy6KXOzXto_mk"
        self.base_url = f"https://firestore.googleapis.com/v1/projects/{self.project_id}/databases/{self.database_id}/documents"

    def _parse_doc(self, data):
        if not data or 'fields' not in data:
            return None
        parsed = {}
        for key, val in data['fields'].items():
            if 'stringValue' in val:
                parsed[key] = val['stringValue']
            elif 'doubleValue' in val:
                parsed[key] = float(val['doubleValue'])
            elif 'integerValue' in val:
                parsed[key] = int(val['integerValue'])
            elif 'booleanValue' in val:
                parsed[key] = val['booleanValue']
            elif 'timestampValue' in val:
                parsed[key] = val['timestampValue']
            elif 'nullValue' in val:
                parsed[key] = None
        return parsed

    def _request(self, method, path, data=None, params=None):
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            qs = "&".join([f"{k}={v}" for k, v in params.items()])
            url += f"?{qs}"
        else:
            url += f"?key={self.api_key}"
        headers = {"Content-Type": "application/json"}
        try:
            if method == "GET":
                resp = requests.get(url, headers=headers)
            elif method == "POST":
                resp = requests.post(url, json=data, headers=headers)
            elif method == "PATCH":
                resp = requests.patch(url, json=data, headers=headers)
            elif method == "DELETE":
                resp = requests.delete(url, headers=headers)
            else:
                return None
            if resp.status_code in (200, 201):
                return resp.json()
            else:
                logger.error(f"Firestore REST error {resp.status_code}: {resp.text}")
                return None
        except Exception as e:
            logger.error(f"Firestore request failed: {e}")
            return None

    async def _run_sync(self, func, *args, **kwargs):
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, func, *args, **kwargs)

    # ---------- Users ----------
    async def add_user(self, telegram_id: int, username: Optional[str], first_name: str):
        path = f"users/{telegram_id}"
        payload = {
            "fields": {
                "telegram_id": {"stringValue": str(telegram_id)},
                "username": {"stringValue": username or ""},
                "first_name": {"stringValue": first_name or ""},
                "balance": {"doubleValue": 0.0},
                "referral_balance": {"doubleValue": 0.0},
                "banned": {"integerValue": "0"},
                "daily_order_count": {"integerValue": "0"},
                "last_order_date": {"stringValue": ""},
                "registered_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        params = {"updateMask.fieldPaths": ",".join(payload["fields"].keys())}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def get_user(self, telegram_id: int) -> Dict[str, Any]:
        path = f"users/{telegram_id}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            return self._parse_doc(result) or {}
        return {}

    async def ban_user(self, telegram_id: int):
        path = f"users/{telegram_id}"
        payload = {"fields": {"banned": {"integerValue": "1"}}}
        params = {"updateMask.fieldPaths": "banned"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def unban_user(self, telegram_id: int):
        path = f"users/{telegram_id}"
        payload = {"fields": {"banned": {"integerValue": "0"}}}
        params = {"updateMask.fieldPaths": "banned"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def is_banned(self, telegram_id: int) -> bool:
        user = await self.get_user(telegram_id)
        return user.get("banned", "0") == "1"

    async def set_balance(self, telegram_id: int, amount: float):
        path = f"users/{telegram_id}"
        payload = {"fields": {"balance": {"doubleValue": float(amount)}}}
        params = {"updateMask.fieldPaths": "balance"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def get_all_users(self) -> List[int]:
        path = "users"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        users = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("banned") == "0":
                doc_id = doc["name"].split("/")[-1]
                users.append(int(doc_id))
        return users

    async def update_balance(self, telegram_id: int, amount: float):
        user = await self.get_user(telegram_id)
        current = float(user.get("balance", 0.0))
        new_bal = current + amount
        await self.set_balance(telegram_id, new_bal)

    async def get_referral_balance(self, telegram_id: int) -> float:
        user = await self.get_user(telegram_id)
        return float(user.get("referral_balance", 0.0))

    async def update_referral_balance(self, telegram_id: int, amount: float):
        user = await self.get_user(telegram_id)
        current = float(user.get("referral_balance", 0.0))
        new = current + amount
        path = f"users/{telegram_id}"
        payload = {"fields": {"referral_balance": {"doubleValue": float(new)}}}
        params = {"updateMask.fieldPaths": "referral_balance"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def can_place_order(self, user_id: int) -> bool:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        user = await self.get_user(user_id)
        if not user:
            return True
        last_date = user.get("last_order_date", "")
        if last_date != today:
            path = f"users/{user_id}"
            payload = {
                "fields": {
                    "daily_order_count": {"integerValue": "0"},
                    "last_order_date": {"stringValue": today}
                }
            }
            params = {"updateMask.fieldPaths": "daily_order_count,last_order_date"}
            await self._run_sync(self._request, "PATCH", path, payload, params)
            return True
        return int(user.get("daily_order_count", 0)) < MAX_DAILY_ORDERS

    async def increment_order_count(self, user_id: int):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        user = await self.get_user(user_id)
        count = int(user.get("daily_order_count", 0)) + 1
        path = f"users/{user_id}"
        payload = {
            "fields": {
                "daily_order_count": {"integerValue": str(count)},
                "last_order_date": {"stringValue": today}
            }
        }
        params = {"updateMask.fieldPaths": "daily_order_count,last_order_date"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def get_username(self, telegram_id: int) -> Optional[str]:
        user = await self.get_user(telegram_id)
        return user.get("username")

    async def get_user_profile(self, telegram_id: int) -> Dict[str, Any]:
        user = await self.get_user(telegram_id)
        if not user:
            return {}
        orders = await self.get_user_orders(telegram_id, limit=100)
        total_orders = len(orders)
        total_spent = sum(float(o.get("charged_price", 0.0)) for o in orders)
        return {
            "telegram_id": int(user.get("telegram_id", 0)),
            "username": user.get("username"),
            "first_name": user.get("first_name"),
            "balance": float(user.get("balance", 0.0)),
            "referral_balance": float(user.get("referral_balance", 0.0)),
            "banned": int(user.get("banned", 0)),
            "registered_at": user.get("registered_at"),
            "total_orders": total_orders,
            "total_spent": total_spent
        }

    # ---------- Deposits ----------
    async def create_deposit(self, user_id: int, method: str, amount: float, currency: str, proof_file_id: str) -> int:
        path = "deposits"
        payload = {
            "fields": {
                "user_id": {"stringValue": str(user_id)},
                "method": {"stringValue": method},
                "amount": {"doubleValue": float(amount)},
                "currency": {"stringValue": currency},
                "proof_file_id": {"stringValue": proof_file_id},
                "status": {"stringValue": "pending"},
                "admin_note": {"stringValue": ""},
                "created_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
                "resolved_at": {"stringValue": ""},
                "balance_added": {"stringValue": "false"},
                "user_notified": {"stringValue": "false"}
            }
        }
        result = await self._run_sync(self._request, "POST", path, payload)
        if result and "name" in result:
            doc_id = result["name"].split("/")[-1]
            return int(doc_id) if doc_id.isdigit() else 0
        return 0

    async def get_pending_deposits(self) -> List[Dict[str, Any]]:
        path = "deposits"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        pending = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("status") == "pending":
                data["id"] = int(doc["name"].split("/")[-1])
                pending.append(data)
        return pending

    async def get_deposit_by_id(self, deposit_id: int) -> Dict[str, Any]:
        path = f"deposits/{deposit_id}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            return self._parse_doc(result) or {}
        return {}

    async def approve_deposit(self, deposit_id: int, admin_note: str = ""):
        deposit = await self.get_deposit_by_id(deposit_id)
        if not deposit or deposit.get("status") != "pending":
            return False
        path = f"deposits/{deposit_id}"
        payload = {
            "fields": {
                "status": {"stringValue": "approved"},
                "admin_note": {"stringValue": admin_note or deposit.get("admin_note", "")},
                "resolved_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
                "balance_added": {"stringValue": "true"},
                "user_notified": {"stringValue": "true"}
            }
        }
        params = {"updateMask.fieldPaths": "status,admin_note,resolved_at,balance_added,user_notified"}
        await self._run_sync(self._request, "PATCH", path, payload, params)
        await self.update_balance(int(deposit["user_id"]), float(deposit["amount"]))
        return True

    async def reject_deposit(self, deposit_id: int, reason: str = ""):
        deposit = await self.get_deposit_by_id(deposit_id)
        if not deposit or deposit.get("status") != "pending":
            return False
        path = f"deposits/{deposit_id}"
        payload = {
            "fields": {
                "status": {"stringValue": "rejected"},
                "admin_note": {"stringValue": reason or deposit.get("admin_note", "")},
                "resolved_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
                "user_notified": {"stringValue": "true"}
            }
        }
        params = {"updateMask.fieldPaths": "status,admin_note,resolved_at,user_notified"}
        await self._run_sync(self._request, "PATCH", path, payload, params)
        return True

    # ---------- Withdrawals ----------
    async def create_withdrawal(self, user_id: int, method: str, amount: float, currency: str, account: str, nickname: str, fee: float = 0) -> str:
        withdrawal_id = generate_withdrawal_id()
        path = f"withdrawals/{withdrawal_id}"
        payload = {
            "fields": {
                "user_id": {"stringValue": str(user_id)},
                "method": {"stringValue": method},
                "amount": {"integerValue": str(int(amount))},
                "currency": {"stringValue": currency},
                "account": {"stringValue": account},
                "nickname": {"stringValue": nickname},
                "fee": {"integerValue": str(int(fee))},
                "status": {"stringValue": "PENDING"},
                "admin_note": {"stringValue": ""},
                "admin_notified": {"stringValue": "false"},
                "user_notified": {"stringValue": "false"},
                "refunded": {"stringValue": "false"},
                "created_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
                "resolved_at": {"stringValue": ""}
            }
        }
        await self._run_sync(self._request, "PATCH", path, payload)
        await self.update_balance(user_id, -amount)
        return withdrawal_id

    async def get_pending_withdrawals(self) -> List[Dict[str, Any]]:
        path = "withdrawals"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        pending = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data:
                data["id"] = doc["name"].split("/")[-1]
                status = data.get("status", "").upper()
                if status == "PENDING":
                    pending.append(data)
        return pending

    async def get_unnotified_pending_withdrawals(self) -> List[Dict[str, Any]]:
        all_pending = await self.get_pending_withdrawals()
        logger.info(f"📊 Found {len(all_pending)} total pending withdrawals")
        unnotified = []
        for w in all_pending:
            notified = w.get("admin_notified", "false").lower()
            if notified == "false":
                unnotified.append(w)
        logger.info(f"📨 Of those, {len(unnotified)} are unnotified")
        return unnotified

    async def mark_withdrawal_notified(self, withdrawal_id: str):
        path = f"withdrawals/{withdrawal_id}"
        payload = {"fields": {"admin_notified": {"stringValue": "true"}}}
        params = {"updateMask.fieldPaths": "admin_notified"}
        await self._run_sync(self._request, "PATCH", path, payload, params)

    async def get_withdrawal_by_id(self, withdrawal_id: str) -> Dict[str, Any]:
        path = f"withdrawals/{withdrawal_id}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            data = self._parse_doc(result) or {}
            data["id"] = withdrawal_id
            return data
        return {}

    async def approve_withdrawal(self, withdrawal_id: str, admin_note: str = "", admin_id: Optional[int] = None):
        w = await self.get_withdrawal_by_id(withdrawal_id)
        if not w or w.get("status") != "PENDING":
            return False
        path = f"withdrawals/{withdrawal_id}"
        fields = {
            "status": {"stringValue": "APPROVED"},
            "admin_note": {"stringValue": admin_note or w.get("admin_note", "")},
            "resolved_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
            "user_notified": {"stringValue": "true"}
        }
        if admin_id:
            fields["admin_id"] = {"stringValue": str(admin_id)}
        payload = {"fields": fields}
        params = {"updateMask.fieldPaths": ",".join(fields.keys())}
        await self._run_sync(self._request, "PATCH", path, payload, params)
        return True

    async def reject_withdrawal(self, withdrawal_id: str, reason: str = "", admin_id: Optional[int] = None):
        w = await self.get_withdrawal_by_id(withdrawal_id)
        if not w or w.get("status") != "PENDING":
            return False
        path = f"withdrawals/{withdrawal_id}"
        fields = {
            "status": {"stringValue": "REJECTED"},
            "admin_note": {"stringValue": reason or w.get("admin_note", "")},
            "resolved_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
            "user_notified": {"stringValue": "true"},
            "refunded": {"stringValue": "true"}
        }
        if admin_id:
            fields["admin_id"] = {"stringValue": str(admin_id)}
        payload = {"fields": fields}
        params = {"updateMask.fieldPaths": ",".join(fields.keys())}
        await self._run_sync(self._request, "PATCH", path, payload, params)
        await self.update_balance(int(w["user_id"]), float(w["amount"]))
        return True

    # ---------- Orders ----------
    async def create_order(self, telegram_id: int, order_id: str, status: str, game: str, service: str,
                           player_id: str, nickname: str, package_name: str, api_price: float,
                           charged_price: float, markup: float, api_response: str):
        path = "orders"
        payload = {
            "fields": {
                "telegram_id": {"stringValue": str(telegram_id)},
                "order_id": {"stringValue": order_id},
                "status": {"stringValue": status},
                "game": {"stringValue": game},
                "service": {"stringValue": service},
                "player_id": {"stringValue": player_id},
                "nickname": {"stringValue": nickname},
                "package_name": {"stringValue": package_name},
                "api_price": {"doubleValue": float(api_price)},
                "charged_price": {"doubleValue": float(charged_price)},
                "markup_percent": {"doubleValue": float(markup)},
                "api_response": {"stringValue": api_response},
                "created_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        await self._run_sync(self._request, "POST", path, payload)

    async def get_user_orders(self, telegram_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        path = "orders"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        orders = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("telegram_id") == str(telegram_id):
                orders.append(data)
        orders.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return orders[:limit]

    async def get_order_by_id(self, order_id: str) -> Optional[Dict[str, Any]]:
        path = "orders"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return None
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("order_id") == order_id:
                return data
        return None

    async def get_order_by_numeric_id(self, numeric_id: int) -> Optional[Dict[str, Any]]:
        path = f"orders/{numeric_id}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            return self._parse_doc(result) or None
        return None

    # ---------- Referrals ----------
    async def create_referral(self, referrer_id: int, referred_id: int) -> bool:
        path = f"referrals/{referred_id}"
        existing = await self._run_sync(self._request, "GET", path)
        if existing is not None:
            return False
        payload = {
            "fields": {
                "referrer_id": {"stringValue": str(referrer_id)},
                "referred_id": {"stringValue": str(referred_id)},
                "status": {"stringValue": "completed"},
                "reward_given": {"integerValue": "1"},
                "reward_amount": {"doubleValue": float(REFERRAL_REWARD)},
                "created_at": {"stringValue": datetime.now(timezone.utc).isoformat()},
                "rewarded_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        try:
            await self._run_sync(self._request, "PATCH", path, payload)
            await self.update_balance(referrer_id, REFERRAL_REWARD)
            await self.update_referral_balance(referrer_id, REFERRAL_REWARD)
            return True
        except Exception:
            return False

    async def get_referral_stats(self, user_id: int) -> Tuple[int, int, float]:
        path = "referrals"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return 0, 0, 0.0
        total = 0
        rewarded = 0
        total_reward = 0.0
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("referrer_id") == str(user_id):
                total += 1
                if data.get("reward_given") == "1":
                    rewarded += 1
                    total_reward += float(data.get("reward_amount", 0.0))
        return total, rewarded, total_reward

    async def get_referral_list(self, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        path = "referrals"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        refs = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data and data.get("referrer_id") == str(user_id):
                refs.append(data)
        refs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return refs[:limit]

    # ---------- Promo Codes ----------
    async def create_promo_code(self, code: str, amount: float, max_uses: int = 1, expires_days: int = 365, user_restricted_id: int = 0) -> bool:
        path = f"promo_codes/{code.upper()}"
        expires_at = (datetime.now(timezone.utc) + timedelta(days=expires_days)).isoformat()
        payload = {
            "fields": {
                "amount": {"doubleValue": float(amount)},
                "max_uses": {"integerValue": str(max_uses)},
                "used_count": {"integerValue": "0"},
                "expires_at": {"stringValue": expires_at},
                "user_restricted_id": {"integerValue": str(user_restricted_id)}
            }
        }
        try:
            await self._run_sync(self._request, "PATCH", path, payload)
            return True
        except Exception:
            return False

    async def get_promo_code(self, code: str) -> Optional[Dict[str, Any]]:
        path = f"promo_codes/{code.upper()}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            data = self._parse_doc(result) or {}
            data["code"] = code.upper()
            return data
        return None

    async def has_user_used_code(self, code: str, user_id: int) -> bool:
        path = f"promo_code_uses/{code.upper()}_{user_id}"
        result = await self._run_sync(self._request, "GET", path)
        return result is not None

    async def record_promo_code_use(self, code: str, user_id: int):
        path = f"promo_code_uses/{code.upper()}_{user_id}"
        payload = {
            "fields": {
                "code": {"stringValue": code.upper()},
                "user_id": {"stringValue": str(user_id)},
                "used_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        await self._run_sync(self._request, "PATCH", path, payload)

    async def use_promo_code(self, code: str, user_id: int) -> Tuple[bool, float, str]:
        promo = await self.get_promo_code(code)
        if not promo:
            return False, 0.0, "Invalid code."
        if int(promo.get("used_count", 0)) >= int(promo.get("max_uses", 0)):
            return False, 0.0, "Code already fully used."
        if promo.get("expires_at") and datetime.now(timezone.utc) > datetime.fromisoformat(promo["expires_at"]):
            return False, 0.0, "Code expired."
        if int(promo.get("user_restricted_id", 0)) and int(promo.get("user_restricted_id")) != user_id:
            return False, 0.0, "This code is not for you."
        if await self.has_user_used_code(code, user_id):
            return False, 0.0, "You have already redeemed this code."
        path_code = f"promo_codes/{code.upper()}"
        new_count = int(promo.get("used_count", 0)) + 1
        payload = {"fields": {"used_count": {"integerValue": str(new_count)}}}
        params = {"updateMask.fieldPaths": "used_count"}
        await self._run_sync(self._request, "PATCH", path_code, payload, params)
        await self.record_promo_code_use(code, user_id)
        return True, float(promo.get("amount", 0.0)), ""

    async def delete_promo_code(self, code: str):
        path = f"promo_codes/{code.upper()}"
        await self._run_sync(self._request, "DELETE", path)

    async def list_promo_codes(self) -> List[Dict[str, Any]]:
        path = "promo_codes"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        codes = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data:
                data["code"] = doc["name"].split("/")[-1]
                codes.append(data)
        return codes

    # ---------- Settings ----------
    async def load_settings(self):
        global MAINTENANCE_MODE, WITHDRAWAL_FEE_PERCENT, MAX_DEPOSIT_LIMIT
        global MAX_WITHDRAW_LIMIT, MAX_DAILY_ORDERS, REPORT_EVENTS
        global TELEGRAM_STARS_MARKUP, TELEGRAM_PREMIUM_MARKUP
        path = "settings"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if not data:
                continue
            key = doc["name"].split("/")[-1]
            val = data.get("value")
            if key == "maintenance_mode":
                MAINTENANCE_MODE = val == "1"
            elif key == "withdrawal_fee_percent":
                WITHDRAWAL_FEE_PERCENT = float(val)
            elif key == "max_deposit_limit":
                MAX_DEPOSIT_LIMIT = float(val)
            elif key == "max_withdraw_limit":
                MAX_WITHDRAW_LIMIT = float(val)
            elif key == "max_daily_orders":
                MAX_DAILY_ORDERS = int(val)
            elif key == "report_events":
                REPORT_EVENTS = val == "1"
            elif key == "telegram_stars_markup":
                TELEGRAM_STARS_MARKUP = float(val)
            elif key == "telegram_premium_markup":
                TELEGRAM_PREMIUM_MARKUP = float(val)

    async def save_setting(self, key: str, value: str):
        path = f"settings/{key}"
        payload = {"fields": {"value": {"stringValue": value}}}
        await self._run_sync(self._request, "PATCH", path, payload)
        await self.load_settings()

    async def get_telegram_stars_markup(self) -> float:
        return TELEGRAM_STARS_MARKUP

    async def get_telegram_premium_markup(self) -> float:
        return TELEGRAM_PREMIUM_MARKUP

    # ---------- Game Config ----------
    async def get_game_markup(self, game_code: str) -> float:
        path = f"game_config/{game_code}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            data = self._parse_doc(result)
            return float(data.get("markup_percent", 0.0))
        return 0.0

    async def set_game_markup(self, game_code: str, markup: float):
        path = f"game_config/{game_code}"
        payload = {"fields": {"markup_percent": {"doubleValue": float(markup)}}}
        await self._run_sync(self._request, "PATCH", path, payload)

    # ---------- Product Price Overrides ----------
    async def get_product_price_override(self, product_id: str) -> Optional[float]:
        path = f"product_prices/{product_id}"
        result = await self._run_sync(self._request, "GET", path)
        if result:
            data = self._parse_doc(result)
            return float(data.get("price_override")) if data.get("price_override") is not None else None
        return None

    async def set_product_price_override(self, product_id: str, price: Optional[float], type: str = "stars"):
        path = f"product_prices/{product_id}"
        if price is None or price <= 0:
            await self._run_sync(self._request, "DELETE", path)
        else:
            payload = {
                "fields": {
                    "game_code": {"stringValue": "Telegram"},
                    "type": {"stringValue": type},
                    "price_override": {"doubleValue": float(price)},
                    "updated_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
                }
            }
            await self._run_sync(self._request, "PATCH", path, payload)

    async def get_all_product_overrides(self) -> List[Dict[str, Any]]:
        path = "product_prices"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        overrides = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if data:
                overrides.append(data)
        return overrides

    # ---------- New: Store computed price for web ----------
    async def update_product_price(self, product_id: str, price_etb: float, product_type: str = "stars"):
        """Store the current ETB price for a product so the web can read it."""
        path = f"product_prices/{product_id}"
        payload = {
            "fields": {
                "game_code": {"stringValue": "Telegram"},
                "type": {"stringValue": product_type},
                "computed_price_etb": {"doubleValue": float(price_etb)},
                "updated_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        await self._run_sync(self._request, "PATCH", path, payload)

    # ---------- Used Transactions ----------
    async def is_transaction_used(self, transaction_id: str) -> bool:
        path = f"used_transactions/{transaction_id.upper()}"
        result = await self._run_sync(self._request, "GET", path)
        return result is not None

    async def record_transaction_use(self, transaction_id: str, user_id: int, amount: float):
        path = f"used_transactions/{transaction_id.upper()}"
        payload = {
            "fields": {
                "user_id": {"stringValue": str(user_id)},
                "amount": {"doubleValue": float(amount)},
                "created_at": {"stringValue": datetime.now(timezone.utc).isoformat()}
            }
        }
        await self._run_sync(self._request, "PATCH", path, payload)

    # ---------- Dashboard Stats ----------
    async def get_dashboard_stats(self) -> Dict[str, int]:
        users = await self.get_all_users()
        total_users = len(users)
        deposits_all = await self._run_sync(self._request, "GET", "deposits")
        total_deposits = 0
        total_deposit_amount = 0.0
        pending_deposits = 0
        if deposits_all and "documents" in deposits_all:
            for doc in deposits_all["documents"]:
                data = self._parse_doc(doc)
                if data:
                    if data.get("status") == "approved":
                        total_deposits += 1
                        total_deposit_amount += float(data.get("amount", 0.0))
                    elif data.get("status") == "pending":
                        pending_deposits += 1
        withdrawals_all = await self._run_sync(self._request, "GET", "withdrawals")
        total_withdrawals = 0
        total_withdrawal_amount = 0.0
        pending_withdrawals = 0
        if withdrawals_all and "documents" in withdrawals_all:
            for doc in withdrawals_all["documents"]:
                data = self._parse_doc(doc)
                if data:
                    if data.get("status") == "APPROVED":
                        total_withdrawals += 1
                        total_withdrawal_amount += float(data.get("amount", 0.0))
                    elif data.get("status") == "PENDING":
                        pending_withdrawals += 1
        orders_all = await self._run_sync(self._request, "GET", "orders")
        total_orders = 0
        revenue_today = 0.0
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if orders_all and "documents" in orders_all:
            for doc in orders_all["documents"]:
                data = self._parse_doc(doc)
                if data and data.get("status") == "COMPLETED":
                    total_orders += 1
                    if data.get("created_at", "").startswith(today):
                        revenue_today += float(data.get("charged_price", 0.0))
        return {
            "total_users": total_users,
            "total_deposits": total_deposits,
            "total_deposit_amount": total_deposit_amount,
            "pending_deposits": pending_deposits,
            "total_withdrawals": total_withdrawals,
            "total_withdrawal_amount": total_withdrawal_amount,
            "pending_withdrawals": pending_withdrawals,
            "total_orders": total_orders,
            "revenue_today": revenue_today
        }

    # ---------- Search ----------
    async def search_deposits(self, user_id: Optional[int] = None, date_from: Optional[str] = None, date_to: Optional[str] = None) -> List[Dict[str, Any]]:
        path = "deposits"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        deposits = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if not data:
                continue
            if user_id is not None and data.get("user_id") != str(user_id):
                continue
            if date_from and data.get("created_at", "") < date_from:
                continue
            if date_to and data.get("created_at", "") > date_to + " 23:59:59":
                continue
            deposits.append(data)
        return deposits

    async def search_withdrawals(self, user_id: Optional[int] = None, date_from: Optional[str] = None, date_to: Optional[str] = None) -> List[Dict[str, Any]]:
        path = "withdrawals"
        result = await self._run_sync(self._request, "GET", path)
        if not result or "documents" not in result:
            return []
        withdrawals = []
        for doc in result["documents"]:
            data = self._parse_doc(doc)
            if not data:
                continue
            if user_id is not None and data.get("user_id") != str(user_id):
                continue
            if date_from and data.get("created_at", "") < date_from:
                continue
            if date_to and data.get("created_at", "") > date_to + " 23:59:59":
                continue
            withdrawals.append(data)
        return withdrawals

    async def export_csv(self, table: str, user_id: Optional[int] = None, date_from: Optional[str] = None, date_to: Optional[str] = None) -> io.StringIO:
        if table == "deposits":
            rows = await self.search_deposits(user_id, date_from, date_to)
        else:
            rows = await self.search_withdrawals(user_id, date_from, date_to)
        output = io.StringIO()
        writer = csv.writer(output)
        if rows:
            writer.writerow(rows[0].keys())
            for row in rows:
                writer.writerow(row.values())
        return output

# ===================================================================
# G2BULK API CLIENT
# ===================================================================
class G2BulkAPIClient:
    def __init__(self, base_url: str, api_key: str, cache_ttl: int = 300):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, tuple] = {}
        self.session: Optional[aiohttp.ClientSession] = None

    async def get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
        return self.session

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    def _get_headers(self, requires_auth: bool = True) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if requires_auth:
            headers["X-API-Key"] = self.api_key
        return headers

    def _get_cached(self, key: str) -> Optional[Any]:
        if key in self._cache:
            data, expiry = self._cache[key]
            if time.time() < expiry:
                return data
            del self._cache[key]
        return None

    def _set_cached(self, key: str, data: Any):
        self._cache[key] = (data, time.time() + self.cache_ttl)

    def clear_cache(self):
        self._cache.clear()

    async def _request(self, method, endpoint, requires_auth=True, params=None, json_data=None, retries=3):
        session = await self.get_session()
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = self._get_headers(requires_auth)
        for attempt in range(retries):
            try:
                async with session.request(method, url, headers=headers, params=params, json=json_data, timeout=15) as resp:
                    raw_text = await resp.text()
                    logger.info(f"[G2Bulk] {method} {url} -> {resp.status} | body: {raw_text[:500]}")
                    if resp.status == 429:
                        wait = (2 ** attempt) + 1
                        logger.warning(f"Rate limited (429) on {url}. Retrying in {wait}s...")
                        await asyncio.sleep(wait)
                        continue
                    if resp.status == 401:
                        return {"success": False, "message": "Unauthorized API access."}
                    if resp.status not in [200, 201, 202]:
                        try:
                            import json as _json
                            err = _json.loads(raw_text) if raw_text else {}
                            msg = err.get("message") or err.get("error") or f"HTTP {resp.status}"
                        except Exception:
                            msg = f"HTTP status code {resp.status}"
                        return {"success": False, "message": msg}
                    if not raw_text:
                        return {"success": False, "message": "Empty response from API."}
                    try:
                        import json as _json
                        return _json.loads(raw_text)
                    except Exception:
                        return {"success": False, "message": "Invalid JSON response."}
            except aiohttp.ClientError as e:
                if attempt == retries - 1:
                    return {"success": False, "message": f"Network Error: {str(e)}"}
                await asyncio.sleep(1.5)
            except asyncio.TimeoutError:
                if attempt == retries - 1:
                    return {"success": False, "message": "API Timeout."}
                await asyncio.sleep(1.5)
        return {"success": False, "message": "Failed to resolve API connection."}

    async def get_me(self): return await self._request("GET", "getMe", requires_auth=True)
    async def get_games(self):
        cache_key = "api_games_list"
        cached = self._get_cached(cache_key)
        if cached: return cached
        res = await self._request("GET", "games", requires_auth=False)
        if res.get("success"): self._set_cached(cache_key, res)
        return res
    async def check_player_id(self, game_code, player_id):
        return await self._request("POST", "games/checkPlayerId", requires_auth=True, json_data={"game": game_code, "user_id": player_id})
    async def get_game_catalogue(self, game_code):
        cache_key = f"api_catalogue_{game_code}"
        cached = self._get_cached(cache_key)
        if cached: return cached
        res = await self._request("GET", f"games/{game_code}/catalogue", requires_auth=False)
        if res.get("success"): self._set_cached(cache_key, res)
        return res
    async def place_order(self, game_code, catalogue_name, player_id, idempotency_key=None):
        payload = {"catalogue_name": catalogue_name, "player_id": player_id}
        endpoint = f"games/{game_code}/order"
        headers = self._get_headers(requires_auth=True)
        if idempotency_key: headers["X-Idempotency-Key"] = idempotency_key
        session = await self.get_session()
        try:
            async with session.post(f"{self.base_url}/{endpoint}", headers=headers, json=payload, timeout=25) as resp:
                return await resp.json()
        except Exception as e:
            return {"success": False, "message": str(e)}
    async def purchase_product(self, product_id, quantity=1, idempotency_key=None, recipient: Optional[Dict[str, Any]] = None):
        payload: Dict[str, Any] = {"quantity": quantity}
        if recipient:
            if recipient.get("user_id"):
                payload["user_id"] = recipient["user_id"]
                payload["telegram_id"] = recipient["user_id"]
            if recipient.get("username"):
                uname = recipient["username"].lstrip("@")
                payload["username"] = uname
                payload["telegram_username"] = uname
        endpoint = f"products/{product_id}/purchase"
        headers = self._get_headers(requires_auth=True)
        if idempotency_key: headers["X-Idempotency-Key"] = idempotency_key
        session = await self.get_session()
        try:
            async with session.post(f"{self.base_url}/{endpoint}", headers=headers, json=payload, timeout=25) as resp:
                data = await resp.json()
                logger.info(f"purchase_product(product_id={product_id}, recipient={recipient}) -> {resp.status}: {str(data)[:300]}")
                return data
        except Exception as e:
            return {"success": False, "message": str(e)}
    async def get_all_products(self):
        cache_key = "api_all_products"
        cached = self._get_cached(cache_key)
        if cached: return cached
        res = await self._request("GET", "products", requires_auth=False)
        if res.get("success"): self._set_cached(cache_key, res)
        return res

# ===================================================================
# CATALOG SERVICE
# ===================================================================
class CatalogService:
    def __init__(self, api_client: G2BulkAPIClient, db: FirestoreDatabase):
        self.api_client = api_client
        self.db = db
        self._telegram_code = None

    async def _get_telegram_game_code(self) -> Optional[str]:
        if self._telegram_code:
            return self._telegram_code
        exact_code = "Telegram"
        res = await self.api_client.get_game_catalogue(exact_code)
        if res.get("success") and res.get("catalogues"):
            self._telegram_code = exact_code
            logger.info(f"Found Telegram game code: {exact_code}")
            return exact_code
        games_res = await self.api_client.get_games()
        if not games_res.get("success"):
            logger.error("Failed to fetch games list from API")
            return None
        games = games_res.get("games", []) or games_res.get("data", [])
        for game in games:
            name = (game.get("name") or "").lower()
            code = game.get("code") or ""
            if "telegram" in name or "telegram" in code.lower() or "topup" in name or "topup" in code.lower():
                self._telegram_code = code
                logger.info(f"Found Telegram game code from game list: {code} (name: {game.get('name')})")
                return code
        logger.error("Could not find any suitable game code for Telegram/topup.")
        return None

    async def get_telegram_catalogue(self) -> List[Dict[str, Any]]:
        game_code = await self._get_telegram_game_code()
        if not game_code:
            return []
        res = await self.api_client.get_game_catalogue(game_code)
        if not res.get("success"):
            logger.error(f"Failed to fetch catalogue for game {game_code}: {res}")
            return []
        items = res.get("catalogues", []) or []
        annotated: List[Dict[str, Any]] = []
        for it in items:
            n = (it.get("name") or "").lower()
            kind = None
            if "star" in n:
                kind = "stars"
            elif "premium" in n:
                kind = "premium"
            new = dict(it)
            new["_kind"] = kind
            new["_game_code"] = game_code
            product_id = it.get("id") or it.get("code") or it.get("name")
            if product_id:
                # Check override
                override = await self.db.get_product_price_override(product_id)
                if override is not None:
                    new["_override_price"] = override
                    # Store override as computed price
                    await self.db.update_product_price(product_id, override, kind or "stars")
                else:
                    # Compute price based on kind
                    if kind == "stars":
                        parsed = parse_telegram_name(it.get("name") or "")
                        if parsed and parsed[0] == "stars":
                            amount = parsed[1]
                            computed = amount * 3  # Stars price = amount × 3 ETB
                        else:
                            # fallback: use API price + markup
                            api_price = it.get("unit_price") or it.get("price") or it.get("amount") or 0.0
                            markup = await self.db.get_telegram_stars_markup()
                            computed = api_price_to_birr(api_price, markup)
                        await self.db.update_product_price(product_id, computed, "stars")
                        new["_computed_price"] = computed
                    elif kind == "premium":
                        api_price = it.get("unit_price") or it.get("price") or it.get("amount") or 0.0
                        markup = await self.db.get_telegram_premium_markup()
                        computed = api_price_to_birr(api_price, markup)
                        await self.db.update_product_price(product_id, computed, "premium")
                        new["_computed_price"] = computed
                    else:
                        # fallback for unknown kind
                        api_price = it.get("unit_price") or it.get("price") or it.get("amount") or 0.0
                        computed = api_price_to_birr(api_price, 0)
                        await self.db.update_product_price(product_id, computed, "other")
                        new["_computed_price"] = computed
            annotated.append(new)
        return annotated

    async def get_telegram_stars_packages(self) -> List[Dict[str, Any]]:
        return [it for it in await self.get_telegram_catalogue() if it.get("_kind") == "stars"]

    async def get_telegram_premium_plans(self) -> List[Dict[str, Any]]:
        return [it for it in await self.get_telegram_catalogue() if it.get("_kind") == "premium"]

    async def get_telegram_stars_markup(self) -> float:
        return await self.db.get_telegram_stars_markup()

    async def get_telegram_premium_markup(self) -> float:
        return await self.db.get_telegram_premium_markup()

# ===================================================================
# KEYBOARDS
# ===================================================================
def get_main_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Profile", callback_data="menu_profile",
                                 icon_custom_emoji_id=ID_PROFILE, style="primary"),
            InlineKeyboardButton(text="Service", callback_data="menu_service",
                                 icon_custom_emoji_id=ID_GAME, style="success"),
        ],
        [
            InlineKeyboardButton(text="Deposit", callback_data="menu_deposit",
                                 icon_custom_emoji_id=ID_DEPOSIT, style="success"),
        ],
        [
            InlineKeyboardButton(text="My Orders", callback_data="menu_orders",
                                 icon_custom_emoji_id=ID_ORDER, style="primary"),
            InlineKeyboardButton(text="Withdraw", callback_data="menu_withdraw",
                                 icon_custom_emoji_id=ID_WITHDRAW, style="danger"),
        ],
        [
            InlineKeyboardButton(text="Support", callback_data="menu_support",
                                 icon_custom_emoji_id=ID_SUPPORT, style="primary"),
        ],
    ])

def get_profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="My Profile", callback_data="profile_show",
                                 icon_custom_emoji_id=ID_PROFILE, style="primary"),
            InlineKeyboardButton(text="Referral", callback_data="profile_referral",
                                 icon_custom_emoji_id=ID_USER, style="primary"),
        ],
        [
            InlineKeyboardButton(text="Redeem", callback_data="profile_redeem",
                                 icon_custom_emoji_id=ID_MONEY, style="primary"),
        ],
        [
            InlineKeyboardButton(text="Back to Main", callback_data="back_to_main",
                                 icon_custom_emoji_id=ID_BACK, style="danger"),
        ],
    ])

def get_service_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Telegram Stars", callback_data="svc_telegram_stars",
                              icon_custom_emoji_id=ID_STAR, style="primary")],
        [InlineKeyboardButton(text="Telegram Premium", callback_data="svc_telegram_premium",
                              icon_custom_emoji_id=ID_PREMIUM, style="primary")],
        [InlineKeyboardButton(text="Back to main menu", callback_data="back_to_main",
                              icon_custom_emoji_id=ID_BACK, style="danger")],
    ])

def get_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Confirm", callback_data="order_confirm",
                                 icon_custom_emoji_id=ID_CONFIRM, style="success"),
            InlineKeyboardButton(text="Cancel", callback_data="order_cancel",
                                 icon_custom_emoji_id=ID_CANCEL, style="danger"),
        ],
        [InlineKeyboardButton(text="Back", callback_data="order_back",
                              icon_custom_emoji_id=ID_BACK, style="danger")],
    ])

def get_deposit_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Telebirr (ETB)", callback_data="dep_method:telebirr",
                              icon_custom_emoji_id=ID_TELEBIRR, style="primary"),
         InlineKeyboardButton(text="CBE (ETB)", callback_data="dep_method:cbe",
                              icon_custom_emoji_id=ID_CBE, style="primary")],
        [InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                              icon_custom_emoji_id=ID_CANCEL, style="danger")],
    ])

def get_withdraw_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Telebirr (ETB)", callback_data="withdraw_method:telebirr",
                              icon_custom_emoji_id=ID_TELEBIRR, style="primary")],
        [InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                              icon_custom_emoji_id=ID_CANCEL, style="danger")],
    ])

def get_support_keyboard() -> InlineKeyboardMarkup:
    admin_url = "https://t.me/el_bicho14"
    channel_url = f"https://t.me/{UPDATES_CHANNEL.replace('@', '')}"
    keyboard = [
        [InlineKeyboardButton(text="Contact Admin", url=admin_url,
                              icon_custom_emoji_id=ID_SUPPORT, style="primary"),
         InlineKeyboardButton(text="Updates Channel", url=channel_url,
                              icon_custom_emoji_id=ID_SUPPORT, style="primary")],
    ]
    if SUPPORT_WEBSITE:
        keyboard.append([InlineKeyboardButton(text="Visit Website", url=SUPPORT_WEBSITE,
                                              icon_custom_emoji_id=ID_INFO, style="primary")])
    keyboard.append([InlineKeyboardButton(text="Back to main menu", callback_data="back_to_main",
                                          icon_custom_emoji_id=ID_BACK, style="danger")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def get_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("Dashboard", callback_data="admin_dashboard",
                              icon_custom_emoji_id=ID_INFO)],
        [InlineKeyboardButton("Pending Deposits", callback_data="admin_deposits",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Pending Withdrawals", callback_data="admin_withdrawals",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Promo Codes", callback_data="admin_promo",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Referral Lookup", callback_data="admin_referral",
                              icon_custom_emoji_id=ID_USER)],
        [InlineKeyboardButton("Search by ID", callback_data="admin_search_by_id",
                              icon_custom_emoji_id=ID_SEARCH)],
        [InlineKeyboardButton("Settings & Tools", callback_data="admin_settings",
                              icon_custom_emoji_id=ID_SETTINGS)],
        [InlineKeyboardButton("Broadcast", callback_data="admin_broadcast",
                              icon_custom_emoji_id=ID_MEGAPHONE)],
        [InlineKeyboardButton("Close", callback_data="admin_close",
                              icon_custom_emoji_id=ID_CANCEL)],
    ])

def get_admin_promo_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("Create Code", callback_data="admin_promo_create",
                              icon_custom_emoji_id=ID_ADD)],
        [InlineKeyboardButton("List Codes", callback_data="admin_promo_list",
                              icon_custom_emoji_id=ID_LIST)],
        [InlineKeyboardButton("Delete Code", callback_data="admin_promo_delete",
                              icon_custom_emoji_id=ID_DELETE)],
        [InlineKeyboardButton("Back", callback_data="admin_back",
                              icon_custom_emoji_id=ID_BACK)],
    ])

def get_admin_settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("User Management", callback_data="admin_user_manage",
                              icon_custom_emoji_id=ID_USER)],
        [InlineKeyboardButton("Telegram Stars Markup", callback_data="admin_stars_markup",
                              icon_custom_emoji_id=ID_STAR)],
        [InlineKeyboardButton("Telegram Premium Markup", callback_data="admin_premium_markup",
                              icon_custom_emoji_id=ID_PREMIUM)],
        [InlineKeyboardButton("Set Product Price", callback_data="admin_set_product_price",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Toggle Maintenance", callback_data="admin_toggle_maintenance",
                              icon_custom_emoji_id=ID_TOGGLE)],
        [InlineKeyboardButton("Toggle Reports", callback_data="admin_toggle_reports",
                              icon_custom_emoji_id=ID_TOGGLE)],
        [InlineKeyboardButton("Back", callback_data="admin_back",
                              icon_custom_emoji_id=ID_BACK)],
    ])

def get_user_manage_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("Ban User", callback_data="admin_ban",
                              icon_custom_emoji_id=ID_BAN)],
        [InlineKeyboardButton("Unban User", callback_data="admin_unban",
                              icon_custom_emoji_id=ID_UNBAN)],
        [InlineKeyboardButton("Set Balance", callback_data="admin_set_balance",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Back", callback_data="admin_settings",
                              icon_custom_emoji_id=ID_BACK)],
    ])

def get_search_by_id_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("Order", callback_data="admin_search_id:order",
                              icon_custom_emoji_id=ID_ORDER)],
        [InlineKeyboardButton("Deposit", callback_data="admin_search_id:deposit",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Withdrawal", callback_data="admin_search_id:withdrawal",
                              icon_custom_emoji_id=ID_MONEY)],
        [InlineKeyboardButton("Back", callback_data="admin_search_by_id",
                              icon_custom_emoji_id=ID_BACK)],
    ])

IMG_TELEGRAM_TOUCH = "https://img-mom.bitibiti.workers.dev/img/AgACAgQAAxkBAAInfWpKmlCLcezdMoYScI3HGRVS2z4UAAI2Dmsb02pRUhlwplKxlNwaAQADAgADeAADPAQ"
IMG_TELEGRAM_STARS = "https://img-mom.bitibiti.workers.dev/img/AgACAgQAAxkBAAIni2pKnmmMdGn_qNJSf66T162DGKjoAAI5Dmsb02pRUsIq2mJ-ggh0AQADAgADeAADPAQ"
IMG_TELEGRAM_PREMIUM = "https://img-mom.bitibiti.workers.dev/img/AgACAgQAAxkBAAIngWpKnZ51Qfpw4JLnGx4kpkMQlRH3AAI4Dmsb02pRUv-KNblZPE0tAQADAgADeAADPAQ"
IMG_TRANSACTION_ID = "https://i.ibb.co/qMts3xr8/Tb-SINTAYEHU.jpg"
IMG_CBE_TRANSACTION_ID = "https://img-mom.bitibiti.workers.dev/img/AgACAgQAAxkBAAIs3mp2IUPoCLWCk0Kyv3rGBw9iGRuWAAKHDGsbM5axUzJRjYwRt86KAQADAgADeQADPQQ"

# ===================================================================
# CONVERSATION STATES
# ===================================================================
STATE_SERVICE_SELECT, STATE_GAME_SELECT, STATE_SELECT_PKG, STATE_ENTER_UID, STATE_CONFIRM = range(5)
STATE_DEPOSIT_AMOUNT, STATE_DEPOSIT_PROOF = range(5, 7)
STATE_WITHDRAW_ACCOUNT, STATE_WITHDRAW_AMOUNT, STATE_WITHDRAW_CONFIRM = range(7, 10)
STATE_WITHDRAW_NICKNAME = 10
STATE_SEARCH_GAME = 11
STATE_DEPOSIT_TRANSACTION_ID = 12
STATE_PROFILE_REFERRAL = 35
STATE_PROFILE_REDEEM = 36
STATE_REDEEM_CODE = 13
STATE_ADMIN_MAIN, STATE_ADMIN_BROADCAST, STATE_ADMIN_CREATE_CODE, STATE_ADMIN_DELETE_CODE = range(14, 18)
STATE_ADMIN_MANAGE_DEPOSITS, STATE_ADMIN_MANAGE_WITHDRAWALS = range(18, 20)
STATE_ADMIN_REFERRAL_INPUT = 20
STATE_ADMIN_BAN, STATE_ADMIN_UNBAN, STATE_ADMIN_SETBALANCE = range(21, 24)
STATE_ADMIN_SEARCH_TX = 24
STATE_ADMIN_STARS_MARKUP, STATE_ADMIN_PREMIUM_MARKUP = range(25, 27)
STATE_ADMIN_LOGIN = 31
STATE_ADMIN_SEARCH_BY_ID = 32
STATE_PAYMENT_METHOD = 37
STATE_PAYMENT_TXN_ID = 38
STATE_ADMIN_SET_PRICE_TYPE = 39
STATE_ADMIN_SET_PRICE_SELECT = 40
STATE_ADMIN_SET_PRICE_INPUT = 41

pending_decline = {}
verify_attempts = {}

# ===================================================================
# HELPER FUNCTIONS
# ===================================================================
async def maintenance_check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if MAINTENANCE_MODE and update.effective_user.id not in ADMIN_CHAT_IDS:
        if update.message:
            await update.message.reply_text(f"{EMOJI_WARNING} Bot is under maintenance. Please try again later.", parse_mode="HTML")
        elif update.callback_query:
            await update.callback_query.answer(f"{EMOJI_WARNING} Bot is under maintenance.", show_alert=True)
        return False
    return True

async def clear_last_photo(context: ContextTypes.DEFAULT_TYPE):
    if "last_photo" in context.user_data:
        chat_id, message_id = context.user_data["last_photo"]
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception:
            pass
        finally:
            context.user_data.pop("last_photo", None)

async def register_user_implicit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    db: FirestoreDatabase = context.bot_data["db"]
    user = update.effective_user
    if not user:
        return False
    if await db.is_banned(user.id):
        if update.message:
            await update.message.reply_text(f"{EMOJI_CROSS} You are banned from using this bot.", parse_mode="HTML")
        return False
    existing = await db.get_user(user.id)
    await db.add_user(user.id, user.username, user.first_name)
    if not existing:
        await report_event(context,
            f"{EMOJI_USER} <b>New User</b>\n"
            f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
            f"{EMOJI_CALENDAR} {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC"
        )
        return True
    return False

async def cancel_current_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    context.user_data.clear()
    verify_attempts.pop(update.effective_user.id, None)
    await query.message.reply_text(f"{EMOJI_CROSS} Action cancelled.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
    await query.message.delete()
    return ConversationHandler.END

async def back_to_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    if not await check_channel_membership(update, context):
        return ConversationHandler.END
    text = f"{EMOJI_HOME} <b>Main Menu</b>"
    if query.message.photo or query.message.video or query.message.document or query.message.animation:
        await query.message.delete()
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            parse_mode="HTML",
            reply_markup=get_main_inline_keyboard()
        )
    else:
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=get_main_inline_keyboard())
    return ConversationHandler.END

# ===================================================================
# MAIN MENU CALLBACK
# ===================================================================
async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    is_photo = bool(query.message.photo)
    is_video = bool(query.message.video)
    is_media = is_photo or is_video or bool(query.message.document) or bool(query.message.animation)

    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(update.effective_user.id):
        await query.answer(f"{EMOJI_CROSS} You are banned.", show_alert=True)
        return ConversationHandler.END

    if not await check_channel_membership(update, context):
        return ConversationHandler.END

    if data == "menu_profile":
        user_data = await db.get_user_profile(update.effective_user.id)
        if not user_data:
            await context.bot.send_message(chat_id=update.effective_chat.id, text=f"{EMOJI_WARNING} Profile sync delayed.",
                                           parse_mode="HTML", reply_markup=get_main_inline_keyboard())
            return ConversationHandler.END
        reg_date = user_data["registered_at"]
        try:
            dt = datetime.fromisoformat(reg_date)
            formatted_date = dt.strftime("%Y-%m-%d")
        except:
            formatted_date = reg_date
        profile_text = (
            f"{EMOJI_PROFILE} <b>User Profile</b>\n\n"
            f"{EMOJI_USER} <b>Name:</b> {user_data['first_name']}\n"
            f"{EMOJI_USER} <b>Username:</b> @{user_data['username'] if user_data['username'] else 'N/A'}\n"
            f"🆔 <b>ID:</b> <code>{user_data['telegram_id']}</code>\n"
            f"{EMOJI_MONEY} <b>Balance:</b> {int(user_data['balance'])} ETB\n"
            f"{EMOJI_MONEY} <b>Referral Balance:</b> {int(user_data['referral_balance'])} ETB\n"
            f"{EMOJI_CALENDAR} <b>Registered:</b> {formatted_date}\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{EMOJI_ORDER} <b>Completed Orders:</b> {user_data['total_orders']}\n"
            f"{EMOJI_MONEY} <b>Total Spent:</b> {int(user_data['total_spent'])} ETB\n"
        )
        if is_media:
            await query.message.delete()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=profile_text,
                                           parse_mode="HTML", reply_markup=get_profile_keyboard())
        else:
            await query.message.edit_text(profile_text, parse_mode="HTML", reply_markup=get_profile_keyboard())
        return ConversationHandler.END

    elif data == "menu_orders":
        orders = await db.get_user_orders(update.effective_user.id, limit=5)
        if not orders:
            text = f"{EMOJI_ORDER} <b>No orders yet.</b>"
        else:
            text = f"{EMOJI_ORDER} <b>Last 5 Orders:</b>\n\n"
            for order in orders:
                text += (
                    f"{EMOJI_ORDER} <b>Order ID:</b> <code>{order['order_id']}</code>\n"
                    f"{EMOJI_GAME} <b>Product:</b> {order['game']}\n"
                    f"{EMOJI_MONEY} <b>Package:</b> {order['package_name']}\n"
                    f"{EMOJI_MONEY} <b>Charged:</b> {int(order['charged_price'])} ETB\n"
                    f"{EMOJI_SUCCESS} <b>Status:</b> {order['status']}\n"
                    f"{EMOJI_CALENDAR} <b>Date:</b> {order['created_at'].split('T')[0]}\n"
                    "━━━━━━━━━━━━━━━━━━━━━━\n"
                )
        if is_media:
            await query.message.delete()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=text,
                                           parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        else:
            await query.message.edit_text(text, parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        return ConversationHandler.END

    elif data == "menu_support":
        context.user_data.clear()
        help_msg = (
            f"{EMOJI_SUPPORT} <b>Support & Help</b>\n\n"
            "<b>🚀 Quick start:</b>\n"
            "1. Use the <b>inline buttons</b> in the message below the keyboard to navigate.\n"
            "2. Most flows guide you step by step — just follow the prompts.\n\n"
            f"{EMOJI_MONEY} <b>Deposit (Telebirr / CBE):</b>\n"
            "1. Tap <b>Deposit</b> in the main menu.\n"
            "2. Choose <b>Telebirr (ETB)</b> or <b>CBE (ETB)</b>.\n"
            f"3. Enter the amount (min {MIN_DEPOSIT_BIRR} ETB, max {MAX_DEPOSIT_LIMIT} ETB).\n"
            "4. Send the money to the number shown.\n"
            "5. After paying, <b>type the Transaction ID</b> (Telebirr) or <b>Transaction Link</b> (CBE).\n"
            "6. Once verified, the ETB is added to your balance automatically.\n\n"
            f"{EMOJI_MONEY} <b>Withdraw (Telebirr):</b>\n"
            "1. Tap <b>Withdraw</b> in the main menu.\n"
            "2. Enter your Telebirr phone number and a nickname.\n"
            f"3. Enter the amount (min {MIN_WITHDRAW_BIRR} ETB, max {MAX_WITHDRAW_LIMIT} ETB).\n"
            "4. Confirm — admin will review and send the money.\n\n"
            f"{EMOJI_STAR} <b>Telegram Services:</b>\n"
            "1. Tap <b>Service</b> in the main menu.\n"
            "2. Choose <b>Telegram Stars</b> or <b>Telegram Premium</b>.\n"
            "3. Pick a package.\n"
            "4. Enter your Telegram <b>@username</b> (must start with @).\n"
            "5. Choose payment method: <b>Wallet</b> (deduct from balance), <b>CBE</b>, or <b>Telebirr</b>.\n"
            "6. For external payments, you'll see the account details and amount to pay, then provide the transaction reference.\n"
            "   If you pay more than the order total, the extra is added to your wallet balance.\n\n"
            f"{EMOJI_USER} <b>Referral:</b>\n"
            "Tap Referral in Profile to get your invite link. Each friend earns you {REFERRAL_REWARD} ETB instantly.\n\n"
            "Need more help? Contact @el_bicho14"
        ).format(REFERRAL_REWARD=REFERRAL_REWARD)
        kb = get_support_keyboard()
        if is_media:
            await query.message.delete()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=help_msg,
                                           parse_mode="HTML", reply_markup=kb)
        else:
            await query.message.edit_text(help_msg, parse_mode="HTML", reply_markup=kb)
        return ConversationHandler.END

    return ConversationHandler.END

async def support_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    help_msg = (
        f"{EMOJI_SUPPORT} <b>Support & Help</b>\n\n"
        "<b>🚀 Quick start:</b>\n"
        "1. Use the <b>inline buttons</b> in the message below the keyboard to navigate.\n"
        "2. Most flows guide you step by step — just follow the prompts.\n\n"
        f"{EMOJI_MONEY} <b>Deposit (Telebirr / CBE):</b>\n"
        "1. Tap <b>Deposit</b> in the main menu.\n"
        "2. Choose <b>Telebirr (ETB)</b> or <b>CBE (ETB)</b>.\n"
        f"3. Enter the amount (min {MIN_DEPOSIT_BIRR} ETB, max {MAX_DEPOSIT_LIMIT} ETB).\n"
        "4. Send the money to the number shown.\n"
        "5. After paying, <b>type the Transaction ID</b> (Telebirr) or <b>Transaction Link</b> (CBE).\n"
        "6. Once verified, the ETB is added to your balance automatically.\n\n"
        f"{EMOJI_MONEY} <b>Withdraw (Telebirr):</b>\n"
        "1. Tap <b>Withdraw</b> in the main menu.\n"
        "2. Enter your Telebirr phone number and a nickname.\n"
        f"3. Enter the amount (min {MIN_WITHDRAW_BIRR} ETB, max {MAX_WITHDRAW_LIMIT} ETB).\n"
        "4. Confirm — admin will review and send the money.\n\n"
        f"{EMOJI_STAR} <b>Telegram Services:</b>\n"
        "1. Tap <b>Service</b> in the main menu.\n"
        "2. Choose <b>Telegram Stars</b> or <b>Telegram Premium</b>.\n"
        "3. Pick a package.\n"
        "4. Enter your Telegram <b>@username</b> (must start with @).\n"
        "5. Choose payment method: <b>Wallet</b> (deduct from balance), <b>CBE</b>, or <b>Telebirr</b>.\n"
        "6. For external payments, you'll see the account details and amount to pay, then provide the transaction reference.\n"
        "   If you pay more than the order total, the extra is added to your wallet balance.\n\n"
        f"{EMOJI_USER} <b>Referral:</b>\n"
        "Tap Referral in Profile to get your invite link. Each friend earns you {REFERRAL_REWARD} ETB instantly.\n\n"
        "Need more help? Contact @el_bicho14"
    ).format(REFERRAL_REWARD=REFERRAL_REWARD)
    kb = get_support_keyboard()
    await query.message.edit_text(help_msg, parse_mode="HTML", reply_markup=kb)
    return ConversationHandler.END

# ===================================================================
# PROFILE SUB-MENUS
# ===================================================================
async def profile_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    db: FirestoreDatabase = context.bot_data["db"]
    user_id = update.effective_user.id
    stats = await db.get_referral_stats(user_id)
    total, rewarded, total_reward = stats
    ref_link = f"https://t.me/{context.bot.username}?start=ref{user_id}"
    msg = (
        f"{EMOJI_USER} <b>Your Referral Stats</b>\n\n"
        f"{EMOJI_USER} <b>Your Link:</b> <code>{ref_link}</code>\n"
        f"{EMOJI_USER} <b>Total Invites:</b> {total}\n"
        f"{EMOJI_MONEY} <b>Rewarded:</b> {rewarded}\n"
        f"{EMOJI_MONEY} <b>Total Earned:</b> {int(total_reward)} ETB\n"
        f"{EMOJI_MONEY} <b>Reward per invite:</b> {REFERRAL_REWARD} ETB (instant, not withdrawable)\n\n"
        "<i>Share your link. Each new user who joins gives you an instant reward!</i>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("Back to Profile", callback_data="menu_profile",
                              icon_custom_emoji_id=ID_BACK)]
    ])
    await query.message.edit_text(msg, parse_mode="HTML", reply_markup=kb)
    return ConversationHandler.END

async def profile_redeem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    msg = f"{EMOJI_MONEY} <b>Enter your promo code:</b>"
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="cancel_action",
                              icon_custom_emoji_id=ID_CANCEL)]])
    await query.message.edit_text(msg, parse_mode="HTML", reply_markup=kb)
    return STATE_PROFILE_REDEEM

async def profile_redeem_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if not await maintenance_check(update, context):
        return ConversationHandler.END
    if not await check_channel_membership(update, context):
        return ConversationHandler.END
    code = update.message.text.strip()
    db: FirestoreDatabase = context.bot_data["db"]
    user = update.effective_user
    success, amount, msg = await db.use_promo_code(code, user.id)
    if not success:
        await update.message.reply_text(f"{EMOJI_CROSS} {msg}", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        return ConversationHandler.END
    await db.update_balance(user.id, amount)
    await update.message.reply_text(
        f"{EMOJI_SUCCESS} Promo code accepted! <b>{int(amount)} ETB</b> added to your balance.",
        parse_mode="HTML", reply_markup=get_main_inline_keyboard()
    )
    await report_event(context,
        f"{EMOJI_MONEY} <b>Promo Code Redeemed</b>\n"
        f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
        f"{EMOJI_INFO} Code: <code>{code.upper()}</code>\n"
        f"{EMOJI_MONEY} Amount added: {int(amount)} ETB"
    )
    return ConversationHandler.END

# ===================================================================
# /start
# ===================================================================
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if await maintenance_check(update, context) is False:
        return
    if not await check_channel_membership(update, context):
        return
    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(user.id):
        await update.message.reply_text(f"{EMOJI_CROSS} You are banned.", parse_mode="HTML")
        return
    await register_user_implicit(update, context)
    args = context.args
    if args and args[0].startswith("ref"):
        try:
            referrer_id = int(args[0][3:])
            if referrer_id != user.id:
                success = await db.create_referral(referrer_id, user.id)
                if success:
                    try:
                        await context.bot.send_message(referrer_id, f"{EMOJI_USER} {user.mention_html()} joined using your referral link! You earned {REFERRAL_REWARD} ETB!", parse_mode="HTML")
                    except:
                        pass
        except (ValueError, IndexError):
            pass

    caption = (
        f"{EMOJI_HOME} <b>Welcome, {user.first_name}!</b>\n\n"
        "🛒 Top‑up Telegram Stars & Premium at the best rates.\n"
        f"{EMOJI_MONEY} 10% service fee applied.\n\n"
        "👇 Tap a colored button below:"
    )

    video_url = "https://i.ibb.co/LTvL226/Tmuelzy.jpg"
    
    try:
        await update.message.reply_video(
            video=video_url,
            caption=caption,
            parse_mode="HTML",
            supports_streaming=True,
            reply_markup=get_main_inline_keyboard()
        )
    except Exception as e:
        logger.error(f"Failed to send video: {e}")
        await update.message.reply_photo(
            photo="https://i.ibb.co/9HbZmPRm/x.jpg",
            caption=caption,
            parse_mode="HTML",
            reply_markup=get_main_inline_keyboard()
        )

# ===================================================================
# SERVICE MENU & HANDLERS
# ===================================================================
async def service_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await maintenance_check(update, context):
        return ConversationHandler.END
    if not await check_channel_membership(update, context):
        return ConversationHandler.END
    query = update.callback_query
    await query.answer()
    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(update.effective_user.id):
        await query.answer(f"{EMOJI_CROSS} You are banned.", show_alert=True)
        return ConversationHandler.END
    await clear_last_photo(context)
    text = f"{EMOJI_GAME} <b>Choose a Telegram service:</b>"
    if query.message.photo or query.message.video or query.message.document or query.message.animation:
        await query.message.delete()
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            parse_mode="HTML",
            reply_markup=get_service_inline_keyboard()
        )
    else:
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=get_service_inline_keyboard())
    return STATE_SERVICE_SELECT

async def service_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(update.effective_user.id):
        await query.answer(f"{EMOJI_CROSS} You are banned.", show_alert=True)
        return ConversationHandler.END

    if data.startswith("svc_telegram_"):
        selection = data.split("_")[2]
        context.user_data["game_code"] = "Telegram"
        context.user_data["telegram_kind"] = selection
        context.user_data["game_name"] = "Telegram Stars" if selection == "stars" else "Telegram Premium"
        context.user_data["flow_type"] = "telegram"
        await clear_last_photo(context)
        emoji = EMOJI_STAR if selection == "stars" else EMOJI_PREMIUM
        msg = await context.bot.send_message(chat_id=update.effective_chat.id,
                                             text=f"{emoji} <b>{context.user_data['game_name']}</b>",
                                             parse_mode="HTML")
        context.user_data['last_photo'] = (update.effective_chat.id, msg.message_id)

        catalog_service: CatalogService = context.bot_data["catalog_service"]
        checking_msg = await context.bot.send_message(chat_id=update.effective_chat.id, text="🔄 Loading packages...")
        try:
            if selection == "stars":
                packages = await catalog_service.get_telegram_stars_packages()
                markup = await catalog_service.get_telegram_stars_markup()
            else:
                packages = await catalog_service.get_telegram_premium_plans()
                markup = await catalog_service.get_telegram_premium_markup()
        except Exception as e:
            logger.error(f"Error fetching Telegram packages: {e}")
            await checking_msg.edit_text(f"{EMOJI_CROSS} Failed to load plans.",
                                         parse_mode="HTML",
                                         reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="back_to_service",
                                                                                                   icon_custom_emoji_id=ID_BACK)]]))
            return STATE_SERVICE_SELECT
        if not packages:
            await checking_msg.edit_text(f"{EMOJI_CROSS} No plans found.",
                                         parse_mode="HTML",
                                         reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="back_to_service",
                                                                                                   icon_custom_emoji_id=ID_BACK)]]))
            return STATE_SERVICE_SELECT
        context.user_data["active_packages"] = packages
        context.user_data["telegram_markup"] = markup
        context.user_data["telegram_game_code"] = packages[0].get("_game_code") or "Telegram"
        await checking_msg.delete()

        context.user_data["package_raw_names"] = {}
        keyboard_buttons = []
        for idx, pkg in enumerate(packages):
            raw_name = pkg.get("name") or pkg.get("title") or "Package"
            override = pkg.get("_override_price")
            # ---- Stars: price = amount * 3 (unless overridden) ----
            if selection == "stars" and override is None:
                parsed = parse_telegram_name(raw_name)
                if parsed and parsed[0] == "stars":
                    amount = parsed[1]
                    birr_price = amount * 3          # ✅ Your desired formula
                else:
                    # fallback (just in case)
                    api_price = pkg.get("unit_price") or pkg.get("price") or pkg.get("amount") or 0.0
                    birr_price = api_price_to_birr(api_price, markup)
            else:
                # Premium or override exists
                if override is not None:
                    birr_price = override
                else:
                    api_price = pkg.get("unit_price") or pkg.get("price") or pkg.get("amount") or 0.0
                    birr_price = api_price_to_birr(api_price, markup)

            context.user_data["package_raw_names"][str(idx)] = raw_name
            display_text = format_telegram_display(raw_name, birr_price)
            context.user_data[f"pkg_price_{idx}"] = birr_price
            keyboard_buttons.append(InlineKeyboardButton(text=display_text, callback_data=f"pkg_idx:{idx}"))

        if selection == "premium":
            grid = [[btn] for btn in keyboard_buttons]
        else:
            grid = []
            for i in range(0, len(keyboard_buttons), 2):
                row = keyboard_buttons[i:i+2]
                grid.append(row)

        grid.append([InlineKeyboardButton(text="Back", callback_data="back_to_service",
                                          icon_custom_emoji_id=ID_BACK, style="danger")])

        await context.bot.send_message(chat_id=update.effective_chat.id,
                                       text=f"{EMOJI_ORDER} <b>Select a package:</b>",
                                       parse_mode="HTML",
                                       reply_markup=InlineKeyboardMarkup(grid))
        return STATE_SELECT_PKG

    return STATE_SERVICE_SELECT

async def process_package_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(update.effective_user.id):
        await query.answer(f"{EMOJI_CROSS} You are banned.", show_alert=True)
        return ConversationHandler.END
    parts = query.data.split(":")
    idx = int(parts[1])
    packages = context.user_data.get("active_packages")
    if not packages or idx >= len(packages):
        await query.message.reply_text(f"{EMOJI_CROSS} Package unavailable.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        await query.message.delete()
        return ConversationHandler.END
    pkg = packages[idx]
    
    raw_name = context.user_data.get("package_raw_names", {}).get(str(idx), pkg.get("name") or pkg.get("title") or "Item")
    api_price = pkg.get("unit_price") or pkg.get("price") or pkg.get("amount") or 0.0
    markup = context.user_data.get("telegram_markup", 0.0)
    charged_price = context.user_data.get(f"pkg_price_{idx}", api_price_to_birr(api_price, markup))
    clean_name = get_clean_telegram_name(raw_name)
    
    context.user_data["selected_pkg_id"] = pkg.get("id") or pkg.get("code")
    context.user_data["package_name"] = raw_name
    context.user_data["package_display_name"] = clean_name
    context.user_data["api_price"] = float(api_price)
    context.user_data["charged_price"] = charged_price
    context.user_data["markup"] = markup
    context.user_data["service_name"] = pkg.get("service", "Direct Top-Up")
    
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    prompt = (f"{EMOJI_USER} <b>Enter recipient's Telegram username</b> (with @) for <b>{clean_name}</b>:\n"
              f"<i>The API will verify it and return their Telegram name.</i>")
    await query.message.edit_text(prompt, parse_mode="HTML", reply_markup=cancel_kb)
    return STATE_ENTER_UID

async def process_uid_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_ENTER_UID
    if not await maintenance_check(update, context):
        return STATE_ENTER_UID
    db: FirestoreDatabase = context.bot_data["db"]
    if await db.is_banned(update.effective_user.id):
        await update.message.reply_text(f"{EMOJI_CROSS} You are banned.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        return ConversationHandler.END
    input_text = update.message.text.strip()
    if not input_text.startswith("@") and len(input_text) < 4:
        await update.message.reply_text(f"{EMOJI_WARNING} Invalid username. Must start with @.", parse_mode="HTML")
        return STATE_ENTER_UID
    context.user_data["player_id"] = input_text
    context.user_data["nickname"] = input_text
    api_client: G2BulkAPIClient = context.bot_data["api_client"]
    checking_msg = await update.message.reply_text("🔍 Resolving Telegram username...", parse_mode="HTML")
    resolved_name = None
    game_code = context.user_data.get("telegram_game_code", "Telegram")
    try:
        tg_check = await api_client.check_player_id(game_code, input_text)
    except Exception as e:
        logger.warning(f"Telegram username lookup failed: {e}")
        tg_check = None
    if tg_check:
        is_valid = tg_check.get("valid") in (True, "valid", "true") or tg_check.get("success") in (True, "true", "ok")
        if not is_valid:
            error_msg = tg_check.get("message") or "Invalid username."
            await checking_msg.edit_text(f"{EMOJI_CROSS} {error_msg}\n\nPlease enter a valid username.", parse_mode="HTML")
            return STATE_ENTER_UID
        resolved_name = tg_check.get("name") or tg_check.get("nickname") or tg_check.get("first_name") or (tg_check.get("user") or {}).get("name") or input_text.lstrip("@")
    else:
        resolved_name = input_text.lstrip("@")
    if resolved_name:
        context.user_data["nickname"] = resolved_name
    await checking_msg.delete()
    summary = (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{EMOJI_ORDER} <b>Order Summary</b>\n\n"
        f"{EMOJI_GAME} <b>Product:</b> {context.user_data.get('game_name')}\n"
        f"{EMOJI_ORDER} <b>Service:</b> {context.user_data.get('service_name')}\n"
        f"{EMOJI_USER} <b>Name:</b> {resolved_name or 'Unknown'}\n"
        f"{EMOJI_USER} <b>Username:</b> {input_text}\n"
        f"{EMOJI_MONEY} <b>Package:</b> {context.user_data.get('package_display_name', context.user_data.get('package_name'))}\n"
        f"{EMOJI_MONEY} <b>Price:</b> {int(context.user_data.get('charged_price'))}ETB\n"
        "━━━━━━━━━━━━━━━━━━━━━━"
    )
    await update.message.reply_text(summary, reply_markup=get_confirmation_keyboard(), parse_mode="HTML")
    return STATE_CONFIRM

async def confirm_purchase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Pay from Wallet", callback_data="pay_method:wallet",
                              icon_custom_emoji_id=ID_WALLET, style="primary")],
        [InlineKeyboardButton(text="CBE", callback_data="pay_method:cbe",
                              icon_custom_emoji_id=ID_CBE, style="primary"),
         InlineKeyboardButton(text="Telebirr", callback_data="pay_method:telebirr",
                              icon_custom_emoji_id=ID_TELEBIRR, style="primary")],
        [InlineKeyboardButton(text="Cancel", callback_data="order_cancel",
                              icon_custom_emoji_id=ID_CANCEL, style="danger")]
    ])
    await query.message.edit_text(
        f"{EMOJI_WALLET} <b>Choose a payment method</b>",
        parse_mode="HTML", reply_markup=kb
    )
    return STATE_PAYMENT_METHOD

async def payment_method_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    method = query.data.split(":")[1]
    context.user_data["pay_method"] = method

    if method == "wallet":
        return await process_wallet_purchase(update, context)
    elif method in ("cbe", "telebirr"):
        charged_price = context.user_data.get("charged_price", 0.0)
        if method == "cbe":
            account_name = CBE_RECEIVER_NAME
            account_number = CBE_PHONE
            instructions = "After the payment, reply with the <b>Transaction Link</b> (URL) from your CBE payment."
            example = "Example: <code>https://... </code>"
            image_to_send = IMG_CBE_TRANSACTION_ID
        else:
            account_name = EXPECTED_RECEIVER_NAME
            account_number = TELEBIRR_PHONE
            instructions = "After the payment, reply with the <b>Transaction ID</b>."
            example = "Example: <code>DG56K96NIK</code>"
            image_to_send = IMG_TRANSACTION_ID

        caption = (
            f"{EMOJI_WALLET} <b>Pay {int(charged_price)} ETB via {method.upper()}</b>\n\n"
            f"Send <b>{int(charged_price)} ETB</b> to:\n"
            f"Name: <b>{account_name}</b>\n"
            f"Number: <code>{account_number}</code>\n\n"
            f"{instructions}\n{example}"
        )
        cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="order_cancel",
                                                                 icon_custom_emoji_id=ID_CANCEL, style="danger")]])
        await clear_last_photo(context)
        msg = await context.bot.send_photo(chat_id=update.effective_chat.id, photo=image_to_send,
                                           caption=caption, parse_mode="HTML", reply_markup=cancel_kb)
        context.user_data['last_photo'] = (update.effective_chat.id, msg.message_id)
        return STATE_PAYMENT_TXN_ID
    return ConversationHandler.END

async def process_wallet_purchase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        db: FirestoreDatabase = context.bot_data["db"]
        user = update.effective_user
        if await db.is_banned(user.id):
            await query.message.reply_text(f"{EMOJI_CROSS} You are banned.", parse_mode="HTML")
            return ConversationHandler.END
        profile = await db.get_user_profile(user.id)
        balance = profile.get("balance", 0.0)
        charged_price = context.user_data.get("charged_price", 0.0)
        if balance < charged_price:
            await query.message.reply_text(
                f"{EMOJI_CROSS} <b>Insufficient Balance</b>\nRequired: {int(charged_price)}ETB\nYour Balance: {int(balance)}ETB",
                parse_mode="HTML", reply_markup=get_main_inline_keyboard()
            )
            await query.message.delete()
            return ConversationHandler.END
        if not await db.can_place_order(user.id):
            await query.message.reply_text(f"{EMOJI_CROSS} You have reached the daily order limit.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
            await query.message.delete()
            return ConversationHandler.END
        await query.message.edit_text("⏳ Processing order...", parse_mode="HTML")
        await place_order_after_verification(update, context, payment_method="wallet")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in process_wallet_purchase: {e}", exc_info=True)
        await query.message.reply_text(f"{EMOJI_WARNING} An internal error occurred. Please try again.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        await query.message.delete()
        return ConversationHandler.END

async def process_payment_txn_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_PAYMENT_TXN_ID
    user = update.effective_user
    method = context.user_data.get("pay_method")
    charged_price = context.user_data.get("charged_price", 0.0)
    db: FirestoreDatabase = context.bot_data["db"]

    reference = update.message.text.strip()
    if not reference:
        await update.message.reply_text(
            f"{EMOJI_CROSS} Please enter a valid reference.",
            parse_mode="HTML"
        )
        return STATE_PAYMENT_TXN_ID
    if await db.is_transaction_used(reference):
        await update.message.reply_text(
            f"{EMOJI_CROSS} This reference has already been used.",
            parse_mode="HTML",
            reply_markup=get_main_inline_keyboard()
        )
        return ConversationHandler.END
    verifying_msg = await update.message.reply_text("⏳ Verifying your payment...")
    result = await verify_payment(reference, method)

    if result:
        verified_amount = result.get("amount", 0.0)
        if verified_amount < charged_price:
            await verifying_msg.edit_text(
                f"{EMOJI_CROSS} Payment amount ({int(verified_amount)} ETB) is less than the order total ({int(charged_price)} ETB).",
                parse_mode="HTML",
                reply_markup=get_main_inline_keyboard()
            )
            return ConversationHandler.END
        await db.record_transaction_use(reference, user.id, verified_amount)
        await verifying_msg.delete()
        await place_order_after_verification(update, context, payment_method=method,
                                             txn_id=reference,
                                             verified_amount=verified_amount)
        return ConversationHandler.END
    else:
        await verifying_msg.delete()
        attempts = verify_attempts.get(user.id, 0) + 1
        verify_attempts[user.id] = attempts
        if attempts >= 3:
            verify_attempts.pop(user.id, None)
            await update.message.reply_text(
                f"{EMOJI_CROSS} Verification failed after 3 attempts. Please try again later or contact support.",
                parse_mode="HTML",
                reply_markup=get_main_inline_keyboard()
            )
            return ConversationHandler.END
        else:
            await update.message.reply_text(
                f"{EMOJI_CROSS} Not found. {3-attempts} tries left.\nRe‑enter the reference.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="order_cancel",
                                                                          icon_custom_emoji_id=ID_CANCEL)]])
            )
            return STATE_PAYMENT_TXN_ID

async def place_order_after_verification(update: Update, context: ContextTypes.DEFAULT_TYPE,
                                         payment_method: str = "wallet",
                                         txn_id: str = "",
                                         verified_amount: float = 0.0):
    if not update.effective_message:
        return
    try:
        db: FirestoreDatabase = context.bot_data["db"]
        user = update.effective_user
        api_client: G2BulkAPIClient = context.bot_data["api_client"]

        charged_price = context.user_data.get("charged_price", 0.0)

        if payment_method != "wallet" and verified_amount > 0:
            if verified_amount > charged_price:
                surplus = verified_amount - charged_price
                await db.update_balance(user.id, surplus)
                await update.effective_message.reply_text(
                    f"{EMOJI_MONEY} <b>Overpayment detected!</b>\n"
                    f"You sent <b>{int(verified_amount)} ETB</b>, but the order only costs <b>{int(charged_price)} ETB</b>.\n"
                    f"The surplus <b>{int(surplus)} ETB</b> has been added to your wallet balance.",
                    parse_mode="HTML"
                )

        if payment_method == "wallet":
            await db.update_balance(user.id, -charged_price)
            ref_bal = await db.get_referral_balance(user.id)
            if ref_bal > 0:
                deduct_from_ref = min(ref_bal, charged_price)
                await db.update_referral_balance(user.id, -deduct_from_ref)

        game_code = context.user_data.get("telegram_game_code", "Telegram")
        package_name = context.user_data.get("package_name")
        display_name = context.user_data.get("package_display_name", package_name)
        player_id = context.user_data.get("player_id")
        nickname = context.user_data.get("nickname")
        api_price = context.user_data.get("api_price")
        game_name = context.user_data.get("game_name")
        service_name = context.user_data.get("service_name")
        markup = context.user_data.get("markup", 0.0)

        logger.info(f"📤 Placing order with:")
        logger.info(f"  game_code: {game_code}")
        logger.info(f"  catalogue_name: {package_name}")
        logger.info(f"  player_id: {player_id}")

        idempotency_key = str(uuid.uuid4())
        pid = (player_id or "").strip()
        if not pid:
            await update.effective_message.reply_text(f"{EMOJI_CROSS} Missing recipient. Please re-enter your Telegram username.",
                                            parse_mode="HTML", reply_markup=get_main_inline_keyboard())
            return
        order_res = await api_client.place_order(
            game_code=game_code,
            catalogue_name=package_name,
            player_id=pid,
            idempotency_key=idempotency_key,
        )

        logger.info(f"📥 Order response: {order_res}")

        if order_res.get("success", False):
            api_order = order_res.get("order", {})
            api_order_id = str(api_order.get("order_id") or order_res.get("order_id") or uuid.uuid4().hex[:8])
            codes_delivered = ""
            if "codes" in order_res:
                codes_list = order_res.get("codes", [])
                if isinstance(codes_list, list):
                    codes_delivered = "\n".join([f"🔑 <code>{c}</code>" for c in codes_list])
                else:
                    codes_delivered = f"🔑 <code>{codes_list}</code>"
            elif "pin" in order_res:
                codes_delivered = f"🔑 <code>{order_res.get('pin')}</code>"
            elif "code" in order_res:
                codes_delivered = f"🔑 <code>{order_res.get('code')}</code>"

            await db.create_order(
                telegram_id=user.id, order_id=api_order_id, status="COMPLETED",
                game=game_name, service=service_name, player_id=player_id, nickname=nickname,
                package_name=package_name, api_price=api_price, charged_price=charged_price,
                markup=markup, api_response=str(order_res)
            )
            await db.increment_order_count(user.id)

            delivered_directly = not codes_delivered
            success_msg = (
                f"{EMOJI_SUCCESS} <b>Purchase Successful!</b>\n\n"
                f"{EMOJI_ORDER} <b>Order ID:</b> <code>{api_order_id}</code>\n"
                f"{EMOJI_USER} <b>Nickname:</b> <code>{nickname}</code>\n"
                f"{EMOJI_USER} <b>Username:</b> <code>{player_id}</code>\n"
                f"{EMOJI_GAME} <b>Product:</b> {game_name}\n"
                f"{EMOJI_ORDER} <b>Service:</b> {service_name}\n"
                f"{EMOJI_MONEY} <b>Package:</b> {display_name}\n"
                f"{EMOJI_MONEY} <b>Charged:</b> {int(charged_price)}ETB\n"
                f"{EMOJI_CALENDAR} <b>Date:</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
                f"{EMOJI_SUCCESS} <b>Status:</b> Completed"
            )
            if delivered_directly:
                success_msg += f"\n\n✨ <b>Delivered directly</b> to <code>{player_id}</code>'s Telegram account."
            elif codes_delivered:
                success_msg += f"\n\n🎁 <b>Redeem Code:</b>\n{codes_delivered}\n\n_Redeem this code in your Telegram account to activate._"
            if payment_method != "wallet":
                success_msg += f"\n\n{EMOJI_WALLET} <b>Paid via:</b> {payment_method.upper()} (Ref: {txn_id})"
            await update.effective_message.reply_text(success_msg, parse_mode="HTML", reply_markup=get_main_inline_keyboard())
            await update.effective_message.delete()

            proof_text = (
                f"{EMOJI_ORDER} <b>New Purchase</b>\n"
                f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
                f"{EMOJI_GAME} {game_name}\n"
                f"{EMOJI_MONEY} {display_name} – {int(charged_price)}ETB\n"
                f"🆔 Order: <code>{api_order_id}</code>\n"
                f"{EMOJI_WALLET} Payment: {payment_method.upper()}"
            )
            await report_event(context, proof_text)
        else:
            err_msg = order_res.get("message") or "Gateway failed."
            if payment_method == "wallet":
                await db.update_balance(user.id, charged_price)
            await update.effective_message.reply_text(
                f"{EMOJI_CROSS} <b>Purchase Failed</b>\n\n⚠️ {err_msg}",
                parse_mode="HTML", reply_markup=get_main_inline_keyboard()
            )
            await update.effective_message.delete()
            await report_event(context,
                f"{EMOJI_CROSS} <b>Order Failed</b>\n"
                f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
                f"{EMOJI_GAME} {game_name} / {display_name}\n"
                f"🆔 Player: <code>{player_id}</code>\n"
                f"{EMOJI_MONEY} Charged: {int(charged_price)} ETB\n"
                f"⚠️ Error: {err_msg}"
            )
        context.user_data.clear()
    except Exception as e:
        logger.error(f"Error in place_order_after_verification: {e}", exc_info=True)
        await update.effective_message.reply_text(f"{EMOJI_WARNING} An internal error occurred. Please try again.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        await update.effective_message.delete()
        await report_event(context,
            f"{EMOJI_WARNING} <b>Order Internal Error</b>\n"
            f"{EMOJI_USER} {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)\n"
            f"💥 {type(e).__name__}: {e}"
        )

async def process_order_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    user = update.effective_user
    pkg = context.user_data.get("package_display_name", context.user_data.get("package_name", "?"))
    price = context.user_data.get("charged_price", 0.0)
    context.user_data.clear()
    await query.message.reply_text(f"{EMOJI_CROSS} Order cancelled.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
    await query.message.delete()
    await report_event(context,
        f"{EMOJI_CROSS} <b>Order Cancelled</b> (user)\n"
        f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
        f"{EMOJI_ORDER} {pkg}\n"
        f"{EMOJI_MONEY} {int(price)} ETB"
    )
    return ConversationHandler.END

async def process_order_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    package_name = context.user_data.get("package_display_name", context.user_data.get("package_name", "package"))
    prompt = f"{EMOJI_USER} Enter recipient's username for {package_name}:"
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    await query.message.edit_text(prompt, parse_mode="HTML", reply_markup=cancel_kb)
    return STATE_ENTER_UID

async def back_to_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    text = f"{EMOJI_GAME} <b>Choose a Telegram service:</b>"
    await query.message.edit_text(text,
                                  parse_mode="HTML",
                                  reply_markup=get_service_inline_keyboard())
    return STATE_SERVICE_SELECT

# ===================================================================
# DEPOSIT FLOW
# ===================================================================
async def deposit_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await maintenance_check(update, context):
        return ConversationHandler.END
    if not await check_channel_membership(update, context):
        return ConversationHandler.END
    await register_user_implicit(update, context)
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    text = (
        f"{EMOJI_DEPOSIT} <b>Choose a deposit method</b>\n\n"
        f"Select how you'd like to add funds to your balance."
    )
    if query.message.photo or query.message.video or query.message.document or query.message.animation:
        await query.message.delete()
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            parse_mode="HTML",
            reply_markup=get_deposit_keyboard()
        )
    else:
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=get_deposit_keyboard())
    return STATE_DEPOSIT_AMOUNT

async def deposit_method_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    method = (query.data or "").split(":", 1)[1] if ":" in (query.data or "") else ""
    if method == "cbe":
        context.user_data["dep_method"] = "cbe"
        text = (
            f"{EMOJI_CBE} <b>Deposit via CBE</b>\n\n"
            f"Please enter the amount (in ETB) you wish to deposit.\n"
            f"Minimum: <b>{MIN_DEPOSIT_BIRR} ETB</b>\n"
            f"Maximum: <b>{MAX_DEPOSIT_LIMIT} ETB</b>"
        )
        cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                                 icon_custom_emoji_id=ID_CANCEL, style="danger")]])
        if query.message.photo or query.message.video or query.message.document or query.message.animation:
            await query.message.delete()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=text,
                                           parse_mode="HTML", reply_markup=cancel_kb)
        else:
            await query.message.edit_text(text, parse_mode="HTML", reply_markup=cancel_kb)
        return STATE_DEPOSIT_AMOUNT
    else:
        context.user_data["dep_method"] = "telebirr"
        text = (
            f"{EMOJI_DEPOSIT} <b>Deposit via Telebirr</b>\n\n"
            f"Please enter the amount (in ETB) you wish to deposit.\n"
            f"Minimum: <b>{MIN_DEPOSIT_BIRR} ETB</b>\n"
            f"Maximum: <b>{MAX_DEPOSIT_LIMIT} ETB</b>"
        )
        cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                                 icon_custom_emoji_id=ID_CANCEL, style="danger")]])
        if query.message.photo or query.message.video or query.message.document or query.message.animation:
            await query.message.delete()
            await context.bot.send_message(chat_id=update.effective_chat.id, text=text,
                                           parse_mode="HTML", reply_markup=cancel_kb)
        else:
            await query.message.edit_text(text, parse_mode="HTML", reply_markup=cancel_kb)
        return STATE_DEPOSIT_AMOUNT

async def deposit_amount_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_DEPOSIT_AMOUNT
    amount_text = update.message.text.strip()
    try:
        amount = float(amount_text)
        if amount < MIN_DEPOSIT_BIRR:
            await update.message.reply_text(f"{EMOJI_CROSS} Minimum deposit is {MIN_DEPOSIT_BIRR} ETB.", parse_mode="HTML")
            return STATE_DEPOSIT_AMOUNT
        if amount > MAX_DEPOSIT_LIMIT:
            await update.message.reply_text(f"{EMOJI_CROSS} Maximum deposit is {MAX_DEPOSIT_LIMIT} ETB.", parse_mode="HTML")
            return STATE_DEPOSIT_AMOUNT
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid amount.", parse_mode="HTML")
        return STATE_DEPOSIT_AMOUNT
    context.user_data["intended_amount"] = amount
    method = context.user_data.get("dep_method", "telebirr")
    if method == "cbe":
        caption = (
            f"{EMOJI_CBE} <b>Send {int(amount)} ETB to:</b>\n"
            f"Account: <b>CBE</b>\n"
            f"Number: <code>{CBE_PHONE}</code>\n"
            f"Name: <b>{CBE_RECEIVER_NAME}</b>\n\n"
            "After the payment, reply with the <b>Transaction Link</b> (URL) from your CBE payment.\n"
            "Example: <code>https://... </code>"
        )
        image_to_send = IMG_CBE_TRANSACTION_ID
    else:
        caption = (
            f"{EMOJI_TELEBIRR} <b>Send {int(amount)} ETB to:</b>\n"
            f"Name: <b>{EXPECTED_RECEIVER_NAME}</b>\n"
            f"Number: <code>{TELEBIRR_PHONE}</code>\n\n"
            "After the payment, reply with the <b>Transaction ID</b>.\n"
            "Example: <code>DG56K96NIK</code>"
        )
        image_to_send = IMG_TRANSACTION_ID
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    await clear_last_photo(context)
    msg = await update.message.reply_photo(photo=image_to_send, caption=caption,
                                     parse_mode="HTML", reply_markup=cancel_kb)
    context.user_data['last_photo'] = (update.effective_chat.id, msg.message_id)
    return STATE_DEPOSIT_TRANSACTION_ID

async def deposit_transaction_id_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_DEPOSIT_TRANSACTION_ID
    user_id = update.effective_user.id
    db: FirestoreDatabase = context.bot_data["db"]
    method = context.user_data.get("dep_method", "telebirr")

    reference = update.message.text.strip()
    if not reference:
        await update.message.reply_text(f"{EMOJI_CROSS} Please enter a valid reference (Transaction ID or Link).", parse_mode="HTML")
        return STATE_DEPOSIT_TRANSACTION_ID

    if await db.is_transaction_used(reference):
        await update.message.reply_text(f"{EMOJI_CROSS} This reference has already been used.", parse_mode="HTML")
        return ConversationHandler.END

    verifying_msg = await update.message.reply_text("⏳ Verifying your payment...")
    result = await verify_payment(reference, method)

    if result:
        amount = result["amount"]
        intended = context.user_data.get("intended_amount", amount)

        if amount < MIN_DEPOSIT_BIRR:
            await verifying_msg.edit_text(f"{EMOJI_CROSS} Amount too low.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
            return ConversationHandler.END

        deposit_id = await db.create_deposit(user_id, method, amount, "ETB", "")
        await db.approve_deposit(deposit_id, f"Auto-approved Ref: {reference}")
        await db.record_transaction_use(reference, user_id, amount)

        verify_attempts.pop(user_id, None)
        await verifying_msg.edit_text(f"{EMOJI_SUCCESS} Payment verified! <b>{int(amount)} ETB</b> added.", parse_mode="HTML")

        if amount > intended:
            await update.message.reply_text(
                f"{EMOJI_WARNING} You deposited more than you specified (<b>{int(intended)} ETB</b>). "
                f"The extra <b>{int(amount - intended)} ETB</b> has also been added to your balance. "
                "If this was a mistake, please withdraw or contact admin.",
                parse_mode="HTML"
            )

        await update.message.reply_text("📸 You may send a screenshot for records.",
                                        parse_mode="HTML", reply_markup=get_main_inline_keyboard())

        user = update.effective_user
        for admin_id in ADMIN_CHAT_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"{EMOJI_MONEY} <b>Auto‑Approved Deposit</b>\n"
                        f"{EMOJI_USER} User: {user.mention_html()} (ID: <code>{user.id}</code>)\n"
                        f"{EMOJI_MONEY} Amount: <b>{int(amount)} ETB</b>\n"
                        f"🔢 Ref: <code>{reference}</code>\n"
                        f"{EMOJI_CALENDAR} {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC"
                    ),
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.error(f"Failed to notify admin {admin_id}: {e}")

        await report_event(context,
            f"{EMOJI_MONEY} <b>Deposit (Auto)</b>\n"
            f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
            f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
            f"🔢 Ref: <code>{reference}</code>"
        )
        return ConversationHandler.END

    await verifying_msg.delete()
    attempts = verify_attempts.get(user_id, 0) + 1
    verify_attempts[user_id] = attempts
    if attempts >= 3:
        verify_attempts.pop(user_id, None)
        await update.message.reply_text(
            f"{EMOJI_CROSS} Could not verify automatically after 3 tries. "
            "Please double‑check the reference and try again later, or contact support.",
            parse_mode="HTML", reply_markup=get_main_inline_keyboard()
        )
        return ConversationHandler.END
    else:
        await update.message.reply_text(
            f"{EMOJI_CROSS} Not found. {3-attempts} tries left.\nRe‑enter the reference.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="cancel_action",
                                                                      icon_custom_emoji_id=ID_CANCEL)]])
        )
        return STATE_DEPOSIT_TRANSACTION_ID

# ===================================================================
# WITHDRAW FLOW
# ===================================================================
async def withdraw_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await maintenance_check(update, context):
        return ConversationHandler.END
    if not await check_channel_membership(update, context):
        return ConversationHandler.END
    await register_user_implicit(update, context)
    query = update.callback_query
    await query.answer()
    await clear_last_photo(context)
    db: FirestoreDatabase = context.bot_data["db"]
    profile = await db.get_user_profile(update.effective_user.id)
    available = profile["balance"] - profile["referral_balance"]
    if available < MIN_WITHDRAW_BIRR:
        text = f"{EMOJI_CROSS} Minimum withdrawal is {MIN_WITHDRAW_BIRR} ETB.\nYour withdrawable balance (non-referral) is {int(available)} ETB."
        if query.message.photo or query.message.video or query.message.document or query.message.animation:
            await query.message.delete()
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=text,
                parse_mode="HTML",
                reply_markup=get_main_inline_keyboard()
            )
        else:
            await query.message.edit_text(text, parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        return ConversationHandler.END
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    text = f"{EMOJI_TELEBIRR} <b>Enter your Telebirr account number / phone:</b>\n(e.g., 0967197797)"
    if query.message.photo or query.message.video or query.message.document or query.message.animation:
        await query.message.delete()
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            parse_mode="HTML",
            reply_markup=cancel_kb
        )
    else:
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=cancel_kb)
    return STATE_WITHDRAW_ACCOUNT

async def withdraw_account_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_WITHDRAW_ACCOUNT
    account = update.message.text.strip()
    if not account:
        await update.message.reply_text(f"{EMOJI_CROSS} Please enter a valid account.", parse_mode="HTML")
        return STATE_WITHDRAW_ACCOUNT
    context.user_data["withdraw_account"] = account
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    await update.message.reply_text(f"{EMOJI_USER} <b>Enter your nickname (shown to admin):</b>", parse_mode="HTML", reply_markup=cancel_kb)
    return STATE_WITHDRAW_NICKNAME

async def withdraw_nickname_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_WITHDRAW_NICKNAME
    nickname = update.message.text.strip()
    if not nickname:
        await update.message.reply_text(f"{EMOJI_CROSS} Please enter your nickname.", parse_mode="HTML")
        return STATE_WITHDRAW_NICKNAME
    context.user_data["withdraw_nickname"] = nickname
    db: FirestoreDatabase = context.bot_data["db"]
    profile = await db.get_user_profile(update.effective_user.id)
    available = profile["balance"] - profile["referral_balance"]
    cancel_kb = InlineKeyboardMarkup([[InlineKeyboardButton(text="Cancel", callback_data="cancel_action",
                                                             icon_custom_emoji_id=ID_CANCEL, style="danger")]])
    await update.message.reply_text(
        f"{EMOJI_WITHDRAW} <b>Withdraw via Telebirr</b>\nWithdrawable balance: {int(available)} ETB\nMinimum: {MIN_WITHDRAW_BIRR} ETB\nFee: {WITHDRAWAL_FEE_PERCENT*100:.1f}%\n"
        f"Enter the amount to withdraw:",
        parse_mode="HTML", reply_markup=cancel_kb
    )
    return STATE_WITHDRAW_AMOUNT

async def withdraw_amount_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return STATE_WITHDRAW_AMOUNT
    amount_text = update.message.text.strip()
    try:
        amount = float(amount_text)
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid amount.", parse_mode="HTML")
        return STATE_WITHDRAW_AMOUNT
    db: FirestoreDatabase = context.bot_data["db"]
    profile = await db.get_user_profile(update.effective_user.id)
    available = profile["balance"] - profile["referral_balance"]
    if amount < MIN_WITHDRAW_BIRR:
        await update.message.reply_text(f"{EMOJI_CROSS} Minimum {MIN_WITHDRAW_BIRR} ETB.", parse_mode="HTML")
        return STATE_WITHDRAW_AMOUNT
    if amount > MAX_WITHDRAW_LIMIT:
        await update.message.reply_text(f"{EMOJI_CROSS} Maximum {MAX_WITHDRAW_LIMIT} ETB.", parse_mode="HTML")
        return STATE_WITHDRAW_AMOUNT
    fee = amount * WITHDRAWAL_FEE_PERCENT
    total_needed = amount + fee
    if total_needed > available:
        await update.message.reply_text(f"{EMOJI_CROSS} Insufficient withdrawable balance (need {int(total_needed)} with fee).", parse_mode="HTML")
        return STATE_WITHDRAW_AMOUNT
    context.user_data["withdraw_amount"] = amount
    context.user_data["withdraw_fee"] = fee
    context.user_data["withdraw_method"] = "telebirr"
    await update.message.reply_text(
        f"<b>Confirm withdrawal of {int(amount)} ETB (fee {int(fee)} ETB) to {context.user_data['withdraw_account']}</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(text="Confirm", callback_data="withdraw_confirm",
                                  icon_custom_emoji_id=ID_CONFIRM, style="success")],
            [InlineKeyboardButton(text="Cancel", callback_data="withdraw_cancel",
                                  icon_custom_emoji_id=ID_CANCEL, style="danger")],
        ])
    )
    return STATE_WITHDRAW_CONFIRM

async def withdraw_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "withdraw_cancel":
        await query.message.reply_text(f"{EMOJI_CROSS} Withdrawal cancelled.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        await query.message.delete()
        return ConversationHandler.END
    db: FirestoreDatabase = context.bot_data["db"]
    user = update.effective_user
    amount = context.user_data["withdraw_amount"]
    fee = context.user_data.get("withdraw_fee", 0)
    method = context.user_data["withdraw_method"]
    account = context.user_data["withdraw_account"]
    nickname = context.user_data.get("withdraw_nickname", "N/A")
    profile = await db.get_user_profile(user.id)
    available = profile["balance"] - profile["referral_balance"]
    if (amount + fee) > available:
        await query.message.reply_text(f"{EMOJI_CROSS} Balance changed.", parse_mode="HTML", reply_markup=get_main_inline_keyboard())
        await query.message.delete()
        return ConversationHandler.END
    withdrawal_id = await db.create_withdrawal(user.id, method, amount, "ETB", account, nickname, fee)
    caption = (
        f"{EMOJI_WITHDRAW} <b>New Withdrawal Request</b>\n"
        f"{EMOJI_USER} User: {user.mention_html()}\n"
        f"{EMOJI_TELEBIRR} Account: {account}\n"
        f"{EMOJI_USER} Nickname: {nickname}\n"
        f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
        f"{EMOJI_MONEY} Fee: {int(fee)} ETB\n"
        f"🆔 Withdrawal ID: <code>{format_withdrawal_id(withdrawal_id)}</code>"
    )
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Approve", callback_data=f"admin_approve_wth:{withdrawal_id}",
                                 icon_custom_emoji_id=ID_CONFIRM),
            InlineKeyboardButton(text="Decline", callback_data=f"admin_decline_wth:{withdrawal_id}",
                                 icon_custom_emoji_id=ID_CANCEL)
        ]
    ])
    for admin_id in ADMIN_CHAT_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=caption, parse_mode="HTML", reply_markup=admin_kb)
        except Exception as e:
            logger.error(f"Could not send withdrawal notification to admin {admin_id}: {e}")
    await query.message.reply_text(
        f"{EMOJI_SUCCESS} Withdrawal request submitted!\nAmount: {int(amount)} ETB to {account}",
        parse_mode="HTML", reply_markup=get_main_inline_keyboard()
    )
    await query.message.delete()
    await report_event(context,
        f"{EMOJI_WITHDRAW} <b>New Withdrawal Request</b>\n"
        f"{EMOJI_USER} {user.mention_html()} (ID: <code>{user.id}</code>)\n"
        f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
        f"{EMOJI_TELEBIRR} Account: {account}\n"
        f"🆔 Withdrawal ID: <code>{format_withdrawal_id(withdrawal_id)}</code>"
    )
    return ConversationHandler.END

# ===================================================================
# ADMIN PANEL
# ===================================================================
async def admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        await update.message.reply_text(f"{EMOJI_CROSS} Unauthorized.", parse_mode="HTML")
        return ConversationHandler.END
    await update.message.reply_text("🔐 Enter admin password:")
    return STATE_ADMIN_LOGIN

async def admin_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.message.text.strip() == ADMIN_PASSWORD:
        context.user_data["admin_authenticated"] = True
        await update.message.reply_text(f"{EMOJI_SUCCESS} Access granted.", parse_mode="HTML", reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN
    else:
        await update.message.reply_text(f"{EMOJI_CROSS} Incorrect password. Try again or /cancel.", parse_mode="HTML")
        return STATE_ADMIN_LOGIN

async def admin_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MAINTENANCE_MODE, REPORT_EVENTS
    query = update.callback_query
    await query.answer()
    data = query.data
    db: FirestoreDatabase = context.bot_data["db"]

    if data.startswith("admin_approve_dep:"):
        await admin_approve_dep_callback(update, context)
        return STATE_ADMIN_MANAGE_DEPOSITS
    elif data.startswith("admin_decline_dep:"):
        await admin_decline_dep_callback(update, context)
        return STATE_ADMIN_MANAGE_DEPOSITS
    elif data.startswith("admin_approve_wth:"):
        await admin_approve_wth_callback(update, context)
        return STATE_ADMIN_MANAGE_WITHDRAWALS
    elif data.startswith("admin_decline_wth:"):
        await admin_decline_wth_callback(update, context)
        return STATE_ADMIN_MANAGE_WITHDRAWALS

    if data == "admin_dashboard":
        stats = await db.get_dashboard_stats()
        dashboard_text = (
            f"{EMOJI_INFO} <b>Dashboard</b>\n\n"
            f"{EMOJI_USER} Total Users: {stats['total_users']}\n"
            f"{EMOJI_MONEY} Total Deposits: {stats['total_deposits']} (Amount: {int(stats['total_deposit_amount'])} ETB)\n"
            f"{EMOJI_CLOCK} Pending Deposits: {stats['pending_deposits']}\n"
            f"{EMOJI_MONEY} Total Withdrawals: {stats['total_withdrawals']} (Amount: {int(stats['total_withdrawal_amount'])} ETB)\n"
            f"{EMOJI_CLOCK} Pending Withdrawals: {stats['pending_withdrawals']}\n"
            f"{EMOJI_ORDER} Total Orders: {stats['total_orders']}\n"
            f"{EMOJI_MONEY} Today's Revenue: {int(stats['revenue_today'])} ETB\n"
            f"{EMOJI_INFO} Maintenance: {'ON' if MAINTENANCE_MODE else 'OFF'}"
        )
        await query.message.edit_text(dashboard_text, parse_mode="HTML", reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN

    elif data == "admin_deposits":
        pending = await db.get_pending_deposits()
        if not pending:
            await query.message.edit_text(f"{EMOJI_INFO} No pending deposits.", parse_mode="HTML", reply_markup=get_admin_keyboard())
            return STATE_ADMIN_MAIN
        text = f"{EMOJI_MONEY} <b>Pending Deposits</b>\n\n"
        for dep in pending:
            text += (
                f"🆔 <code>{format_deposit_id(int(dep['id']))}</code> | User: {dep['user_id']}\n"
                f"Amount: {int(dep['amount'])} ETB | Method: {dep['method']}\n"
                f"Date: {dep['created_at'][:10]}\n\n"
            )
        keyboard = [
            [InlineKeyboardButton(f"Approve {format_deposit_id(int(dep['id']))}", callback_data=f"admin_approve_dep:{dep['id']}",
                                  icon_custom_emoji_id=ID_CONFIRM),
             InlineKeyboardButton(f"Decline {format_deposit_id(int(dep['id']))}", callback_data=f"admin_decline_dep:{dep['id']}",
                                  icon_custom_emoji_id=ID_CANCEL)]
            for dep in pending
        ]
        keyboard.append([InlineKeyboardButton("Back", callback_data="admin_back",
                                              icon_custom_emoji_id=ID_BACK)])
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))
        return STATE_ADMIN_MANAGE_DEPOSITS

    elif data == "admin_withdrawals":
        pending = await db.get_pending_withdrawals()
        if not pending:
            await query.message.edit_text(f"{EMOJI_INFO} No pending withdrawals.", parse_mode="HTML", reply_markup=get_admin_keyboard())
            return STATE_ADMIN_MAIN
        text = f"{EMOJI_MONEY} <b>Pending Withdrawals</b>\n\n"
        for w in pending:
            w_id = w["id"]
            text += (
                f"🆔 <code>{format_withdrawal_id(w_id)}</code> | User: {w['user_id']}\n"
                f"Amount: {int(w['amount'])} ETB | Account: {w['account']}\n"
                f"Nickname: {w['nickname']} | Fee: {int(w.get('fee', 0))} ETB\n"
                f"Date: {w['created_at'][:10]}\n\n"
            )
        keyboard = [
            [InlineKeyboardButton(f"Approve {format_withdrawal_id(w['id'])}", callback_data=f"admin_approve_wth:{w['id']}",
                                  icon_custom_emoji_id=ID_CONFIRM),
             InlineKeyboardButton(f"Decline {format_withdrawal_id(w['id'])}", callback_data=f"admin_decline_wth:{w['id']}",
                                  icon_custom_emoji_id=ID_CANCEL)]
            for w in pending
        ]
        keyboard.append([InlineKeyboardButton("Back", callback_data="admin_back",
                                              icon_custom_emoji_id=ID_BACK)])
        await query.message.edit_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))
        return STATE_ADMIN_MANAGE_WITHDRAWALS

    elif data == "admin_promo":
        await query.message.edit_text(f"{EMOJI_MONEY} <b>Promo Codes Management</b>", parse_mode="HTML",
                                      reply_markup=get_admin_promo_keyboard())
        return STATE_ADMIN_MAIN
    elif data == "admin_promo_create":
        await query.message.edit_text(
            f"{EMOJI_ADD} <b>Create Promo Code</b>\n\nFormat: <code>/gencode amount [max_uses] [code]</code>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_CREATE_CODE
    elif data == "admin_promo_list":
        codes = await db.list_promo_codes()
        if not codes:
            text = f"{EMOJI_INFO} No active promo codes."
        else:
            text = f"{EMOJI_MONEY} <b>Active Promo Codes</b>\n\n"
            for c in codes:
                text += f"<code>{c['code']}</code>: {int(c['amount'])} ETB | {c['used_count']}/{c['max_uses']} used\n"
        await query.message.edit_text(text, parse_mode="HTML",
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back",
                                                                                                icon_custom_emoji_id=ID_BACK)]]))
        return STATE_ADMIN_MAIN
    elif data == "admin_promo_delete":
        await query.message.edit_text(
            f"{EMOJI_DELETE} <b>Delete Promo Code</b>\n\nReply with the code (or use /delcode):",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_DELETE_CODE
    elif data == "admin_broadcast":
        await query.message.edit_text(
            f"{EMOJI_MEGAPHONE} <b>Broadcast Message</b>\n\nReply with the message you want to send to all users:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_BROADCAST
    elif data == "admin_referral":
        await query.message.edit_text(
            f"{EMOJI_USER} <b>Referral Lookup</b>\n\nEnter the user's Telegram ID:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_REFERRAL_INPUT
    elif data == "admin_search_by_id":
        await query.message.edit_text(
            f"{EMOJI_SEARCH} <b>Search by ID</b>\n\nSelect the type:",
            parse_mode="HTML",
            reply_markup=get_search_by_id_keyboard()
        )
        return STATE_ADMIN_SEARCH_BY_ID
    elif data == "admin_settings":
        await query.message.edit_text(f"{EMOJI_SETTINGS} <b>Settings & Tools</b>", parse_mode="HTML",
                                      reply_markup=get_admin_settings_keyboard())
        return STATE_ADMIN_MAIN
    elif data == "admin_user_manage":
        await query.message.edit_text(f"{EMOJI_USER} <b>User Management</b>", parse_mode="HTML",
                                      reply_markup=get_user_manage_keyboard())
        return STATE_ADMIN_MAIN
    elif data == "admin_ban":
        await query.message.edit_text(f"{EMOJI_BAN} <b>Ban User</b>\n\nEnter the user's Telegram ID:", parse_mode="HTML",
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_user_manage",
                                                                                                icon_custom_emoji_id=ID_BACK)]]))
        return STATE_ADMIN_BAN
    elif data == "admin_unban":
        await query.message.edit_text(f"{EMOJI_UNBAN} <b>Unban User</b>\n\nEnter the user's Telegram ID:", parse_mode="HTML",
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_user_manage",
                                                                                                icon_custom_emoji_id=ID_BACK)]]))
        return STATE_ADMIN_UNBAN
    elif data == "admin_set_balance":
        await query.message.edit_text(f"{EMOJI_MONEY} <b>Set Balance</b>\n\nEnter: <code>user_id amount</code>",
                                      parse_mode="HTML",
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_user_manage",
                                                                                                icon_custom_emoji_id=ID_BACK)]]))
        return STATE_ADMIN_SETBALANCE
    elif data == "admin_set_product_price":
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton("Telegram Stars", callback_data="admin_price_type:stars",
                                  icon_custom_emoji_id=ID_STAR)],
            [InlineKeyboardButton("Telegram Premium", callback_data="admin_price_type:premium",
                                  icon_custom_emoji_id=ID_PREMIUM)],
            [InlineKeyboardButton("Back", callback_data="admin_back",
                                  icon_custom_emoji_id=ID_BACK)],
        ])
        await query.message.edit_text("Select product type to set price:", parse_mode="HTML", reply_markup=kb)
        return STATE_ADMIN_SET_PRICE_TYPE
    elif data.startswith("admin_price_type:"):
        ptype = data.split(":")[1]
        context.user_data["admin_price_type"] = ptype
        catalog_service: CatalogService = context.bot_data["catalog_service"]
        if ptype == "stars":
            packages = await catalog_service.get_telegram_stars_packages()
        else:
            packages = await catalog_service.get_telegram_premium_plans()
        if not packages:
            await query.message.edit_text("No packages found.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_back", icon_custom_emoji_id=ID_BACK)]]))
            return STATE_ADMIN_MAIN
        kb_buttons = []
        for pkg in packages:
            name = pkg.get("name") or pkg.get("title") or "Package"
            price = pkg.get("_override_price")
            if price is None:
                api_price = pkg.get("unit_price") or pkg.get("price") or pkg.get("amount") or 0.0
                markup = await catalog_service.get_telegram_stars_markup() if ptype == "stars" else await catalog_service.get_telegram_premium_markup()
                price = api_price_to_birr(api_price, markup)
            product_id = pkg.get("id") or pkg.get("code") or pkg.get("name")
            kb_buttons.append(InlineKeyboardButton(f"{name} - {int(price)} ETB", callback_data=f"admin_price_select:{product_id}"))
        kb_buttons.append(InlineKeyboardButton("Back", callback_data="admin_back", icon_custom_emoji_id=ID_BACK))
        grid = [[btn] for btn in kb_buttons]
        await query.message.edit_text("Select package to set price:", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(grid))
        return STATE_ADMIN_SET_PRICE_SELECT
    elif data.startswith("admin_price_select:"):
        product_id = data.split(":")[1]
        context.user_data["admin_price_product_id"] = product_id
        await query.message.edit_text("Enter new price in ETB for this product (or 0 to remove override):", parse_mode="HTML",
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="admin_back", icon_custom_emoji_id=ID_BACK)]]))
        return STATE_ADMIN_SET_PRICE_INPUT
    elif data == "admin_toggle_maintenance":
        MAINTENANCE_MODE = not MAINTENANCE_MODE
        await db.save_setting("maintenance_mode", "1" if MAINTENANCE_MODE else "0")
        await query.message.reply_text(
            f"{EMOJI_TOGGLE} Maintenance mode has been {'ENABLED' if MAINTENANCE_MODE else 'DISABLED'}.",
            parse_mode="HTML", reply_markup=get_admin_settings_keyboard()
        )
        await query.message.delete()
        return STATE_ADMIN_MAIN
    elif data == "admin_toggle_reports":
        REPORT_EVENTS = not REPORT_EVENTS
        await db.save_setting("report_events", "1" if REPORT_EVENTS else "0")
        await query.message.reply_text(
            f"{EMOJI_TOGGLE} Reports have been {'ENABLED' if REPORT_EVENTS else 'DISABLED'}.",
            parse_mode="HTML", reply_markup=get_admin_settings_keyboard()
        )
        await query.message.delete()
        return STATE_ADMIN_MAIN
    elif data == "admin_stars_markup":
        await query.message.edit_text(
            f"{EMOJI_STAR} <b>Set Telegram Stars Markup</b>\n\nCurrent: <b>{int(TELEGRAM_STARS_MARKUP)} ETB</b>\n"
            "Enter the fixed markup amount in ETB (e.g., 10) that will be added to the base price.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_settings",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_STARS_MARKUP
    elif data == "admin_premium_markup":
        await query.message.edit_text(
            f"{EMOJI_PREMIUM} <b>Set Telegram Premium Markup</b>\n\nCurrent: <b>{int(TELEGRAM_PREMIUM_MARKUP)} ETB</b>\n"
            "Enter the fixed markup amount in ETB (e.g., 10) that will be added to the base price.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_settings",
                                                                      icon_custom_emoji_id=ID_BACK)]])
        )
        return STATE_ADMIN_PREMIUM_MARKUP
    elif data == "admin_back":
        await query.message.edit_text(f"{EMOJI_INFO} <b>Admin Panel</b>", parse_mode="HTML",
                                      reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN
    elif data == "admin_close":
        await query.message.delete()
        return ConversationHandler.END

    return STATE_ADMIN_MAIN

# ---------- Admin price input ----------
async def admin_set_price_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    try:
        new_price = float(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ Invalid number. Please enter a valid amount (e.g., 150).")
        return STATE_ADMIN_SET_PRICE_INPUT
    product_id = context.user_data.get("admin_price_product_id")
    ptype = context.user_data.get("admin_price_type", "stars")
    db: FirestoreDatabase = context.bot_data["db"]
    if new_price <= 0:
        await db.set_product_price_override(product_id, None, ptype)
        await update.message.reply_text(f"✅ Price override removed for product.")
    else:
        await db.set_product_price_override(product_id, new_price, ptype)
        await update.message.reply_text(f"✅ Price set to {int(new_price)} ETB for product.")
    await update.message.reply_text("Returning to admin panel.", reply_markup=get_admin_keyboard())
    return STATE_ADMIN_MAIN

# ---------- Admin callbacks ----------
async def admin_approve_dep_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    _, deposit_id = query.data.split(":")
    db: FirestoreDatabase = context.bot_data["db"]
    success = await db.approve_deposit(int(deposit_id))
    if success:
        deposit = await db.get_deposit_by_id(int(deposit_id))
        await context.bot.send_message(deposit["user_id"], f"{EMOJI_SUCCESS} Deposit of {int(deposit['amount'])} ETB approved!", parse_mode="HTML")
        await query.message.edit_text(f"{EMOJI_SUCCESS} Deposit {format_deposit_id(int(deposit_id))} approved.", parse_mode="HTML")
        await report_event(context,
            f"{EMOJI_SUCCESS} <b>Deposit Approved</b>\n"
            f"{EMOJI_USER} User ID: <code>{deposit['user_id']}</code>\n"
            f"{EMOJI_MONEY} Amount: {int(deposit['amount'])} {deposit.get('currency','ETB')}\n"
            f"{EMOJI_TELEBIRR} Method: {deposit.get('method','?')}\n"
            f"🆔 Deposit: <code>{format_deposit_id(int(deposit_id))}</code>\n"
            f"{EMOJI_USER} By admin: {update.effective_user.mention_html()}"
        )
    else:
        await query.answer("Deposit not found or already processed.", show_alert=True)
    return STATE_ADMIN_MANAGE_DEPOSITS

async def admin_decline_dep_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    _, deposit_id = query.data.split(":")
    pending_decline[f"dep_{deposit_id}"] = True
    await query.message.reply_text(f"{EMOJI_INFO} Reply with the reason for declining deposit {format_deposit_id(int(deposit_id))}:", parse_mode="HTML")
    await query.message.edit_reply_markup(reply_markup=None)
    await report_event(context,
        f"{EMOJI_CROSS} <b>Deposit Declined</b> (pending reason)\n"
        f"🆔 Deposit: <code>{format_deposit_id(int(deposit_id))}</code>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()}"
    )
    return STATE_ADMIN_MANAGE_DEPOSITS

async def admin_approve_wth_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    _, w_id = query.data.split(":")
    db: FirestoreDatabase = context.bot_data["db"]
    admin_id = update.effective_user.id
    success = await db.approve_withdrawal(w_id, admin_id=admin_id)
    if success:
        w = await db.get_withdrawal_by_id(w_id)
        await context.bot.send_message(w["user_id"], f"{EMOJI_SUCCESS} Withdrawal of {int(w['amount'])} ETB to {w['account']} approved!", parse_mode="HTML")
        await query.message.edit_text(f"{EMOJI_SUCCESS} Withdrawal {format_withdrawal_id(w_id)} approved.", parse_mode="HTML")
        await report_event(context,
            f"{EMOJI_SUCCESS} <b>Withdrawal Approved</b>\n"
            f"{EMOJI_USER} User ID: <code>{w['user_id']}</code>\n"
            f"{EMOJI_MONEY} Amount: {int(w['amount'])} ETB\n"
            f"{EMOJI_TELEBIRR} Account: {w['account']}\n"
            f"🆔 Withdrawal: <code>{format_withdrawal_id(w_id)}</code>\n"
            f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{admin_id}</code>)"
        )
    else:
        await query.answer("Withdrawal not found or already processed.", show_alert=True)
    return STATE_ADMIN_MANAGE_WITHDRAWALS

async def admin_decline_wth_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    _, w_id = query.data.split(":")
    pending_decline[f"wth_{w_id}"] = True
    await report_event(context,
        f"{EMOJI_CROSS} <b>Withdrawal Declined</b> (pending reason)\n"
        f"🆔 Withdrawal: <code>{format_withdrawal_id(w_id)}</code>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)"
    )
    await query.message.reply_text(f"{EMOJI_INFO} Reply with the reason for declining withdrawal {format_withdrawal_id(w_id)}:", parse_mode="HTML")
    await query.message.edit_reply_markup(reply_markup=None)
    return STATE_ADMIN_MANAGE_WITHDRAWALS

# ---------- Admin broadcast, create, delete, referral, ban, etc. ----------
async def admin_broadcast_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    text = update.message.text
    if text.lower() in ["cancel", "back"]:
        await update.message.reply_text(f"{EMOJI_CANCEL} Cancelled.", parse_mode="HTML", reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN
    db: FirestoreDatabase = context.bot_data["db"]
    users = await db.get_all_users()
    success = 0
    for uid in users:
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            success += 1
        except Exception:
            pass
    await update.message.reply_text(f"{EMOJI_SUCCESS} Broadcast sent to {success}/{len(users)} users.",
                                    parse_mode="HTML", reply_markup=get_admin_keyboard())
    await report_event(context,
        f"{EMOJI_MEGAPHONE} <b>Broadcast Sent</b>\n"
        f"{EMOJI_MAIL} Delivered: {success}/{len(users)}\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)\n\n"
        f"<b>Message:</b>\n{text[:600]}"
    )
    return STATE_ADMIN_MAIN

async def admin_create_code_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    args = update.message.text.strip().split()
    if len(args) < 1:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid format.", parse_mode="HTML", reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN
    try:
        amount = float(args[0])
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid amount.", parse_mode="HTML")
        return STATE_ADMIN_MAIN
    max_uses = int(args[1]) if len(args) > 1 else 1
    code = args[2].upper() if len(args) > 2 else uuid.uuid4().hex[:8].upper()
    db: FirestoreDatabase = context.bot_data["db"]
    success = await db.create_promo_code(code, amount, max_uses)
    if success:
        await update.message.reply_text(f"{EMOJI_SUCCESS} Code <b>{code}</b> created for {int(amount)} ETB, uses: {max_uses}", parse_mode="HTML",
                                        reply_markup=get_admin_keyboard())
        await report_event(context,
            f"{EMOJI_MONEY} <b>Promo Code Created</b>\n"
            f"{EMOJI_INFO} Code: <code>{code}</code>\n"
            f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
            f"{EMOJI_INFO} Max uses: {max_uses}\n"
            f"{EMOJI_USER} By admin: {update.effective_user.mention_html()}"
        )
    else:
        await update.message.reply_text(f"{EMOJI_CROSS} Code already exists.", parse_mode="HTML", reply_markup=get_admin_keyboard())
    return STATE_ADMIN_MAIN

async def admin_delete_code_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    code = update.message.text.strip().upper()
    db: FirestoreDatabase = context.bot_data["db"]
    await db.delete_promo_code(code)
    await update.message.reply_text(f"{EMOJI_SUCCESS} Code <b>{code}</b> deleted.", parse_mode="HTML",
                                    reply_markup=get_admin_keyboard())
    await report_event(context,
        f"{EMOJI_MONEY} <b>Promo Code Deleted</b>\n"
        f"{EMOJI_INFO} Code: <code>{code}</code>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()}"
    )
    return STATE_ADMIN_MAIN

async def admin_referral_lookup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    text = update.message.text.strip()
    if text.lower() in ["cancel", "back"]:
        await update.message.reply_text(f"{EMOJI_CANCEL} Cancelled.", parse_mode="HTML", reply_markup=get_admin_keyboard())
        return STATE_ADMIN_MAIN
    try:
        user_id = int(text)
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid ID.", parse_mode="HTML")
        return STATE_ADMIN_REFERRAL_INPUT
    db: FirestoreDatabase = context.bot_data["db"]
    total, rewarded, total_reward = await db.get_referral_stats(user_id)
    referrals = await db.get_referral_list(user_id)
    msg = f"{EMOJI_INFO} <b>Referral Stats for ID <code>{user_id}</code></b>\n\n"
    msg += f"{EMOJI_USER} Total invited: <b>{total}</b>\n"
    msg += f"{EMOJI_MONEY} Rewarded: <b>{rewarded}</b>\n"
    msg += f"{EMOJI_MONEY} Total earned: <b>{int(total_reward)} ETB</b>\n\n"
    if referrals:
        msg += "<b>Recent invites:</b>\n"
        for r in referrals:
            status_icon = f"{EMOJI_SUCCESS}" if r["reward_given"] else f"{EMOJI_CLOCK}"
            msg += f"  {status_icon} <code>{r['referred_id']}</code> ({r['status']}) – {r['created_at'][:10]}\n"
    else:
        msg += "<i>No invites yet.</i>"
    await update.message.reply_text(msg, parse_mode="HTML")
    return STATE_ADMIN_MAIN

async def admin_ban_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid ID.", parse_mode="HTML")
        return STATE_ADMIN_BAN
    db: FirestoreDatabase = context.bot_data["db"]
    await db.ban_user(uid)
    await update.message.reply_text(f"{EMOJI_BAN} User <code>{uid}</code> banned.", parse_mode="HTML")
    await report_event(context,
        f"{EMOJI_BAN} <b>User Banned</b>\n"
        f"{EMOJI_USER} User ID: <code>{uid}</code>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)"
    )
    return STATE_ADMIN_MAIN

async def admin_unban_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    try:
        uid = int(update.message.text.strip())
    except:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid ID.", parse_mode="HTML")
        return STATE_ADMIN_UNBAN
    db: FirestoreDatabase = context.bot_data["db"]
    await db.unban_user(uid)
    await update.message.reply_text(f"{EMOJI_UNBAN} User <code>{uid}</code> unbanned.", parse_mode="HTML")
    await report_event(context,
        f"{EMOJI_UNBAN} <b>User Unbanned</b>\n"
        f"{EMOJI_USER} User ID: <code>{uid}</code>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)"
    )
    return STATE_ADMIN_MAIN

async def admin_set_balance_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    parts = update.message.text.strip().split()
    if len(parts) != 2:
        await update.message.reply_text(f"{EMOJI_CROSS} Format: user_id amount", parse_mode="HTML")
        return STATE_ADMIN_SETBALANCE
    try:
        uid, amount = int(parts[0]), float(parts[1])
    except:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid numbers.", parse_mode="HTML")
        return STATE_ADMIN_SETBALANCE
    db: FirestoreDatabase = context.bot_data["db"]
    await db.set_balance(uid, amount)
    await update.message.reply_text(f"{EMOJI_MONEY} Balance of <code>{uid}</code> set to <b>{int(amount)} ETB</b>.", parse_mode="HTML")
    await report_event(context,
        f"{EMOJI_MONEY} <b>Balance Set by Admin</b>\n"
        f"{EMOJI_USER} User ID: <code>{uid}</code>\n"
        f"{EMOJI_MONEY} New balance: <b>{int(amount)} ETB</b>\n"
        f"{EMOJI_USER} By admin: {update.effective_user.mention_html()} (ID: <code>{update.effective_user.id}</code>)"
    )
    return STATE_ADMIN_MAIN

async def admin_stars_markup_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    try:
        amount = float(update.message.text.strip())
    except:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid number. Please enter a valid ETB amount.", parse_mode="HTML")
        return STATE_ADMIN_STARS_MARKUP
    if amount < 0:
        await update.message.reply_text(f"{EMOJI_CROSS} Amount must be 0 or greater.", parse_mode="HTML")
        return STATE_ADMIN_STARS_MARKUP
    global TELEGRAM_STARS_MARKUP
    TELEGRAM_STARS_MARKUP = amount
    db: FirestoreDatabase = context.bot_data["db"]
    await db.save_setting("telegram_stars_markup", str(amount))
    await update.message.reply_text(f"{EMOJI_SUCCESS} Telegram Stars markup set to <b>{int(amount)} ETB</b>.", parse_mode="HTML")
    return STATE_ADMIN_MAIN

async def admin_premium_markup_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END
    try:
        amount = float(update.message.text.strip())
    except:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid number. Please enter a valid ETB amount.", parse_mode="HTML")
        return STATE_ADMIN_PREMIUM_MARKUP
    if amount < 0:
        await update.message.reply_text(f"{EMOJI_CROSS} Amount must be 0 or greater.", parse_mode="HTML")
        return STATE_ADMIN_PREMIUM_MARKUP
    global TELEGRAM_PREMIUM_MARKUP
    TELEGRAM_PREMIUM_MARKUP = amount
    db: FirestoreDatabase = context.bot_data["db"]
    await db.save_setting("telegram_premium_markup", str(amount))
    await update.message.reply_text(f"{EMOJI_SUCCESS} Telegram Premium markup set to <b>{int(amount)} ETB</b>.", parse_mode="HTML")
    return STATE_ADMIN_MAIN

# ---------- Admin search by ID ----------
async def admin_search_by_id_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    search_type = query.data.split(":")[1]
    context.user_data["admin_search_type"] = search_type
    await query.message.edit_text(
        f"{EMOJI_SEARCH} <b>Search {search_type.title()}</b>\n\nEnter the ID (any format):",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="admin_search_by_id",
                                                                  icon_custom_emoji_id=ID_BACK)]])
    )
    return STATE_ADMIN_SEARCH_BY_ID

async def admin_search_by_id_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return ConversationHandler.END
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return ConversationHandler.END

    db: FirestoreDatabase = context.bot_data["db"]
    search_type = context.user_data.get("admin_search_type")
    user_input = update.message.text.strip()

    result_text = None

    if search_type == "order":
        order = None
        if user_input.isdigit():
            order = await db.get_order_by_numeric_id(int(user_input))
        if not order:
            order = await db.get_order_by_id(user_input)
        if order:
            username = await db.get_username(order["telegram_id"]) or "Unknown"
            result_text = (
                f"{EMOJI_ORDER} <b>Order Details</b>\n\n"
                f"🆔 Order ID: <code>{order['order_id']}</code> (numeric: {order.get('id', '?')})\n"
                f"{EMOJI_USER} User: <code>{order['telegram_id']}</code> (@{username})\n"
                f"{EMOJI_GAME} Game: {order['game']}\n"
                f"{EMOJI_ORDER} Package: {order['package_name']}\n"
                f"{EMOJI_MONEY} Charged: {int(order['charged_price'])} ETB\n"
                f"{EMOJI_SUCCESS} Status: {order['status']}\n"
                f"{EMOJI_CALENDAR} Created: {order['created_at']}"
            )
        else:
            result_text = f"{EMOJI_CROSS} Order not found."

    elif search_type == "deposit":
        deposit = None
        if user_input.isdigit():
            deposit = await db.get_deposit_by_id(int(user_input))
        if deposit:
            username = await db.get_username(deposit["user_id"]) or "Unknown"
            result_text = (
                f"{EMOJI_MONEY} <b>Deposit Details</b>\n\n"
                f"🆔 Deposit ID: <code>{format_deposit_id(deposit['id'])}</code>\n"
                f"{EMOJI_USER} User: <code>{deposit['user_id']}</code> (@{username})\n"
                f"{EMOJI_MONEY} Amount: {int(deposit['amount'])} {deposit['currency']}\n"
                f"{EMOJI_TELEBIRR} Method: {deposit['method']}\n"
                f"{EMOJI_SUCCESS} Status: {deposit['status']}\n"
                f"{EMOJI_CALENDAR} Created: {deposit['created_at']}\n"
                f"{EMOJI_INFO} Admin Note: {deposit.get('admin_note', 'N/A')}"
            )
        else:
            result_text = f"{EMOJI_CROSS} Deposit not found."

    elif search_type == "withdrawal":
        withdrawal = await db.get_withdrawal_by_id(user_input)
        if not withdrawal and user_input.upper().startswith("EX"):
            parsed = parse_formatted_id(user_input)
            if parsed:
                withdrawal = await db.get_withdrawal_by_id(parsed)
        if not withdrawal and user_input.isdigit():
            withdrawal = await db.get_withdrawal_by_id(f"WTH-{user_input}")
        if withdrawal:
            username = await db.get_username(withdrawal["user_id"]) or "Unknown"
            result_text = (
                f"{EMOJI_MONEY} <b>Withdrawal Details</b>\n\n"
                f"🆔 Withdrawal ID: <code>{format_withdrawal_id(withdrawal['id'])}</code>\n"
                f"{EMOJI_USER} User: <code>{withdrawal['user_id']}</code> (@{username})\n"
                f"{EMOJI_MONEY} Amount: {int(withdrawal['amount'])} {withdrawal['currency']}\n"
                f"{EMOJI_TELEBIRR} Account: {withdrawal['account']}\n"
                f"{EMOJI_USER} Nickname: {withdrawal['nickname']}\n"
                f"{EMOJI_MONEY} Fee: {int(withdrawal.get('fee', 0))} ETB\n"
                f"{EMOJI_SUCCESS} Status: {withdrawal['status']}\n"
                f"{EMOJI_CALENDAR} Created: {withdrawal['created_at']}\n"
                f"{EMOJI_INFO} Admin Note: {withdrawal.get('admin_note', 'N/A')}"
            )
        else:
            result_text = f"{EMOJI_CROSS} Withdrawal not found."

    else:
        result_text = f"{EMOJI_CROSS} Invalid search type."

    await update.message.reply_text(result_text, parse_mode="HTML")
    return STATE_ADMIN_MAIN

# ---------- Admin decline reason ----------
async def admin_general_decline_reason(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    if not update.message.reply_to_message:
        return
    if not pending_decline:
        return
    key = list(pending_decline.keys())[-1]
    reason = update.message.text.strip() or "No reason given"
    db: FirestoreDatabase = context.bot_data["db"]
    admin_id = update.effective_user.id
    if key.startswith("dep_"):
        deposit_id = key.replace("dep_", "")
        success = await db.reject_deposit(int(deposit_id), reason)
        if success:
            deposit = await db.get_deposit_by_id(int(deposit_id))
            await context.bot.send_message(deposit["user_id"], f"{EMOJI_CROSS} Deposit rejected: {reason}", parse_mode="HTML")
            await update.message.reply_text(f"{EMOJI_CROSS} Deposit rejected.", parse_mode="HTML")
        else:
            await update.message.reply_text("Failed.")
    elif key.startswith("wth_"):
        w_id = key.replace("wth_", "")
        success = await db.reject_withdrawal(w_id, reason, admin_id=admin_id)
        if success:
            w = await db.get_withdrawal_by_id(w_id)
            await context.bot.send_message(w["user_id"], f"{EMOJI_CROSS} Withdrawal of {int(w['amount'])} ETB rejected: {reason}", parse_mode="HTML")
            await update.message.reply_text(f"{EMOJI_CROSS} Withdrawal rejected.", parse_mode="HTML")
        else:
            await update.message.reply_text("Failed.")
    del pending_decline[key]

# ---------- Legacy commands ----------
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    text = " ".join(context.args)
    if not text:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    db: FirestoreDatabase = context.bot_data["db"]
    users = await db.get_all_users()
    success = 0
    for uid in users:
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            success += 1
        except Exception:
            pass
    await update.message.reply_text(f"{EMOJI_SUCCESS} Broadcast sent to {success}/{len(users)} users.", parse_mode="HTML")

async def admin_gencode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /gencode <amount> [max_uses] [code]")
        return
    try:
        amount = float(args[0])
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid amount.", parse_mode="HTML")
        return
    max_uses = int(args[1]) if len(args) > 1 else 1
    code = args[2].upper() if len(args) > 2 else uuid.uuid4().hex[:8].upper()
    db: FirestoreDatabase = context.bot_data["db"]
    success = await db.create_promo_code(code, amount, max_uses)
    if success:
        await update.message.reply_text(f"{EMOJI_SUCCESS} Code <b>{code}</b> created for {int(amount)} ETB, uses: {max_uses}", parse_mode="HTML")
    else:
        await update.message.reply_text(f"{EMOJI_CROSS} Code already exists.", parse_mode="HTML")

async def admin_listcodes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    db: FirestoreDatabase = context.bot_data["db"]
    codes = await db.list_promo_codes()
    if not codes:
        await update.message.reply_text(f"{EMOJI_INFO} No promo codes found.", parse_mode="HTML")
        return
    msg = f"{EMOJI_MONEY} <b>Active Promo Codes</b>\n\n"
    for c in codes:
        msg += f"<code>{c['code']}</code>: {int(c['amount'])} ETB | {c['used_count']}/{c['max_uses']} used\n"
    await update.message.reply_text(msg, parse_mode="HTML")

async def admin_delcode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    if not context.args:
        await update.message.reply_text("Usage: /delcode <code>")
        return
    code = context.args[0].upper()
    db: FirestoreDatabase = context.bot_data["db"]
    await db.delete_promo_code(code)
    await update.message.reply_text(f"{EMOJI_SUCCESS} Code <b>{code}</b> deleted.", parse_mode="HTML")

async def cmd_refer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    if not context.args:
        await update.message.reply_text("Usage: /refer <user_id>")
        return
    try:
        user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text(f"{EMOJI_CROSS} Invalid ID.", parse_mode="HTML")
        return
    db: FirestoreDatabase = context.bot_data["db"]
    total, rewarded, total_reward = await db.get_referral_stats(user_id)
    referrals = await db.get_referral_list(user_id)
    msg = f"{EMOJI_INFO} <b>Referral Stats for ID <code>{user_id}</code></b>\n\n"
    msg += f"{EMOJI_USER} Total invited: <b>{total}</b>\n"
    msg += f"{EMOJI_MONEY} Rewarded: <b>{rewarded}</b>\n"
    msg += f"{EMOJI_MONEY} Total earned: <b>{int(total_reward)} ETB</b>\n\n"
    if referrals:
        msg += "<b>Recent invites:</b>\n"
        for r in referrals:
            status_icon = f"{EMOJI_SUCCESS}" if r["reward_given"] else f"{EMOJI_CLOCK}"
            msg += f"  {status_icon} <code>{r['referred_id']}</code> ({r['status']}) – {r['created_at'][:10]}\n"
    else:
        msg += "<i>No invites yet.</i>"
    await update.message.reply_text(msg, parse_mode="HTML")

async def list_game_codes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_CHAT_IDS:
        return
    catalog_service: CatalogService = context.bot_data["catalog_service"]
    games = await catalog_service.api_client.get_games()
    if not games:
        await update.message.reply_text("No games found.")
        return
    msg = f"{EMOJI_GAME} <b>Game Codes</b>\n\n"
    for g in games:
        msg += f"<code>{g['code']}</code> – {g['name']}\n"
    await update.message.reply_text(msg, parse_mode="HTML")

# ---------- Background tasks ----------
async def settings_sync_task(db: FirestoreDatabase):
    while True:
        try:
            await db.load_settings()
            logger.info("Settings synced from Firestore")
        except Exception as e:
            logger.error(f"Failed to sync settings: {e}")
        await asyncio.sleep(5)

async def monitor_pending_withdrawals(db: FirestoreDatabase, app: Application):
    """Check every 5 seconds for pending withdrawals that haven't been notified to admins."""
    while True:
        try:
            pending = await db.get_unnotified_pending_withdrawals()
            if pending:
                logger.info(f"🚨 Found {len(pending)} new pending withdrawals to notify")
                for w in pending:
                    w_id = w["id"]
                    user_id = int(w["user_id"])
                    amount = w["amount"]
                    account = w["account"]
                    nickname = w["nickname"]
                    fee = w.get("fee", 0)

                    display_id = w.get("withdrawal_id", w_id)
                    if not display_id.startswith("WTH-"):
                        display_id = format_withdrawal_id(w_id)

                    caption = (
                        f"{EMOJI_WITHDRAW} <b>New Withdrawal Request</b>\n"
                        f"{EMOJI_USER} User ID: <code>{user_id}</code>\n"
                        f"{EMOJI_TELEBIRR} Account: {account}\n"
                        f"{EMOJI_USER} Nickname: {nickname}\n"
                        f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
                        f"{EMOJI_MONEY} Fee: {int(fee)} ETB\n"
                        f"🆔 Withdrawal ID: <code>{display_id}</code>\n"
                        f"🔔 <i>This withdrawal was created from the website.</i>"
                    )

                    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
                        [
                            InlineKeyboardButton(text="Approve", callback_data=f"admin_approve_wth:{w_id}",
                                                 icon_custom_emoji_id=ID_CONFIRM),
                            InlineKeyboardButton(text="Decline", callback_data=f"admin_decline_wth:{w_id}",
                                                 icon_custom_emoji_id=ID_CANCEL)
                        ]
                    ])

                    for admin_id in ADMIN_CHAT_IDS:
                        try:
                            await app.bot.send_message(chat_id=admin_id, text=caption,
                                                       parse_mode="HTML", reply_markup=admin_kb)
                            logger.info(f"✅ Withdrawal {w_id} sent to admin {admin_id}")
                        except Exception as e:
                            logger.error(f"❌ Failed to send to admin {admin_id}: {e}")

                    await db.mark_withdrawal_notified(w_id)

                    if REPORT_EVENTS and REPORT_CHAT_ID:
                        try:
                            await app.bot.send_message(
                                chat_id=REPORT_CHAT_ID,
                                text=f"{EMOJI_WITHDRAW} <b>New Withdrawal (Website)</b>\n"
                                     f"{EMOJI_USER} User ID: <code>{user_id}</code>\n"
                                     f"{EMOJI_MONEY} Amount: {int(amount)} ETB\n"
                                     f"🆔 ID: <code>{display_id}</code>",
                                parse_mode="HTML"
                            )
                        except Exception as e:
                            logger.error(f"Failed to send report: {e}")
            else:
                logger.debug("No new pending withdrawals")
        except Exception as e:
            logger.error(f"💥 Monitor loop crashed: {e}", exc_info=True)
        await asyncio.sleep(5)

# ===================================================================
# CONVERSATION HANDLERS
# ===================================================================
admin_conv = ConversationHandler(
    entry_points=[CommandHandler("admin", admin_start)],
    states={
        STATE_ADMIN_LOGIN: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_login),
        ],
        STATE_ADMIN_MAIN: [
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_BROADCAST: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_broadcast_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_CREATE_CODE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_create_code_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_DELETE_CODE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_delete_code_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_MANAGE_DEPOSITS: [
            CallbackQueryHandler(admin_approve_dep_callback, pattern=r"^admin_approve_dep:"),
            CallbackQueryHandler(admin_decline_dep_callback, pattern=r"^admin_decline_dep:"),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_MANAGE_WITHDRAWALS: [
            CallbackQueryHandler(admin_approve_wth_callback, pattern=r"^admin_approve_wth:"),
            CallbackQueryHandler(admin_decline_wth_callback, pattern=r"^admin_decline_wth:"),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_REFERRAL_INPUT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_referral_lookup),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_SEARCH_BY_ID: [
            CallbackQueryHandler(admin_search_by_id_type, pattern=r"^admin_search_id:"),
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_search_by_id_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_BAN: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_ban_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_UNBAN: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_unban_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_SETBALANCE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_set_balance_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_STARS_MARKUP: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_stars_markup_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_PREMIUM_MARKUP: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_premium_markup_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_SET_PRICE_TYPE: [
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_SET_PRICE_SELECT: [
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
        STATE_ADMIN_SET_PRICE_INPUT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, admin_set_price_input),
            CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_"),
        ],
    },
    fallbacks=[
        CallbackQueryHandler(admin_menu_handler, pattern=r"^admin_close$"),
    ],
    allow_reentry=True
)

main_conv = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(service_menu, pattern="^menu_service$"),
        CallbackQueryHandler(deposit_start, pattern="^menu_deposit$"),
        CallbackQueryHandler(withdraw_start, pattern="^menu_withdraw$"),
        CallbackQueryHandler(menu_callback, pattern=r"^menu_(profile|orders|support)$"),
        CallbackQueryHandler(profile_referral, pattern="^profile_referral$"),
        CallbackQueryHandler(profile_redeem, pattern="^profile_redeem$"),
    ],
    states={
        STATE_SERVICE_SELECT: [
            CallbackQueryHandler(service_callback, pattern=r"^svc_telegram_"),
            CallbackQueryHandler(back_to_main, pattern="^back_to_main$")
        ],
        STATE_SELECT_PKG: [
            CallbackQueryHandler(process_package_selection, pattern=r"^pkg_idx:"),
            CallbackQueryHandler(back_to_service, pattern=r"^back_to_service$")
        ],
        STATE_ENTER_UID: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, process_uid_input),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_CONFIRM: [
            CallbackQueryHandler(confirm_purchase, pattern=r"^order_confirm$"),
            CallbackQueryHandler(process_order_cancel, pattern=r"^order_cancel$"),
            CallbackQueryHandler(process_order_back, pattern=r"^order_back$")
        ],
        STATE_PAYMENT_METHOD: [
            CallbackQueryHandler(payment_method_callback, pattern=r"^pay_method:"),
            CallbackQueryHandler(process_order_cancel, pattern=r"^order_cancel$"),
        ],
        STATE_PAYMENT_TXN_ID: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, process_payment_txn_input),
            CallbackQueryHandler(process_order_cancel, pattern=r"^order_cancel$"),
        ],
        STATE_DEPOSIT_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, deposit_amount_received),
            CallbackQueryHandler(deposit_method_picked, pattern=r"^dep_method:"),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_DEPOSIT_TRANSACTION_ID: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, deposit_transaction_id_received),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_WITHDRAW_ACCOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, withdraw_account_received),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_WITHDRAW_NICKNAME: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, withdraw_nickname_received),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_WITHDRAW_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, withdraw_amount_received),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
        STATE_WITHDRAW_CONFIRM: [
            CallbackQueryHandler(withdraw_confirm, pattern=r"^withdraw_")
        ],
        STATE_PROFILE_REDEEM: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, profile_redeem_input),
            CallbackQueryHandler(cancel_current_action, pattern=r"^cancel_action$")
        ],
    },
    fallbacks=[
        CallbackQueryHandler(service_menu, pattern="^menu_service$"),
        CallbackQueryHandler(deposit_start, pattern="^menu_deposit$"),
        CallbackQueryHandler(withdraw_start, pattern="^menu_withdraw$"),
        CallbackQueryHandler(menu_callback, pattern=r"^menu_(profile|orders|support)$"),
        CallbackQueryHandler(back_to_main, pattern="^back_to_main$"),
    ],
    allow_reentry=True
)

# ===================================================================
# MAIN
# ===================================================================
async def main():
    db = FirestoreDatabase()
    await db.load_settings()
    logger.info("✅ Initial settings loaded from Firestore (REST).")

    api_client = G2BulkAPIClient(base_url=G2BULK_BASE_URL, api_key=G2BULK_API_KEY, cache_ttl=CACHE_TTL)
    catalog_service = CatalogService(api_client=api_client, db=db)
    app = Application.builder().token(BOT_TOKEN).build()
    app.bot_data["db"] = db
    app.bot_data["api_client"] = api_client
    app.bot_data["catalog_service"] = catalog_service

    logger.info(f"Verification API base URL: {VERIFY_API_BASE_URL}")

    asyncio.create_task(settings_sync_task(db))
    asyncio.create_task(monitor_pending_withdrawals(db, app))

    app.add_handler(admin_conv)
    app.add_handler(CallbackQueryHandler(admin_approve_dep_callback, pattern="^admin_approve_dep:"))
    app.add_handler(CallbackQueryHandler(admin_decline_dep_callback, pattern="^admin_decline_dep:"))
    app.add_handler(CallbackQueryHandler(admin_approve_wth_callback, pattern="^admin_approve_wth:"))
    app.add_handler(CallbackQueryHandler(admin_decline_wth_callback, pattern="^admin_decline_wth:"))
    app.add_handler(MessageHandler(filters.REPLY & filters.User(user_id=ADMIN_CHAT_IDS), admin_general_decline_reason))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("gencode", admin_gencode))
    app.add_handler(CommandHandler("listcodes", admin_listcodes))
    app.add_handler(CommandHandler("delcode", admin_delcode))
    app.add_handler(CommandHandler("refer", cmd_refer))
    app.add_handler(CommandHandler("listgames", list_game_codes))
    app.add_handler(main_conv)
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(back_to_main, pattern="^back_to_main$"))
    app.add_handler(CallbackQueryHandler(support_callback, pattern="^menu_support$"))

    logger.info("🚀 Bot starting...")
    async with app:
        await app.start()
        await app.updater.start_polling()
        while True:
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())