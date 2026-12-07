from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Calculation
from .views import _default_state, _upgrade_state


User = get_user_model()


class AccountWorkflowTests(TestCase):
    def test_upgrade_state_restores_missing_numeric_product_fields(self):
        old_state = {
            'products': [{'name': 'Переименованный проект', 'cost': 455}, {'name': 'Второй проект', 'profit': 3900}],
            'budget': 3600,
            'staff': 61,
            'constraints': [1, 4],
        }
        normalized = _upgrade_state(old_state)
        self.assertEqual(len(normalized['products']), 6)
        self.assertEqual(normalized['products'][0]['name'], 'Переименованный проект')
        self.assertEqual(normalized['products'][0]['cost'], 455)
        self.assertEqual(normalized['products'][0]['staff'], 6)
        self.assertEqual(normalized['products'][0]['profit'], 2000)
        self.assertEqual(normalized['products'][1]['cost'], 1100)
        self.assertEqual(normalized['products'][1]['staff'], 18)
        self.assertEqual(normalized['products'][1]['profit'], 3900)

    def test_older_autosave_revision_is_ignored(self):
        user = User.objects.create_user(username='revisionworker', password='Strong-pass-4821')
        self.client.force_login(user)
        state = _default_state()
        state['products'][0]['cost'] = 999
        calculation = Calculation.objects.create(
            owner=user, title='Проверка версии', method=Calculation.METHOD_EXACT,
            state=state, autosave_revision=500,
        )
        response = self.client.post(reverse('calculation_autosave', args=[calculation.pk]), {
            'client_revision': '499', 'title': 'Старая версия',
            'name_0': 'П1', 'cost_0': '100', 'staff_0': '1', 'profit_0': '1000',
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ignored_as_older'])
        calculation.refresh_from_db()
        self.assertEqual(calculation.title, 'Проверка версии')
        self.assertEqual(calculation.state['products'][0]['cost'], 999)

    def test_health_endpoint_returns_ok(self):
        response = self.client.get(reverse('health_check'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')

    def test_public_registration_creates_regular_user_and_logs_in(self):
        response = self.client.post(reverse('register'), {
            'username': 'worker_a',
            'password1': 'Strong-pass-4821',
            'password2': 'Strong-pass-4821',
        })
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='worker_a')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_calculations_are_private_between_users(self):
        owner = User.objects.create_user(username='owner', password='Strong-pass-4821')
        other = User.objects.create_user(username='other', password='Strong-pass-4821')
        calculation = Calculation.objects.create(
            owner=owner, title='Личный расчёт', method=Calculation.METHOD_EXACT, state=_default_state()
        )
        self.client.force_login(other)
        response = self.client.get(reverse('calculation_page', args=[calculation.pk]))
        self.assertEqual(response.status_code, 404)

    def test_autosave_persists_state_and_clears_outdated_result(self):
        user = User.objects.create_user(username='worker', password='Strong-pass-4821')
        self.client.force_login(user)
        calculation = Calculation.objects.create(
            owner=user, title='Мой расчёт', method=Calculation.METHOD_EXACT,
            state=_default_state(), result={'best': {'profit': 123}}, status=Calculation.STATUS_SOLVED,
        )
        payload = {
            'title': 'Обновлённый расчёт',
            'name_0': 'Проект Альфа', 'cost_0': '450', 'staff_0': '7', 'profit_0': '2500',
            'budget': '3600', 'staff_limit': '62', 'constraints': ['1', '4'],
            'population_size': '40', 'generations': '60', 'crossover_rate': '0.85',
            'mutation_rate': '0.08', 'elite_count': '2',
        }
        response = self.client.post(reverse('calculation_autosave', args=[calculation.pk]), payload)
        self.assertEqual(response.status_code, 200)
        calculation.refresh_from_db()
        self.assertEqual(calculation.title, 'Обновлённый расчёт')
        self.assertEqual(calculation.state['products'][0]['name'], 'Проект Альфа')
        self.assertEqual(calculation.state['constraints'], [1, 4])
        self.assertIsNone(calculation.result)
        self.assertEqual(calculation.status, Calculation.STATUS_DRAFT)

    def test_title_only_autosave_preserves_previous_result(self):
        user = User.objects.create_user(username='titleworker', password='Strong-pass-4821')
        self.client.force_login(user)
        calculation = Calculation.objects.create(
            owner=user, title='Старое название', method=Calculation.METHOD_EXACT,
            state=_default_state(), result={'best': {'profit': 4321}}, status=Calculation.STATUS_SOLVED,
        )
        payload = {
            'title': 'Новое название',
            'name_0': 'П1', 'cost_0': '400', 'staff_0': '6', 'profit_0': '2000',
            'name_1': 'П2', 'cost_1': '1100', 'staff_1': '18', 'profit_1': '3600',
            'name_2': 'П3', 'cost_2': '940', 'staff_2': '20', 'profit_2': '4000',
            'name_3': 'П4', 'cost_3': '760', 'staff_3': '16', 'profit_3': '3000',
            'name_4': 'П5', 'cost_4': '1260', 'staff_4': '28', 'profit_4': '4400',
            'name_5': 'П6', 'cost_5': '1800', 'staff_5': '34', 'profit_5': '6200',
            'budget': '3500', 'staff_limit': '60', 'constraints': ['1'],
            'population_size': '40', 'generations': '60', 'crossover_rate': '0.85',
            'mutation_rate': '0.08', 'elite_count': '2',
        }
        response = self.client.post(reverse('calculation_autosave', args=[calculation.pk]), payload)
        self.assertEqual(response.status_code, 200)
        calculation.refresh_from_db()
        self.assertEqual(calculation.title, 'Новое название')
        self.assertEqual(calculation.result['best']['profit'], 4321)
        self.assertEqual(calculation.status, Calculation.STATUS_SOLVED)

    def test_saved_result_is_not_recomputed_on_page_refresh(self):
        user = User.objects.create_user(username='worker2', password='Strong-pass-4821')
        self.client.force_login(user)
        calculation = Calculation.objects.create(
            owner=user, title='Уже решено', method=Calculation.METHOD_EXACT,
            state=_default_state(), result={'best': {'profit': 7777, 'x': [1, 0, 0, 0, 0, 0], 'products': ['П1'], 'cost': 400, 'staff': 6}, 'trace': [], 'checked': 1, 'feasible_count': 1},
            status=Calculation.STATUS_SOLVED,
        )
        response = self.client.get(reverse('calculation_page', args=[calculation.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '7777')
        self.assertEqual(Calculation.objects.get(pk=calculation.pk).result['best']['profit'], 7777)
