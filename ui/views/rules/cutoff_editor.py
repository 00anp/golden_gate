import flet as ft
from ui.services.settlement_settings_service import get_settlement_settings, update_sif_cutoff


def _format_pct(value: float) -> str:
    return f"{value * 100:g}%"


def build_cutoff_editor() -> ft.Row:
    """Editor for the global SIF cutoff used by rules with
    'SIF > cutoff' / 'SIF < cutoff' enabled."""

    current = get_settlement_settings().sif_cutoff

    cutoff_field = ft.TextField(
        value=f"{current:g}",
        width=110,
        keyboard_type=ft.KeyboardType.NUMBER,
        text_align=ft.TextAlign.RIGHT,
        hint_text="0.45",
    )
    status = ft.Text(
        value=f"Current: {_format_pct(current)}",
        italic=True, color=ft.colors.SECONDARY, size=12,
    )

    def on_save(event: ft.ControlEvent) -> None:
        try:
            new_value = float(cutoff_field.value)
            if not 0 <= new_value <= 1:
                raise ValueError("out of range")
        except (ValueError, TypeError):
            status.value = "Enter a decimal between 0 and 1 (e.g. 0.45)"
            status.color = ft.colors.ERROR
            status.update()
            return

        update_sif_cutoff(new_value)
        status.value = f"Saved: {_format_pct(new_value)}"
        status.color = ft.colors.SECONDARY
        status.update()

    return ft.Row(
        controls=[
            ft.Text("SIF cutoff:", weight=ft.FontWeight.W_500),
            cutoff_field,
            ft.ElevatedButton(
                content=ft.Row(controls=[ft.Icon(ft.icons.SAVE), ft.Text("Save")], tight=True),
                on_click=on_save,
            ),
            status,
            ft.Icon(
                ft.icons.INFO_OUTLINE, size=18, color=ft.colors.SECONDARY,
                tooltip="Rules marked 'SIF > cutoff' or 'SIF < cutoff' compare the row's SIF % "
                        "(col Z) against this value. Enter as a decimal: 0.45 = 45%.",
            ),
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
