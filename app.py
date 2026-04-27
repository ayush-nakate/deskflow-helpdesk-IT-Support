import os, io, uuid
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, request, flash, abort, jsonify, send_file, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_mail import Mail
from flask_socketio import SocketIO, emit, join_room
from flasgger import Swagger
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import pyotp, qrcode

load_dotenv()

from models import db, User, Ticket, Comment, Attachment, AuditLog, KBArticle, Asset

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'deskflow-dev-secret-2026')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///helpdesk.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

# Mail config
app.config['MAIL_SERVER']  = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT']    = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME']= os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD']= os.environ.get('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@deskflow.com')

db.init_app(app)
mail = Mail(app)
socketio = SocketIO(app, cors_allowed_origins='*')

swagger = Swagger(app, template={
    'info': {'title': 'DeskFlow IT Helpdesk API', 'description': 'REST API for DeskFlow helpdesk', 'version': '1.0.0'},
    'securityDefinitions': {}
})

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

ALLOWED_EXTENSIONS = {'png','jpg','jpeg','gif','pdf','txt','log','zip','docx','xlsx'}
CATEGORIES   = ['Hardware','Software','Network','Access & Permissions','Email','Other']
PRIORITIES   = ['Low','Medium','High','Critical']
STATUSES     = ['Open','In Progress','Resolved','Closed']
KB_CATEGORIES= ['Password & Access','Hardware','Software','Network','Email','General']
ASSET_CATS   = ['Laptop','Desktop','Monitor','Printer','Mobile','Server','Peripheral','Other']
ASSET_STATES = ['Available','In Use','Maintenance','Retired']

PRIORITY_COLOR= {'Low':'success','Medium':'warning','High':'danger','Critical':'dark'}
STATUS_COLOR  = {'Open':'primary','In Progress':'warning','Resolved':'success','Closed':'secondary'}

app.jinja_env.globals.update(
    CATEGORIES=CATEGORIES, PRIORITIES=PRIORITIES, STATUSES=STATUSES,
    KB_CATEGORIES=KB_CATEGORIES, ASSET_CATS=ASSET_CATS, ASSET_STATES=ASSET_STATES,
    PRIORITY_COLOR=PRIORITY_COLOR, STATUS_COLOR=STATUS_COLOR,
    datetime=datetime
)

@login_manager.user_loader
def load_user(uid): return User.query.get(int(uid))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

def require_role(*roles):
    def decorator(f):
        from functools import wraps
        @wraps(f)
        def wrapper(*args, **kwargs):
            if current_user.role not in roles: abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator

def log(action, entity_type=None, entity_id=None, details=None):
    try:
        entry = AuditLog(
            user_id=current_user.id if current_user.is_authenticated else None,
            action=action, entity_type=entity_type, entity_id=entity_id,
            details=details, ip_address=request.remote_addr
        )
        db.session.add(entry)
        db.session.commit()
    except: pass

def send_notification(event, data, room=None):
    try:
        if room: socketio.emit(event, data, room=room)
        else: socketio.emit(event, data)
    except: pass

# ── Auth ───────────────────────────────────────────────────────────────────
@app.route('/')
def index(): return redirect(url_for('dashboard') if current_user.is_authenticated else url_for('login'))

@app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated: return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        pw    = request.form.get('password','')
        user  = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, pw):
            if user.two_fa_enabled:
                from flask import session
                session['pre_2fa_user'] = user.id
                return redirect(url_for('verify_2fa'))
            login_user(user, remember=True)
            log('LOGIN', 'User', user.id)
            return redirect(url_for('dashboard'))
        flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if current_user.is_authenticated: return redirect(url_for('dashboard'))
    if request.method == 'POST':
        name  = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        pw    = request.form.get('password','')
        role  = request.form.get('role','user')
        if role not in ('user','technician','admin'): role = 'user'
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
        else:
            u = User(name=name, email=email, password=generate_password_hash(pw), role=role)
            db.session.add(u); db.session.commit()
            log('REGISTER', 'User', u.id)
            flash('Account created! Please log in.', 'success')
            return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    log('LOGOUT'); logout_user()
    return redirect(url_for('login'))

