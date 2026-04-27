from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timedelta

db = SQLAlchemy()

SLA_HOURS = {'Critical': 4, 'High': 24, 'Medium': 72, 'Low': 168}

class User(UserMixin, db.Model):
    id             = db.Column(db.Integer, primary_key=True)
    name           = db.Column(db.String(100), nullable=False)
    email          = db.Column(db.String(150), unique=True, nullable=False)
    password       = db.Column(db.String(200), nullable=False)
    role           = db.Column(db.String(20), default='user')
    totp_secret    = db.Column(db.String(32))
    two_fa_enabled = db.Column(db.Boolean, default=False)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    tickets_created = db.relationship('Ticket', foreign_keys='Ticket.created_by', backref='creator', lazy=True)
    tickets_assigned= db.relationship('Ticket', foreign_keys='Ticket.assigned_to', backref='assignee', lazy=True)
    comments        = db.relationship('Comment', backref='author', lazy=True)
    audit_logs      = db.relationship('AuditLog', backref='user', lazy=True)
    kb_articles     = db.relationship('KBArticle', backref='author', lazy=True)
    assets_owned    = db.relationship('Asset', backref='owner', lazy=True)

class Ticket(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    title       = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category    = db.Column(db.String(50), nullable=False)
    priority    = db.Column(db.String(20), nullable=False)
    status      = db.Column(db.String(20), default='Open')
    resolution  = db.Column(db.Text)
    created_by  = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    assigned_to = db.Column(db.Integer, db.ForeignKey('user.id'))
    sla_due_at  = db.Column(db.DateTime)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    comments    = db.relationship('Comment', backref='ticket', lazy=True, cascade='all, delete-orphan')
    attachments = db.relationship('Attachment', backref='ticket', lazy=True, cascade='all, delete-orphan')

    def set_sla(self):
        hours = SLA_HOURS.get(self.priority, 72)
        self.sla_due_at = self.created_at + timedelta(hours=hours)

    @property
    def is_overdue(self):
        if self.status in ('Resolved','Closed'): return False
        return self.sla_due_at and datetime.utcnow() > self.sla_due_at

    @property
    def sla_remaining_hours(self):
        if not self.sla_due_at: return None
        delta = self.sla_due_at - datetime.utcnow()
        return round(delta.total_seconds() / 3600, 1)

    @property
    def priority_order(self):
        return {'Critical':0,'High':1,'Medium':2,'Low':3}.get(self.priority, 4)

class Comment(db.Model):
    id           = db.Column(db.Integer, primary_key=True)
    body         = db.Column(db.Text, nullable=False)
    is_resolution= db.Column(db.Boolean, default=False)
    ticket_id    = db.Column(db.Integer, db.ForeignKey('ticket.id'), nullable=False)
    user_id      = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

class Attachment(db.Model):
    id            = db.Column(db.Integer, primary_key=True)
    filename      = db.Column(db.String(200), nullable=False)
    original_name = db.Column(db.String(200), nullable=False)
    file_size     = db.Column(db.Integer)
    mime_type     = db.Column(db.String(100))
    ticket_id     = db.Column(db.Integer, db.ForeignKey('ticket.id'), nullable=False)
    user_id       = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    uploader      = db.relationship('User', backref='attachments')

class AuditLog(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('user.id'))
    action      = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50))
    entity_id   = db.Column(db.Integer)
    details     = db.Column(db.Text)
    ip_address  = db.Column(db.String(45))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

class KBArticle(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    title       = db.Column(db.String(200), nullable=False)
    body        = db.Column(db.Text, nullable=False)
    category    = db.Column(db.String(50), nullable=False)
    helpful_yes = db.Column(db.Integer, default=0)
    helpful_no  = db.Column(db.Integer, default=0)
    views       = db.Column(db.Integer, default=0)
    author_id   = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Asset(db.Model):
    id            = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(100), nullable=False)
    asset_tag     = db.Column(db.String(50), unique=True, nullable=False)
    category      = db.Column(db.String(50), nullable=False)
    status        = db.Column(db.String(30), default='Available')
    serial_number = db.Column(db.String(100))
    purchase_date = db.Column(db.Date)
    notes         = db.Column(db.Text)
    assigned_to   = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at    = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
