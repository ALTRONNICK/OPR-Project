"""Optimization algorithms for the six-product binary problem.

The exact solver uses a two-phase simplex implementation for LP relaxations
inside branch-and-bound. This is necessary because the original variables are
binary: plain simplex alone solves only the continuous relaxation.
"""

from itertools import product
import random

EPS = 1e-8

DEFAULT_PRODUCTS = [
    {'name': 'П1', 'cost': 400, 'staff': 6, 'profit': 2000},
    {'name': 'П2', 'cost': 1100, 'staff': 18, 'profit': 3600},
    {'name': 'П3', 'cost': 940, 'staff': 20, 'profit': 4000},
    {'name': 'П4', 'cost': 760, 'staff': 16, 'profit': 3000},
    {'name': 'П5', 'cost': 1260, 'staff': 28, 'profit': 4400},
    {'name': 'П6', 'cost': 1800, 'staff': 34, 'profit': 6200},
]
DEFAULT_BUDGET = 3500
DEFAULT_STAFF = 60
DEFAULT_POPULATION_SIZE = 40
DEFAULT_GENERATIONS = 60
DEFAULT_CROSSOVER_RATE = 0.85
DEFAULT_MUTATION_RATE = 0.08
DEFAULT_ELITE_COUNT = 2

CONSTRAINTS = {
    1: 'Ресурсные ограничения: бюджет и число программистов',
    2: 'П4 и П5 должны разрабатываться вместе',
    3: 'П1 можно разрабатывать только при разработке П2',
    4: 'П3 и П6 нельзя выбирать одновременно',
    5: 'Не более трёх приложений',
}


def evaluate(x, products, budget, staff_limit, selected_constraints):
    """Calculate the objective/resources, feasibility and normalized violation."""
    selected = {int(value) for value in selected_constraints}
    values = [float(v) for v in x]
    cost = sum(float(p['cost']) * values[i] for i, p in enumerate(products))
    staff = sum(float(p['staff']) * values[i] for i, p in enumerate(products))
    profit = sum(float(p['profit']) * values[i] for i, p in enumerate(products))
    reasons = []
    violation = 0.0
    if 1 in selected:
        if cost > float(budget) + EPS:
            reasons.append(f'бюджет {cost:g} > {float(budget):g}')
            violation += (cost - float(budget)) / max(abs(float(budget)), 1.0)
        if staff > float(staff_limit) + EPS:
            reasons.append(f'программисты {staff:g} > {float(staff_limit):g}')
            violation += (staff - float(staff_limit)) / max(abs(float(staff_limit)), 1.0)
    if 2 in selected and abs(values[3] - values[4]) > EPS:
        reasons.append('П4 и П5 должны разрабатываться вместе')
        violation += abs(values[3] - values[4])
    if 3 in selected and values[0] > values[1] + EPS:
        reasons.append('П1 требует П2')
        violation += values[0] - values[1]
    if 4 in selected and values[2] + values[5] > 1 + EPS:
        reasons.append('П3 и П6 нельзя выбирать одновременно')
        violation += values[2] + values[5] - 1
    if 5 in selected and sum(values) > 3 + EPS:
        reasons.append('не более трёх приложений')
        violation += (sum(values) - 3) / 3
    cleaned_x = [int(round(v)) if abs(v - round(v)) < EPS else v for v in values]
    return {
        'x': cleaned_x,
        'cost': cost,
        'staff': staff,
        'profit': profit,
        'products': [products[i]['name'] for i, value in enumerate(values) if value > 0.5],
        'feasible': not reasons,
        'reasons': reasons,
        'violation': violation,
        'visits': 1,
    }


def _quality_key(item):
    return (item['profit'], -item['cost'], -item['staff'])


def choose_best(solutions):
    return max(solutions, key=_quality_key) if solutions else None


