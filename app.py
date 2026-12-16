import os
import csv
import io
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, jsonify, request, render_template, redirect, url_for, session, send_file, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from sqlalchemy import func
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from models import (
    db, Role, User, Customer, Category, Product, ProductImage, Cart, CartItem,
    ShippingAddress, Discount, PaymentMethod, Order, OrderItem, Payment,
    Transaction, Refund, RevenueRecord, AuditLog,
)

load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "development-only-key"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///ecomresys.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager = LoginManager(app)
    login_manager.login_view = "login"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    def json_error(message, status=400):
        return jsonify({"error": message}), status

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_admin:
                abort(403)
            return view(*args, **kwargs)
        return wrapped

    def audit(action, entity_type=None, entity_id=None, details=None):
        db.session.add(AuditLog(
            user_id=current_user.id if current_user.is_authenticated else None,
            action=action, entity_type=entity_type, entity_id=entity_id, details=details,
        ))

    with app.app_context():
        db.create_all()
        if not Role.query.first():
            db.session.add_all([Role(name="administrator"), Role(name="customer")])
            db.session.commit()

    @app.route("/")
    def index():
        products = Product.query.filter_by(is_available=True).order_by(Product.created_at.desc()).all()
        categories = Category.query.order_by(Category.name).all()
        return render_template("index.html", products=products, categories=categories)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            data = request.form if request.form else request.get_json(silent=True) or {}
            email = (data.get("email") or "").strip().lower()
            password = data.get("password") or ""
            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password) or not user.is_active_account:
                if request.is_json:
                    return json_error("Invalid email or password", 401)
                return render_template("login.html", error="Invalid email or password")
            login_user(user, remember=bool(data.get("remember")))
            audit("User login")
            db.session.commit()
            if request.is_json:
                return jsonify({"message": "Login successful", "role": user.role.name})
            return redirect(url_for("admin_dashboard") if user.is_admin else url_for("index"))
        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            data = request.form if request.form else request.get_json(silent=True) or {}
            name = (data.get("name") or "").strip()
            email = (data.get("email") or "").strip().lower()
            password = data.get("password") or ""
            confirm = data.get("confirm_password") or ""
            if len(password) < 8 or password != confirm:
                if request.is_json:
                    return json_error("Passwords must match and contain at least 8 characters")
                return render_template("register.html", error="Passwords must match and contain at least 8 characters")
            if not name or not email:
                return json_error("Name and email are required") if request.is_json else render_template("register.html", error="Name and email are required")
            if User.query.filter_by(email=email).first():
                return json_error("Email is already registered", 409) if request.is_json else render_template("register.html", error="Email is already registered")
            customer_role = Role.query.filter_by(name="customer").one()
            user = User(role=customer_role, name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            db.session.add(Customer(user_id=user.id))
            db.session.add(Cart(user_id=user.id))
            audit("Customer registered", "users", user.id)
            db.session.commit()
            if request.is_json:
                return jsonify({"message": "Registration successful", "id": user.id}), 201
            login_user(user)
            return redirect(url_for("index"))
        return render_template("register.html")

    @app.route("/logout", methods=["POST", "GET"])
    @login_required
    def logout():
        audit("User logout")
        db.session.commit()
        logout_user()
        if request.is_json:
            return jsonify({"message": "Logged out"})
        return redirect(url_for("login"))

    @app.route("/api/auth/register", methods=["POST"])
    def api_register():
        return register()

    @app.route("/api/auth/login", methods=["POST"])
    def api_login():
        return login()

    @app.route("/api/auth/logout", methods=["POST"])
    @login_required
    def api_logout():
        audit("User logout")
        db.session.commit()
        logout_user()
        return jsonify({"message": "Logged out"})

    @app.route("/api/categories", methods=["GET", "POST"])
    def api_categories():
        if request.method == "GET":
            return jsonify([{"id": c.id, "name": c.name, "description": c.description} for c in Category.query.all()])
        if not current_user.is_admin:
            return json_error("Administrator access required", 403)
        data = request.get_json() or {}
        if not data.get("name"):
            return json_error("Name is required")
        category = Category(name=data["name"].strip(), description=data.get("description"))
        db.session.add(category)
        audit("Created category", "categories")
        db.session.commit()
        return jsonify({"id": category.id, "name": category.name}), 201

    @app.route("/api/categories/<int:category_id>", methods=["PUT", "DELETE"])
    @admin_required
    def api_category(category_id):
        category = db.session.get(Category, category_id)
        if not category:
            return json_error("Category not found", 404)
        if request.method == "PUT":
            data = request.get_json() or {}
            if data.get("name"):
                category.name = data["name"].strip()
            category.description = data.get("description", category.description)
            audit("Updated category", "categories", category.id)
            db.session.commit()
            return jsonify({"id": category.id, "name": category.name})
        db.session.delete(category)
        audit("Deleted category", "categories", category.id)
        db.session.commit()
        return jsonify({"message": "Category deleted"})

    @app.route("/api/products")
    def api_products():
        search = (request.args.get("search") or "").strip()
        category_id = request.args.get("category")
        sort = request.args.get("sort", "name")
        query = Product.query.filter_by(is_available=True)
        if search:
            query = query.filter(Product.name.ilike(f"%{search}%"))
        if category_id:
            query = query.filter_by(category_id=int(category_id))
        if sort == "price_low":
            query = query.order_by(Product.price.asc())
        elif sort == "price_high":
            query = query.order_by(Product.price.desc())
        else:
            query = query.order_by(Product.name)
        return jsonify([{
            "id": p.id, "name": p.name, "description": p.description,
            "category": p.category.name, "price": float(p.price),
            "stock_quantity": p.stock_quantity, "image_url": p.image_url,
        } for p in query.all()])

    @app.route("/api/products/<int:product_id>")
    def api_product(product_id):
        p = db.session.get(Product, product_id)
        if not p:
            return json_error("Product not found", 404)
        return jsonify({"id": p.id, "name": p.name, "description": p.description,
                        "category": p.category.name, "price": float(p.price),
                        "stock_quantity": p.stock_quantity, "image_url": p.image_url,
                        "is_available": p.is_available})

    @app.route("/api/products", methods=["POST"])
    @admin_required
    def create_product():
        data = request.get_json() or {}
        try:
            price = Decimal(str(data["price"]))
            stock = int(data.get("stock_quantity", 0))
        except (KeyError, ValueError):
            return json_error("Valid price and stock quantity are required")
        category = db.session.get(Category, int(data["category_id"]))
        if not category or price < 0 or stock < 0:
            return json_error("Invalid product data")
        product = Product(category_id=category.id, name=data["name"].strip(),
                          description=data.get("description"), price=price,
                          stock_quantity=stock, image_url=data.get("image_url"),
                          is_available=data.get("is_available", True))
        db.session.add(product)
        audit("Created product", "products")
        db.session.commit()
        return jsonify({"id": product.id, "name": product.name}), 201

    @app.route("/api/products/<int:product_id>", methods=["PUT", "DELETE"])
    @admin_required
    def edit_product(product_id):
        product = db.session.get(Product, product_id)
        if not product:
            return json_error("Product not found", 404)
        if request.method == "DELETE":
            product.is_available = False
            audit("Archived product", "products", product.id)
            db.session.commit()
            return jsonify({"message": "Product archived"})
        data = request.get_json() or {}
        for field in ("name", "description", "image_url", "is_available"):
            if field in data:
                setattr(product, field, data[field])
        if "price" in data:
            product.price = Decimal(str(data["price"]))
        if "stock_quantity" in data:
            product.stock_quantity = int(data["stock_quantity"])
        if "category_id" in data:
            product.category_id = int(data["category_id"])
        audit("Updated product", "products", product.id)
        db.session.commit()
        return jsonify({"id": product.id, "name": product.name})

    @app.route("/api/cart")
    @login_required
    def api_cart():
        cart = current_user.cart or Cart(user_id=current_user.id)
        if cart not in db.session:
            db.session.add(cart)
            db.session.commit()
        items = [{
            "id": i.id, "product_id": i.product_id, "name": i.product.name,
            "price": float(i.product.price), "quantity": i.quantity,
            "subtotal": float(i.product.price * i.quantity),
        } for i in cart.items]
        total = sum((Decimal(str(i["subtotal"])) for i in items), Decimal("0"))
        return jsonify({"items": items, "total": float(total)})

    @app.route("/api/cart/items", methods=["POST"])
    @login_required
    def add_cart_item():
        data = request.get_json() or {}
        product = db.session.get(Product, int(data.get("product_id", 0)))
        quantity = int(data.get("quantity", 1))
        if not product or not product.is_available:
            return json_error("Product unavailable", 404)
        if quantity < 1:
            return json_error("Quantity must be at least 1")
        cart = current_user.cart
        item = next((i for i in cart.items if i.product_id == product.id), None)
        new_quantity = quantity if not item else item.quantity + quantity
        if new_quantity > product.stock_quantity:
            return json_error("Quantity exceeds available inventory", 409)
        if item:
            item.quantity = new_quantity
        else:
            db.session.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=quantity))
        db.session.commit()
        return jsonify({"message": "Added to cart"}), 201

    @app.route("/api/cart/items/<int:item_id>", methods=["PUT", "DELETE"])
    @login_required
    def edit_cart_item(item_id):
        item = db.session.get(CartItem, item_id)
        if not item or item.cart_id != current_user.cart.id:
            return json_error("Cart item not found", 404)
        if request.method == "DELETE":
            db.session.delete(item)
            db.session.commit()
            return jsonify({"message": "Item removed"})
        quantity = int((request.get_json() or {}).get("quantity", 1))
        if quantity < 1:
            return json_error("Quantity must be at least 1")
        if quantity > item.product.stock_quantity:
            return json_error("Quantity exceeds available inventory", 409)
        item.quantity = quantity
        db.session.commit()
        return jsonify({"message": "Cart updated"})

    @app.route("/api/orders", methods=["POST", "GET"])
    @login_required
    def api_orders():
        if request.method == "GET":
            query = Order.query if current_user.is_admin else Order.query.filter_by(user_id=current_user.id)
            orders = query.order_by(Order.created_at.desc()).all()
            return jsonify([{"id": o.id, "order_number": o.order_number,
                             "status": o.status, "total_amount": float(o.total_amount),
                             "created_at": o.created_at.isoformat()} for o in orders])

        data = request.get_json() or {}
        cart = current_user.cart
        if not cart or not cart.items:
            return json_error("Cart is empty")
        try:
            address = ShippingAddress(
                user_id=current_user.id,
                recipient_name=data["recipient_name"],
                phone=data["phone"],
                address_line=data["address_line"],
                city=data["city"],
                postal_code=data.get("postal_code"),
            )
            db.session.add(address)
            db.session.flush()
            subtotal = Decimal("0")
            for item in cart.items:
                if item.quantity > item.product.stock_quantity:
                    db.session.rollback()
                    return json_error(f"Insufficient stock for {item.product.name}", 409)
                subtotal += item.product.price * item.quantity
            discount_amount = Decimal(str(data.get("discount_amount", "0")))
            shipping_fee = Decimal(str(data.get("shipping_fee", "0")))
            total = subtotal - discount_amount + shipping_fee
            order = Order(
                order_number=f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}",
                user_id=current_user.id, shipping_address_id=address.id,
                subtotal=subtotal, discount_amount=discount_amount,
                shipping_fee=shipping_fee, total_amount=total,
            )
            db.session.add(order)
            db.session.flush()
            for item in cart.items:
                line_total = item.product.price * item.quantity
                db.session.add(OrderItem(order_id=order.id, product_id=item.product.id,
                                         quantity=item.quantity, unit_price=item.product.price,
                                         subtotal=line_total))
                item.product.stock_quantity -= item.quantity
            cart.items.clear()
            audit("Created order", "orders", order.id)
            db.session.commit()
            return jsonify({"id": order.id, "order_number": order.order_number,
                            "total_amount": float(order.total_amount)}), 201
        except (KeyError, TypeError, ValueError):
            db.session.rollback()
            return json_error("Recipient, phone, address, and city are required")

    @app.route("/api/orders/<int:order_id>")
    @login_required
    def api_order(order_id):
        order = db.session.get(Order, order_id)
        if not order or (not current_user.is_admin and order.user_id != current_user.id):
            return json_error("Order not found", 404)
        return jsonify({
            "id": order.id, "order_number": order.order_number, "status": order.status,
            "subtotal": float(order.subtotal), "discount_amount": float(order.discount_amount),
            "shipping_fee": float(order.shipping_fee), "total_amount": float(order.total_amount),
            "items": [{"product": i.product.name, "quantity": i.quantity,
                       "unit_price": float(i.unit_price), "subtotal": float(i.subtotal)}
                      for i in order.items],
        })

    @app.route("/api/orders/<int:order_id>/status", methods=["PUT"])
    @admin_required
    def update_order_status(order_id):
        order = db.session.get(Order, order_id)
        if not order:
            return json_error("Order not found", 404)
        status = (request.get_json() or {}).get("status")
        allowed = {"Pending", "Confirmed", "Processing", "Shipped", "Delivered", "Cancelled"}
        if status not in allowed:
            return json_error("Invalid order status")
        if status == "Cancelled" and order.status != "Cancelled":
            for item in order.items:
                item.product.stock_quantity += item.quantity
        elif order.status == "Cancelled" and status != "Cancelled":
            for item in order.items:
                if item.product.stock_quantity < item.quantity:
                    return json_error("Insufficient stock to restore order", 409)
                item.product.stock_quantity -= item.quantity
        order.status = status
        audit("Updated order status", "orders", order.id, status)
        db.session.commit()
        return jsonify({"id": order.id, "status": order.status})

    @app.route("/api/payments", methods=["POST", "GET"])
    @login_required
    def api_payments():
        if request.method == "GET":
            query = Payment.query if current_user.is_admin else Payment.query.join(Order).filter(Order.user_id == current_user.id)
            payments = query.order_by(Payment.id.desc()).all()
            return jsonify([{"id": p.id, "order_id": p.order_id,
                             "payment_reference": p.payment_reference, "amount": float(p.amount),
                             "status": p.status} for p in payments])
        data = request.get_json() or {}
        order = db.session.get(Order, int(data.get("order_id", 0)))
        if not order or (not current_user.is_admin and order.user_id != current_user.id):
            return json_error("Order not found", 404)
        if Payment.query.filter_by(order_id=order.id).filter(Payment.status.in_(["Paid", "Pending"])).first():
            return json_error("An active payment already exists for this order", 409)
        method = db.session.get(PaymentMethod, int(data.get("payment_method_id", 0)))
        if not method or not method.is_active:
            return json_error("Invalid payment method")
        status = "Paid" if data.get("simulate_success") and current_user.is_admin is False else data.get("status", "Pending")
        if status not in {"Pending", "Paid", "Failed", "Refunded", "Partially Refunded"}:
            return json_error("Invalid payment status")
        payment = Payment(order_id=order.id, payment_method_id=method.id,
                          payment_reference=f"PAY-{uuid.uuid4().hex.upper()}",
                          amount=order.total_amount, status=status,
                          paid_at=datetime.utcnow() if status == "Paid" else None)
        db.session.add(payment)
        db.session.flush()
        db.session.add(Transaction(payment_id=payment.id,
                                    transaction_reference=f"TXN-{uuid.uuid4().hex.upper()}",
                                    amount=payment.amount, status=status))
        if status == "Paid":
            existing = RevenueRecord.query.filter_by(order_id=order.id).first()
            if not existing:
                db.session.add(RevenueRecord(
                    order_id=order.id, gross_sales=order.subtotal,
                    discount_amount=order.discount_amount, refund_amount=0,
                    shipping_revenue=order.shipping_fee,
                    net_revenue=order.subtotal - order.discount_amount,
                ))
        audit("Recorded payment", "payments", payment.id)
        db.session.commit()
        return jsonify({"id": payment.id, "payment_reference": payment.payment_reference,
                        "status": payment.status}), 201

    @app.route("/api/payments/<int:payment_id>")
    @login_required
    def api_payment(payment_id):
        payment = db.session.get(Payment, payment_id)
        if not payment or (not current_user.is_admin and payment.order.user_id != current_user.id):
            return json_error("Payment not found", 404)
        return jsonify({"id": payment.id, "order_id": payment.order_id,
                        "payment_reference": payment.payment_reference,
                        "amount": float(payment.amount), "status": payment.status,
                        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None})

    def eligible_revenue(start=None, end=None):
        query = db.session.query(
            func.coalesce(func.sum(RevenueRecord.gross_sales), 0),
            func.coalesce(func.sum(RevenueRecord.discount_amount), 0),
            func.coalesce(func.sum(RevenueRecord.refund_amount), 0),
            func.coalesce(func.sum(RevenueRecord.shipping_revenue), 0),
            func.coalesce(func.sum(RevenueRecord.net_revenue), 0),
            func.count(RevenueRecord.id),
        )
        if start:
            query = query.filter(RevenueRecord.recognized_at >= start)
        if end:
            query = query.filter(RevenueRecord.recognized_at < end)
        return query.one()

    @app.route("/api/revenue/summary")
    @admin_required
    def revenue_summary():
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue()
        customers = Customer.query.count()
        paid_count = Payment.query.filter_by(status="Paid").count()
        return jsonify({
            "gross_sales": float(gross), "net_revenue": float(net),
            "total_orders": order_count, "successful_payments": paid_count,
            "refunds": float(refunds), "discounts": float(discounts),
            "shipping_revenue": float(shipping),
            "average_order_value": float(net / order_count) if order_count else 0,
            "total_customers": customers,
        })

    def revenue_period(period, start, end):
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue(start, end)
        return {"period": period, "gross_sales": float(gross), "net_revenue": float(net),
                "discounts": float(discounts), "refunds": float(refunds),
                "shipping_revenue": float(shipping), "order_count": order_count}

    @app.route("/api/revenue/daily")
    @admin_required
    def revenue_daily():
        start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        return jsonify(revenue_period("today", start, start + timedelta(days=1)))

    @app.route("/api/revenue/weekly")
    @admin_required
    def revenue_weekly():
        end = datetime.utcnow()
        start = end - timedelta(days=7)
        return jsonify(revenue_period("last_7_days", start, end))

    @app.route("/api/revenue/monthly")
    @admin_required
    def revenue_monthly():
        end = datetime.utcnow()
        start = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return jsonify(revenue_period("this_month", start, end))

    @app.route("/api/revenue/yearly")
    @admin_required
    def revenue_yearly():
        end = datetime.utcnow()
        start = end.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        return jsonify(revenue_period("this_year", start, end))

    @app.route("/api/revenue/top-products")
    @admin_required
    def top_products():
        rows = db.session.query(Product.name, func.sum(OrderItem.quantity).label("quantity"),
                                func.sum(OrderItem.subtotal).label("sales")).join(
            OrderItem, OrderItem.product_id == Product.id
        ).join(Order, Order.id == OrderItem.order_id).filter(
            Order.status != "Cancelled"
        ).group_by(Product.id).order_by(func.sum(OrderItem.subtotal).desc()).limit(10).all()
        return jsonify([{"name": r.name, "quantity": int(r.quantity), "sales": float(r.sales)} for r in rows])

    @app.route("/api/revenue/by-category")
    @admin_required
    def revenue_by_category():
        rows = db.session.query(Category.name, func.sum(OrderItem.subtotal).label("sales")).join(
            Product, Product.category_id == Category.id
        ).join(OrderItem, OrderItem.product_id == Product.id).join(
            Order, Order.id == OrderItem.order_id
        ).filter(Order.status != "Cancelled").group_by(Category.id).all()
        return jsonify([{"category": r.name, "sales": float(r.sales)} for r in rows])

    @app.route("/api/admin/dashboard")
    @admin_required
    def admin_dashboard_api():
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue()
        return jsonify({
            "total_revenue": float(net), "total_orders": Order.query.count(),
            "total_products": Product.query.count(),
            "total_customers": Customer.query.count(),
            "pending_orders": Order.query.filter_by(status="Pending").count(),
            "completed_orders": Order.query.filter_by(status="Delivered").count(),
            "low_stock_products": Product.query.filter(Product.stock_quantity < 10, Product.is_available.is_(True)).count(),
            "recent_transactions": [{"id": p.id, "reference": p.payment_reference,
                                     "amount": float(p.amount), "status": p.status}
                                    for p in Payment.query.order_by(Payment.id.desc()).limit(8).all()],
        })

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        return render_template("admin/dashboard.html")

    @app.route("/api/admin/customers")
    @admin_required
    def admin_customers():
        return jsonify([{"id": c.id, "name": c.user.name, "email": c.user.email,
                         "is_active": c.user.is_active_account}
                        for c in Customer.query.join(User).all()])

    @app.route("/api/admin/orders")
    @admin_required
    def admin_orders():
        return jsonify([{"id": o.id, "order_number": o.order_number,
                         "customer": o.user.name, "status": o.status,
                         "total_amount": float(o.total_amount),
                         "created_at": o.created_at.isoformat()}
                        for o in Order.query.order_by(Order.created_at.desc()).all()])

    @app.route("/api/admin/reports")
    @admin_required
    def admin_reports():
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue()
        return jsonify({"gross_sales": float(gross), "net_revenue": float(net),
                        "discounts": float(discounts), "refunds": float(refunds),
                        "shipping_revenue": float(shipping), "order_count": order_count})

    @app.route("/api/admin/refunds", methods=["POST"])
    @admin_required
    def process_refund():
        data = request.get_json() or {}
        payment = db.session.get(Payment, int(data.get("payment_id", 0)))
        if not payment or payment.status not in {"Paid", "Partially Refunded"}:
            return json_error("Paid payment not found")
        amount = Decimal(str(data.get("amount", "0")))
        refunded = db.session.query(func.coalesce(func.sum(Refund.amount), 0)).filter_by(payment_id=payment.id).scalar()
        if amount <= 0 or amount > payment.amount - Decimal(str(refunded)):
            return json_error("Invalid refund amount")
        refund = Refund(payment_id=payment.id, refund_reference=f"REF-{uuid.uuid4().hex.upper()}",
                        amount=amount, reason=data.get("reason"))
        db.session.add(refund)
        payment.status = "Partially Refunded" if amount < payment.amount - Decimal(str(refunded)) else "Refunded"
        record = RevenueRecord.query.filter_by(order_id=payment.order_id).first()
        if record:
            record.refund_amount = Decimal(str(record.refund_amount or 0)) + amount
            record.net_revenue = record.gross_sales - record.discount_amount - record.refund_amount
        audit("Processed refund", "refunds")
        db.session.commit()
        return jsonify({"refund_reference": refund.refund_reference, "amount": float(amount)})

    @app.route("/api/admin/reports.csv")
    @admin_required
    def report_csv():
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Gross Sales", gross])
        writer.writerow(["Net Revenue", net])
        writer.writerow(["Discounts", discounts])
        writer.writerow(["Refunds", refunds])
        writer.writerow(["Shipping Revenue", shipping])
        writer.writerow(["Order Count", order_count])
        response = app.response_class(output.getvalue(), mimetype="text/csv")
        response.headers["Content-Disposition"] = "attachment; filename=ecomresys-revenue.csv"
        return response

    @app.route("/api/admin/reports.pdf")
    @admin_required
    def report_pdf():
        gross, discounts, refunds, shipping, net, order_count = eligible_revenue()
        output = io.BytesIO()
        pdf = canvas.Canvas(output, pagesize=A4)
        pdf.setTitle("EcOmReSys Revenue Report")
        pdf.drawString(50, 800, "EcOmReSys - Revenue Report")
        pdf.drawString(50, 770, f"Generated: {datetime.utcnow().isoformat()} UTC")
        rows = [("Gross Sales", gross), ("Net Revenue", net), ("Discounts", discounts),
                ("Refunds", refunds), ("Shipping Revenue", shipping), ("Order Count", order_count)]
        y = 730
        for label, value in rows:
            pdf.drawString(50, y, f"{label}: {value}")
            y -= 30
        pdf.save()
        output.seek(0)
        return send_file(output, mimetype="application/pdf", as_attachment=True,
                         download_name="ecomresys-revenue.pdf")

    @app.route("/cart")
    @login_required
    def cart_page():
        return render_template("cart.html")

    @app.route("/checkout")
    @login_required
    def checkout():
        return render_template("checkout.html")

    @app.route("/account")
    @login_required
    def account():
        return render_template("account.html")

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("error.html", code=403, message="Administrator access required"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="Page not found"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5055")),
        debug=os.getenv("FLASK_ENV", "development") == "development",
    )
