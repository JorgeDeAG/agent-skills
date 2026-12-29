# Agent skills

Skills for AI agents, in the open Agent Skills format (`SKILL.md` plus optional
`scripts/`, `references/` and `assets/`). The same folder works in Muse, Claude Code,
OpenAI Codex and Gemini CLI; only the destination folder changes. Models without a
skills loader of their own, such as DeepSeek, use them through an agent that reads
`SKILL.md` folders (Claude Code, Codex or OpenCode pointed at the DeepSeek API).

Skills para agentes de IA, en el formato abierto Agent Skills (`SKILL.md` más
`scripts/`, `references/` y `assets/` opcionales). La misma carpeta vale para Muse,
Claude Code, OpenAI Codex y Gemini CLI; solo cambia la carpeta de destino. Los modelos
sin cargador de skills propio, como DeepSeek, las usan a través de un agente que lea
carpetas `SKILL.md` (Claude Code, Codex u OpenCode apuntando a la API de DeepSeek).

## Skills

| Skill | What it does / Qué hace |
|---|---|
| [explainer-video](explainer-video/) | Turn a document, script or web page into a narrated HTML presentation (MP4 when needed), with subtitles, chapters, procedural music with golden-ratio styles and configurable chord progressions, a control panel, local and cloud voices and an optional local cloned voice. / Convierte un documento, guion o página web en una presentación HTML narrada (MP4 si hace falta), con subtítulos, capítulos, música procedural con estilos áureos y progresiones configurables, panel de control, voces locales y en la nube y voz clonada local opcional. |

| [website-domain-email-form](website-domain-email-form/) | Publish a static website on Cloudflare Pages with its own domain, domain email forwarding (Email Routing, no mailbox) and a Resend contact form (Pages Function, no server). / Publica una web estática en Cloudflare Pages con su dominio, reenvío de correo del dominio (Email Routing, sin buzón) y formulario de contacto con Resend (Pages Function, sin servidor). |

## Install / Instalación

Copy the skill folder to where your agent looks for skills:

- Muse: `~/workspace/custom-skills/<skill>/`
- Claude Code: `~/.claude/skills/<skill>/`
- OpenAI Codex: `~/.agents/skills/<skill>/`
- Gemini CLI: `~/.agents/skills/<skill>/` (or `~/.gemini/skills/`)

Each skill's README explains its own setup.

## License / Licencia

MIT, unless a skill says otherwise.
