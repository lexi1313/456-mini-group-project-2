# Flask security contract for the JABA inventory tracker

This contract implements the five security requirements and three QAS in the team PDF.
It is the shared boundary for the foundation and inventory route work.

## Data model

- `User`: `id`, unique `username`, `password_hash`, and `role` (`user` or `admin`).
- `InventoryItem`: `id`, `owner_id`, `name`, `description`, and nonnegative `quantity`.
- Store only password hashes. `owner_id` is the authoritative ownership value.

## Shared helpers

- `current_user()` returns the user from the validated server-side session, or `None`.
- `@login_required` redirects visitors with no valid session to `/login`.
- `@admin_required` first requires a valid session, then returns HTTP 403 for a non-admin.
- `can_access_item(user, item)` allows an owner or authenticated administrator.
- `require_item_access(user, item, action)` enforces the check, logs a denied action,
  and aborts with HTTP 403. Inventory routes must call it for each view, update, and delete.
- `log_denied_access` records the actor ID (or `anonymous`), action, target item when known,
  and UTC timestamp.

## Session behavior

- Session contents live in the SQLAlchemy database, not only in a browser cookie.
- Session IDs use 32 random bytes (256 bits of entropy).
- Successful login regenerates the pre-login session ID before using the authenticated session.
- Logout clears the server-side session; authenticated requests refresh `last_activity`.
- A session idle for 15 minutes is cleared and redirected to `/login`.
- The cookie is `HttpOnly` and `SameSite=Lax`. Set `SESSION_COOKIE_SECURE=1` when using HTTPS;
  it remains off for local HTTP development.

## Route contract

- Anonymous access to protected routes redirects to `/login`.
- Authenticated but unauthorized access returns HTTP 403 and is logged.
- Every inventory route that views or mutates a record must enforce item ownership or admin role.
- Admin-only routes use `@admin_required`; admin privileges never replace authentication.

