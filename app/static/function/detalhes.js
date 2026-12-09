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
                <a href="/homepage">Inicio</a>
                <a href="/membros">Membros</a>
                <a href="/sistema">Sistema</a>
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

(() => {
    const eventCards = Array.from(document.querySelectorAll('[data-event-card]'));
    if (!eventCards.length) {
        return;
    }

    const dayInMilliseconds = 24 * 60 * 60 * 1000;

    const updateEventCountdowns = () => {
        const now = new Date();
        eventCards.forEach((card) => {
            if (!card.isConnected) {
                return;
            }

            const countdown = card.querySelector('[data-event-countdown]');
            const eventDate = new Date(countdown.dataset.eventDate);
            if (Number.isNaN(eventDate.getTime())) {
                return;
            }

            const endOfEventDay = new Date(
                eventDate.getFullYear(),
                eventDate.getMonth(),
                eventDate.getDate() + 1,
            );
            if (now >= endOfEventDay) {
                const grid = card.closest('[data-event-grid]');
                card.remove();
                if (grid && !grid.querySelector('[data-event-card]')) {
                    const emptyMessage = grid.parentElement.querySelector('[data-event-empty]');
                    if (emptyMessage) {
                        emptyMessage.hidden = false;
                    }
                }
                return;
            }

            if (now >= eventDate) {
                countdown.textContent = 'É hoje';
                return;
            }

            const remaining = eventDate.getTime() - now.getTime();
            if (remaining > dayInMilliseconds) {
                const days = Math.floor(remaining / dayInMilliseconds);
                countdown.textContent = `Faltam ${days} ${days === 1 ? 'dia' : 'dias'}`;
                return;
            }

            const totalSeconds = Math.floor(remaining / 1000);
            const hours = String(Math.floor(totalSeconds / 3600)).padStart(2, '0');
            const minutes = String(Math.floor((totalSeconds % 3600) / 60)).padStart(2, '0');
            const seconds = String(totalSeconds % 60).padStart(2, '0');
            countdown.textContent = `Faltam ${hours}h ${minutes}min ${seconds}s`;
        });
    };

    updateEventCountdowns();
    window.setInterval(updateEventCountdowns, 1000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) {
            updateEventCountdowns();
        }
    });
})();

