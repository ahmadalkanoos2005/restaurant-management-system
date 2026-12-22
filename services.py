"""منطق المطعم: الواجهة بتحكي مع هالملف، وهو بيحكي مع database و models."""
import math
from datetime import datetime
import database as db
from models import Order, Material, now

CURRENCIES = ("SYP", "USD", "TRY")
RESTAURANT_NAME = "Shawarma House"   # اسم المطعم (مؤقت): غيّرو من هون وبيتغيّر بكل البرنامج


# ---------- الإعدادات وأسعار الصرف ----------
def get_setting(key):
    return float(db.q("SELECT value FROM settings WHERE key=?", (key,))[0]["value"])


def set_setting(key, value):
    db.run("UPDATE settings SET value=? WHERE key=?", (str(value), key))


def get_rate(currency):
    return db.q("SELECT rate_to_syp r FROM exchange_rates WHERE currency=?", (currency,))[0]["r"]


def set_rate(currency, rate):
    db.run("UPDATE exchange_rates SET rate_to_syp=?, updated_at=? WHERE currency=?",
           (rate, now(), currency))


# ---------- إنشاء الطلب ----------
def create_order(order_type, items, table_no="", customer=None, driver_id=None):
    """items = [(MenuItem, Variant, الكمية), ...]
    customer = {"name":..., "phone":..., "address":...} للتوصيل فقط."""
    if not items:
        raise ValueError("الطلب فاضي")
    for item, _, _ in items:
        if not item.active:
            raise ValueError(f"الصنف «{item.name}» موقوف مؤقتاً")
    order = Order(order_type, table_no)
    if order_type == "توصيل":
        if not customer or not customer.get("address"):
            raise ValueError("التوصيل بيحتاج بيانات الزبون وعنوانه")
        order.customer_id = db.run("INSERT INTO customers(name,phone,address) VALUES(?,?,?)",
                                   (customer["name"], customer.get("phone", ""), customer["address"]))
        order.driver_id = driver_id
        order.delivery_fee = get_setting("delivery_fee")   # أجرة ثابتة
    for item, variant, qty in items:
        order.add_item(item, variant, qty)
    order.save()
    return order


# ---------- المطبخ ----------
def kitchen_queue(specialty_id):
    """أصناف طلبات لساتها ما جهزت وتابعة لاختصاص معين (شيف شاورما مثلاً)."""
    return db.q("""SELECT oi.id item_id, oi.name, oi.qty, oi.status, o.id order_id,
                   o.type, o.table_no, o.created_at, m.prep_minutes
                   FROM order_items oi
                   JOIN orders o ON o.id=oi.order_id
                   JOIN menu_items m ON m.id=oi.menu_item_id
                   WHERE m.specialty_id=? AND oi.status!='جاهز'
                   AND o.status IN ('جديد','قيد التحضير')
                   ORDER BY o.id""", (specialty_id,))


def set_item_status(item_id, status):
    """القسم بيغيّر حالة صنفه، والنظام بيحدّث حالة الطلب كله تلقائياً."""
    db.run("UPDATE order_items SET status=? WHERE id=?", (status, item_id))
    order_id = db.q("SELECT order_id FROM order_items WHERE id=?", (item_id,))[0]["order_id"]
    states = {r["status"] for r in db.q("SELECT status FROM order_items WHERE order_id=?", (order_id,))}
    if states == {"جاهز"}:
        new = "جاهز"
    elif states == {"جديد"}:
        new = "جديد"
    else:
        new = "قيد التحضير"
    db.run("UPDATE orders SET status=? WHERE id=?", (new, order_id))


def advance_delivery(order_id):
    """مراحل التوصيل بعد ما يجهز الطلب."""
    o = Order.get(order_id)
    if o.type != "توصيل":
        raise ValueError("هاد مو طلب توصيل")
    nxt = {"جاهز": "خرج للتوصيل", "خرج للتوصيل": "تم التسليم"}.get(o.status)
    if not nxt:
        raise ValueError(f"ما بنقدر ننقل الطلب من حالة: {o.status}")
    db.run("UPDATE orders SET status=? WHERE id=?", (nxt, order_id))


