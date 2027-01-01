"""Tests for the generated OpenAPI document and API documentation pages."""

import re
from http import HTTPStatus

from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse


class OpenApiSchemaTests(TestCase):
    def test_schema_documents_public_and_internal_http_apis(self):
        response = self.client.get(reverse("api-schema"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        schema = response.json()
        self.assertEqual(schema["openapi"], "3.1.0")
        self.assertIn("/api/v1/agents/", schema["paths"])
        self.assertIn("/api/v1/capabilities/", schema["paths"])
        self.assertIn("/api/v1/chat/messages/{message_id}/", schema["paths"])
        self.assertIn("/api/v1/projects/{project_id}/memory/", schema["paths"])
        self.assertIn("/api/v1/projects/{project_id}/memory/search/", schema["paths"])
        self.assertIn(
            "/api/internal/v1/worker/steps/{step_id}/events/",
            schema["paths"],
        )
        self.assertNotIn("/admin/", schema["paths"])

    def test_schema_documents_every_application_http_method(self):
        def collect_routes(patterns, prefix=""):
            routes = {}
            for pattern in patterns:
                route = prefix + str(pattern.pattern)
                if isinstance(pattern, URLResolver):
                    nested = collect_routes(pattern.url_patterns, route)
                    for path, methods in nested.items():
                        routes.setdefault(path, set()).update(methods)
                elif isinstance(pattern, URLPattern) and not route.startswith("admin/"):
                    path = re.sub(r"<(?:[^:>]+:)?([^>]+)>", r"{\1}", f"/{route}")
                    if path in {"/api/schema/", "/api/docs/", "/api/redoc/"}:
                        continue
                    methods = set()
                    view = pattern.callback
                    while view is not None:
                        if view.__closure__:
                            values = dict(
                                zip(
                                    view.__code__.co_freevars,
                                    (cell.cell_contents for cell in view.__closure__),
                                    strict=True,
                                )
                            )
                            methods.update(values.get("request_method_list", ()))
                        view = getattr(view, "__wrapped__", None)
                    routes.setdefault(path, set()).update(method.lower() for method in methods)
            return routes

        schema = self.client.get(reverse("api-schema")).json()
        schema_operations = {path: set(operations) for path, operations in schema["paths"].items()}
        application_operations = collect_routes(get_resolver().url_patterns)

        self.assertDictEqual(schema_operations, application_operations)

    def test_schema_describes_employee_token_security(self):
        schema = self.client.get(reverse("api-schema")).json()
        capabilities = schema["paths"]["/api/v1/capabilities/"]["get"]
        chat = schema["paths"]["/api/v1/chat/messages/"]["post"]

        self.assertEqual(capabilities["security"], [{"employeeToken": []}])
        self.assertEqual(
            chat["security"],
            [{"sessionCookie": []}, {"employeeToken": []}],
        )
        self.assertIn("employeeToken", schema["components"]["securitySchemes"])

    def test_swagger_and_redoc_pages_reference_schema(self):
        for route_name, script_marker in (
            ("api-docs", "SwaggerUIBundle"),
            ("api-redoc", "<redoc spec-url"),
        ):
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, HTTPStatus.OK)
                self.assertContains(response, "/api/schema/")
                self.assertContains(response, script_marker)
