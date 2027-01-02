"""What the program is called, which version it is, and where it lives. Imports nothing of ours."""
from urllib.parse import quote, urlencode

APP_NAME = "Forever Alt Status"
VERSION = "1.101.0"
REPO = "aaronduncan73/forever-altstatus"     # on GitHub: Help > Check for updates
LONGEST = 2000            # Windows opens no address over 2,083 characters


def issue(**fields):
    """The address of a new issue on GitHub with these fields filled in. A form's fields go by their `id`."""
    return f"https://github.com/{REPO}/issues/new?" + urlencode(fields, quote_via=quote)
