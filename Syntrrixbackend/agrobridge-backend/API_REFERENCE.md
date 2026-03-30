# Agrobridge API Reference

This document describes the HTTP API exposed by the Agrobridge backend.

## Base URL

- **API base path**: `/api/`
- **Example dev base URL**: `http://127.0.0.1:8000/api`

## Authentication

Most endpoints require JWT authentication.

- **Header**: `Authorization: Bearer <access_token>`
- **Login** returns `access` and `refresh` tokens.

### Common response envelope

Most endpoints return one of these shapes:

```json
{ "success": true, "data": { } }
```

```json
{ "success": true, "count": 10, "data": [ ] }
```

```json
{ "success": false, "message": "Human readable error", "errors": { } }
```

## Content types

- **JSON**: `Content-Type: application/json`
- **File uploads**: `multipart/form-data`

---

## 1) Auth

### POST `/auth/login/` (public)

Authenticate a user and issue JWT tokens.

#### Request (JSON)

```json
{
  "email": "user@example.com",
  "password": "your_password"
}
```

#### Response 200

```json
{
  "success": true,
  "message": "Login successful.",
  "token_type": "Bearer",
  "access": "jwt_access_token",
  "refresh": "jwt_refresh_token",
  "user": {
    "id": 123,
    "full_name": "Seller Name",
    "role": { "role_id": 2, "role_name": "seller" }
  }
}
```

---

## 2) Buyers

### POST `/buyers/` (public)

Register a buyer.

#### Request (JSON)

Payload is validated by `BuyerRegistrationSerializer` (see backend serializer for exact fields). Common fields:

```json
{
  "full_name": "Buyer Name",
  "email": "buyer@example.com",
  "password": "password"
}
```

#### Response 201

```json
{ "success": true, "message": "Buyer registered successfully.", "user_id": 1 }
```

### GET `/buyers/` (admin)

List buyers.

#### Response 200

```json
{ "success": true, "count": 1, "data": [ { "id": 1, "email": "buyer@example.com" } ] }
```

---

## 3) Sellers

### POST `/sellers/` (public)

Register a seller.

#### Request (JSON)

Payload is validated by `SellerRegistrationSerializer` (see backend serializer for exact fields). Common fields:

```json
{
  "full_name": "Seller Name",
  "email": "seller@example.com",
  "password": "password"
}
```

#### Response 201

```json
{ "success": true, "message": "Seller registered successfully.", "user_id": 10 }
```

### GET `/sellers/` (admin)

List sellers.

### PATCH `/sellers/?user_id=<seller_user_id>` (admin)

Update seller status.

#### Request (JSON)

```json
{ "status": "active" }
```

Valid values: `active`, `inactive`, `pending`

### PUT `/sellers/` (authenticated)

Update the authenticated seller profile.

#### Request (JSON, partial)

```json
{
  "full_name": "New Name",
  "phone": "9999999999",
  "company_name": "Company",
  "gst_number": "GSTIN...",
  "address": "Address",
  "pan_number": "PAN...",
  "account_holder_name": "Name",
  "account_number": "0000000000",
  "ifsc_code": "IFSC...",
  "bank_name": "Bank"
}
```

---

## 4) Suppliers (authenticated)

### POST `/suppliers/`

Create supplier (seller ownership is inferred from the token).

#### Request (JSON)

```json
{
  "supplier_name": "ABC Traders",
  "email_id": "abc@example.com",
  "mobile_number": "9999999999",
  "whatsapp_number": "9999999999",
  "address": "Address"
}
```

### GET `/suppliers/?supplier_id=<id>`

- If `supplier_id` is provided: returns a single supplier.
- Otherwise: returns all suppliers for the authenticated seller.

### PATCH `/suppliers/?supplier_id=<id>`

Partial update. You cannot change supplier ownership.

---

## 5) Categories (authenticated)

### POST `/categories/`

Create category. If `seller_user` isn’t provided, it defaults to the authenticated user.

#### Request (JSON)

```json
{
  "category_name": "Seeds",
  "description": "Optional"
}
```

### GET `/categories/?category_id=<id>&seller_user=<seller_user_id>`

### PATCH `/categories/?category_id=<id>`

### DELETE `/categories/?category_id=<id>`

---

## 6) Products (authenticated)

### POST `/products/`

Create a product. `seller_user` is required by the view.

#### Request (JSON)

```json
{
  "product_name": "Wheat",
  "seller_user": 10,
  "purchase_price": 20,
  "sale_price": 25,
  "mrp": 30,
  "gst": 5,
  "barcode": "optional",
  "unit": "kg",
  "initial_quantity": 100
}
```

### GET `/products/?seller_user=<seller_user_id>`

List products, optional seller filter.

