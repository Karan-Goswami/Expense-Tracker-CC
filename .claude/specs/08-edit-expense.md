# Spec: Edit Expense

## Overview
Replace the `/expenses/<id>/edit` placeholder with a working form that lets a logged-in user change an existing expense (amount, category, date, description). Step 7 added the first write path (create); this step adds the second (update). The form is pre-filled with the stored values, reuses the Step 7 server-side validation, and updates the row only if it belongs to the current user. Each row in the profile transactions list gets an "Edit" link, which requires the expense `id` to be returned by the transactions query. Delete (Step 9) remains a placeholder.

## Depends on
- Step 1 — Database setup (`expenses` table, `get_db()`).
- Step 3 — Login + Logout (`session["user_id"]`, protected routes).
- Step 4/5 — Profile page and backend (transactions list where the Edit link appears).
- Step 6 — Date filter (edited dates must stay canonical `YYYY-MM-DD` text).
- Step 7 — Add expense (`_validate_expense_form`, `EXPENSE_CATEGORIES`, `add_expense.html`, form styles).

## Routes
- `GET /expenses/<int:id>/edit` — render the expense form pre-filled with the stored values; redirect to `/login` if not authenticated; 404 if the expense does not exist or belongs to another user — logged-in
- `POST /expenses/<int:id>/edit` — validate the form, update the expense (only if owned by the current user), redirect to `/profile` on success; re-render the form with an error and the submitted values (HTTP 400) on failure; redirect to `/login` if not authenticated; 404 if not found or not owned — logged-in

`/expenses/<id>/delete` stays a placeholder.

## Database changes
No database changes. The existing `expenses` table (verified in `database/db.py`) already has all required columns. Two helpers are added to `database/db.py`:
- `get_expense(expense_id, user_id)` — returns the expense dict or `None`
- `update_expense(expense_id, user_id, amount, category, date, description)` — returns `True` if a row was updated, `False` otherwise

`get_recent_expenses` is extended to also return `id`.

## Templates
- **Create:** none. Reuse the add form: either extract the shared fields into `templates/_expense_form.html` (included by both pages) or make `add_expense.html` generic, so there is a single form markup.
- **Modify:**
  - `templates/add_expense.html` — support edit mode: form `action` posted to the correct URL, heading "Edit expense", submit button "Save changes", Cancel link to `url_for('profile')`
  - `templates/profile.html` — add an "Edit" link per transaction row to `url_for('edit_expense', id=t.id)` (extra table column with an accessible label, e.g. `aria-label="Edit expense"`)

## Files to change
- `database/db.py` — add `get_expense`, `update_expense`; include `id` in `get_recent_expenses`
- `app.py` — implement `edit_expense` (GET + POST), import new helpers, reuse `_validate_expense_form`
- `templates/add_expense.html` — edit-mode support
- `templates/profile.html` — Edit link column
- `static/css/style.css` — style for the Edit link/column, using existing variables

## Files to create
None (optionally `templates/_expense_form.html` if the form is extracted as a partial).

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Use `get_db()` with `try/finally` to close; commit after the update
- Ownership is enforced in SQL: `WHERE id = ? AND user_id = ?` with `user_id` taken only from `session["user_id"]`, never from the form or URL
- An expense that is missing or owned by someone else returns 404 (same response for both, so ids cannot be probed)
- Reuse `_validate_expense_form` — do not duplicate validation rules
- Invalid input never raises a 500 — re-render with HTTP 400, a clear message and the submitted values preserved
- Handle a stale session the same way as `add_expense` (clear session, redirect to `/login`)
- Rely on Jinja autoescaping; do not use `|safe`
- Use POST-redirect-GET: on success `redirect(url_for("profile"))`
- The edit route must accept only GET and POST
- No inline `style=` attributes in templates
- Do not change `/register`, `/login`, `/logout`, `/profile` behaviour (beyond the extra `id`/Edit link), `/expenses/add`, or the delete placeholder
- Keep the money formatting (`₹` and `"{:,.2f}"`) unchanged; the amount input is pre-filled as a plain number (e.g. `450.00`), not with the `₹`/comma format
- The stored `created_at` is left unchanged by an edit

## Definition of done
- [ ] `/expenses/<id>/edit` while logged out redirects to `/login` (GET and POST)
- [ ] Each transaction row on `/profile` shows an Edit link that opens that expense's edit page
- [ ] Logged in, `GET /expenses/<id>/edit` for your own expense returns 200 with the form pre-filled with its amount, category, date and description
- [ ] Submitting valid changes redirects to `/profile`, and the row shows the updated values
- [ ] After editing the amount or category, Total spent and the category breakdown on the profile update accordingly
- [ ] Clearing the description saves successfully and displays without errors
- [ ] Changing the date moves the expense correctly in and out of the Step 6 date filters
- [ ] Amount `0`, `-5`, `abc`, `nan`, `inf` and empty each re-render the form with HTTP 400 and an error, and the DB row is unchanged
- [ ] A category not in the list, an invalid date, or a description over 200 characters is rejected with HTTP 400
- [ ] On a validation error the user's submitted values remain in the form
- [ ] Requesting another user's expense id (GET or POST) returns 404 and the other user's data is not modified
- [ ] A non-existent expense id returns 404
- [ ] A description such as `<script>alert(1)</script>` is displayed as plain text; `'); DROP TABLE expenses;--` is stored as literal text and the table is intact
- [ ] The Add expense page (`/expenses/add`) still works exactly as before
- [ ] The page is usable on a narrow screen without horizontal scrolling
- [ ] No hardcoded hex colours or inline `style=` attributes were added
- [ ] The app starts with `python app.py` without errors
