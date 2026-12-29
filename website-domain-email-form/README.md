# Website on Cloudflare: domain, email and contact form

Publish a static website on Cloudflare Pages with its own domain, forward domain
email to a personal address with Cloudflare Email Routing (no mailbox, no cost) and
add a contact form that sends through Resend from a Pages Function (no server).

Publica una web estática en Cloudflare Pages con su propio dominio, reenvía el correo
del dominio a una dirección personal con Cloudflare Email Routing (sin buzón y sin
coste) y añade un formulario de contacto que envía con Resend desde una Pages
Function (sin servidor).

## Install / Instalación

Copy this folder to where your agent looks for skills:

- Muse: `~/workspace/custom-skills/website_domain_email_form/`
- Claude Code: `~/.claude/skills/website-domain-email-form/`
- OpenAI Codex: `~/.agents/skills/website-domain-email-form/`
- Gemini CLI: `~/.agents/skills/website-domain-email-form/` (or `~/.gemini/skills/`)

Just this skill from the collection, without the rest:

```bash
git clone --filter=blob:none --sparse https://github.com/JorgeDeAG/agent-skills
cd agent-skills && git sparse-checkout set website-domain-email-form
```

## Needs / Necesita

A domain you own, its DNS zone on Cloudflare, and a GitHub repository for the site.
The skill never buys domains in your name and never asks for passwords or API keys in
chat: the Resend key goes straight into the encrypted Cloudflare secret.

Un dominio tuyo, su zona DNS en Cloudflare y un repositorio de GitHub para la web.
La skill nunca compra dominios a tu nombre ni pide contraseñas o claves API en el
chat: la clave de Resend va directa al secreto cifrado de Cloudflare.

## License / Licencia

MIT.
