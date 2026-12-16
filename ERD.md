# EcOmReSys ERD

```mermaid
erDiagram
    roles ||--o{ users : assigns
    users ||--o| customers : identifies
    users ||--o| carts : owns
    users ||--o{ shipping_addresses : has
    users ||--o{ orders : places
    users ||--o{ audit_logs : creates
    categories ||--o{ products : contains
    products ||--o{ product_images : has
    carts ||--o{ cart_items : contains
    products ||--o{ cart_items : included_in
    shipping_addresses ||--o{ orders : receives
    orders ||--o{ order_items : contains
    products ||--o{ order_items : purchased_as
    payment_methods ||--o{ payments : used_by
    orders ||--o{ payments : paid_by
    payments ||--o{ transactions : produces
    payments ||--o{ refunds : refunded_by
    orders ||--o| revenue_records : recognizes

    users {
      int id PK
      int role_id FK
      varchar name
      varchar email UK
      varchar password_hash
    }
    roles { int id PK varchar name UK }
    customers { int id PK int user_id FK varchar phone }
    categories { int id PK varchar name UK }
    products { int id PK int category_id FK varchar name decimal price int stock_quantity }
    product_images { int id PK int product_id FK varchar image_url }
    carts { int id PK int user_id FK }
    cart_items { int id PK int cart_id FK int product_id FK int quantity }
    shipping_addresses { int id PK int user_id FK varchar address_line }
    orders { int id PK varchar order_number UK int user_id FK decimal total_amount varchar status }
    order_items { int id PK int order_id FK int product_id FK int quantity decimal unit_price }
    payment_methods { int id PK varchar name UK }
    payments { int id PK int order_id FK varchar payment_reference UK decimal amount varchar status }
    transactions { int id PK int payment_id FK varchar transaction_reference UK }
    refunds { int id PK int payment_id FK decimal amount varchar refund_reference UK }
    revenue_records { int id PK int order_id FK decimal gross_sales decimal net_revenue }
    audit_logs { int id PK int user_id FK varchar action }
```

## Primary and foreign keys
- Every table uses an integer `id` primary key.
- `users.role_id`, `customers.user_id`, `carts.user_id`, and order/address relationships use foreign keys.
- `order_number` and `payment_reference` are unique transaction identifiers.
- Monetary values use `DECIMAL(12,2)`.
- Stock and cart constraints prevent negative quantities.
