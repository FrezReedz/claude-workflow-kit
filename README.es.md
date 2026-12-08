# claude-workflow-kit

Un flujo de trabajo pequeño y reutilizable para programar con [Claude Code](https://code.claude.com/docs): un
archivo de estado que pasa el trabajo de una sesión a la siguiente, fichas de tarea con criterios claros de
terminado, una sola revisión final cuando el riesgo lo merece y unos pocos hooks que frenan los despistes más
caros. Archivos de texto y Python estándar, nada corriendo en segundo plano. Sale del flujo de trabajo de un
proyecto privado de un addon para un juego.

[Read in English](README.md)

## Principios
Sigue las lecciones de [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/): los
andamios que ayudaban a modelos más flojos estorban a los buenos, así que solo se queda lo que aún compensa.
- Una única comprobación final contra criterios claros, con pocos reintentos: las fichas fijan sus criterios
  antes de empezar; el riesgo medio o alto recibe una pasada del `reviewer` con contexto limpio; dos intentos
  y, si no, se replantea la ficha. Nada de revisores en cada paso.
- El esfuerzo se ajusta con el ajuste de esfuerzo, no gritando: sin MUST ni CRITICAL en los prompts.
- Objetivo, motivo y criterios de terminado; pasos numerados solo donde el orden importa. Cada regla de
  `docs/WORKFLOW.md` dice cuándo se aplica y por qué.
- Herramientas estrechas solo donde marcan un límite: el revisor es de solo lectura y el guardián de edición es
  el único límite duro.
- El trabajo se reparte por contexto, no por organigrama: delegar es opcional (`card-runner`).
- Señales reales en vez de topes artificiales: cada mensaje muestra el tamaño del contexto, el tiempo de sesión
  y la ficha activa; no hay límite de turnos.

## Instalación
Hace falta Python 3.9 o superior y git; en Windows, Git Bash (Claude Code ejecuta los hooks con él).
```
git clone <este repositorio> claude-workflow-kit
python claude-workflow-kit/install.py ruta/a/tu-proyecto            # añade --git-hooks para el control de commits
```
El instalador copia lo que falta y nunca sobrescribe: lista lo que ya existía y lo salta. Si tu proyecto ya
tiene `.claude/settings.json` o `CLAUDE.md`, fusiona a mano las partes del kit (te dice cuáles). `--git-hooks`
ejecuta `git config core.hooksPath .githooks` en el proyecto; no lo uses si ya tienes otra carpeta de hooks.
Después rellena `CLAUDE.md` y `.claude/kit.json`, escribe una primera ficha y abre Claude Code en el proyecto.
Comprueba los hooks con `python tools/kit/hooks.py selftest`.

## Uso diario
1. `/work`: lee STATE, retoma la ficha activa o coge la primera fila lista de la Cola. `/work dispatch` lleva
   cada ficha en su propio `card-runner`, con contexto nuevo, para que las sesiones largas no engorden.
2. `/ticket <ID>`: preparar, bloquear, test primero, comprobar, revisar (riesgo medio o alto), cerrar y hacer
   commit. El bloqueo es `python tools/kit/hooks.py lock docs/tasks/<ficha>.md`; `status` y `unlock` hacen lo
   que dicen.
3. `/wrap`: reescribe STATE para la siguiente sesión, actualiza la Cola, apunta decisiones y datos, hace commit,
   sube la rama y abre la pull request (te pregunta antes, salvo que `push` sea `auto`).

## Configuración: `.claude/kit.json`
- `language`: idioma en que responde Claude (`"en"`, `"es-ES"` u otro).
- `forge`: `"github"`, `"bitbucket"` o `"none"`; `main_branch` y `work_branch`: destino y origen de las PR.
- `protected`: patrones que solo se pueden editar con una ficha bloqueada (por ejemplo `["src/**", "tests/**"]`);
  vacío, no hay guardián de edición.
- `test_cmd`, `lint_cmd`: tus comandos; el control de commits ejecuta `lint_cmd`.
- `card_required_lines` (80) y `max_lines` (300): por encima, el commit necesita `Card: <ID>` y, además,
  `Split-Waiver: <motivo>`. Con 0 se desactivan.
- `push`: `"ask"` (pregunta antes de subir) o `"auto"`.

## Pull requests
`python tools/kit/pr.py --push --title "..." --body-file .tmp/pr-body.md`. Con `github` usa `gh pr create`.
Con `bitbucket` llama a la API REST 2.0 de Bitbucket Cloud; las credenciales salen solo de variables de entorno:
`BITBUCKET_TOKEN` (un API token con permiso de escritura de pull requests, o un access token de repositorio,
proyecto o workspace con `pullrequest:write`), enviado como `Bearer`; con `BITBUCKET_EMAIL` además, va como
Basic. Las app passwords están en retirada y no se admiten. Con `none` te dice el comando para subir la rama.

## Uso de tokens y mantenimiento
`python tools/kit/usage.py --since 2026-12-01` resume, a partir de las transcripciones locales, los tokens por
categoría de la sesión principal y de los subagentes, y el contexto por llamada. Cada pocas semanas, ejecuta
`claude update` y luego `/doctor prompt-audit` en el proyecto para auditar tus instrucciones.

## Límites, sin adornos
- El guardián es un cinturón contra despistes, no una caja de arena: un script o una redirección en la shell
  pueden cambiar archivos protegidos. Si el hook falla, deja seguir el trabajo.
- Sin Python 3.9+ en el PATH los hooks avisan y no hacen nada. En Windows necesitan Git Bash.
- Los nombres de los permisos de Bitbucket salen de la documentación de Atlassian; si crear la PR da 403,
  revisa los permisos del token.
- Si `usage.py` no encuentra la carpeta de transcripciones (rutas muy largas), pásala con `--dir`.

## Licencia
[MIT](LICENSE)
