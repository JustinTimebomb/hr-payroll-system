(function(){
  const bell = document.getElementById('notifBell');
  const badge = document.getElementById('notifBadge');
  const modal = document.getElementById('notifModal');
  const backdrop = document.getElementById('notifBackdrop');
  const list = document.getElementById('notifList');
  const btnMarkAll = document.getElementById('notifMarkAll');
  const btnShowUnread = document.getElementById('notifShowUnread');
  const btnClose = document.getElementById('notifClose');

  if (!bell || !badge || !modal || !backdrop || !list) return;

  let showUnreadOnly = false;
  let pollInterval = null;

  function getCsrfToken(){
    const name = 'csrftoken=';
    const cookies = document.cookie ? document.cookie.split(';') : [];
    for (let c of cookies){
      c = c.trim();
      if (c.indexOf(name) === 0) return decodeURIComponent(c.substring(name.length));
    }
    return null;
  }

  function api(path, opts){
    const o = Object.assign({
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
    }, opts || {});
    // Attach CSRF for unsafe methods
    const method = (o.method || 'GET').toUpperCase();
    if (method !== 'GET' && method !== 'HEAD'){
      const token = getCsrfToken();
      if (!o.headers) o.headers = {};
      o.headers['X-CSRFToken'] = token || '';
    }
    return fetch(path, o);
  }

  function formatTime(ts){
    return ts; // server already returns formatted string
  }

  function renderItems(items){
    list.innerHTML = '';
    if (!items || !items.length){
      const empty = document.createElement('div');
      empty.className = 'notification-empty';
      empty.textContent = 'No notifications';
      list.appendChild(empty);
      return;
    }
    items.forEach(n => {
      const row = document.createElement('div');
      row.className = 'notification-item' + (n.is_read ? '' : ' unread');

      const icon = document.createElement('div');
      icon.className = 'icon';
      icon.innerHTML = '<span class="material-symbols-outlined">notifications</span>';

      const content = document.createElement('div');
      content.className = 'content';
      const title = document.createElement('div');
      title.className = 'title';
      title.textContent = n.verb;
      const desc = document.createElement('div');
      desc.className = 'desc';
      desc.textContent = n.description || '';
      const meta = document.createElement('div');
      meta.className = 'meta';
      meta.textContent = formatTime(n.created_at);

      content.appendChild(title);
      content.appendChild(desc);
      content.appendChild(meta);

      const actions = document.createElement('div');
      actions.className = 'actions';

      const btnToggle = document.createElement('button');
      btnToggle.className = 'btn-text';
      btnToggle.textContent = n.is_read ? 'Mark as unread' : 'Mark as read';
      btnToggle.addEventListener('click', function(ev){
        ev.stopPropagation();
        const path = n.is_read ? `/api/notifications/${n.id}/unread/` : `/api/notifications/${n.id}/read/`;
        api(path, { method: 'POST' })
          .then(r => r.json())
          .then(() => refresh(true))
          .catch(()=>{});
      });

      actions.appendChild(btnToggle);

      row.appendChild(icon);
      row.appendChild(content);
      row.appendChild(actions);

      row.addEventListener('click', function(){
        // navigate to URL and mark as read if unread
        if (n.url){
          if (!n.is_read){
            api(`/api/notifications/${n.id}/read/`, { method: 'POST' }).finally(()=>{
              window.location.href = n.url;
            });
          } else {
            window.location.href = n.url;
          }
        } else if (!n.is_read) {
          api(`/api/notifications/${n.id}/read/`, { method: 'POST' }).then(()=>refresh(true));
        }
      });

      list.appendChild(row);
    });
  }

  function setBadge(count){
    if (!badge) return;
    const c = Number(count || 0);
    if (c > 0){
      badge.textContent = c > 99 ? '99+' : String(c);
      badge.classList.add('visible');
    } else {
      badge.classList.remove('visible');
    }
  }

  function refresh(skipUi){
    const params = new URLSearchParams();
    if (showUnreadOnly) params.set('unread_only', '1');
    params.set('limit', '30');
    api(`/api/notifications/?${params.toString()}`)
      .then(r => r.json())
      .then(data => {
        if (!data || !data.success) return;
        setBadge(data.unread_count);
        if (!skipUi) renderItems(data.notifications || []);
      })
      .catch(()=>{});
  }

  function openModal(){
    modal.classList.add('open');
    backdrop.classList.add('open');
    refresh(false);
  }

  function closeModal(){
    modal.classList.remove('open');
    backdrop.classList.remove('open');
  }

  bell.addEventListener('click', function(){
    if (modal.classList.contains('open')) closeModal(); else openModal();
  });
  backdrop.addEventListener('click', closeModal);
  btnClose && btnClose.addEventListener('click', closeModal);

  btnMarkAll && btnMarkAll.addEventListener('click', function(){
    api('/api/notifications/read-all/', { method: 'POST' })
      .then(() => refresh(false))
      .catch(()=>{});
  });

  btnShowUnread && btnShowUnread.addEventListener('click', function(){
    showUnreadOnly = !showUnreadOnly;
    btnShowUnread.textContent = showUnreadOnly ? 'Show all' : 'Show unread only';
    refresh(false);
  });

  // Poll every 25 seconds in the background for count updates
  function startPolling(){
    if (pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(function(){ refresh(true); }, 25000);
  }

  // Initial load
  refresh(true);
  startPolling();
})();