(() => {
    if (document.body.dataset.systemNotifications !== 'true') {
        return;
    }

    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
    if (!csrfToken) {
        return;
    }

    const soundToggle = document.querySelector('[data-system-sound-toggle]');
    const isSoundEnabled = () => localStorage.getItem('liga-system-sound') === 'on';
    const updateSoundToggle = () => {
        if (!soundToggle) {
            return;
        }
        const enabled = isSoundEnabled();
        soundToggle.setAttribute('aria-pressed', String(enabled));
        soundToggle.querySelector('span').textContent = enabled
            ? 'Som ativado'
            : 'Ativar som';
        soundToggle.querySelector('i').className = enabled
            ? 'bi bi-volume-up-fill'
            : 'bi bi-volume-up';
    };

    soundToggle?.addEventListener('click', () => {
        localStorage.setItem('liga-system-sound', isSoundEnabled() ? 'off' : 'on');
        updateSoundToggle();
    });
    updateSoundToggle();

    let activeNotificationId = null;
    let dialog = null;

    const playSystemSound = async () => {
        if (!isSoundEnabled()) {
            return;
        }
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        if (!AudioContext) {
            return;
        }

        let context;
        try {
            context = new AudioContext();
            if (context.state === 'suspended') {
                await context.resume();
            }
            const oscillator = context.createOscillator();
            const volume = context.createGain();
            oscillator.type = 'sine';
            oscillator.frequency.setValueAtTime(660, context.currentTime);
            oscillator.frequency.setValueAtTime(880, context.currentTime + 0.13);
            volume.gain.setValueAtTime(0.001, context.currentTime);
            volume.gain.exponentialRampToValueAtTime(0.16, context.currentTime + 0.03);
            volume.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.38);
            oscillator.connect(volume);
            volume.connect(context.destination);
            oscillator.start();
            oscillator.stop(context.currentTime + 0.4);
            oscillator.addEventListener('ended', () => context.close(), { once: true });
        } catch (error) {
            if (context) {
                await context.close();
            }
            console.warn('O alerta sonoro não pôde ser reproduzido.', error);
        }
    };

    const closeNotification = async (assignmentId) => {
        try {
            const response = await fetch(
                `/sistema/designacoes/${assignmentId}/visualizada`,
                {
                    method: 'POST',
                    body: new URLSearchParams({ _csrf_token: csrfToken }),
                    headers: { Accept: 'application/json' },
                },
            );
            if (!response.ok) {
                throw new Error(`Falha ao registrar a notificação (${response.status}).`);
            }
        } catch (error) {
            console.error('Não foi possível registrar a notificação do Sistema.', error);
        }
        activeNotificationId = null;
        if (document.querySelector('[data-system-feed]')) {
            window.location.reload();
        }
    };

    const showNotification = (assignment) => {
        if (activeNotificationId === assignment.id) {
            return;
        }
        activeNotificationId = assignment.id;
        dialog = document.createElement('dialog');
        dialog.className = 'system-alert-dialog';
        dialog.setAttribute('aria-labelledby', 'system-alert-title');

        const panel = document.createElement('div');
        panel.className = 'system-alert-dialog__panel';
        const icon = document.createElement('span');
        icon.className = 'system-alert-dialog__icon';
        icon.setAttribute('aria-hidden', 'true');
        icon.innerHTML = '<i class="bi bi-lightning-charge-fill"></i>';

        const eyebrow = document.createElement('span');
        eyebrow.className = 'system-eyebrow';
        eyebrow.textContent = assignment.eh_teste
            ? 'SORTEIO DE TESTE'
            : assignment.status === 'expirado'
                ? 'PRAZO ENCERRADO'
                : 'NOVA MISSÃO';

        const title = document.createElement('h2');
        title.id = 'system-alert-title';
        title.textContent = assignment.status === 'expirado'
            ? 'O prazo deste desafio terminou'
            : 'Um novo desafio apareceu para você!';

        const challengeTitle = document.createElement('h3');
        challengeTitle.textContent = assignment.titulo;
        const description = document.createElement('p');
        description.textContent = assignment.descricao;
        const deadline = document.createElement('p');
        deadline.className = 'system-alert-dialog__deadline';
        const deadlineTime = new Date(assignment.prazo_em);
        deadline.textContent = `Prazo: hoje, às ${new Intl.DateTimeFormat('pt-BR', {
            hour: '2-digit',
            minute: '2-digit',
        }).format(deadlineTime)}`;

        const dismiss = document.createElement('button');
        dismiss.className = 'system-alert-dialog__dismiss';
        dismiss.type = 'button';
        dismiss.textContent = 'Entendi';
        panel.append(icon, eyebrow, title, challengeTitle, description, deadline, dismiss);
        dialog.append(panel);
        document.body.append(dialog);

        let closing = false;
        const finish = () => {
            if (closing) {
                return;
            }
            closing = true;
            void closeNotification(assignment.id);
            dialog.remove();
            dialog = null;
        };
        dismiss.addEventListener('click', () => dialog.close());
        dialog.addEventListener('close', finish, { once: true });
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
        dialog.showModal();
        void playSystemSound();
        dismiss.focus();
    };

    const refreshSystemNotifications = async () => {
        try {
            const response = await fetch('/sistema/atualizacoes', {
                headers: { Accept: 'application/json' },
                cache: 'no-store',
            });
            if (!response.ok) {
                throw new Error(`Falha ao consultar o Sistema (${response.status}).`);
            }
            const updates = await response.json();
            if (
                document.body.dataset.systemPage === 'true'
                && document.body.dataset.systemEnabled !== String(updates.enabled)
            ) {
                window.location.reload();
                return;
            }
            if (!updates.enabled) {
                return;
            }

            const feed = document.querySelector('[data-system-feed]');
            if (
                feed
                && feed.dataset.assignmentSignature !== updates.week_assignment_signature
            ) {
                window.location.reload();
                return;
            }
            if (updates.notification) {
                showNotification(updates.notification);
            }
        } catch (error) {
            console.error('Não foi possível verificar novos desafios.', error);
        }
    };

    void refreshSystemNotifications();
    window.setInterval(refreshSystemNotifications, 60000);
})();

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
    form.addEventListener('submit', (event) => {
        event.preventDefault();
        const content = message.value.trim();
        if (!content) {
            message.focus();
            return;
        }

        const subject = 'Mensagem de suporte - Liga da Injustiça';
        const mailto = `mailto:${form.dataset.supportEmail}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(content)}`;
        window.location.href = mailto;
    });
});

