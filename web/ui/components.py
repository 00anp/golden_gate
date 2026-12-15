"""Small reusable UI pieces (pure functions returning FastHTML elements)."""
from collections.abc import Sequence
from typing import Any

from fasthtml.common import FT

from fasthtml.common import A, Button, Div, Input, Option, Select, Span

from web.ui.icons import icon

Tab = tuple[str, str]   # (href, label)


def tabs(items: Sequence[Tab], active: str) -> Div:
    return Div(*[A(label, href=href, cls="active" if href == active else "") for href, label in items], cls="tabs")


def button(label: str, ico: str | None = None, primary: bool = False, **kw: Any) -> Button:
    return Button(icon(ico) if ico else None, Span(label), cls="btn primary" if primary else "btn", **kw)


def link_button(label: str, href: str, ico: str | None = None, primary: bool = False) -> A:
    return A(icon(ico) if ico else None, Span(label), href=href, cls="btn primary" if primary else "btn")


def icon_button(ico: str, label: str, danger: bool = False, **kw: Any) -> Button:
    kw.setdefault("type", "button")
    return Button(icon(ico, 20, label), cls="icon-btn danger" if danger else "icon-btn", title=label, **kw)


def icon_link(ico: str, label: str, href: str) -> A:
    return A(icon(ico, 20, label), href=href, cls="icon-btn", title=label)


def password_input(name: str, value: str = "", input_id: str | None = None, **kw: Any) -> Div:
    field_id = input_id or name
    kw.setdefault("autocomplete", "new-password")
    return Div(Input(type="password", name=name, id=field_id, value=value, style="margin:0", **kw),
               icon_button("eye", "Show or hide password", onclick=f"togglePassword('{field_id}')"),
               cls="inline-form", style="flex-wrap:nowrap")


def select(name: str, options: Sequence[tuple[str, str]], value: str, **kw: Any) -> Select:
    return Select(*[Option(label, value=v, selected=v == value) for v, label in options], name=name, **kw)


def money(value: float) -> str:
    return "∞" if value == float("inf") else f"${value:,.2f}"


def check_mark(on: bool) -> FT | str:
    return Span("✓", cls="check") if on else ""
