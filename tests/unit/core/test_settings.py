import os

import pytest

from voltex_devora.core.configuration import load_settings
from voltex_devora.core.exceptions import ConfigurationError


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.upper().startswith("DEVORA_"):
            monkeypatch.delenv(name)


def test_defaults() -> None:
    settings = load_settings()
    assert settings.environment == "development"
    assert settings.max_retries == 3
    assert settings.model_api_key is None


def test_values_come_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVORA_MAX_CONCURRENT_TASKS", "8")
    assert load_settings().max_concurrent_tasks == 8


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DEVORA_MAX_CONCURRENT_TASKS", "0"),
        ("DEVORA_MAX_RETRIES", "11"),
        ("DEVORA_LOG_LEVEL", "loud"),
        ("DEVORA_MODEL_API_KEY", "  "),
        ("DEVORA_ENVIRONMENT", "production"),
        ("DEVORA_MAX_RETRY", "2"),
    ],
)
def test_invalid_configuration(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError):
        load_settings()


def test_secret_is_never_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVORA_MODEL_API_KEY", "sk-do-not-print")
    settings = load_settings()
    assert "do-not-print" not in repr(settings) + settings.model_dump_json()
    monkeypatch.setenv("DEVORA_MAX_RETRIES", "sk-do-not-print")
    with pytest.raises(ConfigurationError) as caught:
        load_settings()
    assert "do-not-print" not in f"{caught.value} {caught.value.details}"
    assert caught.value.__suppress_context__


def test_explicit_environment_mapping_is_used_without_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEVORA_MAX_RETRIES", "9")
    settings = load_settings({"DEVORA_MAX_RETRIES": "2"})
    assert settings.max_retries == 2


def test_explicit_environment_mapping_does_not_fall_back_to_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEVORA_MAX_RETRIES", "9")
    assert load_settings({}).max_retries == 3


def test_explicit_environment_mapping_is_case_insensitive() -> None:
    assert load_settings({"devora_MAX_RETRIES": "2"}).max_retries == 2


def test_duplicate_case_insensitive_environment_names_are_rejected() -> None:
    with pytest.raises(ConfigurationError, match="duplicate settings"):
        load_settings({"DEVORA_MAX_RETRIES": "2", "devora_max_retries": "3"})


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_database_path_is_rejected(value: str) -> None:
    with pytest.raises(ConfigurationError) as error:
        load_settings({"DEVORA_DATABASE_PATH": value})
    assert "database_path" in error.value.details