# ── 2FA ────────────────────────────────────────────────────────────────────
@app.route('/2fa/setup')
@login_required
def setup_2fa():
    if not current_user.totp_secret:
        current_user.totp_secret = pyotp.random_base32()
        db.session.commit()
    totp = pyotp.TOTP(current_user.totp_secret)
    uri  = totp.provisioning_uri(name=current_user.email, issuer_name='DeskFlow')
    img  = qrcode.make(uri)
    buf  = io.BytesIO(); img.save(buf, 'PNG'); buf.seek(0)
    import base64
    qr_b64 = base64.b64encode(buf.getvalue()).decode()
    return render_template('setup_2fa.html', qr_b64=qr_b64, secret=current_user.totp_secret)

@app.route('/2fa/enable', methods=['POST'])
@login_required
def enable_2fa():
    code = request.form.get('code','')
    totp = pyotp.TOTP(current_user.totp_secret)
    if totp.verify(code):
        current_user.two_fa_enabled = True
        db.session.commit()
        log('2FA_ENABLED', 'User', current_user.id)
        flash('Two-factor authentication enabled!', 'success')
    else:
        flash('Invalid code. Try again.', 'danger')
    return redirect(url_for('setup_2fa'))

@app.route('/2fa/disable', methods=['POST'])
@login_required
def disable_2fa():
    current_user.two_fa_enabled = False
    current_user.totp_secret = None
    db.session.commit()
    log('2FA_DISABLED', 'User', current_user.id)
    flash('2FA disabled.', 'warning')
    return redirect(url_for('dashboard'))

@app.route('/2fa/verify', methods=['GET','POST'])
def verify_2fa():
    from flask import session
    uid = session.get('pre_2fa_user')
    if not uid: return redirect(url_for('login'))
    user = User.query.get(uid)
    if request.method == 'POST':
        code = request.form.get('code','')
        totp = pyotp.TOTP(user.totp_secret)
        if totp.verify(code):
            session.pop('pre_2fa_user', None)
            login_user(user, remember=True)
            log('LOGIN_2FA', 'User', user.id)
            return redirect(url_for('dashboard'))
        flash('Invalid code.', 'danger')
    return render_template('verify_2fa.html')

# ── Dashboard ──────────────────────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'user':
        base = Ticket.query.filter_by(created_by=current_user.id)
    elif current_user.role == 'technician':
        base = Ticket.query
    else:
        base = Ticket.query

    total      = base.count()
    open_t     = base.filter_by(status='Open').count()
    inprog_t   = base.filter(Ticket.status=='In Progress').count()
    resolved_t = base.filter(Ticket.status=='Resolved').count()
    critical_t = base.filter_by(priority='Critical', status='Open').count()
    overdue    = [t for t in base.filter(Ticket.status.notin_(['Resolved','Closed'])).all() if t.is_overdue]
    recent     = base.order_by(Ticket.created_at.desc()).limit(8).all()
    cat_data   = {c: Ticket.query.filter_by(category=c).count() for c in CATEGORIES}
    return render_template('dashboard.html',
        total=total, open_t=open_t, inprog_t=inprog_t,
        resolved_t=resolved_t, critical_t=critical_t,
        overdue=overdue, recent=recent, cat_data=cat_data)

# ── Tickets ────────────────────────────────────────────────────────────────
@app.route('/tickets')
@login_required
def tickets():
    q=request.args.get('q','').strip(); status=request.args.get('status','')
    prio=request.args.get('priority',''); cat=request.args.get('category','')
    sort=request.args.get('sort','newest'); overdue_only=request.args.get('overdue','')

    base = Ticket.query if current_user.role in ('admin','technician') else Ticket.query.filter_by(created_by=current_user.id)
    if q: base = base.filter(Ticket.title.ilike(f'%{q}%') | Ticket.description.ilike(f'%{q}%'))
    if status: base = base.filter_by(status=status)
    if prio:   base = base.filter_by(priority=prio)
    if cat:    base = base.filter_by(category=cat)
    if sort=='oldest': base = base.order_by(Ticket.created_at.asc())
    else:              base = base.order_by(Ticket.created_at.desc())
    all_tickets = base.all()
    if sort=='priority': all_tickets = sorted(all_tickets, key=lambda t: t.priority_order)
    if overdue_only: all_tickets = [t for t in all_tickets if t.is_overdue]
    return render_template('tickets/list.html', tickets=all_tickets,
        q=q, status=status, priority=prio, category=cat, sort=sort, overdue_only=overdue_only)