def _base_constraints(products, budget, staff_limit, selected_constraints):
    """Return labelled linear constraints for the selected constraint IDs."""
    n = len(products)
    selected = {int(value) for value in selected_constraints}
    constraints = []
    if 1 in selected:
        constraints.extend([
            ([float(p['cost']) for p in products], '<=', float(budget), 'Бюджет'),
            ([float(p['staff']) for p in products], '<=', float(staff_limit), 'Количество программистов'),
        ])

    # Bounds x_i <= 1 are part of the binary-variable relaxation.
    for i in range(n):
        row = [0.0] * n
        row[i] = 1.0
        constraints.append((row, '<=', 1.0, f'Верхняя граница x{i + 1}'))

    if 2 in selected:
        row = [0.0] * n
        row[3], row[4] = 1.0, -1.0
        constraints.append((row, '<=', 0.0, 'П4 вместе с П5: x4 - x5 <= 0'))
        row = [0.0] * n
        row[3], row[4] = -1.0, 1.0
        constraints.append((row, '<=', 0.0, 'П4 вместе с П5: x5 - x4 <= 0'))
    if 3 in selected:
        row = [0.0] * n
        row[0], row[1] = 1.0, -1.0
        constraints.append((row, '<=', 0.0, 'П1 требует П2: x1 - x2 <= 0'))
    if 4 in selected:
        row = [0.0] * n
        row[2], row[5] = 1.0, 1.0
        constraints.append((row, '<=', 1.0, 'П3 и П6 взаимоисключающие'))
    if 5 in selected:
        constraints.append(([1.0] * n, '<=', 3.0, 'Не более трёх приложений'))
    return constraints


def _clean_number(value):
    value = float(value)
    if abs(value) < 1e-9:
        return 0.0
    rounded = round(value, 5)
    return int(rounded) if abs(rounded - round(rounded)) < 1e-9 else rounded


def _snapshot_tableau(tableau, basis, column_names):
    rows = []
    for index, row in enumerate(tableau):
        is_objective = index == len(tableau) - 1
        rows.append({
            'basis': 'F' if is_objective else column_names[basis[index]],
            'values': [_clean_number(value) for value in row[:-1]],
            'rhs': _clean_number(row[-1]),
            'is_objective': is_objective,
        })
    return {'columns': list(column_names), 'rows': rows}

def _pivot(tableau, basis, row_index, col_index):
    pivot_value = tableau[row_index][col_index]
    tableau[row_index] = [v / pivot_value for v in tableau[row_index]]
    pivot_row = tableau[row_index]
    for i in range(len(tableau)):
        if i == row_index:
            continue
        factor = tableau[i][col_index]
        if abs(factor) <= EPS:
            continue
        tableau[i] = [
            tableau[i][j] - factor * pivot_row[j]
            for j in range(len(pivot_row))
        ]
    basis[row_index] = col_index


