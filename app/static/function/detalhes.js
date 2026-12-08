/* Automação pra modificar o NAV */
class MeuNav extends HTMLElement {
    connectedCallback() {
        const profileLink = this.getAttribute('profile-url')
            ? `<a href="${this.getAttribute('profile-url')}">Meu perfil</a>`
            : '';

        this.innerHTML = `
            <button class="mobile-nav-toggle" type="button" aria-label="Abrir menu" aria-expanded="false" aria-controls="site-navigation">
                <i class="bi bi-list" aria-hidden="true"></i>
                <span>Menu</span>
            </button>
            <nav id="site-navigation" aria-label="Navegação principal">
                <a href="/homepage">inicio</a>
                <a href="/membros">membros</a>
                <a href="/galeria">galeria</a>
                ${profileLink}
            </nav>
        `;

        const toggle = this.querySelector('.mobile-nav-toggle');
        const closeMenu = () => {
            this.classList.remove('is-open');
            toggle.setAttribute('aria-expanded', 'false');
            toggle.setAttribute('aria-label', 'Abrir menu');
            toggle.querySelector('i').className = 'bi bi-list';
        };

        toggle.addEventListener('click', () => {
            const isOpen = this.classList.toggle('is-open');
            toggle.setAttribute('aria-expanded', String(isOpen));
            toggle.setAttribute('aria-label', isOpen ? 'Fechar menu' : 'Abrir menu');
            toggle.querySelector('i').className = isOpen ? 'bi bi-x-lg' : 'bi bi-list';
        });

        this.querySelector('nav').addEventListener('click', (event) => {
            if (event.target instanceof Element && event.target.closest('a')) {
                closeMenu();
            }
        });

        document.addEventListener('click', (event) => {
            if (event.target instanceof Node && !this.contains(event.target)) {
                closeMenu();
            }
        });

        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') {
                closeMenu();
            }
        });
    }
}
customElements.define('meu-nav', MeuNav)


/* Automação pra modificar o FOOTER */
class MeuRodape extends HTMLElement {
    connectedCallback() {
        this.innerHTML = `

            <footer>
                <p> 
                    <span> <a href="https://discord.gg/JHwV9xaSt" target="_blank" ><i class="bi bi-discord"></i></a> </span> - 
                    <span> <a href="https://www.instagram.com/l_injustice1?utm_source=ig_web_button_share_sheet&evlk=ZDNlZDc0MzIxNw==" target="_blank"><i class="bi bi-instagram"></i></a> </span> - 
                    <span> <a href="https://chat.whatsapp.com/GTvBRLbLtQYJqGSDIUbBNQ" target="_blank"><i class="bi bi-whatsapp"></i></a> </span> 
                </p>

                <p>
                    Copyright © 2026 Liga da Injustiça
                </p>

                <p>
                    "A união faz a injustiça."
                </p>

            </footer>
        
        `;
    }
}
customElements.define('meu-rodape', MeuRodape)

const availableThemes = [
    { id: 'dark', label: 'Escuro', icon: 'bi-moon-stars-fill' },
    { id: 'light', label: 'Claro', icon: 'bi-sun-fill' },
    { id: 'pink', label: 'Rosa', icon: 'bi-heart-fill' },
];
const savedTheme = localStorage.getItem('liga-theme');
const activeTheme = availableThemes.some((theme) => theme.id === savedTheme)
    ? savedTheme
    : 'dark';
const themeImages = document.querySelectorAll(
    '[data-theme-dark-src], [data-theme-light-src], [data-theme-pink-src]'
);

document.querySelectorAll('.settings-popover').forEach((popover) => {
    const picker = document.createElement('div');
    picker.className = 'theme-picker';
    picker.setAttribute('role', 'group');
    picker.setAttribute('aria-label', 'Escolher tema');
    picker.innerHTML = `
        <span class="theme-picker__label">Tema</span>
        ${availableThemes.map((theme) => `
            <button class="theme-picker__option" type="button" data-theme-option="${theme.id}">
                <i class="bi ${theme.icon}" aria-hidden="true"></i>
                <span>${theme.label}</span>
            </button>
        `).join('')}
    `;
    popover.prepend(picker);
});

const applyTheme = (theme) => {
    document.body.dataset.theme = theme;
    themeImages.forEach((image) => {
        const themeImage = image.getAttribute(`data-theme-${theme}-src`);
        image.src = themeImage || image.dataset.themeDefaultSrc;
    });
};

themeImages.forEach((image) => {
    image.dataset.themeDefaultSrc = image.getAttribute('src');
});
applyTheme(activeTheme);

const themeOptionButtons = document.querySelectorAll('[data-theme-option]');
themeOptionButtons.forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.themeOption === document.body.dataset.theme));
    button.addEventListener('click', () => {
        const selectedTheme = button.dataset.themeOption;
        if (!availableThemes.some((theme) => theme.id === selectedTheme)) {
            return;
        }
        applyTheme(selectedTheme);
        localStorage.setItem('liga-theme', selectedTheme);
        themeOptionButtons.forEach((option) => {
            option.setAttribute('aria-pressed', String(option === button));
        });
    });
});