@app.route('/tickets/new', methods=['GET','POST'])
@login_required
def new_ticket():
    if request.method == 'POST':
        t = Ticket(
            title=request.form['title'].strip(),
            description=request.form['description'].strip(),
            category=request.form['category'], priority=request.form['priority'],
            created_by=current_user.id, status='Open'
        )
        db.session.add(t); db.session.flush()
        t.set_sla(); db.session.commit()
        # File attachments
        files = request.files.getlist('attachments')
        for f in files:
            if f and f.filename and allowed_file(f.filename):
                fname = str(uuid.uuid4()) + '_' + secure_filename(f.filename)
                f.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
                att = Attachment(filename=fname, original_name=f.filename,
                    file_size=os.path.getsize(os.path.join(app.config['UPLOAD_FOLDER'], fname)),
                    mime_type=f.content_type, ticket_id=t.id, user_id=current_user.id)
                db.session.add(att)
        db.session.commit()
        log('CREATE_TICKET', 'Ticket', t.id, f"Priority={t.priority}")
        send_notification('new_ticket', {'id': t.id, 'title': t.title, 'priority': t.priority})
        flash(f'Ticket #{t.id} submitted.', 'success')
        return redirect(url_for('ticket_detail', ticket_id=t.id))
    return render_template('tickets/create.html')

@app.route('/tickets/<int:ticket_id>')
@login_required
def ticket_detail(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)
    if current_user.role == 'user' and t.created_by != current_user.id: abort(403)
    technicians = User.query.filter_by(role='technician').all()
    kb_articles = KBArticle.query.filter_by(category=t.category).limit(3).all()
    return render_template('tickets/detail.html', ticket=t, technicians=technicians, kb_articles=kb_articles)

@app.route('/tickets/<int:ticket_id>/update', methods=['POST'])
@login_required
@require_role('admin','technician')
def update_ticket(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)
    old_status = t.status; old_assigned = t.assigned_to
    t.status   = request.form.get('status', t.status)
    t.priority = request.form.get('priority', t.priority)
    t.category = request.form.get('category', t.category)
    assigned   = request.form.get('assigned_to')
    t.assigned_to = int(assigned) if assigned else None
    t.updated_at  = datetime.utcnow()
    if t.status in ('Resolved','Closed') and not t.resolved_at:
        t.resolved_at = datetime.utcnow()
    db.session.commit()
    log('UPDATE_TICKET', 'Ticket', t.id, f"status={t.status}, priority={t.priority}")
    send_notification('ticket_updated', {'id': t.id, 'status': t.status}, room=f'ticket_{t.id}')
    # Email notifications
    try:
        from utils.email_utils import notify_ticket_updated, notify_ticket_assigned, notify_ticket_resolved
        if t.status != old_status: notify_ticket_updated(t)
        if t.assigned_to and t.assigned_to != old_assigned:
            notify_ticket_assigned(t, User.query.get(t.assigned_to))
        if t.status == 'Resolved': notify_ticket_resolved(t)
    except: pass
    flash('Ticket updated.', 'success')
    return redirect(url_for('ticket_detail', ticket_id=ticket_id))

@app.route('/tickets/<int:ticket_id>/comment', methods=['POST'])
@login_required
def add_comment(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)
    if current_user.role == 'user' and t.created_by != current_user.id: abort(403)
    body   = request.form.get('body','').strip()
    is_res = request.form.get('is_resolution') == '1'
    if body:
        c = Comment(body=body, ticket_id=ticket_id, user_id=current_user.id, is_resolution=is_res)
        db.session.add(c)
        if is_res:
            t.resolution = body; t.status = 'Resolved'; t.resolved_at = datetime.utcnow()
        db.session.commit()
        log('ADD_COMMENT', 'Ticket', ticket_id)
        send_notification('new_comment', {
            'ticket_id': ticket_id, 'author': current_user.name,
            'body': body[:80], 'is_resolution': is_res
        }, room=f'ticket_{ticket_id}')
        # File attachment with comment
        files = request.files.getlist('attachments')
        for f in files:
            if f and f.filename and allowed_file(f.filename):
                fname = str(uuid.uuid4()) + '_' + secure_filename(f.filename)
                f.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
                att = Attachment(filename=fname, original_name=f.filename,
                    file_size=os.path.getsize(os.path.join(app.config['UPLOAD_FOLDER'], fname)),
                    mime_type=f.content_type, ticket_id=t.id, user_id=current_user.id)
                db.session.add(att)
        db.session.commit()
        flash('Comment added.', 'success')
    return redirect(url_for('ticket_detail', ticket_id=ticket_id))