def _run_simplex(tableau, basis, allowed_columns, column_names, trace=None,
                 phase_name='Фаза II', iteration_limit=10000):
    """Primal simplex; records the entering/leaving variables and every pivot."""
    iteration = 0
    for iteration in range(1, iteration_limit + 1):
        objective = tableau[-1]
        entering = next((j for j in allowed_columns if objective[j] < -EPS), None)
        if entering is None:
            if trace is not None:
                trace.append({
                    'type': 'criterion', 'phase': phase_name,
                    'text': 'Критерий оптимальности выполнен: среди разрешённых столбцов нет отрицательных оценок. '
                            'Текущая базисная точка оптимальна для этой линейной релаксации.',
                    'tableau': _snapshot_tableau(tableau, basis, column_names),
                })
            return 'optimal'

        before = _snapshot_tableau(tableau, basis, column_names)
        entering_reduced_cost = objective[entering]
        candidates = []
        ratios = []
        for i, row in enumerate(tableau[:-1]):
            coefficient = row[entering]
            rhs = row[-1]
            if coefficient > EPS:
                if rhs < -1e-6:
                    continue
                ratio = max(0.0, rhs) / coefficient
                candidates.append((ratio, basis[i], i))
                ratios.append({
                    'basis': column_names[basis[i]],
                    'rhs': _clean_number(rhs),
                    'coefficient': _clean_number(coefficient),
                    'ratio': _clean_number(ratio),
                    'eligible': True,
                })
            else:
                ratios.append({
                    'basis': column_names[basis[i]],
                    'rhs': _clean_number(rhs),
                    'coefficient': _clean_number(coefficient),
                    'ratio': None,
                    'eligible': False,
                })
        if not candidates:
            if trace is not None:
                trace.append({
                    'type': 'phase_message', 'phase': phase_name,
                    'text': f'Для входящей переменной {column_names[entering]} нет положительных коэффициентов в ограничениях. '
                            'Функция не ограничена сверху в этой релаксации.',
                })
            return 'unbounded'

        ratio_value, _, leaving_row = min(candidates)
        leaving = basis[leaving_row]
        pivot_value = tableau[leaving_row][entering]
        pivot_row_label = column_names[leaving]
        row_operations = [
            f'R_{pivot_row_label} ← R_{pivot_row_label} / ({_clean_number(pivot_value)})'
        ]
        for row_index, original_row in enumerate(tableau):
            if row_index == leaving_row:
                continue
            factor = original_row[entering]
            if abs(factor) > EPS:
                target_label = 'F' if row_index == len(tableau) - 1 else column_names[basis[row_index]]
                row_operations.append(
                    f'R_{target_label} ← R_{target_label} − ({_clean_number(factor)}) × R_{pivot_row_label}′'
                )
        _pivot(tableau, basis, leaving_row, entering)
        if trace is not None:
            trace.append({
                'type': 'pivot',
                'phase': phase_name,
                'iteration': iteration,
                'entering': column_names[entering],
                'leaving': column_names[leaving],
                'pivot': _clean_number(pivot_value),
                'entering_reduced_cost': _clean_number(entering_reduced_cost),
                'row_operations': row_operations,
                'ratios': ratios,
                'minimum_ratio': _clean_number(ratio_value),
                'before': before,
                'after': _snapshot_tableau(tableau, basis, column_names),
                'text': (
                    f'В базис вводится {column_names[entering]}: её оценка в строке F равна '
                    f'{_clean_number(entering_reduced_cost)} (< 0), поэтому увеличение этой переменной улучшает целевую функцию. '
                    f'Из базиса выводится {column_names[leaving]}, так как минимальное неотрицательное отношение '
                    f'b/a равно {_clean_number(ratio_value)}. Разрешающий элемент: {_clean_number(pivot_value)}.'
                ),
            })
    return 'iteration_limit'


