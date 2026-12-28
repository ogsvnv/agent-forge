"""Workflow and office API routes."""

from django.urls import path

from workflows.api import office_summary
from workflows.chat_api import chat_message_create, chat_message_detail

urlpatterns = [
    path("office/", office_summary, name="office-summary"),
    path("chat/messages/", chat_message_create, name="chat-message-create"),
    path(
        "chat/messages/<uuid:message_id>/",
        chat_message_detail,
        name="chat-message-detail",
    ),
]
