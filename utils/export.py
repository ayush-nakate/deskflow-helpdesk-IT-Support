import csv
import io
from datetime import datetime
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import inch

def tickets_to_csv(tickets):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID','Title','Category','Priority','Status','Created By','Assigned To','Created At','Resolved At','SLA Due'])
    for t in tickets:
        writer.writerow([
            t.id, t.title, t.category, t.priority, t.status,
            t.creator.name if t.creator else '',
            t.assignee.name if t.assignee else 'Unassigned',
            t.created_at.strftime('%Y-%m-%d %H:%M'),
            t.resolved_at.strftime('%Y-%m-%d %H:%M') if t.resolved_at else '',
            t.sla_due_at.strftime('%Y-%m-%d %H:%M') if t.sla_due_at else '',
        ])
    output.seek(0)
    return output.getvalue()

def tickets_to_pdf(tickets, title="Ticket Report"):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter),
                            rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"DeskFlow — {title}", styles['Title']))
    elements.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC | Total: {len(tickets)} tickets", styles['Normal']))
    elements.append(Spacer(1, 0.2*inch))

    data = [['#','Title','Category','Priority','Status','Assigned To','Created','SLA Due']]
    for t in tickets:
        data.append([
            str(t.id),
            t.title[:40]+'…' if len(t.title)>40 else t.title,
            t.category, t.priority, t.status,
            t.assignee.name if t.assignee else '—',
            t.created_at.strftime('%b %d %Y'),
            t.sla_due_at.strftime('%b %d %Y') if t.sla_due_at else '—',
        ])

    PRIORITY_COLORS = {'Critical': colors.HexColor('#1e293b'), 'High': colors.HexColor('#ef4444'),
                       'Medium': colors.HexColor('#f59e0b'), 'Low': colors.HexColor('#22c55e')}

    table = Table(data, colWidths=[0.4*inch, 2.5*inch, 1.1*inch, 0.9*inch, 1*inch, 1.2*inch, 1.1*inch, 1.1*inch])
    style = TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0f172a')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 9),
        ('FONTSIZE', (0,1), (-1,-1), 8),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING', (0,0), (-1,-1), 5),
    ])
    # Color priority column
    for i, t in enumerate(tickets, start=1):
        c = PRIORITY_COLORS.get(t.priority, colors.black)
        style.add('TEXTCOLOR', (3,i), (3,i), c)
        style.add('FONTNAME', (3,i), (3,i), 'Helvetica-Bold')

    table.setStyle(style)
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return buffer
