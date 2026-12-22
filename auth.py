"""المستخدمون وكلمات المرور والصلاحيات.
الباسوورد ما بيتخزن كنص: بنخزّن ملح عشوائي + ناتج تشفير PBKDF2.
"""
import hashlib
import hmac
import os
import sqlite3
import database as db

SCREEN_KEYS = ["orders", "kitchen", "menu", "inventory", "staff", "users",
               "invoices", "accounting", "settings"]
ROLES = ["مدير", "كاشير", "نادل", "شيف", "محاسب"]
PERMS = {                       # الدور ← الشاشات المسموحة
    "مدير": SCREEN_KEYS,
    "كاشير": ["orders", "invoices"],
    "نادل": ["orders"],
    "شيف": ["kitchen", "inventory"],
    "محاسب": ["accounting", "invoices"],
}
current = {"user": None}        # المستخدم اللي سجّل الدخول حالياً


def hash_password(password, salt=None):
    salt = salt or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 100_000)
    return salt, h.hex()


def login(username, password):
    """بيرجع بيانات المستخدم إذا صح الدخول، وإلا None."""
    rows = db.q("SELECT * FROM users WHERE username=?", (username.strip(),))
    if not rows or not rows[0]["active"]:
        return None
    u = rows[0]
    _, h = hash_password(password, u["salt"])
    if not hmac.compare_digest(h, u["password_hash"]):
        return None
    current["user"] = {"id": u["id"], "username": u["username"], "role": u["role"]}
    return current["user"]


def can(screen_key):
    u = current["user"]
    return bool(u) and screen_key in PERMS.get(u["role"], [])


def list_users():
    return db.q("SELECT id, username, role, active FROM users ORDER BY id")


def add_user(username, password, role):
    username = username.strip()
    if not username:
        raise ValueError("اكتب اسم المستخدم")
    if len(password) < 4:
        raise ValueError("كلمة المرور لازم تكون 4 أحرف على الأقل")
    if role not in ROLES:
        raise ValueError("الدور غير معروف")
    salt, h = hash_password(password)
    try:
        return db.run("INSERT INTO users(username,salt,password_hash,role,active) VALUES(?,?,?,?,1)",
                      (username, salt, h, role))
    except sqlite3.IntegrityError:
        raise ValueError("اسم المستخدم موجود مسبقاً")


def set_password(user_id, password):
    if len(password) < 4:
        raise ValueError("كلمة المرور لازم تكون 4 أحرف على الأقل")
    salt, h = hash_password(password)
    db.run("UPDATE users SET salt=?, password_hash=? WHERE id=?", (salt, h, user_id))


def _guard(user_id):
    """حماية: ما بتعطّل حسابك، وما بيضل النظام بدون مدير فعّال."""
    me = current["user"]
    if me and me["id"] == user_id:
        raise ValueError("ما بتقدر تعطّل أو تحذف حسابك الحالي")
    u = db.q("SELECT role FROM users WHERE id=?", (user_id,))
    if u and u[0]["role"] == "مدير":
        left = db.q("SELECT COUNT(*) c FROM users WHERE role='مدير' AND active=1 AND id!=?", (user_id,))[0]["c"]
        if left == 0:
            raise ValueError("لازم يضل مدير واحد فعّال على الأقل")


def set_active(user_id, active):
    if not active:
        _guard(user_id)
    db.run("UPDATE users SET active=? WHERE id=?", (1 if active else 0, user_id))


def delete_user(user_id):
    _guard(user_id)
    db.run("DELETE FROM users WHERE id=?", (user_id,))
