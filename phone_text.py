"""A text for Android, with all its pictures in it (a flag, a crown, a cake)."""


def java_text(text):
    """java.lang.String(text) cuts every such picture in half: pyjnius takes the text for a list of letters of two
    bytes each. With bytes there is only one way in, and that one is right."""
    from jnius import autoclass
    return autoclass("java.lang.String")(str(text).encode("utf-8", "replace"), "UTF-8")
