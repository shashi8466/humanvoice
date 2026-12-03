from sqlalchemy.types import String, TypeDecorator


class GUID(TypeDecorator):
    """36-char id that behaves as a plain string on every database.

    On SQLite/varchar columns it is a string. On Postgres tables whose id columns are of type ``uuid`` (as in a
    Supabase project created with uuid keys) the driver returns ``uuid.UUID`` objects; this converts them back to
    ``str`` so ids can be put in JWTs and JSON, and compared with ids from the API.
    """
    impl = String(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else str(value)

    def process_result_value(self, value, dialect):
        return None if value is None else str(value)
