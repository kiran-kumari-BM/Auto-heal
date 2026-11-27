from app.monitoring.policy_engine import RecoveryPolicyEngine


def test_rejects_unapproved_action():
    engine = RecoveryPolicyEngine()

    result = engine.evaluate(
        session=None,
        container_id="invalid-container",
        requested_action="execute_shell_command",
    )

    assert result["allowed"] is False
    assert "allowlist" in result["reason"]


def test_rejects_unknown_action():
    engine = RecoveryPolicyEngine()

    result = engine.evaluate(
        session=None,
        container_id="invalid-container",
        requested_action="delete_container",
    )

    assert result["allowed"] is False