### PATCH `/products/?product_id=<product_id>`

Partial update (fields depend on `ProductSerializer`).

### GET `/products/detail/?product_id=<product_id>`

Returns a reduced payload for form autofill:

```json
{
  "success": true,
  "data": {
    "product_id": 1,
    "product_name": "Wheat",
    "purchase_price": "20.00",
    "sale_price": "25.00",
    "gst": "5.00",
    "mrp": "30.00",
    "barcode": "",
    "unit": "kg"
  }
}
```

---

## 7) Batches (authenticated)

### GET `/products/batches/?product_id=<product_id>&min_quantity=<n>`

Returns available batches for a product (FIFO by expiry date) for cart selection.

#### Response 200 (example)

```json
{
  "success": true,
  "product_id": 1,
  "product_name": "Wheat",
  "count": 1,
  "data": [
    {
      "batch_id": 100,
      "batch_name": "WHEAT-2026-001",
      "supplier_id": 1,
      "supplier_name": "ABC Traders",
      "expiry_date": "2026-12-31",
      "days_until_expiry": 289,
      "available_quantity": 50,
      "selling_price": "25.00",
      "mrp": "30.00"
    }
  ]
}
```

### GET `/batches/stock-out/?product_id=<product_id>`

Batches for Stock Out dropdown (all in-stock, ordered by expiry).

### GET `/batches/near-expiry/`

Near-expiry batches summary/list (see response in endpoint output).

### GET `/batches/`

Query params:

- `product_id` (optional)
- `supplier_id` (optional)
- `batch_id` (optional; fetch single)
- `near_expiry=true|false` (default true)
- `include_expired=true|false` (default false)
- `in_stock_only=true|false` (default false)
- `seller_user` (optional; defaults to authenticated user)

### POST `/batches/`

Create a batch.

#### Request (JSON)

```json
{
  "product": 1,
  "supplier": 1,
  "batch_name": "WHEAT-2026-001",
  "purchase_price": 20,
  "selling_price": 25,
  "mrp": 30,
  "initial_quantity": 100,
  "available_quantity": 100,
  "expiry_date": "2026-12-31",
  "manufacturing_date": "2026-01-01"
}
```

### PATCH `/batches/?batch_id=<batch_id>`

Partial update (cannot change `product` or `supplier`).

### DELETE `/batches/?batch_id=<batch_id>`

---

## 8) Supplier Purchase History (Purchases) (authenticated)

### GET `/purchases/?supplier_id=<supplier_id>`

Fetch purchase history (optionally filtered by supplier).

### POST `/purchases/` (seller)

Create a supplier purchase invoice with multiple items. Supports optional invoice file upload.

#### Request (multipart/form-data)

- `supplier` (required; integer)
- `invoice_number` (required by UI; backend expects string)
- `invoice_date` (required; `YYYY-MM-DD`)
- `items` (required; JSON string array)
- `invoice_file` (optional file)

`items` element structure (typical):

```json
[
  {
    "product": 1,
    "batch_name": "WHEAT-2026-001",
    "purchase_price": 20,
    "selling_price": 25,
    "mrp": 30,
    "quantity": 10,
    "gst": 5,
    "expiry_date": "2026-12-31",
    "manufacturing_date": "2026-01-01"
  }
]
```

If the product does not exist, the API also supports creating it by name:

```json
{
  "product_name": "New Product Name",
  "batch_name": "BATCH-001",
  "purchase_price": 20,
  "selling_price": 25,
  "quantity": 10,
  "gst": 5
}
```

#### Response 201 (example)

```json
{
  "success": true,
  "message": "Purchase created successfully.",
  "data": {
    "product_purchase_id": 123,
    "invoice_number": "INV-001",
    "invoice_date": "2026-03-17",
    "items": [ ]
  }
}
```

---

## 9) Supplier Payments + Outstanding (authenticated)

### POST `/payments/` (seller, multipart/form-data)

Create a supplier payment record. **`payment_proof` file is required**.

#### Request (multipart/form-data)

- `invoice_number` (string)
- `product_purchase` (integer; purchase/invoice id)
- `amount` (number)
- `payment_mode` (string)
- `payment_date` (`YYYY-MM-DD`)
- `note` (optional string)
- `payment_proof` (file: pdf/jpg/jpeg/png) **required**

#### Response 201 (example)

```json
{ "success": true, "message": "Payment record added successfully.", "supplier_payment_id": 10, "data": { } }
```

### GET `/payments/?supplier_id=<supplier_id>`

Returns payment status summary per supplier/purchase.

### GET `/payments/?action=history&supplier_id=<supplier_id>`

Returns payment history records for the supplier.

### GET `/outstanding/?supplier_id=<supplier_id>`

Supplier outstanding summary (seller-owned suppliers only).

