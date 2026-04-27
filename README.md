# DeskFlow — IT Help Desk Ticketing System

A full-stack IT help desk application built with Python Flask, SQLAlchemy, and Bootstrap 5.

## Features

- **Role-based access control** — Admin / Technician / User with distinct permissions
- **Full ticket lifecycle** — Open → In Progress → Resolved → Closed
- **Ticket management** — Create, assign, update priority/status/category, delete
- **Comments & resolution notes** — Threaded activity log per ticket
- **Search & filters** — Filter by status, priority, category; sort by date or priority
- **Dashboard** — Live stats cards + Chart.js doughnut chart by category
- **Admin panel** — User management with role changes, reports & analytics
- **Technician performance reports** — Resolution rate progress bars per technician
- **Responsive UI** — Clean sidebar layout with Bootstrap 5

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3, Flask |
| Database | SQLite + SQLAlchemy ORM |
| Auth | Flask-Login + Werkzeug password hashing |
| Frontend | HTML5, CSS3, JavaScript, Bootstrap 5 |
| Charts | Chart.js |

## Setup

```bash
# 1. Clone and enter project
cd helpdesk

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate        # Mac/Linux
venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run
python app.py
```

Open http://localhost:5000

## Demo Accounts

| Role | Email | Password |
|------|-------|----------|
| Admin | admin@helpdesk.com | admin123 |
| Technician | tech@helpdesk.com | tech123 |
| User | user@helpdesk.com | user123 |

## Project Structure

```
helpdesk/
├── app.py              # Routes, auth, business logic
├── models.py           # SQLAlchemy models (User, Ticket, Comment)
├── requirements.txt
├── README.md
├── static/
│   ├── css/style.css
│   └── js/main.js
└── templates/
    ├── base.html
    ├── dashboard.html
    ├── login.html
    ├── register.html
    ├── error.html
    ├── tickets/
    │   ├── list.html
    │   ├── detail.html
    │   └── create.html
    └── admin/
        ├── users.html
        └── reports.html
```

## Database Schema

- **User** — id, name, email, password (hashed), role, created_at
- **Ticket** — id, title, description, category, priority, status, resolution, created_by (FK), assigned_to (FK), created_at, updated_at, resolved_at
- **Comment** — id, body, is_resolution, ticket_id (FK), user_id (FK), created_at
