import unittest
from unittest.mock import patch

from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.dependencies import CurrentUser
from app.models.schemas import RegisterRequest
from app.services import auth_service, user_service


class FakeCursor:
    def __init__(self):
        self.executions = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        self.executions.append((query, params))

    def fetchone(self):
        return {"id": 4}


class FakeConnection:
    def __init__(self):
        self.cursor_instance = FakeCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.cursor_instance

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def register_request(role):
    return RegisterRequest(
        full_name="Test Account",
        username="test.account",
        email="test.account@example.test",
        password="secure-test-password",
        confirm_password="secure-test-password",
        role=role,
    )


class PublicRegistrationTests(unittest.TestCase):
    def register(self, role):
        conn = FakeConnection()
        with (
            patch.object(auth_service.user_repo, "create_user", return_value=42) as create_user,
            patch.object(auth_service, "hash_password", return_value="hashed"),
            patch.object(auth_service.audit_service, "log") as audit_log,
        ):
            result = auth_service.register(conn, register_request(role), "127.0.0.1")
        return conn, create_user, audit_log, result

    def test_analyst_registration_is_active(self):
        conn, create_user, audit_log, result = self.register("security_analyst")

        self.assertEqual(create_user.call_args.kwargs["status"], "active")
        self.assertEqual(conn.cursor_instance.executions[0][1], ("security_analyst",))
        self.assertFalse(result["requires_approval"])
        self.assertEqual(result["status"], "active")
        self.assertTrue(conn.committed)
        self.assertEqual(audit_log.call_args.kwargs["details"]["assigned_roles"], ["security_analyst"])

    def test_privileged_roles_are_inactive_pending_admin_approval(self):
        for role in ("administrator", "team_lead"):
            with self.subTest(role=role):
                conn, create_user, audit_log, result = self.register(role)

                self.assertEqual(create_user.call_args.kwargs["status"], "inactive")
                self.assertEqual(conn.cursor_instance.executions[0][1], (role,))
                self.assertTrue(result["requires_approval"])
                self.assertEqual(result["status"], "inactive")
                self.assertTrue(conn.committed)
                self.assertTrue(audit_log.call_args.kwargs["details"]["approval_required"])

    def test_registration_rejects_unrecognized_roles(self):
        with self.assertRaises(ValidationError):
            register_request("superuser")

    def test_pending_privileged_accounts_cannot_log_in(self):
        for role in ("administrator", "team_lead"):
            with self.subTest(role=role):
                conn = FakeConnection()
                user = {
                    "id": 42,
                    "username": "test.account",
                    "email": "test.account@example.test",
                    "full_name": "Test Account",
                    "password_hash": "hashed",
                    "status": "inactive",
                }
                with (
                    patch.object(auth_service, "is_rate_limited", return_value=False),
                    patch.object(auth_service.user_repo, "find_by_identifier", return_value=user),
                    patch.object(auth_service, "verify_password", return_value=True),
                    patch.object(auth_service, "record_attempt"),
                    patch.object(auth_service.user_repo, "get_user_auth_profile") as get_profile,
                    patch.object(auth_service, "_issue_tokens") as issue_tokens,
                    patch.object(auth_service.audit_service, "log") as audit_log,
                ):
                    with self.assertRaises(HTTPException) as raised:
                        auth_service.login(
                            conn,
                            "test.account",
                            "secure-test-password",
                            role,
                            "127.0.0.1",
                            Response(),
                        )

                self.assertEqual(raised.exception.status_code, 403)
                self.assertFalse(get_profile.called)
                self.assertFalse(issue_tokens.called)
                self.assertEqual(audit_log.call_args.kwargs["details"]["reason"], "account_inactive")

    def test_activated_accounts_can_log_in_with_the_assigned_role(self):
        for role in ("administrator", "team_lead", "security_analyst"):
            with self.subTest(role=role):
                conn = FakeConnection()
                user = {
                    "id": 42,
                    "username": "test.account",
                    "email": "test.account@example.test",
                    "full_name": "Test Account",
                    "password_hash": "hashed",
                    "status": "active",
                }
                profile = {"roles": [role], "permissions": []}
                with (
                    patch.object(auth_service, "is_rate_limited", return_value=False),
                    patch.object(auth_service.user_repo, "find_by_identifier", return_value=user),
                    patch.object(auth_service, "verify_password", return_value=True),
                    patch.object(auth_service.user_repo, "get_user_auth_profile", return_value=profile),
                    patch.object(auth_service, "_issue_tokens", return_value=("access", "refresh")),
                    patch.object(auth_service, "_set_refresh_cookie"),
                    patch.object(auth_service, "reset_attempts"),
                    patch.object(auth_service.audit_service, "log"),
                ):
                    result = auth_service.login(
                        conn,
                        "test.account",
                        "secure-test-password",
                        role,
                        "127.0.0.1",
                        Response(),
                    )

                self.assertEqual(result["user"]["roles"], [role])
                self.assertEqual(result["access_token"], "access")


