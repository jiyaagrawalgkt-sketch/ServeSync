# Smart Canteen Management System — LNCT Bhopal

A complete, full-stack web application built with **Django**, **Django REST Framework**, **PostgreSQL**, **Bootstrap 5**, and **Chart.js** to digitize the college canteen ordering workflow at **LNCT Bhopal**.

---

## Key Features

### Student Panel
- Secure registration & login with LNCT student details (enrollment number, department)
- Profile management & password updates
- Searchable food menu with category and availability filters
- Food item details with prep time, veg/non-veg indicator, and live stock count
- Server-validated shopping cart with quantity controls & automatic total calculation
- Checkout with real-time **Pickup Slot** capacity validation and duplicate-order prevention (`idempotency_key`)
- Instant unique digital token generation (`LNCT-XXXX`)
- Live auto-refreshing order tracking timeline (`Placed → Accepted → Preparing → Ready → Completed`)
- Complete order history & pre-acceptance cancellation support

### Kitchen Staff Panel
- Dedicated kitchen operations dashboard highlighting **New / Placed** orders
- Search orders by digital token or student name, filter by status
- Strict state-machine status progression (`Accept → Preparing → Ready → Completed`)
- Auto-polling live queue notifications
- Stock quantity & item availability management (automatically syncs with menu availability)
- Completed & cancelled order history

### Admin Panel
- Executive KPI dashboard connected to real PostgreSQL/ORM aggregations
- Interactive **Chart.js** analytics (Daily Orders & Revenue, Weekly Trends, Status Breakdown, Pickup Slot Utilization)
- Full Menu Item CRUD with image uploads and historical price preservation (`price_at_purchase`)
- Category CRUD, Inventory control, Student management, Kitchen Staff & Admin account provisioning
- Pickup Slot scheduling, capacity control, and daily booking reset
- Downloadable CSV reports (All Orders CSV & Item Sales Summary CSV)

---

## Technology Stack

- **Backend**: Python 3.12, Django 5.2, Django REST Framework, Django ORM
- **Database**: PostgreSQL (`django.db.backends.postgresql` via `psycopg2-binary`)
- **Frontend**: HTML5, CSS3, JavaScript, Bootstrap 5.3, Font Awesome 6.5, Chart.js 4.4

---

## Project Structure

```
minor/
├── manage.py
├── requirements.txt
├── .env.example
├── config/
│   ├── settings.py          # PostgreSQL configuration & app settings
│   ├── test_settings.py     # Isolated in-memory settings for offline unit tests
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── accounts/                # Custom User model, RBAC permissions, auth views & APIs
├── menu/                    # Category & MenuItem models, views & REST APIs
├── inventory/               # Inventory model, signals & stock management
├── orders/                  # PickupSlot, Order, OrderItem, OrderStatusHistory, transactional services
├── dashboard/               # Role dashboards, admin management & seed_demo_data command
├── analytics/               # ORM aggregations, Chart.js endpoints & CSV report exports
├── templates/               # Public, Student, Kitchen Staff, and Admin templates
├── static/                  # Custom CSS & interactive JS
└── media/food/              # Uploaded & seeded dish images
```

---

## PostgreSQL Setup & Installation

### 1. Install and Configure PostgreSQL
Ensure PostgreSQL (v14+) is installed and running locally on port `5432`.

Create the database and user in `psql` or **pgAdmin**:
```sql
CREATE DATABASE smart_canteen;
-- Optional: if using a dedicated user instead of 'postgres':
CREATE USER canteen_user WITH PASSWORD 'your_strong_password';
GRANT ALL PRIVILEGES ON DATABASE smart_canteen TO canteen_user;
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and update your PostgreSQL credentials:
```env
SECRET_KEY=your-secret-key
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost

DB_NAME=smart_canteen
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432
```

### 3. Install Python Dependencies
```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
```

### 4. Run Database Migrations & Seed Demo Data
```bash
python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo_data
```

### 5. Start the Application
```bash
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

---

## Demo Credentials (Created by `seed_demo_data`)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Student** | `aarav.student@lnct.ac.in` | `Student@123` |
| **Kitchen Staff** | `kitchen@lnct.ac.in` | `Kitchen@123` |
| **Admin** | `admin@lnct.ac.in` | `Admin@123` |

---

## REST API Endpoints

- `GET/PATCH /api/auth/me/` — Current authenticated user profile
- `GET /api/menu/categories/` — Food categories
- `GET /api/menu/items/?search=&category=&available=` — Searchable food menu
- `GET/POST/PATCH/DELETE /api/orders/cart/` — Server-validated session cart
- `GET /api/orders/pickup-slots/` — Active pickup slots & remaining capacity
- `GET/POST /api/orders/` — List orders (role-scoped) / Place order atomically
- `GET /api/orders/<id>/` — Order detail (students restricted to own orders)
- `POST/PATCH /api/orders/<id>/status/` — Transition order status
- `GET /api/orders/kitchen-queue/` — Live kitchen order queue
- `GET/PATCH /api/inventory/` & `/api/inventory/<id>/` — Stock management
- `GET /api/analytics/summary/` — Chart.js analytics JSON payload

---

## Running Automated Tests

If PostgreSQL is running locally:
```bash
python manage.py test
```

If running in an offline environment without a local PostgreSQL instance:
```bash
python manage.py test --settings=config.test_settings
```
