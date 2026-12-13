function getCsrfToken() {
  return document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
}

async function requestJson(url, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set('Content-Type', 'application/json');
  const csrf = getCsrfToken();
  if (csrf) headers.set('X-CSRFToken', csrf);
  const resp = await fetch(url, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const msg = data?.error || 'Request failed.';
    throw new Error(msg);
  }
  return data;
}

function createCategoryCard(category) {
  const wrap = document.createElement('div');
  const isInternal = !!category.is_internal;
  wrap.className = `p-3 bg-white rounded-3 shadow-sm border ${isInternal ? 'border-primary-subtle' : ''}`;
  wrap.dataset.categoryId = String(category.id);
  wrap.innerHTML = `
    <div class="d-flex justify-content-between align-items-center gap-2 mb-3">
      <div class="fw-bold text-dark">${escapeHtml(category.name)}</div>
      <div class="btn-group">
        <button class="btn btn-sm btn-link link-secondary text-decoration-none" type="button" data-action="rename-category">Edit</button>
        <button class="btn btn-sm btn-link link-danger text-decoration-none" type="button" data-action="delete-category">Remove</button>
      </div>
    </div>
    <div class="input-group input-group-sm mb-3">
      <input class="form-control bg-light border-0" type="text" placeholder="Add ${isInternal ? 'keyword' : 'tag'} (e.g. ${isInternal ? 'Cozy' : 'Fast'})" data-new-tag />
      <button class="btn btn-outline-primary border-0 bg-light" type="button" data-action="add-tag">Add</button>
    </div>
    <div class="d-flex flex-wrap gap-2" data-tags-wrap>
      <span class="text-muted small py-1">No ${isInternal ? 'keywords' : 'tags'} yet.</span>
    </div>
  `;
  return wrap;
}