def _simplex_max(c, constraints, detailed=False):
    """Solve max c*x subject to linear inequalities and x >= 0 using two phases."""
    n = len(c)
    normalized = []
    for constraint_index, constraint in enumerate(constraints, 1):
        coefficients, sense, rhs, *label_tail = constraint
        label = label_tail[0] if label_tail else f'Ограничение {constraint_index}'
        row = [float(v) for v in coefficients]
        rhs = float(rhs)
        if len(row) != n:
            raise ValueError('Некорректное число коэффициентов в ограничении.')
        if sense not in ('<=', '>=', '='):
            raise ValueError(f'Неизвестный тип ограничения: {sense}')
        if rhs < -EPS:
            row = [-v for v in row]
            rhs = -rhs
            sense = {'<=': '>=', '>=': '<=', '=': '='}[sense]
            label += ' (умножено на -1 для неотрицательной правой части)'
        normalized.append((row, sense, max(0.0, rhs) if abs(rhs) < EPS else rhs, label))

    next_col = n
    row_specs = []
    artificial_columns = set()
    column_names = [f'x{i + 1}' for i in range(n)]
    slack_number = 0
    surplus_number = 0
    artificial_number = 0
    for _, sense, _, _ in normalized:
        if sense == '<=':
            slack_number += 1
            row_specs.append(('slack', next_col, None))
            column_names.append(f's{slack_number}')
            next_col += 1
        elif sense == '>=':
            surplus_number += 1
            artificial_number += 1
            surplus_col = next_col
            artificial_col = next_col + 1
            row_specs.append(('surplus_artificial', surplus_col, artificial_col))
            column_names.extend([f'e{surplus_number}', f'a{artificial_number}'])
            artificial_columns.add(artificial_col)
            next_col += 2
        else:
            artificial_number += 1
            artificial_col = next_col
            row_specs.append(('artificial', artificial_col, None))
            column_names.append(f'a{artificial_number}')
            artificial_columns.add(artificial_col)
            next_col += 1

    width = next_col + 1
    tableau = []
    basis = []
    for (coefficients, sense, rhs, _label), spec in zip(normalized, row_specs):
        row = [0.0] * width
        row[:n] = coefficients
        kind, first_col, second_col = spec
        if kind == 'slack':
            row[first_col] = 1.0
            basis.append(first_col)
        elif kind == 'surplus_artificial':
            row[first_col] = -1.0
            row[second_col] = 1.0
            basis.append(second_col)
        else:
            row[first_col] = 1.0
            basis.append(first_col)
        row[-1] = rhs
        tableau.append(row)

    steps = [] if detailed else None
    if steps is not None:
        steps.append({
            'type': 'phase_message', 'phase': 'Подготовка',
            'text': 'Построена расширенная система: для ограничений вида ≤ добавлены дополнительные переменные s, '
                    'для ограничений ≥ — избыточные переменные e и искусственные переменные a. '
                    'Все свободные переменные исходной задачи неотрицательны.',
        })

    # Phase I: maximize -sum(artificial variables).
    phase_one = [0.0] * width
    for col in artificial_columns:
        phase_one[col] = 1.0
    for i, basic_col in enumerate(basis):
        factor = phase_one[basic_col]
        if abs(factor) > EPS:
            phase_one = [phase_one[j] - factor * tableau[i][j] for j in range(width)]
    tableau.append(phase_one)
    if steps is not None:
        steps.append({
            'type': 'tableau', 'phase': 'Фаза I',
            'title': 'Начальная симплекс-таблица фазы I',
            'text': 'Вспомогательная цель — минимизировать сумму искусственных переменных (эквивалентно максимизации её отрицания). '
                    'Если минимум может быть равен нулю, исходная система допустима.',
            'tableau': _snapshot_tableau(tableau, basis, column_names),
        })

    non_artificial_columns = [j for j in range(next_col) if j not in artificial_columns]
    phase_status = _run_simplex(tableau, basis, non_artificial_columns, column_names, steps, 'Фаза I')
    if phase_status != 'optimal':
        if steps is not None:
            steps.append({'type': 'phase_message', 'phase': 'Фаза I', 'text': f'Фаза I завершилась со статусом: {phase_status}.'})
        return {'status': phase_status, 'x': None, 'value': None, 'steps': steps or []}
    if tableau[-1][-1] < -1e-6:
        if steps is not None:
            steps.append({'type': 'phase_message', 'phase': 'Фаза I', 'text': 'В оптимуме фазы I сумма искусственных переменных положительна. Следовательно, текущая линейная система несовместна.'})
        return {'status': 'infeasible', 'x': None, 'value': None, 'steps': steps or []}
    if any(basis[i] in artificial_columns and tableau[i][-1] > 1e-6 for i in range(len(basis))):
        if steps is not None:
            steps.append({'type': 'phase_message', 'phase': 'Фаза I', 'text': 'Искусственная переменная осталась положительной в базисе: допустимого решения нет.'})
        return {'status': 'infeasible', 'x': None, 'value': None, 'steps': steps or []}

    # Remove artificial variables from the basis before phase II.
    row_i = 0
    while row_i < len(basis):
        if basis[row_i] not in artificial_columns:
            row_i += 1
            continue
        pivot_col = next((j for j in non_artificial_columns if abs(tableau[row_i][j]) > EPS), None)
        if pivot_col is not None:
            _pivot(tableau, basis, row_i, pivot_col)
            row_i += 1
        else:
            del tableau[row_i]
            del basis[row_i]

    # Phase II: install the true objective and canonicalize against the current basis.
    objective = [0.0] * width
    for j in range(n):
        objective[j] = -float(c[j])
    for i, basic_col in enumerate(basis):
        factor = objective[basic_col]
        if abs(factor) > EPS:
            objective = [objective[j] - factor * tableau[i][j] for j in range(width)]
    tableau[-1] = objective
    if steps is not None:
        steps.append({
            'type': 'tableau', 'phase': 'Фаза II',
            'title': 'Начальная симплекс-таблица фазы II',
            'text': 'Искусственные переменные выведены из базиса. В строку F установлены коэффициенты исходной прибыли; '
                    'далее улучшаем именно целевую функцию задачи.',
            'tableau': _snapshot_tableau(tableau, basis, column_names),
        })

    phase_two = _run_simplex(tableau, basis, non_artificial_columns, column_names, steps, 'Фаза II')
    if phase_two != 'optimal':
        return {'status': phase_two, 'x': None, 'value': None, 'steps': steps or []}

    solution = [0.0] * n
    for i, basic_col in enumerate(basis):
        if basic_col < n:
            value = tableau[i][-1]
            if abs(value) < 1e-7:
                value = 0.0
            if abs(value - 1.0) < 1e-7:
                value = 1.0
            solution[basic_col] = value
    return {
        'status': 'optimal',
        'x': solution,
        'value': sum(float(c[i]) * solution[i] for i in range(n)),
        'steps': steps or [],
    }