document.querySelectorAll('[data-notice-carousel]').forEach((carousel) => {
    const slides = Array.from(carousel.querySelectorAll('.notice-slide'));
    const dots = Array.from(document.querySelectorAll('[data-notice-dot]'));
    const count = document.querySelector('[data-notice-count]');
    const previous = document.querySelector('[data-notice-prev]');
    const next = document.querySelector('[data-notice-next]');
    let activeIndex = 0;

    const showSlide = (index) => {
        activeIndex = (index + slides.length) % slides.length;
        slides.forEach((slide, slideIndex) => {
            const isActive = slideIndex === activeIndex;
            slide.hidden = !isActive;
            slide.setAttribute('aria-hidden', String(!isActive));
        });
        dots.forEach((dot, dotIndex) => {
            dot.setAttribute('aria-pressed', String(dotIndex === activeIndex));
        });
        if (count) {
            count.textContent = `${activeIndex + 1} / ${slides.length}`;
        }
    };

    if (previous) {
        previous.addEventListener('click', () => showSlide(activeIndex - 1));
    }
    if (next) {
        next.addEventListener('click', () => showSlide(activeIndex + 1));
    }
    dots.forEach((dot) => {
        dot.addEventListener('click', () => {
            showSlide(Number(dot.dataset.noticeDot));
        });
    });
});

document.querySelectorAll('[data-event-summary-open]').forEach((button) => {
    const dialog = document.getElementById(button.dataset.eventSummaryOpen);
    if (dialog && typeof dialog.showModal === 'function') {
        button.addEventListener('click', () => dialog.showModal());
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    }
});

document.querySelectorAll('[data-profile-avatar]').forEach((avatar) => {
    const form = avatar.closest('.profile-card')?.querySelector('.profile-form');
    if (!form) {
        return;
    }

    const input = form.querySelector('input[name="foto_perfil"]');
    const removePhoto = form.querySelector('input[name="remover_foto"]');
    const preview = avatar.querySelector('[data-profile-preview]');
    const placeholder = avatar.querySelector('[data-profile-placeholder]');
    if (!input || !preview || !placeholder) {
        return;
    }

    const originalSource = preview.getAttribute('src') || '';
    let previewUrl = '';

    const showPlaceholder = () => {
        preview.hidden = true;
        preview.removeAttribute('src');
        placeholder.hidden = false;
    };

    const showOriginal = () => {
        if (originalSource) {
            preview.src = originalSource;
            preview.hidden = false;
            placeholder.hidden = true;
        } else {
            showPlaceholder();
        }
    };

    input.addEventListener('change', () => {
        const file = input.files?.[0];
        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
            previewUrl = '';
        }
        if (!file) {
            if (removePhoto?.checked) {
                showPlaceholder();
            } else {
                showOriginal();
            }
            return;
        }

        previewUrl = URL.createObjectURL(file);
        preview.src = previewUrl;
        preview.hidden = false;
        placeholder.hidden = true;
        if (removePhoto) {
            removePhoto.checked = false;
        }
    });

    removePhoto?.addEventListener('change', () => {
        if (removePhoto.checked) {
            input.value = '';
            if (previewUrl) {
                URL.revokeObjectURL(previewUrl);
                previewUrl = '';
            }
            showPlaceholder();
        } else {
            showOriginal();
        }
    });

    window.addEventListener('beforeunload', () => {
        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
        }
    });
});

document.querySelectorAll('[data-support-dialog]').forEach((dialog) => {
    const form = dialog.querySelector('[data-support-form]');
    const message = dialog.querySelector('#support-message');
    const status = dialog.querySelector('[data-support-status]');
    const submitButton = form.querySelector('button[type="submit"]');

    document.querySelectorAll('[data-support-open]').forEach((button) => {
        button.addEventListener('click', () => {
            button.closest('.settings-menu').open = false;
            dialog.showModal();
            message.focus();
        });
    });

    dialog.querySelector('[data-support-close]').addEventListener('click', () => {
        dialog.close();
    });
    dialog.addEventListener('click', (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        status.hidden = true;
        submitButton.disabled = true;

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                body: new FormData(form),
                headers: { Accept: 'application/json' },
            });
            const result = await response.json();
            if (!response.ok) {
                status.className = 'support-dialog__status support-dialog__status--error';
                status.textContent = result.error || 'Não foi possível enviar a mensagem.';
            } else {
                status.className = 'support-dialog__status support-dialog__status--success';
                status.textContent = result.message;
                form.reset();
            }
        } catch {
            status.className = 'support-dialog__status support-dialog__status--error';
            status.textContent = 'Não foi possível enviar agora. Tente novamente mais tarde.';
        } finally {
            status.hidden = false;
            submitButton.disabled = false;
        }
    });
});
