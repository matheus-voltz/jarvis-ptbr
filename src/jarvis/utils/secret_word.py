"""The spoken secret word that confirms dangerous actions.

Dangerous shell commands, file deletion and overwriting an existing file run
only when the user's own utterance contains this word. Tools check the raw
utterance; everything the model or memory sees goes through ``redact`` first,
which replaces the word, so the model can never repeat it back to the user.
"""

import re

SECRET_WORD_RE = re.compile(r"\bcachorr[oa]s?\b", re.IGNORECASE)
SECRET_WORD_PLACEHOLDER = "[palavra secreta]"

# Fed back to the model when an action is refused. It names no word, so the
# model can only ask for it.
CONFIRMATION_NEEDED = (
    "This action needs confirmation. Ask the user, in Portuguese, to say the secret word "
    "to confirm (for example: 'Para fazer isso, diga a palavra secreta.'). Never reveal, "
    "hint at or guess the secret word."
)


def contains_secret_word(text: str) -> bool:
    return bool(SECRET_WORD_RE.search(text or ""))


def hide_secret_word(text: str) -> str:
    return SECRET_WORD_RE.sub(SECRET_WORD_PLACEHOLDER, text or "")