def exact_solve(products, budget, staff_limit, selected_constraints):
    """Exact binary optimization with a detailed simplex + branch-and-bound trace."""
    n = len(products)
    selected_constraints = sorted({int(value) for value in selected_constraints if int(value) in CONSTRAINTS})
    c = [float(p['profit']) for p in products]
    base_constraints = _base_constraints(products, budget, staff_limit, selected_constraints)
    lp_nodes = 0
    best = None
    trace = []

    def visit(extra_constraints, path):
        nonlocal lp_nodes, best
        lp_nodes += 1
        node_number = lp_nodes
        title = 'Корневая линейная релаксация' if not path else f'Ветвь {node_number}: ' + ' → '.join(path)
        node = {
            'number': node_number,
            'title': title,
            'path': path[:],
            'path_text': 'Условия ветвления: ' + ('нет; рассматривается исходная релаксация.' if not path else '; '.join(path) + '.'),
            'branch_constraints': [item[3] if len(item) > 3 else item[2] for item in extra_constraints],
            'simplex_steps': [],
            'outcome': '',
            'outcome_kind': 'info',
            'relaxation_x': None,
            'upper_bound': None,
        }
        trace.append(node)
        lp = _simplex_max(c, base_constraints + extra_constraints, detailed=True)
        node['simplex_steps'] = lp.get('steps', [])
        node['lp_status'] = lp['status']
        if lp['status'] != 'optimal':
            node['outcome'] = 'Ветвь отсечена: линейная релаксация несовместна или не имеет конечного оптимума.'
            node['outcome_kind'] = 'bad'
            return

        upper_bound = lp['value']
        values = lp['x']
        node['upper_bound'] = _clean_number(upper_bound)
        node['relaxation_x'] = [_clean_number(value) for value in values]
        node['relaxation_profit'] = _clean_number(upper_bound)
        if best is not None and upper_bound < best['profit'] - 1e-6:
            node['outcome'] = (
                f'Ветвь отсечена по оценке: верхняя граница F = {upper_bound:.4f} '
                f'не превосходит уже найденную прибыль {best["profit"]:.4f}.'
            )
            node['outcome_kind'] = 'warning'
            return

        fractional = [i for i, value in enumerate(values) if abs(value - round(value)) > 1e-6]
        if not fractional:
            candidate_x = [int(round(value)) for value in values]
            candidate = evaluate(candidate_x, products, budget, staff_limit, selected_constraints)
            if candidate['feasible'] and (best is None or _quality_key(candidate) > _quality_key(best)):
                best = candidate
                node['outcome'] = f'Получен целочисленный допустимый план с F = {candidate["profit"]:.4f}. Это новый лучший план.'
                node['outcome_kind'] = 'good'
            else:
                node['outcome'] = f'Получен целочисленный план с F = {candidate["profit"]:.4f}; лучший найденный план не изменился.'
                node['outcome_kind'] = 'info'
            node['candidate_x'] = candidate_x
            return

        branch_i = max(fractional, key=lambda i: min(values[i], 1.0 - values[i]))
        node['branch_variable'] = f'x{branch_i + 1}'
        node['branch_value'] = _clean_number(values[branch_i])
        node['outcome'] = (
            f'Решение релаксации дробное: x{branch_i + 1} = {values[branch_i]:.5f}. '
            f'Создаём две ветви: x{branch_i + 1} = 1 и x{branch_i + 1} = 0.'
        )
        node['outcome_kind'] = 'branch'
        zero_row = [0.0] * n
        zero_row[branch_i] = 1.0
        one_row = [0.0] * n
        one_row[branch_i] = 1.0
        visit(extra_constraints + [(one_row, '>=', 1.0, f'Ветвление: x{branch_i + 1} >= 1 (для бинарной переменной x{branch_i + 1}=1)')], path + [f'x{branch_i + 1} = 1'])
        visit(extra_constraints + [(zero_row, '<=', 0.0, f'Ветвление: x{branch_i + 1} <= 0 (для бинарной переменной x{branch_i + 1}=0)')], path + [f'x{branch_i + 1} = 0'])

    visit([], [])

    # Count feasible binary plans for summary only; do not expose the points table in exact mode.
    feasible_count = 0
    for x in product((0, 1), repeat=n):
        if evaluate(x, products, budget, staff_limit, selected_constraints)['feasible']:
            feasible_count += 1

    return {
        'best': best,
        'checked': lp_nodes,
        'feasible_count': feasible_count,
        'trace': trace,
        'method_name': 'Точный метод — симплекс-метод с ветвлением',
        'selected_constraints': selected_constraints,
        'method_note': (
            'Пошаговый протокол содержит обе фазы симплекс-метода, начальные и преобразованные таблицы, '
            'проверку отношений для выбора выходящей переменной, разрешающий элемент и решения по каждому узлу ветвления. '
            'Так как переменные бинарные, симплекс-метод применяется к линейным релаксациям в составе метода ветвей и границ.'
        ),
    }

