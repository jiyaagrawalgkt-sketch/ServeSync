/* ServeSync — Smart Canteen Interactive JS Utilities */

function getCsrfToken() {
    const cookieValue = document.cookie
        .split('; ')
        .find((row) => row.startsWith('csrftoken='))
        ?.split('=')[1];
    if (cookieValue) return decodeURIComponent(cookieValue);
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
}

function showToast(message, type = 'success') {
    const container = document.getElementById('scToastContainer');
    if (!container) return;

    const iconMap = {
        success: '<i class="fa-solid fa-circle-check text-success me-2"></i>',
        danger: '<i class="fa-solid fa-circle-exclamation text-danger me-2"></i>',
        error: '<i class="fa-solid fa-circle-exclamation text-danger me-2"></i>',
        warning: '<i class="fa-solid fa-triangle-exclamation text-warning me-2"></i>',
        info: '<i class="fa-solid fa-bolt text-info me-2"></i>',
    };
    const accentMap = {
        success: 'rgba(16, 185, 129, 0.45)',
        danger: 'rgba(244, 63, 94, 0.45)',
        error: 'rgba(244, 63, 94, 0.45)',
        warning: 'rgba(245, 158, 11, 0.45)',
        info: 'rgba(34, 211, 238, 0.45)',
    };

    const iconHtml = iconMap[type] || iconMap.info;
    const borderAccent = accentMap[type] || 'rgba(148, 163, 184, 0.28)';

    const el = document.createElement('div');
    el.className = 'toast align-items-center ss-toast';
    el.style.borderColor = borderAccent;
    el.setAttribute('role', 'alert');
    el.innerHTML = `
        <div class="d-flex align-items-center">
            <div class="toast-body fw-medium d-flex align-items-center">${iconHtml}<span>${message}</span></div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;
    container.appendChild(el);
    const toast = new bootstrap.Toast(el, { delay: 3400 });
    toast.show();
    el.addEventListener('hidden.bs.toast', () => el.remove());
}

function toggleLoading(show) {
    const overlay = document.getElementById('scLoadingOverlay');
    if (overlay) {
        overlay.style.display = show ? 'flex' : 'none';
    }
}

function updateCartBadges(count) {
    document.querySelectorAll('.js-cart-badge').forEach((badge) => {
        badge.textContent = count;
        badge.style.display = count > 0 ? 'inline-block' : 'none';
        badge.classList.remove('ss-pop');
        void badge.offsetWidth;
        badge.classList.add('ss-pop');
    });
}

// AJAX Add-to-Cart Handler for buttons with .js-add-to-cart
document.addEventListener('click', async (e) => {
    const btn = e.target.closest('.js-add-to-cart');
    if (!btn) return;
    e.preventDefault();

    const itemId = btn.dataset.itemId;
    const qtyInput = btn.dataset.qtyInput ? document.querySelector(btn.dataset.qtyInput) : null;
    const quantity = qtyInput ? parseInt(qtyInput.value || '1', 10) : 1;

    const originalHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Syncing...';

    try {
        const res = await fetch('/api/orders/cart/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken(),
            },
            body: JSON.stringify({ menu_item_id: itemId, quantity }),
        });
        const data = await res.json();
        if (!res.ok) {
            showToast(data.detail || 'Could not add item to cart.', 'danger');
        } else {
            updateCartBadges(data.item_count);
            showToast(`Added to cart! Cart total: ₹${data.total_amount}`, 'success');
        }
    } catch (err) {
        showToast('Network error while adding item.', 'danger');
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalHtml;
    }
});

// Quantity Stepper Helper (.js-qty-step)
document.addEventListener('click', (e) => {
    const stepBtn = e.target.closest('.js-qty-step');
    if (!stepBtn) return;
    const target = document.querySelector(stepBtn.dataset.target);
    if (!target) return;
    const delta = parseInt(stepBtn.dataset.delta || '0', 10);
    const min = parseInt(target.getAttribute('min') || '1', 10);
    const max = parseInt(target.getAttribute('max') || '99', 10);
    const current = parseInt(target.value || '1', 10);
    const next = Math.min(max, Math.max(min, current + delta));
    target.value = next;
});

// Password Visibility Toggle (.js-toggle-password)
document.addEventListener('click', (e) => {
    const toggleBtn = e.target.closest('.js-toggle-password');
    if (!toggleBtn) return;
    const input = document.querySelector(toggleBtn.dataset.target);
    if (!input) return;
    const isPassword = input.type === 'password';
    input.type = isPassword ? 'text' : 'password';
    const icon = toggleBtn.querySelector('i');
    if (icon) {
        icon.classList.toggle('fa-eye', !isPassword);
        icon.classList.toggle('fa-eye-slash', isPassword);
    }
});

// Mobile sidebar toggle
function toggleSidebar() {
    const sidebar = document.getElementById('scSidebar');
    const backdrop = document.getElementById('ssSidebarBackdrop');
    if (sidebar) sidebar.classList.toggle('show');
    if (backdrop) backdrop.classList.toggle('show');
}

// Form submit loading indicator & confirmations
document.addEventListener('submit', (e) => {
    const form = e.target;
    if (form.dataset.confirm) {
        if (!window.confirm(form.dataset.confirm)) {
            e.preventDefault();
            return;
        }
    }
    if (form.dataset.loading === 'true') {
        toggleLoading(true);
    }
});
