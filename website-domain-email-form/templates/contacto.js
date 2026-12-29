// functions/api/contacto.js
// Recibe el formulario de contacto y lo envía con Resend.
// Requiere el secreto cifrado RESEND_API_KEY en Cloudflare Pages
// (Production y Preview) y un redespliegue tras guardarlo.

const DESTINO = "contacto@TU-DOMINIO";
const REMITENTE = "Formulario <formulario@TU-DOMINIO>";

export async function onRequestPost(context) {
  const { request, env } = context;
  let datos;
  try {
    datos = await request.json();
  } catch {
    return respuesta(400, "Datos no válidos");
  }

  // Campo trampa antirrobots: si viene relleno, fingimos éxito.
  if (datos.web) return respuesta(200, "Solicitud enviada");

  const nombre = String(datos.nombre || "").trim().slice(0, 120);
  const email = String(datos.email || "").trim().slice(0, 200);
  const mensaje = String(datos.mensaje || "").trim().slice(0, 4000);
  if (!nombre || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) || !mensaje) {
    return respuesta(400, "Faltan datos o el correo no es válido");
  }

  const envio = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.RESEND_API_KEY}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      from: REMITENTE,
      to: [DESTINO],
      reply_to: email,
      subject: `Contacto web — ${nombre}`,
      text: `Nombre: ${nombre}\nCorreo: ${email}\n\n${mensaje}`,
    }),
  });

  if (!envio.ok) return respuesta(502, "No se pudo enviar, inténtalo más tarde");
  return respuesta(200, "Solicitud enviada");
}

function respuesta(estado, texto) {
  return new Response(JSON.stringify({ ok: estado === 200, mensaje: texto }), {
    status: estado,
    headers: { "Content-Type": "application/json" },
  });
}
