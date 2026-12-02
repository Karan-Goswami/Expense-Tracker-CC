"""Tests for Step 7: add expense.

Expected behaviour comes from .claude/specs/07-add-expense.md.
Every test runs against its own temporary SQLite file; the real
expense_tracker.db is never touched.
"""
import os
import sqlite3
import tempfile
from datetime import date

import pytest

import database.db as dbmod

# app.py runs init_db()/seed_db() at import time, so point DB_PATH at a
# throwaway file *before* importing it.
_IMPORT_DIR = tempfile.mkdtemp(prefix="spendly-import-")
dbmod.DB_PATH = os.path.join(_IMPORT_DIR, "import.db")

from app import app as flask_app  # noqa: E402

ADD_URL = "/expenses/add"
CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]


# --------------------------------------------------------------------- #
# Fixtures and helpers                                                   #
# --------------------------------------------------------------------- #

@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = str(tmp_path / "test.db")
    monkeypatch.setattr(dbmod, "DB_PATH", path)
    dbmod.init_db()
    return path


@pytest.fixture
def app(db_path):
    flask_app.config.update({"TESTING": True})
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()


def add_user(db_path, name="Alice Smith", email="alice@example.com"):
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, "not-a-real-hash"),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def add_expenses(db_path, user_id, rows):
    """rows: iterable of (amount, category, iso_date, description)."""
    conn = sqlite3.connect(db_path)
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, a, c, d, desc) for a, c, d, desc in rows],
        )
        conn.commit()
    finally:
        conn.close()


