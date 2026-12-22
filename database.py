"""طبقة قاعدة البيانات: إنشاء الجداول والاتصال بـ SQLite.
تشغيل للتجربة:  python database.py
"""
import os
import sqlite3
from datetime import date, timedelta

DB_FILE = "restaurant.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE);

CREATE TABLE IF NOT EXISTS specialties(          -- القسم: شرقي / غربي / بحري / مشروبات
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE);

CREATE TABLE IF NOT EXISTS roles(                -- الوظيفة + راتبها الثابت
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    title TEXT NOT NULL,
    monthly_salary REAL NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS employees(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    specialty_id INTEGER REFERENCES specialties(id),   -- NULL لغير المطبخ
    name TEXT NOT NULL,
    phone TEXT);

CREATE TABLE IF NOT EXISTS menu_items(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    specialty_id INTEGER NOT NULL REFERENCES specialties(id),
    name TEXT NOT NULL,
    prep_minutes INTEGER NOT NULL DEFAULT 10,        -- مدة التحضير بالدقائق
    active INTEGER NOT NULL DEFAULT 1,               -- 0 = موقوف مؤقتاً
    image_path TEXT);                                -- صورة الصنف (اختيارية)

CREATE TABLE IF NOT EXISTS item_variants(        -- نوع الصنف (اسم حر) وسعره
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
    label TEXT NOT NULL,
    price_syp REAL NOT NULL);

CREATE TABLE IF NOT EXISTS customers(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, phone TEXT, address TEXT);

CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL CHECK(type IN ('داخل المطعم','سفري','توصيل')),
    table_no TEXT,
    customer_id INTEGER REFERENCES customers(id),
    driver_id INTEGER REFERENCES employees(id),
    delivery_fee REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'جديد',
    created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS order_items(          -- نسخة من الصنف وقت الطلب
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    menu_item_id INTEGER REFERENCES menu_items(id),
    name TEXT NOT NULL,
    price REAL NOT NULL,
    qty INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'جديد');

CREATE TABLE IF NOT EXISTS invoices(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
    total_syp REAL NOT NULL,
    currency TEXT NOT NULL,                      -- SYP / USD / TRY
    rate_used REAL NOT NULL,                     -- سعر الصرف وقت الدفع
    amount_received REAL NOT NULL,
    change_given REAL NOT NULL DEFAULT 0,
    method TEXT NOT NULL,
    shamcash_ref TEXT,
    paid_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS exchange_rates(
    currency TEXT PRIMARY KEY,
    rate_to_syp REAL NOT NULL,
    updated_at TEXT);

CREATE TABLE IF NOT EXISTS expenses(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, category TEXT,
    amount_syp REAL NOT NULL, date TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS settings(
    key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS users(                -- حسابات الدخول (الباسوورد مشفّر)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS inventory(            -- المواد الأولية
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    quantity REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL,
    expiry TEXT NOT NULL);                       -- تاريخ الانتهاء YYYY-MM-DD
"""


def connect():
    c = sqlite3.connect(DB_FILE)
    c.row_factory = sqlite3.Row            # الوصول للأعمدة بالاسم
    c.execute("PRAGMA foreign_keys = ON")  # تفعيل الروابط بين الجداول
    return c


def q(sql, args=()):
    """استعلام SELECT: بيرجع قائمة صفوف."""
    with connect() as c:
        return c.execute(sql, args).fetchall()


def run(sql, args=()):
    """INSERT / UPDATE / DELETE: بيرجع رقم آخر صف انضاف."""
    with connect() as c:
        return c.execute(sql, args).lastrowid


# القائمة التجريبية: القسم ← (الصنف، مدة التحضير بالدقائق، [(النوع، السعر بالليرة)])
MENU = {
    "شرقي": [
        ("شاورما دجاج", 10, [("سندويش", 25000), ("وجبة", 45000)]),
        ("شاورما لحم", 10, [("سندويش", 30000), ("وجبة", 55000)]),
        ("فروج مشوي", 25, [("نصف فروج", 60000), ("فروج كامل", 110000)]),
        ("شيش طاووق", 20, [("وجبة", 55000)]),
        ("كباب", 20, [("وجبة", 65000)]),
        ("أوصال لحم", 20, [("وجبة", 80000)])],
    "غربي": [
        ("كريسبي", 15, [("سندويش", 35000), ("وجبة", 60000)]),
        ("بروستد", 20, [("سندويش", 40000), ("وجبة", 65000)]),
        ("زنجر", 15, [("سندويش", 35000), ("وجبة", 60000)]),
        ("سكالوب", 15, [("سندويش", 40000), ("وجبة", 65000)]),
        ("برغر", 15, [("سندويش", 40000), ("وجبة", 65000)])],
    "بحري": [
        ("سمك مشوي", 25, [("وجبة", 90000)]),
        ("سمك مقلي", 20, [("سندويش", 45000), ("وجبة", 80000)]),
        ("جمبري مقلي", 20, [("وجبة", 100000)]),
        ("كاليماري", 15, [("وجبة", 85000)])],
    "مشروبات": [
        ("عصير برتقال", 3, [("عادي", 15000)]), ("شاي", 3, [("عادي", 5000)]),
        ("قهوة", 4, [("عادي", 10000)]), ("ماء", 1, [("عادي", 3000)]),
        ("كولا", 1, [("عادي", 8000)])],
}

# حسابات تجريبية: (اسم المستخدم، الباسوورد، الدور). غيّرها قبل التسليم
USERS = [("admin", "admin123", "مدير"), ("cashier", "cash123", "كاشير"),
         ("chef", "chef123", "شيف"), ("acc", "acc123", "محاسب")]

# مواد أولية تجريبية: (الاسم، الكمية، الوحدة، بعد كم يوم تنتهي)
MATERIALS = [("صدور دجاج", 20, "كغ", 3), ("لحم عجل", 15, "كغ", 10), ("سمك", 8, "كغ", 2),
             ("جمبري", 5, "كغ", -1), ("أرز", 50, "كغ", 200), ("زيت قلي", 30, "لتر", 90)]


def seed(c):
    """بيانات تجريبية (الأسعار وأسعار الصرف أمثلة، بتتعدل من البرنامج)."""
    from auth import hash_password
    c.executemany("INSERT INTO departments(name) VALUES(?)",
                  [("المطبخ",), ("الصالة",), ("الإدارة والمحاسبة",)])
    for name in MENU:
        c.execute("INSERT INTO specialties(name) VALUES(?)", (name,))
    c.executemany("INSERT INTO roles(department_id,title,monthly_salary) VALUES(?,?,?)", [
        (1, "شيف", 2500000), (1, "عامل مطبخ", 1500000),
        (2, "نادل", 1400000), (2, "كاشير", 1600000), (2, "سائق توصيل", 1500000),
        (3, "محاسب", 2000000), (3, "مدير", 3500000)])
    c.executemany("INSERT INTO employees(role_id,specialty_id,name,phone) VALUES(?,?,?,?)", [
        (1, 1, "أحمد", ""), (1, 2, "ليلى", ""), (1, 3, "سامر", ""), (2, None, "يوسف", ""),
        (3, None, "خالد", ""), (4, None, "سارة", ""), (5, None, "عمر", ""),
        (6, None, "رنا", ""), (7, None, "المدير", "")])
    for sid, items in enumerate(MENU.values(), start=1):
        for name, minutes, variants in items:
            mid = c.execute("INSERT INTO menu_items(specialty_id,name,prep_minutes) VALUES(?,?,?)",
                            (sid, name, minutes)).lastrowid
            c.executemany("INSERT INTO item_variants(menu_item_id,label,price_syp) VALUES(?,?,?)",
                          [(mid, label, price) for label, price in variants])
    c.executemany("INSERT INTO exchange_rates VALUES(?,?,datetime('now'))",
                  [("SYP", 1), ("USD", 12000), ("TRY", 300)])  # أمثلة
    c.executemany("INSERT INTO settings VALUES(?,?)",
                  [("delivery_fee", "10000"), ("tax_percent", "0")])
    for user, pw, role in USERS:
        salt, h = hash_password(pw)
        c.execute("INSERT INTO users(username,salt,password_hash,role,active) VALUES(?,?,?,?,1)",
                  (user, salt, h, role))
    today = date.today()
    c.executemany("INSERT INTO inventory(name,quantity,unit,expiry) VALUES(?,?,?,?)",
                  [(n, qty, unit, (today + timedelta(days=d)).isoformat()) for n, qty, unit, d in MATERIALS])


def _old_schema():
    """هل في ملف قاعدة بيانات قديم (قبل إضافة المستخدمين والمخزون)؟"""
    if not os.path.exists(DB_FILE):
        return False
    c = sqlite3.connect(DB_FILE)
    try:
        has = lambda n: c.execute("SELECT 1 FROM sqlite_master WHERE name=?", (n,)).fetchone()
        return bool(has("menu_items")) and not has("users")
    finally:
        c.close()


def _ensure_columns(c):
    """بنضيف الأعمدة الجديدة لقاعدة قديمة بدون ما نخسر بياناتها."""
    cols = [r[1] for r in c.execute("PRAGMA table_info(menu_items)")]
    if "image_path" not in cols:
        c.execute("ALTER TABLE menu_items ADD COLUMN image_path TEXT")


def init():
    """إنشاء الجداول أول مرة، وتعبئتها ببيانات تجريبية إذا كانت فاضية."""
    if _old_schema():  # نحفظ القديمة باسم تاني بدل ما نحذفها
        os.replace(DB_FILE, "restaurant_old.db")
    with connect() as c:
        c.executescript(SCHEMA)
        _ensure_columns(c)
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('image_height','64')")
        if not c.execute("SELECT 1 FROM departments").fetchone():
            seed(c)


if __name__ == "__main__":
    init()
    names = [r["name"] for r in q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    print(f"تم إنشاء {len(names)} جدول:")
    for n in names:
        print(f" - {n}: {q(f'SELECT COUNT(*) c FROM {n}')[0]['c']} صف")