@app.route('/tickets/<int:ticket_id>/close', methods=['POST'])
@login_required
@require_role('admin','technician')
def close_ticket(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)
    t.status = 'Closed'; t.updated_at = datetime.utcnow()
    if not t.resolved_at: t.resolved_at = datetime.utcnow()
    db.session.commit()
    log('CLOSE_TICKET', 'Ticket', ticket_id)
    flash(f'Ticket #{t.id} closed.', 'success')
    return redirect(url_for('tickets'))

@app.route('/tickets/<int:ticket_id>/delete', methods=['POST'])
@login_required
@require_role('admin')
def delete_ticket(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)
    db.session.delete(t); db.session.commit()
    log('DELETE_TICKET', 'Ticket', ticket_id)
    flash(f'Ticket #{ticket_id} deleted.', 'warning')
    return redirect(url_for('tickets'))

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ── Export ─────────────────────────────────────────────────────────────────
@app.route('/tickets/export/csv')
@login_required
@require_role('admin','technician')
def export_csv():
    from utils.export import tickets_to_csv
    tickets = Ticket.query.order_by(Ticket.created_at.desc()).all()
    csv_data = tickets_to_csv(tickets)
    log('EXPORT_CSV', 'Ticket')
    return send_file(io.BytesIO(csv_data.encode()), mimetype='text/csv',
        as_attachment=True, download_name=f'tickets_{datetime.utcnow().strftime("%Y%m%d")}.csv')

@app.route('/tickets/export/pdf')
@login_required
@require_role('admin','technician')
def export_pdf():
    from utils.export import tickets_to_pdf
    tickets = Ticket.query.order_by(Ticket.created_at.desc()).all()
    pdf_buf = tickets_to_pdf(tickets, "All Tickets Report")
    log('EXPORT_PDF', 'Ticket')
    return send_file(pdf_buf, mimetype='application/pdf',
        as_attachment=True, download_name=f'tickets_{datetime.utcnow().strftime("%Y%m%d")}.pdf')

# ── Knowledge Base ─────────────────────────────────────────────────────────
@app.route('/kb')
@login_required
def kb_list():
    q   = request.args.get('q','').strip()
    cat = request.args.get('category','')
    base= KBArticle.query
    if q:   base = base.filter(KBArticle.title.ilike(f'%{q}%') | KBArticle.body.ilike(f'%{q}%'))
    if cat: base = base.filter_by(category=cat)
    articles = base.order_by(KBArticle.views.desc()).all()
    return render_template('kb/list.html', articles=articles, q=q, category=cat)

@app.route('/kb/<int:article_id>')
@login_required
def kb_detail(article_id):
    a = KBArticle.query.get_or_404(article_id)
    a.views += 1; db.session.commit()
    return render_template('kb/detail.html', article=a)

@app.route('/kb/new', methods=['GET','POST'])
@login_required
@require_role('admin','technician')
def kb_new():
    if request.method == 'POST':
        a = KBArticle(
            title=request.form['title'].strip(),
            body=request.form['body'].strip(),
            category=request.form['category'],
            author_id=current_user.id
        )
        db.session.add(a); db.session.commit()
        log('CREATE_KB', 'KBArticle', a.id)
        flash('Article published.', 'success')
        return redirect(url_for('kb_detail', article_id=a.id))
    return render_template('kb/create.html')

@app.route('/kb/<int:article_id>/helpful', methods=['POST'])
@login_required
def kb_helpful(article_id):
    a = KBArticle.query.get_or_404(article_id)
    if request.form.get('vote') == 'yes': a.helpful_yes += 1
    else: a.helpful_no += 1
    db.session.commit()
    flash('Thanks for your feedback!', 'success')
    return redirect(url_for('kb_detail', article_id=article_id))

@app.route('/kb/<int:article_id>/delete', methods=['POST'])
@login_required
@require_role('admin')
def kb_delete(article_id):
    a = KBArticle.query.get_or_404(article_id)
    db.session.delete(a); db.session.commit()
    flash('Article deleted.', 'warning')
    return redirect(url_for('kb_list'))