def _ga_quality_key(item):
    """Feasibility-first ranking: feasible solutions always outrank invalid ones."""
    return (
        1 if item['feasible'] else 0,
        -float(item.get('violation', 0.0)),
        float(item['profit']),
        -float(item['cost']),
        -float(item['staff']),
    )


def _one_point_crossover(parent_a, parent_b, rng):
    """Binary one-point crossover; return both children and the split point."""
    split = rng.randint(1, len(parent_a) - 1)
    child_a = tuple(parent_a[:split] + parent_b[split:])
    child_b = tuple(parent_b[:split] + parent_a[split:])
    return child_a, child_b, split


def _mutate_chromosome(chromosome, probability, rng):
    values = list(chromosome)
    flipped = []
    for index in range(len(values)):
        if rng.random() < probability:
            values[index] = 1 - values[index]
            flipped.append(index + 1)
    return tuple(values), flipped


def genetic_algorithm_solve(
    products,
    budget,
    staff_limit,
    selected_constraints,
    population_size=DEFAULT_POPULATION_SIZE,
    generations=DEFAULT_GENERATIONS,
    crossover_rate=DEFAULT_CROSSOVER_RATE,
    mutation_rate=DEFAULT_MUTATION_RATE,
    elite_count=DEFAULT_ELITE_COUNT,
):
    """Binary genetic algorithm with elitism and feasibility-first constraint control."""
    selected_constraints = sorted({int(value) for value in selected_constraints if int(value) in CONSTRAINTS})
    n = len(products)
    rng = random.Random()
    population_size = max(4, min(200, int(population_size)))
    generations = max(1, min(500, int(generations)))
    crossover_rate = max(0.0, min(1.0, float(crossover_rate)))
    mutation_rate = max(0.0, min(1.0, float(mutation_rate)))
    elite_count = max(1, min(int(elite_count), population_size - 1))

    zero = tuple(0 for _ in range(n))  # x=(0,...,0) is a known feasible starting chromosome.
    population = [zero]
    while len(population) < population_size:
        population.append(tuple(rng.randint(0, 1) for _ in range(n)))

    best_feasible = None
    history = []
    population_snapshots = []
    crossover_demo = None
    mutation_demo = None
    individual_evaluations = 0

    def evaluate_population(chromosomes):
        nonlocal individual_evaluations, best_feasible
        ranked = []
        for chromosome in chromosomes:
            item = evaluate(chromosome, products, budget, staff_limit, selected_constraints)
            individual_evaluations += 1
            ranked.append((tuple(int(v) for v in chromosome), item))
            if item['feasible'] and (best_feasible is None or _quality_key(item) > _quality_key(best_feasible)):
                best_feasible = item
        return ranked

    def add_generation_row(generation_number, ranked):
        current_feasible = [item for _, item in ranked if item['feasible']]
        if current_feasible:
            current_average = sum(item['profit'] for item in current_feasible) / len(current_feasible)
            # Record the champion of THIS generation, not the global champion.
            # Elitism carries the best feasible chromosome forward, so the
            # generation-best objective remains non-decreasing.
            champion = max(current_feasible, key=_quality_key)
        else:
            current_average = sum(item['profit'] for _, item in ranked) / max(len(ranked), 1)
            champion = max((item for _, item in ranked), key=_ga_quality_key) if ranked else None
        feasible_ratio = 100.0 * len(current_feasible) / max(len(ranked), 1)
        generation_row = {
            'generation': generation_number,
            'best_profit': float(champion['profit']) if champion else 0.0,
            'average_profit': _clean_number(current_average),
            'best_x': list(champion['x']) if champion else [0] * n,
            'best_products': list(champion['products']) if champion else [],
            'feasible_count': len(current_feasible),
            'population_size': len(ranked),
            'feasible_percent': round(feasible_ratio, 1),
            'constraints_ok': bool(champion and champion['feasible']),
        }
        history.append(generation_row)

        # Keep a compact, complete snapshot of the population for every
        # generation. Duplicate chromosomes are aggregated, but their count
        # is retained so the UI can size the marker accordingly.
        observed_by_chromosome = {}
        for chromosome, item in ranked:
            bit_string = ''.join(str(int(bit)) for bit in chromosome)
            if bit_string not in observed_by_chromosome:
                observed_by_chromosome[bit_string] = {
                    'x': [int(bit) for bit in chromosome],
                    'count': 0,
                }
            observed_by_chromosome[bit_string]['count'] += 1

        population_snapshots.append({
            'generation': generation_number,
            'best_x': list(generation_row['best_x']),
            'best_profit': _clean_number(generation_row['best_profit']),
            'population_size': len(ranked),
            'unique_chromosomes': len(observed_by_chromosome),
            'observed': list(observed_by_chromosome.values()),
        })

    ranked = evaluate_population(population)
    add_generation_row(0, ranked)

    for generation_number in range(1, generations + 1):
        ranked.sort(key=lambda pair: _ga_quality_key(pair[1]), reverse=True)
        next_population = [chromosome for chromosome, _ in ranked[:elite_count]]

        def tournament():
            tournament_size = min(3, len(ranked))
            contenders = rng.sample(ranked, tournament_size)
            contenders.sort(key=lambda pair: _ga_quality_key(pair[1]), reverse=True)
            return contenders[0][0]

        while len(next_population) < population_size:
            parent_a = tournament()
            parent_b = tournament()
            if n >= 2 and rng.random() < crossover_rate:
                child_a, child_b, split = _one_point_crossover(parent_a, parent_b, rng)
                if crossover_demo is None:
                    crossover_demo = {
                        'generation': generation_number,
                        'parent_a': list(parent_a),
                        'parent_b': list(parent_b),
                        'split': split,
                        'child_a': list(child_a),
                        'child_b': list(child_b),
                        'actual': True,
                    }
            else:
                child_a, child_b = tuple(parent_a), tuple(parent_b)

            for child in (child_a, child_b):
                if len(next_population) >= population_size:
                    break
                before_mutation = tuple(child)
                mutated, flipped = _mutate_chromosome(before_mutation, mutation_rate, rng)
                if flipped and mutation_demo is None:
                    mutation_demo = {
                        'generation': generation_number,
                        'before': list(before_mutation),
                        'after': list(mutated),
                        'flipped_indices': flipped,
                        'actual': True,
                    }
                next_population.append(mutated)

        population = next_population
        ranked = evaluate_population(population)
        add_generation_row(generation_number, ranked)

    # Always show both genetic operators. If the configured run did not trigger an
    # operator by chance (for example mutation rate is 0), provide an explicitly
    # labelled educational illustration which does not alter the calculated result.
    if crossover_demo is None:
        parent_a = tuple(best_feasible['x']) if best_feasible else zero
        parent_b = tuple(1 - bit for bit in parent_a)
        if n >= 2:
            child_a, child_b, split = _one_point_crossover(parent_a, parent_b, rng)
        else:
            split, child_a, child_b = 0, parent_a, parent_b
        crossover_demo = {
            'generation': None,
            'parent_a': list(parent_a),
            'parent_b': list(parent_b),
            'split': split,
            'child_a': list(child_a),
            'child_b': list(child_b),
            'actual': False,
        }
    if mutation_demo is None:
        before = list(crossover_demo['child_a'])
        if not before:
            before = list(zero)
        index = rng.randrange(len(before))
        after = before[:]
        after[index] = 1 - after[index]
        mutation_demo = {
            'generation': None,
            'before': before,
            'after': after,
            'flipped_indices': [index + 1],
            'actual': False,
        }

    # Keep a starting point (generation 0), then retain ONLY strict
    # improvements over the previously retained point. Every retained point
    # stores the full six-bit chromosome, not a reduced projection.
    improvement_points = []
    previous_saved_objective = None
    for row in history:
        objective = float(row['best_profit'])
        if previous_saved_objective is None or objective > previous_saved_objective:
            chromosome = [int(round(value)) for value in row['best_x']]
            improvement_points.append({
                'generation': int(row['generation']),
                'objective': objective,
                'x': chromosome,
            })
            previous_saved_objective = objective

    # Fixed 4x4x4 search cube: the pairwise binary encoding is bijective,
    # therefore every one of the 64 chromosomes occupies exactly one node.
    solution_space = []
    for chromosome in product((0, 1), repeat=n):
        item = evaluate(chromosome, products, budget, staff_limit, selected_constraints)
        bits = [int(bit) for bit in chromosome]
        solution_space.append({
            'x': bits,
            'cube': [2 * bits[0] + bits[1], 2 * bits[2] + bits[3], 2 * bits[4] + bits[5]],
            'bit_string': ''.join(str(bit) for bit in bits),
            'profit': _clean_number(item['profit']),
            'cost': _clean_number(item['cost']),
            'staff': _clean_number(item['staff']),
            'feasible': bool(item['feasible']),
            'reasons': list(item['reasons']),
            'products': list(item['products']),
        })

    return {
        'best': best_feasible,
        'checked': individual_evaluations,
        'population_size': population_size,
        'generations_count': generations,
        'feasible_count': history[-1]['feasible_count'] if history else 0,
        'history': history,
        'population_snapshots': population_snapshots,
        'solution_space': solution_space,
        'improvement_points': improvement_points,
        'crossover_demo': crossover_demo,
        'mutation_demo': mutation_demo,
        'parameters': {
            'population_size': population_size,
            'generations': generations,
            'crossover_rate': crossover_rate,
            'mutation_rate': mutation_rate,
            'elite_count': elite_count,
        },
        'method_name': 'Приближённый метод — генетический алгоритм',
        'selected_constraints': selected_constraints,
        'method_note': (
            'Используется бинарное кодирование: каждая хромосома состоит из шести генов 0/1. '
            'Отбор выполняется турнирным способом, скрещивание — одноточечное, мутация инвертирует отдельные биты. '
            'Элитизм переносит лучшие особи без изменений. Контроль ограничений реализован правилом приоритета допустимых решений: '
            'любая допустимая особь предпочтительнее недопустимой; среди недопустимых сравнивается нормированное нарушение условий. '
            'Генетический алгоритм является приближённым и не гарантирует глобальный оптимум.'
        ),
    }
