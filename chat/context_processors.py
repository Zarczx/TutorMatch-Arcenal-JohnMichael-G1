def chat_unread(request):
    """Unread chat messages, for the Messages badge. The page keeps it fresh by polling every 30 seconds."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return {}
    from .services import unread_total
    return {"chat_unread": unread_total(user)}