# ---------- الدفع والفاتورة ----------
def amount_due(order, currency):
    """المبلغ المطلوب بعملة الدفع (الأجنبي بنقربو لفوق لأقرب 0.01)."""
    total_syp = order.total(get_setting("tax_percent"))
    if currency == "SYP":
        return round(total_syp)
    return math.ceil(total_syp / get_rate(currency) * 100) / 100


def pay_order(order_id, method="نقداً", currency="SYP", received=None, shamcash_ref=""):
    """بيحسب المطلوب والباقي (بنفس عملة الدفع)، وبيحفظ الفاتورة ويقفل الطلب."""
    o = Order.get(order_id)
    if o.status not in ("جاهز", "تم التسليم"):
        raise ValueError("الطلب لساتو ما جهز أو انتسلم")
    if method == "شام كاش":
        if not shamcash_ref.strip():
            raise ValueError("اكتب رقم عملية شام كاش")
        currency = "SYP"
    due = amount_due(o, currency)
    received = due if method == "شام كاش" or received is None else float(received)
    if received < due:
        raise ValueError(f"المبلغ ناقص، المطلوب {due} {currency}")
    change = round(received - due, 2)
    inv_id = db.run("""INSERT INTO invoices(order_id,total_syp,currency,rate_used,amount_received,
                    change_given,method,shamcash_ref,paid_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (order_id, o.total(get_setting("tax_percent")), currency, get_rate(currency),
                     received, change, method, shamcash_ref.strip(), now()))
    db.run("UPDATE orders SET status='مدفوع' WHERE id=?", (order_id,))
    return inv_id


def fmt(x, currency="SYP"):
    """الـ LRM بأول النص بيخلي ويندوز يعرض الأرقام إنجليزية."""
    n = f"{x:,.0f} ل.س" if currency == "SYP" else f"{x:,.2f} {currency}"
    return "\u200e" + n


def invoice_text(inv_id):
    inv = db.q("SELECT * FROM invoices WHERE id=?", (inv_id,))[0]
    o = Order.get(inv["order_id"])
    tax = get_setting("tax_percent")
    line = "-" * 36
    out = [f"فاتورة رقم {inv['id']}  (طلب #{o.id})", f"التاريخ: {inv['paid_at']}",
           f"النوع: {o.type}" + (f" - طاولة {o.table_no}" if o.table_no else ""), line]
    out += [f"{i.name} × {i.qty} = {fmt(i.total())}" for i in o.items]
    out += [line, f"المجموع: {fmt(o.subtotal())}",
            f"الضريبة ({tax:g}%): {fmt(o.subtotal() * tax / 100)}"]
    if o.delivery_fee:
        out.append(f"أجرة التوصيل: {fmt(o.delivery_fee)}")
    out += [f"الإجمالي: {fmt(inv['total_syp'])}", line, f"الدفع: {inv['method']} ({inv['currency']})"]
    if inv["currency"] != "SYP":
        out.append(f"سعر الصرف: {inv['rate_used']:,.0f}")
    out.append(f"المستلم: {fmt(inv['amount_received'], inv['currency'])}")
    out.append(f"الباقي: {fmt(inv['change_given'], inv['currency'])}")
    if inv["shamcash_ref"]:
        out.append(f"رقم عملية شام كاش: {inv['shamcash_ref']}")
    return "\n".join(out)


def invoice_data(inv_id):
    """بيانات الفاتورة مرتبة لعرضها بشاشة الفاتورة."""
    inv = db.q("SELECT * FROM invoices WHERE id=?", (inv_id,))[0]
    o = Order.get(inv["order_id"])
    tax = get_setting("tax_percent")
    cur = inv["currency"]
    totals = [("المجموع", fmt(o.subtotal()), False)]
    if tax:
        totals.append((f"الضريبة ({tax:g}%)", fmt(o.subtotal() * tax / 100), False))
    if o.delivery_fee:
        totals.append(("أجرة التوصيل", fmt(o.delivery_fee), False))
    totals.append(("الإجمالي", fmt(inv["total_syp"]), True))
    pay = [("طريقة الدفع", f"{inv['method']} ({cur})")]
    if cur != "SYP":
        pay.append(("سعر الصرف", f"{inv['rate_used']:,.0f}"))
    pay += [("المستلم", fmt(inv["amount_received"], cur)), ("الباقي", fmt(inv["change_given"], cur))]
    if inv["shamcash_ref"]:
        pay.append(("رقم عملية شام كاش", inv["shamcash_ref"]))
    return {"id": inv["id"], "paid_at": inv["paid_at"],
            "type": o.type + (f" - طاولة {o.table_no}" if o.table_no else ""),
            "lines": [(i.name, i.qty, fmt(i.price), fmt(i.total())) for i in o.items],
            "totals": totals, "payment": pay}


def invoice_export(inv_id):
    """بيانات الفاتورة كأرقام (للتصدير لـ Excel)."""
    inv = db.q("SELECT * FROM invoices WHERE id=?", (inv_id,))[0]
    o = Order.get(inv["order_id"])
    sub = o.subtotal()
    tax_amount = round(inv["total_syp"] - sub - o.delivery_fee, 2)   # الضريبة وقت الدفع، مو الحالية
    return {"id": inv["id"], "paid_at": inv["paid_at"], "type": o.type, "table": o.table_no or "",
            "items": [(i.name, i.qty, i.price, i.total()) for i in o.items],
            "subtotal": sub, "tax_amount": tax_amount,
            "tax_percent": round(tax_amount / sub * 100, 2) if sub else 0,
            "delivery_fee": o.delivery_fee, "total": inv["total_syp"],
            "currency": inv["currency"], "rate_used": inv["rate_used"],
            "received": inv["amount_received"], "change": inv["change_given"],
            "method": inv["method"], "shamcash_ref": inv["shamcash_ref"] or ""}


# ---------- المحاسبة ----------
def report(period):
    """period = 'YYYY-MM' للشهر أو 'YYYY-MM-DD' لليوم.
    الرواتب لليوم = راتب الشهر ÷ 30."""
    p = period + "%"
    one = lambda sql, a=(): db.q(sql, a)[0][0] or 0
    revenue = one("SELECT SUM(total_syp) FROM invoices WHERE paid_at LIKE ?", (p,))
    expenses = one("SELECT SUM(amount_syp) FROM expenses WHERE date LIKE ?", (p,))
    payroll = one("SELECT SUM(r.monthly_salary) FROM employees e JOIN roles r ON r.id=e.role_id")
    if len(period) > 7:
        payroll /= 30
    top = db.q("""SELECT oi.name, SUM(oi.qty) qty FROM order_items oi JOIN orders o ON o.id=oi.order_id
               WHERE o.status='مدفوع' AND o.created_at LIKE ? GROUP BY oi.name
               ORDER BY qty DESC LIMIT 5""", (p,))
    by_dept = db.q("""SELECT s.name, SUM(oi.price*oi.qty) sales FROM order_items oi
                   JOIN orders o ON o.id=oi.order_id JOIN menu_items m ON m.id=oi.menu_item_id
                   JOIN specialties s ON s.id=m.specialty_id
                   WHERE o.status='مدفوع' AND o.created_at LIKE ? GROUP BY s.name
                   ORDER BY sales DESC""", (p,))
    return {"revenue": revenue, "payroll": payroll, "expenses": expenses,
            "net": revenue - payroll - expenses,
            "top_items": [(r["name"], r["qty"]) for r in top],
            "by_specialty": [(r["name"], r["sales"]) for r in by_dept]}


# ---------- مدة التحضير والأصناف الموقوفة ----------
def minutes_since(ts):
    """كم دقيقة مرّت على وقت معين (بصيغة 2026-11-02 12:45)."""
    return int((datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M")).total_seconds() // 60)


def set_item_active(item_id, active):
    """تعليق الصنف (active=0) أو إعادة تفعيلو. بيختفي من الطلبات وبيضل بالفواتير."""
    db.run("UPDATE menu_items SET active=? WHERE id=?", (1 if active else 0, item_id))


# ---------- المخزون ----------
def inventory_alerts():
    """(عدد المواد المنتهية، عدد القريبة من الانتهاء)."""
    st = [m.status() for m in Material.all()]
    return st.count("منتهي"), st.count("قريب الانتهاء")
