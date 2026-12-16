from decimal import Decimal
from app import create_app
from models import db, Role, User, Customer, Cart, Category, Product, PaymentMethod

app = create_app()
with app.app_context():
    db.create_all()
    if not Role.query.filter_by(name="administrator").first():
        db.session.add_all([Role(name="administrator"), Role(name="customer")])
        db.session.commit()

    admin_role = Role.query.filter_by(name="administrator").one()
    customer_role = Role.query.filter_by(name="customer").one()
    if not User.query.filter_by(email="admin@ecomresys.local").first():
        admin = User(role=admin_role, name="System Administrator", email="admin@ecomresys.local")
        admin.set_password("Admin123!")
        db.session.add(admin)

    if not User.query.filter_by(email="customer@ecomresys.local").first():
        customer = User(role=customer_role, name="Demo Customer", email="customer@ecomresys.local")
        customer.set_password("Customer123!")
        db.session.add(customer)
        db.session.flush()
        db.session.add(Customer(user_id=customer.id))
        db.session.add(Cart(user_id=customer.id))

    for name in ("Electronics", "Fashion", "Home & Living", "Sports"):
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name, description=f"{name} products"))
    db.session.commit()

    if Product.query.count() == 0:
        electronics = Category.query.filter_by(name="Electronics").one()
        fashion = Category.query.filter_by(name="Fashion").one()
        home = Category.query.filter_by(name="Home & Living").one()
        db.session.add_all([
            Product(category=electronics, name="Wireless Headphones", description="Noise-isolating Bluetooth headphones", price=Decimal("79.99"), stock_quantity=45, image_url="https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=600"),
            Product(category=electronics, name="Smart Watch", description="Fitness and notification smart watch", price=Decimal("129.99"), stock_quantity=18, image_url="https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=600"),
            Product(category=fashion, name="Classic Backpack", description="Durable everyday backpack", price=Decimal("49.50"), stock_quantity=32, image_url="https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=600"),
            Product(category=home, name="Desk Lamp", description="Adjustable LED desk lamp", price=Decimal("34.95"), stock_quantity=8, image_url="https://images.unsplash.com/photo-1507473885765-e6ed057f782c?w=600"),
        ])
    for name in ("Cash on Delivery", "Credit Card", "Debit Card", "Digital Wallet"):
        if not PaymentMethod.query.filter_by(name=name).first():
            db.session.add(PaymentMethod(name=name))
    db.session.commit()
    print("Seed data loaded.")
