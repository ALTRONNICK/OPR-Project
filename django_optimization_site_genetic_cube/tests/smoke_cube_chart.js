/* Lightweight client smoke test for the two 3D genetic-algorithm views. */
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

function element(id, textContent = '') {
    return {
        id, textContent, value: '', min: '', max: '', step: '', disabled: false,
        dataset: {}, classList: { add() {}, remove() {}, toggle() {} },
        style: {}, hidden: false, listeners: {}, children: [],
        addEventListener(name, fn) { this.listeners[name] = fn; },
        setAttribute() {},
        appendChild(child) { this.children.push(child); },
        append(...children) { this.children.push(...children); },
        replaceChildren(...children) { this.children = children; }
    };
}

const history = [
    { generation: 0, best_profit: 100, best_x: [0,0,0,0,0,0], best_products: [], average_profit: 50 },
    { generation: 1, best_profit: 250, best_x: [1,0,1,0,1,0], best_products: ['П1','П3','П5'], average_profit: 80 }
];
const snapshots = [
    { generation: 0, best_x: [0,0,0,0,0,0], best_profit: 100, population_size: 4, unique_chromosomes: 3,
      observed: [
        { x: [0,0,0,0,0,0], count: 2, profit: 0, cost: 0, staff: 0, feasible: true, reasons: [] },
        { x: [1,0,0,0,0,0], count: 1, profit: 10, cost: 1, staff: 1, feasible: true, reasons: [] },
        { x: [0,1,1,0,0,0], count: 1, profit: 20, cost: 2, staff: 2, feasible: false, reasons: ['условие'] }
      ] },
    { generation: 1, best_x: [1,0,1,0,1,0], best_profit: 250, population_size: 4, unique_chromosomes: 2,
      observed: [
        { x: [1,0,1,0,1,0], count: 3, profit: 250, cost: 3, staff: 3, feasible: true, reasons: [] },
        { x: [0,0,0,0,0,0], count: 1, profit: 0, cost: 0, staff: 0, feasible: true, reasons: [] }
      ] }
];
const space = [];
for (let i = 0; i < 64; i += 1) {
    const bits = i.toString(2).padStart(6, '0').split('').map(Number);
    space.push({
        x: bits,
        cube: [2*bits[0]+bits[1], 2*bits[2]+bits[3], 2*bits[4]+bits[5]],
        profit: bits.reduce((sum, bit, index) => sum + bit * (index + 1) * 10, 0),
        cost: 10, staff: 3, feasible: true, reasons: [],
        products: bits.map((bit, index) => bit ? `П${index+1}` : null).filter(Boolean)
    });
}
const improvements = [
    { generation: 0, objective: 100, x: [0,0,0,0,0,0] },
    { generation: 1, objective: 250, x: [1,0,1,0,1,0] }
];

const els = {
    'ga-history-json': element('ga-history-json', JSON.stringify(history)),
    'ga-improvement-points-json': element('ga-improvement-points-json', JSON.stringify(improvements)),
    'ga-population-snapshots-json': element('ga-population-snapshots-json', JSON.stringify(snapshots)),
    'ga-solution-space-json': element('ga-solution-space-json', JSON.stringify(space)),
    'ga-product-names-json': element('ga-product-names-json', JSON.stringify(['П1','П2','П3','П4','П5','П6'])),
    population3dChart: element('population3dChart'),
    improvement3dChart: element('improvement3dChart'),
    populationGenerationSlider: element('populationGenerationSlider'),
    populationGenerationCount: element('populationGenerationCount'),
    populationGenerationLabel: element('populationGenerationLabel'),
    populationStateCaption: element('populationStateCaption'),
    improvementSlider: element('improvementSlider'),
    improvementStepCount: element('improvementStepCount'),
    improvementCount: element('improvementCount'),
    trajectoryPointCaption: element('trajectoryPointCaption'),
    showAllImprovements: element('showAllImprovements'),
    selectedGenerationLabel: element('selectedGenerationLabel'),
    selectedProjectsTitle: element('selectedProjectsTitle'),
    selectedGenerationProjects: element('selectedGenerationProjects'),
    selectedChromosome: element('selectedChromosome')
};
const generationRows = history.map(row => {
    const item = element(`row-${row.generation}`);
    item.dataset.generation = String(row.generation);
    return item;
});
const modeButtons = ['population','improvements'].map(mode => {
    const item = element(`mode-${mode}`);
    item.dataset.gaMode = mode;
    return item;
});
const modePanels = ['population','improvements'].map(mode => {
    const item = element(`panel-${mode}`);
    item.dataset.gaPanel = mode;
    return item;
});

const document = {
    getElementById(id) { return els[id] || null; },
    querySelectorAll(selector) {
        if (selector === '.generation-row') return generationRows;
        if (selector === '[data-ga-mode]') return modeButtons;
        if (selector === '[data-ga-panel]') return modePanels;
        return [];
    },
    createElement(tag) { return element(tag); }
};
const plots = [];
const Plotly = {
    newPlot(div, traces, layout, config) {
        plots.push({ kind: 'new', div, traces, layout, config });
        return Promise.resolve(div);
    },
    react(div, traces, layout, config) {
        plots.push({ kind: 'react', div, traces, layout, config });
        return Promise.resolve(div);
    },
    Plots: { resize() {} }
};
const window = { Plotly, addEventListener() {} };
const context = {
    document, window, Plotly,
    console,
    Intl, Number, String, Math, Map, Set, WeakSet, Array, Object, Promise,
    requestAnimationFrame(callback) { callback(); }
};
vm.runInNewContext(fs.readFileSync(require('path').join(__dirname, '../static/js/genetic.js'), 'utf8'), context);

const initial = plots.find(item => item.div === els.population3dChart);
assert(initial, 'Population view should render on load');
const initialPoints = initial.traces.find(trace => trace.mode === 'markers');
assert(initialPoints, 'Population view must contain the 64 nodes');
assert.strictEqual(initialPoints.x.length, 64);
assert.deepStrictEqual(Array.from(initialPoints.x).sort((a,b)=>a-b).slice(0,4), [0,0,0,0]);
assert.strictEqual(els.populationGenerationSlider.max, '1');
assert.strictEqual(els.populationGenerationSlider.value, '1');
assert.strictEqual(els.populationGenerationLabel.textContent, 'Поколение 1');

// Scrub generation A back to generation 0 and make sure the state refreshes.
els.populationGenerationSlider.value = '0';
els.populationGenerationSlider.listeners.input();
assert.strictEqual(els.populationGenerationLabel.textContent, 'Поколение 0');
assert(plots.filter(item => item.div === els.population3dChart).length >= 2);

// Switch to trajectory B: generation 0 is the first saved point; slider reveals two points.
modeButtons[1].listeners.click();
let lastTrajectoryPlot = [...plots].reverse().find(item => item.div === els.improvement3dChart);
assert(lastTrajectoryPlot, 'Improvement view should render when selected');
assert.strictEqual(lastTrajectoryPlot.traces[0].x.length, 1);
els.improvementSlider.value = '2';
els.improvementSlider.listeners.input();
lastTrajectoryPlot = [...plots].reverse().find(item => item.div === els.improvement3dChart);
assert.strictEqual(lastTrajectoryPlot.traces[0].x.length, 2);
assert.strictEqual(els.improvementStepCount.textContent, '2 / 2');
assert.strictEqual(els.selectedGenerationLabel.textContent, 'поколение 1');

console.log('3D cube smoke test passed: 64 nodes, selectable population generations, strict-improvement path slider.');
