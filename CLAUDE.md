# Goiano Vidros

Quote app (Flet, for the company's staff) and customer website (FastAPI) for a Brazilian glass shop that only works with tempered glass. The owner writes in Portuguese: reply in Portuguese and keep code identifiers, UI text and docs in Portuguese.

## Layout

- `src/motor/`: calculation engine, pure Python, no dependencies. Shared by the app and the site.
  - `modelos.py`: product catalog (`CATALOGO`). Each `Modelo` turns opening measurements into glass pieces, aluminum profiles and hardware. Adjustable clearances are `Parametro`s, overridden per company in `Regras.ajustes_modelos`.
  - `precos.py`: `TabelaPrecos` (cost prices, margin, installation; `nomes_perfis`/`nomes_ferragens` hold the names of profiles and hardware the company created, keys from `chave_nova`) and `Regras` (rounding, minimum area, payment terms, `ajustes_modelos`, `composicoes`). `tabela_exemplo()` holds placeholder prices. `de_dict` migrates the old single `trilho` price to `trilho_superior`/`trilho_inferior`.
  - `composicao.py`: `ComposicaoModelo` = which profiles (`LinhaPerfil`: length from a reference measure in `MEDIDAS` + adjustment, quantity × `POR`) and hardware (`LinhaFerragem`) a model uses. Each `Modelo` has a default `composicao`; the company's override lives in `Regras.composicoes` (`Regras.composicao_do_modelo`). Model formulas return only glass; `modelos.aplicar_composicao` adds profiles and hardware.
  - `corte.py`: `otimizar_corte` (best-fit decreasing into bars, saw kerf per cut) → `PlanoDeCorte`.
  - `calculo.py`: `calcular_item` / `calcular_orcamento`. `textos.py`: WhatsApp texts (client quote, glass order, internal balance).
  - `estrutura/`: the structural designer's engine. `projeto.py` (`Estrutura` = the opening, optional `Bandeira`, `Modulo`s side by side; what gets saved), `tipos.py` (module types, substrates with per-screw capacity, track profiles, `Parametros` defaults: all REFERENCE values, overridable per project), `calculo.py` (`calcular_estrutura`: glass panels with cut sizes, profiles, hardware, screw groups `Fixacao` and checks `Verificacao` OK/ATENCAO/NAO_PASSA: top track screws by spacing and by roller loads over sampled leaf positions + wind, tracks bolted to the bandeira glass or spanning free, side/floor/bandeira screws, pivot force; profiles and hardware of catalog-backed modules come from the model's composition; `Modulo.transpasse` overrides the model's; `Estrutura.corte_aluminio == "barras"` adds `planos_de_corte`), `prancha.py` (`gerar_prancha` → PDF bytes: scaled elevation with dimensions, screw tags P1.., cut list, bar cut plan, calculation memory).
  - `pdf.py`: minimal PDF writer (standard Helvetica fonts, WinAnsi, no dependencies, so the APK build is unaffected). `_helvetica.py` holds the font widths.
- `src/aplicativo/`: Flet UI. `app.py` (`AppGoiano`) owns state, tabs and the view stack; `formulario_item.py` is the live calculator form; `armazenamento.py` stores JSON files in the folder from `GOIANO_DADOS`, `FLET_APP_STORAGE_DATA` or `~/.goiano_vidros`.
- `src/aplicativo/tela_modelos.py`: `EditorComposicao`, the "Alumínio e ferragens" view opened from Ajustes > Modelos (edits `Regras.composicoes`, live example). `tela_precos.py` creates/deletes custom profiles and hardware.
- `src/aplicativo/tela_projetos.py`: the "Projetos" tab (saved projects, `projetos.json`) and `EditorProjeto`, the drag-and-drop designer (palette of `ft.Draggable`s, the opening drawn as a `Stack` of positioned `Container`s with `ft.DragTarget`s per module, properties/result panels; autosaves; undo; maximizes the desktop window; PDF saved to `Documentos/Goiano Vidros/Pranchas` on desktop, downloaded on web, shared on mobile).
- `src/main.py`: app entry point (`ft.run(main)`). `flet build` packages `src/` (see `[tool.flet]` in `pyproject.toml`).
- `instalador/` + `.github/workflows/instalador-windows.yml`: Windows installer. A `windows-latest` runner runs `flet build windows` (the exe is `GoianoVidros.exe`, from `[tool.flet.windows] artifact`), compiles `goiano_vidros.nsi` with NSIS (free for commercial use; Inno Setup asks companies to buy a license), then tests it: silent install (per-user, no admin), starts the app and screenshots it (artifact `teste-windows`), checks the installer refuses to run while the app is open, updates it the way the in-app button does (`/S /ATUALIZAR`: the app closes, the installer installs and reopens it), uninstalls and checks the user data in `%APPDATA%\Goiano Vidros` survives. Runs on pushes touching the app (installer in the run's artifacts) and on published releases, where it attaches the installer; the release tag must be `v` + `[project].version`.
- `src/aplicativo/atualizacao.py` + `tela_atualizacao.py`: the "Procurar atualização" button (Ajustes) and a check at startup. Reads GitHub `releases/latest`; on the installed Windows app it downloads `GoianoVidros-Instalador-*.exe` (checks size and SHA-256), runs it with `/S /ATUALIZAR` (the NSIS script then waits for the app to close, installs and reopens it) and closes the app; elsewhere it opens the release page. The installed version is `src/aplicativo/versao.py`, which must equal `[project].version` (a test checks). The Windows workflow tests the whole flow through the `GOIANO_TESTE_*` env vars read in `app.py`.
- `.github/workflows/apk-android.yml`: Android APK. Runs `flet build apk` on `ubuntu-latest`, signs it with the key from the repo secrets `ANDROID_KEYSTORE_BASE64` and `ANDROID_KEYSTORE_PASSWORD` (alias `goianovidros`; without them the APK is debug-signed and named `-TESTE`), installs it on an emulator, screenshots it (artifact `teste-android`) and attaches it to published releases. `versionCode` is the workflow's `run_number`, so never rename the workflow. The keystore must never be committed (`chave-android/`, `*.jks` are git-ignored).
- `site_clientes/`: FastAPI + Jinja2 site. Company data comes from `GOIANO_*` env vars. The quote form redirects to `wa.me` with a prefilled message.
- `docs/regras-de-calculo.md`: the calculation rules in plain Portuguese. Update it when formulas or defaults change.

## Conventions

- Money is always `Decimal`, rounded with `motor.dinheiro.dinheiro()` (ROUND_HALF_UP); never `float`.
- Measurements are integer millimeters.
- User-facing errors raise `motor.ErroDeCalculo` (a `ValueError`) with a Portuguese message ready to show.
- Serialized data (`para_dict` / `de_dict`) must stay backward compatible: `de_dict` fills missing keys with defaults.

## Commands

```bash
pip install -e ".[site,dev]" "flet[all]==1.1.4"   # setup
pytest                                             # all tests
flet run src/main.py                               # app (desktop); --web for browser
uvicorn site_clientes.main:app --reload            # site
```

## Flet 1.x notes (pinned to 1.1.4)

- Entry is `ft.run(main)`; `ElevatedButton` no longer exists (use `ft.Button`/`ft.FilledButton`); `Dropdown` fires `on_select`; dialogs and snackbars open with `page.show_dialog(...)` and close with `page.pop_dialog()`; `ft.Padding.all(...)`, `ft.BorderRadius.all(...)`, `ft.Border.all(...)`.
- Services (`ft.Share`, `ft.UrlLauncher`, `ft.Clipboard`) are async and must be created while a page is current (done in `AppGoiano.__init__`).
- The page updates itself after each event handler; call `page.update()` only outside handlers.
- A `Row` with `wrap=True` must not contain `expand` children (Flutter renders a gray error box).
- To check the UI in a container: run the app with `ft.run(main, port=8550, view=ft.AppView.WEB_BROWSER, no_cdn=True)` and `FLET_FORCE_WEB_SERVER=1`, then screenshot with Playwright (needs `pip install flet-web==1.1.4`). Flutter draws on a canvas, so interact by clicking coordinates.
