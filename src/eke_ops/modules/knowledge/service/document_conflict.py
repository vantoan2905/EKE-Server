class DocumentConflict(Exception):
    """A document or revision has changed since the caller loaded it."""
