from pathlib import Path

from app.models import Base


MIGRATIONS = Path(__file__).parents[1] / "migrations"
BASELINE = MIGRATIONS / "versions" / "0001_initial_akuru_schema.py"


def test_baseline_remains_the_single_root_revision():
    revisions = sorted((MIGRATIONS / "versions").glob("*.py"))
    assert BASELINE in revisions
    text = BASELINE.read_text()
    assert "revision: str = '0001_initial_akuru_schema'" in text
    assert "down_revision: Union[str, None] = None" in text
    for revision in revisions:
        if revision != BASELINE:
            assert "down_revision = None" not in revision.read_text()


def test_baseline_matches_topic_only_metadata_inventory():
    text = BASELINE.read_text()
    assert text.count("op.create_table(") == 72
    assert 'CREATE EXTENSION IF NOT EXISTS vector' in text
    assert "pgvector.sqlalchemy" in text
    assert "group_label IN ('unit','module')" in text
    later_tables = {"course_subjects","student_tutor_pilots", "student_rollouts", "student_feature_audiences",
                    "student_coin_wallets", "student_coin_events", "evidence_link_jobs", "tutor_paper_chat_requests", "tutor_paper_releases", "official_question_analyses", "generated_worked_answers", "topic_retrieval_preflights", "flashcard_decks", "flashcard_versions",
                    "flashcard_sessions", "flashcard_reviews", "flashcard_learning_states",
                        "textbook_topic_visual_assets", "flashcard_reports",
                            "password_reset_receipts", "official_paper_review_workspaces",
                            "tutor_question_sets", "official_paper_review_questions", "community_profiles", "community_follows",
                            "community_blocks", "community_notifications", "community_reports"}
    assert "op.create_table('evidence_link_jobs'" in (MIGRATIONS / 'versions' / '0021_exact_evidence_jobs.py').read_text()
    assert "'job_kind'" in (MIGRATIONS / 'versions' / '0022_accuracy_reassessment_jobs.py').read_text()
    assert "op.create_table('tutor_question_sets'" in (MIGRATIONS / 'versions' / '0023_tutor_question_sets.py').read_text()
    for table_name in set(Base.metadata.tables) - later_tables:
        assert f"op.create_table('{table_name}'" in text


def test_baseline_has_no_destructive_downgrade_or_deprecated_tables():
    text = BASELINE.read_text()
    downgrade = text[text.index("def downgrade() -> None:"):]
    assert "RuntimeError" in downgrade
    assert "op.drop_table" not in downgrade
    for table_name in (
        "textbook_units", "textbook_content_versions", "textbook_unit_versions",
        "curriculum_plan_units", "official_question_unit_mappings", "term_coverage",
        "questions", "question_units", "unit_mastery", "unit_mastery_dimensions",
        "unit_mastery_events", "tutor_session_unit_events",
    ):
        assert f"op.create_table('{table_name}'" not in text