def query(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def all_expenses(db_path):
    return query(db_path, "SELECT * FROM expenses ORDER BY id")


def login_as(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


@pytest.fixture
def user_id(db_path):
    return add_user(db_path)


@pytest.fixture
def auth_client(client, user_id):
    login_as(client, user_id)
    return client


def valid_form(**overrides):
    data = {
        "amount": "42.50",
        "category": "Food",
        "date": "2026-02-15",
        "description": "Lunch-unique-abc",
    }
    data.update(overrides)
    return data


def post(client, **overrides):
    return client.post(ADD_URL, data=valid_form(**overrides))


# --------------------------------------------------------------------- #
# Auth guard                                                             #
# --------------------------------------------------------------------- #

class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client):
        resp = client.get(ADD_URL)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/login")

    def test_post_logged_out_redirects_to_login(self, client):
        resp = client.post(ADD_URL, data=valid_form())
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/login")

    def test_post_logged_out_does_not_insert(self, client, db_path):
        client.post(ADD_URL, data=valid_form())
        assert all_expenses(db_path) == [], "logged-out POST must not create rows"

    def test_post_logged_out_with_user_id_field_does_not_insert(self, client, db_path, user_id):
        client.post(ADD_URL, data=valid_form(user_id=str(user_id)))
        assert all_expenses(db_path) == []


# --------------------------------------------------------------------- #
# GET form                                                               #
# --------------------------------------------------------------------- #

class TestGetForm:
    def test_returns_200_with_form_fields(self, auth_client):
        resp = auth_client.get(ADD_URL)
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'method="post"' in html.lower()
        for name in ("amount", "category", "date", "description"):
            assert f'name="{name}"' in html, f"missing input {name}"
        assert "Add expense" in html
        assert "Cancel" in html

    def test_all_seven_categories_in_dropdown(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        for cat in CATEGORIES:
            assert f">{cat}<" in html or f'value="{cat}"' in html, f"{cat} missing"

    def test_date_prefilled_with_today(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert date.today().isoformat() in html

    def test_form_html_constraints_present(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert 'type="number"' in html
        assert 'step="0.01"' in html
        assert 'maxlength="200"' in html
        assert 'type="date"' in html

    def test_no_error_shown_on_fresh_form(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert "form-error" not in html

    def test_cancel_links_to_profile(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert 'href="/profile"' in html


# --------------------------------------------------------------------- #
# Happy path                                                             #
# --------------------------------------------------------------------- #

class TestHappyPath:
    def test_valid_post_redirects_to_profile(self, auth_client):
        resp = post(auth_client)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/profile")

    def test_valid_post_stores_row_for_session_user(self, auth_client, db_path, user_id):
        post(auth_client)
        rows = all_expenses(db_path)
        assert len(rows) == 1
        row = rows[0]
        assert row["user_id"] == user_id
        assert row["amount"] == pytest.approx(42.50)
        assert row["category"] == "Food"
        assert row["date"] == "2026-02-15"
        assert row["description"] == "Lunch-unique-abc"

    @pytest.mark.parametrize("category", CATEGORIES)
    def test_every_listed_category_is_accepted(self, auth_client, db_path, category):
        resp = post(auth_client, category=category)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["category"] == category

    @pytest.mark.parametrize("raw,expected", [
        ("10", 10.0),
        ("10.5", 10.5),
        ("0.01", 0.01),
        ("1234.56", 1234.56),
        ("  7.25  ", 7.25),
    ])
    def test_amount_variants_stored_as_two_decimal_value(self, auth_client, db_path, raw, expected):
        resp = post(auth_client, amount=raw)
        assert resp.status_code == 302
        stored = all_expenses(db_path)[0]["amount"]
        assert stored == pytest.approx(expected)
        assert round(stored, 2) == stored

    def test_amount_with_extra_precision_is_rounded_or_rejected_never_stored_raw(
        self, auth_client, db_path
    ):
        resp = post(auth_client, amount="12.3456")
        assert resp.status_code in (302, 400)
        rows = all_expenses(db_path)
        if resp.status_code == 302:
            assert rows[0]["amount"] == pytest.approx(12.35, abs=0.005)
            assert round(rows[0]["amount"], 2) == rows[0]["amount"]
        else:
            assert rows == []

    def test_date_stored_in_canonical_iso_format(self, auth_client, db_path):
        resp = post(auth_client, date="2026-2-5")
        if resp.status_code == 302:
            assert all_expenses(db_path)[0]["date"] == "2026-02-05"
        else:
            assert resp.status_code == 400
            assert all_expenses(db_path) == []

    def test_follow_redirect_lands_on_profile_page(self, auth_client):
        resp = auth_client.post(ADD_URL, data=valid_form(), follow_redirects=True)
        assert resp.status_code == 200
        assert "Lunch-unique-abc" in resp.get_data(as_text=True)

    def test_empty_description_stored_as_null(self, auth_client, db_path):
        resp = post(auth_client, description="")
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] is None

    def test_whitespace_only_description_stored_as_null(self, auth_client, db_path):
        resp = post(auth_client, description="    ")
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] is None

    def test_missing_description_field_is_allowed(self, auth_client, db_path):
        data = valid_form()
        del data["description"]
        resp = auth_client.post(ADD_URL, data=data)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] is None

    def test_description_is_stripped(self, auth_client, db_path):
        post(auth_client, description="   padded text   ")
        assert all_expenses(db_path)[0]["description"] == "padded text"

    def test_description_of_exactly_200_chars_is_accepted(self, auth_client, db_path):
        resp = post(auth_client, description="a" * 200)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] == "a" * 200

    def test_expense_with_empty_description_displays_on_profile(self, auth_client):
        resp = auth_client.post(
            ADD_URL, data=valid_form(description="", amount="77.00"), follow_redirects=True
        )
        assert resp.status_code == 200
        assert "₹77.00" in resp.get_data(as_text=True)

    def test_form_user_id_field_is_ignored(self, auth_client, db_path, user_id):
        other = add_user(db_path, "Bob Jones", "bob@example.com")
        post(auth_client, user_id=str(other))
        rows = all_expenses(db_path)
        assert len(rows) == 1
        assert rows[0]["user_id"] == user_id, "user id must come from the session only"

    def test_two_posts_create_two_rows(self, auth_client, db_path):
        post(auth_client, description="first-row")
        post(auth_client, description="second-row")
        assert len(all_expenses(db_path)) == 2


# --------------------------------------------------------------------- #
# Profile integration                                                    #
# --------------------------------------------------------------------- #

class TestProfileIntegration:
    def test_new_expense_appears_at_top_of_transactions(self, auth_client, db_path, user_id):
        add_expenses(db_path, user_id, [(10.0, "Bills", "2026-01-01", "OlderRow-zzz")])
        post(auth_client, date="2026-03-10", description="NewestRow-qqq")
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "NewestRow-qqq" in html and "OlderRow-zzz" in html
        assert html.index("NewestRow-qqq") < html.index("OlderRow-zzz")

    def test_new_expense_shows_category_and_amount(self, auth_client):
        post(auth_client, amount="1234.50", category="Health", description="Checkup-row")
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "Checkup-row" in html
        assert "Health" in html
        assert "₹1,234.50" in html

    def test_stats_increase_after_add(self, auth_client, db_path, user_id):
        add_expenses(db_path, user_id, [
            (100.0, "Food", "2026-01-10", "base-1"),
            (50.0, "Bills", "2026-01-11", "base-2"),
        ])
        before = auth_client.get("/profile").get_data(as_text=True)
        assert "₹150.00" in before
        post(auth_client, amount="250.00", category="Shopping")
        after = auth_client.get("/profile").get_data(as_text=True)
        assert "₹400.00" in after, "total spent should be 150 + 250"
        assert "Shopping" in after, "category breakdown should include the new category"

    def test_transaction_count_updated(self, auth_client, db_path, user_id):
        add_expenses(db_path, user_id, [(1.0, "Food", "2026-01-10", "base-1")])
        post(auth_client)
        rows = all_expenses(db_path)
        assert len(rows) == 2

    def test_visible_inside_matching_date_filter(self, auth_client):
        post(auth_client, date="2026-02-15", description="InRange-row")
        html = auth_client.get(
            "/profile", query_string={"date_from": "2026-02-01", "date_to": "2026-02-28"}
        ).get_data(as_text=True)
        assert "InRange-row" in html

    def test_hidden_outside_date_filter(self, auth_client):
        post(auth_client, date="2026-02-15", description="InRange-row")
        html = auth_client.get(
            "/profile", query_string={"date_from": "2026-03-01", "date_to": "2026-03-31"}
        ).get_data(as_text=True)
        assert "InRange-row" not in html

    @pytest.mark.parametrize("day,inside", [
        ("2026-02-01", True),
        ("2026-02-28", True),
        ("2026-01-31", False),
        ("2026-03-01", False),
    ])
    def test_date_filter_boundaries(self, auth_client, day, inside):
        post(auth_client, date=day, description="Boundary-row")
        html = auth_client.get(
            "/profile", query_string={"date_from": "2026-02-01", "date_to": "2026-02-28"}
        ).get_data(as_text=True)
        assert ("Boundary-row" in html) is inside


# --------------------------------------------------------------------- #
# Validation                                                             #
# --------------------------------------------------------------------- #

class TestAmountValidation:
    @pytest.mark.parametrize("amount", [
        "0", "0.00", "-5", "-0.01", "abc", "nan", "NaN", "inf", "-inf", "Infinity",
        "", "   ", "1e999", "12,5", "5abc",
    ])
    def test_bad_amount_returns_400_and_no_row(self, auth_client, db_path, amount):
        resp = post(auth_client, amount=amount)
        assert resp.status_code == 400, f"amount {amount!r} should be rejected"
        assert all_expenses(db_path) == []

    @pytest.mark.parametrize("amount", ["0", "-5", "abc", "nan", "inf", ""])
    def test_bad_amount_shows_error_message(self, auth_client, amount):
        resp = post(auth_client, amount=amount)
        html = resp.get_data(as_text=True)
        assert 'name="amount"' in html, "form should be re-rendered"
        assert "form-error" in html or "error" in html.lower()

    def test_missing_amount_field_returns_400(self, auth_client, db_path):
        data = valid_form()
        del data["amount"]
        resp = auth_client.post(ADD_URL, data=data)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []

    def test_absurdly_large_amount_rejected(self, auth_client, db_path):
        resp = post(auth_client, amount="1" + "0" * 15)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []


class TestCategoryValidation:
    @pytest.mark.parametrize("category", [
        "", "Travel", "food", "FOOD", "Food ", "'; DROP TABLE expenses;--", "<b>Food</b>",
    ])
    def test_bad_category_returns_400_and_no_row(self, auth_client, db_path, category):
        resp = post(auth_client, category=category)
        assert resp.status_code == 400, f"category {category!r} should be rejected"
        assert all_expenses(db_path) == []

    def test_missing_category_field_returns_400(self, auth_client, db_path):
        data = valid_form()
        del data["category"]
        resp = auth_client.post(ADD_URL, data=data)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []


class TestDateValidation:
    @pytest.mark.parametrize("value", [
        "", "   ", "not-a-date", "2026-13-45", "2026-02-30", "01/02/2026",
        "2026/02/15", "15-02-2026", "2026-02-15T10:00", "'; DROP TABLE expenses;--",
    ])
    def test_bad_date_returns_400_and_no_row(self, auth_client, db_path, value):
        resp = post(auth_client, date=value)
        assert resp.status_code == 400, f"date {value!r} should be rejected"
        assert all_expenses(db_path) == []

    def test_missing_date_field_returns_400(self, auth_client, db_path):
        data = valid_form()
        del data["date"]
        resp = auth_client.post(ADD_URL, data=data)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []

    def test_leap_day_accepted(self, auth_client, db_path):
        resp = post(auth_client, date="2028-02-29")
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["date"] == "2028-02-29"

    def test_non_leap_feb_29_rejected(self, auth_client, db_path):
        resp = post(auth_client, date="2027-02-29")
        assert resp.status_code == 400
        assert all_expenses(db_path) == []


class TestDescriptionValidation:
    def test_201_chars_returns_400_and_no_row(self, auth_client, db_path):
        resp = post(auth_client, description="a" * 201)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []

    def test_very_long_description_returns_400_not_500(self, auth_client, db_path):
        resp = post(auth_client, description="x" * 50000)
        assert resp.status_code == 400
        assert all_expenses(db_path) == []


class TestValuesPreservedOnError:
    def test_values_preserved_on_bad_amount(self, auth_client):
        resp = post(auth_client, amount="abc", category="Transport",
                    date="2026-04-05", description="KeepMe-desc")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert "KeepMe-desc" in html
        assert "2026-04-05" in html
        assert "abc" in html

    def test_selected_category_preserved(self, auth_client):
        resp = post(auth_client, amount="0", category="Health")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert "selected" in html
        idx = html.index("Health")
        assert "selected" in html[max(0, idx - 80): idx + 40]

    def test_values_preserved_on_bad_date(self, auth_client):
        resp = post(auth_client, date="not-a-date", amount="19.99", description="KeepMe-desc")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert "19.99" in html
        assert "KeepMe-desc" in html

    def test_values_preserved_on_bad_category(self, auth_client):
        resp = post(auth_client, category="Travel", amount="19.99", description="KeepMe-desc")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert "19.99" in html
        assert "KeepMe-desc" in html

    def test_values_preserved_on_too_long_description(self, auth_client):
        long_desc = "z" * 201
        resp = post(auth_client, description=long_desc, amount="33.33", date="2026-05-06")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert "33.33" in html
        assert "2026-05-06" in html

    def test_error_page_still_lists_all_categories(self, auth_client):
        html = post(auth_client, amount="0").get_data(as_text=True)
        for cat in CATEGORIES:
            assert cat in html


# --------------------------------------------------------------------- #
# Security                                                               #
# --------------------------------------------------------------------- #

class TestSecurity:
    XSS = "<script>alert(1)</script>"

    def test_xss_description_stored_literally(self, auth_client, db_path):
        resp = post(auth_client, description=self.XSS)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] == self.XSS

    def test_xss_description_escaped_on_profile(self, auth_client):
        post(auth_client, description=self.XSS)
        html = auth_client.get("/profile").get_data(as_text=True)
        assert self.XSS not in html, "raw script tag must not be rendered"
        assert "&lt;script&gt;" in html

    def test_xss_description_escaped_when_form_rerendered(self, auth_client):
        resp = post(auth_client, description=self.XSS, amount="abc")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 400
        assert self.XSS not in html
        assert "&lt;script&gt;" in html

    def test_xss_in_rejected_date_is_escaped(self, auth_client):
        payload = '"><script>alert(2)</script>'
        html = post(auth_client, date=payload).get_data(as_text=True)
        assert payload not in html

    def test_sql_injection_description_stored_literally(self, auth_client, db_path):
        payload = "'); DROP TABLE expenses;--"
        resp = post(auth_client, description=payload)
        assert resp.status_code == 302
        rows = all_expenses(db_path)  # raises if the table was dropped
        assert len(rows) == 1
        assert rows[0]["description"] == payload

    def test_sql_injection_description_then_profile_still_works(self, auth_client, db_path):
        post(auth_client, description="'); DROP TABLE expenses;--")
        resp = auth_client.get("/profile")
        assert resp.status_code == 200
        tables = query(db_path, "SELECT name FROM sqlite_master WHERE type='table'")
        assert "expenses" in {t["name"] for t in tables}

    def test_sql_injection_in_amount_rejected_safely(self, auth_client, db_path):
        resp = post(auth_client, amount="1); DROP TABLE expenses;--")
        assert resp.status_code == 400
        assert all_expenses(db_path) == []

    def test_unicode_description_round_trips(self, auth_client, db_path):
        text = "Chai ☕ और समोसा"
        resp = post(auth_client, description=text)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["description"] == text


# --------------------------------------------------------------------- #
# User isolation                                                         #
# --------------------------------------------------------------------- #

class TestUserIsolation:
    def test_expense_visible_to_owner_only(self, app, db_path):
        a = add_user(db_path, "Alice Smith", "alice@example.com")
        b = add_user(db_path, "Bob Jones", "bob@example.com")

        ca = app.test_client()
        login_as(ca, a)
        post(ca, description="AliceOnly-row", amount="111.00")

        cb = app.test_client()
        login_as(cb, b)
        html_b = cb.get("/profile").get_data(as_text=True)
        assert "AliceOnly-row" not in html_b
        assert "₹111.00" not in html_b

        html_a = ca.get("/profile").get_data(as_text=True)
        assert "AliceOnly-row" in html_a

    def test_each_user_row_gets_own_user_id(self, app, db_path):
        a = add_user(db_path, "Alice Smith", "alice@example.com")
        b = add_user(db_path, "Bob Jones", "bob@example.com")
        ca, cb = app.test_client(), app.test_client()
        login_as(ca, a)
        login_as(cb, b)
        post(ca, description="A-row")
        post(cb, description="B-row")
        owners = {r["description"]: r["user_id"] for r in all_expenses(db_path)}
        assert owners == {"A-row": a, "B-row": b}

    def test_existing_rows_of_other_user_untouched(self, auth_client, db_path):
        other = add_user(db_path, "Bob Jones", "bob@example.com")
        add_expenses(db_path, other, [(5.0, "Food", "2026-01-01", "BobExisting")])
        post(auth_client, description="Mine")
        bob_rows = query(db_path, "SELECT * FROM expenses WHERE user_id = ?", (other,))
        assert len(bob_rows) == 1
        assert bob_rows[0]["description"] == "BobExisting"


# --------------------------------------------------------------------- #
# Navigation / entry points                                              #
# --------------------------------------------------------------------- #

class TestEntryPoints:
    def test_profile_links_to_add_expense_when_user_has_expenses(self, auth_client, db_path, user_id):
        add_expenses(db_path, user_id, [(1.0, "Food", "2026-01-01", "row")])
        html = auth_client.get("/profile").get_data(as_text=True)
        assert ADD_URL in html

    def test_profile_links_to_add_expense_in_empty_state(self, auth_client):
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "No expenses yet." in html
        assert ADD_URL in html


# --------------------------------------------------------------------- #
# Real database is never touched                                         #
# --------------------------------------------------------------------- #

class TestIsolation:
    def test_tests_use_temporary_database(self, db_path):
        assert dbmod.DB_PATH == db_path
        assert os.path.basename(dbmod.DB_PATH) != "expense_tracker.db"


# --------------------------------------------------------------------- #
# Code-review follow-ups                                                 #
# --------------------------------------------------------------------- #

class TestReviewFollowUps:
    def test_blank_description_does_not_render_none_on_profile(self, auth_client):
        post(auth_client, description="", amount="77.00")
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "₹77.00" in html
        assert "None" not in html

    @pytest.mark.parametrize("amount", [
        "12.345", "0.015", "0.005", "1_0", "1e3", "1E6", "+5", ".5", "5.", "٣",
    ])
    def test_non_plain_or_over_precise_amounts_rejected(self, auth_client, db_path, amount):
        resp = post(auth_client, amount=amount)
        assert resp.status_code == 400, f"amount {amount!r} should be rejected"
        assert all_expenses(db_path) == []

    @pytest.mark.parametrize("amount, expected", [("5", 5.0), ("5.5", 5.5), ("0.01", 0.01)])
    def test_plain_amounts_still_accepted(self, auth_client, db_path, amount, expected):
        resp = post(auth_client, amount=amount)
        assert resp.status_code == 302
        assert all_expenses(db_path)[0]["amount"] == pytest.approx(expected)
