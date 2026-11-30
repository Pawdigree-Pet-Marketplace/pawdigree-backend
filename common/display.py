def safe_display_name(user, *, fallback="Customer"):
    """Return a user-facing name without exposing an email-shaped username."""
    full_name = (user.get_full_name() or "").strip()
    username = (getattr(user, "username", "") or "").strip()
    name = full_name or username
    if not name or "@" in name:
        return fallback
    return name
