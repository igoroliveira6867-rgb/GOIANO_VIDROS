"""Ponto de entrada do aplicativo de celular da Goiano Vidros.

No computador:   flet run src/main.py
No navegador:    flet run --web src/main.py
Gerar o APK:     flet build apk
"""

import flet as ft

from aplicativo.app import main

ft.run(main)
