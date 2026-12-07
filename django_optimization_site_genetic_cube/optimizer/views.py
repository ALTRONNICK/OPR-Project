import json
import logging
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.http import JsonResponse
from django.db import connection, DatabaseError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import Calculation
from .solver import (
    DEFAULT_BUDGET,
    DEFAULT_GENERATIONS,
    DEFAULT_POPULATION_SIZE,
    DEFAULT_CROSSOVER_RATE,
    DEFAULT_MUTATION_RATE,
    DEFAULT_ELITE_COUNT,
    DEFAULT_PRODUCTS,
    DEFAULT_STAFF,
    CONSTRAINTS,
    exact_solve,
    genetic_algorithm_solve,
)

logger = logging.getLogger(__name__)


class RegistrationForm(UserCreationForm):
    """Public registration without email recovery or role selection."""

    class Meta(UserCreationForm.Meta):
        fields = ('username',)


def _default_state():
    return {
        'products': [dict(p) for p in DEFAULT_PRODUCTS],
        'budget': DEFAULT_BUDGET,
        'staff': DEFAULT_STAFF,
        'constraints': [1],
        'population_size': DEFAULT_POPULATION_SIZE,
        'generations': DEFAULT_GENERATIONS,
        'crossover_rate': DEFAULT_CROSSOVER_RATE,
        'mutation_rate': DEFAULT_MUTATION_RATE,
        'elite_count': DEFAULT_ELITE_COUNT,
    }


def _upgrade_state(state):
    """Normalize saved state and restore missing fields in each product."""
    state = dict(state or {})
    if 'constraints' not in state:
        variant = int(state.get('variant', 1) or 1)
        state['constraints'] = [1] if variant == 1 else list(range(1, min(variant, 5) + 1))
    state.pop('variant', None)
    defaults = _default_state()
    for key, value in defaults.items():
        if key != 'products':
            state.setdefault(key, value)

    saved_products = state.get('products')
    if not isinstance(saved_products, list):
        saved_products = []
    normalized = []
    for index, default_product in enumerate(defaults['products']):
        saved = saved_products[index] if index < len(saved_products) else {}
        if not isinstance(saved, dict):
            saved = {}
        product = dict(default_product)
        product['name'] = str(saved.get('name', default_product['name'])).strip()[:80] or default_product['name']
        for field in ('cost', 'staff', 'profit'):
            value = _parse_float(saved.get(field, default_product[field]), default_product[field])
            if field in ('cost', 'staff'):
                value = max(0, value)
            product[field] = int(value) if float(value).is_integer() else value
        normalized.append(product)
    state['products'] = normalized
    return state


def _parse_float(value, default):
    try:
        number = float(str(value).replace(',', '.'))
        if not (float('-inf') < number < float('inf')):
            return default
        return number
    except (TypeError, ValueError):
        return default


