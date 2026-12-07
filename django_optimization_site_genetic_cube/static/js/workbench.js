(function () {
    'use strict';

    const form = document.getElementById('optimization-form');
    if (!form) return;

    const saveState = document.getElementById('autosaveState');
    const saveText = document.getElementById('autosaveText');
    const dirtyNotice = document.getElementById('unsavedNotice');
    const revisionInput = document.getElementById('clientRevision');
    let debounceTimer = null;
    let submitting = false;
    let editRevision = 0;
    let lastSavedEditRevision = 0;
    let saveInProgress = false;
    let saveQueued = false;
    let clientRevision = Number.parseInt(revisionInput?.value || '0', 10) || 0;
    const resultBlocks = Array.from(document.querySelectorAll('.result-layout, .stepwise-section, .genetic-dashboard'));
    const staleNotice = document.getElementById('resultStaleNotice');

    function setStatus(kind, text) {
        if (saveState) saveState.dataset.state = kind;
        if (saveText) saveText.textContent = text;
        if (dirtyNotice) dirtyNotice.hidden = kind !== 'saving';
    }

    function nextClientRevision() {
        clientRevision = Math.max(Date.now(), clientRevision + 1);
        if (revisionInput) revisionInput.value = String(clientRevision);
        return clientRevision;
    }

    function makePayload() {
        const payload = new FormData(form);
        payload.delete('action');
        payload.set('client_revision', String(nextClientRevision()));
        return payload;
    }

    async function persistForm() {
        if (submitting) return;
        if (saveInProgress) {
            saveQueued = true;
            return;
        }
        saveInProgress = true;
        saveQueued = false;
        const revisionAtSend = editRevision;
        const payload = makePayload();
        setStatus('saving', 'Сохраняем изменения…');
        try {
            const response = await fetch(form.dataset.autosaveUrl, {
                method: 'POST',
                body: payload,
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin'
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            if (!data.ok) throw new Error('Save was not confirmed');
            if (revisionAtSend === editRevision) {
                lastSavedEditRevision = revisionAtSend;
                if (data.revision) clientRevision = Math.max(clientRevision, data.revision);
                if (staleNotice && !data.state_changed) staleNotice.hidden = true;
                setStatus('saved', `Сохранено автоматически · ${data.saved_at}`);
            }
        } catch (error) {
            setStatus('error', 'Не удалось сохранить автоматически. Проверьте соединение и нажмите «Сохранить без расчёта».');
        } finally {
            saveInProgress = false;
            const newerEditsArrived = revisionAtSend < editRevision;
            if (!submitting && (saveQueued || newerEditsArrived)) {
                window.clearTimeout(debounceTimer);
                debounceTimer = window.setTimeout(persistForm, 80);
            }
        }
    }

    function queueSave(event) {
        if (submitting) return;
        editRevision += 1;
        if (event && event.target && event.target.name !== 'title') {
            resultBlocks.forEach((block) => { block.hidden = true; });
            if (staleNotice) staleNotice.hidden = false;
        }
        setStatus('saving', 'Изменения ожидают сохранения…');
        window.clearTimeout(debounceTimer);
        const delay = event && event.type === 'change' ? 80 : 400;
        debounceTimer = window.setTimeout(persistForm, delay);
    }

    form.addEventListener('input', queueSave);
    form.addEventListener('change', queueSave);

    form.addEventListener('submit', function (event) {
        const submitter = event.submitter;
        if (submitter && submitter.name === 'action') {
            submitting = true;
            window.clearTimeout(debounceTimer);
            nextClientRevision();
            if (submitter.value === 'solve') setStatus('saving', 'Выполняем расчёт и сохраняем результат…');
            else if (submitter.value === 'save') setStatus('saving', 'Сохраняем параметры…');
            else if (submitter.value === 'reset') setStatus('saving', 'Восстанавливаем исходные данные…');
        }
    });

    // Flush edits if the user reloads, closes, or navigates away before debounce.
    window.addEventListener('pagehide', function () {
        if (submitting || editRevision <= lastSavedEditRevision) return;
        window.clearTimeout(debounceTimer);
        const payload = makePayload();
        let queued = false;
        if (navigator.sendBeacon) queued = navigator.sendBeacon(form.dataset.autosaveUrl, payload);
        if (!queued) {
            fetch(form.dataset.autosaveUrl, {
                method: 'POST', body: payload, credentials: 'same-origin', keepalive: true
            }).catch(function () {});
        }
    });

    // Enter inside an input moves to the next field instead of submitting the form.
    form.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' || event.isComposing) return;
        const target = event.target;
        if (target && target.matches('button[type="submit"], input[type="submit"]')) return;
        if (target && target.tagName === 'TEXTAREA') return;
        event.preventDefault();
        if (target && target.tagName === 'INPUT') {
            const fields = Array.from(form.querySelectorAll('input:not([type="hidden"]):not([type="checkbox"])'));
            const index = fields.indexOf(target);
            if (index >= 0 && fields[index + 1]) fields[index + 1].focus();
        }
    });
})();
