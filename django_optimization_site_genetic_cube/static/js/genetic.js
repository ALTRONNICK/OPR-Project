(function () {
    'use strict';

    const historyEl = document.getElementById('ga-history-json');
    const improvementsEl = document.getElementById('ga-improvement-points-json');
    const snapshotsEl = document.getElementById('ga-population-snapshots-json');
    const spaceEl = document.getElementById('ga-solution-space-json');
    const namesEl = document.getElementById('ga-product-names-json');

    const populationChart = document.getElementById('population3dChart');
    const improvementChart = document.getElementById('improvement3dChart');
    if (!historyEl || !improvementsEl || !snapshotsEl || !spaceEl || !namesEl
        || !populationChart || !improvementChart) return;

    if (!window.Plotly) {
        populationChart.textContent = 'Не удалось загрузить локальную библиотеку 3D-графиков. Проверьте наличие static/js/plotly.min.js.';
        improvementChart.textContent = 'Не удалось загрузить локальную библиотеку 3D-графиков.';
        return;
    }

    const readJson = (element, fallback) => {
        try { return JSON.parse(element.textContent || JSON.stringify(fallback)); }
        catch (error) { console.error('Ошибка чтения данных графика.', error); return fallback; }
    };

    const history = readJson(historyEl, []);
    const improvements = readJson(improvementsEl, []);
    const snapshots = readJson(snapshotsEl, []);
    const solutionSpace = readJson(spaceEl, []);
    const productNames = readJson(namesEl, []);

    const generationSlider = document.getElementById('populationGenerationSlider');
    const generationOutput = document.getElementById('populationGenerationCount');
    const generationLabel = document.getElementById('populationGenerationLabel');
    const populationCaption = document.getElementById('populationStateCaption');
    const improvementSlider = document.getElementById('improvementSlider');
    const improvementStepOutput = document.getElementById('improvementStepCount');
    const improvementTotal = document.getElementById('improvementCount');
    const improvementCaption = document.getElementById('trajectoryPointCaption');
    const showAllButton = document.getElementById('showAllImprovements');
    const selectedGenerationLabel = document.getElementById('selectedGenerationLabel');
    const selectedProjectsTitle = document.getElementById('selectedProjectsTitle');
    const selectedGenerationProjects = document.getElementById('selectedGenerationProjects');
    const chromosomeEl = document.getElementById('selectedChromosome');
    const tableRows = Array.from(document.querySelectorAll('.generation-row'));
    const modeButtons = Array.from(document.querySelectorAll('[data-ga-mode]'));
    const modePanels = Array.from(document.querySelectorAll('[data-ga-panel]'));

    const nf = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
    const maximumGeneration = history.length ? Number(history[history.length - 1].generation) : 0;
    const snapshotByGeneration = new Map(snapshots.map(item => [Number(item.generation), item]));
    const historyByGeneration = new Map(history.map(item => [Number(item.generation), item]));
    const strictPoints = improvements.map(item => {
        const bits = Array.isArray(item.x) ? item.x.slice(0, 6).map(value => Number(value) ? 1 : 0) : [];
        return {
            generation: Number(item.generation),
            objective: Number(item.objective),
            x: bits,
            bitString: bits.join(''),
            cube: [2 * bits[0] + bits[1], 2 * bits[2] + bits[3], 2 * bits[4] + bits[5]]
        };
    }).filter(item => Number.isFinite(item.generation)
        && Number.isFinite(item.objective)
        && item.x.length === 6
        && item.x.every(bit => bit === 0 || bit === 1));

    const validSpace = solutionSpace.map(item => {
        const bits = Array.isArray(item.x) ? item.x.slice(0, 6).map(value => Number(value) ? 1 : 0) : [];
        const cube = Array.isArray(item.cube) ? item.cube.slice(0, 3).map(Number) : [];
        return { ...item, x: bits, cube, bitString: bits.join('') };
    }).filter(item => item.x.length === 6 && item.cube.length === 3);

    if (validSpace.length !== 64 || new Set(validSpace.map(item => item.bitString)).size !== 64) {
        populationChart.textContent = `Ошибка построения куба: ожидалось 64 уникальные хромосомы, получено ${validSpace.length}.`;
        console.error('Некорректная сетка решений.', validSpace);
        return;
    }
    if (!strictPoints.length || !history.length) {
        populationChart.textContent = 'История генетического алгоритма не содержит данных для визуализации.';
        improvementChart.textContent = 'История строгих улучшений отсутствует.';
        return;
    }

    const solutionByBits = new Map(validSpace.map(item => [item.bitString, item]));

    const axisDefinition = {
        xaxis: {
            title: { text: 'X = 2x₁ + x₂', font: { size: 14, color: '#344054' } },
            tickmode: 'array', tickvals: [0, 1, 2, 3], ticktext: ['0 (00)', '1 (01)', '2 (10)', '3 (11)'],
            range: [-0.35, 3.35], dtick: 1, zeroline: false, showbackground: true,
            backgroundcolor: '#f8fafc', gridcolor: '#d9e1ec', color: '#667085'
        },
        yaxis: {
            title: { text: 'Y = 2x₃ + x₄', font: { size: 14, color: '#344054' } },
            tickmode: 'array', tickvals: [0, 1, 2, 3], ticktext: ['0 (00)', '1 (01)', '2 (10)', '3 (11)'],
            range: [-0.35, 3.35], dtick: 1, zeroline: false, showbackground: true,
            backgroundcolor: '#f8fafc', gridcolor: '#d9e1ec', color: '#667085'
        },
        zaxis: {
            title: { text: 'Z = 2x₅ + x₆', font: { size: 14, color: '#344054' } },
            tickmode: 'array', tickvals: [0, 1, 2, 3], ticktext: ['0 (00)', '1 (01)', '2 (10)', '3 (11)'],
            range: [-0.35, 3.35], dtick: 1, zeroline: false, showbackground: true,
            backgroundcolor: '#f8fafc', gridcolor: '#d9e1ec', color: '#667085'
        }
    };

    const commonLayout = {
        autosize: true,
        margin: { l: 4, r: 4, t: 18, b: 4 },
        paper_bgcolor: '#ffffff',
        plot_bgcolor: '#ffffff',
        font: { family: 'Inter, Segoe UI, Arial, sans-serif', color: '#344054', size: 11 },
        showlegend: false,
        scene: {
            ...axisDefinition,
            aspectmode: 'cube',
            camera: { eye: { x: 1.55, y: 1.55, z: 1.3 }, up: { x: 0, y: 0, z: 1 } },
            dragmode: 'orbit'
        },
        uirevision: 'genetic-4x4x4-cube'
    };

    const plotConfig = {
        responsive: true,
        displaylogo: false,
        scrollZoom: true,
        modeBarButtonsToRemove: ['select2d', 'lasso2d', 'toImage'],
        displayModeBar: true
    };

    let activeMode = 'population';
    let selectedGeneration = maximumGeneration;
    let visibleImprovementCount = 1;
    const initializedCharts = new WeakSet();

    function bitString(bits) { return (bits || []).map(Number).join(''); }

    function projectList(bits) {
        const selected = bits.map((bit, index) => bit ? (productNames[index] || `П${index + 1}`) : null).filter(Boolean);
        return selected.length ? selected.join(', ') : 'ни одно приложение не выбрано';
    }

    function renderChromosome(bits) {
        if (!chromosomeEl) return;
        chromosomeEl.replaceChildren();
        bits.forEach((rawBit, index) => {
            const bit = Number(rawBit) ? 1 : 0;
            const cell = document.createElement('div');
            cell.className = `gene-cell ${bit ? 'gene-one' : 'gene-zero'}`;
            const locus = document.createElement('span');
            locus.className = 'gene-name';
            locus.textContent = `x${index + 1}`;
            const value = document.createElement('strong');
            value.className = 'gene-bit';
            value.textContent = String(bit);
            const project = document.createElement('small');
            project.className = 'gene-project';
            project.textContent = productNames[index] || `П${index + 1}`;
            cell.append(locus, value, project);
            chromosomeEl.appendChild(cell);
        });
        chromosomeEl.dataset.x = bits.join('');
    }

    function updateSelectedGeneration(generation) {
        const numericGeneration = Number(generation);
        const row = historyByGeneration.get(numericGeneration);
        if (!row) return;
        selectedGeneration = numericGeneration;
        tableRows.forEach(element => {
            const isCurrent = Number(element.dataset.generation) === numericGeneration;
            element.classList.toggle('is-selected', isCurrent);
            element.setAttribute('aria-pressed', isCurrent ? 'true' : 'false');
        });
        renderChromosome((row.best_x || []).map(Number));
        const projects = projectList((row.best_x || []).map(Number));
        if (selectedGenerationLabel) selectedGenerationLabel.textContent = `поколение ${row.generation}`;
        if (selectedProjectsTitle) selectedProjectsTitle.textContent = projects;
        if (selectedGenerationProjects) {
            selectedGenerationProjects.textContent = `Поколение ${row.generation}: F = ${nf.format(Number(row.best_profit))}. ${projects}.`;
        }
    }

    function setPlot(div, traces, layout) {
        const mergedLayout = { ...commonLayout, ...layout };
        if (initializedCharts.has(div)) {
            return Plotly.react(div, traces, mergedLayout, plotConfig);
        }
        return Plotly.newPlot(div, traces, mergedLayout, plotConfig).then(() => {
            initializedCharts.add(div);
        });
    }

    function makeWireframeTrace() {
        const edgeX = [], edgeY = [], edgeZ = [];
        for (let x = 0; x < 4; x += 1) {
            for (let y = 0; y < 4; y += 1) {
                for (let z = 0; z < 4; z += 1) {
                    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach(([dx, dy, dz]) => {
                        const nx = x + dx, ny = y + dy, nz = z + dz;
                        if (nx <= 3 && ny <= 3 && nz <= 3) {
                            edgeX.push(x, nx, null);
                            edgeY.push(y, ny, null);
                            edgeZ.push(z, nz, null);
                        }
                    });
                }
            }
        }
        return {
            type: 'scatter3d', mode: 'lines',
            x: edgeX, y: edgeY, z: edgeZ,
            line: { color: 'rgba(138, 153, 174, 0.30)', width: 2 },
            hoverinfo: 'skip', showlegend: false
        };
    }

    const wireframeTrace = makeWireframeTrace();

    function renderPopulation(generation) {
        const snapshot = snapshotByGeneration.get(Number(generation));
        if (!snapshot) return;
        const populationMap = new Map((snapshot.observed || []).map(item => [bitString(item.x), item]));
        const bestBits = bitString(snapshot.best_x);
        const x = [], y = [], z = [], colors = [], sizes = [], customdata = [];

        validSpace.forEach(point => {
            const populationItem = populationMap.get(point.bitString);
            const isPresent = Boolean(populationItem);
            const isBest = point.bitString === bestBits;
            x.push(point.cube[0]); y.push(point.cube[1]); z.push(point.cube[2]);
            colors.push(isBest ? '#17a56b' : (isPresent ? '#3478e5' : 'rgba(150, 161, 178, 0.28)'));
            sizes.push(isBest ? 15 : (isPresent ? Math.min(8 + populationItem.count * 1.4, 14) : 5));
            customdata.push([
                point.bitString,
                projectList(point.x),
                nf.format(Number(point.profit)),
                nf.format(Number(point.cost)),
                nf.format(Number(point.staff)),
                point.feasible ? 'Допустимый' : 'Недопустимый',
                populationItem ? populationItem.count : 0,
                isBest ? 'Да' : 'Нет',
                (point.reasons || []).join('; ') || 'Нарушений нет',
                point.x.map((bit, index) => `x${index + 1}=${bit}`).join(' · ')
            ]);
        });

        const pointTrace = {
            type: 'scatter3d', mode: 'markers', name: '64 бинарных плана',
            x, y, z,
            customdata,
            marker: {
                size: sizes,
                color: colors,
                opacity: 0.96,
                line: { color: '#ffffff', width: 1.2 },
                symbol: 'circle'
            },
            hovertemplate:
                '<b>Хромосома %{customdata[0]}</b><br>' +
                '%{customdata[9]}<br>' +
                'Проекты: %{customdata[1]}<br>' +
                'Прибыль F: %{customdata[2]}<br>' +
                'Затраты: %{customdata[3]}<br>' +
                'Программисты: %{customdata[4]}<br>' +
                'Ограничения: %{customdata[5]}<br>' +
                'Экземпляров в поколении: %{customdata[6]}<br>' +
                'Лучшая особь: %{customdata[7]}<br>' +
                'X=%{x}, Y=%{y}, Z=%{z}<br>' +
                '<extra></extra>'
        };

        const totalIndividuals = Number(snapshot.population_size || 0);
        const presentCount = Number(snapshot.unique_chromosomes || populationMap.size);
        const bestRow = historyByGeneration.get(Number(generation));
        const layout = {
            title: { text: '', x: 0.02 },
            scene: { ...commonLayout.scene, aspectmode: 'cube' },
            uirevision: 'genetic-population-cube'
        };
        setPlot(populationChart, [wireframeTrace, pointTrace], layout);

        if (generationLabel) generationLabel.textContent = `Поколение ${generation}`;
        if (generationOutput) generationOutput.textContent = `${generation} / ${maximumGeneration}`;
        if (populationCaption) {
            populationCaption.textContent = `В популяции: ${totalIndividuals} особей, ${presentCount} уникальных хромосом. Лучшая прибыль: ${nf.format(Number(bestRow ? bestRow.best_profit : snapshot.best_profit))}.`;
        }
        updateSelectedGeneration(Number(generation));
    }

    function renderImprovements(count, syncSelection = true) {
        const visible = strictPoints.slice(0, count);
        if (!visible.length) return;
        const xs = visible.map(point => point.cube[0]);
        const ys = visible.map(point => point.cube[1]);
        const zs = visible.map(point => point.cube[2]);
        const customdata = visible.map(point => {
            const evaluation = solutionByBits.get(point.bitString);
            return [
                point.generation,
                nf.format(point.objective),
                point.bitString,
                projectList(point.x),
                point.x.map((bit, index) => `x${index + 1}=${bit}`).join(' · '),
                evaluation && evaluation.feasible ? 'Допустимый' : 'Недопустимый',
                evaluation ? (evaluation.reasons || []).join('; ') || 'Нарушений нет' : 'Нет оценки'
            ];
        });
        const markerColors = visible.map((_, index) => {
            const ratio = visible.length <= 1 ? 1 : index / (visible.length - 1);
            return ratio;
        });
        const pathTrace = {
            type: 'scatter3d', mode: 'lines+markers',
            x: xs, y: ys, z: zs,
            customdata,
            line: { color: '#7558ce', width: 5 },
            marker: {
                size: visible.map((_, index) => index === visible.length - 1 ? 10 : 6.5),
                color: markerColors,
                colorscale: [[0, '#7558ce'], [1, '#f29a38']],
                cmin: 0, cmax: 1,
                line: { color: '#ffffff', width: 1.4 },
                opacity: 0.98
            },
            hovertemplate:
                '<b>Строгое улучшение</b><br>' +
                'Поколение: %{customdata[0]}<br>' +
                'Прибыль F: %{customdata[1]}<br>' +
                'Хромосома: %{customdata[2]}<br>' +
                '%{customdata[4]}<br>' +
                'Ограничения: %{customdata[5]}<br>' +
                'Проверка: %{customdata[6]}<br>' +
                'Проекты: %{customdata[3]}<br>' +
                'X=%{x}, Y=%{y}, Z=%{z}<br>' +
                '<extra></extra>'
        };
        setPlot(improvementChart, [pathTrace], {
            scene: { ...commonLayout.scene, aspectmode: 'cube' },
            uirevision: 'genetic-improvements-cube'
        });

        const last = visible[visible.length - 1];
        if (improvementSlider) improvementSlider.value = String(count);
        if (improvementStepOutput) improvementStepOutput.textContent = `${count} / ${strictPoints.length}`;
        if (improvementTotal) improvementTotal.textContent = `${strictPoints.length} точек`;
        if (improvementCaption) {
            improvementCaption.textContent = `Поколение ${last.generation} · F = ${nf.format(last.objective)}`;
        }
        if (syncSelection) updateSelectedGeneration(last.generation);
    }

    function setGeneration(generation, render = true) {
        const bounded = Math.max(0, Math.min(maximumGeneration, Number(generation) || 0));
        selectedGeneration = bounded;
        if (generationSlider) generationSlider.value = String(bounded);
        updateSelectedGeneration(bounded);
        if (render && activeMode === 'population') renderPopulation(bounded);
        if (activeMode === 'improvements') {
            let count = 1;
            for (let index = 0; index < strictPoints.length; index += 1) {
                if (strictPoints[index].generation <= bounded) count = index + 1;
                else break;
            }
            visibleImprovementCount = count;
            if (render) renderImprovements(count, false);
        }
    }

    function setImprovementCount(rawCount) {
        const count = Math.max(1, Math.min(strictPoints.length, Number(rawCount) || 1));
        visibleImprovementCount = count;
        renderImprovements(count);
    }

    function switchMode(mode) {
        activeMode = mode;
        modeButtons.forEach(button => {
            const active = button.dataset.gaMode === mode;
            button.classList.toggle('is-active', active);
            button.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        modePanels.forEach(panel => { panel.hidden = panel.dataset.gaPanel !== mode; });
        requestAnimationFrame(() => {
            if (mode === 'population') {
                if (generationSlider) generationSlider.value = String(selectedGeneration);
                renderPopulation(selectedGeneration);
                if (initializedCharts.has(populationChart)) Plotly.Plots.resize(populationChart);
            } else {
                let count = 1;
                for (let index = 0; index < strictPoints.length; index += 1) {
                    if (strictPoints[index].generation <= selectedGeneration) count = index + 1;
                    else break;
                }
                visibleImprovementCount = count;
                renderImprovements(count, true);
                if (initializedCharts.has(improvementChart)) Plotly.Plots.resize(improvementChart);
            }
        });
    }

    modeButtons.forEach(button => button.addEventListener('click', () => switchMode(button.dataset.gaMode)));

    tableRows.forEach(row => {
        const selectRow = () => setGeneration(Number(row.dataset.generation), true);
        row.addEventListener('click', selectRow);
        row.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                selectRow();
            }
        });
    });

    if (generationSlider) {
        generationSlider.min = '0';
        generationSlider.max = String(maximumGeneration);
        generationSlider.step = '1';
        generationSlider.value = String(maximumGeneration);
        generationSlider.addEventListener('input', () => setGeneration(generationSlider.value, true));
    }
    if (improvementSlider) {
        improvementSlider.min = '1';
        improvementSlider.max = String(strictPoints.length);
        improvementSlider.step = '1';
        improvementSlider.value = '1';
        improvementSlider.disabled = strictPoints.length <= 1;
        improvementSlider.addEventListener('input', () => setImprovementCount(improvementSlider.value));
    }
    if (showAllButton) showAllButton.addEventListener('click', () => setImprovementCount(strictPoints.length));

    // Default view: the complete 64-node cube at the final generation.
    if (generationSlider) generationSlider.value = String(maximumGeneration);
    updateSelectedGeneration(maximumGeneration);
    renderPopulation(maximumGeneration);
    if (improvementTotal) improvementTotal.textContent = `${strictPoints.length} точек`;

    // Keep Plotly canvases correctly sized when the page itself changes width.
    window.addEventListener('resize', () => {
        const visibleChart = activeMode === 'population' ? populationChart : improvementChart;
        if (initializedCharts.has(visibleChart)) Plotly.Plots.resize(visibleChart);
    });
})();
