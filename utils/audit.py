from flask import request
from flask_login import current_user
from models import db, AuditLog

def log_action(action, entity_type=None, entity_id=None, details=None):
    try:
        entry = AuditLog(
            user_id=current_user.id if current_user.is_authenticated else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            ip_address=request.remote_addr
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as e:
        pass
