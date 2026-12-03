
from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest

from app.services import matching_repository as repo


USER_ID = "11111111-1111-1111-1111-111111111111"
JOB_ID = "22222222-2222-2222-2222-222222222222"
SKILL_ID = UUID("33333333-3333-3333-3333-333333333333")


def fake_db(row=None, rows=None):
    cursor_context = MagicMock()
    cursor = cursor_context.__enter__.return_value

    cursor.fetchone.return_value = row
    cursor.fetchall.return_value = rows or []

    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor_context

    return connection, cursor


@patch("app.services.matching_repository.get_connection")
def test_save_shared_job_description(mock_connection):
    row = (
        UUID(JOB_ID),
        "Backend Developer",
        "Example Company",
        "Build APIs",
        None,
    )

    connection, cursor = fake_db(
        row=row,
        rows=[(SKILL_ID, "Python")],
    )
    mock_connection.return_value = connection

    result = repo.save_job_description(
        USER_ID,
        {
            "title": "Backend Developer",
            "company": "Example Company",
            "description": "Build APIs",
            "required_skills": ["Python"],
            "optional_skills": [],
        },
    )

    assert result["title"] == "Backend Developer"
    assert result["description"] == "Build APIs"
    assert result["required_skills"] == ["Python"]

    # One query finds the skill, one creates the job,
    # and one links the required skill to the job.
    assert cursor.execute.call_count == 3


@patch("app.services.matching_repository.get_connection")
def test_unknown_skill_is_rejected(mock_connection):
    connection, cursor = fake_db(rows=[])
    mock_connection.return_value = connection

    with pytest.raises(ValueError, match="skills do not exist"):
        repo.save_job_description(
            USER_ID,
            {
                "title": "Backend Developer",
                "description": "Build APIs",
                "required_skills": ["UnknownSkill"],
            },
        )


@patch("app.services.matching_repository.get_connection")
def test_get_missing_job_raises_not_found(mock_connection):
    connection, cursor = fake_db(row=None)
    mock_connection.return_value = connection

    with pytest.raises(repo.ResourceNotFoundError):
        repo.get_job_description(JOB_ID, USER_ID)


@patch("app.services.matching_repository.get_connection")
def test_list_shared_jobs(mock_connection):
    row = (
        UUID(JOB_ID),
        "Backend Developer",
        "Example Company",
        "Build APIs",
        ["Python"],
        [],
        None,
    )

    connection, cursor = fake_db(rows=[row])
    mock_connection.return_value = connection

    result = repo.get_all_job_descriptions(USER_ID)

    assert len(result) == 1
    assert result[0]["title"] == "Backend Developer"
    assert result[0]["required_skills"] == ["Python"]


def test_invalid_job_uuid_is_rejected():
    with pytest.raises(ValueError):
        repo.get_job_description("not-a-uuid", USER_ID)
