// Cloudflare Email Worker: delivers mail sent to <name>@your-domain into Rover Mail.
//
// Setup (free): Cloudflare dashboard -> your domain -> Email -> Email Routing,
// create a catch-all rule "Send to a Worker" pointing at this worker.
// Worker settings -> Variables:
//   ROVER_INBOUND_URL = https://roversurf.com/api/mail/inbound
//   MAIL_INBOUND_SECRET = same value as MAIL_INBOUND_SECRET in Rover's .env (encrypted secret)
// Deploy with wrangler (needs `npm i postal-mime`).
import PostalMime from "postal-mime";

export default {
  async email(message, env) {
    const parsed = await PostalMime.parse(message.raw);
    const res = await fetch(env.ROVER_INBOUND_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Mail-Secret": env.MAIL_INBOUND_SECRET },
      body: JSON.stringify({
        from: parsed.from?.address || message.from,
        sender_name: parsed.from?.name || "",
        to: [message.to],
        subject: parsed.subject || "",
        // Rover Mail shows plain text only; fall back to a crude HTML strip.
        text: parsed.text || (parsed.html || "").replace(/<[^>]+>/g, " "),
      }),
    });
    if (!res.ok) message.setReject(`Rover inbound failed: ${res.status}`);
  },
};