### GET `/outstanding/?action=invoices&supplier_id=<supplier_id>`

Invoice-level details with payment status and URLs.

---

## 10) Inventory (authenticated)

### POST `/inventory/stock-in/`

Record a stock-in transaction.

#### Request (JSON)

```json
{
  "product": 1,
  "quantity": 10,
  "batch": 100,
  "batch_name": "optional",
  "expiry_date": "2026-12-31",
  "manufacturing_date": "2026-01-01",
  "category": 1
}
```

### POST `/inventory/stock-out/`

Record a stock-out transaction.

#### Request (JSON)

```json
{
  "product": 1,
  "batch": 100,
  "quantity": 5
}
```

### GET `/inventory/summary/`

Inventory summary (response includes aggregated stock per product).

### GET `/inventory/batch-summary/?product_id=&supplier_id=&seller_user=&near_expiry_days=&low_stock_threshold=`

Batch-wise inventory summary.

### GET `/inventory/transactions/?product_id=&transaction_type=`

List inventory transactions; supports filters in query string.

---

## 11) Customer Sales Flow (authenticated)

### Seller products (for Sell page)

#### GET `/seller/products/` (seller)

Returns products belonging to the authenticated seller.

### Seller customers (for Sell page)

#### GET `/seller/customers/?created_via_bot=true|false`

Returns customers for the authenticated seller (optional filter: only bot-created customers).

#### POST `/seller/customers/` (seller)

Create a customer.

```json
{
  "full_name": "Customer Name",
  "email": "cust@example.com",
  "mobile_number": "9999999999",
  "whatsapp_number": "9999999999",
  "address": ""
}
```

#### PATCH `/seller/customers/?customer_id=<customer_id>`

Partial update.

### Cart

#### GET `/cart/?customer_id=<customer_id>`

Fetch cart items.

#### POST `/cart/`

Add item to cart (batch-aware).

```json
{
  "customer": 1,
  "product": 10,
  "quantity": 2,
  "batch": 100,
  "auto_select_batch": true
}
```

#### PATCH `/cart/`

Update a cart item.

```json
{ "cart_id": 55, "quantity": 3, "batch": 101 }
```

#### DELETE `/cart/`

Remove a cart item.

```json
{ "cart_id": 55 }
```

### Customer purchase (Place Order + History + Delete item)

#### POST `/purchases/customer/`

Create a purchase from the customer’s cart.

> Note: The backend currently **generates an invoice number internally** and ignores `invoice_number` / `invoice_date` fields even if sent by the frontend.

```json
{ "customer_id": 1 }
```

#### GET `/purchases/customer/?customer_id=<customer_id>`

Purchase history for a customer. If `customer_id` is omitted, returns all purchases for seller’s customers.

#### DELETE `/purchases/customer/`

Delete a single purchase line item and restore stock.

Payload (body or query params):

```json
{ "purchase_id": 500, "item_id": 9001 }
```

### Invoice detail

#### GET `/invoice/detail/?purchase_id=<purchase_id>`
#### GET `/invoice/detail/?invoice_number=<invoice_number>`

Returns invoice + items.

---

## 12) Customer Payments + Outstanding (authenticated)

### POST `/customer/payments/` (seller, multipart/form-data)

Create a customer payment record. **`payment_proof` file is required**.

Fields:

- `invoice_number` (string)
- `customer_purchase` (integer; purchase/invoice id)
- `amount` (number)
- `payment_mode` (string)
- `payment_date` (`YYYY-MM-DD`)
- `note` (optional)
- `payment_proof` (file) **required**

### GET `/customer/payments/?customer_id=<customer_id>`

Payment status / invoice list for that customer (see response output).

### GET `/customer/outstanding/?customer_id=<customer_id>`

Outstanding summary for customers (seller-owned customers only).

---

## 13) Bot Builder

### Bots (seller)

#### GET `/bots/`
List bots for authenticated seller.

#### POST `/bots/`
Create bot.

#### PUT `/bots/?bot_id=<bot_id>`
Update bot (partial).

### Publish (seller)

#### POST `/bots/publish/?bot_id=<bot_id>`

### Public bot fetch (public)

#### GET `/bots/public/?bot_id=<bot_id>`

### Widget JS (public)

#### GET `/bots/widget.js`

### Bot entry (public)

#### POST `/bots/entry/`

---

## Quick cURL examples

### Login

```bash
curl -X POST "http://127.0.0.1:8000/api/auth/login/" \
  -H "Content-Type: application/json" \
  -d '{"email":"seller@example.com","password":"password"}'
```

### Authorized request

```bash
curl "http://127.0.0.1:8000/api/suppliers/" \
  -H "Authorization: Bearer <access_token>"
```