# ── Assets ─────────────────────────────────────────────────────────────────
@app.route('/assets')
@login_required
@require_role('admin','technician')
def assets():
    cat    = request.args.get('category','')
    status = request.args.get('status','')
    base   = Asset.query
    if cat:    base = base.filter_by(category=cat)
    if status: base = base.filter_by(status=status)
    all_assets = base.order_by(Asset.created_at.desc()).all()
    return render_template('assets/list.html', assets=all_assets, category=cat, status=status)

@app.route('/assets/new', methods=['GET','POST'])
@login_required
@require_role('admin','technician')
def new_asset():
    if request.method == 'POST':
        pd = request.form.get('purchase_date')
        a = Asset(
            name=request.form['name'].strip(),
            asset_tag=request.form['asset_tag'].strip(),
            category=request.form['category'],
            status=request.form['status'],
            serial_number=request.form.get('serial_number','').strip(),
            notes=request.form.get('notes','').strip(),
            purchase_date=datetime.strptime(pd, '%Y-%m-%d').date() if pd else None,
        )
        assigned = request.form.get('assigned_to')
        a.assigned_to = int(assigned) if assigned else None
        if a.assigned_to: a.status = 'In Use'
        db.session.add(a); db.session.commit()
        log('CREATE_ASSET', 'Asset', a.id)
        flash(f'Asset {a.asset_tag} added.', 'success')
        return redirect(url_for('assets'))
    users = User.query.order_by(User.name).all()
    return render_template('assets/create.html', users=users)

@app.route('/assets/<int:asset_id>', methods=['GET','POST'])
@login_required
@require_role('admin','technician')
def asset_detail(asset_id):
    a = Asset.query.get_or_404(asset_id)
    if request.method == 'POST':
        a.status = request.form.get('status', a.status)
        a.notes  = request.form.get('notes', a.notes)
        assigned = request.form.get('assigned_to')
        a.assigned_to = int(assigned) if assigned else None
        if a.assigned_to: a.status = 'In Use'
        elif a.status == 'In Use': a.status = 'Available'
        a.updated_at = datetime.utcnow()
        db.session.commit()
        log('UPDATE_ASSET', 'Asset', asset_id)
        flash('Asset updated.', 'success')
        return redirect(url_for('asset_detail', asset_id=asset_id))
    users = User.query.order_by(User.name).all()
    return render_template('assets/detail.html', asset=a, users=users)

@app.route('/assets/<int:asset_id>/delete', methods=['POST'])
@login_required
@require_role('admin')
def delete_asset(asset_id):
    a = Asset.query.get_or_404(asset_id)
    db.session.delete(a); db.session.commit()
    flash('Asset deleted.', 'warning')
    return redirect(url_for('assets'))

# ── Admin ──────────────────────────────────────────────────────────────────
@app.route('/admin/users')
@login_required
@require_role('admin')
def admin_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=users)

