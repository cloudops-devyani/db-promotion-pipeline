import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import migration_guard as g  # noqa: E402


def test_valid_names_pass():
    assert g.check_naming(["V1__a.sql", "V2__b_c.sql"]) == []


def test_bad_name_rejected():
    assert any("NAMING" in e for e in g.check_naming(["V1__ok.sql", "create_table.sql"]))


def test_gap_in_versions_rejected():
    assert any("consecutive" in e for e in g.check_naming(["V1__a.sql", "V3__b.sql"]))


def test_duplicate_version_rejected():
    assert any("more than one" in e for e in g.check_naming(["V1__a.sql", "V1__b.sql"]))


def test_drop_table_flagged():
    assert g.find_destructive("DROP TABLE orders;") == ["DROP TABLE"]


def test_drop_column_flagged_case_insensitive():
    assert g.find_destructive("alter table t drop column c;") == ["DROP COLUMN"]


def test_truncate_flagged():
    assert g.find_destructive("TRUNCATE customers;") == ["TRUNCATE"]


def test_delete_without_where_flagged():
    assert g.find_destructive("DELETE FROM orders;") == ["DELETE without WHERE"]


def test_delete_with_where_allowed():
    assert g.find_destructive("DELETE FROM orders WHERE id = 5;") == []


def test_safe_changes_pass():
    assert g.find_destructive("ALTER TABLE t ADD COLUMN x INT; CREATE INDEX i ON t (x);") == []


def test_destructive_inside_comment_ignored():
    assert g.find_destructive("-- DROP TABLE nothing\nSELECT 1;") == []


def test_explicit_allow_marker_with_reason():
    sql = "-- guard:allow-destructive removing deprecated table approved in TICKET-12\nDROP TABLE old;"
    assert g.find_destructive(sql) == []


def test_allow_marker_without_reason_does_not_count():
    assert g.find_destructive("-- guard:allow-destructive\nDROP TABLE old;") == ["DROP TABLE"]


def test_editing_existing_migration_rejected():
    errs = g.check_immutability([("M", "db/migrations/V1__a.sql")])
    assert len(errs) == 1 and "modified" in errs[0]


def test_deleting_and_renaming_rejected():
    errs = g.check_immutability([("D", "x"), ("R100", "y")])
    assert len(errs) == 2


def test_adding_new_migration_allowed():
    assert g.check_immutability([("A", "db/migrations/V5__new.sql")]) == []


def test_repo_migrations_are_clean():
    root = Path(__file__).resolve().parents[1] / "db" / "migrations"
    files = [p for p in root.glob("*.sql")]
    assert g.check_naming([p.name for p in files]) == []
    for p in files:
        assert g.find_destructive(p.read_text(encoding="utf-8")) == [], p.name
