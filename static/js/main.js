// Auto-dismiss alerts
document.querySelectorAll('.alert').forEach(el => {
  setTimeout(() => { try { bootstrap.Alert.getOrCreateInstance(el).close(); } catch(e){} }, 4000);
});

// Toast helper
function showToast(message, type='info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const id = 'toast-' + Date.now();
  const icons = { info:'bi-info-circle', success:'bi-check-circle', warning:'bi-exclamation-triangle', danger:'bi-exclamation-circle' };
  container.insertAdjacentHTML('beforeend', `
    <div id="${id}" class="toast align-items-center text-bg-${type} border-0 show" role="alert">
      <div class="d-flex">
        <div class="toast-body"><i class="bi ${icons[type]||'bi-bell'} me-2"></i>${message}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
      </div>
    </div>`);
  setTimeout(() => { const el = document.getElementById(id); if(el) el.remove(); }, 5000);
}

// SocketIO real-time
try {
  const socket = io();
  socket.on('connect', () => console.log('DeskFlow connected'));

  socket.on('new_ticket', data => {
    showToast(`New ticket #${data.id}: ${data.title} [${data.priority}]`, data.priority === 'Critical' ? 'danger' : 'info');
    const badge = document.getElementById('notif-badge');
    if (badge) badge.style.display = 'inline';
  });

  socket.on('new_comment', data => {
    showToast(`${data.author} commented on ticket #${data.ticket_id}`, 'info');
    // If we're on that ticket page, update activity live
    if (window.location.pathname.includes('/tickets/' + data.ticket_id)) {
      setTimeout(() => window.location.reload(), 1500);
    }
  });

  socket.on('ticket_updated', data => {
    showToast(`Ticket #${data.id} status: ${data.status}`, 'success');
  });

  // Join ticket room if on detail page
  const match = window.location.pathname.match(/\/tickets\/(\d+)/);
  if (match) socket.emit('join', { room: 'ticket_' + match[1] });
} catch(e) { console.log('Socket not available'); }

// SLA countdown timers
document.querySelectorAll('[data-sla-hours]').forEach(el => {
  const hours = parseFloat(el.dataset.slaHours);
  if (isNaN(hours)) return;
  if (hours < 0) { el.textContent = 'OVERDUE'; el.classList.add('text-danger','fw-bold'); return; }
  if (hours < 4)  el.classList.add('text-danger');
  else if (hours < 24) el.classList.add('text-warning');
  el.textContent = hours < 1 ? Math.round(hours*60) + 'm left' : hours.toFixed(1) + 'h left';
});
