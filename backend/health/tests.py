"""Tests for the backend health endpoint."""

from http import HTTPStatus
from unittest.mock import patch

import redis
from django.test import TestCase
from django.urls import reverse


class HealthcheckTests(TestCase):
    """Verify API readiness reporting."""

    @patch("health.views.redis.Redis.from_url")
    def test_returns_ok_when_database_and_redis_are_available(self, redis_factory):
        redis_factory.return_value.__enter__.return_value = redis_factory.return_value
        redis_factory.return_value.ping.return_value = True

        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["status"], "ok")
        self.assertTrue(all(response.json()["components"].values()))

    @patch("health.views.redis.Redis.from_url")
    def test_returns_service_unavailable_when_redis_is_down(self, redis_factory):
        redis_factory.side_effect = redis.ConnectionError("Redis unavailable")

        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, HTTPStatus.SERVICE_UNAVAILABLE)
        self.assertEqual(response.json()["status"], "degraded")
        self.assertFalse(response.json()["components"]["redis"])
