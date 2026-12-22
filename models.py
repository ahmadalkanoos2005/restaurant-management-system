"""الأصناف (Classes): كل جدول رئيسي إلو صنف بيعرف يحفظ ويقرأ ويحذف.
الحسابات الكبيرة (دفع، تحويل عملات، تقارير) رح تكون بملف services.py
"""
import sqlite3
from datetime import date, datetime
import database as db


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def col(r, key, default=""):
    """قراءة عمود إذا كان موجود بالصف، وإلا قيمة افتراضية."""
    return r[key] if key in r.keys() else default


class Model:
    """الصنف الأساسي: الدوال المشتركة بين كل الأصناف (وراثة)."""
    table = ""

    @classmethod
    def all(cls):
        return [cls.from_row(r) for r in db.q(f"SELECT * FROM {cls.table}")]

    @classmethod
    def get(cls, obj_id):
        rows = db.q(f"SELECT * FROM {cls.table} WHERE id=?", (obj_id,))
        return cls.from_row(rows[0]) if rows else None

    def delete(self):
        db.run(f"DELETE FROM {self.table} WHERE id=?", (self.id,))


class Employee(Model):
    table = "employees"

    def __init__(self, name, role_id, specialty_id=None, phone="", id=None,
                 role="", department="", specialty="", salary=0):
        self.id, self.name, self.role_id = id, name, role_id
        self.specialty_id, self.phone = specialty_id, phone
        self.role, self.department = role, department      # للعرض فقط
        self.specialty, self.salary = specialty, salary

    @classmethod
    def from_row(cls, r):
        return cls(r["name"], r["role_id"], r["specialty_id"], r["phone"], r["id"],
                   col(r, "role"), col(r, "department"), col(r, "specialty"), col(r, "salary", 0))

    @classmethod
    def all(cls):  # نعيد كتابتها لأننا بدنا بيانات من جداول تانية (JOIN)
        rows = db.q("""SELECT e.*, r.title role, r.monthly_salary salary,
                       d.name department, s.name specialty
                       FROM employees e JOIN roles r ON r.id=e.role_id
                       JOIN departments d ON d.id=r.department_id
                       LEFT JOIN specialties s ON s.id=e.specialty_id
                       ORDER BY d.id, e.name""")
        return [cls.from_row(r) for r in rows]

    def save(self):
        if self.id is None:
            self.id = db.run("INSERT INTO employees(role_id,specialty_id,name,phone) VALUES(?,?,?,?)",
                             (self.role_id, self.specialty_id, self.name, self.phone))
        else:
            db.run("UPDATE employees SET role_id=?,specialty_id=?,name=?,phone=? WHERE id=?",
                   (self.role_id, self.specialty_id, self.name, self.phone, self.id))


class Variant:
    """نوع الصنف: سندويش / وجبة / عادي، وكل نوع بسعره."""

    def __init__(self, label, price, id=None):
        self.id, self.label, self.price = id, label, price


def item_name(menu_item, variant):
    """اسم الصنف بالفاتورة: «زنجر - وجبة» (المشروبات بدون نوع)."""
    return menu_item.name if variant.label == "عادي" else f"{menu_item.name} - {variant.label}"


class MenuItem(Model):
    table = "menu_items"

    def __init__(self, name, specialty_id, id=None, specialty="", variants=None,
                 prep_minutes=10, active=1, image=""):
        self.id, self.name, self.specialty_id = id, name, specialty_id
        self.image = image or ""   # مسار الصورة (نسبي لمجلد المشروع) أو فاضي
        self.specialty = specialty
        self.variants = variants or []
        self.prep_minutes, self.active = prep_minutes, active   # active=0: موقوف مؤقتاً

    @classmethod
    def from_row(cls, r):
        vs = [Variant(v["label"], v["price_syp"], v["id"]) for v in
              db.q("SELECT * FROM item_variants WHERE menu_item_id=? ORDER BY id", (r["id"],))]
        return cls(r["name"], r["specialty_id"], r["id"], col(r, "specialty"), vs,
                   col(r, "prep_minutes", 10), col(r, "active", 1), col(r, "image_path", "") or "")

    @classmethod
    def all(cls, active_only=False):
        where = "WHERE m.active=1" if active_only else ""
        rows = db.q(f"""SELECT m.*, s.name specialty FROM menu_items m
                        JOIN specialties s ON s.id=m.specialty_id {where}
                        ORDER BY s.id, m.id""")
        return [cls.from_row(r) for r in rows]

    def prices_text(self):
        return " | ".join(f"{v.label} {v.price:,.0f}" for v in self.variants)

    def save(self):
        with db.connect() as c:   # عملية وحدة: يا كلها يا ولا شي
            if self.id is None:
                self.id = c.execute(
                    "INSERT INTO menu_items(specialty_id,name,prep_minutes,active,image_path) VALUES(?,?,?,?,?)",
                    (self.specialty_id, self.name, self.prep_minutes, self.active, self.image)).lastrowid
            else:
                c.execute("UPDATE menu_items SET specialty_id=?, name=?, prep_minutes=?, active=?, image_path=? WHERE id=?",
                          (self.specialty_id, self.name, self.prep_minutes, self.active, self.image, self.id))
                c.execute("DELETE FROM item_variants WHERE menu_item_id=?", (self.id,))
            for v in self.variants:
                v.id = c.execute("INSERT INTO item_variants(menu_item_id,label,price_syp) VALUES(?,?,?)",
                                 (self.id, v.label, v.price)).lastrowid

    def delete(self):
        try:
            with db.connect() as c:   # إذا الصنف مستخدم بطلبات، بيتراجع الحذف كله
                c.execute("DELETE FROM item_variants WHERE menu_item_id=?", (self.id,))
                c.execute("DELETE FROM menu_items WHERE id=?", (self.id,))
        except sqlite3.IntegrityError:
            raise ValueError("الصنف مستخدم بطلبات سابقة وما بينحذف. استخدم «تعليق» بدل الحذف")


