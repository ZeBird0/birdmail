"""
HTML template engine for mail merge.
Uses Jinja2 for merge field replacement.
"""

import sys
from pathlib import Path

from jinja2 import Environment, BaseLoader, TemplateSyntaxError, UndefinedError, Undefined


def load_template(filepath: str) -> str:
    """Load an HTML template file and return its contents."""
    path = Path(filepath)
    if not path.exists():
        print(f"Error: Template file not found: {filepath}")
        sys.exit(1)

    content = path.read_text(encoding="utf-8")
    if not content.strip():
        print("Error: Template file is empty.")
        sys.exit(1)

    return content


def render_template(template_str: str, variables: dict) -> str:
    """
    Render a Jinja2 template with the given variables.

    Template syntax:
      {{ first_name }}    — merge field
      {{ personalized }}   — AI-generated paragraph (injected by personalizer)

    Any undefined variables render as empty strings.
    """
    env = Environment(
        loader=BaseLoader(),
        undefined=_SilentUndefined,
    )
    try:
        template = env.from_string(template_str)
        return template.render(**variables)
    except TemplateSyntaxError as e:
        print(f"Error: Template syntax error on line {e.lineno}: {e.message}")
        sys.exit(1)


class _SilentUndefined(Undefined):
    """Renders undefined variables as empty strings instead of crashing."""

    def __str__(self):
        return ""

    def __iter__(self):
        return iter([])

    def __bool__(self):
        return False

    def _fail_with_undefined_error(self, *args, **kwargs):
        return ""
