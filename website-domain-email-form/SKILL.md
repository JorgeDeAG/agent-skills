---
name: website-domain-email-form
description: Publish a static website on Cloudflare Pages with its own domain, domain email forwarding with Cloudflare Email Routing and a Resend contact form sent from a Pages Function, with no server and no mailbox. Use when the user wants to create or complete their website with that solution, put a site on their domain, receive mail at domain addresses, or add a working contact form.
---

# Publish a website on Cloudflare with domain, email and contact form

## What this skill achieves

- Publish a static website on Cloudflare Pages from a GitHub repository, with its own domain.

- Forward the domain email to a personal address with Cloudflare Email Routing, with no mailbox and no cost.

- Add a contact form that sends messages with Resend from a Pages Function, with no server of your own.

## Prerequisites

- The domain must be registered beforehand, by the user, at any registrar or at Cloudflare Registrar. This skill does not buy domains in the user's name.

- The domain zone must be on Cloudflare so its DNS can be edited, either registered there or added with its nameservers pointed to Cloudflare.

- The user must give Muse access to edit that DNS, by signing in to Cloudflare in the browser when asked or by connecting the account. Without DNS access, neither the website, nor the email forwarding, nor the Resend verification can be completed.

## Details to ask the user for

- Ask for the domain, the personal address that receives the forwards, and the domain address that receives the form, for example contact@domain.

- Ask for access to their Cloudflare and GitHub accounts only when a step needs it, and let them sign in themselves in the browser.

- Never ask in chat for passwords, the Resend API key or verification codes. The API key goes straight into the encrypted Cloudflare secret, typed by the user or pasted only into that field.

## Domain and DNS

- If the domain is not on Cloudflare yet, register it with Cloudflare Registrar or add it and change the nameservers at the current registrar. Wait until the zone shows as active before continuing.

- Check that no MX records from a previous provider remain before enabling Email Routing, because they would conflict.

## Website on Cloudflare Pages

- Create the GitHub repository with the site HTML, CSS and JS, and connect it to a Cloudflare Pages project with no build command if the site is static. Every push to the main branch deploys on its own.

- Add the custom domain to the Pages project and let Cloudflare create the DNS records. Verify the site on the domain and on the pages.dev URL after the first deploy, which can take a minute.

- Remember that Pages runs no PHP and no classic server language. Anything dynamic goes in Pages Functions inside the functions folder of the repository.

## Domain email with Email Routing

- Enable Email Routing on the domain zone and accept the MX and SPF records Cloudflare proposes.

- Create the personal destination address and wait for the user to click the verification link that arrives at that inbox. Without that verification, rules do not deliver.

- Create rules for the addresses they want, for example contact@, hello@ or privacy@, forwarding to the verified personal address. Add a catch-all rule only if the user asks for it, because it also collects spam sent to invented addresses.

- Send a test email from an external account and confirm it arrives before calling the step done.

## Contact form with Resend

- Create the Resend account and add the domain in the region the user prefers. Resend will give DNS records to verify.

- Copy the DKIM TXT record in full, never truncated, and create the CNAME records Resend asks for in DNS only mode, never proxied. Add a _dmarc TXT with v=DMARC1; p=none; if none exists.

- Wait until Resend marks the domain as verified before sending anything.

- Create a Resend API key with send-only permission. Store it in Cloudflare Pages as the encrypted secret RESEND_API_KEY in Production and Preview.

- Redeploy the project after saving the secret. Without a redeploy, the function still cannot see it and the form returns a 502 error.

- Copy the templates/contacto.js template from this skill into the repository as functions/api/contacto.js and adapt the sender, destination and subject. The sender must be an address on the Resend-verified domain, for example form@domain, and reply_to must be the address of whoever writes.

- Copy the HTML form template, with its hidden anti-bot trap field, and submit with fetch showing the result without leaving the page.

- Test the form on the published site and confirm the message arrives. The first email may land in the destination Spam folder. Tell the user to mark it as not spam and, if they want, create a filter for the form sender.

## Legal pages and wrap-up

- Publish a privacy page describing the real circuit, form, Cloudflare and Resend, with the data controller and a domain contact address. Never invent a postal address or details the user did not give.

- Verify all three things live at the end, website on the domain, email forwarding and form, and tell the user what is done and what to watch, such as domain renewals or the free limits of Resend and Email Routing.

## Mistakes we have already made

- A form posting to a .php file on Pages. It never runs. The way is the Pages Function.

- DKIM pasted incomplete or a proxied CNAME. The domain never verifies in Resend and nothing sends.

- Secret saved but no redeploy. The function answers 502 even though everything looks right.

- A test email given up as lost when it was in Spam. Check Spam before diagnosing.

- Email Routing rules created before verifying the destination address. They do not deliver until verified.
