# Spec: Add Expense

## Overview
Replace the `/expenses/add` placeholder with a working form that lets a logged-in user record a new expense (amount, category, date, optional description). Until now the only expenses in Spendly are the seeded demo rows; the profile page (Steps 5–6) can display and filter data but nothing can create it. This step adds the first write path for expenses, validates input on the server, stores the row against `session["user_id"]`, and redirects back to the profile page where the new expense appears in the transactions list, stats and category breakdown. Edit (Step 8) and delete (Step 9) remain placeholders.

## Depends on
- Step 1 — Database setup (`expenses` table, `get_db()`).
- Step 3 — Login + Logout (`session["user_id"]`, protected routes).
- Step 4 — Profile page design (`profile.html`, `.profile-` CSS, shared card/form styles).
- Step 5 — Profile backend routes (profile shows real data, so a new expense is visible straight away).
- Step 6 — Date filter (new expense must be compatible with `YYYY-MM-DD` text date comparison).

## Routes
- `GET /expenses/add` — render the empty add-expense form with today's date pre-filled; redirect to `/login` if not authenticated — logged-in
- `POST /expenses/add` — validate the form, insert the expense for the current user, redirect to `/profile` on success; re-render the form with an error and the submitted values (HTTP 400) on failure; redirect to `/login` if not authenticated — logged-in

`/expenses/<id>/edit` and `/expenses/<id>/delete` stay placeholders.

## Database changes
No database changes. The existing `expenses` table (verified in `database/db.py`) already has `user_id`, `amount REAL NOT NULL`, `category TEXT NOT NULL`, `date TEXT NOT NULL` and `description TEXT`. A new helper `create_expense` is added to `database/db.py`, but the schema is unchanged.

## Templates
- **Create:** `templates/add_expense.html` — extends `base.html`; a `<form method="post" action="{{ url_for('add_expense') }}">` with:
  - Amount: `<input type="number" name="amount" step="0.01" min="0.01" required>`
  - Category: `<select name="category" required>` built from a `categories` list passed by the view
  - Date: `<input type="date" name="date" required>` pre-filled with today (or the submitted value on error)
  - Description: `<input type="text" name="description" maxlength="200">` (optional)
  - "Add expense" submit button and a "Cancel" link to `url_for('profile')`
  - An inline error block (`.form-error` or the existing error class used by login/register) shown when `error` is set
- **Modify:**
  - `templates/profile.html` — add an "Add expense" link/button to `url_for('add_expense')` near the transactions heading (also in the empty state)
  - `templates/base.html` — optional "Add expense" nav link for logged-in users, with the same `active`/`aria-current` pattern as Profile and Analytics

## Files to change
- `database/db.py` — add `create_expense(user_id, amount, category, date, description)` and the shared `EXPENSE_CATEGORIES` list
- `app.py` — implement `add_expense` (GET + POST), import the new helper, validation helpers
- `templates/profile.html` — "Add expense" entry point
- `templates/base.html` — optional nav link
- `static/css/style.css` — styles for the add-expense page, reusing the existing form/card styles where possible

## Files to create
- `templates/add_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never string-format user input into SQL
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Use `get_db()` and always close the connection (`try/finally`); commit after the insert
- The user id comes only from `session["user_id"]`, never from the form
- Server-side validation (the HTML attributes are a convenience, not a security control):
  - `amount`: parse with `Decimal` or `float`, must be finite, greater than 0, and at most 2 decimal places of meaning; reject `nan`, `inf`, negatives, zero and non-numbers; set a sensible upper bound (for example 10,000,000)
  - `category`: must be one of `EXPENSE_CATEGORIES` (`Food`, `Transport`, `Bills`, `Health`, `Entertainment`, `Shopping`, `Other`, matching the seed data)
  - `date`: must parse with `datetime.strptime(value, "%Y-%m-%d")`; re-serialise with `.date().isoformat()` before storing so the TEXT date column stays canonical; reject future dates only if the spec author later decides to (not required in this step)
  - `description`: strip whitespace, max 200 characters, store `None` when empty
- Invalid input never raises a 500 — re-render the form with HTTP 400, a clear message and the user's submitted values preserved
- Rely on Jinja autoescaping for the description; do not use `|safe`
- Store the amount rounded to 2 decimal places
- Use POST-redirect-GET: on success `redirect(url_for("profile"))`
- No inline `style=` attributes in templates
- Do not change `/register`, `/login`, `/logout`, `/profile` behaviour, or the edit/delete placeholders
- Keep the money formatting (`₹` and `"{:,.2f}"`) unchanged

## Definition of done
- [ ] `/expenses/add` while logged out redirects to `/login` (GET and POST)
- [ ] Logged in, `GET /expenses/add` returns 200 with the form, today's date pre-filled, and all seven categories in the dropdown
- [ ] Submitting a valid expense redirects to `/profile`, and the new row appears at the top of the transactions list with the right date, description, category and amount
- [ ] After adding, Total spent and Transactions count on the profile increase by the expected values, and the category breakdown updates
- [ ] An expense with an empty description saves successfully and displays without errors
- [ ] Amount `0`, `-5`, `abc`, `nan`, `inf` and an empty amount each re-render the form with HTTP 400 and an error message
- [ ] A category not in the list (for example via a tampered request) is rejected with HTTP 400
- [ ] An invalid or empty date is rejected with HTTP 400, and a valid one is stored as `YYYY-MM-DD`
- [ ] A description longer than 200 characters is rejected with HTTP 400
- [ ] On a validation error the previously entered values remain in the form
- [ ] A description such as `<script>alert(1)</script>` is saved and displayed as plain text, not executed
- [ ] A description such as `'); DROP TABLE expenses;--` is stored as literal text and the table is intact
- [ ] The new expense belongs to the logged-in user only: it does not appear when logged in as a different user
- [ ] A newly added expense shows up correctly under the profile date filters from Step 6 (inside and outside its date range)
- [ ] The page is usable on a narrow screen without horizontal scrolling
- [ ] No hardcoded hex colours or inline `style=` attributes were added
- [ ] The app starts with `python app.py` without errors
