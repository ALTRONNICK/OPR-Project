from django.conf import settings
from django.db import models


class Calculation(models.Model):
    """A personal optimization task owned by one authenticated user."""

    METHOD_EXACT = 'exact'
    METHOD_GENETIC = 'genetic'
    METHOD_CHOICES = [
        (METHOD_EXACT, 'Точный метод — симплекс-метод'),
        (METHOD_GENETIC, 'Приближённый метод — генетический алгоритм'),
    ]

    STATUS_DRAFT = 'draft'
    STATUS_SOLVED = 'solved'
    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Черновик'),
        (STATUS_SOLVED, 'Решён'),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='optimization_calculations',
    )
    title = models.CharField(max_length=160, verbose_name='Название расчёта')
    method = models.CharField(max_length=16, choices=METHOD_CHOICES)
    state = models.JSONField(default=dict)
    result = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    autosave_revision = models.BigIntegerField(default=0)

    class Meta:
        ordering = ['-updated_at', '-id']
        verbose_name = 'Расчёт'
        verbose_name_plural = 'Расчёты'

    def __str__(self):
        return f'{self.title} ({self.get_method_display()})'
