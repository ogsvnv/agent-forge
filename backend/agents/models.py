"""Persistent profiles for AI employees shown in the office."""

from django.db import models


class AgentProfile(models.Model):
    """An AI employee and their fixed place in the office."""

    slug = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    initials = models.CharField(max_length=4)
    role = models.CharField(max_length=100)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("sort_order", "name")
        verbose_name = "AI-сотрудник"
        verbose_name_plural = "AI-сотрудники"

    def __str__(self) -> str:
        return f"{self.name} — {self.role}"
