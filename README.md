<p align="center">
  <img src="docs/brand/herdr-tasks_logo_512.png" alt="The herdr-tasks logo: the striped brackets of an open task with an eye inside" width="140">
</p>

<h1 align="center">herdr-tasks</h1>

<p align="center">
  <b>A pinned task board for <a href="https://herdr.dev">Herdr</a>.</b><br>
  Your open Markdown tasks, always on screen: reorder them by keyboard or mouse,<br>
  drag them between days and close them with a click. Git syncs them.
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="Version" src="https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2FCrisLottz%2Fherdr-tasks%2Fmain%2Fherdr-plugin.toml&query=%24.version&prefix=v&label=version&style=flat-square&color=8C1D33"></a>
  <a href="https://github.com/CrisLottz/herdr-tasks/actions/workflows/tests.yml"><img alt="Checks" src="https://img.shields.io/github/actions/workflow/status/CrisLottz/herdr-tasks/tests.yml?branch=main&label=checks&style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/CrisLottz/herdr-tasks?label=license&style=flat-square&color=8C1D33"></a>
  <a href="https://herdr.dev"><img alt="Herdr: 0.9.5+" src="https://img.shields.io/badge/Herdr-0.9.5%2B-8C1D33?style=flat-square"></a>
  <img alt="works on: Windows | Linux" src="https://img.shields.io/badge/works%20on-Windows%20%7C%20Linux-8C1D33?style=flat-square">
</p>

<p align="center">
  <a href="https://www.python.org"><img alt="Python" src="https://img.shields.io/badge/Python-2A2E35?style=for-the-badge&logo=python&logoColor=ECE7DC"></a>
  <a href="https://github.com/giampaolo/psutil"><img alt="psutil" src="https://img.shields.io/badge/psutil-2A2E35?style=for-the-badge"></a>
  <img alt="Hand-written ANSI" src="https://img.shields.io/badge/Hand--written%20ANSI-2A2E35?style=for-the-badge">
  <img alt="Markdown" src="https://img.shields.io/badge/Markdown-2A2E35?style=for-the-badge&logo=markdown&logoColor=ECE7DC">
  <a href="https://obsidian.md"><img alt="Obsidian" src="https://img.shields.io/badge/Obsidian-2A2E35?style=for-the-badge&logo=obsidian&logoColor=ECE7DC"></a>
  <a href="https://git-scm.com"><img alt="Git" src="https://img.shields.io/badge/Git-2A2E35?style=for-the-badge&logo=git&logoColor=ECE7DC"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#keys-and-mouse">Keys and mouse</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#command-line">Command line</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <b>English</b> · <a href="#español">Español</a>
</p>