function createTagChip(tag) {
  const el = document.createElement('span');
  el.className = 'chip';
  el.dataset.tagId = String(tag.id);
  el.innerHTML = `
    <span class="chip-label">${escapeHtml(tag.name)}</span>
    <button class="chip-btn" type="button" data-action="rename-tag">✎</button>
    <button class="chip-btn chip-danger" type="button" data-action="delete-tag">×</button>
  `;
  return el;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function getBusinessIdFrom(el) {
  const card = el.closest('[data-business-id]');
  const id = card?.dataset?.businessId;
  return id ? Number(id) : null;
}

function getCategoryIdFrom(el) {
  const card = el.closest('[data-category-id]');
  const id = card?.dataset?.categoryId;
  return id ? Number(id) : null;
}

function getTagIdFrom(el) {
  const chip = el.closest('[data-tag-id]');
  const id = chip?.dataset?.tagId;
  return id ? Number(id) : null;
}

function getBusinessCardFrom(el) {
  return el.closest('[data-business-id]');
}

function getBusinessFields(card) {
  const get = (name) => card?.querySelector(`[data-business-field="${name}"]`)?.value?.trim() || '';
  return { name: get('name'), business_type: get('business_type'), google_url: get('google_url') };
}

document.addEventListener('DOMContentLoaded', () => {
  const editModalEl = document.getElementById('editBusinessModal');
  const editModal = editModalEl ? new bootstrap.Modal(editModalEl) : null;
  const saveBizBtn = document.getElementById('saveBusinessBtn');

  saveBizBtn?.addEventListener('click', async () => {
    const businessId = document.getElementById('editBizId').value;
    const name = document.getElementById('editBizName').value.trim();
    const business_type = document.getElementById('editBizType').value.trim();
    const google_url = document.getElementById('editBizGoogle').value.trim();
    const min_words = parseInt(document.getElementById('editBizMinWords').value) || 30;
    const max_words = parseInt(document.getElementById('editBizMaxWords').value) || 40;

    if (!businessId || !name) return;
    saveBizBtn.disabled = true;

    try {
      const data = await requestJson(`/admin/businesses/${businessId}`, {
        method: 'PUT',
        body: JSON.stringify({ name, business_type, google_url, min_words, max_words }),
      });

      // Update UI
      const card = document.querySelector(`[data-business-id="${businessId}"]`);
      if (card) {
        const nameEl = card.querySelector('[data-business-name]');
        if (nameEl) nameEl.textContent = name;
        const typeBadge = card.querySelector('[data-business-type-badge]');
        if (typeBadge) {
          if (business_type) {
            typeBadge.textContent = business_type;
            typeBadge.classList.remove('d-none');
          } else {
            typeBadge.classList.add('d-none');
          }
        }
        const googleLink = card.querySelector('a[href*="google.com"]');
        if (googleLink) {
          if (google_url) {
            googleLink.href = google_url;
            googleLink.classList.remove('d-none');
          } else {
            googleLink.classList.add('d-none');
          }
        }
        const minWordsEl = card.querySelector('[data-business-min-words]');
        if (minWordsEl) minWordsEl.textContent = min_words;
        const maxWordsEl = card.querySelector('[data-business-max-words]');
        if (maxWordsEl) maxWordsEl.textContent = max_words;
      }
      editModal?.hide();
    } catch (err) {
      window.alert(err.message || 'Failed to update business.');
    } finally {
      saveBizBtn.disabled = false;
    }
  });

  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const action = btn.dataset.action;

    try {
      if (action === 'download-poster') {
        const qrUrl = btn.dataset.qrUrl;
        const bizName = btn.dataset.bizName;
        const template = document.getElementById('posterTemplate');
        const posterQr = document.getElementById('posterQrImg');
        
        if (!template || !posterQr) return;

        btn.disabled = true;
        btn.innerText = 'Generating...';

        // Load the QR into template
        posterQr.src = qrUrl;
        
        // Wait for image to load
        await new Promise((resolve) => {
          posterQr.onload = resolve;
          posterQr.onerror = resolve;
        });

        // Use html2canvas to capture
        const canvas = await html2canvas(template, {
          scale: 3, // High quality
          useCORS: true,
          logging: false,
          backgroundColor: '#ffffff'
        });

        // Trigger download
        const link = document.createElement('a');
        link.download = `${bizName.toLowerCase().replace(/\s+/g, '-')}-poster.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();

        btn.innerText = 'Download Poster';
      }

      if (action === 'edit-business') {
        const businessId = getBusinessIdFrom(btn);
        const card = btn.closest('[data-business-id]');
        if (!businessId || !card) return;

        // Populate modal fields from card data
        document.getElementById('editBizId').value = businessId;
        document.getElementById('editBizName').value = card.querySelector('[data-business-name]')?.innerText || '';
        document.getElementById('editBizType').value = card.querySelector('[data-business-type-badge]')?.innerText || '';
        document.getElementById('editBizGoogle').value = card.querySelector('a[href*="google.com"]')?.href || '';
        document.getElementById('editBizMinWords').value = card.querySelector('[data-business-min-words]')?.innerText || '30';
        document.getElementById('editBizMaxWords').value = card.querySelector('[data-business-max-words]')?.innerText || '40';

        editModal?.show();
      }

      if (action === 'delete-business') {
        const businessId = getBusinessIdFrom(btn);
        const card = getBusinessCardFrom(btn);
        if (!businessId || !card) return;
        if (!window.confirm('Are you sure you want to delete this business? This will remove all its categories, tags, and reviews.')) return;
        btn.disabled = true;
        await requestJson(`/admin/businesses/${businessId}`, { method: 'DELETE' });
        card.remove();
      }

    if (action === 'add-category') {
      const businessId = getBusinessIdFrom(btn);
      if (!businessId) return;
      const input = btn.closest('.input-group')?.querySelector('[data-new-category]');
      const name = input?.value?.trim();
      const isInternal = btn.dataset.isInternal === 'true';

      if (!name) return;
      btn.disabled = true;
      const data = await requestJson(`/admin/businesses/${businessId}/categories`, {
        method: 'POST',
        body: JSON.stringify({ name, is_internal: isInternal }),
      });
      
      // Find the correct vstack to prepend the new category card
      const section = btn.closest('.p-3.bg-light');
      const list = section?.querySelector('.vstack.gap-3.mt-4');
      if (list) {
        const card = createCategoryCard(data.category);
        list.prepend(card);
        input.value = '';
      }
    }

    if (action === 'rename-category') {
      const categoryId = getCategoryIdFrom(btn);
      if (!categoryId) return;
      const currentName = btn.closest('[data-category-id]')?.querySelector('.fw-semibold')?.innerText || '';
      const name = window.prompt('Rename category', currentName)?.trim();
      if (!name) return;
      btn.disabled = true;
      await requestJson(`/admin/categories/${categoryId}`, { method: 'PUT', body: JSON.stringify({ name }) });
      const title = btn.closest('[data-category-id]')?.querySelector('.fw-semibold');
      if (title) title.textContent = name;
    }

    if (action === 'delete-category') {
      const categoryId = getCategoryIdFrom(btn);
      if (!categoryId) return;
      if (!window.confirm('Delete this category and its tags?')) return;
      btn.disabled = true;
      await requestJson(`/admin/categories/${categoryId}`, { method: 'DELETE' });
      btn.closest('[data-category-id]')?.remove();
    }

    if (action === 'add-tag') {
      const categoryId = getCategoryIdFrom(btn);
      if (!categoryId) return;
      const input = btn.closest('[data-category-id]')?.querySelector('[data-new-tag]');
      const name = input?.value?.trim() || '';
      if (!name) return;
      btn.disabled = true;
      const data = await requestJson(`/admin/categories/${categoryId}/tags`, {
        method: 'POST',
        body: JSON.stringify({ name }),
      });
      input.value = '';
      const wrap = btn.closest('[data-category-id]')?.querySelector('[data-tags-wrap]') || btn.closest('[data-category-id]')?.querySelector('.d-flex.flex-wrap.gap-2.mt-3');
      if (wrap && data?.tag) {
        wrap.querySelector('.text-secondary')?.remove();
        wrap.appendChild(createTagChip(data.tag));
      } else {
        window.location.reload();
      }
    }

    if (action === 'rename-tag') {
      const tagId = getTagIdFrom(btn);
      if (!tagId) return;
      const chip = btn.closest('[data-tag-id]');
      const currentName = chip?.querySelector('.chip-label')?.innerText || '';
      const name = window.prompt('Rename tag', currentName)?.trim();
      if (!name) return;
      btn.disabled = true;
      await requestJson(`/admin/tags/${tagId}`, { method: 'PUT', body: JSON.stringify({ name }) });
      const label = chip?.querySelector('.chip-label');
      if (label) label.textContent = name;
    }

    if (action === 'delete-tag') {
      const tagId = getTagIdFrom(btn);
      if (!tagId) return;
      if (!window.confirm('Delete this tag?')) return;
      btn.disabled = true;
      await requestJson(`/admin/tags/${tagId}`, { method: 'DELETE' });
      btn.closest('[data-tag-id]')?.remove();
    }
  } catch (err) {
    window.alert(err?.message || 'Something went wrong.');
  } finally {
    if (btn) btn.disabled = false;
  }
  });
});
