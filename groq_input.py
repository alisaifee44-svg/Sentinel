"""Read a Groq credential without echoing it or saving it to disk."""
import os
import re
from getpass import getpass


def clean(value):
    value = value.strip()
    if not value:
        return ""
    if "\x16" in value:
        raise ValueError("Ctrl+V was received as a control character. Try right-click to paste.")
    value = value.translate(dict.fromkeys(map(ord, "\ufeff\u200b\u200c\u200d\u2060"))).strip()
    value = re.sub(r"^(?:Bearer\s+|GROQ_API_KEY\s*=\s*)", "", value, flags=re.I).strip()
    for left, right in [('"','"'), ("'", "'"), ("“","”"), ("‘","’")]:
        if value.startswith(left) and value.endswith(right):
            value = value[1:-1].strip()
            break
    if value.lower().startswith("eyj"):
        raise ValueError("This looks like a database key. Use the Groq key in this window.")
    if not value or "*" in value or "..." in value or "…" in value:
        raise ValueError("Masked or incomplete key. Copy the original full value.")
    if any(c.isspace() for c in value):
        raise ValueError("Spaces or line breaks inside the key. Copy just one full key.")
    if not value.isascii() or not value.isprintable() or any(c in value for c in ("'", '"')):
        raise ValueError("Unexpected pasted characters. Copy the key directly from its source.")
    return value


def prompt():
    if os.name == "nt":
        try:
            import tkinter as tk
            from tkinter import simpledialog
        except ImportError:
            pass
        else:
            try:
                root = tk.Tk()
                root.withdraw()
                try:
                    return simpledialog.askstring("Sentinel | Groq",
                        "Paste the full Groq API key (Ctrl+V).\n"
                        "Do not enter your Qdrant key here. Cancel skips Groq.",
                        show="*", parent=root) or ""
                finally:
                    root.destroy()
            except tk.TclError:
                pass
    return getpass("Groq API key (hidden, right-click to paste, Enter skips Groq): ")


def read_key(saved="", fresh=False):
    if saved and not fresh:
        try:
            return clean(saved)
        except ValueError:
            print("Saved Groq value has invalid formatting. Enter a fresh key.")
    for _ in range(3):
        try:
            value = clean(prompt())
            print("Groq input accepted. Use Check Groq to verify." if value else "Groq skipped.")
            return value
        except ValueError as exc:
            print("Groq input:",exc)
    print("Groq skipped after three input errors.")
    return ""