A pinned task board for [Herdr](https://herdr.dev). It shows the open `- [ ]` tasks of a Markdown / Obsidian vault in a pane that stays on screen, with a **priority list you reorder by keyboard or mouse**, tasks you **move between days by dragging them**, and tasks you **close with one click** on their `[ ]`. Everything is saved in the vault itself, so git syncs it to every machine. After each change the panel asks before it commits and pushes.

```
 TASKS                       ⚠ 2 ● 14:05
▸ PRIORITY 3 ───────────────────────────
 [ ]  1 Ship the pricing page       today
 [ ]  2 Renew passport              18/01
 [ ]  3 Call the bank
─ OVERDUE 1 ────────────────────────────
 [ ] Fix the contact form on phones 10/01
  +1 older than 14 days · v shows them
─ TODAY 2 ──────────────────────────────
 [ ] Book the dentist               today
 [ ] Send the invoice to ACME       today
─ TOMORROW 1 ───────────────────────────
 [ ] Confirm the hotel               tmrw
─ NEXT 7 DAYS 1 ────────────────────────
 [ ] Write the launch post          20/01
─ NOW 1 ────────────────────────────────
 [ ] Pick up the parcel
 tasks changed · commit & push?
 [y yes] [n later]
```

## What it does

- **PRIORITY**: the tasks you pin, in the order you choose. Drag them with the mouse or move them with `Shift+↑↓`.
- **OVERDUE / TODAY / TOMORROW / NEXT 7 DAYS**: filled automatically from due dates written the [Obsidian Tasks](https://publish.obsidian.md/tasks/) way (`📅 2030-01-20`).
- **THIS MONTH**: tasks due after NEXT 7 DAYS and before the month ends, so the ones without urgency stay in sight. Drag one onto TODAY or TOMORROW (or press `<`) when you have room for it.
- **NOW** (optional): the tasks under one heading of one note, e.g. `## Now` in `todo.md`.
- **Each task appears once**, in the first section that takes it.
- **Old overdue tasks don't flood the list.** Tasks overdue for more than 14 days (`stale_days`) are folded into one line under OVERDUE. Press `v`, or click that line, to list them inside OVERDUE; they work like any other task there (drag them to a day, `<` `>`, open them). The same line hides them again.
- **Move tasks between days.** Drag a task onto TODAY or TOMORROW, or press `<` / `>`, and the panel rewrites the `📅` date on that task's line in its own note. Nothing else in the note changes. A task dragged out of PRIORITY is unpinned. NEXT and OVERDUE don't take drops: NEXT has no single day, and nothing should be moved into overdue.
- **Close a task** with `c`, or a click on its `[ ]`. The panel asks once (`close “…”?`), then marks the line done in its note the [Obsidian Tasks](https://publish.obsidian.md/tasks/) way, `- [x] text 📅 2030-01-20 ✅ 2030-01-15` (today's date after `✅`; the due date stays), takes the task out of PRIORITY if it was pinned, and commits and pushes right away, with no second question.
- **You choose the order of the sections** (`sections` in the config) and can leave some out.
- **Header and titles:** each section title shows its count in its own colour (red for overdue). The top line shows `⚠ N` while anything is overdue, old ones included, so OVERDUE can sit last without being forgotten. `●` means a change not pushed yet, `↑N` / `↓N` local / remote commits, `h` hidden texts.
- **It follows edits made anywhere** (Obsidian, an editor, a `git pull`). It rereads only the files that changed.

Hand-written ANSI, no TUI framework. Python standard library plus `psutil`, which only finds the panel's process after a Herdr restart.

## Install

Needs Herdr 0.9.5 or later, Python 3.10 or later and git.

```sh
herdr plugin install CrisLottz/herdr-tasks
python <plugin folder>/bootstrap.py config "/path/to/your/vault"   # writes the config file and prints its path
```

Then bind a key in Herdr's `config.toml` (`prefix+t` is free by default):

```toml
[[keys.command]]
key = "prefix+t"
type = "plugin_action"
command = "herdr-tasks.toggle-panel"
description = "task panel"
```

`prefix+t` opens the panel next to the pane you have selected, the way Herdr's own split keys work. Beside a wide pane (84 columns or more) it takes a 42-column column on its right. Under a narrow pane, or under the [herdr-dashboard](https://github.com/CrisLottz/herdr-dashboard) sidebar, it stacks below and takes half the height. Press the key again to close it. The panel comes back by itself after Herdr restarts. The `herdr-tasks.open-popup` action shows the same board as a floating popup.

## Recipe: "today first"

One way to use it, if you want a single list of what to do today with the most important things on top. PRIORITY becomes "today, before anything else", OVERDUE goes last, and the `## Now` section is not needed:

```toml
sections = ["priority", "today", "tomorrow", "next", "month", "overdue"]
priority_is_today = true            # pinning a task also gives it today's due date
now_note = ""                       # no NOW section
```

```
 TASKS                         ⚠ 1 14:05
▸ PRIORITY 2 ───────────────────────────
 [ ]  1 Ship the pricing page       today
 [ ]  2 Call the bank               today
─ TODAY 1 ──────────────────────────────
 [ ] Book the dentist               today
─ TOMORROW 1 ───────────────────────────
 [ ] Confirm the hotel               tmrw
─ NEXT 7 DAYS 1 ────────────────────────
 [ ] Write the launch post          20/01
─ OVERDUE 1 ────────────────────────────
 [ ] Fix the contact form on phones 10/01
```

- **Pin** what has to happen first today (`p`, or drag it into PRIORITY). It gets today's date.
- **Didn't make it?** Drag it onto TOMORROW, or press `>`. It leaves PRIORITY and keeps its new date.
- **Something on TOMORROW became urgent?** Drag it into PRIORITY.
- **A pinned task you didn't finish** keeps yesterday's date, shown in red, until you move it. That is the reminder.

## Keys and mouse

| Key | Action |
|---|---|
| `Tab` / `Shift+Tab` | next / previous section |
| `↑` `↓` or `j` `k` | move the selection |
| `Shift+↑` `Shift+↓` or `K` `J` | move the selected task up / down in PRIORITY |
| `p` | pin the selected task (or unpin it, in PRIORITY) |
| `x` / `Del` | unpin |
| `>` / `<` | due date one day later / earlier (overdue or undated: `>` gives tomorrow, `<` today; never before today) |
| `c` | close the selected task: asks `y` / `n` (`n` or `Esc` cancels), then marks it done, unpins it, commits and pushes |
| `v` | show / hide the tasks overdue for more than `stale_days` |
| `X` | remove pinned tasks that no longer exist |
| `Enter` | show the full text, note and due date |
| `o` | open the task's note in Obsidian |
| `/` | search every open task; `Enter` pins the selected result |
| `h` | hide task texts (when someone can see your screen) |
| `s` | commit, pull and push now |
| `r` | rescan and fetch now |
| `?` | help · `q` / `Esc` quit |

Mouse:
- **Click** selects. **Double-click** shows details. **Click a section title** focuses that section.
- **Click a task's `[ ]`** to close it (the same question as `c`). Search results have one too. Anywhere else on the row, a click selects and a drag moves, as before.
- **Drag a task within PRIORITY** to reorder it. A line marks where it will land; drop it on the bar after the last task to send it to the end.
- **Drag a task from another section** into PRIORITY to pin it at that spot.
- **Drag a task onto TODAY or TOMORROW** (title or any row) to give it that due date. The section you are over turns magenta.
- **Click the "older than 14 days" line** to show or hide the old overdue tasks.
- **The wheel** moves the selection, if Herdr passes it through. With `ui.mouse_capture` on, Herdr may keep the wheel for its own scrollback.

## Configuration

The config file lives outside the plugin folder, so nothing about your vault is ever in this repo:

- `$HERDR_TASKS_CONFIG`, or
- Windows: `%APPDATA%\herdr-tasks\config.toml`
- Linux / macOS: `~/.config/herdr-tasks/config.toml`

```toml
vault = '/home/me/notes'            # required (single quotes keep Windows backslashes)
order_file = "task_priority.md"     # the priority note, relative to the vault
now_note = "todo.md"                # optional: a note whose "Now" heading becomes its own list
now_heading = "Now"
skip_paths = ["templates"]          # folders whose tasks are ignored
only_prefixes = []                  # e.g. ["[WORK]"]: show only tasks that start with one of these
sections = ["priority", "overdue", "today", "tomorrow", "next", "month", "now"]   # order on screen; leave one out to hide it
priority_is_today = false           # true: pinning also sets today's due date
window_days = 7                     # how far ahead NEXT looks
stale_days = 14                     # overdue tasks older than this fold into one line (v shows them)
lang = "en"                         # "en" or "es"
start_hidden = false                # start with texts hidden
git_sync = true                     # offer commit & push, watch the remote
fetch_minutes = 5                   # how often to `git fetch` (never changes files)
commit_message = "Reorder task priority"
close_message = "Close task: {task}"   # commit message for a close; {task} = its text, cut to 60 characters
updated_field = "updated"           # frontmatter date bumped when the panel edits a note ("" = off)
```

### Only some tasks on one machine

With `only_prefixes = ["[WORK]", "[CLIENT]"]` the panel shows only the tasks whose text starts with one of those prefixes (upper or lower case), such as `- [ ] [WORK] Send the report`. Sections, search and `list` all follow it. Use it on a work computer that shares your vault, for example.

The priority list is still shared. Pinned tasks without the prefix are not shown there, and they keep their places in the file whatever you do in that panel, `X` included.

It chooses what is on screen; it is not a privacy barrier. The whole vault is still on that machine.

## How the order is stored and synced

The priority list is an ordinary note in the vault. The panel only touches the lines between two markers and keeps everything else (frontmatter, text) as it is:

```markdown
<!-- herdr-tasks:start -->
1. [[website]] — Ship the pricing page
2. [[travel]] — Renew passport
<!-- herdr-tasks:end -->
```

- **One task per line, without checkboxes.** Git merges changes made on different machines line by line, and tools that collect `- [ ]` tasks don't count these lines twice. You can also reorder the lines by hand in Obsidian.
- **How a line finds its task:** by note name plus the task's words, ignoring case, punctuation and the due date. Changing a due date keeps the task's place. Rewording the task does not: the old line shows as `✗ gone` until you remove it with `x` or `X`. Lines are never dropped on their own, because the task may live in a note another machine hasn't pushed yet.
- **Moving a task to another day** edits only the `📅` date on its line, plus the `updated` frontmatter field if the note has one. Before writing, the panel finds the task again in the file as it is now. If the line changed in the meantime (Obsidian, another tool), it writes nothing and says so. The file is replaced atomically and keeps its line endings.
- **Closing a task** edits only its line (`[ ]` becomes `[x]`, and ` ✅ YYYY-MM-DD` goes after the text and any `📅` date, before a trailing `^block-id`), plus the `updated` field, the same careful way. It is stricter: the line must still have the same words and due date as when the panel read it, or nothing is written.
- **After every change** the panel asks `commit & push? y/n`.
  - `y` commits the priority note plus the notes the panel edited (new due dates, closed tasks), and nothing else. Anything else you had staged stays staged and uncommitted. If the remote moved, the panel rebases on it and then pushes.
  - `n` keeps the change local, shown as `●` in the header. `s` pushes it later.
  - Closing a task is the exception: its question already covered the push, so it commits and pushes at once, with its own message (`close_message`, by default `Close task: <its text>`; set it to `"Close task"` to keep task texts out of git log). Without an upstream the commit stays local; offline, or when the push fails, the panel shows git's message and `s` retries.
- **Every few minutes** the panel runs `git fetch`, which never changes your files. When the remote has new commits it asks `pull? y/n`.
- **Rebasing needs a clean tree.** Other uncommitted edits are stashed and restored with `git stash pop --index`, so staged changes and renames stay staged.
- **On a conflict** the rebase is aborted at once, so the repository is never left half-rebased. The panel shows the message and you resolve it.
- **Hooks are never skipped.** The push sends every local commit of the branch, as `git push` always does.

## Command line

Every command runs through `bootstrap.py`, which creates a private `.venv` on first use:

```sh
python bootstrap.py list            # print the board once as plain text (no Herdr needed)
python bootstrap.py config [VAULT]  # show the config path; create the file (with VAULT) if missing
python bootstrap.py panel           # the panel itself, in the current terminal
```

## Architecture

| File | What it does |
|---|---|
| `htasks/vault.py` | finds `- [ ]` tasks (outside code fences), due dates, note titles (first alias, else `title`); re-reads only changed files; rewrites a task's due date or marks it done |
| `htasks/order.py` | reads and writes the marked list in the order note, atomically |
| `htasks/board.py` | groups tasks into sections (and the old overdue ones apart); search |
| `htasks/gitsync.py` | commit only the files the panel changed, fetch / rebase / push, conflict handling |
| `htasks/panel.py` | state, keyboard, mouse hit-testing, drag and drop, prompts, drawing |
| `htasks/term.py` | raw keyboard and SGR mouse input on Windows (console input records) and POSIX (cbreak) |
| `htasks/app.py`, `ui.py` | the draw loop and width-aware ANSI helpers (emoji take two cells) |
| `htasks/herdr.py` | Herdr CLI: open or close the panel next to the selected pane, relaunch it after a restart, open the popup |
| `bootstrap.py` | creates the private `.venv` and runs `python -m htasks` in it, the same command on every OS |

Tests: `python -m unittest discover -s tests -t .`. They use a made-up vault in `tests/sample_vault` and a throwaway local git remote, and CI runs them on Ubuntu and Windows.

## More projects

<table>
  <tr>
    <td width="33%" valign="top">
      <a href="https://github.com/CrisLottz/herdr-dashboard"><img src="https://raw.githubusercontent.com/CrisLottz/herdr-dashboard/main/docs/brand/herdr-dashboard_social_preview.jpg" alt="herdr-dashboard"></a><br>
      <a href="https://github.com/CrisLottz/herdr-dashboard"><b>herdr-dashboard</b></a><br>
      A Herdr plugin: your agents, dev ports, worktrees and system stats, live.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/CrisLottz/obsidian-claude-second-brain"><img src="https://raw.githubusercontent.com/CrisLottz/obsidian-claude-second-brain/main/docs/brand/obsidian-claude-second-brain_social_preview.jpg" alt="Obsidian + Claude Second Brain"></a><br>
      <a href="https://github.com/CrisLottz/obsidian-claude-second-brain"><b>Obsidian + Claude Second Brain</b></a><br>
      A ready-made second brain for Obsidian that your AI can read and keep in order.
    </td>
    <td width="33%" valign="top">
      <a href="https://github.com/CrisLottz/vaultscapes"><img src="https://raw.githubusercontent.com/CrisLottz/vaultscapes/main/docs/brand/vaultscapes_social_preview.jpg" alt="Vaultscapes"></a><br>
      <a href="https://github.com/CrisLottz/vaultscapes"><b>Vaultscapes</b></a><br>
      Your Obsidian vault as a galaxy, a brain or a synoptic chart.
    </td>
  </tr>
</table>

## License

MIT

---

## Español

Un tablero de tareas fijo para [Herdr](https://herdr.dev). Muestra las tareas abiertas (`- [ ]`) de un vault de Markdown u Obsidian en un panel que se queda en pantalla, con una **lista de prioridad que se reordena con el teclado o el mouse**, tareas que **se mueven entre días arrastrándolas** y tareas que **se cierran con un clic** en su `[ ]`. Todo se guarda en el propio vault, así que git lo sincroniza entre tus computadoras. Después de cada cambio el panel pregunta antes de hacer commit y push.

- **Instalar:** necesitas Herdr 0.9.5 o superior, Python 3.10 o superior y git. `herdr plugin install CrisLottz/herdr-tasks`, y luego `python bootstrap.py config "ruta/al/vault"` crea la configuración. Para la interfaz en español pon `lang = "es"`.
- **Atajo:** agrega el bloque `[[keys.command]]` de arriba con `prefix+t`. El panel se abre junto al pane que tengas seleccionado: a su derecha si es ancho, debajo si es angosto o si es la barra de herdr-dashboard.
- **Secciones:** PRIORIDAD (las que fijas, en tu orden), VENCIDAS, HOY, MAÑANA, PRÓXIMOS 7 DÍAS y ESTE MES (del día 8 al fin de mes; salen solas de las fechas `📅`), y AHORA (opcional: las tareas bajo un encabezado de una nota, p. ej. `## Now` de `todo.md`). El orden se elige con `sections` en la configuración.
- **Vencidas viejas:** las que llevan más de 14 días vencidas (`stale_days`) se juntan en una línea debajo de VENCIDAS. `v`, o un clic en esa línea, las muestra dentro de VENCIDAS como tareas normales (se pueden arrastrar a un día, usar `<` `>`, abrir). La misma línea las vuelve a ocultar.
- **Mover entre días:** arrastra una tarea a HOY o MAÑANA, o usa `<` / `>`, y el panel cambia la fecha `📅` en la línea de esa tarea, en su propia nota, y nada más. Antes de escribir vuelve a buscar la tarea; si la línea cambió, no toca nada y te avisa.
- **Receta "hoy primero":** con `sections = ["priority", "today", "tomorrow", "next", "month", "overdue"]`, `priority_is_today = true` y `now_note = ""`, PRIORIDAD significa "hoy, antes que nada". Fijar una tarea le pone la fecha de hoy; si no la terminas, la arrastras a MAÑANA (o `>`) y sale de PRIORIDAD; si algo de MAÑANA se vuelve urgente, lo arrastras a PRIORIDAD. Una tarea fijada que no terminaste queda con la fecha de ayer, en rojo, hasta que la muevas.
- **Encabezado:** cada título muestra su contador en otro color (rojo en vencidas). Arriba, `⚠ N` cuenta todas las vencidas, viejas incluidas; `●` es un cambio sin subir; `↑N` / `↓N` commits locales / remotos.
- **Solo algunas tareas en una computadora:** con `only_prefixes = ["[TRABAJO]"]` el panel muestra solo las tareas cuyo texto empieza con ese prefijo, también en la búsqueda y en `list`. Las fijadas sin el prefijo no se ven ahí, pero conservan su lugar en la lista compartida, aunque uses `X`. Solo decide qué sale en pantalla: el vault completo sigue en esa computadora.
- **Teclas:**
  - `p` fija o quita una tarea; `Shift+↑↓` (o `K`/`J`) la sube o baja en PRIORIDAD.
  - `>` / `<` mueven la fecha un día después / antes (nunca antes de hoy).
  - `c` cierra la tarea seleccionada: pregunta una vez `¿cerrar «…»?` (`y` sí; `n` o `Esc` cancela), la marca hecha en su nota como lo hace Obsidian Tasks (`- [x] texto 📅 2030-01-20 ✅ 2030-01-15`, con la fecha de hoy y sin tocar la fecha de vencimiento), la quita de PRIORIDAD si estaba fijada y hace commit y push enseguida, sin una segunda pregunta. Si la línea cambió desde que el panel la leyó, no escribe nada.
  - `v` muestra u oculta las vencidas viejas.
  - `/` busca en todas las tareas; `Enter` muestra los detalles; `o` abre la nota en Obsidian.
  - `h` oculta los textos; `s` hace commit, pull y push en ese momento.
- **Mouse:** clic para seleccionar, doble clic para ver los detalles, arrastrar dentro de PRIORIDAD para reordenar, arrastrar desde otra sección para fijar la tarea ahí, y arrastrar a HOY o MAÑANA para darle esa fecha. Un clic en el `[ ]` de una tarea (también en los resultados de búsqueda) la cierra, con la misma pregunta que `c`.
- **Sincronización:**
  - Cada cambio pregunta `¿commit y push? y/n`. El commit incluye la nota de prioridad y las notas que el panel editó (fechas nuevas, tareas cerradas), nada más.
  - Cerrar una tarea es la excepción: su pregunta ya cubre el push, así que hace commit y push al momento, con su propio mensaje (`close_message`, por defecto `Close task: <su texto>`; ponle `"Close task"` si no quieres el texto de la tarea en el historial de git). Sin upstream el commit queda local; sin conexión, o si el push falla, muestra el mensaje de git y `s` lo reintenta.
  - Cada 5 minutos hace `git fetch`, que no toca tus archivos, y si hay commits nuevos pregunta `¿traer? y/n`.
  - Si hay un conflicto, cancela el rebase y te avisa.
- **Privacidad:** la configuración vive fuera del plugin y este repo no contiene datos de ningún vault. Las pruebas usan un vault inventado.
