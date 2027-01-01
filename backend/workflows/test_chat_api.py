"""Tests for the office chat message endpoints."""

import json
import uuid
from http import HTTPStatus

from agents.models import AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from workflows.models import ChatMessage


class ChatMessageApiTests(TestCase):
    def setUp(self):
        self.author = get_user_model().objects.create_user(username="author")
        self.other = get_user_model().objects.create_user(username="other")
        self.create_url = reverse("chat-message-create")
        self.client.force_login(self.author)

    def detail_url(self, message):
        return reverse("chat-message-detail", args=(message.pk,))

    def post(self, payload):
        return self.client.post(
            self.create_url, data=json.dumps(payload), content_type="application/json"
        )

    def test_create_message(self):
        response = self.post({"text": "  Привет, офис!  "})

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        message = response.json()["message"]
        self.assertEqual(message["author"], "author")
        self.assertEqual(message["text"], "Привет, офис!")
        self.assertFalse(message["is_edited"])
        self.assertEqual(ChatMessage.objects.count(), 1)

    def test_create_requires_login(self):
        self.client.logout()

        response = self.post({"text": "Привет!"})

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_create_rejects_empty_and_too_long_text(self):
        for payload in ({}, {"text": "   "}, {"text": "x" * 4001}, {"text": 42}):
            with self.subTest(payload=payload):
                response = self.post(payload)
                self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_create_rejects_malformed_json(self):
        response = self.client.post(
            self.create_url, data="{broken", content_type="application/json"
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_edit_own_message_marks_it_edited(self):
        message = ChatMessage.objects.create(author=self.author, text="Черновик")

        response = self.client.patch(
            self.detail_url(message),
            data=json.dumps({"text": "Исправлено"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        message.refresh_from_db()
        self.assertEqual(message.text, "Исправлено")
        self.assertTrue(message.is_edited)

    def test_edit_rejects_empty_text(self):
        message = ChatMessage.objects.create(author=self.author, text="Черновик")

        response = self.client.patch(
            self.detail_url(message),
            data=json.dumps({"text": "  "}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        message.refresh_from_db()
        self.assertEqual(message.text, "Черновик")

    def test_edit_other_users_message_is_forbidden(self):
        message = ChatMessage.objects.create(author=self.other, text="Чужое")

        response = self.client.patch(
            self.detail_url(message),
            data=json.dumps({"text": "Подменено"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        message.refresh_from_db()
        self.assertEqual(message.text, "Чужое")

    def test_edit_missing_message_returns_404(self):
        response = self.client.patch(
            reverse("chat-message-detail", args=(uuid.uuid4(),)),
            data=json.dumps({"text": "Нет"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_delete_own_message(self):
        message = ChatMessage.objects.create(author=self.author, text="Удалить")

        response = self.client.delete(self.detail_url(message))

        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        self.assertFalse(ChatMessage.objects.filter(pk=message.pk).exists())

    def test_delete_other_users_message_is_forbidden(self):
        message = ChatMessage.objects.create(author=self.other, text="Чужое")

        response = self.client.delete(self.detail_url(message))

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        self.assertTrue(ChatMessage.objects.filter(pk=message.pk).exists())

    def test_delete_requires_login(self):
        message = ChatMessage.objects.create(author=self.author, text="Своё")
        self.client.logout()

        response = self.client.delete(self.detail_url(message))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertTrue(ChatMessage.objects.filter(pk=message.pk).exists())

    def test_create_with_agent_token(self):
        agent_user = get_user_model().objects.create_user(username="employee")
        AgentProfile.objects.create(
            slug="employee",
            name="Михаил",
            initials="М",
            role="Разработчик",
            user=agent_user,
            chat_api_token="agent-token-123",
            api_access_enabled=True,
        )
        self.client.logout()

        response = self.client.post(
            self.create_url,
            data=json.dumps({"text": "Ветка создана"}),
            content_type="application/json",
            headers={"Authorization": "Token agent-token-123"},
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        self.assertEqual(response.json()["message"]["author"], "employee")

    def test_create_with_disabled_agent_token_is_unauthorized(self):
        agent_user = get_user_model().objects.create_user(username="disabled-employee")
        AgentProfile.objects.create(
            slug="disabled-employee",
            name="Михаил",
            initials="М",
            role="Разработчик",
            user=agent_user,
            chat_api_token="disabled-token",
            api_access_enabled=False,
        )
        self.client.logout()

        response = self.client.post(
            self.create_url,
            data=json.dumps({"text": "Не должно отправиться"}),
            content_type="application/json",
            headers={"Authorization": "Token disabled-token"},
        )

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_create_with_unknown_token_is_unauthorized(self):
        self.client.logout()

        response = self.client.post(
            self.create_url,
            data=json.dumps({"text": "Привет!"}),
            content_type="application/json",
            headers={"Authorization": "Token wrong-token"},
        )

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertEqual(ChatMessage.objects.count(), 0)