class OrderItem:
    """سطر بالطلب: بيحفظ اسم وسعر الصنف وقت الطلب."""

    def __init__(self, name, price, qty=1, menu_item_id=None, status="جديد", id=None):
        self.id, self.name, self.price = id, name, price
        self.qty, self.menu_item_id, self.status = qty, menu_item_id, status

    def total(self):
        return self.price * self.qty


class Order(Model):
    table = "orders"
    TYPES = ("داخل المطعم", "سفري", "توصيل")

    def __init__(self, type="داخل المطعم", table_no="", customer_id=None,
                 driver_id=None, delivery_fee=0, status="جديد", created_at=None, id=None):
        self.id, self.type, self.table_no = id, type, table_no
        self.customer_id, self.driver_id = customer_id, driver_id
        self.delivery_fee, self.status = delivery_fee, status
        self.created_at = created_at or now()
        self.items = []

    @classmethod
    def from_row(cls, r):
        o = cls(r["type"], r["table_no"], r["customer_id"], r["driver_id"],
                r["delivery_fee"], r["status"], r["created_at"], r["id"])
        o.items = [OrderItem(i["name"], i["price"], i["qty"], i["menu_item_id"], i["status"], i["id"])
                   for i in db.q("SELECT * FROM order_items WHERE order_id=?", (r["id"],))]
        return o

    @classmethod
    def active(cls):
        return [cls.from_row(r) for r in
                db.q("SELECT * FROM orders WHERE status!='مدفوع' ORDER BY id DESC")]

    def add_item(self, menu_item, variant, qty=1):
        name = item_name(menu_item, variant)
        for i in self.items:                      # إذا الصنف موجود نزيد الكمية
            if i.name == name:
                i.qty += qty
                return
        self.items.append(OrderItem(name, variant.price, qty, menu_item.id))

    def subtotal(self):
        return sum(i.total() for i in self.items)

    def total(self, tax_percent=0):
        """الإجمالي بالليرة: المجموع + الضريبة + أجرة التوصيل."""
        return self.subtotal() * (1 + tax_percent / 100) + self.delivery_fee

    def save(self):
        if self.id is None:
            self.id = db.run("""INSERT INTO orders(type,table_no,customer_id,driver_id,
                             delivery_fee,status,created_at) VALUES(?,?,?,?,?,?,?)""",
                             (self.type, self.table_no, self.customer_id, self.driver_id,
                              self.delivery_fee, self.status, self.created_at))
            for i in self.items:
                i.id = db.run("""INSERT INTO order_items(order_id,menu_item_id,name,price,qty,status)
                             VALUES(?,?,?,?,?,?)""",
                              (self.id, i.menu_item_id, i.name, i.price, i.qty, i.status))
        else:
            db.run("UPDATE orders SET status=?, driver_id=? WHERE id=?",
                   (self.status, self.driver_id, self.id))


class Expense(Model):
    table = "expenses"

    def __init__(self, title, amount, category="عام", date=None, id=None):
        self.id, self.title, self.amount = id, title, amount
        self.category, self.date = category, date or now()

    @classmethod
    def from_row(cls, r):
        return cls(r["title"], r["amount_syp"], r["category"], r["date"], r["id"])

    def save(self):
        self.id = db.run("INSERT INTO expenses(title,category,amount_syp,date) VALUES(?,?,?,?)",
                         (self.title, self.category, self.amount, self.date))


SOON_DAYS = 7   # المادة القريبة من الانتهاء: خلال 7 أيام


class Material(Model):
    """مادة أولية بالمخزون: الاسم والكمية والوحدة وتاريخ الانتهاء."""
    table = "inventory"

    def __init__(self, name, quantity, unit, expiry, id=None):
        self.id, self.name, self.quantity = id, name, quantity
        self.unit, self.expiry = unit, expiry

    @classmethod
    def from_row(cls, r):
        return cls(r["name"], r["quantity"], r["unit"], r["expiry"], r["id"])

    @classmethod
    def all(cls):
        return [cls.from_row(r) for r in db.q("SELECT * FROM inventory ORDER BY expiry, name")]

    def days_left(self):
        return (date.fromisoformat(self.expiry) - date.today()).days

    def status(self):
        d = self.days_left()
        return "منتهي" if d < 0 else "قريب الانتهاء" if d <= SOON_DAYS else "سليم"

    def save(self):
        if not self.name.strip():
            raise ValueError("اكتب اسم المادة")
        if self.quantity < 0:
            raise ValueError("الكمية ما بتكون بالسالب")
        try:
            date.fromisoformat(self.expiry)
        except ValueError:
            raise ValueError("تاريخ الانتهاء غلط")
        if self.id is None:
            self.id = db.run("INSERT INTO inventory(name,quantity,unit,expiry) VALUES(?,?,?,?)",
                             (self.name.strip(), self.quantity, self.unit, self.expiry))
        else:
            db.run("UPDATE inventory SET name=?, quantity=?, unit=?, expiry=? WHERE id=?",
                   (self.name.strip(), self.quantity, self.unit, self.expiry, self.id))