(() => {
    document.querySelectorAll('[data-poll-fields]').forEach((fieldset) => {
        const toggle = fieldset.querySelector('[data-poll-toggle]');
        const inputs = fieldset.querySelector('[data-poll-inputs]');
        const options = fieldset.querySelector('[data-poll-options]');
        const addOption = fieldset.querySelector('[data-poll-add-option]');

        const updateFields = () => {
            inputs.hidden = !toggle.checked;
            inputs.querySelectorAll('input').forEach((input) => {
                input.disabled = !toggle.checked;
            });
            addOption.disabled = !toggle.checked || options.querySelectorAll('input').length >= 6;
        };

        toggle.addEventListener('change', updateFields);
        addOption.addEventListener('click', () => {
            const optionNumber = options.querySelectorAll('input').length + 1;
            const label = document.createElement('label');
            label.append(`Opção ${optionNumber}`);

            const input = document.createElement('input');
            input.type = 'text';
            input.name = 'poll_option';
            input.maxLength = 80;
            label.append(input);
            options.append(label);
            updateFields();
            input.focus();
        });
        updateFields();
    });

    const pollWidgets = Array.from(document.querySelectorAll('[data-poll-widget]'));
    const visiblePollWidgets = new Set();

    const renderPoll = (widget, poll) => {
        const question = widget.querySelector('[data-poll-question]');
        const optionsContainer = widget.querySelector('[data-poll-options]');
        const total = widget.querySelector('[data-poll-total]');
        question.textContent = poll.question;
        total.textContent = `${poll.total_votes} ${poll.total_votes === 1 ? 'voto' : 'votos'}`;
        optionsContainer.replaceChildren();

        poll.options.forEach((option) => {
            const card = document.createElement('article');
            card.className = 'poll-option';

            const voteButton = document.createElement('button');
            voteButton.className = 'poll-option__vote';
            voteButton.type = 'button';
            voteButton.textContent = option.text;
            voteButton.setAttribute(
                'aria-pressed',
                String(option.id === poll.selected_option_id),
            );
            if (option.id === poll.selected_option_id) {
                voteButton.classList.add('is-selected');
            }
            voteButton.addEventListener('click', () => submitPollVote(widget, option.id));

            const count = document.createElement('span');
            count.className = 'poll-option__count';
            count.textContent = `${option.votes} ${option.votes === 1 ? 'voto' : 'votos'}`;

            const progress = document.createElement('div');
            progress.className = 'poll-option__progress';
            progress.setAttribute('aria-hidden', 'true');
            const progressFill = document.createElement('span');
            progressFill.style.width = `${poll.total_votes
                ? Math.round((option.votes / poll.total_votes) * 100)
                : 0}%`;
            progress.append(progressFill);

            const voters = document.createElement('ul');
            voters.className = 'poll-option__voters';
            option.voters.forEach((voterData) => {
                const voter = document.createElement('li');
                const avatar = document.createElement('span');
                avatar.className = 'poll-option__voter-avatar';
                if (voterData.photo_url) {
                    const image = document.createElement('img');
                    image.src = voterData.photo_url;
                    image.alt = '';
                    image.loading = 'lazy';
                    avatar.append(image);
                } else {
                    const icon = document.createElement('i');
                    icon.className = 'bi bi-person-fill';
                    icon.setAttribute('aria-hidden', 'true');
                    avatar.append(icon);
                }
                const name = document.createElement('span');
                name.textContent = voterData.name;
                voter.append(avatar, name);
                voters.append(voter);
            });

            card.append(voteButton, count, progress, voters);
            optionsContainer.append(card);
        });
    };

    const requestPollData = async (widget, optionId) => {
        const csrfToken = widget.querySelector('[data-poll-csrf]').value;
        const url = optionId
            ? widget.dataset.pollVoteUrl
            : widget.dataset.pollUrl;
        const requestOptions = optionId
            ? {
                method: 'POST',
                body: new URLSearchParams({
                    option_id: String(optionId),
                    _csrf_token: csrfToken,
                }),
                headers: { Accept: 'application/json' },
            }
            : {
                headers: { Accept: 'application/json' },
                cache: 'no-store',
            };

        const response = await fetch(url, requestOptions);
        const result = await response.json();
        if (!response.ok) {
            throw new Error(
                result.description || result.error || 'Não foi possível carregar a enquete.',
            );
        }
        return result;
    };

    const pollRequests = new WeakSet();

    const refreshPoll = async (widget) => {
        if (pollRequests.has(widget)) {
            return;
        }
        pollRequests.add(widget);
        try {
            const poll = await requestPollData(widget);
            renderPoll(widget, poll);
            widget.querySelector('[data-poll-status]').textContent = '';
        } catch {
            widget.querySelector('[data-poll-status]').textContent =
                'Não foi possível atualizar esta enquete. Tente novamente.';
        } finally {
            pollRequests.delete(widget);
        }
    };

    const submitPollVote = async (widget, optionId) => {
        if (pollRequests.has(widget)) {
            return;
        }
        pollRequests.add(widget);
        const status = widget.querySelector('[data-poll-status]');
        try {
            const poll = await requestPollData(widget, optionId);
            renderPoll(widget, poll);
            status.textContent = 'Voto salvo.';
        } catch {
            status.textContent = 'Não foi possível registrar o voto. Tente novamente.';
        } finally {
            pollRequests.delete(widget);
        }
    };

    if ('IntersectionObserver' in window) {
        const pollObserver = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                entry.target.dataset.pollVisible = String(entry.isIntersecting);
                if (entry.isIntersecting) {
                    if (entry.target.open) {
                        visiblePollWidgets.add(entry.target);
                        refreshPoll(entry.target);
                    }
                } else {
                    visiblePollWidgets.delete(entry.target);
                }
            });
        }, { rootMargin: '100px' });
        pollWidgets.forEach((widget) => pollObserver.observe(widget));
    } else {
        pollWidgets.forEach((widget) => {
            widget.dataset.pollVisible = 'true';
        });
    }

    pollWidgets.forEach((widget) => {
        widget.addEventListener('toggle', () => {
            if (widget.open) {
                if (widget.dataset.pollVisible !== 'false') {
                    visiblePollWidgets.add(widget);
                }
                refreshPoll(widget);
            } else {
                visiblePollWidgets.delete(widget);
            }
        });
    });

    if (pollWidgets.length) {
        window.setInterval(() => {
            if (!document.hidden) {
                visiblePollWidgets.forEach(refreshPoll);
            }
        }, 10000);

        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) {
                visiblePollWidgets.forEach(refreshPoll);
            }
        });
    }
})();