def _parse_int(value, default, minimum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None:
        result = max(minimum, result)
    return result


def _collect_form(request, current_state):
    defaults = _upgrade_state(current_state)
    products = []
    for i, default in enumerate(defaults['products']):
        products.append({
            'name': (request.POST.get(f'name_{i}') or default['name']).strip()[:80] or default['name'],
            'cost': max(0, _parse_float(request.POST.get(f'cost_{i}'), default['cost'])),
            'staff': max(0, _parse_float(request.POST.get(f'staff_{i}'), default['staff'])),
            'profit': _parse_float(request.POST.get(f'profit_{i}'), default['profit']),
        })
    selected = sorted({
        int(value) for value in request.POST.getlist('constraints')
        if value.isdigit() and int(value) in CONSTRAINTS
    })
    state = {
        'products': products,
        'budget': max(0, _parse_float(request.POST.get('budget'), defaults['budget'])),
        'staff': max(0, _parse_float(request.POST.get('staff_limit'), defaults['staff'])),
        'constraints': selected,
        'population_size': min(200, max(4, _parse_int(request.POST.get('population_size'), defaults['population_size'], 4))),
        'generations': min(500, max(1, _parse_int(request.POST.get('generations'), defaults['generations'], 1))),
        'crossover_rate': max(0.0, min(1.0, _parse_float(request.POST.get('crossover_rate'), defaults['crossover_rate']))),
        'mutation_rate': max(0.0, min(1.0, _parse_float(request.POST.get('mutation_rate'), defaults['mutation_rate']))),
        'elite_count': max(1, min(199, _parse_int(request.POST.get('elite_count'), defaults['elite_count'], 1))),
    }
    state['elite_count'] = min(state['elite_count'], state['population_size'] - 1)
    return state


def _solve(calculation, state):
    if calculation.method == Calculation.METHOD_EXACT:
        return exact_solve(state['products'], state['budget'], state['staff'], state['constraints'])
    return genetic_algorithm_solve(
        state['products'], state['budget'], state['staff'], state['constraints'],
        population_size=state['population_size'],
        generations=state['generations'],
        crossover_rate=state['crossover_rate'],
        mutation_rate=state['mutation_rate'],
        elite_count=state['elite_count'],
    )


@never_cache
def home(request):
    if not request.user.is_authenticated:
        return redirect('login')
    calculations = Calculation.objects.filter(owner=request.user)
    return render(request, 'optimizer/home.html', {
        'calculations': calculations,
        'total_count': calculations.count(),
        'solved_count': calculations.filter(status=Calculation.STATUS_SOLVED).count(),
        'draft_count': calculations.filter(status=Calculation.STATUS_DRAFT).count(),
    })


def sign_in(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        messages.success(request, f'Вы вошли в систему. Здравствуйте, {request.user.username}!')
        next_url = request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
            return redirect(next_url)
        return redirect('home')
    return render(request, 'registration/login.html', {'form': form})


def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Регистрация завершена. Ваше рабочее пространство готово.')
        return redirect('home')
    return render(request, 'registration/register.html', {'form': form})


@require_POST
def sign_out(request):
    logout(request)
    messages.info(request, 'Вы вышли из системы.')
    return redirect('login')


@never_cache
@login_required
def calculation_create(request, method):
    if method not in (Calculation.METHOD_EXACT, Calculation.METHOD_GENETIC):
        return redirect('home')
    if request.method != 'POST':
        return redirect('home')
    default_title = 'Расчёт — ' + timezone.localtime().strftime('%d.%m.%Y %H:%M')
    title = (request.POST.get('title') or '').strip()[:160] or default_title
    calculation = Calculation.objects.create(
        owner=request.user,
        title=title,
        method=method,
        state=_default_state(),
    )
    return redirect('calculation_page', pk=calculation.pk)


@never_cache
@login_required
def calculation_page(request, pk):
    calculation = get_object_or_404(Calculation, pk=pk, owner=request.user)
    method = calculation.method
    calculation_error = None

    if request.method == 'POST':
        action = request.POST.get('action', 'solve')
        if action == 'reset':
            calculation.state = _default_state()
            calculation.result = None
            calculation.status = Calculation.STATUS_DRAFT
            calculation.last_run_at = None
            posted_revision = _parse_int(request.POST.get('client_revision'), calculation.autosave_revision, minimum=0)
            calculation.autosave_revision = max(calculation.autosave_revision, posted_revision)
            calculation.save(update_fields=['state', 'result', 'status', 'last_run_at', 'updated_at', 'autosave_revision'])
            messages.success(request, 'Исходные данные варианта №21 восстановлены.')
            return redirect('calculation_page', pk=calculation.pk)

        previous_state = _upgrade_state(calculation.state)
        calculation.state = _collect_form(request, previous_state)
        posted_revision = _parse_int(request.POST.get('client_revision'), calculation.autosave_revision, minimum=0)
        calculation.autosave_revision = max(calculation.autosave_revision, posted_revision)
        new_title = (request.POST.get('title') or calculation.title).strip()
        if new_title:
            calculation.title = new_title[:160]
        if action == 'save':
            if calculation.state != previous_state:
                calculation.result = None
                calculation.status = Calculation.STATUS_DRAFT
            calculation.save(update_fields=['title', 'state', 'result', 'status', 'updated_at', 'autosave_revision'])
            messages.success(request, 'Параметры расчёта сохранены. Можно вернуться к нему позже.')
            return redirect('calculation_page', pk=calculation.pk)

        try:
            result = _solve(calculation, calculation.state)
            # JSONField must contain JSON-native values. This also catches accidental NaN values.
            calculation.result = json.loads(json.dumps(result, ensure_ascii=False, allow_nan=False))
            calculation.status = Calculation.STATUS_SOLVED
            calculation.last_run_at = timezone.now()
            calculation.save(update_fields=['title', 'state', 'result', 'status', 'last_run_at', 'updated_at', 'autosave_revision'])
            messages.success(request, 'Расчёт выполнен и сохранён в вашем рабочем пространстве.')
            return redirect('calculation_page', pk=calculation.pk)
        except Exception as exc:
            logger.exception('Optimization calculation failed: calculation=%s method=%s', calculation.pk, method)
            calculation.result = None
            calculation.status = Calculation.STATUS_DRAFT
            calculation.save(update_fields=['title', 'state', 'result', 'status', 'updated_at', 'autosave_revision'])
            calculation_error = str(exc) if settings.DEBUG else 'Не удалось выполнить расчёт. Проверьте исходные данные и попробуйте ещё раз.'

    original_state = calculation.state or {}
    state = _upgrade_state(original_state)
    if state != original_state:
        calculation.state = state
        calculation.save(update_fields=['state', 'updated_at'])
    result = calculation.result
    is_exact = method == 'exact'
    context = {
        'calculation': calculation,
        'method': method,
        'method_title': 'Точный метод — симплекс-метод' if is_exact else 'Приближённый метод — генетический алгоритм',
        'method_short': 'Симплекс-метод + ветвление' if is_exact else 'Бинарный генетический алгоритм',
        'constraints': CONSTRAINTS,
        'selected_constraint_labels': [CONSTRAINTS[i] for i in state['constraints']],
        'state': state,
        'result': result,
        'calculation_error': calculation_error,
        'trace_json': result['trace'] if result and is_exact else [],
        'history_json': result['history'] if result and not is_exact else [],
        'improvement_points_json': result['improvement_points'] if result and not is_exact else [],
        'population_snapshots_json': result['population_snapshots'] if result and not is_exact else [],
        'solution_space_json': result['solution_space'] if result and not is_exact else [],
        'product_names_json': [p['name'] for p in state['products']],
    }
    return render(request, 'optimizer/method.html', context)


@never_cache
@login_required
@require_POST
def calculation_autosave(request, pk):
    """Persist edits, discarding out-of-order autosave requests."""
    incoming_revision = _parse_int(request.POST.get('client_revision'), 0, minimum=0)
    with transaction.atomic():
        calculation = get_object_or_404(
            Calculation.objects.select_for_update(), pk=pk, owner=request.user
        )
        if incoming_revision and incoming_revision < calculation.autosave_revision:
            return JsonResponse({
                'ok': True,
                'ignored_as_older': True,
                'state_changed': False,
                'saved_at': timezone.localtime().strftime('%H:%M:%S'),
            })
        previous_state = _upgrade_state(calculation.state)
        new_state = _collect_form(request, previous_state)
        new_title = (request.POST.get('title') or calculation.title).strip()
        if new_title:
            calculation.title = new_title[:160]
        calculation.state = new_state
        state_changed = new_state != previous_state
        if incoming_revision:
            calculation.autosave_revision = max(calculation.autosave_revision, incoming_revision)
        update_fields = ['title', 'state', 'updated_at', 'autosave_revision']
        if state_changed:
            calculation.result = None
            calculation.status = Calculation.STATUS_DRAFT
            update_fields.extend(['result', 'status'])
        calculation.save(update_fields=update_fields)
    return JsonResponse({
        'ok': True,
        'state_changed': state_changed,
        'saved_at': timezone.localtime().strftime('%H:%M:%S'),
        'revision': calculation.autosave_revision,
    })


def health_check(request):
    """Lightweight readiness endpoint for the hosting provider."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        return JsonResponse({'status': 'ok'})
    except DatabaseError:
        logger.exception('Health check database query failed')
        return JsonResponse({'status': 'database_unavailable'}, status=503)


@never_cache
@login_required
@require_POST
def calculation_delete(request, pk):
    calculation = get_object_or_404(Calculation, pk=pk, owner=request.user)
    title = calculation.title
    calculation.delete()
    messages.success(request, f'Расчёт «{title}» удалён.')
    return redirect('home')
