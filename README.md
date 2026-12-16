# EcOmReSys

EcOmReSys is a Flask, Bootstrap, Chart.js, and MySQL e-commerce revenue management system.

## Features

- Simple EcOmReSys-branded customer authentication and role-based access.
- Product catalog, categories, inventory, cart, checkout, orders, and payments.
- Protected administrator dashboard for products, inventory, customers, orders, reports, and refunds.
- Revenue recognition for paid, non-cancelled orders; refunds reduce net revenue.
- CSV/PDF report exports and interactive Chart.js analytics.
- Transaction-safe order stock updates and duplicate payment prevention.

## Revenue rule

Gross sales are the stored subtotal of paid, non-cancelled orders. Net revenue is gross sales minus discounts and refunds. Shipping fees are reported separately and are not included in net revenue. Average order value is recognized net revenue divided by recognized eligible orders.

## Quick start

1. Create the virtual environment and install dependencies:
   ```powershell
   & ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and set `DATABASE_URL` for MySQL 8.4.
3. Load `schema.sql` in MySQL Workbench or mysql:
   ```sql
   SOURCE C:/Users/dell/Desktop/ecomresys/schema.sql;
   ```
4. Run seed data:
   ```powershell
   & ".\.venv\Scripts\python.exe" seed.py
   ```
5. Start the application:
   ```powershell
   & ".\.venv\Scripts\python.exe" app.py
   ```
6. Open `http://127.0.0.1:5055`. The EcOmReSys port is isolated from other applications.

SQLite is used automatically only when `DATABASE_URL` is absent. This supports local development and tests. Set MySQL for production.

## Demo accounts

- Administrator: `admin@ecomresys.local` / `Admin123!`
- Customer: `customer@ecomresys.local` / `Customer123!`

## Tests

```powershell
& ".\.venv\Scripts\python.exe" -m pip install pytest
& ".\.venv\Scripts\python.exe" -m pytest -q
```

## Main API groups

- `/api/auth/*`
- `/api/products`, `/api/categories`
- `/api/cart`, `/api/orders`, `/api/payments`
- `/api/revenue/*`
- `/api/admin/*`

See [ERD.md](ERD.md) for the complete database relationship diagram.
