from flask import current_app, render_template_string
from flask_mail import Message

def send_email(subject, recipients, body):
    """Send email — silently fails if mail not configured."""
    try:
        from app import mail
        msg = Message(subject=subject, recipients=recipients, body=body)
        mail.send(msg)
    except Exception as e:
        current_app.logger.warning(f"Email not sent: {e}")

def notify_ticket_assigned(ticket, technician):
    send_email(
        subject=f"[DeskFlow] Ticket #{ticket.id} Assigned to You",
        recipients=[technician.email],
        body=f"Hi {technician.name},\n\nTicket #{ticket.id} '{ticket.title}' has been assigned to you.\nPriority: {ticket.priority}\nSLA Due: {ticket.sla_due_at}\n\nLog in to view: http://localhost:5000/tickets/{ticket.id}"
    )

def notify_ticket_updated(ticket):
    user = ticket.creator
    send_email(
        subject=f"[DeskFlow] Ticket #{ticket.id} Updated — {ticket.status}",
        recipients=[user.email],
        body=f"Hi {user.name},\n\nYour ticket #{ticket.id} '{ticket.title}' status changed to: {ticket.status}\n\nLog in to view: http://localhost:5000/tickets/{ticket.id}"
    )

def notify_ticket_resolved(ticket):
    user = ticket.creator
    send_email(
        subject=f"[DeskFlow] Ticket #{ticket.id} Resolved",
        recipients=[user.email],
        body=f"Hi {user.name},\n\nYour ticket #{ticket.id} '{ticket.title}' has been resolved.\n\nResolution: {ticket.resolution or 'See ticket for details.'}\n\nLog in to view: http://localhost:5000/tickets/{ticket.id}"
    )
