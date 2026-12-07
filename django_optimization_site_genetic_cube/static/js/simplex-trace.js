(function () {
    'use strict';

    const dataElement = document.getElementById('simplex-trace-json');
    const container = document.getElementById('simplexTraceNodes');
    if (!dataElement || !container) return;

    let trace = [];
    try {
        trace = JSON.parse(dataElement.textContent || '[]');
    } catch (error) {
        container.textContent = 'Не удалось прочитать пошаговый протокол. Перезапустите расчёт.';
        console.error('Не удалось прочитать симплекс-протокол.', error);
        return;
    }

    const nodeElements = Array.from(container.querySelectorAll('.branch-node[data-node-number]'));
    const nodesByNumber = new Map(trace.map(node => [Number(node.number), node]));
    const expandButton = document.getElementById('expandTrace');
    const collapseButton = document.getElementById('collapseTrace');

    function create(tag, className, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined && text !== null) element.textContent = String(text);
        return element;
    }

    function formatNumber(value, digits) {
        const number = Number(value);
        if (!Number.isFinite(number)) return value === null || value === undefined ? '—' : String(value);
        return number.toFixed(digits === undefined ? 3 : digits);
    }

    function renderSimplexTable(snapshot, caption) {
        const block = create('div', 'simplex-table-block');
        if (caption) block.appendChild(create('div', 'simplex-table-caption', caption));
        const wrap = create('div', 'table-wrap simplex-table-wrap');
        wrap.setAttribute('role', 'region');
        wrap.setAttribute('tabindex', '0');
        wrap.setAttribute('aria-label', caption || 'Симплекс-таблица; прокрутите по горизонтали для просмотра всех столбцов');
        const table = create('table', 'simplex-table');
        const thead = create('thead');
        const headerRow = create('tr');
        headerRow.appendChild(create('th', '', 'Базис'));
        (snapshot.columns || []).forEach(column => headerRow.appendChild(create('th', '', column)));
        headerRow.appendChild(create('th', '', 'b'));
        thead.appendChild(headerRow);
        table.appendChild(thead);

        const tbody = create('tbody');
        (snapshot.rows || []).forEach(rowData => {
            const row = create('tr', rowData.is_objective ? 'objective-row' : '');
            row.appendChild(create('th', '', rowData.basis || ''));
            (rowData.values || []).forEach(value => {
                const cell = create('td', Number(value) < 0 ? 'negative-value' : '', formatNumber(value));
                row.appendChild(cell);
            });
            row.appendChild(create('td', 'rhs-value', formatNumber(rowData.rhs)));
            tbody.appendChild(row);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        block.appendChild(wrap);
        return block;
    }

    function renderPhaseMessage(eventData) {
        const section = create('div', 'explanation-step');
        section.appendChild(create('span', 'explanation-icon', 'i'));
        const copy = create('div');
        copy.appendChild(create('strong', '', eventData.phase || 'Этап решения'));
        copy.appendChild(create('p', '', eventData.text || ''));
        section.appendChild(copy);
        return section;
    }

    function renderTableauEvent(eventData) {
        const section = create('section', 'tableau-step');
        const title = create('div', 'tableau-title');
        title.appendChild(create('span', 'tableau-index', 'Т'));
        const copy = create('div');
        copy.appendChild(create('h4', '', eventData.title || 'Симплекс-таблица'));
        copy.appendChild(create('p', '', eventData.text || ''));
        title.appendChild(copy);
        section.appendChild(title);
        section.appendChild(renderSimplexTable(eventData.tableau, eventData.title));
        return section;
    }

    function renderRatioTable(eventData) {
        const wrap = create('div', 'table-wrap ratio-table-wrap');
        const table = create('table', 'ratio-table');
        const thead = create('thead');
        const header = create('tr');
        ['Базисная строка', 'b', 'Коэффициент a', 'Отношение b/a'].forEach(text => header.appendChild(create('th', '', text)));
        thead.appendChild(header);
        table.appendChild(thead);
        const tbody = create('tbody');
        (eventData.ratios || []).forEach(ratio => {
            const row = create('tr', ratio.basis === eventData.leaving ? 'ratio-selected' : '');
            row.appendChild(create('td', '', ratio.basis || ''));
            row.appendChild(create('td', '', formatNumber(ratio.rhs)));
            row.appendChild(create('td', '', formatNumber(ratio.coefficient)));
            const ratioCell = create('td');
            if (ratio.ratio === null || ratio.ratio === undefined) {
                ratioCell.appendChild(create('span', 'muted', 'не учитывается (a ≤ 0)'));
            } else {
                ratioCell.appendChild(document.createTextNode(formatNumber(ratio.ratio)));
            }
            if (ratio.basis === eventData.leaving) ratioCell.appendChild(create('strong', 'ratio-min', ' ← минимум'));
            row.appendChild(ratioCell);
            tbody.appendChild(row);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        return wrap;
    }

    function renderPivotContent(detail, eventData) {
        if (detail.dataset.rendered === '1') return;
        const content = detail.querySelector('.pivot-content');
        if (!content) return;
        content.replaceChildren();
        content.appendChild(create('p', 'pivot-explanation', eventData.text || ''));

        content.appendChild(create('h5', '', '1. Проверка отношений b / a'));
        content.appendChild(renderRatioTable(eventData));

        content.appendChild(create('h5', '', '2. Симплекс-таблица до преобразования'));
        content.appendChild(renderSimplexTable(eventData.before, 'Таблица до разрешающего преобразования'));

        const pivotRule = create('div', 'pivot-rule');
        pivotRule.appendChild(create('strong', '', 'Разрешающий элемент: '));
        pivotRule.appendChild(document.createTextNode(`${formatNumber(eventData.pivot, 4)} — пересечение строки ${eventData.leaving} и столбца ${eventData.entering}.`));
        content.appendChild(pivotRule);

        content.appendChild(create('h5', '', '3. Элементарные преобразования строк'));
        const operations = create('ol', 'row-operations');
        (eventData.row_operations || []).forEach(operation => {
            const item = create('li');
            item.appendChild(create('code', '', operation));
            operations.appendChild(item);
        });
        content.appendChild(operations);

        content.appendChild(create('h5', '', '4. Симплекс-таблица после преобразования'));
        content.appendChild(renderSimplexTable(eventData.after, 'Таблица после разрешающего преобразования'));
        detail.dataset.rendered = '1';
    }

    function renderPivotEvent(eventData) {
        const detail = create('details', 'pivot-step');
        const summary = create('summary');
        summary.appendChild(create('span', 'iteration-badge', eventData.iteration));
        summary.appendChild(create('strong', '', `${eventData.phase || 'Симплекс-метод'} · Итерация ${eventData.iteration}`));
        summary.appendChild(create('span', 'pivot-equation', `${eventData.entering} входит, ${eventData.leaving} выходит`));
        detail.appendChild(summary);
        const body = create('div', 'pivot-content');
        body.appendChild(create('div', 'trace-loading-placeholder', 'Подробности итерации будут построены при раскрытии.'));
        detail.appendChild(body);
        detail.dataset.rendered = '0';
        detail.addEventListener('toggle', function () {
            if (detail.open) renderPivotContent(detail, eventData);
        });
        return detail;
    }

    function renderCriterionEvent(eventData) {
        const section = create('section', 'criterion-step');
        const title = create('div', 'criterion-heading');
        title.appendChild(create('span', '', '✓'));
        const copy = create('div');
        copy.appendChild(create('h4', '', `Проверка критерия оптимальности · ${eventData.phase || ''}`));
        copy.appendChild(create('p', '', eventData.text || ''));
        title.appendChild(copy);
        section.appendChild(title);
        section.appendChild(renderSimplexTable(eventData.tableau, 'Итоговая симплекс-таблица этапа'));
        return section;
    }

    function renderNode(details) {
        if (details.dataset.rendered === '1') return;
        const number = Number(details.dataset.nodeNumber);
        const nodeData = nodesByNumber.get(number);
        const content = details.querySelector('.branch-content');
        if (!nodeData || !content) return;
        content.replaceChildren();

        if (nodeData.branch_constraints && nodeData.branch_constraints.length) {
            const assumptions = create('div', 'branch-assumptions');
            assumptions.appendChild(create('strong', '', 'Условия ветви: '));
            assumptions.appendChild(document.createTextNode(nodeData.branch_constraints.join('; ')));
            content.appendChild(assumptions);
        }

        if (nodeData.relaxation_x && nodeData.relaxation_x.length) {
            const relaxation = create('div', 'relaxation-result');
            relaxation.appendChild(create('span', 'model-label', 'Оптимум линейной релаксации'));
            const vector = create('div', 'relaxation-vector');
            nodeData.relaxation_x.forEach((value, index) => vector.appendChild(create('span', '', `x${index + 1} = ${formatNumber(value, 4)}`)));
            relaxation.appendChild(vector);
            const upperBound = create('div', 'upper-bound');
            upperBound.appendChild(document.createTextNode('Значение F в релаксации: '));
            upperBound.appendChild(create('strong', '', formatNumber(nodeData.upper_bound, 4)));
            relaxation.appendChild(upperBound);
            content.appendChild(relaxation);
        }

        (nodeData.simplex_steps || []).forEach(eventData => {
            if (eventData.type === 'phase_message') content.appendChild(renderPhaseMessage(eventData));
            else if (eventData.type === 'tableau') content.appendChild(renderTableauEvent(eventData));
            else if (eventData.type === 'pivot') content.appendChild(renderPivotEvent(eventData));
            else if (eventData.type === 'criterion') content.appendChild(renderCriterionEvent(eventData));
        });

        const conclusion = create('div', `node-conclusion node-conclusion-${nodeData.outcome_kind || 'info'}`);
        let marker = 'i';
        if (nodeData.outcome_kind === 'good') marker = '✓';
        else if (nodeData.outcome_kind === 'bad') marker = '×';
        else if (nodeData.outcome_kind === 'branch') marker = '↳';
        conclusion.appendChild(create('span', 'conclusion-mark', marker));
        const copy = create('div');
        copy.appendChild(create('strong', '', `Решение по узлу ${nodeData.number}`));
        copy.appendChild(create('p', '', nodeData.outcome || ''));
        if (nodeData.branch_variable) {
            copy.appendChild(create('small', '', `Разветвление проводится по переменной ${nodeData.branch_variable} = ${formatNumber(nodeData.branch_value, 5)}.`));
        }
        conclusion.appendChild(copy);
        content.appendChild(conclusion);
        details.dataset.rendered = '1';
    }

    nodeElements.forEach(details => {
        details.addEventListener('toggle', function () {
            if (details.open) renderNode(details);
        });
    });

    if (expandButton) {
        expandButton.addEventListener('click', function () {
            nodeElements.forEach(details => {
                details.open = true;
                renderNode(details);
            });
        });
    }
    if (collapseButton) {
        collapseButton.addEventListener('click', function () {
            nodeElements.forEach(details => {
                details.open = false;
                details.querySelectorAll('.pivot-step').forEach(step => { step.open = false; });
            });
        });
    }

    // Initial HTML opens only the root relaxation. Render its contents immediately.
    const firstOpen = nodeElements.find(details => details.open);
    if (firstOpen) renderNode(firstOpen);
})();