@app.route('/admin/users/<int:uid>/role', methods=['POST'])
@login_required
@require_role('admin')
def change_role(uid):
    u = User.query.get_or_404(uid)
    new_role = request.form.get('role')
    if new_role in ('user','technician','admin') and u.id != current_user.id:
        u.role = new_role; db.session.commit()
        log('CHANGE_ROLE', 'User', uid, f"role={new_role}")
        flash(f"{u.name}'s role updated to {new_role}.", 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/reports')
@login_required
@require_role('admin')
def admin_reports():
    total      = Ticket.query.count()
    open_count = Ticket.query.filter_by(status='Open').count()
    resolved   = Ticket.query.filter_by(status='Resolved').count()
    closed     = Ticket.query.filter_by(status='Closed').count()
    critical   = Ticket.query.filter_by(priority='Critical').count()
    overdue    = sum(1 for t in Ticket.query.filter(Ticket.status.notin_(['Resolved','Closed'])).all() if t.is_overdue)
    by_cat     = {c: Ticket.query.filter_by(category=c).count() for c in CATEGORIES}
    by_pri     = {p: Ticket.query.filter_by(priority=p).count() for p in PRIORITIES}
    by_tech    = []
    for tech in User.query.filter_by(role='technician').all():
        by_tech.append({'name': tech.name,
            'assigned': Ticket.query.filter_by(assigned_to=tech.id).count(),
            'resolved': Ticket.query.filter_by(assigned_to=tech.id, status='Resolved').count()})
    return render_template('admin/reports.html', total=total, open_count=open_count,
        resolved=resolved, closed=closed, critical=critical, overdue=overdue,
        by_cat=by_cat, by_pri=by_pri, by_tech=by_tech)

@app.route('/admin/audit')
@login_required
@require_role('admin')
def admin_audit():
    page = request.args.get('page', 1, type=int)
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all()
    return render_template('admin/audit.html', logs=logs)

# ── REST API ───────────────────────────────────────────────────────────────
@app.route('/api/tickets', methods=['GET'])
@login_required
def api_tickets():
    """
    Get all tickets
    ---
    tags: [Tickets]
    parameters:
      - name: status
        in: query
        type: string
      - name: priority
        in: query
        type: string
    responses:
      200:
        description: List of tickets
    """
    status = request.args.get('status')
    priority = request.args.get('priority')
    base = Ticket.query
    if status:   base = base.filter_by(status=status)
    if priority: base = base.filter_by(priority=priority)
    tickets = base.order_by(Ticket.created_at.desc()).all()
    return jsonify([{
        'id': t.id, 'title': t.title, 'category': t.category,
        'priority': t.priority, 'status': t.status,
        'created_by': t.creator.name, 'assigned_to': t.assignee.name if t.assignee else None,
        'is_overdue': t.is_overdue, 'sla_remaining_hours': t.sla_remaining_hours,
        'created_at': t.created_at.isoformat(), 'resolved_at': t.resolved_at.isoformat() if t.resolved_at else None
    } for t in tickets])

@app.route('/api/tickets/<int:ticket_id>', methods=['GET'])
@login_required
def api_ticket_detail(ticket_id):
    """
    Get ticket by ID
    ---
    tags: [Tickets]
    parameters:
      - name: ticket_id
        in: path
        type: integer
        required: true
    responses:
      200:
        description: Ticket detail
      404:
        description: Not found
    """
    t = Ticket.query.get_or_404(ticket_id)
    return jsonify({
        'id': t.id, 'title': t.title, 'description': t.description,
        'category': t.category, 'priority': t.priority, 'status': t.status,
        'resolution': t.resolution, 'created_by': t.creator.name,
        'assigned_to': t.assignee.name if t.assignee else None,
        'sla_due_at': t.sla_due_at.isoformat() if t.sla_due_at else None,
        'is_overdue': t.is_overdue, 'sla_remaining_hours': t.sla_remaining_hours,
        'created_at': t.created_at.isoformat(),
        'comments': [{'author': c.author.name, 'body': c.body, 'created_at': c.created_at.isoformat()} for c in t.comments]
    })

@app.route('/api/tickets', methods=['POST'])
@login_required
def api_create_ticket():
    """
    Create a new ticket
    ---
    tags: [Tickets]
    parameters:
      - in: body
        name: body
        schema:
          properties:
            title: {type: string}
            description: {type: string}
            category: {type: string}
            priority: {type: string}
    responses:
      201:
        description: Ticket created
    """
    data = request.get_json()
    t = Ticket(title=data['title'], description=data['description'],
               category=data['category'], priority=data['priority'],
               created_by=current_user.id, status='Open')
    db.session.add(t); db.session.flush()
    t.set_sla(); db.session.commit()
    return jsonify({'id': t.id, 'message': 'Ticket created', 'sla_due_at': t.sla_due_at.isoformat()}), 201

@app.route('/api/tickets/<int:ticket_id>', methods=['PATCH'])
@login_required
def api_update_ticket(ticket_id):
    """
    Update ticket status or priority
    ---
    tags: [Tickets]
    parameters:
      - name: ticket_id
        in: path
        type: integer
        required: true
      - in: body
        name: body
        schema:
          properties:
            status: {type: string}
            priority: {type: string}
    responses:
      200:
        description: Updated
    """
    t = Ticket.query.get_or_404(ticket_id)
    data = request.get_json()
    if 'status' in data:   t.status = data['status']
    if 'priority' in data: t.priority = data['priority']
    t.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': 'Updated', 'status': t.status})

@app.route('/api/stats', methods=['GET'])
@login_required
def api_stats():
    """
    Get system statistics
    ---
    tags: [Stats]
    responses:
      200:
        description: Stats object
    """
    return jsonify({
        'total_tickets': Ticket.query.count(),
        'open': Ticket.query.filter_by(status='Open').count(),
        'in_progress': Ticket.query.filter(Ticket.status=='In Progress').count(),
        'resolved': Ticket.query.filter_by(status='Resolved').count(),
        'critical_open': Ticket.query.filter_by(priority='Critical', status='Open').count(),
        'total_users': User.query.count(),
        'total_assets': Asset.query.count(),
        'total_kb_articles': KBArticle.query.count(),
    })

@app.route('/api/assets', methods=['GET'])
@login_required
def api_assets():
    """
    Get all assets
    ---
    tags: [Assets]
    responses:
      200:
        description: List of assets
    """
    assets = Asset.query.all()
    return jsonify([{
        'id': a.id, 'name': a.name, 'asset_tag': a.asset_tag,
        'category': a.category, 'status': a.status,
        'assigned_to': a.owner.name if a.owner else None,
        'serial_number': a.serial_number
    } for a in assets])

# ── SocketIO ───────────────────────────────────────────────────────────────
@socketio.on('join')
def on_join(data):
    room = data.get('room')
    if room: join_room(room)

@socketio.on('connect')
def on_connect():
    emit('connected', {'status': 'ok'})

# ── Errors ─────────────────────────────────────────────────────────────────
@app.errorhandler(403)
def forbidden(e): return render_template('error.html', code=403, msg="Access denied."), 403
@app.errorhandler(404)
def not_found(e): return render_template('error.html', code=404, msg="Page not found."), 404

# ── Seed ───────────────────────────────────────────────────────────────────
def seed():
    if User.query.count(): return
    from datetime import date
    admin = User(name='Admin User',   email='admin@helpdesk.com', password=generate_password_hash('admin123'), role='admin')
    tech  = User(name='Jane Tech',    email='tech@helpdesk.com',  password=generate_password_hash('tech123'),  role='technician')
    user  = User(name='John Employee',email='user@helpdesk.com',  password=generate_password_hash('user123'),  role='user')
    db.session.add_all([admin, tech, user]); db.session.flush()

    tickets = [
        Ticket(title="Laptop won't connect to WiFi", description='My laptop stopped connecting after the Windows update.', category='Network', priority='High', status='Open', created_by=user.id, assigned_to=tech.id),
        Ticket(title='Outlook keeps crashing', description='Crashes every time I open an attachment.', category='Email', priority='Critical', status='In Progress', created_by=user.id, assigned_to=tech.id),
        Ticket(title='Need access to shared drive', description='Need Marketing shared drive access.', category='Access & Permissions', priority='Medium', status='Open', created_by=user.id),
        Ticket(title='3rd floor printer offline', description='HP printer showing offline.', category='Hardware', priority='High', status='Resolved', created_by=user.id, assigned_to=tech.id, resolution='Replaced USB cable.'),
        Ticket(title='Adobe Acrobat install request', description='Requesting Adobe for contract work.', category='Software', priority='Low', status='Closed', created_by=user.id),
    ]
    db.session.add_all(tickets); db.session.flush()
    for t in tickets: t.set_sla()

    assets = [
        Asset(name='Dell Latitude 5520', asset_tag='LAP-001', category='Laptop', status='In Use', serial_number='SN123456', assigned_to=user.id),
        Asset(name='HP LaserJet Pro', asset_tag='PRT-001', category='Printer', status='Maintenance', serial_number='SN789012'),
        Asset(name='Dell OptiPlex 7090', asset_tag='DES-001', category='Desktop', status='Available', serial_number='SN345678'),
        Asset(name='Samsung 27" Monitor', asset_tag='MON-001', category='Monitor', status='In Use', assigned_to=tech.id),
    ]
    db.session.add_all(assets)

    kb_articles = [
        KBArticle(title='How to Reset Your Password', body='Step 1: Go to login page\nStep 2: Click "Forgot Password"\nStep 3: Enter your email\nStep 4: Check email for reset link\nStep 5: Create new password (min 8 chars)', category='Password & Access', author_id=tech.id, helpful_yes=12, views=45),
        KBArticle(title='Connect to VPN from Home', body='1. Download the VPN client from IT portal\n2. Install and launch\n3. Enter server: vpn.company.com\n4. Use your company credentials\n5. Click Connect', category='Network', author_id=tech.id, helpful_yes=8, views=32),
        KBArticle(title='Fix Outlook Search Issues', body='If Outlook search is not working:\n1. Close Outlook\n2. Open Control Panel > Mail\n3. Rebuild search index\n4. Restart Outlook\nThis usually resolves search problems.', category='Email', author_id=admin.id, helpful_yes=5, views=21),
    ]
    db.session.add_all(kb_articles)
    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all(); seed()
    socketio.run(app, debug=True, port=5000)