class TeamLeadApprovalTests(unittest.TestCase):
    def setUp(self):
        self.actor = CurrentUser(1, "admin", "", "", "active", ["administrator"], set())

    def test_team_lead_activation_assigns_team_before_account_is_enabled(self):
        conn = FakeConnection()
        with (
            patch.object(user_service.user_repo, "user_exists", return_value=True),
            patch.object(user_service.user_repo, "get_user_roles", return_value=[{"role_name": "team_lead"}]),
            patch.object(user_service.team_repo, "get_team", return_value={"lead_user_id": None}),
            patch.object(user_service.team_repo, "assign_team_lead", return_value=True) as assign_lead,
            patch.object(user_service.team_repo, "add_member", return_value=True) as add_member,
            patch.object(user_service.user_repo, "set_user_status") as set_status,
            patch.object(user_service, "get_user", return_value={"id": 42}) as get_user,
            patch.object(user_service.audit_service, "log") as audit_log,
        ):
            result = user_service.set_status(conn, 42, "active", self.actor, "127.0.0.1", team_id=7)

        assign_lead.assert_called_once_with(conn, 7, 42)
        add_member.assert_called_once_with(conn, 7, 42)
        set_status.assert_called_once_with(conn, 42, "active")
        self.assertTrue(conn.committed)
        self.assertEqual(result, {"id": 42})
        actions = [call.kwargs["action"] for call in audit_log.call_args_list]
        self.assertIn("team.lead_assign", actions)
        self.assertIn("team.member_add", actions)
        self.assertIn("user.activate", actions)
        get_user.assert_called_once_with(conn, 42)

    def test_team_lead_cannot_be_activated_without_a_team(self):
        conn = FakeConnection()
        with (
            patch.object(user_service.user_repo, "user_exists", return_value=True),
            patch.object(user_service.user_repo, "get_user_roles", return_value=[{"role_name": "team_lead"}]),
            patch.object(user_service.user_repo, "set_user_status") as set_status,
        ):
            with self.assertRaises(HTTPException) as raised:
                user_service.set_status(conn, 42, "active", self.actor, "127.0.0.1")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertFalse(set_status.called)

    def test_team_lead_cannot_be_assigned_to_a_team_with_another_lead(self):
        conn = FakeConnection()
        with (
            patch.object(user_service.user_repo, "user_exists", return_value=True),
            patch.object(user_service.user_repo, "get_user_roles", return_value=[{"role_name": "team_lead"}]),
            patch.object(user_service.team_repo, "get_team", return_value={"lead_user_id": 99}),
            patch.object(user_service.user_repo, "set_user_status") as set_status,
        ):
            with self.assertRaises(HTTPException) as raised:
                user_service.set_status(conn, 42, "active", self.actor, "127.0.0.1", team_id=7)

        self.assertEqual(raised.exception.status_code, 409)
        self.assertFalse(set_status.called)


if __name__ == "__main__":
    unittest.main()
